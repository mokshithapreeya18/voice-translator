// Page text in English, Hindi and Telugu. Anything missing in a language falls back to English.
// Keep every entry short and plain: people may only read (or hear) a few words of it.

export const UI_LANGS = [
  { code: "en", name: "English" },
  { code: "hi", name: "हिन्दी" },
  { code: "te", name: "తెలుగు" },
];

const en = {
  brand: "Voice Interpreter",
  pageLang: "Page language",
  "st.connecting": "Connecting",
  "st.live": "Live",
  "st.starting": "Starting",
  "st.offline": "Offline",
  "state.connecting": "Connecting…",
  "state.offline": "Offline",
  "state.starting": "Starting…",
  "state.muted": "Microphone is muted",
  "phase.idle": "Not connected",
  "phase.listening": "Listening",
  "phase.hearing": "Hearing you",
  "phase.processing": "Translating",
  "phase.speaking": "Speaking",
  "hint.idle": "Tap Start interpreting to begin.",
  "hint.listening": "Go ahead and speak.",
  "hint.hearing": "Pause when you are done, or tap Translate now.",
  "hint.processing": "Working on it…",
  "hint.speaking": "Talk any time to interrupt.",
  "hint.queue": "Keep talking if you like. It will translate that next.",
  "hint.start": "Allow the microphone when asked. Headphones work best. The first start can take up to a minute.",
  "hint.waking": "Waking up the free server. The first connection after a quiet spell can take up to a minute.",
  "hint.settingUp": "Setting up your session…",
  "hint.almost": "Almost ready…",
  "hint.unmute": "Tap the microphone to unmute.",
  "lamp.listening": "Listening",
  "lamp.processing": "Translating",
  "lamp.speaking": "Speaking",
  "aria.controls": "Controls",
  "aria.languages": "Languages",
  "aria.progress": "Progress of the current sentence",
  "aria.changed": "changed",
  "aria.closeSettings": "Close settings",
  "aria.mute": "Mute microphone",
  "aria.unmute": "Unmute microphone",
  "aria.swap": "Swap languages",
  iSpeak: "I speak",
  theyHear: "They hear",
  swap: "Swap languages",
  switching: "Switching…",
  switchFailed: "Language switch failed. Try again.",
  "lname.en": "English",
  "lname.hi": "Hindi",
  "lname.te": "Telugu",
  start: "Start interpreting",
  connecting: "Connecting…",
  translateNow: "Translate now",
  translateNowTitle: "Finished your thought? Translate it right away.",
  settings: "Settings",
  cancel: "Cancel",
  end: "End",
  dismiss: "Dismiss",
  tryAgain: "Try again",
  speechSupportOn: "Speech support is on",
  conversation: "Conversation",
  save: "Save",
  clear: "Clear",
  "to.en": "Say something and hear it in English.",
  "to.hi": "Say something and hear it in Hindi.",
  "to.te": "Say something and hear it in Telugu.",
  "step.1": "Tap the big microphone button and allow the microphone.",
  "step.2": "Put on headphones, so the microphone does not hear the translation.",
  "step.3": "Speak, then pause. The translation is spoken and written here.",
  trySaying: "Try saying",
  translating: "Translating…",
  notTranslated: "(not translated)",
  turnMeta: "{from} to {to}",
  repliedIn: "replied in {s}s",
  "settings.title": "Settings",
  "pace.legend": "How long should it wait before translating?",
  "pace.normal": "Automatic",
  "pace.normal.d": "Learns how fast you talk and how you pause. Best for most people.",
  "pace.fast": "Quick",
  "pace.fast.d": "Translates as soon as you pause. For fast talkers.",
  "pace.patient": "Patient",
  "pace.patient.d": "Waits through longer pauses. For slower or thoughtful speech.",
  "pace.support": "Speech support",
  "pace.support.d": "Waits much longer and ignores repeated sounds. For stuttering, speech blocks or very slow, effortful speech.",
  "talk.legend": "If I speak while the translation is playing",
  "talk.stop": "Stop and listen",
  "talk.stop.d": "If you speak while the translation plays, it stops. Like a phone assistant.",
  "talk.queue": "Let it finish",
  "talk.queue.d": "The translation keeps playing and what you said meanwhile is translated next. Like a human interpreter. Use headphones.",
  "voice.legend": "My voice (helps with gendered grammar, for example in Hindi)",
  "voice.unspecified": "Not specified",
  "voice.female": "Female",
  "voice.male": "Male",
  "health.title": "Server health",
  "health.healthy": "Keeping up. Slow voice is not caused by the server being overloaded.",
  "health.strained": "Under strain. The voice may stutter now and then.",
  "health.struggling": "Struggling to keep up. This is what makes the voice slow and crackly.",
  "health.numbers": "Busy: {cpu}% of its CPU · worst delay: {delay} ms · held back by the free CPU limit: {thr} s in the last {win} s",
  "health.empty": "Appears here a few seconds after you start a session and talk.",
  "settings.note": "Changes apply right away, also during a session.",
  "settings.noteStyle": "Changes apply right away, also during a session. Waiting style now: {style}.",
  done: "Done",
  "err.limit": "The free translation service has hit its limit for now. Wait a minute (or until tomorrow if it was a daily limit) and try again.",
  "err.stt": "Speech recognition had a brief problem. If it doesn't recover, press End session and start again.",
  "err.tts": "The voice service had a brief problem. Say it again, or restart the session.",
  "err.server": "Server problem: {text}",
  "err.micBlocked": "Microphone access is blocked. Click the lock icon in the address bar, allow the microphone, then press Start again.",
  "err.noMic": "No microphone was found. Plug one in (or pick it in your system settings) and try again.",
  "err.busy": "The free server is busy with other callers right now (it allows 3 at a time). Wait a minute and try again.",
  "err.network": "Couldn't reach the translation server. Check your internet connection and try again.",
  "err.generic": "Something went wrong: {msg}",
  "err.unknown": "unknown error",
  "err.timeLimit": "This session reached the 10-minute limit of the free server. Press Start to continue; your transcript is still here.",
  "err.lost": "The connection was lost. Check your internet and try again.",
  "err.switch": "Couldn't switch languages: {msg}",
};

const hi = {
  brand: "आवाज़ दुभाषिया",
  pageLang: "पेज की भाषा",
  "st.connecting": "जुड़ रहा है",
  "st.live": "चालू",
  "st.starting": "शुरू हो रहा है",
  "st.offline": "बंद",
  "state.connecting": "जुड़ रहा है…",
  "state.offline": "बंद",
  "state.starting": "शुरू हो रहा है…",
  "state.muted": "माइक बंद है",
  "phase.idle": "जुड़ा नहीं है",
  "phase.listening": "सुन रहा है",
  "phase.hearing": "आपको सुन रहा है",
  "phase.processing": "अनुवाद हो रहा है",
  "phase.speaking": "बोल रहा है",
  "hint.idle": "शुरू करने के लिए बड़ा माइक बटन दबाएँ।",
  "hint.listening": "बोलिए।",
  "hint.hearing": "बात पूरी हो तो रुकिए, या “अभी अनुवाद करें” दबाएँ।",
  "hint.processing": "थोड़ा रुकिए…",
  "hint.speaking": "बीच में बोलकर रोक सकते हैं।",
  "hint.queue": "आप बोलते रहिए। उसका अनुवाद आगे होगा।",
  "hint.start": "माइक की अनुमति माँगे तो “अनुमति दें” दबाएँ। हेडफ़ोन लगाएँ तो बेहतर। पहली बार शुरू होने में एक मिनट तक लग सकता है।",
  "hint.waking": "मुफ़्त सर्वर को जगाया जा रहा है। पहली बार जुड़ने में एक मिनट तक लग सकता है।",
  "hint.settingUp": "आपका सत्र तैयार हो रहा है…",
  "hint.almost": "लगभग तैयार…",
  "hint.unmute": "माइक चालू करने के लिए माइक दबाएँ।",
  "lamp.listening": "सुनना",
  "lamp.processing": "अनुवाद",
  "lamp.speaking": "बोलना",
  "aria.controls": "नियंत्रण",
  "aria.languages": "भाषाएँ",
  "aria.progress": "इस वाक्य की प्रगति",
  "aria.changed": "बदला हुआ",
  "aria.closeSettings": "सेटिंग बंद करें",
  "aria.mute": "माइक बंद करें",
  "aria.unmute": "माइक चालू करें",
  "aria.swap": "भाषाएँ बदलें",
  iSpeak: "आपकी भाषा",
  theyHear: "सामने वाले की भाषा",
  swap: "भाषाएँ बदलें",
  switching: "बदल रहा है…",
  switchFailed: "भाषा नहीं बदली। फिर कोशिश करें।",
  "lname.en": "अंग्रेज़ी",
  "lname.hi": "हिन्दी",
  "lname.te": "तेलुगु",
  start: "शुरू करें",
  connecting: "जुड़ रहा है…",
  translateNow: "अभी अनुवाद करें",
  translateNowTitle: "बात पूरी हो गई? अभी अनुवाद कराएँ।",
  settings: "सेटिंग",
  cancel: "रद्द करें",
  end: "खत्म करें",
  dismiss: "बंद करें",
  tryAgain: "फिर कोशिश करें",
  speechSupportOn: "बोलने में सहायता चालू है",
  conversation: "बातचीत",
  save: "सहेजें",
  clear: "मिटाएँ",
  "to.en": "कुछ बोलिए और अंग्रेज़ी में सुनिए।",
  "to.hi": "कुछ बोलिए और हिन्दी में सुनिए।",
  "to.te": "कुछ बोलिए और तेलुगु में सुनिए।",
  "step.1": "बड़ा माइक बटन दबाएँ और माइक की अनुमति दें।",
  "step.2": "हेडफ़ोन लगाएँ, ताकि माइक अनुवाद की आवाज़ न सुने।",
  "step.3": "बोलिए, फिर रुकिए। अनुवाद बोला जाएगा और यहाँ लिखा भी दिखेगा।",
  trySaying: "यह बोलकर देखें",
  translating: "अनुवाद हो रहा है…",
  notTranslated: "(अनुवाद नहीं हुआ)",
  turnMeta: "{from} से {to}",
  repliedIn: "{s} सेकंड में जवाब",
  "settings.title": "सेटिंग",
  "pace.legend": "अनुवाद से पहले कितना रुकें?",
  "pace.normal": "अपने-आप",
  "pace.normal.d": "आपके बोलने की रफ़्तार और रुकने का तरीका सीखता है। ज़्यादातर लोगों के लिए सबसे अच्छा।",
  "pace.fast": "तेज़",
  "pace.fast.d": "आप रुकते ही अनुवाद शुरू। तेज़ बोलने वालों के लिए।",
  "pace.patient": "धैर्य",
  "pace.patient.d": "लंबे विराम तक रुकता है। धीरे या सोच-सोचकर बोलने वालों के लिए।",
  "pace.support": "बोलने में सहायता",
  "pace.support.d": "बहुत देर तक रुकता है और दोहराई आवाज़ों को छोड़ देता है। हकलाने, बोलने में रुकावट या बहुत धीमे, मेहनत से बोलने वालों के लिए।",
  "talk.legend": "अनुवाद बजते समय मैं बोलूँ तो",
  "talk.stop": "रुककर सुनो",
  "talk.stop.d": "अनुवाद के दौरान आप बोलें तो वह रुक जाता है। फ़ोन के असिस्टेंट की तरह।",
  "talk.queue": "पूरा बोलने दो",
  "talk.queue.d": "अनुवाद चलता रहता है, और बीच में जो आपने कहा उसका अनुवाद बाद में होता है। इंसानी दुभाषिए की तरह। हेडफ़ोन लगाएँ।",
  "voice.legend": "मेरी आवाज़ (हिन्दी जैसी भाषाओं में व्याकरण सही रखने के लिए)",
  "voice.unspecified": "नहीं बताना",
  "voice.female": "महिला",
  "voice.male": "पुरुष",
  "health.title": "सर्वर की हालत",
  "health.healthy": "ठीक चल रहा है। आवाज़ धीमी हो तो वजह सर्वर पर बोझ नहीं है।",
  "health.strained": "दबाव में है। आवाज़ कभी-कभी अटक सकती है।",
  "health.struggling": "साथ नहीं दे पा रहा। इसी वजह से आवाज़ धीमी और खरखराती है।",
  "health.numbers": "व्यस्त: CPU का {cpu}% · सबसे बड़ी देरी: {delay} ms · मुफ़्त CPU सीमा से रुका: पिछले {win} सेकंड में {thr} सेकंड",
  "health.empty": "सत्र शुरू करके बोलने के कुछ सेकंड बाद यहाँ दिखेगा।",
  "settings.note": "बदलाव तुरंत लागू होते हैं, सत्र के बीच में भी।",
  "settings.noteStyle": "बदलाव तुरंत लागू होते हैं, सत्र के बीच में भी। अभी का तरीका: {style}।",
  done: "हो गया",
  "err.limit": "मुफ़्त अनुवाद सेवा की सीमा अभी पूरी हो गई है। एक मिनट रुककर फिर कोशिश करें (अगर दिन की सीमा थी तो कल)।",
  "err.stt": "आवाज़ पहचानने में थोड़ी दिक्कत आई। ठीक न हो तो “खत्म करें” दबाकर फिर से शुरू करें।",
  "err.tts": "आवाज़ सेवा में थोड़ी दिक्कत आई। दोबारा बोलें, या सत्र फिर से शुरू करें।",
  "err.server": "सर्वर में दिक्कत: {text}",
  "err.micBlocked": "माइक की अनुमति बंद है। पते वाली पट्टी में ताले के निशान पर दबाएँ, माइक की अनुमति दें, फिर शुरू करें दबाएँ।",
  "err.noMic": "कोई माइक नहीं मिला। माइक लगाएँ और फिर कोशिश करें।",
  "err.busy": "मुफ़्त सर्वर पर अभी बहुत लोग हैं (एक साथ 3 ही चल सकते हैं)। एक मिनट रुककर फिर कोशिश करें।",
  "err.network": "अनुवाद सर्वर तक नहीं पहुँच पाए। इंटरनेट जाँचें और फिर कोशिश करें।",
  "err.generic": "कुछ गड़बड़ हुई: {msg}",
  "err.unknown": "अज्ञात गड़बड़ी",
  "err.timeLimit": "मुफ़्त सर्वर पर सत्र 10 मिनट तक ही चलता है। जारी रखने के लिए शुरू करें दबाएँ; आपकी बातचीत यहीं रहेगी।",
  "err.lost": "कनेक्शन टूट गया। इंटरनेट जाँचकर फिर कोशिश करें।",
  "err.switch": "भाषा बदली नहीं जा सकी: {msg}",
};

const te = {
  brand: "వాయిస్ అనువాదకుడు",
  pageLang: "పేజీ భాష",
  "st.connecting": "కలుస్తోంది",
  "st.live": "ఆన్",
  "st.starting": "మొదలవుతోంది",
  "st.offline": "ఆఫ్",
  "state.connecting": "కలుస్తోంది…",
  "state.offline": "ఆఫ్",
  "state.starting": "మొదలవుతోంది…",
  "state.muted": "మైక్ ఆపి ఉంది",
  "phase.idle": "కనెక్ట్ కాలేదు",
  "phase.listening": "వింటోంది",
  "phase.hearing": "మీ మాట వింటోంది",
  "phase.processing": "అనువదిస్తోంది",
  "phase.speaking": "మాట్లాడుతోంది",
  "hint.idle": "మొదలుపెట్టడానికి పెద్ద మైక్ బటన్ నొక్కండి.",
  "hint.listening": "చెప్పండి.",
  "hint.hearing": "మాట పూర్తయ్యాక ఆగండి, లేదా “ఇప్పుడే అనువదించు” నొక్కండి.",
  "hint.processing": "ఒక్క క్షణం…",
  "hint.speaking": "మధ్యలో మాట్లాడితే ఆపుతుంది.",
  "hint.queue": "మీరు మాట్లాడుతూ ఉండండి. దాన్ని తర్వాత అనువదిస్తుంది.",
  "hint.start": "మైక్ అనుమతి అడిగితే “అనుమతించు” నొక్కండి. హెడ్‌ఫోన్స్ పెట్టుకుంటే మంచిది. మొదటిసారి మొదలవడానికి ఒక నిమిషం పట్టవచ్చు.",
  "hint.waking": "ఉచిత సర్వర్‌ను నిద్ర లేపుతున్నాం. మొదటిసారి కలవడానికి ఒక నిమిషం వరకు పట్టవచ్చు.",
  "hint.settingUp": "మీ సెషన్ సిద్ధమవుతోంది…",
  "hint.almost": "దాదాపు సిద్ధం…",
  "hint.unmute": "మైక్ ఆన్ చేయడానికి మైక్ నొక్కండి.",
  "lamp.listening": "వినడం",
  "lamp.processing": "అనువాదం",
  "lamp.speaking": "మాట్లాడడం",
  "aria.controls": "నియంత్రణలు",
  "aria.languages": "భాషలు",
  "aria.progress": "ఈ వాక్యం పురోగతి",
  "aria.changed": "మార్చబడింది",
  "aria.closeSettings": "సెట్టింగ్స్ మూసివేయి",
  "aria.mute": "మైక్ ఆపండి",
  "aria.unmute": "మైక్ ఆన్ చేయండి",
  "aria.swap": "భాషలు మార్చండి",
  iSpeak: "మీ భాష",
  theyHear: "అవతలివారి భాష",
  swap: "భాషలు మార్చండి",
  switching: "మారుస్తోంది…",
  switchFailed: "భాష మారలేదు. మళ్లీ ప్రయత్నించండి.",
  "lname.en": "ఇంగ్లీష్",
  "lname.hi": "హిందీ",
  "lname.te": "తెలుగు",
  start: "మొదలుపెట్టు",
  connecting: "కలుస్తోంది…",
  translateNow: "ఇప్పుడే అనువదించు",
  translateNowTitle: "మాట పూర్తయిందా? ఇప్పుడే అనువదించండి.",
  settings: "సెట్టింగ్స్",
  cancel: "రద్దు",
  end: "ముగించు",
  dismiss: "మూసివేయి",
  tryAgain: "మళ్లీ ప్రయత్నించండి",
  speechSupportOn: "మాట సహాయం ఆన్‌లో ఉంది",
  conversation: "సంభాషణ",
  save: "సేవ్",
  clear: "తొలగించు",
  "to.en": "ఏదైనా చెప్పండి, ఇంగ్లీష్‌లో వినండి.",
  "to.hi": "ఏదైనా చెప్పండి, హిందీలో వినండి.",
  "to.te": "ఏదైనా చెప్పండి, తెలుగులో వినండి.",
  "step.1": "పెద్ద మైక్ బటన్ నొక్కి, మైక్‌కు అనుమతి ఇవ్వండి.",
  "step.2": "హెడ్‌ఫోన్స్ పెట్టుకోండి, అప్పుడు మైక్ అనువాదాన్ని వినదు.",
  "step.3": "మాట్లాడి, ఆగండి. అనువాదం వినిపిస్తుంది, ఇక్కడ రాసి కూడా కనిపిస్తుంది.",
  trySaying: "ఇలా చెప్పి చూడండి",
  translating: "అనువదిస్తోంది…",
  notTranslated: "(అనువదించలేదు)",
  turnMeta: "{from} నుండి {to}",
  repliedIn: "{s} సెకన్లలో జవాబు",
  "settings.title": "సెట్టింగ్స్",
  "pace.legend": "అనువదించే ముందు ఎంతసేపు ఆగాలి?",
  "pace.normal": "ఆటోమేటిక్",
  "pace.normal.d": "మీరు ఎంత వేగంగా మాట్లాడతారో, ఎలా ఆగుతారో నేర్చుకుంటుంది. చాలామందికి ఉత్తమం.",
  "pace.fast": "వేగం",
  "pace.fast.d": "మీరు ఆగగానే అనువదిస్తుంది. వేగంగా మాట్లాడేవారికి.",
  "pace.patient": "ఓపిక",
  "pace.patient.d": "ఎక్కువసేపు ఆగినా వేచి ఉంటుంది. నెమ్మదిగా లేదా ఆలోచిస్తూ మాట్లాడేవారికి.",
  "pace.support": "మాట సహాయం",
  "pace.support.d": "చాలా ఎక్కువసేపు వేచి ఉంటుంది, పునరావృతమైన శబ్దాలను పట్టించుకోదు. నత్తి, మాటలో అడ్డంకులు లేదా చాలా నెమ్మదిగా కష్టపడి మాట్లాడేవారికి.",
  "talk.legend": "అనువాదం వినిపిస్తుండగా నేను మాట్లాడితే",
  "talk.stop": "ఆపి విను",
  "talk.stop.d": "అనువాదం వినిపిస్తుండగా మీరు మాట్లాడితే ఆగిపోతుంది. ఫోన్ అసిస్టెంట్ లాగా.",
  "talk.queue": "పూర్తిగా చెప్పనివ్వు",
  "talk.queue.d": "అనువాదం కొనసాగుతుంది, మధ్యలో మీరు చెప్పినది తర్వాత అనువదిస్తుంది. మనిషి అనువాదకుడిలా. హెడ్‌ఫోన్స్ పెట్టుకోండి.",
  "voice.legend": "నా గొంతు (హిందీ వంటి భాషల్లో వ్యాకరణం సరిగా ఉండటానికి)",
  "voice.unspecified": "చెప్పను",
  "voice.female": "స్త్రీ",
  "voice.male": "పురుషుడు",
  "health.title": "సర్వర్ స్థితి",
  "health.healthy": "బాగా నడుస్తోంది. గొంతు నెమ్మదిగా ఉంటే కారణం సర్వర్ భారం కాదు.",
  "health.strained": "ఒత్తిడిలో ఉంది. గొంతు అప్పుడప్పుడు ఆగవచ్చు.",
  "health.struggling": "తట్టుకోలేకపోతోంది. అందుకే గొంతు నెమ్మదిగా, గరగరలాడుతూ ఉంది.",
  "health.numbers": "బిజీ: CPUలో {cpu}% · గరిష్ఠ ఆలస్యం: {delay} ms · ఉచిత CPU పరిమితి వల్ల ఆగినది: గత {win} సెకన్లలో {thr} సెకన్లు",
  "health.empty": "సెషన్ మొదలుపెట్టి మాట్లాడిన కొన్ని సెకన్ల తర్వాత ఇక్కడ కనిపిస్తుంది.",
  "settings.note": "మార్పులు వెంటనే వర్తిస్తాయి, సెషన్ మధ్యలో కూడా.",
  "settings.noteStyle": "మార్పులు వెంటనే వర్తిస్తాయి, సెషన్ మధ్యలో కూడా. ప్రస్తుత విధానం: {style}.",
  done: "పూర్తయింది",
  "err.limit": "ఉచిత అనువాద సేవ పరిమితి ప్రస్తుతానికి అయిపోయింది. ఒక నిమిషం ఆగి మళ్లీ ప్రయత్నించండి (రోజువారీ పరిమితి అయితే రేపు).",
  "err.stt": "మాట గుర్తించడంలో చిన్న సమస్య వచ్చింది. సరికాకపోతే “ముగించు” నొక్కి మళ్లీ మొదలుపెట్టండి.",
  "err.tts": "వాయిస్ సేవలో చిన్న సమస్య వచ్చింది. మళ్లీ చెప్పండి, లేదా సెషన్‌ను మళ్లీ మొదలుపెట్టండి.",
  "err.server": "సర్వర్ సమస్య: {text}",
  "err.micBlocked": "మైక్ అనుమతి ఆపివేసి ఉంది. అడ్రస్ బార్‌లోని తాళం గుర్తు నొక్కి, మైక్‌కు అనుమతి ఇచ్చి, మళ్లీ మొదలుపెట్టు నొక్కండి.",
  "err.noMic": "మైక్ కనిపించలేదు. మైక్ పెట్టి మళ్లీ ప్రయత్నించండి.",
  "err.busy": "ఉచిత సర్వర్‌లో ఇప్పుడు చాలామంది ఉన్నారు (ఒకేసారి 3 మందికే వీలు). ఒక నిమిషం ఆగి మళ్లీ ప్రయత్నించండి.",
  "err.network": "అనువాద సర్వర్‌ను చేరుకోలేకపోయాం. ఇంటర్నెట్ చూసి మళ్లీ ప్రయత్నించండి.",
  "err.generic": "ఏదో తప్పు జరిగింది: {msg}",
  "err.unknown": "తెలియని లోపం",
  "err.timeLimit": "ఉచిత సర్వర్‌లో సెషన్ 10 నిమిషాలే నడుస్తుంది. కొనసాగించడానికి మొదలుపెట్టు నొక్కండి; మీ సంభాషణ ఇక్కడే ఉంటుంది.",
  "err.lost": "కనెక్షన్ తెగిపోయింది. ఇంటర్నెట్ చూసి మళ్లీ ప్రయత్నించండి.",
  "err.switch": "భాష మార్చలేకపోయాం: {msg}",
};

export const DICT = { en, hi, te };

export function makeT(lang) {
  const table = DICT[lang] || en;
  return (key, vars) => {
    let s = table[key] ?? en[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
    return s;
  };
}

// First choice: ?lang= in the address, then what this person picked last time, then the browser/phone language.
export function detectUiLang() {
  try {
    const q = new URLSearchParams(window.location.search).get("lang");
    if (q && DICT[q]) return q;
  } catch { /* ignore */ }
  try {
    const saved = window.localStorage.getItem("ui-lang");
    if (saved && DICT[saved]) return saved;
  } catch { /* storage can be blocked */ }
  const list = (typeof navigator !== "undefined" && (navigator.languages?.length ? navigator.languages : [navigator.language])) || [];
  for (const l of list) {
    const base = String(l || "").slice(0, 2).toLowerCase();
    if (DICT[base]) return base;
  }
  return "en";
}

export function saveUiLang(code) {
  try { window.localStorage.setItem("ui-lang", code); } catch { /* ignore */ }
}

// Read a sentence aloud with the phone's or browser's own voice.
// Voices load a moment after the page opens, so wait for them once. Not every device has a Hindi or Telugu
// voice; when there is none, the browser is still asked for that language and may use an online voice.
// This is a help, never the only way to get the message.
function voicesReady(synth) {
  return new Promise((resolve) => {
    const have = synth.getVoices();
    if (have.length) return resolve(have);
    const done = () => resolve(synth.getVoices());
    synth.addEventListener?.("voiceschanged", done, { once: true });
    setTimeout(done, 800);
  });
}

export async function speakLocal(text, lang) {
  try {
    const synth = window.speechSynthesis;
    if (!synth || !text) return false;
    const tag = { en: "en", hi: "hi", te: "te" }[lang] || "en";
    const voices = await voicesReady(synth);
    const voice = voices.find((v) => v.lang.toLowerCase().replace("_", "-").startsWith(tag));
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    if (voice) {
      u.voice = voice;
      u.lang = voice.lang;
    } else {
      u.lang = { en: "en-IN", hi: "hi-IN", te: "te-IN" }[lang] || "en-IN";
    }
    synth.speak(u);
    return Boolean(voice);
  } catch {
    return false;
  }
}
