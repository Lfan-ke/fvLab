"""Five-state lazy verification cache, content SHA-256 fingerprinting, and WDT process cleanup."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Literal

LabState = Literal["locked", "todo", "fail", "passed", "archived"]

WATCH_INTERVAL_SEC = 5.0
DEFAULT_WDT_SEC = 60
HEAVY_WDT_SEC = 300

SYNTAX_THEMES = ("monokai", "dracula", "nord", "one-dark", "github-dark")
CODE_OPEN_TARGETS = ("vscode", "tui")

DEFAULT_SETTINGS: dict[str, Any] = {
    "watch_enabled": False,
    "watch_interval_sec": 5,
    "default_wdt_sec": DEFAULT_WDT_SEC,
    "heavy_wdt_sec": HEAVY_WDT_SEC,
    "log_wrap": True,
    "syntax_theme": "monokai",
    "code_open_target": "vscode",
}

IGNORE_DIRS = {
    "target",
    "build",
    "node_modules",
    "states",
    "venv",
    "proptest-regressions",
}

IGNORE_FILES = {
    "4913",
    "Thumbs.db",
    "desktop.ini",
}

IGNORE_SUFFIXES = (
    "~",
    ".swp",
    ".swo",
    ".tmp",
    ".bak",
    ".pyc",
    ".pyo",
    ".pyd",
    ".lock",
    ".o",
    ".obj",
    ".out",
    ".exe",
    ".proptest-regressions",
)

STATE_META: dict[LabState, dict[str, str]] = {
    "locked": {"label": "未解锁", "short": "未锁", "color": "#6b7394", "dot": "⬛"},
    "todo": {"label": "待验收", "short": "待检", "color": "#e5c07b", "dot": "🟨"},
    "fail": {"label": "未通过", "short": "未过", "color": "#f7768e", "dot": "🟥"},
    "passed": {"label": "已通过", "short": "已过", "color": "#7aa2f7", "dot": "🟦"},
    "archived": {"label": "已通关", "short": "通关", "color": "#9ece6a", "dot": "🟩"},
}

_FP_LOCK = threading.Lock()
_FILE_HASH_CACHE: dict[str, tuple[int, int, str]] = {}
_STAGE_FP_CACHE: dict[str, tuple[float, str]] = {}
_FP_TTL_SEC = 0.35


def _is_real_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def invalidate_fp_cache(lab_dir: Path | None = None) -> None:
    """Clear short-lived stage fingerprint TTL cache when starting or finishing checks."""
    with _FP_LOCK:
        if lab_dir is None:
            _STAGE_FP_CACHE.clear()
        else:
            _STAGE_FP_CACHE.pop(str(lab_dir.resolve()), None)


def _hash_file_cached(path: Path, size: int, mtime_ns: int) -> str | None:
    key = str(path)
    with _FP_LOCK:
        cached = _FILE_HASH_CACHE.get(key)
    if cached is not None and cached[0] == size and cached[1] == mtime_ns:
        return cached[2]
    try:
        data = path.read_bytes()
    except OSError:
        return None
    file_digest = hashlib.sha256(data).hexdigest()
    with _FP_LOCK:
        if len(_FILE_HASH_CACHE) > 4096:
            _FILE_HASH_CACHE.clear()
        _FILE_HASH_CACHE[key] = (size, mtime_ns, file_digest)
    return file_digest


def compute_lab_fingerprint(
    root: Path,
    lab_meta: dict[str, Any],
    *,
    force: bool = False,
) -> str:
    """Compute a content-based SHA-256 fingerprint over tracked source files in one lab dir."""
    lab_dir = (root / lab_meta["dir"]).resolve()
    if not lab_dir.exists():
        return ""
    dir_key = str(lab_dir)
    now = time.monotonic()
    if not force:
        with _FP_LOCK:
            hit = _STAGE_FP_CACHE.get(dir_key)
        if hit is not None and (now - hit[0]) <= _FP_TTL_SEC:
            return hit[1]

    digest = hashlib.sha256()
    entries: list[tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(lab_dir):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if not d.startswith((".", "_")) and d not in IGNORE_DIRS
        )
        base = Path(dirpath)
        for name in sorted(filenames):
            if (
                name.startswith((".", "#"))
                or name in IGNORE_FILES
                or name.endswith(IGNORE_SUFFIXES)
            ):
                continue
            path = base / name
            try:
                st = path.stat()
            except OSError:
                continue
            file_hash = _hash_file_cached(path, st.st_size, st.st_mtime_ns)
            if file_hash is None:
                continue
            rel = path.relative_to(lab_dir).as_posix()
            entries.append((rel, file_hash))

    for rel, file_hash in entries:
        digest.update(f"{rel}|{file_hash}\n".encode("utf-8"))
    result = digest.hexdigest()
    with _FP_LOCK:
        _STAGE_FP_CACHE[dir_key] = (time.monotonic(), result)
    return result


class StateStore:
    """Thread-safe persistent lazy verification state stored in .fvlab-state.json."""

    def __init__(self, root: Path, state_path: Path | None = None) -> None:
        self.root = root
        self.path = state_path if state_path is not None else (root / ".fvlab-state.json")
        self._lock = threading.RLock()
        self.data: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        with self._lock:
            if not self.path.exists():
                self.data = {}
                return
            try:
                raw_text = self.path.read_text(encoding="utf-8")
            except OSError:
                self.data = {}
                return
            if not raw_text.strip():
                self.data = {}
                return
            try:
                raw = json.loads(raw_text)
                self.data = raw if isinstance(raw, dict) else {}
            except Exception:
                backup = self.path.with_suffix(".json.corrupt")
                try:
                    shutil.copyfile(self.path, backup)
                except OSError:
                    pass
                self.data = {}

    def save(self) -> None:
        with self._lock:
            payload = (
                json.dumps(self.data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            )
            tmp = self.path.with_name(
                f".fvlab-state.{os.getpid()}.{threading.get_ident()}.tmp"
            )
            try:
                with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(payload)
                    fh.flush()
                    os.fsync(fh.fileno())
                for attempt in range(5):
                    try:
                        os.replace(tmp, self.path)
                        break
                    except PermissionError:
                        if attempt == 4:
                            raise
                        time.sleep(0.01 * (2**attempt))
            except OSError:
                pass
            finally:
                try:
                    if tmp.exists():
                        tmp.unlink()
                except OSError:
                    pass

    def get_settings(self) -> dict[str, Any]:
        with self._lock:
            merged = dict(DEFAULT_SETTINGS)
            raw = self.data.get("_settings")
            if isinstance(raw, dict):
                if isinstance(raw.get("watch_enabled"), bool):
                    merged["watch_enabled"] = raw["watch_enabled"]
                for key, lo, hi in (
                    ("watch_interval_sec", 1, 300),
                    ("default_wdt_sec", 5, 600),
                    ("heavy_wdt_sec", 30, 1800),
                ):
                    val = raw.get(key)
                    if _is_real_int(val) and lo <= val <= hi:
                        merged[key] = val
                if isinstance(raw.get("log_wrap"), bool):
                    merged["log_wrap"] = raw["log_wrap"]
                if raw.get("syntax_theme") in SYNTAX_THEMES:
                    merged["syntax_theme"] = raw["syntax_theme"]
                if raw.get("code_open_target") in CODE_OPEN_TARGETS:
                    merged["code_open_target"] = raw["code_open_target"]
            return merged

    def save_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            current = self.get_settings()
            current.update(values)
            self.data["_settings"] = current
            self.save()
            return self.get_settings()

    def wdt_for(self, lab_or_meta: str | dict[str, Any]) -> int:
        s = self.get_settings()
        if isinstance(lab_or_meta, dict):
            wdt_spec = lab_or_meta.get("wdt", "default")
        else:
            try:
                import fvlab

                meta = fvlab.LAB_BY_ID.get(lab_or_meta, {})
            except Exception:
                meta = {}
            wdt_spec = meta.get("wdt", "heavy" if lab_or_meta != "01-smt" else "default")
        if _is_real_int(wdt_spec) and int(wdt_spec) >= 5:
            return int(wdt_spec)
        if wdt_spec == "heavy":
            return int(s["heavy_wdt_sec"])
        return int(s["default_wdt_sec"])

    def reset_lab(self, lab_id: str) -> None:
        with self._lock:
            if lab_id in self.data and lab_id != "_settings":
                del self.data[lab_id]
                self.save()

    def reset_all_labs(self) -> None:
        with self._lock:
            settings = self.data.get("_settings")
            self.data = {"_settings": settings} if isinstance(settings, dict) else {}
            self.save()

    def effective_state(self, lab_meta: dict[str, Any]) -> LabState:
        if lab_meta["status"] != "OPEN":
            return "locked"
        lab_id = lab_meta["id"]
        with self._lock:
            entry = self.data.get(lab_id)
            if not isinstance(entry, dict):
                return "todo"
            saved_state = entry.get("state", "todo")
            if saved_state not in ("todo", "fail", "passed", "archived"):
                return "todo"
            if saved_state in ("passed", "archived", "fail"):
                current_fp = compute_lab_fingerprint(self.root, lab_meta)
                if entry.get("fingerprint") != current_fp:
                    entry["state"] = "todo"
                    entry["fingerprint"] = current_fp
                    entry["tasks"] = {}
                    entry["timed_out"] = False
                    entry.pop("passed", None)
                    entry.pop("total", None)
                    self.save()
                    return "todo"
            return saved_state  # type: ignore[return-value]

    def needs_legacy_task_migration(self, lab_id: str) -> bool:
        with self._lock:
            entry = self.data.get(lab_id)
            if not isinstance(entry, dict):
                return False
            return "tasks" not in entry and not bool(entry.get("timed_out"))

    def task_states(self, lab_meta: dict[str, Any]) -> dict[str, LabState]:
        """Return per-target LabState aligned with overall stage color semantics."""
        st = self.effective_state(lab_meta)
        tags = [str(tag).upper() for tag, _rel, _fn in lab_meta.get("targets", [])]
        if st in ("locked", "todo", "passed", "archived"):
            return {t: st for t in tags}
        with self._lock:
            entry = self.data.get(lab_meta["id"])
            raw_tasks = dict(entry["tasks"]) if isinstance(entry, dict) and isinstance(entry.get("tasks"), dict) else {}
        if not raw_tasks:
            return {t: "todo" for t in tags}
        out: dict[str, LabState] = {}
        for t in tags:
            v = raw_tasks.get(t)
            if v == "passed":
                out[t] = "passed"
            elif v == "fail":
                out[t] = "fail"
            else:
                out[t] = "todo"
        return out

    def score_text(self, lab_id: str) -> str:
        with self._lock:
            entry = self.data.get(lab_id)
            if not isinstance(entry, dict):
                return ""
            if entry.get("timed_out"):
                return "超时"
            passed = entry.get("passed")
            total = entry.get("total")
            st = entry.get("state")
            if _is_real_int(passed) and _is_real_int(total) and total > 0:
                # Avoid contradictory `🟥 5/5` if an auxiliary post-check failed
                if st == "fail" and passed >= total:
                    return ""
                return f"{passed}/{total}"
            return ""

    def is_lazy_green(self, lab_meta: dict[str, Any]) -> bool:
        return self.effective_state(lab_meta) in ("passed", "archived")

    def mark_dirty_if_changed(self, lab_meta: dict[str, Any]) -> bool:
        if lab_meta["status"] != "OPEN":
            return False
        lab_id = lab_meta["id"]
        current_fp = compute_lab_fingerprint(self.root, lab_meta, force=True)
        with self._lock:
            entry = self.data.get(lab_id)
            if isinstance(entry, dict) and entry.get("fingerprint") == current_fp:
                return False
            if isinstance(entry, dict) and entry.get("state") in ("passed", "archived", "fail"):
                entry["state"] = "todo"
                entry["fingerprint"] = current_fp
                entry["tasks"] = {}
                entry["timed_out"] = False
                entry.pop("passed", None)
                entry.pop("total", None)
                self.save()
            return True

    def record_check_result(
        self,
        lab_meta: dict[str, Any],
        rc: int,
        passed: int,
        total: int,
        timed_out: bool = False,
        tasks: dict[str, str] | None = None,
        fingerprint: str | None = None,
    ) -> LabState:
        lab_id = lab_meta["id"]
        fp = fingerprint or compute_lab_fingerprint(self.root, lab_meta, force=True)
        new_state: LabState = "passed" if (rc == 0 and not timed_out) else "fail"
        normalized_tasks: dict[str, str] = {}
        if tasks:
            for k, v in tasks.items():
                if v in ("passed", "fail", "todo"):
                    normalized_tasks[str(k).upper()] = v
        if new_state == "passed":
            for tag, _rel, _fn in lab_meta.get("targets", []):
                normalized_tasks[str(tag).upper()] = "passed"
        with self._lock:
            self.data[lab_id] = {
                "state": new_state,
                "fingerprint": fp,
                "passed": int(passed),
                "total": int(total),
                "timed_out": bool(timed_out),
                "tasks": normalized_tasks,
                "updated_at": int(time.time()),
            }
            self.save()
        return new_state

    def graduate_if_passed(self, lab_meta: dict[str, Any]) -> bool:
        if self.effective_state(lab_meta) != "passed":
            return False
        lab_id = lab_meta["id"]
        with self._lock:
            entry = self.data.get(lab_id)
            if not isinstance(entry, dict):
                return False
            entry["state"] = "archived"
            entry["updated_at"] = int(time.time())
            self.save()
            return True


def kill_process_tree(proc: subprocess.Popen[Any]) -> None:
    """Terminate a check subprocess and all its children cleanly on Windows, macOS, and Linux."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                creationflags=no_win,
            )
        except Exception:
            pass
        if proc.poll() is not None:
            return
    else:
        try:
            pgid = os.getpgid(proc.pid)
            if pgid != os.getpgrp():
                os.killpg(pgid, signal.SIGTERM)
                deadline = time.monotonic() + 0.15
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                if proc.poll() is None:
                    os.killpg(pgid, signal.SIGKILL)
                if proc.poll() is not None:
                    return
        except Exception:
            pass
    try:
        proc.kill()
    except OSError:
        pass
