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
export const SAME = { startRoom: "startSolo", techDetails: "settings", mutedUnmute: "cbUnmute", voiceTitle: "voiceBtn", connecting: "connectingLong", waking: "connectingLong", waitThem: "waitPlay", waitYou: "waitPlay", waitSolo: "waitPlay", directFailed_key: "directUnavailable", directFailed_model: "directUnavailable", inviteShareBtn: "share" };
// update JW: errors, warnings and connection messages (7 lines per language, in this order)
export const TROUBLE = [
  "unsupported linkCopied peerLostShort goneWait errRoomGone errRoomFull",
  "errEngine errBadCode errRestart errTooMany errBusy errLimit errSpeech",
  "errNetwork errLibrary errMicBusy errGeneric warnSame linkExpired",
  "linkFull linkInvalid goneStay goneEnd unsupportedLang notInPair",
  "reconnecting roomStep3 serverDown peerCut noTranslation noTranslationBlind",
  "peerLinkBad keptRec keptFull roomStep1 roomStep2 micBlocked",
  "noMic peerJoined peerBack peerLeft peerLost micIdleOff connected",
].map((g) => g.split(" "));
// update JX: engine notes, call-ended and waiting messages, timer and delay text (9 lines per language)
export const NOTES = [
  "engineLabel engineRunning engineLocked liveOnlyHere openaiLimit modelSwitched modelNoPair modelFailed",
  "pairBlocked liveCannot engineSwitched inApp directUnavailable directFailed_limit",
  "pipeStandard pipeDirect delayParts delayFromStart delayFromStop",
  "timerCustom timerCustomMs liveModel soloStep1 soloStep2 soloStep3",
  "otherPerson youNamed nameSpeaks waitingForNamed endedTitle soloStoppedTitle",
  "endedFor endedWith endedRejoin endedIdle endedLimit endedLost",
  "sameLangHint sameSolo aloneMicOff aloneMicOn aloneMicOnNote inviteCopied",
  "copyFailed codeCopied regionMode regionLanguages regionConversation regionTranscript speedHint",
  "railLabel railYou railThem cutTip cutTipBtn waitPlay",
].map((g) => g.split(" "));
// update JY: voice list and own-voice card (9 lines per language)
export const VOICES = [
  "idle voiceModelChanged voiceAppliesNext voiceAppliesLive voiceNextCall voiceAny voiceFor voiceOtherLang",
  "voiceRecommended voiceMore voiceRegion voiceSlow voiceDaily voiceRefused voiceLoading voiceUnavailable",
  "voicePreview voiceStop voiceBusy voiceLimited voicePreviewOff voiceOffline voicePreviewFailed voiceNoPreview",
  "voiceDefault voiceLiveAll voiceNone voiceMakeOwn voiceOwnOn voiceNow voiceFemale voiceMale",
  "clLockedNote clFallback clLiveNote clOff clTitle clIntro clWho",
  "clSayAny clSayAnyHint clSetUp clLocked clStepOf clQuiet clQuietHint",
  "clOkTitle clConsentDefault clPrivacy clNext clCancel clRecord clStop clRecording clKeepGoing",
  "clEnough clListen clAgain clSave clSaving clReady clUse clHear clDelete",
  "clNoMic clSilent clShort clLong clBad clNoConsentErr clSlow clDaily clOffErr clFailed clOffline",
].map((g) => g.split(" "));
// update JZ: History and timing screens (5 lines per language)
export const HISTORY = [
  "hxCalls hxDev hxThis hxTypical hxEmpty hxHear hxWait",
  "hxQueued hxQueuedTip hxTranslate hxVoice historyBtn historyEmpty historyBack",
  "historyTwo historyOne historyLive historyStd historySure historyYes historyNo historyClear",
  "historyCopy historyTxt historyDelete historyMe historyOther histTabChat histTabTimes histNoTimes",
  "histFastest histSlowest histOver3 histServices histVoices other",
].map((g) => g.split(" "));
// update KA: call screen, status words, problems, invite and tips (12 lines per language; ¶ is a line break)
export const CALL = [
  "cloneLost micOff theySpeak pauseVeryFast pauseFast pauseNormal pauseSlow pauseVerySlow",
  "multiHelp multiOff devDrawerOpen devDrawerClose privacyDirect privacy sameRoom",
  "share sameRoomTip wakingLong pendingPeerLost disconnected listening processing speaking",
  "iSpeak startNew end waitingPartner resumeLost liveTranslation resumeRepeat resumeRepeatBlind",
  "unclearHeard quietHeard droppedEcho nfHelp hpHelp enginesYou enginesThem theySaying",
  "code you measureNone medianDelay copyResults backResent backRepeat backMicOpen",
  "backTap backRoom catchUp resumeResent slowTranslating problemTranslation problemTranslationBackup problemVoice",
  "problemListening problemListeningSoft problemListeningGiveUp waitingFor stMuted bandFree bandPlay bandYou",
  "bandThem bandMuted tipStop bigText callTime stFree stYou stYouWait",
  "stThem stThemWait signal_offline weakTitle inviteMsgNamed inviteMsg engineLineStandard engineLineDirect",
  "tipMute tipUnmute tipShare tipLeave callControls cbTalking switchingLang signal_good",
  "signal_fair signal_weak sig_good sig_fair sig_weak sig_offline directFailed_region directFailed_network directFailed_silent",
].map((g) => g.split(" "));
export function unpack(packed, groups = GROUPS) {
  const out = {};
  for (const [code, text] of Object.entries(packed)) {
    const words = {};
    text.trim().split("\n").forEach((line, i) => line.split("|").forEach((v, j) => { words[groups[i][j]] = v.trim().replaceAll("¶", "\n"); }));
    for (const [k, from] of Object.entries(SAME)) if (words[from]) words[k] = words[from];
    out[code] = words;
  }
  return out;
}
