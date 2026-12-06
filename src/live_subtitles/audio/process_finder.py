from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import os
from typing import Any, Callable, Iterable, Iterator

AUDIO_SESSION_STATE_ACTIVE = 1


@dataclass(frozen=True)
class AudioAppInfo:
    pid: int
    name: str
    display_name: str
    is_active: bool
    is_muted: bool
    session_pids: tuple[int, ...] = ()


@contextmanager
def _com_context() -> Iterator[None]:
    try:
        import comtypes

        comtypes.CoInitialize()
        initialized = True
    except Exception:
        initialized = False
    try:
        yield
    finally:
        if initialized:
            try:
                import comtypes

                comtypes.CoUninitialize()
            except Exception:
                pass


def _default_get_sessions() -> list[Any]:
    from pycaw.pycaw import AudioUtilities

    return list(AudioUtilities.GetAllSessions())


def _safe_process_info(session: Any) -> tuple[int, str] | None:
    proc = getattr(session, "Process", None)
    if proc is None:
        return None
    try:
        pid = int(proc.pid)
        name = str(proc.name())
    except Exception:
        return None
    if pid <= 0 or pid == os.getpid():
        return None
    return pid, name


def list_audio_apps(
    session_provider: Callable[[], Iterable[Any]] | None = None,
) -> list[AudioAppInfo]:
    """List Windows audio-producing applications, grouped by executable name."""
    with _com_context():
        provider = session_provider or _default_get_sessions
        try:
            sessions = list(provider())
        except Exception:
            return []

        grouped: dict[str, dict[str, Any]] = {}
        for session in sessions:
            info = _safe_process_info(session)
            if info is None:
                continue
            pid, name = info
            key = name.lower()
            is_active = getattr(session, "State", 0) == AUDIO_SESSION_STATE_ACTIVE
            is_muted = False
            try:
                vol = getattr(session, "SimpleAudioVolume", None)
                if vol is not None:
                    is_muted = bool(vol.GetMute())
            except Exception:
                pass

            entry = grouped.get(key)
            if entry is None:
                grouped[key] = {
                    "pid": pid,
                    "name": name,
                    "is_active": is_active,
                    "is_muted": is_muted,
                    "pids": {pid},
                }
            else:
                entry["pids"].add(pid)
                if is_active and not entry["is_active"]:
                    entry["pid"] = pid
                    entry["is_active"] = True
                    entry["is_muted"] = is_muted
                elif is_active == entry["is_active"] and is_muted:
                    entry["is_muted"] = True

        result: list[AudioAppInfo] = []
        for entry in grouped.values():
            base_label = entry["name"].removesuffix(".exe").removesuffix(".EXE")
            status = " [正在播放]" if entry["is_active"] else ""
            muted_tag = " [已静音]" if entry["is_muted"] else ""
            display_name = f"{base_label} (PID {entry['pid']}){status}{muted_tag}"
            result.append(
                AudioAppInfo(
                    pid=entry["pid"],
                    name=entry["name"],
                    display_name=display_name,
                    is_active=entry["is_active"],
                    is_muted=entry["is_muted"],
                    session_pids=tuple(sorted(entry["pids"])),
                )
            )

        result.sort(key=lambda item: (not item.is_active, item.name.lower()))
        return result


class AppMuteController:
    """Safely mute/unmute specific Windows app audio sessions and restore original state."""

    def __init__(self) -> None:
        self._original_mute_states: dict[int, bool] = {}

    @property
    def muted_pids(self) -> tuple[int, ...]:
        return tuple(sorted(self._original_mute_states.keys()))

    def set_mute(
        self,
        target_pids: Iterable[int],
        muted: bool,
        session_provider: Callable[[], Iterable[Any]] | None = None,
    ) -> bool:
        pid_set = {int(p) for p in target_pids if int(p) > 0}
        if not pid_set:
            return False

        changed = False
        with _com_context():
            provider = session_provider or _default_get_sessions
            try:
                sessions = list(provider())
            except Exception:
                return False

            for session in sessions:
                info = _safe_process_info(session)
                if info is None:
                    continue
                pid, _ = info
                if pid not in pid_set:
                    continue
                vol = getattr(session, "SimpleAudioVolume", None)
                if vol is None:
                    continue
                try:
                    if pid not in self._original_mute_states:
                        self._original_mute_states[pid] = bool(vol.GetMute())
                    vol.SetMute(1 if muted else 0, None)
                    changed = True
                except Exception:
                    continue
        return changed

    def restore_all(
        self,
        session_provider: Callable[[], Iterable[Any]] | None = None,
    ) -> None:
        if not self._original_mute_states:
            return

        saved = dict(self._original_mute_states)
        self._original_mute_states.clear()

        with _com_context():
            provider = session_provider or _default_get_sessions
            try:
                sessions = list(provider())
            except Exception:
                return

            for session in sessions:
                info = _safe_process_info(session)
                if info is None:
                    continue
                pid, _ = info
                if pid not in saved:
                    continue
                vol = getattr(session, "SimpleAudioVolume", None)
                if vol is None:
                    continue
                try:
                    vol.SetMute(1 if saved[pid] else 0, None)
                except Exception:
                    continue
