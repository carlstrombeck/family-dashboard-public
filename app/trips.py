"""Upcoming trips, from the flights Gmail puts in the calendar by itself.

Gmail reads booking emails and adds events like "Flight to Faro (SK 2847)" to the connected
account's primary calendar. A trip starts with a flight away from home and ends with the next
flight home; flights in between are stops on the way.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from .gcal import API, normalize_event

# Gmail writes the title in the account's language.
_FLIGHT = re.compile(r"^(?:flight to|flyg till|flug nach|vol pour|vlucht naar)\s+(.+?)\s*\(([A-Z0-9]{2})\s?(\d{1,4})\)\s*$",
                     re.IGNORECASE)
MAX_TRIPS = 3


def parse_flight(event: dict) -> dict | None:
    match = _FLIGHT.match((event.get("title") or "").strip())
    if not match or event.get("allDay"):
        return None
    to, airline, number = match.groups()
    return {"to": to.strip(), "flight": f"{airline.upper()} {number}", "from": event.get("location", ""),
            "start": event["start"], "end": event["end"]}


def fetch_flights(session, now: datetime, days: int = 365) -> list[dict]:
    """Flights from 30 days back (to catch a trip that's on now) to `days` ahead."""
    resp = session.get(
        f"{API}/calendars/primary/events",
        params={
            "timeMin": (now - timedelta(days=30)).isoformat(),
            "timeMax": (now + timedelta(days=days)).isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "eventTypes": "fromGmail",
            "maxResults": 250,
        },
        timeout=15,
    )
    resp.raise_for_status()
    events = (normalize_event(e, "primary") for e in resp.json().get("items", []))
    return [f for f in (parse_flight(e) for e in events if e) if f]


def group_trips(flights: list[dict], home: str, now: datetime) -> list[dict]:
    """Trips that haven't ended yet, soonest first: destination, start, end (None if no flight home is
    booked yet), the stops on the way and the flight numbers."""
    home = home.casefold()

    def is_home(place: str) -> bool:
        return bool(home) and home in place.casefold()

    trips: list[dict] = []
    current: dict | None = None
    for flight in sorted(flights, key=lambda f: f["start"]):
        if not is_home(flight["to"]):
            if current is None:
                current = {"start": flight["start"], "end": None, "stops": [], "flights": []}
            current["stops"].append(flight["to"])
            current["flights"].append(flight["flight"])
        elif current is not None:
            current["flights"].append(flight["flight"])
            current["end"] = flight["end"]
            trips.append(current)
            current = None
    if current is not None:
        trips.append(current)
    upcoming = [t for t in trips if t["end"] is None or datetime.fromisoformat(t["end"]) >= now]
    for trip in upcoming:
        trip["destination"] = " → ".join(dict.fromkeys(trip["stops"]))
    return upcoming[:MAX_TRIPS]
