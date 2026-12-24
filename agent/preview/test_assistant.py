"""Free tests for the assistant and its fake tools: a scripted model, no waiting. Run: uv run pytest preview -q"""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

sys.path.insert(0, str(Path(__file__).parent))
from assistant import Assistant
from tools import WAIT, World, make_tools


class Script(BaseChatModel):
    """Plays back prepared model answers and keeps what it was shown."""
    steps: list
    seen: list

    @property
    def _llm_type(self):
        return "script"

    def bind_tools(self, tools, **_):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **_):
        self.seen.append(messages)
        step = self.steps.pop(0)
        m = AIMessage(step) if isinstance(step, str) else AIMessage("", tool_calls=[
            {"name": n, "args": a, "id": f"c{len(self.seen)}{i}"} for i, (n, a) in enumerate(step)])
        return ChatResult(generations=[ChatGeneration(message=m)])


def start(*steps, wait=0.0):
    model = Script(steps=list(steps), seen=[])
    return Assistant(model, World(wait=wait, now=datetime(2026, 12, 23, 9, 0))), model


async def all_of(events):
    return [e async for e in events]


def results(events):
    return [e["text"] for e in events if e["type"] == "result"]


def test_every_tool_waits_10_to_45_seconds():
    names = {t.name for t in make_tools(World())}
    assert names == set(WAIT) and len(names) == 8
    assert all(10 <= low < high <= 45 for low, high, _ in WAIT.values())


def test_reads_run_side_by_side():
    async def go():
        mira, _ = start([("check_email", {}), ("github_tool", {"action": "insights"}), ("meet_tool", {"action": "list"})], "Done.", wait=0.01)
        t = asyncio.get_running_loop().time()
        events = await all_of(mira.ask("Morning update"))
        took = asyncio.get_running_loop().time() - t
        assert len(results(events)) == 3 and took < 0.6                 # side by side, not in a row
        first_end = next(i for i, e in enumerate(events) if e["type"] == "result")
        assert len({e["id"] for e in events[:first_end] if e["type"] == "progress"}) == 3
    asyncio.run(go())


def draft_then_send():
    return [("draft_email", {"to": "priya@brightsmile.example", "subject": "Pricing", "body": "Hi"})], [("send_email", {"draft_id": "dr101"})]


def test_email_is_sent_only_after_yes():
    async def go():
        mira, _ = start(*draft_then_send(), "Sent.")
        ask = (await all_of(mira.ask("Email Priya")))[-1]
        assert ask["type"] == "approval" and ask["details"]["body"] == "Hi" and mira.world.sent == []
        await all_of(mira.decide({ask["id"]: True}))
        assert len(mira.world.sent) == 1 and mira.world.drafts == {}
    asyncio.run(go())


def test_claiming_sent_after_only_a_draft_is_caught():
    async def go():
        draft, send = draft_then_send()
        mira, model = start(draft, "Sent it to Priya.", send, "Sent.")
        assert (await all_of(mira.ask("Email Priya")))[-1]["type"] == "approval" and "never called" in model.seen[2][-1].text
        mira, _ = start(draft, "Sent.", "Sent.", "Sent.")               # a model that keeps lying
        assert "NOT sent" in (await all_of(mira.ask("Email Priya")))[-1]["text"] and not mira.world.sent
    asyncio.run(go())


def test_draft_needs_a_real_address():
    async def go():
        mira, _ = start([("draft_email", {"to": "Priya", "subject": "Hi", "body": "Hi"})], "I need the address.")
        assert "not an email address" in results(await all_of(mira.ask("Email Priya")))[0] and not mira.world.drafts
        mira, _ = start([("draft_email", {"to": "priyaa@example.com", "subject": "Hi", "body": "Hi"})], "I need the address.")
        assert "Find the real address" in results(await all_of(mira.ask("Email Priya")))[0] and not mira.world.drafts
    asyncio.run(go())


def test_no_and_changes_do_not_send():
    async def go():
        for answer in (False, "make it shorter"):
            mira, model = start(*draft_then_send(), "Okay.")
            ask = (await all_of(mira.ask("Email Priya")))[-1]
            events = await all_of(mira.decide({ask["id"]: answer}))
            assert mira.world.sent == [] and "NOT DONE" in results(events)[0]
            assert answer is False or answer in model.seen[-1][-1].content
    asyncio.run(go())


def test_two_approvals_at_once_and_a_read_that_runs_once():
    async def go():
        mira, _ = start([("slack_tool", {"action": "send", "channel": "#sales", "message": "On it"}), ("check_email", {}),
                         ("github_tool", {"action": "create_issue", "title": "Flaky test"})], "Done.")
        first = await all_of(mira.ask("Do these"))
        asks = [e for e in first if e["type"] == "approval"]
        assert len(asks) == 2 and mira.world.slack["sales"][-1]["from"] != "you"
        second = await all_of(mira.decide({asks[0]["id"]: True, asks[1]["id"]: False}))
        assert not [e for e in second if e["type"] == "progress" and e["tool"] == "check_email"]
        posted, created = mira.world.slack["sales"][-1]["from"] == "you", mira.world.issues[-1]["title"] == "Flaky test"
        assert posted != created and posted == (asks[0]["action"] == "Post this on Slack")
    asyncio.run(go())


def test_calendar_remembers_and_refuses_clashes():
    async def go():
        book = {"action": "book", "title": "Investor call", "start": "2026-12-24 11:30", "attendees": ["Karan Mehta"]}
        mira, _ = start([("meet_tool", book)], [("meet_tool", {**book, "start": "2026-12-24 16:00"})], [("meet_tool", {"action": "list"})], "Booked.")
        first = await all_of(mira.ask("Book it"))
        assert "clashes with Design review" in results(first)[0]
        rest = await all_of(mira.decide({first[-1]["id"]: True}))
        assert "Investor call" in [m["title"] for m in json.loads(results(rest)[-1])["meetings"]]
    asyncio.run(go())


def test_stopping_halfway_leaves_a_usable_conversation():
    async def go():
        mira, model = start([("search_web", {"query": "dentists"})], "Sure, dropped it.", wait=1)
        run = asyncio.create_task(all_of(mira.ask("Find dentists")))
        await asyncio.sleep(0.3)
        run.cancel()
        await asyncio.gather(run, return_exceptions=True)
        events = await all_of(mira.ask("Leave it"))
        assert events[-1]["text"] == "Sure, dropped it."
        assert [m.type for m in model.seen[-1]][-3:] == ["ai", "tool", "human"]
    asyncio.run(go())


# ---------- results with the real model ----------
# 2026-12-23, gpt-6-luna, laptop, home wifi, tool waits switched off. "Send Priya the pricing for 12 clinics, check Notion",
# in Punjabi, Hindi and English, 4 runs each:
#   effort none (used)   12/12 found the price, worked out Rs 76,500, drafted, asked for approval and sent. First words after 1.6-3.1 s.
#   effort low           12/12 as well. First words after 0.9-3.3 s, so no clear difference.
# - Known fault: 1 of 12 replies slipped into another script for a few words (Bengali inside Punjabi). With effort low, 1 of 12 too.
# - Before the prompt was tightened, one of our chats stopped after the draft and answered partly in Tamil and Gujarati.
# - The first words are too slow for voice (step 2 aims for about 1.1 s in total). 12 chats ran at once here, so one alone may be faster.
