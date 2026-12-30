# Changelog

All notable changes to this project are documented in this file, generated from `logs/`.

## [U0.2.0] - 2026-12-29

### refactor

1. **Centralized Runtime & Packaging Namespace (`azu_workflows/`, `tools/tool_runtime.py`)**: Isolated `tools/` and `scripts/` under the `azu_workflows.*` namespace and extracted shared CLI argument handling, Git helpers, skip-dir defaults, dynamic version lookup, and atomic registry writes.
2. **Modularized Core Tools & Shared UI Helpers**: Decomposed high-complexity functions across workflow generation, Repo Docs Studio, SEO core, Hub workspace ops, Release Bundle, Git Workbench, and version engine; consolidated shared translation (`azuT`), modal, picker, scroll, and ICO/ZIP helpers while pruning dead CSS/JS.
3. **Semantic JSON i18n Architecture (`tools/locales/{zh-Hant,en,ja}.json`, `tools/i18n_studio.py`, `tools/tool_scaffolder.py`)**: Migrated all 24 HTML tools, JS asset modules, and newly scaffolded tool templates to unified nested semantic keys (`data-i18n*` / `azuT()`) managed directly by i18n Studio (`locales` mode); removed legacy inline dictionaries (`ES_I18N`, `I18N`) and 260+ residual hardcoded CJK UI strings; consolidated 641 duplicate static keys into 140 shared `common.shared.*` / `common.*` keys (`6,576` keys per locale, `0` missing / `0` unused / `0` roundtrip diff).

### add

1. **Unified `azu` CLI & PyPI Packaging (`pyproject.toml`, `tools/cli.py`, `tools/paths.py`)**: Added the unified `azu <subcommand>` CLI (`azu`, `azu hub`, `azu init`, `azu docs`, `azu git`, `azu changelog`, `azu paths`, `azu help`, `-V/--version`) with `azu-workflows`, `uvx`, and `python -m azu_workflows` entry points; decoupled runtime state and backups into OS-native `AZU_HOME`; upgraded metadata to PEP 639 `license`, `requires-python >= 3.10`, PEP 561 `py.typed`, and generated `CHANGELOG.md`.
2. **PyPI OIDC Publishing & 4-Step Publishing Wizard (`.github/workflows/reusable-pypi-publish.yml`, `tools/pypi_wizard.py`, `scripts/verify_wheel_install.py`)**: Added Trusted Publishing (`testpypi` / `pypi`) integrated into `release.yml` (with separate `package_name` and `pypi_package` support), gated on distribution checks and read-only wheel smoke tests, plus an interactive 4-step PyPI wizard inside Workflow Setup Wizard.
3. **Hub Tracked-Project Manager & Readiness Checklist (`tools/hub_server.py`, `tools/hub_assets/hub_projects.js`)**: Added a unified tracked-project modal (add, switch, untrack, prune, cross-iframe sync) and a 5-item repository readiness checklist (`.git`, `.gitignore`, `.github/workflows/`, `README.md`, `LICENSE`) with quick-init and deep-links into target tools.
4. **PEP 440 Version Normalization & Studio Picker (`scripts/log_utils.py`, `scripts/version_log_studio/`)**: Centralized `normalize_pep440_version()` with custom prefix/scheme, prerelease/dev/post picker, live Tag/PyPI preview badges, and automatic `prerelease` propagation.
5. **Image Tool Favicon / App Icon Packager (`tools/image_tool.html`, `tools/image_tool_assets/favicon_packer.js`)**: Added a dedicated Favicon tab supporting PNG/SVG import to export multi-size `favicon.ico`, `favicon.svg`, `apple-touch-icon.png`, PWA icons, `site.webmanifest`, `<head>` snippet, and `favicon-bundle.zip`.
6. **3-Tier UI Height Contracts & Automated Review Gates (`tools/base_ui.css`, `tools/UI_DESIGN_GUIDE.md`, `tests/test_ui_standards.py`)**: Standardized bar/control/micro height tokens, unified `/favicon.svg` auto-mounting, added a universal Guide "Back to Top" button, and enforced topbar/button/markup consistency in static tests.
7. **Remote Branch Management, Protected Branch Guards, Repo Rename & Expanded Test Suite (`tools/git_workbench.py`, `tools/git_workbench_gh_ext.py`, `tests/`)**: Added Local/Remote branch tabs (remote checkout & track, direct/coupled remote branch deletion, per-repo customizable protected-branch guards stored in `.git/config`), guarded `gh repo rename` with `origin` URL sync, and expanded automated coverage to **409 tests across 22 modules**.
8. **Full Diff Viewer Upgrades (`tools/diff_ui.js`, `tools/git_workbench.py`, `tools/git_workbench_assets/gw_core.js`)**: Updated revert arrows to directional `→` (split) / `↓` (unified); added in-gutter block stage/unstage (`+`/`−`) via `scope`-aware diffs and `apply-hunk`; added Route A inline right-side editing (`Ctrl+S` with auto-backup) and full-file untracked (`U`) editing; added collapsible unchanged regions with Expand All/Collapse Unchanged toggle, clickable Overview Ruler, and `Alt+F5`/`F7` navigation (extracted shared `createDiffGapEmitter()`).
9. **Actions Run Detail Live Refresh & Manual Refresh (`tools/git_workbench_assets/gw_terminal.js`, `tools/git_workbench.html`)**: Added 8-second live auto-polling with scroll and open-job preservation, plus a manual **Refresh** button inside the Actions Run detail modal header (bypassing caches and syncing the overview list).

### adjust

1. **Multi-Repo Defaults & Installed-Mode Generalization**: Defaulted Hub, Setup Wizard, Docs Studio, and CLI audit tools to auto-detected project roots; added `@user-backups` and `AZU_HOME` management in Hub Storage & Cache; removed redundant hyphenated script aliases (`azu-hub`, `azu-project-hub`, `azu-import-changelog`) in favor of `azu <subcommand>`.
2. **Performance & Lazy Loading**: Added `ETag`/`304` and `gzip` for local static assets, per-language lazy i18n and CodeMirror loading, Myers diff, Aho-Corasick orphan scanning (~10x faster), incremental i18n table rendering, streaming downloads, and binary pre-read skips.
3. **Repo Docs Direct Source Editing & Full Trilingual i18n**: Enabled direct in-place Source editing with per-block Diff revert and completed EN/ZH-Hant/JA semantic locale coverage across all 24 tools (`0` missing, `0` unused, `0` untranslated strings).
4. **Cross-Tool UI, Picker & Git Workbench Polish**: Unified topbar buttons, card-header close controls, copy/expand corner actions, tracked-repo picker formatting, Hub active-tool session persistence, Version & Log Studio tag-bar hierarchy, and Git Workbench error recovery modals.
5. **Trilingual Documentation & Distribution Exclusions**: Updated EN/ZH-Hant/JA READMEs and Tool Guides with `pipx`/`uvx`/`pip` installation, full `azu` CLI options, `AZU_HOME`, and 21-tool coverage; synchronized sdist/wheel and release bundle exclusion rules.

### fix

1. **Top-Layer Popover Portals, Searchable Pickers & 3-Way Template Merge**: Portaled pickers, menus, comboboxes, and drawers to the top layer with tooltip suppression; rolled out searchable `.azu-picker` across 10 tools; added `git merge-file` 3-way workflow merge with conflict-marker guards.
2. **Bidirectional Repo Picker & Hub Sync**: Fixed `azuUpgradeSelectToPicker` callback wiring, normalized active-repo sync and cross-tab broadcast guards, right-edge tooltip reflow, modal close/Escape bindings, diff revert arrows, and anti-jitter scroll alignment.
3. **RFC 9309 `robots.txt` & Git Hygiene**: Blocked query-string extension bypasses without prefix collisions; added throttled `git fetch --prune`, smart Pull recovery, UTF-8 path handling, and subprocess timeouts.
4. **Packaging, Routes & Python 3.12–3.14 Compatibility**: Fixed Python 3.14 CLI subcommand `prog` override, Python 3.12 escape-sequence warnings, Windows short-path test normalization, standalone/Hub route edge cases, read-only wheel state paths, and `CHANGELOG.md` auto-commit (`[skip ci]`).
5. **Git Workbench Staging Preview, Status Codes, Scroll & Dynamic i18n (`tools/git_workbench_assets/gw_core.js`, `tools/git_workbench_assets/gw_terminal.js`, `tools/shared_ui.js`, `tools/i18n_packs.json`)**: Preserved active diff scope and scroll position during silent block staging reloads; normalized untracked (`U`) scope state and extracted `syncChangeSelectionUi()`; displayed section-specific single status codes in Staged/Unstaged flat lists (VS Code style) while keeping `MM` in Tree view; expanded untracked directories (`-uall`) in `git status`; prevented `_attachPreActions` from wrapping `.azu-md-hl-backdrop` `<pre>` layers (fixing Release Notes Source scrolling); moved the Run Refresh button toggle past the unsaved-edits close guard; and added missing EN/JA dynamic i18n patterns for Release/PR/Actions confirmation dialogs and step durations.

## [U0.1.2] - 2026-12-26

### refactor

1. **Template UI & Shared Helpers**: Standardized menus, searchable pickers, accordions, and `<select>` controls onto shared `.azu-*` primitives; extracted `azuSyncDatalist()`, `azuCopyTerminalOutput()` (built on `azuCopyWithReset`), and unified prompt/clipboard/popover helpers in `shared_ui.js`.
2. **SEO & Version Engine Modularization**: Split `seo_studio_assets/app.js` into `rules.js`, `preview.js`, and `app.js`, shared `AI_CRAWLER_USER_AGENTS` with `seo_inspector.py`, and extracted `_read_git_semver_tags` / `_pending_or_dev_result` in `version_engine.py`.

### add

1. **Repo Docs Studio (`/repo-docs-studio`, Hub #20)**: Added README & SPDX LICENSE workbench with offline/GitHub API license lookup, repo/stack auto-detection, marker-safe bilingual README updates, 3-way diff preview, and Pre-release Readiness checks.
2. **Dual-Mode SEO & Sitemap Studio (`/seo-studio`, Hub #21)**: Added structured and generic static `sitemap.xml` / `robots.txt` / media-policy workbench with Publish Root detection, strategy presets, 0→1 onboarding, decoupled `lock_rules` with cascading field picker, and bilingual guides.
3. **SEO & OG Inspector Upgrades (`/seo-inspector`)**: Added non-public page exemptions, OG share-page scoring, error/advice breakdown, inline search/sort/status filters, and multi-level folder tree grouping.
4. **Git Workbench, GitHub Account & Release Handoff**: Added resizable Actions split-pane step log viewer, collapsible inline Commit panel with branch switcher popover, GitHub account scope/protocol inspection, HTTPS credential sync (`gh auth setup-git`), local repo Commit Author editor, and cross-tool `azu-release-handoff` flow (Log Studio → Git Workbench → Actions).
5. **Hub Productivity & Terminal Copy Buttons**: Added `Ctrl+K` `>` quick actions, themed dropdowns, Pre-release Readiness fix-dock loop, quick-run panel buttons, cancellable batched progress pills, datalist auto-suggestions, bilingual `UI_DESIGN_GUIDE`, and one-click Copy buttons across all terminal/log panels (Preflight, Quick PR, GitHub Setup, Hub CI/Pip/Cleanup, and Shared Library).
6. **Smart Test Runner (`--changed` & LPT Scheduling)**: Added `--changed` Git-diff module filtering (CLI & Hub Visual Test Runner), historical EMA timing LPT scheduling in `run_tests.py`, and persistent Node worker batching in `test_ui_standards.py`.

### adjust

1. **Batch & Snapshot Speedups**: Batched `git log` calls in `version_engine.py` and `tool_runtime.py` to cut version-snapshot scanning from >10s to sub-second; parallelized cross-repo search (`ThreadPoolExecutor`) and chunked Git stage/discard ops (`_run_git_chunked`).
2. **Quick PR Wizard Safety & Ergonomics**: Clarified "Auto-fill Commit Description" with tooltip, dynamically bound Step 4 sync target to the selected Base branch and disabled it until Step 3 merges, disabled accidental backdrop-close with in-progress close confirmation, and auto-refreshed GitHub status upon completion.
3. **Toolbar Ergonomics & Anti-Jitter**: Promoted i18n Studio's **Scan Untranslated** button to the top toolbar, folded secondary actions into compact drawers, standardized `scrollbar-gutter: stable` suite-wide, and refined Diff/Branch Graph UX.

### fix

1. **Full i18n Coverage**: Fixed `i18n_studio.py` skipping `*_assets/*.js` during untranslated scans and completed translations across all external tool scripts and dynamic patterns (0 untranslated strings).
2. **GitHub Detail Modal & Cache Sync**: Fixed stale `Draft` / `in_progress` / `OPEN` states between GitHub overview lists and detail modals (`release`, `run`, `pr`) via unified `gwClearGhCaches()`, overview-vs-cache cross-checks, queued refresh awaiting, live open-modal syncing (`gwSyncOpenGhDetailModal`), and refreshing GitHub overview after Tag & Release Wizard.
3. **UI, SEO & Cross-Platform Fixes**: Fixed `shared_ui_modals.js` `Esc` propagation over confirmation dialogs, `details.azu-collapse` flex-shrink clipping, `.azu-picker-pop` overflow clipping, overlapping Hub popovers, Embed Studio repo sync, `#link-seo-inspector` Hub jump, 3-state `dirty-badge`, subdir media scanning, and Windows UTF-8 subprocess encoding.

## [U0.1.1] - 2026-12-21

### add

1. **Git Workbench Advanced, Deep Git & Insights**: Added Compare Refs, File Blame, Hunk Partial Staging, Visual Git Bisect, Reflog Time-Machine, Block-Level Conflict Resolver, Visual Interactive Rebase (`pick`/`squash`/`reword`/`drop`), Managed Pre-Commit Hooks, Remote/Config/Patch/Submodule/Worktree panels, Single-File History (`git log --follow`), SSH/GPG Commit Signing, Top-20 `.git` Large Objects scanner, 90-Day Repo Insights, and 3 guided stepper wizards.

2. **GitHub Ops, Multi-Terminal & Bidirectional Branch Graph**: Added multi-account `gh` switching with avatar badges and quick login/HTTPS credential binding, collapsible multi-terminal sidebar with Saved Snippets, PR Diff/Checks/Review, Issues, Actions Variables, Repo Meta/Branch Protection, unified `target_commit` chip navigation with one-click jump-back, and clickable Branch Tree badges (Published/Draft Releases, Open/Draft PRs, Actions CI status, Tags, Branches).

3. **Real `git archive` Preview & Draft Release Management**: Added `preview_git_archive()` honoring `.gitattributes` `export-ignore` rules with optional test archive export (`zip`/`tar.gz`) in Release Bundle Studio and Git Workbench; surfaced GitHub `Source code (zip/tar.gz)` links on published releases; added split-pane Release Detail modal with inline Markdown Release Notes editor (`gh release edit`), interactive archive filter, and Draft publish/delete actions.

4. **Hub Workspace Ops, Self-Update & Portable Windows Bundle**: Added Cross-Repo Search, `.env` Diff Editor, Background Tools & Port Monitor, Pinned Repos (`Ctrl+K`), Batch Audit, Guided Scenario floating step dock/FAB, `POST /api/hub/self-update` with background update checks, Windows embedded-Python portable Hub bundle (`build_portable_bundle`), and floating major tag automation (`update_major_tag`).

5. **GitHub Wiki Auto-Sync & Shared UI Upgrades**: Added zero-dependency `reusable-wiki-sync.yml` + `scripts/wiki_sync.py` with a 3-step setup modal; added SVG Studio key renaming, array-variant editing, and Markdown `:svg[...]:` scanning; added reusable toolbar overflow drawer (`azu-more-drawer`), double-click inline tag chip editing, and persistent resizable modals (`azuPersistModalSize`).

### adjust

1. **Hub Active-Repo Task Sync & Tag-Anchored Versioning**: Scoped Hub Build & Verification task state per `(repo_root, task_id)` so the Tasks tab follows the top-right global project switcher (loading repo `hub_config.json` or auto-detecting standard tasks); unified `tool_runtime.resolve_repo_versions()` with `version_engine.py` so unmodified tools/guides stay on their earliest containing Git Tag (`released`) while modified targets show the upcoming release version (`pending_release`, `.ver-pill.pending`) or `{latest_tag}-dev` (`dev`); aligned test output default to `'table'`.

2. **Performance, Memory & Backup Hardening**: Accelerated cross-repo search (`git grep --untracked`), `.git` large-object scanning (O(K) min-heap), Release commit lookup (single `git show-ref --dereference` batch), `svg_auditor.py` (single-pass token-set matching), disk-streamed `preview_git_archive()`, batched Node syntax checks in `test_ui_standards.py`, LPT test chunk scheduling, bounded log/terminal/cache buffers, and streaming `BackupStore.create()` with automatic `.gitignore` + 20-snapshot pruning.

3. **UI Anti-Jitter & Layout Polish**: Standardized `scrollbar-gutter: stable`, eliminated sticky-header top-leak and border clipping (`overflow: clip`), hid redundant embedded theme toggles, added mouse-leave/Escape auto-close to Hub menus, refined Branch Tree badge hover states to zero-displacement styling, and updated Workflow Setup Wizard flow indicator glow and `update_draft` toggle.

### refactor

1. **Suite-Wide Modularization & Complexity Reduction**: Extracted inline scripts from 5 large HTML tools (`repo_guard`, `exif_inspector`, `tool_scaffolder`, `release_bundle_studio`, `svg_studio`) into external `tools/<ns>_assets/*.js` modules; split `shared_ui.js` into 3 core modules (`shared_ui.js`, `shared_ui_widgets.js`, `shared_ui_layout.js`); split Git Workbench and Hub ops into dedicated backend/frontend modules; and reduced cyclomatic complexity of 5 backend dispatchers/normalizers from CC 64–96 down to CC 2–8.

2. **Shared Helper Consolidation & Dead Code Removal**: Unified `window.getHubActiveTargetDir`, `window.azuWithBtnBusy`, `azuClampViewportPos()`, `createAutocompletePopover()`, `window.gwCreateModal`, `diff_utils.build_unified_diff()`, `tool_runtime.resolve_git_repo()` / `run_git()` / `mask_url_credentials()` / `build_commit_earliest_tag_map()` / `semver_tuple()`, and Hub GET/POST dispatchers; removed dead routes, unused CSS selectors (`.azu-diff-line`), and duplicate helpers.

### fix

1. **Security, Privacy & Backup Guards**: Moved Embed Studio local test Webhook profiles to `sessionStorage`, masked URL credentials in Git/Wiki outputs, blocked symlink traversal in `wiki_sync.py`, rejected negative `Content-Length`, clamped locked Project Hub `target_dir`, and switched `update_major_tag.py` to `http.extraheader` auth.

2. **Release Workflows, Runtime & Windows Compatibility**: Fixed `draft`/`prerelease` ternary inversion and portable ZIP nesting in `release.yml` / `workflow_generator.py`; implemented missing `tool_runtime.run_tool_server()` and `backup_store.backup_file()`; enforced LF line endings for temporary `.patch` files on Windows; fixed multi-account `gh auth login` exit codes, relative archive downloads, Draft Release `0001-01-01` zero-dates, and `azu_hub.bat` errorlevel fallback.

3. **Frontend & Interactive Tool Fixes**: Fixed `embed_studio.js` calling non-existent `window.azuEscHtml` (`window.azuEsc`), broken `window.azuSetActiveRepo` fallback in `hub_core.js` (`window.azuNotifyActiveRepo`), and dead `window.azuFmt` branch in `wizard_core.js`; fixed single-layer scrolling in Diff/PR/Hunk/Conflict modals, unified diff trailing-newline merging, full-hunk active-change cyan indicator bar in `diff_ui.js`, i18n Studio `policy` revert phantom dirty state, GitHub Ops grid row clipping, and grouped Hub tool search filtering.

## [U0.1.0] - 2026-12-17

### add

1. Added **7 new Hub tools** (18 total): **Git Workbench** (split Diff with block revert/discard, 3-mode tree, one-click **Stage All & Commit**, **Pull**, bidirectional branch merge, Branch/Stash/Tag, `gh` CLI panel with live PR CI check badges, PR `Head → Base` & `--fill`, Merge/Squash/Rebase & Close, Publish Draft Release, Delete Secret, full Actions management (GitHub-style left Workflow sidebar on expand, workflow/status filters, `workflow_dispatch` trigger with auto-parsed YAML inputs, cancel running runs, delete runs, enable/disable workflows, and conditional 15s auto-polling with scroll preservation while CI runs), 2-stage failed-log & Markdown preview, and interactive auto-refresh terminal with quick-command cheat sheet, action-specific tooltips, Tab completion, `cls`, and resizable height), **Release Bundle Studio**, **Windows Launcher & PWA Bridge** (`azu://` + `.exe`), **External Link Checker**, **SVG Icon Studio**, **SEO/PWA Inspector**, and **Workflow & Dependency Auditor**.
2. Added the **4-step Quick PR & Merge Wizard** built on a reusable **`azuOpenStepperModal`** component with persisted modal sizing (`azuPersistModalSize`), compact clickable step pills, one-click `Run Steps 1→2`, unified right-pane **Changes & Diff** + **Live Terminal Output** tabs (directory quick-filter chips, `U`/`M`/`A`/`D` status badges with tooltips, inline single-file stage/unstage/discard, partial block revert, and aligned commit modes), live CI polling, **Open on GitHub**, confirmation-gated PR merge, and base-branch `git pull --ff-only`.
3. Added **3-Way Baseline Sync & Customization Protection** in Workflow Setup Wizard (`tools/init_workflow.py`, `wizard_registry.js`, `wizard_builders.js`, `diff_ui.js`): `template_hashes` baseline tracking, 3-state sync badges (`Synced` / `Synced · N customized` / `Template Update` / `Both Modified`), `# azu:custom-start` … `# azu:custom-end` preserved custom blocks, `# azu-workflows: ignore` header opt-out (read-only pill), per-file **Pin / Unpin** (`/api/registry/pin-file`), **Keep Current as Baseline** (`/api/registry/accept-baseline`), and Diff Modal quick actions (`Pin current file`, `Keep on disk as baseline`).
4. Added the **Git Workbench Rule Manager** (`.gitignore` / `.gitattributes` / `.release_bundle.json`): resizable left-right split with live file-tree preview (sizes, `>5MB` warnings, `git check-ignore -v`), `Blocks / Raw Text / Diff` modes, collapsible draggable groups (auto-collapse while dragging), rule drag-and-drop (including into collapsed groups), inline edit, `!` negation, hit filters, and 60-step **Undo / Redo** (`Ctrl+Z` / `Ctrl+Y`).
5. Added **AzuWorkflows Settings** (`azuOpenSettingsModal`) with per-action **Confirmation Preferences** ("Don't show again" on reversible prompts; high-risk actions stay protected).
6. Added one-click **`__pycache__` Cleaner** (`scripts/clean_pycache.py`), **Hub Actions Rerun Failed**, **Draft Release**, **Prune Backups >30d**, **Local Backup Restore** (`/api/hub/restore-backup` with timestamped `vls_discard` / `git_discard` snapshot listing & file preview), and **Remove Missing Tracked Items** (`/api/registry/prune-missing`) + log reload in Version & Log Studio.
7. Added **Hub Visual Unit Test Runner Live Progress & Master-Detail Inspection** (`tests/run_tests.py`, `tools/hub_server.py`, `tools/hub_assets/hub_core.js`, `tools/hub_assets/hub.css`): `--json-progress` NDJSON streaming and `POST /api/hub/test-runner-stream` displaying real-time progress bar, percentage, completed/passed/failed/skipped counts, chunk progress, latest finished module, and 100ms elapsed timer; resizable Master-Detail split with synchronized left/right scroll heights, draggable vertical splitter, clickable Pass/Fail/Skip KPI filters, segmented module bars (`OK`/`SKIP`/`FAIL`), per-test skip reasons/tracebacks, single-test & single-module re-runs, and shared viewport-locked full-workbench expand/collapse (`hubWorkbenchExpand` + `.hub-wb-expanded`, Chromium `::details-content` flex-scroll fix, modal-safe `Esc` guard) with pure-Flex fixed headers and independent scrollbars—also adopted by the Hub CLI Console (`#console-card`) and GitHub Actions CI panel (`#hub-ci-collapse`).
8. Added offline **CodeMirror 6 Markdown editor** with smart list wrap, hierarchical Block View, live Discord Embed limit pills, and draggable **Section & Scope Presets** in Version & Log Studio.
9. Added **`README.ja.md`** with tri-lingual README switcher, subtle occludable bottom-right brand watermark (`Azustock Co., Phy`), 16 bilingual guides (32/32 tracked in `.azu_versions.json`), and **261 unit tests** across 17 modules (**40/40 SVG keys**, 0 inline `<svg>`).

### change / update

1. Unified all tools to a full-width layout with draggable splitters (extended `azuBindSplitter()` with percentage-unit mode and iframe pointer-event protection), persisted modal dimensions (`azuPersistModalSize`), consistent `Expand` / `Collapse` SVG toggles, unified `data-svg="x"` close buttons, and responsive stacking; moved **Git Workbench** into the Release group directly after **Version & Release Log Studio** in both main and project Hubs.
2. Modularized the 6 largest monolithic tool HTMLs into `*_assets/` bundles and extracted shared helpers into `tool_runtime.py`, `release_bundle.py`, `hub_server.py` (`_build_test_runner_cmd()`), `run_tests.py` (`CoutTestResult._record_result()`), and `shared_ui.js` (including `azuGitStatusMeta()`, `azuPersistModalSize()`, and shared `_norm_rel_path()` / `_find_registry_index()` in `tools/init_workflow.py`).
3. Redesigned Version & Log Studio preview tabs (floating TOC) and aligned the **Preflight Wizard** with Quick PR: unified right-pane **Changes & Diff** + **Live Terminal**, single-row merged Diff header (`opts.toolbarTarget`) with SVG expand toggle, single-file stage/unstage/discard, and partial block revert (`/api/git/apply-file-text`, `/api/git/stage-file`, `/api/git/discard`).
4. Upgraded `tools/diff_ui.js` with **smart DP line alignment** (`alignBlockLines`), **character-level sub-token highlighting** (`refineInlineSegment`), Split View `−`/`+` sign gutters, VS Code-style diagonal hatch on unmatched cells, clear blank-line highlight bands, and `onDiscardClick` confirmation handling.
5. Migrated `i18n_studio` & `i18n_packs.json` to an English-pivot schema (`zh_to_en` + `en_to_<lang>`) with 100% `zh-Hant` / `en` / `ja` parity (3,100+ entries), and optimized runtime i18n in `tools/shared_ui.js` with first-character bucket indexing for `zh_to_en_patterns` (388/443 patterns indexed across 119 buckets), per-language `translateCache`, `zh-Hant` fast-path skip, `<pre>` and pure-numeric/symbol exclusion, and `requestAnimationFrame`-batched `MutationObserver` updates.
6. Grouped Project Hub **Version Overview** by origin (**Project** vs. **Shared Tools**), stabilized Hub topbar quick-switch tabs with zero-jitter hover-overlaid close buttons and floating scroll arrows, and upgraded `tests/run_tests.py` with parallel execution, preflight checks, `--lf` / `-k`, and root-cause deduplication.

### fix

1. Fixed `diff_ui.js` ScrollSpy loops, change-counter selector, discard confirmation cancel state (`onDiscardClick`), and stale-request / toolbar-clear guards in Quick PR & Preflight Diff loaders; fixed CM6 reverse-jump highlight, `Ctrl+Z` / `Ctrl+Y` undo/redo, popup z-index clipping, and sticky-tab/scrollbar jitter.
2. Fixed Git Workbench Windows CRLF diffs, CJK path quoting, staged discard to `HEAD`, `_resolve_github_repo_url` crash, Release/PR Markdown preview `[object Object]` (`azuRenderMarkdown().html` unwrap), terminal single-focus outer scrollbar overflow, Rule Manager Flexbox squashing, stale drafts on repo switch, and `gh` CLI mismatches.
3. Fixed Project Hub timer jitter (`tabular-nums`), finished-card double-click, Hub topbar repo switcher `/api/registry/list` 404 (updated to `/api/registry`), `#wizOptSearch` styling, Hub tool-layout save (`api()` method signature), Hub/tool watermark overlap, `/api/registry/sync-all` baseline persistence + live i18n refresh in `renderTrackedRepos()`, and `OSError` / button-disable guards in Local Backup Restore.
4. Fixed instant language-switch (`azu:langchange`) live re-rendering across the Hub Visual Unit Test Runner (`_hubTrRerender`), Local Backup Manager modal, and Git status badge tooltips (`data-azu-ui-title`), cleared `translateCache` on `azuRegisterPageMessages()`, removed duplicate `_syncUiStrings()` calls, and patched 7 missing EN/JA translations in `tools/i18n_packs.json`.
5. Fixed `release.yml` & `workflow_generator.py` dispatch timing under `draft: true`, removed invalid step-level `secrets.*` expressions in `reusable-pypi-publish.yml` and `reusable-link-check.yml` (guarded via `env` inside `run:`), upgraded Cross-Repo Dispatch to multi-repo tag chips, unified OS-aware `gh` setup guidance (`azuOpenGhSetupModal`), and aligned Discord Embed description priority.
6. Fixed CSS cascade/light-theme tokens, grid overflows (`minmax(0, 1fr)`), and color-picker sizing.
7. Hardened `release.yml` to least-privilege `contents: read`, added `guard_local_post()` CSRF checks on local `POST` endpoints, and documented Privacy & Access Policy in `README*.md`.

## [U0.0.5] - 2026-12-11

### add
1. Upgraded Hub Quick Jump (`Ctrl+K`) in `tools/hub.html` to a two-column category browse layout with safe-triangle hover protection (`window.azuPointInTriangle`) that automatically switches to flat search results on input.
2. Added pure manual-dispatch mode (`log_release_manual_only`, disabling `on.push` and exposing runtime `draft` / `prerelease` / `tag_override` inputs) to `tools/workflow_generator.py`, `tools/init_workflow.py`, and `tools/init_workflow.html` with full round-trip parsing.
3. Mounted built-in Guide buttons (`#openGuideBtn`) and modals (`#guideModal`) across all remaining 7 web tools (`repo_guard.html`, `text_inspector.html`, `exif_inspector.html`, `webp_converter.html`, `image_tool.html`, `shared_lib.html`, `tool_scaffolder.html`), added bilingual guides (`tools/guides/shared_lib*.md`, `tool_scaffolder*.md`), and enabled automatic `/api/guide` fallback resolution in `tool_runtime.make_tool_handler()`.
4. Registered `site_preview` (`site_preview.py` + `site_preview_shell.html`) in `tools/shared_lib.py` (`SHARED_CATALOG` and `OPTIONAL_PACKS`) with trilingual descriptions in `tools/i18n_packs.json`.
5. Added `_extract_md_title()` in `tools/project_hub.py` to auto-extract Markdown `# H1` titles for discovered project guides, added `st.i18n.zh` merge support in `tools/hub.html`, and added regression test `test_check_remote_release_update_signature` in `tests/test_shared_lib.py`.
6. Added auto-generated localized per-module reference documentation to `/api/guide?tool=shared-library` (`append_catalog_reference_markdown()` in `tools/shared_lib.py` and `tools/tool_runtime.py`) covering all 19 shared modules (metadata, AST-extracted API signatures, bridge snippets, and embedded standalone tool guides), paired with `window.azuOpenGuide(sectionHint)` direct section jumping in `tools/shared_ui.js` and Guide buttons on both Catalog cards and Attach checkboxes in `tools/shared_lib.html`.
7. Added single and batch backup deletion (`POST /api/lib/backups/delete`, preferring Recycle Bin with path-traversal protection) and selection toolbar controls in `tools/shared_lib.py`, `tools/shared_lib.html`, and `tools/i18n_packs.json`.
8. Expanded `tools/exif_inspector.py` and `tools/exif_inspector.html` with full Author/Copyright signing across JPEG, PNG, WebP, and SVG (including UTF-8 `Artist`/`Copyright`, UTF-16LE `XPAuthor`/`XPComment`, PNG `tEXt`/`iTXt`, and SVG Dublin Core `<metadata>`), quick copyright templates, suffix toggles, preview copy, legal disclaimers, clickable stat-pill filters, and an Author/Copyright signature filter dropdown (`#authorFilterSelect`).
9. Replaced full-image EXIF backups with a per-image 1-entry metadata-only Backup Manager (`.azu-backups/exif_meta_backups.json`, supporting list, field-by-field diff compare, single/batch restore, and delete) in `tools/exif_inspector.py` and `tools/exif_inspector.html`.
10. Added cancelable chunked batch progress (`window.azuRunBatched()`, `window.azuLoadingUpdate()`, `AbortController` cancel button on `.azu-fetch-pill`), shared per-input Undo/Redo (`window.azuBindInputUndo()` / `window.azuSetInputValWithUndo()` / `window.azuResetInputUndo()`), shared tracked-repo picker (`window.azuPopulateRepoSelect()`), modal background `inert` lock (exempting `.azu-fetch-pill`), and Guide TOC heading flash highlighting in `tools/shared_ui.js` and `tools/base_ui.css`.
11. Added i18n untranslated-string scanner checks and unified Undo/Redo keybinding helpers across `tools/i18n_studio.py`, `tools/i18n_studio.html`, `tools/embed_studio.html`, `tools/init_workflow.html`, and `tests/test_i18n.py`.
12. Upgraded `window.azuBindSearchPicker()` in `tools/shared_ui.js` and `tools/base_ui.css` with an optional two-column category sidebar (`sidebarThreshold`) plus safe-triangle hover protection (`window.azuPointInTriangle`), enabled for the Preview Version picker in `tools/embed_studio.html` whenever a repository has more than 3 minor version series (auto-switching back to flat search results on input).
13. Added cross-origin iframe-safe in-page modal dialogs (`window.azuConfirm()` and `window.azuPrompt()`) to `tools/shared_ui.js` with light/dark theme styling, multi-line message support, inline validation, danger styling, `Enter`/`Escape` keyboard handling, and `azuTranslateText` localization.

### change / update
1. Standardized tool/platform brand display names to **AzuWorkflows** across README files, Hub metadata, Shared Library / Tool Scaffolder UI, `tools/i18n_packs.json`, and documentation guides while keeping Git repository slugs and filesystem paths unchanged.
2. Added human-readable bilingual mode badges and tooltips (`Hybrid`, `Vendor Copy`, `Dynamic Bridge`) in `tools/shared_lib.html` and expanded `_mountAutoThemeToggleBtn()` guards in `tools/shared_ui.js`.
3. Adjusted Shared Library backup auto-pruning retention (`backup_files` in `tools/shared_lib.py`) to keep the latest 5 snapshots and auto-refresh the backup list after pruning.
4. Extracted shared EXIF target-resolution (`_resolve_unique_targets`), metadata backup merging (`_merge_meta_backups`), and PNG text encoding (`_add_png_text`) helpers in `tools/exif_inspector.py`, wired `tools/exif_inspector.html` to reuse `window.azuRunBatched`, `window.azuBindInputUndo`, `window.azuCopyText`, and live `azu:langchange` re-rendering, and delegated `tools/hub.html` safe-triangle checks to `window.azuPointInTriangle`.
5. Updated the disconnect banner's Retry Connection action (`retryConnection()` in `tools/shared_ui.js`) to automatically reload the page (`location.reload()`) once `/api/heartbeat` succeeds.
6. Replaced all 24 native browser `prompt()` / `confirm()` calls across 9 web tools (`scripts/version_log_studio/studio.html`, `tools/exif_inspector.html`, `tools/repo_guard.html`, `tools/embed_studio.html`, `tools/hub.html`, `tools/i18n_studio.html`, `tools/shared_lib.html`, `tools/text_inspector.html`, and `tools/webp_converter.html`) with `window.azuPrompt()` and `window.azuConfirm()` so confirmation and input prompts work reliably inside cross-origin Hub iframes.

### fix
1. Fixed `TypeError` in `tools/shared_lib.py` (`check_repo_update(root, force=force)`), `NameError` in `tools/hub_server.py` (`/api/hub/drift` calling `tool_runtime.send_json`), and `switchTab('project')` -> `switchTab('attach')` blank-screen bug on `?target_dir=` in `tools/shared_lib.html`.
2. Fixed property mismatches in `tools/diff_ui.js` (`buildFileReviewItems()` reading `rel_path` / `diff_text` / `added` / `removed` / `has_changes` / `old_text` / `new_text`) so diff review modals no longer falsely report `+0 -0` on real file changes.
3. Wired remaining hardcoded English UI strings in `tools/diff_ui.js` (`openReviewModal`, `openHistoryModal`, `renderRichPreview`), `tools/shared_lib.html`, `tools/shared_ui.js`, `tools/hub.html` (Multi-Repo Drift table headers and `#quick-switch-bar` auto-i18n), and `tools/exif_inspector.html` to `tx()` / `tools/i18n_packs.json`, and re-rendered dynamic views live on `azu:langchange`.
4. Added `tools.build.bundle_frontend` fallback in `tools/site_preview.py` (`_ensure_fresh_main_js`) so standalone preview execution inside downstream sites reliably auto-bundles `main.js`.
5. Fixed UTF-8 CJK and `©` symbol `???` corruption in JPEG/WebP/PNG EXIF `Artist` (315) and `Copyright` (33432) during signing and copyright-preserving strip (`strip_image_metadata(..., preserve_copyright=True)`), fixed PNG `UnicodeEncodeError` by using `add_itxt` for non-ASCII text, and preserved `icc_profile` on backup restore in `tools/exif_inspector.py`.
6. Fixed `_capture_metadata_backup()` and `compare_metadata_backup()` reading the wrong EXIF keys (`exif` / `tag`), fixed EXIF strip-button count mismatch, prevented loading pills from sticking when progress updates run, and fixed modal container sizing and `#quick-switch-bar` 28px fade-mask scroll clearance in `tools/hub.html`, `tools/repo_guard.html`, `tools/base_ui.css`, and `tools/shared_ui.js`.
7. Excluded `<iframe>` elements from the global custom tooltip handler in `tools/shared_ui.js` so embedded tool tabs no longer trigger spurious floating tooltips from accessibility `title` attributes, and ensured two-column search picker transient hover state resets cleanly on close and re-aligns accurately on open.
8. Added `normalize_primary_status()` safeguard in `scripts/discord_release.py` (and `TestDiscordStatusSafeguard` in `tests/test_workflows.py`) so legacy comma/slash-separated `detail.json` `status` strings automatically fall back to the first primary uppercase tag for embed colors, `[STATUS]` prefixes, `mention_tags`, and `silent_tags`.
9. Registered `.azu-dlg-backdrop` in `_OPEN_MODAL_SEL` and exempted it from `_closeTopOpenModal` in `tools/shared_ui.js` so `azuConfirm()` / `azuPrompt()` dialogs opened on top of another modal are never locked by background `inert` attributes or left unresolved on `Escape`.

### remove
1. Removed duplicate manual `#btnThemeToggle` from `tools/shared_lib.html`, dead CSS rule `.nav-menu-lbl` and redundant `_ptInTri` alias from `tools/hub.html`.
2. Removed unused `shutil` import and dead `backup_dir` parameter from `tools/exif_inspector.py`, and removed duplicated local batch-runner, input undo/redo, and raw clipboard code from `tools/exif_inspector.html`.

## [U0.0.3] - 2026-12-09

### add
1. Added automatic expand/collapse toggle buttons for multi-line `<textarea>` fields across Hub tools, with live language switching and theme-aware tooltips.
2. Added GitHub repository quick links in the Hub dropdown menu (active repository plus `Azu-Workflows` in Project Hub).
3. Added a universal **Run Build** hook interface in `Version & Log Studio` (supporting `extensions.build_actions` in `tools/.azu_versions.json` and auto-bridging `tools/hub_config.json`) with an immediate live-streaming output dialog.
4. Added `--pre-release` CLI mode in `studio_server.py` and registered `azu-workflows` build hooks to sync `tools/tool_versions.json` and run unit tests from **Run Build**.

### change / update
1. Synced the Hub browser tab title to the active Hub name with live language updates, and reorganized the Hub dropdown menu grouping and width.
2. Locked `Version & Log Studio` to the active repository inside Project Hub and unified the **User Guide** button across all three studio tabs.

### fix
1. Fixed orphaned textarea toggle buttons in `Version & Log Studio` Block View and aligned `shared_ui_zh` / `shared_ui_ja` key sets in `tools/i18n_packs.json`.
2. Fixed preview click-to-jump in `Version & Log Studio` Block View so clicking individual list items unfolds and scrolls to the exact item block.
3. Fixed duplicate theme toggle buttons, hardened build-hook command validation, and added error/sync-fallback guards to the build-output polling loop so it never hangs on error or un-restarted servers.

## [U0.0.2] - 2026-12-08

### add
1. Added `text_inspector`, `image_tool`, `webp_converter`, `repo_guard` GUI (`.repo_guard.json`, masked preview modal, OS file reveal, one-click ignore, `git rm --cached` copy), and **`Shared Library`** (`shared_lib.py` / `shared_lib.html`, schema v2 `manifest.json` with `bridge`/`vendor`/`hybrid` modes and `path_map`) to Hub.
2. Added zero-dependency shared modules (`atomic_io.py`, `azu_bridge_template.py`, `markdown_code.py`, `path_utils.py`) and runtime helpers (`tool_runtime.py`: `parallel_map`, `reveal_path_in_os`, `append_step_summary`, glob/token utilities).
3. Added `tools/svg_auditor.py`, `tools/link_checker.py` (dry-run/live HTTP modes + `reusable-link-check.yml`), and `scripts/site_health_check.py` (publish-size baseline diffing, `feed.xml`, EXIF, and WebP gates).
4. Added `reusable-python-ci.yml`, `tools/release_bundle.py` (`.release_bundle.json`, `--sha256`, Wizard Step 3 import/preview), POSIX `.sh` launchers, `requirements-optional.txt`, and `.gitattributes`.
5. Expanded `reusable-pages-deploy.yml`, `reusable-pypi-publish.yml` (`smoke_import`, TestPyPI), and Discord notifications (`PRERELEASE_DISCORD_WEBHOOK`, `ALERT_DISCORD_WEBHOOK`, threads, silent flags, asset lists).
6. Added Hub ergonomics: local-first tool ordering, drag-and-drop `Customize Tools & Order` modal (`/api/hub/tool-layout` saving to `hub_config.json`), on-demand GitHub update checker, Global Theme Palette sync, tab UX (auto-scroll, middle-click close, MRU return, right-click menu, `Alt+[`/`]`/`W`), `Ctrl+K` Palette `Tab` cycling, project `i18n` passthrough, `{azu_workflows}` task path expansion, `azuBindBeforeUnload()`, unified `Esc` modal closing, and compact auto-injected header theme/close buttons (`azuRequestCloseTool()`).

### change / update
1. Standardized all Hub tools onto `base_ui.css` (`100%` test coverage), unified grouped sequential tool/task numbering, added `svg_auditor` and `link_checker` tasks to `hub_config.json`, and switched `tests/run_tests.py` to emoji-free subcategory table output (defaulting to built-in `table`, **155** tests total).
2. Decoupled `json_utils.py` / `build_cache.py` via `atomic_io.py`, upgraded `exif_inspector` (XP UTF-16LE, PNG/XMP/SVG, `preserve_copyright`), and accelerated scanning/Wizard/registry operations with caching and parallel workers.
3. Standardized core code to English-only (`0` CJK in `shared_ui.js`, `0` untranslated strings in `tools/i18n_packs.json`), updated `local-tools` ZIP bundling, and refreshed bilingual guides and examples.

### fix
1. Fixed `diff_ui.js` review/history modals (`azu-diff-dialog` styling, split-pane scrollbars, badge classes, light-theme overrides), sticky header scroll bleed in Version Log Studio, and remaining hardcoded dark backgrounds across tools.
2. Fixed `tool_scaffolder` / `init_workflow` manifest `packs` & bridge handling, `markdown.js` URL double-escaping, `shared_lib` non-git version fallback, Python 3.9 PEP 604 & UTF-8 subprocess issues, and `repo_guard` blank `max_file_mb` (`0` = disabled) & self-scan false positives.
3. Fixed GitHub Actions workflow/script edge cases (`alert_on_failure`, Windows `compileall`, `reusable-log-release.yml` path safety, `site_health_check` EXIF/publish exclusions, Wizard disabled gates & registry sync cleanup), image/EXIF handling, and dead routes/code.

## [U0.0.1] - 2026-12-04

**U0.0.1**

### [NEW] Initial Public Release of `azu-workflows`

First baseline release of the shared reusable GitHub Actions workflows, universal version & changelog engine, Discord embed studio, and unified local tools hub.

#### Reusable GitHub Actions Workflows
- **`reusable-log-release.yml`**: Discovers the latest public `logs/**/detail.json` entry (supporting 3- and 4-segment versions such as `U1.0.1.1`, skipping `hidden: true` and `no_track: true` drafts) and creates the Git tag and GitHub Release with exponential-backoff retries.
- **`reusable-discord-release.yml`**: Publishes styled Discord Release Embeds with status color mapping, pre-release styling (`prerelease_color`, `skip_prerelease`, `suppress_mention_on_prerelease`), role mentions, clean version-free PyPI links, and generic author resolution (`author_mode`: `actor` / `owner` / `custom` / `release`).
- **`reusable-pages-deploy.yml`**: Concurrency-safe static site build, verification, caching, and GitHub Pages deployment workflow.
- **`reusable-pypi-publish.yml`**: Python package testing, log-to-`__version__` sync, distribution verification, and PyPI Trusted Publishing (OIDC).

#### Unified Local Tools Hub & Shared Base
- **Project Hub (`azu_hub.bat`)**: Single-row navigation hub with `Ctrl+K` categorized Quick Jump palette, full keyboard navigation, automatic idle/tab-close shutdown, and live `en` / `zh-Hant` i18n switching (including bilingual `/api/guide?lang=` guides).
- **Workflow Setup Wizard (`init_workflow.bat`)**: Visual generator, diff-preview confirmation, backup & rollback, one-click tracked repo sync, Undo/Redo history, and dynamic `git remote` / local actor detection.
- **Discord Embed Studio (`embed_studio.bat`)**: Live resizable Discord Embed preview, pre-release & default `author_mode` controls, and diff-gated config saving.
- **Version & Log Studio (`azu_version_log.bat`)**: 4-tab workspace (`Logs`, `Tracking`, `Embed Style`, `Workflow Setup`) with single-pass `git log` dynamic versioning, custom `detail.json` `version` override, `hidden` draft warning, auto-hiding Discord preview when Discord release is not configured, and dynamic bridge auto-detection (`../azu-workflows`).
- **EXIF Inspector, Tool Scaffolder & i18n Studio**: Local image EXIF inspection/stripping with folder browser & path filter, `_azu_base` scaffolder, and multi-language translation manager.

#### Packaging & Verification
- **External Release Bundle (`scripts/build_release_bundle.py`)**: Automatically attaches a clean `azu-workflows-local-tools-<tag>.zip` asset to each GitHub Release containing external local tools and bilingual guides while excluding internal tests and maintainer-only utilities.
- **Automated CI & Tests**: Self-hosted `ci.yml`, `release.yml`, and **95 unit tests** (`python -m tests.run_tests`).
