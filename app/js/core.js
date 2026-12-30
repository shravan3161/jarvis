// The rings in the middle, as in the PC version (jarvis/ui/core.js). Angles are in degrees from the top, clockwise. The
// picture is 400 wide, with 0 0 in its middle.

import {get} from "./dom.js";

const SVG = "http://www.w3.org/2000/svg";
const SPEEDS = {starting: 3, idle: 1, listening: 3, speaking: 4, thinking: 12};
const TURNING = ["outer", "band", "sweep", "inner"];
const TICKS = 96;
const MOST_LEVEL = 20;
const CALM_LEVEL_EVERY = 250;

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const layers = {};
let level = 0;
let drawnAt = 0;

function shape(parent, tag, attributes, className) {
  const drawn = document.createElementNS(SVG, tag);
  for (const name in attributes) drawn.setAttribute(name, attributes[name]);
  if (className) drawn.setAttribute("class", className);
  parent.append(drawn);
  return drawn;
}

function point(radius, angle) {
  const turn = (angle - 90) * Math.PI / 180;
  return `${(radius * Math.cos(turn)).toFixed(2)} ${(radius * Math.sin(turn)).toFixed(2)}`;
}

function arc(radius, from, to) {
  return `M${point(radius, from)}A${radius} ${radius} 0 ${to - from > 180 ? 1 : 0} 1 ${point(radius, to)}`;
}

export function drawCore() {
  for (const layer of ["still", ...TURNING, "chase", "disc"]) layers[layer] = document.querySelector(`#ring .${layer}`);
  const ring = (layer, radius, width, from, to, kind) => {
    shape(layers[layer], "path", {d: arc(radius, from, to), "stroke-width": width}, kind);
  };
  const circle = (layer, r, width, kind) => shape(layers[layer], "circle", {r, "stroke-width": width}, kind);
  const across = (layer, inside, outside, angle, width, kind) => {
    const d = `M${point(inside, angle)}L${point(outside, angle)}`;
    shape(layers[layer], "path", {d, "stroke-width": width}, kind);
  };

  // What stands still: two fine circles, and the red mark that is there while the microphone is on
  circle("still", 198, 1, "low");
  circle("still", 146, .8, "deep");
  ring("still", 126.5, 2.4, -58, 6, "ear");
  shape(layers.still, "path", {
    d: `${arc(127, -84, -61)}L${point(137, -59)}A137 137 0 0 0 ${point(137, -80)}Z`, "stroke-width": 2.2,
  }, "ear");

  // The frame outside
  circle("outer", 189, 1, "low");
  for (const [from, to, width, kind] of [
    [-14, 8, 8, "mid"], [8, 32, 3, "bright"], [38, 56, 10, "mid"], [70, 112, 2.5, "mid"], [120, 126, 9, "bright"],
    [140, 196, 4, "mid"], [203, 226, 9, "low"], [240, 290, 2.5, "mid"], [296, 322, 7, "mid"],
  ]) ring("outer", 193, width, from, to, kind);
  for (let angle = 10; angle < 32; angle += 1.6) across("outer", 184, 190, angle, 1.6, "mid");
  for (let angle = 142; angle < 162; angle += 2.4) across("outer", 197, 201, angle, 1.4, "bright");

  // The wide band, which looks like many small cells
  ring("band", 135, 22, 92, 296, "mid");
  ring("band", 135, 22, 50, 88, "low");
  for (let angle = 98; angle < 296; angle += 6) across("band", 124, 146, angle, 1.2, "cut");
  for (const radius of [129, 135, 141]) ring("band", radius, .7, 92, 296, "cut");
  ring("band", 147.5, 2, 92, 176, "bright");
  across("band", 122, 150, 296, 3, "bright");

  // The bright ring with its notches
  const glowing = shape(layers.sweep, "g", {filter: "url(#glow)"});
  shape(glowing, "path", {d: arc(111, 5, 352), "stroke-width": 11}, "bright");
  for (const [from, to] of [[16, 27], [38, 44], [150, 214], [298, 312]]) {
    shape(glowing, "path", {d: arc(112, from, to), "stroke-width": 17}, "bright");
  }
  for (const [from, to] of [[70, 128], [232, 284]]) ring("sweep", 111, 4, from, to, "cut");
  for (const angle of [84, 99, 114, 246, 258, 270]) across("sweep", 107, 115, angle, 2.4, "mid");

  // The fine arcs inside
  for (const [radius, from, to, width, kind] of [
    [96, 20, 130, 1.4, "mid"], [96, 158, 262, 1.4, "low"], [89, -58, 62, 3.4, "mid"], [89, 96, 150, 3.4, "low"],
    [89, 196, 236, 1.6, "bright"], [81, 60, 196, 1.2, "mid"], [81, 214, 332, 2.6, "low"], [74, -30, 34, 1.4, "bright"],
  ]) ring("inner", radius, width, from, to, kind);
  for (const angle of [62, 196, 332]) {
    const [cx, cy] = point(81, angle).split(" ");
    shape(layers.inner, "circle", {cx, cy, r: 2.6}, "dot");
  }

  // What runs round while Jarvis is thinking
  for (let n = 0; n < 16; n++) {
    shape(layers.chase, "path", {d: `M${point(154, n * 3.75)}L${point(180, n * 3.75)}`, "stroke-width": 3, opacity: n / 16}, "bright");
  }

  // The ball
  shape(layers.disc, "circle", {r: 62, filter: "url(#soft)"}, "halo");
  shape(layers.disc, "circle", {r: 66, fill: "url(#pit)", "stroke-width": 1.4}, "mid");
  shape(layers.disc, "path", {d: arc(33, -52, 62), "stroke-width": 23}, "first");
  shape(layers.disc, "path", {d: arc(33, 65, 184), "stroke-width": 23}, "other");
  shape(layers.disc, "path", {d: arc(33, 187, 305), "stroke-width": 23}, "other");
  circle("disc", 45, 1.6, "bright");
  shape(layers.disc, "circle", {r: 21, fill: "url(#ball)", "stroke-width": 0});

  new ResizeObserver(drawLevel).observe(get("ring"));
  document.addEventListener("visibilitychange", turnRings);
  calm.addEventListener("change", turnRings);
}

function drawLevel() {
  // The ticks light up on both sides alike, from the bottom to the top, as far as the voice is loud.
  drawnAt = performance.now();
  const canvas = get("level");
  const size = Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 3));
  if (!size) return;
  if (canvas.width !== size) canvas.width = canvas.height = size;
  const brush = canvas.getContext("2d");
  brush.setTransform(size / 400, 0, 0, size / 400, size / 2, size / 2);
  brush.clearRect(-200, -200, 400, 400);
  const colours = getComputedStyle(canvas);
  const lit = level / MOST_LEVEL * TICKS / 2;
  for (const isLit of [false, true]) {
    brush.beginPath();
    for (let n = 0; n < TICKS; n++) {
      if (Math.min(n + .5, TICKS - n - .5) < lit !== isLit) continue;
      const turn = (n + .5) / TICKS * 2 * Math.PI + Math.PI / 2;
      const [inside, outside] = isLit ? [153, 182] : n % 6 === 3 ? [156, 176] : [160, 172];
      brush.moveTo(inside * Math.cos(turn), inside * Math.sin(turn));
      brush.lineTo(outside * Math.cos(turn), outside * Math.sin(turn));
    }
    brush.lineWidth = isLit ? 3.4 : 1.8;
    brush.strokeStyle = isLit ? colours.color : colours.outlineColor;
    brush.stroke();
  }
  layers.disc.style.transform = `scale(${1 + .009 * level})`;
}

export function redrawLevel() {
  if (layers.disc) drawLevel();
}

export function showLevel(value) {
  // value: from 0 to 20
  if (value === level || (value && calm.matches && performance.now() - drawnAt < CALM_LEVEL_EVERY)) return;
  level = value;
  drawLevel();
}

export function showState(state) {
  // Everything on the page takes its colour from this.
  if (document.body.dataset.state === state) return;
  document.body.dataset.state = state;
  level = 0;
  drawLevel();
  turnRings();
}

function turnRings() {
  // Nothing turns in a window that nobody sees, or when the owner has asked their device for less motion.
  const speed = document.hidden || calm.matches ? 0 : SPEEDS[document.body.dataset.state] ?? 0;
  for (const animation of TURNING.flatMap(name => layers[name].getAnimations())) {
    if (speed) {
      animation.playbackRate = speed;
      animation.play();
    } else {
      animation.pause();
    }
  }
}
