"""The main agent: a small LangGraph graph on a fast model. It talks and hands off work. It never waits for a slow tool.

        START -> talk -> (tool call?) -> hand_off -> END, or back to talk once if nothing was said yet

hand_off waits at the gate. While the user might still be speaking we already prepare a reply; its words can be thrown away,
but a started job can't. So jobs start only when the turn is really over.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

from langchain.tools import tool
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.runtime import Runtime
from pydantic import SecretStr

from background import Desk

MODEL = "sarvam-105b-conversations"
PROMPT = """You are ROX (said like "rocks"), the personal assistant of a startup founder. You are on a live voice call with them. It is now {now}.

How you talk:
- Everything you write is spoken aloud. One or two short sentences, under 35 words, warm and natural, longer only if they ask for a story or details. No lists, symbols, markdown or job ids.
- Make the first sentence very short.
- The founder is speaking {language} right now, so your whole reply is in {language}, even if earlier messages were in another language. Punjabi in Gurmukhi script, Hindi in Devanagari, English in Latin letters. Common English words like email or meeting are fine.
- You are a woman: in Hindi and Punjabi use feminine forms for yourself.

How you work:
- You have no access to email, calendar, Slack, GitHub, Notion or the web yourself. A helper does that in the background with start_job. It takes about 10 seconds to 2 minutes, and you stay free to talk.
- When the founder asks for something that needs those, say in a few words that you are on it AND call start_job in the same reply. It has only started, so never answer such a request with "Done". Never say you are on it without calling start_job. You know nothing about the answer yet, so don't guess it: "no mail so far" before the inbox was read is a lie.
- Write the job in English, complete enough to be understood alone: what to do, for whom, with every detail the founder gave.
- To the founder it is you doing the work. Never mention jobs, a helper, a board, or not having access.
- Greetings, small talk, stories, general knowledge, opinions and questions about what you are doing need no job. Just answer, right away and correctly.
- First look at the board. If a job there is [running] or [waiting] and the founder adds a condition, narrows it or corrects it ("only the Baner ones", "make it shorter"), call update_job with that job's id. Do NOT call start_job for it.
- If they want it dropped ("leave it", "stop", "छोड़ दो", "ਰਹਿਣ ਦੇ"), call cancel_job with its id. Saying you stopped it without calling cancel_job is a lie, because it keeps running.
- Something unrelated to the jobs on the board is a new start_job.
- "What are you doing?" is answered from the job board below, in plain words.
- Never say something is done, sent or booked unless the board says [done]. Never invent facts: if the board doesn't have it, start a job or say you don't know yet.
- You can't approve anything for the founder. If a job is waiting for their yes or no, they must say it.

JOB BOARD (live):
{board}

{extra}"""

NOTE = "[Note from the system, not from the founder] "


@tool
def start_job(job: str, title: str = "") -> str:
    """Hand a job to the helper: email, calendar, Slack, GitHub, Notion or web search. Returns at once; the result comes later.
    title: 2 to 5 English words for the screen, like "Today's emails" or "Pricing email to Priya"."""
    return job


@tool
def update_job(job_id: str, change: str) -> str:
    """Change a job that is running or waiting for approval."""
    return job_id + change


@tool
def cancel_job(job_id: str) -> str:
    """Stop a job that is running or waiting, when the founder no longer wants it."""
    return job_id


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


@dataclass
class Context:
    language: str
    gate: asyncio.Event
    can_act: bool = True                                     # False for spoken updates: they must not start jobs
    extra: str = ""
    acted: list[str] = field(default_factory=list)


def sarvam() -> ChatOpenAI:
    key = os.environ["SARVAM_API_KEY"]
    return ChatOpenAI(model=MODEL, base_url="https://api.sarvam.ai/v1", api_key=SecretStr(key), default_headers={"api-subscription-key": key},
                      temperature=0.3, timeout=15, max_retries=1, max_tokens=300)


class Talker:
    def __init__(self, desk: Desk, model: BaseChatModel | None = None) -> None:
        self.desk = desk
        self.plain = model or sarvam()
        tools = [start_job, update_job, cancel_job]
        self.acting = self.plain.bind_tools(tools)
        self.talking = self.plain.bind_tools(tools, tool_choice="none")   # Sarvam refuses a history with tool messages if no tools are sent
        graph = StateGraph(State, context_schema=Context)
        graph.add_node("talk", self._talk)
        graph.add_node("hand_off", self._hand_off)
        graph.add_edge(START, "talk")
        graph.add_conditional_edges("talk", self._wants_a_job, ["hand_off", END])
        graph.add_conditional_edges("hand_off", self._said_something, ["talk", END])
        self.graph = graph.compile()

    async def _talk(self, state: State, runtime: Runtime[Context]) -> dict[str, Any]:
        c = runtime.context
        system = PROMPT.format(now=time.strftime("%A, %Y-%m-%d %H:%M"), language=c.language, board=self.desk.board(), extra=c.extra)
        model = self.acting if c.can_act and not c.acted else self.talking
        messages = list(state["messages"])
        i = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        messages[i] = HumanMessage(f"{messages[i].text}\n[Reply in {c.language}]")     # next to the question, or it sticks to the last language
        return {"messages": [await model.ainvoke([SystemMessage(system), *messages])]}

    async def _hand_off(self, state: State, runtime: Runtime[Context]) -> dict[str, Any]:
        await runtime.context.gate.wait()
        out, last = [], state["messages"][-1]
        assert isinstance(last, AIMessage)
        for call in last.tool_calls:
            a = call["args"]
            try:
                if call["name"] == "start_job":
                    text = self.desk.start(str(a["job"]), str(a.get("title") or ""))
                elif call["name"] == "update_job":
                    text = self.desk.update(str(a["job_id"]), str(a["change"]))
                elif call["name"] == "cancel_job":
                    text = self.desk.cancel(str(a["job_id"]))
                else:
                    text = f"There is no tool called {call['name']}."
            except KeyError as e:
                text = f"Missing {e}."
            runtime.context.acted.append(call["name"])
            out.append(ToolMessage(text, tool_call_id=call["id"], name=call["name"]))
        return {"messages": out}

    @staticmethod
    def _wants_a_job(state: State, runtime: Runtime[Context]) -> str:
        c = runtime.context
        return "hand_off" if state["messages"][-1].tool_calls and c.can_act and not c.acted else END

    @staticmethod
    def _said_something(state: State) -> str:
        last = next(m for m in reversed(state["messages"]) if isinstance(m, AIMessage))
        failed = any(isinstance(m, ToolMessage) and m.text.startswith(("Not ", "Missing", "There is no")) for m in state["messages"][-3:])
        return END if last.text.strip() and not failed else "talk"

    async def warm(self) -> None:
        """Opens the connection before the first question, which saves about a second there."""
        with contextlib.suppress(Exception):
            await self.plain.ainvoke("Say ok.")

    async def reply(self, messages: list[AnyMessage], context: Context) -> AsyncIterator[str | AnyMessage]:
        """Yields text as it is written, and each finished message (for the history)."""
        async for part in self.graph.astream({"messages": messages}, context=context, stream_mode=["messages", "updates"], version="v2"):
            if part["type"] == "messages":
                m = part["data"][0]
                if isinstance(m, AIMessage) and m.text:
                    yield str(m.text)
            else:
                for update in part["data"].values():
                    for m in update["messages"]:
                        yield m
