// Numbers as Hindi words, because nobody can say how a voice reads digits in the middle of a Hindi sentence.
// The same rules as in the PC version (jarvis/voice/numbers.py).

// 0 to 99, ten in a line. Hindi has a word of its own for each of them.
const WORDS = `
शून्य एक दो तीन चार पाँच छह सात आठ नौ
दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस
बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस
तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस
चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास
पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ
साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर
सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी
अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी
नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे
`.trim().split(/\s+/);
const UNITS = [[10_000_000, "करोड़"], [100_000, "लाख"], [1_000, "हज़ार"], [100, "सौ"]];
const HALVES = {0: "आधा", 1: "डेढ़", 2: "ढाई"};
const PARTS_OF_DAY = [[20, "रात"], [16, "शाम"], [12, "दोपहर"], [4, "सुबह"], [0, "रात"]];
const CURRENCIES = {"$": "डॉलर", "€": "यूरो", "£": "पाउंड"};
const LEAST_DIGIT_BY_DIGIT = 10;
const LEAST_OF_A_CODE = 4;

const LETTER = "[\\p{L}\\p{M}]";
const NOT_AFTER = `(?<!${LETTER})`;
const NOT_BEFORE = `(?!${LETTER})`;
// From its first digit to its last. One that touches a Latin letter is part of a name, such as MP3 or 4K, and stays.
const START = "(?<![A-Za-z\\d])(?<!\\d[.,])";
const END = "(?![A-Za-z\\d]|[.,]\\d)";
const ANY_NUMBER = "\\d+(?:[.,]\\d+)*";
const GROUPS = `${START}\\d{3,}(?:[ -]\\d{3,})*${END}`;
const MONEY = `(?:₹|\\$|€|£|${NOT_AFTER}(?:Rs|रु)\\.?)`;
const AMOUNT_NEXT = "(?=\\s*[-−–]?(?:[\\d₹$€£]|Rs|रु))";

const NUMBER = new RegExp(START + ANY_NUMBER + END, "gu");
const ONE_NUMBER = /^(?:\d{1,3}(?:,\d{2,3})*,\d{3}|\d+)(?:\.\d+)?$/;
const IN_GROUPS = new RegExp(GROUPS, "gu");
// A PIN of the bank, a code from a message, and the postal code
const CODE = new RegExp(`(${NOT_AFTER}(?:OTP|PIN|code|pincode|ओटीपी|पिन|कोड|पिनकोड)${NOT_BEFORE}\\s*:?\\s*`
  + `(?:(?:hai|है)${NOT_BEFORE}\\s*:?\\s*)?)(${GROUPS})`, "giu");
const MONEY_BEFORE = new RegExp(`${MONEY}\\s*$`, "u");
const MINUS = new RegExp(`${NOT_AFTER}(?<!\\d)[-–](?=(?:${MONEY}\\s*|${START})${ANY_NUMBER}${END})`, "gu");
const TIME = new RegExp(`${START}(?<!:)([01]?\\d|2[0-3]):([0-5]\\d)(?![\\d:])`
  + `(?:\\s?([ap])(?:m(?![A-Za-z])|\\.m\\.))?(?:\\s?(?:baje|बजे)${NOT_BEFORE})?(?![A-Za-z])`, "giu");
// With hundreds of thousands and the like, the currency comes last: ₹2 lakh is "two lakh rupees".
const AMOUNT = new RegExp(`(${MONEY})\\s*(${ANY_NUMBER})${END}`
  + `(?:\\s?(lakhs?|crores?|million|billion|लाख|करोड़?|हज़?ार)${NOT_BEFORE})?`, "giu");
const SIGNS_BETWEEN = [
  ["×", "गुणा"], ["÷", "भाग"], [`=${AMOUNT_NEXT}`, "बराबर"], ["≈", "लगभग"], [`−${AMOUNT_NEXT}`, "माइनस"],
].map(([sign, word]) => [new RegExp(`\\s*${sign}\\s*`, "gu"), ` ${word} `]);
const SIGNS = [["%", "प्रतिशत"], ["°(?:\\s?C(?![A-Za-z]))?", "डिग्री"]].map(([sign, word]) => [
  new RegExp(`\\s*${sign}(?![\\p{L}\\p{N}])`, "gu"), new RegExp(`\\s*${sign}`, "gu"), word,
]);

export function inHindiWords(sentence) {
  // Writes the numbers in a Hindi sentence as words. It may be in either script, and English words stay.
  let text = sentence.normalize("NFC").replace(/[०-९]/g, digit => String(digit.codePointAt(0) - 0x966));
  text = replace(TIME, time, text);
  text = replace(CODE, code, text);
  text = replace(IN_GROUPS, digitByDigit, text);
  for (const [sign, word] of SIGNS_BETWEEN) text = text.replace(sign, word);
  // While the signs of the currencies are still there
  text = text.replace(MINUS, "माइनस ");
  text = replace(AMOUNT, amount, text);
  for (const [atEnd, anywhere, word] of SIGNS) text = text.replace(atEnd, ` ${word}`).replace(anywhere, ` ${word} `);
  return replace(NUMBER, found => number(found[0]), text);
}

function replace(pattern, inWords, text) {
  // Keeps the new words apart from a word that touches the number, as in कुल₹500. But 10वीं is one word.
  const isLetter = sign => new RegExp(LETTER, "u").test(sign ?? "");
  let result = "";
  let from = 0;
  for (const found of text.matchAll(pattern)) {
    const [before, after] = [text[found.index - 1], text[found.index + found[0].length]];
    result += text.slice(from, found.index) + (isLetter(before) ? " " : "") + inWords(found)
      + (isLetter(after) && after !== "व" ? " " : "");
    from = found.index + found[0].length;
  }
  return result + text.slice(from);
}

function time([, hours, minutes, half]) {
  let hour = Number(hours);
  if (half) hour = hour % 12 + (half.toLowerCase() === "p" ? 12 : 0);
  const isSaidPlainly = !half && hour >= 1 && hour <= 12;
  const part = isSaidPlainly ? "" : `${PARTS_OF_DAY.find(([start]) => hour >= start)[1]} `;
  return part + byTheClock((hour + 11) % 12 + 1, Number(minutes));
}

function byTheClock(hour, minute) {
  // Quarters and halves have words of their own, and a quarter to six is named after the six.
  if (minute === 0) return `${WORDS[hour]} बजे`;
  if (minute === 15) return `सवा ${WORDS[hour]} बजे`;
  if (minute === 30) return `${andAHalf(hour)} बजे`;
  if (minute === 45) return `पौने ${WORDS[hour % 12 + 1]} बजे`;
  return `${WORDS[hour]} बजकर ${WORDS[minute]} मिनट`;
}

function code([whole, name, given]) {
  const digits = given.replace(/\D/g, "");
  return digits.length >= LEAST_OF_A_CODE ? name + digitsOf(digits) : whole;
}

function digitByDigit(found) {
  // Phone and account numbers, which are long. An amount can be as long and isn't one.
  const digits = found[0].replace(/\D/g, "");
  const isAmount = MONEY_BEFORE.test(found.input.slice(0, found.index));
  return isAmount || digits.length < LEAST_DIGIT_BY_DIGIT ? found[0] : digitsOf(digits);
}

function amount([, sign, given, scale]) {
  if (scale) return `${number(given)} ${scale} ${CURRENCIES[sign] ?? "रुपये"}`;
  if (sign in CURRENCIES) return `${number(given)} ${CURRENCIES[sign]}`;
  const [rupees, paise = ""] = given.split(".");
  if (paise.length !== 2) return counted(given, "रुपया", "रुपये");
  const parts = [];
  if (/[^0]/.test(rupees) || paise === "00") parts.push(counted(rupees, "रुपया", "रुपये"));
  if (paise !== "00") parts.push(counted(paise.replace(/^0/, ""), "पैसा", "पैसे"));
  return parts.join(" ");
}

const counted = (given, one, many) => `${number(given)} ${given === "1" ? one : many}`;

function number(given) {
  // Several with marks between them, such as 1,2,3 or 24.12.2026, are read one by one.
  if (!ONE_NUMBER.test(given)) return given.replace(/\d+/g, part => number(part));
  const [whole, decimals] = given.replaceAll(",", "").split(".");
  if (!decimals) return whole.startsWith("0") ? digitsOf(whole) : wholeNumber(Number(whole));
  if (decimals === "5" && Number(whole) < 100) return andAHalf(Number(whole));
  return `${wholeNumber(Number(whole))} दशमलव ${digitsOf(decimals)}`;
}

function wholeNumber(given) {
  if (given === 100) return "सौ";
  const words = [];
  let left = given;
  // 1,250 is "twelve hundred fifty".
  for (const [size, name] of given >= 1_100 && given < 2_000 ? UNITS.slice(-1) : UNITS) {
    const count = Math.floor(left / size);
    left %= size;
    if (count) words.push(wholeNumber(count), name);
  }
  if (left || !words.length) words.push(WORDS[left]);
  return words.join(" ");
}

const andAHalf = given => HALVES[given] ?? `साढ़े ${WORDS[given]}`;

const digitsOf = digits => [...digits].map(digit => WORDS[Number(digit)]).join(" ");
