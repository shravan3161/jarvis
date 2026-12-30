// What the owner reads when something goes wrong, and the button below it.

import {isAndroid, isIOS, isInstalled, isMac, thisDevice} from "./device.js";
import {PROBLEMS_IN_HINDI} from "./lines.js";
import {nameOf} from "./prices.js";

const CONSOLE = {label: "Open the Console", link: "https://platform.claude.com/"};
const BILLING = {label: "Open the billing page", link: "https://platform.claude.com/spending/billing"};
const KEY_PAGE = {label: "Put in another key", page: "key"};

const TEXTS = {
  spend_limit: "Your Anthropic account has reached its spending limit. Raise the limit on the billing page, or wait until "
    + "it starts afresh.",
  on_hold: "Anthropic has put your account on hold. The Anthropic Console says what you can do.",
  offline: "I can't reach Claude. Check the internet connection, then ask again.",
  timeout: "Claude took too long to answer. Ask again, or ask for something smaller.",
  bad_key: "Claude doesn't accept your key. Create a new one and put it in.",
  not_from_a_page: "Your Anthropic organization doesn't let its keys be used from a web page, and this app is one. Use a "
    + "key from another account, or ask whoever runs the organization.",
  no_credit: "Your Anthropic account has no credit for Jarvis. Add some on the billing page, then ask again. If you pay "
    + "for Claude Max, Ultra or Team, you can claim monthly API credit on claude.ai, in the settings under Billing.",
  forbidden: "Your Anthropic account isn't allowed to use this model. Check in the Anthropic Console which workspace the "
    + "key belongs to, or choose another model in the settings.",
  no_model: "Claude no longer offers {model}. Choose another model.",
  too_big: "That was too much for Claude to take in at once, so I've started a new conversation. Ask again with less in "
    + "one go.",
  first_bad_request: "Claude turned that request down, most likely because your Anthropic account has no credit yet. Add "
    + "some on the billing page, then ask again. If it has credit, the account has to let Anthropic keep requests for "
    + "30 days, or you choose another model in the settings.",
  bad_request: "Claude couldn't carry on with this conversation, so I've started a new one. Please ask again.",
  rate_limit: "Claude is getting too many requests from your account. Wait a minute, then ask again.",
  overloaded: "Claude is very busy right now. Wait a minute, then ask again.",
  server: "Claude had a problem on its side. Ask again in a moment.",
  cut_off: "The connection to Claude broke off in the middle of the reply. Ask again.",
  bad_reply: "Claude sent something Jarvis couldn't read. Ask again.",
  refused: "Claude's safety check stopped that reply, so I've left it out. Nothing is broken. Try asking in another way, "
    + "or ask for something else.",
  refused_again: "Claude's safety check keeps stopping this conversation, so I've started a new one. Please ask again.",
  too_long: "That reply reached the length limit and was cut off. Ask me to carry on, or to keep it shorter.",
  context_full: "This conversation has become too long, so I've started a new one. Please ask again.",
  pause_limit: "The web search went on too long, so I stopped it. Ask again with a narrower question.",
  ended_early: "The reply ended before it was finished. Ask again.",
  internal: "Something went wrong inside Jarvis. Ask again. If it keeps happening, close the app fully and open it again.",
};

const BUTTONS = {
  spend_limit: BILLING, on_hold: CONSOLE, no_credit: BILLING, forbidden: CONSOLE, first_bad_request: BILLING,
  bad_key: KEY_PAGE, not_from_a_page: KEY_PAGE, no_model: {label: "Choose a model", page: "model"},
};
// The same history would be turned down again.
const ENDS_CONVERSATION = new Set(["first_bad_request", "bad_request", "too_big", "refused_again", "context_full"]);

export function problem(code, model = "") {
  const text = TEXTS[code].replace("{model}", nameOf(model));
  // The first sentence is said. What follows is advice, which is better read.
  const said = {en: `${text.split(". ")[0].replace(/\.$/, "")}.`, hi: PROBLEMS_IN_HINDI[code]};
  return {code, text, said, button: BUTTONS[code] ?? null, endsConversation: ENDS_CONVERSATION.has(code)};
}

// Listening and speaking

const settingsOf = isIOS
  ? `open the Settings app, ${isInstalled ? "look for Jarvis, or for Safari," : "then Apps, then Safari,"} and allow the microphone`
  : isAndroid ? "touch the sign in front of the address, or hold the icon of Jarvis and touch App info, then allow the microphone"
  : isMac ? "open System Settings, Privacy & Security, Microphone, and allow it there and in the browser"
  : "click the sign in front of the address and allow the microphone";

const switchDictationOn = isIOS ? "open the Settings app, then General, then Keyboard, and switch on Dictation"
  : isMac ? "open System Settings, then Keyboard, and switch on Dictation" : "look in the settings of the browser";

const EARS = {
  not_allowed: `Jarvis may not use the microphone. To change that, ${settingsOf}. You can type instead.`,
  service_off: `The speech recognition of this ${thisDevice} is switched off. To change that, ${switchDictationOn}. You can type instead.`,
  no_service: "The speech recognition of this browser can't be reached. Chromium, Brave and some others have none of their own: "
    + "use Google Chrome or Edge, or put in an ElevenLabs key in the settings under Voice. You can always type.",
  no_microphone: `This ${thisDevice} has no microphone that Jarvis can use. You can type instead.`,
  busy_microphone: "Another app is using the microphone. Close it, then press again.",
  no_ears: "This browser can't turn speech into words by itself. Type, use the microphone key on the keyboard, or put in "
    + "an ElevenLabs key in the settings under Voice.",
  deaf: `The speech recognition of this ${thisDevice} didn't answer. `
    + (isIOS ? "That is a known fault of iOS 27: close the app fully and open it again, or use the microphone key on the "
      + "keyboard. With an ElevenLabs key Jarvis hears you without it." : "Press again, or type."),
  offline: "Your words couldn't be recognised, because there is no connection. Check the internet, then press again.",
  no_language: "This browser doesn't know the language you speak to Jarvis in. Choose another one in the settings under Voice.",
};

const ELEVEN = {
  offline: "ElevenLabs can't be reached, so Jarvis {instead} for now.",
  timeout: "ElevenLabs is answering too slowly, so Jarvis {instead} for now.",
  busy: "ElevenLabs is getting too many requests from your account, so Jarvis {instead} for now.",
  server: "ElevenLabs has a problem on its side, so Jarvis {instead} for now.",
  bad_key: "ElevenLabs doesn't accept your key, so Jarvis {instead}. Create a new key and put it in.",
  no_permission: "Your ElevenLabs key isn't allowed to {what}, so Jarvis {instead}. Allow it on the ElevenLabs key page, or "
    + "put in another key.",
  no_credit: "Your ElevenLabs account has no credit left, or its plan doesn't include this, so Jarvis {instead}. Check "
    + "your plan on the ElevenLabs site.",
  voice_gone: "ElevenLabs no longer lets Jarvis use this voice, so Jarvis {instead}. Choose another one.",
  refused: "ElevenLabs turned Jarvis's request down, so Jarvis {instead}.",
};
const VOICE_PAGE = {label: "Open the voice page", page: "voice"};
const ELEVEN_BUTTONS = {
  bad_key: VOICE_PAGE, no_permission: VOICE_PAGE, voice_gone: VOICE_PAGE,
  no_credit: {label: "Open ElevenLabs", link: "https://elevenlabs.io/app"},
};
const WHAT = {speak: "turn text into speech", hear: "turn speech into text", voices: "read your voices"};

export const earProblem = code => ({
  code, text: EARS[code], button: code === "no_ears" || code === "no_service" || code === "no_language" || code === "deaf" ? VOICE_PAGE : null,
});

export function elevenProblem(code, use, instead) {
  const text = (ELEVEN[code] ?? ELEVEN.refused).replace("{instead}", instead).replace("{what}", WHAT[use]);
  return {code, text, button: ELEVEN_BUTTONS[code] ?? null};
}
