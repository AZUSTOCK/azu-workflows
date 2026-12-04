"""Unified test runner for azu-workflows with azucout structured reporting & stdlib fallback."""
from __future__ import annotations

import argparse
import os
import sys
import time
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Ensure UTF-8 output on Windows consoles / pipes
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


# ── azucout bridge with zero-dependency visual fallback ─────────────────────
_ANSI = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "cyan": "\033[36m",
    "gray": "\033[90m",
}


def _use_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR") or os.environ.get("AZUCOUT_FORCE_COLOR"):
        return True
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


def _fallback_styled(text: object, *styles: str) -> str:
    s = str(text)
    if not _use_color() or not styles:
        return s
    codes = "".join(_ANSI.get(st, "") for st in styles)
    return f"{codes}{s}{_ANSI['reset']}" if codes else s


class _FallbackCout:
    """Zero-dependency fallback mirroring azucout's stage / timer / table API."""

    def stage(self, title: str, subtitle: str = "", icon_key: str = "") -> None:
        line = "─" * 60
        print(f"\n{_fallback_styled(line, 'cyan')}", flush=True)
        head = f"▶ {title}" + (f"  ({subtitle})" if subtitle else "")
        print(_fallback_styled(head, "cyan", "bold"), flush=True)
        print(_fallback_styled(line, "cyan"), flush=True)

    def info(self, msg: str, icon_key: str = "") -> None:
        print(f"{_fallback_styled('[INFO]', 'cyan', 'bold')} {msg}", flush=True)

    def success(self, msg: str, icon_key: str = "") -> None:
        print(f"{_fallback_styled('[PASS]', 'green', 'bold')} {msg}", flush=True)

    def warn(self, msg: str, icon_key: str = "") -> None:
        print(f"{_fallback_styled('[WARN]', 'yellow', 'bold')} {msg}", flush=True)

    def error(self, msg: str, icon_key: str = "") -> None:
        print(f"{_fallback_styled('[FAIL]', 'red', 'bold')} {msg}", flush=True)

    @contextmanager
    def timer(self, label: str, icon_key: str = ""):
        t0 = time.perf_counter()
        try:
            yield
        finally:
            dt = time.perf_counter() - t0
            self.info(f"{label}: {dt:.2f}s")

    @staticmethod
    def _strip_ansi(s: str) -> str:
        import re
        return re.sub(r"\033\[[0-9;]*m", "", s)

    @classmethod
    def _disp_width(cls, s: str) -> int:
        import unicodedata
        clean = cls._strip_ansi(str(s))
        return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in clean)

    @classmethod
    def _pad(cls, s: str, width: int, align: str = "left") -> str:
        gap = max(0, width - cls._disp_width(s))
        if align == "right":
            return (" " * gap) + s
        return s + (" " * gap)

    def table(
        self,
        headers: list[str],
        rows: list[list[object]],
        title: str = "",
        aligns: list[str] | None = None,
    ) -> None:
        aligns = aligns or ["left"] * len(headers)
        str_rows = [[str(c) for c in r] for r in rows]
        widths = [self._disp_width(h) for h in headers]
        for r in str_rows:
            for i, c in enumerate(r):
                if i < len(widths):
                    widths[i] = max(widths[i], self._disp_width(c))
        if title:
            print(f"\n{_fallback_styled(title, 'bold')}", flush=True)
        top = "┌" + "┬".join("─" * (w + 2) for w in widths) + "┐"
        mid = "├" + "┼".join("─" * (w + 2) for w in widths) + "┤"
        bot = "└" + "┴".join("─" * (w + 2) for w in widths) + "┘"
        hdr = "│" + "│".join(f" {self._pad(h, widths[i], aligns[i])} " for i, h in enumerate(headers)) + "│"
        print(top, flush=True)
        print(hdr, flush=True)
        print(mid, flush=True)
        for r in str_rows:
            line = "│" + "│".join(f" {self._pad(r[i], widths[i], aligns[i])} " for i in range(len(headers))) + "│"
            print(line, flush=True)
        print(bot, flush=True)


def _init_cout(mode: str = "azucout"):
    if mode == "azucout":
        try:
            import azucout  # type: ignore

            c = azucout.Cout()
            if all(callable(getattr(c, m, None)) for m in ("stage", "timer", "table", "success", "error")):
                st_fn = getattr(azucout, "styled", None) or _fallback_styled
                return c, st_fn, f"azucout {getattr(azucout, '__version__', '')}".strip()
        except Exception:
            pass
        return _FallbackCout(), _fallback_styled, f"built-in table (azucout not installed in Python {sys.version_info.major}.{sys.version_info.minor})"
    return _FallbackCout(), _fallback_styled, "built-in table"


cout, styled, BACKEND_TAG = _init_cout("azucout")


class CoutTestResult(unittest.TestResult):
    """Per-module timing & status collector with clean azucout progress output."""

    def __init__(self) -> None:
        super().__init__()
        self.module_stats: dict[str, dict] = {}
        self._test_t0: float = 0.0

    def _mod_key(self, test: unittest.TestCase) -> str:
        return test.__class__.__module__.split(".")[-1]

    def _bucket(self, test: unittest.TestCase) -> dict:
        key = self._mod_key(test)
        return self.module_stats.setdefault(key, {"ok": 0, "skip": 0, "fail": 0, "err": 0, "time": 0.0})

    def startTest(self, test: unittest.TestCase) -> None:
        super().startTest(test)
        self._test_t0 = time.perf_counter()

    def _record_time(self, test: unittest.TestCase) -> float:
        dt = time.perf_counter() - self._test_t0
        self._bucket(test)["time"] += dt
        return dt

    def addSuccess(self, test: unittest.TestCase) -> None:
        super().addSuccess(test)
        dt = self._record_time(test)
        self._bucket(test)["ok"] += 1
        print(f"  {styled('OK  ', 'green', 'bold')} {test.id()} {styled(f'({dt:.2f}s)', 'gray')}", flush=True)

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:
        super().addSkip(test, reason)
        self._record_time(test)
        self._bucket(test)["skip"] += 1
        print(f"  {styled('SKIP', 'yellow', 'bold')} {test.id()} ({reason})", flush=True)

    def addFailure(self, test: unittest.TestCase, err) -> None:
        super().addFailure(test, err)
        dt = self._record_time(test)
        self._bucket(test)["fail"] += 1
        print(f"  {styled('FAIL', 'red', 'bold')} {test.id()} {styled(f'({dt:.2f}s)', 'gray')}", flush=True)

    def addError(self, test: unittest.TestCase, err) -> None:
        super().addError(test, err)
        dt = self._record_time(test)
        self._bucket(test)["err"] += 1
        print(f"  {styled('ERR ', 'red', 'bold')} {test.id()} {styled(f'({dt:.2f}s)', 'gray')}", flush=True)


def main(argv: list[str] | None = None) -> int:
    global cout, styled, BACKEND_TAG
    ap = argparse.ArgumentParser(description="Run azu-workflows unit tests with selectable output format.")
    ap.add_argument(
        "--output",
        choices=("azucout", "table", "unittest"),
        default=os.environ.get("AZU_TEST_OUTPUT", "azucout").strip().lower() or "azucout",
        help="Output renderer: azucout (default, graceful fallback), table (built-in table), or unittest (stdlib).",
    )
    args, _ = ap.parse_known_args(argv)
    mode = args.output if args.output in ("azucout", "table", "unittest") else "azucout"

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(ROOT / "tests"), pattern="test_*.py")

    if mode == "unittest":
        print(f"[Output: unittest] Tests dir: {ROOT / 'tests'}", flush=True)
        res = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
        return 0 if res.wasSuccessful() else 1

    cout, styled, BACKEND_TAG = _init_cout(mode)
    cout.stage("AZU-WORKFLOWS UNIT TESTS", f"Engine: {BACKEND_TAG}", icon_key="rocket")

    total_tests = suite.countTestCases()
    cout.info(f"Tests dir: {ROOT / 'tests'} | Discovered {total_tests} test(s)")

    result = CoutTestResult()
    with cout.timer("Total Duration", icon_key="timer"):
        suite.run(result)

    rows = []
    for mod in sorted(result.module_stats):
        st = result.module_stats[mod]
        rows.append([
            mod,
            styled(st["ok"], "green", "bold") if st["ok"] else styled(0, "gray"),
            styled(st["skip"], "yellow") if st["skip"] else styled(0, "gray"),
            styled(st["fail"], "red", "bold") if st["fail"] else styled(0, "gray"),
            styled(st["err"], "red", "bold") if st["err"] else styled(0, "gray"),
            f"{st['time']:.2f}s",
        ])

    cout.table(
        headers=["Module", "Passed", "Skipped", "Failed", "Errors", "Duration"],
        rows=rows,
        title="Module Summary",
        aligns=["left", "right", "right", "right", "right", "right"],
    )

    if result.failures or result.errors:
        cout.stage("FAILURES & ERRORS", icon_key="error")
        for test, tb in result.failures + result.errors:
            cout.error(test.id())
            print(tb, flush=True)
        cout.error(
            f"Ran {result.testsRun} test(s): {len(result.failures)} failed, {len(result.errors)} errors, {len(result.skipped)} skipped"
        )
        return 1

    cout.success(
        f"All {result.testsRun} test(s) passed ({len(result.skipped)} skipped)",
        icon_key="party",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
