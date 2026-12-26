"""Free tests for the conversation, the orchestrator and its memory: a scripted model, a fake voice, no network.
Run: uv run pytest tests -q"""

import asyncio
import time

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from agents.desk import Desk
from agents.history import COMPACT_AFTER, History, tokens
from agents.memory import Memory, pack
from agents.orchestrator import Context, Orchestrator, job_tools
from voice.conversation import Conversation
from voice.language import LanguageCheck
from voice.words import cut_sentences, is_listening_noise, plain_answer, script_language, written_language

LONG = "One two three four five six seven eight nine ten. " * 6


class Model(BaseChatModel):
    answers: dict
    seen: list
    choices: list = []
    wait: float = 0

    @property
    def _llm_type(self):
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **_):
        raise NotImplementedError

    def bind_tools(self, _tools, tool_choice="auto", **_):
        self.choices.append(tool_choice)
        return self

    async def _agenerate(self, messages, stop=None, run_manager=None, **_):
        self.seen.append(messages)
        await asyncio.sleep(self.wait)
        last = messages[-1].text
        answer = next((text for words, text in self.answers.items() if words in last), "Okay.")
        if isinstance(answer, dict):
            calls = [{"id": "c1", "type": "tool_call", **answer}]
            return ChatResult(generations=[ChatGeneration(message=AIMessage("", tool_calls=calls))])
        if answer == "crash":
            raise ConnectionError
        return ChatResult(generations=[ChatGeneration(message=AIMessage(answer))])


class FakeTTS:
    def __init__(self):
        self.said = []

    async def say(self, text, _language):
        self.said.append(text)
        await asyncio.sleep(0)
        yield b"\1\1" * 640 * len(text.split())


class FakeSpeaker:
    queued_duration = 0.0
    played = 0

    def clear_queue(self):
        pass

    async def capture_frame(self, _frame):
        self.played += 1
        await asyncio.sleep(0.002)

    async def wait_for_playout(self):
        await asyncio.sleep(0)


class FakeEars:
    rox_talking = False


class FakeDesk(Desk):
    def __init__(self):
        super().__init__("user-1")
        self.orders, self.number = [], 0

    async def run(self):
        self.ready = True

    async def _order(self, _what, path, body):
        self.orders.append((path.split("/")[-1], body))

    def happens(self, kind, job="a", **data):
        self.number += 1
        self.hear("step", {"id": self.number, "job": job, "kind": kind, "data": data, "at": time.time() * 1000})


class FakeLanguages:
    async def warm(self):
        pass

    async def find(self, _text, _so_far):
        return "en-IN"


class FakeIntent:
    async def warm(self):
        pass

    async def wants_work(self, messages, *_):
        return "check my mail" in messages[-1].text.lower()


class Live:
    def __init__(self, answers, saver=None, wait=0, memory=None):
        self.events, self.model = [], Model(answers=answers, seen=[], wait=wait)
        self.history = History("user-1", self.model, saver or InMemorySaver(), memory)
        self.desk = FakeDesk()
        self.speaker, self.tts = FakeSpeaker(), FakeTTS()
        self.talk = Conversation(
            FakeEars(),
            self.speaker,
            self.tts,
            Orchestrator(self.model),
            self.history,
            FakeLanguages(),
            FakeIntent(),
            self.desk,
            self.events.append,
        )

    async def __aenter__(self):
        self.running = asyncio.create_task(self.talk.run())
        await asyncio.sleep(0.05)
        return self

    async def __aexit__(self, *_):
        self.running.cancel()
        await asyncio.gather(self.running, return_exceptions=True)

    def start(self):
        self.talk.on_ears({"type": "speech"})

    def pause(self, text):
        self.talk.on_ears({"type": "text", "text": text, "final": True, "language": "en-IN"})

    def end(self, text):
        self.talk.on_ears({"type": "turn", "text": text, "language": "en-IN", "voice_ended": 0.0})

    def say(self, text):
        self.start()
        self.pause(text)
        self.end(text)

    async def until(self, check):
        async with asyncio.timeout(5):
            while not check():
                await asyncio.sleep(0.005)

    async def silence(self):
        await self.until(lambda: self.talk.current is None)

    async def halfway(self):
        await self.until(lambda: self.talk.mouth.line and self.talk.mouth.line.played > 20_000)

    def heard(self):
        return [event["text"] for event in self.events if event["type"] == "agent"]

    def asked(self, words):
        return [messages for messages in self.model.seen if words in messages[-1].text]


def run(test):
    asyncio.run(test())


def test_an_early_reply_waits_for_the_end_of_the_turn():
    async def go():
        async with Live({"Hello": "Hi there."}) as live:
            live.start()
            live.pause("Hello")
            await asyncio.sleep(0.1)
            assert live.tts.said[-1] == "Hi there." and live.speaker.played == 0
            live.end("Hello")
            await live.silence()
            assert live.heard() == ["Hi there."] and len(live.asked("Hello")) == 1
            assert "never spoken with this user" in live.asked("Hello")[0][0].text

    run(go)


def test_an_early_reply_is_thrown_away_if_the_user_goes_on():
    async def go():
        async with Live({"and Karan": "Both then.", "Email Priya": "Just her."}) as live:
            live.start()
            live.pause("Email Priya")
            await asyncio.sleep(0.05)
            live.talk.on_ears({"type": "resume"})
            live.pause("Email Priya and Karan")
            live.end("Email Priya and Karan")
            await live.silence()
            assert live.heard() == ["Both then."]
            assert [message.text for message in live.history.messages()] == ["Email Priya and Karan", "Both then."]

    run(go)


def test_a_cough_or_haan_lets_her_go_on():
    async def go():
        async with Live({"story": LONG}) as live:
            live.say("Tell me a story")
            await live.halfway()
            live.start()
            position = live.talk.mouth.line.played
            await asyncio.sleep(0.05)
            assert live.talk.mouth.line.played == position
            live.talk.on_ears({"type": "noise"})
            await live.until(lambda: live.talk.mouth.line.played > position + 5000)
            live.say("haan")
            await live.silence()
            assert len(live.heard()) == 6 and len(live.history.messages()) == 2

    run(go)


def test_haan_right_after_her_question_is_an_answer():
    async def go():
        async with Live({"help": "One two three four. Shall we start?", "haan": "Great."}) as live:
            live.say("I need help")
            await live.until(lambda: live.talk.current and live.talk.current.line.almost_over())
            live.say("haan")
            await live.silence()
            assert live.heard()[-1] == "Great."

    run(go)


def test_interrupted_she_remembers_only_what_was_heard():
    async def go():
        async with Live({"story": LONG, "Stop": "Sure.", "Next": "Fine."}) as live:
            live.say("Tell me a story")
            await live.halfway()
            live.say("Stop please")
            await live.silence()
            said = live.history.messages()[1].text
            assert 10 < len(said) < 200 and LONG.startswith(said)
            assert "interrupted you" in live.asked("Stop")[0][0].text
            live.say("Next one")
            await live.silence()
            assert "interrupted you" not in live.asked("Next")[0][0].text

    run(go)


def test_a_failing_model_is_said_out_loud():
    async def go():
        async with Live({"Hello": "crash"}) as live:
            live.say("Hello")
            await live.silence()
            assert "lost my connection" in live.heard()[0]

    run(go)


def test_a_slow_model_gets_a_hum_first():
    async def go():
        async with Live({"Hello": "Hi there."}, wait=1) as live:
            live.say("Hello")
            await live.until(lambda: live.speaker.played)
            assert not live.asked("Hello")[1:] and live.talk.current.line.sentences == []
            await live.silence()
            assert live.heard() == ["Hi there."]

    run(go)


def test_the_next_call_remembers_this_one():
    async def go():
        saver = InMemorySaver()
        async with Live({"name": "Hi Asha."}, saver) as live:
            live.say("My name is Asha")
            await live.silence()
        async with Live({"Who": "You are Asha."}, saver) as live:
            live.say("Who am I?")
            await live.silence()
            texts = [message.text for message in live.asked("Who")[0][1:]]
            assert texts[:2] == ["My name is Asha", "Hi Asha."]
            notes = [message.text for message in live.history.messages() if "new call started" in message.text]
            assert len(notes) == 1

    run(go)


class FakeMemory(Memory):
    """A gateway that can be down, can fail to learn, and can hear that the user made ROX forget."""

    def __init__(self, text="", learns=True, down=False):
        super().__init__("user-1")
        self.known, self.learns, self.down = text, learns, down
        self.kept, self.forget_at, self.confirmed = {}, None, False

    async def load(self, episodes):
        self.loaded = not self.down
        if self.down:
            return set()
        self.text, self.forgotten_at = self.known, self.forget_at
        return set(episodes) if self.learns else set()

    async def keep(self, batch):
        if self.down:
            return batch
        self.kept[batch["key"]] = [part["text"] for part in batch["said"]]
        return batch | {"state": "accepted", "episode": f"episode-{batch['key']}", "said": []}

    async def forgotten(self):
        self.confirmed, self.forget_at, self.forgotten_at = True, None, None

    def words(self):
        return [text for part in self.kept.values() for text in part if text.startswith("Line")]


async def talk(live, lines, size=0):
    for number in range(lines):
        live.say(f"Line {number} " + "word " * size)
        await live.silence()


def test_a_long_call_is_summarised_and_every_word_reaches_the_memory_once():
    async def go():
        memory, lines = FakeMemory(), COMPACT_AFTER // 100 + 3
        async with Live({"Update the notes": "Asha is avoiding her taxes."}, memory=memory) as live:
            await talk(live, lines, 80)
            await live.until(lambda: live.history.summary)
            assert tokens(live.history.messages()) <= COMPACT_AFTER and len(memory.kept) == 1
            live.say("Next")
            await live.silence()
            assert "avoiding her taxes" in live.asked("Next")[0][0].text
        assert len(memory.words()) == len(set(memory.words())) == lines

    run(go)


def test_words_that_were_compacted_while_the_gateway_was_down_arrive_later():
    async def go():
        saver, lines = InMemorySaver(), COMPACT_AFTER // 100 + 3
        async with Live({"Update the notes": "Notes."}, saver, memory=FakeMemory(down=True)) as live:
            await talk(live, lines, 80)
            await live.until(lambda: live.history.summary)
        memory = FakeMemory()
        async with Live({}, saver, memory=memory) as live:
            await live.until(lambda: len(memory.words()) == lines)
            assert len(set(memory.words())) == lines
            assert all(batch["state"] == "accepted" and not batch["said"] for batch in live.history.batches)

    run(go)


def test_the_next_call_starts_from_the_memory_and_the_last_words():
    async def go():
        saver, first, second = InMemorySaver(), FakeMemory(), FakeMemory("About them:\n- Is called Asha.")
        async with Live({}, saver, memory=first) as live:
            await talk(live, 8)
        assert len(first.kept) == 1
        async with Live({}, saver, memory=second) as live:
            live.say("Who am I?")
            await live.silence()
            system, *words = live.asked("Who")[0]
            assert "Is called Asha" in system.text and "never spoken" not in system.text
            assert words[0].text.startswith("Line 5")
        assert list(second.kept.values()) == [["Who am I?", "Okay."]]

    run(go)


def test_a_failed_episode_keeps_its_own_words_in_the_conversation():
    async def go():
        saver = InMemorySaver()
        for memory in (FakeMemory(), FakeMemory(learns=False)):
            async with Live({}, saver, memory=memory) as live:
                await talk(live, 5)
                last = len(live.history.messages())
        assert last == 21

    run(go)


def test_forgetting_empties_the_conversation_but_hands_over_first():
    async def go():
        saver, memory = InMemorySaver(), FakeMemory()
        async with Live({}, saver, memory=memory) as live:
            await talk(live, 3)
            memory.forget_at = time.time() * 1000
            await live.history.forget()
            assert live.history.messages() == [] and memory.confirmed and len(memory.words()) == 3
            await talk(live, 1)
            assert len(live.asked("Line 0")[-1]) == 2
        assert "Line 2" not in str(list(saver.list({"configurable": {"thread_id": "user-1"}}, limit=1)))

    run(go)


def test_forgetting_is_not_confirmed_while_old_words_still_wait():
    async def go():
        memory = FakeMemory()
        async with Live({}, memory=memory) as live:
            await talk(live, 3)
            memory.forget_at = time.time() * 1000
            real, memory.keep = memory.keep, lambda batch: asyncio.sleep(0, batch)
            await live.history.forget()
            assert not memory.confirmed and live.history.messages() == []
            memory.keep = real
            await talk(live, 1)
            await live.until(lambda: memory.confirmed)

    run(go)


def test_long_words_are_cut_into_parts_the_gateway_takes():
    message = HumanMessage("नमस्ते " * 6000, id="m1")
    batches = pack([message])
    assert len(batches) > 1 and all(sum(len(part["text"].encode()) for part in batch["said"]) <= 30_000 for batch in batches)
    assert "".join(part["text"] for batch in batches for part in batch["said"]) == message.text
    assert pack([HumanMessage("Haan", id="m2")])[0]["state"] == "learned"


START = {"name": "start_job", "args": {"say": "On it.", "title": "Mail", "task": "Read the mail", "apps": ["web"], "may_send": False}}
ASKING = {"call": "c1", "doing": "Send an email", "args": {"to": "raj@homes.example"}, "needs_yes": True}


def test_a_job_starts_only_when_the_user_has_finished(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    async def go():
        async with Live({"my mail": START}) as live:
            live.start()
            live.pause("Check my mail")
            await asyncio.sleep(0.1)
            assert live.desk.orders == []
            live.end("Check my mail")
            await live.silence()
            assert live.heard() == ["On it."] and [path for path, _ in live.desk.orders] == ["jobs"]

    run(go)


def test_a_clear_wish_makes_her_use_a_tool_and_small_talk_does_not():
    async def go():
        async with Live({}) as live:
            live.say("Check my mail")
            await live.silence()
            assert set(live.model.choices) == {"required"}
            live.model.choices.clear()
            live.say("How are you today")
            await live.silence()
            assert set(live.model.choices) == {"auto"}

    run(go)


def test_stop_and_change_are_offered_only_while_a_job_is_open():
    names = [[tool["function"]["name"] for tool in job_tools(["gmail"], working)] for working in (False, True)]
    assert names == [["start_job"], ["start_job", "change_job", "stop_job"]]


def test_text_beside_a_required_tool_call_is_never_spoken():
    class Both(Model):
        async def _agenerate(self, messages, stop=None, run_manager=None, **_):
            call = {"id": "c1", "type": "tool_call", "name": "start_job", "args": {}}
            return ChatResult(generations=[ChatGeneration(message=AIMessage('[{"name": "start_job"}]', tool_calls=[call]))])

    async def go():
        rox = Orchestrator(Both(answers={}, seen=[]))
        context = Context("English", apps={"gmail": "Gmail"}, must_act=True)
        parts = [part async for part in rox.reply([HumanMessage("Check my mail")], context)]
        assert [part["name"] for part in parts] == ["start_job"]

    run(go)


def test_only_a_bare_yes_to_a_question_she_asked_counts():
    async def go():
        async with Live({"waits for a yes": "Shall I send it?", "yes": "Good."}) as live:
            live.desk.happens("queued", title="Rent", task="Email Raj")
            live.desk.happens("asking", **ASKING)
            live.say("yes")
            assert not any(path == "answers" for path, _ in live.desk.orders)
            await live.until(lambda: "Shall I send it?" in live.heard() and not live.talk.current)
            live.say("yes but on Tuesday")
            await live.silence()
            assert not any(path == "answers" for path, _ in live.desk.orders)
            live.say("yes, send it")
            await live.silence()
            assert ("answers", {"call": "c1", "yes": True}) in live.desk.orders

    run(go)


def test_a_failure_is_told_once_with_its_reason():
    async def go():
        async with Live({"has ended": "Gmail failed."}) as live:
            live.desk.happens("queued", title="Mail", task="Read the mail")
            live.desk.happens("tool_failed", call="c1", tool="GMAIL", result="No connected account")
            live.desk.happens("failed", error="Gmail is not connected")
            await live.until(lambda: live.heard() == ["Gmail failed."] and not live.talk.current)
            board = live.asked("has ended")[0][0].text
            assert "No connected account" in board and "why it failed: Gmail is not connected" in board
            await asyncio.sleep(1)
            assert live.heard() == ["Gmail failed."]

    run(go)


def test_quiet_work_gets_an_update_every_few_seconds(monkeypatch):
    monkeypatch.setattr("voice.conversation.UPDATE_EVERY_S", 0.3)

    async def go():
        async with Live({"work is running": "Reading it now."}) as live:
            live.desk.happens("queued", title="Mail", task="Read the mail")
            await live.until(lambda: len(live.heard()) == 2)
            live.desk.happens("stopped")
            await live.silence()
            assert not live.history.messages()

    run(go)


def test_word_checks():
    assert all(plain_answer(text) is True for text in ["Yes.", "haan ji", "yes, send it", "हाँ भेज दो", "ਹਾਂਜੀ"])
    assert all(plain_answer(text) is False for text in ["No.", "don't send it", "नहीं", "mat bhejo"])
    assert all(plain_answer(text) is None for text in ["yes but on Tuesday", "please", "it", "who is it", "no, make it shorter"])
    assert all(map(is_listening_noise, ["Haan.", "hmm", "ਹਾਂਜੀ", "अच्छा, ठीक है", "Okay."]))
    assert not any(map(is_listening_noise, ["haan but wait", "रुको", "", "stop"]))
    assert written_language("ਮੈਂ GitHub ਦੇਖ ਰਹੀ ਹਾਂ", "en-IN") == "pa-IN" and written_language("Sure", "hi-IN") == "en-IN"
    assert script_language("నాకు email చెప్పు") == "te-IN" and script_language("Tuhanu pata nahi") is None
    assert cut_sentences("Got it. Dr. Rao is at 10.30 today. ठीक है। And") == (
        ["Got it.", "Dr. Rao is at 10.30 today.", "ठीक है।"],
        "And",
    )


def test_the_language_check_only_asks_when_the_letters_are_not_enough():
    async def go():
        languages, asked = LanguageCheck("no key"), []

        async def ask(text, choices):
            asked.append(text)
            if text == "slow one here":
                await asyncio.sleep(5)
            return "pa-IN"

        languages._ask = ask
        assert await languages.find("నాకు చెప్పు", None) == "te-IN" and not asked
        assert await languages.find("Tuhanu pata nahi", "en-IN") == "pa-IN"
        assert await languages.find("मैनूं दस्सो की करां", None) == "pa-IN"
        assert await languages.find("okay ROX", "gu-IN") == "gu-IN" and len(asked) == 2
        assert await languages.find("slow one here", "hi-IN") == "hi-IN"
        await languages.close()

    run(go)
