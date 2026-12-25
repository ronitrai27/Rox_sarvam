"""Runs on ROX's own computer: moves the mouse, types and reads the screen for the gateway.

The gateway talks to it over HTTP on port 7000. The first call gives it a key, and only that key is obeyed from then on. Every answer
describes the page as text with numbered items, so a model that cannot see pictures can use it too. It never types into a password or
card field, and never presses a button that sends something: that is the separate action "send", which the gateway allows after a yes.
"""

import hmac
import json
import subprocess
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

PAGE_JS = Path(__file__).with_name("page.js").read_text(encoding="utf-8")
PART = 7000
ON, OFF = ("on", "true", "yes"), ("off", "false", "no", "")
MOST_NEW = 3000
MOST_FOUND, AROUND = 6, 5
HERE = ("localhost", "127.", "0.", "10.", "192.168.", "169.254.", "[")
NOT_CLICKED = (
    "NOT CLICKED: this button sends something. Check that everything is filled in, then use computer_send for it."
)


class Stopped(Exception):
    pass


def mouse(*command: object) -> str:
    return subprocess.run(["xdotool", *map(str, command)], capture_output=True, text=True, check=True).stdout


class Hands:
    def __init__(self, browser) -> None:
        self.browser = browser
        self.known: tuple[str, set[str]] = ("", set())

    @property
    def page(self):
        page = self.browser.contexts[0].pages[-1]
        page.evaluate(PAGE_JS)
        return page

    def item(self, number: int):
        found = self.page.locator(f'[data-rox="{int(number)}"]').first
        if not found.count():
            raise Stopped(f"FAILED: there is no item {number} on this screen. Use a number from the list below.")
        return found

    def point_at(self, item) -> None:
        item.scroll_into_view_if_needed(timeout=4000)
        box = item.bounding_box()
        left, top = self.page.evaluate("() => [screenX + (outerWidth - innerWidth) / 2, screenY + outerHeight - innerHeight]")
        x, y = left + box["x"] + min(box["width"] / 2, 200), top + box["y"] + box["height"] / 2
        now = dict(part.split(":") for part in mouse("getmouselocation").split() if ":" in part)
        from_x, from_y = int(now["x"]), int(now["y"])
        for step in range(1, 19):
            way = 1 - (1 - step / 18) ** 3
            mouse("mousemove", round(from_x + (x - from_x) * way), round(from_y + (y - from_y) * way))
            time.sleep(0.012)

    def click(self, item) -> None:
        self.point_at(item)
        item.click(timeout=5000)

    def settle(self) -> None:
        page = self.page
        page.wait_for_timeout(500)
        try:
            page.wait_for_load_state("networkidle", timeout=2500)
        except Error:
            pass

    def open(self, url: str) -> str:
        url = url if "://" in url else f"https://{url}"
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.hostname.startswith(HERE):
            raise Stopped("FAILED: only addresses on the web can be opened.")
        self.known = ("", set())
        answer = self.page.goto(url, wait_until="domcontentloaded", timeout=25000)
        self.settle()
        return f"The site answered with error {answer.status}." if answer and answer.status >= 400 else ""

    def read(self, part: int, words: str) -> str:
        page = self.page
        address, text = page.url.split("#")[0], page.evaluate("() => document.body?.innerText || ''")
        return self.search(address, text, words) if words.strip() else self.text(address, text, int(part))

    def search(self, address: str, text: str, words: str) -> str:
        wanted = {word.lower() for word in words.replace(",", " ").split() if len(word) > 2}
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        scores = [(sum(word in line.lower() for word in wanted), -place) for place, line in enumerate(lines)]
        places: list[int] = []
        for score, place in sorted(scores, reverse=True):
            if score and len(places) < MOST_FOUND and all(abs(-place - other) > AROUND for other in places):
                places.append(-place)
        if not places:
            return f"Searched all of {address}: none of these words are on the page. Try other words."
        found = ["\n".join(line[:600] for line in lines[max(0, place - 1) : place + AROUND + 1]) for place in sorted(places)]
        return f"Searched all of {address}. The best {len(found)} places:\n" + "\n---\n".join(found)

    def press(self, item: int) -> str:
        target = self.item(item)
        if target.evaluate("e => rox.sends(e)"):
            return NOT_CLICKED
        self.click(target)
        self.settle()
        return ""

    def fill(self, fields: list[dict]) -> str:
        problems, search = [], None
        for wish in fields:
            number, value = wish.get("item"), str(wish.get("value", ""))
            try:
                target = self.item(number)
                if target.evaluate("e => rox.secret(e)"):
                    problems.append(f"item {number} is for a password, a code or a card: only the user may fill that in")
                    continue
                self.put(target, value)
                search = target if target.evaluate("e => rox.isSearch(e)") else None
            except Stopped as error:
                problems.append(str(error).removeprefix("FAILED: ").rstrip("."))
            except Error as error:
                problems.append(f"item {number}: {short(error)}")
        if len(fields) == 1 and search:
            search.press("Enter")
            self.settle()
        empty = self.page.evaluate("() => rox.empty()")
        lines = [f"PROBLEM: {'; '.join(problems)}." if problems else "", f"Still empty: {', '.join(empty)}." if empty else ""]
        return "\n".join(filter(None, lines)) or "Every field is filled in."

    def put(self, target, value: str) -> None:
        what = target.evaluate("e => rox.kind(e)")
        if what in ("checkbox", "choice"):
            word = value.strip().lower()
            if word not in ON + OFF:
                target = self.option(target, value)
            wanted = word not in OFF
            if target.evaluate("e => rox.isOn(e)") != wanted:
                self.point_at(target)
                target.click(timeout=5000, force=True)
        elif what == "list":
            self.point_at(target)
            target.select_option(label=value, timeout=4000)
        elif target.evaluate("e => ['date', 'time', 'month', 'week', 'datetime-local', 'color', 'range'].includes(e.type)"):
            self.point_at(target)
            target.fill(value)
        else:
            if not target.evaluate("e => e.tagName === 'TEXTAREA'"):
                value = " ".join(value.split())
            self.click(target)
            target.press("ControlOrMeta+a")
            target.page.keyboard.press("Delete")
            target.page.keyboard.type(value, delay=min(25, 1500 / max(1, len(value))))

    def option(self, target, value: str):
        """A model may give one choice of a group and name another one: then the named one is meant."""
        found = target.evaluate_handle("(e, value) => rox.option(e, value)", value).as_element()
        if not found:
            raise Stopped(f"FAILED: no choice there is called {value}. Use the item of the right choice, with the value on")
        return found

    def scroll(self, down: bool) -> str:
        page = self.page
        for _ in range(6):
            page.mouse.wheel(0, 110 if down else -110)
            page.wait_for_timeout(45)
        page.wait_for_timeout(400)
        return ""

    def about_to_send(self, item: int) -> dict:
        return self.item(item).evaluate("e => rox.form(e)")

    def send(self, item: int, expect: dict) -> str:
        if self.about_to_send(item) != expect:
            raise Stopped("FAILED: the page changed after the user said yes, so nothing was sent. Call computer_send again to ask once more.")
        self.click(self.item(item))
        self.page.wait_for_timeout(1500)
        self.settle()
        return "The button was pressed. Read below whether the page confirms it."

    def text(self, url: str, text: str, part: int) -> str:
        parts = max(1, -(-len(text) // PART))
        part = min(max(1, part), parts)
        more = f" To look for something in all parts, use computer_read with find. The next part is part {part + 1}." if part < parts else ""
        return f"Text of {url}, part {part} of {parts}.{more}\n{text[(part - 1) * PART : part * PART]}"

    def look(self, note: str) -> str:
        now = self.page.evaluate("() => rox.see()")
        address, lines = now["url"].split("#")[0], [line.strip() for line in now["text"].split("\n") if line.strip()]
        if address == self.known[0]:
            new = [line for line in lines if line not in self.known[1]]
            text = "New on this page:\n" + "\n".join(new)[:MOST_NEW] if new else "The text of the page is the same as before."
        else:
            text = f"Facts: {now['facts']}\n{self.text(address, now['text'].strip(), 1)}"
        self.known = (address, set(lines))
        captcha = "There is a CAPTCHA here. You may not solve it: stop and tell the user." if now["captcha"] else ""
        head = f"Page: {now['title']} | {now['url']} | scrolled to {now['seen']}%"
        return "\n".join(filter(None, [note, captcha, head, text])) + "\n\nItems:\n" + "\n".join(now["items"])

    def do(self, wish: dict) -> dict:
        try:
            match wish["do"]:
                case "open":
                    note = self.open(wish["url"])
                case "read":
                    return {"text": self.read(wish.get("part", 1), str(wish.get("find", "")))}
                case "click":
                    note = self.press(wish["item"])
                case "fill":
                    note = self.fill(wish["fields"])
                case "scroll":
                    note = self.scroll(wish.get("down", True))
                case "ask":
                    return {"form": self.about_to_send(wish["item"])}
                case "send":
                    note = self.send(wish["item"], wish["expect"])
                case _:
                    return {"error": "FAILED: there is no such action."}
        except Stopped as error:
            note = str(error)
        except Error as error:
            note = f"FAILED: {short(error)}"
        except (KeyError, TypeError, ValueError):
            note = "FAILED: something is missing in this call. Look at what the tool needs."
        if wish["do"] == "ask":
            return {"error": note}
        try:
            text = self.look(note)
        except Error:
            time.sleep(1.5)
            text = self.look(note)
        return {"text": text, "failed": note.startswith("FAILED")}


def short(error: Exception) -> str:
    text = str(error)
    if "intercepts pointer events" in text:
        return "something else covers it, perhaps a cookie notice or a pop-up. Close that first"
    return text.split("\n")[0].split("Call log")[0][:200]


def show_screen(password: str) -> None:
    look = "x11vnc -bg -display :0 -forever -shared -viewonly -nocursorshape -wait 30 -rfbport 5900 -localhost -passwd"
    subprocess.run([*look.split(), password], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def serve(hands: Hands) -> None:
    key = ""

    class Door(BaseHTTPRequestHandler):
        def reply(self, status: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def allowed(self) -> bool:
            return bool(key) and hmac.compare_digest(self.headers.get("x-key", ""), key)

        def do_GET(self) -> None:
            if self.path == "/ok":
                self.reply(200, b"ok", "text/plain")
            elif self.path == "/picture" and self.allowed():
                self.reply(200, hands.page.screenshot(type="jpeg", quality=60, scale="css"), "image/jpeg")
            else:
                self.reply(403, b"{}")

        def do_POST(self) -> None:
            nonlocal key
            wish = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
            if self.path == "/start" and (not key or self.allowed()):
                if not key:
                    show_screen(wish["look"])
                    key = wish["key"]
                self.reply(200, b"{}")
            elif self.path == "/do" and self.allowed():
                self.reply(200, json.dumps(hands.do(wish)).encode())
            else:
                self.reply(403, b"{}")

        def log_message(self, *_: object) -> None:
            pass

    HTTPServer(("0.0.0.0", 7000), Door).serve_forever()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        for _ in range(60):
            try:
                chrome = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
                break
            except Error:
                time.sleep(0.5)
        serve(Hands(chrome))
