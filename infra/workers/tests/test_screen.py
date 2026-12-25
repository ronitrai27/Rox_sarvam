"""Does the agent stay on track with its computer? Free: no computer and no model.

Run it from infra/workers/:  uv run pytest tests/test_screen.py -q
"""

import httpx
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

import models
import screen

SAME = "Page: a\nThe text of the page is the same as before.\n\nItems:\n[1] button"


def did(number, name, args, result):
    call = {"name": name, "args": args, "id": str(number)}
    return [AIMessage("", tool_calls=[call]), ToolMessage(result, name=name, tool_call_id=str(number), status="success")]


def test_only_the_newest_items_and_the_last_pages_stay():
    messages = [m for n in range(6) for m in did(n, "computer_open", {"url": n}, f"{'text ' * 200}\n\nItems:\n[1] link {n}")]
    first, *_, old, newest = [m.content for m in screen.tidy(messages) if isinstance(m, ToolMessage)]
    assert len(first) < 400 and "[1] link" not in old and len(old) > 900 and "[1] link 5" in newest


def test_one_step_per_turn():
    calls = [{"name": n, "args": {}, "id": str(i)} for i, n in enumerate(["web_search", "computer_click", "computer_fill"])]
    assert list(screen.skip(calls, [])) == ["2"]


def test_a_repeat_is_only_skipped_when_nothing_changed():
    again = [{"name": "computer_click", "args": {"item": 1}, "id": "9"}]
    assert screen.skip(again, did(1, "computer_click", {"item": 1}, SAME))
    assert not screen.skip(again, did(1, "computer_click", {"item": 1}, "New on this page:\nmore"))
    assert not screen.skip(again, did(1, "computer_click", {"item": 2}, SAME))
    stuck = [
        *did(1, "computer_click", {"item": 1}, SAME),
        *did(2, "computer_click", {"item": 1}, f"{screen.SKIPPED}you just did"),
    ]
    assert screen.skip(again, stuck)


def test_a_half_read_page_is_sent_back():
    one = did(1, "computer_open", {}, "Text of https://a.example/, part 1 of 3. Read on\nabc")
    assert "part 2, 3" in screen.unread(one)
    rest = [m for n in (2, 3) for m in did(n, "computer_read", {}, f"Text of https://a.example/, part {n} of 3.\nabc")]
    assert screen.unread([*one, *rest]) is None
    assert screen.unread(did(1, "web_read", {}, "x")) is None


async def test_only_luna_gets_the_picture_and_sarvam_is_told_it_is_blind(monkeypatch):
    asked = []

    async def answer(name, messages, tools):
        asked.append((name, messages))
        if name == models.LUNA:
            raise models.openai.APITimeoutError(httpx.Request("POST", "https://a.example"))
        return models.Answer(AIMessage("ok"), name, 1)

    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(models, "answer", answer)
    models.resting.clear()
    await models.ask(lambda sees: [SystemMessage("sees" if sees else "blind")], [], "abc")
    (_, luna), (name, sarvam) = asked
    assert luna[0].text == "sees" and isinstance(luna[1], HumanMessage) and luna[1].content[1]["type"] == "image_url"
    assert name == models.SARVAM and [m.text for m in sarvam] == ["blind"]


def test_a_page_read_twice_stays_once_and_a_searched_page_is_enough():
    text = f"Text of https://a.example/, part 1 of 9. Read on\n{'word ' * 200}"
    twice = [*did(1, "computer_open", {}, text), *did(2, "computer_read", {}, text), *did(3, "computer_scroll", {}, SAME)]
    first, second, _ = [m.content for m in screen.tidy(twice) if isinstance(m, ToolMessage)]
    assert len(first) < 400 and len(second) > 900
    assert "find" in screen.unread(twice)
    assert screen.unread([*twice, *did(4, "computer_read", {}, "Searched all of https://a.example/. The best 2 places:")]) is None
