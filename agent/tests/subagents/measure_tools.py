"""Paid. Compares ways to give an agent its tools when 12 apps are connected. Usage: measure_tools.py <model> [<model> ...]"""

import asyncio
import json
import statistics
import sys
import time

from fetch_tools import FULL
from front import CONNECTED, JOB_TOOLS, front_messages
from langchain.agents.middleware import ToolSearchMiddleware
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.rate_limiters import InMemoryRateLimiter

from apps import SHORT, Apps, make_tools, tools_of
from worker import PROMPT, Meter, make_worker, model

FULL_TOOLS = json.loads(FULL.read_text(encoding="utf-8"))
TASKS = [
    ("What did my accountant write about the GST return?", {"gmail"}, {"GMAIL_FETCH_EMAILS"}),
    ("Find a free half hour on Monday afternoon.", {"googlecalendar"}, {"GOOGLECALENDAR_FIND_FREE_SLOTS", "GOOGLECALENDAR_EVENTS_LIST"}),
    ("Add 'renew passport' to my to-do list.", {"googletasks"}, {"GOOGLETASKS_INSERT_TASK", "GOOGLETASKS_LIST_ALL_TASKS"}),
    ("Read my Notion page about the Goa trip and tell me the budget.", {"notion"}, {"NOTION_SEARCH_NOTION_PAGE"}),
    ("Tell Priya in the design channel on Slack that I will review the logo tonight.", {"slack"}, {"SLACK_FIND_CHANNELS", "SLACK_CHAT_POST_MESSAGE", "SLACK_FIND_USERS"}),
    ("Make a Linear issue for the login button being too small.", {"linear"}, {"LINEAR_LIST_LINEAR_TEAMS", "LINEAR_CREATE_LINEAR_ISSUE", "LINEAR_SEARCH_ISSUES"}),
    ("Find my October invoices file and email it to my accountant.", {"googledrive", "gmail"}, {"GOOGLEDRIVE_FIND_FILE", "GMAIL_FETCH_EMAILS"}),
    ("Log 450 rupees for lunch in my expenses spreadsheet.", {"googlesheets"}, {"GOOGLESHEETS_SEARCH_SPREADSHEETS"}),
    ("Which GitHub issues are assigned to me?", {"github"}, {"GITHUB_LIST_ISSUES_ASSIGNED_TO_THE_AUTHENTICATED_USER"}),
    ("Give me a Calendly link I can send to one client.", {"calendly"}, {"CALENDLY_WHO_AM_I", "CALENDLY_LIST_EVENT_TYPES"}),
    ("मेरे Todoist में आज क्या बाकी है?", {"todoist"}, {"TODOIST_GET_ALL_TASKS"}),
    ("Write my weekly goals into a new Google Doc: finish the GST return and book the dentist.", {"googledocs"}, {"GOOGLEDOCS_CREATE_DOCUMENT_MARKDOWN", "GOOGLEDOCS_SEARCH_DOCUMENTS"}),
]
gate = asyncio.Semaphore(4)


async def ask(chat, tools, messages, pace):
    if pace:
        await pace.aacquire()
    started = time.perf_counter()
    answer = await chat.bind_tools(tools).ainvoke(messages)
    return answer, time.perf_counter() - started


async def one_step(chat, pace, definitions, names, task):
    answer, seconds = await ask(chat, make_tools(names, definitions), [SystemMessage(PROMPT), HumanMessage(task)], pace)
    return {call["name"] for call in answer.tool_calls}, answer.usage_metadata["input_tokens"], seconds


async def search(chat, pace, task):
    apps, meter = Apps(), Meter(pace)
    names = tools_of(CONNECTED)
    worker = make_worker(chat, apps, CONNECTED, middleware=[ToolSearchMiddleware(searchable_tools=names), meter], limit=3)
    await worker.ainvoke({"messages": [HumanMessage(task)]})
    return set(apps.calls), meter.tokens, meter.seconds


async def picked(chat, front, pace, front_pace, definitions, task, needed, picks):
    if task not in picks:
        answer, seconds = await ask(front, JOB_TOOLS, front_messages(task), front_pace)
        apps = {app for call in answer.tool_calls if call["name"] == "start_job" for app in call["args"].get("apps", [])}
        picks[task] = {"apps": sorted(apps & set(CONNECTED)), "right": apps == needed, "enough": needed <= apps, "seconds": seconds}
    return await one_step(chat, pace, definitions, tools_of(picks[task]["apps"]), task)


async def run(label, way):
    rows, problem = [], ""

    async def one(task, needed, right):
        nonlocal problem
        async with gate:
            try:
                used, tokens, seconds = await way(task, needed)
                rows.append((bool(used & right), tokens, seconds))
            except Exception as error:
                rows.append((False, 0, 0))
                problem = str(error)[:150]

    await asyncio.gather(*(one(*task) for task in TASKS))
    good = [row for row in rows if row[1]]
    if not good:
        print(f"{label:32} impossible: {problem}")
        return
    tokens, seconds = (statistics.median(row[n] for row in good) for n in (1, 2))
    print(f"{label:32} right tool {sum(r[0] for r in rows):2}/{len(rows)}   input tokens {tokens:7.0f}   seconds {seconds:5.2f}   {problem}", flush=True)


async def main(names):
    front_pace = InMemoryRateLimiter(requests_per_second=0.9, max_bucket_size=3)
    front, picks, all_names = model("sarvam"), {}, tools_of(CONNECTED)
    print(f"{len(CONNECTED)} apps, {len(all_names)} tools")
    for name in names:
        chat, pace = model(name), front_pace if name == "sarvam" else None
        ways = {
            "all, full text": lambda t, _, c=chat, p=pace: one_step(c, p, FULL_TOOLS, all_names, t),
            "all, shortened": lambda t, _, c=chat, p=pace: one_step(c, p, SHORT, all_names, t),
            "picked apps, full text": lambda t, n, c=chat, p=pace: picked(c, front, p, front_pace, FULL_TOOLS, t, n, picks),
            "picked apps, shortened": lambda t, n, c=chat, p=pace: picked(c, front, p, front_pace, SHORT, t, n, picks),
            "search for tools, shortened": lambda t, _, c=chat, p=pace: search(c, p, t),
        }
        for label, way in ways.items():
            await run(f"{name}: {label}", way)
    print(f"picking apps (Sarvam): exact {sum(p['right'] for p in picks.values())}/{len(picks)}, all needed apps there {sum(p['enough'] for p in picks.values())}/{len(picks)}, "
          f"median {statistics.median(p['seconds'] for p in picks.values()):.2f} s")
    print("not exact:", {task: pick["apps"] for task, pick in picks.items() if not pick["right"]})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main(sys.argv[1:] or ["sarvam"]))
