#!/usr/bin/env python3
"""Repo Docs Studio — README & LICENSE generator with GitHub SPDX API cache and safe diff writes."""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from http import HTTPStatus
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from tools import diff_utils, tool_runtime  # noqa: E402

REPO_DOCS_HTML = TOOLS_DIR / "repo_docs_studio.html"
LICENSE_CATALOG_PATH = TOOLS_DIR / "license_templates.json"

_TREE_SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "node_modules", ".venv", "venv", "env", ".env", "dist", "build", ".azu-backups",
    ".idea", ".vscode", "htmlcov", ".tox", ".eggs",
})

_GITHUB_API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "AZUSTOCK-AzuWorkflows-RepoDocsStudio/1.0",
}

_MARKER_RE_CACHE: dict[str, re.Pattern[str]] = {}


def _license_cache_dir() -> Path:
    import paths as _azu_paths
    return _azu_paths.get_cache_dir("licenses")


def load_builtin_licenses() -> list[dict]:
    """Load the bundled SPDX license catalog from tools/license_templates.json."""
    if not LICENSE_CATALOG_PATH.is_file():
        return []
    try:
        data = json.loads(LICENSE_CATALOG_PATH.read_text(encoding="utf-8"))
        items = data.get("licenses")
        return list(items) if isinstance(items, list) else []
    except (OSError, ValueError, json.JSONDecodeError):
        return []


def _normalize_license_key(key: str, *, default: str = "") -> str:
    return re.sub(r"[^a-zA-Z0-9._-]", "", str(key or "").strip().lower()) or default


def _read_cached_license(key: str) -> dict | None:
    safe_key = _normalize_license_key(key)
    if not safe_key:
        return None
    fp = _license_cache_dir() / f"{safe_key}.json"
    if not fp.is_file():
        return None
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("body"):
            return data
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def _write_cached_license(key: str, payload: dict) -> None:
    safe_key = _normalize_license_key(key)
    if not safe_key:
        return
    try:
        cdir = _license_cache_dir()
        cdir.mkdir(parents=True, exist_ok=True)
        tool_runtime.atomic_write_text(
            cdir / f"{safe_key}.json",
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        )
    except OSError:
        return


def _gh_or_urllib_json(api_path: str, *, timeout: float = 8.0) -> dict | list:
    """Fetch GitHub REST JSON via gh CLI if available, falling back to urllib."""
    gh_bin = shutil.which("gh")
    if gh_bin:
        try:
            proc = subprocess.run(
                [gh_bin, "api", api_path],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return json.loads(proc.stdout)
        except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
            pass
    url = f"https://api.github.com{api_path}"
    req = urllib.request.Request(url, headers=_GITHUB_API_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_github_licenses_list() -> list[dict]:
    """Fetch the full GitHub SPDX license catalog."""
    raw = _gh_or_urllib_json("/licenses")
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("key"):
            continue
        out.append({
            "key": str(item.get("key", "")).lower(),
            "spdx_id": str(item.get("spdx_id") or item.get("key") or ""),
            "name": str(item.get("name") or item.get("spdx_id") or item.get("key") or ""),
            "remote": True,
        })
    return out


def get_license_detail(key: str, *, allow_remote: bool = True) -> dict:
    """Return full SPDX license detail from builtin catalog, local cache, or GitHub API."""
    norm_key = _normalize_license_key(key, default="mit")
    builtin_map = {str(x.get("key", "")).lower(): dict(x) for x in load_builtin_licenses()}
    entry = builtin_map.get(norm_key)

    cached = _read_cached_license(norm_key)
    if cached and cached.get("body"):
        merged = dict(entry or {})
        merged.update(cached)
        merged["cached"] = True
        return merged

    if entry and entry.get("body"):
        entry["cached"] = False
        return entry

    if allow_remote:
        try:
            raw = _gh_or_urllib_json(f"/licenses/{norm_key}")
            if isinstance(raw, dict) and raw.get("body"):
                detail = {
                    "key": str(raw.get("key") or norm_key).lower(),
                    "spdx_id": str(raw.get("spdx_id") or (entry or {}).get("spdx_id") or norm_key.upper()),
                    "name": str(raw.get("name") or (entry or {}).get("name") or norm_key),
                    "summary": str((entry or {}).get("summary") or raw.get("description") or ""),
                    "permissions": list(raw.get("permissions") or (entry or {}).get("permissions") or []),
                    "conditions": list(raw.get("conditions") or (entry or {}).get("conditions") or []),
                    "limitations": list(raw.get("limitations") or (entry or {}).get("limitations") or []),
                    "body": str(raw.get("body") or ""),
                    "source": "github_api",
                }
                _write_cached_license(norm_key, detail)
                return detail
        except Exception as exc:
            if entry:
                entry["fetch_error"] = str(exc)
                return entry
            raise RuntimeError(f"無法從 GitHub 載入授權 {norm_key}: {exc}") from exc

    if entry:
        return entry
    raise ValueError(f"Unknown license key: {norm_key}")


def render_license_text(template_body: str, *, year: str, fullname: str) -> str:
    """Fill standard GitHub/SPDX copyright placeholders."""
    yr = str(year or datetime.datetime.now().year).strip()
    holder = str(fullname or "Author").strip()
    txt = str(template_body or "")
    for pat, repl in (
        (r"\[year\]", yr),
        (r"\[yyyy\]", yr),
        (r"<year>", yr),
        (r"\[fullname\]", holder),
        (r"\[name of copyright owner\]", holder),
        (r"<name of author>", holder),
    ):
        txt = re.sub(pat, lambda _m, r=repl: r, txt, flags=re.IGNORECASE)
    if txt and not txt.endswith("\n"):
        txt += "\n"
    return txt


def _detect_existing_license(root: Path, current_year: int) -> dict:
    for name in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
        fp = root / name
        if fp.is_file():
            try:
                head = fp.read_text(encoding="utf-8", errors="replace")[:4000]
            except OSError:
                head = ""
            spdx = "Custom"
            low = head.lower()
            if "mit license" in low or "permission is hereby granted, free of charge" in low:
                spdx = "MIT"
            elif "apache license" in low and "version 2.0" in low:
                spdx = "Apache-2.0"
            elif "gnu general public license" in low and "version 3" in low:
                spdx = "GPL-3.0"
            elif "mozilla public license" in low and "2.0" in low:
                spdx = "MPL-2.0"
            elif "redistribution and use in source and binary forms" in low:
                spdx = "BSD-3-Clause"
            elif "unlicense" in low or "dedicated to the public domain" in low:
                spdx = "Unlicense"
            elif "cc0 1.0" in low:
                spdx = "CC0-1.0"
            elif "attribution 4.0 international" in low:
                spdx = "CC-BY-4.0"

            year_m = re.search(
                r"copyright\s*(?:\(c\)|©)?\s*(\d{4})(?:\s*[-–]\s*(\d{4}))?([^\r\n]*)",
                head,
                re.IGNORECASE,
            )
            year_start = int(year_m.group(1)) if year_m else None
            year_end = int(year_m.group(2)) if (year_m and year_m.group(2)) else year_start
            holder = ""
            if year_m and year_m.group(3):
                raw_holder = year_m.group(3).strip(" ,.-—–	")
                if raw_holder and len(raw_holder) <= 80 and not raw_holder.lower().startswith("all rights"):
                    holder = raw_holder
            year_range = ""
            if year_start and year_end and year_end > year_start:
                year_range = f"{year_start}-{year_end}"
            elif year_start:
                year_range = str(year_start)
            suggested_year = str(current_year)
            if year_start and year_start < current_year:
                suggested_year = f"{year_start}-{current_year}"
            return {
                "exists": True,
                "path": name,
                "spdx_id": spdx,
                "holder": holder,
                "year_range": year_range,
                "year_outdated": bool(year_end and year_end < current_year),
                "suggested_year": suggested_year,
            }
    return {
        "exists": False,
        "path": "LICENSE",
        "spdx_id": "",
        "holder": "",
        "year_range": "",
        "year_outdated": False,
        "suggested_year": str(current_year),
    }


def _detect_stack_and_meta(root: Path) -> dict:
    stack = "generic"
    description = ""
    project_name = root.name
    has_tests = (root / "tests").is_dir()

    pyproject = root / "pyproject.toml"
    pkg_json = root / "package.json"
    wf_dir = root / ".github" / "workflows"
    workflows = sorted(p.name for p in wf_dir.glob("*.y*ml")) if wf_dir.is_dir() else []

    if pyproject.is_file():
        stack = "python"
        txt = pyproject.read_text(encoding="utf-8", errors="replace")
        m_name = re.search(r'^\s*name\s*=\s*["\']([^"\']+)["\']', txt, re.MULTILINE)
        m_desc = re.search(r'^\s*description\s*=\s*["\']([^"\']+)["\']', txt, re.MULTILINE)
        if m_name:
            project_name = m_name.group(1).strip()
        if m_desc:
            description = m_desc.group(1).strip()
    elif pkg_json.is_file():
        stack = "node"
        try:
            pj = json.loads(pkg_json.read_text(encoding="utf-8"))
            if pj.get("name"):
                project_name = str(pj["name"]).strip()
            if pj.get("description"):
                description = str(pj["description"]).strip()
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    elif workflows and any(w.startswith("reusable-") for w in workflows):
        stack = "workflow"
    elif (root / "index.html").is_file():
        stack = "static"
    elif (root / "tools").is_dir() and any((root / "tools").glob("*.py")):
        stack = "python"

    rc_tag, out_tag, _ = tool_runtime.run_git(root, ["describe", "--tags", "--abbrev=0"], timeout=5)
    latest_tag = out_tag.strip() if rc_tag == 0 else ""
    return {
        "stack": stack,
        "project_name": project_name,
        "description": description,
        "workflows": workflows,
        "has_tests": has_tests,
        "latest_tag": latest_tag,
        "has_pypi": bool(pyproject.is_file() or any("pypi" in w.lower() for w in workflows)),
        "has_pages": bool(any("pages" in w.lower() for w in workflows)),
    }


def detect_repo_docs_context(root: Path) -> dict:
    """Auto-detect repository metadata, existing README/LICENSE, workflows, and defaults."""
    base = Path(root).resolve()
    now_year = datetime.datetime.now().year
    raw_slug = tool_runtime.detect_github_slug(base)
    repo_slug = raw_slug if "/" in raw_slug else ""
    owner = repo_slug.split("/", 1)[0] if repo_slug else ""
    git_user = str((tool_runtime.get_repo_git_author(base) or {}).get("name") or "").strip()
    meta = _detect_stack_and_meta(base)
    lic_info = _detect_existing_license(base, now_year)

    readme_path = base / "README.md"
    readme_txt = readme_path.read_text(encoding="utf-8", errors="replace") if readme_path.is_file() else ""
    has_markers = bool(re.search(r"<!--\s*azu:[a-z0-9_-]+:start\s*-->", readme_txt, re.IGNORECASE))
    detected_langs: list[str] = []
    try:
        for fp in sorted(base.glob("README.*.md")):
            code = fp.name[len("README."):-len(".md")]
            if code and _LANG_CODE_RE.match(code) and code not in detected_langs:
                detected_langs.append(code)
    except OSError:
        pass
    has_zh_readme = "zh-Hant" in detected_langs or (base / "README.zh-Hant.md").is_file()
    imported_readme: dict[str, dict] = {}
    if readme_txt.strip():
        parsed_en = parse_existing_readme(readme_txt)
        if parsed_en:
            imported_readme["en"] = parsed_en
    for code in detected_langs:
        lfp = base / f"README.{code}.md"
        if lfp.is_file():
            try:
                ltxt = lfp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                ltxt = ""
            if ltxt.strip():
                parsed_l = parse_existing_readme(ltxt)
                if parsed_l:
                    imported_readme[code] = parsed_l

    return {
        "ok": True,
        "target_dir": str(base),
        "project_name": meta["project_name"],
        "repo_slug": repo_slug,
        "owner": owner,
        "author": owner or git_user or lic_info.get("holder") or "Author",
        "year": lic_info["suggested_year"],
        "current_year": now_year,
        "stack": meta["stack"],
        "description": meta["description"],
        "workflows": meta["workflows"],
        "has_tests": meta["has_tests"],
        "has_pypi": meta["has_pypi"],
        "has_pages": meta["has_pages"],
        "has_contributing": (base / "CONTRIBUTING.md").is_file(),
        "has_changelog": (base / "CHANGELOG.md").is_file() or (base / "logs").is_dir(),
        "latest_tag": meta["latest_tag"],
        "existing_license": lic_info,
        "existing_readme": {
            "exists": readme_path.is_file(),
            "path": "README.md",
            "has_azu_markers": has_markers,
            "has_zh_readme": has_zh_readme,
            "detected_langs": detected_langs,
        },
        "imported_readme": imported_readme,
    }


def build_directory_tree(root: Path, *, max_depth: int = 2, max_entries: int = 45) -> str:
    """Build a clean directory tree string suitable for embedding in README.md."""
    base = Path(root).resolve()
    lines = [f"{base.name}/"]
    count = 0
    truncated = False

    def _walk(cur: Path, prefix: str, depth: int) -> None:
        nonlocal count, truncated
        if depth > max_depth or truncated:
            return
        try:
            entries = sorted(
                (p for p in cur.iterdir() if p.name not in _TREE_SKIP_DIRS and not p.name.startswith(".DS_Store")),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return
        for idx, p in enumerate(entries):
            if count >= max_entries:
                truncated = True
                return
            is_last = idx == len(entries) - 1
            branch = "└── " if is_last else "├── "
            suffix = "/" if p.is_dir() else ""
            lines.append(f"{prefix}{branch}{p.name}{suffix}")
            count += 1
            if p.is_dir() and depth < max_depth:
                ext = "    " if is_last else "│   "
                _walk(p, prefix + ext, depth + 1)

    _walk(base, "", 1)
    if truncated:
        lines.append("└── …")
    return "\n".join(lines)


_README_LANG_META: dict[str, dict[str, str]] = {
    "en": {
        "label": "English",
        "features": "## Features",
        "install": "## Installation & Quick Start",
        "tree": "## Project Structure",
        "dev": "## Development & Testing",
        "license": "## License",
        "usage": "## Usage & Examples",
        "config": "## Configuration",
        "contributing": "## Contributing",
        "changelog": "## Changelog",
        "roadmap": "## Roadmap",
        "faq": "## FAQ",
    },
    "zh-Hant": {
        "label": "繁體中文",
        "features": "## 特色亮點",
        "install": "## 安裝與快速開始",
        "tree": "## 目錄結構",
        "dev": "## 開發與測試",
        "license": "## 授權條款",
        "usage": "## 使用範例",
        "config": "## 設定與環境變數",
        "contributing": "## 貢獻指南",
        "changelog": "## 版本紀錄",
        "roadmap": "## 路線圖",
        "faq": "## 常見問題",
    },
    "zh-Hans": {
        "label": "简体中文",
        "features": "## 特色亮点",
        "install": "## 安装与快速开始",
        "tree": "## 目录结构",
        "dev": "## 开发与测试",
        "license": "## 开源协议",
        "usage": "## 使用示例",
        "config": "## 配置与环境变量",
        "contributing": "## 贡献指南",
        "changelog": "## 更新日志",
        "roadmap": "## 路线图",
        "faq": "## 常见问题",
    },
    "ja": {
        "label": "日本語",
        "features": "## 主な機能",
        "install": "## インストールとクイックスタート",
        "tree": "## ディレクトリ構成",
        "dev": "## 開発とテスト",
        "license": "## ライセンス",
        "usage": "## 使い方",
        "config": "## 設定と環境変数",
        "contributing": "## コントリビューション",
        "changelog": "## 変更履歴",
        "roadmap": "## ロードマップ",
        "faq": "## よくある質問",
    },
    "ko": {
        "label": "한국어",
        "features": "## 주요 기능",
        "install": "## 설치 및 빠른 시작",
        "tree": "## 프로젝트 구조",
        "dev": "## 개발 및 테스트",
        "license": "## 라이선스",
        "usage": "## 사용 예시",
        "config": "## 설정 및 환경 변수",
        "contributing": "## 기여 가이드",
        "changelog": "## 변경 이력",
        "roadmap": "## 로드맵",
        "faq": "## 자주 묻는 질문",
    },
}

_LANG_CODE_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")


def _normalize_readme_langs(cfg: dict) -> list[str]:
    """Resolve ordered, deduplicated README language list (extensible + bilingual backward-compat)."""
    raw = cfg.get("languages")
    langs: list[str] = []
    if isinstance(raw, list) and raw:
        for item in raw:
            code = str(item or "").strip()
            if code and _LANG_CODE_RE.match(code) and code not in langs:
                langs.append(code)
    if not langs:
        if cfg.get("bilingual"):
            langs = ["en", "zh-Hant"]
        else:
            primary = str(cfg.get("primary_lang") or "zh-Hant").strip()
            langs = [primary if _LANG_CODE_RE.match(primary) else "en"]
    return langs


def _lang_meta(lang: str) -> dict[str, str]:
    if lang in _README_LANG_META:
        return _README_LANG_META[lang]
    low = lang.lower()
    for k, v in _README_LANG_META.items():
        if k.lower() == low:
            return v
    base = dict(_README_LANG_META["en"])
    base["label"] = lang
    return base


def _readme_filename_for_lang(lang: str, idx: int) -> str:
    return "README.md" if idx == 0 else f"README.{lang}.md"


def _build_lang_switcher(langs: list[str], current_lang: str) -> str:
    if len(langs) <= 1:
        return ""
    links: list[str] = []
    for idx, code in enumerate(langs):
        lbl = _lang_meta(code)["label"]
        fname = _readme_filename_for_lang(code, idx)
        if code.lower() == current_lang.lower():
            links.append(f"**{lbl}**")
        else:
            links.append(f"[{lbl}]({fname})")
    return " | ".join(links)


def _wrap_marker(block_id: str, content: str) -> str:
    body = content.strip("\n")
    return f"<!-- azu:{block_id}:start -->\n{body}\n<!-- azu:{block_id}:end -->"


def _build_badges_md(cfg: dict) -> str:
    slug = str(cfg.get("repo_slug") or "").strip()
    spdx = str(cfg.get("license_spdx") or "MIT").strip()
    badges_sel = set(cfg.get("badges") or [])
    items: list[str] = []
    if "license" in badges_sel and spdx:
        safe_spdx = spdx.replace("-", "--")
        if slug:
            items.append(f"[![License](https://img.shields.io/badge/license-{safe_spdx}-blue.svg)](LICENSE)")
        else:
            items.append(f"![License](https://img.shields.io/badge/license-{safe_spdx}-blue.svg)")
    if slug:
        if "release" in badges_sel:
            items.append(f"[![Release](https://img.shields.io/github/v/release/{slug}?include_prereleases)](https://github.com/{slug}/releases)")
        if "ci" in badges_sel:
            wf = str(cfg.get("ci_workflow") or "").strip()
            if wf:
                items.append(f"[![CI](https://github.com/{slug}/actions/workflows/{wf}/badge.svg)](https://github.com/{slug}/actions/workflows/{wf})")
            else:
                items.append(f"[![Actions](https://img.shields.io/github/actions/workflow/status/{slug}/ci.yml)](https://github.com/{slug}/actions)")
        if "pypi" in badges_sel:
            pkg = str(cfg.get("project_name") or slug.split("/")[-1]).strip()
            items.append(f"[![PyPI](https://img.shields.io/pypi/v/{pkg})](https://pypi.org/project/{pkg}/)")
        if "pages" in badges_sel:
            owner, repo = slug.split("/", 1)
            items.append(f"[![Pages](https://img.shields.io/badge/docs-GitHub%20Pages-0ea5e9)](https://{owner.lower()}.github.io/{repo}/)")
    return " ".join(items)


def _lang_content_map(cfg: dict, lang: str) -> dict:
    lc = cfg.get("lang_content")
    if not isinstance(lc, dict):
        return {}
    if isinstance(lc.get(lang), dict):
        return lc[lang]
    low = lang.lower()
    for k, v in lc.items():
        if str(k).lower() == low and isinstance(v, dict):
            return v
    return {}


def _lang_field(cfg: dict, lang: str, key: str, legacy_zh_key: str = ""):
    lmap = _lang_content_map(cfg, lang)
    val = lmap.get(key)
    if isinstance(val, str) and val.strip():
        return val
    if isinstance(val, list) and val:
        return val
    if legacy_zh_key and lang.lower().startswith("zh"):
        zval = cfg.get(legacy_zh_key)
        if (isinstance(zval, str) and zval.strip()) or (isinstance(zval, list) and zval):
            return zval
    return cfg.get(key)


_HEADING_SECTION_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("features", ("features", "highlights", "特色", "亮點", "亮点", "主な機能", "주요 기능")),
    ("install", ("install", "quick start", "getting started", "安裝", "安装", "快速開始", "インストール", "설치")),
    ("dev", ("development", "testing", "開發", "开发", "測試", "测试", "開発", "개발")),
    ("usage", ("usage", "example", "使用範例", "使用示例", "使い方", "사용 예시")),
    ("config", ("config", "environment", "設定", "配置", "環境變數", "环境变量", "설정")),
    ("contributing", ("contribut", "貢獻", "贡献", "コントリビューション", "기여")),
    ("changelog", ("changelog", "release", "版本紀錄", "更新日志", "変更履歴", "변경 이력")),
    ("roadmap", ("roadmap", "路線圖", "路线图", "ロードマップ", "로드맵")),
    ("faq", ("faq", "常見問題", "常见问题", "よくある質問", "자주 묻는 질문")),
)


def _strip_single_fence(md_text: str) -> str:
    s = str(md_text or "").strip()
    m = re.match(r"^(`{3,}|~{3,})[^\n]*\n([\s\S]*?)\n\1\s*$", s)
    return m.group(2).strip("\n") if m else s


def _strip_bullet_lines(md_text: str) -> str:
    out: list[str] = []
    for line in str(md_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        s = re.sub(r"^(?:[-*+]\s+\[[ xX]\]\s+|[-*+]\s+)", "", s).strip()
        if s:
            out.append(s)
    return "\n".join(out)


def parse_existing_readme(text: str) -> dict:
    """Reverse-import an existing README (azu markers or standard headings) into Studio fields."""
    raw = str(text or "")
    if not raw.strip():
        return {}
    result: dict = {}
    custom_blocks: dict[str, dict[str, str]] = {}
    extra_sections: list[str] = []
    extra_set = {"usage", "config", "contributing", "changelog", "roadmap", "faq"}

    # 1. Extract <!-- azu:<id>:start/end --> marker blocks first
    found_markers: dict[str, tuple[str, int]] = {}
    for m in re.finditer(r"<!--\s*azu:([a-z0-9_-]+):start\s*-->([\s\S]*?)<!--\s*azu:\1:end\s*-->", raw, re.IGNORECASE):
        bid = m.group(1).lower()
        body = m.group(2).strip()
        if bid not in found_markers:
            found_markers[bid] = (body, m.start())

    if found_markers:
        result["from_markers"] = True

    for bid, (body, start_pos) in found_markers.items():
        if bid == "description" and body:
            result["description"] = body
        elif bid == "features" and body:
            result["features"] = _strip_bullet_lines(body)
        elif bid == "install" and body:
            result["install_cmd"] = _strip_single_fence(body)
        elif bid == "dev" and body:
            result["dev_cmd"] = _strip_single_fence(body)
        elif bid in extra_set and body:
            key = f"{bid}_text"
            result[key] = _strip_bullet_lines(body) if bid == "roadmap" else body
            if bid not in extra_sections:
                extra_sections.append(bid)
        elif bid not in ("badges", "tree", "license") and body:
            before = raw[:start_pos].rstrip()
            heading_m = re.search(r"^##\s+([^\n]+)\s*$", before.splitlines()[-1] if before else "")
            c_title = heading_m.group(1).strip() if heading_m else bid
            custom_blocks[bid] = {"title": c_title, "body": body}

    # 2. Fallback: parse intro description & standard ## sections outside code fences
    lines = raw.splitlines()
    in_fence = False
    fence_char = ""
    h1_idx = -1
    h2_sections: list[tuple[str, list[str]]] = []
    cur_h2: str | None = None
    cur_buf: list[str] = []

    for idx, line in enumerate(lines):
        fm = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fm:
            if not in_fence:
                in_fence = True
                fence_char = fm[1][0]
            elif fm[1][0] == fence_char:
                in_fence = False
                fence_char = ""
            if cur_h2 is not None:
                cur_buf.append(line)
            continue
        if in_fence:
            if cur_h2 is not None:
                cur_buf.append(line)
            continue
        if h1_idx < 0 and re.match(r"^#\s+\S", line):
            h1_idx = idx
            continue
        hm = re.match(r"^##\s+(.+?)\s*$", line)
        if hm:
            if cur_h2 is not None:
                h2_sections.append((cur_h2, cur_buf))
            cur_h2 = hm.group(1).strip()
            cur_buf = []
        elif cur_h2 is not None:
            cur_buf.append(line)
    if cur_h2 is not None:
        h2_sections.append((cur_h2, cur_buf))

    if "description" not in result and h1_idx >= 0:
        intro_lines: list[str] = []
        for line in lines[h1_idx + 1:]:
            if re.match(r"^##\s+", line):
                break
            s = line.strip()
            if not s or s.startswith("<!--") or s.startswith("[![") or s.startswith("!["):
                if intro_lines:
                    break
                continue
            if "|" in s and re.search(r"README(?:\.[A-Za-z0-9-]+)?\.md", s):
                continue
            intro_lines.append(s)
        if intro_lines:
            result["description"] = "\n".join(intro_lines)

    for heading, buf in h2_sections:
        low_h = heading.lower()
        body = "\n".join(buf).strip()
        body_clean = re.sub(r"<!--\s*azu:[a-z0-9_-]+:(?:start|end)\s*-->", "", body, flags=re.IGNORECASE).strip()
        if not body_clean:
            continue
        matched_sec = ""
        for sec_id, kws in _HEADING_SECTION_KEYWORDS:
            if any(kw in low_h for kw in kws):
                matched_sec = sec_id
                break
        if matched_sec == "features" and "features" not in result:
            result["features"] = _strip_bullet_lines(body_clean)
        elif matched_sec == "install" and "install_cmd" not in result:
            result["install_cmd"] = _strip_single_fence(body_clean)
        elif matched_sec == "dev" and "dev_cmd" not in result:
            result["dev_cmd"] = _strip_single_fence(body_clean)
        elif matched_sec in extra_set:
            key = f"{matched_sec}_text"
            if key not in result:
                result[key] = _strip_bullet_lines(body_clean) if matched_sec == "roadmap" else body_clean
            if matched_sec not in extra_sections:
                extra_sections.append(matched_sec)

    if custom_blocks:
        result["custom_blocks"] = custom_blocks
    if extra_sections:
        result["extra_sections"] = extra_sections
    return result


def _render_extra_readme_section(sec: str, cfg: dict, *, lang: str, is_zh: bool, name: str, stack: str, slug: str) -> str:
    """Render optional built-in preset blocks (usage/config/contributing/changelog/roadmap/faq) or custom blocks."""
    if sec == "usage":
        title = _lang_meta(lang)["usage"]
        custom_usage = str(_lang_field(cfg, lang, "usage_text") or "").strip()
        if not custom_usage:
            if stack == "python":
                custom_usage = f"```python\nimport {name.replace('-', '_')}\n```"
            elif stack == "node":
                custom_usage = "```bash\nnpm start\n```"
            else:
                custom_usage = "```bash\n# Add usage examples here\n```"
        return f"{title}\n\n" + _wrap_marker("usage", custom_usage)
    if sec == "config":
        title = _lang_meta(lang)["config"]
        custom_cfg = str(_lang_field(cfg, lang, "config_text") or "").strip()
        if not custom_cfg:
            if is_zh:
                custom_cfg = "| 變數 / 欄位 | 說明 | 預設值 |\n| --- | --- | --- |\n| `PORT` | 服務監聽埠號 | `8000` |"
            else:
                custom_cfg = "| Variable / Key | Description | Default |\n| --- | --- | --- |\n| `PORT` | Server listening port | `8000` |"
        return f"{title}\n\n" + _wrap_marker("config", custom_cfg)
    if sec == "contributing":
        title = _lang_meta(lang)["contributing"]
        custom_contrib = str(_lang_field(cfg, lang, "contributing_text") or "").strip()
        if not custom_contrib:
            if cfg.get("has_contributing"):
                custom_contrib = (
                    "歡迎提交 Issue 與 Pull Request，請先閱讀 [CONTRIBUTING.md](CONTRIBUTING.md)。"
                    if is_zh
                    else "Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a Pull Request."
                )
            else:
                custom_contrib = (
                    "歡迎透過 Issue 回報問題，或直接 Fork 專案並提交 Pull Request。"
                    if is_zh
                    else "Issues and Pull Requests are welcome. Fork the repository, create a feature branch, and submit a PR."
                )
        return f"{title}\n\n" + _wrap_marker("contributing", custom_contrib)
    if sec == "changelog":
        title = _lang_meta(lang)["changelog"]
        custom_cl = str(_lang_field(cfg, lang, "changelog_text") or "").strip()
        if not custom_cl:
            rel_url = f"https://github.com/{slug}/releases" if slug else "CHANGELOG.md"
            custom_cl = (
                f"完整版本更新紀錄請參閱 [Releases]({rel_url})。"
                if is_zh
                else f"See [Releases]({rel_url}) for the full version history."
            )
        return f"{title}\n\n" + _wrap_marker("changelog", custom_cl)
    if sec == "roadmap":
        title = _lang_meta(lang)["roadmap"]
        raw_rm = _lang_field(cfg, lang, "roadmap_text") or ""
        rm_lines = [x.strip().lstrip("-* ").strip() for x in str(raw_rm).splitlines() if x.strip()]
        if not rm_lines:
            rm_lines = (
                ["完善自動化文件與範例", "持續擴充核心測試覆蓋率"]
                if is_zh
                else ["Expand documentation and examples", "Increase automated test coverage"]
            )
        rm_md = "\n".join(line if line.startswith("- [") else f"- [ ] {line}" for line in rm_lines)
        return f"{title}\n\n" + _wrap_marker("roadmap", rm_md)
    if sec == "faq":
        title = _lang_meta(lang)["faq"]
        custom_faq = str(_lang_field(cfg, lang, "faq_text") or "").strip()
        if not custom_faq:
            custom_faq = (
                "**Q: 如何回報問題或提出功能建議？**\n\n請直接建立 GitHub Issue 並附上重現步驟。"
                if is_zh
                else "**Q: How do I report a bug or request a feature?**\n\nOpen a GitHub Issue with reproduction steps or details."
            )
        return f"{title}\n\n" + _wrap_marker("faq", custom_faq)
    lang_cb_map = _lang_content_map(cfg, lang).get("custom_blocks")
    lcb = lang_cb_map.get(sec) if isinstance(lang_cb_map, dict) else None
    custom_map = cfg.get("custom_blocks") or {}
    cb = custom_map.get(sec) if isinstance(custom_map, dict) else None
    if isinstance(lcb, dict) or isinstance(cb, dict):
        lcb = lcb if isinstance(lcb, dict) else {}
        cb = cb if isinstance(cb, dict) else {}
        c_title = str(lcb.get("title") or (cb.get("title_zh") if is_zh else cb.get("title")) or cb.get("title") or "").strip()
        c_body = str(lcb.get("body") or (cb.get("body_zh") if is_zh else cb.get("body")) or cb.get("body") or "").strip()
        safe_id = re.sub(r"[^a-z0-9_-]+", "_", str(sec).lower()).strip("_") or "custom"
        if c_title or c_body:
            head_line = f"## {c_title}\n\n" if c_title else ""
            return f"{head_line}" + _wrap_marker(safe_id, c_body or "<!-- TODO -->")
    return ""


def build_readme_markdown(cfg: dict, *, lang: str = "en") -> str:
    """Assemble modular README Markdown with azu marker comments for safe partial updates."""
    is_zh = lang.lower().startswith("zh")
    name = str(cfg.get("project_name") or "My Project").strip()
    desc = str(_lang_field(cfg, lang, "description", "description_zh") or "").strip()
    sections = list(cfg.get("sections") or ["header", "badges", "features", "install", "tree", "dev", "license"])
    stack = str(cfg.get("stack") or "generic").strip().lower()
    spdx = str(cfg.get("license_spdx") or "MIT").strip()
    author = str(cfg.get("author") or "").strip()
    slug = str(cfg.get("repo_slug") or "").strip()

    parts: list[str] = []
    for sec in sections:
        if sec == "header":
            hdr = [f"# {name}"]
            langs = _normalize_readme_langs(cfg)
            switcher = _build_lang_switcher(langs, lang)
            if switcher:
                hdr.append(f"\n{switcher}")
            if desc:
                hdr.append("\n" + _wrap_marker("description", desc))
            parts.append("\n".join(hdr))
        elif sec == "badges":
            b_md = _build_badges_md(cfg)
            if b_md:
                parts.append(_wrap_marker("badges", b_md))
        elif sec == "features":
            raw_feats = _lang_field(cfg, lang, "features", "features_zh") or []
            if isinstance(raw_feats, str):
                feat_list = [x.strip().lstrip("-* ").strip() for x in raw_feats.splitlines() if x.strip()]
            else:
                feat_list = [str(x).strip() for x in raw_feats if str(x).strip()]
            if not feat_list:
                feat_list = (
                    ["輕量零相依核心設計", "完整單元測試與自動化檢查"]
                    if is_zh
                    else ["Lightweight, maintainable architecture", "Automated verification and test coverage"]
                )
            title = _lang_meta(lang)["features"]
            parts.append(title + "\n\n" + _wrap_marker("features", "\n".join(f"- {f}" for f in feat_list)))
        elif sec == "install":
            title = _lang_meta(lang)["install"]
            custom_install = str(_lang_field(cfg, lang, "install_cmd") or "").strip()
            if not custom_install:
                if stack == "python":
                    custom_install = f"git clone https://github.com/{slug or 'owner/repo'}.git\ncd {name}\npip install -e ."
                elif stack == "node":
                    custom_install = f"git clone https://github.com/{slug or 'owner/repo'}.git\ncd {name}\nnpm install\nnpm run dev"
                else:
                    custom_install = f"git clone https://github.com/{slug or 'owner/repo'}.git\ncd {name}"
            parts.append(f"{title}\n\n" + _wrap_marker("install", f"```bash\n{custom_install}\n```"))
        elif sec == "tree":
            tree_str = str(cfg.get("tree_text") or "").strip()
            if tree_str:
                title = _lang_meta(lang)["tree"]
                parts.append(f"{title}\n\n" + _wrap_marker("tree", f"```text\n{tree_str}\n```"))
        elif sec == "dev":
            title = _lang_meta(lang)["dev"]
            custom_dev = str(_lang_field(cfg, lang, "dev_cmd") or "").strip()
            if not custom_dev:
                if stack == "python":
                    custom_dev = "python -m unittest discover -s tests"
                elif stack == "node":
                    custom_dev = "npm test"
                else:
                    custom_dev = "# Run project checks here"
            parts.append(f"{title}\n\n" + _wrap_marker("dev", f"```bash\n{custom_dev}\n```"))
        elif sec == "license":
            title = _lang_meta(lang)["license"]
            if is_zh:
                body = f"本專案採用 [{spdx}](LICENSE) 授權條款釋出" + (f"（© {author}）。" if author else "。")
            else:
                body = f"Distributed under the [{spdx}](LICENSE) License" + (f". Copyright (c) {author}." if author else ".")
            parts.append(f"{title}\n\n" + _wrap_marker("license", body))
        else:
            extra_md = _render_extra_readme_section(sec, cfg, lang=lang, is_zh=is_zh, name=name, stack=stack, slug=slug)
            if extra_md:
                parts.append(extra_md)

    return "\n\n".join(p.strip("\n") for p in parts if p.strip()) + "\n"


def _marker_pattern(block_id: str) -> re.Pattern[str]:
    pat = _MARKER_RE_CACHE.get(block_id)
    if pat is None:
        pat = re.compile(
            rf"(<!--\s*azu:{re.escape(block_id)}:start\s*-->)(.*?)(<!--\s*azu:{re.escape(block_id)}:end\s*-->)",
            re.DOTALL | re.IGNORECASE,
        )
        _MARKER_RE_CACHE[block_id] = pat
    return pat


def merge_readme_markers(existing_text: str, generated_text: str) -> tuple[str, list[str]]:
    """Replace only matching <!-- azu:<id>:start/end --> blocks in existing_text."""
    updated = existing_text
    replaced_blocks: list[str] = []
    for m in re.finditer(r"<!--\s*azu:([a-z0-9_-]+):start\s*-->", generated_text, re.IGNORECASE):
        bid = m.group(1).lower()
        pat = _marker_pattern(bid)
        gen_m = pat.search(generated_text)
        if not gen_m:
            continue
        if pat.search(updated):
            new_seg = gen_m.group(0)
            updated = pat.sub(lambda _x, s=new_seg: s, updated, count=1)
            replaced_blocks.append(bid)
    return updated, replaced_blocks


_README_LANG_FILE_RE = re.compile(r"^README\.[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*\.md$")


def _is_allowed_doc_filename(rel_path: str) -> bool:
    return rel_path in ("LICENSE", "README.md") or bool(_README_LANG_FILE_RE.match(rel_path))


def _build_preview_entry(
    rel_path: str,
    exists: bool,
    old_txt: str,
    new_txt: str,
    *,
    compute_diff: bool = True,
    **extra,
) -> dict:
    diff_info = (
        diff_utils.build_unified_diff(old_txt if exists else None, new_txt, rel_path, include_content=True)
        if compute_diff
        else {}
    )
    diff_txt = diff_info.get("diff_text", "")
    changed = bool(new_txt and new_txt != old_txt) if not compute_diff else (new_txt != old_txt)
    entry = {
        "rel_path": rel_path,
        "exists": exists,
        "content": new_txt,
        "diff": diff_txt,
        "diff_text": diff_txt,
        "status": diff_info.get("status", "unchanged"),
        "has_changes": bool(diff_info.get("has_changes", changed)),
        "added": int(diff_info.get("added", 0)),
        "removed": int(diff_info.get("removed", 0)),
        "old_text": diff_info.get("old_text"),
        "new_text": diff_info.get("new_text"),
        "changed": changed,
    }
    entry.update(extra)
    return entry


def _build_readme_preview_entry(
    base: Path,
    rel_path: str,
    cfg: dict,
    *,
    lang: str,
    partial_mode: bool,
) -> dict:
    gen_txt = build_readme_markdown(cfg, lang=lang)
    fp = base / rel_path
    exists = fp.is_file()
    old_txt = fp.read_text(encoding="utf-8", errors="replace") if exists else ""
    replaced: list[str] = []
    final_txt = gen_txt
    if partial_mode and old_txt:
        merged, replaced = merge_readme_markers(old_txt, gen_txt)
        if replaced:
            final_txt = merged
    return _build_preview_entry(
        rel_path,
        exists,
        old_txt,
        final_txt,
        replaced_blocks=replaced,
        partial_applied=bool(partial_mode and replaced),
        partial_fallback=bool(partial_mode and exists and not replaced),
    )


def preview_docs(root: Path, data: dict) -> dict:
    """Generate LICENSE / README previews and unified diffs against disk files."""
    base = Path(root).resolve()
    files_out: dict[str, dict] = {}
    targets = set(data.get("targets") or ["readme", "license"])
    partial_mode = bool(data.get("partial_update"))

    if "license" in targets:
        lic_key = _normalize_license_key(str(data.get("license_key") or "mit"), default="mit")
        detail = get_license_detail(lic_key, allow_remote=bool(data.get("allow_remote", True)))
        body = detail.get("body") or ""
        rendered = render_license_text(
            body,
            year=str(data.get("year") or datetime.datetime.now().year),
            fullname=str(data.get("author") or "Author"),
        ) if body else ""
        lic_fp = base / "LICENSE"
        exists = lic_fp.is_file()
        old_txt = lic_fp.read_text(encoding="utf-8", errors="replace") if exists else ""
        files_out["LICENSE"] = _build_preview_entry(
            "LICENSE",
            exists,
            old_txt,
            rendered,
            compute_diff=bool(rendered),
            spdx_id=detail.get("spdx_id") or lic_key.upper(),
            requires_fetch=bool(not body),
            fetch_error=detail.get("fetch_error", ""),
        )

    if "readme" in targets:
        cfg = dict(data)
        if not cfg.get("tree_text") and "tree" in (cfg.get("sections") or []):
            cfg["tree_text"] = build_directory_tree(base, max_depth=int(cfg.get("tree_depth") or 2))
        langs = _normalize_readme_langs(cfg)
        cfg["languages"] = langs
        raw_overrides = data.get("raw_overrides") if isinstance(data.get("raw_overrides"), dict) else {}
        for idx, lang_code in enumerate(langs):
            rel_name = _readme_filename_for_lang(lang_code, idx)
            raw_ov = raw_overrides.get(rel_name)
            if isinstance(raw_ov, str) and raw_ov.strip():
                fp = base / rel_name
                exists = fp.is_file()
                old_txt = fp.read_text(encoding="utf-8", errors="replace") if exists else ""
                files_out[rel_name] = _build_preview_entry(rel_name, exists, old_txt, raw_ov, compute_diff=True)
            else:
                files_out[rel_name] = _build_readme_preview_entry(
                    base, rel_name, cfg, lang=lang_code, partial_mode=partial_mode,
                )

    return {"ok": True, "files": files_out}


def write_docs(root: Path, data: dict) -> dict:
    """Safely back up existing files into .azu-backups and atomically write generated docs."""
    base = Path(root).resolve()
    prev = preview_docs(base, data)
    files_map = prev.get("files") or {}
    written: list[str] = []
    skipped: list[str] = []
    backed_up: list[str] = []

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backups_parent = base / ".azu-backups"
    backup_root = backups_parent / f"repo_docs_{stamp}"

    for rel_path, info in files_map.items():
        if not _is_allowed_doc_filename(rel_path):
            continue
        content = str(info.get("content") or "")
        if not content or not info.get("changed", True):
            skipped.append(rel_path)
            continue
        dest = (base / rel_path).resolve()
        if dest.parent != base:
            raise ValueError(f"Unsafe target path: {rel_path}")
        if dest.is_file():
            backup_root.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, backup_root / rel_path)
            backed_up.append(rel_path)
        tool_runtime.atomic_write_text(dest, content, encoding="utf-8", newline="\n")
        written.append(rel_path)

    if backed_up:
        tool_runtime.prune_old_backups(backups_parent, r"^repo_docs_\d{8}_\d{6}$", keep=10)

    return {
        "ok": True,
        "written": written,
        "skipped": skipped,
        "backed_up": backed_up,
        "backup_dir": str(backup_root) if backed_up else "",
    }

def check_repo_docs_readiness(root: Path) -> tuple[str, str, list[str]]:
    """Readiness dashboard check: verify README.md, LICENSE, and copyright year freshness."""
    base = Path(root).resolve()
    ctx = detect_repo_docs_context(base)
    issues: list[str] = []
    if not ctx["existing_readme"]["exists"]:
        issues.append("Missing README.md")
    lic = ctx["existing_license"]
    if not lic["exists"]:
        issues.append("Missing LICENSE")
    elif lic.get("year_outdated"):
        issues.append(f"LICENSE year ({lic['year_range']}) < {ctx['current_year']}")
    if issues:
        return "warn", " · ".join(issues), issues
    spdx = lic.get("spdx_id") or "LICENSE"
    return "pass", f"README.md & {spdx} OK", []


def handle_repo_docs_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    """Handle /api/docs/* POST routes for Hub and standalone server."""
    if req_path not in ("/api/docs/detect", "/api/docs/licenses", "/api/docs/tree", "/api/docs/preview", "/api/docs/write"):
        return False

    try:
        if req_path == "/api/docs/licenses":
            key = str(data.get("key") or "").strip()
            if key:
                detail = get_license_detail(key, allow_remote=bool(data.get("allow_remote", True)))
                tool_runtime.send_json(handler, {"ok": True, "license": detail})
                return True
            builtin = load_builtin_licenses()
            if data.get("remote"):
                try:
                    remote_list = fetch_github_licenses_list()
                    seen = {str(x.get("key", "")).lower() for x in builtin}
                    extra = [r for r in remote_list if r["key"] not in seen]
                    tool_runtime.send_json(handler, {"ok": True, "licenses": builtin + extra, "remote_count": len(extra)})
                    return True
                except Exception as exc:
                    tool_runtime.send_json(handler, {"ok": True, "licenses": builtin, "remote_error": str(exc)})
                    return True
            tool_runtime.send_json(handler, {"ok": True, "licenses": builtin})
            return True

        raw_dir = str(data.get("target_dir") or "").strip()
        root = Path(raw_dir).resolve() if raw_dir else (default_root or ROOT_DIR).resolve()
        if not root.is_dir():
            tool_runtime.send_json(handler, {"ok": False, "error": f"目錄不存在：{root}"}, HTTPStatus.BAD_REQUEST)
            return True

        if req_path == "/api/docs/detect":
            tool_runtime.send_json(handler, detect_repo_docs_context(root))
        elif req_path == "/api/docs/tree":
            depth = max(1, min(4, int(data.get("max_depth") or 2)))
            tool_runtime.send_json(handler, {"ok": True, "tree": build_directory_tree(root, max_depth=depth)})
        elif req_path == "/api/docs/preview":
            tool_runtime.send_json(handler, preview_docs(root, data))
        elif req_path == "/api/docs/write":
            tool_runtime.send_json(handler, write_docs(root, data))
        return True
    except (ValueError, RuntimeError, OSError) as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
        return True

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AZUSTOCK Repo Docs Studio (README & LICENSE Generator)")
    ap.add_argument("--root", default="", help="Default target repository directory")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-browser", "--no-open", dest="no_browser", action="store_true")
    args = ap.parse_args(argv)
    import paths as _azu_paths
    default_root = _azu_paths.resolve_work_root(args.root or None)

    def _on_get(handler, req_path: str, _qs: dict) -> bool:
        if req_path == "/api/docs/default-root":
            tool_runtime.send_json(handler, {"ok": True, "root": str(default_root), "locked": bool(args.root)})
            return True
        return False

    def _on_post(handler, req_path: str, data: dict) -> bool:
        return handle_repo_docs_post(handler, req_path, data, default_root=default_root)

    handler_cls = tool_runtime.make_tool_handler(
        REPO_DOCS_HTML,
        root_dir=ROOT_DIR,
        title="AZUSTOCK Repo Docs Studio",
        include_base_css=True,
        on_get_direct=_on_get,
        on_post_direct=_on_post,
        guide_path=TOOLS_DIR / "guides" / "repo_docs_studio.md",
        extra_html_paths=("/repo-docs-studio",),
    )
    return tool_runtime.run_tool_server(
        handler_cls,
        host=args.host,
        port=args.port or 8788,
        open_browser=not args.no_browser,
        label="AZUSTOCK Repo Docs Studio",
    )


if __name__ == "__main__":
    raise SystemExit(main())
