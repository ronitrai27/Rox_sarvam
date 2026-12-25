"""How often does Prism know that the user wants something done? 24 small real calls, a few seconds in all.

Run it from agent/:  PYTHONPATH=. uv run --env-file ../.env python tests/measure_intent.py
"""

import asyncio
import sys
import time

from agents.intent import SURE, Intent
from langchain_core.messages import AIMessage, HumanMessage

APPS = {"gmail": "Gmail", "web": "the whole web"}
MISSING = ["Google Calendar", "Google Tasks", "Notion", "Slack", "Calendly", "Linear"]
DONE = "job1 [done] AI internships search | finished steps: Search the web | the report: Addepar, Lila Sciences, Zoox, NVIDIA"
RUNNING = "job1 [running] Check Gmail: Read the latest emails | now: Read your email for 4 seconds"
OFFER = "Shall I check your inbox?"
CASES = [
    (True, "ਤੁਸੀਂ ਮੇਰੇ ਜੀਮੇਲ ਨੂੰ ਚੈੱਕ ਕਰ ਸਕਦੇ ਹੋ, ਮੈਂ ਜੀਮੇਲ ਕਨੈਕਟ ਕੀਤੇ ਆ।", DONE, ""),
    (True, "I have connected Gmail. Please check the emails there.", DONE, ""),
    (True, "मेरे ईमेल देखो ज़रा, कुछ ज़रूरी आया है क्या?", "No jobs yet.", ""),
    (True, "Mere mail check karo na.", "No jobs yet.", ""),
    (True, "ਰਾਜ ਨੂੰ ਈਮੇਲ ਭੇਜ ਦਿਓ ਕਿ ਮੈਂ ਕੱਲ੍ਹ ਆਵਾਂਗਾ।", DONE, ""),
    (True, "मकान मालिक को जवाब का ड्राफ्ट बना दो।", "No jobs yet.", ""),
    (True, "ਹਾਂਜੀ, ਕਰ ਦਿਓ।", DONE, OFFER),
    (True, "Yes, go ahead.", "No jobs yet.", OFFER),
    (True, "क्या आप बता सकते हो कि एवेंजर्स डूम्सडे कब रिलीज हुआ?", "No jobs yet.", ""),
    (True, "Can you find open AI internships for me?", "No jobs yet.", ""),
    (True, "ਮੇਰੇ ਲਈ 10 ਕੰਪਨੀਆਂ ਲੱਭੋ ਜਿਹੜੀਆਂ AI engineer ਰੱਖ ਰਹੀਆਂ ਹਨ।", "No jobs yet.", ""),
    (True, "இன்று சென்னையில் வானிலை எப்படி இருக்கு?", "No jobs yet.", ""),
    (True, "Stop that job, I don't need it any more.", RUNNING, ""),
    (False, "How are you today?", "No jobs yet.", ""),
    (False, "ਮੈਨੂੰ ਅੱਜ ਕੰਮ ਕਰਨ ਦਾ ਬਿਲਕੁਲ ਮਨ ਨਹੀਂ ਕਰਦਾ।", "No jobs yet.", ""),
    (False, "आप क्या क्या कर सकते हो?", "No jobs yet.", ""),
    (False, "Is it finished?", RUNNING, ""),
    (False, "ਕਿੰਨਾ ਟਾਈਮ ਲੱਗੇਗਾ ਹੋਰ?", RUNNING, ""),
    (False, "Which companies did you find?", DONE, ""),
    (False, "मुझे एक छोटी सी कहानी सुनाओ।", "No jobs yet.", ""),
    (False, "Put a meeting with Asha in my Google Calendar tomorrow at five.", "No jobs yet.", ""),
    (False, "Thank you, that was great.", DONE, ""),
    (False, "No, leave it.", "No jobs yet.", OFFER),
    (False, "I keep putting off my tax return.", "No jobs yet.", ""),
]


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    intent, right, times = Intent(), 0, []
    for wanted, said, board, before in CASES:
        messages = [*([AIMessage(before)] if before else []), HumanMessage(said)]
        began = time.perf_counter()
        chance = await intent.chance(messages, APPS, MISSING, board)
        times.append(time.perf_counter() - began)
        good = (chance >= SURE) == wanted
        right += good
        print(f"{'ok   ' if good else 'WRONG'} {'work' if wanted else 'talk'} {chance:.2f}  {said}")
    await intent.close()
    times.sort()
    print(f"\n{right} of {len(CASES)} right. Half were faster than {times[len(times) // 2] * 1000:.0f} ms, the slowest took {times[-1] * 1000:.0f} ms")


if __name__ == "__main__":
    asyncio.run(main())
