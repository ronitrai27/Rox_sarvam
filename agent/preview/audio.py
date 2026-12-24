"""Silero VAD, and one call: LiveKit audio in and out, joined to the conversation."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime
from background import Desk
from conversation import Conversation
from engine import FRAME_MS, Ears
from livekit import rtc
from providers import SarvamSTT, SarvamTTS
from talker import Talker
from tools import World

log = logging.getLogger("call")
HERE = Path(__file__).parent
CLIPS = HERE.parent / "out" / "probe_clips"
SR = 16_000
FRAME = SR * FRAME_MS // 1000      # 512 samples, the only size Silero takes at 16 kHz


class SileroVAD:
    """One instance per call: the model carries memory from frame to frame."""

    def __init__(self) -> None:
        opts = onnxruntime.SessionOptions()
        opts.inter_op_num_threads = opts.intra_op_num_threads = 1
        self.model = onnxruntime.InferenceSession(str(HERE / "bin" / "silero_vad.onnx"), opts, providers=["CPUExecutionProvider"])
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.tail = np.zeros((1, 64), dtype=np.float32)               # the model also wants the last 4 ms before the frame

    def __call__(self, pcm: bytes) -> float:
        x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)[None] / 32768
        out, self.state = self.model.run(None, {"input": np.concatenate([self.tail, x], axis=1), "state": self.state,
                                                "sr": np.array(SR, dtype=np.int64)})
        self.tail = x[:, -64:]
        return float(out[0, 0])


class Call:
    """Joins the LiveKit room as the agent, listens to the one person in it and sends events back to the page."""

    def __init__(self, url: str, token: str, sarvam_key: str, language: str, pace: float = 1.0) -> None:
        self.url, self.token = url, token
        self.room = rtc.Room()
        self.stt = SarvamSTT(sarvam_key, lambda *a: self.ears.on_text(*a), lambda m: self.emit({"type": "error", "message": m}),
                             language, keyterms=["ROX", "Kabir"])
        self.ears = Ears(self.stt, self._heard)
        self.speaker = rtc.AudioSource(SR, 1, queue_size_ms=200)
        self.tts = SarvamTTS(sarvam_key)
        desk = Desk(lambda job, what: self.talk.on_job(job, what), World(pace))
        self.talk = Conversation(self.ears, self.speaker, self.tts, Talker(desk), self.emit, language)
        self.events: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.over = asyncio.Event()
        self.jobs: set[asyncio.Task] = set()
        self.listener: asyncio.Task | None = None
        self.echo: asyncio.Task | None = None

    def emit(self, event: dict[str, Any]) -> None:
        if event["type"] in ("turn", "noise", "error"):
            log.info("%s", json.dumps(event, ensure_ascii=False))
        self.events.put_nowait(event)

    def _heard(self, event: dict[str, Any]) -> None:
        self.emit(event)
        self.talk.on_ears(event)

    def _spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.jobs.add(task)

        def done(t: asyncio.Task) -> None:
            self.jobs.discard(t)
            if not t.cancelled() and (e := t.exception()):
                log.error("call failed", exc_info=e)
                self.over.set()

        task.add_done_callback(done)
        return task

    async def run(self, max_s: float) -> None:
        room = self.room

        @room.on("track_subscribed")
        def _(track: rtc.Track, *_a: Any) -> None:
            if track.kind == rtc.TrackKind.KIND_AUDIO:
                if self.listener:
                    self.listener.cancel()
                self.listener = self._spawn(self._listen(track))

        @room.on("data_received")
        def _(packet: rtc.DataPacket) -> None:
            self._command(packet.data)

        @room.on("participant_disconnected")
        def _(*_a: Any) -> None:
            self.over.set()

        @room.on("disconnected")
        def _(*_a: Any) -> None:
            self.over.set()

        try:
            await room.connect(self.url, self.token)
            await room.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track("agent", self.speaker))
            self._spawn(self._post())
            self.tts.open()
            self._spawn(self.stt.run())
            self._spawn(self.talk.run())
            self._spawn(self._nobody_came())
            try:
                await asyncio.wait_for(self.over.wait(), max_s)
            except TimeoutError:
                log.info("call reached its %.0f s limit", max_s)
        finally:
            jobs = list(self.jobs)
            for j in jobs:
                j.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            await self.tts.close()
            await room.disconnect()
            log.info("call over: %d turns, %.1f s of audio sent to speech-to-text, %d letters spoken", self.ears.count, self.stt.audio_s, self.tts.chars)

    async def _nobody_came(self) -> None:
        await asyncio.sleep(30)
        if not self.room.remote_participants:
            self.over.set()

    async def _post(self) -> None:
        while True:
            event = await self.events.get()
            await self.room.local_participant.publish_data(json.dumps(event, ensure_ascii=False), topic="ears")

    async def _listen(self, track: rtc.Track) -> None:
        vad = SileroVAD()
        stream = rtc.AudioStream(track, sample_rate=SR, num_channels=1, frame_size_ms=FRAME_MS)
        buf = bytearray()
        try:
            async for event in stream:
                buf.extend(event.frame.data.tobytes())
                while len(buf) >= FRAME * 2:
                    pcm = bytes(buf[:FRAME * 2])
                    del buf[:FRAME * 2]
                    self.ears.frame(pcm, vad(pcm))
        finally:
            await stream.aclose()

    # ---------- messages from the page ----------
    def _command(self, data: bytes) -> None:
        try:
            m = json.loads(data)
        except ValueError:
            return
        if m.get("type") == "language" and m.get("code") in LANGUAGES:
            self.stt.set_language(m["code"])
        elif m.get("type") == "decide":
            self.talk.decide(str(m.get("job")), str(m.get("approval")), m.get("yes") is True)
        elif m.get("type") == "echo_test" and not (self.echo and not self.echo.done()):
            self.echo = self._spawn(self._echo_test())

    async def _echo_test(self, seconds: float = 30) -> None:
        """Play the agent's voice for a while. You stay quiet, so every trigger is echo that got through."""
        clips = [f.read_bytes() for f in sorted(CLIPS.glob("*.pcm"))]
        if not clips:
            self.emit({"type": "error", "message": "No voice clips yet. Run preview/probe_stt_llm.py once to make them."})
            return
        before, sent, i = self.ears.count, 0.0, 0
        self.talk.mouth.hold()
        self.talk.paused = self.ears.agent_talking = True
        self.emit({"type": "echo_start", "seconds": seconds})
        try:
            step = SR // 50                                            # 20 ms
            while sent < seconds:
                pcm = clips[i % len(clips)] + bytes(SR)                # half a second between lines
                i += 1
                for k in range(0, len(pcm) - step * 2 + 1, step * 2):
                    await self.speaker.capture_frame(rtc.AudioFrame(pcm[k:k + step * 2], SR, 1, step))
                    sent += 0.02
                    if sent >= seconds:
                        break
            await self.speaker.wait_for_playout()
            await asyncio.sleep(0.3)
        finally:
            self.talk.paused = self.ears.agent_talking = False
            self.talk.you_talk = False
            self.talk.mouth.release()
        self.emit({"type": "echo_result", "triggers": self.ears.count - before, "seconds": seconds})


LANGUAGES = {"auto", "en-IN", "hi-IN", "pa-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "or-IN", "ta-IN", "te-IN", "ur-IN"}
