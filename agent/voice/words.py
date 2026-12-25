"""Small free checks on words: which language a script belongs to, is it only a "haan", and where a sentence ends."""

import re

NAMES = {
    "en-IN": "English",
    "hi-IN": "Hindi",
    "pa-IN": "Punjabi",
    "bn-IN": "Bengali",
    "gu-IN": "Gujarati",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "mr-IN": "Marathi",
    "or-IN": "Odia",
    "od-IN": "Odia",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "ur-IN": "Urdu, with its words written in Devanagari letters",
}
SCRIPTS = [
    ("\u0a00", "\u0a7f", "pa-IN"),
    ("\u0900", "\u097f", "hi-IN"),
    ("\u0980", "\u09ff", "bn-IN"),
    ("\u0a80", "\u0aff", "gu-IN"),
    ("\u0b00", "\u0b7f", "od-IN"),
    ("\u0b80", "\u0bff", "ta-IN"),
    ("\u0c00", "\u0c7f", "te-IN"),
    ("\u0c80", "\u0cff", "kn-IN"),
    ("\u0d00", "\u0d7f", "ml-IN"),
]
LISTENING = set(
    ["hmm", "hm", "mm", "mhm", "uh", "huh", "yeah", "yes", "ok", "okay", "right", "haan", "han", "haa", "ha", "haanji", "hanji", "ji", "accha", "acha", "achha", "theek", "thik", "hai", "sahi", "हाँ", "हां", "हा", "जी", "हम्म", "हूँ", "हूं", "अच्छा", "ठीक", "है", "सही", "ओके", "ਹਾਂ", "ਹਾਂਜੀ", "ਜੀ", "ਹੰਮ", "ਅੱਛਾ", "ਠੀਕ", "ਹੈ", "ਸਹੀ", "ਓਕੇ", "હા", "હાં", "হ্যাঁ", "হুম", "हो", "होय", "అవును", "ఆఁ", "சரி", "ஆமா", "ಹೌದು", "ಹ್ಞೂಂ", "അതെ", "ہاں", "جی"]
)
CLEAR_YES = set("yes yeah yep ok okay sure go send haan han haanji hanji bhej bhejo हाँ हां भेज भेजो ठीक ਹਾਂ ਹਾਂਜੀ ਭੇਜ ਭੇਜੋ હા હાં হ্যাঁ হুম होय అవును ஆமா ಹೌದು അതെ ہاں".split())
CLEAR_NO = set("no nope don't dont not cancel nahi nahin mat नहीं नही मत ਨਹੀਂ ਨਾ ਮਤ ના না नाही వద్దు வேண்டாம் ಬೇಡ വേണ്ട نہیں".split())
WITH_IT = set("it please do ahead ji the mail email message karo kar de do that send go जी दो करो दीजिए ਜੀ ਦਿਓ ਕਰੋ है ਹੈ भेज भेजो ਭੇਜ ਭੇਜੋ bhej bhejo".split())


def split_words(text: str) -> list[str]:
    return [word for word in re.split(r"[\s.,!?।…\"“”;:\-]+", text.lower().replace("’", "'")) if word]


def is_listening_noise(text: str) -> bool:
    words = split_words(text)
    return 0 < len(words) <= 3 and all(word in LISTENING for word in words)


def plain_answer(text: str) -> bool | None:
    """True or False only for a bare yes or no. Anything longer, like "yes but make it Tuesday", is None: that is a change."""
    words = set(split_words(text))
    if words & CLEAR_NO:
        return False if words <= CLEAR_NO | WITH_IT else None
    return True if words & CLEAR_YES and words <= CLEAR_YES | WITH_IT else None


def script_language(text: str) -> str | None:
    for first, last, code in SCRIPTS:
        if sum(first <= letter <= last for letter in text) > len(text) / 5:
            return code
    return None


def written_language(text: str, spoken: str) -> str:
    code = script_language(text) or "en-IN"
    return "mr-IN" if code == "hi-IN" and spoken == "mr-IN" else code


def clean(text: str) -> str:
    text = re.sub(r"[*_#`~|<>\[\]]|[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def cut_sentences(text: str) -> tuple[list[str], str]:
    sentences, start = [], 0
    for end in re.finditer(r"[.!?।]+[\"”']?\s+|\n+", text):
        piece = text[start : end.end()]
        if re.search(r"\b(?:Dr|Mr|Mrs|Ms|St|No|Rs)\.\s+$", piece):
            continue
        if sentence := clean(piece):
            sentences.append(sentence)
        start = end.end()
    return sentences, text[start:]
