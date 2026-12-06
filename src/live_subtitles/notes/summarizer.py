from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from live_subtitles.config import DEFAULT_SUMMARY_PROMPT
from live_subtitles.notes.writer import summary_path_for


def split_transcript_chunks(text: str, max_chars: int = 18000) -> list[str]:
    """Split transcript along line boundaries without exceeding max_chars per chunk."""
    if not text:
        return []
    limit = max(50, int(max_chars))
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for line in text.splitlines(keepends=True):
        if len(line) > limit:
            if current:
                chunks.append("".join(current))
                current = []
                current_len = 0
            for idx in range(0, len(line), limit):
                chunks.append(line[idx : idx + limit])
            continue

        if current_len + len(line) > limit and current:
            chunks.append("".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line)

    if current:
        chunks.append("".join(current))
    return chunks


def _default_client_factory(api_key: str, base_url: str) -> Any:
    from openai import OpenAI

    kwargs: dict[str, Any] = {"api_key": api_key}
    if base_url.strip():
        kwargs["base_url"] = base_url.strip()
    return OpenAI(**kwargs)


class TranscriptSummarizer:
    """Generate structured *_summary.md files from *_raw.md via OpenAI-compatible API."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com/v1",
        model: str = "deepseek-chat",
        system_prompt: str = DEFAULT_SUMMARY_PROMPT,
        max_chunk_chars: int = 18000,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._base_url = (base_url or "").strip()
        self._model = (model or "deepseek-chat").strip()
        self._system_prompt = (system_prompt or DEFAULT_SUMMARY_PROMPT).strip()
        self._max_chunk_chars = max_chunk_chars
        self._client_factory = client_factory or _default_client_factory

    def _chat(self, client: Any, system_msg: str, user_msg: str) -> str:
        resp = client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.3,
        )
        content = resp.choices[0].message.content
        return (content or "").strip()

    def summarize_file(self, raw_path: Path) -> Path:
        if not self._api_key:
            raise ValueError("未配置大模型 API Key，请先在设置中填写 API Key。")

        raw_path = Path(raw_path)
        if not raw_path.is_file():
            raise FileNotFoundError(f"找不到原始记录文件：{raw_path}")

        raw_text = raw_path.read_text(encoding="utf-8").strip()
        if not raw_text or ("- **[" not in raw_text and len(raw_text) < 20):
            raise ValueError("原始记录中没有可总结的语音文本。")

        client = self._client_factory(api_key=self._api_key, base_url=self._base_url)
        chunks = split_transcript_chunks(raw_text, max_chars=self._max_chunk_chars)

        if len(chunks) == 1:
            summary_body = self._chat(
                client,
                self._system_prompt,
                f"以下是完整的语音识别原始记录，请整理总结：\n\n{chunks[0]}",
            )
        else:
            part_notes: list[str] = []
            chunk_prompt = (
                "你是学习笔记助手。请提炼这一段语音转写文本的核心知识点、关键概念、"
                "结论及对应 `[HH:MM:SS]` 时间戳，供后续合并总笔记使用。"
            )
            for idx, chunk in enumerate(chunks, start=1):
                part = self._chat(
                    client,
                    chunk_prompt,
                    f"第 {idx}/{len(chunks)} 段原始文本：\n\n{chunk}",
                )
                part_notes.append(f"### 第 {idx}/{len(chunks)} 段阶段提炼\n\n{part}")

            combined = "\n\n".join(part_notes)
            summary_body = self._chat(
                client,
                self._system_prompt,
                f"以下是长视频分段提炼的笔记，请整合成一份完整、连贯、去重的结构化总结：\n\n{combined}",
            )

        out_path = summary_path_for(raw_path)
        header = (
            f"# 总结笔记：{raw_path.stem.removesuffix('_raw')}\n\n"
            f"- **生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"- **总结模型**：`{self._model}`\n"
            f"- **关联原始记录**：`{raw_path.name}`\n\n"
            "---\n\n"
        )
        out_path.write_text(header + summary_body + "\n", encoding="utf-8")
        return out_path
