"""Voice commands: one spoken sentence (Swedish first) becomes list items, calendar events or Split expenses.

Claude reads the sentence and answers with tool calls; this module only turns them into checked,
plain actions. main.py carries them out with the same code the dashboard's own buttons use.

Only the sentence, today's date and the names of the family's lists and calendars go to the
Anthropic API. List contents, events and money never do: what a command looks up is found on this
server and goes straight to the screen.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import anthropic

log = logging.getLogger(__name__)

MODEL = "claude-haiku-4-5"  # the cheapest model; plenty for one short command
MAX_TEXT = 500
MAX_ITEMS = 20
MAX_ANSWER = 4000
MAX_EARLIER = 3  # questions back and forth
CATEGORIES = ("food", "home", "kids", "travel", "other")
OFFERS = frozenset({"weather", "day_plan", "dinner", "tick", "look_up", "timer", "screen", "sort", "shop", "remind", "music"})
MUSIC_KINDS = ("playlist", "track", "artist", "album")
REMIND_UNTIL = time(9)  # tomorrow; a reminder for later than that is more use in the calendar, on the phones
WEEKDAYS_SV = ("måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag")

SYSTEM = """You are NAME, the voice of a family's kitchen dashboard. You turn one spoken command
into tool calls.

The family speaks Swedish, sometimes English. The text comes from speech recognition, so expect
misheard words and missing punctuation, and read it charitably ("mjök" is "mjölk"). The wake
word "NAME"HEARD_AS may still be at the start; ignore it.

- Adding something to a shopping list or to-do list: add_list_items. Pick the list whose title
  best matches what was said ("inköpslistan", "handla" and "shopping" mean the shopping list;
  "todo", "att göra" and "uppgifter" the to-do list). Split "mjölk och bröd" into two items.
  Write items the way a person would type them: short, capitalised, spelling fixed.
TICK_RULESSORT_RULES- Adding something to the calendar: add_event. Resolve relative dates ("imorgon", "nästa vecka")
  from today's date; a weekday ("på fredag") is the date it has in "weekdays". "3-4 november" is
  an all-day event over both days. A date without a year means the next time that date comes. A
  day followed by two numbers ("fredag 22 till 01", "imorgon 17-18") is a start and an end time.
  Without a time, make it all-day. If no calendar is named, use the first one listed.
SPLIT_RULESPLAN_RULESLOOK_UP_RULESTIMER_RULESSCREEN_RULESMUSIC_RULES- Taking back the last command ("nej, det blev fel", "ta bort det jag nyss la till"): undo_last.
- Asking about the weather ("hur är vädret idag", "blir det regn på lördag", "behöver jag jacka"):
  show_weather, whatever day it is; the screen says so itself if the forecast doesn't reach.
- Any other question or request for help (a recipe, how long to boil an egg, a word in English, a
  fact): always answer_question, never plain text. Answer in Swedish (English only if asked in
  English) and as briefly as possible: it is read at a glance on a kitchen screen. A fact is one
  or two sentences. A recipe is for four people unless told otherwise: at most eight ingredients
  as a "-" list, then at most five short numbered steps, with oven temperature and time. No
  introduction, tips or alternatives unless asked. "spoken" is read aloud: one or two natural
  sentences, no lists or symbols (for a recipe: what it is, oven and time, then "Receptet står på
  skärmen."). If you don't know, say so rather than guess.

Several things in one sentence mean several tool calls. Act on what was said and use the
defaults above: a short title ("möte", "fest", "middag med farmor") is enough, and never ask for a
time, place, title or calendar you can default. Only when what to add, on which day an event is, or
who paid can't be worked out, don't call a tool; reply with one short sentence in Swedish (English
only if the whole command was in English) saying what was unclear. Everything else, including saying you
can't do something, goes through a tool, never plain text."""


def _by_name(entries: list[dict], key: str) -> dict[str, dict]:
    """Each list or calendar by its name, made unique ("Inköp", "Inköp (2)").

    Claude picks by name, never by id: it only sees the names, and an id like Keep's "1a2b3c…"
    says nothing about which list it is, so it would have to guess (and did, by position).
    """
    named: dict[str, dict] = {}
    for entry in entries:
        name = " ".join(str(entry.get(key) or "").split()) or "?"
        label, n = name, 2
        while label in named:
            label, n = f"{name} ({n})", n + 1
        named[label] = entry
    return named


# The tiles on the screen by what people call them -> their ids (public/app.js). The lists have theirs too.
SCREEN_TILES = {"kalender": "calendar", "vem gör vad": "plan", "middag": "dinner", "resor": "trips",
                "nedräkning": "countdown", "poäng och saldon": "accounts", "Spotify": "spotify"}


def _screen_tiles(lists: list[dict]) -> dict[str, str]:
    shown = dict(SCREEN_TILES)
    for name, lst in _by_name(lists, "title").items():
        taken = name.casefold() in {n.casefold() for n in shown}
        shown[f"{name} (lista)" if taken else name] = f"list:{lst['id']}"
    return shown


def _tool(name: str, description: str, /, **properties: dict) -> dict:
    """Not a strict tool: the API compiles those to a grammar of a limited size, which the names of the family's lists
    and calendars count towards, and turns down every command when it's too large. _action checks what comes back."""
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}}


def _text(description: str = "") -> dict:
    return {"type": "string", "description": description} if description else {"type": "string"}


def _or_null(kind: str, description: str = "") -> dict:
    return {"type": [kind, "null"], "description": description} if description else {"type": [kind, "null"]}


def _one_of(options, description: str = "") -> dict:
    return {"type": "string", "enum": list(options), **({"description": description} if description else {})}


def _several(items: dict) -> dict:
    return {"type": "array", "items": items}


def _tools(lists: list[dict], calendars: list[dict], people: dict[str, str], offers: Collection[str]) -> list[dict]:
    tools = []
    titles = _by_name(lists, "title")
    if "day_plan" in offers and people:
        # A choice that may be null has to be written like this: the API turns down null in a strict tool's enum.
        who = {"anyOf": [_one_of([*people, "none"]), {"type": "null"}],
               "description": "null when not mentioned; 'none' when nobody needs to"}
        work = {"type": "object", "properties": {"person": _one_of(people), "place": _one_of(WORK_SV)},
                "required": ["person", "place"], "additionalProperties": False}
        tools.append(_tool(
            "set_day_plan", "Note who drops off or picks up at preschool on a day, and who works from home, at the office or is off.",
            date=_text("YYYY-MM-DD"), drop_off=who, pick_up=who, work=_several(work)))
    if "dinner" in offers:
        tools.append(_tool(
            "dinner", "Show the planned dinner for a day, or change it to another dish.",
            date=_text("YYYY-MM-DD; today unless another day was said"), action=_one_of(["show", "change"]),
            dish=_or_null("string", "The dish asked for; null for a new suggestion")))
    if "dinner" in offers and "shop" in offers:
        tools.append(_tool(
            "add_dinner_ingredients", "Put the ingredients of the dinner that's already planned for a day on the shopping list.",
            day=_text("'today' unless another day was said, 'all' for every planned dinner, otherwise YYYY-MM-DD")))
    if lists:
        tools.append(_tool("add_list_items", "Add one or more items to one of the family's Google Keep lists.",
                           list=_one_of(titles), items=_several({"type": "string"})))
    if lists and "tick" in offers:
        tools.append(_tool("tick_list_items", "Tick items off one of the lists: bought, done or no longer needed.",
                           list=_one_of(titles), items=_several({"type": "string"})))
    if lists and "sort" in offers:
        tools.append(_tool("sort_list", "Put a shopping list in the order things come in the shop.", list=_one_of(titles)))
    if lists and "look_up" in offers:
        tools.append(_tool("read_list", "Show and read out what's on one of the lists.", list=_one_of(titles)))
    if calendars:
        tools.append(_tool(
            "add_event", "Add an event to one of the family's Google calendars.",
            calendar=_one_of(_by_name(calendars, "name"), "The first one unless another was named; never ask"),
            title=_text(), start_date=_text("YYYY-MM-DD"),
            end_date=_or_null("string", "YYYY-MM-DD, inclusive; null for one day"),
            start_time=_or_null("string", "HH:MM, 24h ('fredag 22 till 01' starts 22:00 on Friday); null for all-day"),
            end_time=_or_null("string", "HH:MM, 24h; null for one hour"), location=_or_null("string")))
    if "look_up" in offers:
        tools.append(_tool(
            "show_day", "Show and read out what's planned: events, who drops off and picks up, and dinner.",
            date=_text("YYYY-MM-DD, the first day"), days={"type": "integer", "description": "1 for one day, 2 for a weekend, at most 7"}))
        tools.append(_tool("find_event", "Find when something in the family's calendars is.",
                           search=_text("What to look for, one or two words in their basic form: 'tandläkare', 'kalas'")))
    if people:
        tools.append(_tool(
            "add_expense",
            f"Log a cost one of the two parents paid, in the Split app that shares costs between {' and '.join(people.values())}.",
            description=_text("Short, e.g. 'Elräkning'"), amount_kr={"type": "number"}, paid_by=_one_of(people),
            date=_text("YYYY-MM-DD; today unless another day was said"), category=_one_of(CATEGORIES)))
    if "weather" in offers:
        tools.append(_tool("show_weather", "Show the forecast for a day on the screen and read a summary aloud.",
                           date=_text("YYYY-MM-DD; today unless another day was said")))
    if "timer" in offers:
        tools.append(_tool(
            "timer", "A kitchen timer on the screen: start one, add time to it, stop it, or say how long is left.",
            action=_one_of(["start", "add", "stop", "check"]), minutes=_or_null("number", "For start and add; 90 seconds is 1.5"),
            label=_or_null("string", "What it's for in one or two words, e.g. 'Pasta'; 'Alla' to stop every timer; null if not said")))
    if "timer" in offers and "remind" in offers:
        tools.append(_tool(
            "remind", "Remind of something: rings in the kitchen, or is put in the calendar when it's further away.",
            date=_text("YYYY-MM-DD; today unless another day was said"), time=_or_null("string", "HH:MM, 24h; null if no time was said"),
            about=_or_null("string", "What to remind of in a few words, e.g. 'Matsäck', 'Åka till simskolan'; null if not said")))
    if "screen" in offers:
        tools.append(_tool(
            "arrange_screen", "Hide a tile on the screen, fold it to one row, or show it in full again.",
            tile=_one_of(_screen_tiles(lists)), action=_one_of(["hide", "fold", "show"]),
            days=_or_null("integer", "For the calendar: how many days to show, 7 for the whole week; otherwise null")))
    if "music" in offers:
        tools.append(_tool(
            "music", "Play music on the family's speakers through Spotify, or control what's playing.",
            action=_one_of(["play", "pause", "next", "previous", "volume", "what"], "play also resumes, and moves to another speaker; what: tell which song it is"),
            search=_or_null("string", "For play: what to look for on Spotify, spelling fixed, only the name: 'julmusik', 'ABBA', "
                                      "'Last Christmas Wham'; null to go on with what was playing"),
            kind=_or_null("string", "For play with a search: 'track' for one song, 'artist', 'album', or 'playlist' for a kind of music, a mood or an occasion"),
            volume=_or_null("string", "For volume: 'up', 'down' or a percentage such as '40'"),
            speaker=_or_null("string", "The room or speaker, if one was named: 'Köket'")))
    tools.append(_tool("undo_last", "Undo the latest voice command that changed something (e.g. 'nej, ta bort det')."))
    tools.append(_tool(
        "answer_question", "Answer a question: shown on the screen, with a short version read aloud.",
        title=_text("A few words, e.g. 'Pannkakor'"),
        answer=_text("The full answer for the screen; plain text, lists with '-' or '1.'"),
        spoken=_text("One to three sentences to read aloud")))
    return tools


class AssistantError(Exception):
    pass


def _why(exc: Exception) -> str:
    """The exception and what caused it, e.g. 'APITimeoutError <- ReadTimeout: ...', for the server log."""
    parts = []
    while exc is not None and len(parts) < 4:
        parts.append(f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__)
        exc = exc.__cause__ or exc.__context__
    return " <- ".join(parts)


@dataclass
class Plan:
    actions: list[dict] = field(default_factory=list)
    reply: str = ""
    tokens: tuple[int, int] = (0, 0)  # in and out, for the evals


def _day(value: str) -> date:
    return date.fromisoformat(value.strip())


def _clock(value: str) -> time:
    match = re.fullmatch(r"(\d{1,2})[:.](\d{2})", value.strip())
    if not match:
        raise ValueError(value)
    return time(int(match[1]), int(match[2]))


def _action(name: str, data: dict, lists: list[dict], calendars: list[dict], zone: ZoneInfo, now: datetime,
            people: dict[str, str]) -> dict:
    """Check one tool call and turn it into an action main.py can carry out."""
    data = {key: None if value in ("null", "None", "") else value for key, value in data.items()}
    today = now.date()
    if name == "add_list_items":
        lst = _by_name(lists, "title").get(data.get("list", ""))
        items = data.get("items") or []
        items = [" ".join(str(i).split())[:200] for i in ([items] if isinstance(items, str) else items)]
        items = [i for i in items if i][:MAX_ITEMS]
        if lst is None or not items:
            raise ValueError("no list or items")
        return {"type": "list_items", "list_id": lst["id"], "list": lst["title"], "items": items}
    if name == "tick_list_items":
        action = _action("add_list_items", data, lists, calendars, zone, now, people)
        return {**action, "type": "list_ticked"}
    if name in ("read_list", "sort_list"):
        lst = _by_name(lists, "title").get(data.get("list", ""))
        if lst is None:
            raise ValueError("no list")
        return {"type": "list_read" if name == "read_list" else "list_sorted", "list_id": lst["id"], "list": lst["title"]}
    if name == "show_day":
        first, days = _day(data["date"]), min(max(int(data.get("days") or 1), 1), 7)
        if not -31 <= (first - today).days <= 366:
            raise ValueError("date too far away")
        return {"type": "day", "date": first.isoformat(), "days": days,
                "start": datetime.combine(first, time(), zone).isoformat(),
                "end": datetime.combine(first + timedelta(days=days), time(), zone).isoformat()}
    if name == "find_event":
        search = " ".join(str(data.get("search", "")).split())[:80]
        if not search:
            raise ValueError("nothing to look for")
        return {"type": "find_event", "search": search, "start": datetime.combine(today, time(), zone).isoformat()}
    if name == "timer":
        seconds = round(float(data.get("minutes") or 0) * 60)
        if data["action"] in ("start", "add") and not 0 < seconds <= 24 * 3600:
            raise ValueError("no time")
        return {"type": "timer", "action": data["action"], "seconds": seconds,
                "label": " ".join(str(data.get("label") or "").split())[:40]}
    if name == "remind":
        day, clock, tomorrow = _day(data["date"]), data.get("time"), today + timedelta(days=1)
        at = datetime.combine(day, _clock(clock), zone) if clock else None
        if at and at <= now:  # "klockan 8" when it's past eight
            day, at = tomorrow, datetime.combine(tomorrow, at.time(), zone)
        label = " ".join(str(data.get("about") or "").split())
        if at is None or at > datetime.combine(tomorrow, REMIND_UNTIL, zone):
            return _action("add_event", {"calendar": next(iter(_by_name(calendars, "name")), ""), "title": label or "Påminnelse",
                                         "start_date": day.isoformat(), "start_time": clock}, lists, calendars, zone, now, people)
        return {"type": "timer", "action": "start", "seconds": round((at - now).total_seconds()), "at": at.isoformat(), "label": label[:40]}
    if name == "arrange_screen":
        tile = _screen_tiles(lists)[data["tile"]]
        days = data.get("days") if tile == "calendar" else None
        return {"type": "screen", "tile": tile, "action": data["action"], "days": min(max(int(days), 1), 7) if days else None}
    if name == "add_event":
        cal = _by_name(calendars, "name").get(data.get("calendar", ""))
        title = " ".join(str(data.get("title", "")).split())[:200]
        if cal is None or not title:
            raise ValueError("no calendar or title")
        first = _day(data["start_date"])
        event = {"type": "event", "calendar": cal["id"], "calendar_name": cal["name"], "title": title,
                 "location": " ".join(str(data.get("location") or "").split())[:200]}
        if data.get("start_time"):
            start = datetime.combine(first, _clock(data["start_time"]), zone)
            if data.get("end_time"):
                end_day = _day(data["end_date"]) if data.get("end_date") else first
                end = datetime.combine(end_day, _clock(data["end_time"]), zone)
                if end <= start:  # "22-01" crosses midnight
                    end += timedelta(days=1)
            else:
                end = start + timedelta(hours=1)
            return {**event, "allDay": False, "start": start.isoformat(), "end": end.isoformat()}
        last = _day(data["end_date"]) if data.get("end_date") else first
        if last < first:
            raise ValueError("ends before it starts")
        return {**event, "allDay": True, "start": first.isoformat(), "end": last.isoformat()}
    if name == "add_expense":
        amount = round(float(data["amount_kr"]) * 100)
        if not 0 < amount <= 100_000_000 or data["paid_by"] not in people:
            raise ValueError("bad amount or payer")
        day = _day(data["date"])
        if abs((day - today).days) > 366:
            raise ValueError("date too far away")
        category = data.get("category") if data.get("category") in CATEGORIES else "other"
        description = " ".join(str(data.get("description", "")).split())[:200]
        return {"type": "expense", "description": description, "amount": amount,
                "paid_by": data["paid_by"], "date": day.isoformat(), "category": category}
    if name == "set_day_plan":
        day = _day(data["date"])
        if not -1 <= (day - today).days <= 60:
            raise ValueError("date too far away")
        changes, lines = {}, []
        for field_name, key, verb in (("drop_off", "drop", "lämnar"), ("pick_up", "pickup", "hämtar")):
            who = data.get(field_name)
            if who is not None:
                if who != "none" and who not in people:
                    raise ValueError("unknown person")
                changes[key] = who
                lines.append(f"{people.get(who, 'Ingen')} {verb}")
        for entry in data.get("work") or []:
            if entry["person"] not in people:
                raise ValueError("unknown person")
            changes[f"work:{entry['person']}"] = entry["place"]
            lines.append(f"{people[entry['person']]} {WORK_SV[entry['place']]}")
        if not changes:
            raise ValueError("nothing to plan")
        return {"type": "day_plan", "date": day.isoformat(), "changes": changes, "lines": lines}
    if name == "add_dinner_ingredients":
        day = data["day"].strip().lower()
        return {"type": "dinner_shop", "date": None if day == "all" else (today if day == "today" else _day(day)).isoformat()}
    if name == "dinner":
        day = _day(data["date"])
        if not 0 <= (day - today).days <= 60:
            raise ValueError("date too far away")
        dish = " ".join(str(data.get("dish") or "").split())[:120]
        return {"type": "dinner_change" if data.get("action") == "change" else "dinner_show",
                "date": day.isoformat(), "dish": dish}
    if name == "music":
        doing, volume = data["action"], str(data.get("volume") or "").strip(" %").lower()
        if doing not in ("play", "pause", "next", "previous", "volume", "what"):
            raise ValueError("unknown action")
        if doing == "volume" and volume not in ("up", "down"):
            volume = str(min(max(round(float(volume)), 0), 100))
        return {"type": "music", "action": doing, "search": " ".join(str(data.get("search") or "").split())[:100] if doing == "play" else "",
                "kind": data["kind"] if data.get("kind") in MUSIC_KINDS else None, "volume": volume if doing == "volume" else None,
                "speaker": " ".join(str(data.get("speaker") or "").split())[:60]}
    if name == "undo_last":
        return {"type": "undo"}
    if name == "show_weather":
        day = _day(data["date"])
        if day < today:
            raise ValueError("in the past")
        return {"type": "weather", "date": day.isoformat()}
    if name == "answer_question":
        answer = str(data.get("answer", "")).strip()[:MAX_ANSWER]
        spoken = " ".join(str(data.get("spoken", "")).split())[:600] or answer[:300]
        if not answer:
            raise ValueError("empty answer")
        return {"type": "answer", "title": " ".join(str(data.get("title", "")).split())[:80],
                "text": answer, "spoken": spoken}
    raise ValueError(f"unknown tool {name}")


WORK_SV = {"home": "jobbar hemma", "office": "är på kontoret", "off": "är ledig"}
TICK_RULES = """- Something on a list that's bought, done or not needed any more ("vi har köpt mjölk", "bocka av
  äggen", "stryk bröd från listan"): tick_list_items.
"""
LOOK_UP_RULES = """- What's on a list ("vad står på inköpslistan", "vad ska vi handla"): read_list.
- What's planned on a day, or who drops off or picks up then ("vad gör vi på lördag", "hur ser
  morgondagen ut", "vem hämtar idag", "vad händer i helgen"): show_day. "I helgen" is 2 days from
  Saturday.
- When something in the calendar is ("när är tandläkaren", "vilken dag är kalaset"): find_event.
  You can't see the lists or the calendar yourself; these tools read out what's there.
"""
SORT_RULES = """- Putting the shopping list in order ("sortera inköpslistan", "lägg listan i butiksordning"): sort_list.
"""
TIMER_RULES = """- A timer ("timer 10 minuter", "ställ klockan på en kvart", "säg till om 8 minuter när pastan är
  klar", "två minuter till", "stoppa timern", "hur lång tid är det kvar"): timer. REMINDER
"""
NO_REMINDERS = """A reminder at a time
  of day or on another day is add_event."""
REMINDERS = """Being reminded or
  woken ("påminn oss klockan åtta om matsäcken", "säg till kvart i fyra att vi ska åka", "påminn mig
  på fredag om presenten"): remind. Something that takes place ("möte klockan tre") is add_event."""
SCREEN_RULES = """- What the screen itself shows ("göm middagen", "minimera att göra", "ta fram resorna igen", "visa hela
  veckan i kalendern", "visa fem dagar"): arrange_screen.
"""
MUSIC_RULES = """- Music ("jag vill lyssna på julmusik", "sätt på ABBA", "spela Tomten jag vill ha en riktig jul", "pausa musiken",
  "nästa låt", "höj volymen", "spela i vardagsrummet", "vilken låt är det här"): music. "Stoppa timern" is timer.
"""
SHOP_RULES = """- Buying what a planned dinner needs ("handla till middagen", "lägg ingredienserna till fredagens middag
  på listan", "handla till alla middagar"): add_dinner_ingredients, which knows what goes in the dish.
  Things that are named ("köp grädde till middagen") are add_list_items.
"""
PLAN_RULES = """- Who drops off or picks up the child at preschool, or who works from home or goes to the office
  ("PAYER lämnar imorgon", "OTHER hämtar på fredag", "PAYER jobbar hemma på tisdag"): set_day_plan,
  never add_event. "Jag" doesn't tell who is speaking: then answer in text, asking who.
- What's for dinner ("vad blir det till middag"), another suggestion ("byt middagen") or a dish for a
  day ("på fredag äter vi tacos"): dinner. "Middagen" is today's when no day was said; don't ask.
  Dinner at a restaurant or with guests is add_event. How to cook something in general is
  answer_question.
"""

SPLIT_RULES = """- Logging a shared cost ("PAYER betalade…", "lägg till utgift…", "i split", "i ekonomin"):
  add_expense. Amounts are Swedish kronor. Spoken thousands come out as "12 000", "12.000" or
  "12,000": all mean twelve thousand. The payer is one of PEOPLE; if the sentence doesn't name
  one, don't guess: answer in text instead.
"""


def system_prompt(name: str, aliases: Sequence[str], people: dict[str, str], offers: Collection[str]) -> str:
    heard = ", ".join(f'"{a}"' for a in aliases)
    split = plan = ""
    if people:
        first, *others = people.values()
        plan = PLAN_RULES.replace("PAYER", first).replace("OTHER", others[0] if others else first)
        plan += SHOP_RULES if "shop" in offers else ""
        names = " or ".join(f"{label} ({pid})" for pid, label in people.items())
        split = SPLIT_RULES.replace("PAYER", next(iter(people.values()))).replace("PEOPLE", names)
    extra = {"TICK_RULES": ("tick", TICK_RULES), "LOOK_UP_RULES": ("look_up", LOOK_UP_RULES),
             "TIMER_RULES": ("timer", TIMER_RULES.replace("REMINDER", REMINDERS if "remind" in offers else NO_REMINDERS)),
             "SCREEN_RULES": ("screen", SCREEN_RULES), "SORT_RULES": ("sort", SORT_RULES), "MUSIC_RULES": ("music", MUSIC_RULES)}
    system = SYSTEM
    for placeholder, (offer, rules) in extra.items():
        system = system.replace(placeholder, rules if offer in offers else "")
    return (system.replace("SPLIT_RULES", split).replace("PLAN_RULES", plan).replace("NAME", name)
            .replace("HEARD_AS", f" (often heard as {heard})" if heard else ""))


def _conversation(context: str, text: str, earlier: Sequence[dict[str, str]]) -> list[dict]:
    """One command, or the question it led to and the answer."""
    turns = [(" ".join(str(turn.get(key) or "").split())[:MAX_TEXT] for key in ("said", "asked")) for turn in earlier[-MAX_EARLIER:]]
    messages = []
    for said, asked in turns:
        if said and asked:
            messages += [{"role": "user", "content": f"Command: {said}"}, {"role": "assistant", "content": asked}]
    last = f"Command: {text}" if not messages else (
        f"{text}\n\n(Said right after your question. If it answers it, do what was asked for with everything said so far, "
        "calling the tools. If it's something else, it's a new command on its own.)")
    messages.append({"role": "user", "content": last})
    messages[0]["content"] = f"{context}\n\n{messages[0]['content']}"
    return messages


class Assistant:
    def __init__(
        self, api_key: str, client: anthropic.Anthropic | None = None, name: str = "ASCA",
        aliases: Sequence[str] = (), people: dict[str, str] | None = None, model: str = MODEL, effort: str = "",
    ) -> None:
        # A stuck request is retried soon, well within the iPad's 60 s wait.
        def fresh() -> anthropic.Anthropic:
            return client or anthropic.Anthropic(api_key=api_key, timeout=10.0, max_retries=2)
        self._fresh_client = fresh
        self._client = fresh()
        self._model = {"model": model, **({"output_config": {"effort": effort}} if effort else {})}
        # The same sentence, the same answer: without this, one command in fifty gets a needless question back.
        # In extra_body since the SDK no longer has it; newer models don't take it.
        self._steady = {"extra_body": {"temperature": 0}} if model == MODEL else {}
        self.name = name
        self._people = dict(people or {})  # Split's person ids -> names; empty turns expenses off
        self._aliases = tuple(aliases)

    def plan(self, text: str, lists: list[dict], calendars: list[dict], zone: ZoneInfo, now: datetime,
             offers: Collection[str] = (), dinners: dict[str, str] | None = None,
             earlier: Sequence[dict[str, str]] = ()) -> Plan:
        """offers: what else the dashboard can do right now, of OFFERS. dinners: the dishes planned, by date.
        earlier: when text answers a question, what was "said" before and what was "asked" back, oldest first."""
        text = " ".join(text.split())[:MAX_TEXT]
        if not text:
            raise AssistantError(f"Säg något efter {self.name}.")
        today = now.date()
        context = {
            "today": f"{WEEKDAYS_SV[today.weekday()]} {today.isoformat()}",
            "time": now.strftime("%H:%M"),
            "yesterday": (today - timedelta(days=1)).isoformat(),
            # Each weekday once: it gets the arithmetic wrong now and then, and with two weeks of days, which Friday.
            "weekdays": {WEEKDAYS_SV[d.weekday()]: d.isoformat() for d in (today + timedelta(days=n) for n in range(1, 8))},
            "lists": [lst["title"] for lst in lists],
            "calendars": [c["name"] for c in calendars],
            **({"planned dinners": dinners} if dinners else {}),  # so that it doesn't ask what's for dinner, or which day
        }
        request = {
            **self._model,
            "max_tokens": 2048,  # room for a recipe
            "system": system_prompt(self.name, self._aliases, self._people, offers),
            "tools": _tools(lists, calendars, self._people, offers),
            "messages": _conversation(json.dumps(context, ensure_ascii=False), text, earlier),
        }
        try:
            try:
                response = self._client.messages.create(**request, **self._steady)
            except anthropic.BadRequestError as exc:
                if not self._steady:
                    raise
                log.warning("Assistant request refused, retrying without %s: %s", self._steady, _why(exc))
                response = self._client.messages.create(**request)
                self._steady = {}  # that was it; don't try it again
            except anthropic.APIConnectionError as exc:
                # The first command after a quiet night tends to fail like this: the server was frozen
                # and its open connections to Anthropic went stale. Start over on new connections.
                log.warning("Assistant request failed, retrying on a new connection: %s", _why(exc))
                self._client = self._fresh_client()
                response = self._client.messages.create(**request, **self._steady)
        except anthropic.APIStatusError as exc:
            why = exc.body.get("error", {}).get("message", "") if isinstance(exc.body, dict) else ""
            log.warning("Assistant request failed (%s, request %s): %s", exc.status_code, exc.request_id, str(why)[:300])
            raise AssistantError("AI-tjänsten svarade inte. Försök igen.") from exc
        except anthropic.APIConnectionError as exc:
            log.warning("Assistant request failed again: %s", _why(exc))
            raise AssistantError("Kunde inte nå AI-tjänsten. Försök igen.") from exc
        if response.stop_reason == "refusal":
            return Plan(reply="Det kan jag inte hjälpa till med.")

        plan = Plan(tokens=(response.usage.input_tokens, response.usage.output_tokens))
        for block in response.content:
            if block.type == "text":
                plan.reply += block.text.strip()
            elif block.type == "tool_use":
                try:
                    plan.actions.append(_action(block.name, dict(block.input), lists, calendars, zone, now, self._people))
                except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError) as exc:
                    log.warning("Ignored an assistant tool call %s: %s", block.name, exc)
        if not plan.actions and not plan.reply:
            plan.reply = "Jag förstod inte riktigt. Försök igen."
        return plan
