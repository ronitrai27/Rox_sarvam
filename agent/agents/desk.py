"""What the orchestrator knows about the background jobs. It asks the Rust gateway to start, change and stop them, and follows
every step live, so she can say where a job is, what is left and why something failed without looking anything up."""

import asyncio
import json
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx

log = logging.getLogger("desk")

APPS = {
    "gmail": "Gmail",
    "googlecalendar": "Google Calendar",
    "googletasks": "Google Tasks",
    "notion": "Notion",
    "slack": "Slack",
    "calendly": "Calendly",
    "linear": "Linear",
}
OPEN_TO_ALL = {"web": "the whole web", "computer": "a computer with a browser, to open a website, judge it, click there or fill in a form"}
ENDED = {"done", "failed", "stopped"}
SHOWN = 6


@dataclass
class Job:
    id: str
    title: str
    task: str
    began: float
    state: str = "queued"
    plan: list[str] = field(default_factory=list)
    steps: dict[str, dict[str, Any]] = field(default_factory=dict)
    questions: dict[str, dict[str, Any]] = field(default_factory=dict)
    trouble: str = ""
    result: str = ""
    ended: float = 0.0
    told: set[str] = field(default_factory=set)

    def learn(self, kind: str, data: dict[str, Any], at: float) -> None:
        match kind:
            case "started" | "thinking" | "answered":
                self.state = "running"
                self.questions.pop(data.get("call", ""), None)
                if self.questions:
                    self.state = "waiting"
            case "plan":
                self.plan = data["steps"]
            case "thought":
                self.trouble = ""
            case "retrying":
                self.trouble = data["reason"]
            case "asking":
                self.state = "waiting"
                self.questions[data["call"]] = data
            case "tool_started":
                self.steps[data["call"]] = data | {"state": "now", "at": at}
            case "tool_done" | "tool_failed":
                step = self.steps.setdefault(data["call"], {"doing": data["tool"], "at": at})
                step |= {"state": "done" if kind == "tool_done" else "failed", "why": data["result"]}
            case "done" | "failed" | "stopped":
                self.state, self.ended, self.questions = kind, at, {}
                self.result = data.get("result") or data.get("error") or ""
            case "told":
                self.told.add(data["about"])

    def news(self) -> str | None:
        """The one thing the user should hear about this job, if ROX has not said it yet."""
        about = next(iter(self.questions), None) if self.state == "waiting" else "end" if self.state in ("done", "failed") else None
        return about if about and about not in self.told else None

    def line(self, short_id: str, worker_awake: bool) -> str:
        done = [step["doing"] for step in self.steps.values() if step["state"] == "done"]
        failed = [f"{step['doing']} (reason: {step['why'][:200]})" for step in self.steps.values() if step["state"] == "failed"]
        now = [f"{step['doing']} for {time.time() - step['at']:.0f} seconds" for step in self.steps.values() if step["state"] == "now"]
        changed = [step["doing"] for step in self.steps.values() if step["state"] == "done" and step.get("needs_yes")]

        parts = [f"{short_id} [{self.state}] {self.title}: {self.task[:300]}"]
        if self.state not in ENDED:
            parts.append(f"{time.time() - self.began:.0f} seconds so far")
            if not worker_awake:
                parts.append("PAUSED: no worker is there right now. It goes on by itself from the last finished step when one is back")
            elif self.state == "running":
                parts.append(f"now: {', '.join(now) or 'thinking about the next step'}")
            if self.plan:
                parts.append(f"the plan has {len(self.plan)} steps: {'; '.join(self.plan)}")
            if self.trouble:
                parts.append(f"trouble, trying again: {self.trouble}")
        parts.append(f"finished steps: {', '.join(done) or 'none'}")
        if failed:
            parts.append(f"failed steps: {'; '.join(failed)}")
        for question in self.questions.values():
            parts.append(f"WAITING FOR THE USER'S YES OR NO: {question['doing']} {json.dumps(question['args'], ensure_ascii=False)[:600]}")
        if self.state in ENDED:
            parts.append(f"really sent or changed: {', '.join(changed) or 'NOTHING'}")
            if self.result:
                parts.append(f"{'why it failed' if self.state == 'failed' else 'the report'}: {self.result[:2500]}")
        return " | ".join(parts)


class Desk:
    def __init__(self, user_id: str) -> None:
        self.http = httpx.AsyncClient(
            base_url=os.environ.get("GATEWAY_URL", "http://localhost:8080"),
            headers={"x-worker-key": os.environ.get("WORKER_KEY", ""), "x-rox-user": user_id},
            timeout=8,
        )
        self.jobs: dict[str, Job] = {}
        self.last_event = 0
        self.worker_awake = True
        self.ready = False
        self.connected: list[str] = []
        self.rules = ""
        self.problems: list[str] = []
        self.on_change: Callable[[], None] = lambda: None

    async def run(self) -> None:
        await asyncio.gather(self._find_apps(), self._find_rules())
        while True:
            try:
                await self._follow()
            except (httpx.HTTPError, ValueError) as error:
                log.warning("no live steps, trying again: %s", type(error).__name__)
            await asyncio.sleep(1)

    async def close(self) -> None:
        await self.http.aclose()

    async def _find_apps(self) -> None:
        try:
            answer = await self.http.get("/v1/connections")
            self.connected = [app for app in answer.raise_for_status().json() if app in APPS]
        except httpx.HTTPError as error:
            log.warning("could not read the connected apps: %s", type(error).__name__)

    async def _find_rules(self) -> None:
        try:
            answer = await self.http.get("/v1/settings")
            self.rules = answer.raise_for_status().json()["rules"]
        except httpx.HTTPError as error:
            log.warning("could not read the settings: %s", type(error).__name__)

    async def _follow(self) -> None:
        wait = httpx.Timeout(8, read=40)
        async with self.http.stream("GET", "/v1/events", params={"after": self.last_event}, timeout=wait) as answer:
            answer.raise_for_status()
            name = ""
            async for line in answer.aiter_lines():
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    self.hear(name, json.loads(line[5:]))

    def hear(self, name: str, event: dict[str, Any]) -> None:
        if name == "worker":
            self.worker_awake = event["awake"]
        elif name == "ready":
            self.ready = True
        elif name == "step":
            self.last_event = event["id"]
            kind, data, at = event["kind"], event["data"], event["at"] / 1000
            if kind == "queued":
                self.jobs[event["job"]] = Job(event["job"], data["title"], data["task"], at)
            elif job := self.jobs.get(event["job"]):
                job.learn(kind, data, at)
        self.on_change()

    def _names(self) -> dict[str, Job]:
        return {f"job{number}": job for number, job in enumerate(self.jobs.values(), 1)}

    def board(self) -> str:
        lines = [job.line(name, self.worker_awake) for name, job in self._names().items()]
        return "\n".join(lines[-SHOWN:]) or "No jobs yet."

    def apps(self) -> dict[str, str]:
        return {app: APPS[app] for app in self.connected} | OPEN_TO_ALL

    def missing_apps(self) -> list[str]:
        return [name for app, name in APPS.items() if app not in self.connected]

    def working(self) -> bool:
        return any(job.state in ("queued", "running") for job in self.jobs.values())

    def news(self) -> list[tuple[Job, str]]:
        return [(job, about) for job in self.jobs.values() if (about := job.news())] if self.ready else []

    def asked(self) -> tuple[Job, str] | None:
        """The open question the user has already heard."""
        heard = [(job, call) for job in self.jobs.values() for call in job.questions if call in job.told]
        return heard[-1] if heard else None

    async def start(self, title: str, task: str, apps: list[str], may_send: bool) -> None:
        wish = {"id": str(uuid4()), "title": title[:80], "task": task, "apps": apps, "may_send": may_send}
        await self._order(f"start '{title}'", "/v1/jobs", wish)

    async def change(self, name: str, change: str) -> None:
        await self._order_for(name, "changes", {"text": change})

    async def stop(self, name: str) -> None:
        await self._order_for(name, "stop", {})

    async def answer(self, job: Job, call: str, yes: bool) -> None:
        await self._order(f"record the answer for '{job.title}'", f"/v1/jobs/{job.id}/answers", {"call": call, "yes": yes})

    async def told(self, job: Job, about: str) -> None:
        job.told.add(about)
        await self._order("", f"/v1/jobs/{job.id}/told", {"about": about})

    async def _order_for(self, name: str, what: str, body: dict[str, Any]) -> None:
        if job := self._names().get(name):
            await self._order(f"{what} for '{job.title}'", f"/v1/jobs/{job.id}/{what}", body)
        else:
            self._problem(f"There is no job called {name}.")

    async def _order(self, what: str, path: str, body: dict[str, Any]) -> None:
        for attempt in range(3):
            try:
                answer = await self.http.post(path, json=body)
            except httpx.HTTPError as error:
                why = type(error).__name__
                await asyncio.sleep(0.3 * (attempt + 1))
                continue
            if answer.is_success:
                return
            why = answer.text[:200]
            break
        log.warning("could not %s: %s", what or path, why)
        if what:
            self._problem(f"This did not work: {what}. Reason: {why}.")

    def _problem(self, text: str) -> None:
        self.problems.append(text)
        self.on_change()
