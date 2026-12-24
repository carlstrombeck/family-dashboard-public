import json
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app import demo, main
from app.config import Settings
from app.dayplan import DayPlan, is_free
from app.dinners import DinnerError, Dinners, suggest
from app.store import FileStore
from app.trips import away_for_dinner
from tests.test_assistant import app_with, tool

PEOPLE = (("alex", "Alex"), ("sam", "Sam"))
MONDAY = date(2027, 1, 11)


def store():
    return FileStore(Path(tempfile.mkdtemp()))


@pytest.fixture(autouse=True)
def fresh_demo():
    demo._reset_lists()


def test_days_off():
    free = ["2026-12-24", "2026-12-25", "2027-01-06", "2027-03-26", "2027-03-29", "2027-05-06", "2027-06-25", "2027-01-09"]
    assert all(is_free(date.fromisoformat(d)) for d in free)
    assert not any(is_free(date.fromisoformat(d)) for d in ["2026-12-23", "2027-01-11", "2027-06-18"])


def test_day_plan_keeps_choices_and_hints_at_last_week():
    plan = DayPlan(store(), PEOPLE)
    assert plan.set(MONDAY, {"drop": "alex", "work:sam": "home"}) == {"drop": None, "work:sam": None}
    assert plan.set(MONDAY, {"drop": "sam"}) == {"drop": "alex"}
    day, *_, next_monday = plan.days(MONDAY, 8)
    assert (day["drop"], day["pickup"], day["work"]) == ("sam", None, {"sam": "home"})
    assert next_monday["drop"] is None and next_monday["usual"]["drop"] == "sam"  # a hint, not a choice
    plan.set(MONDAY, {"drop": None, "work:sam": None})
    assert plan.days(MONDAY, 1)[0]["work"] == {}
    for field, value in (("drop", "eve"), ("work:eve", "home"), ("work:sam", "moon"), ("lunch", "sam")):
        with pytest.raises(ValueError):
            plan.set(MONDAY, {field: value})


def test_dinners_roll_along_skip_trips_and_do_not_repeat():
    asked = []

    def suggester(days, recent, wish):
        asked.append((days, list(recent), wish))
        return {d.isoformat(): {"title": wish or f"Rätt {d.day}", "ingredients": [], "steps": []} for d in days}

    dinners = Dinners(store(), suggester)
    away = lambda d: d in (MONDAY + timedelta(days=1), MONDAY + timedelta(days=2))
    assert [d["date"][-2:] for d in dinners.upcoming(MONDAY, away)] == ["11", "14", "15", "16"]
    dinners.upcoming(MONDAY, away)
    assert len(asked) == 1  # nothing missing, nothing asked
    later = dinners.upcoming(MONDAY + timedelta(days=1), away)
    assert [d["date"][-2:] for d in later] == ["14", "15", "16", "17"]
    assert asked[1][0] == [date(2027, 1, 17)] and "Rätt 11" in asked[1][1]
    dish, before = dinners.change(date(2027, 1, 14), MONDAY, "Tacos")
    assert dish["title"] == "Tacos" and before["title"] == "Rätt 14"


def test_dinners_survive_a_failed_suggestion():
    ok = True

    def suggester(days, recent, wish):
        if not ok:
            raise DinnerError("nej")
        return {d.isoformat(): {"title": "Soppa", "ingredients": [], "steps": []} for d in days}

    dinners = Dinners(store(), suggester)
    dinners.upcoming(MONDAY, lambda d: False)
    ok = False
    assert len(dinners.upcoming(MONDAY + timedelta(days=1), lambda d: False)) == 3
    with pytest.raises(DinnerError):
        dinners.upcoming(MONDAY + timedelta(days=40), lambda d: False)


def test_suggest_checks_what_claude_answers():
    text = json.dumps({"dinners": [
        {"date": "2027-01-11", "title": " Lax ", "minutes": 30, "ingredients": ["Lax, 600 g", " "], "steps": ["Stek."]},
        {"date": "2030-01-01", "title": "Fel dag", "minutes": 1, "ingredients": [], "steps": []}]})
    asked = []

    def answering(*stops):
        stops = iter(stops)
        create = lambda **k: asked.append(k) or SimpleNamespace(stop_reason=next(stops), content=[
            SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)])
        return SimpleNamespace(messages=SimpleNamespace(create=create))

    found = suggest("key", [MONDAY], ["Tacos"], "inga nötter", client=answering("end_turn"))
    assert found == {"2027-01-11": {"title": "Lax", "minutes": 30, "ingredients": ["Lax, 600 g"], "steps": ["Stek."]}}
    assert "inga nötter" in asked[0]["messages"][0]["content"] and "Tacos" in asked[0]["messages"][0]["content"]
    assert suggest("key", [MONDAY], [], "", client=answering("schema_enforcement_failed", "end_turn")) == found
    for stops in (("refusal",), ("max_tokens",), ("schema_enforcement_failed",) * 2):
        with pytest.raises(DinnerError):
            suggest("key", [MONDAY], [], "", client=answering(*stops))

    def broken(**_):
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://example.com"))
    with pytest.raises(DinnerError):
        suggest("key", [MONDAY], [], "", client=SimpleNamespace(messages=SimpleNamespace(create=broken)))


def test_away_for_dinner():
    flight = [{"start": "2026-12-25T14:35:00+01:00", "end": "2027-01-01T17:10:00+01:00"}]
    assert [away_for_dinner(flight, date(2026, 12, 24) + timedelta(days=n)) for n in (0, 1, 7, 8)] == [False, True, True, False]
    allday = [{"start": "2027-02-28", "end": "2027-03-02"}]
    assert away_for_dinner(allday, date(2027, 2, 28)) and away_for_dinner(allday, date(2027, 3, 2))
    assert not away_for_dinner(allday, date(2027, 3, 3))


def test_plan_and_dinner_routes():
    c = TestClient(main.create_app(Settings(demo=True, data_dir=Path(tempfile.mkdtemp()))))
    assert c.get("/api/config").json()["plan"] == {"alex": "Alex", "sam": "Sam"}
    assert c.put("/api/plan/2027-01-11", json={"field": "pickup", "value": "sam"}).json()["pickup"] == "sam"
    assert c.put("/api/plan/2027-01-11", json={"field": "pickup", "value": "eve"}).status_code == 400
    assert c.get("/api/plan?start=2027-01-11&days=2").json()["days"][0]["pickup"] == "sam"

    first = c.get("/api/dinners").json()["dinners"][0]
    bought = c.post(f"/api/dinners/{first['date']}/shop").json()
    assert bought["list"] == "Shopping" and bought["items"] == first["ingredients"]
    assert c.post(f"/api/dinners/{first['date']}/shop").json()["items"] == []  # already on the list
    assert c.get("/api/dinners").json()["dinners"][0]["shopped"]
    c.post(f"/api/dinners/{first['date']}/shop/undo", json={"list_id": bought["list_id"], "ids": bought["ids"]})
    assert not c.get("/api/dinners").json()["dinners"][0]["shopped"]
    assert c.post(f"/api/dinners/{first['date']}/shop").json()["items"] == first["ingredients"]  # and can be bought again
    assert c.post(f"/api/dinners/{first['date']}/swap", json={"wish": ""}).json()["title"] != first["title"]


def test_shopping_for_all_dinners_at_once():
    c, _ = app_with()
    items = lambda: [i["text"] for i in c.get("/api/lists").json()["lists"][0]["items"] if not i["checked"]]  # noqa: E731
    before = items()
    dinners = c.get("/api/dinners").json()["dinners"]
    days = [d["date"] for d in dinners]
    bought = c.post("/api/dinners/shop", json={"days": days}).json()
    assert bought["days"] == days and len(days) > 1
    # The demo's dinners both need potatoes: once on the list, added together.
    assert "Potatis, 1,8 kg" in bought["items"] and len([i for i in bought["items"] if i.startswith("Potatis")]) == 1
    assert items() == before + bought["items"] and all(d["shopped"] for d in c.get("/api/dinners").json()["dinners"])
    undo = {"days": bought["days"], "list_id": bought["list_id"], "ids": bought["ids"], "ticked": bought["ticked"]}
    assert c.post("/api/dinners/shop/undo", json=undo).json() == {"ok": True}
    assert items() == before and not any(d["shopped"] for d in c.get("/api/dinners").json()["dinners"])
    assert c.post("/api/dinners/shop", json={"days": ["2020-01-01"]}).status_code in (400, 404)


def test_voice_plans_the_day_and_undoes_it():
    today = datetime.now(main.STOCKHOLM).date()
    day = (today + timedelta(days=1)).isoformat()
    c, fake = app_with(tool("set_day_plan", date=day, drop_off="alex", pick_up=None, work=[{"person": "sam", "place": "office"}]))
    result = c.post("/api/assistant", json={"text": "Alex lämnar imorgon och Sam är på kontoret"}).json()
    assert result["done"][0]["lines"] == ["Alex lämnar", "Sam är på kontoret"]
    assert "set_day_plan" in fake.requests[0]["system"] and "PLAN_RULES" not in fake.requests[0]["system"]
    assert {"set_day_plan", "dinner"} <= {t["name"] for t in fake.requests[0]["tools"]}
    saved = lambda: c.get(f"/api/plan?start={day}&days=1").json()["days"][0]
    assert saved()["drop"] == "alex"
    c.post(f"/api/voice/log/{result['log_id']}/undo")
    assert saved()["drop"] is None and saved()["work"] == {}


def test_voice_changes_dinner_and_undoes_it():
    today = datetime.now(main.STOCKHOLM).date().isoformat()
    c, _ = app_with(tool("dinner", date=today, action="change", dish="Tacos"))
    c.get("/api/dinners")
    before = c.get("/api/dinners").json()["dinners"][0]["title"]
    result = c.post("/api/assistant", json={"text": "ikväll äter vi tacos"}).json()
    assert result["done"][0]["title"] == "Tacos" and "dinner_change" in result["touched"]
    c.post(f"/api/voice/log/{result['log_id']}/undo")
    assert c.get("/api/dinners").json()["dinners"][0]["title"] == before
