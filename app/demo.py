"""Sample data for DEMO_MODE, so the dashboard can be tried on the iPad before connecting Google."""

from __future__ import annotations

import threading
import uuid
from datetime import date, datetime, time, timedelta, timezone

from .words import meant, same_thing

CALENDARS = [
    {"id": "family", "name": "Family", "color": "#f28b82", "writable": True},
    {"id": "kids", "name": "Kids", "color": "#81c995", "writable": True},
    {"id": "work", "name": "Work", "color": "#8ab4f8", "writable": True},
    {"id": "holidays", "name": "Holidays", "color": "#c58af9", "writable": False},
]

# (day offset, start, end, title, calendar, location); start None = all-day.
_EVENTS = [
    (0, None, None, "Recycling day", "family", ""),
    (0, (7, 45), (8, 15), "Preschool drop-off", "kids", ""),
    (0, (9, 0), (10, 0), "Stand-up", "work", ""),
    (0, (17, 30), (18, 30), "Football practice", "kids", "Sports hall"),
    (0, (19, 0), (20, 0), "Dinner with grandparents", "family", ""),
    (1, (8, 30), (9, 0), "Dentist", "family", "Health centre"),
    (1, (16, 0), (16, 45), "Swimming lesson", "kids", "Swimming pool"),
    (2, None, None, "Weekend trip", "family", ""),
    (2, (10, 0), (12, 0), "Birthday party", "kids", "Play centre"),
    (3, None, None, "Weekend trip", "family", ""),
    (4, (18, 0), (19, 30), "Parents' meeting", "kids", "Preschool"),
    (5, (12, 0), (13, 0), "Lunch with Sara", "work", ""),
    (6, None, None, "Name day", "holidays", ""),
]

_lock = threading.Lock()
_lists: list[dict] = []
_added: list[dict] = []  # events added from the dashboard in demo mode


def _reset_lists() -> None:
    def items(*texts: str, checked: int = 0) -> list[dict]:
        return [
            {"id": uuid.uuid4().hex, "text": t, "checked": i >= len(texts) - checked, "indented": False}
            for i, t in enumerate(texts)
        ]

    _lists[:] = [
        {
            "id": "demo-shopping",
            "title": "Shopping",
            "items": items("Milk", "Bread", "Bananas", "Coffee", "Oat yoghurt", "Dish soap", "Eggs", checked=1),
        },
        {
            "id": "demo-todo",
            "title": "To-do",
            "items": items("Book dentist for the kids", "Return library books", "Pay preschool fee",
                           "Fix the bike light", checked=1),
        },
    ]


_reset_lists()


def calendar(time_min: datetime, time_max: datetime) -> dict:
    tz = time_min.tzinfo or timezone.utc
    first_day: date = time_min.astimezone(tz).date()
    events = []
    for offset, start, end, title, cal, location in _EVENTS:
        day = first_day + timedelta(days=offset)
        if start is None:
            begin, finish = day.isoformat(), (day + timedelta(days=1)).isoformat()
        else:
            begin = datetime.combine(day, time(*start), tz).isoformat()
            finish = datetime.combine(day, time(*end), tz).isoformat()
        events.append({
            "id": f"{cal}/{offset}-{title}", "title": title, "start": begin, "end": finish,
            "allDay": start is None, "location": location, "calendar": cal,
        })
    with _lock:
        events.extend(dict(e) for e in _added)
    return {"calendars": CALENDARS, "events": events, "errors": [], "canAdd": True}


def add_event(calendar_id: str, body: dict) -> dict:
    start, end = body["start"], body["end"]
    event = {
        "id": f"{calendar_id}/{uuid.uuid4().hex}", "title": body["summary"],
        "start": start.get("date") or start.get("dateTime"), "end": end.get("date") or end.get("dateTime"),
        "allDay": "date" in start, "location": body.get("location", ""), "calendar": calendar_id,
    }
    event["eventId"] = event["id"].split("/", 1)[1]
    with _lock:
        _added.append(event)
    return dict(event)


def delete_event(calendar_id: str, event_id: str) -> None:
    with _lock:
        for event in _added:
            if event["calendar"] == calendar_id and event["eventId"] == event_id:
                _added.remove(event)
                return
    raise KeyError(event_id)


def lists() -> list[dict]:
    with _lock:
        return [dict(lst, items=[dict(i) for i in lst["items"]]) for lst in _lists]


def _get(list_id: str) -> dict:
    for lst in _lists:
        if lst["id"] == list_id:
            return lst
    raise KeyError(list_id)


def set_checked(list_id: str, item_id: str, checked: bool) -> dict:
    with _lock:
        lst = _get(list_id)
        for item in lst["items"]:
            if item["id"] == item_id:
                item["checked"] = checked
                return dict(lst, items=[dict(i) for i in lst["items"]])
    raise KeyError(item_id)


def move_item(list_id: str, item_id: str, after_id: str | None) -> dict:
    with _lock:
        lst = _get(list_id)
        items = lst["items"]
        ids = [i["id"] for i in items]
        if item_id not in ids or (after_id is not None and after_id not in ids):
            raise KeyError(item_id)
        if after_id != item_id:
            item = items.pop(ids.index(item_id))
            index = [i["id"] for i in items].index(after_id) + 1 if after_id else 0
            items.insert(index, item)
        return dict(lst, items=[dict(i) for i in items])


def order_items(list_id: str, order) -> tuple[dict, list[str]]:
    with _lock:
        lst = _get(list_id)
        left = [i for i in lst["items"] if not i["checked"]]
        ids = [i["id"] for i in left]
        wanted = [left[n] for n in order([i["text"] for i in left])] if callable(order) else sorted(
            left, key=lambda i: order.index(i["id"]) if i["id"] in order else len(order))
        lst["items"] = wanted + [i for i in lst["items"] if i["checked"]]
        return dict(lst, items=[dict(i) for i in lst["items"]]), ids


def add_items(list_id: str, texts: list[str]) -> tuple[dict, list[dict]]:
    """The same rules as in gkeep.py."""
    with _lock:
        lst = _get(list_id)
        added = []
        for text in texts:
            same = [i for i in lst["items"] if same_thing(i["text"], text)]
            item = next((i for i in same if not i["checked"]), same[0] if same else None)
            was = None if item is None else "ticked" if item["checked"] else "open"
            if was != "open":
                if item:
                    lst["items"].remove(item)
                item = {"id": uuid.uuid4().hex, "text": text, "indented": False, **(item or {}), "checked": False}
                lst["items"].insert(len([i for i in lst["items"] if not i["checked"]]), item)
            added.append({"id": item["id"], "text": item["text"], "was": was})
        return dict(lst, items=[dict(i) for i in lst["items"]]), added


def tick_off(list_id: str, names: list[str]) -> tuple[dict, list[dict], list[str]]:
    with _lock:
        lst = _get(list_id)
        ticked, missing = [], []
        for name in names:
            left = [i for i in lst["items"] if not i["checked"]]
            index = meant(name, [i["text"] for i in left])
            if index is None:
                missing.append(name)
            else:
                left[index]["checked"] = True
                ticked.append({"id": left[index]["id"], "text": left[index]["text"]})
        return dict(lst, items=[dict(i) for i in lst["items"]]), ticked, missing


def delete_item(list_id: str, item_id: str) -> dict:
    with _lock:
        lst = _get(list_id)
        before = len(lst["items"])
        lst["items"] = [i for i in lst["items"] if i["id"] != item_id]
        if len(lst["items"]) == before:
            raise KeyError(item_id)
        return dict(lst, items=[dict(i) for i in lst["items"]])


def take_back(list_id: str, delete: list[str] = (), tick: list[str] = (), untick: list[str] = ()) -> dict:
    with _lock:
        lst = _get(list_id)
        lst["items"] = [i for i in lst["items"] if i["id"] not in delete]
        for item in lst["items"]:
            if item["id"] in (*tick, *untick):
                item["checked"] = item["id"] in tick
        return dict(lst, items=[dict(i) for i in lst["items"]])


# Split expenses logged by voice in demo mode.
_expenses: dict[int, dict] = {}


def add_split_expense(fields: dict) -> int:
    with _lock:
        entry_id = max(_expenses, default=0) + 1
        _expenses[entry_id] = dict(fields)
        return entry_id


def delete_split_expense(entry_id: int) -> bool:
    with _lock:
        return _expenses.pop(entry_id, None) is not None


# Weather code, highest and lowest temperature, chance of rain in the middle of the day and wind, from today on.
WEEK = [(2, 15.2, 7.9, 10, 4.1), (61, 12.6, 6.3, 70, 11.3), (3, 9.4, 4.8, 20, 5.2), (71, 1.2, -3.6, 60, 6.0),
        (0, -1.4, -8.2, 0, 2.1), (80, 4.9, 0.6, 50, 7.4), (1, 7.7, 2.2, 5, 3.0), (45, 6.1, 1.9, 10, 1.2)]


def weather() -> dict:
    now = datetime.now()
    days, hours = [], []
    for n, (code, highest, lowest, rain_chance, wind) in enumerate(WEEK):
        day = (now + timedelta(days=n)).date().isoformat()
        days.append({"date": day, "code": code, "max": highest, "min": lowest, "rainChance": rain_chance,
                     "rain": rain_chance / 20, "wind": wind})
        for hour in range(24):
            midday = 11 <= hour <= 15
            hours.append({"time": f"{day}T{hour:02d}:00", "code": code if midday or rain_chance < 30 else 3,
                          "temp": round(highest - (highest - lowest) * abs(hour - 14) / 14, 1),
                          "rainChance": rain_chance if midday else 10, "isDay": 7 <= hour <= 19,
                          "feels": round(highest - (highest - lowest) * abs(hour - 14) / 14 - wind / 2, 1),
                          "rain": rain_chance / 100 if midday and rain_chance >= 50 else 0, "uv": 3.4 if midday and code < 2 else 0.6})
    return {"place": "Stockholm", "now": {"temp": 13.4, "code": 2, "isDay": 7 <= now.hour <= 19}, "days": days, "hours": hours}


_waiting = [
    {"id": 1, "type": "expense", "date": "2026-12-03", "description": "ICA Maxi", "amount": 84_250,
     "paid_by": "alex", "paid_to": None, "category": "food", "reviewer": None, "added_by": "alex"},
    {"id": 2, "type": "settlement", "date": "2026-12-04", "description": "Swish", "amount": 50_000,
     "paid_by": "sam", "paid_to": "alex", "category": None, "reviewer": "alex", "added_by": "sam"},
]


def split_review() -> dict:
    with _lock:
        return {"entries": [dict(e) for e in _waiting]}


def split_decide(entry_id: int, person: str) -> None:
    with _lock:
        entry = next((e for e in _waiting if e["id"] == entry_id), None)
        if entry is None:
            raise KeyError(entry_id)
        if entry["reviewer"] not in (None, person):
            raise PermissionError(entry_id)
        _waiting.remove(entry)


def accounts() -> dict:
    return {"items": [
        {"name": "Split", "value": 1240.5, "unit": "SEK", "decimals": 2, "debtor": "Sam", "creditor": "Alex",
         "toReview": len(_waiting), "reviewers": []},
        {"name": "EuroBonus", "value": 146553, "unit": "points", "detail": "Silver", "updated": date.today().isoformat()},
    ]}


def trips() -> dict:
    today = date.today()
    at = lambda days, hh, mm: datetime.combine(today + timedelta(days=days), time(hh, mm)).astimezone().isoformat()
    return {"trips": [
        {"destination": "Göteborg", "start": at(1, 14, 35), "end": at(8, 17, 10), "stops": ["Göteborg"],
         "modes": ["flight"], "flights": ["SK 161", "SK 158"]},
        {"destination": "Faro", "start": at(10, 6, 10), "end": at(17, 16, 0), "stops": ["Faro"],
         "modes": ["flight"], "flights": ["SK 2847", "SK 2848"]},
        {"destination": "Kullavik", "start": (today + timedelta(days=24)).isoformat(),
         "end": (today + timedelta(days=26)).isoformat(), "stops": [], "modes": ["away"], "flights": []},
    ]}


def dinners(days: list[date], recent: list[str], wish: str = "") -> dict[str, dict]:
    dishes = [("Köttbullar med potatismos", 30, ["Blandfärs, 500 g", "Potatis, 1 kg", "Grädde, 3 dl", "Lingonsylt"]),
              ("Ugnsbakad lax med dillsås", 35, ["Laxfilé, 600 g", "Dill, 1 kruka", "Crème fraiche, 2 dl", "Potatis, 800 g"]),
              ("Tacos", 25, ["Nötfärs, 500 g", "Tortillabröd, 8 st", "Tomater, 4 st", "Gurka", "Riven ost, 150 g"]),
              ("Krämig tomatsoppa med ostmackor", 25, ["Krossade tomater, 800 g", "Lök", "Grädde, 2 dl", "Bröd", "Ost"]),
              ("Kyckling i ugn med rotfrukter", 60, ["Kycklinglår, 1 kg", "Morötter, 4 st", "Palsternacka, 2 st"]),
              ("Pannkakor med blåbär", 30, ["Ägg, 4 st", "Mjölk, 6 dl", "Vetemjöl, 3 dl", "Blåbär, 300 g"])]
    fresh = [d for d in dishes if d[0] not in recent] or dishes
    made = {}
    for n, day in enumerate(days):
        title, minutes, ingredients = fresh[n % len(fresh)]
        made[day.isoformat()] = {"title": wish or title, "minutes": minutes, "ingredients": ingredients,
                                 "steps": ["Förbered ingredienserna.", "Laga maten.", "Servera."]}
    return made


def _music(kind: str, n: int, title: str, by: str = "") -> dict:
    return {"kind": kind, "uri": f"spotify:{kind}:demo{n}", "album": "", "title": title, "by": by, "image": ""}


SPEAKERS = [{"id": "kitchen", "name": "Köket", "type": "Speaker", "active": True, "volume": 40},
            {"id": "living", "name": "Vardagsrummet", "type": "Speaker", "active": False, "volume": 25}]


def spotify_search(query: str) -> dict[str, list[dict]]:
    name = query[:1].upper() + query[1:]
    return {"playlist": [_music("playlist", 1, name, "Demo"), _music("playlist", 2, f"{name} – the best of", "Demo")],
            "track": [_music("track", 3, f"A song about {query}", "The Demos")],
            "artist": [_music("artist", 4, "The Demos")], "album": [_music("album", 5, f"{name}, vol. 1", "The Demos")]}


def spotify() -> dict:
    return {"playing": True, "progress": 74_000,
            "item": {"title": "Here Comes the Sun", "artist": "The Beatles", "image": None, "duration": 185_000, "url": None},
            "device": {"name": "Köket", "type": "Speaker", "volume": 40}}
