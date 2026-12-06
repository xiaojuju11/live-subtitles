from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import threading
from typing import Callable

logger = logging.getLogger(__name__)

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MODIFIER_MAP = {
    "ALT": MOD_ALT,
    "CTRL": MOD_CONTROL,
    "CONTROL": MOD_CONTROL,
    "SHIFT": MOD_SHIFT,
    "WIN": MOD_WIN,
    "SUPER": MOD_WIN,
}

_FKEY_MAP = {f"F{i}": 0x70 + (i - 1) for i in range(1, 13)}


def parse_hotkey(spec: str) -> tuple[int, int]:
    """Parse a human-readable hotkey like 'Alt+L' or 'Ctrl+Alt+P' into (modifiers, vk)."""
    parts = [p.strip().upper() for p in (spec or "").split("+") if p.strip()]
    if len(parts) < 2:
        raise ValueError(f"Hotkey must include modifier and key: {spec!r}")

    mods = MOD_NOREPEAT
    for mod_part in parts[:-1]:
        if mod_part not in _MODIFIER_MAP:
            raise ValueError(f"Unsupported modifier {mod_part!r} in {spec!r}")
        mods |= _MODIFIER_MAP[mod_part]

    key = parts[-1]
    if len(key) == 1 and ("A" <= key <= "Z" or "0" <= key <= "9"):
        vk = ord(key)
    elif key in _FKEY_MAP:
        vk = _FKEY_MAP[key]
    else:
        raise ValueError(f"Unsupported key {key!r} in {spec!r}")

    return mods, vk


def set_window_click_through(hwnd: int, enabled: bool) -> bool:
    """Toggle flicker-free mouse click-through on a Win32 window handle."""
    if os.name != "nt" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_ssize_t,
        ]
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t

        style = user32.GetWindowLongPtrW(wintypes.HWND(int(hwnd)), GWL_EXSTYLE)
        if enabled:
            new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            new_style = style & ~WS_EX_TRANSPARENT
        user32.SetWindowLongPtrW(wintypes.HWND(int(hwnd)), GWL_EXSTYLE, new_style)
        return True
    except Exception:
        logger.exception("Failed to set window click-through")
        return False


class GlobalHotkeyManager:
    """Native Win32 global hotkey listener running on a lightweight message-pump thread."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._running = False
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def start(self, bindings: dict[str, Callable[[], None]]) -> None:
        if os.name != "nt":
            return
        with self._lock:
            if self.is_running:
                self.stop()
            parsed: list[tuple[int, int, int, Callable[[], None], str]] = []
            for idx, (spec, cb) in enumerate(bindings.items(), start=1):
                mods, vk = parse_hotkey(spec)
                parsed.append((idx, mods, vk, cb, spec))

            ready = threading.Event()
            self._running = True
            self._thread = threading.Thread(
                target=self._pump_loop, args=(parsed, ready), daemon=True
            )
            self._thread.start()
            ready.wait(timeout=2.0)

    def _pump_loop(
        self,
        parsed: list[tuple[int, int, int, Callable[[], None], str]],
        ready: threading.Event,
    ) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())

        callbacks: dict[int, Callable[[], None]] = {}
        registered_ids: list[int] = []
        for hk_id, mods, vk, cb, spec in parsed:
            if user32.RegisterHotKey(None, hk_id, mods, vk):
                registered_ids.append(hk_id)
                callbacks[hk_id] = cb
            else:
                logger.warning("Could not register global hotkey %s (may be in use)", spec)

        ready.set()
        msg = wintypes.MSG()
        try:
            while self._running:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY:
                    cb = callbacks.get(int(msg.wParam))
                    if cb is not None:
                        try:
                            cb()
                        except Exception:
                            logger.exception("Error executing hotkey callback")
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            for hk_id in registered_ids:
                try:
                    user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass
            self._running = False

    def stop(self) -> None:
        with self._lock:
            self._running = False
            tid = self._thread_id
            thread = self._thread
            self._thread_id = None
            self._thread = None

        if os.name == "nt" and tid is not None:
            try:
                ctypes.windll.user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                pass
        if thread is not None:
            thread.join(timeout=2.0)
