"""Runs one Composio CLI command and returns its JSON answer, exit code and time taken."""

import json
import shutil
import subprocess
import time

COMPOSIO = shutil.which("composio") or shutil.which("composio.exe")


def composio(*args, timeout=60):
    start = time.perf_counter()
    done = subprocess.run([COMPOSIO, *args], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    seconds = time.perf_counter() - start
    try:
        answer = json.loads(done.stdout)
    except json.JSONDecodeError:
        answer = None
    return answer, done.returncode, seconds
