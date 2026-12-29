"""Allow `python -m azu_workflows` to invoke the unified `azu` CLI."""

from __future__ import annotations

try:
    from azu_workflows.tools.cli import main
except ModuleNotFoundError as _exc:
    if getattr(_exc, "name", "") in ("azu_workflows.tools", "azu_workflows.tools.cli"):
        from tools.cli import main
    else:
        raise

if __name__ == "__main__":
    raise SystemExit(main())
