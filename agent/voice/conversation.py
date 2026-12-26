"""One live conversation: joins the ears, the orchestrator, the voice and the memory.

Fast answers   A reply is prepared during the user's first short pause and held back. If they go on, it is thrown away.
               If they were done, it plays the moment the turn is over.
Interrupting   The user's voice pauses ROX at once. A cough or "haan" lets her go on from the same spot. Real words stop her,
               and her memory keeps only what was actually heard.
No silence     If nothing is ready 1 s after the last word, she says a short "hmm".
Jobs           She starts them only when the user has really finished speaking. While one runs and nobody talks, she says every 6 s
               what is happening. A question, a result or a failure is told as soon as it is quiet.
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage

from agents.check import check
from agents.desk import ENDED as OVER
from agents.desk import Desk, Job
from agents.history import History
from agents.intent import Intent
from agents.orchestrator import Context, Orchestrator
from voice.ears import Ears, sounds_unfinished
from voice.language import LanguageCheck
from voice.mouth import Line, Mouth, Sentence, Speaker
from voice.tts import SarvamTTS
from voice.words import NAMES, clean, cut_sentences, is_listening_noise, plain_answer, written_language

log = logging.getLogger("talk")

HUM_AFTER_S = 1.0
FIRST_WORD_LIMIT_S = 6
UPDATE_EVERY_S = 6
NEWS_AFTER_S = 0.6
NOTE = "[Note from the system, not from the user] "
NEWS = NOTE + "Tell the user this news now, in one or two short sentences, only from the list of jobs: {what}"
ENDED = "{job} has ended. Say what came out of it, or exactly which step failed and why."
ASKING = "{job} waits for a yes or no. Say what will be sent or changed and to whom, then ask."
PROBLEM = "{problem} Say so plainly."
UPDATE = (
    NOTE + "It is quiet and work is running. In one sentence under fourteen words, say what is happening right now: the step from the list, "
    'and what is left if there is a plan. Do not greet, ask or promise. You just said: "{before}". Say it differently or say what is new.'
)
ANSWERED = "The user just said {answer} to this: {doing}. The system has recorded it. Confirm that in a few words. It is NOT finished yet."
HUMS = {"en-IN": "Hmm...", "hi-IN": "हम्म...", "pa-IN": "ਹੰਮ..."}
TROUBLE = {
    "en-IN": "Sorry, I lost my connection for a second. Say that again?",
    "hi-IN": "माफ़ कीजिए, कनेक्शन में दिक्कत आई। फिर से बोलिए?",
    "pa-IN": "ਮਾਫ਼ ਕਰਨਾ, ਕਨੈਕਸ਼ਨ ਵਿੱਚ ਦਿੱਕਤ ਆਈ। ਫਿਰ ਤੋਂ ਬੋਲੋ?",
    "ur-IN": "माफ़ कीजिए, कनेक्शन में दिक़्क़त आई। फिर से कहिए?",
    "gu-IN": "માફ કરશો, કનેક્શનમાં તકલીફ આવી. ફરીથી બોલશો?",
    "te-IN": "క్షమించండి, కనెక్షన్ సమస్య వచ్చింది. మళ్ళీ చెప్పండి?",
    "ta-IN": "மன்னிக்கவும், இணைப்பில் சிக்கல். மறுபடியும் சொல்லுங்கள்?",
    "bn-IN": "দুঃখিত, কানেকশনে সমস্যা হয়েছিল। আবার বলবেন?",
    "mr-IN": "माफ करा, कनेक्शनमध्ये अडचण आली. पुन्हा सांगाल का?",
    "kn-IN": "ಕ್ಷಮಿಸಿ, ಕನೆಕ್ಷನ್ ಸಮಸ್ಯೆ ಆಯಿತು. ಮತ್ತೆ ಹೇಳುತ್ತೀರಾ?",
    "ml-IN": "ക്ഷമിക്കണം, കണക്ഷനിൽ പ്രശ്നം വന്നു. ഒന്നുകൂടി പറയാമോ?",
}


@dataclass
class Reply:
    question: str
    line: Line = field(default_factory=Line)
    task: asyncio.Task[None] | None = None
    voice_ended: float | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)
    accepted: bool = False
    news: list[tuple[Job, str]] = field(default_factory=list)
    is_update: bool = False


class Conversation:
    def __init__(
        self,
        ears: Ears,
        speaker: Speaker,
        tts: SarvamTTS,
        orchestrator: Orchestrator,
        history: History,
        languages: LanguageCheck,
        intent: Intent,
        desk: Desk,
        tell_page: Callable[[dict[str, Any]], None],
        language: str = "auto",
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.ears, self.tts, self.orchestrator, self.history = ears, tts, orchestrator, history
        self.languages, self.intent, self.desk = languages, intent, desk
        self.tell_page, self.clock = tell_page, clock
        self.mouth = Mouth(speaker, self._started, lambda text: tell_page({"type": "agent", "text": text}), self._ended)
        self.language = "en-IN"
        self.knows_language = False
        self.set_language(language)
        self.current: Reply | None = None
        self.early: Reply | None = None
        self.user_talking = False
        self.quiet_since = clock()
        self.last_update = ""
        self.hums: dict[str, bytes] = {}
        self.tasks: set[asyncio.Task[None]] = set()

    async def run(self) -> None:
        saving = asyncio.create_task(self.history.run())
        following = asyncio.create_task(self.desk.run())
        try:
            self._spawn(self._prepare_hum(self.language))
            self._spawn(self.orchestrator.warm())
            self._spawn(self.languages.warm())
            self._spawn(self.intent.warm())
            self._spawn(self._keep_informed())
            await self.mouth.run()
        finally:
            self._stop()
            for task in [*self.tasks, saving, following]:
                task.cancel()
            await asyncio.gather(*self.tasks, saving, following, return_exceptions=True)
            await self.history.close()
            await self.desk.close()

    def on_ears(self, event: dict[str, Any]) -> None:
        match event["type"]:
            case "speech":
                self.user_talking = True
                self.mouth.hold()
            case "resume":
                self._drop_early()
            case "text" if event["final"]:
                self._prepare_early(event["text"])
            case "noise":
                self.user_talking = False
                self._drop_early()
                self._carry_on()
            case "turn":
                self.user_talking = False
                self._answer(event["text"], event["voice_ended"])

    def _prepare_early(self, text: str) -> None:
        if self.early and self.early.question == text:
            return
        self._drop_early()
        if is_listening_noise(text) or sounds_unfinished(text):
            return
        line = self.current.line if self.current else Line()
        just_heard = [AIMessage(line.heard())] if line.heard() else []
        self.early = self._think(text, just_heard, self._cut_off(line))

    def _drop_early(self) -> None:
        if self.early and self.early.task:
            self.early.task.cancel()
        self.early = None

    def _answer(self, text: str, voice_ended: float) -> None:
        if is_listening_noise(text) and self.current and not self._just_asked(self.current.line):
            self._drop_early()
            self._carry_on()
            return
        cut_off = self._cut_off(self.current.line) if self.current else ""
        self._stop()
        if decided := self._decide(text):
            self._drop_early()
            self.early = self._think(text, extra=decided, may_act=False)
        if not self.early or self.early.question != text:
            self._drop_early()
            self.early = self._think(text, extra=cut_off)
        reply, self.early = self.early, None
        self.history.add(HumanMessage(text))
        reply.voice_ended = voice_ended
        reply.accepted = True
        self._act(reply)
        self.current = reply
        self.mouth.play(reply.line)
        self.tell_page({"type": "thinking"})
        self._spawn(self._hum_if_slow(reply, voice_ended))

    def _decide(self, text: str) -> str:
        """A bare yes or no to the question the user just heard. Code decides this, never the model."""
        yes = plain_answer(text)
        if yes is None or not (asked := self.desk.asked()):
            return ""
        job, call = asked
        doing = job.questions[call]["doing"]
        self._spawn(self.desk.answer(job, call, yes))
        return ANSWERED.format(answer="yes" if yes else "no", doing=f"{doing} ({job.title})")

    def _act(self, reply: Reply) -> None:
        if reply.accepted and reply.calls:
            calls, reply.calls = reply.calls, []
            self._spawn(self._carry_out(reply.question, calls))

    async def _carry_out(self, said: str, calls: list[dict[str, Any]]) -> None:
        apps = self.desk.apps()
        jobs = []
        for call in calls:
            args = call["args"]
            match call["name"]:
                case "start_job":
                    task = str(args.get("task") or said)
                    wanted = [app for app in args.get("apps") or [] if app in apps]
                    jobs.append({"title": str(args.get("title") or task), "task": task, "apps": wanted, "may_send": args.get("may_send") is True})
                case "change_job":
                    await self.desk.change(str(args.get("job")), str(args.get("change") or said))
                case "stop_job":
                    await self.desk.stop(str(args.get("job")))
        if jobs:
            for job in await check(said, jobs, list(apps)):
                await self.desk.start(**job)

    async def _keep_informed(self) -> None:
        while True:
            await asyncio.sleep(0.2)
            if self.current or self.early or self.user_talking:
                self.quiet_since = self.clock()
                continue
            quiet = self.clock() - self.quiet_since
            if quiet >= NEWS_AFTER_S and (self.desk.problems or self.desk.news()):
                self._tell_news()
            elif quiet >= UPDATE_EVERY_S and self.desk.working():
                self._speak_up(UPDATE.format(before=self.last_update), [], is_update=True)

    def _tell_news(self) -> None:
        problems, self.desk.problems = self.desk.problems, []
        news = self.desk.news()
        lines = [PROBLEM.format(problem=problem) for problem in problems]
        lines += [(ENDED if about == "end" else ASKING).format(job=f"'{job.title}'") for job, about in news]
        self._speak_up(NEWS.format(what=" ".join(lines)), news)

    def _speak_up(self, note: str, news: list[tuple[Job, str]], is_update: bool = False) -> None:
        reply = Reply(note, news=news, is_update=is_update)
        messages = [*self.history.messages(), HumanMessage(note)]
        reply.task = self._spawn(self._write(reply, messages, "", may_act=False))
        self.current = reply
        self.mouth.play(reply.line)

    def _carry_on(self) -> None:
        self.mouth.release()
        if self.current and self.current.line.played:
            self.tell_page({"type": "speaking"})

    @staticmethod
    def _just_asked(line: Line) -> bool:
        return line.almost_over() and bool(line.sentences) and line.sentences[-1].text.endswith("?")

    def set_language(self, code: str) -> None:
        self.knows_language = code != "auto"
        if self.knows_language:
            self.language = code

    async def _learn_language(self, text: str) -> None:
        self.language = await self.languages.find(text, self.language if self.knows_language else None)
        self.knows_language = True
        self._spawn(self._prepare_hum(self.language))

    def _think(self, question: str, just_heard: list[AnyMessage] | None = None, extra: str = "", may_act: bool = True) -> Reply:
        messages = [*self.history.messages(), *(just_heard or []), HumanMessage(question)]
        reply = Reply(question)
        reply.task = self._spawn(self._write(reply, messages, extra, may_act))
        return reply

    async def _write(self, reply: Reply, messages: list[AnyMessage], extra: str, may_act: bool) -> None:
        apps, missing, board = self.desk.apps(), self.desk.missing_apps(), self.desk.board()
        working = any(job.state not in OVER for job in self.desk.jobs.values())
        must_act = False
        if not reply.question.startswith(NOTE):
            learning = self._learn_language(reply.question)
            if may_act:
                _, must_act = await asyncio.gather(learning, self.intent.wants_work(messages, apps, missing, board))
            else:
                await learning
        context = Context(NAMES[self.language], self.history.summary, extra, board, apps, missing, may_act, must_act, working, self.desk.rules, self.history.known())
        sentences: asyncio.Queue[str | None] = asyncio.Queue()
        speaking = asyncio.create_task(self._speak(reply.line, sentences))
        try:
            await self._write_sentences(reply, messages, context, sentences)
            sentences.put_nowait(None)
            await speaking
        except RuntimeError as error:
            log.error("no voice: %s", error)
            self.tell_page({"type": "error", "message": "ROX lost her voice for a moment. Try again."})
        finally:
            speaking.cancel()
        reply.line.complete = True
        self.mouth.wake.set()

    async def _write_sentences(
        self, reply: Reply, messages: list[AnyMessage], context: Context, sentences: asyncio.Queue[str | None]
    ) -> None:
        rest, written = "", False
        try:
            async with asyncio.timeout(FIRST_WORD_LIMIT_S) as limit:
                async for text in self.orchestrator.reply(messages, context):
                    limit.reschedule(None)
                    if isinstance(text, dict):
                        reply.calls.append(text)
                        continue
                    ready, rest = cut_sentences(rest + text)
                    for sentence in ready:
                        written = True
                        sentences.put_nowait(sentence)
            if last := clean(rest):
                written = True
                sentences.put_nowait(last)
            says = [clean(str(call["args"].get("say") or "")) for call in reply.calls]
            if not written and (say := next(filter(None, says), "On it." if says else "")):
                written = True
                sentences.put_nowait(say)
            self._act(reply)
        except Exception as error:
            log.error("the orchestrator failed: %s: %s", type(error).__name__, str(error)[:300])
        if not written and not reply.is_update:
            sentences.put_nowait(TROUBLE.get(self.language, TROUBLE["en-IN"]))

    async def _speak(self, line: Line, sentences: asyncio.Queue[str | None]) -> None:
        while (text := await sentences.get()) is not None:
            sentence = Sentence(text, start=len(line.audio))
            line.sentences.append(sentence)
            async with contextlib.aclosing(self.tts.say(text, written_language(text, self.language))) as audio:
                async for pcm in audio:
                    line.audio.extend(pcm)
                    self.mouth.wake.set()
            sentence.end = len(line.audio)

    async def _prepare_hum(self, code: str) -> None:
        if code in HUMS and code not in self.hums:
            self.hums[code] = b""
            with contextlib.suppress(RuntimeError):
                self.hums[code] = b"".join([pcm async for pcm in self.tts.say(HUMS[code], code)])

    async def _hum_if_slow(self, reply: Reply, voice_ended: float) -> None:
        await asyncio.sleep(max(0, voice_ended + HUM_AFTER_S - self.clock()))
        hum = self.hums.get(self.language) or self.hums.get("en-IN")
        if self.current is reply and not reply.line.audio and not self.user_talking and hum:
            reply.line.audio.extend(hum)
            for sentence in reply.line.sentences:
                sentence.start = len(hum)
            self.mouth.wake.set()

    def _started(self) -> None:
        self.ears.rox_talking = True
        if self.current and self.current.line.sentences:
            self.language = written_language(self.current.line.sentences[0].text, self.language)
        self.tell_page({"type": "speaking"})
        if self.current and self.current.voice_ended is not None:
            ms = round((self.clock() - self.current.voice_ended) * 1000)
            self.current.voice_ended = None
            log.info("first sound %d ms after the last word", ms)
            self.tell_page({"type": "latency", "ms": ms})

    def _ended(self) -> None:
        self._remember()
        self.tell_page({"type": "quiet"})

    def _stop(self) -> None:
        self.mouth.stop()
        if self.current and self.current.task:
            self.current.task.cancel()
        self._remember()

    def _remember(self) -> None:
        reply, self.current = self.current, None
        self.ears.rox_talking = False
        if reply and (heard := reply.line.heard()):
            for job, about in reply.news:
                self._spawn(self.desk.told(job, about))
            if reply.is_update:
                self.last_update = heard
            else:
                self.history.add(AIMessage(heard))

    @staticmethod
    def _cut_off(line: Line) -> str:
        if line.played and line.unheard():
            return f'The user interrupted you before you could say: "{line.unheard()}"'
        return ""

    def _spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task[None]) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and (error := task.exception()):
            log.error("a task failed", exc_info=error)
