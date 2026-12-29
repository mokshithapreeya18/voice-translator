// update JV: the words people see most, for the languages that have no full table in strings.js.
// Each language is 13 lines, values split by "|", in exactly this order. Machine drafted: needs native checks.
export const GROUPS = [
  "whichLang moreLangs nameContinue title showTitle showSub",
  "solo room labelISpeak labelTheyHear swapLabel howItWorks",
  "multiHeading multiTitle multiOffNote multiOn optsRow",
  "engineStandard engineDirect voiceBtn patienceLabel timerDefault",
  "startSolo join codeLabel codeHint yourName nameTitle",
  "nameAskBody nameNeeded yourNameHint settings screenLang screenShort",
  "themeLabel themeLight themeDark themeAuto nfLabel hpLabel hpAuto",
  "cbLangs cbEnd cbLeave cbMute cbUnmute cbMore menuDone closeSheet",
  "listeningNow hearingNow micMutedNow translatingNow playingNow connectingLong waiting cancelConnect",
  "autoHint hintGotIt mutedSpeak sayAgain pendingFailed dismiss",
  "soundBlocked soundOn offline stalled connectSlow micLost",
  "leaveTitle leaveStay leaveRoom leaveSolo copyChat copied historyTitle",
  "inviteTitle inviteWaiting copyCode copyLink shareInvite codeWord endedAgain endedDone",
].map((g) => g.split(" "));
// keys that say the same thing as another one
export const SAME = { startRoom: "startSolo", techDetails: "settings", mutedUnmute: "cbUnmute", voiceTitle: "voiceBtn", connecting: "connectingLong", waking: "connectingLong" };
export function unpack(packed) {
  const out = {};
  for (const [code, text] of Object.entries(packed)) {
    const words = {};
    text.trim().split("\n").forEach((line, i) => line.split("|").forEach((v, j) => { words[GROUPS[i][j]] = v.trim(); }));
    for (const [k, from] of Object.entries(SAME)) words[k] = words[from];
    out[code] = words;
  }
  return out;
}
