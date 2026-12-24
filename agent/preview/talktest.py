"""Talks to Mira over real WebRTC with a recorded voice, like a person on a call, and times what comes back.

Start server.py first, then:  uv run --env-file ../.env python preview/talktest.py [case ...]
Real Sarvam speech and models, real jobs (about 5 requests each). The user's
lines are spoken by a Sarvam voice and kept in out/talk_clips. Results are at the bottom of this file.
"""

import asyncio
import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path

import aiohttp
import numpy as np
import providers
from livekit import rtc

sys.stdout.reconfigure(encoding="utf-8")
logging.getLogger("livekit").addFilter(lambda r: "libwebrtc" not in r.getMessage())
SR, STEP = 16000, 160
PACE = float(os.environ.get("PACE", "0.1"))                  # fake tools take 1-4.5 s here; PACE=1 is the real 10-45 s
CLIPS = Path(__file__).parent.parent / "out" / "talk_clips"
VOICES = {"en-IN": "dev_en_conversational", "hi-IN": "kabir_hi_conversational", "pa-IN": "anand_pa_conversation"}


async def clip(text: str, language: str) -> bytes:
    f = CLIPS / f"{language}_{hashlib.sha256(text.encode()).hexdigest()[:10]}.pcm"
    if not f.exists():
        CLIPS.mkdir(parents=True, exist_ok=True)
        providers.VOICES = VOICES
        tts = providers.SarvamTTS(os.environ["SARVAM_API_KEY"])
        tts.open()
        f.write_bytes(b"".join([p async for p in tts.say(text, language)]))
        await tts.close()
    x = np.frombuffer(f.read_bytes(), np.int16)
    loud = np.nonzero(np.abs(x) > 500)[0]
    return x[loud[0]:loud[-1]].tobytes()                     # no silence around it, so "the end" is the last sound


class Person:
    """Your side of the call. say() speaks; the mic sends silence the rest of the time."""

    def __init__(self, name: str) -> None:
        self.name, self.room, self.events, self.said = name, rtc.Room(), [], b""
        self.mic = rtc.AudioSource(SR, 1, queue_size_ms=60)
        self.last_loud = self.first_loud = 0.0
        self.jobs: list[asyncio.Task] = []
        self.t0 = time.perf_counter()

    def show(self, *what: object) -> None:
        print(f"[{self.name}] {time.perf_counter() - self.t0:6.1f}s", *what)

    async def join(self, session: aiohttp.ClientSession) -> None:
        async with session.post("http://localhost:8090/call", json={"language": "auto", "pace": PACE}) as r:
            info = await r.json()
        self.room.on("data_received", lambda p: self._event(json.loads(p.data)))
        self.room.on("track_subscribed", lambda t, *_: self.jobs.append(asyncio.create_task(self._hear(t))))
        await self.room.connect(info["url"], info["token"])
        await self.room.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track("mic", self.mic),
                                                        rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
        self.jobs.append(asyncio.create_task(self._mic()))
        await asyncio.sleep(3)

    async def leave(self) -> None:
        for j in self.jobs:
            j.cancel()
        await self.room.disconnect()

    def _event(self, e: dict) -> None:
        self.events.append(e)
        if e["type"] == "turn":
            self.show("YOU  ", e["text"], f"({e['language']})")
        elif e["type"] == "agent":
            self.show("MIRA ", e["text"])
        elif e["type"] == "job" and e["state"] != "running":
            self.show("JOB  ", e["state"], json.dumps(e["approval"]["details"] if e["approval"] else e["result"], ensure_ascii=False)[:200])
        elif e["type"] in ("latency", "carry_on", "error", "noise"):
            self.show("     ", {k: v for k, v in e.items()})

    async def _mic(self) -> None:
        while True:
            pcm, self.said = self.said[:STEP * 2], self.said[STEP * 2:]
            await self.mic.capture_frame(rtc.AudioFrame(pcm.ljust(STEP * 2, b"\0"), SR, 1, STEP))

    async def _hear(self, track: rtc.Track) -> None:
        async for e in rtc.AudioStream(track, sample_rate=SR, num_channels=1, frame_size_ms=10):
            if np.abs(np.frombuffer(e.frame.data, np.int16)).max() > 300:
                now = time.perf_counter()
                if now - self.last_loud > 0.4:
                    self.first_loud = now
                self.last_loud = now

    async def say(self, text: str, language: str = "en-IN") -> float:
        """Speaks and returns the moment of the last sound."""
        self.said = await clip(text, language)
        while self.said:
            await asyncio.sleep(0.005)
        return time.perf_counter()

    async def ask(self, text: str, language: str = "en-IN") -> None:
        """Speak, then time the silence until Mira's voice reaches your ear."""
        end = await self.say(text, language)
        while self.first_loud < end:
            await asyncio.sleep(0.005)
            if time.perf_counter() - end > 8:
                self.show("      no answer in 8 s")
                return
        self.show(f"      heard {(self.first_loud - end) * 1000:.0f} ms after the last word")

    async def quiet(self, seconds: float = 1.2, limit: float = 30) -> None:
        end = time.perf_counter() + limit
        await asyncio.sleep(0.5)
        while time.perf_counter() - self.last_loud < seconds and time.perf_counter() < end:
            await asyncio.sleep(0.02)

    async def until(self, check, limit: float = 150) -> bool:
        end = time.perf_counter() + limit
        while not any(check(e) for e in self.events):
            await asyncio.sleep(0.05)
            if time.perf_counter() > end:
                self.show("      gave up waiting")
                return False
        return True


async def chat(p: Person) -> None:
    for text, language in [("Hi Mira, how are you today?", "en-IN"), ("मीरा, आज कैसी हो?", "hi-IN"), ("ਮੀਰਾ, ਅੱਜ ਕੀ ਹਾਲ ਹੈ ਤੇਰਾ?", "pa-IN"),
                           ("What can you help me with?", "en-IN"), ("तुम्हारा सबसे पसंदीदा शहर कौन सा है?", "hi-IN")]:
        await p.ask(text, language)
        await p.quiet()


async def barge(p: Person) -> None:
    await p.ask("Tell me a long story about a tiger, at least six sentences.")
    await asyncio.sleep(1.5)
    await p.say("हाँ।", "hi-IN")                             # just listening: she must go on
    await p.quiet(0.9, 4)
    p.said = await clip("Wait, stop. Tell me one fact about Pune instead.", "en-IN")
    start = time.perf_counter()
    while p.said:
        await asyncio.sleep(0.005)
    p.show(f"      went quiet {(p.last_loud - start) * 1000:.0f} ms after you started")
    await asyncio.sleep(1.5)
    await p.quiet()


async def work(p: Person) -> None:
    await p.ask("ਮੀਰਾ, ਮੇਰੇ ਇਨਬਾਕਸ ਵਿੱਚ ਅੱਜ ਕੀ ਆਇਆ ਹੈ?", "pa-IN")
    await p.quiet()
    await p.ask("ਤੂੰ ਹੁਣ ਕੀ ਕਰ ਰਹੀ ਹੈਂ?", "pa-IN")
    await p.quiet()
    await p.ask("How many days are there in a leap year?")
    await p.until(lambda e: e["type"] == "job" and e["state"] in ("done", "failed"))
    await asyncio.sleep(1)
    await p.quiet()


async def email(p: Person) -> None:
    await p.ask("Mira, email Priya the pricing for twelve clinics.")
    if await p.until(lambda e: e["type"] == "job" and e["state"] == "waiting"):
        await asyncio.sleep(1.5)
        await p.quiet()
        await p.ask("Yes, send it.")
        await p.until(lambda e: e["type"] == "job" and e["state"] in ("done", "failed"))
        await asyncio.sleep(1.5)
        await p.quiet()


async def change(p: Person) -> None:
    await p.ask("मीरा, पुणे के डेंटिस्ट लीड्स ढूंढो।", "hi-IN")
    await p.quiet()
    await p.ask("सिर्फ बानेर वाले क्लिनिक चाहिए।", "hi-IN")
    await p.quiet()
    await p.ask("रहने दो, छोड़ दो इसे।", "hi-IN")
    await p.quiet()


async def main() -> None:
    cases = {f.__name__: f for f in (chat, barge, work, email, change)}
    async with aiohttp.ClientSession() as s:
        for _ in range(60):                                  # the server needs a while to load
            try:
                async with s.get("http://localhost:8090/"):
                    break
            except aiohttp.ClientError:
                await asyncio.sleep(1)
        for name in sys.argv[1:] or cases:
            p = Person(name)
            await p.join(s)
            try:
                await cases[name](p)
            finally:
                await p.leave()


if __name__ == "__main__":
    asyncio.run(main())


# ---------- results ----------
# 2026-12-23, laptop, home wifi, recorded Sarvam voices as the user (not a human), fake tools at a tenth of their real time unless said.
# "Heard" is measured in this script: last sound of the user's clip -> Mira's first sound arriving back over WebRTC.
#
#   heard after your last word    12 answers with the laptop calm: 946-1238 ms, median 1050
#                                 server side (engine clock) 611-949 ms; 600 ms of it is the end-of-turn wait
#   laptop busy (65% CPU, 1.5 GB free, or 4 calls at once)   up to 2.2 s, and speech arrives in bits and is cut into wrong turns
#   first question of a call      2015 ms before talker.warm(), 1013 ms after
#   bulbul:v4-flash first audio   89-171 ms, median 94 (36 sentences, warm socket)
#   main agent first word         about 200-550 ms through LangGraph
#   goes quiet when interrupted   281 and 301 ms after the first sound (goal was 200; 128 ms of it is making sure it is speech)
#   "haan" while she speaks       2 of 2: she went on from the same spot
#
# Works by voice: email -> background job -> approval read aloud -> "Yes, send it" -> sent -> told; narrowing a running job; dropping it;
# asking other things meanwhile. Same path in the browser with the Approve button.
# Main agent by text, 19 situations x 3: 57 of 57 did the right thing (start / change / cancel / just answer).
#
# Bugs these runs found, all fixed:
#   - Sarvam refuses (400) a history with tool messages if no tools are sent, so every line after the first job failed.
#   - The reply stuck to the last language. "Reply in ..." now stands next to the question.
#   - gpt-oss-120b said "sent" after only a draft (2 of 5 jobs). Nothing had been sent. assistant.py now checks it in code.
#   - It made up priyaa@example.com. draft_email now takes only addresses from the inbox or the request.
# Not tested: a real person's voice through all this, echo from laptop speakers, a full run with real 10-45 s waits after the fixes.
