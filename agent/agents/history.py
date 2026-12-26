"""The words of the call that runs now. A LangGraph graph with a Postgres checkpointer: one thread per user.

    START -> (too many tokens?) -> compact -> END

New messages are the graph's input, so running it saves them. When the thread passes COMPACT_AFTER tokens, Sarvam 105B turns the
oldest part into a short summary. In the same checkpoint that part becomes a batch for the long-term memory, so its words are never
only in the air:

    pending -> accepted -> learned

pending   the words wait here, in the database, until the gateway has them. It is tried again after every message and in the next call
accepted  the gateway has the words. The worker learns from them, and tries again if that fails
learned   only now the old messages go. The next call starts from the memory and the last few words

When the user makes ROX forget something, everything said before that moment is handed over and leaves the conversation. All of it
happens in the background and never slows down an answer.
"""

import asyncio
import contextlib
import logging
import os
import time
from uuid import uuid4

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, RemoveMessage, get_buffer_string
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import RetryPolicy
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from agents.memory import Batch, Memory, pack, spoken_at

log = logging.getLogger("history")

COMPACT_AFTER = 2000
KEEP = 700
MOST_SENT = 2 * COMPACT_AFTER
KEEP_FROM_LAST_CALL = 6
NEW_CALL = "[Note from the system, not from the user] The last call ended. A new call started on {now}."
SUMMARISE = """Update the notes of a personal agent about the call it is on, so it can go on talking without the full text.

Notes so far:
{summary}

New conversation:
{talk}

Write the new notes in English, under 150 words, in plain sentences. Keep names, dates, numbers, what the user wants or is putting off, decisions, and questions that are still open. If something was corrected, keep only the newest. Drop small talk and what is no longer needed. Never add anything that was not said."""


class State(MessagesState):
    summary: str
    batches: list[Batch]


def tokens(messages: list[AnyMessage]) -> int:
    """A rough count: about four English letters are a token, and two of an Indian script."""
    text = "".join(message.text for message in messages)
    english = sum(letter.isascii() for letter in text)
    return english // 4 + (len(text) - english) // 2 + 4 * len(messages)


def newest(messages: list[AnyMessage], limit: int) -> list[AnyMessage]:
    """The last messages that fit, and always at least the very last one."""
    start = max(len(messages) - 1, 0)
    while start and tokens(messages[start - 1 :]) <= limit:
        start -= 1
    return messages[start:]


def open_database(user_id: str) -> AsyncConnectionPool:
    async def only_this_user(connection: AsyncConnection) -> None:
        await connection.execute("SELECT set_config('app.user_id', %s, false)", (user_id,))

    return AsyncConnectionPool(
        os.environ["APP_DATABASE_URL"],
        min_size=1,
        max_size=1,
        open=False,
        configure=only_this_user,
        check=AsyncConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )


class History:
    def __init__(self, user_id: str, model: BaseChatModel, saver: BaseCheckpointSaver | None = None, memory: Memory | None = None) -> None:
        self.user_id, self.model, self.memory = user_id, model, memory
        self.pool = None if saver else open_database(user_id)
        self.saver = saver
        self.config = {"configurable": {"thread_id": user_id}}
        self.saved: list[AnyMessage] = []
        self.unsaved: list[AnyMessage] = []
        self.summary = ""
        self.batches: list[Batch] = []
        self.emptied_until = 0.0
        self.loaded = False
        self.returning = False
        self.changed = asyncio.Event()
        self.saving = asyncio.Lock()

    def messages(self) -> list[AnyMessage]:
        recent = newest([*self.saved, *self.unsaved], MOST_SENT)
        while recent and not isinstance(recent[0], HumanMessage):
            recent.pop(0)
        return recent

    def known(self) -> str:
        return self.memory.text if self.memory else ""

    def add(self, message: HumanMessage | AIMessage) -> None:
        if self.returning:
            self.returning = False
            self._queue(HumanMessage(NEW_CALL.format(now=time.strftime("%A, %Y-%m-%d %H:%M"))))
        self._queue(message)

    def _queue(self, message: AnyMessage) -> None:
        message.id = str(uuid4())
        message.response_metadata = {**message.response_metadata, "at": time.time() * 1000}
        self.unsaved.append(message)
        self.changed.set()

    async def run(self) -> None:
        if self.memory:
            await self.memory.load([])
        try:
            await self._load()
        except Exception as error:
            log.error("no database, so this call is not saved: %s: %s", type(error).__name__, str(error)[:200])
            return
        while True:
            await self.changed.wait()
            self.changed.clear()
            try:
                await self._save()
                if self.memory and not self.memory.loaded:
                    await self._catch_up()
            except Exception as error:
                log.warning("not saved yet, trying again later: %s: %s", type(error).__name__, str(error)[:200])

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            async with asyncio.timeout(4):
                if self.saver:
                    await self._save()
        with contextlib.suppress(Exception):
            async with asyncio.timeout(6):
                await self._hand_over()
        with contextlib.suppress(Exception):
            async with asyncio.timeout(3):
                if self.memory:
                    await self.memory.close()
                if self.pool:
                    await self.pool.close()

    async def forget(self) -> None:
        """Takes everything said before the user's forgetting out of the conversation. The words that are not learned yet are handed over
        first, and the gateway hears that it is done only when none of them waits here any more."""
        async with self.saving:
            await self.memory.load([])
            until = self.memory.forgotten_at
            if until is None or not self.loaded:
                return
            old = [message for message in [*self.saved, *self.unsaved] if spoken_at(message) <= until]
            gone = {message.id for message in old}
            batches = [batch for batch in self.batches if batch["state"] != "rejected"]
            await self._update(old, {"summary": "", "batches": [*batches, *pack(self._without_batch(old))]})
            self.unsaved = [message for message in self.unsaved if message.id not in gone]
            self.emptied_until = until
            await self._send()

    async def clean(self) -> None:
        """The same for a user who is not in a call."""
        try:
            await self._load()
        finally:
            await self.memory.close()
            if self.pool:
                await self.pool.close()

    async def _hand_over(self) -> None:
        async with self.saving:
            messages = [*self.saved, *self.unsaved]
            if not self.memory or not messages:
                return
            new = pack(self._without_batch(messages))
            if not self.loaded:
                await asyncio.gather(*(self.memory.keep(batch) for batch in new if batch["state"] == "pending"))
                return
            await self._update([], {"batches": [*self.batches, *new]})
            await self._send()

    async def _send(self) -> None:
        if not self.memory:
            return
        waiting = [batch for batch in self.batches if batch["state"] == "pending"]
        if waiting:
            sent = {batch["key"]: batch for batch in [await self.memory.keep(batch) for batch in waiting]}
            await self._update([], {"batches": [sent.get(batch["key"], batch) for batch in self.batches]})
        until = self.memory.forgotten_at
        if until and self.emptied_until >= until and not any(
            batch["state"] == "pending" and batch["began"] <= until for batch in self.batches
        ):
            await self.memory.forgotten()

    async def _update(self, gone: list[AnyMessage], news: dict) -> None:
        saved = {message.id for message in self.saved}
        news["messages"] = [RemoveMessage(id=message.id) for message in gone if message.id in saved]
        await self._graph().aupdate_state(self.config, news, as_node="compact")
        if self.pool:
            await self.saver.aprune([self.user_id], strategy="keep_latest")
        left = {message.id for message in gone}
        self.saved = [message for message in self.saved if message.id not in left]
        self.batches, self.summary = news.get("batches", self.batches), news.get("summary", self.summary)

    def _without_batch(self, messages: list[AnyMessage]) -> list[AnyMessage]:
        known = {name for batch in self.batches for name in batch["ids"]}
        return [message for message in messages if message.id not in known]

    async def _load(self) -> None:
        if self.pool:
            await self.pool.open(wait=True, timeout=8)
            self.saver = AsyncPostgresSaver(self.pool)
        state = (await self._graph().aget_state(self.config)).values
        self.saved, self.summary = state.get("messages", []), state.get("summary", "")
        self.batches, self.loaded = state.get("batches", []), True
        self.returning = bool(self.saved)
        if self.memory:
            await self._catch_up()

    async def _catch_up(self) -> None:
        learned = await self.memory.load([batch["episode"] for batch in self.batches if batch["episode"]])
        if self.memory.forgotten_at:
            await self.forget()
        async with self.saving:
            await self._send()
            await self._start_fresh(learned)

    async def _start_fresh(self, learned: set[str]) -> None:
        """Lets go of the old messages whose own episodes are learned. The rest stays, and so does the summary."""
        batches = [batch | {"state": "learned"} if batch["episode"] in learned else batch for batch in self.batches]
        waiting = {name for batch in batches if batch["state"] != "learned" for name in batch["ids"]}
        done = {name for batch in batches if batch["state"] == "learned" for name in batch["ids"]} - waiting
        old = [message for message in self.saved[:-KEEP_FROM_LAST_CALL] if message.id in done]
        left = {message.id for message in self.saved} - {message.id for message in old}
        batches = [batch for batch in batches if batch["state"] != "learned" or left & set(batch["ids"])]
        if old or batches != self.batches:
            await self._update(old, {"batches": batches, "summary": self.summary if waiting else ""})

    async def _save(self) -> None:
        async with self.saving:
            batch = list(self.unsaved)
            if not batch:
                return
            state = await self._graph().ainvoke({"messages": batch}, self.config, durability="exit")
            self.saved, self.summary = state["messages"], state.get("summary", "")
            self.batches, self.loaded = state.get("batches", []), True
            del self.unsaved[: len(batch)]
            if self.pool:
                await self.saver.aprune([self.user_id], strategy="keep_latest")
            await self._send()

    def _graph(self):
        graph = StateGraph(State)
        graph.add_node("compact", self._compact, retry_policy=RetryPolicy(max_attempts=3), timeout=20)
        graph.add_conditional_edges(START, self._too_long, {True: "compact", False: END})
        graph.add_edge("compact", END)
        return graph.compile(checkpointer=self.saver)

    @staticmethod
    def _too_long(state: State) -> bool:
        return tokens(state["messages"]) > COMPACT_AFTER

    async def _compact(self, state: State) -> dict:
        kept = newest(state["messages"], KEEP)
        old = state["messages"][: len(state["messages"]) - len(kept)]
        prompt = SUMMARISE.format(summary=state.get("summary") or "Nothing yet.", talk=get_buffer_string(old))
        summary = await self.model.ainvoke(prompt)
        known = {name for batch in state.get("batches", []) for name in batch["ids"]}
        new = pack([message for message in old if message.id not in known]) if self.memory else []
        log.info("compacted %d tokens into %d", tokens(old), tokens([summary]))
        return {"summary": summary.text, "messages": [RemoveMessage(id=message.id) for message in old], "batches": [*state.get("batches", []), *new]}
