from __future__ import annotations

from collections import OrderedDict
import threading
from typing import Any, Callable, Sequence

from live_subtitles.notes.summarizer import _default_client_factory


def test_llm_connection(
    api_key: str,
    base_url: str,
    model: str,
    client_factory: Callable[..., Any] | None = None,
) -> str:
    """Verify OpenAI-compatible API credentials with a minimal 5-token ping."""
    key = (api_key or "").strip()
    if not key:
        raise ValueError("请先填写 API Key。")
    factory = client_factory or _default_client_factory
    client = factory(api_key=key, base_url=(base_url or "").strip())
    resp = client.chat.completions.create(
        model=(model or "deepseek-chat").strip(),
        messages=[{"role": "user", "content": "请仅回复 OK"}],
        temperature=0.0,
        max_tokens=16,
    )
    reply = (resp.choices[0].message.content or "").strip()
    return reply or "OK"


class LiveTranslator:
    """Lightweight utterance-level bilingual translator with bounded LRU cache."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com/v1",
        model: str = "deepseek-chat",
        target_lang: str = "简体中文",
        glossary_hint: str = "",
        max_cache_size: int = 256,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._base_url = (base_url or "").strip()
        self._model = (model or "deepseek-chat").strip()
        self._target_lang = (target_lang or "简体中文").strip()
        self._glossary_hint = (glossary_hint or "").strip()
        self._max_cache_size = max(16, int(max_cache_size))
        self._client_factory = client_factory or _default_client_factory
        self._client: Any | None = None
        self._cache: OrderedDict[str, str] = OrderedDict()
        self._lock = threading.Lock()

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = self._client_factory(
                api_key=self._api_key, base_url=self._base_url
            )
        return self._client

    def translate_line(self, text: str) -> str:
        src = (text or "").strip()
        if not src or not self._api_key:
            return ""
        with self._lock:
            if src in self._cache:
                self._cache.move_to_end(src)
                return self._cache[src]

        sys_prompt = (
            f"你是实时字幕同传翻译助手。请将用户发来的课堂/会议原句精准、简洁地翻译为{self._target_lang}。"
            "只输出译文本身，不要加引号或任何额外解释。"
        )
        if self._glossary_hint:
            sys_prompt += f"\n{self._glossary_hint}"

        resp = self._get_client().chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": src},
            ],
            temperature=0.2,
            max_tokens=256,
        )
        translated = (resp.choices[0].message.content or "").strip()

        if translated:
            with self._lock:
                self._cache[src] = translated
                if len(self._cache) > self._max_cache_size:
                    self._cache.popitem(last=False)
        return translated


class ContextQAAssistant:
    """In-class instant Q&A grounded on the last few minutes of live subtitles."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com/v1",
        model: str = "deepseek-chat",
        glossary_hint: str = "",
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._base_url = (base_url or "").strip()
        self._model = (model or "deepseek-chat").strip()
        self._glossary_hint = (glossary_hint or "").strip()
        self._client_factory = client_factory or _default_client_factory

    def ask(
        self,
        question: str,
        recent_lines: Sequence[tuple[str, str]],
    ) -> str:
        if not self._api_key:
            raise ValueError("未配置大模型 API Key，请先在「设置」中填写 API Key。")
        q = (question or "").strip()
        if not q:
            raise ValueError("请输入你想提问的内容。")

        if recent_lines:
            ctx = "\n".join(f"[{ts}] {line}" for ts, line in recent_lines[-35:])
        else:
            ctx = "（当前暂无最近几分钟的识别字幕上下文）"

        sys_prompt = (
            "你是一位随堂助教。用户在听网课或会议时对刚刚讲过的内容有疑问。"
            "请结合下方最近几分钟的实时语音转写上下文，用清晰、通俗、简明的 Markdown 解答用户问题"
            "（如果语音识别有同音错字请自动结合语境理解）。"
        )
        if self._glossary_hint:
            sys_prompt += f"\n{self._glossary_hint}"

        user_msg = f"### 最近课堂实时字幕上下文\n{ctx}\n\n### 我的问题\n{q}"
        client = self._client_factory(api_key=self._api_key, base_url=self._base_url)
        resp = client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.3,
            max_tokens=700,
        )
        return (resp.choices[0].message.content or "").strip()
