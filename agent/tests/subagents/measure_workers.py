"""Paid. One sub-agent or several? Usage: measure_workers.py <model> [the ways to run, like 1 3]"""

import asyncio
import os
import statistics
import sys
import time

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.tools import tool

from apps import Apps
from worker import Meter, make_worker, model

ROUNDS = int(os.environ.get("ROUNDS", "3"))
SLOW = 1.0
LINKED = ("Read my accountant's email about the GST return, find the file she asks for, find when I am free on Monday, "
          "and save a draft reply with the file link and a time to meet.")
SEPARATE = {
    "notion": "What is the budget on my Notion page about the Goa trip?",
    "googletasks": "What is on my Google to-do list?",
    "slack": "Are there unread messages in the design channel on Slack?",
}
FACTS = {"notion": "20", "googletasks": "dentist", "slack": "logo"}
MANAGER = """You lead specialists, one per app. Give each one a complete instruction, because they cannot see the task or each other's results.
Do the user's task by calling them, then answer in one or two sentences. Never invent results."""


async def ask(worker, task):
    answer = await worker.ainvoke({"messages": [HumanMessage(task)]})
    return str(answer["messages"][-1].text)


def draft_is_right(apps):
    drafts = [str(args) for name, args in apps.done.values() if name == "GMAIL_CREATE_EMAIL_DRAFT"]
    if not drafts:
        print("    no draft saved, the agent paused before:", apps.asked or "nothing")
    return any("drive.example/f1" in draft and "meera@shahtax.example" in draft for draft in drafts)


async def linked_one(chat, meter):
    apps = Apps(SLOW)
    await ask(make_worker(chat, apps, ["gmail", "googledrive", "googlecalendar"], middleware=[meter]), LINKED)
    return draft_is_right(apps)


async def linked_no_send(chat, meter):
    apps = Apps(SLOW)
    await ask(make_worker(chat, apps, ["gmail", "googledrive", "googlecalendar"], middleware=[meter], may_send=False), LINKED)
    return draft_is_right(apps)


async def linked_team(chat, meter):
    apps = Apps(SLOW)

    def specialist(app):
        async def work(instruction: str) -> str:
            return await ask(make_worker(chat, apps, [app], middleware=[meter]), instruction)

        return tool(f"{app}_specialist", description=f"Works in the user's {app}. Give a complete instruction.")(work)

    manager = create_agent(chat, tools=[specialist(app) for app in ("gmail", "googledrive", "googlecalendar")], system_prompt=MANAGER, middleware=[meter])
    await ask(manager, LINKED)
    return draft_is_right(apps)


async def separate_one(chat, meter):
    text = await ask(make_worker(chat, Apps(SLOW), list(SEPARATE), middleware=[meter]), " Also: ".join(SEPARATE.values()))
    return all(fact in text.lower() for fact in FACTS.values())


async def separate_many(chat, meter):
    texts = await asyncio.gather(*(ask(make_worker(chat, Apps(SLOW), [app], middleware=[meter]), task) for app, task in SEPARATE.items()))
    return all(fact in text.lower() for fact, text in zip(FACTS.values(), texts, strict=True))


async def main(name, only):
    chat = model(name)
    pace = InMemoryRateLimiter(requests_per_second=0.9, max_bucket_size=8) if name == "sarvam" else None
    print(f"model: {name}, {ROUNDS} rounds each, every tool takes {SLOW} s")
    ways = {
        "steps that belong together, one worker": linked_one,
        "steps that belong together, manager and specialists": linked_team,
        "three separate tasks, one worker": separate_one,
        "three separate tasks, three workers at once": separate_many,
        "steps that belong together, one worker, no send tools": linked_no_send,
    }
    for part in only:
        label, way = list(ways.items())[int(part) - 1]
        rows = []
        for _ in range(ROUNDS):
            meter, started = Meter(pace), time.perf_counter()
            try:
                right = await way(chat, meter)
            except Exception as error:
                print("   ", type(error).__name__, str(error)[:200])
                right = False
            rows.append((right, time.perf_counter() - started, meter.calls, meter.tokens))
        seconds, calls, tokens = (statistics.median(row[n] for row in rows) for n in (1, 2, 3))
        print(f"{label:52} right {sum(r[0] for r in rows)}/{ROUNDS}   {seconds:5.1f} s   {calls:.0f} model calls   {tokens:.0f} tokens", flush=True)



if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main(sys.argv[1], sys.argv[2:] or "1234"))
