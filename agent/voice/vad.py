"""Silero VAD: how likely is it that someone is speaking in this 32 ms frame? One per call, because it remembers the last frames."""

from pathlib import Path

import numpy as np
import onnxruntime

MODEL = Path(__file__).parent / "bin" / "silero_vad.onnx"
SAMPLE_RATE = np.array(16_000, dtype=np.int64)


class SileroVAD:
    def __init__(self) -> None:
        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = options.intra_op_num_threads = 1
        self.model = onnxruntime.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.last_samples = np.zeros((1, 64), dtype=np.float32)

    def __call__(self, pcm: bytes) -> float:
        frame = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)[None] / 32768
        sound = np.concatenate([self.last_samples, frame], axis=1)
        chance, self.state = self.model.run(None, {"input": sound, "state": self.state, "sr": SAMPLE_RATE})
        self.last_samples = frame[:, -64:]
        return float(chance[0, 0])
