"""Does the memory keep only what holds up, and do long jobs get short notes? Free: no model and no gateway.

Run it from infra/workers/:  uv run pytest tests/test_memory.py -q
"""

import asyncio

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import memory
import notes


def fake(monkeypatch, work, answer, doubted=()):
    sent = []

    async def call(method, path, body=None):
        if method == "POST":
            sent.append((path, body))
        return work

    async def ask(system, prompt, tool):
        sent.append(("prompt", system + prompt))
        return answer, 100

    async def follows(claim, quote, source):
        return claim not in doubted

    monkeypatch.setattr(memory.gateway, "call", call)
    monkeypatch.setattr(memory, "ask", ask)
    monkeypatch.setattr(memory, "follows", follows)
    return sent


def known(number, content, kind="goal"):
    return {"id": f"id-{number}", "kind": kind, "content": content, "times": 1, "said_by": "user", "day": "2026-01-01"}


def test_labels_become_ids_and_a_doubted_claim_is_dropped(monkeypatch):
    work = {
        "kind": "call",
        "title": "Call",
        "said": [{"who": "user", "text": "Call me Asha"}],
        "memories": [known(1, "Is called Asha.", "fact")],
    }
    new = {"kind": "fact", "content": "Has a cat.", "quote": "cat", "importance": "9"}
    answer = {
        "summary": "They said hello.",
        "changes": [
            {**new, "old": "m1", "again": True},
            new,
            {**new, "content": "Has a dog."},
            {**new, "again": True, "old": "m7"},
            "junk",
        ],
    }
    sent = fake(monkeypatch, work, answer, doubted=["Has a dog."])
    asyncio.run(memory.learn("e1"))
    path, body = sent[-1]
    assert path == "episodes/e1/learned" and "m1 [fact" in sent[0][1]
    assert [(change["target"], change["again"], change["importance"]) for change in body["changes"]] == [
        ("id-1", True, 5),
        (None, False, 5),
    ]


def test_an_unrelated_memory_is_never_replaced(monkeypatch):
    work = {"kind": "call", "title": "Call", "said": [], "memories": [known(1, "Runs a bakery."), known(2, "Lives in Pune.")]}
    new = {"kind": "fact", "quote": "words", "importance": 3}
    changes = [{**new, "content": "Has a cousin.", "old": "m1"}, {**new, "content": "Lives in Goa.", "old": "m2"}]
    sent = fake(monkeypatch, work, {"summary": "", "changes": changes})

    async def is_likely(question, state, otherwise):
        return "Lives" in state["new"]

    monkeypatch.setattr(memory, "is_likely", is_likely)
    asyncio.run(memory.learn("e1"))
    assert [change["target"] for change in sent[-1][1]["changes"]] == [None, "id-2"]


def test_a_dream_only_touches_what_it_was_shown(monkeypatch):
    work = {
        "kind": "dream",
        "memories": [known(1, "A."), known(2, "B."), known(3, "C.")],
        "episodes": [],
        "suggested": [],
        "apps": ["gmail"],
    }
    idea = {
        "title": "Draft the mail",
        "task": "Draft it.",
        "why": "You wanted it.",
        "apps": ["gmail", "slack"],
        "sources": ["m1", "m9"],
    }
    answer = {
        "report": "You were busy.",
        "joins": [{"labels": ["m1", "m2"], "content": "A and B."}, {"labels": ["m1", "m9"], "content": "No."}],
        "retires": [{"label": "m3"}, {"label": "m8"}, {"label": "m2", "newer": "m9"}],
        "suggestions": [idea, {"title": "Half an idea"}],
    }
    sent = fake(monkeypatch, work, answer)
    asyncio.run(memory.dream("e1"))
    night = sent[-1][1]
    assert night["joins"] == [{"targets": ["id-1", "id-2"], "content": "A and B."}]
    assert night["retires"] == [{"target": "id-3", "newer": None}]
    assert night["suggestions"] == [{**idea, "apps": ["gmail"], "sources": ["id-1"]}]


def test_forgetting_keeps_what_is_not_about_it(monkeypatch):
    texts = {
        "said:e:0": "My landlord is Raj. I live in Pune.",
        "summary:e": "Lives in Pune.",
        "memory:a": "Raj. Pune.",
        "quote:b:e": "Hates calls.",
    }
    sent = fake(monkeypatch, {"forgotten": ["Is called Asha and lives in Pune."], "texts": texts}, {})

    async def chances(questions, state):
        return {"told": 0.95 if "Pune" in state["text"] and "lives in Pune" in state["forgotten"] else 0.1, "same_plan": 0.1}

    monkeypatch.setattr(memory, "chances", chances)
    asyncio.run(memory.forget("e1"))
    assert sent[-1][1] == {"texts": {"said:e:0": "My landlord is Raj.", "summary:e": "", "memory:a": ""}}


def test_without_prism_nothing_counts_as_forgotten(monkeypatch):
    sent = fake(monkeypatch, {"forgotten": ["Lives in Pune."], "texts": {"summary:e": "Hello."}}, {})

    async def chances(questions, state):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(memory, "chances", chances)
    with pytest.raises(httpx.ConnectError):
        asyncio.run(memory.forget("e1"))
    assert not sent


def test_long_steps_become_notes_and_the_task_stays(monkeypatch):
    class Model:
        async def ainvoke(self, messages):
            return AIMessage("Seats cost 900.")

    monkeypatch.setattr(notes.models, "model", lambda name: Model())
    messages = [HumanMessage("Find a seat")]
    for number in range(5):
        call = {"name": "web_read", "args": {"url": str(number)}, "id": str(number)}
        messages += [AIMessage("", tool_calls=[call]), ToolMessage("word " * 4000, tool_call_id=str(number))]
    assert notes.is_too_long(messages, 0) and not notes.is_too_long(messages[:3], 0)
    text, cut, _ = asyncio.run(notes.write(messages, 0, ""))
    short = notes.shorten(messages, cut, text)
    assert [message.text for message in short[:1]] == ["Find a seat"] and "Seats cost 900." in short[1].text
    assert isinstance(short[2], AIMessage) and len(short) == 6 and not notes.is_too_long(messages, cut)
