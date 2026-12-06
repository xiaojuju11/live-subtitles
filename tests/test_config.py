from pathlib import Path
import json

from live_subtitles.config import AppConfig, DEFAULT_SUMMARY_PROMPT, load_config, save_config


def test_default_config_values(tmp_path: Path):
    cfg = load_config(tmp_path / "missing.json")
    assert isinstance(cfg, AppConfig)
    assert cfg.asr_threads == 3
    assert cfg.capture_mode == "process"
    assert cfg.auto_mute_target is True
    assert cfg.max_utterance_seconds == 12.0
    assert cfg.overlay_opacity == 0.78
    assert cfg.font_size == 20
    assert cfg.summary_prompt == DEFAULT_SUMMARY_PROMPT


def test_save_and_reload_config_roundtrip(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    cfg = AppConfig(
        notes_dir=str(tmp_path / "my_notes"),
        asr_threads=4,
        capture_mode="system",
        last_target_app="chrome.exe",
        llm_base_url="https://api.deepseek.com/v1",
        llm_api_key="sk-test-key",
        llm_model="deepseek-chat",
        font_size=24,
    )
    save_config(cfg, cfg_path)
    loaded = load_config(cfg_path)
    assert loaded == cfg


def test_load_config_ignores_unknown_fields_and_preserves_defaults(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(
        json.dumps({"asr_threads": 2, "legacy_unused_field": "ignored"}),
        encoding="utf-8",
    )
    loaded = load_config(cfg_path)
    assert loaded.asr_threads == 2
    assert loaded.capture_mode == "process"
    assert loaded.font_size == 20


def test_resolved_paths_relative_to_base(tmp_path: Path):
    cfg = AppConfig(notes_dir="notes", models_dir="models")
    assert cfg.resolve_notes_dir(tmp_path) == tmp_path / "notes"
    assert cfg.resolve_models_dir(tmp_path) == tmp_path / "models"
    abs_notes = tmp_path / "custom_notes"
    cfg_abs = AppConfig(notes_dir=str(abs_notes))
    assert cfg_abs.resolve_notes_dir(tmp_path) == abs_notes
