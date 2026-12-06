from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import tarfile
from typing import Any, Callable
import urllib.request

logger = logging.getLogger(__name__)

SILERO_VAD_FILENAME = "silero_vad.onnx"
SILERO_VAD_HF_MIRROR = (
    "https://hf-mirror.com/csukuangfj/vad/resolve/main/silero_vad.onnx"
)
SILERO_VAD_GITHUB = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
)

PARAFORMER_DIR_NAME = "sherpa-onnx-streaming-paraformer-bilingual-zh-en"
PARAFORMER_HF_MIRROR_BASE = (
    f"https://hf-mirror.com/csukuangfj/{PARAFORMER_DIR_NAME}/resolve/main"
)
PARAFORMER_GITHUB_TAR = (
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    f"{PARAFORMER_DIR_NAME}.tar.bz2"
)

PUNCT_DIR_NAME = "sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12"
PUNCT_GITHUB_TAR = (
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/punctuation-models/"
    f"{PUNCT_DIR_NAME}.tar.bz2"
)
PUNCT_GHFAST_TAR = f"https://ghfast.top/{PUNCT_GITHUB_TAR}"

ProgressCallback = Callable[[str, float], None]


@dataclass(frozen=True)
class DownloadCandidate:
    url: str
    bypass_proxy: bool = False


@dataclass(frozen=True)
class ModelPaths:
    vad_model: Path
    encoder: Path
    decoder: Path
    tokens: Path
    punct_model: Path | None = None


def _default_open(
    req: urllib.request.Request, bypass_proxy: bool, timeout: float
) -> Any:
    if bypass_proxy:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    else:
        opener = urllib.request.build_opener()
    return opener.open(req, timeout=timeout)


class ModelManager:
    """Manage local sherpa-onnx ASR, VAD, and punctuation models with mirror fallback & resume."""

    def __init__(self, models_dir: Path) -> None:
        self.models_dir = Path(models_dir)

    def _resolve_paraformer_files(self) -> tuple[Path | None, Path | None, Path | None]:
        pf_dir = self.models_dir / PARAFORMER_DIR_NAME
        if not pf_dir.is_dir():
            return None, None, None
        enc = pf_dir / "encoder.int8.onnx"
        if not enc.is_file():
            enc = pf_dir / "encoder.onnx"
        dec = pf_dir / "decoder.int8.onnx"
        if not dec.is_file():
            dec = pf_dir / "decoder.onnx"
        tokens = pf_dir / "tokens.txt"
        return (
            enc if enc.is_file() and enc.stat().st_size > 0 else None,
            dec if dec.is_file() and dec.stat().st_size > 0 else None,
            tokens if tokens.is_file() and tokens.stat().st_size > 0 else None,
        )

    def _resolve_punct_file(self) -> Path | None:
        punct_dir = self.models_dir / PUNCT_DIR_NAME
        if not punct_dir.is_dir():
            return None
        for candidate in ("model.int8.onnx", "model.onnx"):
            p = punct_dir / candidate
            if p.is_file() and p.stat().st_size > 0:
                return p
        return None

    def missing_items(self) -> list[str]:
        missing: list[str] = []
        vad = self.models_dir / SILERO_VAD_FILENAME
        if not (vad.is_file() and vad.stat().st_size > 0):
            missing.append("silero_vad")
        enc, dec, tokens = self._resolve_paraformer_files()
        if not (enc and dec and tokens):
            missing.append("paraformer")
        return missing

    def is_ready(self) -> bool:
        return len(self.missing_items()) == 0

    def get_paths(self) -> ModelPaths:
        vad = self.models_dir / SILERO_VAD_FILENAME
        enc, dec, tokens = self._resolve_paraformer_files()
        if not (vad.is_file() and enc and dec and tokens):
            raise FileNotFoundError(
                f"Required ASR models missing in {self.models_dir}: {self.missing_items()}"
            )
        return ModelPaths(
            vad_model=vad,
            encoder=enc,
            decoder=dec,
            tokens=tokens,
            punct_model=self._resolve_punct_file(),
        )

    @staticmethod
    def _download_candidates(
        candidates: list[DownloadCandidate],
        dest: Path,
        label: str,
        on_progress: ProgressCallback | None = None,
        opener_fn: Callable[[urllib.request.Request, bool, float], Any] = _default_open,
    ) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(dest.suffix + ".part")
        last_err: Exception | None = None

        for cand in candidates:
            for _attempt in range(2):
                try:
                    existing_bytes = part.stat().st_size if part.is_file() else 0
                    headers = {"User-Agent": "live-subtitles/0.2"}
                    if existing_bytes > 0:
                        headers["Range"] = f"bytes={existing_bytes}-"

                    req = urllib.request.Request(cand.url, headers=headers)
                    with opener_fn(req, cand.bypass_proxy, 45.0) as resp:
                        status = getattr(resp, "status", 200)
                        is_partial = status == 206 and existing_bytes > 0
                        mode = "ab" if is_partial else "wb"
                        base_offset = existing_bytes if is_partial else 0

                        content_len = int(resp.headers.get("Content-Length") or 0)
                        total = (base_offset + content_len) if content_len > 0 else 0
                        downloaded = base_offset

                        with part.open(mode) as out:
                            while True:
                                buf = resp.read(256 * 1024)
                                if not buf:
                                    break
                                out.write(buf)
                                downloaded += len(buf)
                                if on_progress and total > 0:
                                    on_progress(label, min(1.0, downloaded / total))

                    part.replace(dest)
                    if on_progress:
                        on_progress(label, 1.0)
                    return
                except Exception as exc:
                    last_err = exc
                    logger.warning(
                        "Download candidate failed (%s, bypass_proxy=%s): %s",
                        cand.url,
                        cand.bypass_proxy,
                        exc,
                    )

        raise RuntimeError(f"所有模型下载源均连接失败 ({label}): {last_err}") from last_err

    def _download_and_extract_tar(
        self,
        candidates: list[DownloadCandidate],
        archive_name: str,
        label: str,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        archive_path = self.models_dir / archive_name
        self._download_candidates(candidates, archive_path, f"下载 {label}", on_progress)
        if on_progress:
            on_progress(f"解压 {label}", 0.5)
        with tarfile.open(archive_path, "r:bz2") as tar:
            tar.extractall(path=self.models_dir, filter="data")
        try:
            archive_path.unlink()
        except OSError:
            pass
        if on_progress:
            on_progress(f"完成 {label}", 1.0)

    def _download_paraformer_fast_int8(
        self, on_progress: ProgressCallback | None = None
    ) -> None:
        pf_dir = self.models_dir / PARAFORMER_DIR_NAME
        pf_dir.mkdir(parents=True, exist_ok=True)
        files = [
            ("encoder.int8.onnx", "流式识别编码器 (158MB)"),
            ("decoder.int8.onnx", "流式识别解码器 (68MB)"),
            ("tokens.txt", "词表配置"),
        ]
        for fname, desc in files:
            target = pf_dir / fname
            if target.is_file() and target.stat().st_size > 0:
                continue
            url = f"{PARAFORMER_HF_MIRROR_BASE}/{fname}"
            self._download_candidates(
                candidates=[
                    DownloadCandidate(url, bypass_proxy=True),
                    DownloadCandidate(url, bypass_proxy=False),
                ],
                dest=target,
                label=f"极速镜像下载 {desc}",
                on_progress=on_progress,
            )

    def download_all(
        self,
        on_progress: ProgressCallback | None = None,
        include_punctuation: bool = True,
    ) -> ModelPaths:
        self.models_dir.mkdir(parents=True, exist_ok=True)

        vad_path = self.models_dir / SILERO_VAD_FILENAME
        if not (vad_path.is_file() and vad_path.stat().st_size > 0):
            self._download_candidates(
                candidates=[
                    DownloadCandidate(SILERO_VAD_HF_MIRROR, bypass_proxy=True),
                    DownloadCandidate(SILERO_VAD_HF_MIRROR, bypass_proxy=False),
                    DownloadCandidate(SILERO_VAD_GITHUB, bypass_proxy=False),
                ],
                dest=vad_path,
                label="下载 Silero VAD 语音检测模型",
                on_progress=on_progress,
            )

        enc, dec, tokens = self._resolve_paraformer_files()
        if not (enc and dec and tokens):
            try:
                self._download_paraformer_fast_int8(on_progress=on_progress)
            except Exception as mirror_err:
                logger.warning(
                    "Fast int8 mirror failed, falling back to official release archive: %s",
                    mirror_err,
                )
                self._download_and_extract_tar(
                    candidates=[
                        DownloadCandidate(PARAFORMER_GITHUB_TAR, bypass_proxy=False),
                    ],
                    archive_name=f"{PARAFORMER_DIR_NAME}.tar.bz2",
                    label="流式中英双语识别模型 (Paraformer)",
                    on_progress=on_progress,
                )
                pf_dir = self.models_dir / PARAFORMER_DIR_NAME
                for raw_w, int8_w in (
                    ("encoder.onnx", "encoder.int8.onnx"),
                    ("decoder.onnx", "decoder.int8.onnx"),
                ):
                    if (pf_dir / int8_w).is_file() and (pf_dir / raw_w).is_file():
                        try:
                            (pf_dir / raw_w).unlink()
                        except OSError:
                            pass

        if include_punctuation and self._resolve_punct_file() is None:
            self._download_and_extract_tar(
                candidates=[
                    DownloadCandidate(PUNCT_GHFAST_TAR, bypass_proxy=True),
                    DownloadCandidate(PUNCT_GITHUB_TAR, bypass_proxy=False),
                ],
                archive_name=f"{PUNCT_DIR_NAME}.tar.bz2",
                label="中英标点恢复模型 (CT-Transformer)",
                on_progress=on_progress,
            )

        return self.get_paths()
