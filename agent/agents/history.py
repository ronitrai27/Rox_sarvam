"""What ROX remembers of one user, across calls. A LangGraph graph with a Postgres checkpointer: one thread per user.

    START -> (too long?) -> compact -> END

New messages are the graph's input, so running it saves them. When the thread gets long, compact turns the oldest part into a
summary. Saving happens in the background, so it never slows down an answer. If the database is down, the call goes on without it.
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

log = logging.getLogger("history")

COMPACT_AFTER = 40
KEEP = 20
NEW_CALL = "[Note from the system, not from the user] The last call ended. A new call started on {now}."
SUMMARISE = """Update the memory a personal agent keeps about its user.

Memory so far:
{summary}

New conversation:
{talk}

Write the new memory in English, under 200 words, in plain sentences. Keep names, facts, preferences, what the user is putting off, decisions and open questions. Drop small talk. Never add anything that was not said."""


class State(MessagesState):
    summary: str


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
    def __init__(self, user_id: str, model: BaseChatModel, saver: BaseCheckpointSaver | None = None) -> None:
        self.user_id, self.model = user_id, model
        self.pool = None if saver else open_database(user_id)
        self.saver = saver
        self.config = {"configurable": {"thread_id": user_id}}
        self.saved: list[AnyMessage] = []
        self.unsaved: list[AnyMessage] = []
        self.summary = ""
        self.returning = False
        self.changed = asyncio.Event()
        self.saving = asyncio.Lock()

    def messages(self) -> list[AnyMessage]:
        recent = [*self.saved, *self.unsaved][-COMPACT_AFTER:]
        while recent and not isinstance(recent[0], HumanMessage):
            recent.pop(0)
        return recent

    def add(self, message: HumanMessage | AIMessage) -> None:
        if self.returning:
            self.returning = False
            self._queue(HumanMessage(NEW_CALL.format(now=time.strftime("%A, %Y-%m-%d %H:%M"))))
        self._queue(message)

    def _queue(self, message: AnyMessage) -> None:
        message.id = str(uuid4())
        self.unsaved.append(message)
        self.changed.set()

    async def run(self) -> None:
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
            except Exception as error:
                log.warning("not saved yet, trying again later: %s: %s", type(error).__name__, str(error)[:200])

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            async with asyncio.timeout(5):
                if self.saver:
                    await self._save()
                if self.pool:
                    await self.pool.close()

    async def _load(self) -> None:
        if self.pool:
            await self.pool.open(wait=True, timeout=8)
            self.saver = AsyncPostgresSaver(self.pool)
        state = (await self._graph().aget_state(self.config)).values
        self.saved, self.summary = state.get("messages", []), state.get("summary", "")
        self.returning = bool(self.saved)

    async def _save(self) -> None:
        async with self.saving:
            batch = list(self.unsaved)
            if not batch:
                return
            state = await self._graph().ainvoke({"messages": batch}, self.config, durability="exit")
            self.saved, self.summary = state["messages"], state.get("summary", "")
            del self.unsaved[: len(batch)]
            if self.pool:
                await self.saver.aprune([self.user_id], strategy="keep_latest")

    def _graph(self):
        graph = StateGraph(State)
        graph.add_node("compact", self._compact, retry_policy=RetryPolicy(max_attempts=3), timeout=20)
        graph.add_conditional_edges(START, self._too_long, {True: "compact", False: END})
        graph.add_edge("compact", END)
        return graph.compile(checkpointer=self.saver)

    @staticmethod
    def _too_long(state: State) -> bool:
        return len(state["messages"]) > COMPACT_AFTER

    async def _compact(self, state: State) -> dict:
        old = state["messages"][:-KEEP]
        prompt = SUMMARISE.format(summary=state.get("summary") or "Nothing yet.", talk=get_buffer_string(old))
        summary = await self.model.ainvoke(prompt)
        return {"summary": summary.text, "messages": [RemoveMessage(id=message.id) for message in old]}
