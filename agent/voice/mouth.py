"""Plays what ROX says in 20 ms steps, so she can stop at once and we know exactly which words were heard."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from livekit import rtc

SAMPLE_RATE = 16_000
STEP = SAMPLE_RATE // 50 * 2
BYTES_PER_LETTER = SAMPLE_RATE // 7


class Speaker(Protocol):
    @property
    def queued_duration(self) -> float: ...
    def clear_queue(self) -> None: ...
    async def capture_frame(self, frame: rtc.AudioFrame) -> None: ...
    async def wait_for_playout(self) -> None: ...


@dataclass
class Sentence:
    text: str
    start: int
    end: int | None = None
    shown: bool = False


@dataclass
class Line:
    audio: bytearray = field(default_factory=bytearray)
    played: int = 0
    sentences: list[Sentence] = field(default_factory=list)
    complete: bool = False

    def heard(self) -> str:
        heard = []
        for sentence in self.sentences:
            if self.played <= sentence.start:
                break
            end = sentence.end or sentence.start + len(sentence.text) * BYTES_PER_LETTER
            share = (self.played - sentence.start) / max(end - sentence.start, 1)
            words = sentence.text.split()
            heard.append(sentence.text if share > 0.95 else " ".join(words[: round(share * len(words))]))
        return " ".join(heard).strip()

    def unheard(self) -> str:
        return " ".join(sentence.text for sentence in self.sentences)[len(self.heard()) :].strip()

    def almost_over(self) -> bool:
        return self.complete and self.played >= 0.8 * len(self.audio)


class Mouth:
    def __init__(
        self,
        speaker: Speaker,
        on_start: Callable[[], None],
        on_sentence: Callable[[str], None],
        on_end: Callable[[], None],
    ) -> None:
        self.speaker, self.on_start, self.on_sentence, self.on_end = speaker, on_start, on_sentence, on_end
        self.line: Line | None = None
        self.held = False
        self.wake = asyncio.Event()

    def play(self, line: Line) -> None:
        self.line = line
        self.wake.set()

    def hold(self) -> None:
        if self.held:
            return
        self.held = True
        if self.line:
            not_heard = int(self.speaker.queued_duration * SAMPLE_RATE) * 2
            self.line.played = max(0, self.line.played - not_heard)
        self.speaker.clear_queue()

    def release(self) -> None:
        self.held = False
        self.wake.set()

    def stop(self) -> None:
        self.hold()
        self.line, self.held = None, False

    async def run(self) -> None:
        while True:
            line = self.line
            if line and not self.held and line.played < len(line.audio):
                await self._play_step(line)
            elif line and not self.held and line.complete:
                await self._finish(line)
            else:
                self.wake.clear()
                await self.wake.wait()

    async def _play_step(self, line: Line) -> None:
        if line.played == 0:
            self.on_start()
        for sentence in line.sentences:
            if not sentence.shown and line.played >= sentence.start:
                sentence.shown = True
                self.on_sentence(sentence.text)
        pcm = bytes(line.audio[line.played : line.played + STEP])
        line.played += len(pcm)
        await self.speaker.capture_frame(rtc.AudioFrame(pcm.ljust(STEP, b"\0"), SAMPLE_RATE, 1, STEP // 2))

    async def _finish(self, line: Line) -> None:
        await self.speaker.wait_for_playout()
        if self.line is line and not self.held and line.played >= len(line.audio):
            self.line = None
            self.on_end()
