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
  { code: "ar", name: "Arabic", native: "العربية", live: true },
  { code: "tr", name: "Turkish", native: "Türkçe", live: true },
  { code: "id", name: "Indonesian", native: "Bahasa Indonesia", live: true },
  { code: "pl", name: "Polish", native: "Polski", live: true },
  { code: "th", name: "Thai", native: "ไทย", live: true },
  { code: "af", name: "Afrikaans", native: "Afrikaans", live: true },
  { code: "sq", name: "Albanian", native: "Shqip", live: true },
  { code: "am", name: "Amharic", native: "አማርኛ", live: true },
  { code: "hy", name: "Armenian", native: "Հայերեն", live: true },
  { code: "az", name: "Azerbaijani", native: "Azərbaycanca", live: true },
  { code: "bs", name: "Bosnian", native: "Bosanski", live: true },
  { code: "bg", name: "Bulgarian", native: "Български", live: true },
  { code: "ca", name: "Catalan", native: "Català", live: true },
  { code: "hr", name: "Croatian", native: "Hrvatski", live: true },
  { code: "cs", name: "Czech", native: "Čeština", live: true },
  { code: "da", name: "Danish", native: "Dansk", live: true },
  { code: "et", name: "Estonian", native: "Eesti", live: true },
  { code: "fi", name: "Finnish", native: "Suomi", live: true },
  { code: "gl", name: "Galician", native: "Galego", live: true },
  { code: "ka", name: "Georgian", native: "ქართული", live: true },
  { code: "el", name: "Greek", native: "Ελληνικά", live: true },
  { code: "he", name: "Hebrew", native: "עברית", live: true },
  { code: "hu", name: "Hungarian", native: "Magyar", live: true },
  { code: "is", name: "Icelandic", native: "Íslenska", live: true },
  { code: "kk", name: "Kazakh", native: "Қазақша", live: true },
  { code: "lv", name: "Latvian", native: "Latviešu", live: true },
  { code: "lt", name: "Lithuanian", native: "Lietuvių", live: true },
  { code: "mk", name: "Macedonian", native: "Македонски", live: true },
  { code: "ms", name: "Malay", native: "Bahasa Melayu", live: true },
  { code: "mn", name: "Mongolian", native: "Монгол", live: true },
  { code: "ne", name: "Nepali", native: "नेपाली", live: true },
  { code: "no", name: "Norwegian", native: "Norsk", live: true },
  { code: "fa", name: "Persian", native: "فارسی", live: true },
  { code: "ps", name: "Pashto", native: "پښتو", live: true },
  { code: "ro", name: "Romanian", native: "Română", live: true },
  { code: "sr", name: "Serbian", native: "Српски", live: true },
  { code: "si", name: "Sinhala", native: "සිංහල", live: true },
  { code: "sk", name: "Slovak", native: "Slovenčina", live: true },
  { code: "sl", name: "Slovenian", native: "Slovenščina", live: true },
  { code: "sw", name: "Swahili", native: "Kiswahili", live: true },
  { code: "sv", name: "Swedish", native: "Svenska", live: true },
  { code: "tl", name: "Tagalog", native: "Filipino", live: true },
  { code: "uk", name: "Ukrainian", native: "Українська", live: true },
  { code: "uz", name: "Uzbek", native: "Oʻzbekcha", live: true },
  { code: "vi", name: "Vietnamese", native: "Tiếng Việt", live: true },
  { code: "cy", name: "Welsh", native: "Cymraeg", live: true },
  { code: "zu", name: "Zulu", native: "isiZulu", live: true },
  { code: "so", name: "Somali", native: "Soomaali", live: false },
  { code: "km", name: "Khmer", native: "ខ្មែរ", live: false },
  { code: "lo", name: "Lao", native: "ລາວ", live: false },
  { code: "my", name: "Burmese", native: "မြန်မာ", live: false },
  { code: "mt", name: "Maltese", native: "Malti", live: false },
  { code: "su", name: "Sundanese", native: "Basa Sunda", live: false },
  { code: "eu", name: "Basque", native: "Euskara", live: false },
  { code: "be", name: "Belarusian", native: "Беларуская", live: false },
  { code: "ha", name: "Hausa", native: "Hausa", live: false },
  { code: "jv", name: "Javanese", native: "Basa Jawa", live: false },
  { code: "sd", name: "Sindhi", native: "سنڌي", live: false },
  { code: "ak", name: "Akan", native: "Akan", live: false },
  { code: "rw", name: "Kinyarwanda", native: "Kinyarwanda", live: false },
];

// Every language in the list is offered (update FM).
export const ENABLED = ALL.map((l) => l.code);
export const LANGUAGES = ALL.filter((l) => ENABLED.includes(l.code));

// The languages the Standard (step by step) engine offers for now: everything is Sarvam there (listening, translation, voice).
// Live voice (speech to speech) offers the whole list.
export const STANDARD_CODES = ["en", "hi", "te", "ta", "bn", "mr", "gu", "kn", "ml", "pa", "or"];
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
export const GEMINI_LIVE = ["en", "hi", "te", "ta", "bn", "mr", "gu", "kn", "ml", "pa", "ur", "es", "fr", "de", "it", "pt", "nl", "ru", "ja", "ko", "zh", "ar", "tr", "id", "pl", "th", "af", "sq", "am", "hy", "az", "bg", "ca", "hr", "cs", "da", "et", "fi", "gl", "ka", "el", "he", "hu", "is", "kk", "lv", "lt", "mk", "ms", "mn", "ne", "no", "fa", "ro", "sr", "si", "sk", "sl", "sw", "sv", "tl", "uk", "uz", "vi", "zu", "km", "lo", "my", "su", "eu", "be", "ha", "jv", "sd", "ak", "rw"];
export const OPENAI_IN = ["en", "hi", "te", "bn", "gu", "ml", "pa", "es", "fr", "de", "it", "pt", "nl", "ru", "ja", "ko", "zh", "ar", "tr", "id", "pl", "th", "af", "sq", "hy", "az", "bs", "bg", "ca", "hr", "cs", "da", "et", "fi", "gl", "ka", "el", "he", "hu", "kk", "lv", "lt", "mk", "ms", "mn", "ne", "no", "fa", "ro", "sr", "sk", "sl", "sw", "sv", "tl", "uk", "uz", "vi", "cy", "my", "eu", "be", "jv"];
export const OPENAI_OUT = ["en", "hi", "es", "fr", "de", "it", "pt", "ru", "ja", "ko", "zh", "id", "vi"];
// May this language be chosen with this engine? engine: "standard" | "direct"; model: "gemini" | "openai".
// Every language in a conversation is both heard and spoken (each person speaks, and hears the other), so OpenAI, which speaks only 13, is limited to those 13.
export function offeredIn(code, engine, model) {
  if (engine !== "direct") return STANDARD_CODES.includes(code);
  return model === "openai" ? OPENAI_OUT.includes(code) : GEMINI_LIVE.includes(code);
}
export const pairOkFor = (model, a, b) => offeredIn(a, "direct", model) && offeredIn(b, "direct", model);
