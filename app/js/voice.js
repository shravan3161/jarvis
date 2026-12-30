// Speaking: one sentence after the other, with ElevenLabs or with the voice the device has itself.

import {canSpeak} from "./device.js";
import {ElevenFailed, SPOKEN_RATE, speech} from "./eleven.js";
import {hasDevanagari, languageOf} from "./language.js";
import {elevenProblem} from "./problems.js";
import {fromPcm, joined, levelOf, player, Resampler, restPlayer, useSound} from "./sound.js";
import {deviceVoices} from "./voices.js";
import {wait} from "./dom.js";

const FIRST_BREATH = .06;
const FIRST_PIECE = .12;
const NEXT_PIECE = .3;
const STANDS_STILL = 3000;
// The next sentence is fetched while the last one is still heard, but not all of them at once: they cost credit, and the
// owner may have heard enough.
const AHEAD = 3;
// These go away by themselves, so ElevenLabs is asked again after a while.
const PASSING = new Set(["offline", "timeout", "busy", "server"]);
const TRY_AGAIN_AFTER = 60_000;

export class Voice {
  isSpeaking = false;

  #settings;
  #onChange;
  #onProblem;
  #queue = [];
  #before = "";
  #stopper = null;
  #out = null;
  #sources = new Set();
  #until = 0;
  #levels = [];
  #elevenFrom = 0;

  constructor({settings, onChange, onProblem}) {
    // settings: what holds elevenKey, elevenVoice and deviceVoices. onChange: speaking has begun or is over.
    this.#settings = settings;
    this.#onChange = onChange;
    this.#onProblem = onProblem;
    // Some browsers only begin to look for their voices when they are asked.
    if (canSpeak) window.speechSynthesis.getVoices();
  }

  get usesEleven() {
    return Boolean(this.#settings.elevenKey && this.#settings.elevenVoice?.id) && Date.now() >= this.#elevenFrom;
  }

  get speaksHindi() {
    return this.usesEleven || deviceVoices("hi").length > 0;
  }

  tryElevenAgain() {
    this.#elevenFrom = 0;
  }

  unlock() {
    // An iPhone lets a page speak only after it has spoken once while it was being touched.
    if (canSpeak && !this.isSpeaking) window.speechSynthesis.speak(new SpeechSynthesisUtterance(""));
  }

  say(text) {
    this.#queue.push(text);
    if (!this.#stopper) this.#run();
  }

  stop() {
    this.#queue.length = 0;
    this.#stopper?.abort();
    this.#stopper = null;
    for (const source of this.#sources) source.stop();
    this.#sources.clear();
    if (canSpeak) window.speechSynthesis.cancel();
    this.#finish();
  }

  level() {
    // How loud the sound is that is heard at this moment, from 0 to 20. The voice of the device doesn't tell.
    const now = this.#out?.context.currentTime ?? 0;
    while (this.#levels.length > 1 && this.#levels[1].at <= now) this.#levels.shift();
    const [first] = this.#levels;
    return this.isSpeaking && first?.at <= now ? first.value : 0;
  }

  async #run() {
    const stopper = this.#stopper = new AbortController();
    this.isSpeaking = true;
    this.#onChange();
    this.#before = "";
    while (this.#queue.length && !stopper.signal.aborted) {
      await this.#hearUntil(AHEAD, stopper.signal);
      if (stopper.signal.aborted) return;
      const text = this.#queue.shift();
      try {
        if (this.usesEleven) await this.#sayWithEleven(text, stopper.signal);
        else await this.#sayOnDevice(text, stopper.signal);
      } catch (error) {
        if (stopper.signal.aborted) return;
        if (error instanceof ElevenFailed) this.#goWithoutEleven(error, text);
      }
      await this.#hearUntil(0, stopper.signal);
    }
    if (this.#stopper !== stopper) return;
    this.#stopper = null;
    this.#finish();
  }

  #finish() {
    if (!this.isSpeaking) return;
    this.isSpeaking = false;
    this.#until = 0;
    this.#levels.length = 0;
    useSound("auto");
    restPlayer();
    this.#onChange();
  }

  async #hearUntil(left, signal) {
    // Waits until no more than this many seconds are left to hear. At the end, more to say may come while it waits.
    let [seen, since] = [-1, performance.now()];
    while (!signal.aborted && this.#until && (left || !this.#queue.length)) {
      const now = this.#out.context.currentTime;
      if (now >= this.#until - left) return;
      if (now !== seen) [seen, since] = [now, performance.now()];
      // The browser doesn't let it be heard, or a phone call has taken the sound away.
      else if (performance.now() - since > STANDS_STILL) return;
      await wait(Math.min(80, (this.#until - left - now) * 1000 + 10));
    }
  }

  #goWithoutEleven({code}, text) {
    this.#elevenFrom = Date.now() + (PASSING.has(code) ? TRY_AGAIN_AFTER : Number.MAX_SAFE_INTEGER / 2);
    this.#onProblem(elevenProblem(code, "speak", canSpeak ? "speaks with the voice of this device" : "answers in writing"));
    this.#queue.unshift(text);
  }

  // With ElevenLabs

  async #sayWithEleven(text, signal) {
    useSound("playback");
    const context = player();
    this.#out ??= new GainNode(context);
    this.#out.connect(context.destination);
    const resampler = new Resampler(SPOKEN_RATE, context.sampleRate);
    let half = new Uint8Array();
    let pieces = [];
    let seconds = 0;
    let hasSound = false;
    const play = samples => {
      if (samples.length) this.#schedule(context, samples);
      hasSound = true;
    };
    for await (const bytes of speech(this.#settings.elevenKey, this.#settings.elevenVoice.id, text, this.#before, signal)) {
      // A piece can end in the middle of a sample.
      const all = new Uint8Array(half.length + bytes.length);
      all.set(half);
      all.set(bytes, half.length);
      half = all.slice(all.length & ~1);
      const samples = resampler.push(fromPcm(all.subarray(0, all.length & ~1)));
      pieces.push(samples);
      seconds += samples.length / context.sampleRate;
      if (seconds < (hasSound ? NEXT_PIECE : FIRST_PIECE)) continue;
      play(joined(pieces, Float32Array));
      [pieces, seconds] = [[], 0];
    }
    play(joined([...pieces, resampler.flush()], Float32Array));
    this.#before = text;
  }

  #schedule(context, samples) {
    const buffer = context.createBuffer(1, samples.length, context.sampleRate);
    buffer.copyToChannel(samples, 0);
    const source = new AudioBufferSourceNode(context, {buffer});
    source.connect(this.#out);
    const at = Math.max(this.#until, context.currentTime + (this.#until < context.currentTime ? FIRST_BREATH : 0));
    source.start(at);
    this.#until = at + buffer.duration;
    this.#sources.add(source);
    source.onended = () => this.#sources.delete(source);
    const size = Math.round(context.sampleRate / 20);
    for (let from = 0; from < samples.length; from += size) {
      this.#levels.push({at: at + from / context.sampleRate, value: levelOf(samples.subarray(from, from + size))});
    }
  }

  // With the voice of the device

  async #sayOnDevice(text, signal) {
    if (!canSpeak) return;
    const isHindi = hasDevanagari(text) || languageOf(text) === "hi";
    const voice = this.#deviceVoice(isHindi ? "hi" : "en");
    // A voice that doesn't know the letters would read out nothing, or their names. The answer is on the screen.
    if (!voice && hasDevanagari(text)) return;
    const said = new SpeechSynthesisUtterance(text);
    if (voice) said.voice = voice;
    said.lang = voice?.lang ?? (isHindi ? "hi-IN" : "en-GB");
    let isOver = false;
    said.onend = said.onerror = () => { isOver = true; };
    window.speechSynthesis.speak(said);
    let silent = 0;
    while (!isOver && !signal.aborted && silent < 15) {
      await wait(60);
      // Some browsers forget to say that they have finished.
      silent = window.speechSynthesis.speaking || window.speechSynthesis.pending ? 0 : silent + 1;
    }
  }

  #deviceVoice(language) {
    const voices = deviceVoices(language);
    return voices.find(voice => voice.voiceURI === this.#settings.deviceVoices?.[language]) ?? voices[0]
      ?? (language === "hi" ? deviceVoices("en-in")[0] : null) ?? null;
  }
}
