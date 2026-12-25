"""Talks to the Rust gateway: reads a job, writes down a step, runs a tool. The workers have no app keys and no database login."""

import base64
import os
from typing import Any

import httpx

http = httpx.AsyncClient(
    base_url=os.environ.get("GATEWAY_URL", "http://localhost:8080"),
    headers={"x-worker-key": os.environ.get("WORKER_KEY", "")},
    timeout=httpx.Timeout(75, connect=5),
)


class Refused(Exception):
    def __init__(self, status: int, why: str) -> None:
        super().__init__(why)
        self.status = status


async def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    answer = await http.request(method, f"/internal/{path}", json=body)
    if 400 <= answer.status_code < 500:
        raise Refused(answer.status_code, answer.text)
    answer.raise_for_status()
    return answer.json() if answer.content else None


async def read(job: str) -> dict[str, Any]:
    return await call("GET", f"jobs/{job}")


async def step(job: str, key: str, kind: str, **data: Any) -> None:
    await call("POST", f"jobs/{job}/steps", {"key": key, "kind": kind, "data": data})


async def tool(job: str, call_id: str, name: str, args: dict[str, Any]) -> dict[str, str]:
    return await call("POST", f"jobs/{job}/tools", {"call": call_id, "tool": name, "args": args})


async def picture(job: str) -> str | None:
    """What is on the computer's screen, for a model that can see. Without it the work goes on."""
    try:
        answer = await http.get(f"/internal/jobs/{job}/picture", timeout=15)
        return base64.b64encode(answer.raise_for_status().content).decode()
    except httpx.HTTPError:
        return None


async def orders() -> list[dict[str, Any]]:
    return await call("GET", "orders")


async def order_sent(order: int) -> None:
    await call("POST", f"orders/{order}/sent")
