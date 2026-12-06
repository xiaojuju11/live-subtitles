<h1 align="center">Live Subtitles</h1>

<p align="center">
  <img src="https://img.shields.io/badge/release-v0.2.0-f59e0b?style=flat-square" alt="Release" />
  <a href="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml"><img src="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb?style=flat-square" alt="License" /></a>
  <a href="https://github.com/xiaojuju11/live-subtitles/stargazers"><img src="https://img.shields.io/github/stars/xiaojuju11/live-subtitles?style=flat-square&color=0ea5e9" alt="Stars" /></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078d4?style=flat-square" alt="Windows" />
  <img src="https://img.shields.io/badge/python-3.12-3776ab?style=flat-square" alt="Python 3.12" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/GPU-0%20required%20(CPU--only)-16a34a?style=flat-square" alt="CPU Only" />
  <img src="https://img.shields.io/badge/audio-driver--free%20process%20loopback-8b5cf6?style=flat-square" alt="Process Loopback" />
  <img src="https://img.shields.io/badge/offline%20ASR-~227MB%20int8-d97706?style=flat-square" alt="Offline Model" />
  <img src="https://img.shields.io/badge/overlay-flicker--free%20click--through-0d9488?style=flat-square" alt="Click Through" />
  <img src="https://img.shields.io/badge/export-clean%20slides%20%2B%20dual%20Markdown-ea580c?style=flat-square" alt="Dual Markdown" />
</p>

<p align="center">
  <a href="../../README.md">简体中文</a> |
  <strong>English</strong> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.ko.md">한국어</a> |
  <a href="README.es.md">Español</a>
</p>

<p align="center">
  Watch any lecture, meeting, or video completely silently without headphones — real-time CPU subtitles, clean slide snapshots, and dual Markdown notes.
</p>

<p align="center">
  <img src="../assets/hero-cards-en.svg" width="96%" alt="Live Subtitles Highlights" />
</p>

---

## Key Features

- **Silent Per-App Audio Capture (Zero Virtual Drivers):** Uses Windows native `Process Loopback` + `ISimpleAudioVolume` to mute *only* the target video/meeting app while still capturing its crisp upstream PCM stream. Other desktop sounds remain unaffected.
- **100% Free Offline CPU Streaming ASR:** Powered by `sherpa-onnx` (`Streaming Paraformer bilingual zh-en int8` + `Silero VAD` + `CT-Transformer` punctuation). Runs effortlessly on thin-and-light laptops (`~0.06x RTF`) with zero GPU.
- **Flicker-Free Click-Through Overlay (`Alt+L`):** Collapses the toolbar into a clean cinema subtitle strip where mouse clicks pass directly through to underlying apps, backed by a Windows system tray icon.
- **Zero-Occlusion Slide Snapshots (`Alt+P`):** Momentarily hides the subtitle bar (~5 ms), captures the target video window, saves the PNG to `assets/`, and embeds it at the exact timestamp inside `*_raw.md`.
- **Dual Markdown Output:** Crash-safe real-time raw transcript (`*_raw.md`) + structured AI study summary (`*_summary.md`) via any OpenAI-compatible API (DeepSeek, Qwen, OpenAI, etc.).

---

## Global Hotkeys

| Hotkey | Action |
| :--- | :--- |
| **`Alt + L`** | Toggle flicker-free mouse click-through & pure cinema subtitle mode |
| **`Alt + P`** | Capture a clean window screenshot (without subtitle occlusion) into `*_raw.md` |
| **`Alt + M`** | Mute / unmute only the selected target application |
| **`Alt + H`** | Show / hide the floating subtitle bar |

---

## Quick Start

### Option A: Portable Release (No Python Required)
Download `LiveSubtitles-Windows-x64.zip` from [GitHub Releases](https://github.com/xiaojuju11/live-subtitles/releases), extract, and run `LiveSubtitles.exe` (requires Windows 10 Build 20348+ or Windows 11).

### Option B: From Source (`uv` + Python 3.12)

```powershell
git clone https://github.com/xiaojuju11/live-subtitles.git
cd live-subtitles
uv venv --python 3.12
uv pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m live_subtitles
```

---

## License

Released under the [MIT License](../../LICENSE).
