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
  <a href="README.ja.md">日本語</a> |
  <strong>한국어</strong> |
  <a href="README.es.md">Español</a>
</p>

<p align="center">
  이어폰이나 스피커 소리 없이 온라인 강의와 회의를 실시간 자막으로 보고, 슬라이드 캡처와 2종의 Markdown 노트를 자동 생성하는 경량 Windows 도구입니다.
</p>

<p align="center">
  <img src="../assets/hero-cards-en.svg" width="96%" alt="Live Subtitles Overview" />
</p>

---

## 핵심 기능

- **가상 오디오 드라이버 없는 개별 앱 음소거 캡처**: Windows 네이티브 `Process Loopback`으로 선택한 영상/회의 앱만 음소거한 채 오디오 스트림을 실시간 추출합니다.
- **외장 GPU 불필요 · 100% 무료 로컬 CPU 음성 인식**: `sherpa-onnx`(`Paraformer int8` + `Silero VAD` + 문장부호 복원) 기반으로 저전력 노트북에서도 빠르고 정확하게 동작합니다.
- **마우스 클릭 투과 자막 모드 (`Alt+L`)**: 상단 바를 숨기고 클릭이 뒤쪽 창으로 통과하는 깔끔한 자막 모드를 제공합니다.
- **자막 가림 없는 깔끔한 강의 캡처 (`Alt+P`)**: 캡처 순간 자막 창을 자동으로 숨겨 슬라이드만 깨끗하게 저장하고 `*_raw.md`에 즉시 삽입합니다.
- **이중 Markdown 자동 저장**: 실시간 원본 기록(`*_raw.md`)과 OpenAI 호환 LLM 기반 구조화 요약본(`*_summary.md`)을 생성합니다.

---

## 빠른 시작

```powershell
git clone https://github.com/xiaojuju11/live-subtitles.git
cd live-subtitles
uv venv --python 3.12
uv pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m live_subtitles
```

## 라이선스

[MIT License](../../LICENSE)
