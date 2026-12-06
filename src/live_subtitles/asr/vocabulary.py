from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class VocabularyProcessor:
    """Real-time homophone replacement & domain glossary injector for ASR and LLM."""

    replacements: tuple[tuple[str, str], ...] = ()
    glossary_terms: list[str] | tuple[str, ...] = ()

    @classmethod
    def from_text(cls, raw_spec: str) -> "VocabularyProcessor":
        pairs: list[tuple[str, str]] = []
        terms: list[str] = []
        seen_terms: set[str] = set()

        for raw_line in (raw_spec or "").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=>" in line or "->" in line:
                sep = "=>" if "=>" in line else "->"
                wrong, right = [p.strip() for p in line.split(sep, 1)]
                if wrong and right:
                    pairs.append((wrong, right))
                    if right not in seen_terms:
                        seen_terms.add(right)
                        terms.append(right)
            else:
                for token in re.split(r"[,，;；]+", line):
                    t = token.strip()
                    if t and t not in seen_terms:
                        seen_terms.add(t)
                        terms.append(t)

        # Longer source phrases first so substring replacements don't clobber superstrings
        pairs.sort(key=lambda kv: len(kv[0]), reverse=True)
        return cls(replacements=tuple(pairs), glossary_terms=terms)

    def apply_text_corrections(self, text: str) -> str:
        if not text or not self.replacements:
            return text
        out = text
        for wrong, right in self.replacements:
            if wrong in out:
                out = out.replace(wrong, right)
        return out

    def build_prompt_hint(self) -> str:
        if not self.glossary_terms:
            return ""
        joined = "、".join(self.glossary_terms[:80])
        return f"\n\n【本场专业术语/热词参考】：{joined}（如遇同音误识请优先对齐以上术语）。"
