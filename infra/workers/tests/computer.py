"""One real job on ROX's own computer, from the task to the report. Costs a few model calls and about a minute of a computer.

Start the stack and the worker first, then from infra/workers/:  uv run --env-file ../../.env python tests/computer.py "your task" [yes|no]
yes or no is the answer if ROX asks before it sends something. It makes a user for the test and deletes it afterwards.
"""

import asyncio
import json
import sys
import time

from live import Person, sql

LONGEST_S = 200


async def main(task: str, answer: str = "no") -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    person, began, shown = Person(), time.time(), 0
    following = asyncio.create_task(person.follow())
    try:
        job = await person.start(task, ["computer"])
        async with asyncio.timeout(LONGEST_S):
            while True:
                await asyncio.sleep(0.2)
                new, shown = person.events[shown:], len(person.events)
                for event in new:
                    kind, data = event["kind"], event.get("data", {})
                    print(f"{time.time() - began:6.1f} s  {kind:12} {json.dumps(data, ensure_ascii=False)[:420]}")
                    if kind == "asking":
                        await person.http.post(f"/v1/jobs/{job}/answers", json={"call": data["call"], "yes": answer == "yes"})
                    if kind in ("done", "failed"):
                        print(f"\n{data.get('result') or data.get('error')}")
                        return
    finally:
        following.cancel()
        await asyncio.sleep(3)
        left = sql(f"SELECT count(*) FROM computers WHERE user_id = '{person.id}'")
        print(f"\ncomputers left on: {left}, tokens: {sql(f"SELECT max(tokens) FROM jobs WHERE user_id = '{person.id}'")}")
        sql(f"DELETE FROM jobs WHERE user_id = '{person.id}'; DELETE FROM users WHERE id = '{person.id}'")
        await person.http.aclose()


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
