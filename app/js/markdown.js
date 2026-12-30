// Markdown: text is split into blocks, and each block knows how to draw itself. This is the reader of the PC window
// (jarvis/ui/page.js). It only ever makes elements and puts text into them, so nothing in a text can become HTML.

import {apart, make} from "./dom.js";

const FENCE = /^ {0,3}(`{3,}|~{3,})/;
const HEADING = /^ {0,3}#{1,6} +/;
const QUOTE = /^ {0,3}> ?/;
const ITEM = /^( *)([-*+]|(\d{1,9})[.)])( +|$)/;
const DEEPEST = 3;
const MOST_OPEN_MARKS = 8;

export function blocksOf(text, depth = 0) {
  const lines = text.split("\n");
  const blocks = [];
  for (let at = 0; at < lines.length;) {
    if (!lines[at].trim()) {
      at++;
      continue;
    }
    const read = readerFor(lines, at, depth);
    const [end, draw] = read(lines, at, depth);
    blocks.push({source: lines.slice(at, end).join("\n"), draw});
    at = end;
  }
  return blocks;
}

function readerFor(lines, at, depth) {
  const line = lines[at];
  if (FENCE.test(line)) return readCode;
  if (HEADING.test(line)) return readHeading;
  if (depth < DEEPEST && QUOTE.test(line)) return readQuote;
  if (depth < DEEPEST && ITEM.test(line)) return readList;
  if (isTable(lines, at)) return readTable;
  return readParagraph;
}

function addBlocks(parent, text, depth) {
  for (const block of blocksOf(text, depth)) parent.append(block.draw());
  return parent;
}

function readCode(lines, at) {
  const mark = FENCE.exec(lines[at])[1];
  const isEnd = line => line.trim().startsWith(mark) && !line.trim().replaceAll(mark[0], "");
  let end = at + 1;
  while (end < lines.length && !isEnd(lines[end])) end++;
  const code = lines.slice(at + 1, end).join("\n");
  return [end + 1, () => {
    const box = make("pre");
    box.append(make("code", "", code));
    return box;
  }];
}

function readHeading(lines, at) {
  // It may end with more of the same marks, which don't belong to it. In "About C#" the mark does.
  const text = lines[at].replace(HEADING, "").trimEnd();
  let end = text.length;
  while (text[end - 1] === "#") end--;
  const isMark = !end || text[end - 1] === " ";
  return [at + 1, () => addInline(make("h3"), isMark ? text.slice(0, end).trimEnd() : text)];
}

function readQuote(lines, at, depth) {
  let end = at;
  while (end < lines.length && QUOTE.test(lines[end])) end++;
  const inside = lines.slice(at, end).map(line => line.replace(QUOTE, "")).join("\n");
  return [end, () => addBlocks(make("blockquote"), inside, depth + 1)];
}

function readList(lines, at, depth) {
  const [, margin, , number] = ITEM.exec(lines[at]);
  const items = [];
  let end = at;
  while (end < lines.length) {
    const found = ITEM.exec(lines[end]);
    if (!found || found[1].length > margin.length + 1 || !found[3] !== !number) break;
    const next = endOfItem(lines, end, found[1].length);
    const width = found[0].length;
    const inside = lines.slice(end + 1, next).map(line => line.replace(new RegExp(`^ {0,${width}}`), ""));
    items.push([lines[end].slice(width), ...inside].join("\n"));
    end = next;
  }
  return [end, () => {
    const list = make(number ? "ol" : "ul");
    if (number) list.start = Number(number);
    list.append(...items.map(item => addBlocks(make("li"), item, depth + 1)));
    return list;
  }];
}

function endOfItem(lines, at, margin) {
  // To an item belongs what is indented more than its own mark, also after empty lines.
  let end = at + 1;
  for (let next = end; next < lines.length; next++) {
    if (!lines[next].trim()) continue;
    if (lines[next].search(/\S/) <= margin + 1) {
      const goesOn = ITEM.test(lines[next]);
      return goesOn ? next : end;
    }
    end = next + 1;
  }
  return end;
}

function cellsOf(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split(/(?<!\\)\|/).map(cell => cell.trim());
}

function isTable(lines, at) {
  if (!lines[at].includes("|") || !lines[at + 1]?.includes("-")) return false;
  const rule = cellsOf(lines[at + 1]);
  return rule.length === cellsOf(lines[at]).length && rule.every(cell => /^:?-+:?$/.test(cell));
}

function readTable(lines, at) {
  let end = at + 2;
  while (end < lines.length && lines[end].includes("|")) end++;
  return [end, () => {
    const box = make("div", "table");
    const table = make("table");
    for (const [n, line] of [lines[at], ...lines.slice(at + 2, end)].entries()) {
      const row = make("tr");
      for (const cell of cellsOf(line)) row.append(addInline(make(n ? "td" : "th"), cell));
      table.append(row);
    }
    box.append(table);
    return box;
  }];
}

function readParagraph(lines, at, depth) {
  let end = at + 1;
  while (end < lines.length && lines[end].trim() && readerFor(lines, end, depth) === readParagraph) end++;
  const text = lines.slice(at, end).map(line => line.trim()).join("\n");
  return [end, () => addInline(make("p"), text)];
}

// Markdown inside a line

const LINK = /\[([^\[\]]+)\]\(([^()\s]+(?:\([^()\s]*\)[^()\s]*)*)\)/y;

export function addInline(parent, text, canLink = true) {
  // The first is a Windows path, in which backslashes and underscores are nothing but themselves.
  const marks = /\b[a-z]:\\[^\s<>"`|*]*|\\[\\*_`[\]#|]|`+|\*+|_+|\[|https?:\/\/[^\s<>"`|*]+|\n/gi;
  const pieces = [];
  const open = [];
  const codeEnds = endsOfCode(text);
  let from = 0;
  for (let found; (found = marks.exec(text));) {
    const [mark] = found;
    const at = found.index;
    let end = at + mark.length;
    if (at > from) pieces.push(text.slice(from, at));
    if (mark === "\n") {
      pieces.push(make("br"));
    } else if (mark[0] === "\\") {
      pieces.push(mark[1]);
    } else if (mark[0] === "`") {
      const close = codeEnds.get(at);
      pieces.push(close ? make("code", "", withoutPadding(text.slice(end, close))) : mark);
      if (close) end = close + mark.length;
    } else if (mark === "[") {
      LINK.lastIndex = at;
      const link = canLink && LINK.exec(text);
      const address = link && webAddress(link[2]);
      pieces.push(address ? linkButton(addInline(make("span"), link[1], false).childNodes, address) : mark);
      if (address) end = at + link[0].length;
    } else if (mark[0] === "*" || mark[0] === "_") {
      takeEmphasis(pieces, open, text, at, mark);
    } else {
      const plain = withoutEnding(mark);
      const address = canLink && webAddress(plain);
      pieces.push(address ? linkButton([plain], address) : plain);
      end = at + plain.length;
    }
    from = marks.lastIndex = end;
  }
  pieces.push(text.slice(from));
  parent.append(...pieces.map(asChild));
  parent.normalize();
  return parent;
}

// A mark that nothing has closed is {text, at}. A link has a text of its own, too.
const asChild = piece => piece instanceof Node ? piece : piece.text ?? piece;

function endsOfCode(text) {
  // For every run of backticks, where the next run of the same length is
  const ends = new Map();
  const next = new Map();
  for (const run of [...text.matchAll(/`+/g)].reverse()) {
    ends.set(run.index, next.get(run[0].length));
    next.set(run[0].length, run.index);
  }
  return ends;
}

function withoutPadding(code) {
  const isPadded = code.startsWith(" ") && code.endsWith(" ") && code.trim();
  return isPadded ? code.slice(1, -1) : code;
}

function takeEmphasis(pieces, open, text, at, mark) {
  const isWord = letter => /[\p{L}\p{N}]/u.test(letter ?? "");
  const isSpace = letter => !letter?.trim();
  const [before, after] = [text[at - 1], text[at + mark.length]];
  // An underscore inside a word belongs to the word, as in a file name.
  const canClose = !isSpace(before) && !(mark[0] === "_" && isWord(after));
  const canOpen = !isSpace(after) && !(mark[0] === "_" && isWord(before)) && !(isWord(before) && !isWord(after));
  let left = mark.length;
  while (canClose && left && open.some(start => start.text[0] === mark[0])) {
    while (open.at(-1).text[0] !== mark[0]) open.pop();
    const start = open.at(-1);
    const size = Math.min(2, left, start.text.length);
    const inside = pieces.splice(start.at + 1);
    const element = make(size === 2 ? "strong" : "em");
    element.append(...inside.map(asChild));
    pieces.push(element);
    start.text = start.text.slice(size);
    if (!start.text) open.pop();
    left -= size;
  }
  if (!left) return;
  const rest = {text: mark.slice(0, left), at: pieces.length};
  pieces.push(rest);
  if (canOpen) open.push(rest);
  if (open.length > MOST_OPEN_MARKS) open.shift();
}

function withoutEnding(address) {
  // A full stop or a bracket behind an address isn't part of it, unless the bracket was opened inside.
  let unopened = address.split(")").length - address.split("(").length;
  let end = address.length;
  while (/[.,;:!?'\])}]/.test(address[end - 1])) {
    if (address[end - 1] === ")" && unopened-- <= 0) break;
    end--;
  }
  return address.slice(0, end);
}

export function webAddress(text) {
  let address;
  try {
    address = new URL(text);
  } catch {
    return null;
  }
  const isPlain = /^https?:\/\//i.test(text) && !address.username && !address.password;
  return isPlain ? address : null;
}

function linkButton(label, address) {
  const link = make("a", "link");
  link.href = address.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.append(apart(...label));
  // An address that is there in full needn't repeat its host. "a.com" doesn't show that a link leads to "a.co".
  const start = `${address.protocol}//${address.host}`;
  const text = link.textContent.toLowerCase();
  const showsHost = text.startsWith(start) && ["/", "?", "#", undefined].includes(text[start.length]);
  if (!showsHost) link.append(" ", make("span", "", `(${address.host})`));
  return link;
}
