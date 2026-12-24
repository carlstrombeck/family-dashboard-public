"""What the voice can do besides adding things: tick off, look up, timers and the tiles."""

import json
from datetime import datetime, timedelta

import pytest

from app import assistant, demo, main
from app.assistant import OFFERS, _tools, system_prompt
from tests.test_assistant import PEOPLE, STOCKHOLM, app_with, tool

EVERYTHING = ["tick", "look_up", "timer", "screen", "sort", "shop", "remind"]


@pytest.fixture(autouse=True)
def fresh_demo():
    demo._reset_lists()


def ask(c, text="…", can=EVERYTHING):
    return c.post("/api/assistant", json={"text": text, "can": can}).json()


def logged(c):
    return c.get("/api/voice/log").json()["entries"][0]


def today():
    return datetime.now(STOCKHOLM).date()


def test_a_page_is_only_offered_what_it_can_do():
    c, fake = app_with(tool("undo_last"))
    new = {"tick_list_items", "read_list", "show_day", "find_event", "timer", "remind", "arrange_screen", "sort_list", "add_dinner_ingredients"}
    names = lambda: {t["name"] for t in fake.requests[-1]["tools"]}  # noqa: E731
    c.post("/api/assistant", json={"text": "…"})  # a page from before these existed, until it reloads
    assert not names() & new and "arrange_screen" not in fake.requests[-1]["system"]
    ask(c, can=["timer", "nonsense"])
    assert names() & new == {"timer"} and "A reminder at a time" in fake.requests[-1]["system"]
    ask(c)
    system = fake.requests[-1]["system"]
    assert names() >= new and "_RULES" not in system and "REMIND" not in system and "påminn oss" in system


def test_no_command_depends_on_how_many_lists_and_calendars_there_are():
    """The API compiles strict tools to a grammar and turns down the whole request when it's too large."""
    tools = _tools([{"id": "1", "title": "Inköp"}], [{"id": "f", "name": "Familj"}], PEOPLE, OFFERS)
    assert not any("strict" in t for t in tools)
    for t in tools:
        schema = t["input_schema"]
        assert schema["required"] == list(schema["properties"]) and schema["additionalProperties"] is False
    assert "_RULES" not in system_prompt("ASCA", (), PEOPLE, OFFERS) and "_RULES" not in system_prompt("ASCA", (), {}, ())


def test_ticking_off_and_undoing_it():
    c, _ = app_with(tool("tick_list_items", list="Shopping", items=["bananas", "caviar"]))
    result = ask(c, "vi har köpt bananer och kaviar")
    assert result["done"] == [{"type": "list_ticked", "list": "Shopping", "items": ["Bananas"], "missing": ["caviar"]}]
    assert result["touched"] == ["list_items"] and result["undoable"]
    bananas = lambda: next(i for i in c.get("/api/lists").json()["lists"][0]["items"] if i["text"] == "Bananas")  # noqa: E731
    assert bananas()["checked"]
    assert c.post(f"/api/voice/log/{result['log_id']}/undo").json()["what"] == "bockningen av Bananas i Shopping"
    assert not bananas()["checked"]


def test_ticking_off_what_is_not_there():
    c, _ = app_with(tool("tick_list_items", list="Shopping", items=["Kaviar"]))
    result = ask(c)
    assert result["done"] == [] and result["failed"] == ["Jag hittar inte kaviar på Shopping."] and not result["undoable"]


def test_adding_what_is_there_already_changes_nothing():
    c, _ = app_with(tool("add_list_items", list="Shopping", items=["Milk", "Eggs", "Butter"]))  # the eggs were ticked
    before = [i["text"] for i in c.get("/api/lists").json()["lists"][0]["items"]]
    result = ask(c)
    assert result["done"][0]["there"] == ["Milk"] and result["done"][0]["items"] == ["Milk", "Eggs", "Butter"]
    after = c.get("/api/lists").json()["lists"][0]["items"]
    assert sorted(i["text"] for i in after) == sorted([*before, "Butter"]) and not any(i["checked"] for i in after)
    assert c.post(f"/api/voice/log/{result['log_id']}/undo").json()["what"] == "Eggs och Butter i Shopping"
    undone = c.get("/api/lists").json()["lists"][0]["items"]
    assert [i["text"] for i in undone if i["checked"]] == ["Eggs"] and "Butter" not in [i["text"] for i in undone]


def test_typing_says_what_happened():
    c, _ = app_with()
    add = lambda text: c.post("/api/lists/demo-shopping/items", json={"text": text}).json()["added"]  # noqa: E731
    assert add("milk")["was"] == "open" and add("Eggs")["was"] == "ticked" and add("Butter")["was"] is None


def test_whats_on_a_list_goes_to_the_screen_and_nowhere_else():
    c, fake = app_with(tool("read_list", list="Shopping"))
    result = ask(c, "vad ska vi handla")
    assert result["done"][0]["items"][:2] == ["Milk", "Bread"] and "Eggs" not in result["done"][0]["items"]
    assert "Bread" not in json.dumps([r["messages"] for r in fake.requests])
    assert logged(c)["done"] == [{"type": "list_read", "list": "Shopping"}]


def test_a_day_has_its_events_plan_and_dinner():
    day = today()
    week = [(day + timedelta(days=n)).isoformat() for n in range(7)]
    c, fake = app_with(tool("show_day", date=day.isoformat(), days=7))
    c.put(f"/api/plan/{day}", json={"field": "drop", "value": "alex"})
    planned = {d["date"]: d["title"] for d in c.get("/api/dinners").json()["dinners"]}
    shown = ask(c, "vad händer i veckan")["done"][0]
    assert (shown["date"], shown["days"]) == (day.isoformat(), 7)
    assert "Football practice" in [e["title"] for e in shown["events"]] and shown["calendars"][0]["name"] == "Family"
    assert [d["date"] for d in shown["plan"]] == week and shown["plan"][0]["drop"] == "alex"
    assert shown["dinners"] == {d: title for d, title in planned.items() if d in week} and shown["dinners"]
    assert "Football practice" not in json.dumps([r["messages"] for r in fake.requests])
    assert logged(c)["done"] == [{"type": "day", "date": day.isoformat(), "days": 7}] and not logged(c)["undoable"]


def test_finding_an_event():
    c, _ = app_with(tool("find_event", search="dentist"))
    found = ask(c, "när är tandläkaren")["done"][0]
    assert [e["title"] for e in found["events"]] == ["Dentist"] and found["search"] == "dentist"
    assert logged(c)["done"] == [{"type": "find_event", "search": "dentist"}]
    c, _ = app_with(tool("find_event", search="weekend trip"))
    assert [e["title"] for e in ask(c)["done"][0]["events"]] == ["Weekend trip"]  # on two days, shown once
    c, _ = app_with(tool("find_event", search="circus"))
    assert ask(c)["done"][0]["events"] == []


def test_timers_and_tiles_are_passed_to_the_page_which_also_undoes_them():
    c, _ = app_with(tool("timer", action="start", minutes=1.5, label=" Pasta "),
                    tool("arrange_screen", tile="middag", action="hide", days=3),
                    tool("arrange_screen", tile="Shopping", action="fold", days=None),
                    tool("arrange_screen", tile="kalender", action="show", days=9))
    result = ask(c)
    assert result["done"] == [
        {"type": "timer", "action": "start", "seconds": 90, "label": "Pasta"},
        {"type": "screen", "tile": "dinner", "action": "hide", "days": None},
        {"type": "screen", "tile": "list:demo-shopping", "action": "fold", "days": None},
        {"type": "screen", "tile": "calendar", "action": "show", "days": 7}]
    assert result["undoable"] and result["failed"] == []
    # Undoing it is the page's job; "ångra" must take back this and not the command before it.
    undone = ask(c, "ångra")["done"][0]
    assert undone["on_page"] and undone["entry"] == result["log_id"]


def test_asking_how_long_is_left_is_nothing_to_undo():
    c, _ = app_with(tool("timer", action="check", minutes=None, label=None))
    assert not ask(c)["undoable"]


@pytest.mark.parametrize("call", [
    tool("timer", action="start", minutes=None, label="Pasta"), tool("timer", action="start", minutes=-2, label=None),
    tool("timer", action="start", minutes=5000, label=None), tool("arrange_screen", tile="soffan", action="hide", days=None),
    tool("find_event", search="  "), tool("show_day", date="2020-01-01", days=1), tool("show_weather", date="2020-01-01"),
    tool("read_list", list="Secret"),
])
def test_calls_that_make_no_sense_are_dropped(call):
    c, _ = app_with(call)
    result = ask(c)
    assert result["done"] == [] and result["reply"] == "Jag förstod inte riktigt. Försök igen."


def test_a_long_recipe_is_shown_in_full_but_kept_short_in_the_log():
    recipe = "- mjöl\n" * 120
    c, _ = app_with(tool("answer_question", title="Recept", answer=recipe, spoken="Kort."))
    assert ask(c)["done"][0]["text"] == recipe.strip()
    assert len(logged(c)["done"][0]["text"]) == 500


def test_a_list_with_the_name_of_a_tile_keeps_its_own():
    from app.assistant import _screen_tiles
    tiles = _screen_tiles([{"id": "1", "title": "Middag"}, {"id": "2", "title": "Inköp"}, {"id": "3", "title": "Inköp"}])
    assert (tiles["middag"], tiles["Middag (lista)"], tiles["Inköp"], tiles["Inköp (2)"]) == ("dinner", "list:1", "list:2", "list:3")


def test_the_calendar_is_read_a_page_at_a_time():
    from app import gcal
    from tests.test_gcal import FakeResponse

    class Paged:
        asked = []

        def get(self, url, params, timeout):
            self.asked.append(params.get("pageToken"))
            n = len(self.asked)
            event = {"id": str(n), "summary": f"Dag {n}", "start": {"date": "2027-01-01"}, "end": {"date": "2027-01-02"}}
            return FakeResponse({"items": [event], **({"nextPageToken": f"p{n}"} if n < 3 else {})})

    now = datetime.now(main.STOCKHOLM)
    events = gcal.fetch_events(Paged(), gcal.CalendarRef("c", "C", "#fff"), now, now + timedelta(days=365))
    assert [e["title"] for e in events] == ["Dag 1", "Dag 2", "Dag 3"] and Paged.asked == [None, "p1", "p2"]


def shopping(c, open_only=True):
    items = c.get("/api/lists").json()["lists"][0]["items"]
    return [i["text"] for i in items if not (open_only and i["checked"])]


def test_the_shopping_list_in_the_order_of_the_shop():
    c, _ = app_with(tool("sort_list", list="Shopping"))
    for item in ("Toapapper", "Mjölk", "Bananer", "Bröd"):
        c.post("/api/lists/demo-shopping/items", json={"text": item})
    before = shopping(c)
    result = ask(c, "sortera inköpslistan")
    assert result["done"] == [{"type": "list_sorted", "list": "Shopping"}] and result["touched"] == ["list_items"]
    after = shopping(c)
    assert sorted(after) == sorted(before) and [i for i in after if i in ("Toapapper", "Mjölk", "Bananer", "Bröd")] == ["Bananer", "Bröd", "Mjölk", "Toapapper"]
    assert c.post(f"/api/voice/log/{result['log_id']}/undo").json()["what"] == "sorteringen av Shopping"
    assert shopping(c) == before


def test_a_list_without_groceries_is_not_sorted():
    c, _ = app_with(tool("sort_list", list="To-do"))
    before = c.get("/api/lists").json()["lists"][1]
    assert ask(c)["failed"] == ["Det finns inga matvaror att sortera på To-do."]
    assert c.get("/api/lists").json()["lists"][1] == before and before["sortable"] is False


def test_shopping_for_every_planned_dinner_by_voice():
    c, _ = app_with(tool("add_dinner_ingredients", day="all"))
    planned = c.get("/api/dinners").json()["dinners"]
    before = shopping(c, open_only=False)
    result = ask(c, "handla till alla middagar")
    assert result["done"][0]["days"] == [d["date"] for d in planned] and {"list_items", "dinner_change"} <= set(result["touched"])
    assert set(result["done"][0]["items"]) <= set(shopping(c))
    assert all(d["shopped"] for d in c.get("/api/dinners").json()["dinners"])
    assert ask(c)["failed"] == ["Allt till middagarna står redan på listan."]
    assert c.post(f"/api/voice/log/{result['log_id']}/undo").json()["what"] == "varorna till middagarna"
    assert shopping(c, open_only=False) == before and not any(d["shopped"] for d in c.get("/api/dinners").json()["dinners"])


def test_shopping_for_one_dinner_by_voice():
    c, _ = app_with(tool("add_dinner_ingredients", day="today"))
    c.get("/api/dinners")
    result = ask(c)
    assert result["done"][0]["days"] == [today().isoformat()] and result["done"][0]["items"]


def test_an_answer_goes_along_with_its_question():
    c, fake = app_with(tool("add_list_items", list="Shopping", items=["Saft"]))
    earlier = [{"said": "lägg till", "asked": "Vad vill du lägga till?"}]
    r = c.post("/api/assistant", json={"text": "saft", "earlier": earlier}).json()
    assert r["done"][0]["items"] == ["Saft"]
    first, question, answer = fake.requests[-1]["messages"]
    assert first["role"] == "user" and first["content"].endswith("\n\nCommand: lägg till") and json.loads(first["content"].split("\n\n")[0])
    assert question == {"role": "assistant", "content": "Vad vill du lägga till?"}
    assert answer["role"] == "user" and answer["content"].startswith("saft\n\n")
    # What isn't a question and what led to it is left out, and only the last few are kept.
    c.post("/api/assistant", json={"text": "saft", "earlier": [{"said": "lägg till"}, {"asked": "Va?"}]})
    assert len(fake.requests[-1]["messages"]) == 1
    c.post("/api/assistant", json={"text": "saft", "earlier": earlier * 9})
    assert len(fake.requests[-1]["messages"]) == 7


def test_the_planned_dinners_go_along_with_a_command():
    c, fake = app_with(tool("add_dinner_ingredients", day="today"))
    sent = lambda: json.loads(fake.requests[-1]["messages"][0]["content"].split("\n\nCommand:")[0])  # noqa: E731
    ask(c)
    assert "planned dinners" not in sent()  # nothing is suggested for the sake of a command
    planned = {d["date"]: d["title"] for d in c.get("/api/dinners").json()["dinners"]}
    ask(c)
    assert sent()["planned dinners"] == planned


def test_a_reminder_by_voice():
    soon = (datetime.now(STOCKHOLM) + timedelta(minutes=90)).replace(second=0, microsecond=0)
    c, _ = app_with(tool("remind", date=soon.date().isoformat(), time=f"{soon:%H:%M}", about="Matsäck"), tool("remind", date="i morgon", time="8", about=None))
    [done] = ask(c, "påminn oss om matsäcken")["done"]
    assert abs(done.pop("seconds") - 90 * 60) <= 61
    assert done == {"type": "timer", "action": "start", "at": soon.isoformat(), "label": "Matsäck"}


@pytest.mark.parametrize("at,rings", [
    ("2026-10-14 15:45", "2026-10-14T15:45:00+02:00"), ("2026-10-14 23:00", "2026-10-14T23:00:00+02:00"),
    ("2026-10-14 08:00", "2026-10-15T08:00:00+02:00"),  # it's past eight: the next time it's eight
    ("2026-10-15 09:00", "2026-10-15T09:00:00+02:00"),
    ("2026-10-15 09:15", None), ("2026-10-14 10:00", None), ("2026-10-20 07:00", None),  # further away: in the calendar
])
def test_a_reminder_rings_until_tomorrow_morning(at, rings):
    now = datetime(2026, 10, 14, 10, 30, tzinfo=STOCKHOLM)
    calendars = [{"id": "family", "name": "Family"}, {"id": "work", "name": "Work"}]
    action = assistant._action("remind", {"date": at[:10], "time": at[11:], "about": "Ring mormor"}, [], calendars, STOCKHOLM, now, {})
    if rings:
        assert (action["type"], action["at"], action["label"]) == ("timer", rings, "Ring mormor")
        assert action["seconds"] == (datetime.fromisoformat(rings) - now).total_seconds()
    else:
        day = "2026-10-15" if at == "2026-10-14 10:00" else at[:10]
        assert (action["type"], action["calendar"], action["title"]) == ("event", "family", "Ring mormor")
        assert action["start"] == f"{day}T{at[11:]}:00+02:00"


def test_a_reminder_without_a_time_is_an_all_day_event():
    now = datetime(2026, 10, 14, 10, 30, tzinfo=STOCKHOLM)
    action = assistant._action("remind", {"date": "2026-10-16", "time": None, "about": "Presenten"}, [], [{"id": "family", "name": "Family"}], STOCKHOLM, now, {})
    assert (action["type"], action["allDay"], action["start"], action["end"], action["title"]) == ("event", True, "2026-10-16", "2026-10-16", "Presenten")


@pytest.mark.parametrize("name,data,expected", [
    ("add_list_items", {"list": "Shopping", "items": "Mjölk"}, {"items": ["Mjölk"]}),
    ("dinner", {"date": "2026-10-16", "action": "change", "dish": "null"}, {"type": "dinner_change", "dish": ""}),
    ("set_day_plan", {"date": "2026-10-15", "drop_off": "alex", "pick_up": "null", "work": None}, {"changes": {"drop": "alex"}}),
    ("timer", {"action": "start", "minutes": "10"}, {"seconds": 600, "label": ""}),
])
def test_what_comes_back_can_be_a_little_off(name, data, expected):
    now = datetime(2026, 10, 14, 10, 30, tzinfo=STOCKHOLM)
    action = assistant._action(name, data, [{"id": "1", "title": "Shopping"}], [], STOCKHOLM, now, PEOPLE)
    assert {key: action[key] for key in expected} == expected


def test_nonsense_from_the_model_is_ignored():
    c, _ = app_with(tool("show_weather", date=None), tool("timer", action="start", minutes=float("inf"), label=None), tool("dinner"),
                    tool("add_list_items", list=None, items=None), tool("no_such_tool"), tool("set_day_plan", date="2026-13-45", work=["alex"]))
    result = ask(c)
    assert result["done"] == [] and result["reply"]
