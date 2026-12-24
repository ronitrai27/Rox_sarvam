"""Sarvam speech. SarvamSTT: saaras:v4 realtime speech-to-text. SarvamTTS: bulbul:v4-flash text-to-speech.

Why speech-to-text keeps one socket for the whole call: with language "auto", Sarvam remembers the language it heard, so later short pieces come back in the right
script (measured 2026-12-23). Fixing one language makes it write English in Gurmukhi letters, so "auto" is the default.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

import websockets

log = logging.getLogger("stt")
URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
CHUNK = 3200                       # 100 ms of 16 kHz audio; Sarvam refuses pieces over 500 ms


@dataclass
class _Segment:
    audio: bytearray = field(default_factory=bytearray)
    flushed: bool = False


class SarvamSTT:
    """start() opens a segment, feed() adds audio, flush() asks for its final text. If the socket drops, every segment
    without a final text is sent again on the new one, so nothing you said is lost."""

    def __init__(self, api_key: str, on_text: Callable[[int, str, bool, str | None], None],
                 on_error: Callable[[str], None], language: str = "auto", keyterms: list[str] | None = None) -> None:
        self.api_key, self.on_text, self.on_error = api_key, on_text, on_error
        self.language, self.keyterms = language, keyterms or []
        self.count = 0
        self.open: dict[int, _Segment] = {}
        self.audio_s = 0.0
        self.order: list[int] = []                                     # segment number per utterance on this socket
        self.out: asyncio.Queue[str | bytes] | None = None             # None while there is no socket

    # ---------- used by the engine ----------
    def start(self) -> int:
        self.count += 1
        self.open[self.count] = _Segment()
        self.order.append(self.count)
        self._send('{"event":"speech_start"}')
        return self.count

    def feed(self, pcm: bytes) -> None:
        self.open[self.count].audio.extend(pcm)
        self.audio_s += len(pcm) / 32000
        for i in range(0, len(pcm), CHUNK):
            self._send(pcm[i:i + CHUNK])

    def flush(self) -> None:
        self.open[self.count].flushed = True
        self._send('{"event":"flush"}')

    def set_language(self, code: str) -> None:
        self.language = code
        self._send(json.dumps({"event": "config.update", "language_code": code}))

    def _send(self, item: str | bytes) -> None:
        if self.out is not None:
            self.out.put_nowait(item)

    # ---------- connection ----------
    async def run(self) -> None:
        wait = 0.3
        while True:
            began = time.monotonic()
            try:
                await self._session()
            except PermissionError as e:                               # bad key or no credit: retrying won't help
                self.on_error(str(e))
                return
            except (OSError, websockets.WebSocketException, TimeoutError) as e:
                log.warning("socket lost (%s: %s), reconnecting in %.1f s", type(e).__name__, str(e)[:120], wait)
            finally:
                self.out = None
            if time.monotonic() - began > 10:                          # it was a healthy socket: start the back-off over
                wait = 0.3
            await asyncio.sleep(wait)
            wait = min(5.0, wait * 2)

    async def _session(self) -> None:
        query = {"model": "saaras:v4", "language_code": self.language, "stream_type": "fast", "endpointing": "manual",
                 "encoding": "linear16", "sample_rate": 16000}
        if self.keyterms:
            query["keyterms"] = json.dumps(self.keyterms)
        async with websockets.connect(f"{URL}?{urlencode(query)}", additional_headers={"API-SUBSCRIPTION-KEY": self.api_key},
                                      open_timeout=8) as ws:
            self.out = asyncio.Queue()
            self.order = list(self.open)
            for seg in self.open.values():                             # replay what has no final text yet
                self._send('{"event":"speech_start"}')
                for i in range(0, len(seg.audio), CHUNK):
                    self._send(bytes(seg.audio[i:i + CHUNK]))
                if seg.flushed:
                    self._send('{"event":"flush"}')
            jobs = [asyncio.create_task(f(ws)) for f in (self._writer, self._reader, self._pinger)]
            try:
                done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
                for j in done:
                    j.result()
            finally:
                for j in jobs:
                    j.cancel()
                await asyncio.gather(*jobs, return_exceptions=True)

    async def _writer(self, ws: websockets.ClientConnection) -> None:
        assert self.out
        while True:
            await ws.send(await self.out.get())

    async def _pinger(self, ws: websockets.ClientConnection) -> None:
        while True:                                                    # Sarvam closes a socket with no traffic after 60 s
            await asyncio.sleep(20)
            await ws.send('{"event":"ping"}')

    async def _reader(self, ws: websockets.ClientConnection) -> None:
        async for raw in ws:
            m = json.loads(raw)
            kind = m.get("event")
            if kind in ("transcript.partial", "transcript.final"):
                i = m["utterance_idx"]
                if i >= len(self.order):
                    continue
                seg, final = self.order[i], kind.endswith("final")
                if final:
                    self.open.pop(seg, None)
                self.on_text(seg, m.get("text") or "", final, m.get("language"))
            elif kind == "error":
                log.warning("sarvam error: %s", m)
                if m.get("code") == "invalid_subscription_key" or m.get("status_code") in (401, 402, 403):
                    raise PermissionError(f"Speech-to-text refused the request: {m.get('message', 'check SARVAM_API_KEY')}")
        with contextlib.suppress(Exception):
            log.info("socket closed: %s %s", ws.close_code, ws.close_reason)


# ---------- text-to-speech ----------
TTS_URL = "wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash&send_completion_event=true"
# The same person in every language. Sarvam's own Punjabi and Tamil voices for this model are all male.
VOICES = {"en-IN": "simran_en_conversation"}
VOICE = "simran_hi_conversation"


class SarvamTTS:
    """say() turns one sentence into 16 kHz audio, piece by piece. Connecting takes over a second, so SPARE sockets wait
    ready. Sarvam has no "stop" message: a sentence cut off halfway costs its socket, which is closed and replaced."""

    SPARE = 3

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self.ready: asyncio.Queue[tuple[websockets.ClientConnection, list[str]]] = asyncio.Queue()
        self.jobs: set[asyncio.Task[None]] = set()
        self.chars = 0

    def open(self) -> None:
        for _ in range(self.SPARE):
            self._spawn(self._connect())
        self._spawn(self._keep_alive())

    async def close(self) -> None:
        for j in list(self.jobs):
            j.cancel()
        await asyncio.gather(*self.jobs, return_exceptions=True)
        while not self.ready.empty():
            await self.ready.get_nowait()[0].close()

    async def say(self, text: str, language: str) -> AsyncIterator[bytes]:
        for attempt in (1, 2):
            got = False
            try:
                async for pcm in self._say(text, language):
                    got = True
                    yield pcm
                return
            except (OSError, websockets.WebSocketException, TimeoutError, RuntimeError) as e:
                log.warning("speaking failed (%s: %s)", type(e).__name__, str(e)[:160])
                if got or attempt == 2:
                    raise RuntimeError("Text-to-speech failed.") from e

    async def _say(self, text: str, language: str) -> AsyncIterator[bytes]:
        async with asyncio.timeout(8):
            while True:
                ws, voice = await self.ready.get()
                if ws.close_code is None:
                    break
                self._spawn(self._connect())
        clean = False
        try:
            if voice != [language]:
                await ws.send(json.dumps({"type": "config", "data": {
                    "language_code": language, "speaker": VOICES.get(language, VOICE), "speech_sample_rate": 16000,
                    "output_audio_codec": "linear16", "enable_preprocessing": True, "min_buffer_size": 30}}))
                voice[:] = [language]
            self.chars += len(text)
            await ws.send(json.dumps({"type": "text", "data": {"text": text}}))
            await ws.send('{"type":"flush"}')
            while True:
                m = json.loads(await asyncio.wait_for(ws.recv(), 5))
                if m["type"] == "audio":
                    pcm = base64.b64decode(m["data"]["audio"])
                    yield pcm[44:] if pcm[:4] == b"RIFF" else pcm
                elif m["type"] == "event" and m["data"].get("event_type") == "final":
                    clean = True
                    return
                elif m["type"] == "error":
                    raise RuntimeError(str(m["data"])[:200])
        finally:
            if clean:
                self.ready.put_nowait((ws, voice))
            else:
                self._spawn(ws.close())
                self._spawn(self._connect())

    async def _connect(self) -> None:
        wait = 0.3
        while True:
            try:
                ws = await websockets.connect(TTS_URL, additional_headers={"Api-Subscription-Key": self.api_key}, open_timeout=8)
                self.ready.put_nowait((ws, []))
                return
            except (OSError, websockets.WebSocketException, TimeoutError) as e:
                log.warning("text-to-speech connection failed (%s: %s)", type(e).__name__, str(e)[:120])
            await asyncio.sleep(wait)
            wait = min(10.0, wait * 2)

    async def _keep_alive(self) -> None:
        while True:                                                    # Sarvam closes a socket that is silent for 60 s
            await asyncio.sleep(25)
            for _ in range(self.ready.qsize()):
                ws, voice = self.ready.get_nowait()
                try:
                    await ws.send('{"type":"ping"}')
                    self.ready.put_nowait((ws, voice))
                except websockets.WebSocketException:
                    self._spawn(self._connect())

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
