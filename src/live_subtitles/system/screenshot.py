from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime
import os
from pathlib import Path
from typing import Iterable

import psutil
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

DWMWA_EXTENDED_FRAME_BOUNDS = 9


def expand_related_pids(pids: Iterable[int]) -> set[int]:
    """Expand target PIDs to include parent/root and same-name sibling processes."""
    seed = {int(p) for p in pids if int(p) > 0}
    if not seed:
        return set()

    expanded = set(seed)
    target_names: set[str] = set()
    for pid in list(seed):
        try:
            proc = psutil.Process(pid)
            target_names.add(proc.name().lower())
            for parent in proc.parents():
                if parent.name().lower() == proc.name().lower():
                    expanded.add(parent.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if target_names:
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname in target_names:
                    expanded.add(int(proc.info["pid"]))
            except (psutil.NoSuchProcess, psutil.AccessDenied, TypeError, ValueError):
                continue

    return expanded


def find_main_window_rect(pids: Iterable[int]) -> tuple[int, int, int, int] | None:
    """Find (x, y, width, height) of the largest visible window belonging to target PIDs."""
    if os.name != "nt":
        return None
    related = expand_related_pids(pids)
    if not related:
        return None

    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi

    candidates: list[tuple[int, tuple[int, int, int, int]]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        proc_id = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
        if int(proc_id.value) not in related:
            return True

        rect = wintypes.RECT()
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd,
            DWMWA_EXTENDED_FRAME_BOUNDS,
            ctypes.byref(rect),
            ctypes.sizeof(rect),
        )
        if hr != 0:
            user32.GetWindowRect(hwnd, ctypes.byref(rect))

        w = int(rect.right - rect.left)
        h = int(rect.bottom - rect.top)
        if w >= 240 and h >= 160:
            candidates.append((w * h, (int(rect.left), int(rect.top), w, h)))
        return True

    user32.EnumWindows(_enum_cb, 0)
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def capture_clean_screenshot(
    dest_dir: Path,
    target_pids: Iterable[int] = (),
    overlay_widget: QWidget | None = None,
    timestamp: datetime | None = None,
) -> Path:
    """Capture target app window (or primary screen) while momentarily hiding subtitle overlay."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    now = timestamp or datetime.now()
    stem = f"shot_{now.strftime('%H%M%S')}"
    dest_path = dest_dir / f"{stem}.png"
    suffix = 2
    while dest_path.exists():
        dest_path = dest_dir / f"{stem}_{suffix}.png"
        suffix += 1

    prev_opacity: float | None = None
    if overlay_widget is not None:
        prev_opacity = overlay_widget.windowOpacity()
        overlay_widget.setWindowOpacity(0.0)
        QApplication.processEvents()

    try:
        screen = QApplication.primaryScreen()
        rect = find_main_window_rect(target_pids)
        pixmap: QPixmap | None = None
        if screen is not None:
            if rect is not None:
                x, y, w, h = rect
                pixmap = screen.grabWindow(0, x, y, w, h)
            else:
                pixmap = screen.grabWindow(0)

        if pixmap is None or pixmap.isNull():
            pixmap = QPixmap(800, 450)
            pixmap.fill(QColor(15, 23, 42))

        pixmap.save(str(dest_path), "PNG")
    finally:
        if overlay_widget is not None and prev_opacity is not None:
            overlay_widget.setWindowOpacity(prev_opacity)
            QApplication.processEvents()

    return dest_path
