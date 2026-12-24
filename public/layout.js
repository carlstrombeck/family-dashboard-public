// Where the tiles are: in which column, in what order, how big, folded to one row, or put away.
//
// Until somebody arranges them the tiles arrange themselves: spread over the columns so that as much as
// possible is in view, and when it gets tight the least important ones fold to one row that says the
// essentials. What people change is saved per kind of screen (wide, medium, narrow), so the kitchen screen
// follows what's arranged on a laptop. Tap a tile's name to fold or open it, hold it (or drag it with a
// mouse) to move it; "Arrange" also has heights, column widths, hiding, and the way back.
//
// A layout: { columns: [["calendar", "plan"], ["list:abc"], …], or left out while they arrange themselves,
//             count: number of columns while they do, widths: [0.4, 0.35, 0.25],
//             tiles: { trips: { min: true, hidden: true, h: 0.3 } }, days: days in the agenda }
// min true is folded and false always open; h is the height as a share of the screen's.
//
// On a medium screen (a tablet upright) the first column lies across the top and the other two below it.

import { h } from "./dom.js";

const GAP = 16; // --gap in styles.css
const EDGE = 8; // the columns' padding, room for the tiles' shadows (styles.css)
const FOLDED = 54; // a folded tile: one row
const HOLD_MS = 400; // press and hold to pick a tile up; a mouse just drags
const SLOP = 8; // px: a shaky finger, not a drag
const MIN_HEIGHT = 92; // made lower than this, a tile folds
const MIN_WIDTH = 220;
const MAX_COLUMNS = 5;
const DEFAULT_DAYS = 3;
const MAX_DAYS = 7;
const STEADY = 48; // px to spare before a tile that folded for lack of room opens again
const SETTLE_MS = 8000; // while everything loads, tiles go where they were last time
const CALM_MS = 6000; // nothing rearranges itself under somebody's fingers
const GLIDE = { duration: 260, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)" };
const LAYOUTS = "fd:layout";
const PLACES = "fd:places";

const isNarrow = matchMedia("(max-width: 640px)");
const isMedium = matchMedia("(max-width: 1000px), (max-width: 1100px) and (orientation: portrait)");
const noMotion = matchMedia("(prefers-reduced-motion: reduce)");
const screenKind = () => (isNarrow.matches ? "narrow" : isMedium.matches ? "medium" : "wide");

const tiles = new Map(); // id -> tile, see addTile
const opened = new Set(); // folded tiles somebody has opened for now
let app; // what app.js gives setUpTiles
let board;
let bar; // the controls while arranging
let layouts = {}; // kind of screen -> layout
let places = []; // ids per column, as on screen
let tight = new Set(); // folded for lack of room
let arranging = false;
let held = null; // the tile being moved or resized
let settled = false;
let touchedAt = 0;

const remember = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode */ } };
const recall = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };

const layout = () => layouts[screenKind()] || {};
const settings = (id) => (layout().tiles || {})[id] || {};
const sum = (numbers) => numbers.reduce((a, b) => a + b, 0);
const clamp = (value, low, high) => Math.min(Math.max(value, low), Math.max(low, high));
const columnEls = () => [...board.querySelectorAll(":scope > .column")];
const byOrder = (a, b) => a.order - b.order;
const isShown = (tile) => !tile.el.hidden && !settings(tile.id).hidden && !(tile.away && tile.away());

function isFolded(tile) {
  if (arranging && screenKind() === "narrow") return true; // just names to drag up and down
  if (opened.has(tile.id)) return false;
  return settings(tile.id).min ?? (tight.has(tile.id) || !!(tile.rests && tile.rests()));
}

export const isArranging = () => arranging || !!held;
export const agendaDays = () => layout().days || DEFAULT_DAYS;

// ---------- tiles come and go ----------

// options: name() for the tray, summary() for the folded row, order from the top, and if it applies
//   home(columns, medium)  the column it would rather be in
//   gives      folds when it's tight, 1 first; without it, never
//   rests()    folded unless somebody opens it
//   least      px it can shrink to, scrolling inside; without it, it keeps its height
//   most(h)    a height that will do, out of h
//   weight()   how wide it wants its column; 1 is normal
//   fills()    takes all the room there is
//   away()     somewhere else for now (Spotify in the header)
//   onTop      comes and goes, and when it comes it's what matters (timers)
//   extra()    more controls while arranging
export function addTile(id, el, options) {
  const { words: t } = app;
  const head = options.head || el.querySelector(":scope > .panel-head");
  const tile = { id, el, head, body: el.querySelector(":scope > .panel-body"), toggle: head.querySelector(".tile-name"),
    line: head.querySelector(".tile-summary"), ...options };
  tiles.set(id, tile);
  el.classList.add("tile");
  el.dataset.tile = id;

  tile.foldButton = h("button", { type: "button", onclick: () => setFold(tile, !isFolded(tile)) });
  tile.tools = h("div", { class: "tile-tools" },
    h("div", { class: "tile-extra" }),
    tile.foldButton,
    h("button", { type: "button", "aria-label": t().hideTile, onclick: () => hide(tile) }, "✕"));
  el.append(tile.tools, h("div", { class: "tile-size", onpointerdown: (event) => resizeTile(tile, event) }));

  head.addEventListener("click", (event) => {
    if (arranging) return;
    const control = event.target.closest("button, a, input");
    if (control ? control === tile.toggle : el.classList.contains("folded")) toggleTile(tile);
  });
  el.addEventListener("pointerdown", (event) => {
    if (held || event.button || (tile.away && tile.away())) return;
    if (arranging) {
      if (event.target.closest(".tile-tools, .tile-size")) return;
      if (screenKind() === "narrow") hold(tile, event); // a swipe scrolls the page
      else pickUp(tile, event);
    } else if (head.contains(event.target)) {
      const control = event.target.closest("button, a, input");
      if (!control || control === tile.toggle) hold(tile, event);
    }
  });
  head.addEventListener("touchmove", stayPut, { passive: false });
  el.addEventListener("contextmenu", (event) => {
    if (held || (event.pointerType === "touch" && (arranging || head.contains(event.target)))) event.preventDefault();
  });
  if (tile.body) tile.body.addEventListener("scroll", () => fade(tile.body), { passive: true });
  return tile;
}

export function removeTile(id) {
  const tile = tiles.get(id);
  if (!tile) return;
  if (held && held.tile === tile) held.cancel();
  tiles.delete(id);
  tile.el.remove();
}

export function setUpTiles(options) {
  app = options;
  board = options.board;
  layouts = recall(LAYOUTS) || {};
  const last = recall(PLACES);
  if (last && last.kind === screenKind()) {
    places = last.places;
    tight = new Set(last.tight);
  }
  bar = h("div", { class: "arrange-bar", hidden: true });
  options.header.append(bar);

  for (const query of [isNarrow, isMedium]) {
    query.addEventListener("change", () => { places = []; tight.clear(); opened.clear(); app.onDays(); arrange({ asked: true }); });
  }
  let size = "";
  new ResizeObserver(([entry]) => {
    const { width, height } = entry.contentRect;
    const now = screenKind() === "narrow" ? `${width}` : `${width}x${height}`;
    if (now === size) return;
    size = now;
    arrangeSoon();
  }).observe(board);
  board.addEventListener("focusout", () => setTimeout(arrangeSoon));
  document.addEventListener("pointerdown", () => { touchedAt = Date.now(); }, { capture: true, passive: true });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (held) held.cancel();
    else if (arranging) stopArranging();
  });
  setTimeout(() => { settled = true; arrangeSoon(); }, SETTLE_MS);
}

// What's saved on the server, for every kind of screen.
export function useLayouts(saved) {
  if (arranging || held || JSON.stringify(saved) === JSON.stringify(layouts)) return;
  layouts = saved;
  remember(LAYOUTS, layouts);
  app.onDays();
  arrange({ animate: true, asked: true });
}

// Nobody has touched the screen for a while: back to how it rests.
export function rest() {
  if (!board || held) return;
  if (typing()) document.activeElement.blur(); // a forgotten cursor would keep everything where it is
  if (arranging) stopArranging();
  if (!opened.size) return;
  opened.clear();
  arrange({ animate: true, asked: true });
}

// ---------- changing and saving a layout ----------

function save(next) {
  const kind = screenKind();
  if (next.tiles) {
    next.tiles = Object.fromEntries(Object.entries(next.tiles).filter(([, own]) => Object.keys(own).length));
    if (!Object.keys(next.tiles).length) delete next.tiles;
  }
  layouts = { ...layouts, [kind]: next };
  if (!Object.keys(next).length) delete layouts[kind];
  remember(LAYOUTS, layouts);
  app.save(kind, layouts[kind] || null);
  arrange({ animate: true, asked: true });
}

function change(edit) {
  const next = structuredClone(layout());
  edit(next);
  save(next);
}

function set(id, values) {
  change((next) => {
    const own = { ...(next.tiles || {})[id], ...values };
    for (const [key, value] of Object.entries(own)) if (value === undefined) delete own[key];
    next.tiles = { ...next.tiles, [id]: own };
  });
}

// A tap on the name. Folding is remembered. A tile that is folded because that's how it rests (dinner, an empty
// list) or for lack of room opens for now, and folds again by itself when nobody has touched it for a while.
function toggleTile(tile) {
  if (!isFolded(tile)) {
    if (opened.delete(tile.id)) arrange({ animate: true, asked: true });
    else set(tile.id, { min: true });
    return;
  }
  opened.add(tile.id);
  if (settings(tile.id).min) set(tile.id, { min: undefined });
  else arrange({ animate: true, asked: true });
}

export function openTile(id) {
  const tile = tiles.get(id);
  if (tile && isFolded(tile)) toggleTile(tile);
}

// While arranging, folded or open is a decision either way.
function setFold(tile, folded) {
  opened.delete(tile.id);
  set(tile.id, { min: folded, ...(folded ? { h: undefined } : {}) });
}

function hide(tile) {
  set(tile.id, { hidden: true });
}

export function setAgendaDays(days) {
  change((next) => {
    if (days === DEFAULT_DAYS) delete next.days;
    else next.days = clamp(days, 1, MAX_DAYS);
  });
  app.onDays();
}

// For spoken commands: hide, fold or show a tile. Returns how to undo it.
export function tileCommand(id, what) {
  const { hidden, min } = settings(id);
  opened.delete(id);
  set(id, what === "hide" ? { hidden: true } : { hidden: undefined, min: what === "fold" ? true : min && undefined });
  if (what === "show") openTile(id);
  return () => { opened.delete(id); set(id, { hidden, min }); };
}

export const tileName = (id) => (tiles.has(id) ? tiles.get(id).name() : "");

// The columns as they are on screen, with the tiles that aren't showing left where they were.
function columnsNow() {
  const saved = layout().columns;
  const columns = (saved || places).map((ids) => [...ids]);
  while (columns.length < places.length) columns.push([]);
  const known = new Set(columns.flat());
  places.forEach((ids, c) => ids.forEach((id) => { if (!known.has(id)) columns[c].push(id); }));
  return columns;
}

// ---------- arranging themselves ----------

const typing = () => {
  const active = document.activeElement;
  return !!active && board.contains(active) && active.matches("input, textarea");
};

function columnCount(kind) {
  if (kind === "narrow") return 1;
  if (kind === "medium") return 3;
  const { columns, count } = layout();
  return columns ? columns.length : count || (innerWidth >= 2300 ? 4 : 3);
}

// How tall a tile is with everything in it showing.
function fullHeight(tile) {
  const { el, body } = tile;
  if (tile.fills && tile.fills()) return 520;
  if (!el.classList.contains("folded") && !el.classList.contains("sized")) {
    return body ? el.offsetHeight - body.clientHeight + body.scrollHeight : el.offsetHeight;
  }
  // Folded or resized: open it out of sight and measure.
  const { height, width } = el.style;
  const scrolled = body ? body.scrollTop : 0;
  const folded = el.classList.contains("folded");
  el.style.width = `${el.offsetWidth || columnEls()[0].clientWidth}px`;
  el.style.height = "";
  el.classList.remove("folded");
  el.classList.add("measuring");
  const full = el.offsetHeight;
  el.classList.remove("measuring");
  el.classList.toggle("folded", folded);
  Object.assign(el.style, { height, width });
  if (body) body.scrollTop = scrolled;
  return full;
}

// Room per column. Upright, what the top row leaves is shared by the two below it.
function rooms(columns, sizes, kind, height) {
  if (kind === "narrow") return columns.map(() => Infinity);
  if (kind === "wide") return columns.map(() => height);
  const top = columns[0].length ? Math.min(load(columns[0], sizes), 0.55 * height) : -GAP;
  return columns.map((_, c) => (c ? height - top - GAP : top));
}

const load = (ids, sizes) => sum(ids.map((id) => sizes.get(id) + GAP)) - GAP;

// Put the tiles where they belong according to `columns`, and any others where there's most room.
function fill(columns, count, shown, sizes) {
  const left = new Map(shown.map((tile) => [tile.id, tile]));
  const result = Array.from({ length: count }, () => []);
  columns.forEach((ids, c) => ids.forEach((id) => { if (left.delete(id)) result[Math.min(c, count - 1)].push(id); }));
  for (const tile of left.values()) {
    const first = screenKind() === "medium" && tile.id !== "calendar" ? 1 : 0;
    const loads = result.map((ids, c) => (c < first ? Infinity : load(ids, sizes)));
    result[tile.id === "calendar" ? 0 : loads.indexOf(Math.min(...loads))][tile.onTop ? "unshift" : "push"](tile.id);
  }
  return result;
}

// Spread the tiles: nothing off the screen if it can be helped, as little as possible that has to be scrolled to
// inside a tile, columns about as full as each other, tiles in the column they prefer, and not moving about for
// the sake of a few pixels.
function spread(shown, count, sizes, kind, height) {
  if (count === 1) return [shown.map((tile) => tile.id)];
  const now = new Map(places.length === count ? places.flatMap((ids, c) => ids.map((id) => [id, c])) : []);
  const first = kind === "medium" ? 1 : 0; // only the calendar goes across the top
  const asColumns = (where) => {
    const columns = Array.from({ length: count }, () => []);
    shown.forEach((tile, i) => columns[where[i]].push(tile.id));
    return columns;
  };
  const cost = (where) => {
    const columns = asColumns(where);
    const room = rooms(columns, sizes, kind, height);
    const loads = columns.map((ids) => load(ids, sizes));
    const least = columns.map((ids) => sum(ids.map((id) => Math.min(sizes.get(id), tiles.get(id).least || Infinity) + GAP)) - GAP);
    const below = loads.slice(first);
    const mean = sum(below) / below.length;
    let fee = 0;
    shown.forEach((tile, i) => {
      if (tile.id === "calendar" ? where[i] !== 0 : where[i] < first) fee += 1e6;
      const home = tile.home ? tile.home(count, kind === "medium") : null;
      if (home !== null && home !== where[i]) fee += 90;
      if (now.has(tile.id) && now.get(tile.id) !== where[i]) fee += 60;
    });
    const over = (px) => sum(px.map((of, c) => Math.max(0, of - room[c])));
    return fee + 40 * over(least) + 8 * over(loads) + 0.4 * sum(below.map((px) => Math.abs(px - mean)));
  };
  const improve = (where) => { // move one tile, or swap two, for as long as it helps
    let best = cost(where);
    for (let again = true; again;) {
      again = false;
      const consider = (next) => {
        const c = cost(next);
        if (c < best - 0.5) { best = c; where = next; again = true; }
      };
      for (let i = 0; i < shown.length; i++) {
        for (let c = 0; c < count; c++) if (c !== where[i]) consider(where.with(i, c));
        for (let j = i + 1; j < shown.length; j++) if (where[i] !== where[j]) consider(where.with(i, where[j]).with(j, where[i]));
      }
    }
    return [best, where];
  };
  const start = (of) => shown.map((tile) => clamp(of(tile) ?? first, 0, count - 1));
  const tries = [
    improve(start((tile) => now.get(tile.id) ?? (tile.home && tile.home(count, kind === "medium")))),
    improve(start((tile) => tile.home && tile.home(count, kind === "medium"))),
  ];
  return asColumns(tries.sort((a, b) => a[0] - b[0])[0][1]);
}

let queued = 0;
export function arrangeSoon() {
  if (queued || !board) return;
  queued = requestAnimationFrame(() => { queued = 0; arrange({ animate: settled }); });
}

let later, faded;
// asked: somebody did something, so it happens now; otherwise it waits until nobody's touching the screen.
export function arrange({ animate = false, asked = false, again = false } = {}) {
  if (!board || held || typing()) return;
  const kind = screenKind();
  const count = columnCount(kind);
  const height = board.clientHeight;
  const shown = [...tiles.values()].filter(isShown).sort(byOrder);
  const saved = layout().columns;
  const recent = Date.now() - touchedAt < CALM_MS;
  const keep = arranging || opened.size > 0 || !settled || (!asked && recent);
  clearTimeout(later);
  if (!asked && recent && settled) later = setTimeout(arrangeSoon, CALM_MS);
  for (const { el } of shown) { // new ones need to be somewhere to be measured
    if (!el.parentElement || !el.parentElement.classList.contains("column")) columnEls().at(-1).append(el);
  }

  const full = new Map(shown.map((tile) => [tile.id, fullHeight(tile)]));
  const size = (tile) => {
    if (isFolded(tile)) return FOLDED;
    const own = settings(tile.id).h;
    return own && kind !== "narrow" ? own * height : Math.min(full.get(tile.id), tile.most ? tile.most(height) : Infinity);
  };
  let columns;
  if (keep) {
    const given = saved || (places.length === count ? places : null);
    const sizes = new Map(shown.map((tile) => [tile.id, size(tile)]));
    columns = given ? fill(given, count, shown, sizes) : spread(shown, count, sizes, kind, height);
  } else {
    const were = tight;
    tight = new Set();
    const sizes = new Map(shown.map((tile) => [tile.id, size(tile) + (were.has(tile.id) ? STEADY : 0)]));
    const place = () => (saved ? fill(saved, count, shown, sizes) : spread(shown, count, sizes, kind, height));
    columns = place();
    // Too much to show it all: fold what gives way first, in the columns that are too full.
    const giving = kind === "narrow" ? [] : shown.filter((tile) => tile.gives && !isFolded(tile)
      && settings(tile.id).min === undefined && !settings(tile.id).h).sort((a, b) => a.gives - b.gives);
    for (;;) {
      const room = rooms(columns, sizes, kind, height);
      const over = columns.map((ids, c) => load(ids, sizes) > room[c] + 4);
      const next = over.includes(true) && giving.find((tile) => !saved || over[columns.findIndex((ids) => ids.includes(tile.id))]);
      if (!next) break;
      giving.splice(giving.indexOf(next), 1);
      tight.add(next.id);
      sizes.set(next.id, FOLDED);
      columns = place();
    }
  }

  const draw = () => {
    put(columns);
    for (const tile of tiles.values()) dress(tile, kind, height, full.get(tile.id));
    shape(kind, columns);
    places = columns;
    // A tile that went to a narrower column can be taller there than where it was measured: then once more.
    if (!keep && !again && shown.some((tile) => !isFolded(tile) && fullHeight(tile) > full.get(tile.id) + 4)) {
      arrange({ asked: true, again: true });
    }
  };
  if (animate) glide(draw); else draw();
  if (settled) remember(PLACES, { kind, places, tight: [...tight] });
  if (arranging) drawControls(kind);
  fadeAll();
  clearTimeout(faded);
  if (animate) faded = setTimeout(fadeAll, GLIDE.duration + 40); // tiles on their way count as overflow
}

// ---------- drawing ----------

function insert(parent, el, before) {
  if (parent.moveBefore && el.isConnected) parent.moveBefore(el, before); // keeps scroll positions and focus
  else parent.insertBefore(el, before);
}

function put(columns) {
  while (columnEls().length < columns.length) board.append(h("div", { class: "column" }));
  const els = columnEls();
  columns.forEach((ids, c) => ids.forEach((id, i) => {
    const { el, body } = tiles.get(id);
    const there = els[c].children[i] || null;
    if (there === el) return;
    const scrolled = body ? body.scrollTop : 0;
    insert(els[c], el, there);
    if (body) body.scrollTop = scrolled;
  }));
  for (const extra of els.slice(columns.length)) {
    els[0].append(...extra.children); // tiles that aren't showing
    extra.remove();
  }
}

function dress(tile, kind, height, full) {
  const { el, toggle, line, foldButton } = tile;
  const t = app.words();
  const own = settings(tile.id);
  const folded = isFolded(tile);
  const sized = !folded && !!own.h && kind !== "narrow";
  el.classList.toggle("put-away", !!own.hidden);
  if (!isShown(tile)) {
    el.classList.remove("folded", "sized", "fills");
    el.style.height = "";
    return;
  }
  el.classList.toggle("folded", folded);
  el.classList.toggle("sized", sized);
  el.classList.toggle("shrinks", !!tile.least && !(opened.has(tile.id) && full < 0.6 * height)); // opened to be read
  el.classList.toggle("fills", !folded && !sized && !!(tile.fills && tile.fills()));
  el.style.height = sized ? `${Math.round(own.h * height)}px` : "";
  if (tile.least) el.style.setProperty("--least", `${Math.min(tile.least, full)}px`);
  toggle.setAttribute("aria-expanded", String(!folded));
  if (line && folded) line.replaceChildren(...[tile.summary()].flat().filter(Boolean));
  foldButton.textContent = folded ? "+" : "–";
  foldButton.setAttribute("aria-label", folded ? t.openTile : t.foldTile);
}

// Column widths, and upright the two rows.
function shape(kind, columns) {
  const els = columnEls();
  const inUse = columns.map((ids) => arranging || !settled || ids.length > 0);
  els.forEach((el, c) => { el.hidden = !inUse[c]; });
  board.dataset.kind = kind;
  const weight = (ids) => Math.max(1, ...ids.map((id) => { const { weight: w } = tiles.get(id); return w ? w() : 1; }));
  const own = layout().widths;
  const widths = own && own.length === columns.length ? own.map((w) => w * 100) : columns.map(weight);
  const first = kind === "medium" ? 1 : 0;
  board.style.gridTemplateColumns = kind === "narrow" ? ""
    : widths.filter((_, c) => c >= first && inUse[c]).map((w) => `minmax(0, ${w.toFixed(2)}fr)`).join(" ");
  const fills = columns[0].some((id) => { const { fills: f } = tiles.get(id); return f && f(); });
  board.style.gridTemplateRows = kind !== "medium" ? "" : !inUse[0] ? "minmax(0, 1fr)"
    : fills ? "minmax(0, 1fr) minmax(0, 1fr)" : "fit-content(55%) minmax(0, 1fr)";
}

// More below than fits: let it fade out rather than cut a row in half.
function fade(el) {
  el.classList.toggle("more", el.scrollHeight - el.clientHeight - el.scrollTop > 6);
}

function fadeAll() {
  for (const el of board.querySelectorAll(":scope > .column, :scope > .column > .tile > .panel-body")) fade(el);
}

// Let the tiles glide to where `draw` puts them.
function glide(draw, except = null) {
  if (noMotion.matches || !Element.prototype.animate) { draw(); return; }
  const els = [...tiles.values()].map((tile) => tile.el).filter((el) => el !== except);
  const before = els.map((el) => el.getBoundingClientRect());
  draw();
  els.forEach((el, i) => {
    const from = before[i];
    const to = el.getBoundingClientRect();
    if (!to.width) return;
    if (!from.width) { el.animate([{ opacity: 0, transform: "scale(0.96)" }, { opacity: 1, transform: "none" }], GLIDE); return; }
    const x = from.left - to.left;
    const y = from.top - to.top;
    if (Math.abs(x) > 1 || Math.abs(y) > 1) el.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], GLIDE);
  });
}

// ---------- moving a tile ----------

// The click that ends a drag isn't a tap.
function swallowClick() {
  const stop = (event) => { event.stopPropagation(); event.preventDefault(); };
  document.addEventListener("click", stop, { capture: true, once: true });
  setTimeout(() => document.removeEventListener("click", stop, { capture: true }), 350);
}

function follow(pointerId, { move, end }) {
  const mine = (fn) => (event) => { if (event.pointerId === pointerId) fn(event); };
  const on = { pointermove: mine(move), pointerup: mine((event) => { off(); end(event); }), pointercancel: mine((event) => { off(); end(event); }) };
  const off = () => { for (const [type, fn] of Object.entries(on)) document.removeEventListener(type, fn); };
  for (const [type, fn] of Object.entries(on)) document.addEventListener(type, fn);
  return off;
}

// Once a tile is held, the finger moves it and doesn't scroll. That can only be stopped in touchmove, by a listener
// that was there when the touch began: on the tiles' heads, and on the whole board while arranging.
function stayPut(event) {
  if (held && event.cancelable) event.preventDefault();
}

// Pressed: a mouse that drags picks the tile up, and so does a finger that stays.
function hold(tile, down) {
  const mouse = down.pointerType === "mouse";
  let at = down;
  let timer;
  const start = () => {
    clearTimeout(timer);
    off();
    if (!mouse) startArranging();
    pickUp(tile, at);
  };
  const off = follow(down.pointerId, {
    move: (event) => {
      at = event;
      if (Math.hypot(event.clientX - down.clientX, event.clientY - down.clientY) < SLOP) return;
      if (mouse) start();
      else { clearTimeout(timer); off(); }
    },
    end: () => clearTimeout(timer),
  });
  if (!mouse) timer = setTimeout(start, HOLD_MS);
}

const nextShown = (el) => {
  for (let next = el.nextElementSibling; next; next = next.nextElementSibling) {
    if (next.dataset.tile && next.offsetHeight && !next.classList.contains("lifted")) return next;
  }
  return null;
};

function pickUp(tile, down) {
  const { el } = tile;
  const narrow = screenKind() === "narrow";
  for (const running of el.getAnimations()) running.cancel();
  const box = el.getBoundingClientRect();
  const height = Math.min(box.height, 0.5 * innerHeight);
  const grab = { x: clamp(down.clientX - box.left, 0, box.width), y: clamp(down.clientY - box.top, 0, height - 6) };
  const home = { column: el.parentElement, next: nextShown(el) };
  const gap = h("div", { class: "tile-gap", style: { height: `${Math.min(height, 240)}px` } });
  insert(home.column, gap, el);
  el.classList.add("lifted");
  Object.assign(el.style, { width: `${box.width}px`, height: `${height}px` });
  document.body.classList.add("holding");
  let at = down;

  const aim = () => {
    el.style.left = `${at.clientX - grab.x}px`;
    el.style.top = `${at.clientY - grab.y}px`;
    // The column under the finger, or the nearest one, and there the first tile whose middle is below the finger.
    const [column] = columnEls().filter((c) => !c.hidden).map((c) => {
      const r = c.getBoundingClientRect();
      return [c, Math.max(r.left - at.clientX, 0, at.clientX - r.right) + Math.max(r.top - at.clientY, 0, at.clientY - r.bottom)];
    }).sort((a, b) => a[1] - b[1])[0];
    const top = column.getBoundingClientRect().top - column.scrollTop;
    const next = [...column.children].find((other) => other.dataset.tile && other !== el && other.offsetHeight
      && at.clientY < top + other.offsetTop + other.offsetHeight / 2) || null;
    if (gap.parentElement === column && nextShown(gap) === next) return;
    glide(() => column.insertBefore(gap, next), el);
  };
  // Near the edge of a page or column that scrolls, scroll it.
  const scroll = setInterval(() => {
    const scroller = narrow ? document.scrollingElement : gap.parentElement;
    const r = narrow ? { top: 0, bottom: innerHeight } : scroller.getBoundingClientRect();
    const step = at.clientY < r.top + 60 ? -9 : at.clientY > r.bottom - 60 ? 9 : 0;
    if (!step) return;
    scroller.scrollTop += step;
    aim();
  }, 16);

  const letGo = (cancelled) => {
    clearInterval(scroll);
    off();
    const from = el.getBoundingClientRect();
    const column = cancelled ? home.column : gap.parentElement;
    const next = cancelled ? home.next : nextShown(gap);
    column.insertBefore(el, next);
    gap.remove();
    el.classList.remove("lifted");
    Object.assign(el.style, { left: "", top: "", width: "", height: "" });
    document.body.classList.remove("holding");
    held = null;
    swallowClick();
    if (column === home.column && next === home.next) {
      arrange({ asked: true });
    } else {
      const c = columnEls().indexOf(column);
      change((layoutNow) => {
        const columns = columnsNow().map((ids) => ids.filter((id) => id !== tile.id));
        const place = next ? columns[c].indexOf(next.dataset.tile) : -1;
        columns[c].splice(place < 0 ? columns[c].length : place, 0, tile.id);
        if (layoutNow.widths && layoutNow.widths.length !== columns.length) delete layoutNow.widths;
        delete layoutNow.count;
        layoutNow.columns = columns;
      });
    }
    const to = el.getBoundingClientRect();
    if (!noMotion.matches && el.animate) {
      for (const running of el.getAnimations()) running.cancel();
      el.animate([{ transform: `translate(${from.left - to.left}px, ${from.top - to.top}px)`, zIndex: 6 },
        { transform: "none", zIndex: 6 }], GLIDE);
    }
  };
  const off = follow(down.pointerId, {
    move: (event) => { at = event; aim(); },
    end: (event) => letGo(event.type === "pointercancel"),
  });
  held = { tile, cancel: () => letGo(true) };
  aim();
}

// ---------- changing sizes ----------

let lastTap = { at: 0, on: null };
function doubleTap(on) {
  const twice = lastTap.on === on && Date.now() - lastTap.at < 400;
  lastTap = { at: twice ? 0 : Date.now(), on };
  return twice;
}

// Pull a tile's lower edge. Near its natural height it goes back to automatic, and pulled right up it folds.
function resizeTile(tile, down) {
  if (held || down.button) return;
  down.preventDefault();
  const { el } = tile;
  const full = board.clientHeight;
  const natural = fullHeight(tile);
  const from = el.offsetHeight;
  let px = from;
  let snapped = false;
  let moved = false;
  el.classList.add("resizing");
  const done = (cancelled) => {
    off();
    el.classList.remove("resizing", "snapped");
    held = null;
    if (cancelled) arrange({ asked: true });
    else if (!moved) { if (doubleTap(tile.id)) set(tile.id, { h: undefined }); }
    else if (px < MIN_HEIGHT) set(tile.id, { h: undefined, min: true });
    else set(tile.id, { h: snapped ? undefined : Math.round((px / full) * 1000) / 1000, min: settings(tile.id).min ? undefined : settings(tile.id).min });
  };
  const off = follow(down.pointerId, {
    move: (event) => {
      if (!moved && Math.abs(event.clientY - down.clientY) < 4) return;
      if (!moved) {
        moved = true;
        opened.delete(tile.id);
        el.classList.remove("folded", "fills");
        el.classList.add("sized");
      }
      px = clamp(from + event.clientY - down.clientY, FOLDED, full);
      snapped = Math.abs(px - natural) < 12;
      if (snapped) px = natural;
      el.classList.toggle("snapped", snapped);
      el.style.height = `${px}px`;
      if (tile.body) fade(tile.body);
    },
    end: (event) => done(event.type === "pointercancel"),
  });
  held = { tile, cancel: () => done(true) };
}

// Pull the line between two columns.
function resizeColumns(c, down, line) {
  if (held || down.button) return;
  down.preventDefault();
  const start = columnEls().map((el) => el.getBoundingClientRect().width - 2 * EDGE);
  const first = screenKind() === "medium" ? 1 : 0;
  let widths = start;
  let moved = false;
  const draw = () => {
    board.style.gridTemplateColumns = widths.slice(first).map((w) => `minmax(0, ${w.toFixed(1)}fr)`).join(" ");
    placeLines();
  };
  line.classList.add("pulling");
  const done = (cancelled) => {
    off();
    line.classList.remove("pulling");
    held = null;
    if (cancelled) arrange({ asked: true });
    else if (moved) change((next) => { const all = sum(widths); next.widths = widths.map((w) => Math.round((w / all) * 1000) / 1000); });
    else if (doubleTap(line)) change((next) => { delete next.widths; });
  };
  const off = follow(down.pointerId, {
    move: (event) => {
      const both = start[c] + start[c + 1];
      const left = clamp(start[c] + event.clientX - down.clientX, MIN_WIDTH, both - MIN_WIDTH);
      if (Math.abs(left - start[c]) > 3) moved = true;
      widths = start.with(c, left).with(c + 1, both - left);
      draw();
    },
    end: (event) => done(event.type === "pointercancel"),
  });
  held = { cancel: () => done(true) };
}

// ---------- arranging: heights, widths, hiding, and the way back ----------

export function startArranging() {
  if (arranging) return;
  arranging = true;
  document.body.classList.add("arranging");
  board.addEventListener("touchmove", stayPut, { passive: false });
  bar.hidden = false;
  arrange({ animate: true, asked: true });
}

export function stopArranging() {
  if (!arranging || held) return;
  arranging = false;
  document.body.classList.remove("arranging");
  board.removeEventListener("touchmove", stayPut);
  bar.hidden = true;
  for (const line of board.querySelectorAll(":scope > .column-line")) line.remove();
  arrange({ animate: true, asked: true });
}

function setColumns(count) {
  change((next) => {
    delete next.widths;
    if (!next.columns) { next.count = count; return; }
    while (next.columns.length < count) next.columns.push([]);
    while (next.columns.length > count) next.columns.at(-2).push(...next.columns.pop());
  });
}

function reset() {
  const kind = screenKind();
  const before = layouts[kind];
  opened.clear();
  places = [];
  save({});
  app.onDays();
  app.toast(app.words().layoutReset, before && { label: app.words().undo, run: () => {
    if (screenKind() !== kind) return;
    save(structuredClone(before));
    app.onDays();
  } });
}

export function stepper(label, value, low, high, choose) {
  const step = (by, text) => h("button", { type: "button", disabled: value + by < low || value + by > high,
    "aria-label": `${label} ${text}`, onclick: () => choose(value + by) }, text);
  return h("span", { class: "stepper" }, h("span", { class: "stepper-label" }, label), step(-1, "–"), h("b", {}, value), step(1, "+"));
}

function drawControls(kind) {
  const t = app.words();
  const all = [...tiles.values()].sort(byOrder);
  const hidden = all.filter((tile) => settings(tile.id).hidden);
  const elsewhere = all.filter((tile) => !settings(tile.id).hidden && !tile.el.hidden && tile.away && tile.away());
  bar.replaceChildren(
    h("div", { class: "bar-text" }, h("strong", {}, t.arrangeTitle), h("span", {}, kind === "narrow" ? t.arrangeHintNarrow : t.arrangeHint)),
    h("div", { class: "tray" },
      elsewhere.map((tile) => h("button", { type: "button", onclick: () => hide(tile) }, `✕ ${tile.name()}`)),
      hidden.length > 0 && h("span", { class: "tray-label" }, t.hiddenTiles),
      hidden.map((tile) => h("button", { type: "button", class: "add-back", onclick: () => set(tile.id, { hidden: undefined }) }, `+ ${tile.name()}`))),
    h("div", { class: "bar-actions" },
      kind === "wide" && stepper(t.columns, columnCount(kind), 1, MAX_COLUMNS, setColumns),
      h("button", { type: "button", class: "secondary", onclick: reset }, t.resetLayout),
      h("button", { type: "button", onclick: stopArranging }, t.done)));
  for (const tile of tiles.values()) if (tile.extra) tile.tools.firstElementChild.replaceChildren(...[tile.extra()].flat().filter(Boolean));

  for (const line of board.querySelectorAll(":scope > .column-line")) line.remove();
  if (kind === "narrow") return;
  columnEls().slice(0, -1).forEach((_, c) => {
    if (kind === "medium" && !c) return;
    const line = h("div", { class: "column-line", "data-column": c, onpointerdown: (event) => resizeColumns(c, event, line) });
    board.append(line);
  });
  placeLines();
}

function placeLines() {
  const box = board.getBoundingClientRect();
  const els = columnEls();
  for (const line of board.querySelectorAll(":scope > .column-line")) {
    const r = els[Number(line.dataset.column)].getBoundingClientRect();
    Object.assign(line.style, { left: `${r.right - EDGE + GAP / 2 - box.left}px`, top: `${r.top - box.top}px`, height: `${r.height}px` });
  }
}
