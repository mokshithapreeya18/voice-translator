"""Which language a whole sentence is in, when a recogniser's single guess cannot be trusted (update JJ).

The problem: close languages share many words and sounds. Spanish, Portuguese, Italian and Catalan; Indonesian and Malay; Czech and Slovak; Norwegian, Danish and
Swedish; Russian, Ukrainian and Bulgarian; Croatian and Slovenian; Hindi and Marathi; and Hindi, Telugu or Tamil written in Latin letters, which look like English.
A recogniser that hears a few shared words can name the neighbour, and everything after that (the translation, the voice) is wrong.

The rule here: never decide from a word or two. Every word of the sentence is looked at. Each close language has a list of everyday words and letters that belong
to it and NOT to its neighbours (a word shared by two neighbours counts for neither). The recogniser's own answer, the two languages of the call and the language
this person used a moment ago are weights, not facts: a sentence full of one neighbour's own words outweighs them, a sentence without any such words leaves them in charge.
`decide` says which language, and whether it is sure; when it is not sure the caller listens again to the same audio, once per candidate (see bot.py)."""
import re
from dataclasses import dataclass, field

from languages import candidates, script_of

_W = lambda s: frozenset(s.split())  # noqa: E731

# Words that belong to ONE language of a close group (shared words are left out on purpose).
MARKERS: dict[str, frozenset] = {
    "es": _W("el los las una está están pero muy también cuando yo usted ustedes gracias qué dónde cómo tengo quiero puedo hay mañana bueno entonces ahora con del al estoy somos soy eres tiene tienen señor cuánto vamos ahí allí vale mucho nada nosotros"),
    "pt": _W("não você vocês uma estão mas muito também quando eu obrigado obrigada olá onde tenho quero posso tem amanhã bom então agora com estou somos sou são ele ela senhor porque pra aqui isso isto né ainda já nós fazer"),
    "it": _W("il gli lo è sono siamo perché non molto anche quando io lei voi ciao grazie prego dove come ho vorrei posso ha domani buono allora adesso con del della dei delle sto sei hanno signore andiamo ma qui questo questa già ancora"),
    "ca": _W("amb això però molt també quan jo vostè gràcies on com tinc vull puc demà bé doncs ara els les estic som sóc és són senyor anem perquè aquí aquest encara"),
    "fr": _W("le la les un une des est sont je tu il elle nous vous ils pas très aussi quand bonjour merci où comment j'ai veux peux demain bon alors maintenant avec du et suis êtes monsieur allons parce ici ce cette oui déjà encore"),
    "id": _W("nggak enggak gak banget aja sih dong kok deh bisa besok mau kamu sama tapi lagi aku udah nih dulu gimana kenapa jangan harus cuma masih sekali"),
    "ms": _W("tak dah boleh esok nak awak jom kenapa macam kot pun sangat tetapi mengapa bagaimana lah saja sahaja kita belum hendak mahu bukan"),
    "cs": _W("je jsou ale velmi také když já děkuji prosím kde jak mám chci můžu zítra teď ano nebo že který tady jsem jsi jsme pane pojďme protože už ještě"),
    "sk": _W("sú veľmi tiež keď ďakujem ako chcem môžem zajtra teraz áno alebo ktorý tu som sme pán poďme pretože ešte"),
    "no": _W("ikke av hva takk hei nei veldig også når fordi nå bra hvordan jeg hvor"),
    "da": _W("af hvad tak hej nej meget hvornår nu godt hvordan jeg ikke hvor"),
    "sv": _W("jag inte är och vad tack hej mycket också när eftersom nu bra var hur"),
    "ru": _W("и в не что это как я вы мы он она да нет спасибо привет пожалуйста где когда почему хорошо сейчас завтра очень тоже есть был была"),
    "uk": _W("і й що це як ви ми він вона так ні дякую привіт будь ласка де коли чому добре зараз дуже теж є був була"),
    "bg": _W("че това аз вие ние той тя благодаря здравей моля къде кога защо добре сега утре много също има беше са съм този"),
    "hr": _W("što gdje bok sada sutra vrlo također mogu želim tko kada zašto sam smo i"),
    "sl": _W("kaj kje živjo zdaj jutri zelo tudi lahko kdo kdaj zakaj sem in"),
    "hi": _W("है हैं नहीं क्या मैं आप हम था थी थे करता करती मेरा मेरी और में के लिए कुछ लेकिन तुम वह यह कहाँ कब क्यों बहुत अभी कल रहा रही चाहिए"),
    "mr": _W("आहे आहेत नाही काय मी तुम्ही आम्ही होते होता करतो करते माझं माझा माझी आणि मध्ये साठी काही पण तू तो ही हे कुठे केव्हा का खूप आत्ता उद्या पाहिजे"),
    "en": _W("the is are and to of in that it you i for with this have not was be what do can will my your me we they on at from but so if or how when where please thank thanks hello yes no okay"),
}

# Hindi / Telugu / Tamil written in Latin letters look like English to a recogniser. These are words English does not have.
ROMAN: dict[str, frozenset] = {
    "hi": _W("hai hain mera meri mere naam aap aapka aapko kya nahi nahin hum main mai tum mujhe tumhe ko ke ki ka se mein hoon hu aur ek bahut accha acha namaste dhanyavaad shukriya kaise kaisa kaun kahan kyun abhi bilkul sab sabhi thoda bohot chahiye karna karo raha rahi tha thi toh bhi yeh woh jaana paani kal aaj ghar kaam"),
    "te": _W("nenu meeru mee naaku ela unnaru unnanu ledu enti cheppandi emi bagunnanu chala kaadu undi avunu nuvvu ikkada akkada ekkada eppudu enduku namaskaram dhanyavadalu randi vellanu vachanu"),
    "ta": _W("naan nee neenga enna illai irukku irukken vanakkam romba sollu epdi eppadi inge enge eppo yen nandri vaanga poren"),
}

# Letters that point at one language of a group (counted as two words).
LETTERS = {"es": "ñ¿¡", "pt": "ãõ", "ca": "·", "cs": "řěů", "sk": "ľĺŕôä", "uk": "іїєґ", "ru": "ыэё", "bg": "ъ", "hr": "đ", "sl": "", "sv": "åä", "da": "æø", "no": "æø"}

GROUPS = [("es", "pt", "it", "ca"), ("id", "ms"), ("cs", "sk"), ("no", "da", "sv"), ("ru", "uk", "bg"), ("hr", "sl"), ("hi", "mr")]
_GROUP_OF = {c: g for g in GROUPS for c in g}

_PUNCT = " \t\r\n.,;:!?¿¡\"“”()[]{}…—-–/\\|«»"


def words_of(text: str) -> list[str]:
    return [w for w in (t.strip(_PUNCT).lower() for t in text.replace("’", "'").split()) if w]


def siblings(code: str | None) -> tuple:
    """The close languages this one is mixed up with (itself included); just itself when it has none."""
    return _GROUP_OF.get(code, (code,) if code else ())


# Everyday Telugu, Hindi and Tamil words in Latin letters that a recogniser writes when it wrongly thinks the speech is English (update KA).
ROMAN["te"] = ROMAN["te"] | _W("em chey cheyyi chesthunnavu chestunnavu chesthunnaru nuvvem nuvvu baagunnava baagunnaava baagunnara bagunnava baagunnaanu ela unnavu unnaru unnara enti ento ayindi ayyindi vachanu vastunna velthunna ekkadiki evaru cheppu cheppandi ippudu appudu inka kani mari amma nanna")
ROMAN["ta"] = ROMAN["ta"] | _W("pesuraangala pesuraanga pesunga saapta saapdu paarunga sollunga nalla iruken irukeengala enga")


COMMON_EN = _W("a about after again all also am an and any are as at back bad be because been before but by can could day did do does done down for from get give go going good great had has have he hello her here hi him his how i if in into is it its just know last let like little look make many me more morning most much my name need never new next nice no not now of off ok okay on one only or other our out over please right said say see she should so some sorry sure take tell thank thanks that the their them then there these they thing think this time to today tomorrow tonight too two up us very want was way we well were what when where which who why will with would yes yesterday you your afternoon evening night welcome bye goodbye excuse help late early open close stop start wait bring call come eat drink buy pay cost price ticket bus train flight hotel room water food tea coffee phone number money home work office school doctor hospital police station airport taxi road city market shop meeting table people person man woman boy girl mother father sister brother friend family three four five six seven eight nine ten hundred thousand first second third long short big small hot cold fast slow easy hard happy sad tired hungry busy ready free again still always maybe something nothing everything someone anyone really actually already both each every few same another than while during between under around through without within against along")


def looks_unenglish(text: str) -> bool:
    """Latin letters and not one everyday English word: probably Hindi, Telugu or Tamil written in Latin letters by a recogniser that thought it heard English."""
    words = words_of(text)
    return script_of(text) == "latin" and bool(words) and not any(w in COMMON_EN or w in MARKERS.get("en", ()) or w.isdigit() for w in words)


def hits(text: str, code: str, roman: bool = False) -> int:
    """How many words of the sentence (every occurrence) belong to this language, and not to its neighbours; its own letters count double."""
    table = ROMAN.get(code) if roman else MARKERS.get(code)
    if not table:
        return 0
    n = sum(1 for w in words_of(text) if w in table)
    if not roman:
        letters = LETTERS.get(code, "")
        n += 2 * sum(1 for ch in text.lower() if ch in letters)
    return n


@dataclass
class Verdict:
    code: str | None  # the language the sentence is judged to be in (the recogniser's own answer when nothing says otherwise)
    sure: bool  # False = the sentence does not settle it: listen again, once per candidate in `ranked`
    ranked: list = field(default_factory=list)  # [(code, weight)] best first, the candidates worth listening again for
    why: str = ""


def _recent_weight(recent, code):
    return 0.5 if recent and recent.count(code) >= max(1, len(recent) // 2) else 0.0


def decide(label: str | None, text: str, pair=(), recent=None) -> Verdict:
    """The language of `text`, given what the recogniser said (`label`), the two languages of the call (`pair`) and the languages of this person's last sentences (`recent`)."""
    pair = tuple(c for c in (pair or ()) if c)
    words = words_of(text)
    if not label or not words:
        return Verdict(label, True, [], "nothing to judge")
    script = script_of(text)
    roman_ok = script in (None, "latin")
    cands = list(dict.fromkeys([label, *siblings(label), *[c for c in pair if c in siblings(label)]]))
    if roman_ok and (label == "en" or label in ROMAN):
        cands = list(dict.fromkeys(cands + [c for c in pair if c in ROMAN or c == "en"]))  # English, or Hindi/Telugu/Tamil in Latin letters
    if script not in (None, "latin"):
        allowed = set(candidates(script))
        cands = [c for c in cands if c in allowed] or [label]
    weights = {}
    for c in cands:
        h = hits(text, c, roman=(script == "latin" and c in ROMAN))  # Hindi, Telugu or Tamil in Latin letters: their roman word lists; otherwise the language's own words
        w = float(h) + (0.75 if c == label else 0.0) + (0.5 if c in pair else 0.0) + _recent_weight(recent, c)
        weights[c] = (h, w)
    ranked = sorted(weights.items(), key=lambda kv: (-kv[1][1], kv[0] != label))
    best, (bh, bw) = ranked[0]
    out = [(c, round(v[1], 2)) for c, v in ranked]
    if len(ranked) == 1:
        return Verdict(label, True, out, "no close language")
    second_w = ranked[1][1][1]
    lh = weights[label][0]
    short = len(words) <= 3
    if best != label:
        enough = (bh - lh >= 2 and bh >= 2) or (short and bh >= 1 and lh == 0 and bh * 2 >= len(words))
        if enough:
            return Verdict(best, True, out, f"{bh} words of {best}, {lh} of {label}")
        return Verdict(label, False, out, "a neighbour is nearly as likely")
    sure = (bw - second_w >= 1.25) or (bh >= 2 and ranked[1][1][0] == 0)
    return Verdict(label, sure, out, "the label holds" if sure else "close call")


def _exclusive() -> None:
    """A word that two neighbours both have tells nothing: take it out of both lists."""
    for group in GROUPS:
        seen: dict[str, int] = {}
        for c in group:
            for w in MARKERS.get(c, ()):
                seen[w] = seen.get(w, 0) + 1
        for c in group:
            MARKERS[c] = frozenset(w for w in MARKERS.get(c, ()) if seen[w] == 1)


_exclusive()
