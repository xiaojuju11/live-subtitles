from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime
import logging
import queue
import threading
from typing import Any, Callable

import numpy as np

from live_subtitles.asr.model_manager import ModelPaths
from live_subtitles.asr.vocabulary import VocabularyProcessor

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000


@dataclass(frozen=True)
class SubtitleEvent:
    text: str
    is_final: bool
    timestamp_str: str


@dataclass
class _FlushRequest:
    done: threading.Event


_STOP_SENTINEL = object()


class StreamingASREngine:
    """Thread-safe streaming ASR worker with optional VAD gating and punctuation."""

    def __init__(
        self,
        recognizer: Any,
        vad: Any | None = None,
        punctuator: Any | None = None,
        vocabulary: VocabularyProcessor | None = None,
        max_utterance_seconds: float = 12.0,
        on_event: Callable[[SubtitleEvent], None] | None = None,
    ) -> None:
        self._recognizer = recognizer
        self._vad = vad
        self._punctuator = punctuator
        self._vocabulary = vocabulary
        self._max_utterance_samples = max(1600, int(max_utterance_seconds * SAMPLE_RATE))
        self._on_event = on_event

        self._queue: queue.Queue[Any] = queue.Queue(maxsize=256)
        self._thread: threading.Thread | None = None
        self._running = False

        self._stream = None
        self._utterance_samples = 0
        self._utterance_start_ts = ""
        self._last_partial = ""

        # Pre-roll (~0.25s) and hangover (~0.9s) when VAD gating is enabled
        self._preroll: deque[np.ndarray] = deque(maxlen=8)
        self._hangover_samples_left = 0
        self._in_active_speech = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._stream = self._recognizer.create_stream()
        self._utterance_samples = 0
        self._utterance_start_ts = ""
        self._last_partial = ""
        self._preroll.clear()
        self._hangover_samples_left = 0
        self._in_active_speech = False
        if self._vad is not None:
            try:
                self._vad.reset()
            except Exception:
                pass
        self._thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._thread.start()

    def push_audio(self, samples: np.ndarray) -> None:
        if not self._running or samples.size == 0:
            return
        arr = np.asarray(samples, dtype=np.float32)
        try:
            self._queue.put_nowait(arr)
        except queue.Full:
            # Drop oldest audio frame to bound real-time latency
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._queue.put_nowait(arr)
            except queue.Full:
                pass

    def flush(self, timeout: float = 5.0) -> None:
        if not self._running:
            return
        req = _FlushRequest(done=threading.Event())
        self._queue.put(req)
        req.done.wait(timeout=timeout)

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._queue.put(_STOP_SENTINEL)
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    @staticmethod
    def _now_ts() -> str:
        return datetime.now().strftime("%H:%M:%S")

    def _emit(self, text: str, is_final: bool, ts: str) -> None:
        if self._on_event is None or not text:
            return
        if self._vocabulary is not None:
            text = self._vocabulary.apply_text_corrections(text)
        try:
            self._on_event(SubtitleEvent(text=text, is_final=is_final, timestamp_str=ts))
        except Exception:
            logger.exception("Error in subtitle event callback")

    def _finalize_current(self) -> None:
        text = self._recognizer.get_result(self._stream).strip()
        if not text and self._last_partial:
            text = self._last_partial.strip()
        if text:
            if self._punctuator is not None:
                try:
                    punctuated = self._punctuator.add_punctuation(text).strip()
                    if punctuated:
                        text = punctuated
                except Exception:
                    logger.exception("Punctuation failed; falling back to raw text")
            ts = self._utterance_start_ts or self._now_ts()
            self._emit(text=text, is_final=True, ts=ts)

        self._recognizer.reset(self._stream)
        self._utterance_samples = 0
        self._utterance_start_ts = ""
        self._last_partial = ""

    def _feed_and_decode(self, samples: np.ndarray) -> None:
        if samples.size == 0:
            return
        if self._utterance_samples == 0 and not self._utterance_start_ts:
            self._utterance_start_ts = self._now_ts()

        self._stream.accept_waveform(SAMPLE_RATE, samples)
        self._utterance_samples += samples.size

        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)

        current_text = self._recognizer.get_result(self._stream).strip()
        is_ep = bool(self._recognizer.is_endpoint(self._stream))
        reached_max = (
            bool(current_text) and self._utterance_samples >= self._max_utterance_samples
        )

        if is_ep or reached_max:
            self._finalize_current()
        elif current_text and current_text != self._last_partial:
            self._last_partial = current_text
            self._emit(
                text=current_text,
                is_final=False,
                ts=self._utterance_start_ts or self._now_ts(),
            )

    def _process_chunk(self, samples: np.ndarray) -> None:
        if self._vad is None:
            self._feed_and_decode(samples)
            return

        # Feed VAD and drain internal segment queue so memory stays bounded
        self._vad.accept_waveform(samples)
        while not self._vad.empty():
            self._vad.pop()

        speech_now = bool(self._vad.is_speech_detected())
        if speech_now:
            self._hangover_samples_left = int(0.9 * SAMPLE_RATE)
            if not self._in_active_speech:
                self._in_active_speech = True
                while self._preroll:
                    self._feed_and_decode(self._preroll.popleft())
            self._feed_and_decode(samples)
        elif self._hangover_samples_left > 0:
            self._hangover_samples_left = max(0, self._hangover_samples_left - samples.size)
            self._feed_and_decode(samples)
            if self._hangover_samples_left == 0:
                self._in_active_speech = False
                if self._last_partial or self._recognizer.get_result(self._stream).strip():
                    self._finalize_current()
        else:
            self._in_active_speech = False
            self._preroll.append(samples)

    def _worker_loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is _STOP_SENTINEL:
                try:
                    # Feed small tail padding so Paraformer flushes last tokens
                    if self._last_partial or self._utterance_samples > 0:
                        tail = np.zeros(int(0.3 * SAMPLE_RATE), dtype=np.float32)
                        self._stream.accept_waveform(SAMPLE_RATE, tail)
                        while self._recognizer.is_ready(self._stream):
                            self._recognizer.decode_stream(self._stream)
                        self._finalize_current()
                except Exception:
                    logger.exception("Error flushing stream on stop")
                break

            if isinstance(item, _FlushRequest):
                try:
                    if self._last_partial or self._utterance_samples > 0:
                        self._finalize_current()
                finally:
                    item.done.set()
                continue

            if isinstance(item, np.ndarray):
                try:
                    self._process_chunk(item)
                except Exception:
                    logger.exception("Error decoding audio chunk")


def create_sherpa_engine(
    paths: ModelPaths,
    num_threads: int = 3,
    max_utterance_seconds: float = 12.0,
    vocabulary: VocabularyProcessor | None = None,
    on_event: Callable[[SubtitleEvent], None] | None = None,
) -> StreamingASREngine:
    """Create a production StreamingASREngine backed by local sherpa-onnx models."""
    import sherpa_onnx

    threads = max(1, int(num_threads))
    recognizer = sherpa_onnx.OnlineRecognizer.from_paraformer(
        tokens=str(paths.tokens),
        encoder=str(paths.encoder),
        decoder=str(paths.decoder),
        num_threads=threads,
        sample_rate=SAMPLE_RATE,
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=2.2,
        rule2_min_trailing_silence=0.9,
        rule3_min_utterance_length=float(max_utterance_seconds),
        decoding_method="greedy_search",
        provider="cpu",
    )

    silero_cfg = sherpa_onnx.SileroVadModelConfig(
        model=str(paths.vad_model),
        threshold=0.45,
        min_silence_duration=0.4,
        min_speech_duration=0.2,
        window_size=512,
        max_speech_duration=float(max_utterance_seconds) + 3.0,
    )
    vad_cfg = sherpa_onnx.VadModelConfig(
        silero_vad=silero_cfg,
        sample_rate=SAMPLE_RATE,
        num_threads=1,
        provider="cpu",
    )
    vad = sherpa_onnx.VoiceActivityDetector(vad_cfg, buffer_size_in_seconds=60)

    punctuator = None
    if paths.punct_model is not None and paths.punct_model.is_file():
        punct_cfg = sherpa_onnx.OfflinePunctuationConfig(
            model=sherpa_onnx.OfflinePunctuationModelConfig(
                ct_transformer=str(paths.punct_model),
                num_threads=1,
                provider="cpu",
            )
        )
        punctuator = sherpa_onnx.OfflinePunctuation(punct_cfg)

    return StreamingASREngine(
        recognizer=recognizer,
        vad=vad,
        punctuator=punctuator,
        vocabulary=vocabulary,
        max_utterance_seconds=max_utterance_seconds,
        on_event=on_event,
    )
