"""Build a clean external-user local tools ZIP bundle for GitHub Release assets."""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

ROOT_FILES = (
    "README.md",
    "README.zh-Hant.md",
    "LICENSE",
    "LICENSE.md",
    "azu_hub.bat",
    "azu_version_log.bat",
    "embed_studio.bat",
    "init_workflow.bat",
)

INCLUDE_DIRS = ("scripts", "tools", "docs", "examples")

EXCLUDED_TOOL_FILES = {
    "i18n_studio.py",
    "i18n_studio.html",
    "I18N_GUIDE.md",
    "tool_scaffolder.py",
    "tool_scaffolder.html",
    ".managed_repos.json",
}

EXCLUDED_HUB_TOOL_IDS = {"tool-scaffolder", "i18n-studio"}

EXCLUDED_DIR_NAMES = {"__pycache__", ".backups", ".pytest_cache", ".venv"}


def _should_exclude(rel: Path) -> bool:
    parts = rel.parts
    if any(p in EXCLUDED_DIR_NAMES for p in parts):
        return True
    if rel.suffix in (".pyc", ".pyo"):
        return True
    if parts[0] == "tools" and len(parts) == 2 and parts[1] in EXCLUDED_TOOL_FILES:
        return True
    if len(parts) >= 2 and parts[0] == "examples" and parts[1] == "azustock.github.io":
        return True
    return False


def _filter_hub_config(raw_text: str) -> str:
    data = json.loads(raw_text)
    if isinstance(data, dict) and isinstance(data.get("tools"), list):
        data["tools"] = [
            t for t in data["tools"]
            if isinstance(t, dict) and t.get("id") not in EXCLUDED_HUB_TOOL_IDS
        ]
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def build_local_tools_bundle(repo_root: Path, out_zip: Path) -> list[str]:
    """Package external-user local tools and runtime scripts into out_zip."""
    repo_root = Path(repo_root).resolve()
    out_zip = Path(out_zip).resolve()
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    bundled: list[str] = []

    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in ROOT_FILES:
            fpath = repo_root / fname
            if fpath.is_file():
                zf.write(fpath, fname)
                bundled.append(fname)

        for dname in INCLUDE_DIRS:
            dpath = repo_root / dname
            if not dpath.is_dir():
                continue
            for p in sorted(dpath.rglob("*")):
                if not p.is_file():
                    continue
                rel = p.relative_to(repo_root)
                if _should_exclude(rel):
                    continue
                arcname = rel.as_posix()
                if arcname == "tools/hub_config.json":
                    zf.writestr(arcname, _filter_hub_config(p.read_text(encoding="utf-8")))
                else:
                    zf.write(p, arcname)
                bundled.append(arcname)

    return bundled


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build external-user local tools ZIP bundle for GitHub Release.")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parent.parent), help="Repository root path")
    parser.add_argument("--tag", default="dev", help="Release tag used in default output filename")
    parser.add_argument("--out", default="", help="Output ZIP path")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    out_path = Path(args.out) if args.out else (repo_root / "dist" / f"azu-workflows-local-tools-{args.tag}.zip")
    bundled = build_local_tools_bundle(repo_root, out_path)
    print(f"Built {out_path} ({len(bundled)} files, {out_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
