// Where the servers are. On this very computer, and only there, the page can be pointed at a stand-in for a trial:
// http://localhost:8000/?trial. The stand-in is always on the same computer as the page, so no address can be slipped in.

export const isTrial = ["localhost", "127.0.0.1"].includes(location.hostname)
  && new URLSearchParams(location.search).has("trial");

const here = path => `${location.origin}/trial/${path}`;

export const CLAUDE = isTrial ? here("claude") : "https://api.anthropic.com";
export const ELEVEN = isTrial ? here("eleven") : "https://api.elevenlabs.io";
export const ELEVEN_LIVE = ELEVEN.replace(/^http/, "ws");
