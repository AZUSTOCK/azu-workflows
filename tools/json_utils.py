"""Strict JSON parsing and atomic file writes (Python 3.9+ stdlib only)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def _reject_non_json_constant(value: str):
    raise ValueError(f"Non-JSON numeric constant: {value}")


def strict_json(text: str, *, object_pairs_hook=None):
    """Parse JSON text while rejecting NaN, Infinity, and -Infinity."""
    return json.loads(
        text,
        parse_constant=_reject_non_json_constant,
        object_pairs_hook=object_pairs_hook,
    )


def read_strict_json(path: Path | str, expected_type=None, *, encoding: str = "utf-8", object_pairs_hook=None):
    """Read and parse a strict JSON file with optional top-level type validation."""
    p = Path(path)
    try:
        value = strict_json(p.read_text(encoding=encoding), object_pairs_hook=object_pairs_hook)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read JSON {p}: {exc}") from exc
    if expected_type is not None and not isinstance(value, expected_type):
        raise ValueError(f"Invalid JSON structure in {p}: expected {expected_type.__name__}")
    return value


def atomic_write_text(path: Path | str, text: str, *, encoding: str = "utf-8") -> bool:
    """Atomically write UTF-8 text if content changed; returns True when written."""
    p = Path(path)
    data = text.encode(encoding)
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


def atomic_write_json(path: Path | str, data, *, indent: int = 2) -> bool:
    """Atomically write formatted JSON with trailing newline."""
    rendered = json.dumps(data, ensure_ascii=False, indent=indent) + "\n"
    return atomic_write_text(path, rendered)
