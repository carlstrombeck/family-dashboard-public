// "Our day": the day in pictures, for a child who can't read yet. Each picture is read out when it's tapped, and all of
// them in turn when the card opens. Also what to wear, from what it feels like outside while preschool is on.

import { h } from "./dom.js";

// ---------- what to wear ----------

const AT_PRESCHOOL = [8, 16];
const SNOW = [71, 73, 75, 77, 85, 86];
const RAIN = [61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99];
// Emoji where there is one that a child would call the same thing; the rest are drawn here.
const drawn = (shapes) => `<svg viewBox="0 0 64 64" aria-hidden="true">${shapes}</svg>`;
const HAT = drawn('<circle cx="32" cy="11" r="7.5" fill="#f3f6f8" stroke="#c4ced6" stroke-width="2"/><path d="M11 46C11 27 19 17 32 17s21 10 21 29z" fill="#e5484d"/>'
  + '<path d="M22 21c-3 7-4 15-4 25M32 17v29M42 21c3 7 4 15 4 25" fill="none" stroke="#c53a40" stroke-width="2.5"/><rect x="7" y="43" width="50" height="14" rx="7" fill="#f9dcdd"/>'
  + '<path d="M17 45v10M27 45v10M37 45v10M47 45v10" stroke="#e6b4b7" stroke-width="2.5" stroke-linecap="round"/>');
const RAINCOAT = drawn('<path d="M21 17 6 34l8 9 7-6v22h22V37l7 6 8-9-15-17z" fill="#f5c518"/><path d="M21 17C21 8 26 4 32 4s11 4 11 13l-11 7z" fill="#dda90c"/>'
  + '<path d="M25 17c0-5 3-7 7-7s7 2 7 7l-7 5z" fill="#fbeeb7"/><path d="M32 24v35" stroke="#b98c08" stroke-width="2.5"/>'
  + '<g fill="#8a6904"><circle cx="37" cy="32" r="2"/><circle cx="37" cy="41" r="2"/><circle cx="37" cy="50" r="2"/></g>');
const WELLIES = drawn('<g><path d="M7 10h15v28c0 5 9 4 9 12v6H7z" fill="#46a758"/><path d="M7 10h15v6H7z" fill="#2f7d40"/><path d="M6 52h26v3a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3z" fill="#28623a"/></g>'
  + '<g transform="translate(26 0)"><path d="M7 10h15v28c0 5 9 4 9 12v6H7z" fill="#52b765"/><path d="M7 10h15v6H7z" fill="#378c4a"/><path d="M6 52h26v3a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3z" fill="#28623a"/></g>');
const SNOWSUIT = drawn('<path d="M22 16 8 24 4 43l8 2 7-13v26h11V44h4v14h11V32l7 13 8-2-4-19-14-8z" fill="#3f8fd2"/><path d="M21 17C21 8 26 4 32 4s11 4 11 13l-11 6z" fill="#2d6ea8"/>'
  + '<path d="M25 16c0-5 3-7 7-7s7 2 7 7l-7 5z" fill="#cfe5f7"/><path d="M32 23v21" stroke="#f5c518" stroke-width="3" stroke-linecap="round"/><path d="M19 38h26" stroke="#2d6ea8" stroke-width="3"/>'
  + '<path d="M18 57h13v3H18zM33 57h13v3H33z" fill="#1f4c75"/>');
const WEAR = { overall: SNOWSUIT, wool: "🧦", rain: RAINCOAT, boots: WELLIES, under: "🧦", warm: "🧥", jacket: "🧥", jumper: "👕", cool: "🩳",
  hat: HAT, mittens: "🧤", sunhat: "👒", sunscreen: "🧴" };

// hours: the forecast for the day, an hour each: { time, code, temp, feels, rain (mm), rainChance, uv }.
export function clothes(hours, from = 0) {
  const hour = ({ time }) => Number(time.slice(11, 13));
  const out = hours.filter((x) => hour(x) >= Math.max(from, AT_PRESCHOOL[0]) && hour(x) <= AT_PRESCHOOL[1]);
  if (out.length < 2) return [];
  const feels = out.map((x) => x.feels ?? x.temp);
  const [low, high] = [Math.min(...feels), Math.max(...feels)];
  const snow = out.some((x) => SNOW.includes(x.code));
  const wet = !snow && (out.reduce((sum, x) => sum + (x.rain || 0), 0) >= 0.5
    || out.some((x) => RAIN.includes(x.code) && (x.rainChance ?? 0) >= 50));
  const on = [];
  if (wet) on.push("rain", "boots", low <= 9 && "under", low <= 6 && "hat", low <= 2 && "mittens");
  else if (snow || low <= 2) on.push("overall", low <= -8 && "wool", "hat", "mittens");
  else if (low <= 9) on.push("warm", "hat", low <= 4 && "mittens");
  else if (low <= 14) on.push("jacket");
  else on.push(high >= 22 ? "cool" : "jumper");
  if (Math.max(...out.map((x) => x.uv || 0)) >= 3) on.push(low > 9 && "sunhat", "sunscreen");
  return on.filter(Boolean);
}

export const clothesPictures = (ids) => ids.map((id) => WEAR[id]).slice(0, 4);

// ---------- pictures for what's in the calendar and on the table ----------

const EVENTS = [
  [/kalas|födelsedag|fyller/, "🎂"], [/simskol|simning|simhall|bada\b|badhus|äventyrsbad/, "🏊"], [/fotboll/, "⚽️"], [/innebandy|hockey|bandy/, "🏒"],
  [/gympa|gymnastik|bamse/, "🤸"], [/dans|balett/, "🩰"], [/tennis|padel/, "🎾"], [/skridsko/, "⛸️"], [/skidor|skidskol|slalom/, "⛷️"], [/pulka/, "🛷"],
  [/ridning|ridskol|ponny|häst/, "🐴"], [/tandläkar|tandvård/, "🦷"], [/barnmorsk|ultraljud|mvc/, "👶"], [/läkar|doktor|bvc|vaccin|vårdcentral|sjukhus/, "🩺"],
  [/frisör|klippa? /, "💇"], [/bio\b|film/, "🍿"], [/teater|cirkus/, "🎪"], [/musik|konsert|sång|kör\b/, "🎵"], [/bibliotek|bokbuss|saga|sagostund/, "📚"],
  [/skansen|zoo|djurpark|kolmården|bondgård/, "🦁"], [/lekpark|lekplats|lekland/, "🛝"], [/lekdejt|leka|kompis/, "🧸"], [/utflykt|picknick|skog/, "🌳"],
  [/strand/, "🏖️"], [/båt|segl|färja/, "⛵️"], [/lucia/, "🕯️"], [/tomte|julgran|jul(afton|bord|fest|lunch|marknad)?\b/, "🎄"], [/påsk/, "🐣"],
  [/halloween/, "🎃"], [/midsommar/, "🌼"], [/flyg/, "✈️"], [/tåg/, "🚆"], [/packa|resa/, "🧳"], [/mormor|farmor/, "👵"], [/morfar|farfar/, "👴"],
  [/förskol|dagis|skola|utvecklingssamtal|föräldramöte/, "🏫"], [/bröllop/, "💒"], [/present|paket/, "🎁"], [/cykel|cykla|cykling/, "🚲"],
  [/spring|löpning|lopp/, "🏃"], [/träning|gym\b|yoga/, "💪"], [/glass/, "🍦"], [/fika|kaffe/, "🧁"], [/middag|lunch|frukost|brunch|grill|restaurang/, "🍽️"],
  [/bil\b|däckbyte|besiktning/, "🚗"], [/ikea|handla/, "🛒"], [/städ/, "🧹"], [/möte|jobb|kontor/, "💼"], [/gäst|besök|hälsar på/, "👋"],
];
const DISHES = [
  [/köttbull/, "🧆"], [/pannkak|plätt/, "🥞"], [/våffl/, "🧇"], [/pizza/, "🍕"], [/hamburgar|burgare/, "🍔"], [/taco|tortilla|burrito|quesadilla|fajita/, "🌮"],
  [/korv/, "🌭"], [/soppa/, "🥣"], [/pasta|spag[eh]|lasagn|makaron|carbonara|bolognese|tagliatelle|gnocchi/, "🍝"], [/fisk|lax|torsk|sej|spätta|räk/, "🐟"],
  [/kyckling|kalkon/, "🍗"], [/gryta|curry|stroganoff|chili|wok/, "🍲"], [/omelett|ägg/, "🍳"], [/paj/, "🥧"], [/gröt/, "🥣"], [/risotto|sushi|\bris\b/, "🍚"],
  [/sallad/, "🥗"], [/biff|kött|färs|fläsk|skinka|revben/, "🥩"], [/potatis|gratäng|rösti/, "🥔"],
];
// The days a child looks forward to. (The others are only named.)
const NAMES = { Nyårsdagen: "🎉", "Alla hjärtans dag": "❤️", Våffeldagen: "🧇", Valborg: "🔥", Nationaldagen: "🇸🇪", Halloween: "🎃", Lucia: "🕯️",
  Julafton: "🎄", Juldagen: "🎁", Nyårsafton: "🎆", Skärtorsdagen: "🐣", Påskafton: "🐣", Påskdagen: "🐣", Midsommarafton: "🌼", "Mors dag": "💐", "Fars dag": "💐" };
const ADVENT = ["Första advent", "Andra advent", "Tredje advent", "Fjärde advent"];
export const namePictures = (name) => (ADVENT.includes(name) ? Array(ADVENT.indexOf(name) + 1).fill("🕯️") : [NAMES[name]].filter(Boolean));

const picture = (pictures, text, otherwise) => (pictures.find(([words]) => words.test(text.toLowerCase())) || [null, otherwise])[1];
export const eventPicture = (title) => picture(EVENTS, title, "📅");
export const dishPicture = (title) => picture(DISHES, title, "🍽️");

// ---------- the card ----------

// The colours the weekdays often have in Swedish picture schedules, Sunday first.
const WEEKDAY_COLORS = ["#e5484d", "#46a758", "#4aa3e0", "#ffffff", "#8a5a3c", "#f5c518", "#f29bc1"];
const STAYS_MS = 5 * 60_000;
const ROOMY = 8; // up to this many pictures can be big ones

const draw = (picture) => (picture.startsWith("<svg") ? Object.assign(h("span"), { innerHTML: picture }) : h("span", {}, picture));

let card = null;
let closing = 0;

// { title, sub, date, words, steps: [{ pictures: [emoji or drawing], text, say; letter, color: a person instead }],
//   again(): read it all once more, read(step), closed() }
export function showDay({ title, sub, date, words, steps, again, read, closed }) {
  closeDay();
  const initials = Array.from({ length: 7 }, (_, n) => (n + 1) % 7); // the week starts on a Monday
  const letters = new Intl.DateTimeFormat(document.documentElement.lang, { weekday: "narrow" });
  const week = h("div", { class: "ds-week", "aria-hidden": "true" }, initials.map((day) => h("span", {
    class: day === date.getDay() ? "on" : "", style: { "--day": WEEKDAY_COLORS[day] },
  }, letters.format(new Date(2027, 0, 3 + day))))); // 3 January 2027 is a Sunday
  const buttons = steps.map((step) => h("button", { type: "button", class: "ds-step", onclick: () => read(step) },
    step.letter ? h("span", { class: "ds-person", style: { "--who": step.color } }, step.letter)
      : h("span", { class: `ds-pictures n${step.pictures.length}` }, step.pictures.map(draw)),
    h("span", { class: "ds-text" }, step.text)));
  const el = h("div", { class: "overlay ds", role: "dialog", "aria-label": title, style: { "--day": WEEKDAY_COLORS[date.getDay()] } },
    h("div", { class: "ds-head" }, week, h("h2", {}, title), h("p", {}, sub)),
    h("div", { class: `ds-steps${steps.length <= ROOMY ? " roomy" : ""}` }, buttons),
    h("div", { class: "ds-buttons" },
      h("button", { type: "button", onclick: again }, `🔊 ${words.readAloud}`),
      h("button", { type: "button", class: "ds-close", onclick: closeDay }, words.close)));
  card = { el, buttons, closed };
  el.addEventListener("pointerdown", stay);
  document.body.append(el);
  stay();
}

function stay() {
  clearTimeout(closing);
  closing = setTimeout(closeDay, STAYS_MS);
}

export const dayIsShown = () => !!card;

export function closeDay() {
  clearTimeout(closing);
  if (!card) return;
  const { el, closed } = card;
  card = null;
  el.remove();
  closed();
}

// Light up the picture that's being read out; none after the last.
export function pointAt(index) {
  if (!card) return;
  stay();
  card.buttons.forEach((button, i) => button.classList.toggle("on", i === index));
  if (card.buttons[index]) card.buttons[index].scrollIntoView({ block: "nearest", behavior: "smooth" });
}
