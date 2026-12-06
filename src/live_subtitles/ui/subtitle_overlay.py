from __future__ import annotations

from collections import deque
import os

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)

from live_subtitles.audio.process_finder import AudioAppInfo
from live_subtitles.config import AppConfig
from live_subtitles.system.win32_control import set_window_click_through

_THEMES = {
    "midnight": {
        "bg": (15, 23, 42),
        "border": QColor(148, 163, 184, 95),
        "history": "#94A3B8",
        "final": "#F8FAFC",
        "partial": "#FDE047",
        "idle": "#CBD5E1",
        "status": "rgba(203, 213, 225, 195)",
    },
    "cinema": {
        "bg": (10, 10, 12),
        "border": QColor(234, 179, 8, 95),
        "history": "#A1A1AA",
        "final": "#FEF08A",
        "partial": "#FACC15",
        "idle": "#D4D4D8",
        "status": "rgba(250, 204, 21, 190)",
    },
    "light": {
        "bg": (248, 250, 252),
        "border": QColor(100, 116, 139, 110),
        "history": "#64748B",
        "final": "#0F172A",
        "partial": "#0284C7",
        "idle": "#475569",
        "status": "rgba(71, 85, 105, 215)",
    },
}


class SubtitleOverlayWindow(QWidget):
    """Frameless, translucent, always-on-top floating subtitle bar with click-through lock."""

    refresh_apps_requested = Signal()
    mute_toggled = Signal(bool)
    screenshot_requested = Signal()
    lock_toggled = Signal(bool)
    start_requested = Signal()
    stop_requested = Signal()
    finish_and_summarize_requested = Signal()
    open_notes_requested = Signal()
    settings_requested = Signal()

    def __init__(self, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self._apps: list[AudioAppInfo] = []
        self._final_lines: deque[str] = deque(maxlen=2)
        self._partial_line: str = ""
        self._is_capturing = False
        self._is_locked = False
        self._drag_offset: QPoint | None = None

        self.setWindowTitle("静默实时字幕")
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(680, 110)
        self.resize(940, 178)

        self._build_ui()
        self.apply_config(config)

    def _theme_palette(self) -> dict:
        return _THEMES.get(self._config.theme, _THEMES["midnight"])

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(6)

        # --- Top control strip (collapsible in pure lock mode) ---
        self.top_bar_widget = QWidget(self)
        bar = QHBoxLayout(self.top_bar_widget)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)

        self.app_combo = QComboBox()
        self.app_combo.setMinimumWidth(205)
        self.app_combo.setToolTip("选择正在播放视频/网课的目标软件")
        bar.addWidget(self.app_combo)

        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.setToolTip("重新扫描正在输出声音的应用")
        self.refresh_btn.clicked.connect(self.refresh_apps_requested.emit)
        bar.addWidget(self.refresh_btn)

        self.mute_btn = QPushButton("静音目标")
        self.mute_btn.setCheckable(True)
        self.mute_btn.setToolTip("仅让选中软件静音 (Alt+M)")
        self.mute_btn.toggled.connect(self.mute_toggled.emit)
        bar.addWidget(self.mute_btn)

        self.level_bar = QProgressBar()
        self.level_bar.setRange(0, 100)
        self.level_bar.setValue(0)
        self.level_bar.setTextVisible(False)
        self.level_bar.setFixedSize(58, 12)
        self.level_bar.setToolTip("实时音频电平（静音状态下跳动代表正在抓取音频）")
        bar.addWidget(self.level_bar)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("课程标题（可选）")
        self.title_edit.setMaximumWidth(140)
        bar.addWidget(self.title_edit)

        self.toggle_run_btn = QPushButton("开始识别")
        self.toggle_run_btn.clicked.connect(self._on_toggle_run)
        bar.addWidget(self.toggle_run_btn)

        self.shot_btn = QPushButton("📸 截图")
        self.shot_btn.setToolTip("截取干净课件画面并插入当前笔记 (Alt+P)")
        self.shot_btn.clicked.connect(self.screenshot_requested.emit)
        bar.addWidget(self.shot_btn)

        self.lock_btn = QPushButton("🔒 穿透")
        self.lock_btn.setToolTip("开启鼠标点击穿透与纯净字幕模式 (Alt+L 解锁)")
        self.lock_btn.clicked.connect(lambda: self.set_locked_click_through(True))
        bar.addWidget(self.lock_btn)

        self.summarize_btn = QPushButton("结束并总结")
        self.summarize_btn.clicked.connect(self.finish_and_summarize_requested.emit)
        bar.addWidget(self.summarize_btn)

        self.notes_btn = QPushButton("笔记")
        self.notes_btn.setToolTip("打开笔记保存文件夹")
        self.notes_btn.clicked.connect(self.open_notes_requested.emit)
        bar.addWidget(self.notes_btn)

        self.settings_btn = QPushButton("设置")
        self.settings_btn.clicked.connect(self.settings_requested.emit)
        bar.addWidget(self.settings_btn)

        min_btn = QPushButton("—")
        min_btn.setFixedWidth(26)
        min_btn.clicked.connect(self.showMinimized)
        bar.addWidget(min_btn)

        close_btn = QPushButton("×")
        close_btn.setFixedWidth(26)
        close_btn.clicked.connect(self.close)
        bar.addWidget(close_btn)

        root.addWidget(self.top_bar_widget)

        # --- Subtitle text area ---
        self.subtitle_label = QLabel()
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.subtitle_label.setTextFormat(Qt.RichText)
        root.addWidget(self.subtitle_label, 1)

        # --- Bottom status & resize grip ---
        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 0, 0)
        self.status_label = QLabel("就绪")
        footer.addWidget(self.status_label, 1)

        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(14, 14)
        footer.addWidget(self.grip, 0, Qt.AlignRight | Qt.AlignBottom)
        root.addLayout(footer)

        self.setStyleSheet(
            """
            QComboBox, QLineEdit, QPushButton {
                background-color: rgba(30, 41, 59, 215);
                color: #F1F5F9;
                border: 1px solid rgba(148, 163, 184, 90);
                border-radius: 5px;
                padding: 3px 7px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: rgba(51, 65, 85, 235);
            }
            QPushButton:checked {
                background-color: rgba(220, 38, 38, 210);
                border-color: #FCA5A5;
            }
            QProgressBar {
                background-color: rgba(15, 23, 42, 200);
                border: 1px solid rgba(148, 163, 184, 70);
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background-color: #22C55E;
                border-radius: 3px;
            }
            """
        )

    @property
    def is_locked(self) -> bool:
        return self._is_locked

    def set_locked_click_through(self, locked: bool) -> None:
        self._is_locked = bool(locked)
        self.top_bar_widget.setVisible(not self._is_locked)
        self.grip.setVisible(not self._is_locked)
        if self.isVisible() and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            set_window_click_through(int(self.winId()), self._is_locked)
        if self._is_locked:
            self.set_status(
                f"🔒 鼠标穿透已锁定 · 按 {self._config.hotkey_lock} 或右键右下角托盘图标解锁"
            )
        else:
            self.set_status("已解锁鼠标穿透")
        self.lock_toggled.emit(self._is_locked)
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._is_locked and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            set_window_click_through(int(self.winId()), True)

    def apply_config(self, config: AppConfig) -> None:
        self._config = config
        font = QFont("Microsoft YaHei UI", int(config.font_size))
        font.setWeight(QFont.Medium)
        self.subtitle_label.setFont(font)
        pal = self._theme_palette()
        self.status_label.setStyleSheet(f"color: {pal['status']}; font-size: 11px;")
        self.app_combo.setEnabled(config.capture_mode == "process" and not self._is_capturing)
        self._refresh_subtitle_markup()
        self.update()

    def set_audio_apps(self, apps: list[AudioAppInfo], preferred_name: str = "") -> None:
        prev = self.selected_app()
        target_name = (
            preferred_name or (prev.name if prev else "") or self._config.last_target_app
        ).lower()

        self._apps = list(apps)
        self.app_combo.blockSignals(True)
        self.app_combo.clear()
        if not self._apps:
            self.app_combo.addItem("（暂无正在发声的应用，请先打开视频）", None)
        else:
            selected_idx = 0
            for idx, app in enumerate(self._apps):
                self.app_combo.addItem(app.display_name, app)
                if target_name and app.name.lower() == target_name:
                    selected_idx = idx
            self.app_combo.setCurrentIndex(selected_idx)
        self.app_combo.blockSignals(False)

    def selected_app(self) -> AudioAppInfo | None:
        data = self.app_combo.currentData()
        return data if isinstance(data, AudioAppInfo) else None

    def session_title(self) -> str:
        return self.title_edit.text().strip()

    def set_capturing_state(self, capturing: bool) -> None:
        self._is_capturing = capturing
        self.toggle_run_btn.setText("暂停/停止" if capturing else "开始识别")
        self.toggle_run_btn.setStyleSheet(
            "background-color: rgba(234, 88, 12, 225); font-weight: bold;"
            if capturing
            else "background-color: rgba(22, 163, 74, 225); font-weight: bold;"
        )
        self.app_combo.setEnabled(self._config.capture_mode == "process" and not capturing)
        if not capturing:
            self.update_audio_level(0.0)

    def set_status(self, message: str) -> None:
        self.status_label.setText(message)

    def update_audio_level(self, rms: float) -> None:
        scaled = int(min(100.0, max(0.0, (rms ** 0.55) * 180.0)))
        self.level_bar.setValue(scaled)

    def clear_subtitles(self) -> None:
        self._final_lines.clear()
        self._partial_line = ""
        self._refresh_subtitle_markup()

    def on_subtitle_text(self, text: str, is_final: bool) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        if is_final:
            self._final_lines.append(clean)
            self._partial_line = ""
        else:
            self._partial_line = clean
        self._refresh_subtitle_markup()

    def current_display_text(self) -> str:
        lines = list(self._final_lines)
        if self._partial_line:
            lines.append(self._partial_line)
        return "\n".join(lines)

    def _refresh_subtitle_markup(self) -> None:
        pal = self._theme_palette()
        if not self._final_lines and not self._partial_line:
            self.subtitle_label.setText(
                f"<span style='color:{pal['idle']};'>等待音频输入…（视频播放后实时显示字幕 · Alt+P 截图记重点 · Alt+L 锁定穿透）</span>"
            )
            return

        html_parts: list[str] = []
        for idx, line in enumerate(self._final_lines):
            escaped = (
                line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            )
            color = pal["history"] if idx < len(self._final_lines) - 1 else pal["final"]
            html_parts.append(f"<div style='color:{color}; margin-bottom:2px;'>{escaped}</div>")

        if self._partial_line:
            escaped_p = (
                self._partial_line.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
            )
            html_parts.append(
                f"<div style='color:{pal['partial']};'>{escaped_p} <span style='opacity:0.75;'>▍</span></div>"
            )

        self.subtitle_label.setText("".join(html_parts))

    def _on_toggle_run(self) -> None:
        if self._is_capturing:
            self.stop_requested.emit()
        else:
            self.start_requested.emit()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pal = self._theme_palette()
        r, g, b = pal["bg"]
        alpha = int(max(0.25, min(0.98, self._config.overlay_opacity)) * 255)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(1, 1, -1, -1), 12, 12)
        painter.fillPath(path, QColor(r, g, b, alpha))
        painter.setPen(pal["border"])
        painter.drawPath(path)

    def mousePressEvent(self, event) -> None:
        if not self._is_locked and event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if not self._is_locked and self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = None
            event.accept()
