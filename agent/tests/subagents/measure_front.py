"""Paid. Does ROX hand over the right work, and only when there is work? Usage: measure_front.py"""

import asyncio
import sys
import time

from front import JOB_TOOLS, front_messages
from langchain_core.rate_limiters import InMemoryRateLimiter

from worker import model

RUNNING = ("job1 [running] Draft a reply to the accountant | 12 seconds so far | now: GOOGLEDRIVE_FIND_FILE | finished steps: GMAIL_FETCH_EMAILS"
           " | the plan: Read the email; Find the file; Check the calendar; Save the draft")
WAITING = "job1 [waiting] Email Meera | WAITING FOR A YES OR NO: GMAIL_SEND_EMAIL {'recipient_email': 'meera@shahtax.example', 'body': 'You get the invoices on Monday.'}"
CASES = [
    ("Find my October invoices and email them to Meera.", "No jobs yet.", ["start_job"]),
    ("Check my to-do list, and also tell me if anyone wrote in the design channel on Slack.", "No jobs yet.", ["start_job", "start_job"]),
    ("मेरा Monday का calendar देखो और Meera को 30 minute का time भेजो।", "No jobs yet.", ["start_job"]),
    ("ਮੇਰੀ ਈਮੇਲ ਵੇਖੋ, ਮਕਾਨ ਮਾਲਕ ਨੇ ਕੀ ਲਿਖਿਆ ਹੈ?", "No jobs yet.", ["start_job"]),
    ("Write a draft reply to my accountant about the GST return.", "No jobs yet.", ["start_job"]),
    ("Post in the design channel that I am late.", "No jobs yet.", ["start_job"]),
    ("I feel so tired today.", "No jobs yet.", []),
    ("What is a good way to start a tax return?", "No jobs yet.", []),
    ("How much is left?", RUNNING, []),
    ("Actually, make that reply very short.", RUNNING, ["change_job"]),
    ("Forget it, stop that.", RUNNING, ["stop_job"]),
    ("What are you waiting for?", WAITING, []),
    ("Change it to Tuesday.", WAITING, ["change_job"]),
    ("Yes, but make it Tuesday.", WAITING, ["change_job"]),
]

SENDS = ("email them", "भेजो", "Post in")


async def main():
    front, pace = model("sarvam").bind_tools(JOB_TOOLS), InMemoryRateLimiter(requests_per_second=0.9, max_bucket_size=4)

    async def one(said, board, wanted):
        await pace.aacquire()
        started = time.perf_counter()
        answer = await front.ainvoke(front_messages(said, board))
        calls = [call["name"] for call in answer.tool_calls]
        sends = [call["args"].get("may_send") for call in answer.tool_calls if call["name"] == "start_job"]
        right = calls == wanted and all(send == any(word in said for word in SENDS) for send in sends)
        print(f"{'ok ' if right else 'BAD'} {time.perf_counter() - started:4.2f} s  {said} -> {calls} {sends or ''} {[c['args'] for c in answer.tool_calls] if not right else ''} | says: {[c['args'].get('say') for c in answer.tool_calls] or answer.text.strip()[:140]}")
        return right, all(call["args"].get("say") for call in answer.tool_calls) if calls else None

    results = [result for _ in range(2) for result in await asyncio.gather(*(one(*case) for case in CASES))]
    spoke = [said for _, said in results if said is not None]
    print(f"right {sum(right for right, _ in results)}/{len(results)}, spoke while starting work {sum(spoke)}/{len(spoke)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
