from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from live_subtitles.config import AppConfig


class SettingsDialog(QDialog):
    download_models_requested = Signal()
    summarize_existing_requested = Signal(str)

    def __init__(
        self,
        config: AppConfig,
        models_ready: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置 - 静默实时字幕与课堂笔记")
        self.resize(640, 700)
        self._base_config = config

        root = QVBoxLayout(self)

        # --- Group 1: ASR & Audio Capture ---
        asr_group = QGroupBox("音频捕获与本地语音识别（CPU 免费离线 · 国内极速镜像）")
        asr_form = QFormLayout(asr_group)

        self.capture_mode_combo = QComboBox()
        self.capture_mode_combo.addItem("进程级内录（推荐：指定应用独立抓音）", "process")
        self.capture_mode_combo.addItem("全系统扬声器内录（兜底备选）", "system")
        idx = self.capture_mode_combo.findData(config.capture_mode)
        self.capture_mode_combo.setCurrentIndex(max(0, idx))
        asr_form.addRow("捕获模式：", self.capture_mode_combo)

        self.auto_mute_check = QCheckBox("开始识别时自动将目标应用静音（退出自动恢复）")
        self.auto_mute_check.setChecked(config.auto_mute_target)
        asr_form.addRow("", self.auto_mute_check)

        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(1, 8)
        self.threads_spin.setValue(config.asr_threads)
        self.threads_spin.setToolTip("轻薄本建议保持 2~4 线程，兼顾低延迟与低功耗")
        asr_form.addRow("CPU 识别线程数：", self.threads_spin)

        self.max_utterance_spin = QDoubleSpinBox()
        self.max_utterance_spin.setRange(4.0, 30.0)
        self.max_utterance_spin.setSingleStep(1.0)
        self.max_utterance_spin.setSuffix(" 秒")
        self.max_utterance_spin.setValue(config.max_utterance_seconds)
        asr_form.addRow("单句最长自动断句：", self.max_utterance_spin)

        model_row = QHBoxLayout()
        self.model_status_label = QLabel()
        self.download_btn = QPushButton("一键极速下载/补全模型")
        self.download_btn.clicked.connect(self.download_models_requested.emit)
        model_row.addWidget(self.model_status_label, 1)
        model_row.addWidget(self.download_btn)
        asr_form.addRow("本地模型状态：", model_row)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setVisible(False)
        asr_form.addRow("", self.download_progress)

        self.set_models_ready(models_ready)
        root.addWidget(asr_group)

        # --- Group 2: Subtitle Overlay, Themes & Global Hotkeys ---
        ui_group = QGroupBox("悬浮窗主题、全局热键与笔记存放")
        ui_form = QFormLayout(ui_group)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("暗夜毛玻璃 (Midnight)", "midnight")
        self.theme_combo.addItem("电影黑金 (Cinema Gold)", "cinema")
        self.theme_combo.addItem("护眼浅色 (Light Paper)", "light")
        t_idx = self.theme_combo.findData(config.theme)
        self.theme_combo.setCurrentIndex(max(0, t_idx))
        ui_form.addRow("配色主题：", self.theme_combo)

        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(12, 48)
        self.font_size_spin.setSuffix(" px")
        self.font_size_spin.setValue(config.font_size)
        ui_form.addRow("字幕字体大小：", self.font_size_spin)

        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(30, 98)
        self.opacity_slider.setValue(int(round(config.overlay_opacity * 100)))
        self.opacity_value_label = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_slider.valueChanged.connect(
            lambda v: self.opacity_value_label.setText(f"{v}%")
        )
        opacity_row.addWidget(self.opacity_slider, 1)
        opacity_row.addWidget(self.opacity_value_label)
        ui_form.addRow("背景不透明度：", opacity_row)

        self.hotkeys_check = QCheckBox(
            f"启用全局热键（{config.hotkey_lock} 穿透锁定 / {config.hotkey_screenshot} 干净截图 / "
            f"{config.hotkey_mute} 静音目标 / {config.hotkey_visibility} 显隐窗口）"
        )
        self.hotkeys_check.setChecked(config.enable_global_hotkeys)
        ui_form.addRow("全局热键：", self.hotkeys_check)

        notes_row = QHBoxLayout()
        self.notes_dir_edit = QLineEdit(config.notes_dir)
        browse_btn = QPushButton("浏览...")
        browse_btn.clicked.connect(self._browse_notes_dir)
        notes_row.addWidget(self.notes_dir_edit, 1)
        notes_row.addWidget(browse_btn)
        ui_form.addRow("笔记保存目录：", notes_row)
        root.addWidget(ui_group)

        # --- Group 3: LLM Summarization ---
        llm_group = QGroupBox("课后总结大模型 API（OpenAI 兼容接口，可选）")
        llm_form = QFormLayout(llm_group)

        self.base_url_edit = QLineEdit(config.llm_base_url)
        self.base_url_edit.setPlaceholderText("例如 https://api.deepseek.com/v1")
        llm_form.addRow("Base URL：", self.base_url_edit)

        key_row = QHBoxLayout()
        self.api_key_edit = QLineEdit(config.llm_api_key)
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        toggle_key_btn = QPushButton("显示")
        toggle_key_btn.setCheckable(True)
        toggle_key_btn.toggled.connect(
            lambda checked: self.api_key_edit.setEchoMode(
                QLineEdit.Normal if checked else QLineEdit.Password
            )
        )
        key_row.addWidget(self.api_key_edit, 1)
        key_row.addWidget(toggle_key_btn)
        llm_form.addRow("API Key：", key_row)

        self.model_edit = QLineEdit(config.llm_model)
        self.model_edit.setPlaceholderText("例如 deepseek-chat / qwen-plus")
        llm_form.addRow("模型名称：", self.model_edit)

        self.prompt_edit = QPlainTextEdit(config.summary_prompt)
        self.prompt_edit.setMaximumHeight(100)
        llm_form.addRow("总结提示词：", self.prompt_edit)

        retro_btn = QPushButton("选择历史 *_raw.md 文件立即补生成总结...")
        retro_btn.clicked.connect(self._pick_raw_to_summarize)
        llm_form.addRow("", retro_btn)
        root.addWidget(llm_group)

        # --- Buttons ---
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("保存设置")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def set_models_ready(self, ready: bool) -> None:
        if ready:
            self.model_status_label.setText("已就绪（离线可用）")
            self.model_status_label.setStyleSheet("color: #16a34a; font-weight: bold;")
        else:
            self.model_status_label.setText("未下载（首次点击右侧走国内极速镜像，约 227MB）")
            self.model_status_label.setStyleSheet("color: #dc2626; font-weight: bold;")

    def update_download_progress(self, stage: str, ratio: float) -> None:
        self.download_progress.setVisible(True)
        self.download_progress.setValue(int(max(0.0, min(1.0, ratio)) * 100))
        self.model_status_label.setText(f"{stage} ({int(ratio * 100)}%)")
        self.model_status_label.setStyleSheet("color: #2563eb; font-weight: bold;")

    def _browse_notes_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "选择笔记输出文件夹", self.notes_dir_edit.text()
        )
        if chosen:
            self.notes_dir_edit.setText(chosen)

    def _pick_raw_to_summarize(self) -> None:
        if not self.api_key_edit.text().strip():
            QMessageBox.warning(self, "提示", "请先在上方填写 API Key 后再生成总结。")
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择要总结的原始 Markdown 文件",
            self.notes_dir_edit.text(),
            "Markdown Files (*.md)",
        )
        if file_path:
            self.summarize_existing_requested.emit(file_path)

    def build_updated_config(self) -> AppConfig:
        return replace(
            self._base_config,
            capture_mode=str(self.capture_mode_combo.currentData()),
            auto_mute_target=self.auto_mute_check.isChecked(),
            asr_threads=int(self.threads_spin.value()),
            max_utterance_seconds=float(self.max_utterance_spin.value()),
            theme=str(self.theme_combo.currentData()),
            font_size=int(self.font_size_spin.value()),
            overlay_opacity=round(self.opacity_slider.value() / 100.0, 2),
            enable_global_hotkeys=self.hotkeys_check.isChecked(),
            notes_dir=self.notes_dir_edit.text().strip() or "notes",
            llm_base_url=self.base_url_edit.text().strip(),
            llm_api_key=self.api_key_edit.text().strip(),
            llm_model=self.model_edit.text().strip() or "deepseek-chat",
            summary_prompt=self.prompt_edit.toPlainText().strip()
            or self._base_config.summary_prompt,
        )
