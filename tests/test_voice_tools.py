"""What the voice can do besides adding things: tick off, look up, timers and the tiles."""

import json
from datetime import datetime, timedelta

import pytest

from app import demo, main
from app.assistant import OFFERS, _tools, system_prompt
from tests.test_assistant import PEOPLE, STOCKHOLM, app_with, tool

EVERYTHING = ["tick", "look_up", "timer", "screen"]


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
    new = {"tick_list_items", "read_list", "show_day", "find_event", "timer", "arrange_screen"}
    names = lambda: {t["name"] for t in fake.requests[-1]["tools"]}  # noqa: E731
    c.post("/api/assistant", json={"text": "…"})  # a page from before these existed, until it reloads
    assert not names() & new and "arrange_screen" not in fake.requests[-1]["system"]
    ask(c, can=["timer", "nonsense"])
    assert names() & new == {"timer"}
    ask(c)
    assert names() >= new and "_RULES" not in fake.requests[-1]["system"]


def test_the_api_limits_for_strict_tools_hold():
    """One tool the API doesn't accept makes every command fail, whatever it is about."""
    def nodes(schema):
        yield schema
        for part in [*schema.get("properties", {}).values(), *schema.get("anyOf", []), *filter(None, [schema.get("items")])]:
            yield from nodes(part)

    tools = _tools([{"id": "1", "title": "Inköp"}], [{"id": "f", "name": "Familj"}], PEOPLE, OFFERS)
    schemas = [node for t in tools for node in nodes(t["input_schema"])]
    unions = sum(isinstance(node.get("type"), list) or "anyOf" in node for node in schemas)
    assert len(tools) <= 20 and unions <= 16
    for node in schemas:
        if "enum" in node:  # may only have values of its one type: a choice that may be null is an anyOf
            assert node["type"] == "string" and all(isinstance(value, str) for value in node["enum"])
        if "anyOf" in node:
            assert set(node) <= {"anyOf", "description"}
        if node.get("type") == "object":
            assert node["additionalProperties"] is False and node["required"] == list(node["properties"])
    assert all(t["strict"] for t in tools)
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
