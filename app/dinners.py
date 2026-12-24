"""A rolling dinner plan: tonight and the next few dinners at home, suggested by Claude.

As days pass the plan moves along and new suggestions are added at the end. A dish can be swapped, or
replaced with one somebody asks for. Sent to the Anthropic API: the dates, the dishes of the last weeks
and DINNER_NOTES (who eats, what to avoid), nothing else.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import date, timedelta

import anthropic

from .store import Store

log = logging.getLogger(__name__)

KEY = "dinner_plan"
MODEL = "claude-haiku-4-5"
AHEAD = 4  # dinners at home to have planned
HORIZON = 21  # days to look for them in, past any trips
REMEMBER = 30  # recent dishes not to repeat
WEEKDAYS_SV = ("måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag")

SYSTEM = """Du planerar middagar för en svensk familj. Föreslå vanlig, god husmanskost och enkel
vardagsmat som går att laga med varor från en vanlig svensk mataffär, i god variation: växla mellan
fisk, kött, kyckling och vegetariskt, och mellan pasta, ris, potatis, soppa och annat. Anpassa efter
årstiden. Måndag till torsdag: högst 35 minuter. Fredag: något lite mysigare. Lördag och söndag får ta
längre tid. Upprepa inte rätter ur "nyligen", inte heller snarlika. Följ alltid "om familjen".

Om en önskad rätt är angiven, planera just den. Skriv på svenska. title är kort, så som man säger det
("Köttbullar med potatismos"). ingredients är det som ska handlas, en vara per rad med mängd för
familjen ("Blandfärs, 500 g"), utan salt, peppar, olja, smör och vatten; högst tio. steps är högst fem
korta steg, med ugnstemperatur och tid där det behövs."""

TOOL = {
    "name": "plan_dinners",
    "description": "Save one dinner for each requested date.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"dinners": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "title": {"type": "string"},
                "minutes": {"type": "integer"},
                "ingredients": {"type": "array", "items": {"type": "string"}},
                "steps": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["date", "title", "minutes", "ingredients", "steps"],
            "additionalProperties": False,
        }}},
        "required": ["dinners"],
        "additionalProperties": False,
    },
}


class DinnerError(Exception):
    pass


def suggest(api_key: str, days: list[date], recent: list[str], notes: str, wish: str = "",
            client: anthropic.Anthropic | None = None) -> dict[str, dict]:
    """One dinner per day, by ISO date."""
    client = client or anthropic.Anthropic(api_key=api_key, timeout=25.0, max_retries=1)
    ask = {"dagar": [f"{WEEKDAYS_SV[d.weekday()]} {d.isoformat()}" for d in days], "nyligen": recent,
           "om familjen": notes or "två vuxna och ett barn"}
    if wish:
        ask["önskad rätt"] = wish
    try:
        response = client.messages.create(
            model=MODEL, max_tokens=4096, system=SYSTEM, tools=[TOOL],
            tool_choice={"type": "tool", "name": TOOL["name"]},
            messages=[{"role": "user", "content": json.dumps(ask, ensure_ascii=False)}],
        )
    except anthropic.APIError as exc:
        log.warning("Dinner suggestions failed: %s: %s", type(exc).__name__, exc)
        raise DinnerError("Kunde inte hämta middagsförslag just nu.") from exc
    wanted = {d.isoformat() for d in days}
    found: dict[str, dict] = {}
    clean = lambda values, n: [c for c in (" ".join(str(v).split())[:200] for v in values) if c][:n]
    for block in response.content:
        if block.type != "tool_use":
            continue
        for dish in block.input.get("dinners", []):
            title = " ".join(str(dish.get("title", "")).split())[:80]
            if title and dish.get("date") in wanted:
                found[dish["date"]] = {"title": title, "minutes": int(dish.get("minutes") or 0) or None,
                                       "ingredients": clean(dish.get("ingredients", []), 12),
                                       "steps": clean(dish.get("steps", []), 6)}
    if not found:
        raise DinnerError("Kunde inte hämta middagsförslag just nu.")
    return found


class Dinners:
    def __init__(self, store: Store, suggester) -> None:
        self._store = store
        self._suggest = suggester  # (days, recent, wish) -> {iso date: dish}
        self._lock = threading.Lock()

    def _load(self) -> tuple[dict[str, dict], list[str]]:
        saved = self._store.get(KEY) or {}
        return dict(saved.get("days", {})), list(saved.get("recent", []))

    def _save(self, days: dict[str, dict], recent: list[str], today: date) -> None:
        for iso in sorted(days):  # eaten: remember the dish, drop the day
            if iso < today.isoformat():
                recent.append(days.pop(iso)["title"])
        self._store.set(KEY, {"days": days, "recent": recent[-REMEMBER:]})

    def upcoming(self, today: date, away) -> list[dict]:
        """The next dinners at home, new ones suggested where there are none. away(day) -> bool."""
        wanted = [d for d in (today + timedelta(days=n) for n in range(HORIZON)) if not away(d)][:AHEAD]
        with self._lock:
            days, recent = self._load()
            missing = [d for d in wanted if d.isoformat() not in days]
            if missing:
                known = recent + [days[k]["title"] for k in sorted(days)]
                try:
                    days.update(self._suggest(missing, known[-REMEMBER:], ""))
                    self._save(days, recent, today)
                except DinnerError:
                    if not any(d.isoformat() in days for d in wanted):
                        raise
        return [{"date": d.isoformat(), **days[d.isoformat()]} for d in wanted if d.isoformat() in days]

    def change(self, day: date, today: date, wish: str = "") -> tuple[dict, dict | None]:
        """Another dish that day, or the one asked for; returns it and what was there before."""
        with self._lock:
            days, recent = self._load()
            before = days.get(day.isoformat())
            known = recent + [days[k]["title"] for k in sorted(days)]
            dish = self._suggest([day], known[-REMEMBER:], wish).get(day.isoformat())
            if not dish:
                raise DinnerError("Kunde inte hämta middagsförslag just nu.")
            days[day.isoformat()] = dish
            if before and not wish:
                recent.append(before["title"])  # swapped away: don't suggest it again soon
            self._save(days, recent, today)
        return dish, before

    def get(self, day: date) -> dict | None:
        return self._load()[0].get(day.isoformat())

    def put(self, day: date, dish: dict | None, today: date) -> None:
        with self._lock:
            days, recent = self._load()
            days.pop(day.isoformat(), None)
            if dish:
                days[day.isoformat()] = dish
            self._save(days, recent, today)
