"""Spotify: what's playing in the house, with play/pause and skip.

An admin connects a Spotify account once from /setup (OAuth, authorization-code flow); the refresh
token is kept in the store, like Google's, so nobody pastes a token anywhere. The dashboard then shows
what that account is playing, on which speaker, and can pause, resume and skip. Controls need Spotify
Premium; without it the tile only shows what's playing.

Settings: SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET, from an app at developer.spotify.com with the
redirect URI https://<dashboard>/auth/spotify/callback.
"""

from __future__ import annotations

import base64
import secrets
import time
from urllib.parse import urlencode

import requests

AUTHORIZE = "https://accounts.spotify.com/authorize"
TOKEN = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = "user-read-playback-state user-modify-playback-state user-read-currently-playing"
STORE_KEY = "spotify_token"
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

    def control(self, action: str) -> None:
        if action not in ACTIONS:
            raise SpotifyError("bad_action", "Unknown Spotify action.")
        method, path = ACTIONS[action]
        resp = self._call(method, path)
        if resp.status_code in (200, 202, 204):
            return
        if resp.status_code == 404:
            raise SpotifyError("no_device", "Nothing is playing on Spotify right now. Start it on a speaker first.")
        if resp.status_code == 403:
            raise SpotifyError("premium_required", "Spotify only lets Premium accounts be controlled from here.")
        raise SpotifyError("spotify_error", f"Spotify didn't do it ({resp.status_code}).")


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
