# Live Subtitles Implementation Plan

> **For agentic workers:** Execute task-by-task using TDD (write failing test → verify fail → implement → verify pass → commit & push to `origin main`). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows desktop floating subtitle and dual-Markdown note-taking app (`D:\live-subtitles`) that silently captures any target app's audio without virtual drivers, transcribes speech locally on CPU in real time, and generates `*_raw.md` and `*_summary.md`.

**Architecture:** Modular Python 3.12 (`uv`) desktop application under `src/live_subtitles/` separated into five focused subsystems: configuration (`config.py`), Windows audio discovery/muting/capture (`audio/`), local `sherpa-onnx` streaming ASR + VAD + punctuation (`asr/`), crash-safe raw Markdown writing + OpenAI-compatible chunked summarization (`notes/`), and a `PySide6` translucent always-on-top overlay + settings UI (`ui/` + `app.py`).

**Tech Stack:** Python 3.12 (`uv`), `proc-tap`, `pycaw`, `PyAudioWPatch`, `psutil`, `numpy`, `scipy`, `sherpa-onnx`, `PySide6-Essentials`, `openai`, `pytest`.

## Global Constraints

- Target OS: Windows 10 Build 20348+ / Windows 11 (verified host Build 26300).
- Hardware constraint: No discrete GPU required; CPU-only `int8` ONNX inference (`asr_threads` default 3).
- No virtual audio cable drivers required; primary capture uses Windows Process Loopback (`proctap.ProcessAudioCapture`) with `PyAudioWPatch` system loopback as fallback.
- Application-agnostic naming and UX: never hardcode or brand around a single app (e.g., DingTalk); support selecting any active audio-producing Windows process.
- Prebuilt wheels only; `models/`, `notes/`, `config.json`, `.venv/` remain gitignored.
- Incremental Git workflow: commit and push each completed, test-verified milestone to `origin main`.

---

## File Structure

- `pyproject.toml` — Project metadata, dependencies, pytest config, console/GUI script entry point.
- `src/live_subtitles/__init__.py` — Package version.
- `src/live_subtitles/config.py` — `AppConfig` dataclass, JSON persistence (`config.json`), path helpers.
- `src/live_subtitles/audio/__init__.py`
- `src/live_subtitles/audio/process_finder.py` — `AudioAppInfo`, enumerate active audio sessions via `pycaw` + `psutil`, per-app mute/unmute tracking & safe restore.
- `src/live_subtitles/audio/resampler.py` — `pcm_stereo_48k_to_mono_16k` (and arbitrary rate/channel conversion) + `compute_rms_level`.
- `src/live_subtitles/audio/capture.py` — `AudioCaptureSource` protocol, `ProcessLoopbackSource` (`proctap`), `SystemLoopbackSource` (`PyAudioWPatch`).
- `src/live_subtitles/asr/__init__.py`
- `src/live_subtitles/asr/model_manager.py` — Model registry (Silero VAD, Streaming Paraformer bilingual zh-en int8, CT-Transformer punctuation), availability check, resumable download & `.tar.bz2` extraction with progress callbacks.
- `src/live_subtitles/asr/engine.py` — `SubtitleEvent`, `StreamingASREngine` (queue-driven worker thread, VAD silence gate, Paraformer streaming decode, max-utterance splitting, punctuation restoration, partial/final callbacks).
- `src/live_subtitles/notes/__init__.py`
- `src/live_subtitles/notes/writer.py` — `RawTranscriptWriter` (sanitized filenames, header metadata, immediate flushed timestamped lines, session footer).
- `src/live_subtitles/notes/summarizer.py` — `TranscriptSummarizer` (line-preserving chunking, single/multi-chunk OpenAI-compatible summarization, summary file output without altering raw file).
- `src/live_subtitles/ui/__init__.py`
- `src/live_subtitles/ui/settings_dialog.py` — `SettingsDialog` (LLM API config, capture mode, ASR threads, font/opacity, notes dir, model download trigger, historical raw file summarizer).
- `src/live_subtitles/ui/subtitle_overlay.py` — `SubtitleOverlayWindow` (frameless translucent always-on-top window, audio meter, app dropdown, mute button, start/pause, finish & summarize, drag/resize, click-through lock).
- `src/live_subtitles/app.py` & `src/live_subtitles/__main__.py` — Wires controller, capture, ASR, writer, summarizer, and Qt UI with clean mute-restore shutdown.
- `tests/` — Unit and integration tests covering every non-GUI and headless-GUI component.

---

### Task 1: Project Skeleton & Configuration (`pyproject.toml`, `config.py`)

**Files:**
- Create: `pyproject.toml`
- Create: `src/live_subtitles/__init__.py`
- Create: `src/live_subtitles/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `AppConfig` dataclass, `load_config(path: Path) -> AppConfig`, `save_config(cfg: AppConfig, path: Path) -> None`, `DEFAULT_SUMMARY_PROMPT: str`.

- [ ] **Step 1:** Create `pyproject.toml` with `src/` layout, dependencies, and pytest `pythonpath = ["src"]`.
- [ ] **Step 2:** Write failing tests in `tests/test_config.py` verifying default values, JSON save/reload roundtrip, unknown-key resilience, and directory path resolution.
- [ ] **Step 3:** Run `.venv\Scripts\pytest tests/test_config.py -v` and confirm failure.
- [ ] **Step 4:** Implement `src/live_subtitles/__init__.py` and `src/live_subtitles/config.py`.
- [ ] **Step 5:** Run `.venv\Scripts\pytest tests/test_config.py -v` and confirm PASS.
- [ ] **Step 6:** Commit and push `docs/` + Task 1 to `origin main`.

---

### Task 2: Audio Resampler, Process Discovery, Per-App Mute & Capture (`audio/`)

**Files:**
- Create: `src/live_subtitles/audio/__init__.py`
- Create: `src/live_subtitles/audio/resampler.py`
- Create: `src/live_subtitles/audio/process_finder.py`
- Create: `src/live_subtitles/audio/capture.py`
- Test: `tests/test_audio.py`

**Interfaces:**
- Consumes: `AppConfig`
- Produces:
  - `to_mono_16k(pcm: np.ndarray, src_rate: int, channels: int) -> np.ndarray` (1D `float32`)
  - `compute_rms_level(samples: np.ndarray) -> float` (`0.0..1.0`)
  - `AudioAppInfo(pid: int, name: str, display_name: str, is_active: bool, is_muted: bool)`
  - `list_audio_apps() -> list[AudioAppInfo]`
  - `AppMuteController` with `mute(pid: int) -> bool`, `unmute(pid: int) -> bool`, `restore_all() -> None`
  - `ProcessLoopbackSource(pid: int, on_chunk: Callable[[np.ndarray, float], None])`
  - `SystemLoopbackSource(on_chunk: Callable[[np.ndarray, float], None])`

- [ ] **Step 1:** Write failing tests in `tests/test_audio.py` covering stereo 48kHz -> mono 16kHz resampling accuracy, int16/float32 input normalization, RMS level bounds, session deduplication/sorting, and mute controller restore-on-exit semantics (using mocks for Windows COM).
- [ ] **Step 2:** Run pytest and verify failure.
- [ ] **Step 3:** Implement `resampler.py`, `process_finder.py`, and `capture.py`.
- [ ] **Step 4:** Run pytest and verify PASS, plus run a host smoke check listing current Windows audio sessions.
- [ ] **Step 5:** Commit and push Task 2 to `origin main`.

---

### Task 3: Local Model Manager & Streaming ASR Engine (`asr/`)

**Files:**
- Create: `src/live_subtitles/asr/__init__.py`
- Create: `src/live_subtitles/asr/model_manager.py`
- Create: `src/live_subtitles/asr/engine.py`
- Test: `tests/test_asr.py`

**Interfaces:**
- Consumes: 16kHz mono `float32` chunks (`np.ndarray`)
- Produces:
  - `ModelPaths(vad_model: Path, encoder: Path, decoder: Path, tokens: Path, punct_model: Path | None)`
  - `ModelManager(models_dir: Path)` with `is_ready() -> bool`, `get_paths() -> ModelPaths`, `download_all(on_progress: Callable[[str, float], None] | None = None) -> ModelPaths`
  - `SubtitleEvent(text: str, is_final: bool, timestamp_str: str)`
  - `StreamingASREngine(recognizer, vad=None, punctuator=None, max_utterance_seconds=12.0, on_event=None)` with `start()`, `push_audio(samples: np.ndarray)`, `flush()`, `stop()`

- [ ] **Step 1:** Write failing tests in `tests/test_asr.py` covering model readiness check, partial emission while speaking, endpoint finalization with punctuation hook, forced split at `max_utterance_seconds`, silence skipping, and `flush()` at session stop using fake recognizer/VAD/punctuator doubles.
- [ ] **Step 2:** Run pytest and verify failure.
- [ ] **Step 3:** Implement `model_manager.py` (with verified k2-fsa `sherpa-onnx` GitHub release URLs and safe extraction) and `engine.py`.
- [ ] **Step 4:** Run pytest and verify PASS.
- [ ] **Step 5:** Commit and push Task 3 to `origin main`.

---

### Task 4: Crash-Safe Raw Transcript Writer & Chunked LLM Summarizer (`notes/`)

**Files:**
- Create: `src/live_subtitles/notes/__init__.py`
- Create: `src/live_subtitles/notes/writer.py`
- Create: `src/live_subtitles/notes/summarizer.py`
- Test: `tests/test_notes.py`

**Interfaces:**
- Consumes: `AppConfig`, `SubtitleEvent`
- Produces:
  - `RawTranscriptWriter(notes_dir: Path, title: str, source_name: str)` with `.raw_path: Path`, `.append(timestamp_str: str, text: str) -> None`, `.close() -> Path`
  - `split_transcript_chunks(text: str, max_chars: int = 18000) -> list[str]`
  - `TranscriptSummarizer(api_key: str, base_url: str, model: str, system_prompt: str)` with `summarize_file(raw_path: Path) -> Path`

- [ ] **Step 1:** Write failing tests in `tests/test_notes.py` covering filename sanitization (Chinese/ASCII/illegal Windows chars), immediate disk flush per line, footer on close, line-boundary chunking, single-chunk and multi-chunk summarization with mocked OpenAI client, and missing-key error handling.
- [ ] **Step 2:** Run pytest and verify failure.
- [ ] **Step 3:** Implement `writer.py` and `summarizer.py`.
- [ ] **Step 4:** Run pytest and verify PASS.
- [ ] **Step 5:** Commit and push Task 4 to `origin main`.

---

### Task 5: PySide6 Floating Subtitle Overlay, Settings Dialog & App Wiring (`ui/`, `app.py`, `__main__.py`)

**Files:**
- Create: `src/live_subtitles/ui/__init__.py`
- Create: `src/live_subtitles/ui/settings_dialog.py`
- Create: `src/live_subtitles/ui/subtitle_overlay.py`
- Create: `src/live_subtitles/app.py`
- Create: `src/live_subtitles/__main__.py`
- Create: `run.bat` (convenient double-click launcher for Windows)
- Modify: `README.md` (usage, quickstart, API setup)
- Test: `tests/test_ui_smoke.py`

**Interfaces:**
- Consumes: `AppConfig`, `audio/`, `asr/`, `notes/`
- Produces: `LiveSubtitlesApp` / `python -m live_subtitles` launchable GUI application.

- [ ] **Step 1:** Write `tests/test_ui_smoke.py` testing offscreen Qt instantiation of `SubtitleOverlayWindow` and `SettingsDialog`, updating partial/final subtitle text, audio meter updates, and config roundtrip from dialog.
- [ ] **Step 2:** Implement `settings_dialog.py`, `subtitle_overlay.py`, `app.py`, `__main__.py`, and `run.bat`.
- [ ] **Step 3:** Run full test suite `.venv\Scripts\pytest -v` and confirm all tests PASS.
- [ ] **Step 4:** Update `README.md` with clear installation, model download, silent capture, and API summarization instructions.
- [ ] **Step 5:** Commit and push Task 5 to `origin main`.

---

### Task 6: Live Host End-to-End Verification

- [ ] **Step 1:** Run full `pytest -v` suite.
- [ ] **Step 2:** Verify `ModelManager` downloads real `silero_vad.onnx`, `sherpa-onnx-streaming-paraformer-bilingual-zh-en` (`int8`), and punctuation model cleanly into `D:\live-subtitles\models\`.
- [ ] **Step 3:** Run an end-to-end offline WAV smoke test using Paraformer's bundled `test_wavs/0.wav` through `StreamingASREngine` -> `RawTranscriptWriter` to verify real Chinese/English recognition, punctuation restoration, CPU speed (RTF), and Markdown generation.
- [ ] **Step 4:** Verify `list_audio_apps()` and live `SubtitleOverlayWindow` launch cleanly on Windows Build 26300.
