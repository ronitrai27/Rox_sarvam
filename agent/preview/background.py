"""Background jobs: runs sub-agents next to the conversation, so the main agent is always free to talk.

This is LangGraph's async sub-agent pattern (docs: deepagents/async-subagents): start returns at once, every job has its own
thread, update restarts it on the same thread with the new instructions, and the job reports back when it finishes or needs
the user. LangGraph's packaged version needs its Agent Server. Here the jobs are asyncio tasks in our process, and in the
product they become Temporal workflows (CLAUDE.md), so we follow the pattern without adding that server.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from assistant import Assistant
from tools import World

log = logging.getLogger("job")
MAX_RUNNING = 3


@dataclass
class Job:
    id: str
    request: str
    agent: Assistant
    title: str = ""                                          # a few words for the page
    state: str = "running"                                   # running | waiting (for approval) | done | failed | cancelled
    began: float = 0.0
    ended: float = 0.0
    steps: dict[str, dict[str, Any]] = field(default_factory=dict)       # tool call id -> {tool, doing, done, refused}
    approval: dict[str, Any] | None = None
    more_approvals: list[dict[str, Any]] = field(default_factory=list)
    answers: dict[str, bool | str] = field(default_factory=dict)
    asked: bool = False                                      # the user has been told about the approval
    result: str = ""
    task: asyncio.Task[None] | None = None

    @property
    def active(self) -> bool:
        return self.state in ("running", "waiting")

    def view(self) -> dict[str, Any]:
        """What the page shows."""
        return {"type": "job", "id": self.id, "title": self.title or self.request, "state": self.state, "steps": list(self.steps.values()),
                "result": self.result, "approval": {k: self.approval[k] for k in ("id", "action", "details")} if self.approval else None}


class Desk:
    """on_change(job, what) is called with what = started | progress | waiting | done | failed | cancelled."""

    def __init__(self, on_change: Callable[[Job, str], None], world: World | None = None,
                 make_agent: Callable[[World], Assistant] | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self.on_change, self.world, self.clock = on_change, world or World(), clock
        self.make_agent = make_agent or (lambda w: Assistant(world=w))
        self.jobs: dict[str, Job] = {}

    # ---------- what the main agent can do ----------
    def start(self, request: str, title: str = "") -> str:
        if sum(j.active for j in self.jobs.values()) >= MAX_RUNNING:
            return f"Not started: {MAX_RUNNING} jobs are already running. Ask which one to stop, or wait."
        job = Job(f"job{len(self.jobs) + 1}", request, self.make_agent(self.world), title.strip()[:60], began=self.clock())
        earlier = "\n".join(f"- {j.request}: {j.result}" for j in list(self.jobs.values())[-3:] if j.state == "done")
        self.jobs[job.id] = job
        self._run(job, job.agent.ask(f"{request}\n\nResults of earlier jobs, if useful:\n{earlier}" if earlier else request))
        self.on_change(job, "started")
        return f"{job.id} started in the background. It is NOT finished."

    def update(self, job_id: str, instructions: str) -> str:
        job = self.jobs.get(job_id)
        if not job or not job.active:
            return f"{job_id} is not running. Start a new job instead."
        if job.state == "waiting":                                       # the change is the answer to the approval
            self.answer(job_id, instructions)
        else:
            self._stop(job)
            self._run(job, job.agent.ask(f"New instructions from the founder: {instructions}"))
        job.request = f"{job.request} ({instructions})"
        self.on_change(job, "progress")
        return f"{job_id} is continuing with the new instructions. It is NOT finished."

    def cancel(self, job_id: str) -> str:
        job = self.jobs.get(job_id)
        if not job or not job.active:
            return f"{job_id} is not running."
        self._stop(job)
        self._end(job, "cancelled")
        return f"{job_id} is stopped."

    # ---------- approvals: only the app calls this, never the model ----------
    def answer(self, job_id: str, answer: bool | str, approval_id: str | None = None) -> bool:
        job = self.jobs.get(job_id)
        if not job or not job.approval or approval_id not in (None, job.approval["id"]):   # a button for an older draft
            return False
        job.answers[job.approval["id"]] = answer
        job.approval, job.asked = None, False
        if job.more_approvals:
            job.approval = job.more_approvals.pop(0)
            self.on_change(job, "waiting")
        else:
            answers, job.answers = job.answers, {}
            job.state = "running"
            self._run(job, job.agent.decide(answers))
            self.on_change(job, "progress")
        return True

    def asking(self) -> Job | None:
        """The job whose approval the user has been told about."""
        return next((j for j in self.jobs.values() if j.approval and j.asked), None)

    def board(self) -> str:
        """Everything the main agent needs to answer "what are you doing?" without looking anything up."""
        lines = []
        for j in list(self.jobs.values())[-6:]:
            head = f"{j.id} [{j.state}] {j.request}"
            if j.state == "running":
                now = [s["doing"] for s in j.steps.values() if not s["done"]]
                done = [f"{s['tool']}" for s in j.steps.values() if s["done"]]
                head += f" | running for {self.clock() - j.began:.0f} s | right now: {', '.join(now) or 'thinking'} | finished steps: {', '.join(done) or 'none yet'}"
            elif j.state == "waiting" and j.approval:
                head += f" | WAITING FOR THE USER'S YES OR NO: {j.approval['action']}: {j.approval['details']}"
            elif j.result:
                head += f" | result: {j.result}"
            lines.append(head)
        return "\n".join(lines) or "No jobs yet."

    async def close(self) -> None:
        tasks = [j.task for j in self.jobs.values() if j.task and not j.task.done()]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ---------- running ----------
    def _stop(self, job: Job) -> None:
        if job.task:
            job.task.cancel()
        job.steps = {k: s for k, s in job.steps.items() if s["done"]}
        job.approval, job.more_approvals, job.answers, job.asked = None, [], {}, False

    def _end(self, job: Job, state: str) -> None:
        job.state, job.ended = state, self.clock()
        log.info("%s %s after %.1f s: %s", job.id, state, job.ended - job.began, job.result[:300])
        self.on_change(job, state)

    def _run(self, job: Job, events: Any) -> None:
        before = job.task
        job.task = asyncio.create_task(self._work(job, events, before))

    async def _work(self, job: Job, events: Any, before: asyncio.Task[None] | None) -> None:
        if before and not before.done():                                 # let the stopped run let go of the thread first
            await asyncio.gather(before, return_exceptions=True)
        said, waiting = "", []
        try:
            async for e in events:
                if e["type"] == "text":
                    said = e["text"]
                elif e["type"] == "tool":
                    said = ""
                    job.steps[e["id"]] = {"tool": e["tool"], "doing": "Starting", "done": False}
                elif e["type"] == "progress" and e["id"] in job.steps:
                    job.steps[e["id"]]["doing"] = e["text"]
                    self.on_change(job, "progress")
                elif e["type"] == "result" and e["id"] in job.steps:
                    job.steps[e["id"]] |= {"done": True, "refused": e["text"].startswith("NOT DONE")}
                    self.on_change(job, "progress")
                elif e["type"] == "approval":
                    waiting.append(e)
        except Exception as e:  # noqa: BLE001 - whatever broke, the user must hear about it
            log.error("%s: %s", job.id, str(e)[:400])
            limit = "429" in str(e) or "rate limit" in str(e).lower()
            job.result = "The model limit was reached." if limit else f"It stopped with an error ({type(e).__name__})."
            self._end(job, "failed")
            return
        if waiting:
            job.state, job.approval, job.more_approvals = "waiting", waiting[0], waiting[1:]
            self.on_change(job, "waiting")
        else:
            job.result = said.strip() or "Finished, but it gave no report."
            self._end(job, "done")
