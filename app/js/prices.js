// The models Jarvis offers: what they cost, and what the owner is told about them.
// From platform.claude.com, looked up on 25 December 2026. Dollars per million tokens.

const price = (input, output, read, write5m, write1h) => ({input, output, read, write5m, write1h});

const OPUS = price(4, 20, .20, 5, 8);
const SONNET = price(2, 10, .10, 2.50, 4);

export const STANDARD_MODEL = "claude-opus-5-6";

// showsNotes: it can say in between what it is doing. above: its price for a request of more than LARGE tokens.
const KNOWN = {
  "claude-fable-5-2": {
    name: "Fable 5.2", price: price(8, 40, .20, 10, 16), showsNotes: true, hasFallback: true,
    about: "The most capable, slower, and about twice the price of Opus.",
  },
  "claude-opus-5-6": {
    name: "Opus 5.6", price: OPUS, showsNotes: true, hasFallback: true,
    about: "Strong at long and tricky tasks. The one Jarvis is made for.",
  },
  "claude-sonnet-5-6": {
    name: "Sonnet 5.6", price: SONNET, showsNotes: true, hasFallback: true, about: "Quicker, at half the price of Opus.",
  },
  "claude-haiku-5-5": {
    name: "Haiku 5.5", price: price(.10, .50, .01, .125, .20), above: price(.50, 2.50, .05, .625, 1),
    about: "The quickest, and it costs next to nothing. For simple requests.",
  },
  "claude-opus-5-5": {name: "Opus 5.5", price: OPUS},
  "claude-opus-5": {name: "Opus 5", price: price(5, 25, .50, 6.25, 10)},
  "claude-opus-4-8": {name: "Opus 4.8", price: price(5, 25, .50, 6.25, 10)},
  "claude-sonnet-5-5": {name: "Sonnet 5.5", price: SONNET},
};
const LARGE = 100_000;
const WEB_SEARCH = .01;

export const MODELS = Object.entries(KNOWN).filter(([, model]) => model.about).map(([id, model]) => ({id, ...model}));

export const known = id => KNOWN[id] ?? {name: id.replace(/^claude-/, ""), price: OPUS};

export const nameOf = id => id ? known(id).name : "this model";

export function costOf(model, usage) {
  // Dollars for one reply. Each model that took part in it has its own price.
  const parts = usage.iterations?.length ? usage.iterations : [{...usage, model}];
  const searches = usage.server_tool_use?.web_search_requests ?? 0;
  return parts.reduce((sum, part) => sum + costOfPart(part, model), 0) + searches * WEB_SEARCH;
}

function costOfPart(part, model) {
  const one = known(part.model ?? model);
  const fresh = part.input_tokens ?? 0;
  const read = part.cache_read_input_tokens ?? 0;
  const lifetimes = part.cache_creation;
  const for1h = lifetimes?.ephemeral_1h_input_tokens ?? 0;
  const for5m = lifetimes ? lifetimes.ephemeral_5m_input_tokens ?? 0 : part.cache_creation_input_tokens ?? 0;
  const {input, output, read: reading, write5m, write1h} = one.above && fresh + read + for5m + for1h > LARGE
    ? one.above : one.price;
  return (fresh * input + (part.output_tokens ?? 0) * output + read * reading + for5m * write5m + for1h * write1h) / 1e6;
}
