// The conversation as Claude gets it with every call. Claude keeps nothing between calls, so each one carries the whole
// of it. Its replies go back unchanged, and nothing before the running request is ever altered: Claude checks both.
// The same rules as in the PC version (jarvis/brain/history.py).

const REMOVED = "(Note from the app, not from the owner. An automated safety check stopped the reply to the owner's last "
  + "message, and that message has been removed. This was not a tool or connection error. Assume the stop was right. "
  + "Don't guess why it happened and don't try to bring the content back.)";
const CLOSED = "(The app was closed before I had finished this.)";
const NEVER_RUN = "Not run: the app was closed first.";

// What another model may not get back when it has taken over a reply half-way
const BOUND_TO_A_MODEL = new Set(["thinking", "redacted_thinking", "connector_text", "tool_use"]);

const words = text => ({type: "text", text});

export class History {
  // Everything it holds is plain data, so that a conversation can be kept on the device and taken up again.
  #start = 0;

  constructor({model, system, tools, messages = [], container = null, isPlain = false}) {
    Object.assign(this, {model, system, tools, messages, container, isPlain});
    this.#start = messages.length;
  }

  static from(kept) {
    // One that was cut off when the app was closed gets an end, or the next words would become part of the last ones.
    const history = new History(kept);
    const last = history.messages.at(-1);
    if (last?.role === "assistant" && toolCalls(last.content).length) {
      history.addResults(toolCalls(last.content).map(call => (
        {type: "tool_result", tool_use_id: call.id, content: [words(NEVER_RUN)], is_error: true})));
    }
    if (history.messages.at(-1)?.role === "user") {
      history.#start = history.messages.findLastIndex(isRequest);
      history.closeRequest(CLOSED);
    }
    return history;
  }

  toKeep() {
    const {model, system, tools, messages, container, isPlain} = this;
    return {model, system, tools, messages, container, isPlain};
  }

  use(model) {
    // Goes on with another model. Everything else in front of the next message stays as it is, to the letter.
    if (model === this.model) return;
    this.model = model;
    this.container = null;
  }

  startRequest(content) {
    this.#start = this.messages.length;
    this.#add("user", content);
  }

  addReply(reply) {
    // Blank text is left out, because Claude refuses to take it back.
    const content = replayable(reply.content).filter(block => block.type !== "text" || block.text.trim());
    if (content.length) this.#add("assistant", content);
    if (reply.container) this.container = reply.container;
  }

  addResults(results) {
    this.#add("user", results);
  }

  closeRequest(text, actions = []) {
    // Ends a request that didn't end by itself, so that the last message is one of Jarvis's.
    const removed = this.#cutAtUnfinishedServerTool().flatMap(message => message.content);
    const said = visibleText(removed);
    const lost = new Set(toolCalls(removed).map(call => call.id));
    const done = actions.filter(action => lost.has(action.id)).map(describe).join("; ");
    this.#add("assistant", [words((said ? `${said}\n\n` : "") + text + (done ? ` Already done for this request: ${done}` : ""))]);
  }

  removeRequest(actions = []) {
    // Takes out a request that a safety check stopped, and leaves a note in its place.
    this.messages.length = this.#start;
    const done = actions.map(describe).join("; ");
    this.#add("user", [words(REMOVED + (done ? ` (Already done before the stop: ${done})` : ""))]);
    this.#add("assistant", [words("Understood.")]);
  }

  #add(role, content) {
    this.messages.push({role, content});
  }

  #cutAtUnfinishedServerTool() {
    // Removes everything from the first unfinished server tool on: only its own continuation may follow it. What is
    // removed may hold the result of an earlier one, which is then unfinished too.
    const removed = [];
    for (let at = this.#firstUnfinished(); at >= 0; at = this.#firstUnfinished()) {
      removed.unshift(...this.messages.splice(at));
    }
    return removed;
  }

  #firstUnfinished() {
    for (let at = this.#start; at < this.messages.length; at++) {
      const finished = finishedIds(this.messages.slice(at).flatMap(message => message.content));
      if (this.messages[at].content.some(block => isOpenServerTool(block, finished))) return at;
    }
    return -1;
  }
}

export function replayable(content) {
  // The blocks of a reply that may be sent back. Only a reply that changed models loses some.
  const change = content.findLastIndex(block => block.type === "fallback");
  if (change < 0) return content;
  const finished = finishedIds(content);
  const kept = content.slice(0, change)
    .filter(block => !BOUND_TO_A_MODEL.has(block.type) && !isOpenServerTool(block, finished));
  return [...kept, ...content.slice(change)];
}

export function visibleText(content) {
  // What the owner sees of a reply. Text on both sides of a tool call is kept apart by a blank line.
  const parts = [];
  let joins = false;
  for (const block of content) {
    if (block.type !== "text") {
      joins = false;
    } else if (joins) {
      parts[parts.length - 1] += block.text;
    } else {
      parts.push(block.text);
      joins = true;
    }
  }
  return parts.map(part => part.trim()).filter(Boolean).join("\n\n");
}

export const toolCalls = content => content.filter(block => block.type === "tool_use");

const isRequest = message => message.role === "user" && message.content.some(block => block.type !== "tool_result");

const isOpenServerTool = (block, finished) => block.type === "server_tool_use" && !finished.has(block.id);

const finishedIds = content => new Set(
  content.filter(block => block.type.endsWith("_tool_result")).map(block => block.tool_use_id),
);

const describe = action => `${action.summary}: ${action.outcome}`;
