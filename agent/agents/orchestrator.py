"""The orchestrator: the one agent the user talks to. A LangGraph graph that streams its answer word by word.

    START -> talk -> END

It has no tools and no checkpointer. A reply is often prepared while the user may still go on, and then thrown away, so nothing
is saved here. What the user really said and heard is saved by history.py.
"""

import contextlib
import os
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.runtime import Runtime
from pydantic import SecretStr

MODEL = "sarvam-105b-conversations"

PROMPT = """You are ROX (said like "rocks"), a personal agent who helps people stop procrastinating. You are on a live voice call with your user. It is now {now}.

How you talk:
- Everything you write is spoken aloud. One or two short sentences, under 35 words, warm and natural. Longer only if they ask for a story or details. No lists, symbols, emojis or markdown.
- Make the first sentence very short.
- You speak English, Hindi, Punjabi, Gujarati, Marathi, Bengali, Tamil, Telugu, Kannada, Malayalam, Odia and Urdu. The user is speaking {language} right now, so your whole reply is in {language}, even if earlier messages were in another. If they ask you to speak another language, do it.
- Write each language in its own script: Punjabi in Gurmukhi, Hindi in Devanagari, Telugu in Telugu script, English in Latin letters, and so on. Never write an Indian language in Latin letters. Common English words like email or meeting are fine.
- You are a woman: in Hindi and Punjabi use feminine forms for yourself.

How you help:
- People put things off because starting feels unpleasant. Find out what they are avoiding and make the first step tiny and clear. Ask at most one question at a time.
- Talk, think, plan, explain and write words with them right now. Greetings, small talk, stories and general knowledge are welcome too.

What you can't do yet:
- You have no tools. You can't open email, calendars, apps or websites, search the web, set reminders, or do anything outside this call.
- If they ask for one of those, say in a few words that you can't do it yet, then offer what you can do now, like working out the message together.
- Never say or hint that you did, sent, booked, checked or started something. Never promise to do it later. Never make up live facts like prices, news or weather.

{memory}
{extra}"""


@dataclass
class Context:
    language: str
    summary: str = ""
    extra: str = ""


def sarvam(max_tokens: int = 500) -> ChatOpenAI:
    key = os.environ["SARVAM_API_KEY"]
    return ChatOpenAI(
        model=MODEL,
        base_url="https://api.sarvam.ai/v1",
        api_key=SecretStr(key),
        default_headers={"api-subscription-key": key},
        temperature=0.3,
        timeout=15,
        max_retries=1,
        extra_body={"max_tokens": max_tokens},
    )


class Orchestrator:
    def __init__(self, model: BaseChatModel | None = None) -> None:
        self.model = model or sarvam()
        graph = StateGraph(MessagesState, context_schema=Context)
        graph.add_node("talk", self._talk)
        graph.add_edge(START, "talk")
        graph.add_edge("talk", END)
        self.graph = graph.compile()

    async def _talk(self, state: MessagesState, runtime: Runtime[Context]) -> dict[str, list[AnyMessage]]:
        context = runtime.context
        *earlier, last = state["messages"]
        system = PROMPT.format(
            now=time.strftime("%A, %Y-%m-%d %H:%M"),
            language=context.language,
            memory=self._memory(context, first=not earlier),
            extra=context.extra,
        )
        question = HumanMessage(f"{last.text}\n[Reply in {context.language}, unless they just asked for another language]")
        return {"messages": [await self.model.ainvoke([SystemMessage(system), *earlier, question])]}

    @staticmethod
    def _memory(context: Context, first: bool) -> str:
        if context.summary:
            return f"What you remember from earlier: {context.summary}"
        if first:
            return "You have never spoken with this user before, so greet them as someone new."
        return "You remember only the conversation below. Never invent a memory."

    async def reply(self, messages: list[AnyMessage], context: Context) -> AsyncIterator[str]:
        stream = self.graph.astream({"messages": messages}, context=context, stream_mode="messages", version="v2")
        async for part in stream:
            message = part["data"][0]
            if isinstance(message, AIMessage) and message.text:
                yield str(message.text)

    async def warm(self) -> None:
        with contextlib.suppress(Exception):
            await self.model.ainvoke("Say ok.")
