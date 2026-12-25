"""HTTP API + static front end for the kitchen dashboard."""

from __future__ import annotations

import html
import logging
import os
import re
import secrets
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from datetime import time as clock_time
from pathlib import Path
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from fastapi import Body, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import accounts, demo, gcal, trips, weather
from .assistant import Assistant, AssistantError
from .voicelog import VoiceLog, describe_sv, is_undo, public
from .auth import REFRESH_AFTER, SESSION_COOKIE, SESSION_DAYS, Members, make_session, read_session, session_key
from .cache import TTLCache
from .config import Settings, load_settings
from .dayplan import DayPlan
from .dinners import DinnerError, Dinners, suggest
from .groceries import add_up, section, shop_order, worth_sorting
from .gkeep import MAX_SHARED_NOTES, ItemNotFound, KeepError, KeepLists
from .google_auth import AuthError, GoogleAuth, NotConnected, is_revoked, parse_redirect_url
from .layout import Layouts
from .store import Store, StoreError, make_store, split_balance, split_waiting
from .spotify import VOLUME_STEP, Spotify, SpotifyError
from .spotify import best as best_music
from .words import mentions

log = logging.getLogger(__name__)

# On Vercel the CDN serves public/ itself; locally and in Docker FastAPI does.
STATIC_DIR = Path(__file__).resolve().parent.parent / "public"
COOKIE = "fd_key"
COOKIE_MAX_AGE = 10 * 365 * 24 * 3600
OAUTH_COOKIE = "fd_oauth"
SPOTIFY_COOKIE = "fd_spotify"
NEXT_COOKIE = "fd_next"
MAX_RANGE = timedelta(days=42)
MAX_EVENT_LENGTH = timedelta(days=31)
SPLIT_CACHE = "split_balance"
STOCKHOLM = ZoneInfo("Europe/Stockholm")
SHOPPING_LIST = re.compile(r"ink[öo]p|handl|shopping|grocer", re.IGNORECASE)
FAILED_SV = {"event": "Kunde inte lägga till händelsen i kalendern.", "list_items": "Kunde inte lägga till i listan.",
             "list_ticked": "Kunde inte bocka av i listan.", "expense": "Kunde inte spara utgiften i Split.",
             "list_sorted": "Kunde inte sortera listan.", "dinner_shop": "Kunde inte lägga varorna på listan."}
SPOTIFY_SV = {"no_device": "Spotify hittar ingen högtalare som är vaken. Öppna Spotify på en av dem först.",
              "no_such_speaker": "Spotify hittar inte den högtalaren. Den kanske sover.",
              "pick_speaker": "Vilken högtalare? Välj en i Spotify-fönstret.",
              "no_volume": "Volymen på den högtalaren går inte att ändra härifrån.",
              "premium_required": "Spotify låter bara Premium-konton styras härifrån.",
              "spotify_not_connected": "Spotify är inte kopplat.",
              "spotify_busy": "Spotify vill att vi väntar en stund. Försök igen om en minut."}
ON_THE_PAGE = frozenset({"tick", "look_up", "timer", "screen", "sort", "shop", "remind", "music"})  # voice commands a page says it can show or carry out
MAX_FOUND = 4  # events shown for "när är tandläkaren"
CHECKLISTS_CACHE = "voice_checklists"
KEEP_HIDDEN = "keep_hidden"  # store key: ids of family notes an admin hid on /setup
EUROBONUS_MANUAL = "eurobonus_manual"  # store key: a balance typed in on /setup, {"value", "updated"}


class NewEvent(BaseModel):
    calendar: str
    title: str = Field(max_length=200)
    allDay: bool = False
    start: str  # all-day: YYYY-MM-DD; otherwise an ISO date-time with UTC offset
    end: str | None = None  # all-day: last day (inclusive); otherwise the end time
    location: str = Field("", max_length=200)


def _event_body(event: NewEvent) -> dict:
    title = " ".join(event.title.split())
    if not title:
        raise ApiError(400, "empty", "Give the event a name.")
    try:
        if event.allDay:
            first = date.fromisoformat(event.start)
            last = date.fromisoformat(event.end) if event.end else first
            start, end = first, last + timedelta(days=1)
        else:
            start = datetime.fromisoformat(event.start)
            end = datetime.fromisoformat(event.end) if event.end else start + timedelta(hours=1)
            if start.tzinfo is None or end.tzinfo is None:
                raise ValueError("no UTC offset")
    except ValueError as exc:
        raise ApiError(400, "bad_time", "Pick a valid date and time.") from exc
    if end <= start:
        raise ApiError(400, "bad_time", "The event has to end after it starts.")
    if end - start > MAX_EVENT_LENGTH:
        raise ApiError(400, "bad_time", "Events can be at most 31 days long.")
    return gcal.event_body(title, start, end, " ".join(event.location.split()))


def default_first(calendars: list[dict], default: str) -> list[dict]:
    """The default calendar (matched by id or name) first; the assistant uses the first one unless told otherwise."""
    key = default.casefold()
    return sorted(calendars, key=lambda c: not key or key not in (c["id"].casefold(), c["name"].casefold()))


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _google_error_message(exc: requests.HTTPError) -> str:
    try:
        return exc.response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return f"HTTP {exc.response.status_code}"


def _is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", request.url.scheme)
    return forwarded.split(",")[0].strip() == "https"


def create_app(
    settings: Settings | None = None, keep_factory: Callable | None = None, store: Store | None = None,
    assistant: Assistant | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    store = store or make_store(settings)
    google = GoogleAuth(settings, store)
    spotify = Spotify(settings.spotify_client_id, settings.spotify_client_secret, store)
    cache = TTLCache()

    def hidden_notes() -> frozenset[str]:
        return cache.get_or_set(KEEP_HIDDEN, 60, lambda: frozenset((store.get(KEEP_HIDDEN) or {}).get("ids", [])))

    keep: KeepLists | None = None
    if settings.keep_configured and not settings.demo:
        extra = {"keep_factory": keep_factory} if keep_factory else {}
        keep = KeepLists(
            settings.keep_email, settings.keep_master_token, settings.keep_lists, hidden=hidden_notes, **extra
        )

    if assistant is None and settings.anthropic_key:
        assistant = Assistant(settings.anthropic_key, name=settings.assistant_name,
                              aliases=settings.assistant_aliases, people=dict(settings.split_people))
    voice_log = VoiceLog(store)
    plan_people = settings.split_people or ((("alex", "Alex"), ("sam", "Sam")) if settings.demo else ())
    day_plan = DayPlan(store, plan_people) if plan_people else None
    layouts = Layouts(store)
    dinners: Dinners | None = None
    if settings.demo or settings.anthropic_key:
        dinners = Dinners(store, demo.dinners if settings.demo else
                          lambda days, recent, wish: suggest(settings.anthropic_key, days, recent, settings.dinner_notes, wish))

    app = FastAPI(title="Family dashboard", docs_url=None, redoc_url=None, openapi_url=None)

    # -- who is asking ----------------------------------------------------------------------
    #
    # Family members sign in with Google (DASHBOARD_ADMINS + the dashboard_members table). The
    # optional access key is a shared admin password for installs without Google sign-in. A home
    # install with neither stays open to its local network; on Vercel that's never allowed.

    members = Members(settings, store)
    signing_key = session_key(settings) if settings.google_configured else b""
    login_enabled = settings.google_configured and members.possible

    def identity(request: Request) -> tuple[str, str, int | None] | None:
        """(who, role, session issued-at) or None."""
        if login_enabled:
            session = read_session(signing_key, request.cookies.get(SESSION_COOKIE, ""))
            if session:
                role = members.role(session[0])
                if role:
                    return session[0], role, session[1]
        if settings.frame_key and request.method == "GET" and request.url.path in tv_paths:
            if secrets.compare_digest(request.headers.get("x-dashboard-key", "").encode(), settings.frame_key.encode()):
                return "TV", "tv", None
        if settings.access_key:
            supplied = request.cookies.get(COOKIE) or request.headers.get("x-dashboard-key") or ""
            if secrets.compare_digest(supplied.encode(), settings.access_key.encode()):
                return "access key", "admin", None
        if not login_enabled and not settings.access_key and not settings.serverless:
            return "local network", "admin", None
        return None

    def set_session(response, request: Request, email: str) -> None:
        response.set_cookie(
            SESSION_COOKIE, make_session(signing_key, email), max_age=SESSION_DAYS * 86400,
            httponly=True, samesite="lax", secure=_is_https(request),
        )

    # What the family's TV shows. Its key opens these for reading and counts as no key everywhere else.
    tv_paths = {f"/api/{name}" for name in ("config", "calendar", "weather", "plan", "dinners", "trips", "lists")}
    open_paths = {"/api/health", "/api/unlock", "/auth/login", "/auth/logout", "/auth/google/callback"}
    admin_paths = ("/setup", "/auth/google/start", "/auth/google/paste", "/auth/spotify")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        who = None
        if path.startswith(("/api/", "/auth/", "/setup")) and path not in open_paths:
            who = identity(request)
            if who is None:
                if settings.serverless and not login_enabled and not settings.access_key:
                    message = ("Sign-in isn't set up: add GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and "
                               "DASHBOARD_ADMINS to the Vercel project's environment variables, then redeploy.")
                    if path.startswith("/api/"):
                        return JSONResponse({"error": {"code": "signin_not_configured", "message": message}}, 503)
                    return HTMLResponse(f"<p>{html.escape(message)}</p>", 503)
                if path.startswith("/api/"):
                    return JSONResponse({"error": {
                        "code": "signin_required", "message": "Sign in to see the dashboard.",
                        "methods": {"google": login_enabled, "key": bool(settings.access_key)},
                    }}, 401)
                return RedirectResponse(f"/?next={quote(path)}", 303)
            if path.startswith(admin_paths) and who[1] != "admin":
                return HTMLResponse("<p>Only dashboard admins can open this page.</p>", 403)
            request.state.user = who
        response = await call_next(request)
        if who and who[2] is not None and time.time() - who[2] > REFRESH_AFTER:
            set_session(response, request, who[0])  # keep active devices signed in
        if not path.startswith("/api/"):
            # iOS home-screen apps cache hard; always revalidate so updates show up.
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, exc: ApiError):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, exc.status)

    # Which version is running, so open dashboards can reload themselves when a new one is out.
    version = os.environ.get("VERCEL_GIT_COMMIT_SHA") or os.environ.get("VERCEL_DEPLOYMENT_ID") or ""

    @app.get("/api/health")
    def health():
        return JSONResponse({"ok": True, "version": version[:12] or None}, headers={"Cache-Control": "no-store"})

    @app.post("/api/unlock")
    def unlock(request: Request, key: str = Body(..., embed=True)):
        if not settings.access_key:
            raise ApiError(404, "no_key", "This dashboard uses Google sign-in.")
        if not secrets.compare_digest(key.strip().encode(), settings.access_key.encode()):
            time.sleep(1)  # slow down guessing
            raise ApiError(401, "wrong_key", "That key doesn't match.")
        response = JSONResponse({"ok": True})
        response.set_cookie(
            COOKIE, settings.access_key, max_age=COOKIE_MAX_AGE, httponly=True, samesite="lax",
            secure=_is_https(request),
        )
        return response

    @app.get("/auth/login")
    def login(request: Request, next: str = "/"):
        if not login_enabled:
            return RedirectResponse("/?signin_error=" + quote("Google sign-in isn't set up on this dashboard."), 303)
        url, nonce = google.authorization_url("login")
        response = RedirectResponse(url, 303)
        secure = _is_https(request)
        response.set_cookie(OAUTH_COOKIE, nonce, max_age=900, httponly=True, samesite="lax", secure=secure)
        safe_next = next if next.startswith("/") and not next.startswith("//") else "/"
        response.set_cookie(NEXT_COOKIE, safe_next, max_age=900, httponly=True, samesite="lax", secure=secure)
        return response

    @app.post("/auth/logout")
    def logout():
        response = RedirectResponse("/", 303)
        response.delete_cookie(SESSION_COOKIE)
        response.delete_cookie(COOKIE)
        return response

    # -- dashboard data -----------------------------------------------------------------------

    def with_google(fn: Callable):
        try:
            return fn(google.session())
        except NotConnected as exc:
            raise ApiError(503, "google_not_connected", str(exc)) from exc
        except StoreError as exc:
            raise ApiError(502, "storage_error", str(exc)) from exc
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 401:
                google.forget_session()
            raise ApiError(502, "google_error", _google_error_message(exc)) from exc
        except requests.RequestException as exc:
            raise ApiError(502, "network", "Could not reach Google.") from exc
        except Exception as exc:
            if is_revoked(exc):
                google.forget_session()
                raise ApiError(
                    503, "google_not_connected", "Google access expired or was revoked. Reconnect on /setup."
                ) from exc
            raise

    def calendar_list(session) -> list[dict]:
        return cache.get_or_set("calendar_list", 1800, lambda: gcal.list_calendars(session))

    @app.get("/api/config")
    def config(request: Request):
        who, role, _ = request.state.user
        if role == "tv":
            return {"language": settings.language, "plan": dict(plan_people) or None}
        return {
            "user": {"name": who, "role": role},
            "title": settings.title,
            "language": settings.language,
            "demo": settings.demo,
            "google": {"configured": google.configured, "connected": google.connected},
            "keep": {"configured": keep is not None, "lists": list(settings.keep_lists)},
            "weather": settings.demo or settings.weather_configured,
            "accounts": settings.eurobonus or settings.supabase_configured,
            "assistant": assistant is not None and {"name": assistant.name, "aliases": list(settings.assistant_aliases)},
            "split": dict(settings.split_people) or None,
            "financesUrl": settings.finances_url,
            "appsUrl": settings.apps_url if not settings.apps_for or who.lower() in settings.apps_for else None,
            "spotify": settings.demo or spotify.connected,
            "plan": dict(plan_people) or None,
            "dinners": dinners is not None,
            "countdown": {"to": settings.countdown_to, "from": settings.countdown_from or None,
                          "weeksFrom": settings.countdown_weeks_from or None,
                          "label": settings.countdown_label} if settings.countdown_to else None,
            "defaultCalendar": settings.default_calendar or None,
            "night": settings.night,
            "child": {"name": settings.child_name, "says": dict(settings.child_says)} if settings.child_name or settings.child_says else None,
        }

    @app.get("/api/pulse")
    def pulse(start: str):
        """The small things that change now and then, in one request: screens that are always on ask every minute."""
        return {
            "version": version[:12] or None,
            "layouts": with_store(layouts.all),
            "plan": with_store(lambda: day_plan.days(parse_day(start), 14)) if day_plan else None,
        }

    @app.get("/api/calendar")
    def calendar(start: str, end: str):
        try:
            time_min, time_max = datetime.fromisoformat(start), datetime.fromisoformat(end)
        except ValueError as exc:
            raise ApiError(400, "bad_range", "start and end must be ISO 8601 date-times.") from exc
        if time_min.tzinfo is None or time_max.tzinfo is None:
            raise ApiError(400, "bad_range", "start and end need a UTC offset.")
        if not timedelta(0) < time_max - time_min <= MAX_RANGE:
            raise ApiError(400, "bad_range", "The range must be between 0 and 42 days.")
        if settings.demo:
            return demo.calendar(time_min, time_max)

        def load(session):
            chosen, missing = gcal.choose_calendars(calendar_list(session), settings.calendars)
            result = gcal.fetch_all(session, chosen, time_min, time_max)
            result["errors"] += [{"calendar": name, "error": "not_found"} for name in missing]
            return result

        result = cache.get_or_set(("events", start, end), 60, lambda: with_google(load))
        return {**result, "canAdd": google.can_add_events}

    @app.get("/api/trips")
    def upcoming_trips() -> dict:
        if settings.demo:
            return demo.trips()
        now = datetime.now().astimezone()
        home = settings.trips_home or settings.weather_place

        def load(session):
            wanted = settings.trips_calendar or settings.default_calendar
            chosen = gcal.choose_calendars(calendar_list(session), [wanted])[0] if wanted else []
            return trips.fetch_events(session, chosen[0].id if chosen else None, now)

        events = cache.get_or_set("trip_events", 600, lambda: with_google(load))
        return {"trips": trips.group_trips(events, home, now)}

    # -- who does what tomorrow, and what's for dinner ----------------------------------------

    def parse_day(value: str) -> date:
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ApiError(400, "bad_date", "Pick a valid date.") from exc

    def with_store(fn: Callable):
        try:
            return fn()
        except StoreError as exc:
            log.warning("Store: %s", exc)
            raise ApiError(502, "store_error", "Kunde inte spara. Försök igen.") from exc

    def planner() -> DayPlan:
        if day_plan is None:
            raise ApiError(404, "plan_off", "Set SPLIT_PEOPLE to plan who does what.")
        return day_plan

    @app.get("/api/plan")
    def plan_days(start: str, days: int = 14):
        return {"days": with_store(lambda: planner().days(parse_day(start), days))}

    @app.put("/api/plan/{day}")
    def plan_day(day: str, field: str = Body(..., embed=True), value: str | None = Body(None, embed=True)):
        chosen = parse_day(day)
        try:
            with_store(lambda: planner().set(chosen, {field: value}))
        except ValueError as exc:
            raise ApiError(400, "bad_choice", "That can't be chosen.") from exc
        return with_store(lambda: planner().days(chosen, 1))[0]

    # How the tiles are arranged. Shared by everyone's screens of the same kind (public/layout.js).

    @app.get("/api/layout")
    def saved_layouts():
        return {"layouts": with_store(layouts.all)}

    @app.put("/api/layout/{screen}")
    def save_layout(screen: str, layout: dict | None = Body(None, embed=True)):
        try:
            return {"layouts": with_store(lambda: layouts.put(screen, layout))}
        except ValueError as exc:
            raise ApiError(400, "bad_layout", "That layout can't be saved.") from exc

    def with_dinners(fn: Callable):
        if dinners is None:
            raise ApiError(404, "dinners_off", "Set ANTHROPIC_API_KEY for dinner suggestions.")
        try:
            return with_store(lambda: fn(dinners))
        except DinnerError as exc:
            raise ApiError(502, "dinner_error", str(exc)) from exc

    def today_here() -> date:
        return datetime.now(STOCKHOLM).date()

    def upcoming_dinners(suggest: bool = True) -> dict:
        def load():
            try:
                away = upcoming_trips()["trips"]
            except (ApiError, requests.RequestException):
                away = []  # better a dinner too many than none
            return with_dinners(lambda d: d.upcoming(today_here(), lambda day: trips.away_for_dinner(away, day), suggest))
        return {"dinners": load()}

    @app.get("/api/dinners")
    def dinners_to_show(request: Request):
        return upcoming_dinners(suggest=request.state.user[1] != "tv")  # new ones cost money: the TV shows what's planned

    def planned_dinners() -> dict[str, str]:
        """The coming dishes that are decided or suggested already, for a voice command."""
        if dinners is None:
            return {}
        try:
            return with_dinners(lambda d: d.titles([today_here() + timedelta(days=n) for n in range(61)]))
        except ApiError:
            return {}  # most commands are about something else

    @app.post("/api/dinners/{day}/swap")
    def swap_dinner(day: str, wish: str = Body("", embed=True)):
        chosen = parse_day(day)
        if not today_here() <= chosen <= today_here() + timedelta(days=60):
            raise ApiError(400, "bad_date", "Pick a day in the next two months.")
        dish, before = with_dinners(lambda d: d.change(chosen, today_here(), " ".join(wish.split())[:120]))
        return {"date": day, "before": before, **dish}

    @app.post("/api/dinners/shop")
    def shop_for(days: list[str] = Body(embed=True, max_length=14)):
        """Put what these dinners need on the shopping list, each thing once, apart from what's there already."""
        dishes = {day: with_dinners(lambda d: d.get(parse_day(day))) for day in days}
        dishes = {day: dish for day, dish in dishes.items() if dish}
        if not dishes:
            raise ApiError(404, "no_dinner", "Ingen middag är planerad den dagen." if len(days) == 1 else "Inga middagar är planerade.")
        shown = [lst for lst in with_keep(lambda k: k.lists())
                 if lst.get("id") and lst.get("kind", "list") == "list" and not lst.get("error")]
        target = next((lst for lst in shown if SHOPPING_LIST.search(lst["title"])), None)
        if target is None:
            raise ApiError(404, "no_shopping_list", "Hittar ingen inköpslista.")
        name = lambda text: text.split(",")[0].strip().casefold()
        there = {name(i["text"]) for i in target["items"] if not i["checked"]}
        items = [i for i in add_up([i for dish in dishes.values() for i in dish["ingredients"]]) if name(i) not in there]
        added = with_keep(lambda k: k.add_items(target["id"], items))[1] if items else []
        for day, dish in dishes.items():
            with_dinners(lambda d: d.put(parse_day(day), {**dish, "shopped": True}, today_here()))
        return {"days": list(dishes), "list": target["title"], "list_id": target["id"], "items": items,
                "ids": [a["id"] for a in added if a["was"] is None], "ticked": [a["id"] for a in added if a["was"] == "ticked"]}

    @app.post("/api/dinners/shop/undo")
    def undo_shop_for(days: list[str] = Body(max_length=14), list_id: str = Body(), ids: list[str] = Body(max_length=150),
                      ticked: list[str] = Body([], max_length=150)):
        with_keep(lambda k: k.take_back(list_id, delete=ids, tick=ticked))
        for day in days:
            if dish := with_dinners(lambda d: d.get(parse_day(day))):
                with_dinners(lambda d: d.put(parse_day(day), {**dish, "shopped": False}, today_here()))
        return {"ok": True}

    # Pages from before "shop for all of them" (December 2026) ask for one day at a time.
    @app.post("/api/dinners/{day}/shop")
    def shop_for_dinner(day: str):
        return shop_for([day])

    @app.post("/api/dinners/{day}/shop/undo")
    def undo_shop_for_dinner(day: str, list_id: str = Body(), ids: list[str] = Body(max_length=50),
                             ticked: list[str] = Body([], max_length=50)):
        return undo_shop_for([day], list_id, ids, ticked)

    def forget_events() -> None:
        cache.discard(lambda key: isinstance(key, tuple) and key[0] == "events")

    @app.post("/api/events")
    def add_event(event: NewEvent):
        body = _event_body(event)
        if settings.demo:
            if not any(c["id"] == event.calendar and c["writable"] for c in demo.CALENDARS):
                raise ApiError(400, "not_writable", "Events can't be added to that calendar.")
            return demo.add_event(event.calendar, body)
        if not google.can_add_events:
            raise ApiError(403, "reconnect_needed", "Reconnect Google on the setup page to allow adding events.")

        def create(session):
            chosen, _ = gcal.choose_calendars(calendar_list(session), settings.calendars)
            if not any(c.id == event.calendar and c.writable for c in chosen):
                raise ApiError(400, "not_writable", "Events can't be added to that calendar.")
            return gcal.create_event(session, event.calendar, body)

        try:
            created = with_google(create)
        except ApiError as exc:
            log.warning("Could not add an event to %s: %s %s", event.calendar, exc.code, exc.message)
            raise
        forget_events()
        return created

    @app.delete("/api/events")
    def delete_event(calendar: str, id: str):
        """Undo for events added from the dashboard; other events are refused."""
        if settings.demo:
            try:
                demo.delete_event(calendar, id)
            except KeyError as exc:
                raise ApiError(404, "not_found", "That event is already gone.") from exc
            return {"ok": True}
        try:
            with_google(lambda session: gcal.delete_dashboard_event(session, calendar, id))
        except gcal.NotDashboardEvent as exc:
            raise ApiError(403, "not_dashboard_event", str(exc)) from exc
        forget_events()
        return {"ok": True}

    # -- approving Split entries on the kitchen iPad ---------------------------------------------
    #
    # The iPad is signed in as one person, so whoever stands in front of it picks who they are, and
    # Split records the decision in that name. Split checks it's that person's turn.

    def split_kitchen(request: Request, method: str, path: str, body: dict | None = None) -> dict:
        who = request.state.user[0].lower()
        if not (settings.kitchen_secret and settings.finances_url):
            raise ApiError(404, "kitchen_off", "Approving here isn't set up.")
        if settings.apps_for and who not in settings.apps_for:
            raise ApiError(403, "not_allowed", "Only Split's two people can approve entries.")
        origin = "{0.scheme}://{0.netloc}".format(urlsplit(settings.finances_url))
        try:
            resp = requests.request(method, f"{origin}/api/kitchen/{path}", json=body, timeout=20,
                                    headers={"Authorization": f"Bearer {settings.kitchen_secret}"})
        except requests.RequestException as exc:
            raise ApiError(502, "network", "Could not reach Split.") from exc
        if resp.status_code == 403:
            raise ApiError(403, "not_your_turn", "It's the other person's turn to decide this one.")
        if resp.status_code == 404:
            raise ApiError(404, "not_found", "That entry is no longer waiting.")
        if not resp.ok:
            raise ApiError(502, "split_error", f"Split answered {resp.status_code}.")
        return resp.json()

    @app.get("/api/split/review")
    def split_review(request: Request):
        names = dict(settings.split_people)
        if settings.demo:
            return {**demo.split_review(), "people": names or {"alex": "Alex", "sam": "Sam"}}
        return {**split_kitchen(request, "GET", "review"), "people": names}

    @app.post("/api/split/review/{entry_id}")
    def split_decide(request: Request, entry_id: int, action: str = Body(..., embed=True), person: str = Body(..., embed=True)):
        people = dict(settings.split_people) or ({"alex": "Alex", "sam": "Sam"} if settings.demo else {})
        if action not in ("approve", "private", "delete") or person not in people:
            raise ApiError(400, "invalid", "Unknown action or person.")
        if settings.demo:
            try:
                demo.split_decide(entry_id, person)
            except KeyError as exc:
                raise ApiError(404, "not_found", "That entry is no longer waiting.") from exc
            except PermissionError as exc:
                raise ApiError(403, "not_your_turn", "It's the other person's turn to decide this one.") from exc
            return {"ok": True}
        split_kitchen(request, "POST", f"review/{entry_id}", {"action": action, "person": person})
        cache.discard(lambda key: key == SPLIT_CACHE)
        return {"ok": True}

    @app.get("/api/weather")
    def weather_now():
        if settings.demo:
            return demo.weather()
        if not settings.weather_configured:
            raise ApiError(404, "weather_off", "Set WEATHER_LAT and WEATHER_LON to show the weather.")

        def load():
            try:
                return weather.fetch_weather(settings.weather_lat, settings.weather_lon, settings.weather_place)
            except requests.RequestException as exc:
                raise ApiError(502, "weather_error", "Couldn't reach the weather service.") from exc

        return cache.get_or_set("weather", 600, load)

    @app.get("/api/accounts")
    def account_balances():
        if settings.demo:
            return demo.accounts()
        items: list[dict] = []
        # Each source on its own: one failing shouldn't hide the others.
        split = None
        people = tuple(pid for pid, _ in settings.split_people)
        if settings.supabase_configured and people:
            try:
                def read_split():
                    entries = store.split_entries(settings.split_ratio_column)
                    return {**split_balance(entries, people), "waiting": split_waiting(entries)}
                split = cache.get_or_set(SPLIT_CACHE, 60, read_split)
            except StoreError:
                log.warning("Split balance unavailable", exc_info=True)
        if split is not None:
            names = dict(settings.split_people)
            waiting = split["waiting"]
            items.append({"name": "Split", "value": split["amount"] / 100, "unit": "SEK", "decimals": 2,
                          "debtor": names.get(split["owes"]), "creditor": names.get(split["to"]),
                          # Entries to approve in Split, and whose turn it is (no names: either of them).
                          "toReview": sum(waiting.values()),
                          "reviewers": sorted(names.get(p, p) for p in waiting if p) if None not in waiting else []})
        if settings.eurobonus:
            found = None
            try:
                found = cache.get_or_set("eurobonus", 3600, lambda: with_google(accounts.fetch_eurobonus))
            except ApiError:
                log.warning("EuroBonus balance unavailable", exc_info=True)
            try:
                typed = store.get(EUROBONUS_MANUAL) or {}
            except StoreError:
                typed = {}
            # Whichever is newer: SAS's latest email, or a balance typed in on /setup.
            if typed.get("value") is not None and (not found or typed.get("updated", "") >= found.get("updated", "")):
                found = {"name": "EuroBonus", "value": int(typed["value"]), "unit": "points",
                         "detail": (found or {}).get("detail"), "updated": typed.get("updated")}
            items += [found] if found else []
        return {"items": items}

    def with_keep(fn: Callable):
        if settings.demo:
            try:
                return fn(demo)
            except KeyError as exc:
                raise ApiError(404, "not_found", "That item is no longer on the list.") from exc
        if keep is None:
            raise ApiError(503, "keep_not_configured", "Set KEEP_EMAIL and KEEP_MASTER_TOKEN (see README).")
        try:
            return fn(keep)
        except ItemNotFound as exc:
            raise ApiError(404, "not_found", str(exc)) from exc
        except (KeepError, StoreError) as exc:
            raise ApiError(502, "keep_error", str(exc)) from exc

    def for_page(lst: dict) -> dict:
        """A list, and whether putting it in the order of the shop would change anything."""
        left = [i["text"] for i in lst.get("items", []) if not i["checked"] and not i["indented"]]
        return {**lst, "sortable": lst.get("kind", "list") == "list" and worth_sorting(left)}

    @app.get("/api/lists")
    def lists():
        shown = with_keep(lambda k: k.lists())
        remember_checklists(shown)
        return {"lists": [for_page(lst) for lst in shown]}

    @app.post("/api/lists/{list_id}/items")
    def add_item(list_id: str, text: str = Body(..., embed=True)):
        text = " ".join(text.split())
        if not text:
            raise ApiError(400, "empty", "Type something to add.")
        shown, (added,) = with_keep(lambda k: k.add_items(list_id, [text]))
        return {**for_page(shown), "added": added}

    @app.put("/api/lists/{list_id}/items/{item_id}")
    def set_checked(list_id: str, item_id: str, checked: bool = Body(..., embed=True)):
        return for_page(with_keep(lambda k: k.set_checked(list_id, item_id, checked)))

    @app.put("/api/lists/{list_id}/items/{item_id}/position")
    def move_item(list_id: str, item_id: str, after: str | None = Body(None, embed=True)):
        return for_page(with_keep(lambda k: k.move_item(list_id, item_id, after)))

    @app.put("/api/lists/{list_id}/order")
    def order_list(list_id: str, ids: list[str] | None = Body(None, embed=True, max_length=500)):
        """In the order things come in the shop; or in the order of these ids, to undo that."""
        shown, before = with_keep(lambda k: k.order_items(list_id, shop_order if ids is None else ids))
        return {**for_page(shown), "before": before}

    @app.delete("/api/lists/{list_id}/items/{item_id}")
    def delete_item(list_id: str, item_id: str):
        return for_page(with_keep(lambda k: k.delete_item(list_id, item_id)))

    # -- voice commands -----------------------------------------------------------------------

    def writable_calendars() -> list[dict]:
        if settings.demo:
            found = [{"id": c["id"], "name": c["name"]} for c in demo.CALENDARS if c["writable"]]
        elif not google.can_add_events:
            log.warning("Voice commands can't add events: Google was connected without calendar write access")
            return []
        else:
            try:
                chosen = with_google(lambda session: gcal.choose_calendars(calendar_list(session), settings.calendars)[0])
            except ApiError as exc:
                log.warning("Voice commands can't see the calendars: %s", exc.message)
                return []
            found = [{"id": c.id, "name": c.name} for c in chosen if c.writable]
        return default_first(found, settings.default_calendar)

    def remember_checklists(shown: list[dict]) -> None:
        """The iPad polls /api/lists every 45 s; keep the list names for voice commands from that."""
        names = [{"id": lst["id"], "title": lst["title"]} for lst in shown
                 if lst.get("id") and lst.get("kind", "list") == "list" and not lst.get("error")]
        cache.discard(lambda key: key == CHECKLISTS_CACHE)
        cache.get_or_set(CHECKLISTS_CACHE, 600, lambda: names)

    def checklists() -> list[dict]:
        def load():
            try:
                shown = with_keep(lambda k: k.lists())
            except ApiError:
                return []
            remember_checklists(shown)
            return cache.get_or_set(CHECKLISTS_CACHE, 600, list)
        return cache.get_or_set(CHECKLISTS_CACHE, 600, load)

    def coming_events() -> dict:
        """The next year in the calendars, to find something in."""
        now = datetime.now(STOCKHOLM)
        if settings.demo:
            return demo.calendar(now, now + timedelta(days=365))

        def load(session):
            chosen, _ = gcal.choose_calendars(calendar_list(session), settings.calendars)
            return gcal.fetch_all(session, chosen, now, now + timedelta(days=365))
        return cache.get_or_set(("events", "year"), 300, lambda: with_google(load))

    def find_events(search: str) -> dict:
        """The next events a search means: those with the most of its words, each title once."""
        def begins(event: dict) -> datetime:
            start = datetime.fromisoformat(event["start"])
            return start if start.tzinfo else datetime.combine(start, clock_time(), STOCKHOLM)

        found = coming_events()
        scored = [(mentions(search, f"{e['title'] or ''} {e['location']}"), e) for e in found["events"]]
        most = max((score for score, _ in scored), default=0)
        hits: dict[str, dict] = {}
        for score, event in sorted(scored, key=lambda pair: begins(pair[1])):
            if most and score == most:
                hits.setdefault((event["title"] or "").casefold(), event)
        return {"calendars": found["calendars"], "events": list(hits.values())[:MAX_FOUND]}

    def carry_out(action: dict) -> dict:
        """Do one planned action. Returns what the screen says about it, how to undo it, and under "private" what
        only the screen gets to see: it's not kept in the voice log."""
        kind = action["type"]
        if kind == "list_items":
            _, added = with_keep(lambda k: k.add_items(action["list_id"], action["items"]))
            new, ticked = ([a["id"] for a in added if a["was"] == was] for was in (None, "ticked"))
            return {"type": kind, "list": action["list"], "items": [a["text"] for a in added],
                    "there": [a["text"] for a in added if a["was"] == "open"],  # on the list already
                    "undo": [{"kind": "list", "list": action["list_id"], "delete": new, "tick": ticked}] if new or ticked else []}
        if kind == "list_ticked":
            _, ticked, missing = with_keep(lambda k: k.tick_off(action["list_id"], action["items"]))
            if not ticked:
                raise ApiError(404, "not_on_list", f"Jag hittar inte {' eller '.join(missing).lower()} på {action['list']}.")
            return {"type": kind, "list": action["list"], "items": [i["text"] for i in ticked], "missing": missing,
                    "undo": [{"kind": "list", "list": action["list_id"], "untick": [i["id"] for i in ticked]}]}
        if kind == "list_sorted":
            shown, before = with_keep(lambda k: k.order_items(action["list_id"], shop_order))
            if not any(section(i["text"]) is not None for i in shown["items"] if not i["checked"]):
                raise ApiError(404, "no_groceries", f"Det finns inga matvaror att sortera på {action['list']}.")
            return {"type": kind, "list": action["list"], "undo": [{"kind": "order", "list": action["list_id"], "ids": before}]}
        if kind == "event":
            created = add_event(NewEvent(
                calendar=action["calendar"], title=action["title"], allDay=action["allDay"],
                start=action["start"], end=action["end"], location=action["location"],
            ))
            return {"type": kind, "title": action["title"], "calendar": action["calendar_name"],
                    "allDay": action["allDay"], "start": action["start"], "end": action["end"],
                    "undo": [{"kind": "event", "calendar": action["calendar"], "id": created["eventId"]}]}
        if kind == "day_plan":
            day = date.fromisoformat(action["date"])
            before = with_store(lambda: planner().set(day, action["changes"]))
            return {"type": kind, "date": action["date"], "lines": action["lines"],
                    "undo": [{"kind": "day_plan", "date": action["date"], "changes": before}]}
        if kind == "dinner_change":
            changed = swap_dinner(action["date"], action["dish"])
            return {"type": kind, "date": action["date"], "title": changed["title"],
                    "undo": [{"kind": "dinner", "date": action["date"], "dish": changed["before"]}]}
        if kind == "dinner_show":
            dish = with_dinners(lambda d: d.get(date.fromisoformat(action["date"])))
            if not dish:
                raise ApiError(404, "no_dinner", "Ingen middag är planerad den dagen.")
            return {**action, **dish, "undo": []}
        if kind == "dinner_shop":
            days = [action["date"]] if action["date"] else [d["date"] for d in upcoming_dinners()["dinners"] if not d.get("shopped")]
            if not days:
                raise ApiError(404, "all_shopped", "Allt till middagarna står redan på listan.")
            bought = shop_for(days)
            return {"type": kind, "days": bought["days"], "list": bought["list"], "items": bought["items"],
                    "undo": [{"kind": "shop", "days": bought["days"], "list": bought["list_id"], "delete": bought["ids"], "tick": bought["ticked"]}]}
        if kind == "list_read":
            lst = next((entry for entry in with_keep(lambda k: k.lists()) if entry.get("id") == action["list_id"]), None)
            if lst is None or "items" not in lst:
                raise ApiError(404, "no_list", f"Jag hittar inte listan {action['list']}.")
            return {"type": kind, "list": action["list"], "undo": [],
                    "private": {"items": [i["text"] for i in lst["items"] if not i["checked"]]}}
        if kind == "day":
            first = date.fromisoformat(action["date"])
            found = calendar(action["start"], action["end"])
            planned = [first + timedelta(days=n) for n in range(action["days"])]
            return {"type": kind, "date": action["date"], "days": action["days"], "undo": [], "private": {
                "calendars": found["calendars"], "events": found["events"],
                "plan": with_store(lambda: day_plan.days(first, action["days"])) if day_plan else [],
                "dinners": with_dinners(lambda d: d.titles(planned)) if dinners else {}}}
        if kind == "find_event":
            return {"type": kind, "search": action["search"], "undo": [], "private": find_events(action["search"])}
        if kind == "weather":  # shown and read aloud by the page; "day" is for pages from before December 2026
            tomorrow = action["date"] == (today_here() + timedelta(days=1)).isoformat()
            return {**action, "day": "tomorrow" if tomorrow else "today", "undo": []}
        if kind == "answer":
            return {**action, "undo": []}
        if kind in ("timer", "screen"):  # carried out by the page itself, and so is undoing it
            return {**action, "undo": [] if action["action"] == "check" else [{"kind": "page"}]}
        if kind == "music":
            try:
                return music_by_voice(action)
            except SpotifyError as exc:
                raise ApiError(502, exc.code, SPOTIFY_SV.get(exc.code, "Spotify svarade inte. Försök igen.")) from exc
        if kind == "undo":
            return {**undo_entry(voice_log.find()), "undo": []}
        if kind == "expense":
            fields = {k: action[k] for k in ("date", "description", "amount", "paid_by", "category")}
            try:
                people = tuple(pid for pid, _ in settings.split_people)
                entry_id = demo.add_split_expense(fields) if settings.demo else store.add_split_expense(fields, people, settings.split_ratio_column)
            except StoreError as exc:
                log.warning("Could not add a Split expense: %s", exc)
                raise ApiError(502, "split_error", "Kunde inte spara utgiften i Split.") from exc
            cache.discard(lambda key: key == SPLIT_CACHE)
            return {"type": kind, "description": action["description"], "amount": action["amount"],
                    "paid_by": action["paid_by"], "date": action["date"],
                    "undo": [{"kind": "expense", "id": entry_id}]}
        raise ApiError(400, "unknown_action", "Unknown action.")

    def undo_step(step: dict) -> None:
        if step["kind"] == "list":
            with_keep(lambda k: k.take_back(step["list"], step.get("delete", ()), step.get("tick", ()), step.get("untick", ())))
        elif step["kind"] == "list_item":  # commands logged before December 2026
            with_keep(lambda k: k.delete_item(step["list"], step["item"]))
        elif step["kind"] == "order":
            with_keep(lambda k: k.order_items(step["list"], step["ids"]))
        elif step["kind"] == "shop":
            undo_shop_for(step["days"], step["list"], step["delete"], step["tick"])
        elif step["kind"] == "event":
            delete_event(step["calendar"], step["id"])
        elif step["kind"] == "expense":
            delete_split_expense(int(step["id"]))
        elif step["kind"] == "day_plan":
            with_store(lambda: planner().set(date.fromisoformat(step["date"]), step["changes"]))
        elif step["kind"] == "dinner":
            with_dinners(lambda d: d.put(date.fromisoformat(step["date"]), step["dish"], today_here()))

    def undo_entry(entry: dict | None) -> dict:
        """Undo everything one logged command did; what's already gone counts as undone."""
        if entry is None:
            raise ApiError(404, "nothing_to_undo", "Det finns inget att ångra.")
        if entry.get("undone"):
            raise ApiError(409, "already_undone", "Det är redan ångrat.")
        for step in entry.get("undo", []):
            try:
                undo_step(step)
            except ApiError as exc:
                if exc.status != 404:
                    raise ApiError(exc.status, exc.code, f"Kunde inte ångra allt: {exc.message}") from exc
        voice_log.mark_undone(entry["id"])
        what = [describe_sv(a) for a in entry.get("done", [])]
        return {"type": "undo", "entry": entry["id"], "what": " och ".join(w for w in what if w),
                "on_page": any(step["kind"] == "page" for step in entry.get("undo", []))}

    def finish_command(request: Request, text: str, zone: ZoneInfo, done: list[dict], failed: list[str],
                       reply: str) -> dict:
        """Log the command and answer the iPad; undo steps stay on the server."""
        undo = [step for action in done for step in action.get("undo", [])]
        kept = [{k: v for k, v in action.items() if k not in ("undo", "private")} for action in done]
        shown = [{**k, **action.get("private", {})} for k, action in zip(kept, done)]
        log_id = voice_log.add({
            "at": datetime.now(zone).isoformat(timespec="seconds"), "who": request.state.user[0],
            "text": text, "done": kept, "failed": failed, "reply": reply, "undo": undo,
        })
        also = {"list_ticked": {"list_items"}, "list_sorted": {"list_items"}, "dinner_shop": {"list_items", "dinner_change"}}
        touched = {name for a in done for name in also.get(a["type"], {a["type"]})}
        if "undo" in touched:
            touched |= {"list_items", "event", "expense", "day_plan", "dinner_change"}
        return {"text": text, "done": shown, "failed": failed, "reply": reply, "log_id": log_id,
                "undoable": bool(undo), "touched": sorted(touched)}

    def has_music() -> bool:
        if settings.demo or not spotify.configured:
            return settings.demo
        try:
            return cache.get_or_set("spotify_connected", 300, lambda: spotify.connected)
        except StoreError:
            return False

    @app.post("/api/assistant")
    def run_assistant(request: Request, text: str = Body(..., embed=True),
                      timezone: str = Body("Europe/Stockholm", embed=True), can: list[str] = Body([], embed=True),
                      earlier: list[dict[str, str]] = Body([], embed=True)):
        """earlier: what was said just before, and what it asked back: [{"said": …, "asked": …}]."""
        if assistant is None:
            raise ApiError(404, "assistant_off", "Set ANTHROPIC_API_KEY to use voice commands.")
        try:
            zone = ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            zone = ZoneInfo("Europe/Stockholm")
        if is_undo(text, (settings.assistant_name, *settings.assistant_aliases)):  # "ASCA, ångra": no Claude needed
            try:
                return finish_command(request, text, zone, [carry_out({"type": "undo"})], [], "")
            except ApiError as exc:
                return finish_command(request, text, zone, [], [exc.message], "")
        started = time.monotonic()
        # List and calendar names usually come from the cache; when not, fetch them at once.
        with ThreadPoolExecutor(max_workers=4) as pool:
            waiting = pool.submit(checklists), pool.submit(writable_calendars), pool.submit(planned_dinners), pool.submit(has_music)
            *names, dishes, music = [future.result() for future in waiting]
        context_done = time.monotonic()
        offers = {name for name, on in (("weather", settings.demo or settings.weather_configured), ("day_plan", day_plan),
                                        ("dinner", dinners)) if on} | (ON_THE_PAGE & set(can) - (set() if music else {"music"}))
        try:
            plan = assistant.plan(text, *names, zone, datetime.now(zone), offers, dishes, earlier)
        except AssistantError as exc:  # logged too, so a failed command shows up in the voice log
            return finish_command(request, text, zone, [], [str(exc)], "")
        planned = time.monotonic()
        done, failed = [], []
        for action in plan.actions:
            try:
                done.append(carry_out(action))
            except ApiError as exc:
                log.warning("Voice command %s failed: %s %s", action["type"], exc.code, exc.message)
                failed.append(exc.message)
            except Exception:
                log.exception("Voice command %s failed", action["type"])
                failed.append(FAILED_SV.get(action["type"], "Något gick fel. Försök igen."))
        finished = time.monotonic()
        log.info("Voice command timing: names %.1fs, Claude %.1fs, actions %.1fs (%s), total %.1fs",
                 context_done - started, planned - context_done, finished - planned,
                 ",".join(a["type"] for a in plan.actions) or "none", finished - started)
        return finish_command(request, text, zone, done, failed, plan.reply)

    @app.get("/api/voice/log")
    def voice_log_entries():
        return {"entries": [public(entry) for entry in voice_log.entries()]}

    @app.post("/api/voice/log/{entry_id}/undo")
    def undo_logged(entry_id: str):
        result = undo_entry(voice_log.find(entry_id))
        return {"ok": True, "what": result["what"], "on_page": result["on_page"]}

    @app.post("/api/voice/report")
    def voice_report(request: Request, problem: str = Body("", embed=True), standalone: bool = Body(False, embed=True),
                     back_after: int = Body(0, embed=True)):
        """Speech recognition runs in the browser; this puts its failures in the server log and the voice log.
        back_after: the microphone works again, after so many minutes without."""
        what = f"Mikrofonen fungerar igen efter {min(back_after, 9999)} min" if back_after > 0 else (
            f"Taligenkänningen misslyckades ({problem[:80] or 'okänt fel'})")
        log.warning("Voice problem on the screen: %s (home screen app: %s, %s)",
                    what if back_after > 0 else problem[:80], standalone, request.headers.get("user-agent", "")[:160])
        voice_log.add({
            "at": datetime.now(ZoneInfo("Europe/Stockholm")).isoformat(timespec="seconds"),
            "who": request.state.user[0], "text": "", "done": [],
            "failed": [what], "reply": "", "undo": [],
        })
        return {"ok": True}

    @app.delete("/api/split/expenses/{entry_id}")
    def delete_split_expense(entry_id: int):
        """Undo for expenses added by voice."""
        try:
            gone = demo.delete_split_expense(entry_id) if settings.demo else store.delete_split_expense(entry_id)
        except StoreError as exc:
            raise ApiError(502, "split_error", "Kunde inte ta bort utgiften i Split.") from exc
        if not gone:
            raise ApiError(404, "not_found", "That expense is already gone.")
        cache.discard(lambda key: key == SPLIT_CACHE)
        return {"ok": True}

    # -- spotify ------------------------------------------------------------------------------

    def spotify_redirect(request: Request) -> str:
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
        return f"{'https' if _is_https(request) else 'http'}://{host}/auth/spotify/callback"

    def spotify_call(fn: Callable):
        try:
            return fn()
        except SpotifyError as exc:
            status = {"spotify_not_connected": 503, "no_device": 409, "premium_required": 403, "bad_action": 400,
                      "pick_speaker": 409, "no_such_speaker": 404, "no_volume": 409, "bad_uri": 400, "spotify_busy": 429}
            raise ApiError(status.get(exc.code, 502), exc.code, str(exc)) from exc
        except StoreError as exc:
            raise ApiError(502, "storage_error", str(exc)) from exc
        except requests.RequestException as exc:
            raise ApiError(502, "network", "Could not reach Spotify.") from exc

    @app.get("/api/spotify")
    def spotify_now():
        if settings.demo:
            return demo.spotify()
        return spotify_call(lambda: cache.get_or_set("spotify", 5, spotify.now_playing))

    def play_music(what: dict, speaker: str = "") -> dict:
        """Start something; returns the speaker it plays on."""
        device = {"name": "Köket"} if settings.demo else spotify.start(what, speaker)
        cache.discard(lambda key: key == "spotify")
        return device

    def find_music(query: str) -> dict[str, list[dict]]:
        query = " ".join(query.split())[:100]
        if not query:
            raise ApiError(400, "empty", "Say what to look for.")
        if settings.demo:
            return demo.spotify_search(query)
        return cache.get_or_set(("spotify_search", query.casefold()), 600, lambda: spotify.search(query))

    @app.get("/api/spotify/search")
    def spotify_search(q: str = ""):
        found = spotify_call(lambda: find_music(q))
        return {"found": found, "best": best_music(found, q)}

    @app.get("/api/spotify/choices")
    def spotify_choices():
        """What the Spotify window opens with: the speakers, and what was started from here before."""
        if settings.demo:
            return {"devices": demo.SPEAKERS, "recent": demo.spotify_search("jazz")["playlist"]}
        return spotify_call(lambda: {"devices": spotify.devices(), "recent": spotify.recent()})

    @app.post("/api/spotify/start")
    def spotify_play(what: dict = Body(..., embed=True), speaker: str = Body("", embed=True)):
        return {"ok": True, "speaker": spotify_call(lambda: play_music(what, speaker[:200]))["name"]}

    @app.post("/api/spotify/speaker")
    def spotify_speaker(speaker: str = Body(..., embed=True)):
        moved = {"name": speaker} if settings.demo else spotify_call(lambda: spotify.move(speaker[:200]))
        cache.discard(lambda key: key == "spotify")
        return {"ok": True, "speaker": moved["name"]}

    @app.post("/api/spotify/volume")
    def spotify_volume(percent: int = Body(..., embed=True)):
        became = percent if settings.demo else spotify_call(lambda: spotify.volume(percent))
        cache.discard(lambda key: key == "spotify")
        return {"ok": True, "volume": became}

    def music_by_voice(action: dict) -> dict:
        """"Spela julmusik", "pausa musiken", "höj volymen"."""
        doing, said = action["action"], {"type": "music", "action": action["action"], "undo": []}
        if doing == "play" and action["search"]:
            found = find_music(action["search"])
            what = best_music(found, action["search"], action["kind"])
            if what is None:
                raise ApiError(404, "no_music", f"Jag hittar inget som heter {action['search']} på Spotify.")
            return {**said, "title": what["title"], "by": what["by"], "kind": what["kind"], "speaker": play_music(what, action["speaker"])["name"]}
        try:
            if settings.demo:
                return said
            if doing == "what":
                item = (spotify.now_playing()["item"] or {})
                return {**said, "title": item.get("title", ""), "by": item.get("artist", "")}
            if doing == "volume":
                step = {"up": VOLUME_STEP, "down": -VOLUME_STEP}.get(action["volume"], 0)
                return {**said, "volume": spotify.volume(None if step else int(action["volume"]), step)}
            if action["speaker"]:
                return {**said, "speaker": spotify.move(action["speaker"])["name"]}
            spotify.control(doing)
            return said
        finally:
            cache.discard(lambda key: key == "spotify")

    @app.post("/api/spotify/{action}")
    def spotify_control(action: str):
        if settings.demo:
            return {"ok": True}
        spotify_call(lambda: spotify.control(action))
        cache.discard(lambda key: key == "spotify")
        return {"ok": True}

    @app.get("/auth/spotify/start")
    def spotify_start(request: Request):
        if not spotify.configured:
            return RedirectResponse("/setup?error=" + quote("Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET first.") + "#spotify", 303)
        url, state = spotify.authorization_url(spotify_redirect(request))
        response = RedirectResponse(url, 303)
        response.set_cookie(SPOTIFY_COOKIE, state, max_age=900, httponly=True, samesite="lax", secure=_is_https(request))
        return response

    @app.get("/auth/spotify/callback")
    def spotify_callback(request: Request, code: str = "", state: str = "", error: str = ""):
        expected = request.cookies.get(SPOTIFY_COOKIE, "")
        if error or not code or not expected or not secrets.compare_digest(state, expected):
            reason = "Spotify sign-in was cancelled." if error else "The Spotify sign-in expired. Try again."
            return RedirectResponse("/setup?error=" + quote(reason) + "#spotify", 303)
        try:
            spotify.complete(code, spotify_redirect(request))
        except (SpotifyError, StoreError, requests.RequestException) as exc:
            return RedirectResponse("/setup?error=" + quote(str(exc) or "Could not reach Spotify.") + "#spotify", 303)
        cache.discard(lambda key: key in ("spotify", "spotify_connected"))
        response = RedirectResponse("/setup?ok=spotify#spotify", 303)
        response.delete_cookie(SPOTIFY_COOKIE)
        return response

    @app.post("/auth/spotify/disconnect")
    def spotify_disconnect():
        try:
            spotify.disconnect()
            cache.discard(lambda key: key in ("spotify", "spotify_connected"))
        except StoreError as exc:
            return RedirectResponse("/setup?error=" + quote(str(exc)) + "#spotify", 303)
        return RedirectResponse("/setup#spotify", 303)

    @app.post("/api/refresh")
    def refresh():
        cache.clear()
        return {"ok": True}

    # -- setup --------------------------------------------------------------------------------

    @app.get("/auth/google/start")
    def google_start(request: Request):
        if not google.configured:
            return RedirectResponse("/setup?error=" + quote("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET first."), 303)
        url, nonce = google.authorization_url("connect")
        response = RedirectResponse(url, 303)
        response.set_cookie(
            OAUTH_COOKIE, nonce, max_age=900, httponly=True, samesite="lax", secure=_is_https(request)
        )
        return response

    def finish_google(request: Request, redirect_url: str) -> RedirectResponse:
        """Handle Google's redirect for both signing in and connecting Calendar + Gmail."""
        purpose = None
        try:
            code, state = parse_redirect_url(redirect_url)
            purpose = google.check_state(state, request.cookies.get(OAUTH_COOKIE, ""))
            if purpose == "login":
                email = google.login_email(code)
                if not members.role(email):
                    raise AuthError(f"{email} isn't on the family dashboard. Ask an admin to add you.")
                target = request.cookies.get(NEXT_COOKIE) or "/"
                response = RedirectResponse(target if target.startswith("/") and not target.startswith("//") else "/", 303)
                set_session(response, request, email)
            else:
                who = identity(request)
                if not who or who[1] != "admin":
                    raise AuthError("Only a dashboard admin can connect Google Calendar and Gmail.")
                google.complete(code)
                cache.clear()
                response = RedirectResponse("/setup?ok=google", 303)
        except AuthError as exc:
            who = identity(request)
            to_setup = purpose == "connect" or (purpose is None and who and who[1] == "admin")
            return RedirectResponse(("/setup?error=" if to_setup else "/?signin_error=") + quote(str(exc)), 303)
        response.delete_cookie(OAUTH_COOKIE)
        response.delete_cookie(NEXT_COOKIE)
        return response

    @app.get("/auth/google/callback")
    def google_callback(request: Request):
        return finish_google(request, str(request.url))

    @app.post("/auth/google/paste")
    def google_paste(request: Request, url: str = Form(...)):
        return finish_google(request, url)

    @app.get("/setup", response_class=HTMLResponse)
    def setup(request: Request, ok: str = "", error: str = ""):
        return _render_setup(settings, store, google, keep, members, request.state.user, calendar_list, ok, error,
                             spotify, spotify_redirect(request))

    @app.post("/setup/eurobonus")
    def setup_eurobonus(points: str = Form("")):
        """The balance from the SAS app, used until an email from SAS brings a newer one. Empty clears it."""
        digits = "".join(ch for ch in points if ch.isdigit())
        try:
            if digits:
                today = datetime.now(ZoneInfo("Europe/Stockholm")).date().isoformat()
                store.set(EUROBONUS_MANUAL, {"value": int(digits), "updated": today})
            else:
                store.set(EUROBONUS_MANUAL, {})
        except StoreError as exc:
            return RedirectResponse("/setup?error=" + quote(str(exc)) + "#eurobonus", 303)
        return RedirectResponse("/setup?ok=eurobonus#eurobonus", 303)

    @app.post("/setup/keep")
    def setup_keep(listed: list[str] = Form(default=[]), show: list[str] = Form(default=[])):
        """Save which of the listed notes are hidden; notes that weren't on the form keep their setting."""
        try:
            hidden = set((store.get(KEEP_HIDDEN) or {}).get("ids", []))
            hidden = (hidden - set(listed)) | (set(listed) - set(show))
            store.set(KEEP_HIDDEN, {"ids": sorted(hidden)})
        except StoreError as exc:
            return RedirectResponse("/setup?error=" + quote(str(exc)) + "#keep", 303)
        cache.discard(lambda key: key == KEEP_HIDDEN)
        return RedirectResponse("/setup?ok=keep#keep", 303)

    if STATIC_DIR.is_dir():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def _render_setup(
    settings: Settings, store: Store, google: GoogleAuth, keep: KeepLists | None, members: Members,
    user: tuple, calendar_list, ok: str, error: str, spotify: Spotify | None = None, spotify_redirect: str = "",
) -> str:
    e = html.escape
    env = "Vercel's environment variables" if settings.serverless else "<code>.env</code>"
    apply = "redeploy" if settings.serverless else "restart"
    parts: list[str] = []
    if ok == "google":
        parts.append('<p class="notice ok">Google is connected.</p>')
    if ok == "keep":
        parts.append('<p class="notice ok">Saved which notes are shown.</p>')
    if ok == "eurobonus":
        parts.append('<p class="notice ok">Saved the EuroBonus balance.</p>')
    if ok == "spotify":
        parts.append('<p class="notice ok">Spotify is connected.</p>')
    if error:
        parts.append(f'<p class="notice bad">{e(error)}</p>')

    # Who
    parts.append(f"<p>Signed in as <strong>{e(user[0])}</strong> ({e(user[1])}).</p>")
    if user[2] is not None:
        parts.append('<form method="post" action="/auth/logout"><button class="secondary" type="submit">Sign out</button></form>')

    # Members
    parts.append("<section><h2>Who can sign in</h2>")
    rows = "".join(f"<tr><td>{e(email)}</td><td>{e(role)}</td><td>{e(source)}</td></tr>"
                   for email, role, source in members.listing())
    parts.append(f"<table>{rows}</table>" if rows else "<p>Nobody yet.</p>")
    parts.append("<p>Admins can also open this page. Add people to the <code>dashboard_members</code> table in "
                 "Supabase (role <code>admin</code> or <code>member</code>), or to <code>DASHBOARD_ADMINS</code>. "
                 "Changes apply within a minute.</p>")
    parts.append("</section>")

    # Storage
    parts.append("<section><h2>Storage</h2>")
    if settings.serverless and not settings.supabase_configured:
        parts.append('<p class="notice bad">Vercel has no persistent disk. Set <code>SUPABASE_URL</code> and '
                     f"<code>SUPABASE_SECRET_KEY</code> in {env} and {apply}.</p>")
    try:
        store.get("google_token")
        parts.append(f"<p>Saving tokens in the {e(store.description)}. ✓</p>")
    except StoreError as exc:
        parts.append(f'<p class="notice bad">{e(str(exc))}</p>')
    parts.append("</section>")

    # Google
    parts.append("<section><h2>Google Calendar &amp; Gmail</h2>")
    if settings.demo:
        parts.append(f"<p>DEMO_MODE is on, so the dashboard shows sample data. Turn it off in {env} to use your own.</p>")
    if not google.configured:
        parts.append(f"<p>Add <code>GOOGLE_CLIENT_ID</code> and <code>GOOGLE_CLIENT_SECRET</code> to {env} "
                     f"and {apply}. The README explains how to create them.</p>")
    else:
        status = "Connected" if google.connected else "Not connected"
        parts.append(f'<p>Status: <strong>{status}</strong></p>')
        if google.connected and not google.can_add_events:
            parts.append('<p class="notice bad">This connection can only read the calendar. '
                         'Reconnect below to allow adding events from the iPad.</p>')
        parts.append(f"<p>Authorized redirect URI to add on the Google OAuth client: "
                     f"<code>{e(settings.google_redirect_uri)}</code></p>")
        parts.append('<p><a class="button" href="/auth/google/start">'
                     f'{"Reconnect" if google.connected else "Connect"} Google account</a></p>')
        if "://localhost" in settings.google_redirect_uri:
            parts.append(
                "<details><summary>Landed on a page that couldn't load after approving?</summary>"
                "<p>That's expected when the dashboard runs on another computer. "
                "Copy the whole address from that page's address bar and paste it here:</p>"
                '<form method="post" action="/auth/google/paste">'
                '<input name="url" type="url" required placeholder="http://localhost:8080/auth/google/callback?state=…&amp;code=…">'
                '<button type="submit">Finish connecting</button></form></details>'
            )
    parts.append("</section>")

    # Calendars
    if google.connected and not settings.demo:
        parts.append("<section><h2>Calendars</h2>")
        try:
            entries = calendar_list(google.session())
            chosen, missing = gcal.choose_calendars(entries, settings.calendars)
            shown = {c.id for c in chosen}
            if settings.calendars:
                parts.append(f"<p><code>CALENDARS={e(','.join(settings.calendars))}</code></p>")
            else:
                parts.append("<p>No <code>CALENDARS</code> set, so the calendars ticked in Google Calendar are shown. "
                             "Set <code>CALENDARS</code> to a comma-separated list of names below to choose. "
                             "Add <code>=Short name</code> to rename one, e.g. <code>Kids' school=School</code>.</p>")
            if missing:
                parts.append(f'<p class="notice bad">Not found: {e(", ".join(missing))}</p>')
            rows = "".join(
                f'<tr><td><span class="dot" style="background:{e(c.get("backgroundColor") or gcal.DEFAULT_COLOR)}"></span>'
                f'{e(c.get("summaryOverride") or c.get("summary") or c["id"])}</td>'
                f'<td>{"✓ shown" if c["id"] in shown else ""}</td></tr>'
                for c in entries
            )
            parts.append(f"<table>{rows}</table>")
        except Exception as exc:  # noqa: BLE001 - show whatever went wrong
            parts.append(f'<p class="notice bad">Could not read calendars: {e(str(exc))}</p>')
        parts.append("</section>")

    # Keep
    parts.append('<section id="keep"><h2>Google Keep lists</h2>')
    if settings.demo:
        parts.append("<p>Using sample lists in demo mode.</p>")
    elif keep is None:
        parts.append(f"<p>Add <code>KEEP_EMAIL</code> and <code>KEEP_MASTER_TOKEN</code> to {env} and {apply}. "
                     "The README explains how to get the token.</p>")
    else:
        parts.append(f"<p>Showing {e(keep.description)} "
                     f"(<code>KEEP_LISTS={e(','.join(settings.keep_lists))}</code>). "
                     "Other options: <code>family</code>, <code>shared</code>, or a comma-separated list of titles.</p>")
        try:
            notes = keep.overview()
            if not notes:
                parts.append("<p>No notes to show yet. Share a note with your family group in Keep; if you shared "
                             "your notes with people one by one instead, set <code>KEEP_LISTS=shared</code>.</p>")
            elif keep.choosable:
                parts.append(_keep_form(notes))
            else:
                parts.append("<table>" + "".join(
                    f"<tr><td>{e(n['title'])}</td><td>{'checklist' if n['checklist'] else 'note'}</td></tr>"
                    for n in notes) + "</table>")
        except (KeepError, StoreError) as exc:
            parts.append(f'<p class="notice bad">{e(str(exc))}</p>')
    parts.append("</section>")

    # Spotify
    if spotify is not None:
        parts.append('<section id="spotify"><h2>Spotify</h2>')
        if not spotify.configured:
            parts.append(
                "<p>Shows what's playing and lets you pause and skip from the dashboard. Make an app at "
                '<a href="https://developer.spotify.com/dashboard" target="_blank" rel="noopener">developer.spotify.com/dashboard</a> '
                f"(Web API) with the redirect URI <code>{e(spotify_redirect)}</code>, then put its Client ID and Client "
                f"secret in {env} as <code>SPOTIFY_CLIENT_ID</code> and <code>SPOTIFY_CLIENT_SECRET</code> and {apply}.</p>")
        else:
            try:
                connected = spotify.connected
            except StoreError:
                connected = False
            if connected:
                parts.append("<p>Connected. The tile shows what this account plays, on any of its speakers. "
                             "Pause and skip need Spotify Premium.</p>"
                             '<form method="post" action="/auth/spotify/disconnect"><button class="secondary" type="submit">'
                             "Disconnect Spotify</button></form>")
            else:
                parts.append("<p>Connect the Spotify account that plays in the kitchen.</p>"
                             '<p><a class="button" href="/auth/spotify/start">Connect Spotify</a></p>'
                             f"<p class=\"hint\">Redirect URI in the Spotify app: <code>{e(spotify_redirect)}</code></p>")
        parts.append("</section>")

    # EuroBonus
    if settings.eurobonus:
        try:
            typed = store.get(EUROBONUS_MANUAL) or {}
        except StoreError:
            typed = {}
        now = (f"Typed in: <strong>{typed['value']:,}</strong> points on {e(str(typed.get('updated')))}.".replace(",", " ")
               if typed.get("value") is not None else "Nothing typed in; the balance comes from SAS's emails.")
        parts.append('<section id="eurobonus"><h2>EuroBonus</h2>'
                     "<p>The dashboard reads the balance from SAS's emails. If they stop coming, type in the balance "
                     "from the SAS app here; the dashboard shows whichever is newer. Leave empty and save to stop using it.</p>"
                     f"<p>{now}</p>"
                     '<form method="post" action="/setup/eurobonus">'
                     '<input name="points" inputmode="numeric" placeholder="e.g. 147 250" autocomplete="off">'
                     '<button type="submit">Save</button></form></section>')

    body = "\n".join(parts)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dashboard setup</title><link rel="stylesheet" href="/styles.css"></head>
<body class="setup"><main>
<h1>Dashboard setup</h1>
{body}
<p><a class="button secondary" href="/">Open the dashboard</a></p>
</main></body></html>"""



def _keep_form(notes: list[dict]) -> str:
    """Tick boxes to choose which of the family's notes the dashboard shows."""
    e = html.escape
    with_sharing = any(n["sharing"] != "family" for n in notes)

    def status(n: dict) -> str:
        if n["shown"]:
            return "✓ on the dashboard"
        if n["hidden"]:
            return "hidden"
        return f"doesn't fit (max {MAX_SHARED_NOTES})"

    rows = "".join(
        f'<tr><td><label class="check"><input type="checkbox" name="show" value="{e(n["id"])}"'
        f'{"" if n["hidden"] else " checked"}> {e(n["title"])}</label>'
        f'<input type="hidden" name="listed" value="{e(n["id"])}"></td>'
        f'<td>{"checklist" if n["checklist"] else "note"}{" · " + e(n["sharing"]) if with_sharing else ""}</td>'
        f"<td>{status(n)}</td></tr>"
        for n in notes
    )
    return (f"<p>Tick the notes to show. At most {MAX_SHARED_NOTES} fit: pinned notes first, then the most recently "
            "edited. New notes shared with the family show up automatically.</p>"
            f'<form class="keep-notes" method="post" action="/setup/keep"><table>{rows}</table>'
            '<button type="submit">Save</button></form>')


app = create_app()
