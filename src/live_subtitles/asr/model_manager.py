from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tarfile
from typing import Callable
import urllib.request

SILERO_VAD_FILENAME = "silero_vad.onnx"
SILERO_VAD_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
)

PARAFORMER_DIR_NAME = "sherpa-onnx-streaming-paraformer-bilingual-zh-en"
PARAFORMER_URL = (
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    f"{PARAFORMER_DIR_NAME}.tar.bz2"
)

PUNCT_DIR_NAME = "sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12"
PUNCT_URL = (
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/punctuation-models/"
    f"{PUNCT_DIR_NAME}.tar.bz2"
)

ProgressCallback = Callable[[str, float], None]


@dataclass(frozen=True)
class ModelPaths:
    vad_model: Path
    encoder: Path
    decoder: Path
    tokens: Path
    punct_model: Path | None = None


class ModelManager:
    """Manage local sherpa-onnx ASR, VAD, and punctuation model files."""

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
    def _download_file(
        url: str,
        dest: Path,
        label: str,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "live-subtitles/0.1"})
        with urllib.request.urlopen(req, timeout=60) as resp, part.open("wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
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

    def _download_and_extract_tar(
        self,
        url: str,
        archive_name: str,
        label: str,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        archive_path = self.models_dir / archive_name
        self._download_file(url, archive_path, f"下载 {label}", on_progress)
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

    def download_all(
        self,
        on_progress: ProgressCallback | None = None,
        include_punctuation: bool = True,
    ) -> ModelPaths:
        self.models_dir.mkdir(parents=True, exist_ok=True)

        vad_path = self.models_dir / SILERO_VAD_FILENAME
        if not (vad_path.is_file() and vad_path.stat().st_size > 0):
            self._download_file(SILERO_VAD_URL, vad_path, "下载 Silero VAD", on_progress)

        enc, dec, tokens = self._resolve_paraformer_files()
        if not (enc and dec and tokens):
            self._download_and_extract_tar(
                PARAFORMER_URL,
                f"{PARAFORMER_DIR_NAME}.tar.bz2",
                "流式中英双语识别模型 (Paraformer)",
                on_progress,
            )
            # Remove redundant FP32 weights if INT8 weights exist to save ~600 MB disk space
            pf_dir = self.models_dir / PARAFORMER_DIR_NAME
            if (pf_dir / "encoder.int8.onnx").is_file() and (pf_dir / "encoder.onnx").is_file():
                try:
                    (pf_dir / "encoder.onnx").unlink()
                except OSError:
                    pass
            if (pf_dir / "decoder.int8.onnx").is_file() and (pf_dir / "decoder.onnx").is_file():
                try:
                    (pf_dir / "decoder.onnx").unlink()
                except OSError:
                    pass

        if include_punctuation and self._resolve_punct_file() is None:
            self._download_and_extract_tar(
                PUNCT_URL,
                f"{PUNCT_DIR_NAME}.tar.bz2",
                "中英标点恢复模型 (CT-Transformer)",
                on_progress,
            )

        return self.get_paths()
