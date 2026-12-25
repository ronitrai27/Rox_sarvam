"""Keeps an agent that uses the computer on track, in code and not in more instructions.

- Only the newest list of items stays in its history, and only the last few pages it read, each once. Old numbers would only confuse it.
- One step at a time: a second step in the same turn would use numbers that are already wrong.
- The same step again, when it changed nothing, is not run.
- A report is sent back if the agent saw only a part of the last page, and neither read the rest nor searched it.
"""

import re
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, ToolMessage

COMPUTER = "computer"
PAGES_KEPT = 3
FEW_PARTS = 3
SKIPPED = "NOT DONE: "
PART = re.compile(r"Text of (\S+), part (\d+) of (\d+)\.")
SEARCHED = "Searched all of "
TIME_IS_UP = "The computer time of this job is used. Write the report now with what you have read, and say what is missing."
NOTHING_NEW = ("The text of the page is the same as before.", "NOT CLICKED", "FAILED")

RULES = """

You have your own computer with a browser:
- Start with computer_open. It gives you the text of the whole page, so you do not scroll to read. If the text has more parts, search them with computer_read and find, or read them, before you say that something is not there or that a list is complete.
- One computer step per turn. The item numbers change after every step: use only the newest list.
- To fill in a form, put every value you know into one computer_fill. Never make up a detail about the user: leave it empty and say so. If nothing required is missing, call computer_send. The system then asks the user.
- Passwords, codes, card numbers and CAPTCHAs are only for the user: stop there and say so.
- You only read text and facts about a page{looks}
- If a page does not open, say so. Never answer from memory instead."""
BLIND = ". You cannot see it, so say nothing about its colours, layout or beauty. If the user wants to know how it looks, say that you could not judge the looks."
SEEING = ", and a picture of the part that is on the screen now is attached."


def is_computer(name: str | None) -> bool:
    return (name or "").startswith(f"{COMPUTER}_")


def screens(messages: list[AnyMessage]) -> list[ToolMessage]:
    return [message for message in messages if isinstance(message, ToolMessage) and is_computer(message.name)]


def tidy(messages: list[AnyMessage]) -> list[AnyMessage]:
    seen = [message.tool_call_id for message in screens(messages)]
    parts = {tuple(part): screen.tool_call_id for screen in screens(messages) for part in PART.findall(str(screen.content))}
    pages = [
        id
        for id in seen
        if id in parts.values() or id not in {s.tool_call_id for s in screens(messages) if PART.search(str(s.content))}
    ]
    newest, with_text = seen[-1:], pages[-PAGES_KEPT:]

    def shorten(message: AnyMessage) -> AnyMessage:
        if not isinstance(message, ToolMessage) or not is_computer(message.name) or message.tool_call_id in newest:
            return message
        text = str(message.content).split("\n\nItems:\n")[0]
        if message.tool_call_id not in with_text:
            text = text[:300]
        return message.model_copy(update={"content": f"{text}\n[An older screen. Its items are gone.]"})

    return [shorten(message) for message in messages]


def skip(calls: list[dict[str, Any]], messages: list[AnyMessage]) -> dict[str, str]:
    """The calls of this turn that are not run, and why."""
    first, *others = [call for call in calls if is_computer(call["name"])] or [None]
    skipped = {call["id"]: f"{SKIPPED}one computer step per turn. Look at the newest screen, then decide." for call in others}
    if first and is_a_repeat(first, messages):
        skipped[first["id"]] = f"{SKIPPED}you just did exactly this and nothing changed. Do something else, or write your report."
    return skipped


def is_a_repeat(call: dict[str, Any], messages: list[AnyMessage]) -> bool:
    ran = [screen for screen in screens(messages) if not str(screen.content).startswith(SKIPPED)]
    if not ran or not any(sign in str(ran[-1].content) for sign in NOTHING_NEW):
        return False
    before = {old["id"]: old for message in messages if isinstance(message, AIMessage) for old in message.tool_calls}
    last = before.get(ran[-1].tool_call_id, {})
    return last.get("name") == call["name"] and last.get("args") == call["args"]


def unread(messages: list[AnyMessage]) -> str | None:
    found = [part for screen in screens(messages) for part in PART.findall(str(screen.content))]
    if not found:
        return None
    page, _, parts = found[-1]
    if any(f"{SEARCHED}{page}" in str(screen.content) for screen in screens(messages)):
        return None
    read = {int(number) for url, number, _ in found if url == page}
    missing = [str(number) for number in range(1, int(parts) + 1) if number not in read]
    if not missing:
        return None
    how = (
        f"Read part {', '.join(missing)} with computer_read, one per turn"
        if len(missing) <= FEW_PARTS
        else "Search it with computer_read and find"
    )
    return (
        f"Your report was not sent yet: you have read only {len(read)} of the {parts} parts of {page}. {how}. "
        "Then write the whole report again, without a word about this check."
    )
