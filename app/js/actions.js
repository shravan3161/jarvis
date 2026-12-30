// What another app can do for the owner. A web page can open another app only while it is being touched, and nobody can
// send a message without the owner's own tap there. So each of these is a card with one large button, which says
// exactly what will happen.
//
// A card is {icon, title, facts: [[name, value]], text, note, button: {label, href or act, done}, others: [button]}.
// act returns whether it was done; done is what the button says then.

import {calendarFile, googleAddress} from "./calendar.js";
import {isAndroid, isApple, isComputer, isIOS, isMac, iosVersion, thisDevice, zone} from "./device.js";

const LONGEST_ADDRESS = 2000;
const WITH_UNIFIED_MAPS = 18.4;

export class NotPossible extends Error {}

const query = parts => Object.entries(parts).filter(([, value]) => value)
  .map(([name, value]) => `${name}=${encodeURIComponent(value)}`).join("&");

export function tidyNumber(text) {
  // Codes with * and # can change how a phone works, so only real numbers get through.
  const number = text.replace(/[\s().\-/\u2010-\u2015]/g, "").replace(/^00/, "+");
  if (!/^\+?\d{3,15}$/.test(number)) throw new NotPossible(`"${text}" isn't a phone number.`);
  return number;
}

const shown = (name, number) => name ? `${name}, ${number}` : number;

export function openCard({address, name}) {
  const url = judged(address);
  return {
    icon: "globe", title: name || url.host, facts: [["Address", url.href]], note: "Opens this page in the browser.",
    button: {label: `Open ${url.host.replace(/^www\./, "")}`, href: url.href},
  };
}

function judged(text) {
  // Opening an address sends all of it to a site, and the owner sees it before that.
  let address = text.trim();
  if (!address.includes("://")) address = `https://${address}`;
  let url;
  try {
    url = new URL(address);
  } catch {
    throw new NotPossible(`"${text}" isn't a web address.`);
  }
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || address.length > LONGEST_ADDRESS
      || !url.hostname.includes(".")) {
    throw new NotPossible("That isn't a normal web address. Only http and https addresses of public sites can be opened.");
  }
  return url;
}

const PLACES = {
  google: ["Google", words => `https://www.google.com/search?${query({q: words})}`],
  pictures: ["Google Images", words => `https://www.google.com/search?${query({udm: "2", q: words})}`],
  news: ["Google News", words => `https://news.google.com/search?${query({q: words})}`],
  youtube: ["YouTube", words => `https://www.youtube.com/results?${query({search_query: words})}`],
  spotify: ["Spotify", words => `https://open.spotify.com/search/${encodeURIComponent(words)}`],
  amazon: ["Amazon", words => `https://www.amazon.${/Kolkata|Calcutta/.test(zone()) ? "in" : "com"}/s?${query({k: words})}`],
  wikipedia: ["Wikipedia", words => `https://en.wikipedia.org/w/index.php?${query({search: words})}`],
  ...(isAndroid ? {play_store: ["Play Store", words => `https://play.google.com/store/search?${query({c: "apps", q: words})}`]} : {}),
};
export const SEARCH_PLACES = Object.keys(PLACES);

export function searchCard({where, words}) {
  const [name, addressFor] = PLACES[where];
  return {
    icon: "search", title: `${name}: ${words}`, facts: [], note: `Shows what ${name} finds.`,
    button: {label: `Search ${name}`, href: addressFor(words)},
  };
}

export function mapCard({place, directions, from, by}) {
  return {
    icon: "map", title: directions ? `The way to ${place}` : place, facts: from && directions ? [["From", from]] : [],
    note: `Opens ${isApple ? "Apple" : "Google"} Maps${directions ? " with the route" : ""}.`,
    button: {label: directions ? "Show the way" : "Show on the map", href: mapAddress({place, directions, from, by})},
  };
}

function mapAddress({place, directions, from, by}) {
  const google = {driving: "driving", walking: "walking", transit: "transit", cycling: "bicycling"};
  if (!isApple) {
    return directions
      ? `https://www.google.com/maps/dir/?api=1&${query({destination: place, origin: from, travelmode: google[by]})}`
      : `https://www.google.com/maps/search/?api=1&${query({query: place})}`;
  }
  if (iosVersion() >= WITH_UNIFIED_MAPS) {
    return directions ? `https://maps.apple.com/directions?${query({destination: place, source: from, mode: by})}`
      : `https://maps.apple.com/search?${query({query: place})}`;
  }
  // The older form, which knows no bicycles
  const flags = {driving: "d", walking: "w", transit: "r"};
  return `https://maps.apple.com/?${directions ? query({daddr: place, saddr: from, dirflg: flags[by]}) : query({q: place})}`;
}

export function callCard({number, name}) {
  const tidy = tidyNumber(number);
  return {
    icon: "call", title: `Call ${name || tidy}`, facts: [["Number", tidy]],
    note: isIOS ? `The ${thisDevice} asks once more before it calls.` : isAndroid
      ? "Opens the phone app with this number. You press the green button there."
      : "Opens the app this computer uses for calls, if it has one.",
    button: {label: `Call ${name || tidy}`, href: `tel:${tidy}`},
  };
}

export function messageCard({app, number, name, text}) {
  const tidy = number ? tidyNumber(number) : "";
  const to = tidy ? [["To", shown(name, tidy)]] : [["To", `${name ? `${name}: ` : ""}you choose the person there`]];
  if (app === "whatsapp") {
    if (tidy && !/^\+\d{8,15}$/.test(tidy)) {
      throw new NotPossible("WhatsApp needs the whole number with + and the country code, such as +919876543210.");
    }
    return {
      icon: "message", title: `WhatsApp message${name ? ` to ${name}` : ""}`, facts: to, text,
      note: "Opens WhatsApp with these words. You press send there.",
      button: {label: "Open WhatsApp", href: `https://wa.me/${tidy.slice(1)}?${query({text})}`},
    };
  }
  if (isComputer && !isMac) throw new NotPossible("A computer like this one has no text messages. WhatsApp or email works.");
  // iPhones want the words behind an &, Android behind a ?.
  return {
    icon: "message", title: `Text message${name ? ` to ${name}` : ""}`, facts: to, text,
    note: "Opens Messages with these words. You press send there.",
    button: {label: "Open Messages", href: `sms:${tidy}${isApple ? "&" : "?"}${query({body: text})}`},
  };
}

const ADDRESS = /^[^\s@<>,;?&"]+@[^\s@<>,;?&"]+\.[^\s@<>,;?&"]+$/;

export function emailCard({to = "", cc = "", subject = "", text}) {
  const tidy = given => {
    const addresses = given.split(/[,;]/).map(one => one.trim()).filter(Boolean);
    const wrong = addresses.find(one => !ADDRESS.test(one));
    if (wrong) throw new NotPossible(`"${wrong}" isn't an email address.`);
    return addresses;
  };
  const [receivers, copies] = [tidy(to), tidy(cc)];
  const rest = query({cc: copies.join(","), subject, body: text.replace(/\r?\n/g, "\r\n")});
  return {
    icon: "mail", title: `Email${subject ? `: ${subject}` : ""}`,
    facts: [["To", receivers.join(", ") || "you choose the person there"], ...(copies.length ? [["Copy", copies.join(", ")]] : [])],
    text, note: "Opens your mail app with this draft. You press send there.",
    button: {label: "Open the draft", href: `mailto:${receivers.map(encodeURIComponent).join(",").replaceAll("%40", "@")}?${rest}`},
  };
}

export function calendarCard(entry) {
  const file = calendarFile(entry);
  const form = {weekday: "long", day: "numeric", month: "long", ...(entry.isAllDay ? {} : {hour: "2-digit", minute: "2-digit"})};
  const when = new Date(entry.start).toLocaleString("en-GB", form) + (entry.isAllDay ? ", all day" : "");
  const google = {label: "Open Google Calendar", href: googleAddress(entry)};
  const asFile = {label: isApple ? "Add to calendar" : "Save as a file", act: () => giveFile(file, entry.title)};
  const rings = entry.alarm == null ? "" : entry.alarm ? `${entry.alarm} minutes before` : "when it begins";
  // The address of Google Calendar can't carry the alarm, only the file does.
  const alarm = rings ? [[isApple ? "Rings" : "To ring", isApple ? rings : `${rings}: set this in Google Calendar, or save the entry as a file`]] : [];
  return {
    icon: "calendar", title: entry.title,
    facts: [["When", when], ...(entry.place ? [["Where", entry.place]] : []), ...alarm], text: entry.notes,
    note: isIOS ? "Hands the entry over as a calendar file. Choose Calendar in the list, then add it."
      : isMac ? "Hands the entry over as a calendar file. Open it, and Calendar adds it."
      : "Opens Google Calendar with this entry. You press save there.",
    button: isApple ? asFile : google, others: [isApple ? google : asFile],
  };
}

export async function giveFile(file, title) {
  // On a phone the list for sharing, elsewhere a download
  if (!isComputer && navigator.canShare?.({files: [file]})) return share({files: [file], title});
  const address = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = address;
  link.download = file.name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(address), 60_000);
  return true;
}

export function textCard({text, how, title}) {
  const copying = {label: "Copy", act: () => navigator.clipboard.writeText(text).then(() => true), done: "Copied"};
  const sharing = {label: "Share", act: () => share({text, ...(title ? {title} : {})})};
  const canShare = Boolean(navigator.share);
  const first = how === "share" && canShare ? sharing : copying;
  const others = canShare ? [first === sharing ? copying : sharing] : [];
  return {
    icon: first === sharing ? "share" : "copy", title: title || "Your text", facts: [], text,
    note: first === sharing ? `Opens the list for sharing of this ${thisDevice}.` : "Then you can paste it anywhere.",
    button: first, others,
  };
}

export const photoCard = (why, take) => ({
  icon: "camera", title: `Show me ${why}`, facts: [], note: "The photo goes to Claude, and I answer straight away.",
  ...asButtons(isAndroid ? [["Take a photo", "camera"], ["Choose a photo", "pictures"]] : [["Take or choose a photo", "any"]], take),
});

const asButtons = (choices, take) => {
  const [button, ...others] = choices.map(([label, from]) => ({label, act: () => take(from)}));
  return {button, others};
};

export const contactCard = (why, choose) => ({
  icon: "person", title: `Choose ${why}`, facts: [],
  note: "Opens your contacts. Only the name and the numbers of the person you choose go to Claude.",
  button: {label: "Open the contacts", act: choose},
});

async function share(what) {
  try {
    await navigator.share(what);
    return true;
  } catch (error) {
    // The owner has closed the list without choosing anything.
    if (error.name === "AbortError") return false;
    throw error;
  }
}
