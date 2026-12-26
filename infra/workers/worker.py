"""Runs the background jobs, and the learning and dreaming. It takes new orders from the gateway to Temporal, and does the steps Temporal hands back.

Run it from infra/workers/:  uv run --env-file ../../.env python worker.py
Without TEMPORAL_API_KEY it uses a local Temporal server instead of Temporal Cloud.
Kill it at any moment: the jobs wait in Temporal, and go on from their last finished step when a worker is back.
"""

import asyncio
import logging
import os

import httpx
from temporalio.client import Client
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.langgraph import LangGraphPlugin
from temporalio.service import RPCError, RPCStatusCode
from temporalio.worker import Worker

import gateway
from agent import build, fail
from job import Job
from learning import Learning, give_up, think_back
from locked import locked

QUEUE = os.environ.get("TEMPORAL_QUEUE", "rox-jobs")
KEYS = ("TEMPORAL_ADDRESS", "TEMPORAL_NAMESPACE", "WORKER_KEY", "SARVAM_API_KEY")
LOOK_FOR_EPISODES_S = 5
log = logging.getLogger("worker")


async def deliver(client: Client, order: dict) -> None:
    job = order["job"]
    handle = client.get_workflow_handle(f"job-{job}")
    try:
        match order["kind"]:
            case "start":
                await client.start_workflow(
                    Job.run,
                    job,
                    id=f"job-{job}",
                    task_queue=QUEUE,
                    id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                    id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
                )
                await gateway.step(job, "started", "started")
            case "answered":
                await handle.signal(Job.answer)
            case "stop":
                await handle.cancel()
    except (WorkflowAlreadyStartedError, gateway.Refused):
        pass
    except RPCError as error:
        if error.status != RPCStatusCode.NOT_FOUND:
            raise
    await gateway.order_sent(order["id"])


async def carry_orders(client: Client) -> None:
    while True:
        try:
            for order in await gateway.orders():
                await deliver(client, order)
        except (httpx.HTTPError, gateway.Refused, RPCError) as error:
            log.warning("orders wait, trying again: %s: %s", type(error).__name__, str(error)[:200])
            await asyncio.sleep(2)


async def carry_episodes(client: Client) -> None:
    while True:
        try:
            for episode in await gateway.call("GET", "episodes"):
                await client.start_workflow(
                    Learning.run,
                    args=[episode["id"], episode["kind"]],
                    id=f"learning-{episode['id']}",
                    task_queue=QUEUE,
                    id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
                )
                await gateway.call("POST", f"episodes/{episode['id']}/taken")
        except (httpx.HTTPError, gateway.Refused, RPCError) as error:
            log.warning("learning waits, trying again: %s: %s", type(error).__name__, str(error)[:200])
        await asyncio.sleep(LOOK_FOR_EPISODES_S)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if missing := [key for key in KEYS if not os.environ.get(key)]:
        raise SystemExit(f"Missing in .env: {', '.join(missing)}")

    cloud_key = os.environ.get("TEMPORAL_API_KEY") or None
    client = await Client.connect(
        os.environ["TEMPORAL_ADDRESS"],
        namespace=os.environ["TEMPORAL_NAMESPACE"],
        api_key=cloud_key,
        tls=bool(cloud_key),
        data_converter=locked(os.environ["WORKER_KEY"]),
    )
    plugin = LangGraphPlugin(graphs={"job": build()})
    async with Worker(
        client, task_queue=QUEUE, workflows=[Job, Learning], activities=[fail, think_back, give_up], plugins=[plugin]
    ):
        log.info("ready, queue %s", QUEUE)
        await asyncio.gather(carry_orders(client), carry_episodes(client))


if __name__ == "__main__":
    asyncio.run(main())
