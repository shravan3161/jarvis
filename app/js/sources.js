// The web pages an answer rests on: what was quoted; if nothing was, what was read; if nothing was read, what was found.

const MOST_SOURCES = 8;
const MOST_RESULTS = 5;

export function sourcesOf(replies) {
  const blocks = replies.flatMap(reply => reply.content);
  for (const [find, most] of [[quoted, MOST_SOURCES], [readPages, MOST_SOURCES], [found, MOST_RESULTS]]) {
    const sources = new Map();
    for (const {title, url} of blocks.flatMap(find)) {
      const address = webAddress(url);
      if (address && !sources.has(address.href)) {
        sources.set(address.href, {title: String(title ?? "").trim() || address.host, url: address.href, host: address.host});
      }
    }
    if (sources.size) return [...sources.values()].slice(0, most);
  }
  return [];
}

const quoted = block => block.type === "text" ? block.citations ?? [] : [];

const readPages = block => block.type === "web_fetch_tool_result" && block.content?.url
  ? [{title: block.content.content?.title, url: block.content.url}] : [];

const found = block => block.type === "web_search_tool_result" && Array.isArray(block.content) ? block.content : [];

function webAddress(text) {
  try {
    const address = new URL(text);
    return ["http:", "https:"].includes(address.protocol) && !address.username && !address.password ? address : null;
  } catch {
    return null;
  }
}
