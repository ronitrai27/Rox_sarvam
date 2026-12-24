"""The ears: decides when you started talking, paused, went on, or finished. Knows nothing about LiveKit or Sarvam.

It is fed one 32 ms frame at a time with Silero's speech probability, and talks to any speech-to-text object that has
start() / feed() / flush(). Pause rules (docs/Voice_Pipeline.md section 4):

    ~190 ms quiet   ask for the text early (you may still go on)
     600 ms quiet   turn over; step 2 adds a model that can end it from 300 ms
    1000 ms quiet   turn over even if the words sound unfinished ("... and", "... ਤੇ")
"""

from __future__ import annotations

import re
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

FRAME_MS = 32

# Words a finished sentence rarely ends on. Finals arrive in native script, so each language needs its own spelling.
UNFINISHED = set(
    "and so but or um uh the a to of with because like then if "
    "aur toh to ki ke lekin kyunki matlab agar te par "
    "और तो कि के लेकिन क्योंकि मतलब अगर या "
    "ਅਤੇ ਤੇ ਕਿ ਪਰ ਕਿਉਂਕਿ ਮਤਲਬ ਜੇ ਜਾਂ ਤਾਂ".split()
)


@dataclass
class Config:
    start_p: float = 0.5          # speech probability that can start a turn
    barge_p: float = 0.65         # stricter while the agent is talking, so its echo doesn't count
    stay_p: float = 0.35          # once talking, anything above this is still speech
    start_ms: int = 96
    barge_ms: int = 128
    resume_ms: int = 64
    flush_ms: int = 180
    end_ms: int = 600
    long_ms: int = 1000
    give_up_ms: int = 2500        # the text never came: finish with what we have
    preroll_ms: int = 320         # sound from before the trigger, so the first word isn't cut
    max_segment_s: float = 20
    rejoin_s: float = 10          # after a pause, send the turn so far again if it is shorter than this (see _segment)


class STT(Protocol):
    def start(self) -> int: ...
    def feed(self, pcm: bytes) -> None: ...
    def flush(self) -> None: ...


@dataclass
class Turn:
    n: int
    barge_in: bool
    segments: list[int] = field(default_factory=list)
    text: dict[int, str] = field(default_factory=dict)
    final: set[int] = field(default_factory=set)
    language: str | None = None
    pauses: int = 0
    audio: bytearray = field(default_factory=bytearray)   # what the current segment was sent
    t_voice_end: float = 0.0
    t_flush: float = 0.0
    t_final: float = 0.0

    def words(self) -> str:
        return " ".join(t for s in self.segments if (t := self.text.get(s, "").strip()))

    def ready(self) -> bool:
        return all(s in self.final for s in self.segments)


def sounds_unfinished(text: str) -> bool:
    """A free check on the last word. A final '?' or '!' always counts as finished."""
    text = text.strip()
    if text.endswith(("?", "!")):
        return False
    words = re.sub(r"[.,।…\-]", " ", text.lower()).split()
    return bool(words) and words[-1] in UNFINISHED


class Ears:
    def __init__(self, stt: STT, emit: Callable[[dict[str, Any]], None], cfg: Config | None = None,
                 clock: Callable[[], float] = time.perf_counter) -> None:
        self.stt, self.emit, self.cfg, self.clock = stt, emit, cfg or Config(), clock
        self.agent_talking = False
        self.turn: Turn | None = None
        self.count = 0
        self.voiced_ms = self.quiet_ms = self.segment_ms = 0
        self.flushed = False
        self.preroll: deque[bytes] = deque(maxlen=self.cfg.preroll_ms // FRAME_MS)

    # ---------- audio side ----------
    def frame(self, pcm: bytes, p: float) -> None:
        c, t = self.cfg, self.turn
        if t is None or self.flushed:                                   # nothing open: watch for (more) speech
            self.preroll.append(pcm)
            barge = t is None and self.agent_talking
            need_p = c.barge_p if barge else c.start_p
            need_ms = c.barge_ms if barge else c.resume_ms if t else c.start_ms
            self.voiced_ms = self.voiced_ms + FRAME_MS if p >= need_p else max(0, self.voiced_ms - 2 * FRAME_MS)
            if self.voiced_ms >= need_ms:
                self._open(barge)
            elif t:
                self.quiet_ms += FRAME_MS
                self._maybe_end()
            return

        self._feed(pcm)
        if p >= c.stay_p:
            self.quiet_ms = 0
            t.t_voice_end = self.clock()
        else:
            self.quiet_ms += FRAME_MS
        if self.quiet_ms >= c.flush_ms:
            self.stt.flush()
            self.flushed, self.voiced_ms = True, 0
            self.preroll.clear()
            t.t_flush = self.clock()
            self.emit({"type": "pause", "turn": t.n})
        elif self.segment_ms >= c.max_segment_s * 1000:                 # a long monologue: cut the audio, not the turn
            self.stt.flush()
            self._segment()

    def _open(self, barge: bool) -> None:
        if self.turn is None:
            self.count += 1
            self.turn = Turn(self.count, barge)
            self.emit({"type": "speech", "turn": self.count, "barge_in": barge})
        else:
            self.turn.pauses += 1
            self.emit({"type": "resume", "turn": self.turn.n})
        self._segment(rejoin=True)
        for pcm in self.preroll:
            self._feed(pcm)
        self.preroll.clear()
        self.flushed, self.quiet_ms, self.voiced_ms = False, 0, 0
        self.turn.t_voice_end = self.clock()

    def _feed(self, pcm: bytes) -> None:
        assert self.turn
        self.stt.feed(pcm)
        self.turn.audio.extend(pcm)
        self.segment_ms += FRAME_MS

    def _segment(self, rejoin: bool = False) -> None:
        """Open the next piece of the turn. After a short pause the earlier audio is sent again, so speech-to-text hears
        "Mira, ... kal subah" as one sentence. Heard alone, "Mira" is taken for English and the rest gets the wrong script."""
        t = self.turn
        assert t
        new = self.stt.start()
        if rejoin and t.segments and self.segment_ms < self.cfg.rejoin_s * 1000:
            old = t.segments.pop()
            t.final.discard(old)
            t.text[new] = t.text.pop(old, "")                           # keep showing the old words until better ones arrive
            self.stt.feed(bytes(t.audio))
        else:
            t.audio.clear()
            self.segment_ms = 0
        t.segments.append(new)

    def _maybe_end(self) -> None:
        t, c = self.turn, self.cfg
        assert t
        if not t.ready():
            if self.quiet_ms < c.give_up_ms:
                return
        elif t.words() and self.quiet_ms < (c.long_ms if sounds_unfinished(t.words()) else c.end_ms):
            return
        now = self.clock()
        self.turn, self.flushed, self.voiced_ms = None, False, 0
        if not t.words():
            self.emit({"type": "noise", "turn": t.n})
            return
        self.emit({
            "type": "turn", "turn": t.n, "text": t.words(), "language": t.language, "barge_in": t.barge_in, "pauses": t.pauses,
            "complete": t.ready(),
            "ms": {"pause": round((t.t_flush - t.t_voice_end) * 1000),
                   "text": round((t.t_final - t.t_voice_end) * 1000) if t.ready() else None,
                   "end": round((now - t.t_voice_end) * 1000)},
        })

    # ---------- text side ----------
    def on_text(self, segment: int, text: str, final: bool, language: str | None) -> None:
        t = self.turn
        if t is None or segment not in t.segments or segment in t.final:
            return                                                      # belongs to a turn that is already over
        if not final and len(text) < len(t.text.get(segment, "")):
            return                                                      # still catching up with words we already show
        t.text[segment] = text
        if final:
            t.final.add(segment)
            t.t_final = self.clock()
            t.language = language or t.language
        if t.words():
            self.emit({"type": "text", "turn": t.n, "text": t.words(), "final": t.ready(), "language": language})
