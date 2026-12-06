<h1 align="center">Live Subtitles</h1>

<p align="center">
  <img src="https://img.shields.io/badge/release-v0.2.0-f59e0b?style=flat-square" alt="Release" />
  <a href="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml"><img src="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb?style=flat-square" alt="License" /></a>
  <a href="https://github.com/xiaojuju11/live-subtitles/stargazers"><img src="https://img.shields.io/github/stars/xiaojuju11/live-subtitles?style=flat-square&color=0ea5e9" alt="Stars" /></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078d4?style=flat-square" alt="Windows" />
</p>

<p align="center">
  <a href="../../README.md">简体中文</a> |
  <a href="README.en.md">English</a> |
  <strong>日本語</strong> |
  <a href="README.ko.md">한국어</a> |
  <a href="README.es.md">Español</a>
</p>

<p align="center">
  イヤホン不要・スピーカー消音のまま、オンライン授業や会議をリアルタイム字幕＋自動 Markdown ノート化する軽量 Windows ツール。
</p>

<p align="center">
  <img src="../assets/hero-cards-en.svg" width="96%" alt="Live Subtitles Overview" />
</p>

---

## 主な特徴

- **仮想オーディオドライバ不要のアプリ単体ミュート録音**：Windows 標準の `Process Loopback` により、対象の動画・会議アプリだけを消音しつつ裏側でクリアな音声を取得します。
- **GPU 不要・完全無料のローカル CPU 音声認識**：`sherpa-onnx`（`Paraformer int8` + `Silero VAD` + 句読点復元）により、薄型ノート PC の CPU のみで高速・オフライン動作します。
- **クリックスルー対応フローティング字幕 (`Alt+L`)**：ツールバーを折りたたんで映画のような字幕バーに切り替え、マウスクリックを背後のウィンドウへ透過させます。
- **字幕が写り込まないスライド撮影 (`Alt+P`)**：一瞬だけ字幕ウィンドウを透明化して授業スライドを撮影し、タイムスタンプ付きで `*_raw.md` に自動挿入します。
- **2つの Markdown ファイルを自動保存**：クラッシュ耐性のある逐語録 `*_raw.md` と、OpenAI 互換 API（DeepSeek / Qwen / OpenAI など）による構造化要約 `*_summary.md` を出力します。

---

## クイックスタート

```powershell
git clone https://github.com/xiaojuju11/live-subtitles.git
cd live-subtitles
uv venv --python 3.12
uv pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m live_subtitles
```

## ライセンス

[MIT License](../../LICENSE)
