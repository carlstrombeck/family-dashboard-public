"""Spotify: what's playing in the house, searching for something else, and on which speaker.

An admin connects a Spotify account once from /setup (OAuth, authorization-code flow); the refresh
token is kept in the store, like Google's, so nobody pastes a token anywhere. The dashboard then shows
what that account is playing, on which speaker, and can pause, resume, skip, search and start music.
Spotify itself plays: on any speaker, phone or computer that shows up in its own list of devices.
Controls need Spotify Premium; without it the tile only shows what's playing.

Settings: SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET, from an app at developer.spotify.com with the
redirect URI https://<dashboard>/auth/spotify/callback.
"""

from __future__ import annotations

import base64
import logging
import re
import secrets
import time
from urllib.parse import urlencode

import requests

from .words import meant, words

log = logging.getLogger(__name__)

AUTHORIZE = "https://accounts.spotify.com/authorize"
TOKEN = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = "user-read-playback-state user-modify-playback-state user-read-currently-playing"
STORE_KEY = "spotify_token"
RECENT_KEY = "spotify_recent"  # what was started from the dashboard, newest first
SPEAKER_KEY = "spotify_speaker"  # the one used last, for when nothing is playing
KINDS = ("playlist", "track", "artist", "album")
URI = re.compile(rf"spotify:({'|'.join(KINDS)}):[A-Za-z0-9]{{1,64}}")
MAX_FOUND = 8  # of each kind; Spotify gives apps like this one at most ten
MAX_RECENT = 12
VOLUME_STEP = 15
ACTIONS = {"play": ("PUT", "/me/player/play"), "pause": ("PUT", "/me/player/pause"),
           "next": ("POST", "/me/player/next"), "previous": ("POST", "/me/player/previous")}


class SpotifyError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class Spotify:
    def __init__(self, client_id: str, client_secret: str, store):
        self.client_id = client_id
        self.client_secret = client_secret
        self.store = store

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def token(self) -> dict:
        return self.store.get(STORE_KEY) or {}

    @property
    def connected(self) -> bool:
        return self.configured and bool(self.token().get("refresh_token"))

    # -- connecting ---------------------------------------------------------------------------

    def authorization_url(self, redirect_uri: str) -> tuple[str, str]:
        state = secrets.token_urlsafe(24)
        query = urlencode({"client_id": self.client_id, "response_type": "code", "redirect_uri": redirect_uri,
                           "scope": SCOPES, "state": state, "show_dialog": "true"})
        return f"{AUTHORIZE}?{query}", state

    def _basic(self) -> str:
        return "Basic " + base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()

    def _token_request(self, data: dict) -> dict:
        resp = requests.post(TOKEN, data=data, headers={"Authorization": self._basic()}, timeout=15)
        if resp.status_code != 200:
            raise SpotifyError("spotify_auth", f"Spotify refused the sign-in ({resp.status_code}).")
        return resp.json()

    def complete(self, code: str, redirect_uri: str) -> None:
        body = self._token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri})
        self._save(body)

    def disconnect(self) -> None:
        self.store.set(STORE_KEY, {})

    def _save(self, body: dict) -> dict:
        saved = self.token()
        saved.update({
            "access_token": body["access_token"],
            "expires_at": time.time() + int(body.get("expires_in", 3600)) - 60,
            # Spotify only sometimes sends a new refresh token; keep the old one otherwise.
            "refresh_token": body.get("refresh_token") or saved.get("refresh_token"),
        })
        self.store.set(STORE_KEY, saved)
        return saved

    def _access_token(self) -> str:
        saved = self.token()
        if not saved.get("refresh_token"):
            raise SpotifyError("spotify_not_connected", "Spotify isn't connected. An admin can connect it on /setup.")
        if saved.get("access_token") and saved.get("expires_at", 0) > time.time():
            return saved["access_token"]
        body = self._token_request({"grant_type": "refresh_token", "refresh_token": saved["refresh_token"]})
        return self._save(body)["access_token"]

    # -- playing ------------------------------------------------------------------------------

    def _call(self, method: str, path: str, **kwargs) -> requests.Response:
        resp = requests.request(method, API + path, headers={"Authorization": f"Bearer {self._access_token()}"},
                                timeout=10, **kwargs)
        if resp.status_code == 401:  # the token went stale early: refresh once and try again
            saved = self.token()
            saved["expires_at"] = 0
            self.store.set(STORE_KEY, saved)
            resp = requests.request(method, API + path, headers={"Authorization": f"Bearer {self._access_token()}"},
                                    timeout=10, **kwargs)
        return resp

    def now_playing(self) -> dict:
        resp = self._call("GET", "/me/player", params={"additional_types": "episode"})
        if resp.status_code == 204 or not resp.content:
            return {"playing": False, "item": None, "device": None}
        if resp.status_code != 200:
            raise SpotifyError("spotify_error", f"Spotify didn't answer ({resp.status_code}).")
        return summarize(resp.json())

    def _do(self, method: str, path: str, **kwargs) -> None:
        """Something that changes what's playing."""
        resp = self._call(method, path, **kwargs)
        if resp.status_code in (200, 202, 204):
            return
        reason, said = _error(resp)
        log.warning("Spotify refused %s %s: %s %s %s", method, path, resp.status_code, reason, said)
        if resp.status_code == 404:
            raise SpotifyError("no_device", "Nothing is playing on Spotify right now. Start it on a speaker first.")
        if resp.status_code == 403 and reason in ("", "PREMIUM_REQUIRED") and "restriction" not in said.lower():
            raise SpotifyError("premium_required", "Spotify only lets Premium accounts be controlled from here.")
        if resp.status_code == 429:
            raise SpotifyError("spotify_busy", "Spotify asks us to wait a little. Try again in a minute.")
        raise SpotifyError("spotify_error", f"Spotify didn't do it ({resp.status_code}).")

    def control(self, action: str) -> None:
        if action not in ACTIONS:
            raise SpotifyError("bad_action", "Unknown Spotify action.")
        method, path = ACTIONS[action]
        try:
            self._do(method, path)
        except SpotifyError as exc:
            if action != "play" or exc.code != "no_device":
                raise
            self._do(method, path, params=self._on(self.speaker()))  # it fell asleep: wake the usual speaker

    # -- choosing what to play ----------------------------------------------------------------

    def search(self, query: str, kinds: tuple[str, ...] = KINDS) -> dict[str, list[dict]]:
        resp = self._call("GET", "/search", params={"q": query, "type": ",".join(kinds), "limit": MAX_FOUND})
        if resp.status_code != 200:
            reason, said = _error(resp)
            log.warning("Spotify search failed: %s %s %s", resp.status_code, reason, said)
            raise SpotifyError("spotify_busy" if resp.status_code == 429 else "spotify_error",
                               f"Spotify didn't answer ({resp.status_code}).")
        body = resp.json()
        # Some of the items can be null: things Spotify has but doesn't show to other apps.
        return {kind: [found for found in (summarize_found(kind, item) for item in (body.get(f"{kind}s") or {}).get("items") or [])
                       if found] for kind in kinds}

    def devices(self) -> list[dict]:
        resp = self._call("GET", "/me/player/devices")
        if resp.status_code != 200:
            log.warning("Spotify's list of speakers failed: %s %s %s", resp.status_code, *_error(resp))
            raise SpotifyError("spotify_error", f"Spotify didn't answer ({resp.status_code}).")
        return [{"id": d["id"], "name": d.get("name") or "", "type": d.get("type") or "", "active": bool(d.get("is_active")),
                 "volume": d.get("volume_percent")} for d in resp.json().get("devices") or [] if d.get("id") and not d.get("is_restricted")]

    def speaker(self, wanted: str = "") -> dict:
        """The one asked for by id or name, else the one that's playing, else the last one used, else the only one."""
        devices = self.devices()
        if wanted:
            found = next((n for n, d in enumerate(devices) if d["id"] == wanted), None)
            if found is None:
                found = meant(wanted, [d["name"] for d in devices])
            if found is None:  # "vardagsrummet" is the speaker called Vardagsrum
                found = next((n for n, d in enumerate(devices) if any(
                    len(a) > 2 and len(b) > 2 and (a.startswith(b) or b.startswith(a)) for a in words(d["name"]) for b in words(wanted))), None)
            if found is None:
                raise SpotifyError("no_such_speaker", "Spotify can't find that speaker. It may be asleep.")
            return devices[found]
        if not devices:
            raise SpotifyError("no_device", "Spotify can't find any speaker that's awake. Open Spotify on one first.")
        last = self.store.get(SPEAKER_KEY) or {}
        usual = [d for d in devices if d["active"]] or [d for d in devices if d["id"] == last.get("id")] or [
            d for d in devices if d["name"] == last.get("name")]
        if not usual and len(devices) > 1:
            raise SpotifyError("pick_speaker", "Which speaker? Pick one in the Spotify window.")
        return (usual or devices)[0]

    def _on(self, device: dict) -> dict:
        if self.store.get(SPEAKER_KEY) != {"id": device["id"], "name": device["name"]}:
            self.store.set(SPEAKER_KEY, {"id": device["id"], "name": device["name"]})
        return {"device_id": device["id"]}

    def start(self, what: dict, wanted: str = "") -> dict:
        """Play something search() found. Returns the speaker."""
        uri, album = str(what.get("uri") or ""), str(what.get("album") or "")
        match = URI.fullmatch(uri)
        if not match or (album and not URI.fullmatch(album)):
            raise SpotifyError("bad_uri", "That can't be played.")
        if match[1] != "track":
            body = {"context_uri": uri}
        elif album:  # and go on with the rest of the album, rather than fall silent after one song
            body = {"context_uri": album, "offset": {"uri": uri}}
        else:
            body = {"uris": [uri]}
        device = self.speaker(wanted)
        self._do("PUT", "/me/player/play", params=self._on(device), json=body)
        entry = {key: str(what.get(key) or "")[:300] for key in ("uri", "album", "title", "by", "image")} | {"kind": match[1]}
        if not entry["image"].startswith("https://"):
            entry["image"] = ""
        self.store.set(RECENT_KEY, {"items": [entry, *(r for r in self.recent() if r["uri"] != uri)][:MAX_RECENT]})
        return device

    def recent(self) -> list[dict]:
        return list((self.store.get(RECENT_KEY) or {}).get("items") or [])

    def move(self, wanted: str) -> dict:
        """Play on another speaker."""
        device = self.speaker(wanted)
        self._do("PUT", "/me/player", json={"device_ids": [device["id"]], "play": True})
        self._on(device)
        return device

    def volume(self, percent: int | None = None, step: int = 0) -> int:
        """Set it, or change it a step up or down. Returns what it became."""
        if percent is None:
            now = (self.now_playing()["device"] or {}).get("volume")
            if now is None:
                raise SpotifyError("no_volume", "The volume of that speaker can't be changed from here.")
            percent = now + step
        percent = min(max(int(percent), 0), 100)
        self._do("PUT", "/me/player/volume", params={"volume_percent": percent})
        return percent


def _error(resp: requests.Response) -> tuple[str, str]:
    """Spotify's reason and message, e.g. ("PREMIUM_REQUIRED", "Player command failed: Premium required")."""
    try:
        error = resp.json()["error"]
        return str(error.get("reason") or ""), str(error.get("message") or "")[:200]
    except (ValueError, KeyError, TypeError, AttributeError):
        return "", ""


def summarize_found(kind: str, item: dict | None) -> dict | None:
    if not item or not URI.fullmatch(str(item.get("uri") or "")) or not item.get("name"):
        return None
    album = item.get("album") or {}
    images = (album if kind == "track" else item).get("images") or []
    by = ((item.get("owner") or {}).get("display_name") or "" if kind == "playlist"
          else ", ".join(a.get("name", "") for a in item.get("artists") or []))
    image = (images[1] if len(images) > 1 else images[0]).get("url") if images else ""
    return {"kind": kind, "uri": item["uri"], "album": album.get("uri") or "" if kind == "track" else "",
            "title": item["name"], "by": by, "image": image or ""}


# A kind of music rather than a name. There are artists and albums called "Julmusik" too, but nobody means them.
A_KIND = re.compile(r"musik|music|visor|låtar|sånger|songs|\bhits\b|spellist|playlist|\bmix\b"
                    r"|^(jul|christmas|jazz|rock|pop|disco|soul|blues|metal|schlager|klassiskt|lugnt|party|fest|dans|barn|disney)$", re.IGNORECASE)


def best(found: dict[str, list[dict]], query: str, kind: str | None = None) -> dict | None:
    """What to play right away: the kind asked for, else whatever is called exactly that, else a playlist."""
    query = query.strip()
    if not kind and A_KIND.search(query):
        kind = "playlist"
    if kind and found.get(kind):
        return found[kind][0]
    for exact in ("artist", "track", "album"):
        for item in found.get(exact) or []:
            if item["title"].casefold().strip() == query.casefold():
                return item
    return next((found[k][0] for k in KINDS if found.get(k)), None)


def summarize(player: dict) -> dict:
    item = player.get("item") or {}
    device = player.get("device") or {}
    if item.get("type") == "episode":
        images = item.get("images") or (item.get("show") or {}).get("images") or []
        artist = (item.get("show") or {}).get("name", "")
    else:
        images = (item.get("album") or {}).get("images") or []
        artist = ", ".join(a.get("name", "") for a in item.get("artists") or [])
    # The second-largest picture (about 300 px) is plenty for the tile.
    image = (images[1] if len(images) > 1 else images[0])["url"] if images else None
    return {
        "playing": bool(player.get("is_playing")),
        "item": {"title": item.get("name", ""), "artist": artist, "image": image,
                 "duration": item.get("duration_ms"), "url": (item.get("external_urls") or {}).get("spotify")} if item else None,
        "progress": player.get("progress_ms"),
        "device": {"name": device.get("name", ""), "type": device.get("type", ""),
                   "volume": device.get("volume_percent")} if device else None,
    }
