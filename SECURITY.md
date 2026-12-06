# Security & Privacy Policy

## Local-First Privacy Guarantees

- **100% Offline Audio & Speech Processing:** Captured application audio and speech recognition (`sherpa-onnx` + `Silero VAD`) run exclusively on your local CPU. Raw audio waveforms are never uploaded anywhere.
- **Opt-In Summarization:** Cloud LLM calls only occur when you explicitly configure an API key and trigger summarization on a text transcript (`*_raw.md`).
- **Local Secret Isolation:** `config.json` (which stores your optional LLM API key) is excluded via `.gitignore` and stored solely on your local machine.

## Reporting a Vulnerability

If you discover a security vulnerability (for example, path traversal in archive extraction or unsafe local file handling), please report it privately via [GitHub Security Advisories](https://github.com/xiaojuju11/live-subtitles/security/advisories/new) rather than opening a public issue.
