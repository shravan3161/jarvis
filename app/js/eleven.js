// ElevenLabs, straight from the browser: its voices, its speech and its listening. Which form the requests have was
// measured with the PC version (jarvis/voice/elevenlabs.py). The key goes into one header and nowhere else.

import {ELEVEN, ELEVEN_LIVE} from "./trial.js";
import {hasDevanagari, languageOf} from "./language.js";

export const SPOKEN_RATE = 22_050;
export const HEARD_RATE = 16_000;

const SPEAKING_MODEL = "eleven_flash_v2_5";
const LISTENING_MODEL = "scribe_v3";
const LIVE_MODEL = "scribe_v3_live";
const MOST_PAGES = 5;
const SECONDS = {speak: 8, hear: 20, voices: 15, token: 6};
// A token opens one connection, within fifteen minutes.
const TOKEN_LASTS = 12 * 60_000;

const CODES = Object.fromEntries(Object.entries({
  busy: ["rate_limit_exceeded", "concurrent_limit_exceeded", "too_many_concurrent_requests", "system_busy", "rate_limited",
    "queue_overflow", "resource_exhausted"],
  bad_key: ["invalid_api_key", "missing_api_key", "auth_error"],
  no_permission: ["insufficient_permissions", "missing_permissions", "unaccepted_terms"],
  no_credit: ["insufficient_credits", "quota_exceeded"],
  voice_gone: ["voice_not_found", "invalid_voice_id", "voice_access_denied"],
}).flatMap(([reason, codes]) => codes.map(code => [code, reason])));
const STATUSES = {401: "bad_key", 402: "no_credit", 403: "no_permission", 429: "busy"};

export class ElevenFailed extends Error {
  // use: "speak", "hear" or "voices"
  constructor(code, use) {
    super(code);
    this.code = code;
    this.use = use;
  }
}

export const reasonFor = code => CODES[code] ?? null;

async function ask(use, address, key, options = {}, signal) {
  const either = new AbortController();
  const stop = () => either.abort();
  const timer = setTimeout(stop, SECONDS[use] * 1000);
  signal?.addEventListener("abort", stop);
  let response;
  try {
    // A redirect would take the key along.
    response = await fetch(ELEVEN + address, {
      ...options, headers: {...options.headers, "xi-api-key": key}, signal: either.signal, redirect: "error", cache: "no-store",
      credentials: "omit", referrerPolicy: "no-referrer",
    });
  } catch {
    signal?.throwIfAborted();
    throw new ElevenFailed(either.signal.aborted ? "timeout" : "offline", use === "token" ? "hear" : use);
  } finally {
    clearTimeout(timer);
  }
  if (response.ok) return response;
  let detail = {};
  try {
    detail = (await response.json()).detail ?? {};
  } catch {
    // The status says enough.
  }
  const code = CODES[detail.code] ?? CODES[detail.status] ?? STATUSES[response.status]
    ?? (response.status >= 500 ? "server" : "refused");
  throw new ElevenFailed(code, use === "token" ? "hear" : use);
}

export async function* speech(key, voice, text, before, signal) {
  // The sound of one sentence, as bytes, while it is being made
  const body = {text, model_id: SPEAKING_MODEL, apply_text_normalization: "on"};
  if (before) body.previous_text = before;
  if (hasDevanagari(text) || languageOf(text) === "hi") body.language_code = "hi";
  const response = await ask("speak", `/v1/text-to-speech/${encodeURIComponent(voice)}/stream?output_format=pcm_${SPOKEN_RATE}`,
    key, {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify(body)}, signal);
  const reader = response.body.getReader();
  try {
    while (true) {
      const {done, value} = await reader.read();
      signal?.throwIfAborted();
      if (done) return;
      yield value;
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}

export async function hear(key, pcm, signal) {
  // What was said in a whole recording
  const form = new FormData();
  const fields = {model_id: LISTENING_MODEL, file_format: "pcm_s16le_16", tag_audio_events: "false", language_code: "hi",
    secondary_language_codes: "en"};
  for (const [name, value] of Object.entries(fields)) form.append(name, value);
  form.append("file", new Blob([pcm], {type: "application/octet-stream"}), "speech.pcm");
  const response = await ask("hear", "/v1/speech-to-text", key, {method: "POST", body: form}, signal);
  return String((await response.json()).text ?? "").trim();
}

export async function voices(key) {
  const found = [];
  let page = "";
  for (let n = 0; n < MOST_PAGES; n++) {
    const response = await ask("voices", `/v2/voices?page_size=100${page && `&next_page_token=${encodeURIComponent(page)}`}`, key);
    const answer = await response.json();
    if (!Array.isArray(answer.voices)) throw new ElevenFailed("refused", "voices");
    found.push(...answer.voices);
    page = answer.has_more === true && typeof answer.next_page_token === "string" ? answer.next_page_token : "";
    if (!page) break;
  }
  return found;
}

let token = null;

export function readyToken(key) {
  // Fetches the token for the next recording ahead of time, so that nobody waits for it. The key itself can't go with a
  // WebSocket, and mustn't stand in an address. A token may, because it opens one connection and is worth nothing after.
  if (token?.key === key && Date.now() < token.until) return token.promise;
  const promise = ask("token", "/v1/single-use-token/realtime_scribe", key, {method: "POST"})
    .then(async response => (await response.json()).token);
  promise.catch(() => { if (token?.promise === promise) token = null; });
  token = {key, promise, until: Date.now() + TOKEN_LASTS};
  return promise;
}

export async function openLive(key) {
  // The connection that turns speech into words while it is being spoken
  const given = await readyToken(key);
  token = null;
  const wanted = new URLSearchParams({
    model_id: LIVE_MODEL, audio_format: "pcm_16000", language_code: "hi", secondary_languages: "en", multilang_mode: "true",
    commit_strategy: "turn_prediction", end_of_turn_threshold: "0.7", token: given,
  });
  return new WebSocket(`${ELEVEN_LIVE}/v1/speech-to-text/realtime?${wanted}`);
}
