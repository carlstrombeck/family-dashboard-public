// The Spotify window: opens from the tile, floats over the dashboard and folds back into the tile when it's closed.
// Search, or tap something you often want, and it starts playing on one of the speakers Spotify knows.

import { h } from "./dom.js";

const SEARCH_WAIT_MS = 450; // after the last letter
const LEAVE_OPEN_MS = 5 * 60_000; // nobody has touched it for this long: back to the dashboard
const FIRST_SHOWN = 4; // of each kind
const ORDER = ["playlist", "track", "artist", "album"];
// What the tiles in the window search for, always in Swedish or by name. `when` is for what has a season.
const PICKS = [
  { id: "christmas", search: "julmusik", color: "#b3261e", icon: "🎄", when: (month, day) => month === 12 || (month === 11 && day > 26) },
  { id: "kids", search: "barnvisor", color: "#e8751a", icon: "🧸" },
  { id: "disney", search: "Disney på svenska", color: "#27509b", icon: "🏰" },
  { id: "dinner", search: "middagsmusik", color: "#7a5235", icon: "🍽️" },
  { id: "calm", search: "lugn musik", color: "#2f6f62", icon: "🌙" },
  { id: "dance", search: "dansmusik", color: "#c2297d", icon: "🪩" },
  { id: "swedish", search: "svenska hits", color: "#0b6aa8", icon: "🇸🇪" },
  { id: "jazz", search: "jazz", color: "#5b3a8c", icon: "🎷" },
  { id: "sleep", search: "godnattmusik för barn", color: "#33406b", icon: "😴" },
];
const PICKS_SHOWN = 8;

const svg = (path) => { const el = h("span", { class: "mw-icon", "aria-hidden": "true" }); el.innerHTML = `<svg viewBox="0 0 24 24">${path}</svg>`; return el; };
const PLAY = '<path d="M8 5.5v13l11-6.5z"/>';
const PAUSE = '<path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/>';
const PREV = '<path d="M6 5h2v14H6zM20 5v14L9.5 12z"/>';
const NEXT = '<path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/>';
const SEARCH = '<path d="M10.5 4a6.5 6.5 0 1 0 4 11.6l4.7 4.7 1.4-1.4-4.7-4.7A6.5 6.5 0 0 0 10.5 4zm0 2a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9z"/>';
const SPEAKER = '<path d="M4 9v6h4l5 4V5L8 9zM16 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" />';

let app; // what the dashboard lends: words(), api(), song(), act(), started(), reload(), hint()
let el = null; // the open window's parts
let choices = { devices: [], recent: [] };
let found = null; // the latest search's answer
let more = new Set(); // the kinds shown in full
let asked = 0; // the latest search; an older one's answer is thrown away
let wanted = null; // what waits for a speaker to be picked
let going = ""; // the uri of what was started last
let idle;
let typing;
let turning;

export function setUpMusic(options) { app = options; }

export function openMusic() {
  if (el) return;
  const t = app.words();
  const button = (id, label, icon, onclick) => h("button", { type: "button", class: id, "aria-label": label, onclick }, svg(icon));
  const input = h("input", { type: "search", id: "mw-search", placeholder: t.mwSearch, "aria-label": t.mwSearch, autocomplete: "off", autocapitalize: "off", spellcheck: "false", enterkeyhint: "search",
    oninput: () => { clearTimeout(typing); typing = setTimeout(() => search(input.value), SEARCH_WAIT_MS); } });
  el = {
    input,
    art: h("div", { class: "mw-art", "aria-hidden": "true" }), title: h("div", { class: "mw-title" }), artist: h("div", { class: "mw-artist" }),
    fill: h("i"), gone: h("span"), length: h("span"),
    play: button("mw-play", t.spPlay, PLAY, () => app.act("toggle")),
    volume: h("input", { type: "range", min: 0, max: 100, step: 5, "aria-label": t.mwVolume, onchange: setVolume, oninput: () => { turning = true; } }),
    speakers: h("div", { class: "mw-speakers" }), app: h("a", { class: "mw-app", target: "_blank", rel: "noopener" }, t.mwApp),
    message: h("p", { class: "mw-message", role: "status", hidden: true }), list: h("div", { class: "mw-list" }),
  };
  el.sound = h("label", { class: "mw-volume" }, svg(SPEAKER), el.volume);
  const now = h("section", { class: "mw-now" },
    el.art,
    h("div", { class: "mw-song" }, el.title, el.artist),
    h("div", { class: "mw-time" }, h("div", { class: "mw-bar" }, el.fill), h("div", { class: "mw-times" }, el.gone, el.length)),
    h("div", { class: "mw-buttons" }, button("mw-prev", t.spPrev, PREV, () => app.act("previous")), el.play, button("mw-next", t.spNext, NEXT, () => app.act("next"))),
    el.sound, el.speakers, el.app);
  const form = h("form", { class: "mw-field", role: "search", onsubmit: (event) => { event.preventDefault(); playSearch(input.value); } }, svg(SEARCH), input);
  el.all = h("div", { class: "overlay music", role: "dialog", tabindex: -1, "aria-modal": "true", "aria-label": "Spotify",
    onclick: (event) => { if (event.target === event.currentTarget) closeMusic(); }, onpointerdown: stay, oninput: stay, onkeydown: (event) => { if (event.key === "Escape") closeMusic(); } },
  h("div", { class: "mw" },
    h("div", { class: "mw-head" }, form, h("button", { type: "button", class: "mw-close", "aria-label": t.close, onclick: closeMusic }, "✕")),
    now, h("section", { class: "mw-find" }, el.message, el.list)));
  document.body.append(el.all);
  el.all.focus({ preventScroll: true }); // for Escape; the keyboard stays down until somebody taps the search field
  if (window.visualViewport) visualViewport.addEventListener("resize", fit);
  fit();
  found = null;
  wanted = null;
  going = "";
  more = new Set();
  drawMusic();
  drawList();
  stay();
  loadChoices();
}

export function closeMusic() {
  if (!el) return;
  clearTimeout(idle);
  clearTimeout(typing);
  asked++;
  turning = false;
  if (window.visualViewport) visualViewport.removeEventListener("resize", fit);
  el.input.blur(); // puts the keyboard away
  el.all.remove();
  el = null;
}

function stay() {
  clearTimeout(idle);
  idle = setTimeout(closeMusic, LEAVE_OPEN_MS);
}

// With the keyboard up, the window gets what's left above it.
function fit() {
  if (el && window.visualViewport) el.all.style.setProperty("--seen", `${Math.round(visualViewport.height)}px`);
}

// ---------- what's playing ----------

const clock = (ms) => `${Math.floor(ms / 60_000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

// Drawn again whenever the dashboard has heard from Spotify.
export function drawMusic() {
  if (!el) return;
  const t = app.words();
  const { item, playing, device } = app.song() || {};
  el.title.textContent = item ? item.title : t.spNothing;
  el.artist.textContent = item ? item.artist : t.mwPick;
  if (el.art.dataset.src !== ((item && item.image) || "")) {
    el.art.dataset.src = (item && item.image) || "";
    el.art.replaceChildren(item && item.image ? h("img", { src: item.image, alt: "" }) : "♫");
  }
  el.play.replaceChildren(svg(playing ? PAUSE : PLAY));
  el.app.href = (item && item.url) || "https://open.spotify.com";
  const volume = device ? device.volume : null;
  el.sound.hidden = volume == null;
  if (volume != null && !turning) el.volume.value = volume;
  drawSpeakers();
  tickMusic();
}

export function tickMusic() {
  if (!el) return;
  const { item, elapsed = 0 } = app.song() || {};
  const length = (item && item.duration) || 0;
  const at = Math.min(elapsed, length);
  el.fill.style.width = length ? `${(at / length) * 100}%` : "0";
  el.gone.textContent = length ? clock(at) : "";
  el.length.textContent = length ? clock(length) : "";
}

async function setVolume() {
  try {
    await app.api("/api/spotify/volume", { method: "POST", body: JSON.stringify({ percent: Number(el.volume.value) }) });
  } catch (err) {
    say(wrong(err));
  }
  turning = false;
  app.reload(600);
}

// ---------- speakers ----------

async function loadChoices() {
  try {
    choices = await app.api("/api/spotify/choices");
  } catch (err) {
    choices = { ...choices, devices: [] };
    say(wrong(err));
  }
  if (!el) return;
  drawSpeakers();
  if (!found) drawList();
}

function drawSpeakers() {
  const t = app.words();
  const { device } = app.song() || {};
  const here = (d) => (device && device.name ? d.name === device.name : d.active);
  el.speakers.classList.toggle("asking", !!wanted);
  el.speakers.replaceChildren(...choices.devices.map((d) => h("button", {
    type: "button", class: `mw-speaker${here(d) ? " on" : ""}`, "aria-pressed": String(!!here(d)), onclick: () => useSpeaker(d),
  }, d.name)), ...(choices.devices.length ? [] : [h("span", { class: "mw-none" }, t.mwNoSpeakers), h("button", { type: "button", class: "mw-speaker", onclick: loadChoices }, t.mwLookAgain)]));
}

async function useSpeaker(d) {
  if (wanted) { start(wanted, d.id); return; }
  say("");
  try {
    await app.api("/api/spotify/speaker", { method: "POST", body: JSON.stringify({ speaker: d.id }) });
    choices.devices = choices.devices.map((other) => ({ ...other, active: other.id === d.id }));
    app.moved(d.name);
  } catch (err) {
    say(wrong(err));
  }
  app.reload(900);
}

// ---------- finding something and starting it ----------

function say(text) {
  if (!el) return;
  el.message.textContent = text;
  el.message.hidden = !text;
}

function wrong(err) {
  const t = app.words();
  return t.mwWrong[err.code] || t.mwWrong.other;
}

async function search(text, starting = false) {
  const query = text.trim();
  const turn = ++asked;
  clearTimeout(typing);
  say(starting ? app.words().mwStarting : "");
  if (query.length < 2) { found = null; drawList(); return null; }
  try {
    const answer = await app.api(`/api/spotify/search?q=${encodeURIComponent(query)}`);
    if (turn !== asked || !el) return null;
    found = { query, ...answer };
    more = new Set();
    drawList();
    el.list.scrollTop = 0;
    if (!answer.best) say(app.words().mwNothing(query));
    return answer;
  } catch (err) {
    if (turn === asked) say(wrong(err));
    return null;
  }
}

// Search, and play the best of what's found at once; the rest stays on the screen.
async function playSearch(text, kind) {
  if (!text.trim()) return;
  el.input.blur();
  const answer = await search(text, true);
  if (!answer || !el) return;
  const what = (kind && answer.found[kind][0]) || answer.best;
  if (what) start(what);
}

async function start(what, speaker = "") {
  const t = app.words();
  wanted = null;
  going = what.uri;
  say(t.mwStarting);
  drawList();
  try {
    const { speaker: on } = await app.api("/api/spotify/start", { method: "POST", body: JSON.stringify({ what, speaker }) });
    choices.recent = [what, ...choices.recent.filter((other) => other.uri !== what.uri)];
    say("");
    app.started(what, on);
  } catch (err) {
    going = "";
    if (err.code === "pick_speaker" || err.code === "no_device") {
      wanted = what; // a tap on a speaker starts it
      say(wrong(err));
      await loadChoices();
      if (el) say(choices.devices.length ? t.mwWrong.pick_speaker : t.mwWrong.no_device);
    } else say(wrong(err));
  }
  if (el) { drawSpeakers(); drawList(); }
}

function row(what) {
  const t = app.words();
  return h("button", { type: "button", class: `mw-row${what.uri === going ? " on" : ""}`, onclick: () => { el.input.blur(); start(what); } },
    h("span", { class: `mw-pic ${what.kind}` }, what.image ? h("img", { src: what.image, alt: "", loading: "lazy" }) : "♫"),
    h("span", { class: "mw-what" }, h("b", {}, what.title), h("small", {}, [t.mwKind[what.kind], what.by].filter(Boolean).join(" · "))),
    svg(PLAY));
}

function drawList() {
  const t = app.words();
  if (found) {
    const first = found.best && found.best.kind;
    const kinds = [...ORDER].sort((a, b) => (b === first) - (a === first));
    el.list.replaceChildren(...kinds.filter((kind) => found.found[kind].length).map((kind) => {
      const all = found.found[kind];
      const shown = more.has(kind) ? all : all.slice(0, FIRST_SHOWN);
      return h("section", {}, h("h3", {}, t.mwKinds[kind]), h("div", { class: "mw-rows" }, shown.map(row)),
        shown.length < all.length && h("button", { type: "button", class: "mw-more", onclick: () => { more.add(kind); drawList(); } }, t.mwMore));
    }));
    return;
  }
  const today = new Date();
  const picks = PICKS.filter((pick) => !pick.when || pick.when(today.getMonth() + 1, today.getDate())).slice(0, PICKS_SHOWN);
  const hint = app.hint();
  el.list.replaceChildren(
    h("section", {}, h("div", { class: "mw-picks" }, picks.map((pick) => h("button", { type: "button", class: "mw-tile", style: { background: pick.color }, onclick: () => {
      el.input.value = pick.search;
      playSearch(pick.search, "playlist");
    } }, h("b", {}, t.mwPicks[pick.id]), h("span", { "aria-hidden": "true" }, pick.icon))))),
    ...(choices.recent.length ? [h("section", {}, h("h3", {}, t.mwRecent), h("div", { class: "mw-rows" }, choices.recent.slice(0, 8).map(row)))] : []),
    ...(hint ? [h("p", { class: "mw-hint" }, hint)] : []));
}
