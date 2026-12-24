"""Free tests for the main agent, its background jobs and the voice logic: scripted models, fake voice, no network.
Run: uv run pytest preview -q"""

import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from assistant import Assistant
from background import Desk
from conversation import Conversation, Line, cut_sentences, is_listening_noise, script_language, spoken_language, yes_or_no
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from talker import Talker
from test_assistant import Script
from tools import World


class Mind(Script):
    """The main agent's model: answers with the last rule whose words are in the last message."""
    rules: list

    def _generate(self, messages, stop=None, run_manager=None, **_):
        self.seen.append(messages)
        last = next(m.text for m in reversed(messages) if m.type == "human")
        text, calls = next(((t, c) for words, t, c in reversed(self.rules) if words in last), ("Okay.", []))
        used = messages[-1].type == "tool"
        m = AIMessage(text, tool_calls=[] if used else [{"name": n, "args": a, "id": f"t{len(self.seen)}{i}"} for i, (n, a) in enumerate(calls)])
        return ChatResult(generations=[ChatGeneration(message=m)])


class FakeTTS:
    """40 ms of sound per word."""
    def __init__(self):
        self.said = []

    async def say(self, text, _language):
        self.said.append(text)
        await asyncio.sleep(0)
        yield b"\1\1" * 640 * len(text.split())


class FakeSpeaker:
    """Plays 10 times faster than real."""
    queued_duration = 0.0
    played = cleared = 0

    def clear_queue(self):
        self.cleared += 1

    async def capture_frame(self, _frame):
        self.played += 1
        await asyncio.sleep(0.002)

    async def wait_for_playout(self):
        await asyncio.sleep(0)


class Ears:
    agent_talking = False


class Live:
    """One conversation with everything faked. you() is a whole turn, as the ears would report it."""

    def __init__(self, rules, *worker, wait=0.0):
        self.events, self.now, self.n = [], 100.0, 0
        self.world = World(wait=wait, now=datetime(2026, 12, 23, 9, 0))
        self.worker = Script(steps=list(worker), seen=[])
        self.desk = Desk(lambda j, w: self.talk.on_job(j, w), self.world, lambda w: Assistant(self.worker, w), clock=lambda: self.now)
        self.mind = Mind(steps=[], seen=[], rules=rules)
        self.speaker, self.tts, self.ears = FakeSpeaker(), FakeTTS(), Ears()
        self.talk = Conversation(self.ears, self.speaker, self.tts, Talker(self.desk, self.mind), self.events.append, "en-IN", clock=lambda: self.now)

    async def __aenter__(self):
        self.task = asyncio.create_task(self.talk.run())
        await asyncio.sleep(0.01)
        return self

    async def __aexit__(self, *_):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    def start_speaking(self):
        self.n += 1
        self.talk.on_ears({"type": "speech", "turn": self.n, "barge_in": self.ears.agent_talking})

    def pause(self, text):
        self.talk.on_ears({"type": "text", "turn": self.n, "text": text, "final": True, "language": "en-IN"})

    def end(self, text):
        self.talk.on_ears({"type": "turn", "turn": self.n, "text": text, "language": "en-IN", "barge_in": False, "ms": {"end": 600}})

    def you(self, text):
        self.start_speaking()
        self.pause(text)
        self.end(text)

    async def until(self, check, seconds=3):
        async with asyncio.timeout(seconds):
            while not check():
                await asyncio.sleep(0.005)

    async def silence(self):
        await self.until(lambda: self.talk.now is None)

    def heard(self):
        return [e["text"] for e in self.events if e["type"] == "agent"]


def run(coro):
    asyncio.run(coro)


LONG = "One two three four five six seven eight nine ten. " * 6


def test_you_can_talk_while_a_job_runs():
    async def go():
        rules = [("inbox", "On it.", [("start_job", {"job": "Check the inbox"})]), ("doing", "Reading your email.", []), ("finished", "Two new emails.", [])]
        async with Live(rules, [("check_email", {})], "Two unread.", wait=0.02) as c:
            c.you("What's in my inbox?")
            await c.until(lambda: c.desk.jobs and c.desk.jobs["job1"].steps)
            await c.silence()
            c.you("What are you doing?")
            await c.silence()
            assert c.heard() == ["On it.", "Reading your email."] and c.desk.jobs["job1"].state == "running"
            assert "Check the inbox" in c.mind.seen[-1][0].text                 # the live board is in its prompt
            await c.until(lambda: c.desk.jobs["job1"].state == "done")
            c.now += 1
            await c.until(lambda: "Two new emails." in c.heard())               # the result comes back by itself
    run(go())


def test_early_reply_is_held_and_starts_no_job():
    async def go():
        rules = [("Email Priya", "On it.", [("start_job", {"job": "Email Priya"})]), ("Karan too", "Both then.", [])]
        async with Live(rules, "Done.") as c:
            c.start_speaking()
            c.pause("Email Priya")
            await asyncio.sleep(0.1)
            assert c.tts.said[-1] == "On it." and c.speaker.played == 0 and not c.desk.jobs     # ready, silent, nothing started
            c.talk.on_ears({"type": "resume", "turn": 1})
            c.pause("Email Priya and Karan too")
            c.end("Email Priya and Karan too")
            await c.silence()
            assert c.heard() == ["Both then."] and not c.desk.jobs
    run(go())


def test_early_reply_is_used_when_you_were_done():
    async def go():
        async with Live([("Hello", "Hi there.", [])]) as c:
            c.start_speaking()
            c.pause("Hello")
            await asyncio.sleep(0.05)
            c.end("Hello")
            await c.silence()
            assert len([m for m in c.mind.seen if "Hello" in m[-1].text]) == 1 and c.heard() == ["Hi there."]
    run(go())


def test_cough_or_haan_lets_her_go_on():
    async def go():
        async with Live([("story", LONG, [])]) as c:
            c.you("Tell me a story")
            await c.until(lambda: c.talk.mouth.line and c.talk.mouth.line.pos > 20000)
            c.start_speaking()
            at = c.talk.mouth.line.pos
            await asyncio.sleep(0.05)
            assert c.talk.mouth.line.pos == at and c.speaker.cleared            # silent while you make a sound
            c.talk.on_ears({"type": "noise", "turn": 2})
            await c.until(lambda: c.talk.mouth.line.pos > at + 5000)
            c.you("haan")
            await c.silence()
            assert len(c.heard()) == 6 and len(c.talk.history) == 2
    run(go())


def test_interrupted_she_remembers_only_what_you_heard():
    async def go():
        async with Live([("story", LONG, []), ("Stop", "Sure.", [])]) as c:
            c.you("Tell me a story")
            await c.until(lambda: c.talk.mouth.line and c.talk.mouth.line.pos > 20000)
            c.you("Stop please")
            await c.silence()
            said = c.talk.history[1].text
            assert 10 < len(said) < 150 and LONG.startswith(said)
            assert c.heard()[-1] == "Sure." and "interrupted you" in c.mind.seen[-1][0].text
    run(go())


SEND = ([("draft_email", {"to": "priya@brightsmile.example", "subject": "Pricing", "body": "Hi"})], [("send_email", {"draft_id": "dr101"})], "Sent.")
EMAIL = [("Email Priya", "On it.", [("start_job", {"job": "Email Priya"})]), ("said yes", "Sending.", []), ("needs the founder", "To Priya, pricing. Send it?", []),
         ("finished", "It's sent.", []), ("weather", "Sunny.", [])]


@pytest.mark.parametrize("small_talk", [False, True])
def test_spoken_yes_sends_but_only_right_after_the_question(small_talk):
    async def go():
        async with Live(EMAIL, *SEND) as c:
            c.you("Email Priya")
            await c.until(lambda: c.desk.jobs and c.desk.jobs["job1"].approval)
            await c.silence()
            c.now += 1
            await c.until(lambda: "Send it?" in c.heard())
            await c.silence()
            if small_talk:
                c.you("How is the weather?")
                await c.silence()
                c.you("ok")                                                     # about the weather, not the email
                await c.silence()
                assert not c.world.sent and c.heard().count("Send it?") == 2    # so she asks again
            c.you("Haan bhej do")
            await c.until(lambda: c.world.sent)
            await c.silence()
            c.now += 1
            await c.until(lambda: "It's sent." in c.heard())
    run(go())


def test_yes_before_hearing_the_question_sends_nothing():
    async def go():
        rules = [EMAIL[0], ("needs the founder", LONG, [])]
        async with Live(rules, *SEND) as c:
            c.you("Email Priya")
            await c.until(lambda: c.desk.jobs and c.desk.jobs["job1"].approval)
            await c.silence()
            c.now += 1
            await c.until(lambda: c.talk.mouth.line and c.talk.mouth.line.pos > 2000)
            c.you("ok")
            await c.silence()
            assert not c.world.sent and len(c.heard()) == 7                     # she just went on
    run(go())


def test_old_approve_button_does_nothing():
    async def go():
        async with Live(EMAIL, *SEND) as c:
            c.you("Email Priya")
            await c.until(lambda: c.desk.jobs and c.desk.jobs["job1"].approval)
            c.talk.decide("job1", "another-draft", True)
            assert c.desk.jobs["job1"].approval
            c.talk.decide("job1", c.desk.jobs["job1"].approval["id"], True)
            await c.until(lambda: c.world.sent)
    run(go())


def test_change_and_cancel_a_running_job():
    async def go():
        rules = [("inbox", "On it.", [("start_job", {"job": "Check the inbox"})]), ("Only Priya", "Okay.", [("update_job", {"job_id": "job1", "change": "Only Priya"})]),
                 ("Leave", "Dropped.", [("cancel_job", {"job_id": "job1"})])]
        async with Live(rules, [("check_email", {})], [("check_email", {"search": "Priya"})], "x", wait=0.05) as c:
            c.you("Check my inbox")
            await c.until(lambda: c.desk.jobs and c.desk.jobs["job1"].steps)
            c.you("Only Priya")
            await c.until(lambda: len(c.worker.seen) == 2)
            assert "Only Priya" in c.worker.seen[-1][-1].text and c.desk.jobs["job1"].state == "running"
            c.you("Leave it")
            await c.until(lambda: c.desk.jobs["job1"].state == "cancelled")
            await c.silence()
            c.now += 5
            await asyncio.sleep(0.3)
            assert c.heard()[-1] == "Dropped."                                  # no news about a dropped job
    run(go())


def test_progress_is_real_and_never_repeated():
    async def go():
        rules = [("inbox", "On it.", [("start_job", {"job": "Check the inbox"})]), ("Nobody has spoken", "Still reading.", [])]
        async with Live(rules, [("check_email", {})], "Done.", wait=0.2) as c:
            c.you("Check my inbox")
            await c.until(lambda: c.desk.jobs and any(s["doing"] != "Starting" for s in c.desk.jobs["job1"].steps.values()))
            await c.silence()
            step = c.desk.jobs["job1"].steps.copy().popitem()[1]["doing"]
            c.now += 8
            await c.until(lambda: "Still reading." in c.heard())
            await c.silence()
            assert step in c.mind.seen[-1][-1].text
            c.now += 8
            await asyncio.sleep(0.25)
            assert c.heard().count("Still reading.") == 1                       # same step: she stays quiet
    run(go())


def test_failed_job_is_told():
    async def go():
        rules = [("inbox", "On it.", [("start_job", {"job": "Check the inbox"})]), ("failed", "That failed. Try again?", [])]
        async with Live(rules) as c:                                            # the worker's script is empty, so it crashes
            c.you("Check my inbox")
            await c.until(lambda: c.desk.jobs and c.desk.jobs["job1"].state == "failed")
            await c.silence()
            c.now += 1
            await c.until(lambda: "That failed." in c.heard())
    run(go())


def test_word_checks():
    assert all(map(is_listening_noise, ["Haan.", "hmm", "ਹਾਂਜੀ", "अच्छा, ठीक है", "Okay."]))
    assert not any(map(is_listening_noise, ["haan but wait", "रुको", "", "stop"]))
    assert all(yes_or_no(t) is True for t in ["Yes.", "haan bhej do", "ਹਾਂ, ਭੇਜ ਦਿਓ।", "हाँ भेज दो", "Send it.", "Go ahead", "ठीक है"])
    assert all(yes_or_no(t) is False for t in ["No, don't send it", "nahi", "ਨਹੀਂ", "मत भेजो"])
    assert all(yes_or_no(t) is None for t in ["yes but make it shorter", "what does it say?", "हाँ लेकिन छोटा करो", "please", ""])
    assert script_language("ਮੈਂ GitHub ਦੇਖ ਰਹੀ ਹਾਂ", "en-IN") == "pa-IN" and script_language("Sure", "hi-IN") == "en-IN"
    for text, code in [("Mira, aaj kaisi ho?", "hi-IN"), ("Meera, ajj ki haal hai tera?", "pa-IN"), ("Haanji, ki haal chaal?", "pa-IN"),
                       ("What can you do for me?", "en-IN"), ("Tumhara sabse pasandida shehar kaun sa hai?", "hi-IN"), ("Send it to Karan", "en-IN")]:
        assert spoken_language(text, "en-IN") == code, text
    done, rest = cut_sentences("Got it. Dr. Rao is at 10.30 today. ठीक है। And")
    assert done == ["Got it.", "Dr. Rao is at 10.30 today.", "ठीक है।"] and rest == "And"
    line = Line(audio=bytearray(100), pos=50, sentences=[["a b c d", 0, 100, True]], complete=True)
    assert line.heard() == "a b" and line.unheard() == "c d" and not re.search("  ", line.heard())
