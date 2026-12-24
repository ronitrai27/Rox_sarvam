"""Voice preview server: starts LiveKit, serves the page and runs one agent per call.
The page and call setup answer on localhost only. The audio port (UDP 7882) is on your network card, encrypted by WebRTC.
With --phone the page also answers on your Wi-Fi address over HTTPS (phones allow the microphone only there), but only to someone
who has the secret link. http://localhost:8090/phone shows it as a QR code.

    uv run python preview/setup.py                                   # once
    uv run --env-file ../.env python preview/server.py         # then open http://localhost:8090 (add --phone to test on a phone)
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import secrets
import socket
import ssl
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path

import aiohttp
import segno
from aiohttp import web
from audio import LANGUAGES, Call
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from livekit import api

HERE = Path(__file__).parent
PORT = int(os.environ.get("PREVIEW_PORT", "8090"))   # another port lets a second copy run next to the first
LK_PORT, PHONE_PORT = PORT - 210, PORT + 353         # 7880 and 8443
LK_URL = f"ws://127.0.0.1:{LK_PORT}"
KEY, SECRET = "preview", secrets.token_hex(32)       # made up fresh on every start; nothing to register or store
MAX_CALLS, MAX_CALL_S = 4, 15 * 60
PAGES = {"/": "index.html", "/face": "face.html", "/face.js": "face.js", "/voice.js": "voice.js"}
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}", f"host.docker.internal:{PORT}"}     # the last one is the Rust gateway
HOTSPOT = "192.168.137.1"                            # Windows always gives its Mobile hotspot this address
PHONE_KEY = secrets.token_urlsafe(12)                # part of the QR link, new on every start
log = logging.getLogger("server")
calls: set[asyncio.Task] = set()


def token(room: str, who: str) -> str:
    return (api.AccessToken(KEY, SECRET).with_identity(who).with_ttl(timedelta(seconds=MAX_CALL_S))
            .with_grants(api.VideoGrants(room_join=True, room=room)).to_jwt())


def start_livekit() -> subprocess.Popen:
    exe, pid = HERE / "bin" / "livekit-server.exe", HERE / "bin" / f"livekit-{LK_PORT}.pid"
    if not exe.exists() or not (HERE / "bin" / "silero_vad.onnx").exists():
        raise SystemExit("Run this first:  uv run python preview/setup.py")
    if pid.exists():                                 # left over from a run that was killed
        subprocess.run(["taskkill", "/F", "/PID", pid.read_text(), "/FI", "IMAGENAME eq livekit-server.exe"], capture_output=True)
    if "--phone" in sys.argv:                        # one address only: with several, LiveKit names one and listens on another
        ip = wifi_address()
        network = f", node_ip: {ip}, ips: {{includes: ['{ip}/32']}}"
    else:
        network = ""
    config = (f"port: {LK_PORT}\nbind_addresses: ['127.0.0.1']\nkeys: {{{KEY}: {SECRET}}}\n"
              f"rtc: {{udp_port: {LK_PORT + 2}, tcp_port: {LK_PORT + 1}{network}}}\nroom: {{max_participants: 2, empty_timeout: 30}}\n")
    p = subprocess.Popen([str(exe)], env={**os.environ, "LIVEKIT_CONFIG": config, "SARVAM_API_KEY": "", "OPENAI_API_KEY": ""},
                         stdout=(HERE / "bin" / f"livekit-{LK_PORT}.log").open("w"), stderr=subprocess.STDOUT)
    pid.write_text(str(p.pid))
    return p


@web.middleware
async def local_only(request: web.Request, handler):
    """Other websites must not be able to start calls on your API key."""
    origin = request.headers.get("Origin")
    if request.host not in HOSTS or (origin and origin.removeprefix("http://") not in HOSTS):
        raise web.HTTPForbidden(text="This preview only answers its own page on localhost.")
    return await handler(request)


async def page(request: web.Request) -> web.FileResponse:
    return web.FileResponse(HERE / PAGES[request.path], headers={"Cache-Control": "no-store"})


async def new_call(request: web.Request) -> web.Response:
    if len(calls) >= MAX_CALLS:
        return web.json_response({"error": "Too many calls are open. Close another tab and try again."}, status=429)
    body = await request.json()
    language, pace = body.get("language", "auto"), min(1.0, max(0.0, float(body.get("pace", 1))))      # tests ask for faster fake tools
    if language not in LANGUAGES:
        return web.json_response({"error": "Unknown language."}, status=400)
    room = f"preview-{secrets.token_hex(4)}"
    task = asyncio.create_task(Call(LK_URL, token(room, "agent"), os.environ["SARVAM_API_KEY"], language, pace).run(MAX_CALL_S))
    calls.add(task)

    def done(t: asyncio.Task) -> None:
        calls.discard(t)
        if not t.cancelled() and t.exception():
            log.error("call crashed", exc_info=t.exception())

    task.add_done_callback(done)
    url = f"wss://{request.host}" if request.secure else LK_URL
    return web.json_response({"url": url, "token": token(room, "you")})


async def lifecycle(_app: web.Application):
    livekit = start_livekit()
    for _ in range(50):
        if livekit.poll() is not None:
            raise SystemExit(f"LiveKit stopped at once. See {HERE / 'bin' / f'livekit-{LK_PORT}.log'} (is port {LK_PORT} in use?)")
        with contextlib.suppress(OSError):
            _r, w = await asyncio.open_connection("127.0.0.1", LK_PORT)
            w.close()
            break
        await asyncio.sleep(0.1)
    log.info("ready: http://localhost:%d", PORT)
    yield
    for t in list(calls):
        t.cancel()
    await asyncio.gather(*calls, return_exceptions=True)
    livekit.terminate()
    (HERE / "bin" / f"livekit-{LK_PORT}.pid").unlink(missing_ok=True)


# ---------- phone ----------
def wifi_address() -> str:
    """The address phones can reach. The laptop's own hotspot wins: on a hotspot shared by a phone, other phones often can't see us."""
    if HOTSPOT in socket.gethostbyname_ex(socket.gethostname())[2]:
        return HOTSPOT
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))                  # sends nothing, only asks Windows which network card it would use
        return s.getsockname()[0]


def certificate(ip: str) -> Path:
    """Self-signed, so the phone warns once. Kept for 30 days so it doesn't warn on every start."""
    path, now = HERE / "bin" / f"phone-{ip}.pem", datetime.now(UTC)
    if path.exists() and now.timestamp() - path.stat().st_mtime < 29 * 86400:
        return path
    key, name = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "ROX voice preview")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address(ip))]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False).sign(key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    path.write_bytes(key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()) + cert.public_bytes(pem))
    return path


@web.middleware
async def link_only(request: web.Request, handler):
    """On Wi-Fi only the person with the QR link gets in. The link sets a cookie, the rest of the page uses that."""
    origin, by_link = request.headers.get("Origin"), secrets.compare_digest(request.query.get("k", "").encode(), PHONE_KEY.encode())
    known = secrets.compare_digest(request.cookies.get("k", "").encode(), PHONE_KEY.encode())
    if not (by_link or known) or (origin and origin != f"https://{request.host}"):
        raise web.HTTPForbidden(text="Scan the QR code on http://localhost:8090/phone again. The link changes on every start.")
    if request.path == "/":
        log.info("phone: page opened by %s", request.remote)
    response = await handler(request)
    if by_link and not response.prepared:
        response.set_cookie("k", PHONE_KEY, secure=True, httponly=True, samesite="Strict")
    return response


async def signalling(request: web.Request) -> web.StreamResponse:
    """LiveKit listens on localhost only, so the phone's call setup is passed on from here. The audio itself goes straight to LiveKit."""
    target = f"127.0.0.1:{LK_PORT}{request.path_qs}"
    async with aiohttp.ClientSession() as session:
        if request.headers.get("Upgrade", "").lower() != "websocket":
            async with session.get(f"http://{target}") as r:
                return web.Response(status=r.status, body=await r.read())
        async with session.ws_connect(f"ws://{target}", max_msg_size=0) as inner:
            outer = web.WebSocketResponse(max_msg_size=0)
            await outer.prepare(request)

            async def copy(a, b) -> None:
                async for m in a:
                    await (b.send_bytes(m.data) if m.type is aiohttp.WSMsgType.BINARY else b.send_str(m.data))

            ways = [asyncio.create_task(copy(inner, outer)), asyncio.create_task(copy(outer, inner))]
            await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
            for w in ways:
                w.cancel()
            await asyncio.gather(*ways, return_exceptions=True)
            await outer.close()
            return outer


async def phone_site(app: web.Application):
    ip = wifi_address()
    phone = web.Application(middlewares=[link_only])
    for path in PAGES:
        phone.router.add_get(path, page)
    phone.router.add_post("/call", new_call)
    phone.router.add_get("/rtc{rest:.*}", signalling)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate(ip))
    runner = web.AppRunner(phone)
    await runner.setup()
    await web.TCPSite(runner, ip, PHONE_PORT, ssl_context=tls).start()
    app[PHONE_LINK] = f"https://{ip}:{PHONE_PORT}/?k={PHONE_KEY}"
    log.info("phone: open http://localhost:%d/phone and scan the code (%s)", PORT, "this laptop's hotspot" if ip == HOTSPOT else "Wi-Fi address " + ip)
    yield
    await runner.cleanup()


async def phone_page(request: web.Request) -> web.Response:
    link = request.app.get(PHONE_LINK)
    if link:
        body = (f"<h1>Open ROX on your phone</h1>{segno.make(link, error='m').svg_inline(scale=7, border=2)}<ol><li>Put the phone on {'this laptop&rsquo;s Mobile hotspot' if HOTSPOT in link else 'the same Wi-Fi as this laptop'}."
                "<li>On this laptop, open Settings, Network, Wi-Fi, the network's properties, and choose Public network. Windows blocks the phone on a Private one, "
                "because Python and LiveKit are only allowed on Public."
                "<li>Scan the code with the camera.<li>The browser warns about the certificate, because this laptop made it itself. "
                "Choose Advanced, then Proceed.<li>Press Start talking and allow the microphone.</ol>")
    else:
        body = "<h1>Phone access is off</h1><p>Stop the server, then start it again with <code>--phone</code> at the end of the command.</p>"
    return web.Response(content_type="text/html", headers={"Cache-Control": "no-store"}, text=(
        "<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Open on your phone</title>"
        "<style>body{font:500 16px/1.6 Inter,system-ui,sans-serif;max-width:440px;margin:6vh auto;padding:0 20px}h1{font-size:24px}ol{padding-left:20px}"
        f"svg{{display:block;margin:12px 0}}</style>{body}"))


PHONE_LINK = web.AppKey("phone_link", str)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    logging.getLogger("livekit").addFilter(lambda r: "libwebrtc" not in r.getMessage())  # WebRTC internals
    if not os.environ.get("SARVAM_API_KEY"):
        raise SystemExit("SARVAM_API_KEY is missing. Start with:  uv run --env-file ../.env python preview/server.py")
    app = web.Application(middlewares=[local_only])
    app.cleanup_ctx.append(lifecycle)
    for path in PAGES:
        app.router.add_get(path, page)
    app.router.add_post("/call", new_call)
    app.router.add_get("/phone", phone_page)
    if "--phone" in sys.argv:
        app.cleanup_ctx.append(phone_site)
    web.run_app(app, host="127.0.0.1", port=PORT, print=None)


if __name__ == "__main__":
    main()
