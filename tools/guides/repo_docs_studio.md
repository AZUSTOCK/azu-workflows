# Repo Docs Studio (README & LICENSE Generator) — Guide

> Language: **English** | [繁體中文](repo_docs_studio.zh-Hant.md)

Auto-detect your repository context to generate or non-destructively update `README.md` (with optional bilingual `README.zh-Hant.md`) and SPDX `LICENSE` files.

## 1. Core Features
- **Repository Auto-Detection**: Scans `git remote`, `git config user.name`, `pyproject.toml`, `package.json`, `.github/workflows/*.yml`, latest Git tag, and existing `README.md` / `LICENSE` (including SPDX ID, copyright holder, and year freshness).
- **Hybrid SPDX License Engine**: Ships with an offline MIT template plus structured metadata (permissions, conditions, limitations) for 8 common SPDX licenses, and fetches/caches full canonical texts on demand from the GitHub Licenses API (`~/.cache/azu_workflows/licenses/`).
- **Modular & Marker-Safe README Builder**: Toggle and reorder sections (Header, Badges, Features, Quick Start, Directory Tree, License), enable bilingual output (`README.md` + `README.zh-Hant.md`), and preserve handwritten prose outside `<!-- azu:xxx:start -->` / `<!-- azu:xxx:end -->` markers.
- **3-Way Preview & Safe Write**: Inspect rendered Markdown, raw source, or a syntax-highlighted unified/split Diff before writing; modified files are automatically backed up to `.azu-backups/`.

## 2. Hub & Readiness Integration
- Mounted in both the main Hub and Project Hub at `/repo-docs-studio`, and integrated into the Pre-release Readiness Dashboard (`Docs & License` check card) to catch missing docs or outdated copyright years before release.
- Run standalone via CLI:
  `python tools/repo_docs_studio.py --root .`

## Advanced Workflow & Cross-Tool Integration

- **Visual / Raw Dual-Mode Editing**: Switch seamlessly between modular blocks and raw Markdown via `azuBindDualModeEditor` with parse-error guards.
- **Cross-Tool Handoff**: Automatically consumes incoming project handoffs from `release_bundle_studio`, `launcher_builder`, and `embed_studio`.
