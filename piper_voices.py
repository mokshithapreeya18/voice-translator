"""The Piper backup voices: one real, single-speaker, medium-quality (or better) voice per language, best first.

Piper runs on the server itself (free, no key, no limit) and is the backup voice for every language that has a good one. The list is
checked against Piper's official voice list (voices.json, Dec 2026). Left out on purpose, so those languages use Edge TTS as their backup:
  - Punjabi, Odia, Croatian, Malay, Tagalog: Piper has no voice at all.
  - Tamil, Bengali, Marathi, Gujarati, Kannada: Piper only has "google" voices (a blend of 9 to 45 volunteer speakers, one model), not one
    clear human speaker.
  - x_low and low quality voices (they sound thin and robotic) and multi-speaker corpora (libritts, vctk, mls, ...).
PIPER_VOICE_<LANGUAGE> (for example PIPER_VOICE_ES) in the server's env file can still name any other Piper voice."""

PIPER_CHOICE = {
    "en": ["en_US-amy-medium", "en_US-lessac-medium", "en_US-ryan-medium"],
    "hi": ["hi_IN-pratham-medium", "hi_IN-priyamvada-medium", "hi_IN-rohan-medium"],
    "te": ["te_IN-maya-medium", "te_IN-padmavathi-medium", "te_IN-venkatesh-medium"],
    "ml": ["ml_IN-meera-medium", "ml_IN-arjun-medium"],
    "ur": ["ur_PK-fasih-medium", "ur_PK-aegis_female-medium"],
    "es": ["es_ES-davefx-medium", "es_ES-carlfm-medium", "es_MX-claude-high"],
    "fr": ["fr_FR-siwis-medium", "fr_FR-gilles-medium", "fr_FR-tom-medium"],
    "de": ["de_DE-thorsten-medium", "de_DE-kerstin-medium"],
    "it": ["it_IT-paola-medium", "it_IT-serena-medium"],
    "pt": ["pt_BR-faber-medium", "pt_BR-cadu-medium", "pt_BR-jeff-medium"],
    "nl": ["nl_NL-pim-medium", "nl_NL-ronnie-medium", "nl_NL-alex-medium"],
    "ru": ["ru_RU-irina-medium", "ru_RU-natasha-medium", "ru_RU-denis-medium"],
    "ko": ["ko_KR-kss-medium"],
    "zh": ["zh_CN-huayan-medium", "zh_CN-xiao_ya-medium", "zh_CN-chaowen-medium"],
    "tr": ["tr_TR-dfki-medium"],
    "pl": ["pl_PL-gosia-medium", "pl_PL-darkman-medium"],
    "uk": ["uk_UA-lada-medium", "uk_UA-ukrainian_tts-medium"],
    "bg": ["bg_BG-dimitar-medium"],
    "ca": ["ca_ES-upc_ona-medium"],
    "cs": ["cs_CZ-jirka-medium", "cs_CZ-kasandra-medium"],
    "da": ["da_DK-talesyntese-medium"],
    "el": ["el_GR-rapunzelina-medium", "el_GR-joy-medium"],
    "et": ["et_EE-news-medium"],
    "fi": ["fi_FI-harri-medium"],
    "hu": ["hu_HU-anna-medium", "hu_HU-berta-medium", "hu_HU-imre-medium"],
    "id": ["id_ID-news_tts-medium"],
    "lt": ["lt_LT-ingute-medium", "lt_LT-reginute1-medium"],
    "lv": ["lv_LV-aivars-medium"],
    "no": ["no_NO-talesyntese-medium", "no_NO-nvcc-medium"],
    "ro": ["ro_RO-mihai-medium"],
    "sk": ["sk_SK-lili-medium"],
    "sl": ["sl_SI-artur-medium"],
    "sv": ["sv_SE-lisa-medium", "sv_SE-alma-medium", "sv_SE-nst-medium"],
    "vi": ["vi_VN-vais1000-medium"],
}

# The languages of the app that Piper does not back up (Edge TTS does)
EDGE_ONLY_NOTE = "pa or hr ms tl (no Piper voice) and ta bn mr gu kn (only a blend of volunteer voices)"
