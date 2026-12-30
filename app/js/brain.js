// The conversation loop. It takes the owner's requests one by one, and calls Claude for each until it is answered.
//
// Whatever happens, a request ends with a message of Jarvis's as the last one in the history. Claude joins neighbouring
// messages of the same role, so the owner's next words would otherwise become part of a tool result.
// The same rules as in the PC version (jarvis/brain/loop.py).

import {call, CallFailed} from "./claude.js";
import {History, replayable, toolCalls, visibleText} from "./history.js";
import {hasDevanagari, languageOf} from "./language.js";
import {DONE, ONE_MOMENT, stepLimit} from "./lines.js";
import {asBlock} from "./photo.js";
import {costOf} from "./prices.js";
import {problem} from "./problems.js";
import {contextBlock, systemPrompt} from "./prompts.js";
import {sourcesOf} from "./sources.js";
import {labelFor, run, schemas} from "./tools.js";

const MOST_CALLS = 30;
const MOST_PAUSES = 5;
const MOST_REFUSALS = 3;
// Without the extras Claude doesn't shorten a long conversation by itself.
const LONGEST_PLAIN = 150_000;
// After such a pause a new conversation begins by itself. The old one can be opened again.
export const TOO_LONG_AGO = 8 * 3600_000;
const MOMENT = 2000;
const TITLE_LENGTH = 80;
const ONLY_A_PHOTO = "Look at this photo and say what matters in it.";

// How a request that didn't end by itself is closed in the history: after a part of a reply, and without one
const STOPPED = ["(The owner stopped me here.)", "The owner stopped me before I went any further."];
const FAILED = ["(A technical problem cut this reply off.)", "A technical problem stopped me before I could answer."];
const CUT_OFF = ["(This reply was cut off before the end.)", "My reply was cut off before I could say anything."];
const TOO_MANY_PAUSES = ["(The web search went on too long, so I stopped it here.)", "The web search went on too long, so I stopped it."];

const LIMIT_REACHED = `Not run: this request reached its limit of ${MOST_CALLS} steps.`;
const OWNER_STOPPED = "Not run: the owner stopped you first.";
const INTERRUPTED_NOTE = "This part of the response was interrupted before it finished.";

const CODE_OF_END = {max_tokens: "too_long", server_timeout: "timeout", model_context_window_exceeded: "context_full"};
const WITHOUT_EXTRAS = {
  text: "Claude turned down one of the extras Jarvis uses, so it works without web search until the app is opened again. "
    + "Check on the Capabilities page of the Anthropic Console that web search and web fetch are switched on.",
  button: {label: "Open that page", link: "https://platform.claude.com/settings/capabilities"},
};
const LONG_AGO = "Our last conversation was a while ago, so this is a new one. The old one is in the settings.";
const VERY_LONG = "That conversation had become very long, so this is a new one. The old one is in the settings.";

export class Brain {
  // The running conversation: {record, history, hasReply, refusals, size}, or null. record is what is kept on the device.
  #talk = null;

  #settings;
  #memory;
  #screen;
  #feed;
  #tools;
  #calls;
  #waiting = [];
  #running = null;
  #isPlain = false;
  #isClosed = false;
  #forgotten = new Set();

  constructor({settings, memory, screen, feed, tools, calls}) {
    // screen: what shows the conversation. feed: what reads replies aloud. tools: what the tools work with.
    // calls: onChange(), sayLine(line, inHindi), keep(record), spent(dollars), buttons()
    this.#settings = settings;
    this.#memory = memory;
    this.#screen = screen;
    this.#feed = feed;
    this.#tools = tools;
    this.#calls = calls;
  }

  get isBusy() {
    return Boolean(this.#running);
  }

  get talkId() {
    return this.#talk?.record.id ?? null;
  }

  open(record) {
    // Takes up a conversation that was kept.
    this.startOver();
    this.#talk = {record, history: History.from(record.history), hasReply: true, refusals: 0, size: 0};
    this.#screen.show(record.turns);
  }

  startOver(hint = "") {
    this.stop();
    this.#talk = null;
    this.#screen.clear(hint);
  }

  ask(request) {
    // request: {text, spoken, heardAs, photos, extra, isAloud}. extra: words from the app that go along, or ""
    this.#screen.addWaiting(request);
    this.#waiting.push(request);
    if (!this.#running) this.#work();
  }

  stop() {
    for (const request of this.#waiting.splice(0)) this.#screen.takeAway(request);
    this.#running?.stopper.abort();
  }

  forget(id) {
    // The owner deletes a conversation. If it is still running, it must not come back.
    this.#forgotten.add(id);
    if (this.talkId === id) this.startOver();
  }

  close() {
    // Everything is being forgotten, so nothing may be kept any more.
    this.#isClosed = true;
    this.stop();
  }

  async #work() {
    while (this.#waiting.length) {
      const request = this.#running = {
        ...this.#waiting[0], stopper: new AbortController(), calls: 0, pauses: 0, replies: [], actions: [], received: [],
        hasSpoken: false, moments: new Map(),
      };
      this.#prepareTalk(request);
      request.view = this.#screen.startRequest(this.#waiting.shift(), request.talk.record.turns);
      this.#calls.onChange();
      try {
        await this.#answer(request);
      } catch (error) {
        console.error(error);
        this.#close(request, FAILED, problem("internal"));
      }
      for (const timer of request.moments.values()) clearTimeout(timer);
      this.#keep(request, false);
      this.#running = null;
    }
    this.#calls.onChange();
  }

  #prepareTalk(request) {
    // The running conversation, or a new one. Its instructions and tools stay as they are until it ends.
    const old = this.#talk;
    if (old && Date.now() - old.record.changed > TOO_LONG_AGO) this.#leave(LONG_AGO);
    else if (old && this.#isPlain && old.size > LONGEST_PLAIN) this.#leave(VERY_LONG);
    const {model} = this.#settings;
    this.#talk ??= {
      record: {id: crypto.randomUUID(), changed: Date.now(), title: (request.text || "A photo").slice(0, TITLE_LENGTH), turns: []},
      history: new History({model, system: systemPrompt(this.#memory.facts), tools: schemas, isPlain: this.#isPlain}),
      hasReply: false, refusals: 0, size: 0,
    };
    request.talk = this.#talk;
    request.talk.history.use(model);
  }

  #leave(hint) {
    this.#talk = null;
    this.#screen.clear(hint, this.#waiting);
  }

  async #answer(request) {
    const {history} = request.talk;
    const now = new Date();
    const context = contextBlock({now, spoken: request.spoken, heardAs: request.heardAs, buttons: this.#calls.buttons()});
    history.startRequest([
      {type: "text", text: context}, ...request.photos.map(asBlock), ...(request.extra ? [{type: "text", text: request.extra}] : []),
      {type: "text", text: request.text || ONLY_A_PHOTO},
    ]);
    this.#keep(request, true);
    try {
      while (true) {
        const reply = await this.#call(request);
        if (await this.#handle(request, reply)) return;
      }
    } catch (error) {
      if (request.stopper.signal.aborted) return this.#closeStopped(request);
      if (!(error instanceof CallFailed)) throw error;
      const code = error.code === "bad_request" && !request.talk.hasReply ? "first_bad_request" : error.code;
      this.#close(request, FAILED, problem(code, history.model));
    }
  }

  async #call(request) {
    const {talk} = request;
    let reply;
    try {
      reply = await this.#send(request);
    } catch (error) {
      const mayBeExtras = error instanceof CallFailed && error.code === "bad_request" && !talk.hasReply && !talk.history.isPlain;
      if (!mayBeExtras) throw error;
      reply = await this.#sendWithoutExtras(request);
    }
    this.#calls.spent(costOf(talk.history.model, reply.usage));
    request.replies.push(reply);
    talk.hasReply = true;
    const {input_tokens: fresh = 0, cache_read_input_tokens: read = 0, cache_creation_input_tokens: written = 0} = reply.usage;
    talk.size = fresh + read + written;
    return reply;
  }

  #send(request) {
    request.stopper.signal.throwIfAborted();
    request.calls++;
    request.received = [];
    this.#startStretch(request);
    const {claudeKey, effort} = this.#settings;
    return call(claudeKey, {...request.talk.history.toKeep(), effort}, request.stopper.signal, item => this.#take(request, item));
  }

  async #sendWithoutExtras(request) {
    // An account can lack one of the extras Jarvis asks for, and Claude then turns down every request.
    const {history} = request.talk;
    history.isPlain = true;
    let reply;
    try {
      reply = await this.#send(request);
    } catch (error) {
      history.isPlain = false;
      throw error;
    }
    this.#isPlain = true;
    this.#screen.addNotice("extras", WITHOUT_EXTRAS);
    return reply;
  }

  #startStretch(request) {
    // Text with nothing in between. Each one starts a new paragraph, and its beginning is read aloud.
    this.#feed.end();
    if (request.isAloud) this.#feed.begin();
    request.view.breakText();
  }

  #take(request, item) {
    // Shows a part of a reply that has just come in.
    if (request.stopper.signal.aborted) return;
    if (item.text !== undefined) {
      const last = request.received.at(-1);
      if (last?.type === "text") last.text += item.text;
      else request.received.push({type: "text", text: item.text});
      request.hasSpoken ||= request.isAloud;
      request.view.addText(item.text);
      this.#feed.add(item.text);
      return;
    }
    const block = item.starts ?? item.ends;
    if (item.starts && block.type !== "text") {
      request.received.push({type: block.type});
      this.#startStretch(request);
      // Another model carries on, and what the first one had begun is lost.
      if (block.type === "fallback") request.view.endSteps("stopped");
    } else if (item.ends && block.type === "thinking") {
      const note = (block.thinking ?? "").trim();
      if (note && note !== INTERRUPTED_NOTE) {
        request.view.addNote(note);
        if (request.isAloud) this.#feed.note(note);
      }
    } else if (item.ends && block.type === "server_tool_use") {
      this.#startStep(request, block.id, labelFor(block.name, block.input));
    } else if (item.ends && block.type.endsWith("_tool_result")) {
      this.#endStep(request, block.tool_use_id, holdsError(block) ? "failed" : "done");
    }
  }

  #startStep(request, id, label) {
    request.view.startStep(id, ...label);
    request.moments.set(id, setTimeout(() => {
      if (request.isAloud && !request.hasSpoken) this.#calls.sayLine(ONE_MOMENT, isHindi(request.text));
      request.hasSpoken = true;
    }, MOMENT));
  }

  #endStep(request, id, status) {
    clearTimeout(request.moments.get(id));
    request.view.endStep(id, status);
  }

  async #handle(request, reply) {
    // Does what the end of a reply asks for. Returns whether the request is over, or else Claude is called again.
    const reason = reply.stop_reason;
    const calls = toolCalls(replayable(reply.content));
    const isAtLimit = request.calls >= MOST_CALLS;
    if (reason === "refusal") return this.#closeRefused(request);
    if (["end_turn", "stop_sequence"].includes(reason) && !calls.length) return this.#finish(request, reply);
    if (reason === "tool_use" && calls.length) {
      request.talk.history.addReply(reply);
      request.received = [];
      await this.#runTools(request, calls, isAtLimit ? LIMIT_REACHED : "");
      return isAtLimit && this.#closeAtLimit(request);
    }
    if (["pause_turn", "compaction"].includes(reason) && !calls.length) {
      if (++request.pauses > MOST_PAUSES) return this.#close(request, TOO_MANY_PAUSES, problem("pause_limit"));
      request.talk.history.addReply(reply);
      request.received = [];
      return isAtLimit && this.#closeAtLimit(request);
    }
    return this.#close(request, CUT_OFF, problem(CODE_OF_END[reason] ?? "ended_early"));
  }

  #finish(request, reply) {
    // The normal end, unless the reply is empty
    if (visibleText(reply.content)) {
      request.talk.history.addReply(reply);
      this.#feed.end();
    } else if (request.actions.length) {
      this.#addOwn(request, DONE);
    } else {
      return this.#close(request, CUT_OFF, problem("ended_early"));
    }
    request.talk.refusals = 0;
    request.view.close({sources: sourcesOf(request.replies)});
    return true;
  }

  async #runTools(request, calls, whyNot) {
    // Runs the calls of a reply one after the other. Claude refuses a history in which a call has no result.
    const results = [];
    for (const {id, name, input} of calls) {
      const reason = whyNot || (request.stopper.signal.aborted ? OWNER_STOPPED : "");
      this.#startStep(request, id, labelFor(name, input));
      const outcome = reason ? {text: reason, isError: true} : await run({name, input}, this.#tools);
      this.#endStep(request, id, reason ? "not_run" : outcome.isError ? "failed" : "done");
      results.push({type: "tool_result", tool_use_id: id, content: [{type: "text", text: outcome.text}],
        ...(outcome.isError ? {is_error: true} : {})});
      if (outcome.summary) request.actions.push({id, summary: outcome.summary, outcome: "done"});
    }
    request.talk.history.addResults(results);
    this.#keep(request, true);
  }

  #closeAtLimit(request) {
    this.#addOwn(request, stepLimit(MOST_CALLS));
    request.view.close();
    return true;
  }

  #addOwn(request, line) {
    // A reply that comes from Jarvis itself. Claude sees it as its own, so it has to be in the same language.
    const words = isHindi(request.text) ? line.hi : line.en;
    request.talk.history.closeRequest(words, request.actions);
    this.#startStretch(request);
    request.view.addText(words);
    this.#feed.add(words);
    this.#feed.end();
  }

  #closeStopped(request) {
    request.talk.history.closeRequest(closingText(STOPPED, request), request.actions);
    this.#feed.drop();
    request.view.close({mark: "Stopped"});
  }

  #closeRefused(request) {
    // A safety check stopped the reply. Nothing of it may stay, neither on screen nor in the history.
    const {talk} = request;
    talk.refusals++;
    this.#feed.drop();
    request.view.takeBack();
    talk.history.removeRequest(request.actions);
    return this.#report(request, problem(talk.refusals >= MOST_REFUSALS ? "refused_again" : "refused"));
  }

  #close(request, texts, found) {
    // Ends a request with a problem. What was shown of the reply stays.
    request.talk.history.closeRequest(closingText(texts, request), request.actions);
    this.#feed.drop();
    return this.#report(request, found);
  }

  #report(request, found) {
    request.view.close({problem: found});
    if (request.isAloud) this.#calls.sayLine(found.said, isHindi(request.text));
    // The next words begin a new conversation. This one stays on the screen until then.
    if (found.endsConversation && this.#talk === request.talk) this.#talk = null;
    return true;
  }

  #keep({talk}, isOpen) {
    // isOpen: the request isn't over, so what is kept has no end yet. Taking it up again adds one.
    if (this.#isClosed || this.#forgotten.has(talk.record.id)) return;
    Object.assign(talk.record, {changed: Date.now(), isOpen, history: talk.history.toKeep()});
    this.#calls.keep(talk.record);
  }
}

const isHindi = text => hasDevanagari(text) || languageOf(text) === "hi";

function closingText([afterAPart, without], request) {
  const part = visibleText(request.received);
  return part ? `${part}\n\n${afterAPart}` : without;
}

const holdsError = ({content}) => !Array.isArray(content) && String(content?.type ?? "").endsWith("_error");
