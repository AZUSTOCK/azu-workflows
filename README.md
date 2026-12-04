# azu-workflows

> Language: **English** | [繁體中文](README.zh-Hant.md)

Reusable GitHub Actions workflows, a universal log-driven release & version engine, and a zero-dependency local GUI tools hub built for `AZUSTOCK` repositories and any external GitHub project.

![Discord Release Pview](docs/discord-release-preview.svg)

## Features

- **Log-Driven GitHub Releases**: Automatically detect the latest public version in `logs/**/detail.json` (3- or 4-segment versions such as `U1.0.1.1`), skip drafts (`hidden: true` / `no_track: true`), and create tagged releases with retry protection.
- **Styled Discord Release Embeds**: Status-based color palette, pre-release styling (`prerelease_color`, `skip_prerelease`, `suppress_mention_on_prerelease`), role mentions, and generic author resolution (`author_mode`: `actor` / `owner` / `custom` / `release`).
- **Pages & PyPI Automation**: Concurrency-safe GitHub Pages deployment and PyPI Trusted Publishing (OIDC) with distribution verification and log-to-`__version__` sync.
- **Unified Local GUI Hub (Python 3.9+ stdlib)**: Single-window tools hub with live `en` / `zh-Hant` i18n switching, diff-gated saves, automatic backups, and auto-stop on tab close.

## Reusable Workflows

| Workflow | Purpose |
| :--- | :--- |
| `.github/workflows/reusable-log-release.yml` | Resolves the latest public `logs/` entry and creates a GitHub Release + Git tag. |
| `.github/workflows/reusable-discord-release.yml` | Formats and sends Discord Release Embeds with per-repo overrides and `author_mode`. |
| `.github/workflows/reusable-pages-deploy.yml` | Builds, verifies, caches, and deploys static sites to GitHub Pages. |
| `.github/workflows/reusable-pypi-publish.yml` | Tests, syncs `__version__`, builds sdist/wheel, verifies archives, and prepares PyPI OIDC publish. |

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
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-log-release.yml@U0.0.1
    with:
      logs_dir: "logs"
      tag_prefix: "v"

  discord-notify:
    needs: [log-release]
    if: needs.log-release.outputs.created == 'true'
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-discord-release.yml@U0.0.1
    with:
      tag: ${{ needs.log-release.outputs.tag }}
      author_mode: "actor" # actor | owner | custom | release
      site_url: "https://example.com"
      send: true
    secrets:
      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}
```

More templates are available under [examples/](https://www.google.com/search?q=examples/).

## Release Artifacts

Every GitHub Release provides three ways to adopt `azu-workflows`:
- **GitHub Actions only (no download)**: Reference `uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-*.yml@<tag>` directly.
- **External Local Tools Bundle (`azu-workflows-local-tools-<tag>.zip`)**: Clean standalone package containing the Hub, Setup Wizard, Embed Studio, Version & Log Studio, EXIF Inspector, and bilingual guides (excludes internal tests and maintainer-only tools).
- **Full Source (`Source code (zip)`)**: Complete repository including unit tests (`tests/`) and maintainer utilities.

## Local Tools Hub

Requires **Python 3.9+** (pure stdlib core). Launch `azu_hub.bat` or run:

```bash
python -m tools.project_hub
```

| Tool | Launcher | Summary |
| :--- | :--- | :--- |
| **Workflow Setup Wizard** | `init_workflow.bat` | Generate, diff-preview, write, and one-click sync `.github/workflows/*.yml` across local repos with live YAML + Discord preview. |
| **Discord Embed Studio** | `embed_studio.bat` | Visually edit `scripts/discord_embed_config.json` (status palette, layout, pre-release rules, default `author_mode`). |
| **Version & Log Studio** | `azu_version_log.bat` | 4-tab workspace (`Logs`, `Tracking`, `Embed Style`, `Workflow Setup`) with live Markdown TOC, Discord preview, and `hidden` draft guard. |
| **EXIF Inspector** | Via Hub | Browse local image folders, filter by path/filename, inspect metadata, and strip EXIF cleanly. |
| **Text & Encoding Inspector** | Via Hub / CLI | Scan text, Markdown, and JSON for NUL bytes, mixed UTF-16, U+FFFD mojibake, BOM, and unclosed fences with backup-protected auto-fix. |

See [Local Tools Guide (EN)](https://www.google.com/search?q=tools/GUIDE.md) | [本機工具指南 (繁體中文)](https://www.google.com/search?q=tools/GUIDE.zh-Hant.md) for shortcuts and detailed usage.

## Testing

```bash
python -m tests.run_tests
```

## License

Released under the [MIT License](https://www.google.com/search?q=LICENSE).
