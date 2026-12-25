"""One question from the user's words to the report: ROX hands it out, a real worker searches the web. Costs a few calls and credits.

Start the stack and the worker first, then from agent/:  uv run --env-file ../.env python tests/search.py "your question" Hindi
It makes a user for the test and deletes it afterwards.
"""

import asyncio
import json
import subprocess
import sys
import time

from agents.desk import ENDED, Desk
from agents.orchestrator import Context, Orchestrator
from langchain_core.messages import HumanMessage

LONGEST_S = 150


def sql(text: str) -> str:
    command = ["docker", "exec", "rox-db-1", "psql", "-U", "postgres", "-d", "rox", "-qtAc", text]
    return subprocess.run(command, capture_output=True, encoding="utf-8", check=True).stdout.strip()


async def ask(desk: Desk, question: str, language: str) -> None:
    context = Context(language, apps=desk.apps(), missing=desk.missing_apps())
    calls = []
    async for part in Orchestrator().reply([HumanMessage(question)], context):
        if isinstance(part, dict):
            calls.append(part["args"])
        else:
            print(part, end="")
    print("\nSHE STARTS:", json.dumps(calls, ensure_ascii=False, indent=1))
    if not calls:
        raise SystemExit("She started no job.")
    for args in calls:
        await desk.start(args["title"], args["task"], args["apps"], args["may_send"])


def show(kind: str, data: dict, seconds: float) -> None:
    text = json.dumps(data, ensure_ascii=False)
    print(f"{seconds:6.1f} s  {kind:12} {text if kind in ('tool_started', 'checked', 'done', 'failed') else text[:260]}")


async def main(question: str, language: str) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    user = sql("INSERT INTO users (name) VALUES ('Search test') RETURNING id")
    desk, began = Desk(user), time.time()
    hear = desk.hear

    def heard(name: str, event: dict) -> None:
        hear(name, event)
        if name == "step":
            show(event["kind"], event["data"], time.time() - began)

    desk.hear = heard
    following = asyncio.create_task(desk.run())
    try:
        await ask(desk, question, language)
        async with asyncio.timeout(LONGEST_S):
            while not desk.jobs or any(job.state not in ENDED for job in desk.jobs.values()):
                await asyncio.sleep(0.2)
        for job in desk.jobs.values():
            print(f"\n{job.state.upper()} after {time.time() - began:.0f} s\n{job.result}")
    finally:
        following.cancel()
        await desk.close()
        sql(f"DELETE FROM jobs WHERE user_id = '{user}'; DELETE FROM users WHERE id = '{user}'")


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
