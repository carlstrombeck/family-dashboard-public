import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main, spotify
from app.config import Settings


class MemoryStore:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value):
        self.data[key] = value


def test_summarize_a_song_and_an_episode():
    song = spotify.summarize({
        "is_playing": True, "progress_ms": 1000,
        "device": {"name": "Köket", "type": "Speaker", "volume_percent": 30},
        "item": {"type": "track", "name": "Song", "duration_ms": 200000, "external_urls": {"spotify": "u"},
                 "artists": [{"name": "A"}, {"name": "B"}],
                 "album": {"images": [{"url": "big"}, {"url": "mid"}, {"url": "small"}]}},
    })
    assert song["playing"] and song["item"]["artist"] == "A, B" and song["item"]["image"] == "mid"
    assert song["device"]["name"] == "Köket"
    episode = spotify.summarize({"is_playing": False, "item": {"type": "episode", "name": "Ep",
                                                               "show": {"name": "Pod", "images": [{"url": "one"}]}}})
    assert episode["item"]["artist"] == "Pod" and episode["item"]["image"] == "one" and not episode["playing"]


def test_not_connected_until_an_admin_connects():
    sp = spotify.Spotify("id", "secret", MemoryStore())
    assert sp.configured and not sp.connected
    url, state = sp.authorization_url("https://x/auth/spotify/callback")
    assert "client_id=id" in url and state in url and "user-modify-playback-state" in url
    sp.store.set(spotify.STORE_KEY, {"refresh_token": "r"})
    assert sp.connected


def test_tile_is_off_without_spotify_and_on_in_demo(tmp_path):
    off = TestClient(main.create_app(Settings(data_dir=tmp_path, demo=False)))
    assert off.get("/api/health").status_code == 200
    demo = TestClient(main.create_app(Settings(data_dir=tmp_path, demo=True)))
    assert demo.get("/api/config").json()["spotify"] is True
    assert demo.get("/api/spotify").json()["item"]["title"]
    assert demo.post("/api/spotify/next").json() == {"ok": True}


class FakeSpotify:
    """Answers like Spotify's API; `calls` is what it was asked to do."""

    def __init__(self, monkeypatch, devices=(), refuse=None, playing=None):
        self.devices, self.refuse, self.playing, self.calls = list(devices), refuse or {}, playing, []
        monkeypatch.setattr(spotify.requests, "request", self.request)
        self.store = MemoryStore()
        self.store.set(spotify.STORE_KEY, {"refresh_token": "r", "access_token": "a", "expires_at": 9e12})
        self.spotify = spotify.Spotify("id", "secret", self.store)

    def request(self, method, url, headers=None, timeout=None, params=None, json=None):
        path = url.removeprefix(spotify.API)
        self.calls.append((method, path, params, json))
        status, body = self.refuse.get(path) or (204, None)
        if path == "/me/player/devices":
            status, body = 200, {"devices": self.devices}
        elif path == "/me/player" and method == "GET" and self.playing:
            status, body = 200, self.playing
        elif path == "/search" and path not in self.refuse:
            status, body = 200, FOUND
        return SimpleNamespace(status_code=status, content=b"x" if body else b"", json=lambda: body)

    def did(self, path):
        return [call[2:] for call in self.calls if call[1] == path and call[0] != "GET"]


def device(name, active=False, **more):
    return {"id": f"id-{name}", "name": name, "type": "Speaker", "is_active": active, "is_restricted": False, "volume_percent": 40, **more}


FOUND = {
    "playlists": {"items": [None, {"uri": "spotify:playlist:p1", "name": "Julmusik", "owner": {"display_name": "Anna"}, "images": None},
                            {"uri": "spotify:playlist:p2", "name": "Jul igen", "owner": None, "images": [{"url": "https://i/p2"}]}]},
    "tracks": {"items": [{"uri": "spotify:track:t1", "name": "Last Christmas", "artists": [{"name": "Wham!"}],
                          "album": {"uri": "spotify:album:a1", "images": [{"url": "https://i/b"}, {"url": "https://i/m"}]}}]},
    "artists": {"items": [{"uri": "spotify:artist:r1", "name": "ABBA", "images": []}]},
    "albums": {"items": [{"uri": "spotify:local:x", "name": "Something that can't be played"}]},
}


def test_search_copes_with_what_spotify_leaves_out(monkeypatch):
    fake = FakeSpotify(monkeypatch)
    found = fake.spotify.search("jul")
    assert [p["title"] for p in found["playlist"]] == ["Julmusik", "Jul igen"] and found["playlist"][0]["by"] == "Anna"
    assert found["track"][0] == {"kind": "track", "uri": "spotify:track:t1", "album": "spotify:album:a1", "title": "Last Christmas",
                                 "by": "Wham!", "image": "https://i/m"}
    assert found["album"] == []
    assert fake.calls[0][2]["limit"] <= 10  # the most Spotify gives an app like this


def test_what_plays_right_away(monkeypatch):
    found = FakeSpotify(monkeypatch).spotify.search("x")
    title = lambda query, kind=None: spotify.best(found, query, kind)["title"]  # noqa: E731
    assert title("julmusik") == "Julmusik"  # a kind of music: a playlist
    assert title("abba") == "ABBA" and title("last christmas") == "Last Christmas"  # called exactly that
    found["artist"].append({"kind": "artist", "title": "Julmusik", "uri": "spotify:artist:r2"})
    assert spotify.best(found, "julmusik")["kind"] == "playlist"  # not the artist who took that name
    assert title("wham", "track") == "Last Christmas"
    assert title("abba", "album") == "ABBA"  # no album was found
    assert spotify.best({}, "x") is None


def test_playing_picks_the_speaker(monkeypatch):
    playlist = {"uri": "spotify:playlist:p1", "title": "Julmusik", "image": "javascript:x"}
    kitchen, living = device("Köket"), device("Vardagsrum")
    fake = FakeSpotify(monkeypatch, [kitchen, living])
    with pytest.raises(spotify.SpotifyError) as err:
        fake.spotify.start(playlist)
    assert err.value.code == "pick_speaker" and not fake.did("/me/player/play")
    assert fake.spotify.start(playlist, "vardagsrummet")["name"] == "Vardagsrum"
    assert fake.did("/me/player/play")[-1] == ({"device_id": "id-Vardagsrum"}, {"context_uri": "spotify:playlist:p1"})
    assert fake.spotify.start(playlist)["name"] == "Vardagsrum"  # the last one used
    kitchen["is_active"] = True
    assert fake.spotify.start(playlist)["name"] == "Köket"  # already playing there
    with pytest.raises(spotify.SpotifyError) as err:
        fake.spotify.start(playlist, "badrummet")
    assert err.value.code == "no_such_speaker"
    assert [r["uri"] for r in fake.spotify.recent()] == ["spotify:playlist:p1"] and fake.spotify.recent()[0]["image"] == ""
    fake.devices = []
    with pytest.raises(spotify.SpotifyError) as err:
        fake.spotify.start(playlist)
    assert err.value.code == "no_device"
    fake.devices = [device("Teve", is_restricted=True), device("Köket")]  # one of them can't be controlled
    assert fake.spotify.start(playlist)["name"] == "Köket"


def test_a_song_goes_on_with_its_album_and_nothing_else_gets_through(monkeypatch):
    fake = FakeSpotify(monkeypatch, [device("Köket")])
    fake.spotify.start({"uri": "spotify:track:t1", "album": "spotify:album:a1"})
    assert fake.did("/me/player/play")[-1][1] == {"context_uri": "spotify:album:a1", "offset": {"uri": "spotify:track:t1"}}
    fake.spotify.start({"uri": "spotify:track:t1"})
    assert fake.did("/me/player/play")[-1][1] == {"uris": ["spotify:track:t1"]}
    for uri in ("", "https://x", "spotify:user:x", "spotify:track:../me", "spotify:track:t1\n"):
        with pytest.raises(spotify.SpotifyError):
            fake.spotify.start({"uri": uri})


def test_play_wakes_the_usual_speaker_and_refusals_are_told_apart(monkeypatch):
    fake = FakeSpotify(monkeypatch, [device("Köket")])
    answers = iter([(404, {"error": {"status": 404, "message": "No active device", "reason": "NO_ACTIVE_DEVICE"}}), (204, None)])
    monkeypatch.setattr(fake, "refuse", SimpleNamespace(get=lambda path: next(answers) if path == "/me/player/play" else None))
    fake.spotify.control("play")
    assert fake.did("/me/player/play") == [(None, None), ({"device_id": "id-Köket"}, None)]
    for status, reason, message, code in [(403, "PREMIUM_REQUIRED", "Premium required", "premium_required"), (429, "", "", "spotify_busy"),
                                          (403, "UNKNOWN", "Player command failed: Restriction violated", "spotify_error")]:
        fake = FakeSpotify(monkeypatch, refuse={"/me/player/pause": (status, {"error": {"reason": reason, "message": message}})})
        with pytest.raises(spotify.SpotifyError) as err:
            fake.spotify.control("pause")
        assert err.value.code == code


def test_volume(monkeypatch):
    fake = FakeSpotify(monkeypatch, playing={"is_playing": True, "device": {"name": "Köket", "volume_percent": 95}})
    assert fake.spotify.volume(step=15) == 100 and fake.spotify.volume(30) == 30
    assert [params for params, _ in fake.did("/me/player/volume")] == [{"volume_percent": 100}, {"volume_percent": 30}]
    fake.playing["device"]["volume_percent"] = None
    with pytest.raises(spotify.SpotifyError) as err:
        fake.spotify.volume(step=15)
    assert err.value.code == "no_volume"


def test_the_window_in_demo(tmp_path):
    c = TestClient(main.create_app(Settings(data_dir=tmp_path, demo=True)))
    found = c.get("/api/spotify/search", params={"q": "julmusik"}).json()
    assert found["best"]["title"] == "Julmusik" and c.get("/api/spotify/search").status_code == 400
    assert c.post("/api/spotify/start", json={"what": found["best"]}).json()["speaker"]
    choices = c.get("/api/spotify/choices").json()
    assert choices["devices"] and choices["recent"]
    assert c.post("/api/spotify/speaker", json={"speaker": choices["devices"][1]["id"]}).json()["ok"]
    assert c.post("/api/spotify/volume", json={"percent": 30}).json()["volume"] == 30


def test_music_by_voice(monkeypatch, tmp_path):
    from app.assistant import Assistant
    asked = {}

    def create(**kwargs):
        asked.update(kwargs)
        return SimpleNamespace(stop_reason="tool_use", content=[SimpleNamespace(type="tool_use", name="music", input=asked["say"])],
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1))

    def ask(can=("music",), **said):
        asked["say"] = {"action": "play", "search": None, "kind": None, "volume": None, "speaker": None, **said}
        return c.post("/api/assistant", json={"text": "x", "can": list(can)}).json()

    fake = FakeSpotify(monkeypatch, [device("Köket", True), device("Vardagsrum")], playing={
        "is_playing": True, "device": {"volume_percent": 40}, "item": {"name": "Tusen bitar", "artists": [{"name": "Björn Afzelius"}]}})
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    monkeypatch.setattr(main, "Spotify", lambda *_: fake.spotify)
    c = TestClient(main.create_app(Settings(data_dir=tmp_path, access_key="k"), assistant=Assistant("key", client=client)),
                   headers={"x-dashboard-key": "k"})
    done = ask(search="julmusik", kind="playlist", speaker="vardagsrummet")["done"][0]
    assert done["title"] == "Julmusik" and done["speaker"] == "Vardagsrum"
    assert "music" in [t["name"] for t in asked["tools"]]
    assert ask(action="volume", volume="up")["done"][0]["volume"] == 55
    assert ask(action="volume", volume="30 %")["done"][0]["volume"] == 30
    assert ask(action="what")["done"][0]["title"] == "Tusen bitar"
    ask(speaker="köket")
    assert fake.did("/me/player")[-1][1] == {"device_ids": ["id-Köket"], "play": True}
    ask(action="next")
    assert fake.did("/me/player/next")
    fake.refuse["/me/player/pause"] = (403, {"error": {"reason": "PREMIUM_REQUIRED", "message": ""}})
    assert ask(action="pause")["failed"] == ["Spotify låter bara Premium-konton styras härifrån."]
    assert ask(speaker="badrummet")["failed"] == ["Spotify hittar inte den högtalaren. Den kanske sover."]
    ask(can=())
    assert "music" not in [t["name"] for t in asked["tools"]]  # a page that's older than this
    assert json.dumps(c.get("/api/voice/log").json()).count("Julmusik") == 1
