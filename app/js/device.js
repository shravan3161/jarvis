// Which device this is, and what its browser can do. Browsers don't say everything, and an iPad says that it is a Mac.

const agent = navigator.userAgent;
const isTouched = navigator.maxTouchPoints > 1;

export const isIPhone = /iP(hone|od)/.test(agent);
export const isIPad = /iPad/.test(agent) || (/Macintosh/.test(agent) && isTouched);
export const isIOS = isIPhone || isIPad;
export const isMac = /Macintosh/.test(agent) && !isTouched;
export const isApple = isIOS || isMac;
export const isAndroid = /Android/.test(agent);
export const isWindows = /Windows/.test(agent);
export const isChromeOS = /CrOS/.test(agent);
export const isLinux = /Linux/.test(agent) && !isAndroid && !isChromeOS;
export const isPhone = isIPhone || (isAndroid && /Mobile/.test(agent));
export const isComputer = !isIOS && !isAndroid;
export const isFirefox = /Firefox|FxiOS/.test(agent);
export const isSamsung = /SamsungBrowser/.test(agent);
// A page that another app shows inside itself, such as Instagram or Facebook. Nothing can be installed from there.
export const isInsideApp = /; wv\)|FBAN|FBAV|Instagram|Line\/|Snapchat|MicroMessenger|GSA\/|LinkedInApp/.test(agent);
export const isSafari = isApple && !/CriOS|FxiOS|EdgiOS|OPiOS|Chrome|Firefox|DuckDuckGo/.test(agent);

export const isInstalled = navigator.standalone === true
  || ["standalone", "fullscreen", "minimal-ui"].some(mode => matchMedia(`(display-mode: ${mode})`).matches);

export const deviceName = isIPhone ? "iPhone" : isIPad ? "iPad" : isMac ? "Mac" : isAndroid ? `Android ${isPhone ? "phone" : "tablet"}`
  : isWindows ? "Windows PC" : isChromeOS ? "Chromebook" : isLinux ? "Linux PC" : "computer";
// "this phone", "this Mac"
export const thisDevice = isIPhone ? "iPhone" : isIPad ? "iPad" : isMac ? "Mac" : isPhone ? "phone" : isAndroid ? "tablet" : "computer";

export const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;
export const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && window.AudioWorkletNode && window.WebSocket);
export const canSpeak = Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance);
export const canPickContacts = Boolean(navigator.contacts?.select && window.ContactsManager);

export function iosVersion() {
  // Since iOS 26 the number stands still at 18.6 or 18.7. That is enough to know what came with 18.4.
  const found = /OS (\d+)_(\d+)/.exec(agent);
  return isIOS && found ? Number(found[1]) + Number(found[2]) / 10 : 0;
}

export async function battery() {
  if (!navigator.getBattery) return null;
  try {
    const {level, charging} = await navigator.getBattery();
    return {percent: Math.round(level * 100), charging};
  } catch {
    return null;
  }
}

export const zone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || "";
