from pathlib import Path
import time
import numpy as np

from live_subtitles.asr.model_manager import DownloadCandidate, ModelManager, ModelPaths
from live_subtitles.asr.engine import StreamingASREngine, SubtitleEvent


class FakeStream:
    def __init__(self):
        self.samples_received = 0
        self.chunks: list[np.ndarray] = []

    def accept_waveform(self, sample_rate: int, samples) -> None:
        assert sample_rate == 16000
        arr = np.asarray(samples, dtype=np.float32)
        self.samples_received += arr.size
        self.chunks.append(arr)


class FakeRecognizer:
    """Deterministic streaming recognizer double for TDD."""

    def __init__(self, script: list[tuple[str, bool]]):
        # Each entry is (partial_text_after_decode, is_endpoint)
        self._script = list(script)
        self._idx = 0
        self._current_text = ""
        self._endpoint = False
        self._pending = False
        self.reset_count = 0

    def create_stream(self) -> FakeStream:
        return FakeStream()

    def is_ready(self, stream: FakeStream) -> bool:
        if stream.chunks and self._idx < len(self._script):
            self._pending = True
            return True
        return False

    def decode_stream(self, stream: FakeStream) -> None:
        if stream.chunks:
            stream.chunks.pop(0)
        if self._idx < len(self._script):
            self._current_text, self._endpoint = self._script[self._idx]
            self._idx += 1
        self._pending = False

    def get_result(self, _stream: FakeStream) -> str:
        return self._current_text

    def is_endpoint(self, _stream: FakeStream) -> bool:
        return self._endpoint

    def reset(self, stream: FakeStream) -> None:
        self.reset_count += 1
        self._current_text = ""
        self._endpoint = False
        stream.samples_received = 0
        stream.chunks.clear()


class FakePunctuator:
    def add_punctuation(self, text: str) -> str:
        return text + "。"


def test_model_manager_readiness_detection(tmp_path: Path):
    mgr = ModelManager(tmp_path)
    assert mgr.is_ready() is False
    assert "silero_vad" in mgr.missing_items()
    assert "paraformer" in mgr.missing_items()

    # Populate expected model files
    (tmp_path / "silero_vad.onnx").write_bytes(b"vad")
    pf_dir = tmp_path / "sherpa-onnx-streaming-paraformer-bilingual-zh-en"
    pf_dir.mkdir(parents=True)
    (pf_dir / "encoder.int8.onnx").write_bytes(b"enc")
    (pf_dir / "decoder.int8.onnx").write_bytes(b"dec")
    (pf_dir / "tokens.txt").write_text("a 0\n", encoding="utf-8")

    assert mgr.is_ready() is True
    paths = mgr.get_paths()
    assert isinstance(paths, ModelPaths)
    assert paths.encoder.name == "encoder.int8.onnx"
    assert paths.decoder.name == "decoder.int8.onnx"
    assert paths.punct_model is None


def test_model_manager_fallback_and_range_resume(tmp_path: Path):
    import io
    import urllib.error

    dest = tmp_path / "sample.onnx"
    part = tmp_path / "sample.onnx.part"
    part.write_bytes(b"HELLO_")  # 6 bytes already downloaded

    seen_calls: list[tuple[str, str | None, bool]] = []

    class FakeResp:
        def __init__(self, payload: bytes, status: int = 206):
            self._buf = io.BytesIO(payload)
            self.status = status
            self.headers = {"Content-Length": str(len(payload))}

        def read(self, n: int = -1) -> bytes:
            return self._buf.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def fake_open(req, bypass_proxy: bool, timeout: float):
        seen_calls.append((req.full_url, req.get_header("Range"), bypass_proxy))
        if "mirror-bad" in req.full_url:
            raise urllib.error.URLError("mirror down")
        return FakeResp(b"WORLD", status=206)

    ModelManager._download_candidates(
        candidates=[
            DownloadCandidate("https://mirror-bad.example/sample.onnx", bypass_proxy=True),
            DownloadCandidate("https://good.example/sample.onnx", bypass_proxy=False),
        ],
        dest=dest,
        label="测试模型",
        opener_fn=fake_open,
    )
    assert dest.read_bytes() == b"HELLO_WORLD"
    assert not part.exists()
    assert seen_calls[0][2] is True
    assert seen_calls[-1][1] == "bytes=6-"


def test_streaming_engine_emits_partials_and_punctuated_final():
    events: list[SubtitleEvent] = []
    rec = FakeRecognizer(
        [
            ("今天我们", False),
            ("今天我们学习", False),
            ("今天我们学习机器学习", True),
        ]
    )
    engine = StreamingASREngine(
        recognizer=rec,
        punctuator=FakePunctuator(),
        max_utterance_seconds=12.0,
        on_event=events.append,
    )
    engine.start()
    try:
        chunk = np.full(1600, 0.2, dtype=np.float32)  # 0.1s audio
        engine.push_audio(chunk)
        engine.push_audio(chunk)
        engine.push_audio(chunk)
        engine.flush()
    finally:
        engine.stop()

    partials = [e for e in events if not e.is_final]
    finals = [e for e in events if e.is_final]
    assert [e.text for e in partials] == ["今天我们", "今天我们学习"]
    assert len(finals) == 1
    assert finals[0].text == "今天我们学习机器学习。"
    assert rec.reset_count >= 1


def test_streaming_engine_splits_long_utterance_at_max_duration():
    events: list[SubtitleEvent] = []
    # Never signals endpoint, but sends 1.2s of audio with max_utterance_seconds=1.0
    rec = FakeRecognizer(
        [
            ("第一段", False),
            ("第一段很长的话", False),
            ("第一段很长的话继续说", False),
        ]
    )
    engine = StreamingASREngine(
        recognizer=rec,
        punctuator=FakePunctuator(),
        max_utterance_seconds=1.0,
        on_event=events.append,
    )
    engine.start()
    try:
        # Three 0.5s chunks = 1.5s > 1.0s
        half_sec = np.full(8000, 0.15, dtype=np.float32)
        engine.push_audio(half_sec)
        engine.push_audio(half_sec)
        engine.push_audio(half_sec)
        engine.flush()
    finally:
        engine.stop()

    finals = [e for e in events if e.is_final]
    assert len(finals) >= 1
    assert any("第一段很长的话。" == f.text for f in finals)


def test_streaming_engine_flushes_pending_partial_on_stop():
    events: list[SubtitleEvent] = []
    rec = FakeRecognizer([("还没停顿的最后一句", False)])
    engine = StreamingASREngine(
        recognizer=rec,
        punctuator=FakePunctuator(),
        max_utterance_seconds=12.0,
        on_event=events.append,
    )
    engine.start()
    engine.push_audio(np.full(1600, 0.2, dtype=np.float32))
    time.sleep(0.05)
    engine.stop()

    finals = [e for e in events if e.is_final]
    assert len(finals) == 1
    assert finals[0].text == "还没停顿的最后一句。"
