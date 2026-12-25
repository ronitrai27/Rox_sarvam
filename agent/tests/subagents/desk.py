"""Runs the sub-agents in the background and always knows where each one is, so the orchestrator can talk about them without waiting."""

import asyncio
import time
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from apps import NEEDS_YES

MAX_RUNNING = 3


@dataclass
class Job:
    id: str
    task: str
    worker: object
    state: str = "running"
    began: float = field(default_factory=time.monotonic)
    plan: list = field(default_factory=list)
    steps: dict = field(default_factory=dict)
    asking: dict = field(default_factory=dict)
    answers: dict = field(default_factory=dict)
    result: str = ""
    run: asyncio.Task | None = None

    @property
    def config(self):
        return {"configurable": {"thread_id": self.id}, "recursion_limit": 60}

    def record(self):
        """What really happened, from the gateway and not from the model's words."""
        really = [step["tool"] for step in self.steps.values() if step["tool"] in NEEDS_YES and step["state"] == "done"]
        return f"really sent or changed: {', '.join(really) or 'NOTHING'}"


class Desk:
    def __init__(self, make_worker, on_change=lambda job: None):
        self.make_worker, self.on_change, self.jobs = make_worker, on_change, {}

    def start(self, task, apps):
        if sum(job.state in ("running", "waiting") for job in self.jobs.values()) >= MAX_RUNNING:
            return f"Not started: {MAX_RUNNING} jobs are already running."
        job_id = f"job{len(self.jobs) + 1}"
        job = self.jobs[job_id] = Job(job_id, task, self.make_worker(apps, job_id))
        self._go(job, {"messages": [HumanMessage(task)]})
        return f"{job_id} started in the background. It is NOT finished."

    def update(self, job_id, change):
        job = self.jobs[job_id]
        if job.state == "waiting":
            for question in list(job.asking):
                self.answer(job_id, question, change)
        else:
            before = job.run
            before.cancel()
            self._go(job, {"messages": [HumanMessage(f"The user changed the task: {change}")]}, before)
        return f"{job_id} is continuing with the change."

    def cancel(self, job_id):
        job = self.jobs[job_id]
        job.run.cancel()
        self._set(job, "cancelled")
        return f"{job_id} is stopped."

    def answer(self, job_id, question, answer):
        """True is a yes. Any text is a no that says what to change. A question that is no longer open is ignored."""
        job = self.jobs[job_id]
        if question not in job.asking:
            return False
        del job.asking[question]
        job.answers[question] = answer
        if not job.asking:
            answers, job.answers = job.answers, {}
            self._go(job, Command(resume=answers))
        return True

    def board(self):
        lines = []
        for job in self.jobs.values():
            line = f"{job.id} [{job.state}] {job.task}"
            if job.state == "running":
                done = [s["tool"] for s in job.steps.values() if s["state"] == "done"]
                now = [s["tool"] for s in job.steps.values() if s["state"] == "running"]
                line += f" | {time.monotonic() - job.began:.0f} seconds so far | now: {', '.join(now) or 'thinking'} | finished steps: {', '.join(done) or 'none yet'}"
                if job.plan:
                    line += f" | the plan: {'; '.join(job.plan)}"
            for question in job.asking.values():
                line += f" | WAITING FOR A YES OR NO: {question['tool']} {question['args']}"
            if job.result:
                line += f" | {job.record()} | the worker's report: {job.result}"
            lines.append(line)
        return "\n".join(lines) or "No jobs yet."

    def _set(self, job, state):
        job.state = state
        self.on_change(job)

    def _go(self, job, given, before=None):
        job.state = "running"
        job.run = asyncio.create_task(self._work(job, given, before))

    async def _work(self, job, given, before):
        if before:
            await asyncio.gather(before, return_exceptions=True)
        try:
            async for mode, part in job.worker.astream(given, job.config, stream_mode=["custom", "updates"]):
                if mode == "custom":
                    if "plan" in part:
                        job.plan = part["plan"]
                    else:
                        job.steps[part["step"]] = part
                    self.on_change(job)
                elif "__interrupt__" in part:
                    job.asking |= {question.id: question.value for question in part["__interrupt__"]}
        except Exception as error:
            job.result = f"It stopped with an error: {type(error).__name__}"
            self._set(job, "failed")
            return
        if job.asking:
            self._set(job, "waiting")
        else:
            state = await job.worker.aget_state(job.config)
            job.result = str(state.values["messages"][-1].text).strip()
            self._set(job, "done")
