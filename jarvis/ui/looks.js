// The colours. Python chooses the first look, another one at every start, see desk\looks.py. From then on it changes by
// itself every minute or two, unless the owner has said that it should stay.

const LOOKS = {
  blue: "Arc blue", cyan: "Reactor cyan", orange: "Neon orange", green: "Matrix green", violet: "Plasma violet",
  pink: "Laser pink", gold: "Solar gold", red: "Mark red", ice: "Ice white", lime: "Volt lime", indigo: "Deep indigo",
  aurora: "Aurora",
};
const SOONEST_CHANGE = 60;
const LATEST_CHANGE = 120;
// So many looks have to come before one comes again.
const NOT_AGAIN = 5;

const root = document.documentElement;
const seenLooks = [];
const followers = [];
let lookStays = false;
let looksChangeIn = 0;

function look() {
  return root.dataset.look;
}

function colourOf(name) {
  // Only for those that are written as #RRGGBB in the style sheet. As three numbers from 0 to 1.
  const colour = getComputedStyle(root).getPropertyValue(name).trim();
  return [1, 3, 5].map(at => parseInt(colour.slice(at, at + 2), 16) / 255);
}

function lighter(colour, by) {
  return colour.map(part => part + (1 - part) * by);
}

function followLook(recolour) {
  followers.push(recolour);
  recolour();
}

function takeLook(name) {
  // What draws itself, or lives in a filter, has to be told.
  root.dataset.look = name;
  seenLooks.push(name);
  if (seenLooks.length > NOT_AGAIN) seenLooks.shift();
  const neon = colourOf("--neon");
  const [dark, light] = [neon.map(part => part * .06), lighter(neon, .86)];
  ["R", "G", "B"].forEach((part, n) => {
    const table = [dark[n], neon[n] * .62, neon[n] + (light[n] - neon[n]) * .25, light[n]];
    document.querySelector(`#tint feFunc${part}`).setAttribute("tableValues", table.map(value => value.toFixed(3)).join(" "));
  });
  for (const recolour of followers) recolour();
  // Their list shows which one is chosen. Whatever else may be open has nothing to do with it.
  if (pop?.trigger === get("colours")) pop.update();
}

function changeLook(name) {
  // The new colours run outwards from the core.
  waitForNextLook();
  if (!Object.hasOwn(LOOKS, name) || name === look()) return;
  if (calm.matches || document.hidden || !document.startViewTransition) {
    takeLook(name);
    return;
  }
  const core = get("ring").getBoundingClientRect();
  root.style.setProperty("--from-x", `${core.x + core.width / 2}px`);
  root.style.setProperty("--from-y", `${core.y + core.height / 2}px`);
  root.style.viewTransitionName = "look";
  const change = document.startViewTransition(() => {
    root.style.viewTransitionName = "";
    takeLook(name);
  });
  // Without its picture, for example because the window has just been hidden, the change is made all the same.
  // The same goes for one that the next change overtakes before it has begun.
  change.ready.catch(() => {});
  change.finished.catch(() => {});
}

function nextLook() {
  const others = Object.keys(LOOKS).filter(name => !seenLooks.includes(name));
  const name = others[Math.floor(Math.random() * others.length)];
  changeLook(name);
  ask("desk", "look", name);
}

function waitForNextLook() {
  looksChangeIn = SOONEST_CHANGE + Math.random() * (LATEST_CHANGE - SOONEST_CHANGE);
}

function tickLook() {
  // Not while nobody sees it, and not while the owner has to decide something.
  if (lookStays || isCalm() || document.hidden || card || countdown) return;
  if (--looksChangeIn <= 0) nextLook();
}

function showLook({look: name, look_stays: stays}) {
  lookStays = stays === true;
  if (name) changeLook(name);
}

function openLooks(trigger) {
  const list = make("ul", "looks");
  const stays = make("input");
  stays.type = "checkbox";
  stays.addEventListener("change", () => {
    lookStays = stays.checked;
    waitForNextLook();
    ask("desk", "look_stays", lookStays);
  });
  const label = make("label", "check");
  label.append(stays, make("span", "", "Keep this colour"));
  const update = () => {
    stays.checked = lookStays;
    for (const button of list.querySelectorAll("button")) button.setAttribute("aria-pressed", button.dataset.look === look());
  };
  list.append(...Object.entries(LOOKS).map(([name, words]) => {
    const button = makeButton("", words, () => {
      changeLook(name);
      ask("desk", "look", name);
    });
    button.dataset.look = name;
    const row = make("li");
    row.append(button);
    return row;
  }));
  update();
  openPop("Colours", trigger, [list, make("p", "faint", isCalm() ? "In the calm view they stay until Jarvis starts again." : "They change by themselves every minute or two."), label], {update});
}
