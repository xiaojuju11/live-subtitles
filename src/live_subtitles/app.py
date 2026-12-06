from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import logging
import os
from pathlib import Path
import sys
import threading
import time

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from live_subtitles.asr.engine import (
    StreamingASREngine,
    SubtitleEvent,
    create_sherpa_engine,
)
from live_subtitles.asr.model_manager import ModelManager
from live_subtitles.audio.capture import (
    AudioCaptureSource,
    ProcessLoopbackSource,
    SystemLoopbackSource,
)
from live_subtitles.audio.process_finder import AppMuteController, list_audio_apps
from live_subtitles.config import AppConfig, load_config, save_config
from live_subtitles.notes.summarizer import TranscriptSummarizer
from live_subtitles.notes.writer import RawTranscriptWriter
from live_subtitles.system.screenshot import capture_clean_screenshot
from live_subtitles.system.win32_control import GlobalHotkeyManager
from live_subtitles.ui.settings_dialog import SettingsDialog
from live_subtitles.ui.subtitle_overlay import SubtitleOverlayWindow

logger = logging.getLogger(__name__)


def resolve_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "pyproject.toml").is_file():
        return candidate
    return Path.cwd()


def _create_tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(15, 23, 42))
    p.setPen(QColor(56, 189, 248))
    p.drawRoundedRect(4, 8, 56, 48, 12, 12)
    p.setPen(QColor(250, 204, 21))
    f = QFont("Segoe UI", 22, QFont.Bold)
    p.setFont(f)
    p.drawText(pix.rect(), Qt.AlignCenter, "CC")
    p.end()
    return QIcon(pix)


class _UiSignalBridge(QObject):
    subtitle_received = Signal(str, bool, str)
    level_updated = Signal(float)
    download_progress = Signal(str, float)
    download_finished = Signal(bool, str)
    summary_finished = Signal(bool, str)
    hotkey_triggered = Signal(str)


class LiveSubtitlesController:
    """Main application controller wiring UI, hotkeys, tray, audio capture, ASR, and Markdown."""

    def __init__(
        self, base_dir: Path | None = None, enable_hotkeys: bool = True
    ) -> None:
        self.base_dir = base_dir or resolve_base_dir()
        self.config_path = self.base_dir / "config.json"
        self.config: AppConfig = load_config(self.config_path)

        self._bridge = _UiSignalBridge()
        self._mute_ctrl = AppMuteController()
        self._hotkeys = GlobalHotkeyManager()
        self._enable_hotkeys_override = enable_hotkeys

        self._capture: AudioCaptureSource | None = None
        self._asr_engine: StreamingASREngine | None = None
        self._writer: RawTranscriptWriter | None = None
        self._last_raw_path: Path | None = None
        self._last_level_emit = 0.0
        self._downloading = False
        self._summarizing = False
        self._active_settings_dlg: SettingsDialog | None = None
        self._tray: QSystemTrayIcon | None = None
        self._lock_action: QAction | None = None

        self.window = SubtitleOverlayWindow(self.config)
        self._position_bottom_center()
        self._connect_signals()
        self._setup_tray()
        self._apply_hotkeys()
        self.refresh_apps()
        self._update_ready_status()

    def _position_bottom_center(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = avail.x() + (avail.width() - self.window.width()) // 2
        y = avail.y() + avail.height() - self.window.height() - 36
        self.window.move(max(0, x), max(0, y))

    def _model_manager(self) -> ModelManager:
        return ModelManager(self.config.resolve_models_dir(self.base_dir))

    def _notes_dir(self) -> Path:
        d = self.config.resolve_notes_dir(self.base_dir)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _connect_signals(self) -> None:
        self.window.refresh_apps_requested.connect(self.refresh_apps)
        self.window.mute_toggled.connect(self._on_mute_toggled)
        self.window.screenshot_requested.connect(self.take_screenshot_to_notes)
        self.window.lock_toggled.connect(self._on_lock_state_changed)
        self.window.start_requested.connect(self.start_capture)
        self.window.stop_requested.connect(self.pause_capture)
        self.window.finish_and_summarize_requested.connect(self.finish_and_summarize)
        self.window.open_notes_requested.connect(self.open_notes_folder)
        self.window.settings_requested.connect(self.open_settings)

        self._bridge.subtitle_received.connect(self._handle_subtitle_on_ui)
        self._bridge.level_updated.connect(self.window.update_audio_level)
        self._bridge.download_progress.connect(self._on_download_progress_ui)
        self._bridge.download_finished.connect(self._on_download_finished_ui)
        self._bridge.summary_finished.connect(self._on_summary_finished_ui)
        self._bridge.hotkey_triggered.connect(self._handle_hotkey_action)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(_create_tray_icon(), self.window)
        tray.setToolTip("Live Subtitles - 静默实时字幕与课堂笔记")
        menu = QMenu()

        self._lock_action = menu.addAction(
            f"🔒 锁定鼠标穿透 ({self.config.hotkey_lock})"
        )
        self._lock_action.triggered.connect(self.toggle_lock_click_through)

        shot_action = menu.addAction(
            f"📸 截图嵌入笔记 ({self.config.hotkey_screenshot})"
        )
        shot_action.triggered.connect(self.take_screenshot_to_notes)

        mute_action = menu.addAction(
            f"🔇 静音/恢复目标软件 ({self.config.hotkey_mute})"
        )
        mute_action.triggered.connect(self.toggle_mute_shortcut)

        vis_action = menu.addAction(
            f"👁️ 显示/隐藏悬浮窗 ({self.config.hotkey_visibility})"
        )
        vis_action.triggered.connect(self.toggle_visibility)

        menu.addSeparator()
        sum_action = menu.addAction("⏹️ 结束并生成总结")
        sum_action.triggered.connect(self.finish_and_summarize)

        notes_action = menu.addAction("📂 打开笔记文件夹")
        notes_action.triggered.connect(self.open_notes_folder)

        settings_action = menu.addAction("⚙️ 设置")
        settings_action.triggered.connect(self.open_settings)

        menu.addSeparator()
        quit_action = menu.addAction("❌ 退出程序")
        quit_action.triggered.connect(QApplication.quit)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            if self.window.is_locked:
                self.window.set_locked_click_through(False)
            self.window.showNormal()
            self.window.raise_()

    def _apply_hotkeys(self) -> None:
        self._hotkeys.stop()
        if not (self._enable_hotkeys_override and self.config.enable_global_hotkeys):
            return
        bindings = {
            self.config.hotkey_lock: lambda: self._bridge.hotkey_triggered.emit("lock"),
            self.config.hotkey_screenshot: lambda: self._bridge.hotkey_triggered.emit(
                "screenshot"
            ),
            self.config.hotkey_mute: lambda: self._bridge.hotkey_triggered.emit("mute"),
            self.config.hotkey_visibility: lambda: self._bridge.hotkey_triggered.emit(
                "visibility"
            ),
        }
        try:
            self._hotkeys.start(bindings)
        except Exception:
            logger.exception("Failed to register global hotkeys")

    def _handle_hotkey_action(self, action: str) -> None:
        if action == "lock":
            self.toggle_lock_click_through()
        elif action == "screenshot":
            self.take_screenshot_to_notes()
        elif action == "mute":
            self.toggle_mute_shortcut()
        elif action == "visibility":
            self.toggle_visibility()

    def toggle_lock_click_through(self) -> None:
        self.window.set_locked_click_through(not self.window.is_locked)

    def _on_lock_state_changed(self, locked: bool) -> None:
        if self._lock_action is not None:
            self._lock_action.setText(
                f"🔓 解锁鼠标穿透 ({self.config.hotkey_lock})"
                if locked
                else f"🔒 锁定鼠标穿透 ({self.config.hotkey_lock})"
            )

    def toggle_mute_shortcut(self) -> None:
        self.window.mute_btn.setChecked(not self.window.mute_btn.isChecked())

    def toggle_visibility(self) -> None:
        if self.window.isVisible():
            self.window.hide()
        else:
            self.window.showNormal()
            self.window.raise_()

    def _ensure_writer(self, source_label: str = "屏幕课堂") -> RawTranscriptWriter:
        if self._writer is None:
            app = self.window.selected_app()
            src = app.name if app is not None else source_label
            self._writer = RawTranscriptWriter(
                notes_dir=self._notes_dir(),
                title=self.window.session_title(),
                source_name=src,
            )
            self._last_raw_path = self._writer.raw_path
        return self._writer

    def take_screenshot_to_notes(self) -> None:
        try:
            writer = self._ensure_writer()
            app = self.window.selected_app()
            pids = app.session_pids or (app.pid,) if app is not None else ()
            now = datetime.now()
            assets_dir = writer.raw_path.parent / "assets"
            shot_path = capture_clean_screenshot(
                dest_dir=assets_dir,
                target_pids=pids,
                overlay_widget=self.window,
                timestamp=now,
            )
            rel = shot_path.relative_to(writer.raw_path.parent).as_posix()
            writer.append_screenshot(now.strftime("%H:%M:%S"), rel)
            self.window.set_status(f"📸 已干净截屏嵌入笔记：{shot_path.name}")
        except Exception as exc:
            logger.exception("Screenshot capture failed")
            self.window.set_status(f"截图失败：{exc}")

    def _update_ready_status(self) -> None:
        if self._model_manager().is_ready():
            self.window.set_status(
                "模型已就绪 · 选软件点「开始识别」· Alt+P 干净截图 · Alt+L 穿透纯净模式"
            )
        else:
            self.window.set_status(
                "首次使用需下载离线识别模型（国内镜像约 227MB），点「开始识别」一键极速下载"
            )

    def refresh_apps(self) -> None:
        apps = list_audio_apps()
        self.window.set_audio_apps(apps, preferred_name=self.config.last_target_app)

    def _on_mute_toggled(self, muted: bool) -> None:
        app = self.window.selected_app()
        if app is None:
            return
        pids = app.session_pids or (app.pid,)
        if muted:
            self._mute_ctrl.set_mute(pids, muted=True)
            self.window.set_status(f"已单独静音：{app.name}（后台抓音不受影响）")
        else:
            self._mute_ctrl.set_mute(pids, muted=False)
            self.window.set_status(f"已恢复外放：{app.name}")

    def start_capture(self) -> None:
        mgr = self._model_manager()
        if not mgr.is_ready():
            ans = QMessageBox.question(
                self.window,
                "极速下载离线语音识别模型",
                "检测到本地尚未下载流式语音识别模型（已配置国内极速镜像，仅约 227MB，下载一次永久免费离线用）。\n\n是否现在开始自动下载？",
                QMessageBox.Yes | QMessageBox.No,
            )
            if ans == QMessageBox.Yes:
                self.trigger_model_download(auto_start_after=True)
            return

        source_label = "系统全局输出"
        capture: AudioCaptureSource
        if self.config.capture_mode == "process":
            app = self.window.selected_app()
            if app is None:
                self.refresh_apps()
                app = self.window.selected_app()
            if app is None:
                QMessageBox.information(
                    self.window,
                    "未检测到音频应用",
                    "当前没有扫描到正在输出音频的程序。\n\n"
                    "请先打开视频/网课并开始播放（先不要点播放器内部的静音），然后点击「刷新」再开始识别。",
                )
                return

            source_label = app.name
            if app.name != self.config.last_target_app:
                self.config = replace(self.config, last_target_app=app.name)
                save_config(self.config, self.config_path)

            if self.config.auto_mute_target:
                self.window.mute_btn.blockSignals(True)
                self.window.mute_btn.setChecked(True)
                self.window.mute_btn.blockSignals(False)
                self._mute_ctrl.set_mute(app.session_pids or (app.pid,), muted=True)

            capture = ProcessLoopbackSource(pid=app.pid, on_chunk=self._on_audio_chunk)
        else:
            capture = SystemLoopbackSource(on_chunk=self._on_audio_chunk)

        try:
            paths = mgr.get_paths()
            engine = create_sherpa_engine(
                paths=paths,
                num_threads=self.config.asr_threads,
                max_utterance_seconds=self.config.max_utterance_seconds,
                on_event=self._on_asr_event,
            )
            writer = self._ensure_writer(source_label=source_label)
            engine.start()
            capture.start()
        except Exception as exc:
            logger.exception("Failed to start capture/ASR")
            QMessageBox.critical(
                self.window, "启动失败", f"启动音频捕获或识别引擎失败：\n{exc}"
            )
            return

        self._asr_engine = engine
        self._capture = capture
        self.window.set_capturing_state(True)
        self.window.set_status(
            f"正在静音识别：{source_label} → {writer.raw_path.name}（Alt+P 截图 · Alt+L 穿透）"
        )

    def pause_capture(self) -> None:
        if self._capture is not None:
            self._capture.stop()
            self._capture = None
        if self._asr_engine is not None:
            self._asr_engine.stop()
            self._asr_engine = None
        self.window.set_capturing_state(False)
        if self._writer is not None:
            self.window.set_status(
                f"已暂停（已记录 {self._writer.line_count} 条，点「开始识别」继续追加，或点「结束并总结」归档）"
            )
        else:
            self.window.set_status("已停止")

    def finish_and_summarize(self) -> None:
        if self.window.is_locked:
            self.window.set_locked_click_through(False)
        self.pause_capture()
        self._mute_ctrl.restore_all()
        self.window.mute_btn.blockSignals(True)
        self.window.mute_btn.setChecked(False)
        self.window.mute_btn.blockSignals(False)

        raw_path = None
        if self._writer is not None:
            raw_path = self._writer.close()
            self._last_raw_path = raw_path
            self._writer = None
        elif self._last_raw_path is not None and self._last_raw_path.is_file():
            raw_path = self._last_raw_path

        if raw_path is None:
            QMessageBox.information(self.window, "提示", "当前还没有已录制的课堂原始记录。")
            return

        if not self.config.llm_api_key.strip():
            QMessageBox.information(
                self.window,
                "原始记录已保存",
                f"原始逐字稿已保存至：\n{raw_path}\n\n"
                "尚未在「设置」中配置大模型 API Key，因此跳过自动生成总结。\n"
                "你可以稍后在「设置」中配置 API Key 并随时对该文件补生成总结。",
            )
            self.window.set_status(f"原始笔记已保存：{raw_path.name}")
            return

        self._run_summary_async(raw_path)

    def _run_summary_async(self, raw_path: Path) -> None:
        if self._summarizing:
            return
        self._summarizing = True
        self.window.summarize_btn.setEnabled(False)
        self.window.set_status(f"正在调用大模型总结 {raw_path.name} …")

        cfg = self.config

        def _worker() -> None:
            try:
                summarizer = TranscriptSummarizer(
                    api_key=cfg.llm_api_key,
                    base_url=cfg.llm_base_url,
                    model=cfg.llm_model,
                    system_prompt=cfg.summary_prompt,
                )
                out = summarizer.summarize_file(raw_path)
                self._bridge.summary_finished.emit(True, str(out))
            except Exception as exc:
                logger.exception("Summarization failed")
                self._bridge.summary_finished.emit(False, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_summary_finished_ui(self, ok: bool, payload: str) -> None:
        self._summarizing = False
        self.window.summarize_btn.setEnabled(True)
        if ok:
            self.window.set_status(f"总结生成完成：{Path(payload).name}")
            QMessageBox.information(
                self.window,
                "总结完成",
                f"原始记录与总结笔记均已保存！\n\n总结文件：\n{payload}",
            )
        else:
            self.window.set_status("总结生成失败（原始记录已安全保留）")
            QMessageBox.warning(
                self.window,
                "总结生成失败",
                f"调用大模型总结时出错（原始 *_raw.md 文件不受影响）：\n\n{payload}",
            )

    def _on_audio_chunk(self, samples, rms: float) -> None:
        engine = self._asr_engine
        if engine is not None:
            engine.push_audio(samples)
        now = time.monotonic()
        if now - self._last_level_emit >= 0.08:
            self._last_level_emit = now
            self._bridge.level_updated.emit(rms)

    def _on_asr_event(self, event: SubtitleEvent) -> None:
        if event.is_final and self._writer is not None:
            self._writer.append(event.timestamp_str, event.text)
        self._bridge.subtitle_received.emit(
            event.text, event.is_final, event.timestamp_str
        )

    def _handle_subtitle_on_ui(self, text: str, is_final: bool, _ts: str) -> None:
        self.window.on_subtitle_text(text, is_final=is_final)
        if is_final and self._writer is not None and not self.window.is_locked:
            self.window.set_status(
                f"已记录 {self._writer.line_count} 条 → {self._writer.raw_path.name}"
            )

    def open_notes_folder(self) -> None:
        notes = self._notes_dir()
        if os.name == "nt":
            os.startfile(str(notes))  # type: ignore[attr-defined]
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(notes)))

    def open_settings(self) -> None:
        if self.window.is_locked:
            self.window.set_locked_click_through(False)
        dlg = SettingsDialog(
            config=self.config,
            models_ready=self._model_manager().is_ready(),
            parent=self.window,
        )
        self._active_settings_dlg = dlg
        dlg.download_models_requested.connect(
            lambda: self.trigger_model_download(auto_start_after=False)
        )
        dlg.summarize_existing_requested.connect(
            lambda path_str: self._summarize_from_dialog(dlg, Path(path_str))
        )
        if dlg.exec() == SettingsDialog.Accepted:
            self.config = dlg.build_updated_config()
            save_config(self.config, self.config_path)
            self.window.apply_config(self.config)
            self._apply_hotkeys()
            self._update_ready_status()
        self._active_settings_dlg = None

    def _summarize_from_dialog(self, dlg: SettingsDialog, raw_path: Path) -> None:
        self.config = dlg.build_updated_config()
        save_config(self.config, self.config_path)
        self._run_summary_async(raw_path)

    def trigger_model_download(self, auto_start_after: bool = False) -> None:
        if self._downloading:
            return
        self._downloading = True
        self._auto_start_after_download = auto_start_after
        self.window.set_status("正在通过极速源下载离线语音识别模型…")

        mgr = self._model_manager()

        def _worker() -> None:
            try:
                mgr.download_all(
                    on_progress=lambda stage, ratio: self._bridge.download_progress.emit(
                        stage, ratio
                    )
                )
                self._bridge.download_finished.emit(True, "离线语音识别模型下载完成！")
            except Exception as exc:
                logger.exception("Model download failed")
                self._bridge.download_finished.emit(False, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_download_progress_ui(self, stage: str, ratio: float) -> None:
        self.window.set_status(f"{stage} ({int(ratio * 100)}%)")
        if self._active_settings_dlg is not None:
            self._active_settings_dlg.update_download_progress(stage, ratio)

    def _on_download_finished_ui(self, ok: bool, msg: str) -> None:
        self._downloading = False
        if self._active_settings_dlg is not None:
            self._active_settings_dlg.set_models_ready(self._model_manager().is_ready())
        if ok:
            self.window.set_status(msg)
            if getattr(self, "_auto_start_after_download", False):
                self._auto_start_after_download = False
                self.start_capture()
        else:
            self.window.set_status("模型下载失败，请检查网络连接后重试")
            QMessageBox.warning(self.window, "模型下载失败", f"下载离线模型失败：\n{msg}")

    def shutdown(self) -> None:
        self._hotkeys.stop()
        if self._tray is not None:
            self._tray.hide()
            self._tray = None
        self.pause_capture()
        if self._writer is not None:
            try:
                self._writer.close()
            except Exception:
                logger.exception("Error closing raw transcript writer")
            self._writer = None
        self._mute_ctrl.restore_all()
