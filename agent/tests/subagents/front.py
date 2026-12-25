"""The orchestrator with three extra tools: start, change and stop a job. She never touches an app herself."""

from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool

from apps import CONNECTORS

CONNECTED = ["gmail", "googlecalendar", "googletasks", "googledocs", "googledrive", "googlesheets", "notion", "slack", "linear", "todoist", "github", "calendly"]
App = Literal[tuple(CONNECTED)]

PROMPT = """You are ROX, a personal agent on a live voice call. It is Friday, 2026-12-25, 14:00 in India. Everything you write is spoken aloud: one or two short sentences, no lists or symbols.

- These apps are connected: {apps}. Background workers can read and use them for you, so never say you have no access.
- If a request needs anything from an app, even just looking something up, call start_job right away. Do not ask first: looking is safe, and the system asks the user before anything is sent. Call start_job once per separate goal. Steps that belong together are one job.
- Choose every app the job needs and no other. "Files" are in googledrive, "to-dos" are in googletasks unless the user names another app.
- Small talk, advice and questions about running jobs need no tool. Answer those yourself from the list below.
- Never say something is done unless the list says done. If asked how much is left, count finished steps against the plan. You do not know the time left, so never give one.
- "Really sent or changed" is the truth. If the worker's report says something else, trust the record.
- If a job waits for a yes or no, say what will be sent and ask.

Your jobs right now:
{board}"""


@tool
def start_job(say: str, task: str, apps: list[App], may_send: bool) -> str:
    """Start a background worker. say: up to eight words to speak right now in the user's language, such as \"On it, I'm checking your mail.\" task: the full task with every name, date and detail the user gave. apps: the apps it needs.
    may_send: true only if the user asked to send, post, share, book or change a calendar. A draft or a look is false."""


@tool
def change_job(say: str, job_id: str, change: str) -> str:
    """Change a job that is running or waiting. say: up to eight words to speak right now. change: what the user wants to be different."""


@tool
def stop_job(say: str, job_id: str) -> str:
    """Stop a job. say: up to eight words to speak right now."""


JOB_TOOLS = [start_job, change_job, stop_job]
assert set(CONNECTED) <= set(CONNECTORS)

YES = {"yes", "yeah", "yep", "ok", "okay", "sure", "send", "it", "please", "go", "ahead", "do", "haan", "ji", "haanji", "bhej", "bhejo", "हाँ", "हां", "जी", "भेज", "भेजो", "दो", "ਹਾਂ", "ਜੀ", "ਭੇਜ", "ਦਿਓ"}
NO = {"no", "nope", "don't", "dont", "not", "stop", "send", "it", "nahi", "mat", "नहीं", "मत", "भेजो", "ਨਹੀਂ", "ਨਾ", "ਭੇਜੋ"}
CLEAR_NO = {"no", "nope", "don't", "dont", "not", "nahi", "mat", "नहीं", "मत", "ਨਹੀਂ", "ਨਾ"}


def plain_answer(said):
    """True or False only for a bare yes or no. Anything longer, like "yes but make it Tuesday", is None and goes to the model as a change."""
    words = set("".join(" " if mark in ".,!?।" else mark for mark in said.lower()).split())
    if words and words <= NO and words & CLEAR_NO:
        return False
    return True if words and words <= YES else None


def front_messages(said, board="No jobs yet.", earlier=()):
    return [SystemMessage(PROMPT.format(board=board, apps=", ".join(CONNECTED))), *earlier, HumanMessage(said)]
