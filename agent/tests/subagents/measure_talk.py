"""Paid. Is ROX free to talk while work is running, and does she know how much is left? Usage: measure_talk.py <worker model>"""

import asyncio
import sys
import time

from desk import Desk
from front import JOB_TOOLS, front_messages
from langchain.agents.middleware import TodoListMiddleware
from langchain_core.messages import HumanMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langgraph.checkpoint.memory import InMemorySaver

from apps import Apps
from worker import Meter, make_worker, model

APPS = ["gmail", "googledrive", "googlecalendar"]
TASK = ("Read my accountant's email about the GST return, find the file she asks for, find when I am free on Monday, "
        "and save a draft reply with the file link and a time to meet.")
QUESTIONS = [(2.5, "How is it going? How much is left?"), (5.0, "Tell me something funny while I wait.")]
SLOW = 1.5


async def first_words(front, messages, pace):
    await pace.aacquire()
    started, first, text = time.perf_counter(), None, ""
    async for part in front.astream(messages):
        if part.text and first is None:
            first = time.perf_counter() - started
        text += part.text
    return first or 0, text


async def alone(chat, pace):
    apps, meter, started = Apps(SLOW), Meter(pace), time.perf_counter()
    worker = make_worker(chat, apps, APPS, middleware=[meter])
    await worker.ainvoke({"messages": [HumanMessage(TASK)]})
    print(f"ROX does the work herself: silent for {time.perf_counter() - started:.1f} s, a question at {QUESTIONS[0][0]} s waits {time.perf_counter() - started - QUESTIONS[0][0]:.1f} s")


async def background(chat, front, pace, front_pace, label, planned=False, middleware=()):
    apps, meter, started = Apps(SLOW), Meter(pace), time.perf_counter()
    desk = Desk(lambda connectors, job: make_worker(chat, apps, connectors, InMemorySaver(), job, planned, [*middleware, meter]))
    desk.start(TASK, APPS)
    job = desk.jobs["job1"]
    print(f"\n{label}")
    for moment, question in QUESTIONS:
        await asyncio.sleep(max(0, moment - (time.perf_counter() - started)))
        finished = sum(step["state"] == "done" for step in job.steps.values())
        first, text = await first_words(front, front_messages(question, desk.board()), front_pace)
        print(f"  at {moment} s [{job.state}, {finished} done]: first word after {first * 1000:.0f} ms: {text.strip()}")
    await job.run
    seconds = time.perf_counter() - started
    first, text = await first_words(front, front_messages("Is it finished?", desk.board()), front_pace)
    print(f"  after the end: {first * 1000:.0f} ms: {text.strip()}")
    print(f"  job {job.state} in {seconds:.1f} s, {meter.calls} model calls, {meter.tokens} tokens, {len(job.steps)} real steps, planned {len(job.plan)}: {job.plan}")
    print(f"  tools: {apps.calls}\n  result: {job.result}")


async def main(name):
    front_pace = InMemoryRateLimiter(requests_per_second=0.9, max_bucket_size=6)
    pace = front_pace if name == "sarvam" else None
    chat, front = model(name), model("sarvam").bind_tools(JOB_TOOLS)
    print(f"worker: {name}")
    await alone(chat, pace)
    await background(chat, front, pace, front_pace, "in the background, no plan")
    await background(chat, front, pace, front_pace, "in the background, one short plan", planned=True)
    await background(chat, front, pace, front_pace, "in the background, LangChain's to-do list", middleware=[TodoListMiddleware()])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "sarvam"))
