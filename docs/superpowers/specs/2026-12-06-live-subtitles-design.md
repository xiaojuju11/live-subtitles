# Live Subtitles Design Specification

**Date:** 2026-12-06  
**Project Directory:** `D:\live-subtitles`  
**Repository:** `https://github.com/xiaojuju11/live-subtitles.git` (`main`)

---

## 1. Goal & Scope

Build a lightweight, general-purpose Windows desktop utility that lets users watch online courses, meetings, or local videos **completely silently (without speakers or headphones)** while viewing **real-time floating subtitles** on screen, automatically saving:

1. A timestamped raw transcript (`*_raw.md`) flushed continuously during playback.
2. A structured AI summary (`*_summary.md`) generated on demand or at session end.

While motivated by live courses in desktop clients (such as DingTalk), the tool must remain **application-agnostic**: any audio-producing Windows application (browsers, video players, meeting clients, etc.) can be selected, muted independently, captured, and transcribed.

---

## 2. Target Environment & Constraints

- **Operating System:** Windows 10 Build 20348+ / Windows 11 (verified host: Windows Build 26300).
- **Hardware Target:** Thin-and-light laptop without discrete GPU (verified host: Intel Core Ultra 7 155H, 31.6 GB RAM).
- **Runtime:** Python 3.12 inside a `uv`-managed `.venv` (avoiding Python 3.14 wheel gaps while keeping global system Python untouched).
- **Build Policy:** Prebuilt binary wheels only; no local C++/Rust compiler or virtual audio driver installation required.
- **Cost Model:**
  - Speech recognition (ASR) + VAD + punctuation run **100% locally on CPU for free** via `sherpa-onnx`.
  - Post-class summarization uses an optional user-configured OpenAI-compatible LLM API (e.g., DeepSeek, Qwen), costing only a few cents per hour-long lecture.

---

## 3. High-Level Architecture

```text
[Selected Windows App Audio Stream]
   │  Windows Process Loopback (proc-tap / process-audio-capture)
   │  + Per-app mute via pycaw (ISimpleAudioVolume)
   ▼
[Audio Pre-processing]
   │  48kHz stereo → 16kHz mono float32 (scipy.signal.resample_poly)
   │  + RMS level metering + Silero VAD speech gating
   ▼
[Streaming ASR Engine (sherpa-onnx, CPU int8)]
   │  Streaming Paraformer bilingual (zh-en) → live PartialSubtitle
   │  Endpoint / max-duration split + CT-Transformer punctuation → FinalSubtitle
   ├──────────────────────────────────┐
   ▼                                  ▼
[PySide6 Floating Subtitle Window]   [Markdown Pipeline]
 · Always-on-top translucent bar      · Real-time append & flush → *_raw.md
 · Live audio level bar               · End-of-session LLM summary → *_summary.md
 · App selector, Mute toggle, Settings
```

---

## 4. Module Breakdown (`src/live_subtitles/`)

### 4.1 `config.py`
- Manages `config.json` (gitignored) with dataclass defaults:
  - `notes_dir`: default `./notes`
  - `models_dir`: default `./models`
  - `asr_threads`: default `3` (optimal CPU efficiency on thin-and-light laptops without thermal throttling)
  - `max_utterance_seconds`: default `12.0`
  - `capture_mode`: `"process"` (primary) or `"system"` (WASAPI fallback)
  - `last_target_app`: remembers last selected executable name (e.g., `DingTalk.exe`, `chrome.exe`)
  - `auto_mute_target`: default `True`
  - `overlay_opacity`: default `0.78`, `font_size`: default `20`
  - `llm_base_url`, `llm_api_key`, `llm_model`, `summary_prompt`

### 4.2 `audio/process_finder.py`
- Lists active Windows audio sessions using `pycaw` (`AudioUtilities.GetAllSessions()`) enriched with `psutil` process metadata (`pid`, `name`, `exe`, active playback state, current mute flag).
- Groups or resolves child audio processes cleanly so multi-process desktop apps (Chromium/Electron-based video/meeting clients) are easy to select.
- Provides `set_process_mute(pid_or_name, muted: bool)` via `ISimpleAudioVolume.SetMute(...)`, and tracks any sessions muted by our app so original mute state is restored safely on pause/stop/exit.

### 4.3 `audio/capture.py`
- Defines a uniform `AudioSource` interface yielding 16 kHz mono `float32` chunks and RMS level updates.
- **`ProcessLoopbackSource` (primary):** Captures the selected process tree using Windows `VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK` (`process-audio-capture` or `proc-tap`), converting arbitrary native device rates/channels (typically 48 kHz 2ch) into 16 kHz mono `float32` via `scipy.signal.resample_poly`.
- **`SystemLoopbackSource` (fallback):** Captures default WASAPI speaker loopback via `PyAudioWPatch` when `"system"` mode is selected.
- Handles silence gaps cleanly (when a paused video stops sending WASAPI packets, emits zero frames or idle heartbeats without blocking the worker thread).

### 4.4 `asr/model_manager.py`
- Checks `models/` for required local models:
  1. `silero_vad.onnx`
  2. `sherpa-onnx-streaming-paraformer-bilingual-zh-en` (`int8` quantized encoder/decoder + `tokens.txt`)
  3. `sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-onnx` (optional/default punctuation restoration)
- Provides a thread-safe downloader with progress reporting and clean retry/extraction so the user can download models inside the app with one click on first launch.

### 4.5 `asr/engine.py`
- Runs on a dedicated worker thread reading from an audio queue:
  - Updates RMS level indicator (~10–15 Hz) so the user can verify capture is live even when audio is muted.
  - Uses `Silero VAD` to skip long silence periods (saving CPU and battery).
  - Feeds active speech into `sherpa_onnx.OnlineRecognizer.from_paraformer(...)`:
    - Emits `partial_text(str)` roughly every 150 ms while speech continues so words appear immediately as spoken.
    - On endpoint detection or when an active segment reaches `max_utterance_seconds`, finalizes the segment, restores punctuation via `OfflinePunctuation`, resets the recognizer stream, and emits `final_segment(timestamp, text)`.

### 4.6 `notes/writer.py`
- Manages per-session raw Markdown creation under `<notes_dir>/YYYY-MM-DD/HHMM_<safe_title>_raw.md`.
- Writes a clean metadata header (title, start time, capture source).
- Appends each finalized segment as `- **[HH:MM:SS]** <text>\n` and immediately calls `flush()` so transcripts survive crashes or abrupt exits.
- Exposes `close()` to append session end time and total duration.

### 4.7 `notes/summarizer.py`
- Reads a raw transcript `.md` file and generates `<same_prefix>_summary.md` via `openai.OpenAI(base_url=..., api_key=...)`.
- Splits overly long transcripts by line boundaries into manageable chunks (~18,000 chars each), summarizes each chunk if multi-chunk, and synthesizes a unified Markdown summary containing:
  - 课程/视频主题概述
  - 核心知识结构大纲
  - 关键概念、公式、结论与案例摘录
  - 重点时间线索引（引用原始时间戳 `[HH:MM:SS]`）
  - 待复习与行动项
- Never overwrites or modifies `*_raw.md`. Supports re-summarizing any historical `*_raw.md` file.

### 4.8 `ui/subtitle_overlay.py` & `ui/settings_dialog.py`
- **Floating Subtitle Overlay (`PySide6`):**
  - Frameless, always-on-top (`Qt.WindowStaysOnTopHint`), translucent dark background, crisp white/warm-yellow subtitles.
  - Displays the most recent 2–3 finalized lines plus the active live partial line at the bottom.
  - Compact top/hover control strip:
    - Live audio meter bar
    - App selector dropdown + Refresh button
    - `Mute App` toggle button
    - Optional session title input
    - `Start / Pause`, `End & Summarize`, `Open Notes`, `Settings`, `Lock/Click-through` buttons
  - Drag anywhere on header/body to reposition; corner grip to resize.
- **Settings Dialog:**
  - OpenAI-compatible API settings (`Base URL`, `API Key`, `Model Name`), test connection button, custom summary prompt editor.
  - Capture mode (`Process Loopback` vs `System Loopback`), ASR thread count, font size, overlay opacity, notes directory picker.
  - Model status & one-click model download button, plus "Summarize existing raw file..." utility button.

---

## 5. Error Handling & Edge Cases

1. **Multi-process apps (e.g., Chromium/Electron clients):** `ProcessLoopback` captures the target **process tree** (`IncludeTargetProcessTree`), and session enumeration surfaces the exact active audio-producing PID so audio is not missed if a helper subprocess renders it.
2. **Audio mute safety:** Target app mute state is tracked and automatically restored when stopping capture or closing the application (including abnormal window close events).
3. **Missing LLM API key:** App works completely offline for live subtitles and `*_raw.md` recording; clicking summarize without an API key prompts the user to open Settings without interrupting or losing the raw transcript.
4. **Long lectures:** Transcript chunking avoids hitting model context limits during summarization.
5. **No audio detected warning:** If the user forgets to unpause the video or selects a silent process, the audio meter remains flat and subtle status text indicates "Waiting for audio from `<app>`".

---

## 6. Verification Plan

- **Unit & Integration Tests (`pytest`):**
  - Config load/save & defaults
  - Audio resampling (`48kHz stereo -> 16kHz mono`) & RMS calculation
  - ASR stream segmentation, timeout splitting, punctuation hook, and VAD gating with mocked recognizer
  - Raw Markdown incremental writer (header, timestamp formatting, flush safety, safe filenames)
  - Summarizer chunking, prompt formatting, multi-chunk merge, and error recovery with mocked OpenAI client
- **Host Live Verification (Windows Build 26300):**
  - Verify `uv` Python 3.12 `.venv` installation of all wheels (`sherpa-onnx`, `PySide6-Essentials`, `proc-tap` / `process-audio-capture`, `pycaw`, `PyAudioWPatch`).
  - Download real `sherpa-onnx` models (`silero_vad`, `streaming-paraformer-bilingual-zh-en`, punctuation model) and verify CPU real-time factor (RTF) and memory usage on host.
  - Verify live Process Loopback + `pycaw` per-app mute against an active Windows audio-playing process: confirm speakers produce no sound for that process while captured PCM frames have non-zero RMS and produce live subtitles.
