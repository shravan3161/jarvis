// The service worker, which keeps the app on the device so that it opens without a connection, and brings new versions.

import {isTrial} from "./trial.js";

const LOOK_EVERY = 3600_000;

// Addresses of scripts go through one narrow gate: only files of this app can pass. The page's rules demand it.
const policy = window.trustedTypes?.createPolicy("jarvis", {
  createScriptURL(name) {
    if (!["sw.js", "js/mic.js"].includes(name)) throw new TypeError("Not a script of this app.");
    return new URL(`../${name}`, import.meta.url).href;
  },
});

export const scriptAddress = name => policy ? policy.createScriptURL(name) : new URL(`../${name}`, import.meta.url).href;

export class Updates {
  // onReady is called when a new version is waiting. install() lets it take over, and the page loads again.
  #waiting = null;
  #isWanted = false;

  constructor(onReady) {
    this.onReady = onReady;
  }

  async start() {
    if (!navigator.serviceWorker) return;
    let isFirst = !navigator.serviceWorker.controller;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      // The first one takes over a page that is right already.
      if (!isFirst && this.#isWanted) location.reload();
      isFirst = false;
    });
    try {
      const kept = await navigator.serviceWorker.register(scriptAddress("sw.js"), {updateViaCache: "none"});
      if (kept.waiting) this.#found(kept.waiting);
      kept.addEventListener("updatefound", () => {
        const coming = kept.installing;
        coming.addEventListener("statechange", () => {
          if (coming.state === "installed" && navigator.serviceWorker.controller) this.#found(coming);
        });
      });
      let lookedAt = Date.now();
      document.addEventListener("visibilitychange", () => {
        if (document.hidden || Date.now() - lookedAt < LOOK_EVERY) return;
        lookedAt = Date.now();
        kept.update().catch(() => {});
      });
    } catch (error) {
      // Without it, the app only works with a connection.
      if (isTrial) console.warn("No service worker:", error.message);
    }
  }

  get isWaiting() {
    return Boolean(this.#waiting);
  }

  install() {
    if (!this.#waiting) return;
    this.#isWanted = true;
    this.#waiting.postMessage("take over");
  }

  #found(worker) {
    this.#waiting = worker;
    this.onReady();
  }
}

export async function versionOf() {
  // The version of the files that are in use, from the worker that serves them
  const worker = navigator.serviceWorker?.controller;
  if (!worker) return "";
  return new Promise(resolve => {
    const {port1, port2} = new MessageChannel();
    port1.onmessage = ({data}) => resolve(String(data));
    setTimeout(resolve, 1000, "");
    worker.postMessage("which version", [port2]);
  });
}
