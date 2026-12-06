# V0.2 Flagship Upgrade Specification & Plan

**Date:** 2026-12-06  
**Target:** Upgrade `live-subtitles` into a flagship open-source Windows utility with V0.2 UX features and multi-language GitHub showcase (Chinese default).

---

## 1. Functional Upgrades

1. **Smart Multi-Source Model Downloader (`asr/model_manager.py`)**
   - Pull compact `int8` files directly from `hf-mirror.com` (`~227 MB` total vs `~750 MB` full archive), trying direct connection (`ProxyHandler({})`) first so local overseas proxies never break domestic CDN TLS, then system network, then official GitHub Releases `.tar.bz2` fallback.
   - Support HTTP `Range` resumable `.part` downloads across retries.

2. **Win32 Click-Through, Global Hotkeys & Clean Window Screenshot (`system/`)**
   - `win32_control.py`:
     - `set_window_click_through(hwnd: int, enabled: bool) -> bool` via `WS_EX_TRANSPARENT | WS_EX_LAYERED` (zero flicker).
     - `GlobalHotkeyManager`: Win32 `RegisterHotKey` message pump thread (`Alt+L` lock click-through, `Alt+P` screenshot to notes, `Alt+M` mute target app, `Alt+H` hide/show overlay), stopped cleanly via `PostThreadMessageW(..., WM_QUIT, ...)`.
   - `screenshot.py`:
     - Locate largest visible top-level window belonging to target app PIDs (`EnumWindows` + `DwmGetWindowAttribute` / `GetWindowRect`), falling back to full primary screen.
     - Temporarily hide overlay (`windowOpacity = 0.0`) during screen grab (~5 ms) so subtitles never occlude lecture slides.
   - `notes/writer.py`:
     - `append_screenshot(timestamp_str: str, image_rel_path: str, caption: str = "课堂截图") -> None` writes standard relative Markdown image syntax into `*_raw.md` and flushes immediately.

3. **Overlay Pure Mode & System Tray (`ui/` + `app.py`)**
   - Add `📸 截图` and `🔒 穿透` buttons on `SubtitleOverlayWindow`.
   - When click-through is locked, collapse the top toolbar into a minimal cinema-subtitle strip with a subtle `🔒 Alt+L 解锁穿透` badge.
   - Add `QSystemTrayIcon` (with dynamically rendered vector badge icon) and right-click menu so users can always unlock click-through, take screenshots, toggle mute, or quit from the Windows system tray.

4. **Open-Source Flagship Presentation & CI**
   - Add `LICENSE` (MIT), `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`, `SECURITY.md` to activate GitHub's top navigation tabs.
   - Add `.github/workflows/ci.yml` running `pytest` on `windows-latest` with Python 3.12.
   - Create custom vector feature cards (`docs/assets/hero-cards-zh.svg` and `docs/assets/hero-cards-en.svg`).
   - Make root `README.md` Simplified Chinese by default with top language switcher (`简体中文 | English | 日本語 | 한국어 | Español`) linking bidirectionally to `docs/i18n/README.{en,ja,ko,es}.md`.
