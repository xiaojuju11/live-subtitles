from datetime import datetime
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget
import pytest

from live_subtitles.notes.writer import RawTranscriptWriter
from live_subtitles.system.screenshot import capture_clean_screenshot, expand_related_pids
from live_subtitles.system.win32_control import GlobalHotkeyManager, MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, parse_hotkey


_QAPP: QApplication | None = None


def _get_qapp() -> QApplication:
    global _QAPP
    app = QApplication.instance()
    if app is None:
        _QAPP = QApplication([])
        return _QAPP
    _QAPP = app
    return app


def test_parse_hotkey_combinations():
    mods, vk = parse_hotkey("Alt+L")
    assert mods == (MOD_ALT | MOD_NOREPEAT)
    assert vk == ord("L")

    mods2, vk2 = parse_hotkey("Ctrl+Alt+P")
    assert mods2 == (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT)
    assert vk2 == ord("P")

    with pytest.raises(ValueError):
        parse_hotkey("InvalidKeyCombo")


def test_global_hotkey_manager_lifecycle():
    mgr = GlobalHotkeyManager()
    # Use obscure combo unlikely to collide on host
    mgr.start({"Ctrl+Alt+Shift+F12": lambda: None})
    assert mgr.is_running is True
    mgr.stop()
    assert mgr.is_running is False


def test_expand_related_pids_includes_current_process():
    my_pid = os.getpid()
    expanded = expand_related_pids([my_pid])
    assert my_pid in expanded


def test_capture_clean_screenshot_restores_overlay_and_writes_markdown(tmp_path: Path):
    _get_qapp()
    overlay = QWidget()
    overlay.setWindowOpacity(0.85)

    assets_dir = tmp_path / "2026-12-06" / "assets"
    shot_path = capture_clean_screenshot(
        dest_dir=assets_dir,
        target_pids=[],
        overlay_widget=overlay,
        timestamp=datetime(2026, 12, 6, 20, 5, 9),
    )
    assert shot_path.is_file()
    assert shot_path.name == "shot_200509.png"
    assert shot_path.stat().st_size > 0
    # Overlay opacity must be restored after capture
    assert abs(overlay.windowOpacity() - 0.85) < 0.02
    overlay.close()

    writer = RawTranscriptWriter(
        notes_dir=tmp_path,
        title="计算机视觉",
        source_name="player.exe",
        started_at=datetime(2026, 12, 6, 20, 0, 0),
    )
    rel = shot_path.relative_to(writer.raw_path.parent).as_posix()
    writer.append_screenshot("20:05:09", rel)
    writer.close()

    md = writer.raw_path.read_text(encoding="utf-8")
    assert "![课堂截图 20:05:09](assets/shot_200509.png)" in md
