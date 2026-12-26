"""The voice server. The Rust gateway checks the login, then asks here for a room; ROX joins it and the call starts.

Run it from agent/:  uv run --env-file ../.env python -m voice.server
It answers on this machine only, or in Docker on the address in VOICE_BIND, and refuses requests that come from a web page.
"""

import asyncio
import logging
import os
import secrets
import sys
from collections.abc import AsyncIterator
from uuid import UUID

from aiohttp import web

from agents.history import History
from agents.memory import Memory
from voice import livekit_server
from voice.call import LANGUAGES, MAX_CALL_S, Call

PORT = 8090
HOSTS = (f"localhost:{PORT}", f"host.docker.internal:{PORT}", f"voice:{PORT}")
MAX_CALLS = 4
KEYS = ("SARVAM_API_KEY", "APP_DATABASE_URL", "WORKER_KEY")
log = logging.getLogger("server")
calls: dict[str, asyncio.Task[None]] = {}
live: dict[str, Call] = {}


@web.middleware
async def no_web_pages(request: web.Request, handler) -> web.StreamResponse:
    if "Origin" in request.headers or request.host not in HOSTS:
        raise web.HTTPForbidden()
    return await handler(request)


async def start_call(request: web.Request) -> web.Response:
    try:
        wish = await request.json()
        user_id, language = str(UUID(wish["user_id"])), wish["language"]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text="user_id and language are needed") from None
    if language not in LANGUAGES:
        raise web.HTTPBadRequest(text="unknown language")

    if old := calls.get(user_id):
        old.cancel()
        await asyncio.wait([old])
    if len(calls) >= MAX_CALLS:
        raise web.HTTPTooManyRequests()

    room = f"call-{secrets.token_hex(8)}"
    token = livekit_server.room_token(room, "rox", MAX_CALL_S)
    call = Call(livekit_server.URL, token, os.environ["SARVAM_API_KEY"], user_id, language)
    live[user_id] = call
    task = calls[user_id] = asyncio.create_task(call.run())
    task.add_done_callback(lambda done: end_call(user_id, done))
    return web.json_response({"url": livekit_server.URL, "token": livekit_server.room_token(room, "user", MAX_CALL_S)})


async def forget(request: web.Request) -> web.Response:
    try:
        user_id = str(UUID((await request.json())["user_id"]))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text="user_id is needed") from None
    if call := live.get(user_id):
        await call.forget()
    else:
        await History(user_id, None, memory=Memory(user_id)).clean()
    return web.Response(status=204)


def end_call(user_id: str, task: asyncio.Task[None]) -> None:
    if calls.get(user_id) is task:
        del calls[user_id], live[user_id]
    if not task.cancelled() and (error := task.exception()):
        log.error("a call crashed", exc_info=error)


async def with_livekit(_: web.Application) -> AsyncIterator[None]:
    livekit = await livekit_server.start()
    log.info("ready on port %d", PORT)
    yield
    open_calls = list(calls.values())
    for task in open_calls:
        task.cancel()
    await asyncio.gather(*open_calls, return_exceptions=True)
    livekit_server.stop(livekit)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    for noisy in ("aiohttp.access", "httpx", "httpx2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    logging.getLogger("livekit").addFilter(lambda record: "libwebrtc" not in record.getMessage())
    if missing := [key for key in KEYS if not os.environ.get(key)]:
        raise SystemExit(f"Missing in .env: {', '.join(missing)}")

    app = web.Application(middlewares=[no_web_pages])
    app.cleanup_ctx.append(with_livekit)
    app.router.add_post("/call", start_call)
    app.router.add_post("/forget", forget)
    web.run_app(app, host=livekit_server.BIND, port=PORT, print=None, loop=asyncio.SelectorEventLoop())


if __name__ == "__main__":
    main()
