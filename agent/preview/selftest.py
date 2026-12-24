"""Plays recorded clips into the running preview over real WebRTC, like a person would, and prints what came back.

Start server.py first, then:  uv run python preview/selftest.py
Uses about 25 s of Sarvam speech-to-text (~Rs 0.2). Clips come from probe_stt_llm.py. Results are at the bottom of this file.
"""

import asyncio
import json
import logging
import sys

import aiohttp
import numpy as np
from audio import CLIPS, SR
from livekit import rtc

sys.stdout.reconfigure(encoding="utf-8")
logging.getLogger("livekit").addFilter(lambda r: "libwebrtc" not in r.getMessage())
STEP = SR // 100                                         # 10 ms


def silence(ms: int) -> bytes:
    return bytes(SR * ms // 1000 * 2)


def case(name: str) -> bytes:
    clip = {f.stem: f.read_bytes() for f in CLIPS.glob("*.pcm")}
    noise = (np.random.default_rng(1).normal(0, 400, SR * 4)).astype(np.int16).tobytes()
    return {
        "pa then en": clip["pa"] + silence(2000) + clip["en"],                                 # language switch in one call
        "hi": clip["hi"], "hinglish": clip["hinglish"],
        "pa with 500 ms pause": clip["pa"][:int(SR * 1.4) * 2] + silence(500) + clip["pa"][int(SR * 1.4) * 2:],
        "4 s of steady noise": noise,
    }[name]


async def call(session: aiohttp.ClientSession, name: str) -> None:
    async with session.post("http://localhost:8090/call", json={"language": "auto"}) as r:
        info = await r.json()
    room, events = rtc.Room(), []
    room.on("data_received", lambda p: events.append(json.loads(p.data)))
    await room.connect(info["url"], info["token"])
    source = rtc.AudioSource(SR, 1, queue_size_ms=100)
    await room.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track("mic", source),
                                               rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
    pcm = silence(1500) + case(name) + silence(2500)
    for i in range(0, len(pcm) - STEP * 2 + 1, STEP * 2):
        await source.capture_frame(rtc.AudioFrame(pcm[i:i + STEP * 2], SR, 1, STEP))
    await source.wait_for_playout()
    await room.disconnect()
    kinds = [e["type"] for e in events]
    print(f"\n[{name}] " + ", ".join(f"{k} x{kinds.count(k)}" for k in dict.fromkeys(kinds)))
    for e in events:
        if e["type"] in ("turn", "error"):
            print("   ", json.dumps({k: v for k, v in e.items() if k != "type"}, ensure_ascii=False))


async def main() -> None:
    names = ["pa then en", "hi", "hinglish", "pa with 500 ms pause", "4 s of steady noise"]
    async with aiohttp.ClientSession() as s:
        await asyncio.gather(*(call(s, n) for n in names[:4]))
        await asyncio.sleep(1)
        await call(s, names[4])


if __name__ == "__main__":
    asyncio.run(main())


# ---------- results ----------
# 2026-12-23, laptop, local LiveKit 1.14.1, home wifi, recorded TTS clips (not a human voice), language "auto", 3 runs.
# 14 of 15 cases passed: one turn per sentence, right script and language. 4 s of steady noise started nothing.
# The miss: "pa with 500 ms pause" was split in two in run 3 ("Mira kal." / "Savere meri..."). The added 500 ms plus the
# clip's own gap sits right at the 600 ms limit. Step 2's turn check is meant to fix this.
# Times are from runs 1 and 2:
#
#   last speech -> final text    316-477 ms (10 turns, median 341); about 190 ms of that is the pause we wait for
#   last speech -> turn over     599-612 ms (the 600 ms rule; step 2 can end it from 300 ms)
#
# First run, before two fixes: "Mira, <pause> kal subah..." was cut into pieces and came back in Latin script as English.
# Fix: after a pause the turn so far is sent again (engine.py, rejoin_s). It costs a little extra audio: a 3.7 s Punjabi
# sentence with two pauses sent 7.5 s.
# LiveKit with node_ip 127.0.0.1: the browser failed after 15 s with "could not establish pc connection", although this
# script passed. Without node_ip and with one UDP port the browser connects (setup 159 ms). Always check in a browser too.
#
# Known limit: short Punjabi said to "auto" at the start of a call ("Haanji, ki haal chaal?") was written in Latin letters
# as English. Choosing Punjabi on the page forces Gurmukhi, but then English is written in Gurmukhi letters too.
