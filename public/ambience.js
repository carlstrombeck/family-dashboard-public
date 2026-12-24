// Ambience: a light layer over the dashboard that follows the weather outside and the day of the year.
// Snow when it snows, rain when it rains, a warm glow when it's sunny, stars on a clear night; a string
// of lights in Advent, snow and lights at Christmas, fireworks on New Year's Eve, and so on.
//
// It never takes a tap (pointer-events: none), pauses when the page is hidden, and keeps to the
// decorations without movement for people who ask for reduced motion.
// Try one with ?ambience=snow (rain, storm, sun, stars, fog, christmas, advent, lucia, newyear,
// halloween, midsummer, easter, celebrate) or turn it off with ?ambience=off.

const FPS = 30;
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
const dark = matchMedia("(prefers-color-scheme: dark)");

let canvas, ctx, width = 0, height = 0, ratio = 1;
let particles = [], bursts = [], scene = null, running = false, paused = false, lastFrame = 0, flash = 0;
let ledges = [], ledgesAt = -1e9, settled = [];

// ---------- what to show ----------

const WEATHER = [
  [[71, 73, 75, 77, 85, 86], "snow"],
  [[95, 96, 99], "storm"],
  [[61, 63, 65, 66, 67, 80, 81, 82], "rain"],
  [[51, 53, 55, 56, 57], "drizzle"],
  [[45, 48], "fog"],
  [[0, 1], "clear"],
];

function weatherKind(code, isDay) {
  const kind = (WEATHER.find(([codes]) => codes.includes(code)) || [null, null])[1];
  if (kind === "clear") return isDay ? "sun" : "stars";
  return kind;
}

function easterSunday(year) { // Anonymous Gregorian algorithm
  const a = year % 19, b = Math.floor(year / 100), c = year % 100, d = Math.floor(b / 4), e = b % 4;
  const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31), day = ((h + l - 7 * m + 114) % 31) + 1;
  return new Date(year, month - 1, day);
}

const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

function holiday(now, countdownTo) {
  const m = now.getMonth() + 1, d = now.getDate(), hour = now.getHours();
  if (countdownTo && sameDay(now, countdownTo)) return "celebrate";
  if ((m === 12 && d === 31 && hour >= 17) || (m === 1 && d === 1 && hour < 3)) return "newyear";
  if (m === 12 && d >= 24 && d <= 26) return "christmas";
  if (m === 12 && d === 13) return "lucia";
  if (m === 12 && d < 24) return "advent";
  if (m === 10 && d === 31) return "halloween";
  if (m === 6 && d >= 19 && d <= 25 && now.getDay() === 5) return "midsummer";
  const easter = easterSunday(now.getFullYear());
  const days = Math.round((new Date(now.getFullYear(), now.getMonth(), d) - easter) / 86_400_000);
  if (days >= -2 && days <= 1) return "easter";
  return null;
}

function choose({ code, isDay, now, countdownTo }) {
  const forced = new URLSearchParams(location.search).get("ambience");
  if (forced === "off") return { weather: null, holiday: null };
  const HOLIDAYS = ["christmas", "advent", "lucia", "newyear", "halloween", "midsummer", "easter", "celebrate"];
  if (forced && HOLIDAYS.includes(forced)) return { weather: weatherKind(code, isDay), holiday: forced };
  if (forced) return { weather: forced, holiday: null };
  return { weather: weatherKind(code, isDay), holiday: holiday(now, countdownTo) };
}

// ---------- particles ----------

const rand = (a, b) => a + Math.random() * (b - a);
const area = () => (width * height) / (1180 * 820); // about 1 on the kitchen iPad

function spawn(kind, anywhere) {
  const p = { kind, x: rand(0, width), y: anywhere ? rand(0, height) : rand(-40, -10), rot: rand(0, Math.PI * 2),
              vr: rand(-0.02, 0.02), phase: rand(0, Math.PI * 2) };
  if (kind === "snow") Object.assign(p, { size: rand(1.5, 4.2), vy: rand(0.4, 1.1), vx: rand(-0.3, 0.3),
                                          lands: Math.random() < LAND_SHARE });
  if (kind === "rain") Object.assign(p, { size: rand(10, 18), vy: rand(9, 14), vx: -1.2 });
  if (kind === "drizzle") Object.assign(p, { size: rand(5, 9), vy: rand(5, 7), vx: -0.6 });
  if (kind === "star") Object.assign(p, { y: rand(2, Math.min(130, height * 0.16)), size: rand(0.8, 2), vy: 0, vx: 0 }); // the sky above the tiles
  if (kind === "confetti") Object.assign(p, { size: rand(5, 9), vy: rand(1.2, 2.4), vx: rand(-0.6, 0.6), vr: rand(-0.12, 0.12),
                                              color: ["#e85d75", "#f2b134", "#4fb0c6", "#7ac36a", "#a36bd6"][Math.floor(rand(0, 5))] });
  if (kind === "emoji") Object.assign(p, { size: rand(18, 26), vy: rand(0.35, 0.7), vx: rand(-0.2, 0.2), vr: rand(-0.01, 0.01),
                                           char: scene.chars[Math.floor(rand(0, scene.chars.length))] });
  return p;
}

function buildScene(choice) {
  const s = { weather: choice.weather, holiday: choice.holiday, lights: false, glow: null, haze: false, mix: [], chars: [] };
  const w = choice.weather;
  if (w === "snow") s.mix.push(["snow", 70]);
  if (w === "rain") s.mix.push(["rain", 60]);
  if (w === "storm") s.mix.push(["rain", 90]);
  if (w === "drizzle") s.mix.push(["drizzle", 35]);
  if (w === "stars") s.mix.push(["star", 30]);
  if (w === "sun") s.glow = "sun";
  if (w === "fog") s.haze = true;
  switch (choice.holiday) {
    case "christmas": // always a white Christmas on the dashboard
      s.lights = true;
      s.mix = s.mix.filter(([k]) => k === "star");
      s.mix.push(["snow", 60]);
      break;
    case "advent": s.lights = true; break;
    case "lucia": s.lights = true; s.glow = "candles"; break;
    case "newyear": s.fireworks = true; break;
    case "halloween": s.chars = ["🎃", "🦇", "👻"]; s.mix.push(["emoji", 7]); break;
    case "midsummer": s.chars = ["🌼", "🌸", "🌿"]; s.mix.push(["emoji", 8]); break;
    case "easter": s.chars = ["🐣", "🥚", "🪶"]; s.mix.push(["emoji", 9]); break;
    case "celebrate": s.mix.push(["confetti", 70]); break;
  }
  return s;
}

function fill() {
  particles = [];
  for (const [kind, n] of scene.mix) {
    for (let i = 0; i < Math.round(n * area()); i++) particles.push(spawn(kind, true));
  }
}

// ---------- drawing ----------

function drawParticle(p, t) {
  const light = !dark.matches;
  if (p.kind === "snow") {
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
    ctx.fillStyle = light ? "rgba(150, 172, 204, 0.75)" : "rgba(255, 255, 255, 0.85)";
    ctx.fill();
  } else if (p.kind === "rain" || p.kind === "drizzle") {
    ctx.beginPath();
    ctx.moveTo(p.x, p.y);
    ctx.lineTo(p.x + p.vx * 1.6, p.y + p.size);
    ctx.strokeStyle = light ? "rgba(70, 110, 170, 0.35)" : "rgba(170, 200, 255, 0.35)";
    ctx.lineWidth = p.kind === "rain" ? 1.4 : 1;
    ctx.stroke();
  } else if (p.kind === "star") {
    const a = 0.35 + 0.45 * (0.5 + 0.5 * Math.sin(t / 700 + p.phase));
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
    ctx.fillStyle = light ? `rgba(120, 130, 170, ${a})` : `rgba(255, 250, 230, ${a})`;
    ctx.fill();
  } else if (p.kind === "confetti") {
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(p.rot);
    ctx.fillStyle = p.color;
    ctx.globalAlpha = 0.85;
    ctx.fillRect(-p.size / 2, -p.size / 4, p.size, p.size / 2);
    ctx.restore();
  } else if (p.kind === "emoji") {
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(Math.sin(t / 900 + p.phase) * 0.35);
    ctx.globalAlpha = 0.8;
    ctx.font = `${p.size}px system-ui, "Apple Color Emoji", sans-serif`;
    ctx.textAlign = "center";
    ctx.fillText(p.char, 0, 0);
    ctx.restore();
  }
}

// ---------- snow that settles on the tiles ----------
// Some flakes stop on the top edge of a tile and stay there a while, building a thin rim of snow,
// then melt away so it never covers anything.

const LAND_SHARE = 0.55;     // how many flakes land rather than fall past
const MELT_AFTER = 180_000;  // ms before a settled flake starts to melt
const MELT_FOR = 40_000;
const CORNER = 18;           // tiles have rounded corners: no snow on the curve

function readLedges(t) {
  if (t - ledgesAt < 2000) return;
  ledgesAt = t;
  const found = [];
  for (const el of document.querySelectorAll(".column > .tile")) {
    const r = el.getBoundingClientRect();
    if (r.width < 60 || r.height < 20 || r.top < 30 || r.top > height) continue;
    found.push({ x1: r.left + CORNER, x2: r.right - CORNER, y: Math.round(r.top) });
  }
  ledges = found;
  // A tile moved or went away: its snow goes with it.
  settled = settled.filter((f) => ledges.some((l) => l.y === f.ledge && f.x >= l.x1 && f.x <= l.x2));
}

function tryToLand(p, prevY, t) {
  if (!p.lands) return false;
  for (const l of ledges) {
    if (p.x < l.x1 || p.x > l.x2 || prevY > l.y || p.y + p.size < l.y) continue;
    const room = (l.x2 - l.x1) / 5; // at most one flake per 5 px of edge
    if (settled.filter((f) => f.ledge === l.y).length >= room) return false;
    // Rest on whatever snow is already there, so it piles up a little.
    const under = settled.filter((f) => f.ledge === l.y && Math.abs(f.x - p.x) < p.size * 1.6);
    const lift = Math.min(under.length, 3) * p.size * 0.55;
    settled.push({ x: p.x, y: l.y - p.size * 0.45 - lift, size: p.size, ledge: l.y, born: t });
    return true;
  }
  return false;
}

function drawSettled(t) {
  if (!settled.length) return;
  const light = !dark.matches;
  settled = settled.filter((f) => t - f.born < MELT_AFTER + MELT_FOR);
  ctx.save();
  if (light) { ctx.shadowColor = "rgba(110, 130, 160, 0.55)"; ctx.shadowBlur = 3; ctx.shadowOffsetY = 1; }
  for (const f of settled) {
    const age = t - f.born;
    const a = age < MELT_AFTER ? 1 : 1 - (age - MELT_AFTER) / MELT_FOR;
    ctx.beginPath();
    ctx.ellipse(f.x, f.y, f.size * 1.35, f.size * 0.8, 0, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(255, 255, 255, ${0.95 * a})`;
    ctx.fill();
  }
  ctx.restore();
}

function move(p, t) {
  if (p.kind === "star") return;
  const prevY = p.y;
  const sway = p.kind === "snow" || p.kind === "emoji" || p.kind === "confetti" ? Math.sin(t / 1400 + p.phase) * 0.5 : 0;
  p.x += p.vx + sway;
  p.y += p.vy;
  p.rot += p.vr;
  if (p.kind === "snow" && tryToLand(p, prevY, t)) { Object.assign(p, spawn(p.kind, false)); return; }
  if (p.y > height + 30 || p.x < -40 || p.x > width + 40) Object.assign(p, spawn(p.kind, false));
}

// A string of lights hanging along the top edge, twinkling.
const BULBS = ["#ff5a5f", "#ffc23d", "#3ecf8e", "#4fa3ff", "#ff8ad8"];

function drawLights(t) {
  const step = 46, sag = 12, top = 3;
  ctx.beginPath();
  ctx.moveTo(0, top);
  for (let x = 0; x < width; x += step) ctx.quadraticCurveTo(x + step / 2, top + sag * 2, x + step, top);
  ctx.strokeStyle = dark.matches ? "rgba(120, 120, 110, 0.7)" : "rgba(90, 80, 60, 0.45)";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  let i = 0;
  for (let x = step / 2; x < width; x += step, i++) {
    const y = top + sag + 6; // hanging from the lowest point of each loop
    const on = reduceMotion.matches ? 1 : 0.55 + 0.45 * Math.sin(t / 500 + i * 1.7);
    const color = BULBS[i % BULBS.length];
    ctx.save();
    ctx.globalAlpha = on;
    ctx.shadowColor = color;
    ctx.shadowBlur = 12 * on;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.ellipse(x, y, 4, 6.5, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }
}

// Fireworks: now and then a burst somewhere in the top half.
function fireworks(t) {
  if (Math.random() < 0.025 && bursts.length < 4) {
    const color = BULBS[Math.floor(rand(0, BULBS.length))];
    const x = rand(width * 0.1, width * 0.9), y = rand(height * 0.1, height * 0.45);
    bursts.push({ born: t, sparks: Array.from({ length: 36 }, (_, i) => {
      const a = (i / 36) * Math.PI * 2, v = rand(1.6, 3.2);
      return { x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, color };
    }) });
  }
  bursts = bursts.filter((b) => t - b.born < 1600);
  for (const b of bursts) {
    const life = 1 - (t - b.born) / 1600;
    for (const s of b.sparks) {
      s.x += s.vx; s.y += s.vy; s.vy += 0.035; s.vx *= 0.985;
      ctx.globalAlpha = life;
      ctx.fillStyle = s.color;
      ctx.beginPath();
      ctx.arc(s.x, s.y, 2, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.globalAlpha = 1;
}

function frame(t) {
  if (!running) return;
  requestAnimationFrame(frame);
  if (t - lastFrame < 1000 / FPS) return;
  lastFrame = t;
  draw(t, true);
}

function draw(t, moving) {
  ctx.clearRect(0, 0, width, height);
  if (scene.weather === "storm" && moving) {
    if (flash <= 0 && Math.random() < 0.004) flash = 1;
    if (flash > 0) {
      ctx.fillStyle = `rgba(255, 255, 255, ${flash * 0.18})`;
      ctx.fillRect(0, 0, width, height);
      flash -= 0.08;
    }
  }
  if (scene.mix.some(([k]) => k === "snow")) {
    readLedges(t);
    drawSettled(t);
  }
  for (const p of particles) {
    if (moving) move(p, t);
    drawParticle(p, t);
  }
  if (scene.fireworks && moving) fireworks(t);
  if (scene.lights) drawLights(t);
}

// ---------- setup ----------

function resize() {
  ratio = Math.min(window.devicePixelRatio || 1, 2);
  width = innerWidth;
  height = innerHeight;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  settled = [];
  ledgesAt = -1e9;
  if (scene) fill();
}

function start() {
  const still = reduceMotion.matches;
  const idle = !particles.length && !scene.lights && !scene.fireworks && scene.weather !== "storm";
  running = !still && !idle && !document.hidden && !paused;
  if (running) requestAnimationFrame(frame);
  else if (scene) draw(performance.now(), false); // one still picture (or nothing)
}

function stop() { running = false; }

// Under the dark clock at night nobody sees it.
export function pauseAmbience(on) {
  paused = on;
  if (on) stop();
  else if (scene && !running) start();
}

export function setAmbience(input) {
  const choice = choose(input);
  const key = `${choice.weather}|${choice.holiday}`;
  if (scene && scene.key === key) return;
  if (!canvas) {
    canvas = document.createElement("canvas");
    canvas.className = "ambience";
    canvas.setAttribute("aria-hidden", "true");
    document.body.append(canvas);
    ctx = canvas.getContext("2d");
    addEventListener("resize", resize);
    document.addEventListener("visibilitychange", () => (document.hidden ? stop() : scene && !running && start()));
    reduceMotion.addEventListener("change", () => { stop(); start(); });
  }
  stop();
  scene = buildScene(choice);
  scene.key = key;
  document.body.dataset.ambience = [choice.weather, choice.holiday].filter(Boolean).join(" ");
  document.body.classList.toggle("amb-sun", scene.glow === "sun");
  document.body.classList.toggle("amb-candles", scene.glow === "candles");
  document.body.classList.toggle("amb-fog", scene.haze);
  resize();
  start();
}
