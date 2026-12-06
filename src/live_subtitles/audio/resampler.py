from __future__ import annotations

import math
import numpy as np
from scipy.signal import resample_poly

TARGET_SAMPLE_RATE = 16000


def to_mono_16k(pcm: np.ndarray, src_rate: int, channels: int) -> np.ndarray:
    """Convert interleaved or multi-channel PCM samples to 16 kHz mono float32."""
    if pcm.size == 0:
        return np.empty(0, dtype=np.float32)

    if pcm.dtype == np.int16:
        arr = pcm.astype(np.float32) / 32768.0
    else:
        arr = np.asarray(pcm, dtype=np.float32)

    if channels > 1:
        usable = (arr.size // channels) * channels
        if usable == 0:
            return np.empty(0, dtype=np.float32)
        arr = arr[:usable].reshape(-1, channels).mean(axis=1, dtype=np.float32)
    elif arr.ndim > 1:
        arr = arr.reshape(-1)

    if src_rate != TARGET_SAMPLE_RATE and arr.size > 0:
        g = math.gcd(TARGET_SAMPLE_RATE, int(src_rate))
        up = TARGET_SAMPLE_RATE // g
        down = int(src_rate) // g
        arr = resample_poly(arr, up, down).astype(np.float32, copy=False)

    return np.ascontiguousarray(np.clip(arr, -1.0, 1.0), dtype=np.float32)


def compute_rms_level(samples: np.ndarray) -> float:
    """Return normalized RMS amplitude in [0.0, 1.0]."""
    if samples.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    return float(min(1.0, max(0.0, rms)))
