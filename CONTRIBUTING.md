# Contributing to Live Subtitles

Thank you for your interest in contributing to **Live Subtitles**!

## Development Setup (Windows 10 Build 20348+ / Windows 11)

```powershell
git clone https://github.com/xiaojuju11/live-subtitles.git
cd live-subtitles
uv venv --python 3.12
uv pip install -e ".[dev]"
```

## Running Tests

Every pull request must pass the full test suite cleanly:

```powershell
.\.venv\Scripts\pytest -v
```

## Pull Request Guidelines

1. Keep modules focused (`audio/`, `asr/`, `notes/`, `system/`, `ui/`).
2. Add unit tests for new behavior before or alongside implementation.
3. Never commit local secrets (`config.json`, `.env`), downloaded binaries (`models/`), or personal transcripts (`notes/`).
