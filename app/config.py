"""Settings, read once from environment variables (see .env.example)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


def _bool(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _list(value: str | None) -> tuple[str, ...]:
    return tuple(part.strip() for part in (value or "").split(",") if part.strip())


@dataclass(frozen=True)
class Settings:
    access_key: str = ""
    frame_key: str = ""  # lets a TV read what it shows, and nothing else
    data_dir: Path = Path("data")
    demo: bool = False
    title: str = ""
    language: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""
    # Spotify tile: an app at developer.spotify.com; the account itself is connected on /setup.
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8080/auth/google/callback"
    google_refresh_token: str = ""

    calendars: tuple[str, ...] = ()
    default_calendar: str = ""  # where events go unless another calendar is named

    keep_email: str = ""
    keep_master_token: str = ""
    keep_lists: tuple[str, ...] = ("family",)  # or "shared", or note titles

    supabase_url: str = ""
    supabase_key: str = ""
    # Set on Vercel: the dashboard is on the public internet and has no persistent disk.
    serverless: bool = False

    # Weather (Open-Meteo); off unless a place is set.
    weather_lat: float | None = None
    weather_lon: float | None = None
    weather_place: str = ""
    # EuroBonus points read from Gmail.
    eurobonus: bool = True
    # Voice commands ("ASCA, lägg till mjölk i inköpslistan") are read by Claude.
    anthropic_key: str = ""
    assistant_name: str = "ASCA"  # the wake word
    assistant_aliases: tuple[str, ...] = ()  # how speech recognition tends to mishear it
    # Split, the companion cost-sharing app: its two people as (id, name), first person first.
    split_people: tuple[tuple[str, str], ...] = ()
    split_ratio_column: str = "first_ratio_ppm"  # where Split keeps the first person's share
    finances_url: str = ""  # a "Family finances" link in the balances panel
    # Approving Split entries on the kitchen iPad: the Split app's address and the secret it shares with us.
    kitchen_secret: str = ""
    # An "ASCA" button in the header to the family's other apps, for the listed accounts (empty: everyone).
    apps_url: str = ""
    # A countdown in the right-hand column: an ISO date-time with offset and its text. Kept in settings,
    # not in the code, since it may be private family news.
    countdown_to: str = ""
    countdown_from: str = ""  # optional start: shows days done and how far along it is
    countdown_weeks_from: str = ""  # optional day (YYYY-MM-DD): also shows the whole weeks and days since then, "3+2"
    # Upcoming trips: anywhere but home (default WEATHER_PLACE), read from the connected account's flights
    # and from one calendar (default DEFAULT_CALENDAR) for trains and days away.
    trips_home: str = ""
    trips_calendar: str = ""
    countdown_label: str = ""
    apps_for: tuple[str, ...] = ()
    # When the always-on screen dims to a dark clock until someone touches it: (from hour, to hour), or none.
    night: tuple[int, int] | None = (23, 6)
    # Who eats and what to avoid, for the dinner suggestions. A setting since it's about the family.
    dinner_notes: str = ""
    # The child that "Our day" says good morning to, and what it calls the two in SPLIT_PEOPLE: ("alex", "mum").
    child_name: str = ""
    child_says: tuple[tuple[str, str], ...] = ()

    # Google accounts that are always admins; more members can live in the dashboard_members table.
    admins: tuple[str, ...] = ()
    session_secret: str = ""

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @property
    def weather_configured(self) -> bool:
        return self.weather_lat is not None and self.weather_lon is not None

    @property
    def keep_configured(self) -> bool:
        return bool(self.keep_email and self.keep_master_token)


def _hours(value: str | None, default: tuple[int, int] | None) -> tuple[int, int] | None:
    """ "23-6" is from 23:00 to 06:00; anything else that's set, such as "off", is never."""
    if not (value or "").strip():
        return default
    start, _, end = value.partition("-")
    try:
        hours = int(start), int(end)
    except ValueError:
        return None
    return hours if hours[0] != hours[1] and all(0 <= h <= 23 for h in hours) else None


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value and value.strip() else None
    except ValueError:
        return None


# How Safari's Swedish speech recognition tends to hear the default wake word.
# How Swedish (and English) speech recognition tends to hear "ASCA". The iPad also accepts words that
# sound alike at the start of a sentence (public/app.js, wakeAt), so this list is the common cases.
ASCA_ALIASES = (
    "aska", "askan", "asker", "asket", "aske", "ask a", "ask her", "ascha", "ascar", "aşka",
    "oska", "haska", "asta", "astra", "arska", "assa", "aksa", "asga", "esca", "eska",
)


def _aliases(env: Mapping[str, str]) -> tuple[str, ...]:
    if (env.get("ASSISTANT_ALIASES") or "").strip():
        return tuple(a.lower() for a in _list(env.get("ASSISTANT_ALIASES")))
    return ASCA_ALIASES if (env.get("ASSISTANT_NAME") or "ASCA").strip().upper() == "ASCA" else ()


def _people(value: str | None) -> tuple[tuple[str, str], ...]:
    """SPLIT_PEOPLE="alex=Alex,sam=Sam": Split's person ids and names. Anything but two turns Split off."""
    pairs = []
    for part in _list(value):
        pid, _, name = part.partition("=")
        pairs.append((pid.strip().lower(), (name or pid).strip()))
    return tuple(pairs) if len(pairs) == 2 else ()


def _redirect_uri(env: Mapping[str, str], default: str) -> str:
    if env.get("GOOGLE_REDIRECT_URI", "").strip():
        return env["GOOGLE_REDIRECT_URI"].strip()
    production_host = env.get("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
    if production_host:
        return f"https://{production_host}/auth/google/callback"
    return default


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    defaults = Settings()
    return Settings(
        access_key=env.get("DASHBOARD_ACCESS_KEY", "").strip(),
        frame_key=env.get("FRAME_KEY", "").strip(),
        data_dir=Path(env.get("DATA_DIR") or defaults.data_dir),
        demo=_bool(env.get("DEMO_MODE")),
        title=env.get("DASHBOARD_TITLE", "").strip(),
        language=env.get("DASHBOARD_LANGUAGE", "").strip().lower(),
        google_client_id=env.get("GOOGLE_CLIENT_ID", "").strip(),
        google_client_secret=env.get("GOOGLE_CLIENT_SECRET", "").strip(),
        spotify_client_id=env.get("SPOTIFY_CLIENT_ID", "").strip(),
        spotify_client_secret=env.get("SPOTIFY_CLIENT_SECRET", "").strip(),
        google_redirect_uri=_redirect_uri(env, defaults.google_redirect_uri),
        google_refresh_token=env.get("GOOGLE_REFRESH_TOKEN", "").strip(),
        calendars=_list(env.get("CALENDARS")),
        default_calendar=env.get("DEFAULT_CALENDAR", "").strip(),
        keep_email=env.get("KEEP_EMAIL", "").strip(),
        keep_master_token=env.get("KEEP_MASTER_TOKEN", "").strip(),
        keep_lists=_list(env.get("KEEP_LISTS")) or defaults.keep_lists,
        supabase_url=env.get("SUPABASE_URL", "").strip(),
        supabase_key=(env.get("SUPABASE_SECRET_KEY") or env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip(),
        serverless=bool(env.get("VERCEL")),
        admins=tuple(e.lower() for e in _list(env.get("DASHBOARD_ADMINS"))),
        session_secret=env.get("SESSION_SECRET", "").strip(),
        weather_lat=_float(env.get("WEATHER_LAT")),
        weather_lon=_float(env.get("WEATHER_LON")),
        weather_place=env.get("WEATHER_PLACE", "").strip(),
        eurobonus=(env.get("SHOW_EUROBONUS") or "true").strip().lower() not in {"0", "false", "no", "off"},
        anthropic_key=env.get("ANTHROPIC_API_KEY", "").strip(),
        assistant_name=(env.get("ASSISTANT_NAME") or defaults.assistant_name).strip(),
        assistant_aliases=_aliases(env),
        split_people=_people(env.get("SPLIT_PEOPLE")),
        split_ratio_column=(env.get("SPLIT_RATIO_COLUMN") or defaults.split_ratio_column).strip(),
        finances_url=env.get("FINANCES_URL", "").strip(),
        kitchen_secret=env.get("KITCHEN_SECRET", "").strip(),
        apps_url=env.get("APPS_URL", "").strip(),
        apps_for=tuple(e.lower() for e in _list(env.get("APPS_FOR"))),
        countdown_to=env.get("COUNTDOWN_TO", "").strip(),
        countdown_from=env.get("COUNTDOWN_FROM", "").strip(),
        countdown_weeks_from=env.get("COUNTDOWN_WEEKS_FROM", "").strip(),
        trips_home=env.get("TRIPS_HOME", "").strip(),
        trips_calendar=env.get("TRIPS_CALENDAR", "").strip(),
        countdown_label=env.get("COUNTDOWN_LABEL", "").strip(),
        dinner_notes=env.get("DINNER_NOTES", "").strip(),
        child_name=env.get("CHILD_NAME", "").strip(),
        child_says=_people(env.get("CHILD_SAYS")),
        night=_hours(env.get("NIGHT_HOURS"), defaults.night),
    )
