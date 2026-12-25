"""Small free checks on words: which language is spoken, is it only a "haan", and where a sentence ends."""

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
    "ur-IN": "Hindi",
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
    ["hmm", "hm", "mm", "mhm", "uh", "huh", "yeah", "yes", "ok", "okay", "right", "haan", "han", "haa", "ha", "haanji", "hanji", "ji", "accha", "acha", "achha", "theek", "thik", "hai", "sahi", "हाँ", "हां", "हा", "जी", "हम्म", "हूँ", "हूं", "अच्छा", "ठीक", "है", "सही", "ओके", "ਹਾਂ", "ਹਾਂਜੀ", "ਜੀ", "ਹੰਮ", "ਅੱਛਾ", "ਠੀਕ", "ਹੈ", "ਸਹੀ", "ਓਕੇ"]
)
PUNJABI = set(
    ["ajj", "nu", "di", "da", "diyan", "vich", "vichon", "tusi", "tussi", "tuhada", "tuhanu", "tenu", "mainu", "menu", "kiddan", "kidda", "kiven", "haanji", "hanji", "tera", "teri", "haal", "kithe", "dasso", "dass", "karde", "kardi", "rahi", "hain", "hor", "te", "kujh", "changa", "changi", "sat", "sri", "akal", "ohna", "ehna", "naal", "layi", "hunn"]
)
HINDI = set(
    ["aaj", "kal", "kya", "kyun", "kaise", "kaisi", "kaisa", "hai", "hain", "ho", "hoon", "hun", "mera", "meri", "mere", "mujhe", "tum", "tumhara", "tumhari", "aap", "aapka", "aapki", "kaun", "kaunsa", "sa", "sabse", "karo", "karna", "kar", "raha", "rahi", "nahi", "nahin", "haan", "ki", "ka", "ke", "ko", "se", "mein", "aur", "batao", "dekho", "bhejo", "do", "abhi", "kab", "kahan", "kitne", "kitna", "wala", "wale", "chahiye", "yaar"]
)


def split_words(text: str) -> list[str]:
    return [word for word in re.split(r"[\s.,!?।…\"“”;:\-]+", text.lower().replace("’", "'")) if word]


def is_listening_noise(text: str) -> bool:
    words = split_words(text)
    return 0 < len(words) <= 3 and all(word in LISTENING for word in words)


def spoken_language(text: str, code: str) -> str:
    if code != "en-IN":
        return code
    words = split_words(text)
    punjabi = sum(word in PUNJABI for word in words)
    hindi = sum(word in HINDI for word in words)
    if not punjabi + hindi or (punjabi + hindi) * 3 < len(words):
        return code
    return "pa-IN" if punjabi else "hi-IN"


def written_language(text: str, spoken: str) -> str:
    for first, last, code in SCRIPTS:
        if sum(first <= letter <= last for letter in text) > len(text) / 5:
            return "mr-IN" if code == "hi-IN" and spoken == "mr-IN" else code
    return "en-IN"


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
