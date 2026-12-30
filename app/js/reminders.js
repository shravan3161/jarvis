// Timers and reminders. A web page runs only while it is on the screen, so they ring only then; the app says so.

const LONGEST_WAIT = 6 * 3600_000;
// One that is later than this wasn't rung in time, because the app was closed or in the background.
const LATE = 60_000;
const KEEPS_AWAKE = 3600_000;

export class Reminders {
  #items;
  #next;
  #keep;
  #onDue;
  #onChange;
  #alarm = 0;
  #lock = null;

  constructor({items, next, keep, onDue, onChange}) {
    // items: {id, kind: "timer" or "reminder", text, at, made}, the times in milliseconds
    this.#items = items;
    this.#next = next;
    this.#keep = keep;
    this.#onDue = onDue;
    this.#onChange = onChange;
    document.addEventListener("visibilitychange", () => { if (!document.hidden) this.look(); });
  }

  get all() {
    return [...this.#items].sort((one, other) => one.at - other.at);
  }

  add(kind, text, at) {
    const item = {id: `r${this.#next++}`, kind, text, at, made: Date.now()};
    this.#items.push(item);
    this.#save();
    return item;
  }

  remove(id) {
    const at = this.#items.findIndex(item => item.id === id);
    if (at < 0) return null;
    const [item] = this.#items.splice(at, 1);
    this.#save();
    return item;
  }

  look() {
    // Rings what is due, and waits for the next.
    const now = Date.now();
    const due = this.all.filter(item => item.at <= now);
    if (due.length) {
      this.#items = this.#items.filter(item => item.at > now);
      this.#save();
      for (const item of due) this.#onDue(item, now - item.at > LATE);
      return;
    }
    clearTimeout(this.#alarm);
    const [next] = this.all;
    if (next) this.#alarm = setTimeout(() => this.look(), Math.min(next.at - now, LONGEST_WAIT));
    this.#stayAwake(Boolean(next && next.at - now < KEEPS_AWAKE));
  }

  #save() {
    this.#keep({items: this.#items, next: this.#next});
    this.#onChange();
    this.look();
  }

  async #stayAwake(wanted) {
    // With the screen off nothing would ring, so it stays on for the last hour before one is due.
    try {
      if (!wanted) {
        await this.#lock?.release();
        this.#lock = null;
      } else if (!document.hidden && (!this.#lock || this.#lock.released)) {
        this.#lock = await navigator.wakeLock?.request("screen") ?? null;
      }
    } catch {
      // The battery is low, or the browser doesn't know this.
    }
  }
}

export function timeLeft(at, now = Date.now()) {
  const seconds = Math.max(0, Math.ceil((at - now) / 1000));
  const parts = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
  return (parts[0] ? parts : parts.slice(1)).map((part, n) => n ? String(part).padStart(2, "0") : part).join(":");
}

export function whenDue(at, now = Date.now()) {
  // "17:00", "tomorrow at 07:00", "Tuesday at 09:30" or "4 January at 10:00"
  const day = time => new Date(time).setHours(0, 0, 0, 0);
  const days = Math.round((day(at) - day(now)) / 86_400_000);
  const form = options => new Date(at).toLocaleString("en-GB", options);
  const time = form({hour: "2-digit", minute: "2-digit"});
  if (days === 0) return time;
  if (Math.abs(days) === 1) return `${days > 0 ? "tomorrow" : "yesterday"} at ${time}`;
  const name = days > 0 && days < 7 ? form({weekday: "long"}) : form({day: "numeric", month: "long"});
  return `${name} at ${time}`;
}
