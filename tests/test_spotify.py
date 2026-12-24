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
