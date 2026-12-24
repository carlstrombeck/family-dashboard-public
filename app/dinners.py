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
MODEL = "claude-opus-5-6"  # a smaller model broke the rules in DINNER_NOTES
AHEAD = 4  # dinners at home to have planned
HORIZON = 21  # days to look for them in, past any trips
REMEMBER = 30  # recent dishes not to repeat
WEEKDAYS_SV = ("måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag")

SYSTEM = """Du planerar middagar för en svensk familj. Föreslå vanlig, god husmanskost och enkel
vardagsmat som går att laga med varor från en vanlig svensk mataffär, i god variation: växla mellan
fisk, kött, kyckling och vegetariskt, och mellan pasta, ris, potatis, soppa och annat. Anpassa efter
årstiden. Måndag till torsdag: högst 35 minuter. Fredag: något lite mysigare. Lördag och söndag får ta
längre tid. Upprepa inte rätter ur "nyligen", inte heller snarlika.

"om familjen" gäller hela rätten: sås, tillbehör och tillagning också. Bearnaise, hollandaise, aioli och
hemgjord majonnäs innehåller till exempel rå äggula. Kött, färs och fågel ska bli genomstekta; anger du en
innertemperatur är den minst 70 grader. Kontrollera varje rätt mot "om familjen" innan du svarar.

Om en önskad rätt är angiven, planera just den, lagad så att den följer "om familjen".

Skriv naturlig svenska med vanliga kokboksord. title är kort, så som man säger det ("Köttbullar med
potatismos"). minutes är hela tiden från start till mat på bordet. ingredients är allt som ska handlas till
rätten, en vara per rad med mängd för familjen ("Blandfärs, 500 g"), utan salt, peppar, olja, smör och
vatten; högst tio. steps är högst fem korta steg, med ugnstemperatur och tid där det behövs, och använder
inget som saknas i ingredients."""

SCHEMA = {
    "type": "object",
    "properties": {"dinners": {"type": "array", "description": "One dinner for each day asked for", "items": {
        "type": "object",
        "properties": {
            "date": {"type": "string", "format": "date"},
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
}
NO_LUCK = "Kunde inte hämta middagsförslag just nu."


class DinnerError(Exception):
    pass


def suggest(api_key: str, days: list[date], recent: list[str], notes: str, wish: str = "",
            client: anthropic.Anthropic | None = None) -> dict[str, dict]:
    """One dinner per day, by ISO date."""
    client = client or anthropic.Anthropic(api_key=api_key, timeout=100.0, max_retries=1)
    ask = {"dagar": [f"{WEEKDAYS_SV[d.weekday()]} {d.isoformat()}" for d in days], "nyligen": recent,
           "om familjen": notes or "två vuxna och ett barn"}
    if wish:
        ask["önskad rätt"] = wish
    request = {
        "model": MODEL, "max_tokens": 8000, "system": SYSTEM,
        "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        "messages": [{"role": "user", "content": json.dumps(ask, ensure_ascii=False)}],
    }
    try:
        response = client.messages.create(**request)
        if response.stop_reason == "schema_enforcement_failed":  # asking again can help
            response = client.messages.create(**request)
    except anthropic.APIError as exc:
        log.warning("Dinner suggestions failed: %s: %s", type(exc).__name__, exc)
        raise DinnerError(NO_LUCK) from exc
    if response.stop_reason != "end_turn":  # refused or cut short: nothing in it can be trusted
        log.warning("Dinner suggestions stopped early: %s", response.stop_reason)
        raise DinnerError(NO_LUCK)
    answer = next((block.text for block in reversed(response.content) if block.type == "text"), "{}")
    wanted = {d.isoformat() for d in days}
    found: dict[str, dict] = {}
    clean = lambda values, n: [c for c in (" ".join(v.split())[:200] for v in values) if c][:n]
    for dish in json.loads(answer).get("dinners", []):
        title = " ".join(dish["title"].split())[:80]
        if title and dish["date"] in wanted:
            found[dish["date"]] = {"title": title, "minutes": dish["minutes"] or None,
                                   "ingredients": clean(dish["ingredients"], 12), "steps": clean(dish["steps"], 6)}
    if not found:
        raise DinnerError(NO_LUCK)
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

    def upcoming(self, today: date, away, suggest: bool = True) -> list[dict]:
        """The next dinners at home, with suggest new ones where there are none. away(day) -> bool."""
        wanted = [d for d in (today + timedelta(days=n) for n in range(HORIZON)) if not away(d)][:AHEAD]
        with self._lock:
            days, recent = self._load()
            missing = [d for d in wanted if d.isoformat() not in days] if suggest else []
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
                raise DinnerError(NO_LUCK)
            days[day.isoformat()] = dish
            if before and not wish:
                recent.append(before["title"])  # swapped away: don't suggest it again soon
            self._save(days, recent, today)
        return dish, before

    def titles(self, days: list[date]) -> dict[str, str]:
        """What's planned those days, by date; nothing new is suggested."""
        planned = self._load()[0]
        return {d.isoformat(): planned[d.isoformat()]["title"] for d in days if d.isoformat() in planned}

    def get(self, day: date) -> dict | None:
        return self._load()[0].get(day.isoformat())

    def put(self, day: date, dish: dict | None, today: date) -> None:
        with self._lock:
            days, recent = self._load()
            days.pop(day.isoformat(), None)
            if dish:
                days[day.isoformat()] = dish
            self._save(days, recent, today)
