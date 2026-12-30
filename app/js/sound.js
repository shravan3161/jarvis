// Sound as numbers: playing it, changing its sample rate, and how loud it is.

const TAPS = 16;
const MOST_LEVEL = 20;
const FINENESS = 256;

let context = null;
let resting = 0;

export function player() {
  // The one place everything is heard through. A phone lets it start only while it is being touched: see unlock().
  context ??= new AudioContext({latencyHint: "interactive"});
  clearTimeout(resting);
  if (context.state !== "running") context.resume().catch(() => {});
  return context;
}

export function restPlayer() {
  // A player that runs costs battery, also when nothing is heard.
  clearTimeout(resting);
  resting = setTimeout(() => context?.suspend().catch(() => {}), 15_000);
}

export function unlock() {
  if (!window.AudioContext) return;
  player();
  restPlayer();
}

export function useSound(type) {
  // Only Safari has this. "playback" is heard with the silent switch on, and "play-and-record" goes with the microphone.
  try {
    if (navigator.audioSession) navigator.audioSession.type = type;
  } catch {
    // An older one without this type goes on as it is.
  }
}

export class Resampler {
  // Changes the sample rate of a sound that comes in pieces, without a seam between them.
  #step;
  #reach;
  #kernel;
  #kept;
  #at;

  constructor(from, to) {
    this.#step = from / to;
    // What the lower rate can't hold would come back as a hiss, so it is taken out on the way.
    const cut = Math.min(1, to / from) * .94;
    this.#reach = Math.ceil(TAPS / 2 / cut);
    this.#kernel = Float32Array.from({length: this.#reach * FINENESS + 2}, (_, n) => {
      const x = n / FINENESS;
      if (x >= this.#reach) return 0;
      const wave = x ? Math.sin(Math.PI * cut * x) / (Math.PI * x) : cut;
      return wave * (.5 + .5 * Math.cos(Math.PI * x / this.#reach));
    });
    this.#kept = new Float32Array(this.#reach);
    this.#at = this.#reach;
  }

  push(samples) {
    const all = new Float32Array(this.#kept.length + samples.length);
    all.set(this.#kept);
    all.set(samples, this.#kept.length);
    const last = all.length - this.#reach - 1;
    const count = Math.max(0, Math.floor((last - this.#at) / this.#step) + 1);
    const result = new Float32Array(count);
    for (let n = 0; n < count; n++) {
      const place = this.#at + n * this.#step;
      const first = Math.ceil(place - this.#reach);
      let sum = 0;
      for (let at = Math.max(0, first); at < place + this.#reach; at++) {
        const x = Math.abs(at - place) * FINENESS;
        const below = Math.floor(x);
        sum += all[at] * (this.#kernel[below] + (this.#kernel[below + 1] - this.#kernel[below]) * (x - below));
      }
      result[n] = sum;
    }
    const next = this.#at + count * this.#step;
    const from = Math.max(0, Math.floor(next) - this.#reach);
    this.#kept = all.slice(from);
    this.#at = next - from;
    return result;
  }

  flush() {
    // What is still inside, because each sample needs a few that come after it
    return this.push(new Float32Array(this.#reach + 1));
  }
}

export function toPcm(samples) {
  // 16-bit numbers, the lower byte first
  const bytes = new DataView(new ArrayBuffer(samples.length * 2));
  samples.forEach((sample, n) => bytes.setInt16(n * 2, Math.round(Math.max(-1, Math.min(1, sample)) * 32767), true));
  return new Uint8Array(bytes.buffer);
}

export function fromPcm(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  return Float32Array.from({length: bytes.byteLength >> 1}, (_, n) => view.getInt16(n * 2, true) / 32768);
}

export function loudness(samples) {
  // In decibels: 0 is as loud as it gets, and a quiet room is at about -60.
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return 10 * Math.log10(sum / Math.max(1, samples.length) + 1e-10);
}

// For the rings: from 0, a quiet room, to 20, somebody speaking up
export const levelOf = samples => Math.max(0, Math.min(1, (loudness(samples) + 52) / 40)) * MOST_LEVEL;

export function joined(pieces, Kind) {
  const all = new Kind(pieces.reduce((sum, piece) => sum + piece.length, 0));
  let at = 0;
  for (const piece of pieces) {
    all.set(piece, at);
    at += piece.length;
  }
  return all;
}

export function base64(bytes) {
  let text = "";
  for (let at = 0; at < bytes.length; at += 0x8000) text += String.fromCharCode(...bytes.subarray(at, at + 0x8000));
  return btoa(text);
}

export function ring(rounds) {
  // Three soft bells every two seconds. Returns what ends it.
  const {currentTime} = player();
  const out = context.createGain();
  out.gain.value = .5;
  out.connect(context.destination);
  const bells = [];
  for (let round = 0; round < rounds; round++) {
    for (const [n, height] of [[0, 880], [1, 1108.7], [2, 1318.5]]) {
      const at = currentTime + .05 + round * 2 + n * .22;
      const bell = context.createOscillator();
      const loud = context.createGain();
      bell.frequency.value = height;
      loud.gain.setValueAtTime(0, at);
      loud.gain.linearRampToValueAtTime(.6, at + .01);
      loud.gain.exponentialRampToValueAtTime(.001, at + .9);
      bell.connect(loud).connect(out);
      bell.start(at);
      bell.stop(at + 1);
      bells.push(bell);
    }
  }
  return () => {
    bells.forEach(bell => bell.stop());
    out.disconnect();
    restPlayer();
  };
}
