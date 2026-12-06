import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from live_subtitles.audio.process_finder import AudioAppInfo
from live_subtitles.config import AppConfig
from live_subtitles.ui.settings_dialog import SettingsDialog
from live_subtitles.ui.subtitle_overlay import SubtitleOverlayWindow


_QAPP: QApplication | None = None


def _get_qapp() -> QApplication:
    global _QAPP
    app = QApplication.instance()
    if app is None:
        _QAPP = QApplication([])
        return _QAPP
    _QAPP = app
    return app


def test_subtitle_overlay_displays_partial_and_final_lines():
    _get_qapp()
    cfg = AppConfig(font_size=22, overlay_opacity=0.8)
    win = SubtitleOverlayWindow(config=cfg)
    try:
        win.set_audio_apps(
            [
                AudioAppInfo(
                    pid=1234,
                    name="player.exe",
                    display_name="player (PID 1234) [正在播放]",
                    is_active=True,
                    is_muted=False,
                    session_pids=(1234,),
                )
            ]
        )
        assert win.selected_app() is not None
        assert win.selected_app().pid == 1234

        win.update_audio_level(0.45)
        win.on_subtitle_text("正在说的半句话", is_final=False)
        assert "正在说的半句话" in win.current_display_text()

        win.on_subtitle_text("第一句定稿内容。", is_final=True)
        win.on_subtitle_text("第二句正在讲", is_final=False)
        displayed = win.current_display_text()
        assert "第一句定稿内容。" in displayed
        assert "第二句正在讲" in displayed
    finally:
        win.close()


def test_settings_dialog_updates_config():
    _get_qapp()
    cfg = AppConfig(font_size=20, asr_threads=3, llm_model="deepseek-chat")
    dlg = SettingsDialog(config=cfg, models_ready=False)
    try:
        dlg.font_size_spin.setValue(26)
        dlg.threads_spin.setValue(4)
        dlg.model_edit.setText("qwen-plus")
        updated = dlg.build_updated_config()
        assert updated.font_size == 26
        assert updated.asr_threads == 4
        assert updated.llm_model == "qwen-plus"
    finally:
        dlg.close()
