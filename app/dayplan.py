"""Who drops off, who picks up, and who works where, day by day: a small calendar of its own.

One value in the store, {"days": {"2027-01-11": {"drop": "alex", "pickup": "sam", "work": {"alex": "home"}}}}.
A day with nothing chosen can show what was chosen on the same weekday last time ("usual"), as a hint only.
"""

from __future__ import annotations

import threading
from datetime import date, timedelta

from .store import Store

KEY = "day_plan"
PLACES = ("home", "office", "off")
NOBODY = "none"
KEEP_DAYS = 35  # how far back "usual" can look
MAX_DAYS = 28


def easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(year, f // 31, f % 31 + 1)


def is_free(day: date) -> bool:
    """Weekends, Swedish public holidays, and the eves everyone has off."""
    if day.weekday() >= 5 or (day.month, day.day) in {(1, 1), (1, 6), (5, 1), (6, 6), (12, 24), (12, 25), (12, 26), (12, 31)}:
        return True
    if (day - easter(day.year)).days in (-2, 1, 39):  # Good Friday, Easter Monday, Ascension Day
        return True
    return day.month == 6 and day.weekday() == 4 and 19 <= day.day <= 25  # Midsummer's Eve


class DayPlan:
    def __init__(self, store: Store, people: tuple[tuple[str, str], ...]) -> None:
        self._store = store
        self._lock = threading.Lock()
        self.people = people

    def _days(self) -> dict[str, dict]:
        return dict((self._store.get(KEY) or {}).get("days", {}))

    def days(self, first: date, count: int) -> list[dict]:
        saved = self._days()
        result = []
        for n in range(max(1, min(count, MAX_DAYS))):
            day = first + timedelta(days=n)
            free = is_free(day)
            usual = {}
            if not free:
                for weeks in range(1, KEEP_DAYS // 7 + 1):
                    before = day - timedelta(weeks=weeks)
                    if saved.get(before.isoformat()) and not is_free(before):
                        usual = saved[before.isoformat()]
                        break
            result.append({"date": day.isoformat(), "free": free, **self._shape(saved.get(day.isoformat())),
                           "usual": self._shape(usual)})
        return result

    @staticmethod
    def _shape(entry: dict | None) -> dict:
        entry = entry or {}
        return {"drop": entry.get("drop"), "pickup": entry.get("pickup"), "work": dict(entry.get("work") or {})}

    def check(self, field: str, value: str | None) -> None:
        ids = {pid for pid, _ in self.people}
        if field in ("drop", "pickup"):
            allowed = ids | {NOBODY}
        elif field.startswith("work:") and field[5:] in ids:
            allowed = set(PLACES)
        else:
            raise ValueError(f"unknown field {field}")
        if value is not None and value not in allowed:
            raise ValueError(f"unknown value {value}")

    def set(self, day: date, changes: dict[str, str | None]) -> dict[str, str | None]:
        """Set some of a day's choices (None clears one); returns what they were before."""
        for field, value in changes.items():
            self.check(field, value)
        with self._lock:
            days = self._days()
            entry = self._shape(days.get(day.isoformat()))
            before = {}
            for field, value in changes.items():
                target, key = (entry["work"], field[5:]) if field.startswith("work:") else (entry, field)
                before[field] = target.get(key)
                if value is None:
                    target.pop(key, None)
                else:
                    target[key] = value
            oldest = (day.today() - timedelta(days=KEEP_DAYS)).isoformat()
            days = {k: v for k, v in days.items() if k >= oldest}
            days[day.isoformat()] = {k: v for k, v in entry.items() if v}
            self._store.set(KEY, {"days": {k: v for k, v in days.items() if v}})
        return before
