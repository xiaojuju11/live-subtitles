from types import SimpleNamespace
import numpy as np
import pytest

from live_subtitles.audio.resampler import compute_rms_level, to_mono_16k
from live_subtitles.audio.process_finder import AppMuteController, AudioAppInfo, list_audio_apps


def test_to_mono_16k_downsamples_48k_stereo_float32():
    # 0.1 seconds of 48kHz stereo 440Hz sine wave -> 1600 samples at 16kHz mono
    sr = 48000
    t = np.arange(int(sr * 0.1), dtype=np.float32) / sr
    left = 0.5 * np.sin(2 * np.pi * 440.0 * t)
    right = 0.5 * np.sin(2 * np.pi * 440.0 * t)
    interleaved = np.empty(left.size * 2, dtype=np.float32)
    interleaved[0::2] = left
    interleaved[1::2] = right

    out = to_mono_16k(interleaved, src_rate=48000, channels=2)
    assert out.dtype == np.float32
    assert out.ndim == 1
    assert out.size == 1600
    assert 0.3 < compute_rms_level(out) < 0.4


def test_to_mono_16k_handles_int16_and_empty():
    empty = to_mono_16k(np.array([], dtype=np.float32), src_rate=48000, channels=2)
    assert empty.size == 0
    assert empty.dtype == np.float32

    int16_audio = np.full(1600, 16384, dtype=np.int16)
    out = to_mono_16k(int16_audio, src_rate=16000, channels=1)
    assert out.dtype == np.float32
    assert np.allclose(out, 0.5, atol=1e-3)


def test_compute_rms_level_bounds():
    assert compute_rms_level(np.array([], dtype=np.float32)) == 0.0
    assert compute_rms_level(np.zeros(100, dtype=np.float32)) == 0.0
    assert compute_rms_level(np.full(100, 2.0, dtype=np.float32)) == 1.0


class FakeSimpleAudioVolume:
    def __init__(self, muted: bool = False):
        self._muted = int(muted)

    def GetMute(self) -> int:
        return self._muted

    def SetMute(self, value: int, _context) -> None:
        self._muted = int(bool(value))


def _make_fake_session(pid: int, name: str, state: int = 1, muted: bool = False):
    proc = SimpleNamespace(pid=pid, name=lambda: name)
    return SimpleNamespace(
        Process=proc,
        State=state,
        SimpleAudioVolume=FakeSimpleAudioVolume(muted=muted),
    )


def test_list_audio_apps_dedupes_sorts_active_first():
    sessions = [
        _make_fake_session(1001, "vlc.exe", state=0, muted=False),
        _make_fake_session(2001, "chrome.exe", state=0, muted=False),
        _make_fake_session(2002, "chrome.exe", state=1, muted=True),
        _make_fake_session(3001, "player.exe", state=1, muted=False),
    ]
    apps = list_audio_apps(session_provider=lambda: sessions)
    assert [a.name for a in apps] == ["chrome.exe", "player.exe", "vlc.exe"]
    chrome = apps[0]
    assert isinstance(chrome, AudioAppInfo)
    assert chrome.pid == 2002  # active PID preferred
    assert chrome.is_active is True
    assert chrome.is_muted is True
    assert set(chrome.session_pids) == {2001, 2002}


def test_app_mute_controller_mutes_and_restores_original_state():
    s1 = _make_fake_session(5001, "app.exe", state=1, muted=False)
    s2 = _make_fake_session(5002, "app.exe", state=1, muted=True)
    sessions = [s1, s2]

    ctrl = AppMuteController()
    changed = ctrl.set_mute([5001, 5002], muted=True, session_provider=lambda: sessions)
    assert changed is True
    assert s1.SimpleAudioVolume.GetMute() == 1
    assert s2.SimpleAudioVolume.GetMute() == 1

    # Restoring returns s1 to unmuted (original) and keeps s2 muted (original)
    ctrl.restore_all(session_provider=lambda: sessions)
    assert s1.SimpleAudioVolume.GetMute() == 0
    assert s2.SimpleAudioVolume.GetMute() == 1
