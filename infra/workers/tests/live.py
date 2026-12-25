"""Real jobs through the gateway, Temporal and a real app that needs no login. Uses a few model calls.

Start the stack and the worker first, then from infra/workers/:  uv run --env-file ../../.env python tests/live.py [work] [missing] [no] [change]
It makes a user for the test and deletes it afterwards. No app is connected for that user, so nothing can be sent.
"""

import asyncio
import json
import os
import subprocess
import sys
import time
import uuid

import httpx

HEADERS = {"x-worker-key": os.environ["WORKER_KEY"]}
NEWS = "Find the most discussed Hacker News post about Rust, read its discussion, and tell me the main opinion."


def sql(text: str) -> str:
    command = ["docker", "exec", "rox-db-1", "psql", "-U", "postgres", "-d", "rox", "-qtAc", text]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


class Person:
    def __init__(self) -> None:
        self.id = sql("INSERT INTO users (name) VALUES ('Worker test') RETURNING id")
        self.http = httpx.AsyncClient(base_url="http://localhost:8080", headers=HEADERS | {"x-rox-user": self.id}, timeout=None)
        self.events: list[dict] = []
        self.new = asyncio.Condition()

    async def follow(self) -> None:
        async with self.http.stream("GET", "/v1/events") as answer:
            name = ""
            async for line in answer.aiter_lines():
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:") and name in ("step", "worker"):
                    event = json.loads(line[5:]) | {"heard": time.perf_counter()}
                    async with self.new:
                        self.events.append(event | ({} if name == "step" else {"kind": "worker"}))
                        self.new.notify_all()

    async def start(self, task: str, apps: list[str], may_send: bool = False) -> str:
        job = str(uuid.uuid4())
        wish = {"id": job, "title": task[:40], "task": task, "apps": apps, "may_send": may_send}
        (await self.http.post("/v1/jobs", json=wish)).raise_for_status()
        return job

    async def until(self, job: str, *kinds: str) -> dict:
        def found():
            return next((e for e in self.events if e.get("job") == job and e["kind"] in kinds), None)

        try:
            async with asyncio.timeout(60), self.new:
                await self.new.wait_for(found)
        except TimeoutError:
            self.show(f"stuck, waiting for {kinds}", job)
            raise
        return found()

    def show(self, name: str, job: str) -> None:
        mine = [e for e in self.events if e.get("job") == job]
        print(f"\n== {name}")
        for event in mine:
            print(
                f"{(event['at'] - mine[0]['at']) / 1000:6.1f} s  {event['kind']:13}",
                json.dumps(event["data"], ensure_ascii=False)[:230],
            )


async def work(me: Person) -> None:
    job = await me.start(NEWS, ["hackernews"])
    end = await me.until(job, "done", "failed")
    me.show("work", job)
    assert end["kind"] == "done"


async def missing(me: Person) -> None:
    job = await me.start("Read my latest three emails and tell me who wrote.", ["gmail"])
    end = await me.until(job, "done", "failed")
    me.show("an app that is not connected", job)
    assert end["kind"] == "failed"
    assert any(e["kind"] == "tool_failed" and "No connected account" in e["data"]["result"] for e in me.events)


async def no(me: Person) -> None:
    job = await me.start("Email raj@homes.example that the rent is paid. Subject: Rent. Sign as Asha.", ["gmail"], may_send=True)
    asking = await me.until(job, "asking")
    answer = {"call": asking["data"]["call"], "yes": False}
    assert (await me.http.post(f"/v1/jobs/{job}/answers", json=answer)).status_code == 204
    assert (await me.http.post(f"/v1/jobs/{job}/answers", json=answer | {"yes": True})).status_code == 409
    await me.until(job, "done", "failed")
    me.show("a no", job)
    assert not any(e["kind"] == "tool_started" for e in me.events if e.get("job") == job)


async def change(me: Person) -> None:
    job = await me.start(NEWS, ["hackernews"])
    await me.until(job, "thinking")
    (await me.http.post(f"/v1/jobs/{job}/changes", json={"text": "Make it about Python instead of Rust."})).raise_for_status()
    end = await me.until(job, "done", "failed")
    me.show("a change", job)
    assert "python" in end["data"].get("result", "").lower()


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    tests = {"work": work, "missing": missing, "no": no, "change": change}
    chosen = [tests[name] for name in sys.argv[1:]] or list(tests.values())
    me = Person()
    following = asyncio.create_task(me.follow())
    try:
        results = await asyncio.gather(*(test(me) for test in chosen[:3]), return_exceptions=True)
        results += await asyncio.gather(*(test(me) for test in chosen[3:]), return_exceptions=True)
        for test, result in zip(chosen, results, strict=True):
            print(f"{test.__name__}: {'ok' if result is None else repr(result)}")
    finally:
        following.cancel()
        sql(f"DELETE FROM jobs WHERE user_id = '{me.id}'; DELETE FROM users WHERE id = '{me.id}'")


if __name__ == "__main__":
    asyncio.run(main())
