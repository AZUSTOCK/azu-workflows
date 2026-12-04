"""Incremental build cache helpers: content hashing, file lock, and atomic writes (stdlib only)."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile


def _is_pid_alive(pid: int) -> bool:
    """Return True if a process with the given PID is currently running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return ctypes.GetLastError() == 5  # ERROR_ACCESS_DENIED => alive
            try:
                exit_code = ctypes.c_ulong(0)
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return exit_code.value == STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _try_clear_stale_lock(p: Path) -> tuple[bool, int | None]:
    """Remove lock file if its recorded PID is no longer alive. Returns (cleared, pid)."""
    import time
    raw = ""
    for attempt in range(2):
        try:
            raw = p.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            return True, None
        except OSError:
            return False, None
        if raw or attempt == 1:
            break
        time.sleep(0.05)
    pid: int | None = None
    try:
        data = json.loads(raw) if raw else {}
        if isinstance(data, dict) and isinstance(data.get("pid"), int):
            pid = data["pid"]
    except (ValueError, TypeError):
        pid = None
    if pid is not None and _is_pid_alive(pid):
        return False, pid
    try:
        p.unlink(missing_ok=True)
        return True, pid
    except OSError:
        return False, pid


@contextmanager
def file_lock(path: Path | str, label: str = "Build"):
    """Exclusive PID lock file context manager with automatic stale-lock recovery."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = None
    for attempt in range(2):
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError as exc:
            cleared, holder_pid = _try_clear_stale_lock(p)
            if cleared and attempt == 0:
                continue
            pid_note = f" (PID {holder_pid})" if holder_pid else ""
            raise RuntimeError(f"{label} is already running{pid_note}; remove lock file if stale: {p}") from exc
    assert fd is not None
    identity = os.fstat(fd)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"pid": os.getpid()}, stream)
            stream.flush()
        yield
    finally:
        try:
            cur = p.stat()
            if (cur.st_dev, cur.st_ino) == (identity.st_dev, identity.st_ino):
                p.unlink()
        except FileNotFoundError:
            pass


def stat_key(path: Path | str) -> tuple:
    st = Path(path).stat()
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def sha256_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write(path: Path | str, content: str | bytes) -> bool:
    """Write bytes/text atomically if changed; returns True when written."""
    p = Path(path)
    data = content.encode("utf-8") if isinstance(content, str) else content
    if p.is_file() and p.read_bytes() == data:
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(p.parent), prefix=f".{p.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
        os.replace(tmp_path, p)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return True
