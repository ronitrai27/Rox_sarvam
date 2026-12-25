"""Runs LiveKit, the WebRTC server that carries the sound, on this machine. Its key is made up fresh on every start."""

import asyncio
import contextlib
import os
import secrets
import subprocess
from datetime import timedelta
from pathlib import Path

from livekit import api

BIN = Path(__file__).parent / "bin"
PROGRAM, LOG, PID = BIN / "livekit-server.exe", BIN / "livekit.log", BIN / "livekit.pid"
PORT = 7880
URL = f"ws://127.0.0.1:{PORT}"
KEY, SECRET = "rox", secrets.token_hex(32)
CONFIG = f"""
port: {PORT}
bind_addresses: ['127.0.0.1']
keys: {{{KEY}: {SECRET}}}
rtc: {{tcp_port: {PORT + 1}, udp_port: {PORT + 2}}}
room: {{max_participants: 2, empty_timeout: 30}}
"""


def room_token(room: str, who: str, valid_s: int) -> str:
    allowed = api.VideoGrants(room_join=True, room=room)
    token = api.AccessToken(KEY, SECRET).with_identity(who).with_grants(allowed)
    return token.with_ttl(timedelta(seconds=valid_s)).to_jwt()


def stop_leftover() -> None:
    if PID.exists():
        command = ["taskkill", "/F", "/PID", PID.read_text(), "/FI", "IMAGENAME eq livekit-server.exe"]
        subprocess.run(command, capture_output=True)


async def start() -> subprocess.Popen:
    if not PROGRAM.exists():
        raise SystemExit("Run this first:  uv run python -m voice.setup")
    stop_leftover()
    environment = {"SYSTEMROOT": os.environ["SYSTEMROOT"], "LIVEKIT_CONFIG": CONFIG}
    with LOG.open("w") as log:
        server = subprocess.Popen([str(PROGRAM)], env=environment, stdout=log, stderr=subprocess.STDOUT)
    PID.write_text(str(server.pid))
    for _ in range(50):
        if server.poll() is not None:
            break
        with contextlib.suppress(OSError):
            _, writer = await asyncio.open_connection("127.0.0.1", PORT)
            writer.close()
            return server
        await asyncio.sleep(0.1)
    server.terminate()
    raise SystemExit(f"LiveKit did not start. See {LOG}. Is port {PORT} already in use?")


def stop(server: subprocess.Popen) -> None:
    server.terminate()
    PID.unlink(missing_ok=True)
