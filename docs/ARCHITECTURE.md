# AzuWorkflows Architecture

AzuWorkflows is a **zero-dependency Python 3.10+ developer platform** combining reusable GitHub Actions workflows, a unified CLI (`azu`), and a 19-tool local web GUI Hub built with standard-library Python and framework-free HTML/CSS/JavaScript.

## 1. Layered Architecture Overview

| Layer | Key Modules & Assets | Responsibility |
| :--- | :--- | :--- |
| **1. CI/CD & Release Pipeline** | `.github/workflows/reusable-*.yml`, `scripts/log_release.py`, `scripts/build_changelog.py`, `scripts/discord_release.py`, `scripts/wiki_sync.py` | Reusable GitHub Actions for Python/Node CI, log-driven Releases, automatic `CHANGELOG.md` sync, OIDC PyPI publishing, GitHub Pages deployment, link checks, Wiki sync, and Discord embeds. |
| **2. Python Core, Packaging & CLI** | `azu_workflows/`, `tools/cli.py`, `tools/paths.py`, `tools/tool_runtime.py`, `tools/atomic_io.py`, `tools/backup_store.py` | Unified `azu` CLI entry points, `azu_workflows.*` namespace isolation, `AZU_HOME` user-data decoupling, Git root resolution, atomic JSON/file writes, and UTF-8/timeout-guarded subprocess execution. |
| **3. Local Tool Servers & Engines** | `tools/hub_server.py`, `tools/project_hub.py`, `tools/init_workflow.py`, `tools/git_workbench*.py`, `tools/seo_*.py`, `tools/repo_guard.py`, `scripts/version_log_studio/` | Localhost (`127.0.0.1`) `ThreadingHTTPServer` backends powering 19 domain tools: Workflow Wizard, Git Workbench, Version & Log Studio, Discord Embed Studio, SEO/Link/SVG/Dep/Text/EXIF auditors, Media Pipeline, and Docs/i18n Studios. |
| **4. Shared Vanilla UI Design System** | `tools/shared_ui.js`, `tools/shared_ui_modals.js`, `tools/shared_ui_widgets.js`, `tools/diff_ui.js`, `tools/base_ui.css`, `tools/i18n_packs.json` | Zero-framework frontend runtime with top-layer `<dialog>` popover portals (`azuPortalPopover`), global tooltip suppression, searchable `.azu-picker` controls, `AzuDiffUI`, sticky-aware scroll engine, and live EN/zh-Hant/JA switching. |

## 2. Packaging & Path Isolation (`azu_workflows.*` + `AZU_HOME`)

When installed via `pip`, `pipx`, or `uvx`, AzuWorkflows avoids polluting `site-packages` or writing into read-only installation prefixes:

- **Top-Level Namespace Isolation**: `pyproject.toml` maps `tools/` and `scripts/` under `[tool.setuptools.package-dir]` as `azu_workflows.tools` and `azu_workflows.scripts`, preventing import collisions with a user repository's own `tools/` or `scripts/` packages while keeping source-checkout imports working seamlessly.
- **Read-Only Prefix Safety**: Runtime state (tracked repository registries, `template_bases/` snapshots, backups, and per-user tool configs) is routed through `tools/paths.py` to OS-native user data directories (overridable via `AZU_HOME`).
- **Automatic Work-Root Detection**: CLI and audit tools resolve the active repository via `resolve_work_root()` (walking up to the nearest `.git` root from `cwd`) rather than defaulting to the package installation directory.

## 3. Core Engineering Flows

### Log-Driven Release & Changelog Pipeline
1. Authors record release metadata in `logs/<major>/<version>/detail.json` and `update.md` (via Version & Log Studio or manually).
2. Pushing `logs/**` triggers `reusable-log-release.yml`, which validates the latest public entry, optionally rebuilds and commits `CHANGELOG.md` (`[skip ci]`), builds release bundles (`SHA256SUMS.txt`), and creates a GitHub Release (draft by default).
3. Publishing the release chains `reusable-discord-release.yml` and/or `reusable-pypi-publish.yml` (OIDC Trusted Publishing gated on `verify_distributions.py` and `verify_wheel_install.py`).

### True 3-Way Workflow Template Merge (`init_workflow.py`)
1. Every tracked repository stores baseline template hashes and rendered base snapshots under `template_bases/<repo_hash>/`.
2. On sync, `init_workflow.py` runs `git merge-file -p` across **Local (Disk)**, **Previous Template**, and **New Template**.
3. Non-overlapping local edits merge cleanly (`auto_merged_files`); overlapping edits preserve standard conflict markers (`conflict_files`) and trigger a pre-write confirmation guard in the UI. `# azu:custom-start` / `# azu:custom-end` blocks and `# azu-workflows: ignore` opt-outs remain supported alongside pinning.

### Local Web UI & Portal Layering (`shared_ui.js`)
- All popovers (`.azu-picker-pop`, `.azu-menu-pop`, `.azu-combo-menu`, `.azu-csel-pop`, `.azu-date-pop`, and tool-specific menus) mount into `azuGetPortalHost()` (`closest('dialog[open]') || document.body`) via `azuPortalPopover()` / `azuRestorePopover()` so card stacking contexts (`overflow`, `backdrop-filter`, `transform`) never clip dropdowns.
- Opening any popover suppresses floating tooltips (`_azuHideGlobalTooltip`) to prevent hover-label overlap.
- Dynamic native `<select>` elements upgrade automatically via `azuUpgradeSelectToPicker()` with `MutationObserver` and `value`/`selectedIndex` synchronization.

## 4. Security, Privacy & Verification

- **Localhost-Only Servers**: Built-in HTTP servers bind exclusively to `127.0.0.1` with session tokens and path-traversal guards on backup/file routes; no `shell=True` subprocess calls exist in the codebase.
- **Repository & Media Guards**: `repo_guard.py` (pre-commit / CI secret, large-file, and raw-asset checks), `exif_inspector.py` (EXIF/GPS scrubbing), `seo_core.py` (RFC 9309 `robots.txt` query-string rules), and `dep_auditor.py`.
- **Automated Verification**: Parallel `unittest` suite (`tests/run_tests.py`, 377+ tests across 21 modules) running on Ubuntu (Python 3.10 / 3.12 / 3.13), Windows, and macOS, plus `-W error::SyntaxWarning` compilation, `build_changelog.py --check`, and read-only wheel smoke gates (`scripts/verify_wheel_install.py`).
