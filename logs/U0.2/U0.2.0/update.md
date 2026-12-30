## refactor

1. **Packaging Namespace & Shared Runtime**: Isolated `tools/` and `scripts/` under `azu_workflows.*` and centralized CLI, Git, version, and atomic registry helpers.
2. **Core Tool & UI Modularization**: Decomposed complex functions across core tools and consolidated shared `azuT`, modal, picker, scroll, and ICO/ZIP helpers while pruning dead CSS/JS.
3. **Semantic JSON i18n Architecture**: Migrated all 24 tools and scaffolder templates to nested semantic keys (`tools/locales/{zh-Hant,en,ja}.json`, `6,574` keys/locale), removing legacy inline dictionaries and duplicate static keys.

## add

1. **Unified `azu` CLI & PyPI Packaging**: Added `azu <subcommand>` (`hub`, `init`, `docs`, `git`, `changelog`, `paths`, `-V/--version`) with `uvx`/`pipx` entry points, OS-native `AZU_HOME` state/backups, PEP 639/561 metadata, and auto-generated `CHANGELOG.md`.
2. **PyPI OIDC Publishing & 4-Step Wizard**: Added Trusted Publishing (`testpypi`/`pypi`) in `release.yml` with wheel smoke tests and an interactive 4-step PyPI setup wizard.
3. **Hub Tracked-Project Manager & Readiness Checklist**: Added cross-iframe project switching/pruning and a 5-item repository readiness checklist with quick-init actions.
4. **PEP 440 Version Picker & Favicon Packager**: Added `normalize_pep440_version()` with live Tag/PyPI previews in Version & Log Studio, plus a Favicon/PWA icon packager tab in Image Tool.
5. **3-Tier UI Height Contracts & Test Coverage**: Standardized UI height tokens, `/favicon.svg` auto-mounting, Guide back-to-top, and expanded automated coverage to **409 tests across 22 modules**.
6. **Git Workbench Branches, Diff Viewer & Actions Live Refresh**: Added Local/Remote branch tabs, protected-branch guards, guarded `gh repo rename`, directional diff revert arrows (`→`/`↓`), in-gutter block stage/unstage, inline/untracked editing, collapsible unchanged regions with Overview Ruler, and 8s live auto-polling + manual refresh in Actions Run detail.

## adjust

1. **Multi-Repo Defaults & Performance**: Auto-detected project roots across tools, added `ETag`/`gzip`, lazy i18n/CodeMirror loading, Myers diff, Aho-Corasick orphan scan, and incremental table rendering.
2. **i18n Studio Redesign**: Added **2-Col + Key Subline** and **3-Col Matrix** modes with click-to-copy keys and `{p1}` badges, searchable HTML/JS-grouped scope picker with collapsible chip strip, language-pair swap, and deduplicated locale slots.
3. **Repo Docs, UI Polish & Trilingual Docs**: Enabled direct Source editing with block Diff revert, unified cross-tool UI controls, and updated EN/ZH-Hant/JA READMEs and Tool Guides for 21 tools and `azu` CLI.

## fix

1. **Top-Layer Portals, Pickers & 3-Way Merge**: Portaled popovers/pickers to the top layer with tooltip suppression, fixed bidirectional repo picker/Hub sync, and added `git merge-file` 3-way workflow merging.
2. **Live Language Switching & i18n Studio Editing**: Made module-level `azuT()` constants and init-time widgets reactive to `azu:langchange`; fixed `locales` source-column display (`zh-Hant` values), multi-locale orphan deletion parity, trilingual tester lookup, scroll-preserving edits, duplicate locale validation, and table sort mismatch.
3. **Git Workbench Diff, Status & Scroll**: Preserved diff scope/scroll on silent block staging, showed section-specific flat status codes (`-uall`), fixed Release Notes Source scroll wrapping, and added missing EN/JA dynamic i18n patterns.
4. **Packaging, Hygiene & Platform Compatibility**: Fixed RFC 9309 `robots.txt` matching, Python 3.12–3.14 CLI/escape issues, `tool_scaffolder.py` `__SLUG__` replacement, Windows short-path/no-Node test guards, and `[skip ci]` changelog commits.
