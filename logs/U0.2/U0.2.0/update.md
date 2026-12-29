## refactor

1. **Centralized Runtime & Packaging Namespace (`azu_workflows/`, `tools/tool_runtime.py`)**: Isolated `tools/` and `scripts/` under the `azu_workflows.*` namespace and extracted shared CLI argument handling, Git helpers, skip-dir defaults, dynamic version lookup, and atomic registry writes.
2. **Modularized Core Tools & Shared UI Helpers**: Decomposed high-complexity functions across workflow generation, Repo Docs Studio, SEO core, Hub workspace ops, Release Bundle, Git Workbench, and version engine; consolidated shared translation (`azuTr`), modal, picker, scroll, and ICO/ZIP helpers while pruning dead CSS/JS.

## add

1. **Unified `azu` CLI & PyPI Packaging (`pyproject.toml`, `tools/cli.py`, `tools/paths.py`)**: Added the unified `azu <subcommand>` CLI (`azu`, `azu hub`, `azu init`, `azu docs`, `azu git`, `azu changelog`, `azu paths`, `azu help`, `-V/--version`) with `azu-workflows`, `uvx`, and `python -m azu_workflows` entry points; decoupled runtime state and backups into OS-native `AZU_HOME`; upgraded metadata to PEP 639 `license`, `requires-python >= 3.10`, PEP 561 `py.typed`, and generated `CHANGELOG.md`.
2. **PyPI OIDC Publishing & 4-Step Publishing Wizard (`.github/workflows/pypi-publish.yml`, `tools/pypi_wizard.py`, `scripts/verify_wheel_install.py`)**: Added Trusted Publishing (`testpypi` / `pypi`) gated on distribution checks and read-only wheel smoke tests, plus an interactive 4-step PyPI wizard inside Workflow Setup Wizard.
3. **Hub Tracked-Project Manager & Readiness Checklist (`tools/hub_server.py`, `tools/hub_assets/hub_projects.js`)**: Added a unified tracked-project modal (add, switch, untrack, prune, cross-iframe sync) and a 5-item repository readiness checklist (`.git`, `.gitignore`, `.github/workflows/`, `README.md`, `LICENSE`) with quick-init and deep-links into target tools.
4. **PEP 440 Version Normalization & Studio Picker (`scripts/log_utils.py`, `scripts/version_log_studio/`)**: Centralized `normalize_pep440_version()` with custom prefix/scheme, prerelease/dev/post picker, live Tag/PyPI preview badges, and automatic `prerelease` propagation.
5. **Image Tool Favicon / App Icon Packager (`tools/image_tool.html`, `tools/image_tool_assets/favicon_packer.js`)**: Added a dedicated Favicon tab supporting PNG/SVG import to export multi-size `favicon.ico`, `favicon.svg`, `apple-touch-icon.png`, PWA icons, `site.webmanifest`, `<head>` snippet, and `favicon-bundle.zip`.
6. **3-Tier UI Height Contracts & Automated Review Gates (`tools/base_ui.css`, `tools/UI_DESIGN_GUIDE.md`, `tests/test_ui_standards.py`)**: Standardized bar/control/micro height tokens, unified `/favicon.svg` auto-mounting, added a universal Guide "Back to Top" button, and enforced topbar/button/markup consistency in static tests.
7. **GitHub Repo Rename & Expanded Test Suite (`tools/git_workbench_gh_ext.py`, `tests/`)**: Added guarded `gh repo rename` with `origin` URL sync and expanded automated coverage to **400 tests across 22 modules**.

## adjust

1. **Multi-Repo Defaults & Installed-Mode Generalization**: Defaulted Hub, Setup Wizard, Docs Studio, and CLI audit tools to auto-detected project roots; added `@user-backups` and `AZU_HOME` management in Hub Storage & Cache; removed redundant hyphenated script aliases (`azu-hub`, `azu-project-hub`, `azu-import-changelog`) in favor of `azu <subcommand>`.
2. **Performance & Lazy Loading**: Added `ETag`/`304` and `gzip` for local static assets, per-language lazy i18n and CodeMirror loading, Myers diff, Aho-Corasick orphan scanning (~10x faster), incremental i18n table rendering, streaming downloads, and binary pre-read skips.
3. **Repo Docs Direct Source Editing & Full Trilingual i18n**: Enabled direct in-place Source editing with per-block Diff revert and completed EN/ZH-Hant/JA coverage across all tools (`0` untranslated strings).
4. **Cross-Tool UI, Picker & Git Workbench Polish**: Unified topbar buttons, card-header close controls, copy/expand corner actions, tracked-repo picker formatting, Hub active-tool session persistence, Version & Log Studio tag-bar hierarchy, and Git Workbench error recovery modals.
5. **Trilingual Documentation & Distribution Exclusions**: Updated EN/ZH-Hant/JA READMEs and Tool Guides with `pipx`/`uvx`/`pip` installation, full `azu` CLI options, `AZU_HOME`, and 21-tool coverage; synchronized sdist/wheel and release bundle exclusion rules.

## fix

1. **Top-Layer Popover Portals, Searchable Pickers & 3-Way Template Merge**: Portaled pickers, menus, comboboxes, and drawers to the top layer with tooltip suppression; rolled out searchable `.azu-picker` across 10 tools; added `git merge-file` 3-way workflow merge with conflict-marker guards.
2. **Bidirectional Repo Picker & Hub Sync**: Fixed `azuUpgradeSelectToPicker` callback wiring, normalized active-repo sync and cross-tab broadcast guards, right-edge tooltip reflow, modal close/Escape bindings, diff revert arrows, and anti-jitter scroll alignment.
3. **RFC 9309 `robots.txt` & Git Hygiene**: Blocked query-string extension bypasses without prefix collisions; added throttled `git fetch --prune`, smart Pull recovery, UTF-8 path handling, and subprocess timeouts.
4. **Packaging, Routes & Python 3.12–3.14 Compatibility**: Fixed Python 3.14 CLI subcommand `prog` override, Python 3.12 escape-sequence warnings, Windows short-path test normalization, standalone/Hub route edge cases, read-only wheel state paths, and `CHANGELOG.md` auto-commit (`[skip ci]`).
