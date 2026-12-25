"""One job as a Temporal workflow. It runs the agent's loop, waits for the user's answer for as long as it takes, and reports a failure."""

from datetime import timedelta

from temporalio import workflow
from temporalio.exceptions import ActivityError, ApplicationError, is_cancelled_exception

with workflow.unsafe.imports_passed_through():
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.errors import GraphRecursionError
    from langgraph.types import Command
    from temporalio.langgraph import graph

    from agent import fail


@workflow.defn(name="job")
class Job:
    def __init__(self) -> None:
        self.answered = False

    @workflow.signal
    def answer(self) -> None:
        self.answered = True

    @workflow.run
    async def run(self, job: str) -> str:
        agent = graph("job").compile(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": job}, "recursion_limit": 100}
        given = {"job": job, "messages": [], "finished": False}
        try:
            while True:
                self.answered = False
                state = await agent.ainvoke(given, config)
                if "__interrupt__" not in state:
                    return "done"
                await workflow.wait_condition(lambda: self.answered)
                given = Command(resume=True)
        except (ActivityError, GraphRecursionError) as error:
            if is_cancelled_exception(error):
                raise
            cause = error.cause if isinstance(error, ActivityError) else error
            if isinstance(cause, ApplicationError) and cause.type == "JobOver":
                return "over"
            reason = getattr(cause, "message", None) or str(cause)
            await workflow.execute_activity(fail, args=[job, reason], start_to_close_timeout=timedelta(seconds=20))
            return "failed"
