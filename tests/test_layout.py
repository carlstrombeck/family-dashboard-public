import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Settings
from app.layout import Layouts, clean
from app.store import FileStore

FULL = {
    "columns": [["calendar", "plan"], ["list:abc"], []],
    "widths": [0.4, 0.35, 0.25],
    "tiles": {"dinner": {"min": False}, "trips": {"h": 0.25}, "accounts": {"hidden": True}},
    "days": 3,
}


def store():
    return FileStore(Path(tempfile.mkdtemp()))


def test_a_layout_comes_back_as_it_was_saved():
    layouts = Layouts(store())
    assert layouts.all() == {}
    assert layouts.put("wide", FULL) == {"wide": FULL}
    assert layouts.put("narrow", {"tiles": {"trips": {"min": True}}})["narrow"] == {"tiles": {"trips": {"min": True}}}
    assert layouts.all()["wide"] == FULL
    assert layouts.put("wide", None) == {"narrow": {"tiles": {"trips": {"min": True}}}}  # back to automatic


def test_only_what_is_known_is_kept():
    assert clean({"columns": None, "tiles": {"dinner": {"hidden": False, "colour": "red"}}, "theme": "x"}) is None
    assert clean({"count": 4, "days": 5}) == {"count": 4, "days": 5}
    assert clean({"count": 4, "columns": [["calendar"]]}) == {"columns": [["calendar"]]}  # the columns say how many
    assert clean({"tiles": {"trips": {"h": 1 / 3, "min": "yes"}}}) == {"tiles": {"trips": {"h": 0.3333}}}


@pytest.mark.parametrize("layout", [
    [], "wide", {"columns": "calendar"}, {"columns": []}, {"columns": [["calendar"], "plan"]}, {"columns": [["a"]] * 6},
    {"columns": [["calendar"], ["calendar"]]}, {"columns": [[""]]}, {"columns": [[7]]}, {"columns": [["x" * 201]]},
    {"columns": [[str(n) for n in range(81)]]}, {"widths": [0]}, {"widths": ["wide"]}, {"widths": [float("nan")]},
    {"tiles": []}, {"tiles": {"trips": 3}}, {"tiles": {"trips": {"h": 4}}}, {"tiles": {"trips": {"h": True}}},
    {"days": 0}, {"days": 30}, {"count": 9},
])
def test_nonsense_is_turned_away(layout):
    layouts = Layouts(store())
    layouts.put("wide", FULL)
    with pytest.raises(ValueError):
        layouts.put("wide", layout)
    assert layouts.all() == {"wide": FULL}


def test_layout_api():
    client = TestClient(main.create_app(Settings(demo=True, data_dir=Path(tempfile.mkdtemp()))))
    assert client.get("/api/layout").json() == {"layouts": {}}
    assert client.put("/api/layout/wide", json={"layout": FULL}).json() == {"layouts": {"wide": FULL}}
    assert client.get("/api/layout").json() == {"layouts": {"wide": FULL}}
    assert client.put("/api/layout/huge", json={"layout": FULL}).status_code == 400
    assert client.put("/api/layout/wide", json={"layout": {"days": 99}}).status_code == 400
    assert client.put("/api/layout/wide", json={"layout": None}).json() == {"layouts": {}}


def test_layout_needs_sign_in():
    settings = Settings(demo=True, access_key="secret", data_dir=Path(tempfile.mkdtemp()))
    client = TestClient(main.create_app(settings))
    assert client.get("/api/layout").status_code == 401
    assert client.put("/api/layout/wide", json={"layout": FULL}).status_code == 401
