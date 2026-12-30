// Which language a text is in: English, Hindi, or Hinglish, which is Hindi in Latin letters and mostly mixed.
// The same rules as in the PC version (jarvis/language.py).

const HINDI_WORDS = new Set(`
  aaj aana aao aap aapka aapke aapki aapko aaya abhi accha acha achha agar aisa aisi apna apne apni aur awaaz awaz
  baad baat badal badha badhao badlo bahut baje baki bana banao bas bata batao bhai bhej bhejo bhi bhot bna bnao
  bohot bol bola bolna bolo bta btao chahie chahiye chal chala chalana chalao chalo chalu chla chup dekh dekho
  dhanyavaad dhoondo dhundho dhundo dikha dikhana dikhao dikhe dila dilana dilao dobara dono dubara ek gaana gaane
  galat gana gane gaya gaye gayi gya gye gyi h haan hai hain hamara hata hatao hme hoga hogaya hogi hogya hona hoon
  htao hua hui hume humein iska iske iski isko isliye jaana jaise jaldi jao jaruri jawab jayega jod joda ka kaam kab
  kaha kahan kaisa kaise kaisi kar kare karega karegi karenge karke karna karo karta karte karti kaun ke khol khola
  kholna kholo khud khul ki kidhar kisi kisko kitna kitne kitni kiya ko kr krdo kre krke krna krni kro krte kuch kya
  kyon kyu kyun kyunki laga lagao lekin lgao likh likha likhna likho liye mausam meeko mein meko mera meri milega
  milta mujhe mujhko naam nahi nahin namaste naya naye nayi nhi ni nikal nikalo padhna padho paisa paise pata pehle
  phir pichla pichle puchna pucho raat raha rahe rahi rakh rakhna rakho rha rhe rhi rkho roko ruko saare saari saath
  sab sabhi sabko sahi sakta sakte sakti samajh samjha samjhao sare sath shaam shayad shukriya sirf skta skte subah
  subha suna sunao tha theek thik thoda thodi tk toh tumhara tumhari tumhe unka uska uske uski usko uthana uthao
  wahan wala wale wali wapas woh yaad yaar yad yahan yahi ye yeh zaroor
`.trim().split(/\s+/));

// Everything in the block but the two signs that end a sentence, which other languages use too.
const DEVANAGARI = /[\u0900-\u0963\u0966-\u097f]/;
const FEW_WORDS = 4;
const TOO_FEW_TO_TELL = 2;

export const hasDevanagari = text => DEVANAGARI.test(text);

// The runs of letters, digits and apostrophes. The vowel signs of Hindi are marks, and part of their word.
export const wordsOf = text => text.match(/[\p{L}\p{M}\p{Nd}']+/gu) ?? [];

export function languageOf(text) {
  // null when nobody could tell, as with "ok" or "open chrome"
  const words = wordsOf(text.toLowerCase()).filter(word => /[\p{L}\p{M}]/u.test(word));
  const inDevanagari = words.filter(hasDevanagari).length;
  const known = [...new Set(words)].filter(word => HINDI_WORDS.has(word));
  if (inDevanagari && words.length - inDevanagari <= 2 * inDevanagari) return "hi";
  if (known.length > 1 || (words.length <= FEW_WORDS && known.some(word => word.length > 1))) return "hi";
  return known.length || words.length <= TOO_FEW_TO_TELL ? null : "en";
}
