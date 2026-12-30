// Recognising passwords, keys and card numbers in a text: jarvis/safety/secrets.py for the web app. Here it keeps such
// things out of what Jarvis remembers, and lets through what only talks about them, as in "password change karna hai".

const KNOWN_KEYS = new RegExp("sk-ant-|sk-[A-Za-z0-9]{20,}|\\bsk_[A-Za-z0-9]{20,}|ghp_|github_pat_|xoxb-|xoxp-"
  + "|AKIA[A-Z0-9]{16}|AIza[\\w-]{30,}|-----BEGIN");
const LONG_NUMBER = /\p{Nd}(?:[\s\-\u2010-\u2015]?\p{Nd}){12,18}/gu;
const [START, END] = ["(?<![\\p{L}\\p{N}_\\u0900-\\u0963])", "(?![\\p{L}\\p{N}_\\u0900-\\u0963])"];
const NAMES = `${START}(?:password|passcode|passphrase|pin|otp|cvv|cvc|api key|secret key|private key|access token|recovery code`
  + `|पासवर्ड|पासकोड|पिन|ओटीपी)${END}(?! manager${END})`;
const NAMED = new RegExp(`${NAMES}.{0,40}?(?:${START}is${END}|[:=])\\s*\\S`, "isu");
// In Hindi the word for "is" mostly comes last: "ATM ka pin 4821 hai". But what it is may also follow, as in "password
// badal diya hai, ab hunter2", so with an "is" in it the whole sentence counts.
const IS = "(?:hai|hain|h|है|हैं)";
const IN_SENTENCE = `(?:[^.!?।\\n]|[.!?](?=\\S|\\s${IS}${END}))`;
const NAMED_IN_HINDI = new RegExp(
  `${NAMES}\\s+(?:${IS}[\\s.…]+|(?=\\S${IN_SENTENCE}{0,80}\\s${IS}${END}))(\\S${IN_SENTENCE}*)`, "giu");
// The words for talking about a password without telling it, as in "OTP nahi aa raha hai" or "PIN kya hai". Any other
// word there may be the password.
export const COMMON = new Set(`
  password passcode pin otp code change reset update save expire expired wrong same kar karna karni karne kara
  karo karke karta karti karte kiya kiye karwana karwani badal badalna badalni badalne badla badli bhool bhul
  bhoolna bhula bhoola gaya gayi gai gaye gya gyi aa aana aata aati aaya aayi aaye aya ayi raha rahi rahe rha rhi
  rhe ja jaana jana jata jati de dena deni diya di diye le lena leni liya li bhej bhejna bhejni bheja bheji daal
  dal daalna dalna daala dala bata batana batani bataya likhna likha dekh dekhna dekha mil milna mila mili poochna
  puchna poocha pucha rakhna rakhni rakha kharidna kharidni chahiye ho hona hota hoti hua hui tha thi yaad pata
  maloom galat sahi alag purana purani naya nayi zaroori zaruri dono kya kyu kyun kyon kahan kaha kaun kaunsa
  kaunsi konsa kiska kiski kiske kisko kab kaise nahi nahin nai nhi mat na abhi ab kal aaj parso phir fir baad
  pehle jaldi roz ke ka ki ko se me mein par pe bhi hi to toh aur ya liye paas saath mera meri mere mujhe main
  maine apna apni apne uska uski uske usko usne aap aapka aapki aapke kisi koi sab hai hain h hu hun hoon do dedo
  dijiye lo lijiye kijiye karein karunga karungi karenge bhejo bhejiye batao bataiye bolo dekho likho daalo dalo
  dobara wapas turant kyunki lekin agar please plz hoga jaye jayega pa paya sakta sakti sakte बदल बदलना बदलनी
  बदलने बदला बदली कर करना करनी करने करो करके किया भूल भूलना भूला गया गयी गई गए आ आना आता आती आया आयी आई आए रहा रही
  रहे जा जाना दे देना देनी दिया ले लेना लेनी लिया भेज भेजना भेजनी भेजा डाल डालना डाला बता बताना बताया लिखना लिखा
  देख देखना देखा मिल मिलना मिला मिली पूछना पूछा रखना रखा चाहिए हो होना होता हुआ हुई था थी याद पता मालूम गलत सही
  अलग पुराना पुरानी नया नयी नई जरूरी दोनों क्या क्यों कहाँ कहां कौन कौनसा किसका किसकी किसके किसको कब कैसे नहीं मत
  न ना अभी अब कल आज फिर बाद पहले जल्दी के का की को से में पर भी ही तो और या लिए पास साथ मेरा मेरी मेरे मुझे मैं
  मैंने अपना अपनी अपने उसका उसकी उसके उसको उसने आप आपका आपकी आपके किसी कोई सब है हैं हूँ हूं दो दीजिए लो लीजिए
  कीजिए करें भेजो भेजिए बताओ बताइए बोलो देखो लिखो डालो दोबारा वापस तुरंत क्योंकि लेकिन अगर प्लीज होगा जाए जाएगा पा
  पाया सकता सकती सकते पासवर्ड पिन ओटीपी कोड
`.trim().split(/\s+/));
const DOT_BELOW = /\u093c/g;
// In India a PIN code is a postal code, and part of every address.
const POSTAL_CODE = new RegExp(`(?:\\bpin[ -]?code\\b|पिन ?कोड${END})(\\P{Nd}{0,40}?)[1-9]\\d\\d ?\\d{3}(?! ?\\d)`, "giu");
const OF_A_BANK_OR_PHONE = /\b(?:atm|upi|bank|card|sim|phone|mobile|lock|login|app)\b/i;
const LONG_RUN = /[A-Za-z0-9+/_=-]{24,}/g;
const FEWEST_TOUCHES = 4;

export function looksSecret(given) {
  const text = OF_A_BANK_OR_PHONE.test(given) ? given : given.replace(POSTAL_CODE, "postal code$1x");
  return KNOWN_KEYS.test(text) || NAMED.test(text) || [...text.matchAll(NAMED_IN_HINDI)].some(found => holdsAnotherWord(found[1]))
    || (text.match(LONG_NUMBER) ?? []).some(passesLuhn) || (text.match(LONG_RUN) ?? []).some(looksRandom);
}

function passesLuhn(number) {
  // The check digit that every payment card has. The digits of Hindi begin at \u0966.
  const digits = [...number].filter(sign => /\p{Nd}/u.test(sign))
    .map(sign => sign >= "\u0966" && sign <= "\u096f" ? sign.charCodeAt(0) - 0x966 : Number(sign)).reverse();
  const sum = digits.reduce((all, digit, n) => all + (n % 2 ? (digit > 4 ? digit * 2 - 9 : digit * 2) : digit), 0);
  return sum % 10 === 0;
}

function looksRandom(run) {
  const touches = [...run.matchAll(/(?=[A-Za-z]\d|\d[A-Za-z])/g)].length;
  return /[a-z]/.test(run) && /[A-Z]/.test(run) && touches >= FEWEST_TOUCHES;
}

function holdsAnotherWord(words) {
  const plain = words.normalize("NFD").replace(DOT_BELOW, "").toLowerCase();
  return plain.split(/[\s,;:()"'…-]+/).some(word => word && !COMMON.has(word));
}
