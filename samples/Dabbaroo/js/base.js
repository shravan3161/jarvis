/* The helpers of this site: pages, events, lists, saved values, forms, panels and messages.
   Plain browser code without anything from elsewhere. It works from a folder and from any web server.
   What the other files use of it stands in the last lines. */
(() => {
"use strict";

const SITE = document.documentElement.dataset;
const LANG = (document.documentElement.lang || "en").toLowerCase();
const LOCALE = SITE.locale || LANG;
const CALM = matchMedia("(prefers-reduced-motion: reduce)");

const WORDS = {
  en: {
    required: "Please fill this in.",
    choose: "Please choose one.",
    agree: "Please tick this to go on.",
    email: "That doesn't look like an email address.",
    tel: "Please enter a phone number with 10 digits.",
    number: "Please enter a number.",
    least: "{n} or more, please.",
    most: "{n} at most, please.",
    short: "At least {n} characters, please.",
    format: "Please check how this is written.",
    close: "Close",
    back: "Previous",
    on: "Next",
    demo: "Demo: nothing is charged and nothing is sent.",
  },
  hi: {
    required: "यह जानकारी भरें।",
    choose: "एक विकल्प चुनें।",
    agree: "आगे बढ़ने के लिए इसे चुनें।",
    email: "ईमेल पता सही नहीं लग रहा।",
    tel: "10 अंकों का फ़ोन नंबर लिखें।",
    number: "कृपया संख्या लिखें।",
    least: "{n} या उससे ज़्यादा होना चाहिए।",
    most: "{n} से ज़्यादा नहीं हो सकता।",
    short: "कम से कम {n} अक्षर लिखें।",
    format: "कृपया इसे एक बार जाँच लें।",
    close: "बंद करें",
    back: "पिछला",
    on: "अगला",
    demo: "डेमो: कोई पैसा नहीं लिया जाता और कुछ भेजा नहीं जाता।",
  },
};
const words = { ...WORDS.en, ...WORDS[LANG.split("-")[0]] };

/* ---- finding and listening ---- */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

/* on(root, "click", ".add", (event, element) => …): also for elements that come later. Without a selector: root itself. */
const NOT_RISING = new Set(["focus", "blur", "mouseenter", "mouseleave", "scroll", "load", "error", "toggle", "close"]);

function on(root, types, selector, handler) {
  if (typeof selector === "function") [selector, handler] = ["", selector];
  for (const type of types.split(" ")) {
    root.addEventListener(type, (event) => {
      const found = selector ? event.target.closest?.(selector) : root;
      if (found && (found === root || root.contains(found))) handler(event, found);
    }, NOT_RISING.has(type));
  }
}

function debounce(handler, wait = 180) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => handler(...args), wait);
  };
}

/* A fault in one place doesn't stop the others. */
function guard(name, work) {
  try {
    return work();
  } catch (error) {
    console.error(`[${name}]`, error);
    return undefined;
  }
}

/* ---- writing HTML ---- */

/* html`<b>${name}</b>` escapes what is put in, except other html`…`, lists of them, and icon(). Such a piece that has
   become part of a text, through join or +, stands between two marks that can't be seen, so that it isn't escaped. */
const OPEN = "\u2061\u2063";
const SHUT = "\u2063\u2061";
const MARK = /(\u2061\u2063|\u2063\u2061)/;

class Html {
  constructor(text) {
    this.text = text;
  }
  toString() {
    return OPEN + this.text + SHUT;
  }
}

function html(pieces, ...values) {
  return new Html(pieces.reduce((text, piece, index) => text + safe(values[index - 1]) + piece));
}

function safe(value) {
  if (value === null || value === undefined || typeof value === "boolean") return "";
  if (Array.isArray(value)) return value.map(safe).join("");
  if (value instanceof Html) return value.text;
  let depth = 0;
  return String(value).split(MARK).map((piece) => {
    if (piece === OPEN || piece === SHUT) {
      depth += piece === OPEN ? 1 : -1;
      return "";
    }
    return depth ? piece : piece.replace(/[&<>"']/g, (sign) => `&#${sign.charCodeAt(0)};`);
  }).join("");
}

const raw = (text) => new Html(String(text));
const icon = (name, className = "") => new Html(`<i data-icon="${name}" class="${className}" aria-hidden="true"></i>`);

/* fill(element, html`…`) changes only what is different, so what is typed, focused or open stays. An element that may
   move in its list has a data-key. What stands in an element with data-keep is left alone. */
function fill(element, content) {
  if (!element) return element;
  const next = document.createElement("template");
  next.innerHTML = Array.isArray(content) || content instanceof Html
    ? safe(content)
    : String(content ?? "").split(MARK).filter((piece) => !MARK.test(piece)).join("");
  morph(element, next.content);
  wire(element);
  return element;
}

const keyOf = (node) => (node.nodeType === 1 && (node.id || node.dataset.key)) || "";
/* What these helpers have added themselves is marked with data-own. */
const isOwn = (node) => node.nodeType === 1 && node.hasAttribute("data-own");

function morph(from, to) {
  const known = new Map([...from.children].filter(keyOf).map((child) => [keyOf(child), child]));
  const skipOwn = (node) => {
    while (node && isOwn(node)) node = node.nextSibling;
    return node;
  };
  let at = skipOwn(from.firstChild);
  for (const next of [...to.childNodes]) {
    const key = keyOf(next);
    const old = key ? known.get(key) : at;
    if (old && old.nodeName === next.nodeName && keyOf(old) === key) {
      if (old === at) at = skipOwn(at.nextSibling);
      else from.insertBefore(old, at);
      update(old, next);
    } else {
      from.insertBefore(next, at);
    }
  }
  while (at) {
    const gone = at;
    at = skipOwn(at.nextSibling);
    gone.remove();
  }
}

function update(old, next) {
  if (old.nodeType !== 1) {
    if (old.nodeValue !== next.nodeValue) old.nodeValue = next.nodeValue;
    return;
  }
  if (old.hasAttribute("data-keep")) return;
  for (const { name } of [...old.attributes]) {
    if (!next.hasAttribute(name) && name !== "open" && !name.startsWith("data-own")) old.removeAttribute(name);
  }
  let hasNewValue = false;
  for (const { name, value } of [...next.attributes]) {
    if (old.getAttribute(name) === value) continue;
    old.setAttribute(name, value);
    hasNewValue ||= name === "value";
  }
  if (hasNewValue && "value" in old) old.value = next.getAttribute("value");
  if (old.type === "checkbox" || old.type === "radio") old.checked = next.hasAttribute("checked");
  if (old.nodeName !== "TEXTAREA" || document.activeElement !== old) morph(old, next);
  const chosen = old.nodeName === "SELECT" && $("option[selected]", old);
  if (chosen) old.value = chosen.value;
}

/* ---- numbers, dates, searching ---- */

const formatNumber = (value, options = {}) => new Intl.NumberFormat(LOCALE, options).format(value);

function money(value) {
  const digits = Number.isInteger(value) ? 0 : 2;
  const currency = SITE.currency || "INR";
  const options = { style: "currency", currency, minimumFractionDigits: digits, maximumFractionDigits: digits };
  return formatNumber(value, options);
}

/* formatDate(0) is today, formatDate(2) the day after tomorrow, formatDate("2026-03-01") that day. */
function formatDate(value, style = { day: "numeric", month: "short" }) {
  const isDays = typeof value === "number" && Math.abs(value) < 100000;
  return new Intl.DateTimeFormat(LOCALE, style).format(isDays ? dayIn(value) : new Date(value));
}

function dayIn(days) {
  const day = new Date();
  day.setDate(day.getDate() + days);
  return day;
}

/* Today and later days as 2026-03-01, which is what an input of type date wants. */
function isoDate(days = 0) {
  const day = dayIn(days);
  return [day.getFullYear(), day.getMonth() + 1, day.getDate()].map((part) => String(part).padStart(2, "0")).join("-");
}

/* Whether every word of the query is somewhere in these texts or lists of texts. */
function matches(query, ...texts) {
  const plain = (text) => String(text).toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  const all = plain(texts.flat(3).join(" "));
  return plain(query ?? "").split(/\s+/).every((word) => all.includes(word));
}

/* ---- values that stay ---- */

const stores = new Map();

/* store("cart", []) has .value, .set(a value, or a function of the old one) and .on(fn): fn runs now and at each change. */
function store(name, first) {
  if (stores.has(name)) return stores.get(name);
  const place = `${SITE.site || "site"}:${name}`;
  const listeners = new Set();
  let value = first;
  try {
    value = JSON.parse(localStorage.getItem(place)) ?? first;
  } catch {
    // A private window has no storage. Then it lasts until the page is closed.
  }
  const tell = () => listeners.forEach((listener) => guard(`store ${name}`, () => listener(value)));
  const made = {
    get value() {
      return value;
    },
    set(next) {
      value = typeof next === "function" ? next(value) : next;
      guard(`store ${name}`, () => localStorage.setItem(place, JSON.stringify(value)));
      tell();
      return value;
    },
    on(listener) {
      listeners.add(listener);
      guard(`store ${name}`, () => listener(value));
      return () => listeners.delete(listener);
    },
  };
  addEventListener("storage", (event) => {
    if (event.key !== place) return;
    value = event.newValue === null ? first : JSON.parse(event.newValue);
    tell();
  });
  stores.set(name, made);
  return made;
}

/* ---- pages ---- */

/* The address after the #: "#/shop/42?color=red" shows the page whose data-path is "/shop/:id". */
const route = { page: "", path: "", params: {}, query: {} };
const pageHandlers = [];
const heights = new Map();
const newPlace = () => `${Date.now()}-${Math.random()}`;
let place = history.state?.place ?? newPlace();
let isGoingBack = false;

/* onPage("shop", ({ params, query }) => …) runs whenever that page is shown or its address changes. */
function onPage(name, handler) {
  pageHandlers.push({ name, handler });
  if (isStarted && route.page === name) guard(`page ${name}`, () => handler(route));
}

function linkTo(path, query = {}) {
  const asked = new URLSearchParams();
  for (const [name, value] of Object.entries(query)) {
    if (value === null || value === undefined || value === "" || value === false) continue;
    if (Array.isArray(value) && !value.length) continue;
    asked.set(name, value === true ? "1" : String(value));
  }
  const text = asked.toString();
  return `#${path}${text ? `?${text}` : ""}`;
}

function go(path, query = {}) {
  location.hash = linkTo(path.replace(/^#/, ""), query);
}

/* setQuery({ sort: "price" }) changes the address of this page without leaving it, and onPage hears of it. */
function setQuery(changes) {
  history.replaceState(history.state, "", linkTo(route.path, { ...route.query, ...changes }));
  readRoute();
  tellPage();
}

function readRoute() {
  const [path, query = ""] = location.hash.slice(1).split("?");
  const pages = $$("[data-page]");
  const split = (text) => text.split("/").filter(Boolean);
  const asked = split(path);
  const found = pages.find((page) => {
    const own = split(page.dataset.path ?? "/");
    return own.length === asked.length && own.every((step, index) => step.startsWith(":") || step === asked[index]);
  });
  const page = found ?? pages.find((other) => other.dataset.page === "missing") ?? pages[0];
  const names = split(page?.dataset.path ?? "/");
  route.page = page?.dataset.page ?? "";
  route.path = path || "/";
  route.params = Object.fromEntries(names.flatMap((step, index) =>
    step.startsWith(":") ? [[step.slice(1), decodeURIComponent(asked[index] ?? "")]] : []));
  route.query = Object.fromEntries(new URLSearchParams(query));
  return page;
}

function tellPage() {
  for (const { name, handler } of pageHandlers) {
    if (name === route.page) guard(`page ${name}`, () => handler(route));
  }
}

function setTitle(text) {
  document.title = SITE.name && text && text !== SITE.name ? `${text} · ${SITE.name}` : SITE.name || text;
}

function showRoute() {
  const { hash } = location;
  if (hash && !hash.startsWith("#/")) {
    showAnchor(hash.slice(1));
    return;
  }
  const before = route.page && `${route.page} ${route.path}`;
  const page = readRoute();
  const isNew = before !== `${route.page} ${route.path}`;
  $$("dialog[open]").forEach((dialog) => dialog.close());
  showOnly(page);
  if (isNew) setTitle(page?.dataset.title);
  tellPage();
  markLinks();
  if (isNew && before) {
    scrollTo({ top: isGoingBack ? heights.get(place) ?? 0 : 0, behavior: "instant" });
    if (!isGoingBack) {
      page.tabIndex = -1;
      page.focus({ preventScroll: true });
    }
  }
  isGoingBack = false;
}

function showOnly(page) {
  for (const other of $$("[data-page]")) other.hidden = other !== page;
}

/* A link such as #prices leads to a place on a page, also on one that isn't shown. */
function showAnchor(id) {
  const target = document.getElementById(decodeURIComponent(id));
  const page = target?.closest("[data-page]") ?? (route.page ? null : $("[data-page]"));
  if (page && (page.hidden || !route.page)) {
    showOnly(page);
    Object.assign(route, { page: page.dataset.page, path: page.dataset.path ?? "/", params: {}, query: {} });
    setTitle(page.dataset.title);
    tellPage();
    markLinks();
  }
  target?.scrollIntoView();
}

function markLinks() {
  for (const a of $$('a[href^="#/"]')) {
    const path = a.getAttribute("href").slice(1).split("?")[0];
    const isAbove = path !== "/" && route.path.startsWith(`${path}/`);
    if (path === route.path) a.setAttribute("aria-current", "page");
    else if (isAbove) a.setAttribute("aria-current", "true");
    else a.removeAttribute("aria-current");
  }
}

/* In the menu of a long page, the link to the section that is being read is the current one. */
function followSections() {
  const links = new Map($$('nav a[href^="#"]:not([href^="#/"])').map((a) => [a.getAttribute("href").slice(1), a]));
  const targets = [...links.keys()].map((id) => id && document.getElementById(id)).filter(Boolean);
  if (!targets.length || !("IntersectionObserver" in window)) return;
  const watcher = new IntersectionObserver((entries) => {
    for (const { target, isIntersecting } of entries) {
      if (isIntersecting) links.get(target.id).setAttribute("aria-current", "true");
      else links.get(target.id).removeAttribute("aria-current");
    }
  }, { rootMargin: "-45% 0px -54% 0px" });
  targets.forEach((target) => watcher.observe(target));
}

/* ---- messages and panels ---- */

/* Messages stand above what sticks to the lower edge of the window, such as a bar with the cart. */
function liftToasts(list) {
  list.style.bottom = "";
  const isBar = (element) => element.matches(".panel-foot") || /fixed|sticky/.test(getComputedStyle(element).position);
  const below = document.elementsFromPoint(innerWidth / 2, innerHeight - 28);
  const tops = below.filter((element) => !element.closest(".toasts") && !element.matches("dialog") && isBar(element))
    .map((element) => element.getBoundingClientRect().top).filter((top) => top > innerHeight / 2);
  if (tops.length) list.style.bottom = `${innerHeight - Math.min(...tops) + 12}px`;
}

/* toast("Added", { label: "Show", action: () => openPanel("cart") }) */
function toast(text, { label = "", action = null, seconds = 4 } = {}) {
  let list = $("#toasts");
  if (!list) {
    list = Object.assign(document.createElement("div"), { id: "toasts", className: "toasts" });
    list.setAttribute("role", "status");
    list.setAttribute("data-own", "");
  }
  // An open dialog covers everything else on the page.
  ($$("dialog[open]").at(-1) ?? document.body).append(list);
  const one = Object.assign(document.createElement("div"), { className: "toast" });
  one.append(Object.assign(document.createElement("span"), { textContent: text }));
  const leave = () => {
    one.classList.add("is-leaving");
    setTimeout(() => one.remove(), 220);
  };
  if (label) {
    const button = Object.assign(document.createElement("button"), { type: "button", textContent: label });
    button.addEventListener("click", () => {
      leave();
      action?.();
    });
    one.append(button);
  }
  list.append(one);
  while (list.children.length > 3) list.firstChild.remove();
  requestAnimationFrame(() => liftToasts(list));
  setTimeout(leave, seconds * 1000);
}

/* A panel is a <dialog id="cart" class="drawer">. In the page, data-open="cart" and data-close do the same. */
const panelOf = (id) => {
  const named = document.getElementById(id);
  const name = CSS.escape(id);
  return named?.localName === "dialog" ? named : $(`dialog[data-part="${name}"], [data-part="${name}"] dialog`);
};

function openPanel(id) {
  const panel = panelOf(id);
  if (panel && !panel.open) panel.showModal();
}

function closePanel(id = "") {
  const panel = id ? panelOf(id) : $$("dialog[open]").at(-1);
  if (panel?.open) panel.close();
}

/* ---- forms ---- */

const submits = new WeakMap();

/* onSubmit(element, (values, form) => …) checks the fields with the browser's own rules (required, type, min, pattern …),
   says under each field what is missing, and calls the function only when everything is right. Nothing is sent. */
function onSubmit(element, submit) {
  const target = typeof element === "string" ? $(element) : element;
  if (!target) return;
  const isKnown = submits.has(target);
  submits.set(target, submit);
  target.noValidate = true;
  if (isKnown) return;
  target.addEventListener("focusout", ({ target: field }) => {
    if (isChecked(field) && (field.value || field.dataset.ownShown) && field.type !== "radio") checkField(field);
  });
  target.addEventListener("input", ({ target: field }) => {
    if (field.dataset.ownShown || field.type === "radio") checkField(field);
  });
  target.addEventListener("submit", (event) => {
    event.preventDefault();
    const wrong = [...target.elements].filter((field) => isChecked(field) && !checkField(field));
    if (wrong.length) {
      wrong[0].focus({ preventScroll: true });
      boxOf(wrong[0]).scrollIntoView({ block: "center", behavior: CALM.matches ? "auto" : "smooth" });
      return;
    }
    const values = {};
    for (const [name, value] of new FormData(target)) {
      const text = typeof value === "string" ? value.trim() : value;
      values[name] = name in values ? [values[name], text].flat() : text;
    }
    guard("form", () => submits.get(target)(values, target));
  });
}

const isChecked = (field) => Boolean(field.name && field.willValidate && !field.closest("[hidden]"));
const boxOf = (field) => field.closest(".choices") ?? field.closest(".field, .check") ?? field.parentElement;

function checkField(field) {
  const box = boxOf(field);
  const text = problemOf(field);
  let line = $(":scope > .field-error", box);
  if (!text) {
    line?.remove();
    for (const one of $$("[aria-invalid]", box)) {
      one.removeAttribute("aria-invalid");
      delete one.dataset.ownShown;
    }
    return true;
  }
  if (!line) {
    line = Object.assign(document.createElement("small"), { className: "field-error" });
    line.id = `error-${Math.random().toString(36).slice(2, 9)}`;
    line.setAttribute("data-own", "");
    box.append(line);
  }
  line.textContent = text;
  field.setAttribute("aria-invalid", "true");
  field.setAttribute("aria-describedby", line.id);
  field.dataset.ownShown = "1";
  return false;
}

function problemOf(field) {
  const state = field.validity;
  const { value, dataset } = field;
  if (state.valueMissing || (field.required && field.type !== "file" && !value.trim())) return emptyText(field);
  if (field.type === "tel" && !field.pattern && value && value.replace(/\D/g, "").length < 10) {
    return dataset.message || words.tel;
  }
  if (state.valid) return "";
  if (dataset.message) return dataset.message;
  const limit = (text) => (field.type === "date" ? formatDate(text) : text);
  if (state.typeMismatch && field.type === "email") return words.email;
  if (state.badInput) return words.number;
  if (state.rangeUnderflow) return words.least.replace("{n}", limit(field.min));
  if (state.rangeOverflow) return words.most.replace("{n}", limit(field.max));
  if (state.tooShort) return words.short.replace("{n}", field.minLength);
  return words.format;
}

function emptyText(field) {
  if (field.type === "checkbox") return words.agree;
  return field.type === "radio" || field.nodeName === "SELECT" ? words.choose : words.required;
}

/* ---- what works by itself ---- */

/* <div class="rail-frame"><div class="rail">…</div></div> gets arrows when the row is wider than its place. */
function addArrows(frame) {
  const rail = $(".rail", frame);
  if (!rail || $(":scope > .rail-arrow", frame)) return;
  const arrows = [-1, 1].map((way) => {
    const button = Object.assign(document.createElement("button"), { type: "button" });
    button.className = `rail-arrow ${way < 0 ? "is-back" : "is-on"}`;
    button.setAttribute("data-own", "");
    button.setAttribute("aria-label", way < 0 ? words.back : words.on);
    button.innerHTML = `<i data-icon="${way < 0 ? "chevron-left" : "chevron-right"}"></i>`;
    button.addEventListener("click", () => {
      rail.scrollBy({ left: way * rail.clientWidth * 0.8, behavior: CALM.matches ? "auto" : "smooth" });
    });
    frame.append(button);
    return button;
  });
  const show = () => {
    const rest = rail.scrollWidth - rail.clientWidth;
    arrows[0].hidden = rail.scrollLeft < 8;
    arrows[1].hidden = rest < 8 || rail.scrollLeft > rest - 8;
  };
  rail.addEventListener("scroll", debounce(show, 60), { passive: true });
  new ResizeObserver(show).observe(rail);
  new MutationObserver(show).observe(rail, { childList: true });
  show();
}

/* <div class="tabs"><button data-tab="menu">…</button></div> … <div data-tab-panel="menu">…</div> in the same part.
   The list says "tab" when another one is chosen, with its name in event.detail. */
function showTab(list, name) {
  const scope = list.closest("[data-part]") ?? document;
  const tabs = $$("[data-tab]", list);
  const chosen = tabs.find((tab) => tab.dataset.tab === name) ?? tabs[0];
  if (!chosen) return;
  list.dataset.ownTab = chosen.dataset.tab;
  list.setAttribute("role", "tablist");
  for (const tab of tabs) {
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(tab === chosen));
    tab.tabIndex = tab === chosen ? 0 : -1;
    for (const panel of $$(`[data-tab-panel="${tab.dataset.tab}"]`, scope)) panel.hidden = tab !== chosen;
  }
}

function chooseTab(tab) {
  const list = tab.closest(".tabs");
  if (!list) return;
  showTab(list, tab.dataset.tab);
  list.dispatchEvent(new CustomEvent("tab", { detail: tab.dataset.tab, bubbles: true }));
}

function moveInTabs(event, tab) {
  const way = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
  if (!way) return;
  const tabs = $$("[data-tab]", tab.closest(".tabs"));
  const next = tabs[(tabs.indexOf(tab) + way + tabs.length) % tabs.length];
  next.focus();
  chooseTab(next);
  event.preventDefault();
}

/* <a data-zoom="A line of text" href="images/a.jpg"><img …></a> shows the picture large, with the others of its part. */
function zoom(chosen) {
  const group = $$("[data-zoom]", chosen.closest("[data-part]") ?? document);
  let at = group.indexOf(chosen);
  let box = $("#zoom");
  if (!box) {
    box = Object.assign(document.createElement("dialog"), { id: "zoom", className: "zoom" });
    box.innerHTML = `<img alt=""><p></p>
      <button type="button" class="zoom-close" data-close aria-label="${words.close}"><i data-icon="x"></i></button>
      <button type="button" class="zoom-back" aria-label="${words.back}"><i data-icon="chevron-left"></i></button>
      <button type="button" class="zoom-on" aria-label="${words.on}"><i data-icon="chevron-right"></i></button>`;
    document.body.append(box);
  }
  const show = (way) => {
    at = (at + way + group.length) % group.length;
    const small = $("img", group[at]);
    $("img", box).src = group[at].getAttribute("href") || small?.src;
    $("img", box).alt = small?.alt ?? "";
    $("p", box).textContent = group[at].dataset.zoom || small?.alt || "";
  };
  show(0);
  $(".zoom-back", box).hidden = $(".zoom-on", box).hidden = group.length < 2;
  $(".zoom-back", box).onclick = () => show(-1);
  $(".zoom-on", box).onclick = () => show(1);
  box.onkeydown = (event) => {
    if (event.key === "ArrowLeft") show(-1);
    if (event.key === "ArrowRight") show(1);
  };
  openPanel("zoom");
}

const reveals = "IntersectionObserver" in window && new IntersectionObserver((entries) => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    entry.target.classList.remove("is-waiting");
    reveals.unobserve(entry.target);
  }
}, { rootMargin: "0px 0px -8% 0px" });
const revealed = new WeakSet();

/* What is below the screen and has data-reveal comes in softly when it is reached. */
function reveal(element) {
  revealed.add(element);
  if (!reveals || CALM.matches || element.getBoundingClientRect().top < innerHeight) return;
  element.classList.add("is-waiting");
  reveals.observe(element);
}

function wire(root = document) {
  $$(".rail-frame", root).forEach(addArrows);
  $$(".tabs", root).forEach((list) => {
    if (!$('[role="tab"]', list)) showTab(list, list.dataset.ownTab ?? $('[aria-selected="true"]', list)?.dataset.tab);
  });
  $$("[data-demo]", root).forEach((line) => {
    if (!line.textContent.trim()) line.textContent = words.demo;
  });
  $$("[data-reveal]", root).forEach((element) => {
    if (!revealed.has(element)) reveal(element);
  });
}

/* A picture that can't be loaded gives way to a plain area in the colours of the site. */
addEventListener("error", ({ target }) => {
  if (target.nodeName !== "IMG" || target.classList.contains("is-missing")) return;
  target.classList.add("is-missing");
  target.removeAttribute("srcset");
  target.src = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E";
}, true);

on(document, "click", "[data-open]", (event, button) => {
  event.preventDefault();
  openPanel(button.dataset.open);
});
on(document, "click", "[data-close]", (event, button) => button.closest("dialog")?.close());
on(document, "click", "dialog", (event, panel) => {
  if (event.target === panel) panel.close();
});
on(document, "close", "dialog", (event, panel) => {
  const list = $("#toasts", panel);
  if (list) document.body.append(list);
});
on(document, "click", "[data-tab]", (event, tab) => chooseTab(tab));
on(document, "keydown", "[data-tab]", moveInTabs);
on(document, "click", "[data-zoom]", (event, picture) => {
  event.preventDefault();
  zoom(picture);
});
on(document, "submit", "form", (event) => event.preventDefault());

addEventListener("scroll", debounce(() => heights.set(place, scrollY), 80), { passive: true });
addEventListener("popstate", () => {
  isGoingBack = Boolean(history.state?.place);
  place = history.state?.place ?? newPlace();
  if (!isGoingBack) history.replaceState({ place }, "");
});
addEventListener("hashchange", showRoute);

/* ---- parts ---- */

/* Each part of the page has its own code in a function of its own. root is the element of that part. */
const waiting = [];
let isStarted = false;

function part(id, work) {
  if (!isStarted) {
    waiting.push([id, work]);
    return;
  }
  const root = $(`[data-part="${id}"]`);
  if (root) guard(id, () => work(root));
  else console.error(`[${id}] this part isn't on the page`);
}

/* What several parts use together. */
const app = {};

function shared(work) {
  guard("shared", work);
}

function start() {
  if (isStarted) return;
  isStarted = true;
  history.scrollRestoration = "manual";
  history.replaceState({ place }, "");
  while (waiting.length) part(...waiting.shift());
  showRoute();
  wire();
  followSections();
  new MutationObserver((changes) => {
    if (changes.some((change) => [...change.addedNodes].some((node) => node.nodeType === 1))) wire();
  }).observe(document.body, { childList: true, subtree: true });
}

if (document.readyState === "loading") addEventListener("DOMContentLoaded", start);
else setTimeout(start);

Object.assign(window, {
  $, $$, on, debounce, html, raw, icon, fill, money, formatNumber, formatDate, isoDate, matches, store, route, onPage,
  linkTo, go, setQuery, setTitle, toast, openPanel, closePanel, onSubmit, part, shared, app,
});
})();
