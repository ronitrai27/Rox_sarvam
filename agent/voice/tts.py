"""Text to speech: Sarvam Bulbul v4-flash. say() turns one sentence into 16 kHz audio, piece by piece.

Connecting takes over a second, so spare sockets wait ready. Sarvam has no "stop" message: a sentence that is cut off costs its
socket, which is closed and replaced. Bulbul starts with up to 0.3 s of silence, which is cut so ROX answers sooner. ROX keeps one voice for all Indian languages and its English twin.
"""

import asyncio
import base64
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import numpy as np
import websockets

log = logging.getLogger("tts")
URL = "wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash&send_completion_event=true"
VOICES = {"en-IN": "simran_en_conversation"}
VOICE = "simran_hi_conversation"
SILENCE = 60


def cut_silence(pcm: bytes) -> bytes:
    loud = np.flatnonzero(np.abs(np.frombuffer(pcm, np.int16).astype(int)) > SILENCE)
    return pcm[loud[0] * 2 :] if len(loud) else b""


class SarvamTTS:
    SPARE = 3

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self.ready: asyncio.Queue[tuple[websockets.ClientConnection, list[str]]] = asyncio.Queue()
        self.jobs: set[asyncio.Task[None]] = set()
        self.letters = 0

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
                    pcm = pcm if got else cut_silence(pcm)
                    if pcm:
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
                await ws.send(
                    json.dumps(
                        {
                            "type": "config",
                            "data": {
                                "language_code": language,
                                "speaker": VOICES.get(language, VOICE),
                                "speech_sample_rate": 16000,
                                "output_audio_codec": "linear16",
                                "enable_preprocessing": True,
                                "min_buffer_size": 30,
                            },
                        }
                    )
                )
                voice[:] = [language]
            self.letters += len(text)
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
                ws = await websockets.connect(URL, additional_headers={"Api-Subscription-Key": self.api_key}, open_timeout=8)
                self.ready.put_nowait((ws, []))
                return
            except (OSError, websockets.WebSocketException, TimeoutError) as e:
                log.warning("text-to-speech connection failed (%s: %s)", type(e).__name__, str(e)[:120])
            await asyncio.sleep(wait)
            wait = min(10.0, wait * 2)

    async def _keep_alive(self) -> None:
        while True:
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
