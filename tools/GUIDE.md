# AzuWorkflows Local Tools Guide

> Language: **English** | [繁體中文](GUIDE.zh-Hant.md)

This guide covers the **Project Hub** and its 21 built-in local tools (Workflows, Version Logs, Git Workbench, Discord Embed Studio, media & image tools, repository/text/SEO/dependency/link auditors, Shared Library, i18n, SVG, and release packaging).

## 1. Launch, Auto-Stop, Updates & Language Switching

- **Windows (Recommended / Portable Bundle Ready)**: Double-click `azu_hub.bat` to open all tools in one unified top bar (when using the Release portable archive `azu-workflows-hub-win64-portable-<TAG>.zip`, `azu_hub.bat` auto-detects the bundled embedded Python with zero setup). `Menu` → `Language` switches between English, Traditional Chinese, and Japanese live without reload.
- **macOS / Linux**: Run `./azu_hub.sh` (if needed, run `chmod +x *.sh` once). Direct launchers are `./init_workflow.sh`, `./embed_studio.sh`, and `./azu_version_log.sh`.
- **Windows Direct Launchers**: `init_workflow.bat`, `embed_studio.bat`, and `azu_version_log.bat` open their respective tools directly (with the same embedded-Python auto-detection in portable bundles).
- **Single-Repo Project Hub**: Run `azu --root <repo_dir>` (or `python -m azu_workflows.tools.project_hub --root <repo_dir>`; in a source checkout, `python -m tools.project_hub --root <repo_dir>`) to launch a Hub locked to one repository (automatically mounts Version Log / Discord Studio when enabled, plus built-in utility tools including Git Workbench, EXIF Inspector, Text Inspector, Repository Guard, Image Tool, WebP Converter, and Shared Library — and auto-mounts Site Live Preview for static sites).
- **Auto-Stop**: Closing the browser tab (or pressing `Ctrl+C` in the terminal) automatically stops the local server after ~2 seconds. Switching tabs or refreshing (`F5`) keeps the server running.
- **Update Check & One-Click Self-Update**: Performs a silent background update check on launch (or manually via `Menu` → **Check for Updates** / clicking the version pill). Git-cloned installations support one-click **Self-Update** (`git fetch --tags && git pull --ff-only` with dirty-tree protection and restart reminder).
- **PyPI / CLI Install (`pip install azu-workflows`)**: Install globally or in a virtualenv and launch from anywhere via `azu` (or `python -m azu_workflows`). Use `pip install "azu-workflows[media]"` (or `"azu-workflows[all]"`) for Pillow WebP support.
- **Optional Dependencies (Source Checkout)**: Core tools run on Python 3.10+ stdlib only. For WebP batch conversion or colored test tables, run `pip install -r requirements-optional.txt` (`Pillow`, `azucout`).

### CLI Command Reference (`azu` / `python -m azu_workflows`)

| Command | Description | Key Options |
| :--- | :--- | :--- |
| `azu` / `azu hub` | Launch the local Project Hub UI (defaults to `hub`). | `--root <dir>`, `--port <port>`, `--no-open` |
| `azu init [options]` | Launch the Workflow Setup Wizard (GUI or non-interactive CLI). | `--target <dir>`, `--workflows ...`, `--package-name`, `--overwrite`, `--open <tool>` |
| `azu git [options]` | Launch Git Workbench or run scripted status checks. | `--root <dir>`, `--check`, `--json`, `--port`, `--no-open` |
| `azu docs [options]` | Launch Repo Docs Studio. | `--root <dir>`, `--host`, `--port`, `--no-open` |
| `azu changelog <file> [options]` | Import a Keep-a-Changelog Markdown file into `logs/`. | `--logs-dir`, `--prefix`, `--layout {nested,flat}`, `--dry-run`, `--overwrite`, `--include-unreleased` |
| `azu tool <add\|list\|remove> [options]` | Register, list, or remove custom tools and CLI tasks in `.azuworkflows/hub_config.json` (auto-initializes if missing). | `--task --cmd`, `--port`, `--tag`, `--vls-expose`, `--force`, `--dry-run`, `--json` |
| `azu paths [--json]` | Print active install mode, `AZU_HOME`, cache, registry, backup, and work-root paths. | `--json`, `--help` |
| `azu help [command]` / `--help` | Show top-level or per-subcommand usage help. | `azu help <command>`, `azu <command> --help` |
| `azu --version` (`-V`) | Print installed `azu-workflows` version. | `-V` |

> **PyPI module & `AZU_HOME` note**: All CLI subcommands go through `azu <command>` (or `azu-workflows` / `python -m azu_workflows`). Other CLI-capable tools can be invoked in PyPI installs via `python -m azu_workflows.tools.<module> --help` (in source checkouts, `python -m tools.<module>`). Set `AZU_HOME` (or `AZU_WORKFLOWS_HOME`) to customize the user-data/backup directory.

## 2. Using AzuWorkflows

- **Top Tool Bar & GitHub Multi-Account Menu**: Opened tools appear as tabs along the top bar and switch **instantly without reloading** (right-click any tab to reload, open in a new tab, or close). The `@account ▾` menu lets you switch signed-in `gh CLI` accounts (right-click any account row to switch, bind Git HTTPS, or sign out with cross-tool sync), click **+ Sign in to another GitHub account…** (with `gh >= 2.40` version detection and a `Signed in (N)` account list popover), or click **Bind Git HTTPS Credentials** (`gh auth setup-git`) so `git push` follows the active account.
- **Three Home Tabs**: Browse **Interactive Web Tools** (with category filter pills and live keyword search that auto-expands matching collapsed categories and hides empty ones), **Build & Verification Tasks** (task cards and the inline Console automatically follow the top-right global project switcher with per-repo isolated state, loading custom `hub_config.json` tasks or auto-detecting `tests/run_tests.py` / `tools/tests/run_tests.py`, `log_release.py`, `svg_auditor.py`, `link_checker.py`, `build_changelog`, and `clean_pycache` while showing the active target repository in the Tasks header bar and Console title), and **Development & Protocol Guides**.
- **Quick Jump (`Ctrl+K` / `/`)**: Fuzzy-search across all tools, tasks, and guides from anywhere in the Hub.
- **Visual Unit Test Runner & Full-Workbench Expand**: In the **Build & Verification Tasks** tab, run unit tests with live NDJSON progress streaming, segmented module bars, clickable Pass/Fail/Skip KPI filters, Master-Detail inspection (skip reasons & tracebacks), and single-test/module re-runs. Click **Expand** on the Test Runner, CLI Console, or GitHub Actions CI panel to enter a viewport-locked **Full-Workbench** view with fixed headers and independent scrollbars (`Esc` to exit).
- **Top-Right Menu (`Menu ▾`)**: Access active tool actions, **Projects & Backups** (open in Explorer / VS Code, **Cross-Repo Keyword / TODO Search**, **`.env` Diff Editor**, **Background Tools & Port Monitor**, Local Backup Manager & **Prune Backups >30d**), Light/Dark theme & palette customization, custom tool ordering/visibility, **AzuWorkflows Settings** (confirmation preferences & portable export/import), this **Hub User Guide**, manual update checks, and language switching.
- **Per-Tool Guides**: Clicking **User Guide** inside an individual tool opens that tool's dedicated guide; open this global Hub guide anytime from **Menu ▾ -> Hub user guide**.
- **Tracked Projects & 5-Item Readiness Checklist**: Open **Manage Tracked Projects** from the Hub project bar to add/switch/untrack folders or prune missing paths across all open tools; click any repo's **Setup Needed / Ready** badge to inspect `.git`, `.gitignore`, `.github/workflows/`, `README.md`, and `LICENSE`, quick-init `.git`/`.gitignore` in place, or launch a guided `hub-scen-dock` flow jumping straight to the exact target sub-panel.
- **Guided Scenario Wizard & Draggable Floating Step Dock**: Open from the Hub header, menu, or `Ctrl+K` Command Palette for step-by-step interactive checklists and one-click tool launching; launching a step opens a freely draggable floating progress bar (with Mark Done, Next Step, live Show/Hide Steps toggle, and **Collapse Guide** morphing into a circular FAB that expands back toward screen center).
- **Persistent Resizable Layout & Preferences**: Drag panel splitters, resizable containers, and Hub/tool modals to save custom sizes automatically (with viewport-resize reclamping). Export/import portable UI preferences or reset all saved layout sizes under **Menu → Settings**.

## 3. Hub Keyboard Navigation

| Shortcut | Action |
| :--- | :--- |
| `1`–`9` / `0` | Select a tool/command card (`Enter` to open/run, `Shift+Enter` to stop) |
| `Ctrl+K` or `/` | Open Quick Jump palette across tools, CLI commands, and guides (`Esc` to close) |
| `↑` `↓` `←` `→` | Navigate between top nav bar, tabs, and cards (empty tabs are hidden automatically) |
| `[` / `]` | Cycle visible Hub tabs |
| `Shift+Esc` | Return focus from a tool iframe back to the Hub |

## 4. Core Tools Overview

### Workflow Setup Wizard (`init_workflow.bat` / `init_workflow.sh`)
- Includes a non-blocking **4-Step PyPI Package Publishing Wizard** (`PyPI` panel -> `PyPI Publishing Wizard` with live `N/4` badge): (1) check/scaffold `pyproject.toml` & `__init__.py`, (2) preview & write `release.yml` / `pypi-publish.yml`, (3) run local Wheel build + clean-venv smoke import, and (4) copy GitHub/PyPI OIDC Trusted Publishing fields from the right-hand reference tab.
- Supports **GitHub Wiki Auto-Sync** (`reusable-wiki-sync.yml` / `scripts/wiki_sync.py`) with a built-in 3-step **GitHub Wiki Setup & Sync Check** modal (one-click `gh repo edit --enable-wiki`, `.wiki.git` init check, and offline dry-run preview).
- Select any local repository folder to auto-detect existing `.github/workflows/*.yml`; enabled workflow option panels light up their status indicators automatically, and **Release Assets & .gitattributes** includes a standalone **Build Windows portable bundle (`build_portable_bundle`)** toggle for both self-hosted and external repos (`<repo>-win64-portable-<TAG>.zip`).
- Configure `reusable-log-release`, `reusable-discord-release`, `reusable-pages-deploy`, `reusable-pypi-publish`, and `reusable-python-ci` (with inspection gates for `text_inspector`, `repo_guard`, `forbid_ori`, and custom `forbid_patterns`).
- Supports per-repo Discord links (`site_url`, `banner_url`, `thumbnail_url`, `docs_url`, `changelog_url`, `mention_role_id`), `owner_repo`, `default_branch`, `title_format`, `require_ci`, and **per-repo author override** (`author_mode`: follow default / `actor` / `owner` / `custom` / `release`).
- Includes collapsible, drag-resizable YAML + live Discord Embed preview, diff-gated saving, backups, rollback, and **3-Way Baseline Sync** (`template_hashes`, `# azu:custom-start` … `# azu:custom-end` preserved blocks, `# azu-workflows: ignore` opt-out, per-file **Pin / Unpin**, and **Keep Current as Baseline**).

### Discord Embed Studio (`embed_studio.bat` / `embed_studio.sh`)
- Local test Webhook URLs and profiles are kept in browser `sessionStorage` only (cleared on tab close, never exported or committed).
- Edits shared `scripts/discord_embed_config.json` (status colors, layout labels, mention tags).
- Supports **Pre-release styling** (`prerelease_title_suffix`, `prerelease_color`, `prerelease_footer_template`, `suppress_mention_on_prerelease`, `skip_prerelease`) and **global default `author_mode`**.
- Every save opens a diff confirmation dialog and creates an automatic timestamped backup.

### Version & Log Studio (`azu_version_log.bat` / `azu_version_log.sh`)
- Unified 4-tab workspace: **Logs**, **Tracking**, **Embed Style**, and **Workflow Setup** (locked to the active repo in Project Hub with multi-repo switching hidden; multi-repo management is exclusive to AzuWorkflows Hub).
- Edit `logs/**/detail.json` (`status`, `date`, `version` override, `hidden` draft flag, `description`, `discord_description`, custom keys) and `update.md` with live Markdown + collapsible Discord Release preview.
- When `hidden: true` or `no_track: true` is enabled, a warning badge confirms GitHub Release & Discord notifications will be skipped.
- Supports 3- and 4-segment versions (`U1.0.1` → `U1.0.1.1`) and dynamic bridge auto-detection (`../azu-workflows`).
- Built-in **Run Build** hook: automatically surfaces whitelisted build commands from `.azuworkflows/.azu_versions.json` (fallback: `tools/.azu_versions.json`, `extensions.build_actions`) or `.azuworkflows/hub_config.json` (fallback: `tools/hub_config.json`) (`id: "build"` / `vls_expose: true`), displays stdout/stderr in a modal dialog, and refreshes version/snapshot state after completion.

### Git Workbench (`/git-workbench`)
- Includes the **Advanced & Deep Git Suite** (Compare Refs, File Blame, Hunk Partial Staging, Visual Bisect, Reflog/Reset, Block Conflict Resolver, Visual Interactive Rebase, Managed Pre-commit Hooks, Remote/Config/Patch/Worktree, plus Single-File History & Restore, SSH/GPG Signing, `.git` Top-20 Large Objects & 90-Day Repo Insights), Conventional Commits `+ Scope` auto-inference, `M/A/D/U` change filters, focus auto-refresh, multi-account GitHub switching with avatar badges, and the 3-step **Wiki Check** modal in the GitHub tab.
- **Working Tree & Fast Commit**: Switch between List, Changed Tree, and File Explorer views with live AzuDiffUI side-by-side diffs and per-hunk revert, one-click **Stage & Commit All (`git add -A && commit`)**, **Pull (`--ff-only`)**, and Push; full-file discards always back up to `.azu-backups/git_discard/` first.
- **GitHub CLI (`gh`) & Quick PR Wizard**: Includes a 4-step **Quick PR & Merge Wizard** (`add . & Commit` → `Push & Create PR` → live CI polling & gated merge → sync base branch), PR / Actions (with workflow/status filters, `workflow_dispatch` manual trigger with auto-parsed YAML inputs, cancel/delete/rerun runs, enable/disable workflows & logs) / Release / Secrets panels, Issues, Actions Variables, Repo Meta/Topics/Pages/Token Scopes, Branch Protection, PR Diff & Review, and a collapsible multi-terminal `git` / `gh` drawer with Saved Snippets.
- **Branches, Tags, Safe Undo & Visual Rule Manager**: Manage stashes, local/remote branch tabs (remote checkout & track, optional/direct remote deletion, per-repo customizable branch protection), bidirectional branch merges (auto-abort on conflict), merged-branch cleanup, Canvas branch tree & commit diffs, local/remote Tag sync, unpushed soft undo (`reset --soft`), safe `revert`, and a split-pane visual block/tree editor for `.gitignore`, `.gitattributes`, and `.release_bundle.json`.
- CLI / GUI: `azu git --root <repo_dir>` (`--check --json` for scripted checks; source checkout: `python -m tools.git_workbench --root <repo_dir>`).

### EXIF Inspector
- Inspect JPEG / PNG / WebP / SVG metadata (`EXIF`, `GPS`, `XMP`, `XPAuthor` / `XPComment` copyright tags) locally, filter by path/filename, and strip metadata cleanly with optional copyright preservation.
- Supports **batch author/copyright signing** (with quick `©` templates and automatic skipping of existing third-party copyrights) and a built-in **metadata backup manager** (`.azu-backups/exif_meta_backups.json`) for one-click restore.

### Text & Encoding Inspector
- Scan local repos via Hub or CLI (`python -m azu_workflows.tools.text_inspector <dir> [--fix]`, or `python -m tools.text_inspector` in a source checkout) for NUL bytes, mixed UTF-16, `U+FFFD` mojibake, BOM, invisible characters, JSON syntax, broken local Markdown links, and unclosed fences with automatic backup before fixing.

### Image Crop & Resize Tool
- Pure offline in-browser image cropping, aspect-ratio locking, proportional resizing, safe margins, drag-and-drop batch support, JSON preset import/export, and PNG / JPEG / WebP export.
- Standalone launch: `python -m azu_workflows.tools.image_tool` (source checkout: `python -m tools.image_tool`).

### WebP Batch Converter
- Multi-core batch PNG / JPG / JPEG → WebP converter (requires optional `Pillow` from `requirements-optional.txt`).
- Automatically skips `*_ori.*` original media files, optionally embeds copyright EXIF, and backs up overwritten files under `.azu-backups/`.
- CLI / GUI: `python -m azu_workflows.tools.webp_converter <dir> [--scan-only] [--gui]` (source checkout: `python -m tools.webp_converter`).

### Media Publish Pipeline (`/media-pipeline`)
- End-to-end static-site media workflow chaining image crop/resize, WebP batch conversion, EXIF stripping, and copyright signing while protecting `*_ori.*` originals and backups.

### Repository Guard
- Read-only scanner (Hub or CLI `python -m azu_workflows.tools.repo_guard <dir> [--gui]`, or `python -m tools.repo_guard` in a source checkout) that flags tracked backups, local state files, `.env` / private keys, suspected secrets (without exposing values), and oversized files.
- Supports **customizable, inline-editable multi-pattern forbidden filename/original-media rules** (e.g. `*_ori.*`, `*_raw.*`, `*.psd`, `originals/`), plus quick preset pills.
- Share rules across GUI, CLI, and CI by saving **`.repo_guard.json`** into the target repository (CLI merges it automatically unless `--no-config` is passed).
- Includes one-click **Write to `.gitignore`** (with diff preview, deduplication, and backup) and batch or per-row **`git rm --cached`** command copy (untracks from Git without deleting local files).

### Shared Library
- Dedicated 3-tab manager (**Catalog**, **Attach Project**, **Updates**) for distributing zero-reverse-dependency Python/JS utility modules (`atomic_io`, `json_utils`, `build_cache`, `markdown_code`, `path_utils`, `azu_bridge_template`, `markdown.js`, `diff_ui.js`, and utility tools).
- Supports three consumption modes: **`bridge`** (drop-in `azu_bridge.py` dynamic isolated loading), **`vendor`** (direct file/ZIP download with schema v2 `manifest.json`), and **`hybrid`** (local dynamic bridge first with vendored offline fallback).
- Supports custom `path_map` mappings, local-modification detection, `orphaned_files` warnings with backup-first cleanup (`.azu-backups/shared_lib_*`), and batch sync that preserves per-repo `packs` while skipping pure `bridge` repos.
- CLI / GUI: `python -m azu_workflows.tools.shared_lib [catalog | download <ids> -o <out> | inspect <dir> | sync <dir> [--dry-run] [--remove-orphans]]` (source checkout: `python -m tools.shared_lib`).

### Tool Scaffolder (`/tool-scaffolder`)
- Generate a shared base runtime (`tools/_azu_base/`) and minimal custom tool scaffold in any target repository with automatic version tracking.

### i18n Studio (`/i18n-studio`)
- Inspect and edit `tools/i18n_packs.json` translation dictionaries and regex rules, test live conversions, and scan all HTML/JS tools for untranslated phrases.

### SVG Icon Studio (`/svg-studio`)
- Visually browse `tools/svgs.json`, trace icon references across files, remove unused keys, and optimize SVG markup with `currentColor`.

### Meta / OG & SEO Inspector (`/seo-inspector`)
- Audit static HTML Open Graph / Twitter / Canonical tags, PWA Manifest & Service Worker caches, `robots.txt` AI crawler guards, and `sitemap.xml`.

### SEO & Sitemap Studio (`/seo-studio`)
- Dual-mode studio for managing `sitemap.xml`, `robots.txt` (with RFC 9309 query-string rules), AI crawler blocking, media indexing policies, and configurable safety locks with live diff preview and backup restore.

### Workflow & Dependency Auditor (`/dep-auditor`)
- Audit `.github/workflows` GitHub Actions versions (including reusable workflows) and Python/Node dependencies with one-click upgrades.

### External Link Checker (`/link-checker`)
- Scan Markdown, JSON, and HTML external URLs with live HTTP status checks, single-link retry, and report export.

### Windows Launcher & PWA Bridge (`/launcher-builder`)
- Compile lightweight native `.exe` launchers via Windows `csc.exe`, register the allowlisted `azu://` protocol for PWA launching, create Desktop/Start Menu shortcuts, and run `Unblock-File`.

### Release Bundle Studio (`/release-bundle`)
- Visually configure `.release_bundle.json`, switch Full/Slim variant presets, inspect folder size breakdowns, run real **`git archive` (`zip` / `tar.gz`)** previews honoring `.gitattributes` `export-ignore` (with optional `test-release.zip` / `test-release.tar.gz` export), build ZIP + merged `SHA256SUMS.txt`, and create GitHub Draft Releases via `gh` CLI.

### Repo Docs Studio (`/repo-docs`)
- Generate and maintain multilingual `README` files and SPDX `LICENSE` files with visual/raw dual-mode editing, non-destructive marker updates, pre-write diff previews, and automatic backups.

> **Hub Operations**: AzuWorkflows Hub also supports one-click **Rerun Failed** on failed GitHub Actions runs (`gh` CLI) and **Prune Backups >30d** in the Backup Manager.

## 5. Workflow Extensions & Release Bundle Controls

- **Release Assets & `.gitattributes` Control** (`init_workflow` Step 3 -> *Release Assets & .gitattributes Bundle Control*):
  - Manage `.gitattributes` `export-ignore` rules inside a marked block (preserving existing EOL settings) and preview kept vs. excluded files via **Preview exported / excluded files**.
  - Existing hand-written `.gitattributes` rules and built-in `scripts/build_release_bundle.py` constants are **auto-imported** as reference rules when selecting or loading a repository, staying unmanaged until explicitly checked so tracked repos are never falsely marked outdated.
  - Generate **`.release_bundle.json`** for generic Release ZIP packaging (`zip_name`, `include_paths`, `exclude_globs`, `wrap_root_dir`, `version_json`, `sha256`), attach extra `asset_files` globs, append `generate_release_notes`, emit **`SHA256SUMS.txt`**, optionally maintain a **floating major tag (`update_major_tag` / `scripts/update_major_tag.py`, e.g. `@U0` / `@v1`)**, or pass **`tag_override`** on `workflow_dispatch` to rebuild/re-upload assets for a specific tag.
- **GitHub Pages Gates** (`reusable-pages-deploy.yml`):
  - Optional `dry_run` preview mode, **`site_health_check`** (checks `index.html`, `404.html`, `CNAME`, `robots.txt`, `sitemap.xml`, file count, total size, and top 5 largest files into `$GITHUB_STEP_SUMMARY`), `required_site_files`, EXIF/GPS gate (`check_exif` / `strict_exif` — preserves copyright-only `Artist`/`Copyright` tags by default), and large un-converted image gate (`check_webp` / `webp_warn_kb` / `strict_webp`, excluding `publish_dir` from double-counting).
- **Python CI & PyPI** (`reusable-python-ci.yml` / `reusable-pypi-publish.yml`):
  - Supports `python_versions` and `os_list` matrices (cross-platform `compileall` exclude regex), configurable `timeout_minutes`, `paths-ignore`, optional `run_ruff` / `run_pip_audit`, isolated-venv wheel **`smoke_import`**, and manual **`TestPyPI`** preview publish (`publish-testpypi` job, `testpypi` environment).
- **Discord Notifications & Alerts** (`reusable-discord-release.yml` & `scripts/discord_notify_event.py`):
  - Route pre-releases automatically via optional **`PRERELEASE_DISCORD_WEBHOOK`**, post into existing threads (`thread_id`) or Forum channels (`thread_name`), send silent notifications (`suppress_notifications` or `silent_tags`, Discord `flags: 4096`), and auto-attach Release asset lists (`include_assets`).
  - Enable `alert_on_failure` with **`ALERT_DISCORD_WEBHOOK`** for CI/Pages failure alerts, and `notify_pages_deploy` with `DISCORD_WEBHOOK` to post the live Pages URL after deploy.

## 6. GitHub Secrets & Discord Webhook Setup Guide

### Step 1: Create & Copy a Discord Webhook URL
1. Open the target Discord channel -> click **Edit Channel (gear icon)** -> **Integrations -> Webhooks**.
2. Click **New Webhook**, configure its name (e.g., `Release Bot`) and avatar, then click **Copy Webhook URL**.
3. Never commit Webhook URLs to source code or public files; always store them in GitHub Actions Secrets.

### Step 2: Add `DISCORD_WEBHOOK` in GitHub
1. Open the target GitHub repository -> **Settings -> Secrets and variables -> Actions**.
2. Click **New repository secret**, set **Name** to `DISCORD_WEBHOOK`, paste the copied URL into **Secret**, and save.

### Step 3: Optional Advanced Secrets & Fields
- **`PRERELEASE_DISCORD_WEBHOOK`** (optional): Routes pre-release announcements to a separate Discord channel.
- **`ALERT_DISCORD_WEBHOOK`** (optional): Receives CI or Pages failure alerts.
- **`GH_SYNC_TOKEN`** (optional): PAT passed to Pages `build_command` for cross-repo metadata sync.
- **`MAIN_PAGE_DISPATCH_TOKEN`** (optional): Fine-grained PAT (`Contents: Read and write` on target repo) for post-release `dispatch_repo` notifications.
- **`mention_role_id` / `thread_id`**: Enable Discord **Developer Mode** to copy numeric IDs; use `thread_name` instead when creating a new forum post.

### Step 4: Draft Releases (`draft: true`) & Discord Trigger Timing
- Enabling **`Log-Driven Release (logs/)`** in the Setup Wizard defaults **`Create as draft (draft)`** to checked.
- Pushing a non-hidden `logs/` entry creates a **GitHub Draft Release** (with assets attached) **without notifying Discord**. Once you review the draft on GitHub Releases and click **Publish release**, GitHub triggers `release: published` and sends the Discord announcement (or after PyPI publish succeeds for Python packages).

### Step 5: Built-In Actions Workflow Trigger Matrix
The **Manual Dispatch** dropdown in Git Workbench only lists workflows that declare `workflow_dispatch`. Automatic triggers for each built-in workflow:

| Workflow | File | Automatic Triggers | Manual Dispatch |
| --- | --- | --- | --- |
| **CI** | `ci.yml` | `push` or `pull_request` targeting `main` (Ubuntu 3.10/3.12/3.13, Windows 3.12, macOS 3.12; also callable from `release.yml` via `workflow_call`) | No |
| **Release & Discord Notify** | `release.yml` | `push` to `main` touching `logs/**`, or publishing a GitHub Release (`release: published`) | Yes (`workflow_dispatch`) |
| **Publish Python package** | `pypi-publish.yml` | Only on GitHub Release publication (`release: published`; does not run on `push` or `merge`) | Yes (`workflow_dispatch`: `build-only` / `testpypi` / `pypi`) |
| **Wiki Sync** | `wiki-sync.yml` | `push` to `main` touching `tools/**/*.md` or `README.md` | Yes (`workflow_dispatch`) |

> Tip: If Ubuntu and Windows jobs pass while `macos-latest` stays on `Waiting for a runner to pick up this job...`, GitHub's hosted macOS runner pool is queueing (not a test hang; `timeout-minutes` starts only after a runner picks up the job). Wait for allocation or cancel and re-run on GitHub Actions.
