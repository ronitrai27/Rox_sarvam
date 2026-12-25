"""Asks OpenAI's Decisions API what a sentence needs: work or talk, which apps, may it send, one job or several. One request, typed answers."""

import asyncio
from functools import cache

from front import CONNECTED
from openai import AsyncOpenAI, OpenAIError

MODEL = "gpt-6-luna"
YES = 0.5
SURE = 0.8
LONGEST_WAIT = 1.0

APPS = {
    "gmail": "read, search, draft or send email in Gmail",
    "googlecalendar": "look at the calendar, find free time, create or change events, or send a meeting invite or time",
    "googletasks": "read or change the user's own to-do list, and is no other to-do app such as Todoist or Linear named",
    "googledocs": "read or write a Google Doc",
    "googledrive": "find or share a stored file, PDF or folder",
    "googlesheets": "read or change a spreadsheet",
    "notion": "read or write in Notion",
    "slack": "read or write in Slack or one of its channels",
    "linear": "read or change issues in Linear",
    "todoist": "use Todoist, and does the user say the name Todoist",
    "github": "read or change something on GitHub",
    "calendly": "get or make a Calendly booking link",
}
QUESTIONS = {
    "work": "Would the assistant have to open, search or change something in the user's own apps, such as their email, calendar, files, lists, booking links or team tools, to do this? "
            "What someone wrote to the user is in their email. General advice, jokes and small talk are not.",
    "send": "Would doing this reach another person or change a calendar: sending, replying, posting, inviting, sharing, or adding, moving or cancelling an event? "
            "Only looking, saving a draft, writing a private note, list, sheet or document, or creating a task or issue is not.",
    "linked": "Does the request have two or more steps where a later step uses what an earlier step finds, such as checking a calendar and then sending a time from it?",
    "several": "Does the request contain two or more goals that have nothing to do with each other, so each could be done alone?",
}


@cache
def client():
    return AsyncOpenAI(timeout=10, max_retries=0)


def questions():
    asked = dict(QUESTIONS) | {f"app_{app}": f"To do this request, does the assistant need to {what}?" for app, what in APPS.items()}
    return [{"type": "predicate", "name": name, "instructions": text} for name, text in asked.items()]


def combine(jobs, apps, send, answer):
    """Sarvam starts the jobs. The decision may only join linked jobs, add an app it is sure about, and allow more asking."""
    if not jobs:
        return 0, set(), False
    linked = answer["chance"]["linked"] > SURE and answer["chance"]["several"] <= YES
    surely = {app for app in CONNECTED if answer["chance"][f"app_{app}"] > SURE}
    return 1 if linked else jobs, apps | surely, send or answer["send"]


async def check(jobs, apps, send, deciding):
    """Waits a moment for the decision. If it is late or fails, Sarvam's own answer stands."""
    try:
        return combine(jobs, apps, send, await asyncio.wait_for(deciding, LONGEST_WAIT))
    except (TimeoutError, OpenAIError):
        return jobs, apps, send


async def decide(said):
    answer = await client().decisions.create(model=MODEL, input=said, questions=questions())
    chance = {a.name: a.probability for a in answer.answers if a.type == "predicate"}
    return {
        "work": chance["work"] > YES,
        "apps": {app for app in CONNECTED if chance[f"app_{app}"] > YES},
        "send": chance["send"] > YES,
        "several": chance["several"] > YES and chance["linked"] <= YES,
        "chance": chance,
    }
