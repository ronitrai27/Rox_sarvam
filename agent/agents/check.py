"""A second look at the jobs ROX wants to start, by OpenAI's Decisions API. It may join linked jobs, add an app it is sure about, and
allow a job to ask for a yes. It never gives the yes. If it is late or down, ROX's own choice stands."""

import asyncio
import os
from functools import cache
from typing import Any

from openai import AsyncOpenAI, OpenAIError

MODEL = "gpt-6-luna"
SURE = 0.8
LONGEST_WAIT_S = 1.0

NEEDS = {
    "web": "look up facts, news, prices, places, jobs, companies, films or anything else on the internet",
    "computer": "open one certain website or page and look at it, use it, judge it or fill in a form there",
    "gmail": "read, search, draft or send email in Gmail",
    "googlecalendar": "look at the calendar, find free time, create or change events, or send a meeting invite or time",
    "googletasks": "read or change the user's own to-do list, and is no other to-do app such as Linear named",
    "notion": "read or write in Notion",
    "slack": "read or write in Slack or one of its channels",
    "linear": "read or change issues in Linear",
    "calendly": "get or make a Calendly booking link",
}
SEND = (
    "Would doing this reach another person or change a calendar: sending, replying, posting, inviting, sharing, or adding, moving or "
    "cancelling an event? Only looking, saving a draft, writing a private note, list or document, or creating a task or issue is not."
)
LINKED = (
    "Does the request have two or more steps where a later step uses what an earlier step finds, such as checking a calendar and then "
    "sending a time from it?"
)
SEVERAL = "Does the request contain two or more goals that have nothing to do with each other, so each could be done alone?"


@cache
def client() -> AsyncOpenAI:
    return AsyncOpenAI(timeout=5, max_retries=0)


async def decide(said: str, apps: list[str]) -> dict[str, float]:
    asked = {"send": SEND, "linked": LINKED, "several": SEVERAL}
    asked |= {app: f"To do this request, does the assistant need to {NEEDS[app]}?" for app in apps if app in NEEDS}
    questions = [{"type": "predicate", "name": name, "instructions": text} for name, text in asked.items()]
    answer = await client().decisions.create(model=MODEL, input=said, questions=questions)
    return {part.name: part.probability for part in answer.answers if part.type == "predicate"}


def combine(jobs: list[dict[str, Any]], chance: dict[str, float]) -> list[dict[str, Any]]:
    if len(jobs) > 1 and chance["linked"] > SURE and chance["several"] <= 0.5:
        jobs = [
            {
                "title": jobs[0]["title"],
                "task": " Then: ".join(job["task"] for job in jobs),
                "apps": list(dict.fromkeys(app for job in jobs for app in job["apps"])),
                "may_send": any(job["may_send"] for job in jobs),
            }
        ]
    if len(jobs) == 1:
        sure = [app for app in NEEDS if chance.get(app, 0) > SURE]
        jobs = [jobs[0] | {"apps": list(dict.fromkeys([*jobs[0]["apps"], *sure])), "may_send": jobs[0]["may_send"] or chance["send"] > 0.5}]
    return jobs


async def check(said: str, jobs: list[dict[str, Any]], apps: list[str]) -> list[dict[str, Any]]:
    if not os.environ.get("OPENAI_API_KEY"):
        return jobs
    try:
        return combine(jobs, await asyncio.wait_for(decide(said, apps), LONGEST_WAIT_S))
    except (TimeoutError, OpenAIError, KeyError):
        return jobs
