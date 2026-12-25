"""Free tests for turn taking and the speech-to-text socket. Run: uv run pytest tests -q"""

import asyncio
import json

import websockets

from voice import stt
from voice.ears import FRAME_MS, Ears, sounds_unfinished


class FakeSTT:
    def __init__(self):
        self.flushes, self.fed = 0, []

    def start(self):
        self.fed.append(0)
        return len(self.fed)

    def feed(self, pcm):
        self.fed[-1] += len(pcm)

    def flush(self):
        self.flushes += 1


class Rig:
    def __init__(self):
        self.now, self.events, self.stt = 0.0, [], FakeSTT()
        self.ears = Ears(self.stt, self.events.append, clock=lambda: self.now)

    def play(self, ms, chance):
        for _ in range(ms // FRAME_MS):
            self.now += FRAME_MS / 1000
            self.ears.frame(b"\0" * 1024, chance)

    def kinds(self):
        return [event["type"] for event in self.events]


def test_a_simple_turn():
    rig = Rig()
    rig.play(1000, 0.9)
    rig.play(224, 0.02)
    assert rig.kinds() == ["speech"] and rig.stt.flushes == 1
    rig.ears.on_text(1, "ROX, ki haal hai?", True, "pa-IN")
    rig.play(224, 0.02)
    assert "turn" not in rig.kinds()
    rig.play(96, 0.02)
    turn = rig.events[-1]
    assert (turn["type"], turn["text"], turn["language"]) == ("turn", "ROX, ki haal hai?", "pa-IN")
    assert 0.48 <= rig.now - turn["voice_ended"] <= 0.68


def test_a_pause_in_the_middle_is_one_turn():
    rig = Rig()
    rig.play(600, 0.9)
    rig.play(224, 0.02)
    rig.ears.on_text(1, "ROX, कल और।", True, "hi-IN")
    rig.play(512, 0.02)
    assert "turn" not in rig.kinds()
    rig.play(600, 0.9)
    rig.play(224, 0.02)
    assert rig.stt.fed[1] > rig.stt.fed[0]
    rig.ears.on_text(2, "ROX", False, "hi-IN")
    assert rig.events[-1]["type"] == "resume"
    rig.ears.on_text(2, "ROX, कल और परसों की मीटिंग बताओ।", True, "hi-IN")
    rig.play(608, 0.02)
    assert [rig.kinds().count(kind) for kind in ("speech", "resume", "turn")] == [1, 1, 1]
    assert rig.events[-1]["text"] == "ROX, कल और परसों की मीटिंग बताओ।"


def test_clicks_and_wordless_sounds_are_not_turns():
    rig = Rig()
    rig.play(64, 0.9)
    rig.play(500, 0.02)
    assert rig.events == []
    rig.play(300, 0.9)
    rig.play(224, 0.02)
    rig.ears.on_text(1, "", True, None)
    rig.play(64, 0.02)
    assert rig.kinds() == ["speech", "noise"]


def test_her_own_echo_does_not_interrupt_her():
    rig = Rig()
    rig.ears.rox_talking = True
    rig.play(1000, 0.6)
    assert rig.events == []
    rig.play(160, 0.9)
    assert rig.kinds() == ["speech"]


def test_a_long_monologue_is_cut_into_segments_but_stays_one_turn():
    rig = Rig()
    rig.play(45_000, 0.9)
    assert len(rig.stt.fed) == 3 and rig.kinds() == ["speech"]


def test_a_text_that_never_comes_does_not_hang_the_call():
    rig = Rig()
    rig.play(600, 0.9)
    rig.play(3000, 0.02)
    assert rig.kinds() == ["speech", "noise"]


def test_unfinished_words():
    assert all(map(sounds_unfinished, ["Book it and", "मुझे कल और।", "ਕੱਲ੍ਹ ਤੇ"]))
    assert not any(map(sounds_unfinished, ["Book it.", "और?", "", "ठीक है"]))


def test_a_dropped_socket_loses_nothing(monkeypatch):
    async def go():
        texts, connections = [], 0

        async def sarvam(ws):
            nonlocal connections
            connections += 1
            heard = 0
            async for message in ws:
                if isinstance(message, bytes):
                    heard += len(message)
                    if connections == 1:
                        await ws.close()
                elif json.loads(message)["event"] == "flush":
                    await ws.send(
                        json.dumps({"event": "transcript.final", "utterance_idx": 0, "text": str(heard), "language": "en-IN"})
                    )

        async with websockets.serve(sarvam, "127.0.0.1", 0) as server:
            monkeypatch.setattr(stt, "URL", f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}")
            ears = stt.SarvamSTT("key", lambda *text: texts.append(text), lambda _: None)
            running = asyncio.create_task(ears.run())
            while ears.out is None:
                await asyncio.sleep(0.01)
            ears.start()
            ears.feed(b"\1" * 6400)
            await asyncio.sleep(0.1)
            ears.feed(b"\1" * 3200)
            ears.flush()
            async with asyncio.timeout(5):
                while not texts:
                    await asyncio.sleep(0.01)
            running.cancel()
        assert texts == [(1, "9600", True, "en-IN")] and connections == 2

    asyncio.run(go())
