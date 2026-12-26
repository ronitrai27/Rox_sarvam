"""Learning, dreaming and forgetting as Temporal workflows: one for each episode, so a crash repeats the step and nothing is learned twice."""

from datetime import timedelta

from temporalio import activity, workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

with workflow.unsafe.imports_passed_through():
    import gateway
    import memory

TRIES = RetryPolicy(initial_interval=timedelta(seconds=5), maximum_interval=timedelta(minutes=5), maximum_attempts=6)


@activity.defn
async def think_back(episode: str, kind: str) -> None:
    try:
        await {"dream": memory.dream, "forget": memory.forget}.get(kind, memory.learn)(episode)
    except gateway.Refused as error:
        raise ApplicationError(str(error), non_retryable=error.status == 410) from error


@activity.defn
async def give_up(episode: str) -> None:
    await gateway.call("POST", f"episodes/{episode}/failed")


@workflow.defn(name="learning")
class Learning:
    @workflow.run
    async def run(self, episode: str, kind: str) -> str:
        try:
            await workflow.execute_activity(
                think_back, args=[episode, kind], start_to_close_timeout=timedelta(minutes=10), retry_policy=TRIES
            )
            return "done"
        except ActivityError:
            await workflow.execute_activity(give_up, episode, start_to_close_timeout=timedelta(seconds=20), retry_policy=TRIES)
            return "failed"
