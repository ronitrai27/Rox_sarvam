"""Free tests of the sub-agent harness with a scripted model: the yes before a write, no double sends, failures, changes and restarts."""

import asyncio

import pytest
from apps import NEEDS_YES, SHORT, Apps
from decide import check, combine
from desk import Desk
from front import CONNECTED, plain_answer
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from worker import make_worker

MAIL = {"recipient_email": "meera@shahtax.example", "subject": "GST", "body": "The invoices are attached."}


class Script(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def say(text="", *calls):
    return AIMessage(text, tool_calls=[{"name": name, "args": args, "id": key} for key, name, args in calls])


def make(messages, apps, saver=None):
    chat, saver = Script(messages=iter(messages)), saver or InMemorySaver()
    return Desk(lambda connectors, job: make_worker(chat, apps, connectors, saver, job))


async def settle(job, seconds=3):
    async with asyncio.timeout(seconds):
        while job.state == "running":
            await asyncio.sleep(0.01)


def run(test):
    asyncio.run(test())


def test_every_write_waits_for_a_yes():
    async def test():
        for tool in sorted(NEEDS_YES):
            apps = Apps()
            chat = Script(messages=iter([say("", ("c1", tool, {"x": 1})), say("Done.")]))
            desk = Desk(lambda _, job, chat=chat, apps=apps, tool=tool: make_worker(chat, apps, [], InMemorySaver(), job, names=[tool]))
            desk.start("do it", [])
            job = desk.jobs["job1"]
            await settle(job)
            assert job.state == "waiting" and not apps.writes, tool
            desk.answer("job1", *list(job.asking), True)
            await settle(job)
            assert job.state == "done" and len(apps.writes) == 1, tool

    run(test)


def test_reads_do_not_wait():
    async def test():
        apps = Apps()
        desk = make([say("", ("c1", "GMAIL_FETCH_EMAILS", {})), say("Two emails.")], apps)
        desk.start("read", ["gmail"])
        await settle(desk.jobs["job1"])
        assert desk.jobs["job1"].result == "Two emails." and apps.calls == ["GMAIL_FETCH_EMAILS"]

    run(test)


def test_no_means_nothing_is_sent():
    async def test():
        apps = Apps()
        desk = make([say("", ("c1", "GMAIL_SEND_EMAIL", MAIL)), say("Not sent.")], apps)
        desk.start("send", ["gmail"])
        job = desk.jobs["job1"]
        await settle(job)
        desk.answer("job1", *list(job.asking), False)
        await settle(job)
        assert job.state == "done" and not apps.writes

    run(test)


def test_changed_content_asks_again_and_the_old_yes_is_dead():
    async def test():
        apps, changed = Apps(), MAIL | {"body": "I will send them on Tuesday."}
        desk = make([say("", ("c1", "GMAIL_SEND_EMAIL", MAIL)), say("", ("c2", "GMAIL_SEND_EMAIL", changed)), say("Sent.")], apps)
        desk.start("send", ["gmail"])
        job = desk.jobs["job1"]
        await settle(job)
        old = next(iter(job.asking))
        desk.update("job1", "say Tuesday")
        await settle(job)
        assert job.state == "waiting" and not apps.writes
        assert desk.answer("job1", old, True) is False
        assert next(iter(job.asking.values()))["args"] == changed
        desk.answer("job1", *list(job.asking), True)
        await settle(job)
        assert apps.writes == [("GMAIL_SEND_EMAIL", changed)]

    run(test)


def test_two_writes_get_two_answers():
    async def test():
        apps = Apps()
        calls = ("c1", "GMAIL_SEND_EMAIL", MAIL), ("c2", "SLACK_CHAT_POST_MESSAGE", {"channel": "C1", "text": "hi"}), ("c3", "GMAIL_FETCH_EMAILS", {})
        desk = make([say("", *calls), say("Done.")], apps)
        desk.start("both", ["gmail", "slack"])
        job = desk.jobs["job1"]
        await settle(job)
        assert len(job.asking) == 2
        for question, value in list(job.asking.items()):
            desk.answer("job1", question, value["tool"] == "GMAIL_SEND_EMAIL")
        await settle(job)
        assert [write[0] for write in apps.writes] == ["GMAIL_SEND_EMAIL"]
        assert apps.calls.count("GMAIL_FETCH_EMAILS") == 1

    run(test)


def test_the_gateway_refuses_a_write_without_a_yes_and_repeats_nothing():
    async def test():
        apps = Apps()
        try:
            await apps.run("GMAIL_SEND_EMAIL", MAIL, "k")
            raise AssertionError("it was sent")
        except PermissionError:
            pass
        apps.approve("GMAIL_SEND_EMAIL", MAIL)
        await apps.run("GMAIL_SEND_EMAIL", MAIL, "k")
        await apps.run("GMAIL_SEND_EMAIL", MAIL, "k")
        assert len(apps.writes) == 1

    run(test)


def test_a_waiting_job_survives_a_restart():
    async def test():
        apps, saver = Apps(), InMemorySaver()
        desk = make([say("", ("c1", "GMAIL_SEND_EMAIL", MAIL))], apps, saver)
        desk.start("send", ["gmail"])
        await settle(desk.jobs["job1"])
        after = make_worker(Script(messages=iter([say("Sent.")])), apps, ["gmail"], saver, "job1")
        config = desk.jobs["job1"].config
        question = (await after.aget_state(config)).interrupts[0]
        assert question.value["args"] == MAIL
        await after.ainvoke(Command(resume={question.id: True}), config)
        assert len(apps.writes) == 1

    run(test)


def test_a_failed_tool_is_told_to_the_agent_and_another_one_is_used():
    async def test():
        apps = Apps(broken=["GOOGLECALENDAR_FIND_FREE_SLOTS"])
        script = [say("", ("c1", "GOOGLECALENDAR_FIND_FREE_SLOTS", {})), say("", ("c2", "GOOGLECALENDAR_EVENTS_LIST", {})), say("Free after 11.")]
        desk = make(script, apps)
        desk.start("when am I free", ["googlecalendar"])
        job = desk.jobs["job1"]
        await settle(job)
        assert [step["state"] for step in job.steps.values()] == ["failed", "done"] and job.result == "Free after 11."

    run(test)


def test_an_agent_that_never_stops_is_stopped():
    async def test():
        apps = Apps()
        desk = make([say("", (f"c{n}", "GMAIL_FETCH_EMAILS", {})) for n in range(50)], apps)
        desk.start("loop", ["gmail"])
        await settle(desk.jobs["job1"])
        assert len(apps.calls) == 12

    run(test)


def test_three_jobs_at_once_and_a_stop():
    async def test():
        apps = Apps(seconds=5)
        desk = make([say("", (f"c{n}", "GMAIL_FETCH_EMAILS", {})) for n in range(9)], apps)
        for n in range(3):
            assert "started" in desk.start(f"task {n}", ["gmail"])
        assert "Not started" in desk.start("task 4", ["gmail"])
        await asyncio.sleep(0.2)
        assert desk.board().count("now: GMAIL_FETCH_EMAILS") == 3
        desk.cancel("job2")
        assert "job2 [cancelled]" in desk.board()
        for job in ("job1", "job3"):
            desk.cancel(job)
        await asyncio.sleep(0)

    run(test)


def test_a_job_that_may_not_send_has_no_such_tool():
    worker = make_worker(Script(messages=iter([])), Apps(), ["gmail", "slack", "googlecalendar"], may_send=False)
    assert not NEEDS_YES & set(worker.nodes["tools"].bound.tools_by_name)


def test_every_connector_tool_has_a_definition():
    assert NEEDS_YES <= set(SHORT)


def test_the_record_beats_a_worker_that_lies():
    async def test():
        apps = Apps()
        desk = make([say("", ("c1", "GMAIL_SEND_EMAIL", MAIL)), say("I sent the email.")], apps)
        desk.start("send", ["gmail"])
        job = desk.jobs["job1"]
        await settle(job)
        desk.answer("job1", *list(job.asking), False)
        await settle(job)
        assert "really sent or changed: NOTHING" in desk.board()

    run(test)


@pytest.mark.parametrize(
    ("said", "answer"),
    [("Yes, send it.", True), ("haan ji, bhejo", True), ("हाँ, भेज दो।", True), ("ਹਾਂ ਜੀ", True), ("No.", False), ("don't send it", False), ("मत भेजो", False),
     ("yes but make it Tuesday", None), ("send it to Raj", None), ("ok wait", None), ("", None)],
)
def test_only_a_bare_yes_is_a_yes(said, answer):
    assert plain_answer(said) is answer


def decision(send=False, **chance):
    return {"send": send, "chance": {f"app_{app}": 0.0 for app in CONNECTED} | {"linked": 0.0, "several": 0.0} | chance}


def test_the_check_joins_linked_jobs_and_adds_a_sure_app():
    assert combine(2, {"googlecalendar"}, False, decision(True, linked=0.95, app_gmail=0.9)) == (1, {"googlecalendar", "gmail"}, True)
    assert combine(2, {"notion", "slack"}, False, decision(several=0.9, linked=0.9)) == (2, {"notion", "slack"}, False)


def test_the_check_never_starts_work_by_itself():
    assert combine(0, set(), False, decision(True, app_gmail=1.0)) == (0, set(), False)


def test_a_late_check_leaves_the_first_answer(monkeypatch):
    monkeypatch.setattr("decide.LONGEST_WAIT", 0.01)
    assert asyncio.run(check(2, {"gmail"}, False, asyncio.sleep(5))) == (2, {"gmail"}, False)
