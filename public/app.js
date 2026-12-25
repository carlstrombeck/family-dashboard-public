// Kitchen dashboard front end. Plain ES modules, no build step, written for Safari on iPad.

import { namedDays } from "./almanac.js";
import { pauseAmbience, setAmbience } from "./ambience.js";
import { clothes, clothesPictures, closeDay, dayIsShown, dishPicture, eventPicture, namePictures, pointAt, showDay } from "./day.js";
import { h } from "./dom.js";
import { addTile, agendaDays, arrangeSoon, isArranging, openTile, removeTile, rest, setAgendaDays, setUpTiles,
  startArranging, stepper, tileCommand, tileName, useLayouts } from "./layout.js";
import { closeMusic, drawMusic, openMusic, setUpMusic, tickMusic } from "./music.js";
import { isDark, setUpNight, tickNight, wasDark } from "./night.js";
import { addToTimer, isRinging, isTiming, needsScreen, remindAt, runningTimers, setUpTimers, startTimer, stopRinging, stopTimers, timerChoices,
  timerLength, timerSummary, withTimers } from "./timers.js";

const CALENDAR_DAYS = 7;
const WEEK_MIN_HOURS = 6; // the week view never zooms in closer than this
const WEEK_DEFAULT_HOURS = [8, 18]; // when the week has no timed events
const VIEW_KEY = "calendarView";
const BACK_TO_TODAY_MS = 2 * 60_000; // two minutes untouched: back to today, and opened tiles fold again
// How often each part asks for news. A screen that's always on asks all day, and Vercel's free plan has a
// monthly limit, so nothing asks more often than it's worth. Touching the screen after a while asks at once.
const REFRESH = { calendar: 2 * 60_000, lists: 45_000, weather: 15 * 60_000, accounts: 2 * 60_000, trips: 30 * 60_000,
  spotify: 15_000, dinners: 15 * 60_000, pulse: 60_000 };
const SPOTIFY_QUIET_MS = 60_000; // nothing playing: ask this often
const DARK_PULSE_MS = 10 * 60_000; // dark for the night: only look for a new version, this often
const STALE_MS = 20_000; // a touch refreshes the lists and Spotify if they're older than this
const TOMORROW_WEATHER_FROM = 20; // from 20:00 the header shows tomorrow's weather
const REQUEST_TIMEOUT = 20_000;
const BEDTIME = [21, 6]; // after "god natt" between these hours the screen goes dark at once
const SOON_MIN = 90; // "in 25 min" is shown for what starts within this
const LINGER_MS = 4_000; // a ticked item stays in place briefly so a wrong tap is easy to undo

const STRINGS = {
  en: {
    calendar: "Calendar", agenda: "Agenda", today: "Today", tomorrow: "Tomorrow", allDay: "All day",
    nothing: "Nothing planned", noTitle: "(No title)", week: "Week", addItem: "Add item…",
    checked: (n) => `✓ ${n} checked`, hideChecked: "Hide checked",
    allDone: "All done", updated: (t) => `Updated ${t}`, offline: (t) => `Offline · data from ${t}`,
    signInTitle: "Family dashboard", signInGoogle: "Sign in with Google", accessKey: "Access key",
    unlock: "Unlock", demo: "Demo data",
    connectGoogle: "Google isn't connected yet.", openSetup: "Open setup", setup: "Setup",
    listMissing: (t) => `No Keep checklist called “${t}”.`,
    notChecklist: (t) => `“${t}” is a note, not a checklist.`,
    keepMissing: "Google Keep isn't set up yet.", lists: "Lists",
    noSharedNotes: "No Keep notes are shared with the family yet.",
    cdUnits: ["days", "hours", "min", "sec"], cdDone: "Today!", cdWeeks: (weeks) => `Week ${weeks}`,
    spPrev: "Previous", spPlay: "Play or pause", spNext: "Next", spNothing: "Nothing playing",
    spStart: "Tap to choose something",
    mwSearch: "What do you want to listen to?", mwPick: "Search, or tap something", mwVolume: "Volume", mwApp: "Open in Spotify ↗", mwRecent: "Played from here",
    mwHint: (name) => `Or say “${name}, spela julmusik”.`, musicDid: { play: "▶ Playing", pause: "⏸ Paused", next: "⏭ Next song", previous: "⏮ Previous song" },
    mwNoSpeakers: "No speaker is awake", mwLookAgain: "Look again", mwStarting: "Starting…", mwMore: "Show more", mwNothing: (what) => `Nothing found for “${what}”.`,
    mwKind: { playlist: "Playlist", track: "Song", artist: "Artist", album: "Album" }, mwKinds: { playlist: "Playlists", track: "Songs", artist: "Artists", album: "Albums" },
    mwPicks: { christmas: "Christmas", kids: "Children's songs", disney: "Disney", dinner: "Dinner", calm: "Calm", dance: "Dance", swedish: "Swedish hits", jazz: "Jazz", sleep: "Good night" },
    mwWrong: { no_device: "Spotify can't find a speaker that's awake. Open Spotify on one of them, then tap Look again.", pick_speaker: "Which speaker? Tap one.",
      no_such_speaker: "Spotify can't find that speaker any more. It may be asleep.", premium_required: "Spotify only lets Premium accounts be controlled from here.",
      no_volume: "The volume of that speaker can't be changed from here.", spotify_busy: "Spotify wants us to wait a little. Try again in a minute.",
      spotify_not_connected: "Spotify isn't connected.", other: "Spotify didn't answer. Try again." },
    trips: "Upcoming trips", tripNow: "Away now", tripIn: (n) => (n === 0 ? "Today" : n === 1 ? "Tomorrow" : `In ${n} days`),
    nights: (n) => `${n} night${n === 1 ? "" : "s"}`, noReturn: "no flight home yet",
    cdSince: (n, pct) => `${n} days done · ${pct} %`,
    accounts: "Points & balances", finances: "Family finances", points: "points", updatedOn: (d) => `updated ${d}`,
    owes: (debtor, creditor) => `${debtor} owes ${creditor}`, settled: "All square",
    toReview: (n, who) => `${n} to approve in Split${who.length ? ` · ${who.join(" & ")}` : ""}`,
    approveTitle: "Approve in Split", whoAreYou: "Who's deciding?", approve: "Approve", keepPrivate: "Private",
    deleteEntry: "Delete", confirmDelete: (d) => `Delete “${d}” from Split?`, theirTurn: (n) => `${n}'s to decide`,
    paidBy: (n) => `${n} paid`, transfer: (a, b) => `${a} → ${b}`, nothingWaiting: "Nothing waits for approval.",
    decided: { approve: "Approved", private: "Kept private", delete: "Deleted" },
    couldNotLoad: "Couldn't load", saveFailed: "Couldn't save. Try again.",
    addEvent: "Add event", newEvent: "New event", eventTitle: "What's happening?",
    eventPlace: "Where (optional)", cancel: "Cancel", add: "Add", undo: "Undo",
    added: (t) => `Added “${t}”`, removed: "Removed", needTitle: "Give the event a name.",
    voice: "Voice command", handsFree: (name) => `Listen for “${name}”`, listening: "Listening…",
    sayName: (name) => `Say “${name}” and a command`, thinking: "On it…", paidBy: (who) => `${who} paid`,
    close: "Close", refresh: "Refresh", voiceLog: "Voice commands", noVoiceLog: "No voice commands yet.", undone: "Undone",
    answered: "Answered", weatherShown: "Weather", looked: (what) => `Showed ${what}`, micBlocked: "The microphone is blocked. Allow it in Safari's settings for this site.",
    heardNothing: "Didn't catch that.", voiceFailed: "Speech recognition failed",
    prevWeek: "Previous week", nextWeek: "Next week",
    planWeek: "Plan", planTitle: "Who does what", dropOff: "Drop-off", pickUp: "Pick-up", nobody: "None",
    work: { home: "Home", office: "Office", off: "Off" }, freeDay: "Day off", firstUp: "First up",
    dinner: "Dinner", tonight: "Tonight", swap: "Swap", shop: "Shop for it", shopped: "On the list", recipe: "Recipe",
    minutes: (n) => `${n} min`, ingredients: "Ingredients", nothingToBuy: "Everything is already on the list",
    onList: (n, list) => `${n} item${n === 1 ? "" : "s"} → ${list}`, tapToListen: (name) => `Tap for ${name}`, queued: "Waiting…",
    now: "Now", cdLeft: (n) => (n === 1 ? "1 day left" : `${n} days left`), fewerDays: "Show fewer days",
    moreDays: (n) => `Show the whole week${n ? ` · ${n} more event${n === 1 ? "" : "s"}` : ""}`,
    dropsOff: (n) => `${n} drops off`, picksUp: (n) => `${n} picks up`, notPlanned: "Nothing chosen yet",
    arrange: "Arrange", arrangeTitle: "Arrange the tiles", arrangeHint: "Drag to move. Pull a lower edge to change the height.",
    arrangeHintNarrow: "Hold and drag to change the order.", done: "Done", resetLayout: "Reset", layoutReset: "The tiles arrange themselves again",
    wake: "Wake the screen", columns: "Columns", daysShown: "Days", hiddenTiles: "Hidden", foldTile: "Fold", openTile: "Open", hideTile: "Hide", fold: "Fold or open",
    tooLate: "That can't be undone any more.", alreadyOn: (items, list) => `${items} already on ${list}`, notOnList: (items) => `didn't find ${items}`,
    timer: "Timer", timerUp: "Time's up", timerIsUp: "Time's up!", timerDone: (names) => `${names}: time's up!`, turnOff: "Stop",
    stopTimer: "Remove the timer", bigTimer: "Show the timer on the whole screen", timerDid: { stop: "Stopped", check: "Time left" },
    timerNames: ["Pasta", "Eggs", "Rice", "Potatoes", "Oven", "Tea", "Screen time", "Tidy up"],
    timerNote: (name) => `It rings on this screen.${name ? ` You can also say “${name}, timer 10 minuter”.` : ""}`,
    tileDid: { hide: "hidden", fold: "folded", show: "showing" },
    reminder: (at) => `Reminder ${at}`, timeFor: (names) => (names ? `Time for: ${names}` : "Time's up!"),
    inMinutes: (n) => `in ${n} min`, shopOrder: "Sort by aisle", inShopOrder: (list) => `${list} is sorted by aisle`, shopAll: "Shop for all of them",
    ourDay: "Our day", readAloud: "Read aloud", goodMorning: (name) => `Good morning${name && `, ${name}`}!`, goodNight: (name) => `Good night${name && `, ${name}`}!`,
    nightsTo: (n, what) => (n === 0 ? `Today: ${what}` : `${n} night${n === 1 ? "" : "s"} to ${what}`), christmasEve: "Christmas Eve",
    wear: { overall: "snowsuit", wool: "wool underneath", rain: "rain clothes", boots: "wellies", under: "warm layers", warm: "warm jacket",
      jacket: "light jacket", jumper: "jumper", cool: "cool clothes", hat: "hat", mittens: "mittens", sunhat: "sun hat", sunscreen: "sunscreen" },
    help: "What can I say?", forExample: (text) => `e.g. “${text}”`, sayFirst: (name) => `Say “${name}” first, or tap the microphone. It understands Swedish.`,
    helpGroups: { lists: "Lists", calendar: "Calendar", plan: "Who does what", dinner: "Dinner", music: "Music", timer: "Timers and reminders", ask: "Anything else",
      split: "Split", screen: "The screen", day: "Our day" },
  },
  sv: {
    calendar: "Kalender", agenda: "Schema", today: "Idag", tomorrow: "Imorgon", allDay: "Heldag",
    nothing: "Inget inplanerat", noTitle: "(Ingen titel)", week: "Vecka", addItem: "Lägg till…",
    checked: (n) => `✓ ${n} avbockade`, hideChecked: "Dölj avbockade",
    allDone: "Allt klart", updated: (t) => `Uppdaterad ${t}`, offline: (t) => `Offline · data från ${t}`,
    signInTitle: "Familjens tavla", signInGoogle: "Logga in med Google", accessKey: "Åtkomstnyckel",
    unlock: "Lås upp", demo: "Demodata",
    connectGoogle: "Google är inte kopplat än.", openSetup: "Öppna inställningar", setup: "Inställningar",
    listMissing: (t) => `Hittar ingen Keep-checklista som heter ”${t}”.`,
    notChecklist: (t) => `”${t}” är en anteckning, inte en checklista.`,
    keepMissing: "Google Keep är inte inställt än.", lists: "Listor",
    noSharedNotes: "Inga Keep-anteckningar är delade med familjen än.",
    cdUnits: ["dagar", "tim", "min", "sek"], cdDone: "Idag!", cdWeeks: (weeks) => `Vecka ${weeks}`,
    spPrev: "Föregående", spPlay: "Spela eller pausa", spNext: "Nästa", spNothing: "Inget spelas",
    spStart: "Tryck för att välja något",
    mwSearch: "Vad vill ni lyssna på?", mwPick: "Sök, eller tryck på något", mwVolume: "Volym", mwApp: "Öppna i Spotify ↗", mwRecent: "Spelat härifrån",
    mwHint: (name) => `Eller säg ”${name}, spela julmusik”.`, musicDid: { play: "▶ Spelar", pause: "⏸ Pausat", next: "⏭ Nästa låt", previous: "⏮ Föregående låt" },
    mwNoSpeakers: "Ingen högtalare är vaken", mwLookAgain: "Leta igen", mwStarting: "Startar…", mwMore: "Visa fler", mwNothing: (what) => `Hittade inget för ”${what}”.`,
    mwKind: { playlist: "Spellista", track: "Låt", artist: "Artist", album: "Album" }, mwKinds: { playlist: "Spellistor", track: "Låtar", artist: "Artister", album: "Album" },
    mwPicks: { christmas: "Julmusik", kids: "Barnvisor", disney: "Disney", dinner: "Middag", calm: "Lugnt", dance: "Dansa", swedish: "Svenska hits", jazz: "Jazz", sleep: "Godnatt" },
    mwWrong: { no_device: "Spotify hittar ingen högtalare som är vaken. Öppna Spotify på en av dem och tryck på Leta igen.", pick_speaker: "Vilken högtalare? Tryck på en.",
      no_such_speaker: "Spotify hittar inte den högtalaren längre. Den kanske sover.", premium_required: "Spotify låter bara Premium-konton styras härifrån.",
      no_volume: "Volymen på den högtalaren går inte att ändra härifrån.", spotify_busy: "Spotify vill att vi väntar en stund. Försök igen om en minut.",
      spotify_not_connected: "Spotify är inte kopplat.", other: "Spotify svarade inte. Försök igen." },
    trips: "Kommande resor", tripNow: "Borta nu", tripIn: (n) => (n === 0 ? "Idag" : n === 1 ? "Imorgon" : `Om ${n} dagar`),
    nights: (n) => `${n} ${n === 1 ? "natt" : "nätter"}`, noReturn: "inget hemflyg än",
    cdSince: (n, pct) => `${n} dagar gått · ${pct} %`,
    accounts: "Poäng & saldon", finances: "Familjens ekonomi", points: "poäng", updatedOn: (d) => `uppdaterad ${d}`,
    owes: (debtor, creditor) => `${debtor} är skyldig ${creditor}`, settled: "Kvitt",
    toReview: (n, who) => `${n} att godkänna i Split${who.length ? ` · ${who.join(" & ")}` : ""}`,
    approveTitle: "Godkänn i Split", whoAreYou: "Vem bestämmer?", approve: "Godkänn", keepPrivate: "Privat",
    deleteEntry: "Ta bort", confirmDelete: (d) => `Ta bort ”${d}” från Split?`, theirTurn: (n) => `${n} bestämmer`,
    paidBy: (n) => `${n} betalade`, transfer: (a, b) => `${a} → ${b}`, nothingWaiting: "Inget väntar på godkännande.",
    decided: { approve: "Godkänd", private: "Privat", delete: "Borttagen" },
    couldNotLoad: "Kunde inte ladda", saveFailed: "Kunde inte spara. Försök igen.",
    addEvent: "Lägg till händelse", newEvent: "Ny händelse", eventTitle: "Vad händer?",
    eventPlace: "Var (valfritt)", cancel: "Avbryt", add: "Lägg till", undo: "Ångra",
    added: (t) => `Lade till ”${t}”`, removed: "Borttagen", needTitle: "Ge händelsen ett namn.",
    voice: "Röstkommando", handsFree: (name) => `Lyssna efter ”${name}”`, listening: "Lyssnar…",
    sayName: (name) => `Säg ”${name}” och vad du vill`, thinking: "Fixar…", paidBy: (who) => `${who} betalade`,
    close: "Stäng", refresh: "Uppdatera", voiceLog: "Röstkommandon", noVoiceLog: "Inga röstkommandon än.", undone: "Ångrat",
    answered: "Svarade", weatherShown: "Väder", looked: (what) => `Visade ${what}`, micBlocked: "Mikrofonen är blockerad. Tillåt den i Safaris inställningar för sidan.",
    heardNothing: "Jag hörde inget.", voiceFailed: "Taligenkänningen fungerade inte",
    prevWeek: "Föregående vecka", nextWeek: "Nästa vecka",
    planWeek: "Planera", planTitle: "Vem gör vad", dropOff: "Lämnar", pickUp: "Hämtar", nobody: "Ingen",
    work: { home: "Hemma", office: "Kontor", off: "Ledig" }, freeDay: "Ledig dag", firstUp: "Först",
    dinner: "Middag", tonight: "Ikväll", swap: "Byt", shop: "Handla", shopped: "På listan", recipe: "Recept",
    minutes: (n) => `${n} min`, ingredients: "Ingredienser", nothingToBuy: "Allt står redan på listan",
    onList: (n, list) => `${n} ${n === 1 ? "vara" : "varor"} → ${list}`, tapToListen: (name) => `Tryck för ${name}`, queued: "Väntar…",
    now: "Nu", cdLeft: (n) => (n === 1 ? "1 dag kvar" : `${n} dagar kvar`), fewerDays: "Visa färre dagar",
    moreDays: (n) => `Visa hela veckan${n ? ` · ${n} ${n === 1 ? "händelse" : "händelser"} till` : ""}`,
    dropsOff: (n) => `${n} lämnar`, picksUp: (n) => `${n} hämtar`, notPlanned: "Inget valt än",
    arrange: "Ordna", arrangeTitle: "Ordna rutorna", arrangeHint: "Dra för att flytta. Dra i nederkanten för att ändra höjden.",
    arrangeHintNarrow: "Håll och dra för att ändra ordningen.", done: "Klar", resetLayout: "Återställ", layoutReset: "Rutorna ordnar sig själva igen",
    wake: "Väck skärmen", columns: "Kolumner", daysShown: "Dagar", hiddenTiles: "Dolda", foldTile: "Minimera", openTile: "Öppna", hideTile: "Dölj", fold: "Minimera eller öppna",
    tooLate: "Det går inte att ångra längre.", alreadyOn: (items, list) => `${items} finns redan på ${list}`, notOnList: (items) => `hittade inte ${items}`,
    timer: "Timer", timerUp: "Klart!", timerIsUp: "Tiden är ute!", timerDone: (names) => `${names}: tiden är ute!`, turnOff: "Stäng av",
    stopTimer: "Ta bort timern", bigTimer: "Visa timern på hela skärmen", timerDid: { stop: "Stoppad", check: "Tid kvar" },
    timerNames: ["Pasta", "Ägg", "Ris", "Potatis", "Ugnen", "Te", "Skärmtid", "Städa"],
    timerNote: (name) => `Det ringer på den här skärmen.${name ? ` Du kan också säga ”${name}, timer 10 minuter”.` : ""}`,
    tileDid: { hide: "gömd", fold: "minimerad", show: "framme" },
    reminder: (at) => `Påminnelse ${at}`, timeFor: (names) => (names ? `Dags: ${names}` : "Nu är det dags!"),
    inMinutes: (n) => `om ${n} min`, shopOrder: "Butiksordning", inShopOrder: (list) => `${list} står i butiksordning`, shopAll: "Handla till alla",
    ourDay: "Vår dag", readAloud: "Läs upp", goodMorning: (name) => `God morgon${name && `, ${name}`}!`, goodNight: (name) => `God natt${name && `, ${name}`}!`,
    nightsTo: (n, what) => (n === 0 ? `Idag: ${what}` : `${n} ${n === 1 ? "natt" : "nätter"} till ${what}`), christmasEve: "julafton",
    wear: { overall: "overall", wool: "ull under", rain: "regnkläder", boots: "stövlar", under: "varmt under", warm: "varm jacka",
      jacket: "tunn jacka", jumper: "tröja", cool: "svala kläder", hat: "mössa", mittens: "vantar", sunhat: "solhatt", sunscreen: "solkräm" },
    help: "Vad kan jag säga?", forExample: (text) => `t.ex. ”${text}”`, sayFirst: (name) => `Säg ”${name}” först, eller tryck på mikrofonen.`,
    helpGroups: { lists: "Listor", calendar: "Kalender", plan: "Vem gör vad", dinner: "Middag", music: "Musik", timer: "Timer och påminnelser", ask: "Fråga om vad som helst",
      split: "Split", screen: "Skärmen", day: "Vår dag" },
  },
};

const $ = (id) => document.getElementById(id);

const state = {
  config: {},
  calendar: null, calendarError: null,
  view: "agenda", // or "week"
  weekOffset: 0, // weeks from today being browsed; the calendar data carries the offset it was loaded for
  lastTouch: Date.now(),
  lists: null, listsError: null,
  pendingWrites: 0,
  lingering: new Map(), // item id -> time it may leave the open list
  showChecked: new Set(),
  lastSuccess: null,
  offline: false,
  locked: false,
  dayKey: "",
  minute: -1,
  loadedAt: Date.now(),
};

let t = STRINGS.en;
let fmt = makeFormats("en-GB");

// ---------- helpers ----------

function makeFormats(locale) {
  return {
    time: new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }),
    weekday: new Intl.DateTimeFormat(locale, { weekday: "long" }),
    shortWeekday: new Intl.DateTimeFormat(locale, { weekday: "short" }),
    date: new Intl.DateTimeFormat(locale, { day: "numeric", month: "long" }),
    shortDate: new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }),
    weekdayDate: new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "short" }),
    list: new Intl.ListFormat(locale, { type: "conjunction" }),
  };
}

function setLanguage(preferred) {
  const lang = (preferred || navigator.language || "en").toLowerCase().startsWith("sv") ? "sv" : "en";
  const locale = lang === "sv" ? "sv-SE" : navigator.language.toLowerCase().startsWith("en") ? navigator.language : "en-GB";
  t = STRINGS[lang];
  fmt = makeFormats(locale);
  document.documentElement.lang = lang;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t[el.dataset.i18n];
  for (const el of document.querySelectorAll("[data-i18n-label]")) el.setAttribute("aria-label", t[el.dataset.i18nLabel]);
  for (const el of document.querySelectorAll("[data-i18n-placeholder]")) el.placeholder = t[el.dataset.i18nPlaceholder];
}

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const daysFromToday = (d) => Math.round((startOfDay(d) - startOfDay(new Date())) / 86_400_000);
const pad = (n) => String(n).padStart(2, "0");

function isoLocal(d) {
  const offset = -d.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  const abs = Math.abs(offset);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00`
    + `${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`;
}

function isoWeek(d) {
  const date = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const day = date.getUTCDay() || 7;
  date.setUTCDate(date.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
  return Math.ceil(((date - yearStart) / 86_400_000 + 1) / 7);
}

function parseWhen(value, allDay) {
  if (allDay) {
    const [y, m, d] = value.split("-").map(Number);
    return new Date(y, m - 1, d);
  }
  return new Date(value);
}

let toastTimer;
function toast(message, action = null) {
  const el = $("toast");
  el.replaceChildren(message);
  if (action) {
    el.append(h("button", { type: "button", onclick: () => { el.hidden = true; action.run(); } }, action.label));
  }
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, action ? 8000 : 3500);
}

// ---------- API ----------

class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function api(path, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeout || REQUEST_TIMEOUT);
  let response;
  try {
    response = await fetch(path, {
      ...options,
      signal: controller.signal,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
    });
  } catch (err) {
    state.offline = true;
    renderStatus();
    throw new ApiError(0, "network", err.message);
  } finally {
    clearTimeout(timer);
  }
  const body = await response.json().catch(() => ({}));
  state.offline = false;
  if (response.status === 401 && body.error && body.error.code === "signin_required") showSignIn(body.error.methods);
  if (!response.ok) {
    const error = body.error || {};
    throw new ApiError(response.status, error.code || "http", error.message || response.statusText);
  }
  state.lastSuccess = new Date();
  renderStatus();
  return body;
}

function problem(error, fallbackTitle) {
  if (error.code === "google_not_connected") {
    return h("div", { class: "problem" }, t.connectGoogle, " ", h("a", { href: "/setup" }, t.openSetup));
  }
  if (error.code === "keep_not_configured") {
    return h("div", { class: "problem" }, t.keepMissing, " ", h("a", { href: "/setup" }, t.openSetup));
  }
  return h("div", { class: "problem" }, `${fallbackTitle || t.couldNotLoad}: ${error.message}`);
}

// ---------- header ----------

// A countdown (COUNTDOWN_TO / COUNTDOWN_LABEL), ticking every second.
const COUNTDOWN_LINGER_MS = 14 * 86_400_000; // after the day, "Today!" stays two weeks, then it goes

// "3+2": whole weeks and days since a day (COUNTDOWN_WEEKS_FROM), or "" before it. Rounded, since a day can have 23 hours.
function weeksSince(day, now) {
  const [y, m, d] = String(day || "").split("-").map(Number);
  const days = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - new Date(y, m - 1, d)) / 86_400_000);
  return days >= 0 ? `${Math.floor(days / 7)}+${days % 7}` : "";
}

function renderCountdown(now) {
  const cd = state.config.countdown;
  const panel = $("countdown-panel");
  const target = cd && new Date(cd.to);
  const left = target ? target - now : NaN;
  const show = Number.isFinite(left) && left > -COUNTDOWN_LINGER_MS;
  if (panel.hidden === show) {
    panel.hidden = !show;
    arrangeSoon();
  }
  if (!show) return;
  $("cd-label").textContent = cd.label;
  const weeks = left > 0 ? weeksSince(cd.weeksFrom, now) : "";
  $("cd-weeks").hidden = !weeks;
  $("cd-weeks").textContent = weeks && t.cdWeeks(weeks);
  // Days done since the start, and a bar for how far along it is.
  const start = cd.from && new Date(cd.from);
  const total = start ? target - start : NaN;
  $("cd-progress").hidden = !(total > 0);
  if (total > 0) {
    const done = Math.min(Math.max(now - start, 0), total);
    const pct = Math.floor((done / total) * 100);
    $("cd-fill").style.width = `${(done / total) * 100}%`;
    $("cd-since").textContent = t.cdSince(Math.floor(done / 86_400_000), pct);
  }
  if (left <= 0) {
    if ($("cd-time").dataset.done !== "1") $("cd-time").replaceChildren(h("span", { class: "cd-done" }, `🎉 ${t.cdDone}`));
    $("cd-time").dataset.done = "1";
    return;
  }
  const s = Math.floor(left / 1000);
  const parts = [Math.floor(s / 86400), Math.floor(s / 3600) % 24, Math.floor(s / 60) % 60, s % 60];
  $("cd-time").dataset.done = "";
  $("cd-time").replaceChildren(...parts.map((n, i) => h("span", { class: "cd-part" },
    h("span", { class: "cd-num" }, i ? pad(n) : String(n)), h("span", { class: "cd-unit" }, t.cdUnits[i]))));
}

function countdownSummary() {
  const now = new Date(), left = new Date(state.config.countdown.to) - now;
  if (left <= 0) return `🎉 ${t.cdDone}`;
  const weeks = weeksSince(state.config.countdown.weeksFrom, now);
  return t.cdLeft(Math.floor(left / 86_400_000)) + (weeks && ` · ${t.cdWeeks(weeks).toLowerCase()}`);
}

function tickClock() {
  const now = new Date();
  if (now.getSeconds() === 0) updateAmbience(now); // holidays start and end on the minute
  if (state.config.countdown) renderCountdown(now);
  if (state.spotify) tickSpotify();
  $("time").textContent = fmt.time.format(now);
  $("weekday").textContent = cap(fmt.weekday.format(now));

  const dayKey = now.toDateString();
  if (dayKey !== state.dayKey) {
    $("fulldate").replaceChildren(h("span", { class: "long" }, `${fmt.date.format(now)} · ${t.week} ${isoWeek(now)}`),
      h("span", { class: "short" }, `${fmt.shortDate.format(now)} · ${t.week[0].toLowerCase()}. ${isoWeek(now)}`)); // narrow screens
  }
  if (state.dayKey && dayKey !== state.dayKey) { // midnight: move the week along
    renderWeekNav();
    loadCalendar();
  }
  state.dayKey = dayKey;
  if (state.asleep && now.getHours() >= BEDTIME[1] && now.getHours() < BEDTIME[0]) state.asleep = false;
  tickNight(now, needsScreen() ? null : state.asleep ? BEDTIME : state.config.night, state.lastTouch, t.wake, () => nightLines(now));
  if (Date.now() - state.lastTouch > BACK_TO_TODAY_MS) {
    if (state.wholeWeek) { state.wholeWeek = false; renderCalendar(); }
    if (state.weekOffset) showWeek(0);
    rest();
  }

  if (now.getMinutes() !== state.minute) {
    state.minute = now.getMinutes();
    renderCalendar(); // past / ongoing events
    renderWeather(); // switches to tomorrow at 20:00
    renderPlan(); // from today to tomorrow in the afternoon
    if (now.getHours() === 0 && now.getMinutes() === 1) { loadPlan(); loadDinners(); }
    renderStatus();
  }

  // Reload once a night so the screen never runs for weeks straight. New versions are picked up anyway
  // (checkVersion). Safari stops listening after a reload until someone taps, so with hands-free on, weekly.
  const often = voice.handsFree ? 6 * 86_400_000 : 3_600_000;
  if (now.getHours() === 3 && Date.now() - state.loadedAt > often && !isTiming()) reloadIfOnline();
}

// Without a network a reload would leave the browser's error page up until somebody notices.
async function reloadIfOnline() {
  if (state.reloading) return;
  state.reloading = true;
  try {
    await api("/api/health");
    location.reload();
  } catch {
    setTimeout(() => { state.reloading = false; }, 60_000);
  }
}

// The dark clock (night.js): the time, the date, and what the morning starts with.
function nightLines(now) {
  const iso = isoDay(planDay());
  const day = (state.plan || []).find((d) => d.date === iso);
  const drops = day && day.drop && state.config.plan[day.drop] && t.dropsOff(state.config.plan[day.drop]);
  const first = [firstUp(iso), drops].filter(Boolean).join(" · ");
  return [fmt.time.format(now), cap(fmt.weekdayDate.format(now)), first && `${iso === isoDay(now) ? t.today : t.tomorrow}: ${first}`];
}

// Somebody touched the screen or spoke to it.
function stirred() {
  state.lastTouch = Date.now();
  state.asleep = false;
  if (isDark()) tickClock(); // lights up at once
}

function renderStatus() {
  const el = $("status");
  const text = el.querySelector(".status-text");
  const at = state.lastSuccess ? fmt.time.format(state.lastSuccess) : "–";
  el.classList.toggle("bad", state.offline);
  el.classList.toggle("ok", !state.offline && !!state.lastSuccess);
  text.textContent = state.offline ? t.offline(at) : state.lastSuccess ? t.updated(at) : "";
}

// ---------- calendar ----------

async function loadCalendar() {
  const offset = state.weekOffset;
  const start = addDays(startOfDay(new Date()), offset * CALENDAR_DAYS);
  const end = addDays(start, CALENDAR_DAYS);
  const query = new URLSearchParams({ start: isoLocal(start), end: isoLocal(end) });
  try {
    const data = await api(`/api/calendar?${query}`);
    if (offset !== state.weekOffset) return; // the week was changed while this loaded
    state.calendar = { ...data, offset };
    state.calendarError = null;
  } catch (err) {
    if (offset !== state.weekOffset) return;
    // Keep showing what we have if the network blipped.
    if (!(err.code === "network" && state.calendar && state.calendar.offset === offset)) state.calendarError = err;
  }
  renderCalendar();
  renderPlan(); // what's first in the morning
}

// Seven days at a time: offset 0 is today and the six days after it.
function showWeek(offset) {
  if (offset === state.weekOffset) return;
  state.weekOffset = offset;
  renderWeekNav();
  renderCalendar(); // dims the old week until the new one arrives
  loadCalendar();
}

function renderWeekNav() {
  const start = addDays(startOfDay(new Date()), state.weekOffset * CALENDAR_DAYS);
  const last = addDays(start, CALENDAR_DAYS - 1);
  const label = $("week-label");
  label.textContent = state.weekOffset === 0 ? t.today
    : fmt.shortDate.formatRange ? fmt.shortDate.formatRange(start, last)
    : `${fmt.shortDate.format(start)} – ${fmt.shortDate.format(last)}`;
  label.classList.toggle("away", state.weekOffset !== 0);
  label.disabled = state.weekOffset === 0;
}

function eventRow(event, dayStart, dayEnd, now, color) {
  const coversDay = event.allDay || (event.s <= dayStart && event.e >= dayEnd);
  let when;
  let detail = null;
  if (coversDay) {
    when = t.allDay;
  } else if (event.s < dayStart) {
    when = `–${fmt.time.format(event.e)}`;
  } else {
    when = fmt.time.format(event.s);
    if (event.e > dayEnd) detail = "→";
    else if (event.e > event.s) detail = `–${fmt.time.format(event.e)}`;
  }
  const classes = ["event"];
  const minutes = Math.ceil((event.s - now) / 60_000);
  if (coversDay) classes.push("allday");
  if (!coversDay && event.e <= now) classes.push("past");
  if (!coversDay && event.s <= now && now < event.e) classes.push("now");

  return h("li", { class: classes.join(" "), style: { "--c": color } },
    h("span", { class: "when" }, when, detail && h("small", {}, detail)),
    h("span", { class: "what" },
      h("span", { class: "title" }, event.title || t.noTitle), " ",
      !coversDay && minutes > 0 && minutes <= SOON_MIN && h("span", { class: "soon" }, t.inMinutes(minutes)),
      event.location && h("span", { class: "where" }, event.location.split(",")[0])));
}

// Events with their start (s) and end (e) as dates.
const dated = (events) => events.map((e) => ({ ...e, s: parseWhen(e.start, e.allDay), e: parseWhen(e.end, e.allDay) }));

// Events on one day, all-day and day-covering ones first, then by start time.
function eventsOn(events, dayStart, dayEnd) {
  return events
    .filter((e) => e.s < dayEnd && (e.e > dayStart || (+e.e === +e.s && e.s >= dayStart)))
    .map((e) => ({ ...e, whole: e.allDay || (e.s <= dayStart && e.e >= dayEnd) }))
    .sort((a, b) => (b.whole - a.whole) || (a.s - b.s) || String(a.title).localeCompare(String(b.title)));
}

function renderCalendar() {
  const agenda = $("agenda");
  const legend = $("legend");
  const week = state.view === "week";
  $("calendar-panel").classList.toggle("week-mode", week);
  agenda.classList.toggle("loading", !!state.calendar && state.calendar.offset !== state.weekOffset);
  for (const button of $("view-switch").children) {
    button.classList.toggle("on", button.dataset.view === state.view);
    button.setAttribute("aria-pressed", String(button.dataset.view === state.view));
  }
  const data = state.calendar;
  if (!data) {
    agenda.replaceChildren(state.calendarError ? problem(state.calendarError) : "");
    legend.replaceChildren();
    arrangeSoon();
    return;
  }

  const colors = {};
  for (const cal of data.calendars) colors[cal.id] = cal.color;
  legend.replaceChildren(...(data.calendars.length > 1
    ? data.calendars.map((c) => h("span", {}, h("i", { style: { "--c": c.color } }), c.name))
    : []));
  $("add-event").hidden = !(data.canAdd && data.calendars.some((c) => c.writable));

  const events = dated(data.events);
  const now = new Date();
  const today = startOfDay(now);
  const colorOf = (e) => colors[e.calendar] || "#8e8e93";
  const days = [];
  const first = (data.offset || 0) * CALENDAR_DAYS; // days from today; i 0 is today, 1 tomorrow
  for (let i = first; i < first + CALENDAR_DAYS; i++) {
    const dayStart = addDays(today, i);
    const dayEnd = addDays(today, i + 1);
    days.push({ i, dayStart, dayEnd, events: eventsOn(events, dayStart, dayEnd) });
  }

  // The agenda has the next few days (three, or what's been chosen); the whole week on request or when browsing.
  const few = agendaDays();
  const shown = first || state.wholeWeek ? days : days.slice(0, few);
  const content = week ? [weekView(days, now, colorOf)]
    : [h("div", { class: "days" }, shown.map((day) => agendaDay(day, now, colorOf)))];
  if (!week && !first && few < CALENDAR_DAYS) {
    const seen = new Set(days.slice(0, few).flatMap((day) => day.events.map((e) => e.id)));
    const more = new Set(days.slice(few).flatMap((day) => day.events.map((e) => e.id)).filter((id) => !seen.has(id)));
    content.push(h("button", {
      type: "button", class: "more-days", onclick: () => { state.wholeWeek = !state.wholeWeek; renderCalendar(); },
    }, state.wholeWeek ? t.fewerDays : t.moreDays(more.size)));
  }
  if (state.calendarError) content.unshift(problem(state.calendarError));
  if (data.errors && data.errors.length) {
    content.push(h("div", { class: "cal-errors" },
      `${t.couldNotLoad}: ${data.errors.map((e) => e.calendar).join(", ")}`));
  }
  agenda.replaceChildren(...content);
  arrangeSoon();
}

// The folded calendar: what's on now or next.
function calendarSummary() {
  const now = new Date();
  const events = dated((state.calendar && !state.calendar.offset && state.calendar.events) || [])
    .filter((e) => e.e > now).sort((a, b) => a.s - b.s);
  const next = events.find((e) => !e.allDay && e.s < addDays(startOfDay(now), 1)) || events[0];
  if (!next) return t.nothing;
  const days = daysFromToday(next.s);
  const day = days <= 0 ? "" : days === 1 ? t.tomorrow : cap(fmt.weekday.format(next.s));
  const time = next.allDay ? (days <= 0 ? t.today : "") : next.s <= now ? t.now : fmt.time.format(next.s);
  return `${[day, time].filter(Boolean).join(" ")} · ${next.title || t.noTitle}`;
}

// "Julafton", unless that's in the calendar already.
function dayNames(date, events) {
  if (document.documentElement.lang !== "sv") return [];
  const there = events.map((e) => (e.title || "").toLowerCase());
  return namedDays(date).filter((name) => !there.some((title) => title.includes(name.toLowerCase())));
}

function agendaDay({ i, dayStart, dayEnd, events }, now, colorOf) {
  const name = i === 0 ? t.today : i === 1 ? t.tomorrow : cap(fmt.weekday.format(dayStart));
  const date = i === 0 ? cap(fmt.weekdayDate.format(dayStart)) : i === 1 ? shortDay(isoDay(dayStart)).toLowerCase() : fmt.shortDate.format(dayStart);
  const weekend = dayStart.getDay() === 0 || dayStart.getDay() === 6;
  const forecast = i > 0 && forecastFor(isoDay(dayStart)); // today's is in the header
  const names = dayNames(dayStart, events);
  return h("div", { class: `day${i === 0 ? " today" : ""}${weekend ? " weekend" : ""}` },
    h("div", { class: `day-head${names.length ? " called" : ""}` }, h("span", { class: "day-name" }, name),
      h("span", { class: "day-date" }, date), names.length > 0 && h("span", { class: "day-called" }, names.join(" · ")),
      forecast && h("span", { class: "day-weather" }, `${weatherIcon(forecast.code)} ${degrees(forecast.max)}`)),
    events.length
      ? h("ul", { class: "events" }, events.map((e) => eventRow(e, dayStart, dayEnd, now, colorOf(e))))
      : h("div", { class: "empty" }, t.nothing));
}

// ---------- week view ----------

const hourOf = (d) => d.getHours() + d.getMinutes() / 60;

// Hours on the day's clock that an event covers, clipped to the day.
function spanOn(event, dayStart, dayEnd) {
  const from = event.s <= dayStart ? 0 : hourOf(event.s);
  const to = event.e >= dayEnd ? 24 : hourOf(event.e);
  return [from, Math.max(to, from + 0.25)];
}

// From the week's earliest start to its latest end, widened to at least WEEK_MIN_HOURS.
function weekHours(days) {
  let first = 24;
  let last = 0;
  for (const day of days) {
    for (const e of day.events) {
      if (e.whole) continue;
      const [from, to] = spanOn(e, day.dayStart, day.dayEnd);
      first = Math.min(first, Math.floor(from));
      last = Math.max(last, Math.ceil(to));
    }
  }
  if (first >= last) [first, last] = WEEK_DEFAULT_HOURS;
  const missing = WEEK_MIN_HOURS - (last - first);
  if (missing > 0) {
    first = Math.max(0, first - Math.floor(missing / 2));
    last = Math.min(24, first + WEEK_MIN_HOURS);
    first = last - WEEK_MIN_HOURS;
  }
  return [first, last];
}

// Side-by-side lanes for overlapping events: each gets .lane and .lanes (lanes in its cluster).
function assignLanes(events) {
  const sorted = [...events].sort((a, b) => a.from - b.from || b.to - a.to);
  let cluster = [];
  let lanes = [];
  let clusterEnd = -1;
  const close = () => {
    for (const e of cluster) e.lanes = lanes.length;
    cluster = [];
    lanes = [];
  };
  for (const e of sorted) {
    if (cluster.length && e.from >= clusterEnd) close();
    let lane = lanes.findIndex((end) => end <= e.from);
    if (lane < 0) lane = lanes.push(e.to) - 1;
    else lanes[lane] = e.to;
    e.lane = lane;
    cluster.push(e);
    clusterEnd = Math.max(clusterEnd, e.to);
  }
  close();
  return sorted;
}

// Whole days in the week: one bar over all the days something lasts, at most three rows high.
function allDayRow(days, colorOf) {
  const bars = [];
  days.forEach(({ events }, day) => events.filter((e) => e.whole).forEach((e) => {
    const title = e.title || t.noTitle;
    const going = bars.find((bar) => bar.to === day && bar.title === title && bar.color === colorOf(e));
    if (going) going.to = day + 1;
    else bars.push({ title, color: colorOf(e), from: day, to: day + 1 });
  }));
  bars.sort((a, b) => a.from - b.from || (b.to - b.from) - (a.to - a.from));
  const rows = [];
  for (const bar of bars) {
    bar.row = rows.findIndex((end) => end <= bar.from);
    if (bar.row < 0) bar.row = rows.push(0) - 1;
    rows[bar.row] = bar.to;
  }
  const covers = (bar, day) => bar.from <= day && day < bar.to;
  const crowded = days.map((_, day) => bars.some((bar) => bar.row > 2 && covers(bar, day))); // the third row says how many more
  const shown = bars.filter((bar) => bar.row < 2 || (bar.row === 2 && !crowded.some((full, day) => full && covers(bar, day))));
  const more = days.map((_, day) => bars.filter((bar) => covers(bar, day) && !shown.includes(bar)).length);
  const place = (row, from, to = from + 1) => ({ "grid-row": String(row + 1), "grid-column": `${from + 2} / ${to + 2}` });
  return h("div", { class: "wk-row wk-allday" },
    days[0].i === 0 && h("div", { class: "wk-cell today", style: { "grid-row": `1 / span ${Math.min(Math.max(rows.length, 1), 3)}`, "grid-column": "2" } }),
    shown.map((bar) => h("div", { class: "wk-chip", style: { "--c": bar.color, ...place(bar.row, bar.from, bar.to) } }, bar.title)),
    more.map((n, day) => n > 0 && h("div", { class: "wk-more", style: place(2, day) }, `+${n}`)));
}

function weekView(days, now, colorOf) {
  const [first, last] = weekHours(days);
  const span = last - first;
  const at = (hour) => `${((Math.min(Math.max(hour, first), last) - first) / span) * 100}%`;
  const labelEvery = span > 14 ? 2 : 1;
  const weekendOf = (d) => d.getDay() === 0 || d.getDay() === 6;

  const heads = days.map(({ i, dayStart }) =>
    h("div", { class: `wk-day${i === 0 ? " today" : ""}${weekendOf(dayStart) ? " weekend" : ""}` },
      h("span", { class: "wk-name" }, i === 0 ? t.today : cap(fmt.shortWeekday.format(dayStart))),
      h("span", { class: "wk-date" }, dayStart.getDate())));

  const hours = [];
  const lines = [];
  for (let hour = first; hour <= last; hour++) {
    lines.push(h("div", { class: "wk-line", style: { top: at(hour) } }));
    if ((hour - first) % labelEvery === 0 && hour < last) {
      hours.push(h("span", { class: "wk-hour", style: { top: at(hour) } }, pad(hour % 24)));
    }
  }

  const columns = days.map(({ i, dayStart, dayEnd, events }) => {
    const timed = assignLanes(events.filter((e) => !e.whole).map((e) => {
      const [from, to] = spanOn(e, dayStart, dayEnd);
      return { ...e, from, to };
    }));
    const blocks = timed.map((e) => {
      const classes = ["wk-event"];
      if (e.e <= now) classes.push("past");
      if (e.s <= now && now < e.e) classes.push("now");
      const top = Math.max(e.from, first);
      const bottom = Math.min(e.to, last);
      return h("div", {
        class: classes.join(" "),
        style: {
          "--c": colorOf(e),
          top: at(top),
          height: `${((bottom - top) / span) * 100}%`,
          left: `${(e.lane / e.lanes) * 100}%`,
          width: `${100 / e.lanes}%`,
        },
      },
      // Title first so short events still show it; the grid already gives the time roughly.
      h("span", { class: "wk-title" }, e.title || t.noTitle),
      e.s >= dayStart && h("span", { class: "wk-time" }, ` ${fmt.time.format(e.s)}`));
    });
    const nowHour = hourOf(now);
    const nowLine = i === 0 && nowHour >= first && nowHour < last && h("div", { class: "wk-now", style: { top: at(nowHour) } });
    return h("div", { class: `wk-col${i === 0 ? " today" : ""}` }, blocks, nowLine);
  });

  return h("div", { class: "week" },
    h("div", { class: "wk-row wk-heads" }, h("div"), heads),
    allDayRow(days, colorOf),
    h("div", { class: "wk-row wk-body" }, lines, h("div", { class: "wk-hours" }, hours), columns));
}

// A sideways swipe on the calendar goes to the next or previous week.
function swipeWeeks(el) {
  let from = null;
  el.addEventListener("touchstart", (e) => {
    from = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
  }, { passive: true });
  el.addEventListener("touchend", (e) => {
    if (!from) return;
    const dx = e.changedTouches[0].clientX - from.x;
    const dy = e.changedTouches[0].clientY - from.y;
    from = null;
    if (Math.abs(dx) > 80 && Math.abs(dx) > 2 * Math.abs(dy)) showWeek(state.weekOffset + (dx < 0 ? 1 : -1));
  }, { passive: true });
}

function savedView() {
  try {
    return localStorage.getItem(VIEW_KEY) === "week" ? "week" : "agenda";
  } catch {
    return "agenda";
  }
}

function setView(view) {
  state.view = view;
  try {
    localStorage.setItem(VIEW_KEY, view);
  } catch {
    // Private browsing: the choice just isn't remembered.
  }
  renderCalendar();
  renderPlan();
}

// ---------- adding events ----------

function dateInputValue(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function rememberedCalendar() {
  try { return localStorage.getItem("fd:eventCalendar"); } catch { return null; }
}

function openEventSheet() {
  const calendars = ((state.calendar && state.calendar.calendars) || []).filter((c) => c.writable);
  if (!calendars.length) return;
  const now = new Date();
  // The next full hour, on the first day of the week being shown.
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate() + state.weekOffset * CALENDAR_DAYS, now.getHours() + 1);
  const end = new Date(start.getTime() + 3_600_000);
  $("ev-title").value = "";
  $("ev-location").value = "";
  $("ev-date").value = dateInputValue(start); // after 23:00 the next full hour is tomorrow
  $("ev-allday").checked = false;
  $("ev-start").value = `${pad(start.getHours())}:00`;
  $("ev-end").value = `${pad(end.getHours())}:00`;
  $("ev-error").hidden = true;
  // The default calendar (DEFAULT_CALENDAR) unless it isn't shown, then the last one used.
  const wanted = (state.config.defaultCalendar || "").toLowerCase();
  const preferred = calendars.find((c) => wanted && (c.id.toLowerCase() === wanted || c.name.toLowerCase() === wanted));
  const remembered = rememberedCalendar();
  const selected = preferred ? preferred.id : calendars.some((c) => c.id === remembered) ? remembered : calendars[0].id;
  $("ev-calendars").replaceChildren(...calendars.map((c) => h("button", {
    type: "button", class: `chip${c.id === selected ? " on" : ""}`, "data-id": c.id,
    onclick: (event) => {
      for (const chip of $("ev-calendars").children) chip.classList.remove("on");
      event.currentTarget.classList.add("on");
    },
  }, h("i", { style: { "--c": c.color } }), c.name)));
  syncEventSheet();
  $("event-sheet").hidden = false;
  $("ev-title").focus();
}

function syncEventSheet() {
  $("ev-times").hidden = $("ev-allday").checked;
  const today = dateInputValue(new Date());
  const tomorrow = dateInputValue(addDays(new Date(), 1));
  for (const chip of $("ev-days").querySelectorAll(".chip")) {
    const value = chip.dataset.offset === "0" ? today : tomorrow;
    chip.classList.toggle("on", $("ev-date").value === value);
  }
}

function closeEventSheet() {
  $("event-sheet").hidden = true;
}

async function saveEvent(event) {
  event.preventDefault();
  const error = $("ev-error");
  const title = $("ev-title").value.trim();
  const day = $("ev-date").value;
  const chip = $("ev-calendars").querySelector(".chip.on");
  error.hidden = true;
  if (!title) {
    error.textContent = t.needTitle;
    error.hidden = false;
    $("ev-title").focus();
    return;
  }
  const payload = { calendar: chip.dataset.id, title, location: $("ev-location").value.trim() };
  if ($("ev-allday").checked) {
    Object.assign(payload, { allDay: true, start: day });
  } else {
    const start = new Date(`${day}T${$("ev-start").value}`);
    let end = new Date(`${day}T${$("ev-end").value}`);
    if (end <= start) end = new Date(end.getTime() + 86_400_000); // e.g. 23:00–01:00
    Object.assign(payload, { allDay: false, start: isoLocal(start), end: isoLocal(end) });
  }
  $("ev-save").disabled = true;
  try {
    const created = await api("/api/events", { method: "POST", body: JSON.stringify(payload) });
    try { localStorage.setItem("fd:eventCalendar", payload.calendar); } catch { /* private mode */ }
    closeEventSheet();
    toast(t.added(title), { label: t.undo, run: () => removeEvent(created) });
    loadCalendar();
  } catch (err) {
    error.textContent = err.message || t.saveFailed;
    error.hidden = false;
  } finally {
    $("ev-save").disabled = false;
  }
}

async function removeEvent(created) {
  const query = new URLSearchParams({ calendar: created.calendar, id: created.eventId });
  try {
    await api(`/api/events?${query}`, { method: "DELETE" });
    toast(t.removed);
  } catch (err) {
    toast(err.message || t.saveFailed);
  }
  loadCalendar();
}

$("add-event").addEventListener("click", openEventSheet);
$("ev-cancel").addEventListener("click", closeEventSheet);
$("event-sheet").addEventListener("click", (event) => { if (event.target === $("event-sheet")) closeEventSheet(); });
$("event-form").addEventListener("submit", saveEvent);
$("ev-allday").addEventListener("change", syncEventSheet);
$("ev-date").addEventListener("change", syncEventSheet);
for (const chip of $("ev-days").querySelectorAll(".chip")) {
  chip.addEventListener("click", () => {
    $("ev-date").value = dateInputValue(addDays(new Date(), Number(chip.dataset.offset)));
    syncEventSheet();
  });
}

// ---------- weather ----------

const WEATHER_ICONS = [
  [[0], "☀️", "🌙"], [[1], "🌤️", "🌙"], [[2], "⛅", "☁️"], [[3], "☁️"], [[45, 48], "🌫️"],
  [[51, 53, 55, 56, 57], "🌦️"], [[61, 63, 65, 66, 67], "🌧️"], [[80, 81, 82], "🌦️"],
  [[71, 73, 75, 77, 85, 86], "🌨️"], [[95, 96, 99], "⛈️"],
];

function weatherIcon(code, isDay = true) {
  const entry = WEATHER_ICONS.find(([codes]) => codes.includes(code));
  if (!entry) return "🌡️";
  return !isDay && entry[2] ? entry[2] : entry[1];
}

const degrees = (value) => (value == null ? "–" : `${Math.round(value)}°`);
const forecastFor = (iso) => state.weather && state.weather.days.find((d) => d.date === iso);

async function loadWeather() {
  if (!state.config.weather) return;
  try {
    state.weather = await api("/api/weather");
  } catch {
    // Keep the last forecast on a blip; the header just shows what it has.
  }
  renderWeather();
  renderCalendar(); // the days have theirs
  renderPlan(); // and so has tomorrow
}

function updateAmbience(now = new Date()) {
  const w = state.weather && state.weather.now;
  const cd = state.config && state.config.countdown;
  setAmbience({ code: w ? w.code : null, isDay: w ? w.isDay : true, now, countdownTo: cd ? new Date(cd.to) : null });
}

function renderWeather() {
  updateAmbience();
  const el = $("weather");
  const data = state.weather;
  const now = new Date();
  const tomorrow = now.getHours() >= TOMORROW_WEATHER_FROM;
  const day = data && data.days[tomorrow ? 1 : 0];
  if (!day) {
    el.hidden = true;
    return;
  }

  const icon = tomorrow ? weatherIcon(day.code) : weatherIcon(data.now.code, data.now.isDay);
  const extras = [];
  if (day.rainChance >= 30) extras.push(`☔ ${day.rainChance}%`);
  if (day.wind >= 10) extras.push(`💨 ${Math.round(day.wind)} m/s`);
  const slots = [8, 12, 16, 20]
    .map((hour) => data.hours.find((x) => x.time === `${day.date}T${pad(hour)}:00`))
    .filter((x) => x && (tomorrow || Number(x.time.slice(11, 13)) > now.getHours()));

  el.replaceChildren(
    h("div", { class: "weather-main" },
      h("span", { class: "weather-icon" }, icon),
      !tomorrow && h("span", { class: "weather-temp" }, degrees(data.now.temp)),
      h("div", { class: "weather-text" },
        h("div", { class: "weather-label" }, tomorrow ? t.tomorrow : t.today),
        h("div", { class: "weather-range" }, h("span", {}, `↑${degrees(day.max)}`), " ", h("span", {}, `↓${degrees(day.min)}`)),
        extras.length > 0 && h("div", { class: "weather-extra" }, extras.flatMap((x) => [h("span", {}, x), " "])))),
    slots.length > 0 && h("div", { class: "weather-hours" }, slots.map((x) => h("div", { class: "weather-hour" },
      h("div", { class: "h" }, x.time.slice(11, 13)),
      h("div", { class: "i" }, weatherIcon(x.code, x.isDay)),
      h("div", {}, degrees(x.temp))))));
  el.hidden = false;
}

// ---------- spotify ----------
// What the connected Spotify account is playing, on which speaker, with pause and skip.

async function loadSpotify() {
  if (!state.config.spotify || document.hidden || isDark()) return;
  state.spotifyAsked = Date.now();
  try {
    state.spotify = await api("/api/spotify");
    state.spotifyAt = Date.now();
  } catch (err) {
    state.spotify = err.code === "spotify_not_connected" ? null : state.spotify;
  }
  renderSpotify();
}

const SP_PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z"/></svg>';
const SP_PAUSE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/></svg>';

function renderSpotify() {
  const sp = state.spotify;
  if ($("spotify-panel").hidden === !!sp) {
    $("spotify-panel").hidden = !sp;
    arrangeSoon();
  }
  if (!sp) return;
  const item = sp.item;
  $("spotify-panel").classList.toggle("idle", !item);
  $("sp-title").textContent = item ? item.title : t.spNothing;
  $("sp-artist").textContent = item ? item.artist : t.spStart;
  $("sp-device").textContent = sp.device && sp.device.name ? sp.device.name : "";
  $("sp-logo").href = (item && item.url) || "https://open.spotify.com";
  const art = $("sp-art");
  if (item && item.image) {
    if (art.dataset.src !== item.image) {
      art.dataset.src = item.image;
      art.replaceChildren(h("img", { src: item.image, alt: "" }));
    }
  } else {
    delete art.dataset.src;
    art.replaceChildren(h("span", { class: "sp-note" }, "♫"));
  }
  const play = $("sp-play");
  play.innerHTML = sp.playing ? SP_PAUSE : SP_PLAY;
  play.classList.toggle("on", sp.playing);
  drawMusic();
  tickSpotify();
}

const songElapsed = (sp) => (sp.progress || 0) + (sp.playing ? Date.now() - state.spotifyAt : 0);

// Something was started from here: show it at once, and ask Spotify what became of it in a moment.
function spotifyStarted(what, speaker) {
  const artist = what.kind === "track" ? what.by : join(" · ", t.mwKind[what.kind], what.by);
  state.spotify = { ...(state.spotify || {}), playing: true, progress: 0, device: { ...((state.spotify || {}).device || {}), name: speaker },
    item: { title: what.title, artist, image: what.image, duration: 0, url: "" } };
  state.spotifyAt = Date.now();
  renderSpotify();
  for (const ms of [1200, 4000]) setTimeout(loadSpotify, ms);
}

function placeMusic() {
  setUpMusic({
    words: () => t, api, act: spotifyAction, started: spotifyStarted, reload: (ms) => setTimeout(loadSpotify, ms),
    song: () => state.spotify && { ...state.spotify, elapsed: songElapsed(state.spotify) },
    moved: (name) => { if (state.spotify) { state.spotify.device = { ...(state.spotify.device || {}), name }; renderSpotify(); } },
    hint: () => state.config.assistant && voice.on && t.mwHint(state.config.assistant.name),
  });
  $("spotify-panel").addEventListener("click", (event) => {
    // The way the tap came, as the play button has a new icon by now.
    if (isArranging() || event.composedPath().some((el) => el.matches && el.matches(".sp-controls, .tile-name, .tile-tools, .tile-size"))) return;
    if (!wideHeader.matches && $("spotify-panel").classList.contains("folded")) return; // a tap unfolds it
    event.preventDefault(); // the logo is a link to Spotify, for when there's no window
    openMusic();
  });
}

// Move the progress bar along between polls.
function tickSpotify() {
  const sp = state.spotify;
  tickMusic();
  if (!sp || !sp.item || !sp.item.duration) { $("sp-fill").style.width = "0"; return; }
  const elapsed = songElapsed(sp);
  $("sp-fill").style.width = `${Math.min(100, (elapsed / sp.item.duration) * 100)}%`;
  if (sp.playing && elapsed > sp.item.duration + 1500 && !state.spotifySoon) { // next song: ask now
    state.spotifySoon = true;
    setTimeout(() => { state.spotifySoon = false; loadSpotify(); }, 800);
  }
}

async function spotifyAction(action) {
  const sp = state.spotify;
  if (sp && action === "toggle") { // answer the tap at once; Spotify catches up
    action = sp.playing ? "pause" : "play";
    sp.progress = (sp.progress || 0) + (sp.playing ? Date.now() - state.spotifyAt : 0);
    state.spotifyAt = Date.now();
    sp.playing = !sp.playing;
    renderSpotify();
  }
  try {
    await api(`/api/spotify/${action}`, { method: "POST" });
  } catch (err) {
    toast(t.mwWrong[err.code] || t.mwWrong.other);
  }
  setTimeout(loadSpotify, 600);
}

// ---------- upcoming trips ----------
// From the flights Gmail puts in the calendar: out from home starts a trip, the flight home ends it.

// Gmail names places in the account's language; a few common ones, in Swedish.
const PLACES_SV = { Gothenburg: "Göteborg", Copenhagen: "Köpenhamn", Lisbon: "Lissabon", Rome: "Rom",
  Athens: "Aten", Brussels: "Bryssel", Munich: "München", Vienna: "Wien", Prague: "Prag", Warsaw: "Warszawa",
  Nice: "Nice", Malaga: "Málaga", Seville: "Sevilla", Venice: "Venedig", Florence: "Florens", Milan: "Milano",
  Geneva: "Genève", Zurich: "Zürich", Helsinki: "Helsingfors", Reykjavik: "Reykjavik", "New York": "New York" };

const TRIP_ICONS = { flight: "✈︎", train: "🚆", car: "🚗", away: "🧳" };
const tripIcons = (modes) => (modes && modes.length ? modes : ["flight"]).map((m) => TRIP_ICONS[m] || "🧳").join("");

async function loadTrips() {
  try {
    state.trips = (await api("/api/trips")).trips;
  } catch {
    return; // keep what's showing
  }
  renderTrips();
}

function tripPlace(trip) {
  const sv = document.documentElement.lang === "sv";
  return trip.destination.split(" → ").map((p) => (sv && PLACES_SV[p]) || p).join(" → ");
}

const tripWhen = (trip) => (new Date(trip.start) <= new Date() ? t.tripNow
  : t.tripIn(Math.round((startOfDay(new Date(trip.start)) - startOfDay(new Date())) / 86_400_000)));

function tripsSummary() {
  const [next] = state.trips || [];
  return next && `${tripIcons(next.modes)} ${tripPlace(next)} · ${tripWhen(next).toLowerCase()}`;
}

function renderTrips() {
  const trips = state.trips || [];
  $("trips-panel").hidden = !trips.length;
  arrangeSoon();
  if (!trips.length) return;
  $("trips").replaceChildren(...trips.map((trip) => {
    const start = new Date(trip.start);
    const end = trip.end && new Date(trip.end);
    const away = start <= new Date();
    const nights = end ? Math.round((startOfDay(end) - startOfDay(start)) / 86_400_000) : null;
    const when = [
      end ? `${fmt.shortDate.format(start)} – ${fmt.shortDate.format(end)}` : fmt.shortDate.format(start),
      end ? t.nights(nights) : t.noReturn,
    ].join(" · ");
    return h("div", { class: `trip${away ? " away" : ""}` },
      h("div", { class: "trip-top" },
        h("span", { class: "trip-place" }, h("span", { "aria-hidden": "true" }, `${tripIcons(trip.modes)} `), tripPlace(trip)),
        h("span", { class: "trip-when" }, tripWhen(trip))),
      h("div", { class: "trip-detail" }, when, h("span", { class: "trip-flights" }, trip.flights.join(" · "))));
  }));
}

// ---------- who does what, today or tomorrow ----------
// Until the afternoon the tile is about today; from 17:00, once everyone's picked up, about tomorrow.

const PLAN_TURNS = 17;
const OUT_BY = 10; // by then everybody has got dressed
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
let planWrites = Promise.resolve(); // one at a time, so two quick taps don't overwrite each other
let planPending = 0;
let planTaps = 0;

async function loadPlan() {
  if (!state.config.plan || planPending) return;
  const taps = planTaps;
  try {
    showPlan((await api(`/api/plan?start=${isoDay(new Date())}&days=14`)).days, taps);
  } catch {
    // keep what's showing
  }
}

function showPlan(days, taps) {
  if (!days || planPending || taps !== planTaps) return; // something was tapped meanwhile
  state.plan = days;
  renderPlan();
}

const planValue = (day, field) => (field.startsWith("work:") ? day.work[field.slice(5)] : day[field]) || null;

function setPlan(day, field, value) {
  if (field.startsWith("work:")) day.work[field.slice(5)] = value;
  else day[field] = value;
  renderPlan();
  planPending++;
  planTaps++;
  planWrites = planWrites
    .then(() => api(`/api/plan/${day.date}`, { method: "PUT", body: JSON.stringify({ field, value }) }))
    .catch(() => toast(t.saveFailed))
    .finally(() => { planPending--; if (!planPending) loadPlan(); });
}

// The fields of a day: [field, label, [[value, text], …]].
function planFields() {
  const people = Object.entries(state.config.plan);
  const places = ["home", "office", "off"].map((p) => [p, t.work[p]]);
  return [
    ["drop", t.dropOff, [...people, ["none", t.nobody]]],
    ["pickup", t.pickUp, [...people, ["none", t.nobody]]],
    ...people.map(([id, name]) => [`work:${id}`, name, places]),
  ];
}

// Last week's choice shows as a dashed hint until somebody picks.
function planChoice(day, [field, label, options]) {
  const value = planValue(day, field);
  const usual = value ? null : planValue(day.usual, field);
  return h("div", { class: "plan-field", role: "group", "aria-label": label },
    h("span", { class: "plan-label" }, label),
    h("span", { class: "seg" }, options.map(([id, text]) => h("button", {
      type: "button",
      class: id === value ? "on" : id === usual ? "usual" : "",
      "aria-pressed": String(id === value),
      onclick: () => setPlan(day, field, id === value ? null : id),
    }, text))));
}

function planDay() {
  const now = new Date();
  const shown = startOfDay(now);
  if (now.getHours() >= PLAN_TURNS) shown.setDate(shown.getDate() + 1);
  return shown;
}

// What a child needs outdoors that day, for what's left of it.
function wearFor(iso) {
  const hours = ((state.weather && state.weather.hours) || []).filter((x) => x.time.startsWith(iso));
  return clothes(hours, iso === isoDay(new Date()) ? new Date().getHours() : 0);
}

const wearText = (ids) => cap(fmt.list.format(ids.map((id) => t.wear[id])));

// "08:00 Förskola", the next thing that day with a time.
function firstUp(iso) {
  const [first] = ((state.calendar && state.calendar.events) || [])
    .filter((e) => !e.allDay && isoDay(new Date(e.start)) === iso && new Date(e.end) > new Date())
    .sort((a, b) => new Date(a.start) - new Date(b.start));
  return first ? `${fmt.time.format(new Date(first.start))} ${first.title || t.noTitle}` : "";
}

function renderPlan() {
  const shown = planDay();
  const iso = isoDay(shown);
  const day = (state.plan || []).find((d) => d.date === iso);
  $("plan-panel").hidden = !day;
  if (day) {
    const isToday = shown <= new Date();
    $("plan-title").replaceChildren(isToday ? t.today : t.tomorrow, h("span", { class: "plan-date" }, shortDay(iso).toLowerCase()));
    const chosen = planFields().some(([field]) => planValue(day, field));
    const listed = state.view !== "week" && (isToday || agendaDays() > 1); // the calendar says what's first
    const first = !listed && firstUp(iso);
    const forecast = forecastFor(iso);
    const wear = day.free || (isToday && new Date().getHours() >= OUT_BY) ? [] : wearFor(iso);
    $("plan").replaceChildren(
      day.free && !chosen ? h("div", { class: "plan-free" }, t.freeDay)
        : h("div", { class: "plan-fields" }, planFields().map((f) => planChoice(day, f))),
      h("div", { class: "plan-foot" },
        forecast && h("span", {}, `${weatherIcon(forecast.code)} ${degrees(forecast.min)} – ${degrees(forecast.max)}`,
          wear.length ? h("span", { class: "plan-wear" }, ` · ${wearText(wear)}`) : (forecast.rainChance || 0) >= 30 && ` · ☔ ${forecast.rainChance}%`),
        first && h("span", { class: "plan-first" }, `${t.firstUp}: ${first}`)));
  }
  if (!$("voice-sheet").hidden && document.querySelector(".plan-days")) renderPlanSheet();
  arrangeSoon();
}

// "Alex drops off", "Sam: office"
function planLines(day) {
  const people = state.config.plan;
  return [
    day.drop && t.dropsOff(people[day.drop] || t.nobody), day.pickup && t.picksUp(people[day.pickup] || t.nobody),
    ...Object.entries(day.work).map(([id, place]) => people[id] && `${people[id]}: ${t.work[place].toLowerCase()}`),
  ].filter(Boolean);
}

function planSummary() {
  const day = (state.plan || []).find((d) => d.date === isoDay(planDay()));
  return day ? planLines(day).join(" · ") || (day.free ? t.freeDay : t.notPlanned) : "";
}

function renderPlanSheet() {
  const fields = planFields();
  document.querySelector(".plan-days").replaceChildren(...(state.plan || []).map((day) => {
    const date = parseWhen(day.date, true);
    return h("div", { class: `plan-day${day.free ? " free" : ""}` },
      h("div", { class: "plan-day-name" }, cap(fmt.weekdayDate.format(date)), day.free && h("span", { class: "plan-label" }, ` ${t.freeDay}`)),
      h("div", { class: "plan-fields" }, fields.map((f) => planChoice(day, f))));
  }));
}

function openPlan() {
  showSheet(t.planTitle, h("div", { class: "plan-days" }));
  renderPlanSheet();
}

// ---------- our day, in pictures (day.js) ----------

const AFTER_PICKUP = 15; // what starts from this hour on comes after the pick-up
const NIGHTS_AHEAD = 14; // how long before a trip its nights are counted
const MOONS = 7; // more than this are only a number
const MOST_EVENTS = 4;
const PEOPLE_COLORS = ["#c8581f", "#2f7d95"];

// kind: "morning" (today), "night" (tomorrow, and then it's time to sleep), or nothing: the day the plan tile is about.
function openDay(kind = "") {
  const now = new Date();
  const shown = kind === "morning" ? startOfDay(now) : kind === "night" ? addDays(now, now.getHours() < 12 ? 0 : 1) : planDay();
  const name = (state.config.child && state.config.child.name) || "";
  const greeting = kind === "morning" ? t.goodMorning(name) : kind === "night" ? t.goodNight(name) : "";
  const names = dayNames(shown, []);
  const said = names.filter((day) => !namePictures(day).length && !day.endsWith("börjar")).map(lowerFirst);
  const day = daysFromToday(shown) === 0 ? "Idag" : "Imorgon";
  const steps = daySteps(shown, day);
  const head = `${kind ? `${kind === "morning" ? "God morgon" : "God natt"}${name && ` ${name}`}! ` : ""}${day} är det ${
    svList([SV_WEEKDAY.format(shown), ...said])}.`;
  const readAll = async () => {
    hush();
    const finished = await speak([head, ...steps.map((step) => step.say), kind === "night" && "Sov gott!"].filter(Boolean), (i) => pointAt(i - 1));
    if (finished) pointAt(-1);
  };
  showDay({
    title: greeting || (daysFromToday(shown) === 0 ? t.today : t.tomorrow), date: shown, words: t, steps,
    sub: join(" · ", cap(fmt.weekdayDate.format(shown)), ...names),
    again: () => { unlockSpeech(); readAll(); },
    read: async (step) => {
      unlockSpeech();
      hush();
      pointAt(steps.indexOf(step));
      if (await speak(step.say)) pointAt(-1);
    },
    closed: () => {
      hush();
      const hour = new Date().getHours();
      if (kind !== "night" || (hour < BEDTIME[0] && hour >= BEDTIME[1])) return;
      Object.assign(state, { asleep: true, lastTouch: 0 });
      tickClock();
    },
  });
  return readAll();
}

function daySteps(shown, day) {
  const iso = isoDay(shown);
  const steps = [];
  const add = (pictures, text, say, more = {}) => steps.push({ pictures: [pictures].flat(), text, say, ...more });

  const events = familyEvents(shown);
  for (const name of dayNames(shown, events)) {
    if (namePictures(name).length) add(namePictures(name), name, `${day === "Idag" ? "Det" : "Då"} är ${day === "Idag" ? "" : "det "}${lowerFirst(name)}!`);
  }

  const forecast = forecastFor(iso);
  if (forecast) {
    add(weatherIcon(forecast.code), degrees(forecast.max), `${day} blir det ${weatherSv(forecast.code)} och ${round(forecast.max)} grader ute.`);
  }
  const wear = wearFor(iso);
  if (wear.length) add(clothesPictures(wear), wearText(wear), `Då behövs ${svList(wear.map((id) => STRINGS.sv.wear[id]))}.`);

  const planned = (state.plan || []).find((d) => d.date === iso);
  const people = Object.keys(state.config.plan || {});
  const person = (id, does, svDoes) => {
    if (!people.includes(id)) return;
    const called = cap(((state.config.child && state.config.child.says) || {})[id] || state.config.plan[id]);
    add([], does(called), `${called} ${svDoes}.`, { letter: called[0], color: PEOPLE_COLORS[people.indexOf(id)] });
  };
  if (planned && planned.free && !planned.drop) add("🏠", t.freeDay, `${day} är det ledigt.`);

  const later = events.filter((event) => !event.whole && event.s.getHours() >= AFTER_PICKUP);
  const show = (event) => add(eventPicture(event.title || ""), join(" ", !event.whole && fmt.time.format(event.s), event.title || t.noTitle),
    `${event.title || "Något"}${event.whole ? "" : `, ${svTime(event.s)}`}.`);
  events.filter((event) => event.whole).forEach(show);
  if (planned) person(planned.drop, t.dropsOff, "lämnar");
  events.filter((event) => !event.whole && !later.includes(event)).forEach(show);
  if (planned) person(planned.pickup, t.picksUp, "hämtar");
  later.forEach(show);

  const dinner = (state.dinners || []).find((dish) => dish.date === iso);
  if (dinner) add(dishPicture(dinner.title), dinner.title, `Till middag blir det ${lowerFirst(dinner.title)}.`);

  const nights = (n, picture, what, say) => add(n > 0 && n <= MOONS ? Array(n).fill("🌙") : picture, t.nightsTo(n, what), say);
  const sleeps = (n) => (n === 1 ? "en natt" : `${n} nätter`);
  const trip = (state.trips || []).find((next) => daysFromToday(new Date(next.start)) >= 0);
  const until = trip ? daysFromToday(new Date(trip.start)) : NIGHTS_AHEAD + 1;
  if (until <= NIGHTS_AHEAD) {
    nights(until, tripIcons(trip.modes), tripPlace(trip), until ? `Om ${sleeps(until)} åker vi till ${tripPlace(trip)}.` : `Idag åker vi till ${tripPlace(trip)}!`);
  }
  const now = new Date();
  const toChristmas = 24 - now.getDate();
  if (now.getMonth() === 11 && toChristmas > 0) nights(toChristmas, "🎄", t.christmasEve, `Det är ${sleeps(toChristmas)} kvar till julafton.`);
  return steps;
}

// What's still to come that day in the family's own calendar (DEFAULT_CALENDAR; everybody's if it isn't set).
function familyEvents(shown) {
  const data = state.calendar;
  if (!data || data.offset) return [];
  const family = data.calendars.find((calendar) => calendar.name === state.config.defaultCalendar);
  return eventsOn(dated(data.events), shown, addDays(shown, 1))
    .filter((event) => (!family || event.calendar === family.id) && event.e > new Date()).slice(0, MOST_EVENTS);
}

// ---------- dinner: tonight and the next few, suggested ----------

async function loadDinners() {
  if (!state.config.dinners) return;
  try {
    state.dinners = (await api("/api/dinners", { timeout: 120_000 })).dinners; // new suggestions take a while
  } catch {
    // keep what's showing
  }
  renderDinners();
}

function dinnerDay(date) {
  const days = daysFromToday(parseWhen(date, true));
  return days === 0 ? t.tonight : days === 1 ? t.tomorrow : cap(fmt.weekdayDate.format(parseWhen(date, true)));
}

const shortDay = (date) => { const d = parseWhen(date, true); return `${cap(fmt.shortWeekday.format(d))} ${fmt.shortDate.format(d)}`; };

function dinnerButtons(dish) {
  const busy = dinnerIsBusy(dish);
  return h("div", { class: "dinner-buttons" },
    h("button", { type: "button", class: "tile-button", disabled: busy, onclick: () => swapDinner(dish) }, busy ? "…" : `↻ ${t.swap}`),
    h("button", { type: "button", class: "tile-button", disabled: busy || dish.shopped, onclick: () => shopFor([dish]) },
      dish.shopped ? `✓ ${t.shopped}` : `🛒 ${t.shop}`));
}

const comingDinners = () => (state.dinners || []).filter((d) => d.date >= isoDay(new Date()));
const dinnerIsBusy = (dish) => state.dinnerBusy === dish.date || state.dinnerBusy === "all";

function dinnerSummary() {
  const [next] = comingDinners();
  return next && (next.date === isoDay(new Date()) ? next.title : `${shortDay(next.date)}: ${next.title}`);
}

function renderDinners() {
  const dishes = comingDinners();
  $("dinner-panel").hidden = !dishes.length;
  const unshopped = dishes.filter((dish) => !dish.shopped);
  $("dinner").replaceChildren(...dishes.map((dish, i) => {
    const busy = dinnerIsBusy(dish);
    return h("div", { class: `dish${i ? "" : " next"}` },
      h("button", { type: "button", class: "dish-open", onclick: () => openDinner(dish) },
        h("span", { class: "dish-day" }, i ? shortDay(dish.date) : dinnerDay(dish.date)),
        h("span", { class: "dish-title" }, dish.title)),
      h("button", { type: "button", class: "dish-button", disabled: busy, "aria-label": t.swap, onclick: () => swapDinner(dish) }, busy ? "…" : "↻"),
      h("button", { type: "button", class: "dish-button", disabled: busy || dish.shopped, "aria-label": dish.shopped ? t.shopped : t.shop,
        onclick: () => shopFor([dish]) }, dish.shopped ? "✓" : "🛒"));
  }), unshopped.length > 1 ? h("button", { type: "button", class: "more-days", disabled: !!state.dinnerBusy, onclick: () => shopFor(unshopped) },
    `🛒 ${t.shopAll}`) : "");
  arrangeSoon();
}

function openDinner(dish) {
  showSheet(`${dinnerDay(dish.date)} · ${dish.title}`, h("div", { class: "recipe" },
    dinnerButtons(dish),
    h("h3", {}, t.ingredients), h("ul", {}, dish.ingredients.map((i) => h("li", {}, i))),
    h("h3", {}, t.recipe), h("ol", {}, dish.steps.map((step) => h("li", {}, withTimers(step, timerTapped))))));
  keepSheet(COOKING_MS);
}

async function dinnerAction(dish, all, path, body, done) {
  const open = !!document.querySelector(".recipe") && !$("voice-sheet").hidden;
  state.dinnerBusy = all ? "all" : dish.date;
  renderDinners();
  if (open) openDinner(dish);
  let result = null;
  try {
    result = await api(`/api/dinners/${path}`, { method: "POST", body: JSON.stringify(body), timeout: 120_000 });
  } catch (err) {
    toast(err.message || t.saveFailed);
  }
  state.dinnerBusy = null;
  if (result) done(result);
  renderDinners();
  if (open && !$("voice-sheet").hidden && document.querySelector(".recipe")) {
    openDinner((state.dinners || []).find((d) => d.date === dish.date) || dish);
  }
}

function swapDinner(dish) {
  return dinnerAction(dish, false, `${dish.date}/swap`, { wish: "" }, (fresh) => {
    state.dinners = state.dinners.map((d) => (d.date === fresh.date ? fresh : d));
  });
}

// What these dinners need goes on the shopping list, each thing once.
function shopFor(dishes) {
  const wanted = dishes.map((dish) => dish.date);
  return dinnerAction(dishes[0], dishes.length > 1, "shop", { days: wanted }, ({ days, list, list_id: listId, items, ids, ticked }) => {
    state.dinners = state.dinners.map((d) => (days.includes(d.date) ? { ...d, shopped: true } : d));
    loadLists();
    if (!items.length) { toast(t.nothingToBuy); return; }
    toast(t.onList(items.length, list), { label: t.undo, run: async () => {
      try {
        await api("/api/dinners/shop/undo", { method: "POST", body: JSON.stringify({ days, list_id: listId, ids, ticked }) });
      } catch {
        toast(t.saveFailed);
      }
      loadDinners();
      loadLists();
    } });
  });
}

// ---------- points & balances ----------

async function loadAccounts() {
  if (state.config.accounts === false) return;
  try {
    state.accounts = await api("/api/accounts");
  } catch {
    // Not important enough to show an error on the kitchen screen.
  }
  renderAccounts();
}

function accountAmount(item) {
  const locale = document.documentElement.lang === "sv" ? "sv-SE" : "en-GB";
  if (item.unit === "points") return `${new Intl.NumberFormat(locale).format(item.value)} ${t.points}`;
  try {
    const decimals = item.decimals && !Number.isInteger(item.value) ? item.decimals : 0; // Split shows öre
    return new Intl.NumberFormat(locale, {
      style: "currency", currency: item.unit, minimumFractionDigits: decimals, maximumFractionDigits: decimals,
    }).format(item.value);
  } catch {
    return `${Math.round(item.value)} ${item.unit}`;
  }
}

function accountsSummary() {
  const items = (state.accounts && state.accounts.items) || [];
  return [items.some((item) => item.toReview) && h("span", { class: "bang" }, "!"), items.map(accountAmount).join(" · ")];
}

function renderAccounts() {
  const items = (state.accounts && state.accounts.items) || [];
  $("accounts-panel").hidden = items.length === 0 && !state.config.financesUrl;
  arrangeSoon();
  const detail = (item) => {
    if (item.debtor) return t.owes(item.debtor, item.creditor);
    if (item.name === "Split") return t.settled;
    return [item.detail, item.updated && t.updatedOn(fmt.shortDate.format(parseWhen(item.updated, true)))]
      .filter(Boolean).join(" · ");
  };
  // Entries waiting in Split's review: a "!" here, and a dot on the ASCA button.
  const attention = (item) => {
    if (!item.toReview) return null;
    const text = [h("span", { class: "bang", "aria-hidden": "true" }, "!"), t.toReview(item.toReview, item.reviewers || [])];
    return h("button", { type: "button", class: "attention", onclick: openReview }, text);
  };
  const waiting = items.reduce((sum, item) => sum + (item.toReview || 0), 0);
  $("apps-link").classList.toggle("has-attention", waiting > 0);
  $("accounts").replaceChildren(...items.map((item) => h("div", {},
    h("div", { class: "account" },
      h("span", { class: "name" }, item.name),
      h("span", { class: "value" }, accountAmount(item))),
    h("div", { class: "account-detail" }, detail(item)),
    attention(item))));
}

// ---------- approving Split entries ----------
// The iPad is signed in as one person; whoever is in front of it picks who they are first.

const review = { person: null, entries: [], people: {} };

async function openReview() {
  let data;
  try {
    data = await api("/api/split/review");
  } catch (err) {
    // Not set up for approving here: open Split itself.
    if (state.config.financesUrl) window.open(state.config.financesUrl, "_blank", "noopener");
    else toast(err.message || t.couldNotLoad);
    return;
  }
  review.entries = data.entries;
  review.people = data.people;
  review.person = null; // ask every time, so nothing is approved in the wrong name
  renderReview();
}

function renderReview() {
  const kr = (ore) => formatKronor(ore);
  const name = (id) => review.people[id] || id;
  const who = h("div", { class: "chips review-who" },
    h("span", {}, t.whoAreYou),
    Object.entries(review.people).map(([id, label]) => h("button", {
      type: "button", class: `chip${review.person === id ? " on" : ""}`,
      onclick: () => { review.person = id; renderReview(); },
    }, label)));
  const rows = review.entries.map((e) => {
    const mine = review.person && (!e.reviewer || e.reviewer === review.person);
    const what = e.type === "settlement" ? t.transfer(name(e.paid_by), name(e.paid_to)) : t.paidBy(name(e.paid_by));
    const date = fmt.shortDate.format(parseWhen(e.date, true));
    return h("div", { class: "review-row" },
      h("div", { class: "review-what" },
        h("span", { class: "review-desc" }, e.description || "—"),
        h("span", { class: "review-amount" }, kr(e.amount))),
      h("div", { class: "review-detail" }, [what, date, e.reviewer && t.theirTurn(name(e.reviewer))].filter(Boolean).join(" · ")),
      h("div", { class: "review-actions" },
        [["approve", t.approve], ["private", t.keepPrivate], ["delete", t.deleteEntry]].map(([action, label]) =>
          h("button", {
            type: "button", class: action === "approve" ? "" : "secondary", disabled: !mine,
            onclick: () => decideReview(e, action),
          }, label))));
  });
  showSheet(t.approveTitle, who, ...(rows.length ? rows : [h("p", { class: "empty" }, t.nothingWaiting)]));
}

async function decideReview(entry, action) {
  if (action === "delete" && !confirm(t.confirmDelete(entry.description || "—"))) return;
  try {
    await api(`/api/split/review/${entry.id}`, {
      method: "POST", body: JSON.stringify({ action, person: review.person }),
    });
  } catch (err) {
    toast(err.message || t.saveFailed);
    return;
  }
  review.entries = review.entries.filter((e) => e.id !== entry.id);
  toast(`${t.decided[action]} · ${review.people[review.person] || review.person}`);
  renderReview();
  loadAccounts();
}

// ---------- lists ----------

const MAX_SUGGESTED = 4;
const listPanels = new Map(); // key -> { panel, count, body, form }

async function loadLists() {
  if (state.pendingWrites) return; // don't clobber an optimistic update
  state.listsAsked = Date.now();
  try {
    const data = await api("/api/lists");
    if (state.pendingWrites) return;
    state.lists = data.lists;
    state.listsError = null;
  } catch (err) {
    if (!(state.lists && (err.code === "network" || err.code === "keep_error"))) state.listsError = err;
  }
  renderLists();
}

function replaceList(updated) {
  if (!state.lists) return;
  state.lists = state.lists.map((l) => (l.id === updated.id ? updated : l));
}

async function toggleItem(list, item) {
  const checked = !item.checked;
  item.checked = checked;
  if (checked) {
    state.lingering.set(item.id, Date.now() + LINGER_MS);
    setTimeout(renderLists, LINGER_MS + 50);
  } else {
    state.lingering.delete(item.id);
  }
  state.pendingWrites++;
  renderLists();
  try {
    replaceList(await api(`/api/lists/${encodeURIComponent(list.id)}/items/${encodeURIComponent(item.id)}`, {
      method: "PUT", body: JSON.stringify({ checked }),
    }));
  } catch (err) {
    item.checked = !checked;
    state.lingering.delete(item.id);
    toast(err.code === "not_found" ? err.message : t.saveFailed);
  } finally {
    state.pendingWrites--;
    renderLists();
  }
}

async function addItem(list, input) {
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  state.pendingWrites++;
  try {
    const { added, ...updated } = await api(`/api/lists/${encodeURIComponent(list.id)}/items`, {
      method: "POST", body: JSON.stringify({ text }),
    });
    replaceList(updated);
    if (added.was === "open") toast(t.alreadyOn(added.text, list.title));
  } catch (err) {
    if (!input.value) input.value = text;
    toast(t.saveFailed);
  } finally {
    state.pendingWrites--;
    renderLists();
  }
}

// While somebody types: what's been on the list before and fits. A tap puts it back.
function suggestItems({ list, input, before }) {
  const typed = input.value.trim().toLowerCase();
  const texts = typed && list ? [...new Set(list.items.filter((it) => it.checked).map((it) => it.text))] : [];
  const fits = texts.filter((text) => text.toLowerCase().includes(typed));
  const place = (text) => (text.toLowerCase() === typed ? 0 : text.toLowerCase().startsWith(typed) ? 1 : 2);
  fits.sort((a, b) => place(a) - place(b));
  before.replaceChildren(...fits.slice(0, MAX_SUGGESTED).map((text) => h("button", {
    type: "button", class: "chip", onclick: () => { input.value = text; addItem(list, input); before.replaceChildren(); input.focus(); },
  }, text)));
}

function itemButton(list, item) {
  const li = h("li", { "data-id": item.id, "data-indented": item.indented ? "1" : null },
    h("button", {
      type: "button",
      class: `item${item.checked ? " checked" : ""}${item.indented ? " indented" : ""}`,
      onclick: () => toggleItem(list, item),
    }, h("span", { class: "box" }), h("span", { class: "text" }, item.text)));
  if (!item.checked && !item.indented) {
    li.append(h("span", { class: "grip", "aria-hidden": "true", onpointerdown: (e) => dragItem(e, list, item, li) }, "⠿"));
  }
  return li;
}

// Drag an unchecked item by its grip to a new place; the order is saved to Keep on release.
function dragItem(event, list, item, li) {
  event.preventDefault();
  const ul = li.parentElement;
  const grip = event.currentTarget;
  const before = [...ul.children].map((el) => el.dataset.id).join("|");
  grip.setPointerCapture(event.pointerId);
  state.dragging = true;
  li.classList.add("dragging");

  const middle = (el) => { const r = el.getBoundingClientRect(); return r.top + r.height / 2; };
  const move = (e) => {
    let prev;
    while ((prev = li.previousElementSibling) && e.clientY < middle(prev)) ul.insertBefore(li, prev);
    let next;
    while ((next = li.nextElementSibling) && e.clientY > middle(next)) ul.insertBefore(next, li);
  };
  const end = (e) => {
    grip.removeEventListener("pointermove", move);
    grip.removeEventListener("pointerup", end);
    grip.removeEventListener("pointercancel", end);
    li.classList.remove("dragging");
    state.dragging = false;
    if (e.type === "pointercancel" || [...ul.children].map((el) => el.dataset.id).join("|") === before) {
      renderLists();
      return;
    }
    // Keep orders top-level items; land below the nearest top-level item above.
    let above = li.previousElementSibling;
    while (above && above.dataset.indented) above = above.previousElementSibling;
    moveItem(list, item, above ? above.dataset.id : null);
  };
  grip.addEventListener("pointermove", move);
  grip.addEventListener("pointerup", end);
  grip.addEventListener("pointercancel", end);
}

async function moveItem(list, item, afterId) {
  const current = (state.lists || []).find((l) => l.id === list.id);
  if (current) {
    const moved = current.items.find((it) => it.id === item.id);
    const items = current.items.filter((it) => it !== moved);
    if (moved) items.splice(afterId ? items.findIndex((it) => it.id === afterId) + 1 : 0, 0, moved);
    current.items = items;
  }
  state.pendingWrites++;
  renderLists();
  try {
    replaceList(await api(`/api/lists/${encodeURIComponent(list.id)}/items/${encodeURIComponent(item.id)}/position`, {
      method: "PUT", body: JSON.stringify({ after: afterId }),
    }));
  } catch (err) {
    toast(err.code === "not_found" ? err.message : t.saveFailed);
    state.pendingWrites--;
    await loadLists();
    return;
  }
  state.pendingWrites--;
  renderLists();
}

// In the order things come in the shop; or, to undo that, in the order of these ids.
async function orderList(list, ids = null) {
  let before = null;
  state.pendingWrites++;
  try {
    const { before: was, ...updated } = await api(`/api/lists/${encodeURIComponent(list.id)}/order`, { method: "PUT", body: JSON.stringify({ ids }) });
    replaceList(updated);
    before = was;
  } catch {
    toast(t.saveFailed);
  } finally {
    state.pendingWrites--;
    renderLists();
  }
  if (before && !ids) toast(t.inShopOrder(list.title), { label: t.undo, run: () => orderList(list, before) });
}

function listPanel(key) {
  let entry = listPanels.get(key);
  if (entry) return entry;
  const title = h("span");
  const count = h("span", { class: "badge", hidden: true });
  const input = h("input", { type: "text", placeholder: t.addItem, enterkeyhint: "done", autocomplete: "off", autocorrect: "on" });
  const before = h("div", { class: "before", onpointerdown: (event) => event.preventDefault() }); // the cursor stays in the field
  const form = h("form", { class: "add" }, input, h("button", { type: "submit", "aria-label": t.addItem }, "+"), before);
  const body = h("div", { class: "panel-body" });
  const plus = h("button", {
    type: "button", class: "fold-add", "aria-label": t.addItem, onclick: () => { openTile(`list:${key}`); input.focus(); },
  }, "+");
  const panel = h("section", { class: "panel list" },
    h("header", { class: "panel-head" }, h("h2", {}, h("button", { type: "button", class: "tile-name" }, title)),
      h("span", { class: "tile-summary" }), count, plus),
    form, body);
  entry = { panel, title, count, form, input, before, body, plus, list: null, empty: false, summary: "" };
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (entry.list) addItem(entry.list, input);
    before.replaceChildren();
  });
  input.addEventListener("input", () => suggestItems(entry));
  input.addEventListener("blur", () => before.replaceChildren());
  entry.tile = addTile(`list:${key}`, panel, {
    name: () => title.textContent,
    summary: () => entry.summary,
    order: 2,
    home: (columns, medium) => (medium ? null : Math.min(1, columns - 1)),
    rests: () => entry.empty, // everything's ticked: one row, until there's something on it again
    least: 176,
    most: (height) => Math.max(260, 0.62 * height),
  });
  listPanels.set(key, entry);
  return entry;
}

// One tile per list, kept between renders so a half-written item stays where it is.
function syncListTiles(keys) {
  for (const key of [...listPanels.keys()]) {
    if (keys.includes(key)) continue;
    removeTile(`list:${key}`);
    listPanels.delete(key);
  }
  keys.forEach((key, i) => { listPanel(key).tile.order = 2 + i / 100; });
}

// Spotify lives in the header between the date and the weather when the screen is wide enough, else it's a tile.
const wideHeader = matchMedia("(min-width: 1560px)");

function placeSpotify() {
  if (wideHeader.matches) $("weather").before($("spotify-panel"));
  arrangeSoon();
}

function renderLists() {
  if (state.dragging) return; // don't pull the list out from under a finger
  if (!state.lists && !state.listsError) return;
  if (!state.lists || !state.lists.length) {
    syncListTiles(["notice"]);
    const entry = listPanel("notice");
    entry.title.textContent = t.lists;
    entry.form.hidden = entry.plus.hidden = true;
    entry.body.replaceChildren(state.lists ? h("div", { class: "empty" }, t.noSharedNotes) : problem(state.listsError));
    arrangeSoon();
    return;
  }

  const keys = state.lists.map((l, i) => l.id || `missing-${i}`);
  syncListTiles(keys);

  const now = Date.now();
  state.lists.forEach((list, i) => {
    const entry = listPanel(keys[i]);
    entry.list = list.error || list.kind === "note" ? null : list;
    entry.title.textContent = list.title;
    entry.empty = false;
    entry.form.hidden = entry.plus.hidden = !entry.list;
    if (list.kind === "note") {
      // Shared text notes are shown read-only.
      entry.count.hidden = true;
      entry.summary = (list.text || "").split("\n").find((line) => line.trim()) || "";
      entry.body.replaceChildren(h("div", { class: "note-text" }, list.text || ""));
      return;
    }
    if (list.error) {
      entry.count.hidden = true;
      entry.summary = "!";
      entry.body.replaceChildren(h("div", { class: "problem" },
        list.error === "not_a_checklist" ? t.notChecklist(list.title) : t.listMissing(list.title)));
      return;
    }

    const open = list.items.filter((it) => !it.checked || (state.lingering.get(it.id) || 0) > now);
    const done = list.items.filter((it) => !open.includes(it));
    const remaining = list.items.filter((it) => !it.checked).length;
    entry.count.hidden = remaining === 0;
    entry.count.textContent = String(remaining);
    const showDone = state.showChecked.has(list.id);
    entry.empty = open.length === 0 && !showDone;
    entry.summary = open.length ? open.map((it) => it.text).join(", ") : t.allDone;
    const children = [
      open.length
        ? h("ul", { class: "items" }, open.map((it) => itemButton(list, it)))
        : h("div", { class: "empty" }, t.allDone),
    ];
    const toggle = done.length > 0 && h("button", {
      type: "button",
      class: "done-toggle",
      onclick: () => {
        if (showDone) state.showChecked.delete(list.id);
        else state.showChecked.add(list.id);
        renderLists();
      },
    }, showDone ? t.hideChecked : t.checked(done.length));
    const sort = list.sortable && h("button", { type: "button", class: "done-toggle", onclick: () => orderList(list) }, `⇅ ${t.shopOrder}`);
    if (toggle || sort) children.push(h("div", { class: "list-foot" }, toggle, sort));
    if (done.length) {
      if (showDone) children.push(h("ul", { class: "items" }, done.map((it) => itemButton(list, it))));
    }
    entry.body.replaceChildren(...children);
  });

  for (const [id, until] of state.lingering) if (until <= now) state.lingering.delete(id);
  arrangeSoon();
}

// ---------- sign-in ----------

function nextPath() {
  const next = new URLSearchParams(location.search).get("next");
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

function showSignIn(methods = {}) {
  if (state.locked) return;
  state.locked = true;
  $("unlock").hidden = false;
  const google = $("google-signin");
  google.hidden = !methods.google;
  google.href = `/auth/login?next=${encodeURIComponent(nextPath())}`;
  $("unlock-form").hidden = !methods.key;
  if (methods.key && !methods.google) $("unlock-key").focus();
}

function showSignInError() {
  const params = new URLSearchParams(location.search);
  const message = params.get("signin_error");
  if (!message) return;
  const error = $("unlock-error");
  error.textContent = message;
  error.hidden = false;
  params.delete("signin_error"); // keep ?next= for the sign-in button
  history.replaceState(null, "", params.toString() ? `/?${params}` : "/");
}

$("unlock-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = $("unlock-error");
  error.hidden = true;
  try {
    await api("/api/unlock", { method: "POST", body: JSON.stringify({ key: $("unlock-key").value }) });
    location.replace(nextPath());
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  }
});

// ---------- voice commands ----------
//
// Tap the mic and speak, or switch on hands-free and start with "ASCA". Safari turns speech into
// text (sv-SE); the server has Claude turn the text into list items, events or Split expenses.

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
// The wake word (ASSISTANT_NAME, default "ASCA") and how speech recognition mishears it; set from /api/config.
let WAKE_WORDS = ["asca"];
let SOUNDS_LIKE_ASCA = true;
// Letters only, lower case, for comparing what was heard ("Asca," -> "asca").
const plain = (word) => word.toLowerCase().normalize("NFC").replace(/[^a-zåäöéüæøş]/g, "");
// Words that sound like "asca": a/o/å, s, k/c/g/sch, and an ending vowel, maybe with n/r/t after it
// (aska, askan, asker, oskar, haska, asco…). Only counted as the wake word at the start of a sentence,
// where it's a call and not, say, the ash in a fireplace.
const ASCA_LIKE = /^h?[aåo]h?s{1,2}(k|c|ch|sch|g|kh)[aeiouyåäö][nrt]?$/;

// Where the wake word is in what was heard: {start, end} in the text, or null.
function wakeAt(text) {
  const words = [...text.matchAll(/\S+/g)];
  // The name itself anywhere in the sentence; a known mishearing ("aska", "ask a") only at its start,
  // so a word in ordinary conversation doesn't wake it.
  for (const [n, phrase] of WAKE_WORDS.entries()) {
    const parts = phrase.split(/\s+/);
    const lastStart = n === 0 ? words.length - parts.length : Math.min(1, words.length - parts.length);
    for (let i = 0; i <= lastStart; i++) {
      if (parts.every((p, j) => plain(words[i + j][0]) === p)) {
        const last = words[i + parts.length - 1];
        return { start: words[i].index, end: last.index + last[0].length };
      }
    }
  }
  // Something that sounds like it, as one of the first two words.
  if (SOUNDS_LIKE_ASCA) {
    for (const w of words.slice(0, 2)) {
      if (ASCA_LIKE.test(plain(w[0]))) return { start: w.index, end: w.index + w[0].length };
    }
  }
  return null;
}

// What follows the wake word, without the punctuation after it.
const afterWake = (text, at) => text.slice(at.end).replace(/^[\s,.:!?]+/, "").trim();
const beforeWake = (text, at) => text.slice(0, at.start).replace(/[\s,.:!?]+$/, "").trim(); // "god morgon, ASCA"

// Of Safari's guesses for one stretch of speech, the first that contains the wake word, else its best guess.
function bestGuess(result) {
  for (let i = 0; i < result.length; i++) if (wakeAt(result[i].transcript)) return result[i].transcript;
  return result[0].transcript;
}
const HANDS_FREE_KEY = "voiceHandsFree";
const AWAIT_COMMAND_MS = 8000; // after a bare "ASCA", the next sentence is the command
const NOTHING_HEARD_MS = 8000; // tap-to-talk gives up if Safari sends nothing at all
const PAUSE_ENDS_MS = 2000; // Safari doesn't always mark a sentence final; a pause ends it

const RETRY_MS = [1000, 3000, 10_000, 30_000]; // when the microphone can't be opened, try again ever more slowly
const MORE_MS = 5000; // "lägg till…": this long for the rest of the sentence
const ANSWER_MS = 10_000; // after a question back, the next sentence is the answer
const ANSWERED_WITHIN_MS = 30_000; // and this long, it's understood together with what was said before

// Commands wait in a queue and run one by one, in order, while the microphone goes on listening. So
// "ASCA, lägg till fotboll imorgon" can be followed at once by "ASCA, lägg till köttbullar". The answers
// are read out together when the queue is empty and nobody is in the middle of a new command; only then
// does it stop listening, so it doesn't hear itself.
const voice = { recognizer: null, mode: null, busy: false, speaking: 0, jobs: [], awaitingUntil: 0, hearingUntil: 0,
  handsFree: false, needsTap: false, retries: 0, deafSince: 0, hushedAt: 0, hushes: 0,
  begun: null, // {text, timer}: a sentence that isn't finished
  asked: null }; // {turns: [{said, asked}], at}: what was said before, and the question back
// What this page can show or do by itself; older pages aren't offered it.
const CAN = ["tick", "look_up", "timer", "screen", "sort", "shop", "remind", "music"];

function voiceBubble(text, kind = "") {
  const el = $("voice-bubble");
  el.className = `voice-bubble ${kind}`;
  el.textContent = text;
  el.hidden = !text;
}

// Hands-free is on, but the microphone can't be opened. A tap often helps in Safari.
const isDeaf = () => voice.handsFree && (voice.needsTap || voice.retries > 1);

function renderVoiceButtons() {
  $("mic").classList.toggle("active", voice.mode === "once");
  $("hands-free").classList.toggle("active", voice.handsFree);
  $("hands-free").setAttribute("aria-pressed", String(voice.handsFree));
  const waits = isDeaf();
  $("hands-free").classList.toggle("needs-tap", waits);
  if (state.config.assistant) $("hands-free").textContent = waits ? t.tapToListen(state.config.assistant.name) : state.config.assistant.name;
}

function stopListening() {
  const r = voice.recognizer;
  const wasOnce = voice.mode === "once";
  voice.recognizer = null;
  voice.mode = null;
  clearTimeout(voice.timer);
  if (r) { r.onend = null; r.onerror = null; r.onresult = null; r.abort(); }
  if (wasOnce) voiceBubble("");
  renderVoiceButtons();
}

// The microphone is open: start afresh with quick retries, and tell the log if it was gone for long.
function hearsAgain() {
  if (!voice.retries) return;
  const minutes = Math.round((Date.now() - voice.deafSince) / 60_000);
  voice.retries = 0;
  renderVoiceButtons();
  if (minutes) reportVoice("", minutes);
}

// Tell the server what went wrong, so it shows up in the logs (no audio or text is sent).
function reportVoice(problem, backAfter = 0) {
  const body = { problem, back_after: backAfter, standalone: !!(navigator.standalone || matchMedia("(display-mode: standalone)").matches) };
  api("/api/voice/report", { method: "POST", body: JSON.stringify(body) }).catch(() => {});
}

function voiceProblem(message, problem) {
  voiceBubble(message, "error");
  setTimeout(() => { if (voice.mode !== "once") voiceBubble(""); }, 5000);
  if (problem) reportVoice(problem);
}

function listen(mode) {
  stopListening();
  const r = new Recognition();
  r.lang = "sv-SE";
  r.interimResults = true;
  r.maxAlternatives = 5; // the wake word is often only in the second or third guess
  r.continuous = mode === "wake";
  voice.recognizer = r;
  voice.mode = mode;
  let heard = ""; // the latest words not yet marked final
  let gotAnything = false;
  let failed = false;
  let noMic = false;
  const finish = () => {
    // Use what was heard even if Safari never marked it final.
    const said = heard;
    heard = "";
    if (said) onHeard(said, mode);
  };
  if (mode === "once") {
    voice.timer = setTimeout(() => {
      if (voice.recognizer !== r || gotAnything) return;
      stopListening();
      voiceProblem(t.heardNothing, "no-result-in-8s");
    }, NOTHING_HEARD_MS);
  }
  r.onresult = (event) => {
    gotAnything = true;
    hearsAgain();
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      if (result.isFinal) {
        heard = "";
        onHeard(bestGuess(result), mode);
      } else {
        interim += bestGuess(result);
      }
    }
    if (!interim || voice.recognizer !== r) return;
    if (hushed(interim, mode, false)) { heard = ""; return; }
    heard = interim;
    clearTimeout(voice.timer);
    voice.timer = setTimeout(() => { if (voice.recognizer === r) finish(); }, PAUSE_ENDS_MS);
    const at = wakeAt(interim);
    if (mode === "once" || voice.awaitingUntil > Date.now() || at) {
      stirred();
      voice.hearingUntil = Date.now() + PAUSE_ENDS_MS + 500; // somebody is giving a command: don't talk over it
      if (voice.awaitingUntil > Date.now()) voice.awaitingUntil = Math.max(voice.awaitingUntil, voice.hearingUntil); // and let them finish
      voiceBubble((at ? afterWake(interim, at) : joined(interim)) || t.listening, "listening");
    }
  };
  r.onerror = (event) => {
    failed = event.error !== "aborted";
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      // After a reload Safari wants a tap first. Hands-free stays on and the next tap anywhere resumes it.
      if (!voice.needsTap) reportVoice(event.error);
      voice.needsTap = true;
      if (mode === "once") voiceProblem(t.micBlocked);
    } else if (mode === "once" && event.error !== "aborted") {
      voiceProblem(event.error === "no-speech" ? t.heardNothing : `${t.voiceFailed} (${event.error})`, event.error);
    } else if (event.error !== "no-speech" && event.error !== "aborted") {
      if (!voice.retries) { // once per spell of trouble
        voice.deafSince = Date.now();
        reportVoice(event.error);
      }
      voice.retries++;
      noMic = true;
    }
  };
  r.onend = () => {
    if (voice.recognizer !== r) return;
    clearTimeout(voice.timer);
    voice.recognizer = null;
    voice.mode = null;
    if (!noMic) hearsAgain();
    if (heard) finish();
    else if (mode === "once" && !gotAnything && !failed) voiceProblem(t.heardNothing, "ended-without-result");
    renderVoiceButtons();
    // Safari ends continuous recognition every so often; pick it up again while hands-free is on.
    if (voice.handsFree) setTimeout(resumeHandsFree, voice.retries ? RETRY_MS[Math.min(voice.retries, RETRY_MS.length) - 1] : 300);
  };
  r.onstart = () => {
    if (voice.needsTap) { voice.needsTap = false; renderVoiceButtons(); }
    // It starts, and may then find that there's no microphone after all.
    setTimeout(() => { if (voice.recognizer === r && !noMic) hearsAgain(); }, 3000);
  };
  try {
    r.start();
  } catch (err) {
    voice.recognizer = null;
    voice.mode = null;
    clearTimeout(voice.timer);
    voiceProblem(t.voiceFailed, `start-failed: ${err && err.name}`);
  }
  renderVoiceButtons();
  if (mode === "once") voiceBubble(`${t.listening} ${t.forExample(nextExample())}`, "listening");
}

// ---- what the page answers by itself, at once and without asking Claude ----

const BY_ITSELF = [
  [/^(?:hej )?(?:god ?morgon|god ?morron|gomorron|godmorgon)$/, () => openDay("morning")],
  [/^(?:hej )?(?:god ?natt|sov gott|gonatt)$/, () => openDay("night")],
  [/^(?:(?:visa|läs|läs upp|berätta om) )?vår dag$/, () => openDay()],
  [/^(?:öppna|visa|starta) (?:spotify|musiken|musikspelaren)$/, () => { if (state.config.spotify) openMusic(); }],
  [/^stäng (?:spotify|musikfönstret)$/, () => closeMusic()],
  [/^(?:vad|vilka kommandon) kan (?:du|man|jag|vi)(?: (?:göra|säga|fråga|fråga om|be om|fråga dig|säga till dig))?$|^hjälp(?: mig)?$/, () => {
    showHelp();
    return speak("Det här är några saker du kan säga.");
  }],
];

function byItself(said) {
  const name = (state.config.child && state.config.child.name) || "";
  const words = said.toLowerCase().replace(/[^a-zåäöéü0-9 ]/g, " ").split(/\s+/)
    .filter((word) => word && word !== name.toLowerCase()).join(" ").replace(/ (?:alla|allihopa?|familjen|på er|på dig)$/, "");
  return BY_ITSELF.find(([pattern]) => pattern.test(words));
}

// Examples for the card, and one at a time while it listens. The people's and the wake word's own names are put in.
const EXAMPLES = {
  lists: ["lägg till mjölk och bröd på inköpslistan", "vi har köpt mjölk", "vad står på inköpslistan", "sortera inköpslistan"],
  calendar: ["fotboll imorgon klockan 12", "när är tandläkaren", "vad händer på lördag"],
  plan: ["ONE lämnar och TWO hämtar imorgon", "TWO jobbar hemma på fredag", "vem hämtar på torsdag"],
  dinner: ["vad blir det till middag", "vi äter tacos på fredag", "handla till alla middagar"],
  music: ["spela julmusik", "nästa låt", "pausa musiken", "höj volymen"],
  timer: ["timer 10 minuter till pastan", "två minuter till", "påminn oss klockan 8 om matsäcken"],
  ask: ["hur blir vädret imorgon", "hur länge ska ägg koka", "ge mig ett recept på pannkakor"],
  split: ["ONE betalade 200 kronor på Ica"],
  screen: ["göm middagen", "visa fem dagar i kalendern", "ångra"],
  day: ["god morgon", "god natt"],
};
const HELP_ICONS = { lists: "🛒", calendar: "📅", plan: "👋", dinner: "🍽️", music: "🎵", timer: "⏱", ask: "💬", split: "💰", screen: "🖥️", day: "🧸" };

function examples() {
  const { plan, split, dinners, keep } = state.config;
  const [one, two] = Object.values(plan || split || {});
  const there = { lists: keep && keep.lists.length, plan, split, dinner: dinners, music: state.config.spotify && state.spotify, calendar: true, timer: true, ask: true, screen: true, day: true };
  return Object.entries(EXAMPLES).filter(([group]) => there[group])
    .map(([group, lines]) => [group, lines.map((line) => line.replace("ONE", one).replace("TWO", two))]);
}

function showHelp() {
  showSheet(t.help, h("div", { class: "help" },
    h("p", {}, t.sayFirst(state.config.assistant.name)),
    h("div", { class: "help-groups" }, examples().map(([group, lines]) => h("section", {},
      h("h3", {}, `${HELP_ICONS[group]} ${t.helpGroups[group]}`), h("ul", {}, lines.map((line) => h("li", {}, `”${line}”`))))))));
  $("voice-sheet").classList.add("wide");
}

let exampleAt = 0;
function nextExample() {
  const all = examples().flatMap(([, lines]) => lines[exampleAt % lines.length]);
  return all[exampleAt++ % all.length];
}

// While a timer rings, "stopp" or "tack" is enough, without the wake word, and as soon as it's heard. The same words
// come once more when they're final, and then they're not a command.
const HUSH = /(^|\s)(stopp?a?|tyst|sluta|tack|stäng av)(?=[\s,.!?]|$)/i;
const HUSH_AGAIN_MS = 5000;

function hushed(said, mode, final) {
  if (!HUSH.test(said) || !(isRinging() || Date.now() - voice.hushedAt < HUSH_AGAIN_MS)) return false;
  const wake = wakeAt(said);
  if (wake && afterWake(said, wake).split(/\s+/).length > 3) return false; // a command that happens to say thanks
  voice.hushedAt = final ? 0 : Date.now();
  stopRinging();
  voiceBubble("");
  if (mode === "once") { stopListening(); resumeHandsFree(); }
  return true;
}

// A sentence that stops halfway: "lägg till…", "lägg till mjölk och…", "timer på…". People stop to think.
const UNFINISHED = new RegExp("^(?!(?:hur|vad|när|vem|vilken|vilka|var|how|what|when|who|where) )(?:(?:kan du|snälla|hej) )*(?:"
  + "(?:lägg|skriv|sätt|säg)(?: .*)? (?:till|upp|in)|lägg|skriv|köp|handla|bocka av|stryk|ta bort|byt|visa|göm|minimera"
  + "|påminn(?: (?:oss|mig))?(?: (?:imorgon|ikväll|sen))?|(?:sätt |ställ |starta )?(?:en )?timer|ställ klockan"
  + "|add|buy|remind (?:me|us)(?: to)?|set(?: a)?(?: timer)?"
  + "|.* (?:och|eller|på|i|om|att|för|en|ett|från|klockan|and|or|to|the|for|at))$");
const unfinished = (command) => UNFINISHED.test(command.toLowerCase().replace(/[^a-zåäöéü0-9 ]/g, " ").replace(/\s+/g, " ").trim());

// The rest of a sentence that has begun, put together with it, unless it's said all over again.
function joined(said) {
  const begun = voice.begun ? voice.begun.text : "";
  const first = plain(begun.split(/\s+/)[0]);
  return !begun || plain(said.split(/\s+/)[0]) === first ? said : `${begun} ${said}`;
}

function forgetBegun() {
  if (voice.begun) clearTimeout(voice.begun.timer);
  voice.begun = null;
}

// Run it, or wait a little for the rest if it stops halfway. Nothing more: it's sent as it is.
function command(text) {
  if (!unfinished(text)) {
    runCommand(text);
    return;
  }
  if (voice.begun && voice.begun.text === text) return; // the same words once more, now final
  forgetBegun();
  const rest = () => {
    if (voice.hearingUntil > Date.now()) voice.begun.timer = setTimeout(rest, 300); // in the middle of it
    else runCommand(voice.begun.text);
  };
  voice.begun = { text, timer: setTimeout(rest, MORE_MS) };
  voice.awaitingUntil = Date.now() + MORE_MS;
  voice.hearingUntil = 0;
  voiceBubble(`${text} …`, "listening");
  if (!voice.recognizer) listen("wake");
}

const NEVER_MIND = /^(?:nej|nä|nej tack|nej det var inget|det var inget|inget|ingenting|inget särskilt|strunt i det|strunta i det|glöm det|skit i det|avbryt|never ?mind|nothing|cancel)$/;

// After a question back, this is the answer, or nothing to do with it.
function answered(said) {
  const words = (text) => text.toLowerCase().replace(/[^a-zåäöéü0-9 ]/g, " ").replace(/\s+/g, " ").trim();
  const start = (text) => words(text).split(" ").slice(0, 2).join(" ");
  if (start(said) === start(voice.asked.turns.at(-1).asked)) return; // it heard its own question
  if (NEVER_MIND.test(words(said)) || NEVER_MIND.test(words(said).replace(/^(?:nej|nä) /, ""))) {
    voice.asked = null;
    voice.awaitingUntil = 0;
    voiceBubble("");
    return;
  }
  command(said);
}

function onHeard(transcript, mode) {
  const said = transcript.trim();
  if (!said || hushed(said, mode, true)) return;
  const wake = wakeAt(said);
  if (wake) stirred();
  if (mode === "once") {
    stopListening();
    command(wake ? afterWake(said, wake) || beforeWake(said, wake) : joined(said));
    return;
  }
  if (wake) {
    const words = afterWake(said, wake) || (byItself(beforeWake(said, wake)) ? beforeWake(said, wake) : "");
    if (words) command(words);
    else {
      voice.awaitingUntil = Date.now() + AWAIT_COMMAND_MS;
      voiceBubble(t.listening, "listening");
      setTimeout(() => { if (voice.awaitingUntil <= Date.now() && voice.hearingUntil <= Date.now()) voiceBubble(""); }, AWAIT_COMMAND_MS + 100);
    }
  } else if (voice.awaitingUntil > Date.now()) {
    if (voice.asked && !voice.begun) answered(said);
    else command(joined(said));
  }
}

function resumeHandsFree() {
  if (voice.handsFree && !voice.needsTap && !voice.recognizer && !voice.speaking && document.visibilityState === "visible") listen("wake");
}

function saveHandsFree() {
  try { localStorage.setItem(HANDS_FREE_KEY, voice.handsFree ? "1" : ""); } catch { /* private mode */ }
  renderVoiceButtons();
}

function formatKronor(ore) {
  const locale = document.documentElement.lang === "sv" ? "sv-SE" : "en-GB";
  return new Intl.NumberFormat(locale, { style: "currency", currency: "SEK", maximumFractionDigits: 0 }).format(ore / 100);
}

// ---- the card that answers and recipes come up in ----

const SHEET_MS = 3 * 60_000; // untouched this long, it goes away: it shouldn't hide the dashboard all day
const GLANCE_MS = 60_000; // something that was read out as well
const COOKING_MS = 60 * 60_000; // a recipe
const LONG_ANSWER = 300; // characters; longer than this is probably a recipe, or worth some time anyway
let sheetTimer;
let sheetStays = SHEET_MS;

function keepSheet(ms = sheetStays) {
  sheetStays = ms;
  clearTimeout(sheetTimer);
  sheetTimer = setTimeout(closeSheet, ms);
}

function showSheet(title, ...body) {
  $("voice-sheet").classList.remove("wide");
  $("vs-title").textContent = title;
  $("vs-body").replaceChildren(...body.filter(Boolean));
  $("vs-timers").textContent = isTiming() ? `⏱ ${timerSummary()}` : "";
  $("voice-sheet").hidden = false;
  keepSheet(SHEET_MS);
}

function closeSheet() {
  clearTimeout(sheetTimer);
  $("voice-sheet").hidden = true;
}

// A time in a recipe was tapped.
function timerTapped(undo, seconds, label) {
  toast(join(" · ", `⏱ ${timerLength(seconds)}`, label), { label: t.undo, run: undo });
}

function openTimers() {
  showSheet(t.timer, ...timerChoices(closeSheet, t.timerNote(voice.on && state.config.assistant.name)));
}

// ---- Swedish, for what's read out ----

const SV_DAY = new Intl.DateTimeFormat("sv-SE", { day: "numeric", month: "long" });
const SV_WEEKDAY = new Intl.DateTimeFormat("sv-SE", { weekday: "long" });
const SV_TILES = { calendar: "kalendern", plan: "vem gör vad", dinner: "middagen", trips: "resorna", countdown: "nedräkningen",
  accounts: "poängen och saldona", spotify: "Spotify" }; // the lists are called what they're called
const SV_WORK = { home: "jobbar hemma", office: "är på kontoret", off: "är ledig" };
const WEATHER_SV = [
  [[0], "klart"], [[1], "mestadels klart"], [[2], "halvklart"], [[3], "mulet"], [[45, 48], "dimma"],
  [[51, 53, 55, 56, 57], "duggregn"], [[61, 63, 65, 66, 67], "regn"], [[80, 81, 82], "regnskurar"],
  [[71, 73, 75, 77, 85, 86], "snö"], [[95, 96, 99], "åska"],
];
const weatherSv = (code) => (WEATHER_SV.find(([codes]) => codes.includes(code)) || [null, "växlande väder"])[1];
const round = (value) => Math.round(value);
const lowerFirst = (text) => text.replace(/^\p{Lu}(?=\p{Ll})/u, (letter) => letter.toLowerCase()); // but not "SL-kort"
const dayName = (date) => { const name = dinnerDay(date); return name === t.tonight ? t.today : name; };

function svList(words, and = "och") {
  return words.length > 1 ? `${words.slice(0, -1).join(", ")} ${and} ${words[words.length - 1]}` : words[0];
}

function svKronor(ore) {
  const kr = Math.round(ore / 100);
  return `${new Intl.NumberFormat("sv-SE").format(kr)} kronor`;
}

function svDay(date, tonight = "Ikväll") {
  const day = parseWhen(date, true);
  const days = daysFromToday(day);
  if (days === 0) return tonight;
  if (days === 1) return "Imorgon";
  return days > 1 && days < 7 ? `På ${SV_WEEKDAY.format(day)}` : `Den ${SV_DAY.format(day)}`;
}

const svTime = (d) => `klockan ${d.getHours()}${d.getMinutes() ? `:${pad(d.getMinutes())}` : ""}`; // "klockan 8:30", "klockan 19"

function svLength(seconds) {
  const s = Math.round(seconds);
  const [hours, minutes, rest] = [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60];
  return svList([hours && (hours === 1 ? "en timme" : `${hours} timmar`), minutes && (minutes === 1 ? "en minut" : `${minutes} minuter`),
    (rest || !s) && `${rest} sekunder`].filter(Boolean));
}

// ---- what each kind of command says ----
// text: a line for the screen and the log (which doesn't have what was looked up). Then what's read out, always in
// Swedish: from say; from show, which puts it in a card too (or finds { nothing } to show); or from run, for what this
// page does by itself, which returns { say, undo } or { failed }. changes: answered with "Visst!".

const yes = () => true;
const join = (between, ...parts) => parts.filter(Boolean).join(between);
const isNew = ({ items, there = [] }) => items.filter((item) => !there.includes(item));
const READ_ITEMS = 8; // more than this are only counted
const READ_EVENTS = 5;

const ACTIONS = {
  list_items: {
    changes: (a) => isNew(a).length > 0,
    text: (a) => join(" · ", isNew(a).length > 0 && `${isNew(a).join(", ")} → ${a.list}`,
      isNew(a).length < a.items.length && t.alreadyOn(a.there.join(", "), a.list)),
    say: (a) => {
      const added = isNew(a);
      const there = a.there || [];
      return join(" ", added.length > 0 && `${svList(added)} är ${added.length > 1 ? "tillagda" : "tillagt"} i ${a.list}.`,
        there.length > 0 && `${svList(there)} finns redan ${added.length ? "där" : `på ${a.list}`}.`);
    },
  },
  list_ticked: {
    changes: yes,
    text: ({ items, list, missing = [] }) => join(" · ", `✓ ${items.join(", ")}`, list, missing.length > 0 && t.notOnList(missing.join(", "))),
    say: ({ items, missing = [] }) => `Jag har bockat av ${svList(items.map(lowerFirst))}.${
      missing.length ? ` Jag hittar inte ${svList(missing.map(lowerFirst))}.` : ""}`,
  },
  list_sorted: { changes: yes, text: ({ list }) => t.inShopOrder(list), say: ({ list }) => `${list} står nu i butiksordning.` },
  list_read: { text: ({ list }) => t.looked(list), show: showItems },
  day: {
    text: ({ date, days }) => join(" ", `${t.calendar}:`, dayName(date), days > 1 && `– ${dayName(isoDay(addDays(parseWhen(date, true), days - 1)))}`),
    show: showDays,
  },
  find_event: { text: ({ search }) => `${t.calendar}: ${search}`, show: showFound },
  weather: { text: ({ date }) => join(": ", t.weatherShown, date && dayName(date)), show: showForecast },
  answer: {
    text: ({ title }) => `${t.answered}: ${title}`,
    show: ({ title, text, spoken }) => {
      showSheet(title || t.voice, h("div", { class: "answer-text" }, withTimers(text, timerTapped)));
      keepSheet(text.length > LONG_ANSWER ? COOKING_MS : GLANCE_MS);
      return spoken;
    },
  },
  dinner_show: {
    text: ({ title }) => `${t.dinner}: ${title}`,
    show: (dish) => { openDinner(dish); return `${svDay(dish.date)} blir det ${lowerFirst(dish.title)}.`; },
  },
  dinner_change: {
    changes: yes,
    text: ({ date, title }) => `${dinnerDay(date)}: ${title} → ${t.dinner}`,
    say: ({ date, title }) => `${svDay(date)} blir det ${lowerFirst(title)}.`,
  },
  dinner_shop: {
    changes: ({ items }) => items.length > 0,
    text: ({ items, list }) => (items.length ? `🛒 ${t.onList(items.length, list)}` : t.nothingToBuy),
    say: ({ items, list }) => (items.length ? `${items.length === 1 ? "En vara" : `${items.length} varor`} är tillagda på ${list}.`
      : `Allt som behövs står redan på ${list}.`),
  },
  day_plan: {
    changes: yes,
    text: ({ date, lines }) => `${dayName(date)}: ${lines.join(", ")}`,
    say: ({ date, lines }) => `${svDay(date, "Idag")}: ${svList(lines)}.`,
  },
  event: {
    changes: yes,
    text: ({ title, allDay, start, end, calendar }) => {
      const first = parseWhen(start, allDay);
      let when = fmt.shortDate.format(first);
      if (allDay && end !== start) when += `–${fmt.shortDate.format(parseWhen(end, true))}`;
      if (!allDay) when += ` ${fmt.time.format(first)}`;
      return `${title} · ${when} → ${calendar}`;
    },
    say: ({ title, allDay, start, end, calendar }) => {
      const first = parseWhen(start, allDay);
      let when = `den ${SV_DAY.format(first)}`;
      if (allDay && end !== start) {
        const last = parseWhen(end, true);
        when = `den ${first.getMonth() === last.getMonth() ? first.getDate() : SV_DAY.format(first)} till ${SV_DAY.format(last)}`;
      }
      if (!allDay) when += ` ${svTime(first)}`;
      return `${title} är inlagt ${when} i kalendern ${calendar}.`;
    },
  },
  expense: {
    changes: yes,
    text: ({ description, amount, paid_by: who }) => `${description} ${formatKronor(amount)} · ${t.paidBy(splitName(who))} → Split`,
    say: ({ description, amount, paid_by: who }) => `${description} på ${svKronor(amount)}, betalt av ${splitName(who)}, är tillagt i Split.`,
  },
  timer: {
    changes: ({ action }) => action !== "check",
    text: ({ action, seconds, label, at }) => join(" · ", `⏱ ${at ? t.reminder(reminderAt(at)) : action === "start" ? timerLength(seconds)
      : action === "add" ? `+${timerLength(seconds)}` : t.timerDid[action]}`, label && cap(label)),
    run: timerByVoice,
  },
  screen: {
    changes: yes,
    text: ({ tile, action, days }) => `${tileName(tile) || t.arrange}: ${days ? `${days} ${t.cdUnits[0]}` : t.tileDid[action]}`,
    run: arrangeByVoice,
  },
  music: { // nothing is said over the music, except when somebody asks
    quiet: ({ action }) => action !== "what",
    text: ({ action, title, by, speaker, volume }) => (action === "volume" ? `🔊 ${volume} %`
      : title ? join(" · ", `${action === "what" ? "🎵" : "▶"} ${title}`, by, speaker) : action === "what" ? t.spNothing : join(" · ", t.musicDid[action], speaker)),
    say: ({ title, by }) => (title ? `Det är ${title}${by ? ` med ${by}` : ""}.` : "Inget spelas just nu."),
  },
  undo: {
    text: ({ what }) => join(": ", t.undone, what),
    run: ({ entry, what, on_page: here }) => {
      if (here && !undoHere(entry) && !what) return { failed: "Det går inte att ångra längre." };
      return { say: what ? `Okej, jag har ångrat ${what}.` : "Okej, det är ångrat." };
    },
  },
};

const describeAction = (action) => (ACTIONS[action.type] ? ACTIONS[action.type].text(action) : "");

function showItems({ list, items }) {
  if (!items.length) return { nothing: `Inget står på ${list}.` };
  showSheet(list, h("ul", { class: "sheet-list" }, items.map((text) => h("li", {}, text))));
  keepSheet(GLANCE_MS);
  const rest = items.length > READ_ITEMS + 1 ? items.length - READ_ITEMS : 0; // "and one more" might as well be read out
  const read = rest ? `${items.slice(0, READ_ITEMS).join(", ")} och ${rest} till` : svList(items);
  return `Det står ${items.length === 1 ? "en sak" : `${items.length} saker`} på ${list}: ${read}.`;
}

const eventColor = (calendars) => (event) => (calendars.find((c) => c.id === event.calendar) || { color: "#8e8e93" }).color;

// What's planned one or more days: events, who drops off and picks up, dinner.
function showDays({ date, days, calendars, events, plan, dinners }) {
  const now = new Date();
  const all = dated(events);
  const spoken = [];
  const cards = Array.from({ length: days }, (_, n) => {
    const dayStart = addDays(parseWhen(date, true), n);
    const dayEnd = addDays(dayStart, 1);
    const iso = isoDay(dayStart);
    const planned = plan.find((d) => d.date === iso);
    const day = { i: daysFromToday(dayStart), dayStart, dayEnd, events: eventsOn(all, dayStart, dayEnd) };
    spoken.push(sayDay(iso, day.events.filter((e) => e.e > now || dayEnd <= now), planned, dinners[iso], days === 1));
    const notes = [...(planned ? planLines(planned) : []), dinners[iso] && `🍽 ${dinners[iso]}`].filter(Boolean);
    return h("div", {}, agendaDay(day, now, eventColor(calendars)), notes.length > 0 && h("div", { class: "day-notes" }, notes.map((note) => h("span", {}, note))));
  });
  showSheet(t.calendar, h("div", { class: "sheet-days" }, cards));
  keepSheet(GLANCE_MS);
  return spoken.join(" ");
}

// "Alex lämnar, Sam hämtar och jobbar hemma"
function svPlan(day) {
  const people = state.config.plan || {};
  const does = new Map();
  const add = (id, what) => does.set(people[id] || "ingen", [...(does.get(people[id] || "ingen") || []), what]);
  if (day.drop) add(day.drop, "lämnar");
  if (day.pickup) add(day.pickup, "hämtar");
  for (const [id, place] of Object.entries(day.work)) if (people[id]) add(id, SV_WORK[place]);
  return [...does].map(([who, what]) => `${who} ${svList(what)}`).join(", ");
}

function sayDay(iso, events, planned, dinner, alone) {
  const name = svDay(iso, "Idag");
  const said = [];
  const who = planned ? svPlan(planned) : "";
  if (who) said.push(`${name}: ${who}.`);
  else if (alone && planned && !planned.free && daysFromToday(parseWhen(iso, true)) >= 0) said.push(`${name} är ingen vald att lämna eller hämta.`);
  const again = said.length > 0; // the day has been said
  const what = events.slice(0, READ_EVENTS).map((e) => `${e.title || "något utan namn"}${e.whole || e.s < parseWhen(iso, true) ? "" : ` ${svTime(e.s)}`}`);
  if (events.length > READ_EVENTS) what.push(`${events.length - READ_EVENTS} till`);
  if (what.length) said.push(`${again ? "I kalendern står" : `${name}:`} ${svList(what)}.`);
  else said.push(again ? "Inget står i kalendern." : `${name} är inget inplanerat.`);
  if (dinner) said.push(`Till middag blir det ${lowerFirst(dinner)}.`);
  return said.join(" ");
}

// "När är tandläkaren?"
function showFound({ search, calendars, events }) {
  if (!events.length) return { nothing: `Jag hittar inget om ${lowerFirst(search)} i kalendern det närmaste året.` };
  const now = new Date();
  const found = dated(events);
  showSheet(cap(search), h("div", { class: "sheet-days" }, found.map((event) => {
    const dayStart = startOfDay(event.s < now ? now : event.s);
    return agendaDay({ i: daysFromToday(dayStart), dayStart, dayEnd: addDays(dayStart, 1), events: [event] }, now, eventColor(calendars));
  })));
  keepSheet(GLANCE_MS);
  return found.slice(0, 2).map(sayWhen).join(" ");
}

function sayWhen({ title, allDay, s, e }) {
  const name = (day) => {
    const days = daysFromToday(day);
    return days === 0 ? "idag" : days === 1 ? "imorgon" : `${days < 7 ? "på " : ""}${SV_WEEKDAY.format(day)} den ${SV_DAY.format(day)}`;
  };
  const last = allDay ? addDays(e, -1) : e;
  const until = startOfDay(last) > startOfDay(s) && (allDay || last - s > 86_400_000) ? ` till ${name(last).replace(/^på /, "")}` : "";
  if (s <= new Date() && daysFromToday(s) < 0) return `${title} pågår${until}.`;
  return `${title} är ${name(s)}${allDay ? "" : ` ${svTime(s)}`}${until}.`;
}

async function showForecast({ date }) {
  if (!state.weather) await loadWeather();
  const data = state.weather;
  if (!data) return { nothing: "Jag kan inte se någon väderprognos just nu." };
  const day = forecastFor(date);
  if (!day) return { nothing: `Prognosen räcker bara till och med ${SV_WEEKDAY.format(parseWhen(data.days.at(-1).date, true))}.` };
  const today = daysFromToday(parseWhen(date, true)) === 0;
  const now = new Date();
  const hours = data.hours.filter((x) => x.time.startsWith(date) && Number(x.time.slice(11, 13)) % 3 === 0
    && (!today || Number(x.time.slice(11, 13)) > now.getHours()));
  const wear = wearFor(date);
  showSheet(`${dayName(date)} · ${data.place}`,
    h("div", { class: "sheet-weather" },
      h("span", { class: "weather-icon" }, today ? weatherIcon(data.now.code, data.now.isDay) : weatherIcon(day.code)),
      h("span", { class: "weather-temp" }, degrees(today ? data.now.temp : day.max)),
      h("div", { class: "weather-text" },
        h("div", { class: "weather-label" }, weatherSv(today ? data.now.code : day.code)),
        h("div", { class: "weather-range" }, `↑${degrees(day.max)} ↓${degrees(day.min)}`),
        h("div", { class: "weather-extra" }, `☔ ${day.rainChance ?? 0}%  💨 ${round(day.wind ?? 0)} m/s`))),
    hours.length > 0 && h("div", { class: "sheet-hours" }, hours.map((x) => h("div", { class: "weather-hour" },
      h("div", { class: "h" }, x.time.slice(11, 13)),
      h("div", { class: "i" }, weatherIcon(x.code, x.isDay)),
      h("div", {}, degrees(x.temp))))),
    wear.length > 0 && h("p", { class: "sheet-wear" }, wearText(wear)));
  keepSheet(GLANCE_MS);
  const parts = today
    ? [`Just nu är det ${round(data.now.temp)} grader och ${weatherSv(data.now.code)} i ${data.place}.`,
      `Idag blir det som varmast ${round(day.max)} och som kallast ${round(day.min)} grader.`]
    : [`${svDay(date)} i ${data.place} blir det ${weatherSv(day.code)}, mellan ${round(day.min)} och ${round(day.max)} grader.`];
  if ((day.rainChance ?? 0) >= 30) parts.push(`Det är ${day.rainChance} procents risk för regn.`);
  if ((day.wind ?? 0) >= 10) parts.push(`Det blåser upp till ${round(day.wind)} meter per sekund.`);
  if (wear.length) parts.push(`Det är väder för ${svList(wear.map((id) => STRINGS.sv.wear[id]))}.`);
  return parts.join(" ");
}

// "08:00", or "Imorgon 08:00"
const reminderAt = (at) => join(" ", daysFromToday(new Date(at)) === 1 && t.tomorrow.toLowerCase(), fmt.time.format(new Date(at)));

function timerByVoice({ action, seconds, label, at }, heardAt) {
  if (at) {
    const when = new Date(at);
    const about = label ? `: ${lowerFirst(label)}` : "";
    return { undo: remindAt(when, cap(label)),
      say: `Påminnelse ${daysFromToday(when) === 1 ? "imorgon " : ""}${svTime(when)}${about}.` };
  }
  const which = () => (runningTimers().length > 1
    ? `Vilken timer menar du: ${svList(runningTimers().map((timer) => timer.label || `den på ${svLength(timer.of)}`), "eller")}?`
    : "Ingen timer är igång.");
  if (action === "start") {
    return { undo: startTimer(seconds, cap(label), heardAt), say: `Timer på ${svLength(seconds)}${label ? ` för ${lowerFirst(label)}` : ""}.` };
  }
  if (action === "add") {
    const timer = addToTimer(seconds, label);
    return timer ? { undo: timer.undo, say: `${cap(svLength(seconds))} till.` } : { failed: which() };
  }
  if (action === "stop") {
    const stopped = stopTimers(label);
    return stopped ? { undo: stopped.undo, say: stopped.count > 1 ? "Timrarna är stoppade." : "Timern är stoppad." } : { failed: which() };
  }
  const running = runningTimers();
  if (!running.length) return { failed: which() };
  const roughly = (s) => svLength(s > 600 ? 60 * Math.round(s / 60) : s);
  return { say: running.map((timer) => `${timer.label ? `${timer.label}: ` : "Det är "}${roughly(timer.seconds)} kvar.`).join(" ") };
}

function arrangeByVoice({ tile, action, days }) {
  if (!tileName(tile)) return { failed: "Den rutan finns inte på skärmen." };
  const name = SV_TILES[tile] || tileName(tile);
  if (days && days < CALENDAR_DAYS && state.view === "week") setView("agenda");
  const before = agendaDays();
  const undoTile = tileCommand(tile, action);
  if (days) setAgendaDays(days);
  return {
    undo: () => { undoTile(); if (days) setAgendaDays(before); },
    say: days ? `Kalendern visar ${days === 1 ? "en dag" : `${days} dagar`}.`
      : action === "hide" ? `Jag har gömt ${name}. Säg visa ${name}, så kommer rutan tillbaka.`
      : action === "fold" ? `Jag har minimerat ${name}.` : `Här är ${name}.`,
  };
}

// ---- reading out ----

function swedishVoice() {
  const voices = speechSynthesis.getVoices();
  return voices.find((v) => v.lang === "sv-SE" && v.localService) || voices.find((v) => v.lang.startsWith("sv"));
}

// iPad Safari only speaks after a tap has started speech once; call this in tap handlers.
function unlockSpeech() {
  if (!("speechSynthesis" in window) || voice.speechUnlocked) return;
  const silent = new SpeechSynthesisUtterance(" ");
  silent.volume = 0;
  speechSynthesis.speak(silent);
  voice.speechUnlocked = true;
}

function say(text) {
  return new Promise((resolve) => {
    if (!text || !("speechSynthesis" in window)) return resolve();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "sv-SE";
    const sv = swedishVoice();
    if (sv) utterance.voice = sv;
    const done = () => { clearTimeout(fallback); resolve(); };
    const fallback = setTimeout(done, 3000 + text.length * 90); // in case Safari never fires onend
    utterance.onend = done;
    utterance.onerror = done;
    speechSynthesis.cancel();
    speechSynthesis.speak(utterance);
  });
}

// Lines are read one after the other, and `reading` hears which one. False if it was hushed.
// It doesn't listen while it speaks, so it doesn't hear itself.
async function speak(lines, reading = () => {}) {
  const hushes = voice.hushes;
  voice.speaking++;
  stopListening();
  try {
    for (const [i, line] of [lines].flat().entries()) {
      if (hushes !== voice.hushes) break;
      reading(i);
      await say(line);
    }
    await sleep(200);
    return hushes === voice.hushes;
  } finally {
    voice.speaking--;
    resumeHandsFree();
  }
}

function hush() {
  voice.hushes++;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}

function runCommand(text) {
  const { asked } = voice;
  voice.asked = null;
  voice.awaitingUntil = 0;
  voice.hearingUntil = 0;
  forgetBegun();
  stopListening(); // starts afresh below, so the same words aren't heard twice
  if (text) {
    voiceBubble("");
    const earlier = asked && Date.now() - asked.at < ANSWERED_WITHIN_MS ? asked.turns : [];
    voice.jobs.push({ text, earlier, state: "waiting", at: Date.now() });
    renderJobs();
    runJobs();
  } else {
    voiceBubble(t.heardNothing, "error");
    setTimeout(() => voiceBubble(""), 2500);
  }
  setTimeout(resumeHandsFree, 200);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const beingSpokenTo = () => voice.mode === "once" || Math.max(voice.awaitingUntil, voice.hearingUntil) > Date.now();

async function runJobs() {
  if (voice.busy) return; // already at it; the new one is picked up in turn
  voice.busy = true;
  let spoken = [];
  let asked = null;
  try {
    for (;;) {
      const job = voice.jobs.find((j) => j.state === "waiting");
      if (job) {
        spoken.push(...await runJob(job));
        asked = job.question ? [...job.earlier, { said: job.text, asked: job.question }].slice(-3) : null;
      } else if (!spoken.length) {
        break;
      } else if (beingSpokenTo()) {
        await sleep(200);
      } else {
        const text = join(" ", spoken.some((line) => line.changed) && "Visst!", ...spoken.map((line) => line.text));
        spoken = [];
        if (await speak(text) && asked && !beingSpokenTo()) awaitAnswer(asked);
        asked = null;
      }
    }
  } finally {
    voice.busy = false;
    resumeHandsFree();
  }
}

// It has asked something back: the next sentence is the answer, without the wake word.
function awaitAnswer(turns) {
  voice.asked = { turns, at: Date.now() };
  // Without hands-free it takes a tap on the microphone, and is understood the same way. And after a few questions in
  // a row it was probably somebody else's conversation.
  if (!voice.handsFree || turns.length > 2) return;
  voice.awaitingUntil = Date.now() + ANSWER_MS;
  voiceBubble(t.listening, "listening");
  setTimeout(() => { if (!beingSpokenTo()) voiceBubble(""); }, ANSWER_MS + 100);
}

// Run one command; returns what to read out.
async function runJob(job) {
  const here = byItself(job.text);
  if (here) {
    dropJob(job); // what it opens is the answer
    await here[1]();
    return [];
  }
  job.state = "working";
  renderJobs();
  const spoken = [];
  let glances = 0; // answers that are in a card, so the line has less to say
  try {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const result = await api("/api/assistant", { method: "POST", body: JSON.stringify({
      text: job.text, timezone, can: CAN, ...(job.earlier.length ? { earlier: job.earlier } : {}) }), timeout: 60_000 });
    const lines = [];
    const failed = [...result.failed];
    const undos = [];
    for (const action of result.done) {
      const kind = ACTIONS[action.type];
      if (!kind) continue;
      const did = kind.run ? kind.run(action, job.at) : {};
      if (did.failed) { failed.push(did.failed); continue; }
      if (did.undo) undos.push(did.undo);
      if (kind.quiet && kind.quiet(action)) { lines.push(kind.text(action)); continue; }
      const said = did.say || (kind.show ? await kind.show(action) : kind.say(action));
      lines.push(said.nothing || kind.text(action));
      glances += !!kind.show && !said.nothing;
      spoken.push({ text: said.nothing || said, changed: !!kind.changes && kind.changes(action) });
    }
    if (undos.length) undosHere.set(result.log_id, undos);
    // A long text reply is an answer the model forgot to put in a card; show it as one.
    const replyInCard = !result.done.length && (result.reply || "").length > 120;
    if (replyInCard) showSheet(t.answered, h("div", { class: "answer-text" }, withTimers(result.reply, timerTapped)));
    job.result = join(" · ", ...lines, ...failed, !result.done.length && !replyInCard && result.reply);
    job.state = failed.length || !result.done.length ? "unclear" : "done";
    if (result.undoable && lines.length) job.undo = () => undoVoice(result.log_id);
    refreshTouched(result.touched || []);
    spoken.push(...failed.map((text) => ({ text })));
    if (!result.done.length && !failed.length) {
      spoken.push({ text: result.reply || "Jag förstod inte riktigt." });
      if (/\?\s*$/.test(result.reply || "")) job.question = result.reply.trim();
    }
  } catch (err) {
    job.state = "unclear";
    job.result = err.message || t.saveFailed;
    spoken.push({ text: "Det gick inte. Försök igen." });
  }
  renderJobs();
  setTimeout(() => dropJob(job), job.state !== "done" ? 14_000 : glances === spoken.length ? 4000 : 10_000);
  return spoken;
}

function dropJob(job) {
  voice.jobs = voice.jobs.filter((j) => j !== job);
  renderJobs();
}

const JOB_ICONS = { waiting: "…", working: "", done: "✓", unclear: "?" };

function renderJobs() {
  $("voice-jobs").replaceChildren(...voice.jobs.map((job) => h("li", { class: `voice-job ${job.state}` },
    h("span", { class: "job-icon", "aria-hidden": "true" }, JOB_ICONS[job.state]),
    h("span", { class: "job-text" }, h("span", { class: "job-said" }, `“${job.text}”`),
      h("span", { class: "job-result" }, job.result || (job.state === "waiting" ? t.queued : job.state === "working" ? t.thinking : ""))),
    job.undo && h("button", { type: "button", onclick: () => { dropJob(job); job.undo(); } }, t.undo))));
}

function refreshTouched(touched) {
  if (touched.includes("list_items")) loadLists();
  if (touched.includes("event")) loadCalendar();
  if (touched.includes("expense")) loadAccounts();
  if (touched.includes("day_plan")) loadPlan();
  if (touched.includes("dinner_change")) loadDinners();
  if (touched.includes("music")) for (const ms of [600, 3000]) setTimeout(loadSpotify, ms);
}

// Timers and tiles are undone by the page that did it, for as long as it hasn't been reloaded.
const undosHere = new Map(); // id in the log -> how to undo what this page did

function undoHere(logId) {
  const undos = undosHere.get(logId);
  undosHere.delete(logId);
  for (const undo of (undos || []).reverse()) undo();
  return !!undos;
}

async function undoVoice(logId) {
  try {
    const { what, on_page: here } = await api(`/api/voice/log/${encodeURIComponent(logId)}/undo`, { method: "POST" });
    toast(here && !undoHere(logId) && !what ? t.tooLate : t.undone);
  } catch (err) {
    toast(err.message || t.saveFailed);
  }
  refreshTouched(["list_items", "event", "expense", "day_plan", "dinner_change"]);
}

// ---- the log of voice commands ----

async function showVoiceLog() {
  let entries = [];
  try {
    entries = (await api("/api/voice/log")).entries;
  } catch (err) {
    toast(err.message || t.couldNotLoad);
    return;
  }
  const today = new Date().toDateString();
  const when = (iso) => {
    const at = new Date(iso);
    return at.toDateString() === today ? fmt.time.format(at) : `${fmt.shortDate.format(at)} ${fmt.time.format(at)}`;
  };
  const outcome = (entry) => join(" · ", ...entry.done.map(describeAction), ...entry.failed, !entry.done.length && entry.reply) || "–";
  const row = (entry) => h("li", { class: `log-entry${entry.undone ? " undone" : ""}` },
    h("div", { class: "log-when" }, when(entry.at)),
    h("div", { class: "log-main" },
      h("div", { class: "log-said" }, entry.text ? `“${entry.text}”` : "🎤"), // speech recognition failed: nothing heard
      h("div", { class: "log-did" }, outcome(entry), entry.undone ? ` · ${t.undone}` : "")),
    entry.undoable && h("button", {
      type: "button",
      class: "log-undo",
      onclick: async (event) => {
        event.currentTarget.disabled = true;
        await undoVoice(entry.id);
        showVoiceLog();
      },
    }, t.undo));
  showSheet(t.voiceLog, h("button", { type: "button", class: "tile-button", onclick: showHelp }, `💬 ${t.help}`), entries.length
    ? h("ul", { class: "voice-log" }, entries.map(row))
    : h("div", { class: "empty" }, t.noVoiceLog));
}

const splitName = (id) => (state.config.split || {})[id] || id;

function setUpVoice() {
  if (!state.config.assistant || !Recognition) return;
  const { name, aliases } = state.config.assistant;
  WAKE_WORDS = [name, ...aliases].map((w) => w.split(/\s+/).map(plain).join(" ")).filter(Boolean);
  SOUNDS_LIKE_ASCA = plain(name) === "asca";
  $("hands-free").textContent = name;
  $("hands-free").setAttribute("aria-label", t.handsFree(name));
  $("voice-log").addEventListener("click", showVoiceLog);
  $("voice").hidden = false;
  voice.on = true;
  $("mic").addEventListener("click", () => {
    unlockSpeech();
    if (voice.speaking) hush(); // it was reading something out: listen instead
    if (voice.mode === "once") { stopListening(); resumeHandsFree(); } else listen("once");
  });
  $("hands-free").addEventListener("click", () => {
    unlockSpeech();
    voice.handsFree = !voice.handsFree || isDeaf(); // a tap to start it again isn't a tap to turn it off
    voice.needsTap = false;
    voice.retries = 0;
    saveHandsFree();
    if (voice.handsFree) {
      voiceBubble(t.sayName(state.config.assistant.name), "listening");
      setTimeout(() => { if (!beingSpokenTo()) voiceBubble(""); }, 3000);
      listen("wake");
    } else {
      stopListening();
    }
  });
  try { voice.handsFree = localStorage.getItem(HANDS_FREE_KEY) === "1"; } catch { /* private mode */ }
  renderVoiceButtons();
  // Safari may need a tap before it listens again after a reload; the first tap anywhere resumes.
  resumeHandsFree();
  // (On "click": Safari doesn't count the start of a touch as a tap.)
  document.addEventListener("click", (event) => {
    if (!voice.handsFree || voice.recognizer || event.target.closest("#voice")) return;
    voice.needsTap = false;
    voice.retries = 0;
    resumeHandsFree();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") resumeHandsFree();
    else stopListening();
  });
}

// ---------- timers (timers.js) ----------

function placeTimers() {
  setUpTimers({
    panel: $("timers-panel"), words: () => t, changed: arrangeSoon,
    rings: () => { stirred(); if (dayIsShown()) closeDay(); },
    talking: () => voice.speaking > 0 || beingSpokenTo(),
    clock: (at) => (daysFromToday(at) === 1 ? `${t.tomorrow} ${fmt.time.format(at)}` : fmt.time.format(at)),
    announce: async (names, reminded) => {
      if (voice.busy) return;
      await speak(reminded ? `Påminnelse${names.length ? `: ${svList(names.map(lowerFirst))}` : ""}.` : names.length ? `${svList(names)}: tiden är ute.` : "Tiden är ute.");
    },
    quiet: () => { if (voice.speaking && !voice.busy) hush(); },
  });
  addTile("timers", $("timers-panel"), { name: () => t.timer, summary: timerSummary, order: 0.5, onTop: true,
    home: (columns, medium) => (medium ? null : Math.min(1, columns - 1)) });
  $("timer").addEventListener("click", openTimers);
  $("clock").addEventListener("click", openTimers);
}

// ---------- how the tiles are arranged (layout.js) ----------

let layoutWrites = Promise.resolve(); // one at a time, in order
let layoutPending = 0;
let layoutSaves = 0;

function saveLayout(kind, layout) {
  layoutPending++;
  layoutSaves++;
  layoutWrites = layoutWrites
    .then(() => api(`/api/layout/${kind}`, { method: "PUT", body: JSON.stringify({ layout }) }))
    .catch(() => toast(t.saveFailed))
    .finally(() => { layoutPending--; });
}

// The tiles that are always there; the lists add theirs as they load.
function placeTiles() {
  setUpTiles({ board: $("board"), header: $("topbar"), words: () => t, save: saveLayout, toast,
    onDays: () => { renderCalendar(); renderPlan(); } });
  const last = (columns) => columns - 1;
  const underCalendar = (columns, medium) => (medium ? 1 : 0);
  addTile("calendar", $("calendar-panel"), {
    name: () => t.calendar, summary: calendarSummary, order: 0, home: () => 0, least: 240, most: (height) => 0.8 * height,
    weight: () => (state.view === "week" ? 2 : 1.45), fills: () => state.view === "week",
    extra: () => state.view !== "week" && stepper(t.daysShown, agendaDays(), 1, CALENDAR_DAYS, setAgendaDays),
  });
  addTile("plan", $("plan-panel"), { name: () => t.planTitle, summary: planSummary, order: 1, home: underCalendar });
  addTile("dinner", $("dinner-panel"), {
    name: () => t.dinner, summary: dinnerSummary, order: 3, home: underCalendar, rests: () => true, least: 120,
  });
  addTile("trips", $("trips-panel"), { name: () => t.trips, summary: tripsSummary, order: 4, home: last, gives: 3, least: 122 });
  addTile("countdown", $("countdown-panel"), {
    name: () => state.config.countdown.label, summary: countdownSummary, order: 5, home: last, gives: 2,
  });
  addTile("accounts", $("accounts-panel"), { name: () => t.accounts, summary: accountsSummary, order: 6, home: last, gives: 1 });
  addTile("spotify", $("spotify-panel"), { head: $("spotify-panel"), name: () => "Spotify", order: 7, gives: 4, away: () => wideHeader.matches });
  wideHeader.addEventListener("change", placeSpotify);
  placeSpotify();
  $("arrange").addEventListener("click", startArranging);
}

// ---------- small news ----------

// The small things that change now and then come in one request: the tiles' places, who does what and the version.
async function loadPulse() {
  if (isDark() && Date.now() - state.pulseAt < DARK_PULSE_MS) return;
  state.pulseAt = Date.now();
  const [taps, saves] = [planTaps, layoutSaves];
  let news;
  try {
    news = await api(`/api/pulse?start=${isoDay(new Date())}`);
  } catch {
    return; // keep what's showing
  }
  if (!layoutPending && saves === layoutSaves) useLayouts(news.layouts); // unless they were moved meanwhile
  showPlan(news.plan, taps);
  checkVersion(news.version);
}

// When a new version of the dashboard is out, reload by itself, so nobody has to press refresh.
// It waits until no one is in the middle of something: typing, dragging, talking to it.
function checkVersion(version) {
  if (!version) return;
  if (!state.version) state.version = version;
  else if (version !== state.version) state.newVersion = version;
  if (state.newVersion) reloadWhenIdle();
}

function reloadWhenIdle() {
  const active = document.activeElement;
  const typing = active && (active.tagName === "INPUT" || active.tagName === "TEXTAREA");
  const recent = Date.now() - (state.lastTouch || 0) < 60_000;
  const talking = voice.busy || (voice.mode && voice.mode !== "wake");
  // Safari may want a tap before it listens again after a reload, so with hands-free on, wait for the night.
  const hour = new Date().getHours();
  const listeningWait = voice.handsFree && !(hour >= 3 && hour < 5);
  const busy = typing || recent || talking || listeningWait || state.dragging || isArranging() || isTiming()
    || !$("unlock").hidden || document.querySelector(".overlay:not([hidden])");
  if (busy) { clearTimeout(state.reloadTimer); state.reloadTimer = setTimeout(reloadWhenIdle, 60_000); return; }
  location.reload();
}

// ---------- screen & lifecycle ----------

let wakeLock = null;
async function keepAwake() {
  if (!("wakeLock" in navigator) || wakeLock || document.visibilityState !== "visible") return;
  try {
    wakeLock = await navigator.wakeLock.request("screen");
    wakeLock.addEventListener("release", () => { wakeLock = null; });
  } catch {
    // Needs a user gesture on some versions of Safari; the next tap tries again.
  }
}

function loadAll() {
  if (state.locked) return;
  loadPulse();
  loadCalendar();
  loadLists();
  loadWeather();
  loadAccounts();
  loadTrips();
  loadSpotify();
  loadDinners();
}

function every(ms, fn, inTheDark = false) {
  setInterval(() => {
    if (!state.locked && document.visibilityState === "visible" && (inTheDark || !isDark())) fn();
  }, ms);
}

// The page can't do much without its settings, so when the network is down as it starts, it keeps trying.
async function loadConfig() {
  for (let wait = 2_000; ; wait = Math.min(2 * wait, 30_000)) {
    try {
      return await api("/api/config");
    } catch (err) {
      if (err.code === "signin_required") throw err;
      if (err.code !== "network") return {};
      await sleep(wait);
    }
  }
}

async function init() {
  setLanguage();
  showSignInError();
  setUpNight(stirred, (dark) => { pauseAmbience(dark); if (dark) closeMusic(); if (!dark) loadAll(); });
  const hours = wasDark();
  if (hours) { // reloaded in the small hours: stay dark
    state.lastTouch = 0;
    state.config.night = hours;
  }
  tickClock();
  setInterval(tickClock, 1000);

  try {
    state.config = await loadConfig();
  } catch {
    return; // signed out
  }

  setLanguage(state.config.language);
  tickClock();
  if (state.config.title) {
    $("family-title").textContent = state.config.title;
    document.title = state.config.title;
  }
  if (state.config.demo) $("family-title").append(" ", h("span", { class: "pill" }, t.demo));
  $("setup-link").hidden = !(state.config.user && state.config.user.role === "admin"); // /setup is admin-only
  if (state.config.appsUrl) { // the family's other apps (Split, trip planner, …)
    $("apps-link").href = state.config.appsUrl;
    $("apps-link").hidden = false;
  }
  state.view = savedView();
  placeTiles();
  setUpVoice();
  placeTimers();
  placeMusic();
  $("vs-close").addEventListener("click", () => { closeSheet(); hush(); });
  $("voice-sheet").addEventListener("click", (event) => { if (event.target === $("voice-sheet")) closeSheet(); });
  $("voice-sheet").addEventListener("pointerdown", () => keepSheet());
  $("plan-more").addEventListener("click", openPlan);
  $("our-day").addEventListener("click", () => { unlockSpeech(); openDay(); });
  if (state.config.financesUrl) {
    $("finances-link").href = state.config.financesUrl;
    $("finances-link").hidden = false;
  }
  renderAccounts();
  for (const button of $("view-switch").children) button.addEventListener("click", () => setView(button.dataset.view));
  renderWeekNav();
  $("week-prev").addEventListener("click", () => showWeek(state.weekOffset - 1));
  $("week-next").addEventListener("click", () => showWeek(state.weekOffset + 1));
  $("week-label").addEventListener("click", () => showWeek(0));
  swipeWeeks($("agenda"));

  $("refresh").addEventListener("click", async () => {
    $("refresh").classList.add("spinning");
    try { await api("/api/refresh", { method: "POST" }); } catch { /* reload anyway */ }
    location.reload(); // fresh data, and the newest version of the dashboard
  });
  document.addEventListener("pointerdown", () => { state.lastTouch = Date.now(); keepAwake(); }, { passive: true });
  document.addEventListener("click", () => {
    if (isDark() || state.locked) return;
    if (Date.now() - state.listsAsked > STALE_MS) loadLists();
    if (Date.now() - state.spotifyAsked > STALE_MS) loadSpotify();
  });
  document.addEventListener("input", () => { state.lastTouch = Date.now(); });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      stirred();
      keepAwake();
      loadAll();
    }
  });
  // Back online after the wifi dropped, or brought back from Safari's page cache: catch up at once.
  addEventListener("online", () => loadAll());
  addEventListener("pageshow", (event) => { if (event.persisted) loadAll(); });

  keepAwake();
  loadAll();
  every(REFRESH.calendar, loadCalendar);
  every(REFRESH.lists, loadLists);
  every(REFRESH.weather, loadWeather);
  every(REFRESH.accounts, loadAccounts);
  every(REFRESH.trips, loadTrips);
  every(REFRESH.spotify, () => {
    if ((state.spotify && state.spotify.playing) || Date.now() - state.spotifyAsked > SPOTIFY_QUIET_MS - 1000) loadSpotify();
  });
  every(REFRESH.dinners, loadDinners);
  every(REFRESH.pulse, loadPulse, true);
  $("sp-play").addEventListener("click", () => spotifyAction("toggle"));
  $("sp-next").addEventListener("click", () => spotifyAction("next"));
  $("sp-prev").addEventListener("click", () => spotifyAction("previous"));
}

init();
