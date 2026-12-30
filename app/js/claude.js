// Claude's Messages API, straight from the browser: writes the request, reads the stream, and says which problem is
// behind an error. The key goes into one header and nowhere else.

import {COMPACTION_INSTRUCTIONS} from "./prompts.js";
import {known} from "./prices.js";
import {CLAUDE} from "./trial.js";
import {wait} from "./dom.js";

const VERSION = "2026-10-21";
const FALLBACK_BETA = "server-side-fallback-2026-07-01";
const SHORTEN_BETA = "compact-2026-01-12";
const NOTES_BETA = "thinking-display-updates-2026-08-18";
const SHORTEN_FROM = 60_000;
const MOST_TOKENS = 32_000;
const WEB_TOOLS = [
  {type: "web_search_20260318", name: "web_search", max_uses: 8},
  {type: "web_fetch_20260318", name: "web_fetch", max_uses: 8},
];

const FIRST_ANSWER_SECONDS = 90;
const NEXT_PIECE_SECONDS = 90;
const TRIES = 3;
const FIRST_PAUSE = 600;

// The two messages whose wording counts: nothing else tells them from others with the same status.
const NO_CREDIT = "credit balance is too low";
const NOT_FROM_A_PAGE = "CORS requests are not allowed";
const STATUSES = {
  401: "bad_key", 402: "no_credit", 403: "forbidden", 404: "no_model", 408: "timeout", 413: "too_big", 429: "rate_limit",
  504: "timeout", 529: "overloaded",
};
const EVENTS = {overloaded_error: "overloaded", rate_limit_error: "rate_limit", timeout_error: "timeout", api_error: "server"};
// What another try may put right, as long as nothing of the reply has come
const PASSING = new Set(["offline", "rate_limit", "overloaded", "server"]);

export class CallFailed extends Error {
  // code: one of those in problems.js. opened: Claude had begun to answer.
  constructor(code, opened = false) {
    super(code);
    this.code = code;
    this.opened = opened;
  }
}

function headers(key, betas = []) {
  return {
    "content-type": "application/json",
    "x-api-key": key,
    "anthropic-version": VERSION,
    "anthropic-dangerous-direct-browser-access": "true",
    ...(betas.length ? {"anthropic-beta": betas.join(",")} : {}),
  };
}

export function toWire({model, effort, system, tools, messages, container, isPlain}) {
  // Whatever stands in front of a message must stay the same to the letter from one call to the next, because Claude
  // compares it with what it has kept, and its thinking is bound to it.
  const {showsNotes, hasFallback} = known(model);
  const body = {
    model,
    max_tokens: MOST_TOKENS,
    stream: true,
    output_config: {effort},
    system: [{type: "text", text: system, cache_control: {type: "ephemeral"}}],
    cache_control: {type: "ephemeral"},
    messages,
    tools: isPlain ? tools : [...tools, ...WEB_TOOLS],
    ...(container ? {container} : {}),
  };
  if (isPlain) return {body, betas: []};
  // What an account may lack: shortening, another model that takes over, and notes about the work
  const betas = [SHORTEN_BETA];
  body.context_management = {edits: [{
    type: "compact_20260112", trigger: {type: "input_tokens", value: SHORTEN_FROM}, instructions: COMPACTION_INSTRUCTIONS,
  }]};
  body.thinking = {type: "adaptive", ...(showsNotes ? {display: "updates"} : {})};
  if (showsNotes) betas.push(NOTES_BETA);
  if (hasFallback) {
    betas.push(FALLBACK_BETA);
    body.fallbacks = "default";
  }
  return {body, betas};
}

export async function checkKey(key, model) {
  // Asks about a model, which is free. Throws CallFailed if the key or the model doesn't work.
  const response = await send(`${CLAUDE}/v1/models/${encodeURIComponent(model)}`, {headers: headers(key)});
  if (!response.ok) throw new CallFailed(await codeOf(response));
}

export async function call(key, request, signal, onItem) {
  // Returns the whole reply. onItem gets its parts as they come: {text}, {starts: block} and {ends: block}.
  const {body, betas} = toWire(request);
  const sent = {method: "POST", headers: headers(key, betas), body: JSON.stringify(body)};
  for (let attempt = 1; ; attempt++) {
    try {
      const response = await send(`${CLAUDE}/v1/messages`, sent, signal);
      if (!response.ok) throw new CallFailed(await codeOf(response));
      return await readReply(response, signal, onItem);
    } catch (error) {
      const mayPass = error instanceof CallFailed && !error.opened && PASSING.has(error.code);
      if (!mayPass || attempt === TRIES || navigator.onLine === false) throw error;
    }
    await wait(FIRST_PAUSE * 2 ** (attempt - 1) * (1 + Math.random() / 2));
    signal.throwIfAborted();
  }
}

async function send(address, options, signal) {
  const tooLate = AbortSignal.timeout(FIRST_ANSWER_SECONDS * 1000);
  const either = new AbortController();
  const stop = () => either.abort();
  tooLate.addEventListener("abort", stop);
  signal?.addEventListener("abort", stop);
  if (signal?.aborted) throw signal.reason;
  try {
    // A redirect would take the key along.
    return await fetch(address, {...options, signal: either.signal, redirect: "error", cache: "no-store",
      credentials: "omit", referrerPolicy: "no-referrer"});
  } catch {
    if (signal?.aborted) throw signal.reason;
    throw new CallFailed(tooLate.aborted ? "timeout" : "offline");
  } finally {
    // From here on only the owner stops it, and how long each piece takes is watched while the reply is read.
    tooLate.removeEventListener("abort", stop);
  }
}

async function codeOf(response) {
  let error = {};
  try {
    error = (await response.json()).error ?? {};
  } catch {
    // The body isn't JSON, as from a server in between. The status says enough.
  }
  const words = String(error.message ?? "");
  const detail = String(error.details?.error_code ?? "");
  if (/spend_limit_reached/.test(detail)) return "spend_limit";
  if (detail === "organization_on_hold" || /organization_on_hold/.test(String(error.type))) return "on_hold";
  if (response.status === 401 && words.startsWith(NOT_FROM_A_PAGE)) return "not_from_a_page";
  if (response.status === 400) return words.includes(NO_CREDIT) ? "no_credit" : "bad_request";
  return STATUSES[response.status] ?? (response.status >= 500 ? "server" : "bad_request");
}

async function* eventsOf(response, signal) {
  // Server-sent events: blocks of lines with an empty line between them, of which only the data counts here
  const reader = response.body.getReader();
  const stop = () => reader.cancel().catch(() => {});
  signal?.addEventListener("abort", stop);
  const decoder = new TextDecoder();
  let left = "";
  try {
    while (true) {
      const {done, value} = await inTime(reader.read());
      if (signal?.aborted) throw signal.reason;
      if (done) return;
      const lines = (left + decoder.decode(value, {stream: true})).split(/\r?\n/);
      left = lines.pop();
      for (const line of lines) {
        if (line.startsWith("data:")) yield JSON.parse(line.slice(5));
      }
    }
  } finally {
    signal?.removeEventListener("abort", stop);
    stop();
  }
}

async function inTime(promise) {
  let timer;
  const tooLate = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new CallFailed("timeout", true)), NEXT_PIECE_SECONDS * 1000);
  });
  try {
    return await Promise.race([promise, tooLate]);
  } finally {
    clearTimeout(timer);
  }
}

async function readReply(response, signal, onItem) {
  const reply = {content: [], stop_reason: null, model: "", usage: {}, container: null};
  const inputs = new Map();
  let isWhole = false;
  try {
    for await (const event of eventsOf(response, signal)) {
      const block = reply.content[event.index];
      if (event.type === "message_start") {
        const {model, usage, container} = event.message;
        Object.assign(reply, {model, usage: {...usage}, container: container?.id ?? null});
      } else if (event.type === "content_block_start") {
        reply.content[event.index] = structuredClone(event.content_block);
        if ("input" in event.content_block) inputs.set(event.index, "");
        onItem({starts: event.content_block});
      } else if (event.type === "content_block_delta") {
        takeDelta(block, event.delta, inputs, event.index);
        if (event.delta.type === "text_delta") onItem({text: event.delta.text});
      } else if (event.type === "content_block_stop") {
        const written = inputs.get(event.index);
        if (written) block.input = JSON.parse(written);
        onItem({ends: block});
      } else if (event.type === "message_delta") {
        const {stop_reason, container} = event.delta;
        reply.stop_reason = stop_reason ?? reply.stop_reason;
        reply.container = container?.id ?? reply.container;
        for (const [name, count] of Object.entries(event.usage ?? {})) if (count != null) reply.usage[name] = count;
      } else if (event.type === "message_stop") {
        isWhole = true;
        break;
      } else if (event.type === "error") {
        throw new CallFailed(EVENTS[event.error?.type] ?? "cut_off", true);
      }
    }
  } catch (error) {
    if (signal?.aborted) throw signal.reason;
    if (error instanceof CallFailed) throw error;
    // Anything else that isn't a broken connection is a reply that nobody can read.
    throw new CallFailed(error instanceof SyntaxError ? "bad_reply" : "cut_off", true);
  }
  if (!isWhole) throw new CallFailed("cut_off", true);
  return reply;
}

function takeDelta(block, delta, inputs, index) {
  switch (delta.type) {
    case "text_delta": block.text += delta.text; break;
    case "input_json_delta": inputs.set(index, (inputs.get(index) ?? "") + delta.partial_json); break;
    case "thinking_delta": block.thinking += delta.thinking; break;
    case "signature_delta": block.signature = delta.signature; break;
    case "citations_delta": (block.citations ??= []).push(delta.citation); break;
    case "compaction_delta":
      block.content = delta.content;
      if (delta.encrypted_content != null) block.encrypted_content = delta.encrypted_content;
      break;
  }
}
