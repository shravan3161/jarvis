// Small helpers for the page. Text always goes in as text, never as HTML.

const SVG = "http://www.w3.org/2000/svg";

export const get = id => document.getElementById(id);

export function make(tag, className = "", text = "") {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

export function makeButton(className, text, action) {
  const button = make("button", className, text);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

export function icon(name) {
  const picture = document.createElementNS(SVG, "svg");
  picture.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG, "use");
  use.setAttribute("href", `#i-${name}`);
  picture.append(use);
  return picture;
}

export function apart(...parts) {
  // Strangers write names. In a <bdi>, a mark for writing backwards can't turn round what comes after it.
  const name = make("bdi");
  name.append(...parts);
  return name;
}

export const wait = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));

export const clock = (time = Date.now()) => new Date(time).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"});
