"""One live conversation: joins the ears, the main agent, its background jobs and the voice.

Latency    A reply is prepared during your first short pause (~340 ms) and held back. If you go on, it is thrown away.
           If you were done, it plays the moment the turn is over.
Barge-in   Your voice pauses ROX at once. A cough or "haan" lets her go on from the same spot. Real words stop her, and
           her memory keeps only what you actually heard.
Fillers    While jobs run: real progress after 6 s of silence, never invented and never the same step twice. Results,
           approvals and failures are told as soon as nobody is speaking.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from background import Job
from engine import Ears, sounds_unfinished
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from livekit import rtc
from providers import SarvamTTS
from talker import NOTE, Context, Talker

log = logging.getLogger("talk")
SR = 16_000
STEP = SR // 50 * 2                                          # 20 ms of audio, in bytes
HUM_MS = 700                                                 # nothing to say this long after your turn: a short "hmm"
NEWS_AFTER_S, PROGRESS_AFTER_S, LONG_JOB_S = 0.5, 6.0, 20.0
MEMORY = 30                                                  # messages the main agent sees

NAMES = {"en-IN": "English", "hi-IN": "Hindi", "pa-IN": "Punjabi", "bn-IN": "Bengali", "gu-IN": "Gujarati", "kn-IN": "Kannada", "ml-IN": "Malayalam",
         "mr-IN": "Marathi", "or-IN": "Odia", "od-IN": "Odia", "ta-IN": "Tamil", "te-IN": "Telugu", "ur-IN": "Hindi"}
SCRIPTS = [("\u0A00", "\u0A7F", "pa-IN"), ("\u0900", "\u097F", "hi-IN"), ("\u0980", "\u09FF", "bn-IN"), ("\u0A80", "\u0AFF", "gu-IN"),
           ("\u0B00", "\u0B7F", "od-IN"), ("\u0B80", "\u0BFF", "ta-IN"), ("\u0C00", "\u0C7F", "te-IN"), ("\u0C80", "\u0CFF", "kn-IN"),
           ("\u0D00", "\u0D7F", "ml-IN")]
HUMS = {"en-IN": "Hmm...", "hi-IN": "हम्म...", "pa-IN": "ਹੰਮ..."}
TROUBLE = {"en-IN": "Sorry, I lost my connection for a second. Say that again?", "hi-IN": "माफ़ कीजिए, कनेक्शन में दिक्कत आई। फिर से बोलिए?",
           "pa-IN": "ਮਾਫ਼ ਕਰਨਾ, ਕਨੈਕਸ਼ਨ ਵਿੱਚ ਦਿੱਕਤ ਆਈ। ਫਿਰ ਤੋਂ ਬੋਲੋ?"}


# ---------- small word checks, all free ----------
def _set(text: str) -> set[str]:
    return set(text.split())


LISTENING = _set("hmm hm mm mhm uh huh yeah yes ok okay right haan han haa ha haanji hanji ji accha acha achha theek thik hai sahi "
                 "हाँ हां हा जी हम्म हूँ हूं अच्छा ठीक है सही ओके ਹਾਂ ਹਾਂਜੀ ਜੀ ਹੰਮ ਅੱਛਾ ਠੀਕ ਹੈ ਸਹੀ ਓਕੇ")
YES = _set("yes yeah yep sure ok okay approved haan han haanji hanji bhejo bhej हाँ हां हाँजी हांजी ठीक ओके भेजो भेज ਹਾਂ ਹਾਂਜੀ ਠੀਕ ਓਕੇ ਭੇਜੋ ਭੇਜ")
NO = _set("no nope not don't dont never nahi nahin naa mat नहीं नही मत ना ਨਹੀਂ ਨਾ ਨਾਂ ਨਹੀ")
AROUND = _set("send it go ahead please do that's thats fine good rox ji hai de do kar karo theek thik the email book post right now "
              "जी है दो दे कर करो उसे इसे ईमेल रॉक्स सही ਜੀ ਹੈ ਦਿਓ ਦੇ ਦੋ ਕਰ ਕਰੋ ਇਸਨੂੰ ਈਮੇਲ ਰੌਕਸ ਸਹੀ")
PUNJABI = _set("ajj nu di da diyan vich vichon tusi tussi tuhada tuhanu tenu mainu menu kiddan kidda kiven haanji hanji tera teri haal kithe "
               "dasso dass karde kardi rahi hain hor te kujh changa changi sat sri akal ohna ehna naal layi hunn")
HINDI = _set("aaj kal kya kyun kaise kaisi kaisa hai hain ho hoon hun mera meri mere mujhe tum tumhara tumhari aap aapka aapki kaun kaunsa sa sabse "
             "karo karna kar raha rahi nahi nahin haan ki ka ke ko se mein aur batao dekho bhejo do abhi kab kahan kitne kitna wala wale chahiye yaar")
NAMED = _set("send bhejo bhej भेजो भेज ਭੇਜੋ ਭੇਜ book post")


def words(text: str) -> list[str]:
    return [w for w in re.split(r"[\s.,!?।…\"“”;:\-]+", text.lower().replace("’", "'")) if w]


def is_listening_noise(text: str) -> bool:
    """ "haan", "hmm", "ok": you are following along, not taking over."""
    w = words(text)
    return 0 < len(w) <= 3 and all(x in LISTENING for x in w)


def yes_or_no(text: str) -> bool | None:
    """Only a clear, short yes or no counts. Anything else ("yes but shorter") goes to the main agent."""
    w = words(text)
    if not 0 < len(w) <= 7 or any(x not in YES | NO | AROUND for x in w):
        return None
    if any(x in NO for x in w):
        return False
    return True if any(x in YES for x in w) or {"send", "it"} <= set(w) or {"go", "ahead"} <= set(w) else None


def spoken_language(text: str, code: str) -> str:
    """Speech-to-text often writes short Hindi or Punjabi in Latin letters and calls it English. Common words give it away."""
    if code != "en-IN":
        return code
    w = words(text)
    punjabi, hindi = sum(x in PUNJABI for x in w), sum(x in HINDI for x in w)
    if (punjabi + hindi) * 3 < len(w) or not punjabi + hindi:
        return code
    return "pa-IN" if punjabi else "hi-IN"


def script_language(text: str, spoken: str) -> str:
    """The voice follows the script the reply is written in."""
    for low, high, code in SCRIPTS:
        if sum(low <= c <= high for c in text) > len(text) / 5:
            return "mr-IN" if code == "hi-IN" and spoken == "mr-IN" else code
    return "en-IN"


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*_#`~|<>\[\]]|[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", text)).strip()


def cut_sentences(buffer: str) -> tuple[list[str], str]:
    """Whole sentences so far, and the rest. "Dr. Rao" and "10.30" stay together."""
    done, start = [], 0
    for m in re.finditer(r"[.!?।]+[\"”']?\s+|\n+", buffer):
        if re.search(r"\b(?:Dr|Mr|Mrs|Ms|St|No|Rs)\.\s+$", buffer[start:m.end()]):
            continue
        if s := clean(buffer[start:m.end()]):
            done.append(s)
        start = m.end()
    return done, buffer[start:]


# ---------- the mouth ----------
class Speaker(Protocol):
    @property
    def queued_duration(self) -> float: ...
    def clear_queue(self) -> None: ...
    async def capture_frame(self, frame: rtc.AudioFrame) -> None: ...
    async def wait_for_playout(self) -> None: ...


@dataclass
class Line:
    """Something ROX says. Audio is added while it already plays."""
    kind: str = "reply"                                      # reply | news | progress
    audio: bytearray = field(default_factory=bytearray)
    pos: int = 0
    sentences: list[list[Any]] = field(default_factory=list)             # [text, first byte, last byte or None, shown]
    complete: bool = False

    def heard(self) -> str:
        out = []
        for text, start, end, _ in self.sentences:
            if self.pos <= start:
                break
            size = (end or start + max(len(text) * SR // 7, 1)) - start  # unfinished audio: about 14 letters a second
            part = min(1.0, (self.pos - start) / max(size, 1))
            w = text.split()
            out.append(text if part > 0.95 else " ".join(w[:round(part * len(w))]))
        return " ".join(out).strip()

    def unheard(self) -> str:
        return " ".join(s[0] for s in self.sentences)[len(self.heard()):].strip()

    def share(self) -> float:
        return self.pos / len(self.audio) if self.complete and self.audio else 0.0


class Mouth:
    """Plays one line at a time, in 20 ms steps, so it can stop within a step and knows exactly what was heard."""

    def __init__(self, speaker: Speaker, on_start: Callable[[Line], None], on_end: Callable[[Line], None],
                 on_sentence: Callable[[str], None]) -> None:
        self.speaker, self.on_start, self.on_end, self.on_sentence = speaker, on_start, on_end, on_sentence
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
        if self.line:                                        # what is still queued was not heard: play it again later
            self.line.pos = max(0, self.line.pos - int(self.speaker.queued_duration * SR) * 2)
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
            if line and not self.held and line.pos < len(line.audio):
                if line.pos == 0:
                    self.on_start(line)
                for s in line.sentences:
                    if not s[3] and line.pos >= s[1]:
                        s[3] = True
                        self.on_sentence(s[0])
                pcm = bytes(line.audio[line.pos:line.pos + STEP])
                line.pos += len(pcm)
                await self.speaker.capture_frame(rtc.AudioFrame(pcm.ljust(STEP, b"\0"), SR, 1, STEP // 2))
                continue
            if line and not self.held and line.complete:
                await self.speaker.wait_for_playout()
                if self.line is line and not self.held and line.pos >= len(line.audio):
                    self.line = None
                    self.on_end(line)
                continue
            self.wake.clear()
            await self.wake.wait()


# ---------- the conversation ----------
@dataclass
class Reply:
    line: Line
    context: Context
    text: str = ""                                           # what you said
    note: str = ""                                           # or what the app wants said
    job: Job | None = None
    task: asyncio.Task[None] | None = None
    written: list[AnyMessage] = field(default_factory=list)
    voice_end: float = 0.0
    hummed: bool = False
    early: bool = False


class Conversation:
    def __init__(self, ears: Ears, speaker: Speaker, tts: SarvamTTS, talker: Talker, emit: Callable[[dict[str, Any]], None],
                 language: str = "auto", clock: Callable[[], float] = time.perf_counter) -> None:
        self.ears, self.tts, self.talker, self.desk, self.emit, self.clock = ears, tts, talker, talker.desk, emit, clock
        self.mouth = Mouth(speaker, self._started, self._ended, lambda s: self.emit({"type": "agent", "text": s}))
        self.language = "en-IN" if language == "auto" else language
        self.history: list[AnyMessage] = []
        self.now: Reply | None = None                        # what is being said or thought about
        self.early: Reply | None = None                      # prepared during a pause, not allowed to play yet
        self.you_talk = False
        self.paused = False                                  # the echo test is using the speaker
        self.news: deque[tuple[Job, str]] = deque()
        self.told: dict[str, str] = {}                       # job id -> last progress step said
        self.offered: set[str] = set()
        self.last_sound = clock()
        self.interrupted = ""
        self.question = ""                                   # the approval id you were asked about just now
        self.hums: dict[str, bytes] = {}
        self.tasks: set[asyncio.Task[None]] = set()

    async def run(self) -> None:
        try:
            self._spawn(self._hum(self.language))
            self._spawn(self.talker.warm())
            async with asyncio.TaskGroup() as g:
                g.create_task(self.mouth.run())
                g.create_task(self._idle())
        finally:
            for t in list(self.tasks):
                t.cancel()
            await asyncio.gather(*self.tasks, return_exceptions=True)
            await self.desk.close()

    # ---------- what the ears say ----------
    def on_ears(self, e: dict[str, Any]) -> None:
        if self.paused:
            return
        kind = e["type"]
        if kind == "speech":
            self.you_talk = True
            self.mouth.hold()
        elif kind == "resume":
            self._drop_early()
        elif kind == "text" and e["final"]:
            self._prepare(e["text"], e["language"])
        elif kind == "noise":
            self.you_talk = False
            self._drop_early()
            self.mouth.release()
        elif kind == "turn":
            self.you_talk = False
            self.last_sound = self.clock()
            self._turn(e)

    def _prepare(self, text: str, language: str | None) -> None:
        if self.early and self.early.text == text:
            return
        self._drop_early()
        if is_listening_noise(text) or sounds_unfinished(text) or self._answers(text):
            return
        self._learn_language(text, language)
        so_far = self._said(self.now) if self.now else []
        self.early = self._think(Reply(Line(), self._context(), text=text, early=True), [*self._memory(), *so_far, HumanMessage(text)])

    def _drop_early(self) -> None:
        if self.early and self.early.task:
            self.early.task.cancel()
        self.early = None

    def _answers(self, text: str) -> tuple[Job, bool | None] | None:
        """Does this answer an approval? A bare "ok" counts only if the approval was the last thing you heard, because it may be
        about something else. Then the answer is None: ask again. Naming the action ("send it") always counts once you were asked."""
        answer = yes_or_no(text)
        if answer is None:
            return None
        if self.now and self.now.job and self.now.job.approval and self.now.line.share() >= 0.6:
            return self.now.job, answer
        job = self.desk.asking()
        if not job or not job.approval:
            return None
        if self.question == job.approval["id"] or any(w in NAMED for w in words(text)):
            return job, answer
        return (job, None) if answer else None

    def _turn(self, e: dict[str, Any]) -> None:
        text, voice_end = e["text"], self.clock() - e["ms"]["end"] / 1000
        approval = self._answers(text)
        if approval is None and self.now and is_listening_noise(text):
            self._drop_early()
            self.mouth.release()
            self.emit({"type": "carry_on"})
            return
        self._stop()
        self._learn_language(text, e["language"])
        if approval and approval[0].approval:
            job, answer = approval
            action = approval[0].approval["action"]
            self._drop_early()
            self.history.append(HumanMessage(text))
            if answer is None:
                self._say(Reply(Line("news"), self._context(act=False), note=self._news(job), job=job, voice_end=voice_end))
                return
            self.desk.answer(job.id, answer)
            note = (f'The founder said yes to "{action}". The helper is doing it now, it is not done yet. Say so in under 8 words.' if answer
                    else f'The founder said no to "{action}". It will not happen. Say so in under 8 words.')
            self._say(Reply(Line(), self._context(act=False), note=note, voice_end=voice_end))
            return
        reply, self.early = self.early, None
        if not reply or reply.text != text:
            if reply and reply.task:
                reply.task.cancel()
            reply = self._think(Reply(Line(), self._context(), text=text), [*self._memory(), HumanMessage(text)])
        self.history.append(HumanMessage(text))
        reply.voice_end = voice_end
        self._go(reply)

    def decide(self, job_id: str, approval_id: str, yes: bool) -> None:
        """The Approve and Reject buttons on the page."""
        if self.desk.answer(job_id, yes, approval_id):
            if self.now and self.now.job and self.now.job.id == job_id:
                self._stop()
            self.history.append(HumanMessage(f"{NOTE}The founder pressed {'approve' if yes else 'reject'} on the screen."))

    def _learn_language(self, text: str, code: str | None) -> None:
        code = spoken_language(text, code or self.language)
        if code in NAMES:
            self.language = code
            if code in HUMS and code not in self.hums:
                self._spawn(self._hum(code))

    # ---------- speaking ----------
    def _context(self, act: bool = True) -> Context:
        extra, self.interrupted = self.interrupted, ""
        if act and self.now:
            extra = self._cut_note(self.now.line) or extra
        return Context(NAMES[self.language], asyncio.Event(), can_act=act, extra=extra)

    @staticmethod
    def _cut_note(line: Line) -> str:
        return f'The founder interrupted you before you could say: "{line.unheard()}"' if line.pos and line.unheard() else ""

    def _memory(self) -> list[AnyMessage]:
        m = self.history[-MEMORY:]
        while m and not isinstance(m[0], HumanMessage):      # a tool result without its call is refused by the model
            m = m[1:]
        return m

    def _say(self, reply: Reply) -> None:
        """Something the app wants said: a result, an approval, progress."""
        self._go(self._think(reply, [*self._memory(), HumanMessage(NOTE + reply.note)]))

    def _go(self, reply: Reply) -> None:
        self.now = reply
        reply.context.gate.set()
        self.mouth.play(reply.line)
        if reply.voice_end:
            self.emit({"type": "thinking"})
            self._spawn(self._hum_if_slow(reply))

    def _think(self, reply: Reply, messages: list[AnyMessage]) -> Reply:
        reply.task = self._spawn(self._write(reply, messages))
        return reply

    async def _write(self, r: Reply, messages: list[AnyMessage]) -> None:
        """The main agent writes, and each finished sentence is spoken while it writes the next one."""
        todo: asyncio.Queue[str | None] = asyncio.Queue()
        voice = asyncio.create_task(self._voice(r.line, todo))
        try:
            rest, said = "", False
            try:
                async with asyncio.timeout(None) as limit:   # waiting at the gate doesn't count, so only the start is limited
                    limit.reschedule(asyncio.get_running_loop().time() + 6)
                    async for part in self.talker.reply(messages, r.context):
                        limit.reschedule(None)
                        if isinstance(part, str):
                            sentences, rest = cut_sentences(rest + part)
                            for s in sentences:
                                said = True
                                todo.put_nowait(s)
                        else:
                            r.written.append(part)
                            if rest := clean(rest):          # one message is over: its last sentence is finished
                                said = True
                                todo.put_nowait(rest)
                            rest = ""
            except Exception as e:  # noqa: BLE001 - never leave the user in silence
                log.error("main agent failed: %s: %s", type(e).__name__, str(e)[:300])
                if not said and r.line.kind == "reply":
                    todo.put_nowait(TROUBLE.get(self.language, TROUBLE["en-IN"]))
            todo.put_nowait(None)
            await voice
        except RuntimeError as e:
            self.emit({"type": "error", "message": f"{e} Check the Sarvam key and credit."})
        finally:
            voice.cancel()
        r.line.complete = True
        self.mouth.wake.set()

    async def _voice(self, line: Line, todo: asyncio.Queue[str | None]) -> None:
        while (text := await todo.get()) is not None:
            sentence: list[Any] = [text, len(line.audio), None, False]
            line.sentences.append(sentence)
            async with contextlib.aclosing(self.tts.say(text, script_language(text, self.language))) as audio:
                async for pcm in audio:
                    line.audio.extend(pcm)
                    self.mouth.wake.set()
            sentence[2] = len(line.audio)

    async def _hum(self, code: str) -> None:
        if code in HUMS and code not in self.hums:
            self.hums[code] = b""                            # being made
            with contextlib.suppress(RuntimeError):
                self.hums[code] = b"".join([p async for p in self.tts.say(HUMS[code], code)])

    async def _hum_if_slow(self, r: Reply) -> None:
        await asyncio.sleep(HUM_MS / 1000)
        clip = self.hums.get(self.language) or self.hums.get("en-IN")
        if self.now is r and not r.line.audio and not self.you_talk and clip:
            r.hummed = True
            r.line.audio.extend(clip)
            for s in r.line.sentences:                       # a sentence already on its way starts after the hum
                s[1] = len(r.line.audio)
            self.mouth.wake.set()

    # ---------- the mouth reports back ----------
    def _started(self, line: Line) -> None:
        self.ears.agent_talking = True
        r = self.now
        self.emit({"type": "speaking"})
        if r and r.voice_end:
            ms, r.voice_end = round((self.clock() - r.voice_end) * 1000), 0.0
            log.info("first sound %d ms after your last word%s%s", ms, ", prepared early" if r.early else "", ", hum first" if r.hummed else "")
            self.emit({"type": "latency", "ms": ms, "early": r.early, "hum": r.hummed})

    def _ended(self, line: Line) -> None:
        self._remember()
        self.emit({"type": "quiet"})

    def _stop(self) -> None:
        """You took over: stop talking and keep only what was heard."""
        r = self.now
        self.mouth.stop()
        if r:
            if r.task:
                r.task.cancel()
            self.interrupted = self._cut_note(r.line)
            if r.line.kind == "news" and r.job and not r.line.pos:
                self.news.appendleft((r.job, r.job.state))   # not a word of it was heard: tell it later
            self._remember()

    def _remember(self) -> None:
        r, self.now = self.now, None
        self.ears.agent_talking = False
        self.last_sound = self.clock()
        if not r:
            return
        if r.line.pos:
            self.question = ""
        if r.job and r.job.approval and r.line.share() >= 0.6:
            r.job.asked, self.question = True, r.job.approval["id"]
        elif (job := self.desk.asking()) and job.approval and re.search(r"(send|book|post|भेज|ਭੇਜ)[^.!।]*\?$", r.line.heard().lower()):
            self.question = job.approval["id"]               # you asked about the email and she asked again
        self.history += self._said(r)
        log.info("%s: %s", r.line.kind, r.line.heard() or "(nothing heard)")

    @staticmethod
    def _said(r: Reply) -> list[AnyMessage]:
        """The memory of a line: the words that were heard and the jobs it really started."""
        heard = r.line.heard()
        tools = [m for m in r.written if isinstance(m, ToolMessage)]
        calls = [c for m in r.written if isinstance(m, AIMessage) for c in m.tool_calls if any(t.tool_call_id == c["id"] for t in tools)]
        if not heard and not calls:
            return []
        note = [HumanMessage(NOTE + r.note)] if r.note else []   # so an update doesn't look like an answer to your last words
        return [*note, AIMessage(heard, tool_calls=calls), *tools]

    # ---------- background jobs ----------
    def on_job(self, job: Job, what: str) -> None:
        self.emit(job.view())
        if what in ("waiting", "done", "failed"):
            self.news.append((job, what))
            if self.now and self.now.line.kind == "progress" and not self.now.line.pos:
                self._stop()                                 # the answer is here, the filler is not needed

    async def _idle(self) -> None:
        while True:
            await asyncio.sleep(0.1)
            if self.you_talk or self.now or self.early or self.paused:
                continue
            quiet = self.clock() - self.last_sound
            if self.news and quiet > NEWS_AFTER_S:
                job, what = self.news.popleft()
                if job.state == what:                        # not if you approved or dropped it meanwhile
                    self._say(Reply(Line("news"), self._context(act=False), note=self._news(job), job=job))
            elif quiet > PROGRESS_AFTER_S and (found := self._progress()):
                self._say(Reply(Line("progress"), self._context(act=False), note=found))

    @staticmethod
    def _news(job: Job) -> str:
        if job.approval:
            details = "; ".join(f"{k}: {v}" for k, v in job.approval["details"].items())
            return (f'{job.id} ("{job.request}") needs the founder\'s yes before this happens: {job.approval["action"]}. {details}. '
                    "Say who it is for and the main point in one or two short sentences, then ask if you should go ahead.")
        if job.state == "failed":
            return f'{job.id} ("{job.request}") failed: {job.result} Say so simply and offer to try again.'
        return f'{job.id} ("{job.request}") is finished. Result: {job.result} Tell the founder now what matters, in at most 3 short sentences.'

    def _progress(self) -> str | None:
        for job in self.desk.jobs.values():
            steps = [s["doing"] for s in job.steps.values() if not s["done"]]
            if job.state != "running" or not steps or steps[-1] == self.told.get(job.id):
                continue
            self.told[job.id] = steps[-1]
            note = f'Nobody has spoken for a while. "{job.request}" is still running. Right now: {steps[-1]}. Say that in one natural sentence under 12 words.'
            if self.desk.clock() - job.began > LONG_JOB_S and job.id not in self.offered:
                self.offered.add(job.id)
                note += " Then add that it needs a little more time, and ask if there is anything else meanwhile."
            return note
        return None

    def _spawn(self, coro: Awaitable[None]) -> asyncio.Task[None]:
        task: asyncio.Task[None] = asyncio.ensure_future(coro)  # type: ignore[arg-type]
        self.tasks.add(task)

        def done(t: asyncio.Task[None]) -> None:
            self.tasks.discard(t)
            if not t.cancelled() and (e := t.exception()):
                log.error("task failed", exc_info=e)

        task.add_done_callback(done)
        return task
