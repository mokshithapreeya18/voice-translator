// The words on the page, in the three languages the app speaks. The page follows the language the person says
// they speak ("I speak"), so people who cannot read English can still use it. Anything missing falls back to English.
// The Hindi and Telugu text should be checked by a native speaker.
const en = {
  translatingNow: "Translating…", playingNow: "Playing translation…", tapFirst: "Tap the card of whoever speaks first. After each translation the turn passes to the other card.",
  soloNote: "Choose the two languages and put the phone between you. Tap your language, then speak.",
  emptySolo: "Tap your language, then speak.",
  soloStep1: "Choose the two languages, press Start and allow the microphone.",
  soloStep2: "Tap your language, speak, then pause. The translation is spoken and written here.",
  soloStep3: "When the other person answers, they tap their language.",
  tapToSpeak: "Tap to speak", listeningNow: "Listening…", pressStartFirst: "Press Start, then tap your language to speak.",
  theySpeak: "They speak",

  copyChat: "Copy the conversation",
  roomNote: "Each person uses their own phone or computer. Share the code to connect.",



  moreOptions: "More options",
  reconnecting: "Connection dropped. Reconnecting… (try {n} of {max})",
  sessionEnded: "The call reached its safety limit. Press Start to continue.",
  idleEnded: "The call ended because nobody spoke for 5 minutes. Press Start to continue.",
  connectionLost: "The connection was lost and could not be restored. Press Start to try again.",
  privacy: "Your voice is sent to Deepgram or Groq (speech to text), Groq (translation) and Cartesia (voice) while you talk. Nothing is recorded or kept by this app.",

  roomStep3: "While one person speaks, the other microphone is paused. What the other person says meanwhile is kept and translated right after. Headphones are not needed, but they make it cleaner.",
  sameRoom: "We are in the same room (the microphones would copy each other, so what you say out of turn is not kept)",
  waking: "Waking the free server… (up to a minute, only the first time)", serverDown: "The server did not answer. Check your connection, wait a minute and reload.",
  title: "Voice Interpreter",
  idle: "Not connected", connecting: "Connecting…", connected: "Connected", disconnected: "Disconnected",
  listening: "Listening", processing: "Processing", speaking: "Speaking",
  solo: "One device", room: "Two devices",
  iSpeak: "I speak", waiting: "Waiting…",
  startSolo: "Start interpreting", startRoom: "Start a conversation", join: "Join conversation",
  startNew: "Start a new conversation", connectingLong: "Connecting… (the first start can take a minute)",
  mute: "Mute microphone", unmute: "Unmute microphone", end: "End",
  waitingPartner: "Waiting for the other person to join…",
  connectedPartner: "Connected. The other person speaks {lang}.",
  floorYou: "You're speaking. Keep going.", floorThem: "Wait. The other person is speaking.", floorFree: "Anyone can speak.",
  theySaying: "They are saying: {text}",
  copyLink: "Copy invite link", copied: "Copied", share: "Share", code: "Code",
  you: "You", other: "Other person",
  emptyRoom: "Talk with someone who speaks another language.",

  roomStep1: "Choose your language and press Start. Send the invite link or code to the other person.",
  roomStep2: "They open it, choose their language and press Start. Then you can talk.",
  measureNone: "Delay is measured after the first translated sentence.",
  medianDelay: "Median delay {x} s over {n} sentence(s)", copyResults: "Copy results",
  soundBlocked: "Your browser is blocking the translated voice.", soundOn: "Turn on sound",
  offline: "You are offline. Check your internet connection. The conversation continues when it is back, or press Start again.",
  micBlocked: "Microphone access is blocked. Click the lock icon in the address bar, allow the microphone, then press Start again.",
  noMic: "No microphone was found. Plug one in or check your system settings, then press Start again.",
  waitingFor: "Someone is waiting for you. They speak {them}. You will speak {me}.",
};
const hi = {
  translatingNow: "अनुवाद हो रहा है…", playingNow: "अनुवाद सुनाया जा रहा है…", tapFirst: "जो पहले बोलेगा उसकी भाषा का कार्ड दबाइए। हर अनुवाद के बाद बारी अपने आप दूसरे कार्ड पर चली जाती है।",
  soloNote: "दोनों भाषाएँ चुनिए और फ़ोन अपने बीच रखिए। अपनी भाषा दबाइए, फिर बोलिए।",
  emptySolo: "अपनी भाषा दबाइए, फिर बोलिए।",
  soloStep1: "दोनों भाषाएँ चुनिए, शुरू करें दबाइए और माइक की अनुमति दीजिए।",
  soloStep2: "अपनी भाषा दबाइए, बोलिए, फिर रुकिए। अनुवाद बोला जाएगा और यहाँ लिखा दिखेगा।",
  soloStep3: "जब दूसरा व्यक्ति जवाब दे, वह अपनी भाषा दबाए।",
  tapToSpeak: "बोलने के लिए दबाइए", listeningNow: "सुन रहा है…", pressStartFirst: "पहले शुरू करें दबाइए, फिर बोलने के लिए अपनी भाषा दबाइए।",
  theySpeak: "वे बोलते हैं",

  copyChat: "बातचीत कॉपी करें",
  roomNote: "हर व्यक्ति अपना फ़ोन या कंप्यूटर इस्तेमाल करता है। जुड़ने के लिए कोड साझा करें।",



  moreOptions: "और विकल्प",
  reconnecting: "कनेक्शन टूट गया। दोबारा जुड़ रहे हैं… (कोशिश {n}/{max})",
  sessionEnded: "कॉल अपनी सुरक्षा सीमा तक पहुँच गई। जारी रखने के लिए Start दबाएँ।",
  idleEnded: "5 मिनट तक किसी ने नहीं बोला, इसलिए कॉल खत्म हो गई। जारी रखने के लिए Start दबाएँ।",
  connectionLost: "कनेक्शन टूट गया और वापस नहीं जुड़ सका। फिर से Start दबाएँ।",
  privacy: "बोलते समय आपकी आवाज़ Deepgram या Groq (आवाज़ से टेक्स्ट), Groq (अनुवाद) और Cartesia (आवाज़) को भेजी जाती है। यह ऐप कुछ भी रिकॉर्ड या सेव नहीं करता।",

  roomStep3: "जब एक व्यक्ति बोलता है, तब दूसरे का माइक रुका रहता है। इस बीच दूसरा जो कहता है वह सेव होता है और तुरंत बाद अनुवाद किया जाता है। हेडफ़ोन ज़रूरी नहीं हैं।",
  sameRoom: "हम एक ही कमरे में हैं (माइक एक-दूसरे को सुन लेंगे, इसलिए अपनी बारी से पहले कही बात सेव नहीं होगी)",
  waking: "मुफ़्त सर्वर जाग रहा है… (एक मिनट तक लग सकता है, सिर्फ़ पहली बार)", serverDown: "सर्वर ने जवाब नहीं दिया। कनेक्शन जाँचिए, एक मिनट रुककर पेज फिर से खोलिए।",
  title: "वॉइस इंटरप्रेटर",
  idle: "जुड़ा नहीं है", connecting: "जुड़ रहा है…", connected: "जुड़ा हुआ", disconnected: "कनेक्शन टूट गया",
  listening: "सुन रहा है", processing: "प्रोसेस हो रहा है", speaking: "बोल रहा है",
  solo: "एक डिवाइस", room: "दो डिवाइस",
  iSpeak: "मेरी भाषा", waiting: "इंतज़ार…",
  startSolo: "अनुवाद शुरू करें", startRoom: "बातचीत शुरू करें", join: "बातचीत में शामिल हों",
  startNew: "नई बातचीत शुरू करें", connectingLong: "जुड़ रहा है… (पहली बार में एक मिनट लग सकता है)",
  mute: "माइक बंद करें", unmute: "माइक चालू करें", end: "समाप्त करें",
  waitingPartner: "दूसरे व्यक्ति के जुड़ने का इंतज़ार है…",
  connectedPartner: "जुड़ गया। दूसरा व्यक्ति {lang} बोलता है।",
  floorYou: "आप बोल रहे हैं। जारी रखिए।", floorThem: "रुकिए। दूसरा व्यक्ति बोल रहा है।", floorFree: "कोई भी बोल सकता है।",
  theySaying: "वे कह रहे हैं: {text}",
  copyLink: "निमंत्रण लिंक कॉपी करें", copied: "कॉपी हो गया", share: "शेयर करें", code: "कोड",
  you: "आप", other: "दूसरा व्यक्ति",
  emptyRoom: "दूसरी भाषा बोलने वाले व्यक्ति से बात कीजिए।",

  roomStep1: "अपनी भाषा चुनिए और शुरू करें दबाइए। निमंत्रण लिंक या कोड दूसरे व्यक्ति को भेजिए।",
  roomStep2: "वे लिंक खोलकर अपनी भाषा चुनेंगे और शुरू करें दबाएँगे। फिर आप बात कर सकते हैं।",
  measureNone: "पहले अनुवादित वाक्य के बाद देरी मापी जाएगी।",
  medianDelay: "{n} वाक्यों पर औसत (मध्यक) देरी {x} सेकंड", copyResults: "नतीजे कॉपी करें",
  soundBlocked: "आपका ब्राउज़र अनुवाद की आवाज़ रोक रहा है।", soundOn: "आवाज़ चालू करें",
  offline: "आप ऑफ़लाइन हैं। इंटरनेट कनेक्शन जाँचिए। इंटरनेट लौटने पर बातचीत जारी रहेगी, या फिर से शुरू करें दबाइए।",
  micBlocked: "माइक की अनुमति बंद है। एड्रेस बार में ताले के निशान पर क्लिक करके माइक की अनुमति दीजिए, फिर दोबारा शुरू करें दबाइए।",
  noMic: "कोई माइक नहीं मिला। माइक लगाइए या सिस्टम सेटिंग जाँचिए, फिर दोबारा शुरू करें दबाइए।",
  waitingFor: "कोई आपका इंतज़ार कर रहा है। वे {them} बोलते हैं। आप {me} बोलेंगे।",
};
const te = {
  translatingNow: "అనువదిస్తోంది…", playingNow: "అనువాదం వినిపిస్తోంది…", tapFirst: "ముందు ఎవరు మాట్లాడతారో వారి కార్డును నొక్కండి. ప్రతి అనువాదం తర్వాత వంతు ఆటోమేటిక్‌గా రెండో కార్డుకు వెళ్తుంది.",
  soloNote: "రెండు భాషలను ఎంచుకుని, ఫోన్‌ను మీ మధ్య ఉంచండి. మీ భాషను నొక్కి, ఆపై మాట్లాడండి.",
  emptySolo: "మీ భాషను నొక్కి, ఆపై మాట్లాడండి.",
  soloStep1: "రెండు భాషలను ఎంచుకుని, ప్రారంభించండి నొక్కి, మైక్ అనుమతి ఇవ్వండి.",
  soloStep2: "మీ భాషను నొక్కండి, మాట్లాడండి, ఆపై ఆగండి. అనువాదం వినిపిస్తుంది, ఇక్కడ రాసి కనిపిస్తుంది.",
  soloStep3: "అవతలి వ్యక్తి సమాధానం ఇచ్చేటప్పుడు, వారు తమ భాషను నొక్కాలి.",
  tapToSpeak: "మాట్లాడటానికి నొక్కండి", listeningNow: "వింటోంది…", pressStartFirst: "ముందు ప్రారంభించండి నొక్కండి, తర్వాత మాట్లాడటానికి మీ భాషను నొక్కండి.",
  theySpeak: "వారు మాట్లాడతారు",

  copyChat: "సంభాషణను కాపీ చేయండి",
  roomNote: "ప్రతి ఒక్కరూ తమ ఫోన్ లేదా కంప్యూటర్ వాడతారు. కలవడానికి కోడ్ పంచుకోండి.",



  moreOptions: "మరిన్ని ఎంపికలు",
  reconnecting: "కనెక్షన్ తెగింది. మళ్లీ కనెక్ట్ అవుతోంది… (ప్రయత్నం {n}/{max})",
  sessionEnded: "కాల్ భద్రతా పరిమితికి చేరుకుంది. కొనసాగడానికి Start నొక్కండి.",
  idleEnded: "5 నిమిషాలు ఎవరూ మాట్లాడకపోవడంతో కాల్ ముగిసింది. కొనసాగడానికి Start నొక్కండి.",
  connectionLost: "కనెక్షన్ తెగింది, తిరిగి కలవలేదు. మళ్లీ Start నొక్కండి.",
  privacy: "మీరు మాట్లాడుతున్నప్పుడు మీ గొంతు Deepgram లేదా Groq (ప్రసంగం నుండి టెక్స్ట్), Groq (అనువాదం), Cartesia (గొంతు)కు పంపబడుతుంది. ఈ యాప్ ఏదీ రికార్డ్ చేయదు, నిల్వ చేయదు.",

  roomStep3: "ఒకరు మాట్లాడుతున్నప్పుడు అవతలి మైక్ ఆగి ఉంటుంది. ఆ సమయంలో అవతలి వ్యక్తి చెప్పినది భద్రపరచబడి వెంటనే అనువదించబడుతుంది. హెడ్‌ఫోన్లు అవసరం లేదు.",
  sameRoom: "మేమిద్దరం ఒకే గదిలో ఉన్నాం (మైక్‌లు ఒకదానివి ఒకటి వింటాయి, కాబట్టి మీ వంతు కాని సమయంలో చెప్పినది భద్రపరచబడదు)",
  waking: "ఉచిత సర్వర్ మేల్కొంటోంది… (ఒక నిమిషం వరకు పట్టవచ్చు, మొదటిసారి మాత్రమే)", serverDown: "సర్వర్ స్పందించలేదు. కనెక్షన్ చూసి, ఒక నిమిషం ఆగి పేజీని మళ్లీ తెరవండి.",
  title: "వాయిస్ ఇంటర్‌ప్రెటర్",
  idle: "కనెక్ట్ కాలేదు", connecting: "కనెక్ట్ అవుతోంది…", connected: "కనెక్ట్ అయింది", disconnected: "కనెక్షన్ తెగిపోయింది",
  listening: "వింటోంది", processing: "ప్రాసెస్ అవుతోంది", speaking: "మాట్లాడుతోంది",
  solo: "ఒక పరికరం", room: "రెండు పరికరాలు",
  iSpeak: "నా భాష", waiting: "వేచి ఉంది…",
  startSolo: "అనువాదం ప్రారంభించండి", startRoom: "సంభాషణ ప్రారంభించండి", join: "సంభాషణలో చేరండి",
  startNew: "కొత్త సంభాషణ ప్రారంభించండి", connectingLong: "కనెక్ట్ అవుతోంది… (మొదటిసారి ఒక నిమిషం పట్టవచ్చు)",
  mute: "మైక్ ఆపండి", unmute: "మైక్ ఆన్ చేయండి", end: "ముగించండి",
  waitingPartner: "అవతలి వ్యక్తి చేరడం కోసం వేచి ఉన్నాం…",
  connectedPartner: "కనెక్ట్ అయింది. అవతలి వ్యక్తి {lang} మాట్లాడుతారు.",
  floorYou: "మీరు మాట్లాడుతున్నారు. కొనసాగించండి.", floorThem: "ఆగండి. అవతలి వ్యక్తి మాట్లాడుతున్నారు.", floorFree: "ఎవరైనా మాట్లాడవచ్చు.",
  theySaying: "వారు అంటున్నారు: {text}",
  copyLink: "ఆహ్వాన లింక్ కాపీ చేయండి", copied: "కాపీ అయింది", share: "షేర్ చేయండి", code: "కోడ్",
  you: "మీరు", other: "అవతలి వ్యక్తి",
  emptyRoom: "మరో భాష మాట్లాడే వారితో మాట్లాడండి.",

  roomStep1: "మీ భాష ఎంచుకుని ప్రారంభించండి నొక్కండి. ఆహ్వాన లింక్ లేదా కోడ్‌ను అవతలి వ్యక్తికి పంపండి.",
  roomStep2: "వారు లింక్ తెరిచి, తమ భాష ఎంచుకుని ప్రారంభించండి నొక్కుతారు. ఆ తర్వాత మీరు మాట్లాడవచ్చు.",
  measureNone: "మొదటి అనువదించిన వాక్యం తర్వాత ఆలస్యం కొలుస్తాం.",
  medianDelay: "{n} వాక్యాలకు మధ్యస్థ ఆలస్యం {x} సెకన్లు", copyResults: "ఫలితాలు కాపీ చేయండి",
  soundBlocked: "మీ బ్రౌజర్ అనువాద స్వరాన్ని ఆపుతోంది.", soundOn: "శబ్దం ఆన్ చేయండి",
  offline: "మీరు ఆఫ్‌లైన్‌లో ఉన్నారు. ఇంటర్నెట్ కనెక్షన్ చూడండి. ఇంటర్నెట్ వచ్చాక సంభాషణ కొనసాగుతుంది, లేదా మళ్లీ ప్రారంభించండి నొక్కండి.",
  micBlocked: "మైక్ అనుమతి నిలిపివేయబడింది. అడ్రస్ బార్‌లోని తాళం గుర్తును నొక్కి మైక్‌కు అనుమతి ఇవ్వండి, తర్వాత మళ్లీ ప్రారంభించండి నొక్కండి.",
  noMic: "మైక్ కనిపించలేదు. మైక్ పెట్టండి లేదా సిస్టమ్ సెట్టింగ్స్ చూడండి, తర్వాత మళ్లీ ప్రారంభించండి నొక్కండి.",
  waitingFor: "ఒకరు మీ కోసం వేచి ఉన్నారు. వారు {them} మాట్లాడతారు. మీరు {me} మాట్లాడతారు.",
};
const TABLE = { en, hi, te };
export function tr(lang, key, vars = {}) {
  const text = (TABLE[lang] && TABLE[lang][key]) || en[key] || key;
  return text.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));
}
