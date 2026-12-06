from __future__ import annotations

import logging
import threading
from typing import Callable, Protocol

import numpy as np

from live_subtitles.audio.resampler import compute_rms_level, to_mono_16k

logger = logging.getLogger(__name__)

ChunkCallback = Callable[[np.ndarray, float], None]


class AudioCaptureSource(Protocol):
    @property
    def is_running(self) -> bool: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...


class ProcessLoopbackSource:
    """Capture audio from a specific Windows process tree via WASAPI Process Loopback."""

    def __init__(self, pid: int, on_chunk: ChunkCallback) -> None:
        self._pid = int(pid)
        self._on_chunk = on_chunk
        self._tap = None
        self._running = False
        self._lock = threading.Lock()

    @property
    def pid(self) -> int:
        return self._pid

    @property
    def is_running(self) -> bool:
        return self._running

    def _handle_pcm(self, data: bytes, _frames: int) -> None:
        if not self._running or not data:
            return
        try:
            pcm = np.frombuffer(data, dtype=np.float32)
            mono_16k = to_mono_16k(pcm, src_rate=48000, channels=2)
            if mono_16k.size > 0:
                rms = compute_rms_level(mono_16k)
                self._on_chunk(mono_16k, rms)
        except Exception:
            logger.exception("Error processing process-loopback audio chunk")

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            import proctap

            self._running = True
            self._tap = proctap.ProcessAudioCapture(
                pid=self._pid,
                on_data=self._handle_pcm,
                resample_quality="medium",
            )
            try:
                self._tap.start()
            except Exception:
                self._running = False
                self._tap = None
                raise

    def stop(self) -> None:
        with self._lock:
            self._running = False
            tap = self._tap
            self._tap = None
        if tap is not None:
            try:
                tap.stop()
            except Exception:
                logger.exception("Error stopping process loopback capture")


class SystemLoopbackSource:
    """Fallback capture from the default Windows WASAPI playback device."""

    def __init__(self, on_chunk: ChunkCallback) -> None:
        self._on_chunk = on_chunk
        self._pa = None
        self._stream = None
        self._running = False
        self._src_rate = 48000
        self._channels = 2
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            import pyaudiowpatch as pyaudio

            pa = pyaudio.PyAudio()
            try:
                loopback = pa.get_default_wasapi_loopback()
                self._src_rate = int(loopback["defaultSampleRate"])
                self._channels = max(1, int(loopback["maxInputChannels"]))

                def _callback(in_data, _frame_count, _time_info, _status):
                    if self._running and in_data:
                        try:
                            pcm = np.frombuffer(in_data, dtype=np.int16)
                            mono_16k = to_mono_16k(
                                pcm, src_rate=self._src_rate, channels=self._channels
                            )
                            if mono_16k.size > 0:
                                rms = compute_rms_level(mono_16k)
                                self._on_chunk(mono_16k, rms)
                        except Exception:
                            logger.exception("Error in system loopback callback")
                    return (None, pyaudio.paContinue)

                self._running = True
                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=self._channels,
                    rate=self._src_rate,
                    input=True,
                    input_device_index=loopback["index"],
                    frames_per_buffer=int(self._src_rate * 0.05),
                    stream_callback=_callback,
                )
                stream.start_stream()
                self._pa = pa
                self._stream = stream
            except Exception:
                self._running = False
                pa.terminate()
                raise

    def stop(self) -> None:
        with self._lock:
            self._running = False
            stream = self._stream
            pa = self._pa
            self._stream = None
            self._pa = None
        if stream is not None:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                logger.exception("Error stopping system loopback stream")
        if pa is not None:
            try:
                pa.terminate()
            except Exception:
                logger.exception("Error terminating PyAudio")
