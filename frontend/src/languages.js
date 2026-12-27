// The languages the page offers. Keep this list in step with languages.py on the server (a test compares the two).
// `live`: two devices can use the streaming speech recogniser for this language. Other languages work too, with the
// slower one that starts after each pause. A call keeps one recogniser, so during a conversation the page only
// offers languages of the same kind.
const ALL = [
  { code: "en", name: "English", native: "English", live: true },
  { code: "hi", name: "Hindi", native: "हिन्दी", live: true },
  { code: "te", name: "Telugu", native: "తెలుగు", live: true },
  { code: "ta", name: "Tamil", native: "தமிழ்", live: true },
  { code: "bn", name: "Bengali", native: "বাংলা", live: true },
  { code: "mr", name: "Marathi", native: "मराठी", live: true },
  { code: "gu", name: "Gujarati", native: "ગુજરાતી", live: true },
  { code: "kn", name: "Kannada", native: "ಕನ್ನಡ", live: true },
  { code: "ml", name: "Malayalam", native: "മലയാളം", live: true },
  { code: "pa", name: "Punjabi", native: "ਪੰਜਾਬੀ", live: false },
  { code: "or", name: "Odia", native: "ଓଡ଼ିଆ", live: false },
  { code: "ur", name: "Urdu", native: "اردو", live: true },
  { code: "es", name: "Spanish", native: "Español", live: true },
  { code: "fr", name: "French", native: "Français", live: true },
  { code: "de", name: "German", native: "Deutsch", live: true },
  { code: "it", name: "Italian", native: "Italiano", live: true },
  { code: "pt", name: "Portuguese", native: "Português", live: true },
  { code: "nl", name: "Dutch", native: "Nederlands", live: true },
  { code: "ru", name: "Russian", native: "Русский", live: true },
  { code: "ja", name: "Japanese", native: "日本語", live: true },
  { code: "ko", name: "Korean", native: "한국어", live: true },
  { code: "zh", name: "Chinese", native: "中文", live: true },
  { code: "tr", name: "Turkish", native: "Türkçe", live: true },
  { code: "id", name: "Indonesian", native: "Bahasa Indonesia", live: true },
  { code: "pl", name: "Polish", native: "Polski", live: true },
  { code: "bg", name: "Bulgarian", native: "Български", live: true },
  { code: "ca", name: "Catalan", native: "Català", live: true },
  { code: "hr", name: "Croatian", native: "Hrvatski", live: true },
  { code: "cs", name: "Czech", native: "Čeština", live: true },
  { code: "da", name: "Danish", native: "Dansk", live: true },
  { code: "et", name: "Estonian", native: "Eesti", live: true },
  { code: "fi", name: "Finnish", native: "Suomi", live: true },
  { code: "el", name: "Greek", native: "Ελληνικά", live: true },
  { code: "hu", name: "Hungarian", native: "Magyar", live: true },
  { code: "lv", name: "Latvian", native: "Latviešu", live: true },
  { code: "lt", name: "Lithuanian", native: "Lietuvių", live: true },
  { code: "ms", name: "Malay", native: "Bahasa Melayu", live: true },
  { code: "no", name: "Norwegian", native: "Norsk", live: true },
  { code: "ro", name: "Romanian", native: "Română", live: true },
  { code: "sk", name: "Slovak", native: "Slovenčina", live: true },
  { code: "sl", name: "Slovenian", native: "Slovenščina", live: true },
  { code: "sv", name: "Swedish", native: "Svenska", live: true },
  { code: "tl", name: "Tagalog", native: "Filipino", live: true },
  { code: "uk", name: "Ukrainian", native: "Українська", live: true },
  { code: "vi", name: "Vietnamese", native: "Tiếng Việt", live: true },
];

// Every language in the list is offered (update FM).
export const ENABLED = ALL.map((l) => l.code);
export const LANGUAGES = ALL.filter((l) => ENABLED.includes(l.code));

// The languages the Standard (step by step) engine offers for now: everything is Sarvam there (listening, translation, voice).
// Live voice (speech to speech) offers the whole list.
export const STANDARD_CODES = LANGUAGES.map((l) => l.code); // update GW: Standard (Sarvam translates; Sarvam or Deepgram listens and speaks, by region) takes every language; Live voice stays a choice
export const needsLive = (a, b) => !STANDARD_CODES.includes(a) || !STANDARD_CODES.includes(b);
export const STANDARD = LANGUAGES.filter((l) => STANDARD_CODES.includes(l.code));

export const nameOf = (code) => LANGUAGES.find((l) => l.code === code)?.name ?? code;
export const nativeOf = (code) => LANGUAGES.find((l) => l.code === code)?.native ?? code;
export const isLive = (code) => LANGUAGES.find((l) => l.code === code)?.live ?? false;

// English, Hindi and Telugu keep their own colours; every other language gets a steady colour from its position.
const BRAND = { en: "var(--en)", hi: "var(--hi)", te: "var(--te)" };
export function colorOf(code) {
  if (!code) return {};
  const i = LANGUAGES.findIndex((l) => l.code === code);
  return { "--c": BRAND[code] || `hsl(${(i * 47 + 20) % 360} 58% 38%)` };
}

// Which languages each Live voice (speech to speech) model takes (update FY; mirrors GEMINI_LIVE, OPENAI_IN and OPENAI_OUT in languages.py, a test compares them).
// Gemini: the same list to listen and to speak. OpenAI: many in, only 13 out.
export const GEMINI_LIVE = ["en", "hi", "te", "ta", "bn", "mr", "gu", "kn", "ml", "pa", "ur", "es", "fr", "de", "it", "pt", "nl", "ru", "ja", "ko", "zh", "tr", "id", "pl", "bg", "ca", "hr", "cs", "da", "et", "fi", "el", "hu", "lv", "lt", "ms", "no", "ro", "sk", "sl", "sv", "tl", "uk", "vi"];
export const OPENAI_IN = ["en", "hi", "te", "bn", "gu", "ml", "pa", "es", "fr", "de", "it", "pt", "nl", "ru", "ja", "ko", "zh", "tr", "id", "pl", "bg", "ca", "hr", "cs", "da", "et", "fi", "el", "hu", "lv", "lt", "ms", "no", "ro", "sk", "sl", "sv", "tl", "uk", "vi"];
export const OPENAI_OUT = ["en", "hi", "es", "fr", "de", "it", "pt", "ru", "ja", "ko", "zh", "id", "vi"];
// May this language be chosen with this engine? engine: "standard" | "direct"; model: "gemini" | "openai".
// Every language in a conversation is both heard and spoken (each person speaks, and hears the other), so OpenAI, which speaks only 13, is limited to those 13.
export function offeredIn(code, engine, model) {
  if (engine !== "direct") return STANDARD_CODES.includes(code);
  return model === "openai" ? OPENAI_OUT.includes(code) : GEMINI_LIVE.includes(code);
}
export const pairOkFor = (model, a, b) => offeredIn(a, "direct", model) && offeredIn(b, "direct", model);
