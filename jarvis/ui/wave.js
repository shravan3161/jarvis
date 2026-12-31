// The waveform beside the input: five bars that move with the voice. Python takes the voice apart into its tones, from the
// deepest to the sharpest, and sends some slices at a time. The bars show that sound and nothing else, and once it is quiet
// nothing is drawn any more.

const BANDS = 22;
// In milliseconds: how long a slice of the sound lasts, and when the last one is over although nothing has come after it
const SLICE_TIME = 40;
const GONE_AFTER = 300;
// How fast the bars follow the voice, up and down
const RISE = 45;
const FALL = 10;
// Nobody has called Jarvis yet. It shows that it has ears, but no more than that.
const IN_THE_ROOM = .4;
const PICTURES = 30;
// Whoever wants less motion gets a new picture only so often.
const STILL_LEVEL_EVERY = 250;
// A short silence is a part of what is said, so the bars wait before they stand as they do at rest.
const LINGERS = 5000;
const REST_AFTER = 180000;
// Which tones move the bars. The deepest are in the middle, where a voice has most of its strength.
const WAVE = [15, 9, 4, 7, 12];
const WAVE_AT_REST = [.25, .55, .85, .45, .25];

const sound = {slices: [], cameAt: 0, strength: 1, isMoving: false, movedAt: -LINGERS};
const tones = Array(BANDS).fill(0);
let isOnBattery = false;
// Other windows hide all of this one.
let isBehind = false;
let lastSign = 0;
let levelDrawn = 0;
let levelTimer = 0;
let nextPicture = 0;
let paintedAt = 0;

function hearVoice({value, bands}) {
  if (idleTimer || !["listening", "speaking"].includes(body.dataset.state)) return;
  hear(bands ?? [Array(BANDS).fill(value * 5)], 1);
}

function hearRoom({bands}) {
  if (idleTimer || body.dataset.state !== "idle") return;
  hear(bands, IN_THE_ROOM);
}

function hear(slices, strength) {
  if (isResting()) return;
  Object.assign(sound, {slices, strength, cameAt: performance.now()});
  if (calm.matches) levelTimer ||= setTimeout(drawLevel, Math.max(0, levelDrawn + STILL_LEVEL_EVERY - performance.now()));
  else nextPicture ||= setTimeout(moveWave);
}

function hearNothing() {
  // What is still to be seen of the voice sinks by itself.
  sound.slices = [];
}

function followVoice(seconds) {
  // Up at once and down slowly, as the needle of an instrument does. seconds: 0 puts everything where it belongs.
  const now = performance.now();
  const age = now - sound.cameAt;
  const at = Math.min(Math.floor(age / SLICE_TIME), sound.slices.length - 1);
  const slice = age < GONE_AFTER || calm.matches ? sound.slices[at] : null;
  for (let n = 0; n < BANDS; n++) {
    const aim = (slice?.[n] ?? 0) / 100 * sound.strength;
    tones[n] = seconds ? tones[n] + (aim - tones[n]) * (1 - Math.exp(-seconds * (aim > tones[n] ? RISE : FALL))) : aim;
  }
  sound.isMoving = Math.max(...tones) > .004;
  if (sound.isMoving) sound.movedAt = now;
  else tones.fill(0);
}

function isVoiceSeen() {
  return sound.isMoving || performance.now() - sound.movedAt < LINGERS;
}

function drawLevel() {
  // For whatever isn't a movement, such as another state.
  clearTimeout(levelTimer);
  levelTimer = 0;
  levelDrawn = performance.now();
  if (calm.matches || isResting()) followVoice(0);
  drawWave();
}

function drawWave() {
  [...get("wave").children].forEach((bar, n) => {
    bar.style.scale = `1 ${Math.min(1, isVoiceSeen() ? .2 + tones[WAVE[n]] * .9 : WAVE_AT_REST[n]).toFixed(3)}`;
  });
}

function moveWave() {
  const time = performance.now();
  followVoice(Math.min(time - paintedAt, 100) / 1000);
  paintedAt = time;
  drawWave();
  // What has just come may begin with silence.
  const goesOn = isVoiceSeen() || (sound.slices.length > 0 && time - sound.cameAt < GONE_AFTER);
  nextPicture = goesOn ? setTimeout(moveWave, 1000 / PICTURES - (performance.now() - time)) : 0;
}

function isResting() {
  // Nothing moves in a window that nobody sees, nor on battery once nobody has been here for a while.
  if (document.hidden || isBehind) return true;
  return isOnBattery && body.dataset.state === "idle" && performance.now() - lastSign > REST_AFTER;
}

function giveSign() {
  // Somebody is here, or something happens.
  lastSign = performance.now();
}
