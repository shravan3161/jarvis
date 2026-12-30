// Which voice suits Jarvis best: of those in an ElevenLabs account, and of those the device has itself.
// For ElevenLabs the same rules as in the PC version (jarvis/voice/choice.py).

// ElevenLabs ends many of the voices that come with every account on this day.
const PREMADE_END = Date.UTC(2027, 0, 1);
const BRITISH = ["british", "uk", "gb"];
const FITTING = ["calm", "deep"];
const LONGEST_NAME = 40;
const LONGEST_ABOUT = 60;

const wordsIn = text => typeof text === "string" ? text.replace(/[_-]/g, " ").toLowerCase().split(/\s+/) : [];
const holds = (text, words) => wordsIn(text).some(word => words.includes(word));
const printable = text => text.replace(/[\p{C}\s]+/gu, " ").trim();

export function bestVoices(found, now = Date.now()) {
  // Those that can be used, the best first. What ElevenLabs sends can have any shape, and none is an error.
  const usable = new Map();
  for (const voice of found) {
    if (voice && canBeUsed(voice, now) && !usable.has(voice.voice_id)) usable.set(voice.voice_id, voice);
  }
  const ranked = [...usable.values()].map(voice => ({voice, answers: answersFor(voice, now)}));
  ranked.sort((one, other) => {
    const at = one.answers.findIndex((answer, n) => answer !== other.answers[n]);
    return at < 0 ? 0 : Number(other.answers[at]) - Number(one.answers[at]);
  });
  return ranked.map(({voice}) => ({id: voice.voice_id, name: nameFor(voice), about: aboutIt(voice, now)}));
}

function canBeUsed(voice, now) {
  if (typeof voice.voice_id !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(voice.voice_id)) return false;
  const ends = voice.sharing?.disable_at_unix;
  return !(typeof ends === "number" && ends > 0) || ends * 1000 >= now;
}

function answersFor(voice, now) {
  // The answers to six questions. The first counts most.
  const labels = voice.labels ?? {};
  return [
    wordsIn(labels.gender).join() === "male",
    now >= PREMADE_END || voice.category !== "premade",
    holds(labels.accent, BRITISH),
    speaksHindi(voice),
    [labels.description, voice.description, voice.name].some(text => holds(text, FITTING)),
    [labels.use_case, voice.description].some(text => holds(text, ["conversational"])),
  ];
}

const speaksHindi = voice => Array.isArray(voice.verified_languages) && voice.verified_languages.some(one => one?.language === "hi");

function nameFor(voice) {
  const name = typeof voice.name === "string" ? printable(voice.name.split(/ [-–] /)[0]).slice(0, LONGEST_NAME).trim() : "";
  return name || "Unnamed voice";
}

function aboutIt(voice, now) {
  const labels = voice.labels ?? {};
  const known = [labels.gender, labels.accent, labels.description].filter(text => typeof text === "string" && printable(text));
  const about = [known.map(printable).join(", ").slice(0, LONGEST_ABOUT)];
  if (speaksHindi(voice)) about.push("Hindi");
  if (voice.category === "premade" && now < PREMADE_END) about.push("may stop on 31 December");
  return about.filter(Boolean).join(", ");
}

// The voices of the device. Their names are all that tells a man's voice from a woman's.

const MALE = /\b(male|daniel|arthur|oliver|jamie|malcolm|ryan|george|thomas|rishi|prabhat|madhur|hemant|aaron|alex|fred|david|mark|guy|gordon|lee)\b/i;
const FEMALE = /\b(female|kate|serena|martha|stephanie|sonia|libby|hazel|susan|samantha|karen|moira|tessa|zira|aria|jenny|lekha|swara|kalpana|neerja|heera)\b/i;
const FINE = /\b(premium|enhanced|natural|online|neural|google)\b/i;
const ODD = /\b(eloquence|eddy|flo|grandma|grandpa|reed|rocko|sandy|shelley|albert|bad news|bahh|bells|boing|bubbles|cellos|good news|jester|organ|superstar|trinoids|whisper|wobble|zarvox|ralph|junior|kathy|fred)\b/i;

export function deviceVoices(language) {
  // Those for a language, "en" or "hi", the best first
  const all = window.speechSynthesis?.getVoices() ?? [];
  const points = voice => {
    const place = voice.lang.replace("_", "-").toLowerCase();
    return (ODD.test(voice.name) ? -20 : 0) + (MALE.test(voice.name) && !/female/i.test(voice.name) ? 8 : FEMALE.test(voice.name) ? 0 : 3)
      + (place === "en-gb" ? 6 : place === "en-in" ? 1 : 0) + (FINE.test(voice.name) ? 4 : 0);
  };
  return all.filter(voice => voice.lang.toLowerCase().startsWith(language)).sort((one, other) => points(other) - points(one));
}
