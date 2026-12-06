from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
import threading

_ILLEGAL_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f\s]+')


def sanitize_title(title: str, max_len: int = 50) -> str:
    cleaned = _ILLEGAL_CHARS_RE.sub("_", (title or "").strip()).strip("_.")
    if not cleaned:
        return "session"
    return cleaned[:max_len].rstrip("_.") or "session"


def summary_path_for(raw_path: Path) -> Path:
    name = raw_path.name
    if name.endswith("_raw.md"):
        return raw_path.with_name(name[: -len("_raw.md")] + "_summary.md")
    return raw_path.with_name(f"{raw_path.stem}_summary.md")


class RawTranscriptWriter:
    """Crash-safe incremental Markdown transcript writer."""

    def __init__(
        self,
        notes_dir: Path,
        title: str = "",
        source_name: str = "System",
        started_at: datetime | None = None,
    ) -> None:
        self._started_at = started_at or datetime.now()
        self._display_title = (title or "").strip() or self._started_at.strftime(
            "课堂笔记_%Y-%m-%d_%H:%M"
        )
        safe_title = sanitize_title(title) if (title or "").strip() else "session"

        day_dir = Path(notes_dir) / self._started_at.strftime("%Y-%m-%d")
        day_dir.mkdir(parents=True, exist_ok=True)

        prefix = self._started_at.strftime("%H%M%S")
        self._raw_path = day_dir / f"{prefix}_{safe_title}_raw.md"
        self._lock = threading.Lock()
        self._closed = False
        self._line_count = 0

        self._fp = self._raw_path.open("w", encoding="utf-8", buffering=1)
        header = (
            f"# {self._display_title}（原始逐字稿）\n\n"
            f"- **开始时间**：{self._started_at.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"- **音频来源**：{source_name}\n\n"
            "---\n\n"
            "## 实时记录\n\n"
        )
        self._fp.write(header)
        self._fp.flush()

    @property
    def raw_path(self) -> Path:
        return self._raw_path

    @property
    def line_count(self) -> int:
        return self._line_count

    def append(self, timestamp_str: str, text: str) -> None:
        content = (text or "").strip()
        if not content:
            return
        with self._lock:
            if self._closed:
                return
            self._fp.write(f"- **[{timestamp_str}]** {content}\n")
            self._fp.flush()
            self._line_count += 1

    def append_screenshot(
        self,
        timestamp_str: str,
        image_rel_path: str,
        caption: str = "课堂截图",
    ) -> None:
        rel = (image_rel_path or "").strip().replace("\\", "/")
        if not rel:
            return
        with self._lock:
            if self._closed:
                return
            self._fp.write(
                f"- **[{timestamp_str}]** 📸 **{caption}**\n\n"
                f"  ![{caption} {timestamp_str}]({rel})\n\n"
            )
            self._fp.flush()
            self._line_count += 1

    def append_translation(self, translated_text: str) -> None:
        clean = (translated_text or "").strip()
        if not clean:
            return
        with self._lock:
            if self._closed:
                return
            self._fp.write(f"  > 🌐 {clean}\n")
            self._fp.flush()

    def append_qa_note(self, timestamp_str: str, question: str, answer: str) -> None:
        q = (question or "").strip()
        a = (answer or "").strip()
        if not q or not a:
            return
        indented_a = "\n".join(f"  > {line}" for line in a.splitlines())
        with self._lock:
            if self._closed:
                return
            self._fp.write(
                f"\n- **[{timestamp_str}]** 💡 **随堂速问**：{q}\n\n{indented_a}\n\n"
            )
            self._fp.flush()
            self._line_count += 1

    def close(self, ended_at: datetime | None = None) -> Path:
        with self._lock:
            if self._closed:
                return self._raw_path
            end_dt = ended_at or datetime.now()
            footer = (
                f"\n---\n\n"
                f"- **结束时间**：{end_dt.strftime('%Y-%m-%d %H:%M:%S')}"
                f"（共记录 {self._line_count} 句）\n"
            )
            try:
                self._fp.write(footer)
                self._fp.flush()
            finally:
                self._fp.close()
                self._closed = True
        return self._raw_path
