"""Decides when the user started talking, paused, went on, or finished. Knows nothing about LiveKit or Sarvam.

It gets one 32 ms frame at a time with Silero's speech probability. Pauses:
    180 ms quiet    ask for the text early, the user may still go on
    600 ms quiet    the turn is over
    1000 ms quiet   the turn is over even if the words sound unfinished ("... and", "... तो")

After a short pause the earlier audio is sent again, so speech-to-text hears the whole sentence and picks the right language.
While ROX talks, speech must be a little clearer and longer to count, so her own echo doesn't interrupt her.
"""

import re
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

FRAME_MS = 32

UNFINISHED = set(
    ["and", "so", "but", "or", "um", "uh", "the", "a", "to", "of", "with", "because", "like", "then", "if", "aur", "toh", "to", "ki", "ke", "lekin", "kyunki", "matlab", "agar", "te", "par", "और", "तो", "कि", "के", "लेकिन", "क्योंकि", "मतलब", "अगर", "या", "ਅਤੇ", "ਤੇ", "ਕਿ", "ਪਰ", "ਕਿਉਂਕਿ", "ਮਤਲਬ", "ਜੇ", "ਜਾਂ", "ਤਾਂ"]
)


@dataclass
class Config:
    start_chance: float = 0.5
    interrupt_chance: float = 0.65
    stay_chance: float = 0.35
    start_ms: int = 96
    interrupt_ms: int = 128
    resume_ms: int = 64
    pause_ms: int = 180
    end_ms: int = 600
    long_end_ms: int = 1000
    give_up_ms: int = 2500
    before_start_ms: int = 320
    max_segment_ms: int = 20_000
    rejoin_ms: int = 10_000


class SpeechToText(Protocol):
    def start(self) -> int: ...
    def feed(self, pcm: bytes) -> None: ...
    def flush(self) -> None: ...


@dataclass
class Turn:
    number: int
    segments: list[int] = field(default_factory=list)
    texts: dict[int, str] = field(default_factory=dict)
    final: set[int] = field(default_factory=set)
    language: str | None = None
    audio: bytearray = field(default_factory=bytearray)
    voice_ended: float = 0.0

    def text(self) -> str:
        parts = (self.texts.get(segment, "").strip() for segment in self.segments)
        return " ".join(part for part in parts if part)

    def is_final(self) -> bool:
        return all(segment in self.final for segment in self.segments)


def sounds_unfinished(text: str) -> bool:
    text = text.strip()
    if text.endswith(("?", "!")):
        return False
    words = re.sub(r"[.,।…\-]", " ", text.lower()).split()
    return bool(words) and words[-1] in UNFINISHED


class Ears:
    def __init__(
        self,
        stt: SpeechToText,
        tell: Callable[[dict[str, Any]], None],
        config: Config | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.stt, self.tell, self.config, self.clock = stt, tell, config or Config(), clock
        self.rox_talking = False
        self.turn: Turn | None = None
        self.turns = 0
        self.voiced_ms = self.quiet_ms = self.segment_ms = 0
        self.paused = False
        self.before: deque[bytes] = deque(maxlen=self.config.before_start_ms // FRAME_MS)

    def frame(self, pcm: bytes, chance: float) -> None:
        if self.turn is None or self.paused:
            self._wait_for_speech(pcm, chance)
        else:
            self._follow_speech(self.turn, pcm, chance)

    def _wait_for_speech(self, pcm: bytes, chance: float) -> None:
        config = self.config
        self.before.append(pcm)
        if self.turn:
            enough, needed_ms = config.start_chance, config.resume_ms
        elif self.rox_talking:
            enough, needed_ms = config.interrupt_chance, config.interrupt_ms
        else:
            enough, needed_ms = config.start_chance, config.start_ms

        self.voiced_ms = self.voiced_ms + FRAME_MS if chance >= enough else max(0, self.voiced_ms - 2 * FRAME_MS)
        if self.voiced_ms >= needed_ms:
            self._speech_begins()
        elif self.turn:
            self.quiet_ms += FRAME_MS
            self._maybe_end(self.turn)

    def _follow_speech(self, turn: Turn, pcm: bytes, chance: float) -> None:
        self._feed(turn, pcm)
        if chance >= self.config.stay_chance:
            self.quiet_ms = 0
            turn.voice_ended = self.clock()
        else:
            self.quiet_ms += FRAME_MS

        if self.quiet_ms >= self.config.pause_ms:
            self.stt.flush()
            self.paused, self.voiced_ms = True, 0
            self.before.clear()
        elif self.segment_ms >= self.config.max_segment_ms:
            self.stt.flush()
            self._new_segment(turn)

    def _speech_begins(self) -> None:
        if self.turn is None:
            self.turns += 1
            self.turn = Turn(self.turns)
            self.tell({"type": "speech"})
        else:
            self.tell({"type": "resume"})
        self._new_segment(self.turn, rejoin=True)
        for pcm in self.before:
            self._feed(self.turn, pcm)
        self.before.clear()
        self.paused, self.quiet_ms, self.voiced_ms = False, 0, 0
        self.turn.voice_ended = self.clock()

    def _feed(self, turn: Turn, pcm: bytes) -> None:
        self.stt.feed(pcm)
        turn.audio.extend(pcm)
        self.segment_ms += FRAME_MS

    def _new_segment(self, turn: Turn, rejoin: bool = False) -> None:
        new = self.stt.start()
        if rejoin and turn.segments and self.segment_ms < self.config.rejoin_ms:
            old = turn.segments.pop()
            turn.final.discard(old)
            turn.texts[new] = turn.texts.pop(old, "")
            self.stt.feed(bytes(turn.audio))
        else:
            turn.audio.clear()
            self.segment_ms = 0
        turn.segments.append(new)

    def _maybe_end(self, turn: Turn) -> None:
        text = turn.text()
        if not turn.is_final():
            wait_ms = self.config.give_up_ms
        elif not text:
            wait_ms = 0
        elif sounds_unfinished(text):
            wait_ms = self.config.long_end_ms
        else:
            wait_ms = self.config.end_ms
        if self.quiet_ms < wait_ms:
            return

        self.turn, self.paused, self.voiced_ms = None, False, 0
        if text:
            self.tell({"type": "turn", "text": text, "language": turn.language, "voice_ended": turn.voice_ended})
        else:
            self.tell({"type": "noise"})

    def on_text(self, segment: int, text: str, final: bool, language: str | None) -> None:
        turn = self.turn
        if turn is None or segment not in turn.segments or segment in turn.final:
            return
        if not final and len(text) < len(turn.texts.get(segment, "")):
            return
        turn.texts[segment] = text
        if final:
            turn.final.add(segment)
            turn.language = language or turn.language
        if turn.text():
            self.tell({"type": "text", "text": turn.text(), "final": turn.is_final(), "language": language})
