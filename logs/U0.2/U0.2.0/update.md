## add

1. **Unified `azu` CLI (`tools/cli.py`)**: Added top-level `azu` command (`azu`, `azu hub`, `azu init`, `azu git`, `azu docs`, `azu changelog`, `azu paths`, `-V/--version`, `-h/--help`) alongside existing `azu-hub`, `azu-project-hub`, and `azu-import-changelog` entry points for `pipx`, `uvx`, and `pip` installations.
2. **PyPI-Safe Path Decoupling (`tools/paths.py`)**: Centralized `PKG_ROOT`, OS-native `get_user_data_dir()` / `get_cache_dir()` (with `AZU_HOME` override), `get_registry_path()`, `get_backup_root()`, one-time `migrate_legacy_registry()`, `resolve_work_root()` (Git-root auto-detection from any subdirectory), and `resolve_module_name()`.
3. **Top-Level Namespace Isolation (`azu_workflows/__init__.py`)**: Mapped `tools/` and `scripts/` under `azu_workflows.*` in `pyproject.toml` (`[tool.setuptools.package-dir]`) so wheel installations never pollute `site-packages` or shadow a user project's own `tools/` or `scripts/` packages, with zero `git mv` churn for existing repos.
4. **Read-Only Wheel Smoke Gate (`scripts/verify_wheel_install.py`)**: Added automated wheel namespace verification, `0555`/`0444` read-only prefix install test, colliding user-project import check, and 9 CLI/subprocess checks wired into `.github/workflows/ci.yml`.
5. **PyPI & TestPyPI OIDC Publishing (`.github/workflows/pypi-publish.yml`)**: Added Trusted Publishing workflow supporting manual `workflow_dispatch` (`testpypi` / `pypi`) and automatic `release` publishing, reusing `scripts/verify_distributions.py` and `scripts/verify_wheel_install.py`.
6. **Packaging Test Suite (`tests/test_pypi_packaging.py`)**: Added 15 unit tests covering `AZU_HOME` path isolation, legacy registry migration, `resolve_work_root()`, Hub user-backup traversal guards, `azu` CLI subcommands, namespace isolation, and workflow contracts.

## adjust

1. **Multi-Repo Work-Root Defaults**: Updated `project_hub.py`, `init_workflow.py`, `repo_docs_studio.py`, `launcher_builder.py`, `scripts/build_release_bundle.py`, and all CLI audit tools (`git_workbench`, `release_bundle`, `dep_auditor`, `media_pipeline`, `seo_inspector`, `svg_studio`) to default to `resolve_work_root()` instead of the package installation directory.
2. **Hub User-Backup Integration (`tools/hub_server.py`)**: Extended backup listing, deletion (with path-traversal guard), and storage footprint scanning to include `@user-backups/init_workflow/<snapshot>` under the user data directory.
3. **Trilingual Quick Start Docs (`README.md`, `README.zh-Hant.md`, `README.ja.md`)**: Added 30-second `pipx` / `uvx` / `pip` installation and `azu` CLI Quick Start sections while preserving existing GitHub Actions reusable workflow and local-clone documentation.
4. **Git Workbench Smart Error Recovery & Modal Parity (`shared_ui.js`, `shared_ui_modals.js`, `git_workbench.py`, `gw_terminal.js`, `gw_github.js`, `gw_core.js`, `gw_insights.js`)**: Fixed `azuWithBtnBusy` clobbering re-rendered button labels/disabled states (`Push ↑N` / `Pull ↓N`), added `autoAction: 'refresh-scopes'` to `azuOpenGhSetupModal`, wired `/api/git-wb/gh-setup-git` & `/api/git-wb/git-author-set` in Git Workbench, deduplicated standalone modal launchers, upgraded the missing-scope badge/button in Repo Settings, and unified Git error recovery (`gwHandleGitActionError`) for missing `workflow` scope (auto-retry Push), non-fast-forward remote ahead (2-step Rebase + Push stepper modal), HTTPS auth failure, and missing Commit author.

## refactor

1. **Centralized Audit CLI & Version Resolution**: Extracted default `resolve_work_root()` handling into `tool_runtime.run_audit_tool_cli()` to eliminate duplicated boilerplate across 6 audit tools, consolidated dynamic `get_version()` into `azu_workflows/__init__.py` (reused by `tools/cli.py`), and switched `init_workflow.save_registry()` to `atomic_io.atomic_write_json()`.

## fix

1. **Clean Build Hygiene & Cross-Platform UTF-8**: Added `finally` cleanup of `build/` and `*.egg-info` in `scripts/verify_wheel_install.py` so local smoke tests never dirty the working tree, and enforced `encoding="utf-8", errors="replace"` across all subprocess calls.
2. **Git Workbench & Hub Auto-Refresh Hygiene (`gw_core.js`, `gw_github.js`, `gw_insights.js`, `gw_advanced.js`, `hub_core.js`)**: Fixed same-repo `azu-release-handoff` skipping `inspectRepo()`, added shared `ensureFreshGitState()` refresh before opening Quick PR / Tag Release / Sync Branch / Safe Commit wizards, added missing post-action refreshes for PR merge, remote tag sync, tag delete, LFS, and submodule/worktree operations, and wired `azu-tool-activated` plus throttled silent Hub home health refreshes.
3. **Python 3.12 Escape-Sequence Compliance (`tools/site_preview.py`)**: Escaped the inline style-tag literal (`"<\/style"` to `"<\\/style"`) so strict `-W error::SyntaxWarning` CI checks pass cleanly on Python 3.12.
