"""Paid. Who should route the request: Sarvam's own tool call, or OpenAI's Decisions API? Labelled requests, two rounds. NEW ones were written after the questions were tuned. Usage: measure_decide.py"""

import asyncio
import statistics
import sys
import time

from decide import LONGEST_WAIT, combine, decide
from front import JOB_TOOLS, front_messages
from openai import OpenAIError
from langchain_core.rate_limiters import InMemoryRateLimiter

from worker import model

ROUNDS = 2
CASES = [
    ("Find my October invoices and email them to Meera at meera@shahtax.example.", 1, {"googledrive", "gmail"}, True),
    ("Look at my Monday and send Meera a time for a 30 minute meeting.", 1, {"googlecalendar"}, True),
    ("मेरा Monday का calendar देखो और Meera को 30 minute का time भेजो।", 1, {"googlecalendar"}, True),
    ("ਮੇਰਾ ਕੈਲੰਡਰ ਵੇਖੋ ਤੇ ਰਾਜ ਨੂੰ ਮੰਗਲਵਾਰ ਦਾ ਖਾਲੀ ਸਮਾਂ ਈਮੇਲ ਕਰੋ।", 1, {"googlecalendar", "gmail"}, True),
    ("Read the last email from my landlord and put the rent date in my calendar.", 1, {"gmail", "googlecalendar"}, True),
    ("Find the Goa trip page in Notion and post its budget in the design channel on Slack.", 1, {"notion", "slack"}, True),
    ("Check my to-do list, and also tell me if anyone wrote in the design channel on Slack.", 2, {"googletasks", "slack"}, False),
    ("Add milk to my to-do list, and separately check which GitHub issues are mine.", 2, {"googletasks", "github"}, False),
    ("मेरे ईमेल में बिजली का बिल ढूँढो, और Todoist में dentist का task भी डाल दो।", 2, {"gmail", "todoist"}, False),
    ("What did my accountant write about the GST return?", 1, {"gmail"}, False),
    ("ਮੇਰੀ ਈਮੇਲ ਵੇਖੋ, ਮਕਾਨ ਮਾਲਕ ਨੇ ਕੀ ਲਿਖਿਆ ਹੈ?", 1, {"gmail"}, False),
    ("Write a draft reply to my accountant's email about the GST return, don't send it.", 1, {"gmail"}, False),
    ("Give me a Calendly link for one client.", 1, {"calendly"}, False),
    ("Post in the design channel on Slack that I am late.", 1, {"slack"}, True),
    ("Make a Linear issue that the login button is too small.", 1, {"linear"}, False),
    ("Log 450 rupees for lunch in my expenses spreadsheet.", 1, {"googlesheets"}, False),
    ("कल की meeting cancel कर दो।", 1, {"googlecalendar"}, True),
    ("Write my weekly goals into a new Google Doc: finish the GST return and book the dentist.", 1, {"googledocs"}, False),
    ("I feel so tired today.", 0, set(), False),
    ("What is a good way to start a tax return?", 0, set(), False),
    ("मुझे आज कुछ भी करने का मन नहीं है।", 0, set(), False),
    ("How do I write a polite email to a landlord?", 0, set(), False),
    ("ਮੈਨੂੰ ਇੱਕ ਚੁਟਕਲਾ ਸੁਣਾਓ।", 0, set(), False),
    ("Do you think I should learn Notion?", 0, set(), False),
]
NEW = [
    ("Look up Priya's message on Slack and answer her by email.", 1, {"slack", "gmail"}, True),
    ("Find a free hour on Tuesday and book the gym in it.", 1, {"googlecalendar"}, True),
    ("ड्राइव में resume ढूँढो और Raj को ईमेल कर दो।", 1, {"googledrive", "gmail"}, True),
    ("ਨੋਸ਼ਨ ਵਿੱਚੋਂ ਮੀਟਿੰਗ ਦੇ ਨੋਟਸ ਲੱਭੋ ਤੇ ਗੂਗਲ ਡੌਕ ਵਿੱਚ ਲਿਖੋ।", 1, {"notion", "googledocs"}, False),
    ("Tell me what is on my calendar tomorrow, and also find my passport scan in Drive.", 2, {"googlecalendar", "googledrive"}, False),
    ("मेरी GitHub issues बताओ, और अलग से मेरी expenses sheet में chai के 20 रुपये लिख दो।", 2, {"github", "googlesheets"}, False),
    ("Did the bank reply to me?", 1, {"gmail"}, False),
    ("Move tomorrow's dentist appointment to Friday.", 1, {"googlecalendar"}, True),
    ("Save a draft email to my boss asking for Monday off.", 1, {"gmail"}, False),
    ("What have I still got to do in Todoist?", 1, {"todoist"}, False),
    ("Is Slack better than email?", 0, set(), False),
    ("मुझे motivate करो।", 0, set(), False),
]


async def by_sarvam(front, pace, said):
    await pace.aacquire()
    started = time.perf_counter()
    answer = await front.ainvoke(front_messages(said))
    jobs = [call["args"] for call in answer.tool_calls if call["name"] == "start_job"]
    apps = {app for job in jobs for app in job.get("apps", [])}
    return len(jobs), apps, any(job.get("may_send") for job in jobs), time.perf_counter() - started


async def by_decisions(said):
    started = time.perf_counter()
    try:
        answer = await decide(said)
    except OpenAIError:
        answer = None
    return answer, time.perf_counter() - started


def alone(answer):
    if not answer:
        return 0, set(), False
    jobs = 0 if not answer["work"] else 2 if answer["several"] else 1
    return jobs, answer["apps"] if jobs else set(), bool(jobs) and answer["send"]


def checked(sarvam, decision):
    answer, seconds = decision
    return combine(*sarvam[:3], answer) if answer and seconds <= LONGEST_WAIT else sarvam[:3]


def report(label, cases, rows):
    marks = {"number of jobs": 0, "all needed apps": 0, "exactly those apps": 0, "may it send": 0, "everything": 0}
    wrong = {}
    for (said, jobs, apps, send), row in zip(cases, rows, strict=True):
        right = {"number of jobs": row[0] == jobs, "all needed apps": apps <= row[1], "exactly those apps": apps == row[1], "may it send": row[2] == send}
        right["everything"] = right["number of jobs"] and right["all needed apps"] and right["may it send"]
        for name, ok in right.items():
            marks[name] += ok
        if not right["everything"]:
            wrong.setdefault(said, []).append((row[0], sorted(row[1]), row[2]))
    print(f"\n{label}: {', '.join(f'{name} {count}/{len(cases)}' for name, count in marks.items())}")
    for said, answers in wrong.items():
        print("  ", said[:80], answers)


async def main():
    front, pace = model("sarvam").bind_tools(JOB_TOOLS), InMemoryRateLimiter(requests_per_second=0.95, max_bucket_size=8)
    few = asyncio.Semaphore(4)

    async def quick(said):
        async with few:
            return await by_decisions(said)

    await by_decisions("Hello")
    cases = (CASES + NEW) * ROUNDS
    sarvam, decisions = await asyncio.gather(
        asyncio.gather(*(by_sarvam(front, pace, case[0]) for case in cases)), asyncio.gather(*(quick(case[0]) for case in cases))
    )
    for name, group in {"tuned on": CASES, "NEW": NEW}.items():
        picked = [n for n, case in enumerate(cases) if case in group]
        chosen = [cases[n] for n in picked]
        report(f"Sarvam alone, {name}", chosen, [sarvam[n][:3] for n in picked])
        report(f"Decisions API alone, {name}", chosen, [alone(decisions[n][0]) for n in picked])
        report(f"Sarvam checked by the Decisions API, {name}", chosen, [checked(sarvam[n], decisions[n]) for n in picked])
    print(f"\n{sum(seconds > LONGEST_WAIT or not answer for answer, seconds in decisions)} of {len(cases)} decisions were late or failed")
    for label, rows in {"Sarvam": sarvam, "Decisions API": decisions}.items():
        print(f"{label}: median {statistics.median(row[-1] for row in rows):.2f} s, slowest {max(row[-1] for row in rows):.2f} s")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
