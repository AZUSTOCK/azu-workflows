# AzuWorkflows

> Language: **English** | [繁體中文](README.zh-Hant.md) | [日本語](README.ja.md)

Reusable GitHub Actions workflows, a universal log-driven release & version engine, and a zero-dependency local GUI tools hub built for `AZUSTOCK` repositories and any external GitHub project.

![Discord Release Preview](docs/discord-release-preview.svg)

## Features

- **Log-Driven GitHub Releases**: Automatically detect the latest public version in `logs/**/detail.json` (3- or 4-segment versions such as `U1.0.1.1`), skip drafts (`hidden: true` / `no_track: true`), and create tagged releases with retry protection.
- **Styled Discord Release Embeds**: Status-based color palette, pre-release styling (`prerelease_color`, `skip_prerelease`, `suppress_mention_on_prerelease`), role mentions, and generic author resolution (`author_mode`: `actor` / `owner` / `custom` / `release`).
- **Pages & PyPI Automation**: Concurrency-safe GitHub Pages deployment and PyPI Trusted Publishing (OIDC) with distribution verification and log-to-`__version__` sync.
- **Unified Local GUI Hub (Python 3.9+ stdlib)**: Single-window tools hub with live `en` / `zh-Hant` / `ja` i18n switching, diff-gated saves, automatic backups, and auto-stop on tab close.

## Reusable Workflows

| Workflow | Purpose |
| :--- | :--- |
| `.github/workflows/reusable-log-release.yml` | Resolves the latest public `logs/` entry and creates a GitHub Release + Git tag. |
| `.github/workflows/reusable-discord-release.yml` | Formats and sends Discord Release Embeds with per-repo overrides and `author_mode`. |
| `.github/workflows/reusable-pages-deploy.yml` | Builds, verifies, caches, and deploys static sites to GitHub Pages. |
| `.github/workflows/reusable-pypi-publish.yml` | Tests, syncs `__version__`, builds sdist/wheel, verifies archives, and prepares PyPI OIDC publish. |
| `.github/workflows/reusable-python-ci.yml` | Runs Python syntax compile check, text/encoding gate, repo guard, and unit tests. |
| `.github/workflows/reusable-node-ci.yml` | Runs Node.js dependency install, build/lint checks, and test suites. |
| `.github/workflows/reusable-link-check.yml` | Scans Markdown, JSON, and HTML files for broken external links with HTTP status verification. |
| `.github/workflows/reusable-wiki-sync.yml` | Syncs `docs/` and `README.md` to GitHub Wiki (`.wiki.git`) with auto-generated `_Sidebar.md` and `raw.githubusercontent.com` image rewriting. |

## Quick Start (GitHub Actions)

Create `.github/workflows/release.yml` in your repository (or generate it visually with `init_workflow.bat`):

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
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-log-release.yml@U0.1.1
    with:
      logs_dir: "logs"
      tag_prefix: "v"

  discord-notify:
    needs: [log-release]
    if: needs.log-release.outputs.created == 'true'
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-discord-release.yml@U0.1.1
    with:
      tag: ${{ needs.log-release.outputs.tag }}
      author_mode: "actor" # actor | owner | custom | release
      site_url: "https://example.com"
      send: true
    secrets:
      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}
```

More templates are available under [`examples/`](examples/).

## Release Artifacts

Every GitHub Release provides four ways to adopt **AzuWorkflows**:
- **GitHub Actions only (no download)**: Reference `uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-*.yml@<tag>` (or floating major tag `@U0`) directly.
- **Windows Portable Hub Bundle (`azu-workflows-hub-win64-portable-<tag>.zip`)**: Zero-setup Windows archive bundling embedded Python 3.12 (`runtime/python/`) alongside the Local Tools Hub — unzip and double-click `azu_hub.bat` with no system Python required.
- **External Local Tools Bundle (`azu-workflows-local-tools-<tag>.zip`)**: Standalone package wrapped in a versioned folder with pre-filtered Hub config, Setup Wizard, Embed Studio, Version & Log Studio, EXIF Inspector, Text Inspector, Repository Guard, Image Tool, WebP Converter, and bilingual guides (excludes internal tests and maintainer-only tools).
- **Release Source (`Source code (zip)`)**: Slim Git archive exported via `.gitattributes` `export-ignore` (Hub automatically hides omitted maintainer cards at runtime). For full source including `tests/` and maintainer utilities, clone the repository with `git clone`.

## Local Tools Hub

Requires **Python 3.9+** (or use the Windows Portable Hub Bundle with embedded Python; core is pure stdlib, optional extras in `requirements-optional.txt`). Launch `azu_hub.bat` (Windows) / `./azu_hub.sh` (macOS/Linux) — Git-cloned installations support silent background update checks and one-click `git pull` self-update inside the Hub — or run:

```bash
python tools/init_workflow.py
```

To launch a Project Hub locked to a single external repository, run `python -m tools.project_hub --root <project_dir>`.

| Tool | Launcher | Summary |
| :--- | :--- | :--- |
| **Workflow Setup Wizard** | `init_workflow.bat` / `.sh` | Generate, diff-preview, write, and one-click sync `.github/workflows/*.yml` across local repos with live YAML + Discord preview and **3-Way Baseline Sync** (`# azu:custom-start` custom blocks, `# azu-workflows: ignore`, Pin & Keep Current as Baseline). |
| **Discord Embed Studio** | `embed_studio.bat` / `.sh` | Visually edit `scripts/discord_embed_config.json` (status palette, layout, pre-release rules, default `author_mode`). |
| **Version & Log Studio** | `azu_version_log.bat` / `.sh` | 4-tab workspace (`Logs`, `Tracking`, `Embed Style`, `Workflow Setup`) with live Markdown TOC, Discord preview, and `hidden` draft guard. |
| **Git Workbench** | Via Hub / CLI | Full Git & GitHub CLI (`gh`) workspace: 3-mode file/diff view, one-click Stage & Commit / Pull, 4-step Quick PR & Merge Wizard with live CI polling, bidirectional branch merge, Canvas branch tree, Tag cloud sync, visual `.gitignore`/`.gitattributes` rule editor, backup-protected discard, and interactive Git/`gh` terminal. |
| **EXIF Inspector** | Via Hub | Browse local image folders, filter by path/filename, inspect metadata, batch-sign author/copyright tags (auto-skipping third-party copyrights), strip EXIF cleanly, and restore metadata backups. |
| **Text & Encoding Inspector** | Via Hub / CLI | Scan text, Markdown, and JSON for NUL bytes, mixed UTF-16, U+FFFD mojibake, BOM, and unclosed fences with backup-protected auto-fix. |
| **Image Crop & Resize Tool** | Via Hub | Pure offline in-browser image cropping, aspect-ratio locking, resizing, and PNG/JPG/WebP export with JSON preset import/export. |
| **Media Pipeline** | Launch from Hub | Run chained EXIF inspection/signing, WebP conversion, and image optimization pipelines across local folders with reusable presets. |
| **WebP Batch Converter** | Via Hub | Multi-core batch PNG/JPG/JPEG to WebP converter with `_ori` original protection, copyright EXIF support, and pre-overwrite backups. |
| **Repository Guard** | Via Hub / CLI | Scan tracked or local files for backups, `.env`/keys, secret patterns, large files, and customizable multi-pattern forbidden filenames (e.g. `*_ori.*`, `*_raw.*`, `*.psd`). |
| **Shared Library** | Via Hub / CLI | Browse shared Python/JS utility modules with single-file/ZIP download, dynamic bridge (`azu_bridge.py`), `path_map` vendoring, and diff-gated multi-repo sync. |
| **Tool Scaffolder** | Via Hub | Create a shared base runtime (`tools/_azu_base/`) and minimal custom tool scaffold in any repo with automatic version tracking. |
| **i18n Studio** | Via Hub | Inspect and edit translation maps and regex rules across all tools, test conversions live, and scan missing UI phrases. |
| **SVG Icon Studio** | Via Hub / CLI | Browse `svgs.json` icons visually, trace file references, remove unused keys, and optimize SVG markup with `currentColor`. |
| **Meta / OG & SEO Inspector** | Via Hub / CLI | Audit static HTML OG/Twitter/Canonical tags, PWA Manifest & Service Worker caches, `robots.txt` AI guards, and `sitemap.xml`. |
| **Workflow & Dependency Auditor** | Via Hub / CLI | Audit `.github/workflows` Actions (including reusable workflows) and Python/Node dependencies with one-click major upgrades. |
| **External Link Checker** | Via Hub / CLI | Scan Markdown, JSON, and HTML external links with live HTTP status checks, single-link retry, and report export. |
| **Windows Launcher & PWA Bridge** | Via Hub / CLI | Compile lightweight native `.exe` launchers via Windows `csc.exe`, register the allowlisted `azu://` protocol for PWA launching, and unblock scripts. |
| **Release Bundle Studio** | Via Hub / CLI | Preview `.release_bundle.json` inclusion & folder sizes, run real `git archive` (`zip`/`tar.gz`) previews honoring `.gitattributes` `export-ignore`, switch Full/Slim presets, build ZIP + merged `SHA256SUMS.txt`, and create GitHub Draft Releases (`gh` CLI). |

> Hub also includes an interactive **Guided Scenario Wizard & Quick Reference** (`Ctrl+K` Command Palette, persistent drag-resizable panes/modals with viewport reclamping, and Preferences Export/Import), active-project-synced **Build & Verification Tasks** & **Visual Unit Test Runner** (both follow the top-right global project switcher with per-repo isolated state, live progress streaming, Master-Detail split, KPI filters, and single-test/module re-runs), shared **Full-Workbench Expand** (Test Runner, CLI Console & GitHub Actions CI panel, `Esc` to exit), one-click **Rerun Failed** on failed GitHub Actions runs (`gh` CLI), and **Local Backup Restore** + **Prune Backups >30d** in the Backup Manager.

See [Local Tools Guide (EN)](tools/GUIDE.md) | [本機工具指南 (繁體中文)](tools/GUIDE.zh-Hant.md) for shortcuts and detailed usage.

## Testing

```bash
python -m tests.run_tests
```

## Privacy & Access Policy

- **Local-Only Web Tools & Zero Telemetry**: All local studio and hub servers bind strictly to `127.0.0.1`, reject cross-origin or cross-site `POST` requests (`Host` / `Origin` / `Sec-Fetch-Site` checks), and never collect or upload usage telemetry.
- **Local State & Backups**: Machine-specific paths (`tools/.managed_repos.json`) and pre-write safety backups (`.azu-backups/`, `tools/.backups/`) are excluded via `.gitignore` and never tracked in Git. Local Embed Studio test Webhook URLs are kept strictly in browser `sessionStorage` (cleared when the tab closes) and excluded from portable preference exports.
- **Least-Privilege CI/CD & Secrets**: GitHub Actions workflows default to `contents: read` with `persist-credentials: false`, elevating to `contents: write`, `pages: write`, or `id-token: write` only on release/deploy jobs. Optional cross-repo `MAIN_PAGE_DISPATCH_TOKEN` should be a Fine-grained PAT scoped strictly to the target repository's `Contents: Read and write` permission.
- **Optional GitHub CLI (`gh`) Sign-In**: Signing in through the local Hub wizard invokes the official `gh auth login --web` OAuth device flow; credentials are managed exclusively by `gh` and your OS credential store (Windows Credential Manager / macOS Keychain). AzuWorkflows never reads, stores, or transmits GitHub passwords or OAuth tokens, only queries GitHub when you trigger an action, and can be revoked anytime via `gh auth logout`.

## License

Released under the [MIT License](LICENSE).

### Third-Party Credits

- **[CodeMirror 6](https://codemirror.net/) & [Lezer](https://lezer.codemirror.net/)** (MIT License, Copyright (C) Marijn Haverbeke and contributors) — bundled offline in `scripts/version_log_studio/assets/cm6_md_editor.min.js` for Markdown syntax highlighting and soft-wrap hanging indentation.
- **[Pillow](https://python-pillow.org/)** (MIT-CMU License) — optional Python imaging backend for WebP batch conversion and EXIF stripping (`requirements-optional.txt`).
- **[packaging](https://packaging.pypa.io/)** (Apache-2.0 / BSD-2-Clause License) — optional Python PEP 440 version comparison utility.
