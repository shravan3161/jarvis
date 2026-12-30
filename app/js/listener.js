// Listening: which ear is used, and what a press means. A short touch listens until the owner has finished; a long one
// listens as long as it lasts.

import {canRecord, isIOS, Recognition} from "./device.js";
import {DeviceEar, LiveEar} from "./ear.js";
import {earProblem} from "./problems.js";

export const HOLD_AFTER = 400;

export class Listener {
  // idle, opening or open
  state = "idle";

  #settings;
  #calls;
  #ear = null;

  constructor(settings, calls) {
    // calls: onChange(), onLevel(value), onWords(text), onSaid(text, heardAs), onProblem(problem), onNothing(wasAsked)
    this.#settings = settings;
    this.#calls = calls;
  }

  get kind() {
    // "eleven", "device", or null if this browser has neither
    if (this.#settings.elevenKey && canRecord && !this.#settings.elevenCannotHear) return "eleven";
    return Recognition ? "device" : null;
  }

  get canHold() {
    // The recognition of an iPhone must not be cut short, or it hears nothing the next time.
    return this.kind === "eleven" || !isIOS;
  }

  get isHeld() {
    return Boolean(this.#ear?.isHeld);
  }

  get isOn() {
    return this.state !== "idle";
  }

  start({isHeld, wasAsked = false}) {
    // wasAsked: Jarvis has asked something and waits for the answer. Silence is no reason to complain then.
    if (this.#ear) return;
    if (!this.kind) return this.#calls.onProblem(earProblem("no_ears"));
    const calls = {
      onOpen: () => { this.#set("open"); },
      onLevel: value => this.#calls.onLevel(value),
      onWords: text => this.#calls.onWords(text),
      onDone: result => this.#finish(ear, result, wasAsked),
    };
    const ear = this.kind === "eleven" ? new LiveEar(this.#settings.elevenKey, calls) : new DeviceEar(this.#settings.language, calls);
    this.#ear = ear;
    ear.isHeld = isHeld;
    this.#set("opening");
    ear.start();
  }

  letGoAtOnce() {
    // The touch was short, so from now on a pause ends it.
    if (this.#ear) {
      this.#ear.isHeld = false;
      this.#ear.wake();
    }
    this.#calls.onChange();
  }

  finish() {
    this.#ear?.release();
    this.#calls.onChange();
  }

  cancel() {
    this.#ear?.cancel();
  }

  #finish(ear, {text, heardAs, problem, isCancelled}, wasAsked) {
    if (this.#ear !== ear) return;
    this.#ear = null;
    // Another key helps, but not another try with this one.
    if (problem?.isFinal && Recognition) this.#settings.elevenCannotHear = true;
    this.#set("idle");
    if (problem) this.#calls.onProblem(problem);
    else if (text) this.#calls.onSaid(text, heardAs);
    else if (!isCancelled) this.#calls.onNothing(wasAsked);
  }

  #set(state) {
    this.state = state;
    this.#calls.onChange();
  }
}
