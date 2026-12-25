"""Speech to text: Sarvam Saaras v4 over one realtime socket for the whole call.

start() opens a segment, feed() adds audio, flush() asks for its final text. If the socket drops, every segment without a final
text is sent again on the new one, so nothing the user said is lost. Language "auto" works best: with a fixed language, English
words come back in the wrong script. Sarvam keeps the first language it hears, so every segment asks it to listen afresh;
otherwise English after Telugu arrives in Telugu letters. Sarvam takes at most 500 ms per message and closes a socket that is silent for 60 s.
"""

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlencode

import websockets

log = logging.getLogger("stt")
URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
PIECE_BYTES = 3200
FORGET_LANGUAGE = json.dumps({"event": "config.update", "language_code": "auto"})


@dataclass
class Segment:
    audio: bytearray = field(default_factory=bytearray)
    flushed: bool = False


class SarvamSTT:
    def __init__(
        self,
        api_key: str,
        on_text: Callable[[int, str, bool, str | None], None],
        on_error: Callable[[str], None],
        language: str = "auto",
        keyterms: list[str] | None = None,
    ) -> None:
        self.api_key, self.on_text, self.on_error = api_key, on_text, on_error
        self.language, self.keyterms = language, keyterms or []
        self.count = 0
        self.open: dict[int, Segment] = {}
        self.seconds = 0.0
        self.order: list[int] = []
        self.out: asyncio.Queue[str | bytes] | None = None

    def start(self) -> int:
        self.count += 1
        self.open[self.count] = Segment()
        self.order.append(self.count)
        if self.language == "auto":
            self._send(FORGET_LANGUAGE)
        self._send('{"event":"speech_start"}')
        return self.count

    def feed(self, pcm: bytes) -> None:
        self.open[self.count].audio.extend(pcm)
        self.seconds += len(pcm) / 32000
        for i in range(0, len(pcm), PIECE_BYTES):
            self._send(pcm[i : i + PIECE_BYTES])

    def flush(self) -> None:
        self.open[self.count].flushed = True
        self._send('{"event":"flush"}')

    def set_language(self, code: str) -> None:
        self.language = code
        self._send(json.dumps({"event": "config.update", "language_code": code}))

    def _send(self, item: str | bytes) -> None:
        if self.out is not None:
            self.out.put_nowait(item)

    async def run(self) -> None:
        wait = 0.3
        while True:
            began = time.monotonic()
            try:
                await self._session()
            except PermissionError as e:
                self.on_error(str(e))
                return
            except (OSError, websockets.WebSocketException, TimeoutError) as e:
                log.warning("socket lost (%s: %s), reconnecting in %.1f s", type(e).__name__, str(e)[:120], wait)
            finally:
                self.out = None
            if time.monotonic() - began > 10:
                wait = 0.3
            await asyncio.sleep(wait)
            wait = min(5.0, wait * 2)

    async def _session(self) -> None:
        query = {
            "model": "saaras:v4",
            "language_code": self.language,
            "stream_type": "fast",
            "endpointing": "manual",
            "encoding": "linear16",
            "sample_rate": 16000,
        }
        if self.keyterms:
            query["keyterms"] = json.dumps(self.keyterms)
        async with websockets.connect(
            f"{URL}?{urlencode(query)}", additional_headers={"API-SUBSCRIPTION-KEY": self.api_key}, open_timeout=8
        ) as ws:
            self.out = asyncio.Queue()
            self.order = list(self.open)
            for seg in self.open.values():
                self._send('{"event":"speech_start"}')
                for i in range(0, len(seg.audio), PIECE_BYTES):
                    self._send(bytes(seg.audio[i : i + PIECE_BYTES]))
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
        while True:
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
