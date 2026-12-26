"""Downloads the two free pieces the voice server runs on into voice/bin/ (gitignored) and checks their SHA-256.

    LiveKit server 1.14.1 (Apache-2.0, github.com/livekit/livekit)     our local WebRTC server, no account or key needed
    Silero VAD 6.3 ONNX   (MIT, github.com/snakers4/silero-vad)        the "is someone speaking?" model

On Linux it gets only the second one: the Docker image brings its own LiveKit.

Run:  uv run python -m voice.setup
"""

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

BIN = Path(__file__).parent / "bin"
LIVEKIT = (
    "https://github.com/livekit/livekit/releases/download/v1.14.1/livekit_1.14.1_windows_amd64.zip",
    "e97e314cde8907ed0a99aebca43f569f9e1ddb0a04e995c37bd04c4acf202734",
)
SILERO = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/v6.3/src/silero_vad/data/silero_vad_16k_op15.onnx",
    "59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b",
)


def fetch(url: str, sha: str) -> bytes:
    data = urllib.request.urlopen(url, timeout=120).read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        raise SystemExit(f"checksum mismatch for {url}\n  expected {sha}\n  got      {got}")
    return data


if __name__ == "__main__":
    BIN.mkdir(exist_ok=True)
    if sys.platform == "win32" and not (BIN / "livekit-server.exe").exists():
        with zipfile.ZipFile(io.BytesIO(fetch(*LIVEKIT))) as z:
            (BIN / "livekit-server.exe").write_bytes(z.read("livekit-server.exe"))
    if not (BIN / "silero_vad.onnx").exists():
        (BIN / "silero_vad.onnx").write_bytes(fetch(*SILERO))
    print("ready:", *(f"{f.name} ({f.stat().st_size / 1e6:.1f} MB)" for f in sorted(BIN.iterdir())))
