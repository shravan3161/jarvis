// What Jarvis keeps: the keys, the settings, the facts and the conversations. All of it stays in this browser, on this
// device, in the database "jarvis". Where a browser refuses that, as some do in a private window, it lasts as long as
// the page.

const NAME = "jarvis";
const THINGS = "things";
const TALKS = "talks";

const inMemory = {[THINGS]: new Map(), [TALKS]: new Map()};
let opened = null;
let refuses = false;

export const keepsNothing = () => refuses;

function open() {
  opened ??= new Promise((resolve, reject) => {
    const request = indexedDB.open(NAME, 1);
    request.onupgradeneeded = () => {
      for (const store of [THINGS, TALKS]) request.result.createObjectStore(store);
    };
    request.onsuccess = () => {
      request.result.onclose = () => { opened = null; };
      // Another window of Jarvis forgets everything.
      request.result.onversionchange = () => { request.result.close(); opened = null; };
      resolve(request.result);
    };
    request.onerror = () => reject(request.error);
  });
  return opened;
}

async function inStore(name, mode, work) {
  // An iPhone sometimes drops the connection while the app is in the background. The second try opens a new one.
  for (const isLast of [false, true]) {
    if (refuses) break;
    try {
      const base = await open();
      return await new Promise((resolve, reject) => {
        const change = base.transaction(name, mode);
        const request = work(change.objectStore(name));
        change.oncomplete = () => resolve(request.result);
        change.onerror = change.onabort = () => reject(change.error);
      });
    } catch {
      opened = null;
      refuses = isLast;
    }
  }
  return undefined;
}

async function put(store, key, value) {
  inMemory[store].set(key, value);
  await inStore(store, "readwrite", kept => kept.put(value, key));
}

async function drop(store, key) {
  inMemory[store].delete(key);
  await inStore(store, "readwrite", kept => kept.delete(key));
}

export async function read(name, otherwise) {
  const value = await inStore(THINGS, "readonly", kept => kept.get(name));
  return value ?? inMemory[THINGS].get(name) ?? otherwise;
}

export const write = (name, value) => put(THINGS, name, value);

export const keepTalk = talk => put(TALKS, talk.id, talk);

export const dropTalk = id => drop(TALKS, id);

export async function allTalks() {
  const talks = await inStore(TALKS, "readonly", kept => kept.getAll()) ?? [...inMemory[TALKS].values()];
  return talks.sort((one, other) => other.changed - one.changed);
}

export async function forgetEverything() {
  for (const store of [THINGS, TALKS]) {
    inMemory[store].clear();
    await inStore(store, "readwrite", kept => kept.clear());
  }
}

export async function askToStay() {
  // Without this a browser may throw everything away when the device runs out of space.
  try {
    return await navigator.storage?.persist?.() ?? false;
  } catch {
    return false;
  }
}
