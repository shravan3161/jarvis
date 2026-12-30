// Which part of a reply is read aloud, and how. The same rules as in the PC version (jarvis/voice/text.py).

import {languageOf} from "./language.js";
import {inHindiWords} from "./numbers.js";

const LONGEST_SPOKEN = 6000;
const LONGEST_NOTE = 200;

const ABBREVIATIONS = new Set(["mr", "mrs", "ms", "dr", "st", "prof", "no", "vs", "etc", "approx", "e.g", "i.e", "rs",
  "डॉ", "प्रो", "रु"]);
// The Hindi full stop needs no space behind it.
const SENTENCE_END = /(?:[.!?…]+["'”’)\]]*(?=\s|$)|[।॥]+["'”’)\]]*)/g;
// An empty line, or a line that starts a list, a heading, a quote, a table or a code block
const PARAGRAPH_END = /^[ \t]*(?:\n|[-*+•][ \t]|\d{1,3}[.)][ \t]|#{1,6}[ \t]|>|\||```|~~~)/gm;

const SPOKEN = /[\p{L}\p{M}\p{N} .,;:!?'"()%&+\-/°$₹@…–—’“”।॥]/u;
// They choose between the forms of a sign, and have no sound.
const FORM_MARK = /[\ufe00-\ufe0f]/;
const CURRENCIES = {"£": ["pound", "pounds"], "€": ["euro", "euros"], "₹": ["rupee", "rupees"], "$": ["dollar", "dollars"]};
const AMOUNT = /(?<![\p{L}\p{N}_])([£€₹$])\s?(\d+(?:,\d+)*(?:\.\d+)?)(\s(?:thousand|lakh|crore|million|billion|trillion)\b)?/gu;
// What a voice leaves out, or reads as something else: "−5" as "5", "10–15" as "ten fifteen"
const SIGNS = [
  [/=(?=\s*[-−]?[\d£€₹$])/g, " equals "], [/(?<=\d)–(?=[\d£€₹$])/g, " to "], [/−|(?<![\p{L}\p{N}_])–(?=\d)/gu, " minus "],
  [/×/g, " times "], [/÷/g, " divided by "], [/≈/g, " about "],
];
const SIGNS_WITH_WORDS = "=×÷≈−£€";
const MARKDOWN = "(?:\\*\\*|__|~~|`|\\*)";
const MARKS = new RegExp(MARKDOWN, "g");
const MARKS_BETWEEN_DIGITS = new RegExp(`(?<=\\d)${MARKDOWN}+(?=\\d)`, "g");
// A voice takes 12,50,000 for two numbers.
const INDIAN_NUMBER = /\b\d{1,2}(?:,\d\d)+,\d{3}\b/g;

export class SpeechFeed {
  // Takes a reply while it streams and passes on the sentences that are read aloud: those of the first paragraph of each
  // stretch of text. A new stretch starts after every tool call.

  #say;
  #text = "";
  #done = 0;
  #isOpen = false;

  constructor(say) {
    this.#say = say;
  }

  begin() {
    [this.#text, this.#done, this.#isOpen] = ["", 0, true];
  }

  add(text) {
    if (!this.#isOpen) return;
    this.#text += text;
    this.#passOn(false);
  }

  end() {
    if (this.#isOpen) this.#passOn(true);
    this.#isOpen = false;
  }

  drop() {
    [this.#text, this.#done, this.#isOpen] = ["", 0, false];
  }

  note(text) {
    // The first sentence of what Claude says about its work
    const [first] = splitSentences(text, true)[0];
    if (first) this.#readOut(first.length <= LONGEST_NOTE ? first : first.slice(0, LONGEST_NOTE).replace(/\s\S*$/, ""));
  }

  #passOn(stretchIsOver) {
    const [spoken, isOver] = spokenPart(this.#text);
    const [sentences, rest] = splitSentences(spoken.slice(this.#done), isOver || stretchIsOver);
    this.#done = spoken.length - rest.length;
    this.#isOpen = !isOver;
    sentences.forEach(sentence => this.#readOut(sentence));
  }

  #readOut(sentence) {
    const words = speakable(sentence);
    if (words) this.#say(words);
  }
}

export function splitSentences(text, isAll) {
  // The complete sentences and the rest. isAll: no more text comes, so the rest is a sentence too.
  const sentences = [];
  let start = 0;
  for (const end of sentenceEnds(text, isAll)) {
    sentences.push(text.slice(start, end).trim());
    start = end;
  }
  const rest = text.slice(start);
  if (isAll && rest.trim()) return [[...sentences, rest.trim()], ""];
  return [sentences, isAll ? "" : rest];
}

export function speakable(sentence) {
  // Turns markdown and signs into something that sounds right.
  let text = sentence.normalize("NFC")
    .replace(/!?\[([^\]]*)\]\([^)\s]*(?:\s[^)]*)?\)/g, "$1")
    .replace(/(?:https?:\/\/|(?=www\.))([^\s/?#<>()]+)[^\s<>()]*?(?=[.,;:!?]*(?:[\s<>()]|$))/g, "$1")
    .replace(/(?<=\d)(\s?)\\?\*\1(?=\d)/g, "$1×$1")
    .replace(MARKS_BETWEEN_DIGITS, " ")
    .replace(MARKS, "")
    .replace(/(?<![\p{L}\p{N}_])_(\S.*?)_(?![\p{L}\p{N}_])/gu, "$1")
    .replace(/(?<=[\p{L}\p{M}\p{N}_])\/[-–](?![\p{L}\p{N}_])/gu, "")
    .replace(/(?<=\d)[^\p{L}\p{N}_\s]+(?=\d)/gu, signs => [...signs]
      .map(sign => isSpoken(sign) || SIGNS_WITH_WORDS.includes(sign) ? sign : " ").join(""));
  text = languageOf(text) === "hi" ? inHindiWords(text) : inEnglishWords(text);
  text = [...text.replace(/[_\\\s]/g, " ")].filter(isSpoken).join("").replace(/ {2,}/g, " ").trim();
  return /[\p{L}\p{N}]/u.test(text) ? text : "";
}

const isSpoken = sign => SPOKEN.test(sign) && !FORM_MARK.test(sign);

function inEnglishWords(text) {
  let words = text;
  for (const [sign, word] of SIGNS) words = words.replace(sign, word);
  words = words.replace(AMOUNT, (whole, sign, given, scale) => {
    const number = given.replaceAll(",", "");
    const [one, many] = CURRENCIES[sign];
    return `${number}${scale ?? ""} ${number === "1" && !scale ? one : many}`;
  });
  return words.replace(INDIAN_NUMBER, number => number.replaceAll(",", ""));
}

function spokenPart(stretch) {
  // The part of a stretch that is read aloud, and whether the stretch has got past it
  const visible = stretch.search(/\S/);
  if (visible < 0) return [stretch, false];
  PARAGRAPH_END.lastIndex = stretch.lastIndexOf("\n", visible - 1) + 1;
  const end = PARAGRAPH_END.exec(stretch);
  const paragraph = end ? stretch.slice(0, end.index) : stretch;
  if (paragraph.length > LONGEST_SPOKEN) {
    const ends = sentenceEnds(paragraph, false).filter(place => place <= LONGEST_SPOKEN);
    return [paragraph.slice(0, ends.at(-1) ?? 0), true];
  }
  return [paragraph, Boolean(end)];
}

function sentenceEnds(text, isAll) {
  const ends = [];
  for (const found of text.matchAll(SENTENCE_END)) {
    const end = found.index + found[0].length;
    const following = text.slice(end).trimStart();
    if (!following && !isAll) break;
    if (/^\p{Ll}/u.test(following) || isAbbreviation(text, found)) continue;
    ends.push(end);
  }
  return ends;
}

function isAbbreviation(text, found) {
  if (found[0][0] !== ".") return false;
  const word = (text.slice(0, found.index).split(/\s+/).at(-1) ?? "").replace(/^[("'“‘]+/, "");
  return ABBREVIATIONS.has(word.toLowerCase()) || /^[A-Z]$/.test(word);
}
