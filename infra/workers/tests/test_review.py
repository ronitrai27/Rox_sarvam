"""Does a weak report from the web go back for more searching, and does that end? Free: a fake Prism and a fake gateway answer.

Run it from infra/workers/:  uv run pytest tests/test_review.py -q
"""

from langchain_core.messages import AIMessage, ToolMessage

import agent
from review import Review

SEARCH = {"name": "web_search", "app": "web", "needs_yes": False}
PAGES = ToolMessage("[1] a page", name="web_search", tool_call_id="1", status="success")


async def finish(monkeypatch, opinion, tools=(SEARCH,), messages=(PAGES,)):
    steps = []

    async def read(job):
        return {"task": "Find ten", "changes": [], "tools": list(tools)}

    async def step(job, key, kind, **data):
        steps.append(kind)

    async def review(*_):
        return opinion

    monkeypatch.setattr(agent.gateway, "read", read)
    monkeypatch.setattr(agent.gateway, "step", step)
    monkeypatch.setattr(agent, "review", review)
    state = {"job": "j", "finished": False, "messages": [*messages, AIMessage("a report")]}
    return await agent.finish.__wrapped__(state), steps


async def test_a_weak_report_goes_back_with_advice(monkeypatch):
    result, steps = await finish(monkeypatch, Review(complete=0.1, backed=0.9))
    assert not result["finished"] and steps == ["checked"]
    assert "every part of the task" in result["messages"][0].text


async def test_it_goes_back_twice_at_most(monkeypatch):
    weak = Review(complete=0.1, backed=0.1)
    first, _ = await finish(monkeypatch, weak)
    earlier = first["messages"][0]
    second, _ = await finish(monkeypatch, weak, messages=(PAGES, earlier))
    third, steps = await finish(monkeypatch, weak, messages=(PAGES, earlier, second["messages"][0]))
    assert third["finished"] and steps == ["done"]


async def test_no_way_to_search_or_no_prism_lets_the_report_go(monkeypatch):
    assert (await finish(monkeypatch, Review(0.1, 0.1), tools=()))[1] == ["done"]
    assert (await finish(monkeypatch, None))[1] == ["done"]


async def test_a_good_report_and_a_job_without_the_web(monkeypatch):
    assert (await finish(monkeypatch, Review(0.9, 0.9)))[1] == ["checked", "done"]
    assert (await finish(monkeypatch, Review(0.1, 0.1), messages=()))[1] == ["done"]
