# <img src="https://raw.githubusercontent.com/AZUSTOCK/azu-workflows/main/assets/favicon.svg" width="28" height="28" align="absmiddle" alt="AzuWorkflows Logo" /> AzuWorkflows

> Language: **English** | [繁體中文](https://github.com/AZUSTOCK/azu-workflows/blob/main/README.zh-Hant.md) | [日本語](https://github.com/AZUSTOCK/azu-workflows/blob/main/README.ja.md)

Reusable GitHub Actions workflows, a generic log-driven release and version-tracking engine, and a zero-dependency local GUI Project Hub built for `AZUSTOCK` repositories and any external GitHub project.

![Discord Release Preview](https://raw.githubusercontent.com/AZUSTOCK/azu-workflows/main/docs/discord-release-preview.svg)

## Choose Your Adoption Path

AzuWorkflows can be adopted in **two independent ways** — you do not need both:

1. **GitHub Actions Only (zero download)**: Reference `.github/workflows/reusable-*.yml@U0.2.0` directly in your repository's workflows. No clone or local GUI tools required. Already using standard SemVer (`v1.2.3`) and `CHANGELOG.md` (Keep a Changelog)? Migrate existing entries in one command:
   ```bash
   azu changelog CHANGELOG.md --prefix v --dry-run
   azu changelog CHANGELOG.md --prefix v
   # Source checkout: python scripts/import_changelog.py CHANGELOG.md --prefix v
   ```
2. **Local Tools Hub Only (PyPI / zero-clone CLI & Web UI)**: Install globally via `pipx` / `uv` (or try without installing) and run `azu` inside any local repository for Git, Docs, SEO, Media, and Guard tools — no GitHub Actions setup required:
   ```bash
   pipx install azu-workflows            # or: uv tool install azu-workflows / pip install azu-workflows
   pip install "azu-workflows[media]"    # optional: add Pillow for WebP conversion & EXIF stripping
   cd /path/to/your-repo
   azu                                   # launch local Project Hub (auto-detects nearest .git root)
   azu --root /path/to/repo --no-open    # lock Hub to a specific repo without auto-opening browser
   azu init                              # launch GitHub Actions Workflow Setup Wizard
   azu git --check --json                # run non-interactive Git Workbench status check
   # Try without installing: uvx azu-workflows
   ```

### CLI Command Reference

After installing `azu-workflows`, `azu`, `azu-workflows`, and `python -m azu_workflows` all invoke the same CLI:

| Command | Purpose | Key Options & Examples |
| :--- | :--- | :--- |
| `azu` / `azu hub` | Launch the local Universal Project Hub for the current repository. | `--root <dir>`, `--port <port>`, `--no-open` |
| `azu init` | Launch the GitHub Actions Workflow Setup Wizard (GUI or non-interactive CLI). | `--target <dir> --workflows python_ci,pypi --package-name my_pkg --overwrite`, `--open <tool>` |
| `azu git` | Launch Git Workbench or run non-interactive status checks. | `azu git --check --json`, `--root <dir>`, `--port <port>`, `--no-open` |
| `azu docs` | Launch Repo Docs Studio (README & LICENSE generator/checker). | `--root <dir>`, `--host 127.0.0.1`, `--port <port>`, `--no-open` |
| `azu changelog <file>` | Import an existing Keep a Changelog `CHANGELOG.md` into `logs/`. | `--logs-dir logs`, `--prefix v`, `--layout {nested,flat}`, `--dry-run`, `--overwrite`, `--include-unreleased` |
| `azu tool <add\|list\|remove>` | Register, list, or remove project tools and CLI tasks in `.azuworkflows/hub_config.json`. | `azu tool add my_tool tools/my_tool.py`, `--task --cmd "..."`, `--force`, `--dry-run`, `--json` |
| `azu paths [--json]` | Print resolved package, `AZU_HOME` user-data, backup, and work-root paths. | `azu paths --json` |
| `azu help [command]` / `--help` | Show top-level help or pass `--help` to any subcommand. | `azu help init`, `azu git --help` |
| `azu --version` (`-V`) | Print the installed `azu-workflows` version. | `azu -V` |

- **Other CLI-capable tools (PyPI install)**: Tools marked `Hub / CLI` below (such as `repo_guard`, `text_inspector`, `link_checker`, `seo_inspector`, `seo_studio`, `svg_auditor`, `dep_auditor`, `webp_converter`, `shared_lib`, `release_bundle`, and `launcher_builder`) can be run directly via `python -m azu_workflows.tools.<module> --help` (for example, `python -m azu_workflows.tools.repo_guard .` or `python -m azu_workflows.tools.text_inspector . --fix`).
- **Environment & User Data (`AZU_HOME`)**: Installed packages keep registries, backups, and caches outside `site-packages` under `%LOCALAPPDATA%\azu-workflows` (Windows), `~/Library/Application Support/azu-workflows` (macOS), or `~/.local/share/azu-workflows` (Linux). Set `AZU_HOME` (or `AZU_WORKFLOWS_HOME`) to override this directory and inspect active paths with `azu paths`.

## Key Features

- **Log-Driven GitHub Releases**: Automatically scans `logs/**/detail.json` for the latest public version (supports 3- and 4-segment versions such as `U1.0.1.1`), skips drafts (`hidden: true` / `no_track: true`), and creates tags and GitHub Releases with retry protection.
- **Styled Discord Release Embeds**: Supports status-based color palettes, pre-release styling (`prerelease_color`, `skip_prerelease`, `suppress_mention_on_prerelease`), role mentions, and flexible author resolution (`author_mode`: `actor` / `owner` / `custom` / `release`).
- **GitHub Pages & PyPI Automation**: Concurrency-safe static site deployment and PyPI Trusted Publishing (OIDC) with automatic `__version__` syncing from logs and distribution checks.
- **Unified Local GUI Hub (Python 3.10+ stdlib)**: Single-window local suite for all tools with instant English / Traditional Chinese / Japanese switching, pre-save diff previews, automatic backups, and auto-shutdown when the tab closes.

## Architecture Overview

| Layer | Core Components | Role |
| :--- | :--- | :--- |
| **CI/CD & Release** | 12 GitHub Actions (`reusable-*.yml`), `scripts/` | Log-driven Releases, `CHANGELOG.md` sync, OIDC PyPI, Pages, Wiki & Discord |
| **Python Core & CLI** | `azu_workflows/`, `tools/cli.py`, `tools/paths.py` | Zero-dependency Python 3.10+ CLI, namespace isolation & `AZU_HOME` decoupling |
| **Local Tool Suite** | 21 localhost tools (`hub_server.py`, `git_workbench`, `init_workflow`, `seo_studio`, …) | Visual Git/PR ops, 3-way template merge, SEO/EXIF/security/link/SVG auditors |
| **Shared UI System** | `shared_ui*.js`, `diff_ui.js`, `base_ui.css` | Vanilla JS top-layer portals, searchable `.azu-picker`, diff UI & EN/zh-Hant/JA i18n |

For module boundaries, data flows, and design decisions, see [`docs/ARCHITECTURE.md`](https://github.com/AZUSTOCK/azu-workflows/blob/main/docs/ARCHITECTURE.md).

## Reusable Workflows

| Workflow | Purpose |
| :--- | :--- |
| `.github/workflows/reusable-log-release.yml` | Resolves the latest public `logs/` entry and creates a GitHub Release and Git tag. |
| `.github/workflows/reusable-discord-release.yml` | Formats and posts a Discord Release Embed with per-repo overrides and `author_mode`. |
| `.github/workflows/reusable-pages-deploy.yml` | Builds, validates, caches, and deploys static sites to GitHub Pages. |
| `.github/workflows/reusable-pypi-publish.yml` | Runs tests, syncs `__version__`, builds/verifies sdist & wheel, and publishes via PyPI OIDC. |
| `.github/workflows/reusable-python-ci.yml` | Runs Python syntax checks, text/encoding gates, Repo Guard, and unit tests. |
| `.github/workflows/reusable-node-ci.yml` | Runs Node.js dependency install, build/lint checks, and automated test suites. |
| `.github/workflows/reusable-link-check.yml` | Scans Markdown, JSON, and HTML files for broken external links with live HTTP checks. |
| `.github/workflows/reusable-wiki-sync.yml` | Syncs `docs/` and `README.md` to GitHub Wiki (`.wiki.git`), auto-generating `_Sidebar.md` and rewriting relative image links. |

## Quick Start (GitHub Actions)

Create `.github/workflows/release.yml` in your repository (or generate it visually with `init_workflow.bat` / `./init_workflow.sh`):

```yaml
name: Release & Discord Notify

on:
  push:
    branches: [main]
    paths: ["logs/**"]
  workflow_dispatch:

permissions:
  contents: write

jobs:
  log-release:
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-log-release.yml@U0.2.0
    with:
      logs_dir: "logs"
      tag_prefix: "v"

  discord-notify:
    needs: [log-release]
    if: needs.log-release.outputs.created == 'true'
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-discord-release.yml@U0.2.0
    with:
      tag: ${{ needs.log-release.outputs.tag }}
      author_mode: "actor" # actor | owner | custom | release
      site_url: "https://example.com"
      send: true
    secrets:
      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}
```

See [`examples/`](https://github.com/AZUSTOCK/azu-workflows/tree/main/examples) for additional workflow templates.

## Release Distributions

Each GitHub Release offers four ways to adopt **AzuWorkflows**:
- **GitHub Actions Only (no download)**: Reference `uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-*.yml@<tag>` (or floating major tag `@U0`) directly in your workflows.
- **Windows Portable Bundle (`azu-workflows-hub-win64-portable-<tag>.zip`)**: Bundles embedded Python 3.12 (`runtime/python/`) and the full local tool hub; extract and double-click `azu_hub.bat` with no system Python required.
- **External Local Tools Bundle (`azu-workflows-local-tools-<tag>.zip`)**: Versioned archive with pre-filtered Hub config containing the Setup Wizard, Embed Studio, Version & Release Log Studio, EXIF/Text Inspectors, Repo Guard, Image Tool, WebP Converter, and bilingual guides (excludes internal tests and maintainer-only tools).
- **Release Source (`Source code (zip)`)**: Slim Git archive filtered via `.gitattributes` `export-ignore` (excluded maintainer cards are automatically hidden at runtime). Use `git clone` if you need `tests/` and maintainer tools.

## Local Tools Hub

Requires **Python 3.10+** (or use the Windows Portable Bundle with embedded Python; zero external core dependencies — optional packages are listed in `requirements-optional.txt`). Double-click `azu_hub.bat` (Windows) or run `./azu_hub.sh` (macOS/Linux) — Git clones include background version checks and one-click `git pull` self-updates — or run:

```bash
python tools/init_workflow.py
# Or install the unified CLI entry point (editable / pipx):
pip install -e . && azu init
```

To launch a Project Hub scoped to a single external repository, run `azu --root <project_dir>` (or `python -m azu_workflows.tools.project_hub --root <project_dir>`; from a source checkout, `python -m tools.project_hub --root <project_dir>`).

| Tool | Launcher | Description |
| :--- | :--- | :--- |
| **Workflow Setup Wizard** | `init_workflow.bat` / `.sh` | Visually generate, diff-preview, write, and batch-sync `.github/workflows/*.yml` across repositories with live YAML/Discord previews, a **4-Step PyPI Package Publishing Wizard** (OIDC), and **3-Way Baseline Sync** (`# azu:custom-start` protected blocks, `# azu-workflows: ignore`, pin, and baseline update). |
| **Discord Embed Studio** | `embed_studio.bat` / `.sh` | Edit shared `scripts/discord_embed_config.json` (status color palettes, layout text, pre-release rules, and default `author_mode`). |
| **Version & Release Log Studio** | `azu_version_log.bat` / `.sh` | 4-tab studio (Release Logs, Version Tracking, Embed Style, Workflow Settings) with live Markdown TOC preview, Discord preview, and hidden draft reminders. |
| **Git Workbench** | Hub / CLI | Everyday Git and GitHub CLI (`gh`) workspace: 3-mode diff viewer with hunk discard, one-click stage-all & commit/pull, 4-step Quick PR & Merge wizard with live CI polling, bidirectional branch merge & graph, tag sync, `.gitignore`/`.gitattributes` rule management, backup-protected discard, and built-in Git/`gh` terminal. |
| **EXIF & Copyright Inspector** | Hub | Scan local image folders, filter by path/name, batch-sign author & copyright tags (auto-skipping third-party copyrights), safely strip EXIF, and restore metadata backups. |
| **Text & Encoding Inspector** | Hub / CLI | Scan text, Markdown, and JSON files for NUL bytes, mixed UTF-16, U+FFFD replacement chars, BOMs, and unclosed code fences, with backup-protected safe repair. |
| **Image Crop & Resize Tool** | Hub | Fully offline browser-side image cropping, aspect-ratio locking, proportional resizing, PNG/JPG/WebP export, JSON preset import/export, and **one-click Favicon / App Icon packager** (`?tab=favicon` → `favicon.ico`, `favicon.svg`, `apple-touch-icon.png`, PWA icons, `site.webmanifest`, HTML `<head>` snippet & ZIP). |
| **Media Publish Pipeline** | Hub | Chain EXIF inspection/signing, batch WebP conversion, and image optimization into reusable presets for batch folder processing. |
| **WebP Batch Converter** | Hub | Multi-core batch PNG/JPG/JPEG to WebP conversion with `_ori` original-file protection, copyright EXIF preservation, and pre-overwrite backups. |
| **Repository Guard** | Hub / CLI | Scan tracked and local files for stray backups, `.env`/keys, suspected secrets, large files, and custom forbidden filename/original patterns (e.g. `*_ori.*`, `*_raw.*`, `*.psd`). |
| **Shared Library** | Hub / CLI | Browse reusable cross-project Python/JS modules with single-file/ZIP download, dynamic bridging (`azu_bridge.py`), `path_map` vendoring, and cross-repo diff sync. |
| **Tool Scaffolder** | Hub | Scaffold shared base runtime (`tools/_azu_base/`) and lightweight custom tool templates in any repository with automatic version tracking. |
| **i18n Studio** | Hub | Inspect and edit cross-tool translation maps and regex rules, test live transformations, and scan for untranslated UI strings. |
| **SVG Icon Studio** | Hub / CLI | Visually browse `svgs.json` icons, trace references across the project, prune unused keys, and optimize SVGs with `currentColor`. |
| **Meta / OG & SEO Inspector** | Hub / CLI | Audit static HTML OG/Twitter/Canonical tags, PWA Manifest and Service Worker caches, `robots.txt` AI crawler protection, and `sitemap.xml`. |
| **SEO & Sitemap Studio** | Hub / CLI | Dual-mode studio for managing `sitemap.xml`, `robots.txt`, AI crawler blocking, media indexing rules, and configurable safety locks (with live diff preview and backup restore). |
| **Workflow & Dependency Auditor** | Hub / CLI | Audit `.github/workflows` Actions (including reusable workflows) and Python/Node dependencies with one-click major version upgrades. |
| **External Link Checker** | Hub / CLI | Scan Markdown, JSON, and HTML external links with live HTTP status checks, per-link retries, and report export. |
| **Windows Launcher & PWA Bridge** | Hub / CLI | Compile windowless native `.exe` launchers via Windows `csc.exe`, register allowlisted `azu://` protocol handlers for PWA tool launch, and batch-unblock downloaded scripts. |
| **Release Bundle Studio** | Hub / CLI | Preview `.release_bundle.json` file lists and size breakdown, inspect actual `git archive` (`zip`/`tar.gz`) output against `.gitattributes` `export-ignore`, toggle Full/Slim presets, build ZIP + merged `SHA256SUMS.txt`, and create GitHub Draft Releases (`gh` CLI). |
| **Repo Docs Studio (README & LICENSE)** | Hub / CLI | Generate multilingual READMEs and SPDX LICENSE files with visual/raw dual-mode editing, non-destructive marker updates, and pre-write diff previews. |

> The Hub also includes a **Tracked-Project & 5-Item Project Readiness Checklist** (`.git`, `.gitignore`, `.github/workflows/`, `README.md`, `LICENSE` with direct sub-panel deep-links), an interactive **Scenario Guide & Tool Quick Reference** (`Ctrl+K` command palette, resizable panels/modals with persisted dimensions and viewport clamping, and settings export/import), repo-scoped **Build & Verification Tasks** and **Visual Unit Test Runner** (isolated per-repo state, live progress streaming, master-detail view, KPI filters, and single-test/module reruns), shared **Full-Workbench Expand** (Test Runner, CLI Console, and GitHub Actions CI panel, press `Esc` to exit), one-click **Rerun Failed** for GitHub Actions (`gh` CLI), and Backup Manager with **Local Backup Restore** and **Prune Backups >30d**.

For shortcuts and advanced usage, see [Local Tools Guide (EN)](https://github.com/AZUSTOCK/azu-workflows/blob/main/tools/GUIDE.md) | [本機工具使用指南（繁體中文）](https://github.com/AZUSTOCK/azu-workflows/blob/main/tools/GUIDE.zh-Hant.md).

## Running Tests

```bash
python -m tests.run_tests
```

## Privacy & Access Policy

- **Local-Only Tools & Zero Telemetry**: All local studio and Hub servers bind to `127.0.0.1` only and enforce `Host` / `Origin` / `Sec-Fetch-Site` checks on `POST` requests to block cross-site requests. No telemetry is collected or transmitted.
- **Local State & Backup Isolation**: Machine-specific paths (`tools/.managed_repos.json`) and pre-write backups (`.azu-backups/`, `tools/.backups/`) are excluded via `.gitignore` and never tracked in Git. Embed Studio's test Webhook URL is kept only in browser `sessionStorage` (cleared when the tab closes) and is never included in preference exports.
- **Least-Privilege CI/CD & Secrets**: GitHub Actions workflows default to `contents: read` with `persist-credentials: false`, granting `contents: write`, `pages: write`, or `id-token: write` only to jobs that create releases or deploy Pages. For optional cross-repo dispatch, use a Fine-grained PAT (`MAIN_PAGE_DISPATCH_TOKEN`) scoped strictly to `Contents: Read and write` on the target repository.
- **Optional GitHub CLI (`gh`) Sign-In**: Signing in from the Hub wizard invokes the official `gh auth login --web` OAuth device flow, storing credentials solely via `gh` and the OS credential store (Windows Credential Manager / macOS Keychain). AzuWorkflows never reads, stores, or transmits your GitHub password or tokens, queries GitHub only when you trigger an action, and can be revoked anytime with `gh auth logout`.

## License

Licensed under the [MIT License](https://github.com/AZUSTOCK/azu-workflows/blob/main/LICENSE).

### Third-Party Acknowledgements

- **[CodeMirror 6](https://codemirror.net/) & [Lezer](https://lezer.codemirror.net/)** (MIT License, Copyright (C) Marijn Haverbeke and contributors) — bundled offline in `scripts/version_log_studio/assets/cm6_md_editor.min.js` for Markdown syntax highlighting and hanging soft-wrap indentation.
- **[Pillow](https://python-pillow.org/)** (MIT-CMU License) — optional Python imaging backend for batch WebP conversion and EXIF stripping (see `requirements-optional.txt`).
- **[packaging](https://packaging.pypa.io/)** (Apache-2.0 / BSD-2-Clause License) — optional Python PEP 440 version comparison utility.
