"""Small probe behind docs/Voice_Pipeline.md: are Sarvam's realtime partials and conversational LLM fast enough?

Part 1: stream clips in real time to saaras:v4 realtime (manual turn control, fast partials, language auto).
        Measures when the last partial and the flushed final arrive, relative to the last voiced frame.
Part 2: sarvam-105b-conversations, streamed, with one tool in the prompt: time to first text and first tool call.

Run:  uv run --env-file ../.env python preview/probe_stt_llm.py
Costs about Rs 1 or less. Results are at the bottom of this file.
"""

import asyncio
import base64
import json
import os
import statistics as st
import sys
import time
from pathlib import Path

import numpy as np
from openai import AsyncOpenAI
from sarvamai import AsyncSarvamAI
from sarvamai.types.realtime_audio_input import RealtimeAudioInput
from sarvamai.types.realtime_end import RealtimeEnd
from sarvamai.types.realtime_flush import RealtimeFlush
from sarvamai.types.realtime_speech_start import RealtimeSpeechStart

sys.stdout.reconfigure(encoding="utf-8")
SR, CHUNK_MS = 16_000, 60
CLIPS = Path(__file__).parents[1] / "out" / "probe_clips"
LINES = {
    "en": ("en-IN", "dev_en_conversational", "Mira, can you find me twenty dentist leads in Pune by Friday?"),
    "hinglish": ("hi-IN", "shubh_enhi_companion", "Mira, kal subah tak mujhe Pune ke bees dentist leads chahiye."),
    "hi": ("hi-IN", "rahul_hi_conversational", "मीरा, कल सुबह मेरी कौन सी मीटिंग है, ज़रा देख कर बताओ।"),
    "pa": ("pa-IN", "anand_pa_conversation", "ਮੀਰਾ, ਕੱਲ੍ਹ ਸਵੇਰੇ ਮੇਰੀ ਕਿਹੜੀ ਮੀਟਿੰਗ ਹੈ, ਜ਼ਰਾ ਦੇਖ ਕੇ ਦੱਸੋ।"),
}
now = time.perf_counter


async def clip(sarvam: AsyncSarvamAI, key: str) -> np.ndarray:
    f = CLIPS / f"{key}.pcm"
    if not f.exists():
        CLIPS.mkdir(parents=True, exist_ok=True)
        lang, voice, text = LINES[key]
        r = await sarvam.text_to_speech.convert(text=text, language_code=lang, model="bulbul:v4-flash", speaker=voice,
                                                speech_sample_rate=SR, output_audio_codec="linear16")
        b = base64.b64decode("".join(r.audios))
        f.write_bytes(b[b.find(b"data") + 8:] if b[:4] == b"RIFF" else b)
    return np.frombuffer(f.read_bytes()[: f.stat().st_size // 2 * 2], dtype=np.int16)


async def stt(sarvam: AsyncSarvamAI, key: str, flush_ms: int) -> None:
    x = await clip(sarvam, key)
    n = SR * CHUNK_MS // 1000
    rms = [float(np.sqrt(np.mean(x[i:i + n].astype(np.float32) ** 2))) for i in range(0, len(x), n)]
    last = max(i for i, r in enumerate(rms) if r > 300) + 1                 # chunk index where the voice ends
    x = np.concatenate([x[: last * n], np.zeros(SR * 3, dtype=np.int16)])
    t0 = now()
    async with sarvam.speech_to_text_realtime_streaming.connect(
        language_code="auto", model="saaras:v4", stream_type="fast", endpointing="manual", encoding="linear16",
        sample_rate=str(SR), keyterms=json.dumps(["Mira", "Kabir"]),
    ) as ws:
        conn = (now() - t0) * 1000
        got: list[tuple[float, str, str, str | None]] = []
        done = asyncio.Event()

        async def reader() -> None:
            while True:
                m = await ws.recv()
                ev = getattr(m, "event", None) or (m.get("event") if isinstance(m, dict) else None)
                if ev in ("transcript.partial", "transcript.final"):
                    got.append((now(), ev[11:], m.text, m.language))
                    if ev.endswith("final"):
                        done.set()
                elif ev == "error":
                    print("   error:", m)
                    done.set()

        task = asyncio.create_task(reader())
        await ws.send_realtime_speech_start(RealtimeSpeechStart())
        start, t_flush = now(), 0.0
        for i in range(0, len(x) // n):
            await asyncio.sleep(max(0.0, start + (i + 1) * CHUNK_MS / 1000 - now()))      # a mic gives a chunk when it ends
            if done.is_set():
                break
            await ws.send_realtime_audio_input(RealtimeAudioInput(audio=base64.b64encode(x[i * n:(i + 1) * n].tobytes()).decode()))
            if not t_flush and (i + 1 - last) * CHUNK_MS >= flush_ms:
                await ws.send_realtime_flush(RealtimeFlush())
                t_flush = now()
        await asyncio.wait_for(done.wait(), 5)
        await ws.send_realtime_end(RealtimeEnd())
        task.cancel()
    end = start + last * CHUNK_MS / 1000
    parts = [g for g in got if g[1] == "partial"]
    fin = next((g for g in got if g[1] == "final"), None)
    same = next((g for g in parts if parts and g[2] == parts[-1][2]), None)       # when the last partial text first appeared
    print(f"[{key} flush@{flush_ms}] voice {last * CHUNK_MS} ms, connect {conn:.0f} ms, {len(parts)} partials, first partial at "
          f"{(parts[0][0] - start) * 1000 if parts else -1:.0f} ms of speech")
    print(f"   last partial {(same[0] - end) * 1000 if same else 0:+.0f} ms after voice end: {same[2] if same else None!r} lang={same[3] if same else None}")
    if fin:
        print(f"   final {(fin[0] - end) * 1000:+.0f} ms after voice end, {(fin[0] - t_flush) * 1000:.0f} ms after flush: {fin[2]!r} lang={fin[3]}")


async def resume(sarvam: AsyncSarvamAI, restart: bool, lang: str) -> None:
    """Flush in a mid-sentence pause, then keep talking on the same socket: do we get both halves?"""
    x = await clip(sarvam, "pa")
    n, cut = SR * CHUNK_MS // 1000, SR * 1800 // 1000                       # cut the sentence at 1.8 s, insert a 700 ms pause
    x = np.concatenate([x[:cut], np.zeros(SR * 700 // 1000, dtype=np.int16), x[cut:], np.zeros(SR // 2, dtype=np.int16)])
    flush_at = [(1800 + 180) // CHUNK_MS, len(x) // n - 1]
    async with sarvam.speech_to_text_realtime_streaming.connect(
        language_code=lang, model="saaras:v4", stream_type="fast", endpointing="manual", encoding="linear16", sample_rate=str(SR),
    ) as ws:
        async def reader() -> None:
            while True:
                m = await ws.recv()
                if getattr(m, "event", "") in ("transcript.final", "error"):
                    print(f"[resume lang={lang} speech_start again={restart}] {m.event} {getattr(m, 'text', m)!r}")

        task = asyncio.create_task(reader())
        await ws.send_realtime_speech_start(RealtimeSpeechStart())
        for i in range(len(x) // n):
            await asyncio.sleep(CHUNK_MS / 1000)
            if restart and i == 2400 // CHUNK_MS:                           # you speak again: open a new utterance on the same socket
                await ws.send_realtime_speech_start(RealtimeSpeechStart())
            await ws.send_realtime_audio_input(RealtimeAudioInput(audio=base64.b64encode(x[i * n:(i + 1) * n].tobytes()).decode()))
            if i in flush_at:
                await ws.send_realtime_flush(RealtimeFlush())
        await asyncio.sleep(1.5)
        task.cancel()


async def llm(runs: int, strict: bool) -> None:
    oai = AsyncOpenAI(api_key=os.environ["SARVAM_API_KEY"], base_url="https://api.sarvam.ai/v1", timeout=20, max_retries=0,
                      default_headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]})
    tools = [{"type": "function", "function": {"name": "read_calendar", "description": "Read the founder's meetings for a day.",
              "parameters": {"type": "object", "properties": {"day": {"type": "string"}}, "required": ["day"]}}}]
    system = ("You are Mira, a research lead, talking out loud with the founder. Reply in the founder's language and script, 1 to 2 short "
              "spoken sentences. Before calling a tool, first say one very short sentence about what you are about to check."
              + (" Call a tool only when the founder asks for something that needs it. For greetings and small talk, just talk." if strict else ""))
    for name, text in {"chat hi": "मीरा, आज कैसी हो?", "chat pa": "ਮੀਰਾ, ਅੱਜ ਕੀ ਹਾਲ ਹੈ?", "tool pa": LINES["pa"][2]}.items():
        first, reply, called = [], "", 0
        for _ in range(runs):
            t0, t1, reply, tc = now(), None, "", False
            s = await oai.chat.completions.create(model="sarvam-105b-conversations", stream=True, max_tokens=120, tools=tools,
                                                  messages=[{"role": "system", "content": system}, {"role": "user", "content": text}])
            async for ch in s:
                d = ch.choices[0].delta if ch.choices else None
                if d and (d.content or d.tool_calls):
                    t1 = t1 or now()
                    reply += d.content or ""
                    tc = tc or bool(d.tool_calls)
            called += tc
            if t1:
                first.append((t1 - t0) * 1000)
        print(f"[llm {name}{' strict' if strict else ''}] first token ms: {[round(f) for f in first]} median {st.median(first):.0f}  tool called {called}/{runs}  last reply: {reply!r}")


async def main() -> None:
    sarvam = AsyncSarvamAI()
    if "--resume" in sys.argv:
        for restart, lang in ((False, "auto"), (True, "auto"), (True, "pa-IN")):
            await resume(sarvam, restart, lang)
        return
    for key in LINES:
        for flush_ms in (300, 300, 180, 180):
            try:
                await stt(sarvam, key, flush_ms)
            except Exception as e:
                print(f"[{key}] {type(e).__name__}: {str(e)[:200]}")
            await asyncio.sleep(0.5)
    try:
        for restart, lang in ((False, "auto"), (True, "auto"), (True, "pa-IN")):
            await resume(sarvam, restart, lang)
    except Exception as e:
        print(f"[resume] {type(e).__name__}: {str(e)[:200]}")
    try:
        await llm(5, strict=False)
        await llm(5, strict=True)
    except Exception as e:
        print(f"[llm] {type(e).__name__}: {str(e)[:300]}")


if __name__ == "__main__":
    asyncio.run(main())

# ---------------------------------------------------------------------------
# RESULTS 2026-12-23. Windows laptop, home wifi, India. Clips are Sarvam TTS lines, not a real mic. n is small.
# Times are ms after the voice ends (resolution 60 ms = one chunk).
#
# STT, saaras:v4 realtime, stream_type=fast, manual turn control, language auto. Range of all runs:
#              last partial        final transcript       flush -> final
#   en        flush@300: 365-482   545-627                240-319      (4 runs)
#             flush@180: 237-244   401-438                218-255      (2 runs)
#   hinglish  flush@300: 362-375   429-482                123-172
#             flush@180: 248-258   305-353                122-159
#   hi        flush@300: 369-377   434-469                123-159
#             flush@180: 255       307-318                117-125
#   pa        flush@300: 291-307   440-478                138-173
#             flush@180: 259-260   318-358                123-161
# - Socket connect 178-365 ms, 1226 ms once (first connection of a run). First partial 1.0-1.6 s after speech starts.
# - The last partial is only ~50-190 ms ahead of the flushed final, so flushing early matters more than using partials.
# - With auto, partials were in Latin script and labelled en-IN for Hindi and Punjabi. Finals had the right script and language.
# - Errors: "bees" (20) -> "beej" in Hinglish; "मीरा" -> "मेरा" in Hindi; Mira/Meera in English, even with keyterms.
#
# Resume after a mid-sentence flush (700 ms pause, Punjabi):
# - Without a second speech_start the second half is LOST. With speech_start again, both halves arrive.
# - With auto, short halves came back in Latin script. With pa-IN fixed, both were Gurmukhi.
#
# LLM, sarvam-105b-conversations, streamed, one tool, short prompt: median first token 112-133 ms (9 sets of 5 runs);
#   first call of a run 684-828 ms.
# - Tool called for the calendar question 15/15. Also called for "how are you?" 20/20; with a stricter prompt 3/10.
# - The Hindi small-talk replies came back in Marathi in the runs we looked at. Punjabi replies were Punjabi.
