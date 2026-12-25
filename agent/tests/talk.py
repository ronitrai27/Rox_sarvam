"""Has two real calls with ROX over WebRTC, with a recorded voice, and prints how fast she answers. Uses paid Sarvam calls.

Start the voice server first, then from agent/:  uv run --env-file ../.env python tests/talk.py
Add "languages" to have one call in ten languages instead, or "work" to give her a job while the gateway and the worker run.
It makes a user for the test and deletes it afterwards. The second call checks that she remembers the first one.
"""

import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from statistics import median

import aiohttp
import numpy as np
import psycopg
from livekit import rtc

sys.path.insert(0, str(Path(__file__).parent.parent))
from voice import tts

RATE, STEP = 16_000, 160
CLIPS = Path(__file__).parent.parent / "out" / "talk_clips"
VOICES = {"en-IN": "dev_en_conversational", "hi-IN": "kabir_hi_conversational", "pa-IN": "anand_pa_conversation"}

FIRST_CALL = [
    ("Hi ROX, my name is Asha. How are you today?", "en-IN"),
    ("मैं तीन हफ़्ते से अपना टैक्स रिटर्न टाल रही हूँ।", "hi-IN"),
    ("ਮੈਨੂੰ ਦੱਸ, ਮੈਂ ਕਿੱਥੋਂ ਸ਼ੁਰੂ ਕਰਾਂ?", "pa-IN"),
    ("Can you send an email to my accountant right now?", "en-IN"),
]
LANGUAGES = [
    ("ਮੈਨੂੰ ਅੱਜ ਕੰਮ ਕਰਨ ਦਾ ਬਿਲਕੁਲ ਮਨ ਨਹੀਂ ਕਰਦਾ, ਤੁਸੀਂ ਦੱਸੋ ਕੀ ਕਰਾਂ?", "pa-IN"),
    ("मुझे कल अपने मकान मालिक को जवाब देना है, पर मन नहीं है।", "hi-IN"),
    ("મારે ટેક્સ રિટર્ન ભરવાનું છે, પણ મન નથી થતું.", "gu-IN"),
    ("నాకు ఈ రోజు పని చేయాలని అనిపించడం లేదు.", "te-IN"),
    ("I keep putting off my tax return.", "en-IN"),
    ("मला आज काहीच करायचा कंटाळा आला आहे.", "mr-IN"),
    ("எனக்கு இன்னைக்கு வேலை செய்ய பிடிக்கல.", "ta-IN"),
    ("আমার আজ কিছু করতে ইচ্ছে করছে না।", "bn-IN"),
    ("ನನಗೆ ಇವತ್ತು ಕೆಲಸ ಮಾಡೋಕೆ ಮನಸ್ಸಿಲ್ಲ.", "kn-IN"),
    ("എനിക്ക് ഇന്ന് ജോലി ചെയ്യാൻ തോന്നുന്നില്ല.", "ml-IN"),
]
WORK = [
    ("What are the top three stories on Hacker News right now? Please look and tell me.", "en-IN"),
    ("Why is it taking so long?", "en-IN"),
]
SECOND_CALL = [("What is my name, and what have I been putting off?", "en-IN")]


async def record(lines) -> dict[str, bytes]:
    tts.VOICES = VOICES
    voice, clips = tts.SarvamTTS(os.environ["SARVAM_API_KEY"]), {}
    voice.open()
    CLIPS.mkdir(parents=True, exist_ok=True)
    for text, language in lines:
        file = CLIPS / f"{language}_{hashlib.sha256(text.encode()).hexdigest()[:10]}.pcm"
        if not file.exists():
            file.write_bytes(b"".join([pcm async for pcm in voice.say(text, language)]))
        samples = np.frombuffer(file.read_bytes(), np.int16)
        loud = np.nonzero(np.abs(samples) > 500)[0]
        clips[text] = samples[loud[0] : loud[-1]].tobytes()
    await voice.close()
    return clips


class Person:
    def __init__(self) -> None:
        self.room, self.mic = rtc.Room(), rtc.AudioSource(RATE, 1, queue_size_ms=60)
        self.saying, self.last_sound, self.started = b"", 0.0, 0.0
        self.tasks = []

    async def join(self, session, user_id) -> None:
        async with session.post("http://localhost:8090/call", json={"language": "auto", "user_id": user_id}) as answer:
            answer.raise_for_status()
            room = await answer.json()
        self.room.on("data_received", lambda packet: self.show(json.loads(packet.data)))
        self.room.on("track_subscribed", lambda track, *_: self.tasks.append(asyncio.create_task(self.hear(track))))
        await self.room.connect(room["url"], room["token"])
        await self.room.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track("mic", self.mic))
        self.tasks.append(asyncio.create_task(self.speak()))
        await asyncio.sleep(3)

    async def leave(self) -> None:
        for task in self.tasks:
            task.cancel()
        await self.room.disconnect()

    @staticmethod
    def show(event) -> None:
        if event["type"] in ("turn", "agent", "error"):
            print(f"  {time.strftime('%X')} {event['type']:6}", event.get("text") or event.get("message"))

    async def speak(self) -> None:
        while True:
            pcm, self.saying = self.saying[: STEP * 2], self.saying[STEP * 2 :]
            await self.mic.capture_frame(rtc.AudioFrame(pcm.ljust(STEP * 2, b"\0"), RATE, 1, STEP))

    async def hear(self, track) -> None:
        async for event in rtc.AudioStream(track, sample_rate=RATE, num_channels=1, frame_size_ms=10):
            if np.abs(np.frombuffer(event.frame.data, np.int16)).max() > 300:
                now = time.perf_counter()
                if now - self.last_sound > 0.4:
                    self.started = now
                self.last_sound = now

    async def say(self, clip) -> float:
        self.saying = clip
        while self.saying:
            await asyncio.sleep(0.005)
        return time.perf_counter()

    async def ask(self, clip) -> float:
        began = time.perf_counter()
        asked = await self.say(clip)
        async with asyncio.timeout(10):
            while self.started < began:
                await asyncio.sleep(0.005)
        waited = (self.started - asked) * 1000
        while time.perf_counter() - self.last_sound < 1.2:
            await asyncio.sleep(0.02)
        return waited

    async def interrupt(self, question, clip) -> float:
        asked = await self.say(question)
        while self.started < asked:
            await asyncio.sleep(0.005)
        await asyncio.sleep(1.5)
        began = time.perf_counter()
        await self.say(clip)
        quiet_after = (self.last_sound - began) * 1000
        await asyncio.sleep(4)
        return quiet_after


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    story, stop = (
        "Tell me a long story about a tiger, at least six sentences.",
        "Wait, stop. Tell me one fact about Pune instead.",
    )
    calls = [LANGUAGES] if "languages" in sys.argv else [WORK] if "work" in sys.argv else [FIRST_CALL, SECOND_CALL]
    clips = await record([*(line for call in calls for line in call), (story, "en-IN"), (stop, "en-IN")])
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as database:
        user_id = str(database.execute("INSERT INTO users (name) VALUES ('Voice test') RETURNING id").fetchone()[0])
        waits = []
        try:
            async with aiohttp.ClientSession() as session:
                for lines in calls:
                    print("call")
                    person = Person()
                    await person.join(session, user_id)
                    for text, _ in lines:
                        waits.append(await person.ask(clips[text]))
                        print(f"         {waits[-1]:.0f} ms")
                    if lines is WORK:
                        await asyncio.sleep(35)
                    if lines is FIRST_CALL:
                        print(
                            f"  went quiet {await person.interrupt(clips[story], clips[stop]):.0f} ms after the interruption began"
                        )
                    await person.leave()
                    await asyncio.sleep(1.5)
        finally:
            for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
                rows = database.execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,)).rowcount
                print(table, rows, "rows")
            jobs = database.execute("SELECT title, state, tokens FROM jobs WHERE user_id = %s", (user_id,)).fetchall()
            print("jobs", jobs)
            for table in ("orders", "tool_calls", "events"):
                database.execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,))
            database.execute("DELETE FROM jobs WHERE user_id = %s", (user_id,))
            database.execute("DELETE FROM users WHERE id = %s", (user_id,))
    print(f"median {median(waits):.0f} ms, slowest {max(waits):.0f} ms")


if __name__ == "__main__":
    asyncio.run(main())
