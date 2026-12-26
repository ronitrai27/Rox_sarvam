"""The long-term memory as the voice uses it: read when a call starts, and handed parts of the call for later. The learning itself happens
in the background worker, so a call never waits for it. If the gateway is down, the call goes on and the parts wait in the history."""

import logging
import os
from typing import Any

import httpx
from langchain_core.messages import AnyMessage, HumanMessage

log = logging.getLogger("memory")
FROM_THE_SYSTEM = "[Note from the system"
FEWEST_WORDS = 2
LONGEST_PART = 5_000
LONGEST_BATCH = 30_000
WRONG = (400, 413, 422)

Batch = dict[str, Any]


def spoken_at(message: AnyMessage) -> float:
    return message.response_metadata.get("at", 0.0)


def pack(messages: list[AnyMessage]) -> list[Batch]:
    """Cuts a part of the call into batches the gateway takes. Each one starts as pending. With nothing to learn it counts as learned."""
    batches: list[Batch] = []
    size = 0
    for message in messages:
        text = "" if message.text.startswith(FROM_THE_SYSTEM) else message.text
        for start in range(0, max(len(text), 1), LONGEST_PART):
            part = text[start : start + LONGEST_PART]
            if not batches or size + len(part.encode()) > LONGEST_BATCH:
                batches.append({"key": f"{message.id}:{start}", "began": spoken_at(message), "ids": [], "said": [], "episode": "", "state": "pending"})
                size = 0
            batch = batches[-1]
            size += len(part.encode())
            if message.id not in batch["ids"]:
                batch["ids"].append(message.id)
            if part:
                batch["said"].append({"who": "user" if isinstance(message, HumanMessage) else "rox", "text": part})
    for batch in batches:
        if sum(len(part["text"].split()) for part in batch["said"] if part["who"] == "user") < FEWEST_WORDS:
            batch.update(said=[], state="learned")
    return batches


class Memory:
    def __init__(self, user_id: str) -> None:
        self.http = httpx.AsyncClient(
            base_url=os.environ.get("GATEWAY_URL", "http://localhost:8080"),
            headers={"x-worker-key": os.environ.get("WORKER_KEY", ""), "x-rox-user": user_id},
            timeout=4,
        )
        self.text = ""
        self.loaded = False
        self.forgotten_at: float | None = None

    async def load(self, episodes: list[str]) -> set[str]:
        """Reads what is known now, and tells which of these episodes are learned."""
        try:
            known = (await self.http.post("/internal/recall", json={"episodes": episodes})).raise_for_status().json()
            self.text, self.forgotten_at = known["text"], known["forgotten_at"]
            self.loaded = True
            return set(known["learned"])
        except (httpx.HTTPError, ValueError, KeyError) as error:
            self.loaded = False
            log.warning("the memory did not answer: %s", type(error).__name__)
            return set()

    async def keep(self, batch: Batch) -> Batch:
        """Hands over one batch and returns it with its new state. The same batch twice counts once."""
        wish = {name: batch[name] for name in ("key", "began", "said")}
        try:
            answer = await self.http.post("/internal/talks", json=wish)
            if answer.status_code in WRONG:
                log.error("the gateway refused a part of a call: %s", answer.text[:200])
                return batch | {"state": "rejected"}
            return batch | {"state": "accepted", "episode": answer.raise_for_status().json()["id"], "said": []}
        except (httpx.HTTPError, ValueError, KeyError) as error:
            log.warning("a part of the call waits to be handed over: %s", type(error).__name__)
            return batch

    async def forgotten(self) -> None:
        """Tells the gateway that nothing said before the forgetting is left in the conversation."""
        try:
            (await self.http.post("/internal/forgotten", json={"until": self.forgotten_at})).raise_for_status()
            self.forgotten_at = None
        except httpx.HTTPError as error:
            log.warning("could not confirm the forgetting yet: %s", type(error).__name__)

    async def close(self) -> None:
        await self.http.aclose()
