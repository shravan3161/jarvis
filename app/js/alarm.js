// What is still to come, as small signs at the top, and what happens when the time is up.

import {apart, get, icon, make, makeButton, wait} from "./dom.js";
import {reminderLine, timerLine} from "./lines.js";
import {timeLeft, whenDue} from "./reminders.js";
import {ring} from "./sound.js";
import {closeButton} from "./view.js";

const LATER = 5 * 60_000;
const BEFORE_THE_WORDS = 3200;
const ROUNDS = 28;

export class Alarm {
  #reminders = null;
  #calls;
  #due = [];
  #stopRinging = null;
  #ticking = 0;

  constructor(calls) {
    // calls: onRing() makes everything else quiet. say(line) reads a line aloud. isSpeaking()
    this.#calls = calls;
    const box = get("alarm");
    box.addEventListener("cancel", event => { event.preventDefault(); this.#close(); });
    document.addEventListener("visibilitychange", () => this.draw());
  }

  watch(reminders) {
    this.#reminders = reminders;
    this.draw();
  }

  draw() {
    // The signs at the top, once a second while there is a timer
    clearTimeout(this.#ticking);
    const items = this.#reminders?.all ?? [];
    const list = get("timers");
    list.hidden = !items.length;
    if (document.hidden) return;
    list.replaceChildren(...items.map(item => {
      const line = make("li");
      const isTimer = item.kind === "timer";
      line.append(icon(isTimer ? "clock" : "bell"), make("b", "", isTimer ? timeLeft(item.at) : whenDue(item.at)),
        ...(item.text ? [apart(item.text)] : []),
        closeButton(`Take away: ${item.text || "timer"}`, () => this.#reminders.remove(item.id)));
      return line;
    }));
    if (items.some(item => item.kind === "timer")) this.#ticking = setTimeout(() => this.#tick(items), 1000 - Date.now() % 1000);
  }

  #tick(items) {
    // Only the numbers change, so that a finger on a button isn't disturbed.
    const lines = get("timers").children;
    items.forEach((item, n) => { if (item.kind === "timer") lines[n].querySelector("b").textContent = timeLeft(item.at); });
    if (!document.hidden) this.#ticking = setTimeout(() => this.#tick(items), 1000 - Date.now() % 1000);
  }

  ring(item) {
    this.#due.push(item);
    if (!get("alarm").open) this.#showNext();
  }

  async #showNext() {
    const [item] = this.#due;
    if (!item) return;
    this.#calls.onRing();
    const isTimer = item.kind === "timer";
    get("alarm-title").textContent = item.text || "Time is up";
    get("alarm-when").textContent = isTimer ? "Your timer is up." : `Reminder for ${whenDue(item.at)}`;
    const ok = makeButton("main large", "OK", () => this.#close());
    get("alarm-buttons").replaceChildren(ok, makeButton("large", "In 5 more minutes", () => {
      this.#reminders.add(item.kind, item.text, Date.now() + LATER);
      this.#close();
    }));
    get("alarm").showModal();
    ok.focus();
    const isStill = () => this.#due[0] === item;
    try {
      navigator.vibrate?.([400, 200, 400, 200, 400]);
      this.#stopRinging = ring(2);
      await wait(BEFORE_THE_WORDS);
      if (!isStill()) return;
      this.#calls.say(isTimer ? timerLine(item.text) : reminderLine(item.text), item.text);
      while (isStill() && this.#calls.isSpeaking()) await wait(200);
      if (isStill()) this.#stopRinging = ring(ROUNDS);
    } catch {
      // Without sound, the words on the screen have to do.
    }
  }

  #close() {
    this.#stopRinging?.();
    this.#stopRinging = null;
    navigator.vibrate?.(0);
    this.#calls.onRing();
    get("alarm").close();
    this.#due.shift();
    this.#showNext();
  }
}
