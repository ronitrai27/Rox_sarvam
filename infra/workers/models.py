"""Asks GPT-6 Luna. If she is slow, down or over her limit, Sarvam 105B answers instead, and the step says why."""

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any

import openai
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_openai import ChatOpenAI

LUNA, SARVAM = "gpt-6-luna", "sarvam-105b-conversations"
REST_S = 300
QUEUE = InMemoryRateLimiter(requests_per_second=0.7, max_bucket_size=5)
resting: dict[str, tuple[float, str]] = {}


@dataclass
class Answer:
    message: AIMessage
    model: str
    ms: int
    switched: str = ""


@cache
def model(name: str, longest: int = 1500) -> ChatOpenAI:
    if name == LUNA:
        return ChatOpenAI(model=LUNA, timeout=45, max_retries=0)
    key = os.environ["SARVAM_API_KEY"]
    return ChatOpenAI(
        model=SARVAM,
        base_url="https://api.sarvam.ai/v1",
        api_key=key,
        default_headers={"api-subscription-key": key},
        temperature=0.2,
        timeout=40 if longest <= 1500 else 90,
        max_retries=1,
        extra_body={"max_tokens": longest},
        rate_limiter=QUEUE,
    )


def luna_is_awake() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY")) and time.monotonic() > resting.get(LUNA, (0.0, ""))[0]


async def ask(prompt: Callable[[bool], list[AnyMessage]], tools: list[dict[str, Any]], picture: str | None = None) -> Answer:
    switched = resting.get(LUNA, (0.0, ""))[1]
    if not os.environ.get("OPENAI_API_KEY"):
        switched = "GPT-6 Luna has no key"
    elif luna_is_awake():
        try:
            return await answer(LUNA, [*prompt(bool(picture)), *screenshot(picture)], tools)
        except openai.BadRequestError:
            raise
        except openai.OpenAIError as error:
            switched = f"GPT-6 Luna could not answer: {why(error)}"
            if isinstance(error, openai.RateLimitError | openai.AuthenticationError | openai.PermissionDeniedError):
                resting[LUNA] = (time.monotonic() + REST_S, switched)
    result = await answer(SARVAM, prompt(False), tools)
    result.switched = switched
    return result


def screenshot(picture: str | None) -> list[HumanMessage]:
    if not picture:
        return []
    image = {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{picture}"}}
    return [HumanMessage([{"type": "text", "text": "The screen of your computer right now:"}, image])]


async def answer(name: str, messages: list[AnyMessage], tools: list[dict[str, Any]]) -> Answer:
    began = time.perf_counter()
    message = await model(name).bind_tools(tools).ainvoke(messages)
    return Answer(message, name, round((time.perf_counter() - began) * 1000))


def why(error: Exception) -> str:
    if isinstance(error, openai.RateLimitError):
        return "the limit of its key is reached"
    if isinstance(error, openai.APITimeoutError):
        return "the model took too long"
    if isinstance(error, openai.APIStatusError):
        return f"the model answered with code {error.status_code}"
    return "the model could not be reached"
