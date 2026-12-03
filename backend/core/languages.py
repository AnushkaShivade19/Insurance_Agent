"""Single source of truth for every language the product offers.

The list is what Bhashini translates: the 22 scheduled languages of India and English (checked
against its live pipeline on 27 Nov 2026). Which of them can be heard or spoken depends on the
speech providers that are set up, so `speech.services` decides that, not this file.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str         # code used in the session, URLs and the LLM ("od", not ISO "or", for history)
    bcp47: str        # code used by the speech providers and the browser
    name: str         # English name, used in prompts
    native: str       # name shown to the user
    script: str       # how its text is written, to tell a language from what someone typed
    edge_voice: str = ""  # fallback voice, empty when that provider has none
    writes: bool = True   # the LLM writes it well. If not, it answers in English and Bhashini translates.
    rtl: bool = False     # written right to left


LANGUAGES = {
    lang.code: lang
    for lang in (
        Language("en", "en-IN", "English", "English", "Latn", "en-IN-NeerjaNeural"),
        Language("hi", "hi-IN", "Hindi", "हिन्दी", "Deva", "hi-IN-SwaraNeural"),
        Language("mr", "mr-IN", "Marathi", "मराठी", "Deva", "mr-IN-AarohiNeural"),
        Language("bn", "bn-IN", "Bengali", "বাংলা", "Beng", "bn-IN-TanishaaNeural"),
        Language("te", "te-IN", "Telugu", "తెలుగు", "Telu", "te-IN-ShrutiNeural"),
        Language("ta", "ta-IN", "Tamil", "தமிழ்", "Taml", "ta-IN-PallaviNeural"),
        Language("gu", "gu-IN", "Gujarati", "ગુજરાતી", "Gujr", "gu-IN-DhwaniNeural"),
        Language("ur", "ur-IN", "Urdu", "اردو", "Arab", "ur-IN-GulNeural", rtl=True),
        Language("kn", "kn-IN", "Kannada", "ಕನ್ನಡ", "Knda", "kn-IN-SapnaNeural"),
        Language("od", "od-IN", "Odia", "ଓଡ଼ିଆ", "Orya"),
        Language("ml", "ml-IN", "Malayalam", "മലയാളം", "Mlym", "ml-IN-SobhanaNeural"),
        Language("pa", "pa-IN", "Punjabi", "ਪੰਜਾਬੀ", "Guru"),
        Language("as", "as-IN", "Assamese", "অসমীয়া", "Beng", writes=False),
        Language("mai", "mai-IN", "Maithili", "मैथिली", "Deva", writes=False),
        Language("sat", "sat-IN", "Santali", "ᱥᱟᱱᱛᱟᱲᱤ", "Olck", writes=False),
        Language("ks", "ks-IN", "Kashmiri", "کٲشُر", "Arab", writes=False, rtl=True),
        Language("ne", "ne-IN", "Nepali", "नेपाली", "Deva", "ne-NP-HemkalaNeural"),
        Language("gom", "kok-IN", "Konkani", "कोंकणी", "Deva", writes=False),
        Language("sd", "sd-IN", "Sindhi", "سنڌي", "Arab", writes=False, rtl=True),
        Language("doi", "doi-IN", "Dogri", "डोगरी", "Deva", writes=False),
        Language("mni", "mni-IN", "Manipuri", "ꯃꯤꯇꯩꯂꯣꯟ", "Mtei", writes=False),
        Language("brx", "brx-IN", "Bodo", "बड़ो", "Deva", writes=False),
        Language("sa", "sa-IN", "Sanskrit", "संस्कृतम्", "Deva", writes=False),
    )
}
DEFAULT_LANGUAGE = "en"
_ALIASES = {"or": "od", "kok": "gom"}


def normalize(code):
    """Accept 'hi', 'hi-IN', 'HI' or None and return a supported code."""
    short = (code or "").split("-")[0].lower()
    short = _ALIASES.get(short, short)
    return short if short in LANGUAGES else DEFAULT_LANGUAGE


def is_supported(code):
    return _ALIASES.get(code, code) in LANGUAGES


# Unicode blocks of 128 letters for each script. Arabic takes two.
_BLOCKS = {
    0x0900: "Deva", 0x0980: "Beng", 0x0A00: "Guru", 0x0A80: "Gujr", 0x0B00: "Orya", 0x0B80: "Taml",
    0x0C00: "Telu", 0x0C80: "Knda", 0x0D00: "Mlym", 0x0600: "Arab", 0x0680: "Arab",
    0x1C00: "Olck", 0xAB80: "Mtei",
}
# The language someone most likely means when they write in a script and have chosen none of its languages.
_SCRIPT_DEFAULT = {"Deva": "hi", "Beng": "bn", "Guru": "pa", "Gujr": "gu", "Orya": "od", "Taml": "ta", "Telu": "te",
                   "Knda": "kn", "Mlym": "ml", "Arab": "ur", "Olck": "sat", "Mtei": "mni"}
_MARATHI = set("आहे आहेत आहेस नाही नाहीत झाला झाली झाले झालं माझा माझी माझे माझ्या मला आम्ही आम्हाला तुम्ही तुमचा तुमची तुमचे तुमच्या "
               "काय कसे कसा कशी किती कधी कुठे मग हवा हवी हवे पाहिजे करायचा करायची करायचे मिळेल म्हणजे आणि साठी चे ची चा च्या होता होती होते काल".split())
_HINDI = set("है हैं हूँ हूं था थी थे मेरा मेरी मेरे मुझे मैं हम हमें आप आपका आपकी क्या कैसे कितना कितनी कब कहाँ कहां चाहिए करना मिलेगा और "
             "के की का को से में हुआ हुई हुए गया गई गए कल नहीं".split())


def script_of(text):
    """The script most of the letters are in. Marks such as "।" and digits do not count, so an English
    sentence that a speech service ended with a Devanagari full stop is still English."""
    counts = {}
    for letter in text:
        if not letter.isalpha() and not ("ऀ" <= letter <= "෿"):  # Indic vowel signs are not "alpha"
            continue
        if letter in "।॥":  # the Devanagari full stops
            continue
        script = "Latn" if ord(letter) < 0x250 else _BLOCKS.get(ord(letter) & ~0x7F)
        if script:
            counts[script] = counts.get(script, 0) + 1
    latin = counts.pop("Latn", 0)
    # A policy number or plan name in Latin letters does not make a Hindi sentence English.
    if not counts or sum(counts.values()) < 0.25 * (latin + sum(counts.values())):
        return "Latn"
    return max(counts, key=counts.get)


def detect(text):
    """The language of a text from its script, or "" when the script does not settle it.

    Hindi and Marathi share a script, and language models mix them up, so common words decide.
    """
    script = script_of(text)
    if script == "Latn":
        return ""
    if script != "Deva":
        return _SCRIPT_DEFAULT[script]
    words = set(re.findall(r"[ऀ-ॣ]+", text))
    marathi = len(words & _MARATHI) + len([w for w in words if w.endswith(("च्या", "ांचे", "ामुळे", "ासाठी", "ळे"))])
    hindi = len(words & _HINDI)
    return "mr" if marathi > hindi else "hi" if hindi > marathi else ""


def language_of(text, chosen):
    """What someone wrote in, given the language they chose. A choice wins whenever its script fits."""
    script = script_of(text)
    if script == "Latn":
        return ""
    current = LANGUAGES.get(chosen)
    guess = detect(text)
    if current and current.script == script:
        return guess if chosen in ("hi", "mr") and guess else chosen
    return guess or _SCRIPT_DEFAULT.get(script, "")


def from_model(value):
    """A model may answer "mr", "mr-IN" or "Marathi"."""
    value = (value or "").strip().lower()
    for language in LANGUAGES.values():
        if _ALIASES.get(value.split("-")[0], value.split("-")[0]) == language.code or value == language.name.lower():
            return language.code
    return ""


def get(code):
    return LANGUAGES[normalize(code)]
