"""Build a clean external-user local tools ZIP bundle for GitHub Release assets."""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.hub_server import renumber_hub_entries  # noqa: E402
from tools.repo_guard import SAFE_ENV_NAMES as ALLOWED_ENV_TEMPLATES  # noqa: E402

ROOT_FILES = (
    "README.md",
    "README.zh-Hant.md",
    "LICENSE",
    "LICENSE.md",
    "requirements-optional.txt",
    "azu_hub.bat",
    "azu_version_log.bat",
    "embed_studio.bat",
    "init_workflow.bat",
    "azu_hub.sh",
    "azu_version_log.sh",
    "embed_studio.sh",
    "init_workflow.sh",
)

INCLUDE_DIRS = ("scripts", "tools", "docs", "examples")

EXCLUDED_SCRIPT_FILES = {
    "build_release_bundle.py",
    "verify_distributions.py",
    "log_release.py",
    "sync_version_from_logs.py",
}

EXCLUDED_TOOL_FILES = {
    "i18n_studio.py",
    "i18n_studio.html",
    "I18N_GUIDE.md",
    "INTEGRATION_GUIDE.md",
    "SELF_HOSTING_GUIDE.md",
    "tool_scaffolder.py",
    "tool_scaffolder.html",
    ".azu_versions.json",
    ".managed_repos.json",
    ".azu_python",
}

EXCLUDED_FILENAMES = {
    ".DS_Store",
    "Thumbs.db",
}

EXCLUDED_HUB_TOOL_IDS = {"tool-scaffolder", "i18n-studio"}
EXCLUDED_HUB_TASK_IDS = {"unittest", "log_check"}
EXCLUDED_HUB_GUIDE_FILES = {"tools/I18N_GUIDE.md", "tools/INTEGRATION_GUIDE.md", "tools/SELF_HOSTING_GUIDE.md"}

EXCLUDED_DIR_NAMES = {
    "__pycache__",
    ".backups",
    "backups",
    ".azu-backups",
    ".cache",
    ".pytest_cache",
    ".venv",
    "venv",
    "node_modules",
}


def _should_exclude(rel: Path) -> bool:
    parts = rel.parts
    if any(p in EXCLUDED_DIR_NAMES for p in parts):
        return True
    name = rel.name
    if name in EXCLUDED_FILENAMES:
        return True
    if (name == ".env" or name.startswith(".env.")) and name not in ALLOWED_ENV_TEMPLATES:
        return True
    if rel.suffix in (".pyc", ".pyo"):
        return True
    if parts[0] == "scripts" and len(parts) == 2 and parts[1] in EXCLUDED_SCRIPT_FILES:
        return True
    if parts[0] == "tools" and len(parts) == 2 and parts[1] in EXCLUDED_TOOL_FILES:
        return True
    if len(parts) >= 2 and parts[0] == "examples" and parts[1] == "azustock.github.io":
        return True
    return False


def _filter_hub_config(raw_text: str) -> str:
    data = json.loads(raw_text)
    if isinstance(data, dict):
        tools = [
            dict(t) for t in data["tools"]
            if isinstance(t, dict) and t.get("id") not in EXCLUDED_HUB_TOOL_IDS
        ] if isinstance(data.get("tools"), list) else None
        tasks = [
            dict(t) for t in data["tasks"]
            if isinstance(t, dict) and t.get("id") not in EXCLUDED_HUB_TASK_IDS
        ] if isinstance(data.get("tasks"), list) else None
        renumber_hub_entries(tools or [], tasks or [])
        if tools is not None:
            data["tools"] = tools
        if tasks is not None:
            data["tasks"] = tasks
        if isinstance(data.get("guides"), list):
            data["guides"] = [
                g for g in data["guides"]
                if isinstance(g, dict) and g.get("file") not in EXCLUDED_HUB_GUIDE_FILES
            ]
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def build_local_tools_bundle(repo_root: Path, out_zip: Path, *, root_prefix: str = "", version_tag: str = "") -> list[str]:
    """Package external-user local tools and runtime scripts into out_zip.

    When *root_prefix* is given (e.g. ``azu-workflows-local-tools-U0.0.1``),
    every archive member is wrapped under ``<root_prefix>/``.
    """
    repo_root = Path(repo_root).resolve()
    out_zip = Path(out_zip).resolve()
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    prefix = root_prefix.strip().strip("/")
    bundled: list[str] = []

    def _arc(rel_posix: str) -> str:
        return f"{prefix}/{rel_posix}" if prefix else rel_posix

    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in ROOT_FILES:
            fpath = repo_root / fname
            if fpath.is_file():
                arc = _arc(fname)
                if fname.endswith(".sh"):
                    zi = zipfile.ZipInfo.from_file(fpath, arc)
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    zi.external_attr = (0o100755 << 16)
                    zf.writestr(zi, fpath.read_bytes())
                else:
                    zf.write(fpath, arc)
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
                rel_posix = rel.as_posix()
                arcname = _arc(rel_posix)
                if rel_posix == "tools/hub_config.json":
                    zf.writestr(arcname, _filter_hub_config(p.read_text(encoding="utf-8")))
                else:
                    zf.write(p, arcname)
                bundled.append(rel_posix)

        clean_tag = str(version_tag or "").strip()
        if clean_tag and "version.json" not in bundled:
            zf.writestr(_arc("version.json"), json.dumps({"version": clean_tag}, ensure_ascii=False, indent=2) + "\n")
            bundled.append("version.json")

    return bundled


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build external-user local tools ZIP bundle for GitHub Release.")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parent.parent), help="Repository root path")
    parser.add_argument("--tag", default="dev", help="Release tag used in default output filename and root folder")
    parser.add_argument("--out", default="", help="Output ZIP path")
    parser.add_argument("--flat", action="store_true", help="Do not wrap files inside a top-level folder")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    bundle_stem = f"azu-workflows-local-tools-{args.tag}"
    out_path = Path(args.out) if args.out else (repo_root / "dist" / f"{bundle_stem}.zip")
    root_prefix = "" if args.flat else bundle_stem
    bundled = build_local_tools_bundle(repo_root, out_path, root_prefix=root_prefix, version_tag=args.tag)
    print(f"Built {out_path} ({len(bundled)} files, {out_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
