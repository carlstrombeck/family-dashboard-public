from datetime import datetime, timezone

from app import trips


def flight(title, start, end, location="Stockholm ARN"):
    return {"title": title, "start": start, "end": end, "allDay": False, "location": location}


EVENTS = [
    flight("Flight to Gothenburg (SK 161)", "2026-12-25T14:35:00+01:00", "2026-12-25T15:35:00+01:00"),
    flight("Flight to Stockholm (SK 158)", "2027-01-01T16:10:00+01:00", "2027-01-01T17:10:00+01:00", "Gothenburg GOT"),
    flight("Flight to Faro (SK 2847)", "2027-01-03T06:10:00+01:00", "2027-01-03T10:45:00+01:00"),
    flight("Flight to Stockholm (SK 2848)", "2027-01-10T11:35:00+01:00", "2027-01-10T16:00:00+01:00", "Faro FAO"),
    flight("Flyg till Lissabon (TP 789)", "2027-03-01T08:00:00+01:00", "2027-03-01T12:00:00+01:00"),
    {"title": "Djurgårdens IF – Frölunda HC", "start": "2027-02-02T19:00:00+01:00", "end": "x", "allDay": False, "location": ""},
]


def test_flights_out_and_home_make_trips():
    flights = [f for f in (trips.parse_flight(e) for e in EVENTS) if f]
    assert [f["flight"] for f in flights] == ["SK 161", "SK 158", "SK 2847", "SK 2848", "TP 789"]
    now = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
    found = trips.group_trips(flights, "Stockholm", now)
    assert [(t["destination"], t["start"][:10], (t["end"] or "")[:10], t["flights"]) for t in found] == [
        ("Gothenburg", "2026-12-25", "2027-01-01", ["SK 161", "SK 158"]),
        ("Faro", "2027-01-03", "2027-01-10", ["SK 2847", "SK 2848"]),
        ("Lissabon", "2027-03-01", "", ["TP 789"]),  # no flight home booked yet
    ]


def test_a_trip_that_is_on_now_stays_and_one_that_ended_goes():
    flights = [trips.parse_flight(e) for e in EVENTS[:4]]
    during = trips.group_trips(flights, "Stockholm", datetime(2026, 12, 28, tzinfo=timezone.utc))
    assert [t["destination"] for t in during] == ["Gothenburg", "Faro"]
    after = trips.group_trips(flights, "Stockholm", datetime(2027, 1, 2, tzinfo=timezone.utc))
    assert [t["destination"] for t in after] == ["Faro"]


def test_stops_on_the_way():
    flights = [trips.parse_flight(e) for e in [
        flight("Flight to Copenhagen (SK 1415)", "2027-05-01T08:00:00+02:00", "2027-05-01T09:10:00+02:00"),
        flight("Flight to Nice (SK 4567)", "2027-05-03T08:00:00+02:00", "2027-05-03T11:00:00+02:00", "Copenhagen CPH"),
        flight("Flight to Stockholm (SK 4568)", "2027-05-08T12:00:00+02:00", "2027-05-08T15:00:00+02:00", "Nice NCE"),
    ]]
    trip, = trips.group_trips(flights, "Stockholm", datetime(2027, 4, 1, tzinfo=timezone.utc))
    assert trip["destination"] == "Copenhagen → Nice" and len(trip["flights"]) == 3
