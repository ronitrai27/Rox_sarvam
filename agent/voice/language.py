"""Which language was just spoken? Sarvam Prism answers in about 0.1 s, also when the words arrive in the wrong letters.

"Tuhanu pata nahi" is Punjabi in Latin letters, and Punjabi sometimes arrives in Hindi letters. Scripts that belong to one
language need no question. If Prism is slow or down, the language of the talk so far stays.
"""

import asyncio
import logging

import httpx

from voice.words import NAMES, script_language, split_words

log = logging.getLogger("language")
URL = "https://api.sarvam.ai/v2/systemone"
LONGEST_WAIT_S = 0.4
QUESTION = "Which language is this spoken in? It may be written in the wrong letters."
HINDI_LETTERS = ["hi-IN", "pa-IN", "mr-IN"]
LANGUAGE = {code: name.split(",")[0] for code, name in NAMES.items() if code != "or-IN"}
CHOICES = list(LANGUAGE)


class LanguageCheck:
    def __init__(self, api_key: str) -> None:
        keep_open = httpx.Limits(keepalive_expiry=300)
        self.http = httpx.AsyncClient(headers={"api-subscription-key": api_key}, timeout=5, limits=keep_open)

    async def warm(self) -> None:
        try:
            await self._ask("Hello", CHOICES)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            log.warning("no language check: %s", type(error).__name__)

    async def find(self, text: str, so_far: str | None) -> str:
        script = script_language(text)
        if script and script != "hi-IN":
            return script
        if so_far and len(split_words(text)) <= 2:
            return so_far
        try:
            async with asyncio.timeout(LONGEST_WAIT_S):
                return await self._ask(text, HINDI_LETTERS if script else CHOICES)
        except (TimeoutError, httpx.HTTPError, KeyError, ValueError) as error:
            log.warning("no language check: %s", type(error).__name__)
            return script or so_far or "en-IN"

    async def _ask(self, text: str, choices: list[str]) -> str:
        question = {"type": "choice", "instructions": QUESTION, "criteria": {code: LANGUAGE[code] for code in choices}}
        answer = await self.http.post(URL, json={"model": "sarvam-prism", "state": text, "questions": {"language": question}})
        answer.raise_for_status()
        return answer.json()["answers"]["language"]["choice"]

    async def close(self) -> None:
        await self.http.aclose()
