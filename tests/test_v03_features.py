from pathlib import Path
from types import SimpleNamespace

from live_subtitles.asr.vocabulary import VocabularyProcessor
from live_subtitles.notes.qa_assistant import ContextQAAssistant, LiveTranslator


class FakeChatClient:
    def __init__(self, reply_text: str):
        self.reply_text = reply_text
        self.messages_log: list[list[dict]] = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, model: str, messages: list[dict], temperature: float = 0.2, max_tokens: int = 512):
        self.messages_log.append(messages)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply_text))]
        )


def test_vocabulary_processor_replacements_and_glossary_terms():
    raw_spec = """
    # 同音纠错与专业术语
    派托奇 => PyTorch
    川斯佛默 => Transformer
    Kubernetes
    反向传播
    """
    vp = VocabularyProcessor.from_text(raw_spec)
    fixed = vp.apply_text_corrections("今天用派托奇实现川斯佛默模型。")
    assert fixed == "今天用PyTorch实现Transformer模型。"
    assert vp.glossary_terms == ["PyTorch", "Transformer", "Kubernetes", "反向传播"]
    hint = vp.build_prompt_hint()
    assert "PyTorch" in hint and "Kubernetes" in hint


def test_live_translator_caches_and_injects_glossary():
    fake = FakeChatClient("Today we implement a Transformer in PyTorch.")
    translator = LiveTranslator(
        api_key="sk-test",
        base_url="https://api.example.com/v1",
        model="deepseek-chat",
        target_lang="English",
        glossary_hint="专业术语参考：PyTorch, Transformer",
        client_factory=lambda **_kw: fake,
    )
    t1 = translator.translate_line("今天我们用 PyTorch 实现 Transformer。")
    t2 = translator.translate_line("今天我们用 PyTorch 实现 Transformer。")
    assert t1 == "Today we implement a Transformer in PyTorch."
    assert t2 == t1
    # Second identical line hits LRU cache without extra API call
    assert len(fake.messages_log) == 1
    assert "PyTorch" in fake.messages_log[0][0]["content"]


def test_context_qa_assistant_answers_from_recent_subtitles():
    fake = FakeChatClient("特征值表示线性变换在该方向上的缩放倍数。")
    qa = ContextQAAssistant(
        api_key="sk-test",
        base_url="https://api.example.com/v1",
        model="deepseek-chat",
        client_factory=lambda **_kw: fake,
    )
    recent = [
        ("19:30:01", "设 A 是 n 阶方阵，如果存在非零向量 x 满足 Ax = lambda x。"),
        ("19:30:12", "那么 lambda 就叫做矩阵 A 的特征值。"),
    ]
    ans = qa.ask("用大白话解释刚刚讲的特征值是什么？", recent_lines=recent)
    assert "缩放倍数" in ans
    sent_user_msg = fake.messages_log[0][1]["content"]
    assert "[19:30:01]" in sent_user_msg
    assert "特征值" in sent_user_msg
