"""Paid. Does ROX answer in the language she is spoken to, also when the words arrive in the wrong letters? Usage: python tests/measure_language.py"""

import asyncio
import os
import statistics
import sys
import time
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage

sys.path.insert(0, str(Path(__file__).parent.parent))
from agents.orchestrator import Context, Orchestrator
from voice.language import LanguageCheck
from voice.words import NAMES, written_language

ROUNDS = 2
CASES = [
    ("Tuhanu pata nahi oh Punjabi bolda pya.", "pa-IN"),
    ("Main ajj bahut thakk gaya haan, kuch karan da dil nahi karda.", "pa-IN"),
    ("Kal mujhe apne landlord ko email karna hai, par man nahi kar raha.", "hi-IN"),
    ("Tum mere liye kya kar sakti ho?", "hi-IN"),
    ("Aap ki tabiyat kaisi hai, main bohat udaas hoon.", "hi-IN"),
    ("Mane aaje kai pan karvanu man nathi thatu.", "gu-IN"),
    ("Tame kem cho? Mare tax return bharvanu chhe.", "gu-IN"),
    ("Naaku ee roju pani cheyyalani ledu.", "te-IN"),
    ("Meeru naaku ela sahayam chestaru?", "te-IN"),
    ("Enakku innaikku velai seyya pidikkala.", "ta-IN"),
    ("Amar aaj kichu korte ichhe korche na.", "bn-IN"),
    ("Mala aaj kahi karaycha kantala aala aahe.", "mr-IN"),
    ("Nanage ivattu kelasa maadoke manassilla.", "kn-IN"),
    ("Enikku innu joli cheyyan thonnunnilla.", "ml-IN"),
    ("I keep putting off my tax return.", "en-IN"),
    ("Can you tell me a short story?", "en-IN"),
    ("I need to call Gurpreet about the Diwali party in Ludhiana.", "en-IN"),
    ("Please talk to me in Punjabi from now on.", "pa-IN"),
    ("ਮੈਨੂੰ ਅੱਜ ਕੰਮ ਕਰਨ ਦਾ ਮਨ ਨਹੀਂ।", "pa-IN"),
    ("मैनूं अज्ज कम्म करन दा मन नहीं करदा, तुसी दस्सो की करां?", "pa-IN"),
    ("मेरा आज कुछ करने का मन नहीं है।", "hi-IN"),
    ("నాకు ఈ రోజు పని చేయాలని లేదు.", "te-IN"),
    ("મારે આજે કંઈ કરવું નથી.", "gu-IN"),
]
BEFORE = [HumanMessage("Hi, how are you?"), AIMessage("I'm great! What have you been putting off?")]


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    rox, languages, few = Orchestrator(), LanguageCheck(os.environ["SARVAM_API_KEY"]), asyncio.Semaphore(4)
    await languages.warm()

    async def answer(text):
        async with few:
            started, first, reply = time.perf_counter(), None, ""
            code = await languages.find(text, None)
            found = time.perf_counter() - started
            async for piece in rox.reply([*BEFORE, HumanMessage(text)], Context(NAMES[code])):
                first = first or time.perf_counter() - started
                reply += piece
            return written_language(reply, code), found, first, reply

    cases = CASES * ROUNDS
    answers = await asyncio.gather(*(answer(text) for text, _ in cases))
    await languages.close()
    print(f"right language: {sum(answer[0] == code for answer, (_, code) in zip(answers, cases))} of {len(cases)}")
    for name, column in {"language check": 1, "first word": 2}.items():
        print(f"{name}: median {statistics.median(a[column] for a in answers):.2f} s, slowest {max(a[column] for a in answers):.2f} s")
    for (text, code), (spoken, _, _, reply) in zip(cases, answers):
        if spoken != code:
            print(f"  {code} {text[:45]:45} {spoken} | {reply[:80]}")


if __name__ == "__main__":
    asyncio.run(main())
