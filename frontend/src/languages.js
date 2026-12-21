// The languages the page offers. Keep this list in step with languages.py on the server (a test compares the two).
// `live`: two devices can use the streaming speech recogniser for this language. Other languages work too, with the
// slower one that starts after each pause. A call keeps one recogniser, so during a conversation the page only
// offers languages of the same kind.
const ALL = [
  { code: "en", name: "English", native: "English", live: true },
  { code: "hi", name: "Hindi", native: "हिन्दी", live: true },
  { code: "te", name: "Telugu", native: "తెలుగు", live: true },
  { code: "ta", name: "Tamil", native: "தமிழ்", live: false },
  { code: "bn", name: "Bengali", native: "বাংলা", live: false },
  { code: "mr", name: "Marathi", native: "मराठी", live: false },
  { code: "gu", name: "Gujarati", native: "ગુજરાતી", live: false },
  { code: "kn", name: "Kannada", native: "ಕನ್ನಡ", live: true },
  { code: "ml", name: "Malayalam", native: "മലയാളം", live: false },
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
  { code: "zh", name: "Chinese", native: "中文", live: false },
  { code: "ar", name: "Arabic", native: "العربية", live: false },
  { code: "tr", name: "Turkish", native: "Türkçe", live: true },
  { code: "id", name: "Indonesian", native: "Bahasa Indonesia", live: true },
  { code: "pl", name: "Polish", native: "Polski", live: true },
  { code: "th", name: "Thai", native: "ไทย", live: false },
];

// Offered for now: English, Hindi, Telugu. Add a code here (and to LANGUAGES_ENABLED on the server) to switch more on.
export const ENABLED = ["en", "hi", "te"];
export const LANGUAGES = ALL.filter((l) => ENABLED.includes(l.code));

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
