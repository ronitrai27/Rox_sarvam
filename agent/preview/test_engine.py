"""Free tests for the turn logic and the speech-to-text socket. Run: uv run pytest preview -q"""

import asyncio
import json
import sys
from pathlib import Path

import pytest
import websockets

sys.path.insert(0, str(Path(__file__).parent))
import providers
from engine import FRAME_MS, Ears, sounds_unfinished


class FakeSTT:
    def __init__(self):
        self.segments, self.flushes, self.fed = 0, 0, {}

    def start(self):
        self.segments += 1
        self.fed[self.segments] = 0
        return self.segments

    def feed(self, pcm):
        self.fed[self.segments] += len(pcm)

    def flush(self):
        self.flushes += 1


class Rig:
    def __init__(self):
        self.t, self.events, self.stt = 0.0, [], FakeSTT()
        self.ears = Ears(self.stt, self.events.append, clock=lambda: self.t)

    def play(self, ms, p):
        for _ in range(ms // FRAME_MS):
            self.t += FRAME_MS / 1000
            self.ears.frame(b"\0" * 1024, p)

    def kinds(self):
        return [e["type"] for e in self.events]


def test_simple_turn():
    r = Rig()
    r.play(500, 0.02)
    r.play(1000, 0.9)
    r.play(224, 0.02)
    assert r.kinds() == ["speech", "pause"] and r.stt.flushes == 1
    r.ears.on_text(1, "Mira, ki haal hai?", True, "pa-IN")
    r.play(352, 0.02)
    assert "turn" not in r.kinds()
    r.play(64, 0.02)
    turn = r.events[-1]
    assert turn["type"] == "turn" and turn["text"] == "Mira, ki haal hai?" and turn["language"] == "pa-IN"
    assert 590 <= turn["ms"]["end"] <= 640


def test_pause_mid_sentence_is_one_turn():
    r = Rig()
    r.play(600, 0.9)
    r.play(704, 0.02)                                   # unfinished words: 700 ms is not enough to end it
    assert "turn" not in r.kinds()
    r.ears.on_text(1, "ਮੀਰਾ, ਕੱਲ੍ਹ ਤੇ।", True, "pa-IN")
    r.play(128, 0.02)
    r.play(600, 0.9)
    r.play(224, 0.02)
    assert r.stt.fed[2] > r.stt.fed[1]                   # the first part was sent again
    r.ears.on_text(2, "ਮੀਰਾ", False, "pa-IN")            # catching up: must not shorten what is on screen
    assert r.events[-1]["type"] != "text"
    r.ears.on_text(2, "ਮੀਰਾ, ਕੱਲ੍ਹ ਤੇ ਪਰਸੋਂ ਦੀ ਮੀਟਿੰਗ ਦੱਸੋ।", True, "pa-IN")
    r.play(600, 0.02)
    assert r.kinds().count("speech") == 1 and r.kinds().count("resume") == 1 and r.kinds().count("turn") == 1
    assert r.events[-1]["text"] == "ਮੀਰਾ, ਕੱਲ੍ਹ ਤੇ ਪਰਸੋਂ ਦੀ ਮੀਟਿੰਗ ਦੱਸੋ।" and r.events[-1]["pauses"] == 1


def test_pause_after_a_long_part_is_not_sent_again():
    r = Rig()
    r.play(12_000, 0.9)
    r.play(224, 0.02)
    r.ears.on_text(1, "A long first part", True, "en-IN")
    r.play(600, 0.9)
    r.play(224, 0.02)
    r.ears.on_text(2, "and the end.", True, "en-IN")
    r.play(600, 0.02)
    assert r.stt.fed[2] < 60_000 and r.events[-1]["text"] == "A long first part and the end."


def test_unfinished_words_end_at_one_second():
    r = Rig()
    r.play(600, 0.9)
    r.play(224, 0.02)
    r.ears.on_text(1, "Okay, and", True, "en-IN")
    r.play(704, 0.02)
    assert "turn" not in r.kinds()
    r.play(128, 0.02)
    assert r.events[-1]["type"] == "turn"


def test_click_does_not_start_and_noise_is_dropped():
    r = Rig()
    r.play(64, 0.9)
    r.play(500, 0.02)
    assert r.events == []
    r.play(300, 0.9)                                    # a cough: opens a turn, but has no words
    r.play(224, 0.02)
    r.ears.on_text(1, "", True, None)
    r.play(64, 0.02)
    assert r.kinds() == ["speech", "pause", "noise"]


def test_agent_talking_needs_stronger_speech():
    r = Rig()
    r.ears.agent_talking = True
    r.play(1000, 0.6)
    r.play(96, 0.9)
    r.play(200, 0.02)
    assert r.events == []
    r.play(160, 0.9)
    assert r.events[0] == {"type": "speech", "turn": 1, "barge_in": True}


def test_lost_text_and_late_text():
    r = Rig()
    r.play(600, 0.9)
    r.ears.on_text(1, "half a sen", False, None)
    r.play(3000, 0.02)
    assert r.events[-1]["type"] == "turn" and r.events[-1]["complete"] is False and r.events[-1]["ms"]["text"] is None
    n = len(r.events)
    r.ears.on_text(1, "half a sentence", True, None)    # too late: must not leak into the next turn
    assert len(r.events) == n


def test_long_monologue_is_cut_into_segments():
    r = Rig()
    r.play(45_000, 0.9)
    assert r.kinds() == ["speech"] and r.stt.segments == 3


@pytest.mark.parametrize(("text", "expected"), [
    ("Okay, and", True), ("मीरा, कल और।", True), ("ਮੀਰਾ, ਕੱਲ੍ਹ ਤੇ", True), ("Find me twenty leads.", False), ("ਕੀ ਹਾਲ ਹੈ?", False), ("", False)])
def test_sounds_unfinished(text, expected):
    assert sounds_unfinished(text) is expected


def test_dropped_socket_replays_unfinished_audio(monkeypatch):
    async def go():
        got, seen = [], []

        async def handler(ws):
            seen.append([])
            async for m in ws:
                seen[-1].append(m)
                if m == '{"event":"flush"}':
                    if len(seen) == 1:
                        await ws.close()                 # dies before giving the text
                        return
                    await ws.send(json.dumps({"event": "transcript.final", "utterance_idx": 0, "text": "hello", "language": "en-IN"}))

        async with websockets.serve(handler, "127.0.0.1", 0) as srv:
            monkeypatch.setattr(providers, "URL", f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}")
            stt = providers.SarvamSTT("k", lambda *a: got.append(a), print)
            job = asyncio.create_task(stt.run())
            stt.start()                                  # speech can start before the socket is open
            stt.feed(b"a" * 5000)
            stt.flush()
            async with asyncio.timeout(5):
                while not got:
                    await asyncio.sleep(0.02)
            job.cancel()
        assert got == [(1, "hello", True, "en-IN")] and len(seen) == 2 and stt.open == {}
        assert b"".join(m for m in seen[1] if isinstance(m, bytes)) == b"a" * 5000

    asyncio.run(go())
