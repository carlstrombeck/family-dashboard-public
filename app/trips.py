"""Upcoming trips, from what's already in the calendars.

- Flights: Gmail turns booking emails into events like "Flight to Faro (SK 2847)" in the connected
  account's own calendar; flights entered by hand look like "✈️ Flyg ARN → OSL" or
  "XK6QFS Stockholm - Edinburgh" with the flight number as the location.
- Trains: SJ's "Journey with SJ: Stockholm Centralstation–Göteborg Centralstation".
- By car (or anything else): an all-day event in the trips calendar that spans a few days, such as
  "Kullavik" or "Härön", unless it's clearly something else (the preschool being closed, a sale).

Legs away from home start a trip and the next leg home ends it; legs in between are stops on the way.
An all-day trip that overlaps one found from flights or trains is the same trip.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote

from .gcal import API, normalize_event

MAX_TRIPS = 3
MIN_DAYS = 2  # an all-day event this long or longer can be a trip
MAX_GAP = timedelta(days=30)  # a leg this long after the last one starts a new trip (the way home wasn't in the calendar)

_FLIGHT_TO = re.compile(r"^(?:flight to|flyg till|flug nach|vol pour|vlucht naar)\s+(.+?)\s*\(([A-Z0-9]{2})\s?(\d{1,4})\)\s*$", re.I)
_ARROW = re.compile(r"^\W*(?:flyg|flight|fly|tåg|train)?\s*(.+?)\s*(?:→|->|–>)\s*(.+?)(?:\s*\(.*\))?\s*$", re.I)
_BOOKING = re.compile(r"^[A-Z0-9]{6}\s+(.+?)\s+-\s+(.+?)\s*$")  # "XK6QFS Stockholm - Edinburgh"
_FLIGHT_NO = re.compile(r"^([A-Z0-9]{2})\s?(\d{1,4})$")
_TRAIN = re.compile(r"^(?:journey with sj|resa med sj|sj)\s*:\s*(.+?)\s*[–—-]\s*(.+?)\s*$", re.I)
_STATION = re.compile(r"\s+(?:centralstation|central station|centralen|central|station|c)$", re.I)
# All-day events that span days but aren't trips.
NOT_A_TRIP = re.compile(r"spargris|förskol|stängd|stänger|ledig|sale|jour|fyller|födelsedag|kickoff|julfest|ansvars"
                        r"|ta det lugnt|semester från|vab", re.I)
AIRPORTS = {"ARN": "Stockholm", "BMA": "Stockholm", "NYO": "Stockholm", "GOT": "Göteborg", "MMX": "Malmö",
            "CPH": "Köpenhamn", "OSL": "Oslo", "HEL": "Helsingfors", "LHR": "London", "LGW": "London", "CDG": "Paris",
            "AMS": "Amsterdam", "FRA": "Frankfurt", "MUC": "München", "FAO": "Faro", "LIS": "Lissabon",
            "BCN": "Barcelona", "MAD": "Madrid", "AGP": "Málaga", "NCE": "Nice", "FCO": "Rom", "EDI": "Edinburgh",
            "JFK": "New York", "EWR": "New York", "HKG": "Hongkong", "BKK": "Bangkok", "DXB": "Dubai"}


SAME_PLACE = {"gothenburg": "Göteborg", "copenhagen": "Köpenhamn", "helsinki": "Helsingfors", "lisbon": "Lissabon",
              "rome": "Rom", "munich": "München", "hong kong": "Hongkong"}


def _place(name: str) -> str:
    name = name.strip()
    if not name:
        return name
    name = AIRPORTS.get(name.upper(), _STATION.sub("", name))
    return SAME_PLACE.get(name.casefold(), name)


def parse_leg(event: dict) -> dict | None:
    """One flight or train ride: {"to", "mode", "label", "start", "end"}, or None."""
    if event.get("allDay"):
        return None
    title = (event.get("title") or "").strip()
    location = (event.get("location") or "").strip()
    leg = None
    if match := _FLIGHT_TO.match(title):
        leg = {"from": location.split(" ")[0] if location else "", "to": _place(match[1]), "mode": "flight",
               "label": f"{match[2].upper()} {match[3]}"}
    elif match := _TRAIN.match(title):
        leg = {"from": _place(match[1]), "to": _place(match[2]), "mode": "train", "label": "SJ"}
    elif (match := _BOOKING.match(title)) and (number := _FLIGHT_NO.match(location)):
        leg = {"from": _place(match[1]), "to": _place(match[2]), "mode": "flight", "label": f"{number[1]} {number[2]}"}
    elif (match := _ARROW.match(title)) and ("✈" in title or "flyg" in title.lower() or "flight" in title.lower()):
        leg = {"from": _place(match[1]), "to": _place(match[2]), "mode": "flight", "label": ""}
    elif (match := _ARROW.match(title)) and ("🚆" in title or "tåg" in title.lower() or "train" in title.lower()):
        leg = {"from": _place(match[1]), "to": _place(match[2]), "mode": "train", "label": ""}
    if leg is None:
        return None
    return {**leg, "start": event["start"], "end": event["end"]}


def _fetch(session, calendar_id: str, now: datetime, days: int, gmail_only: bool) -> list[dict]:
    params = {
        "timeMin": (now - timedelta(days=30)).isoformat(),
        "timeMax": (now + timedelta(days=days)).isoformat(),
        "singleEvents": "true", "orderBy": "startTime", "maxResults": 250,
    }
    if gmail_only:
        params["eventTypes"] = "fromGmail"
    resp = session.get(f"{API}/calendars/{quote(calendar_id, safe='')}/events", params=params, timeout=15)
    resp.raise_for_status()
    return [e for e in (normalize_event(e, calendar_id) for e in resp.json().get("items", [])) if e]


def fetch_events(session, trips_calendar: str | None, now: datetime, days: int = 365) -> list[dict]:
    """The connected account's Gmail-made events (flights), and everything in the trips calendar."""
    events = _fetch(session, "primary", now, days, gmail_only=True)
    if trips_calendar:
        events += _fetch(session, trips_calendar, now, days, gmail_only=False)
    return events


def _same(a: str, b: str) -> bool:
    a, b = _place(a).casefold(), _place(b).casefold()
    return bool(a and b) and (a in b or b in a)


def _day(value: str) -> date:
    return date.fromisoformat(value[:10])


def group_trips(events: list[dict], home: str, now: datetime) -> list[dict]:
    """Trips that haven't ended yet, soonest first: {"destination", "start", "end" (None if nothing home is
    booked yet), "modes", "flights"}."""
    home = home.casefold()

    def is_home(place: str) -> bool:
        return bool(home) and home in place.casefold()

    legs, seen = [], set()
    for leg in (parse_leg(e) for e in events):
        if leg and (key := (leg["start"], leg["to"].casefold())) not in seen:  # same flight in two calendars
            seen.add(key)
            legs.append(leg)

    trips: list[dict] = []
    current: dict | None = None
    last = None
    for leg in sorted(legs, key=lambda l: datetime.fromisoformat(l["start"])):
        when = datetime.fromisoformat(leg["start"])
        # Leaving from somewhere this trip never went: the way home wasn't in the calendar.
        elsewhere = leg["from"] and not any(_same(leg["from"], s) for s in current["stops"]) if current else False
        if current is not None and (when - last > MAX_GAP or elsewhere):
            if when - last <= MAX_GAP:  # back by the day before, at the latest
                current["end"] = (when - timedelta(days=1)).isoformat()
            trips.append(current)
            current = None
        last = when
        if not is_home(leg["to"]):
            if current is None:
                current = {"start": leg["start"], "end": None, "stops": [], "modes": [], "flights": []}
            current["stops"].append(leg["to"])
        elif current is None:
            continue  # a ride home without a ride out we know of
        current["modes"].append(leg["mode"])
        if leg["label"] and leg["mode"] == "flight":
            current["flights"].append(leg["label"])
        if is_home(leg["to"]):
            current["end"] = leg["end"]
            trips.append(current)
            current = None
    if current is not None:
        trips.append(current)
    for trip in trips:
        trip["destination"] = " → ".join(dict.fromkeys(trip["stops"]))

    # Days away by car (or however): long all-day events that no flight or train trip already covers.
    for event in events:
        if not event.get("allDay") or NOT_A_TRIP.search(event.get("title") or ""):
            continue
        first, after = _day(event["start"]), _day(event["end"])  # all-day ends are exclusive
        if (after - first).days < MIN_DAYS:
            continue
        overlaps = any(_day(t["start"]) < after and first <= _day(t["end"] or t["start"]) for t in trips)
        if not overlaps:
            trips.append({"destination": (event.get("title") or "").strip(), "start": event["start"],
                          "end": (after - timedelta(days=1)).isoformat(), "stops": [], "modes": ["away"], "flights": []})

    today = now.date()
    # A trip with no way home counts until a month after it started.
    upcoming = [t for t in trips if (_day(t["end"]) >= today if t["end"] else _day(t["start"]) >= today - MAX_GAP)]
    upcoming.sort(key=lambda t: _day(t["start"]))
    for trip in upcoming:
        trip["modes"] = list(dict.fromkeys(trip["modes"]))
    return upcoming[:MAX_TRIPS]


def away_for_dinner(trips: list[dict], day: date) -> bool:
    """Not home at 18:00 that day. Days away without times count whole; a trip with no way home, a week."""
    evening = datetime.combine(day, time(18))

    def moment(value: str, whole_day: time) -> datetime:
        if "T" not in value or value[11:19] == "00:00:00":  # a date, or midnight standing in for one
            return datetime.combine(date.fromisoformat(value[:10]), whole_day)
        return datetime.fromisoformat(value).replace(tzinfo=None)  # local time where the leg is

    for trip in trips:
        start = moment(trip["start"], time(0))
        end = moment(trip["end"], time(23, 59)) if trip["end"] else start + timedelta(days=7)
        if start <= evening < end:
            return True
    return False
