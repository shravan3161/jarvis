// The reactor in the middle, with the three fans that grow out of it. Angles are in degrees from the top, clockwise.
// Lengths are in units of the drawing: 0 0 is the middle, and desk.css says how large a unit is (--u). Every ring is a
// layer at a depth of its own, so that they move against each other when the window is looked at from another side.

const SVG = "http://www.w3.org/2000/svg";
const REACH = {arcs: 215, compass: 170, outer: 130, band: 100, sweep: 120, inner: 80, chase: 125, still: 120, disc: 80};
const BARS = 88;
const BARS_FROM = 107;
// Loud tones shoot out over the dotted ring. The curve makes them stand out from the quiet ones.
const LONGEST_BAR = 26;
const BAR_CURVE = 1.5;
const BARS_REACH = 142;
const MOST_LEVEL = 20;
const CALM_LEVEL_EVERY = 250;
const BANDS = 22;
// In milliseconds: how long a slice of the sound lasts, and when the last one is over although nothing has come after it
const SLICE_TIME = 40;
const GONE_AFTER = 300;
// How fast everything follows the voice, up and down, and how fast the marks sink that show the loudest moment
const RISE = 45;
const FALL = 10;
const PEAK_FALL = .55;
const IN_THE_ROOM = .4;
// The trace beside the name: how often it gets a new line, how many there are, and how far apart
const TRACE_TIME = .04;
const TRACE_LENGTH = 120;
const TRACE_STEP = 5;

// Where the fans begin and end
const FANS = {
  system: {from: -117, to: -57, inside: 116, outside: 270, step: 14, stepAt: -88},
  disks: {from: -165, to: -121, inside: 116, outside: 236},
  usb: {from: 97, to: 138, inside: 116, outside: 214},
};
const MOST_DRIVES = 3;
const MOST_DEVICES = 5;
const LONGEST_DEVICE = 17;

const layers = {};
const fans = {};
let isOnBattery = false;
let level = 0;
let levelDrawn = 0;
let levelTimer = 0;
let sinceTrace = 0;
const sound = {slices: [], cameAt: 0, loudness: 0, strength: 1, deep: 0, middle: 0, sharp: 0, isMoving: false};
const tones = Array(BANDS).fill(0);
const peaks = Array(BANDS).fill(0);
const trace = Array(TRACE_LENGTH).fill(0);
const inks = {};

function shape(parent, tag, attributes, className) {
  const drawn = document.createElementNS(SVG, tag);
  for (const name in attributes) drawn.setAttribute(name, attributes[name]);
  if (className) drawn.setAttribute("class", className);
  parent.append(drawn);
  return drawn;
}

function place(radius, angle) {
  const turn = (angle - 90) * Math.PI / 180;
  return [radius * Math.cos(turn), radius * Math.sin(turn)];
}

function point(radius, angle) {
  return place(radius, angle).map(part => part.toFixed(2)).join(" ");
}

function arc(radius, from, to) {
  // With to before from, it runs back.
  return `M${point(radius, from)}A${radius} ${radius} 0 ${Math.abs(to - from) > 180 ? 1 : 0} ${to > from ? 1 : 0} ${point(radius, to)}`;
}

function goOn(radius, from, to) {
  return `L${arc(radius, from, to).slice(1)}`;
}

function ring(parent, radius, width, from, to, kind) {
  return shape(parent, "path", {d: arc(radius, from, to), "stroke-width": width}, kind);
}

function circle(parent, radius, width, kind) {
  return shape(parent, "circle", {r: radius, "stroke-width": width}, kind);
}

function across(parent, inside, outside, angle, width, kind) {
  return shape(parent, "path", {d: `M${point(inside, angle)}L${point(outside, angle)}`, "stroke-width": width}, kind);
}

function ticks(parent, inside, outside, from, to, every, width, kind) {
  // All of them are one path, which costs no more than one.
  let d = "";
  for (let angle = from; angle <= to; angle += every) d += `M${point(inside, angle)}L${point(outside, angle)}`;
  return shape(parent, "path", {d, "stroke-width": width}, kind);
}

let pathsMade = 0;

function along(parent, radius, from, to, size, kind, words = "", where = "0%", anchor = "start") {
  // Text on an arc. What changes later stands in the element that comes back.
  const id = `along-${pathsMade++}`;
  shape(parent, "path", {id, d: arc(radius, from, to)}, "unseen");
  const text = shape(parent, "text", {"font-size": size, "text-anchor": anchor}, kind);
  const line = shape(text, "textPath", {href: `#${id}`, startOffset: where});
  line.textContent = words;
  return line;
}

function now(parent, name, kind = "") {
  // A place for a value that desk.js puts there
  const span = shape(parent, "tspan", {}, kind);
  span.dataset.now = name;
  span.textContent = "--";
  return span;
}

function segments(parent, radius, width, from, to, count, kind = "bright") {
  // A gauge of many small pieces. The function lights as many as the percentage says.
  const step = (to - from) / count;
  const pieces = Array.from({length: count}, (_, n) =>
    ring(parent, radius, width, from + n * step, from + n * step + step * .68, "piece"));
  let shown = -1;
  return percent => {
    const lit = Math.round(Math.max(0, Math.min(100, percent)) / 100 * count);
    if (lit === shown) return;
    shown = lit;
    pieces.forEach((piece, n) => piece.setAttribute("class", n < lit ? `piece ${kind}` : "piece"));
  };
}

function filling(parent, radius, width, from, to, kind) {
  // A gauge of one piece on its track
  ring(parent, radius, width, from, to, "track");
  const value = shape(parent, "path", {d: arc(radius, from, to), "stroke-width": width, pathLength: 100, "stroke-dasharray": "0 101"}, kind);
  return percent => value.setAttribute("stroke-dasharray", `${Math.max(0, Math.min(100, percent)).toFixed(1)} 101`);
}

function drawCore() {
  for (const name in REACH) {
    const layer = document.querySelector(`#stage .${name}`);
    layer.setAttribute("viewBox", `${-REACH[name]} ${-REACH[name]} ${2 * REACH[name]} ${2 * REACH[name]}`);
    layer.style.setProperty("--reach", REACH[name]);
    layers[name] = layer;
  }
  get("level").style.setProperty("--reach", BARS_REACH);
  drawArcs(layers.arcs);
  drawCompass(layers.compass);
  drawRings();
  drawDisc(layers.disc);
  drawSystemFan();
  drawDiskFan();
  drawUsbFan();
}

function drawArcs(arcs) {
  // At the right the battery, below the memory. Both have their words beside them.
  ring(arcs, 196, .8, 38, 104, "mid");
  ring(arcs, 178, .8, 40, 96, "low");
  across(arcs, 178, 200, 38, 1.2, "mid");
  fans.energy = segments(arcs, 187, 9, 44, 95, 30);
  const energy = along(arcs, 202, 44, 100, 11.5, "word");
  energy.append("ENERGY ");
  now(energy, "battery", "number");

  ring(arcs, 176, .8, 142, 190, "mid");
  ring(arcs, 158, .8, 144, 186, "low");
  fans.memory = segments(arcs, 167, 8, 184, 144, 24);
  const memory = along(arcs, 190, 188, 140, 11.5, "word");
  memory.append("MEMORY ");
  now(memory, "ram", "number");
}

function drawCompass(compass) {
  // It turns as a compass does: under the mark at the top stands where the wind comes from.
  const [from, to] = [-50, 100];
  const id = "compass-part";
  const part = shape(compass, "clipPath", {id});
  shape(part, "path", {d: `${arc(166, from, to)}${goOn(134, to, from)}Z`});
  ring(compass, 150, 1.4, from, to, "bright");
  ring(compass, 135, .8, 8, to - 8, "low");
  ring(compass, 160, 2.2, to - 14, to, "bright");
  const card = shape(shape(compass, "g", {"clip-path": `url(#${id})`}), "g", {}, "card-of");
  ticks(card, 151, 157, 0, 359, 1.5, 1, "mid");
  ticks(card, 137, 157, 0, 359, 22.5, 1.2, "bright");
  fans.winds = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"].map((name, n) => {
    const [x, y] = place(141.5, n * 45 + 3.4);
    const letters = shape(card, "text", {"font-size": 10, x, y, transform: `rotate(${n * 45 + 3.4} ${x} ${y})`}, "word");
    letters.textContent = name;
    return letters;
  });
  fans.compass = card;
  shape(compass, "path", {d: `M${point(150, 0)}l-4 -9h8z`}, "solid-spark");
  const wind = along(compass, 122, 2, 60, 11, "word");
  wind.append("WIND ");
  now(wind, "wind", "number");
}

function showWind(degrees) {
  if (typeof degrees !== "number") return;
  fans.compass.style.rotate = `${-degrees}deg`;
  // At the left end stands the clock.
  fans.winds.forEach((letters, n) => {
    const from = (n * 45 - degrees + 540) % 360 - 180;
    letters.style.visibility = from > -62 && from < -8 ? "hidden" : "";
  });
}

function drawRings() {
  const {outer, band, sweep, inner, still, chase} = layers;
  // The red mark that is there while the microphone is on
  ring(still, 99, 2.6, -40, -6, "ear");
  shape(still, "path", {d: `${arc(99, -52, -43)}L${point(107, -41)}A107 107 0 0 0 ${point(107, -50)}Z`, "stroke-width": 1.6}, "ear");
  circle(still, 114, .7, "deep");

  // Long bright arcs outside, with the small bodies that hang on them
  const glowing = shape(outer, "g", {filter: "url(#glow)"});
  ring(glowing, 101, 5, -66, 14, "bright");
  ring(glowing, 104, 5, 118, 206, "bright");
  ring(outer, 101, 2, 14, 34, "bright");
  ring(outer, 104, 2, 104, 118, "bright");
  ring(outer, 97, 1.2, 40, 98, "mid");
  ring(outer, 102, 8, 224, 238, "mid");
  ring(outer, 102, 8, 243, 250, "low");
  ticks(outer, 97, 103, 258, 284, 2.6, 1.4, "mid");

  // The ring of cells
  for (let n = 0; n < 60; n++) ring(band, 70.5, 12, n * 6, n * 6 + 4.3, n % 15 < 2 ? "bright" : n % 5 === 3 ? "low" : "mid");
  circle(band, 62.5, 1.1, "spark");
  circle(band, 79, 1.1, "spark");
  ticks(band, 81.5, 83, 0, 359, 2.5, 1.2, "low");

  // The rim with its notches
  let rim = "";
  const notches = [[-80, -52], [-38, 24], [40, 66], [96, 150], [166, 188], [206, 262]];
  notches.forEach(([from, to], n) => {
    rim += `${n ? "L" : "M"}${point(87, from - 3)}${goOn(92.5, from, to)}${goOn(87, to + 3, (notches[n + 1]?.[0] ?? 280) - 3)}`;
  });
  shape(sweep, "path", {d: `${rim}Z`, "stroke-width": 1.5}, "bright");
  for (const angle of [-66, 53, 123, 234]) ring(sweep, 90, 4, angle - 5, angle + 5, "mid");

  // Inside: darker blocks, and the frame of the ball
  ring(inner, 56, 7, -62, -20, "low");
  ring(inner, 56, 7, 62, 96, "deep");
  ring(inner, 56, 7, 196, 248, "low");
  ring(inner, 56, 7, 120, 168, "deep");
  ring(inner, 50, 1.2, -90, 30, "mid");
  ring(inner, 50, 1.2, 96, 230, "mid");
  ticks(inner, 52.5, 59.5, -14, 40, 6, 1.4, "low");
  for (const angle of [30, 96, 230]) {
    const [cx, cy] = place(50, angle);
    shape(inner, "circle", {cx, cy, r: 2}, "dot");
  }

  // What runs round while Jarvis is thinking
  for (let n = 0; n < 24; n++) across(chase, 107, 121, n * 4.1, 2.6, "bright").setAttribute("opacity", (n / 24).toFixed(2));
}

function drawDisc(disc) {
  shape(disc, "circle", {r: 61, fill: "url(#pit)"});
  shape(disc, "circle", {r: 46, fill: "url(#shine)"}, "halo");
  circle(disc, 40, 1.4, "bright");
  circle(disc, 36.5, .7, "spark");
  for (const angle of [90, 180, 270]) {
    shape(disc, "path", {d: `M${point(35, angle)}L${point(28.5, angle - 8)}L${point(28.5, angle + 8)}Z`}, "solid-spark");
  }
  for (const angle of [60, 180, 300]) across(disc, 6, 27, angle, 1.6, "spoke");
  shape(disc, "circle", {r: 20, fill: "url(#ball)"}, "core-ball");
  for (const angle of [60, 180, 300]) across(disc, 5, 19, angle, 2.4, "cut");
  shape(disc, "circle", {r: 5}, "hub");
  fans.word = along(disc, 26.5, -110, 110, 8.6, "word state-word", "", "50%", "middle");
}

// The fans

function drawFan(id, inside) {
  const {from, to, inside: r0, outside: r1, step = 0, stepAt} = FANS[id];
  const button = get(`fan-${id}`);
  const drawing = button.querySelector("svg");
  const outer = step
    ? `${goOn(r1, from + 2.5, stepAt - 2.5)}${goOn(r1 + step, stepAt, to - 3)}L${point(r1 - 4, to)}`
    : `${goOn(r1, from + 3, to - 3)}L${point(r1 - 9, to)}`;
  const edge = `M${point(r0, from)}L${point(r1 - 9, from)}${outer}L${point(r0, to)}${goOn(r0, to, from)}Z`;
  shape(drawing, "path", {d: edge}, "plate");
  shape(drawing, "path", {d: edge, "stroke-width": 1.5}, "edge");
  // The box of the drawing is just large enough for it.
  const corners = [];
  for (let angle = from; angle <= to; angle++) corners.push(place(r0, angle), place(r1 + step, angle));
  const [xs, ys] = [corners.map(([x]) => x), corners.map(([, y]) => y)];
  const [left, top] = [Math.min(...xs) - 4, Math.min(...ys) - 4];
  const [width, height] = [Math.max(...xs) + 4 - left, Math.max(...ys) + 4 - top];
  drawing.setAttribute("viewBox", `${left} ${top} ${width} ${height}`);
  for (const [name, value] of Object.entries({left, top, width, height})) button.style.setProperty(`--${name}`, value.toFixed(1));
  button.style.setProperty("--opens", `${((from + to) / 2).toFixed(0)}deg`);
  inside(drawing);
}

function drawSystemFan() {
  drawFan("system", fan => {
    along(fan, 268, -87, -57, 11, "word title", "SYSTEM DIAGNOSTICS", "50%", "middle");
    ring(fan, 258, .8, -114, -60, "low");
    const row = (radius, from, to, name, value) => {
      const words = along(fan, radius + 6, from, to, 11, "word");
      words.append(`${name} `);
      now(words, value, "number");
      return filling(fan, radius, 5, from, to, "bright");
    };
    fans.cpu = row(240, -86, -61, "CPU", "cpu");
    fans.speed = row(218, -86, -61, "GHZ", "ghz-number");
    fans.down = row(240, -114, -90, "DOWN", "down");
    fans.up = row(218, -114, -90, "UP", "up");
    // One small gauge for each thread of the processor
    const threads = navigator.hardwareConcurrency || 8;
    const width = 53 / threads;
    fans.cores = Array.from({length: threads}, (_, n) =>
      filling(fan, 204, 4, -114 + n * width, -114 + n * width + width * .8, n % 2 ? "bright" : "spark"));
    ticks(fan, 197, 199.5, -114, -61, 1.5, .8, "low");
    ring(fan, 193, .8, -114, -61, "low");
    across(fan, 206, 258, -88, 1, "low");
  });
}

function drawDiskFan() {
  drawFan("disks", fan => {
    along(fan, 226, -124, -163, 11.5, "word title", "DISK STATUS", "46%", "middle");
    ring(fan, 212, .8, -162, -124, "low");
    ticks(fan, 205, 211, -161, -125, 3, .9, "low");
    fans.drives = shape(fan, "g", {});
    // How busy the disk is
    const dial = shape(fan, "g", {transform: "translate(-115 151)"});
    circle(dial, 17, .8, "mid");
    circle(dial, 5.5, 1.3, "bright");
    fans.read = filling(dial, 12.6, 4, -150, -6, "bright");
    fans.write = filling(dial, 12.6, 4, 150, 6, "spark");
    ticks(dial, 18.5, 20.5, -150, 150, 15, 1, "low");
    for (const [name, value, y] of [["R", "read", 145], ["W", "write", 158]]) {
      shape(fan, "text", {"font-size": 10.5, x: -91, y}, "word").textContent = name;
      now(shape(fan, "text", {"font-size": 10.5, x: -80, y}, "word"), value, "number");
    }
    shape(fan, "text", {"font-size": 8.5, x: -91, y: 170}, "word title").textContent = "MB/S";
  });
}

function showDrivesInFan(items) {
  fans.drives.replaceChildren();
  items.slice(0, MOST_DRIVES).forEach(({drive, free, total}, n) => {
    const used = total ? Math.round(100 - free / total * 100) : 0;
    const [x, y, width] = [[-144, 87, 78], [-156, 102, 110], [-164, 117, 122]][n];
    shape(fans.drives, "rect", {x, y, width, height: 12.5}, "box");
    shape(fans.drives, "rect", {x, y, width: width * used / 100, height: 12.5}, "box-full");
    shape(fans.drives, "text", {x: x + 5, y: y + 10, "font-size": 10.5}, "word").textContent = drive;
    shape(fans.drives, "text", {x: x + width - 5, y: y + 10.1, "font-size": 11, "text-anchor": "end"}, "number").textContent = `${used}%`;
  });
}

function drawUsbFan() {
  drawFan("usb", fan => {
    along(fan, 201, 98, 137, 10.5, "word title", "USB INFORMATION", "50%", "middle");
    ring(fan, 197, .8, 99, 136, "low");
    fans.usb = shape(fan, "g", {transform: "rotate(27.5)"});
  });
}

function showUsb({items}) {
  fans.usb.replaceChildren();
  const rows = items.length ? items.slice(0, MOST_DEVICES) : [{name: "No devices"}];
  rows.forEach(({name, drive, free, total}, n) => {
    const y = (n - (rows.length - 1) / 2) * 14.5 + 4;
    // Close to the reactor a fan is narrow.
    const x = Math.max(126, Math.abs(y - 4) * 2.62 + 20);
    const used = total ? ` ${Math.round(100 - free / total * 100)}%` : "";
    shape(fans.usb, "path", {d: `M${x} ${y - 7}v6l4 -3z`}, "solid-spark");
    const text = shape(fans.usb, "text", {x: x + 7, y, "font-size": 10}, "word");
    const words = drive ? `${drive} ${name}` : name;
    text.textContent = words + used;
    for (let left = words.length; left > 1 && text.getComputedTextLength() > 189 - x; left--) {
      text.textContent = `${words.slice(0, left).trimEnd()}…${used}`;
    }
  });
  // There the names are whole.
  const names = `USB: ${items.map(({name}) => name).join(", ") || "no devices"}`;
  get("fan-usb").setAttribute("aria-label", names);
  get("fan-usb").title = `${names}. Bluetooth and devices of Windows`;
}

// What the voice does. Python takes it apart into its tones, from the deepest to the sharpest, and sends some slices at
// a time. Everything here shows that sound and nothing else: without a voice it stands still.

function hearVoice({value, bands}) {
  if (document.hidden || idleTimer || !["listening", "speaking"].includes(body.dataset.state)) return;
  hear(bands ?? [Array(BANDS).fill(value * 5)], value / MOST_LEVEL, 1);
}

function hearRoom({bands}) {
  // Nobody has called Jarvis yet. It shows that it has ears, but no more than that.
  if (document.hidden || idleTimer || body.dataset.state !== "idle") return;
  hear(bands, 0, IN_THE_ROOM);
}

function hear(slices, loudness, strength) {
  Object.assign(sound, {slices, loudness, strength, cameAt: performance.now()});
  if (!calm.matches) return;
  levelTimer ||= setTimeout(drawLevel, Math.max(0, levelDrawn + CALM_LEVEL_EVERY - performance.now()));
}

function hearNothing() {
  // What is still to be seen of the voice sinks by itself.
  sound.slices = [];
  sound.loudness = 0;
}

function followVoice(seconds) {
  // Up at once and down slowly, as the needle of an instrument does. seconds: 0 puts everything where it belongs.
  const age = performance.now() - sound.cameAt;
  const at = Math.min(Math.floor(age / SLICE_TIME), sound.slices.length - 1);
  const slice = age < GONE_AFTER || calm.matches ? sound.slices[at] : null;
  const follow = (now, aim) => seconds ? now + (aim - now) * (1 - Math.exp(-seconds * (aim > now ? RISE : FALL))) : aim;
  let strongest = 0;
  for (let n = 0; n < BANDS; n++) {
    tones[n] = follow(tones[n], (slice?.[n] ?? 0) / 100 * sound.strength);
    peaks[n] = seconds ? Math.max(tones[n], peaks[n] - seconds * PEAK_FALL) : tones[n];
    strongest = Math.max(strongest, peaks[n]);
  }
  level = follow(level, slice ? sound.loudness : 0);
  const isMoving = Math.max(strongest, level) > .004;
  if (!isMoving) {
    level = 0;
    tones.fill(0);
    peaks.fill(0);
  }
  const [deep, middle, sharp] = [[0, 7], [7, 14], [14, BANDS]].map(([from, to]) => Math.max(...tones.slice(from, to)));
  Object.assign(sound, {deep, middle, sharp, isMoving});
}

function toneAt(list, bar) {
  // The deepest tone is at the bottom, the sharpest one at the top, and both sides are alike.
  const at = Math.min(bar, BARS - bar) / (BARS / 2) * (BANDS - 1);
  const below = Math.floor(at);
  return list[below] + (list[Math.min(below + 1, BANDS - 1)] - list[below]) * (at - below);
}

function drawLevel() {
  // For whatever isn't a movement: another state, another colour, another size of the window.
  clearTimeout(levelTimer);
  levelTimer = 0;
  levelDrawn = performance.now();
  const colours = getComputedStyle(body);
  for (const name of ["signal", "quiet", "spark"]) inks[name] = colours.getPropertyValue(`--${name}`);
  if (calm.matches || isResting()) followVoice(0);
  drawBars();
  drawTrace();
  moveWithVoice();
}

function canvasOf(id, wide, high) {
  // Gives back its brush, or nothing if it can't be seen.
  const canvas = get(id);
  const [width, height] = [wide, high].map(length => Math.round(length * devicePixelRatio));
  if (!width || !height) return null;
  if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, {width, height});
  return canvas.getContext("2d");
}

function drawBars() {
  const size = get("level").clientWidth;
  const brush = canvasOf("level", size, size);
  if (!brush) return;
  const unit = size * devicePixelRatio / 2 / BARS_REACH;
  brush.setTransform(unit, 0, 0, unit, BARS_REACH * unit, BARS_REACH * unit);
  brush.clearRect(-BARS_REACH, -BARS_REACH, 2 * BARS_REACH, 2 * BARS_REACH);
  const isAsking = body.dataset.state === "approval";
  const paths = {quiet: new Path2D(), signal: new Path2D(), spark: new Path2D()};
  for (let n = 0; n < BARS; n++) {
    const turn = n / BARS * 2 * Math.PI + Math.PI / 2;
    const [x, y] = [Math.cos(turn), Math.sin(turn)];
    const line = (path, from, to) => { path.moveTo(from * x, from * y); path.lineTo(to * x, to * y); };
    const loud = isAsking ? .5 : toneAt(tones, n);
    const lengthOf = strength => 2.5 + strength ** BAR_CURVE * LONGEST_BAR;
    if (loud > .02) line(paths.signal, BARS_FROM, BARS_FROM + lengthOf(loud));
    else line(paths.quiet, BARS_FROM, BARS_FROM + (n % 11 ? 2 : 4.5));
    const peak = isAsking ? 0 : toneAt(peaks, n);
    if (peak > .05) line(paths.spark, BARS_FROM + lengthOf(peak) + 2, BARS_FROM + lengthOf(peak) + 3.8);
  }
  for (const [name, width] of [["quiet", 1.6], ["signal", 3.4], ["spark", 3.4]]) {
    brush.lineWidth = width;
    brush.strokeStyle = inks[name];
    brush.stroke(paths[name]);
  }
}

function drawTrace() {
  // How loud it was, moment by moment. The newest is beside the name, and it runs outwards.
  const title = get("title");
  const [wide, high] = [title.clientWidth, title.clientHeight];
  const brush = canvasOf("trace", wide, high);
  if (!brush) return;
  brush.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, wide / 2 * devicePixelRatio, high / 2 * devicePixelRatio);
  brush.clearRect(-wide / 2, -high / 2, wide, high);
  const from = get("logo").offsetWidth / 2 + 14;
  const count = Math.min(trace.length, Math.floor((wide / 2 - from) / TRACE_STEP));
  brush.fillStyle = inks.signal;
  for (let n = 0; n < count; n++) {
    if (trace[n] < .02) continue;
    const tall = trace[n] * high * .46;
    brush.globalAlpha = (1 - n / count) ** .8;
    for (const x of [from + n * TRACE_STEP, -from - n * TRACE_STEP - 2]) brush.fillRect(x, -tall, 2, 2 * tall);
  }
  brush.globalAlpha = 1;
}

function runTrace(seconds) {
  sinceTrace += seconds;
  if (sinceTrace < TRACE_TIME) return;
  sinceTrace = Math.min(sinceTrace - TRACE_TIME, TRACE_TIME);
  trace.unshift(Math.max(...tones) * .55 + level * .45);
  trace.length = TRACE_LENGTH;
}

function moveWithVoice() {
  // Deep tones push the outer rings, sharp ones the inner blocks, and the ball grows with all of it.
  const [deep, middle, sharp] = calm.matches ? [0, 0, 0] : [sound.deep, sound.middle, sound.sharp];
  layers.disc.style.scale = (1 + .16 * level).toFixed(4);
  layers.outer.style.scale = (1 + .035 * deep).toFixed(4);
  layers.band.style.scale = (1 - .045 * middle).toFixed(4);
  layers.inner.style.scale = (1 + .09 * sharp).toFixed(4);
}

function isVoiceSeen() {
  return sound.isMoving || trace.some(height => height > 0);
}

function showVoice(seconds) {
  const wasSeen = isVoiceSeen();
  followVoice(seconds);
  runTrace(seconds);
  // When it is quiet, nothing has to be drawn.
  if (!wasSeen && !isVoiceSeen()) return;
  drawBars();
  drawTrace();
  moveWithVoice();
}

// Everything that moves: the rings, what is drawn in 3D, and the view that follows the mouse. All of it has one clock,
// because every picture costs the same however many things have moved in it.

// How many pictures a second: while something happens, while nothing does, and then on battery
const LIVELY = 30;
const QUIET = 20;
const SPARING = 15;
const REST_AFTER = 180000;
const STRONGEST_TURN = 9;
// One turn of each ring in seconds, and how much faster they are in each state
const TURNS = {outer: 90, band: -70, sweep: 50, inner: -36};
const SPEEDS = {starting: 3, idle: 1, listening: 3, speaking: 4, thinking: 12};
const FASTER_WITH_VOICE = 14;
const CHASE_TURN = 1.2;
const FIGURE_TURN = 14;
// The light that runs along the line beside the name: how often, and how long it takes
const FLARE_EVERY = 11;
const FLARE_TIME = 4;
const FLARE_WAY = 48;
// How far the boxes move against the reactor, in points
const NEARNESS = {left: 7, rail: 9, second: 4, links: -4, weather: 4, right: 7, project: 5, dock: 9, title: -5};

const aim = {x: 0, y: 0};
const view = {x: 0, y: 0};
// How bright the arms and the legs of the figure are
const limbs = {arms: 0, legs: 0};
// Other windows hide all of this one.
let isBehind = false;
let isPlaced = false;
let lastSign = 0;
let space = null;
let figure = null;
let nextPicture = 0;
let paintedAt = 0;
let sceneTime = 0;
let turned = 0;
let pace = 1;
let busy = 0;
let heart = .35;

function isResting() {
  // Nothing moves in a window that nobody sees, nor on battery once nobody has been here for a while.
  if (document.hidden || isBehind) return true;
  return isOnBattery && body.dataset.state === "idle" && performance.now() - lastSign > REST_AFTER;
}

function startScene() {
  space = makeSpace(get("space"));
  get("space").hidden = !space;
  document.documentElement.classList.toggle("plain", !space);
  if (space) followLook(() => space.recolour({neon: colourOf("--neon"), spark: colourOf("--spark"), dark: colourOf("--bg")}));
  figure = makeFigure(get("figure"));
  followLook(() => {
    const neon = colourOf("--neon");
    figure.recolour({neon, spark: colourOf("--spark"), bright: lighter(neon, .6), dark: neon.map(part => part * .09)});
  });
  addEventListener("pointermove", event => {
    aim.x = event.clientX / innerWidth * 2 - 1;
    aim.y = event.clientY / innerHeight * 2 - 1;
    giveSign();
  }, {passive: true});
  addEventListener("keydown", giveSign);
  document.addEventListener("pointerleave", () => { aim.x = aim.y = 0; });
  resizeScene();
  wakeScene();
}

function resizeScene() {
  space?.resize();
  figure.resize();
  paintScene(0);
}

function giveSign() {
  // Somebody is here, or something happens.
  lastSign = performance.now();
  wakeScene();
}

function wakeScene() {
  if (figure && !document.hidden) nextPicture ||= setTimeout(moveScene);
}

function moveScene() {
  // A timer and not requestAnimationFrame, which would come sixty times a second. These things turn slowly, and with
  // fewer pictures they look the same.
  const time = performance.now();
  paintScene(Math.min(time - paintedAt, 100) / 1000);
  paintedAt = time;
  // Whoever wants less motion gets one still picture for each thing that happens.
  const goesOn = !calm.matches && !isResting();
  nextPicture = goesOn ? setTimeout(moveScene, 1000 / picturesNow() - (performance.now() - time)) : 0;
}

function picturesNow() {
  if (body.dataset.state !== "idle" || isVoiceSeen() || Math.hypot(aim.x - view.x, aim.y - view.y) > .01) return LIVELY;
  return isOnBattery ? SPARING : QUIET;
}

function paintScene(seconds) {
  const {state} = body.dataset;
  const near = Math.min(1, seconds * 5);
  if (seconds) showVoice(seconds);
  pace += ((SPEEDS[state] ?? 0) + level * FASTER_WITH_VOICE - pace) * near;
  turned += seconds * pace;
  busy += ((state === "thinking" ? 1 : state === "starting" ? .5 : 0) - busy) * Math.min(1, seconds * 2.5);
  heart = .35 + level * .65;
  sceneTime += seconds * (1 + busy * 2);
  for (const name in TURNS) turnLayer(name, turned / TURNS[name]);
  if (state === "thinking") turnLayer("chase", sceneTime / CHASE_TURN);
  moveFlare();
  moveView(near);
  if (!isCalm()) figure.paint(sceneTime / FIGURE_TURN * 2 * Math.PI, {heart, ...limbs});
  space?.paint(sceneTime, {...reactor(), tiltX: view.x, tiltY: view.y, level, busy});
}

function turnLayer(name, turns) {
  layers[name].style.rotate = `${(turns % 1 * 360).toFixed(2)}deg`;
}

function moveFlare() {
  const flare = get("flare");
  const way = sceneTime % FLARE_EVERY / FLARE_TIME;
  flare.style.opacity = Math.max(0, Math.min(way * 5, (1 - way) * 5, .9)).toFixed(2);
  if (way < 1) flare.style.translate = `${(way * way * (3 - 2 * way) * FLARE_WAY).toFixed(2)}rem`;
}

function moveView(near) {
  const [x, y] = calm.matches ? [0, 0] : [aim.x - view.x, aim.y - view.y];
  if (Math.hypot(x, y) < .002 && isPlaced) return;
  view.x += x * near;
  view.y += y * near;
  place3d();
}

function place3d() {
  isPlaced = true;
  // In the calm view nothing goes along with the mouse, so that all of it stays in line.
  const {x, y} = isCalm() ? {x: 0, y: 0} : view;
  get("stage").style.transform = `rotateX(${(-y * STRONGEST_TURN * .7).toFixed(2)}deg) rotateY(${(x * STRONGEST_TURN).toFixed(2)}deg)`;
  for (const id in NEARNESS) {
    get(id).style.translate = `${(-x * NEARNESS[id]).toFixed(1)}px ${(-y * NEARNESS[id] * .6).toFixed(1)}px`;
  }
}

function reactor() {
  // Where the space behind has its middle
  const core = get("ring").getBoundingClientRect();
  return {x: core.x + core.width / 2, y: core.y + core.height / 2, radius: core.width / 2};
}
