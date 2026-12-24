from datetime import datetime, timezone

from app import trips


def ev(title, start, end, location="", all_day=False):
    return {"title": title, "start": start, "end": end, "allDay": all_day, "location": location}


NOW = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
GMAIL = [
    ev("Flight to Gothenburg (SK 161)", "2026-12-25T14:35:00+01:00", "2026-12-25T15:35:00+01:00", "Stockholm ARN"),
    ev("Flight to Stockholm (SK 158)", "2027-01-01T16:10:00+01:00", "2027-01-01T17:10:00+01:00", "Gothenburg GOT"),
    ev("Flight to Faro (SK 2847)", "2027-01-03T06:10:00+01:00", "2027-01-03T10:45:00+01:00", "Stockholm ARN"),
    ev("Flight to Stockholm (SK 2848)", "2027-01-10T11:35:00+01:00", "2027-01-10T16:00:00+01:00", "Faro FAO"),
]


def summary(found):
    return [(t["destination"], t["start"][:10], (t["end"] or "")[:10], t["modes"], t["flights"]) for t in found]


def test_flights_from_gmail_make_trips_and_the_overlapping_all_day_event_is_the_same_trip():
    asca = [ev("Gbg", "2026-12-25", "2027-01-02", all_day=True),
            ev("Spargrisen stängd", "2026-12-21", "2027-01-09", all_day=True),
            ev("Djurgårdens IF – Frölunda HC", "2027-02-02T19:00:00+01:00", "2027-02-02T21:30:00+01:00")]
    assert summary(trips.group_trips(GMAIL + asca, "Stockholm", NOW)) == [
        ("Göteborg", "2026-12-25", "2027-01-01", ["flight"], ["SK 161", "SK 158"]),
        ("Faro", "2027-01-03", "2027-01-10", ["flight"], ["SK 2847", "SK 2848"]),
    ]


def test_trains_other_flight_formats_and_car_trips():
    asca = [
        ev("Journey with SJ: Stockholm Centralstation–Göteborg Centralstation", "2027-06-09T10:13:00+02:00",
           "2027-06-09T13:42:00+02:00", "Stockholm Centralstation"),
        ev("Journey with SJ: Göteborg Centralstation–Stockholm Centralstation", "2027-06-21T08:17:00+02:00",
           "2027-06-21T12:16:00+02:00", "Göteborg Centralstation"),
        ev("✈️ Flyg ARN → OSL (Norwegian)", "2027-03-08T09:10:00+01:00", "2027-03-08T10:10:00+01:00"),
        ev("✈️ Flyg OSL → ARN (Norwegian)", "2027-03-09T16:30:00+01:00", "2027-03-09T17:30:00+01:00"),
        ev("XK6QFS Stockholm - Edinburgh", "2027-04-25T13:20:00+02:00", "2027-04-25T15:40:00+02:00", "SK2541"),
        ev("Kullavik", "2027-02-12", "2027-02-15", all_day=True),        # three days away by car
        ev("Kullavik", "2027-02-20", "2027-02-21", all_day=True),        # one day: not a trip
        ev("Bread & Boxers Sample Sale", "2027-02-22", "2027-02-25", all_day=True),
        ev("Mamma fyller år!", "2027-04-17", "2027-04-19", all_day=True),
    ]
    found = trips.group_trips(asca, "Stockholm", NOW)
    assert summary(found) == [
        ("Kullavik", "2027-02-12", "2027-02-14", ["away"], []),
        ("Oslo", "2027-03-08", "2027-03-09", ["flight"], []),
        ("Edinburgh", "2027-04-25", "", ["flight"], ["SK 2541"]),  # no way home booked yet
    ]
    by_train = trips.group_trips(asca, "Stockholm", datetime(2027, 6, 1, tzinfo=timezone.utc))
    assert summary(by_train)[0] == ("Göteborg", "2027-06-09", "2027-06-21", ["train"], [])


def test_same_flight_in_two_calendars_counts_once_and_ended_trips_go():
    twice = GMAIL[:2] + [dict(GMAIL[0])]
    assert len(trips.group_trips(twice, "Stockholm", NOW)[0]["flights"]) == 2
    assert summary(trips.group_trips(GMAIL, "Stockholm", datetime(2027, 1, 2, tzinfo=timezone.utc)))[0][0] == "Faro"


def test_leaving_from_somewhere_else_means_the_way_home_was_not_booked_here():
    legs = [ev("XK6QFS Stockholm - Edinburgh", "2027-06-25T13:20:00+02:00", "2027-06-25T15:40:00+02:00", "SK2541"),
            ev("Y75Z2F Gothenburg - Nice", "2027-07-13T08:15:00+02:00", "2027-07-13T11:00:00+02:00", "SK1885"),
            ev("X9OHGQ Nice - Stockholm", "2027-07-23T09:55:00+02:00", "2027-07-23T12:55:00+02:00", "SK1830")]
    assert [t["destination"] for t in trips.group_trips(legs, "Stockholm", NOW)] == ["Edinburgh", "Nice"]
