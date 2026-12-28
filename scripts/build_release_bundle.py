"""Build clean Release ZIP bundles (built-in local-tools or generic .release_bundle.json)."""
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
from tools.release_bundle import (  # noqa: E402
    build_generic_release_bundle,
    write_sha256sums,
    write_zip_bytes,
)
from tools.repo_guard import SAFE_ENV_NAMES as ALLOWED_ENV_TEMPLATES  # noqa: E402

ROOT_FILES = (
    "README.md",
    "README.zh-Hant.md",
    "README.ja.md",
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
    "verify_wheel_install.py",
    "update_major_tag.py",
    "log_release.py",
    "sync_version_from_logs.py",
    "site_health_check.py",
    "discord_notify_event.py",
}

EXCLUDED_TOOL_FILES = {
    "i18n_studio.py",
    "i18n_studio.html",
    "I18N_GUIDE.md",
    "I18N_GUIDE.zh-Hant.md",
    "INTEGRATION_GUIDE.md",
    "SELF_HOSTING_GUIDE.md",
    "UI_DESIGN_GUIDE.md",
    "UI_DESIGN_GUIDE.zh-Hant.md",
    "tool_scaffolder.py",
    "tool_scaffolder.html",
    "ui_kit.html",
    ".azu_versions.json",
    ".managed_repos.json",
    "pypi_wizard_state.json",
    ".azu_python",
}

EXCLUDED_FILENAMES = {
    ".DS_Store",
    "Thumbs.db",
}

EXCLUDED_HUB_TOOL_IDS = {"tool-scaffolder", "i18n-studio"}
EXCLUDED_HUB_TASK_IDS = {"unittest", "log_check"}
EXCLUDED_TOOL_GUIDE_FILES = {"tool_scaffolder.md", "tool_scaffolder.zh-Hant.md"}
EXCLUDED_HUB_GUIDE_FILES = {"tools/I18N_GUIDE.md", "tools/I18N_GUIDE.zh-Hant.md", "tools/INTEGRATION_GUIDE.md", "tools/SELF_HOSTING_GUIDE.md", "tools/UI_DESIGN_GUIDE.md", "tools/UI_DESIGN_GUIDE.zh-Hant.md"}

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
    "i18n_studio_assets",
    "tool_scaffolder_assets",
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
    if parts[0] == "tools" and len(parts) == 3 and parts[1] == "guides" and parts[2] in EXCLUDED_TOOL_GUIDE_FILES:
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
                    write_zip_bytes(zf, arc, fpath.read_bytes(), mode=0o755, src=fpath)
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
                    filtered = _filter_hub_config(p.read_text(encoding="utf-8")).encode("utf-8")
                    write_zip_bytes(zf, arcname, filtered, mode=0o644, src=p)
                else:
                    zf.write(p, arcname)
                bundled.append(rel_posix)

        clean_tag = str(version_tag or "").strip()
        if clean_tag and "version.json" not in bundled:
            vdata = (json.dumps({"version": clean_tag}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            write_zip_bytes(zf, _arc("version.json"), vdata, mode=0o644)
            bundled.append("version.json")

    return bundled


def _run_config_mode(args: argparse.Namespace, repo_root: Path) -> list[Path]:
    cfg_path = Path(args.config)
    if not cfg_path.is_absolute() and not cfg_path.is_file():
        cfg_path = repo_root / args.config
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Release bundle config not found: {cfg_path}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    if args.flat:
        cfg["wrap_root_dir"] = False
    out_dir = Path(args.out_dir) if args.out_dir else (repo_root / "dist")
    out_zip = Path(args.out) if args.out else None
    explicit_sha_out = bool(args.sha256_out)
    sha_flag = False if explicit_sha_out else (True if args.sha256 else None)
    res = build_generic_release_bundle(
        repo_root, cfg, out_dir, version_tag=args.tag, out_zip=out_zip, sha256=sha_flag
    )
    zip_p = Path(res["zip_path"])
    print(f"Built {zip_p} ({len(res['files'])} files, {res['size_bytes']} bytes)")
    created = [zip_p]
    if explicit_sha_out:
        sha_p = Path(args.sha256_out).resolve()
        write_sha256sums([zip_p], sha_p)
        print(f"Wrote {sha_p}")
        created.append(sha_p)
    elif res["sha256_path"]:
        sha_p = Path(res["sha256_path"])
        print(f"Wrote {sha_p}")
        created.append(sha_p)
    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Release ZIP bundle for GitHub Release.")
    parser.add_argument("--repo-root", "--root", dest="repo_root", default=str(Path.cwd()), help="Repository root path")
    parser.add_argument("--config", default="", help="Optional path to .release_bundle.json for generic repo bundling")
    parser.add_argument("--tag", default="dev", help="Release tag used in output filename and root folder")
    parser.add_argument("--out", "--output", dest="out", default="", help="Explicit output ZIP path")
    parser.add_argument("--out-dir", default="", help="Output directory when using --config (default: <repo>/dist)")
    parser.add_argument("--flat", action="store_true", help="Do not wrap files inside a top-level folder")
    parser.add_argument("--sha256", action="store_true", help="Write SHA256SUMS.txt alongside the built ZIP")
    parser.add_argument("--sha256-out", default="", help="Optional explicit output path for SHA256SUMS.txt")
    parser.add_argument("--list-assets-out", default="", help="Optional file to write created artifact paths (one per line)")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    if args.config:
        created = _run_config_mode(args, repo_root)
    else:
        bundle_stem = f"azu-workflows-local-tools-{args.tag}"
        out_path = Path(args.out) if args.out else (repo_root / "dist" / f"{bundle_stem}.zip")
        root_prefix = "" if args.flat else bundle_stem
        bundled = build_local_tools_bundle(repo_root, out_path, root_prefix=root_prefix, version_tag=args.tag)
        print(f"Built {out_path} ({len(bundled)} files, {out_path.stat().st_size} bytes)")
        created = [out_path.resolve()]
        if args.sha256 or args.sha256_out:
            sha_path = Path(args.sha256_out) if args.sha256_out else (out_path.parent / "SHA256SUMS.txt")
            write_sha256sums([out_path], sha_path)
            print(f"Wrote {sha_path}")
            created.append(sha_path.resolve())

    if args.list_assets_out:
        list_p = Path(args.list_assets_out)
        list_p.parent.mkdir(parents=True, exist_ok=True)
        list_p.write_text("\n".join(str(p) for p in created) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
