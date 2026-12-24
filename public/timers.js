// Kitchen timers: several at once, each with a name if it's given one. They belong to the screen they were started
// on, survive a reload, and ring until somebody stops them. Their tile is only there while there's a timer.
// A reminder is a timer that ends at a time of day somebody chose, and shows that time instead of what's left.

import { h } from "./dom.js";

const KEY = "fd:timers";
const RINGS_MS = 3 * 60_000; // then it goes quiet, and stays in the tile for a while
const STAYS_MS = 20 * 60_000;
const MINUTES = [1, 2, 3, 5, 7, 10, 12, 15, 20, 30, 45, 60];
const SILENCE_MS = 1100; // between the chimes, so that a "stopp" can be heard
const SAYS_EVERY = 5; // chimes
const COUNTS_FROM_MS = 10 * 60_000; // a reminder counts down, and keeps the screen lit, for its last ten minutes

// What app.js gives setUpTimers: { panel, words, changed() when a timer comes or goes, rings() when one starts to
// ring, talking() while it had better be quiet, announce(names, reminded) to say it out loud, quiet() when it's turned off,
// clock(date) for a reminder's time }
let app;
let timers = []; // { id, label, seconds, endsAt, reminds: it's a reminder, quiet: it has stopped ringing }
let rows = new Map(); // id -> the parts of its row that change
let ticking = 0;
let chiming = false;
let overlay, ringTitle, big;

const left = (timer) => timer.endsAt - Date.now();
const rings = (timer) => left(timer) <= 0 && !timer.quiet;
const pad = (n) => String(n).padStart(2, "0");
export const isRinging = () => timers.some(rings);
const waits = (timer) => timer.reminds && left(timer) > COUNTS_FROM_MS;
export const isTiming = () => timers.length > 0;
export const needsScreen = () => timers.some((timer) => !waits(timer)); // a reminder for tomorrow doesn't
export const runningTimers = () => timers.filter((timer) => left(timer) > 0)
  .map(({ label, seconds, endsAt }) => ({ label, of: seconds, seconds: Math.round((endsAt - Date.now()) / 1000) }))
  .sort((a, b) => a.seconds - b.seconds);

function digits(ms) {
  const s = Math.ceil(ms / 1000);
  const [hours, minutes, seconds] = [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60];
  return hours ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${minutes}:${pad(seconds)}`;
}

const shows = (timer) => (waits(timer) ? app.clock(new Date(timer.endsAt)) : left(timer) > 0 ? digits(left(timer)) : app.words().timerUp);
const share = (timer) => `${Math.max(0, Math.min(1, left(timer) / (timer.seconds * 1000))) * 360}deg`;

// "10 min", "1,5 min", "45 sek", "2 tim"
export function timerLength(seconds) {
  const units = app.words().cdUnits;
  if (seconds < 60) return `${seconds} ${units[3]}`;
  if (seconds % 3600 === 0) return `${seconds / 3600} ${units[1]}`;
  return `${(Math.round(seconds / 6) / 10).toLocaleString(document.documentElement.lang)} ${units[2]}`;
}
export const timerSummary = () => timers.map((timer) => [timer.label, shows(timer)].filter(Boolean).join(" ")).join(" · ");

// ---------- starting, adding time, stopping: each returns how to undo it ----------

function keep() {
  try { localStorage.setItem(KEY, JSON.stringify(timers)); } catch { /* private mode */ }
  draw();
  tick();
}

function remove(chosen) {
  timers = timers.filter((timer) => !chosen.includes(timer));
  keep();
  return () => { timers.push(...chosen); keep(); };
}

function more(chosen, seconds) {
  const before = chosen.map((timer) => ({ ...timer }));
  for (const timer of chosen) {
    if (left(timer) <= 0) Object.assign(timer, { endsAt: Date.now(), seconds: 0, quiet: false });
    timer.endsAt += seconds * 1000;
    timer.seconds += seconds;
  }
  keep();
  return () => { chosen.forEach((timer, i) => Object.assign(timer, { quiet: false }, before[i])); keep(); };
}

function start(timer) {
  timers.push({ id: Math.random().toString(36).slice(2), ...timer });
  const [started] = timers.slice(-1);
  keep();
  return () => remove([started]);
}

// from: when it was asked for, so that the seconds it took to understand a spoken command count too.
export const startTimer = (seconds, label = "", from = Date.now()) => start({ label, seconds, endsAt: from + seconds * 1000 });
export const remindAt = (date, label = "") => start({ label, seconds: (date - Date.now()) / 1000, endsAt: date.getTime(), reminds: true });

// The timers somebody means: the ones with that name; without a name what's ringing, or the only one there is.
function meant(name) {
  if (/^all/i.test(name)) return [...timers];
  const start = (label) => label.toLowerCase().slice(0, 4); // "Pasta" for "pastan"
  const same = name ? timers.filter(({ label }) => label && start(label) === start(name)) : [];
  if (same.length) return same;
  const ringing = timers.filter(rings);
  return ringing.length ? ringing : timers.length === 1 ? timers : [];
}

// By voice; null if it isn't clear which one.
export function addToTimer(seconds, name) {
  const [timer] = meant(name).length ? meant(name) : [...timers].sort((x, y) => x.endsAt - y.endsAt);
  return timer ? { undo: more([timer], seconds) } : null;
}

export function stopTimers(name) {
  const chosen = meant(name);
  return chosen.length ? { undo: remove(chosen), count: chosen.length } : null;
}

export function stopRinging() {
  if (isRinging()) remove(timers.filter(rings));
}

// ---------- the tile ----------

function draw() {
  const { panel, words } = app;
  const t = words();
  rows = new Map();
  panel.querySelector(".panel-body").replaceChildren(...timers.map((timer) => {
    const disk = h("span", { class: "timer-disk", "aria-hidden": "true" });
    const time = h("span", { class: "timer-left" });
    const row = h("div", { class: "timer" },
      h("button", { type: "button", class: "timer-main", "aria-label": t.bigTimer, onclick: () => showBig(timer) }, disk,
        h("span", { class: "timer-text" }, h("span", { class: "timer-label" }, timer.label || (timer.reminds ? t.reminder("") : timerLength(timer.seconds))), time)),
      !timer.reminds && h("button", { type: "button", class: "tile-button", onclick: () => more([timer], 60) }, `+1 ${t.cdUnits[2]}`),
      h("button", { type: "button", class: "tile-button", "aria-label": t.stopTimer, onclick: () => remove([timer]) }, "✕"));
    rows.set(timer.id, { row, disk, time });
    return row;
  }));
  panel.hidden = !timers.length;
  app.changed();
}

const write = (el, text) => { if (el.textContent !== text) el.textContent = text; };

function tick() {
  const now = Date.now();
  const old = timers.filter((timer) => now - timer.endsAt > STAYS_MS);
  if (old.length) { remove(old); return; }
  for (const timer of timers) {
    if (now - timer.endsAt > RINGS_MS) timer.quiet = true;
    const { row, disk, time } = rows.get(timer.id);
    write(time, shows(timer));
    row.classList.toggle("up", left(timer) <= 0);
    disk.style.setProperty("--left", share(timer));
  }
  // The same in few words: on the folded tile, and in a card that's open on top of it (a recipe).
  if (app.panel.classList.contains("folded")) write(app.panel.querySelector(".tile-summary"), timerSummary());
  for (const el of document.querySelectorAll("[data-timers]")) write(el, timers.length ? `⏱ ${timerSummary()}` : "");
  tickBig();
  showRinging();
  if (!!timers.length !== !!ticking) {
    clearInterval(ticking);
    ticking = timers.length ? setInterval(tick, 250) : 0;
  }
}

// ---------- one timer over the whole screen: something to look at for a child who can't tell the time yet ----------

function showBig(timer) {
  big.timer = timer;
  tickBig();
}

function tickBig() {
  const { timer, el, disk, time, label } = big;
  el.hidden = !timer || !timers.includes(timer) || left(timer) <= 0;
  if (el.hidden) { big.timer = null; return; }
  disk.style.setProperty("--left", share(timer));
  write(time, shows(timer));
  write(label, timer.label);
}

// ---------- ringing ----------

function showRinging() {
  const ringing = timers.filter(rings);
  const was = !overlay.hidden;
  overlay.hidden = !ringing.length;
  if (!ringing.length) {
    if (was) { bell.pause(); app.quiet(); }
    return;
  }
  const t = app.words();
  const names = named(ringing);
  write(ringTitle, ringing.every((timer) => timer.reminds) ? t.timeFor(names.join(" & ")) : names.length ? t.timerDone(names.join(" & ")) : t.timerIsUp);
  if (!was) { app.rings(); chime(); }
}

const named = (list) => list.map(({ label }) => label).filter(Boolean);
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function chime() {
  if (chiming) return;
  chiming = true;
  for (let round = 0; isRinging(); round++) {
    while (app.talking()) await wait(200);
    if (isRinging()) await strike();
    const now = timers.filter(rings);
    if (round % SAYS_EVERY === 0 && now.length) await app.announce(named(now), now.every((timer) => timer.reminds));
    await wait(SILENCE_MS);
  }
  chiming = false;
}

// The bell is made here, not a file: two rising runs of three soft notes. (An audio element rather than Web Audio,
// which an iPad on silent doesn't play.)
const RATE = 22_050;
const CHIME_MS = 1700;
let bell = null;
let unlocked = false;

function makeBell() {
  const samples = new Float32Array(Math.round(RATE * CHIME_MS / 1000));
  for (const [at, pitch] of [[0, 784], [0.16, 988], [0.32, 1319], [0.8, 784], [0.96, 988], [1.12, 1319]]) {
    for (let i = Math.round(at * RATE), n = 0; i < samples.length; i++, n++) {
      const s = n / RATE;
      samples[i] += 0.3 * Math.min(1, s / 0.004) * Math.exp(-7 * s) * (Math.sin(2 * Math.PI * pitch * s) + 0.35 * Math.sin(4 * Math.PI * pitch * s));
    }
  }
  const wav = new DataView(new ArrayBuffer(44 + 2 * samples.length));
  const text = (at, letters) => [...letters].forEach((c, i) => wav.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); wav.setUint32(4, 36 + 2 * samples.length, true); text(8, "WAVEfmt ");
  wav.setUint32(16, 16, true); wav.setUint16(20, 1, true); wav.setUint16(22, 1, true); // PCM, mono
  wav.setUint32(24, RATE, true); wav.setUint32(28, 2 * RATE, true); wav.setUint16(32, 2, true); wav.setUint16(34, 16, true);
  text(36, "data"); wav.setUint32(40, 2 * samples.length, true);
  samples.forEach((value, i) => wav.setInt16(44 + 2 * i, Math.max(-1, Math.min(1, value)) * 32_767, true));
  return new Audio(URL.createObjectURL(new Blob([wav], { type: "audio/wav" })));
}

function strike() {
  return new Promise((resolve) => {
    const done = () => { clearTimeout(fallback); bell.onended = null; resolve(); };
    const fallback = setTimeout(done, CHIME_MS + 500);
    bell.onended = done;
    bell.currentTime = 0;
    bell.play().catch(() => {}); // not allowed to make a sound: it still shows, and is said out loud if that works
  });
}

// Safari only plays what a tap has started once; any tap will do, and nothing is heard of it.
function unlock() {
  if (unlocked || isRinging()) return;
  bell.muted = true;
  bell.play().then(() => { if (!isRinging()) bell.pause(); unlocked = true; }, () => {}).finally(() => { bell.muted = false; });
}

// ---------- choosing a time ----------

// What goes in the sheet: tap a name if you like, then the minutes, and it's running.
export function timerChoices(started, note) {
  const t = app.words();
  let label = "";
  const names = t.timerNames.map((name) => h("button", {
    type: "button", class: "chip", "aria-pressed": "false", onclick: () => {
      label = label === name ? "" : name;
      for (const chip of names) {
        chip.classList.toggle("on", chip.textContent === label);
        chip.setAttribute("aria-pressed", String(chip.textContent === label));
      }
    },
  }, name));
  return [
    h("div", { class: "chips" }, names),
    h("div", { class: "timer-minutes" }, MINUTES.map((n) => h("button", {
      type: "button", onclick: () => started(startTimer(n * 60, label)),
    }, h("b", {}, n), ` ${t.cdUnits[2]}`))),
    h("p", { class: "timer-note" }, note),
  ];
}

// ---------- times in a recipe ----------

// "20 minuter", "8–10 min", "1,5 timme", "1 h 15 min"
const TIME = /(\d+(?:[.,]\d+)?)(?:\s*(?:–|-|till)\s*\d+(?:[.,]\d+)?)?\s*(?:min(?:uter|ut)?|(tim(?:mar|me)?|h)(?![a-zåäö])(?:\s*(?:och\s*)?(\d+)\s*min(?:uter|ut)?)?)(?![a-zåäö])/gi;
const COOKING = /^(koka?|sjuda?|puttra|steka?|bryna?|fräsa?|gräddas?|baka|ugnsbaka|rosta|ugnsrosta|tillaga|grilla|ångkoka|bräsera|pochera|blanchera|värma?|jäsa?|vila|svalna|svälla|dra|marinera|kyla?|frysa?|blötlägga?|stå|knåda|vispa)$/i;
const FILLERS = new Set(["i", "på", "av", "med", "under", "till", "om", "för", "en", "ett", "den", "det", "dem", "allt", "ca", "cirka", "ungefär",
  "ytterligare", "minst", "sedan", "sen", "och", "tills", "mitt", "in", "upp", "utan", "att"]);

// What a time in a recipe is for, in a few words: the last thing in the sentence that cooks or waits, and what it's done to.
// "Skala potatisen och koka den mjuk, ca" is "Koka", "Låt smeten vila i" is "Låt smeten vila", "Stek bullarna i omgångar," is
// "Stek bullarna". Without such a word it's probably the oven's.
function doing(before) {
  const sentence = before.split(/[.!?:]\s/).at(-1);
  const words = sentence.split(/[\s,;()]+/).filter(Boolean);
  const at = words.findLastIndex((word) => COOKING.test(word));
  if (at < 0) return /ugn/i.test(sentence) ? "Ugnen" : "";
  const allowed = words.slice(Math.max(0, at - 3), at).findLastIndex((word) => /^låt$/i.test(word)); // "låt degen jäsa"
  const said = allowed >= 0 ? words.slice(Math.max(0, at - 3) + allowed, at + 1) : words.slice(at, at + 2);
  while (said.length > 1 && FILLERS.has(said.at(-1).toLowerCase())) said.pop();
  return said.join(" ").replace(/^./, (letter) => letter.toUpperCase());
}

// A text with its times made tappable: "Grädda i ⏱ 35–40 minuter" starts 35 minutes.
export function withTimers(text, started) {
  const parts = [];
  let end = 0;
  for (const match of text.matchAll(TIME)) {
    const amount = Number(match[1].replace(",", "."));
    const seconds = Math.round(amount * (match[2] ? 3600 : 60)) + 60 * Number(match[3] || 0);
    if (!seconds || seconds > 24 * 3600) continue;
    const label = doing(text.slice(0, match.index).split("\n").at(-1).replace(/^\s*\d+[.)]\s*/, ""));
    parts.push(text.slice(end, match.index),
      h("button", { type: "button", class: "timer-chip", onclick: () => started(startTimer(seconds, label), seconds, label) }, match[0]));
    end = match.index + match[0].length;
  }
  return [...parts, text.slice(end)].filter((part) => part !== "");
}

// ---------- getting started ----------

export function setUpTimers(options) {
  app = options;
  const t = app.words();
  bell = makeBell();
  ringTitle = h("h2");
  const add = (n) => h("button", { type: "button", onclick: (event) => { event.stopPropagation(); more(timers.filter(rings), n * 60); } }, `+${n} ${t.cdUnits[2]}`);
  overlay = h("div", { class: "overlay ringing", hidden: true, role: "alertdialog", onclick: stopRinging }, // a tap anywhere will do
    h("div", { class: "ring-bell", "aria-hidden": "true" }, "⏰"), ringTitle,
    h("div", { class: "ring-buttons" }, add(1), h("button", { type: "button", class: "ring-stop" }, t.turnOff), add(5)));
  big = { timer: null, disk: h("div", { class: "timer-disk" }), time: h("div", { class: "timer-left" }), label: h("div", { class: "timer-label" }) };
  big.el = h("div", { class: "overlay big-timer", hidden: true, onclick: () => showBig(null) }, big.disk, big.time, big.label);
  document.body.append(big.el, overlay);
  document.addEventListener("click", unlock);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && timers.length) tick(); });
  try { timers = JSON.parse(localStorage.getItem(KEY)) || []; } catch { timers = []; }
  draw();
  tick();
}
