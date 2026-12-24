// At night a screen nobody has touched for a while turns into a dark clock, until someone taps it or talks
// to it. Kinder to a dark kitchen and to the screen, and it asks the server for next to nothing.

import { h } from "./dom.js";

const UNTOUCHED_MS = 10 * 60_000;
const MOVES_EVERY = 5; // minutes; the digits wander so they never burn in
const ASLEEP = "fd:asleep"; // the hours it went dark with, so it stays dark through a reload in the small hours

const panel = h("button", { type: "button", class: "night" });
let dark = false;
let changed = () => {};

export const isDark = () => dark;

// The hours from before a reload if the screen was dark then, else null.
export function wasDark() {
  try { return JSON.parse(sessionStorage.getItem(ASLEEP)); } catch { return null; }
}

export function setUpNight(onTap, onChange) {
  changed = onChange;
  panel.addEventListener("click", onTap);
  document.body.append(panel);
}

function isNight(hours, now) {
  if (!hours) return false;
  const [from, to] = hours;
  const hour = now.getHours();
  return from < to ? hour >= from && hour < to : hour >= from || hour < to;
}

function turn(on, hours) {
  if (on === dark) return;
  dark = on;
  panel.classList.toggle("on", on); // fades, and still catches the end of the tap that woke it
  for (const meta of document.querySelectorAll('meta[name="theme-color"]')) { // Safari's own bars
    meta.dataset.day ||= meta.content;
    meta.content = on ? "#000000" : meta.dataset.day;
  }
  try {
    if (on) sessionStorage.setItem(ASLEEP, JSON.stringify(hours));
    else sessionStorage.removeItem(ASLEEP);
  } catch { /* private mode */ }
  changed(on);
}

// Every second. `lines` gives the time, the date and what's first in the morning.
export function tickNight(now, hours, touchedAt, label, lines) {
  turn(isNight(hours, now) && now - touchedAt > UNTOUCHED_MS, hours);
  if (!dark) return;
  const [time, ...rest] = lines();
  const text = [time, ...rest].join("\n");
  if (panel.dataset.shows === text) return;
  panel.dataset.shows = text;
  panel.setAttribute("aria-label", label);
  panel.replaceChildren(h("span", { class: "night-time" }, time),
    ...rest.filter(Boolean).map((line) => h("span", { class: "night-line" }, line)));
  const step = Math.floor(now.getTime() / (MOVES_EVERY * 60_000));
  panel.style.setProperty("--x", `${((step * 7) % 11) - 5}vw`);
  panel.style.setProperty("--y", `${((step * 5) % 13) - 6}vh`);
}
