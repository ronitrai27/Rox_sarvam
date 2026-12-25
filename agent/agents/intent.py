"""Does the user want something done right now? Sarvam Prism answers in about 0.2 s, before ROX writes her reply.

Asked in Punjabi or Hindi, her own model often talks about the work instead of starting it. If Prism is sure, she has to use a job
tool. If Prism is slow or down, she decides alone, as before.
"""

import asyncio
import logging
import os

import httpx
from langchain_core.messages import AnyMessage, HumanMessage

log = logging.getLogger("intent")
URL = "https://api.sarvam.ai/v2/systemone"
LONGEST_WAIT_S = 0.6
SURE = 0.7
LAST_WORDS = 4
QUESTION = {
    "type": "noul",
    "instructions": "Does the user's last message need the assistant to do something with a connected tool now?",
    "criteria": {
        "true": "The user asks to check, find, read, write, send, book, change or stop something, or agrees when the assistant offered "
        "to do it, and a connected tool can do it. Also when details are missing. Also a question about facts in the world today, such as "
        "news, films, jobs, prices or companies",
        "false": "Small talk, feelings, advice, a story, a question about the assistant itself, a question about a job in the list or its "
        "result, or work that only a tool that is not connected can do",
    },
}


class Intent:
    def __init__(self) -> None:
        keep_open = httpx.Limits(keepalive_expiry=300)
        self.http = httpx.AsyncClient(headers={"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")}, timeout=5, limits=keep_open)

    async def warm(self) -> None:
        await self.wants_work([HumanMessage("Hello")], {}, [], "")

    async def wants_work(self, messages: list[AnyMessage], apps: dict[str, str], missing: list[str], board: str) -> bool:
        try:
            async with asyncio.timeout(LONGEST_WAIT_S):
                return await self.chance(messages, apps, missing, board) >= SURE
        except (TimeoutError, httpx.HTTPError, KeyError, ValueError) as error:
            log.warning("no intent check: %s", type(error).__name__)
            return False

    async def chance(self, messages: list[AnyMessage], apps: dict[str, str], missing: list[str], board: str) -> float:
        *before, last = messages[-LAST_WORDS:]
        state = {
            "connected_tools": list(apps.values()),
            "not_connected": missing,
            "jobs": board[:3000],
            "before": [f"{'user' if isinstance(message, HumanMessage) else 'assistant'}: {message.text}" for message in before],
            "last_message_of_the_user": last.text,
        }
        answer = await self.http.post(URL, json={"model": "sarvam-prism", "state": state, "questions": {"work": QUESTION}})
        return answer.raise_for_status().json()["answers"]["work"]["noul"]

    async def close(self) -> None:
        await self.http.aclose()
