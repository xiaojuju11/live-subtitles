from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import json
from pathlib import Path
from typing import Any

DEFAULT_SUMMARY_PROMPT = (
    "你是一位专业的学习笔记整理助手。请根据提供的带时间戳语音转写原始文本，"
    "输出一份清晰、结构化的中文 Markdown 总结笔记，包含以下部分：\n"
    "1. **主题概述**（2-4 句话概括核心内容）\n"
    "2. **核心知识大纲**（按逻辑层次分点整理，保留关键术语、概念、公式或结论）\n"
    "3. **重点细节与案例摘录**（提炼讲师强调的要点、例子或对比）\n"
    "4. **关键时间线索引**（使用原始文本中的 `[HH:MM:SS]` 时间戳标注重要节点）\n"
    "5. **待复习与行动项**（作业、练习、需要进一步查证的疑问点）\n"
    "注意：忠实于原文内容，不要编造未提及的事实；适当修正明显的语音识别同音错别字。"
)


@dataclass
class AppConfig:
    notes_dir: str = "notes"
    models_dir: str = "models"
    asr_threads: int = 3
    max_utterance_seconds: float = 12.0
    capture_mode: str = "process"  # "process" | "system"
    last_target_app: str = ""
    auto_mute_target: bool = True
    overlay_opacity: float = 0.78
    font_size: int = 20
    theme: str = "midnight"  # "midnight" | "cinema" | "light"
    enable_global_hotkeys: bool = True
    hotkey_lock: str = "Alt+L"
    hotkey_screenshot: str = "Alt+P"
    hotkey_mute: str = "Alt+M"
    hotkey_visibility: str = "Alt+H"
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    summary_prompt: str = DEFAULT_SUMMARY_PROMPT

    def resolve_notes_dir(self, base_dir: Path) -> Path:
        p = Path(self.notes_dir)
        return p if p.is_absolute() else base_dir / p

    def resolve_models_dir(self, base_dir: Path) -> Path:
        p = Path(self.models_dir)
        return p if p.is_absolute() else base_dir / p


def load_config(path: Path) -> AppConfig:
    if not path.exists():
        return AppConfig()
    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AppConfig()
    if not isinstance(raw, dict):
        return AppConfig()
    valid_names = {f.name for f in fields(AppConfig)}
    filtered = {k: v for k, v in raw.items() if k in valid_names}
    return AppConfig(**filtered)


def save_config(cfg: AppConfig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
