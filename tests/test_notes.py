from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import pytest

from live_subtitles.notes.writer import (
    RawTranscriptWriter,
    sanitize_title,
    summary_path_for,
)
from live_subtitles.notes.summarizer import (
    TranscriptSummarizer,
    split_transcript_chunks,
)


def test_sanitize_title_handles_chinese_and_illegal_windows_chars():
    assert sanitize_title('高数第3讲: 极限/连续? "重点"') == "高数第3讲_极限_连续_重点"
    assert sanitize_title("   ") == "session"


def test_raw_transcript_writer_flushes_each_line_immediately(tmp_path: Path):
    start = datetime(2026, 12, 6, 19, 30, 5)
    writer = RawTranscriptWriter(
        notes_dir=tmp_path,
        title="线性代数：矩阵特征值",
        source_name="player.exe",
        started_at=start,
    )
    raw_path = writer.raw_path
    assert raw_path.parent == tmp_path / "2026-12-06"
    assert raw_path.name == "193005_线性代数：矩阵特征值_raw.md" or "193005_" in raw_path.name

    writer.append("19:30:10", "今天我们讲特征值与特征向量。")
    # Must already be readable on disk BEFORE close()
    mid_content = raw_path.read_text(encoding="utf-8")
    assert "- **[19:30:10]** 今天我们讲特征值与特征向量。" in mid_content

    writer.append("19:30:18", "先看定义 Ax = lambda x。")
    closed_path = writer.close(ended_at=datetime(2026, 12, 6, 20, 15, 0))
    assert closed_path == raw_path
    final_content = raw_path.read_text(encoding="utf-8")
    assert "共记录 2 句" in final_content
    assert summary_path_for(raw_path).name.endswith("_summary.md")


def test_split_transcript_chunks_preserves_lines():
    lines = [f"- **[00:00:{i:02d}]** 这是第 {i} 句测试文本。\n" for i in range(50)]
    full = "".join(lines)
    chunks = split_transcript_chunks(full, max_chars=300)
    assert len(chunks) > 1
    assert all(len(c) <= 300 for c in chunks)
    assert "".join(chunks) == full


class FakeOpenAIClient:
    def __init__(self):
        self.calls: list[list[dict]] = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, model: str, messages: list[dict], temperature: float = 0.3):
        self.calls.append(messages)
        reply = f"## 总结输出（调用#{len(self.calls)}，模型={model}）\n- 核心要点 A"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=reply))]
        )


def test_summarizer_single_and_multi_chunk_never_mutates_raw(tmp_path: Path):
    raw_file = tmp_path / "193005_课程_raw.md"
    original_raw = (
        "# 课程（原始逐字稿）\n\n## 实时记录\n\n"
        "- **[19:30:10]** 第一部分知识点讲解。\n"
        "- **[19:35:20]** 第二部分推导公式。\n"
    )
    raw_file.write_text(original_raw, encoding="utf-8")

    fake_client = FakeOpenAIClient()
    summarizer = TranscriptSummarizer(
        api_key="sk-test",
        base_url="https://api.example.com/v1",
        model="test-model",
        max_chunk_chars=1000,
        client_factory=lambda **_kw: fake_client,
    )
    summary_path = summarizer.summarize_file(raw_file)
    assert summary_path == tmp_path / "193005_课程_summary.md"
    assert summary_path.is_file()
    assert "总结输出（调用#1，模型=test-model）" in summary_path.read_text(encoding="utf-8")
    assert raw_file.read_text(encoding="utf-8") == original_raw
    assert len(fake_client.calls) == 1

    # Multi-chunk path (2 chunks + 1 final synthesis = 3 calls)
    fake_client_multi = FakeOpenAIClient()
    summarizer_multi = TranscriptSummarizer(
        api_key="sk-test",
        base_url="https://api.example.com/v1",
        model="test-model",
        max_chunk_chars=55,
        client_factory=lambda **_kw: fake_client_multi,
    )
    summarizer_multi.summarize_file(raw_file)
    assert len(fake_client_multi.calls) >= 3


def test_summarizer_rejects_missing_api_key(tmp_path: Path):
    raw_file = tmp_path / "demo_raw.md"
    raw_file.write_text("- **[00:01:00]** 内容\n", encoding="utf-8")
    summarizer = TranscriptSummarizer(api_key="", base_url="https://api.example.com/v1", model="m")
    with pytest.raises(ValueError, match="API Key"):
        summarizer.summarize_file(raw_file)
