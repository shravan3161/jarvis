// What Jarvis says by itself, in English and in Hindi. The Hindi never tells whether a man or a woman speaks.

const line = (en, hi) => ({en, hi});

export const NOT_HEARD = line("Sorry, I didn't catch that.", "माफ़ कीजिए, ठीक से सुनाई नहीं दिया।");
export const ONE_MOMENT = line("One moment.", "एक मिनट।");
export const DONE = line("Done.", "हो गया।");
export const stepLimit = most => line(
  `I've taken ${most} steps on this and it isn't finished. Shall I carry on?`,
  `इस पर ${most} कदम हो चुके हैं और काम अभी बाकी है। आगे बढ़ूँ?`,
);

const ENDS = /[.!?…।॥]$/;

export const reminderLine = text => line(
  `A reminder: ${text}${ENDS.test(text) ? "" : "."}`,
  `याद दिला दूँ: ${text}${ENDS.test(text) ? "" : "।"}`,
);
export const timerLine = text => text
  ? line(`Your timer for ${text} is up.`, `${text} का टाइमर पूरा हो गया।`)
  : line("Your timer is up.", "आपका टाइमर पूरा हो गया।");

// By code, for the first sentence of what problems.js says.
export const PROBLEMS_IN_HINDI = {
  spend_limit: "आपके Anthropic अकाउंट की खर्च की सीमा पूरी हो गई है।",
  on_hold: "Anthropic ने आपका अकाउंट रोक दिया है।",
  offline: "Claude से संपर्क नहीं हो पा रहा है।",
  timeout: "Claude ने जवाब देने में बहुत देर लगा दी।",
  bad_key: "Claude आपकी key स्वीकार नहीं कर रहा है।",
  not_from_a_page: "आपका Anthropic अकाउंट वेब पेज से इस key के इस्तेमाल की इजाज़त नहीं देता।",
  no_credit: "आपके Anthropic अकाउंट में जार्विस के लिए क्रेडिट नहीं है।",
  forbidden: "आपके Anthropic अकाउंट को यह मॉडल इस्तेमाल करने की इजाज़त नहीं है।",
  no_model: "Claude का यह मॉडल अब उपलब्ध नहीं है।",
  too_big: "यह Claude के लिए एक बार में बहुत ज़्यादा था, इसलिए नई बातचीत शुरू की है।",
  first_bad_request: "Claude ने यह सवाल नहीं लिया, शायद आपके Anthropic अकाउंट में अभी क्रेडिट नहीं है।",
  bad_request: "Claude यह बातचीत आगे नहीं बढ़ा पाया, इसलिए नई शुरू की है।",
  rate_limit: "आपके अकाउंट से Claude को बहुत ज़्यादा सवाल जा रहे हैं।",
  overloaded: "Claude अभी बहुत व्यस्त है।",
  server: "Claude की तरफ़ कुछ गड़बड़ हुई है।",
  cut_off: "जवाब के बीच में Claude से कनेक्शन टूट गया।",
  bad_reply: "Claude का जवाब पढ़ा नहीं जा सका।",
  refused: "Claude की सुरक्षा जाँच ने वह जवाब रोक दिया, इसलिए उसे हटा दिया है।",
  refused_again: "Claude की सुरक्षा जाँच यह बातचीत बार-बार रोक रही है, इसलिए नई शुरू की है।",
  too_long: "जवाब बहुत लंबा हो गया और बीच में कट गया।",
  context_full: "यह बातचीत बहुत लंबी हो गई थी, इसलिए नई शुरू की है।",
  pause_limit: "वेब सर्च बहुत लंबी चली, इसलिए उसे रोक दिया है।",
  ended_early: "जवाब पूरा होने से पहले ही रुक गया।",
  internal: "जार्विस के अंदर कुछ गड़बड़ हो गई।",
};
