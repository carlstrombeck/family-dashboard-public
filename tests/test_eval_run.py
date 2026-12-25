"""The eval runner and the voice-log converter, with a fake Claude: no API calls."""

import json
from pathlib import Path

from app.assistant import Assistant
from evals.from_log import draft
from evals.run import load, pace, run_all, summary
from tests.test_assistant import FakeClaude, text, tool

CASES = Path(__file__).parent.parent / "evals" / "cases.json"


def test_every_case_is_well_formed():
    context, cases = load(CASES)
    assert len({c["id"] for c in cases}) == len(cases)
    for case in cases:
        assert case["text"] and case["tags"]
        for expect in case["expect"].get("any_of", [case["expect"]]):
            assert expect.get("reply") or expect.get("actions"), case["id"]


def test_cases_only_expect_what_an_action_can_have():
    """A misspelled field in a case would look like the model's mistake."""
    can_have = {
        "list_items": {"list_id", "item_keywords", "item_count"}, "list_ticked": {"list_id", "item_keywords", "item_count"},
        "list_read": {"list_id"}, "day": {"date", "days"}, "find_event": {"search_keywords"},
        "event": {"calendar", "allDay", "title_keywords", "location_keywords", "start", "end"},
        "expense": {"amount", "paid_by", "date", "category_any"}, "day_plan": {"date", "changes"},
        "dinner_show": {"date"}, "dinner_change": {"date", "dish", "dish_keywords"}, "weather": {"date"},
        "list_sorted": {"list_id"}, "dinner_shop": {"date"},
        "timer": {"action", "seconds", "label", "label_keywords", "at"}, "screen": {"tile", "action", "days"}, "undo": set(),
        "music": {"action", "search", "search_keywords", "kind", "volume", "speaker", "speaker_keywords"},
        "answer": {"max_chars", "max_bullets", "max_steps", "must_contain_any", "spoken_contains", "spoken_max_sentences"},
    }
    context, cases = load(CASES)
    ids = {lst["id"] for lst in context["lists"]}
    seen = set()
    for case in cases:
        alternatives = case["expect"].get("any_of", [case["expect"]])
        for action in [a for expect in alternatives for a in expect.get("actions", [])]:
            assert set(action) - {"type"} <= can_have[action["type"]], case["id"]
            assert action.get("list_id") in {None, *ids}, case["id"]
            seen.add(action["type"])
    assert seen == set(can_have)  # everything the assistant can do has a case


def test_runner_scores_each_repeat_and_marks_flaky_cases():
    context, cases = load(CASES)
    case = next(c for c in cases if c["id"] == "list-two-items")
    good = tool("add_list_items", list="Inköpslista", items=["Mjölk", "Bröd"])
    bad = tool("add_list_items", list="Att göra", items=["Mjölk", "Bröd"])
    replies = iter([good, bad, good])

    class Alternating(FakeClaude):
        def _create(self, **kwargs):
            self.blocks = (next(replies),)
            return super()._create(**kwargs)

    fake = Alternating()
    results = run_all([case], context, lambda ctx: Assistant("key", client=fake, people=ctx["people"]), repeats=3, workers=1)
    assert results[0]["status"] == "FLAKY" and results[0]["passed"] == 2
    rate, by_tag = summary(results)
    assert round(rate, 2) == 0.67 and by_tag["list"] == (2, 3)
    # The model sees the fixed date, not today's.
    assert "onsdag 2026-10-14" in fake.requests[0]["messages"][0]["content"]


def test_a_command_may_have_more_than_one_good_answer():
    context, cases = load(CASES)
    case = next(c for c in cases if c["id"] == "weather-too-far")
    def status(*blocks):
        fake = FakeClaude(*blocks)
        return run_all([case], context, lambda ctx: Assistant("key", client=fake), repeats=1)[0]
    assert status(tool("show_weather", date="2026-12-24"))["status"] == status(text("Så långt når inte prognosen."))["status"] == "PASS"
    wrong = status(tool("show_weather", date="2026-10-14"))
    assert wrong["status"] == "FAIL" and "2026-12-24" in wrong["runs"][0]["reasons"][0]


def test_time_and_cost_per_command():
    context, cases = load(CASES)
    fake = FakeClaude(text("…"))
    make = lambda ctx: Assistant("key", client=fake, model="claude-haiku-5-5", effort="low")  # noqa: E731
    results = run_all(cases[:2], context, make, repeats=1)
    assert fake.requests[0]["model"] == "claude-haiku-5-5" and fake.requests[0]["output_config"] == {"effort": "low"}
    assert pace(results, "claude-haiku-4-5").endswith("4000 tokens in and 100 out, $0.450 for a hundred commands")
    assert pace(results, "claude-haiku-5-5").endswith("$0.045 for a hundred commands")


def test_each_weekday_has_one_date():
    context, cases = load(CASES)
    fake = FakeClaude(text("…"))
    run_all(cases[:1], context, lambda ctx: Assistant("key", client=fake), repeats=1)
    sent = json.loads(fake.requests[0]["messages"][0]["content"].split("\n\n")[0])
    assert sent["today"] == "onsdag 2026-10-14" and len(sent["weekdays"]) == 7
    assert sent["weekdays"]["fredag"] == "2026-10-16" and sent["weekdays"]["onsdag"] == "2026-10-21"


def test_clarifying_case_passes_on_a_text_reply():
    context, cases = load(CASES)
    case = next(c for c in cases if c["id"] == "expense-no-payer")
    fake = FakeClaude(text("Vem betalade?"), stop_reason="end_turn")
    results = run_all([case], context, lambda ctx: Assistant("key", client=fake, people=ctx["people"]), repeats=1)
    assert results[0]["status"] == "PASS"


def test_voice_log_becomes_draft_cases_marked_for_review():
    entries = [
        {"at": "2026-10-09T07:45:00+02:00", "text": "lägg till mjölk", "reply": "",
         "done": [{"type": "list_items", "list": "Inköp", "items": ["Mjölk"]}]},
        {"at": "2026-10-09T08:00:00+02:00", "text": "ångra", "reply": "", "done": [{"type": "undo", "what": "x"}]},
        {"at": "2026-10-09T08:05:00+02:00", "text": "lägg till", "reply": "Vad ska läggas till?", "done": []},
        {"at": "2026-12-26T09:00:00+01:00", "text": "vad står på att göra och när är kalaset", "reply": "",
         "done": [{"type": "list_read", "list": "Att göra"}, {"type": "find_event", "search": "Kalas"}]},
        {"at": "2026-10-09T09:00:00+02:00", "text": "hur blir vädret", "reply": "", "done": [{"type": "weather", "day": "today"}]},
        {"at": "2026-12-26T09:05:00+01:00", "text": "timer 5 min", "reply": "",
         "done": [{"type": "timer", "action": "start", "seconds": 300, "label": ""}]},
    ]
    result = draft(entries)
    assert [c["text"] for c in result["cases"]][:2] == ["lägg till mjölk", "lägg till"]
    first, second, looked_up, weather, timer = result["cases"]
    assert looked_up["expect"]["actions"] == [{"type": "list_read", "list_id": "Att göra"}, {"type": "find_event", "search_keywords": ["kalas"]}]
    assert weather["expect"]["actions"] == [{"type": "weather"}]  # logged before the forecast had a date
    assert timer["expect"]["actions"] == [{"type": "timer", "action": "start", "seconds": 300}]
    assert first["review"] and first["now"] == "2026-10-09T07:45:00"
    assert first["expect"]["actions"][0] == {"type": "list_items", "list_id": "Inköp", "item_count": 1, "item_keywords": ["mjölk"]}
    assert second["expect"] == {"reply": True}
    assert result["context"]["lists"] == [{"id": "Att göra", "title": "Att göra"}, {"id": "Inköp", "title": "Inköp"}]
    json.dumps(result, ensure_ascii=False)
