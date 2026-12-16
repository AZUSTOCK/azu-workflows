## add

1. Added **7 new Hub tools** (18 total): **Git Workbench** (split Diff with block revert/discard, 3-mode tree, Stage/Commit/Push, Branch/Stash/Tag, `gh` CLI panel with 2-stage failed-log & Markdown preview, auto-refresh terminal), **Release Bundle Studio**, **Windows Launcher & PWA Bridge** (`azu://` + `.exe`), **External Link Checker**, **SVG Icon Studio**, **SEO/PWA Inspector**, and **Workflow & Dependency Auditor**.
2. Added the **Git Workbench Rule Manager** (`.gitignore` / `.gitattributes` / `.release_bundle.json`): resizable left-right split with live file-tree preview (sizes, `>5MB` warnings, `git check-ignore -v`), `Blocks / Raw Text / Diff` modes, collapsible draggable groups (auto-collapse while dragging), rule drag-and-drop, inline edit, `!` negation, hit filters, and 60-step **Undo / Redo** (`Ctrl+Z` / `Ctrl+Y`).
3. Added **AzuWorkflows Settings** (`azuOpenSettingsModal`) with per-action **Confirmation Preferences** ("Don't show again" on reversible prompts; high-risk actions stay protected).
4. Added one-click **`__pycache__` Cleaner** (`scripts/clean_pycache.py`), **Hub Actions Rerun Failed**, **Draft Release**, and **Prune Backups >30d**.
5. Added offline **CodeMirror 6 Markdown editor** with smart list wrap, hierarchical Block View, live Discord Embed limit pills, and draggable **Section & Scope Presets** in Version & Log Studio.
6. Expanded `shared_ui.js` / `base_ui.css` with custom date/color pickers, draggable `.azu-splitter`, auto-injected `#guideModal`, 16 bilingual guides (32/32 tracked in `.azu_versions.json`), and **244 unit tests** (**40/40 SVG keys**, 0 inline `<svg>`).

## change / update

1. Unified all tools to a full-width layout with draggable splitters, consistent `Expand` / `Collapse` controls, unified `data-svg="x"` close buttons, and responsive stacking.
2. Modularized the 6 largest monolithic tool HTMLs into `*_assets/` bundles and extracted shared helpers into `tool_runtime.py` and `release_bundle.py`.
3. Redesigned Version & Log Studio preview tabs (floating TOC) and split **Preflight Wizard** (zero-horizontal-scroll Diff + Live Terminal).
4. Migrated `i18n_studio` & `i18n_packs.json` to an English-pivot schema (`zh_to_en` + `en_to_<lang>`) with full `zh-Hant` / `en` / `ja` coverage.
5. Grouped Project Hub **Version Overview** by origin (**Project** vs. **Shared Tools**) and upgraded `tests/run_tests.py` with parallel execution, preflight checks, `--lf` / `-k`, and root-cause deduplication.

## fix

1. Fixed `diff_ui.js` ScrollSpy loops and change-counter selector; fixed CM6 reverse-jump highlight, `Ctrl+Z` / `Ctrl+Y` undo/redo, popup z-index clipping, and sticky-tab/scrollbar jitter.
2. Fixed Git Workbench Windows CRLF diffs, CJK path quoting, staged discard to `HEAD`, `_resolve_github_repo_url` crash, Rule Manager Flexbox squashing, stale drafts on repo switch, and `gh` CLI mismatches.
3. Fixed Project Hub timer jitter (`tabular-nums`), finished-card double-click, `/api/registry/list` 404s, and `#wizOptSearch` styling.
4. Fixed `release.yml` & `workflow_generator.py` dispatch timing under `draft: true`, upgraded Cross-Repo Dispatch to multi-repo tag chips, unified OS-aware `gh` setup guidance (`azuOpenGhSetupModal`), and aligned Discord Embed description priority.
5. Fixed CSS cascade/light-theme tokens, grid overflows (`minmax(0, 1fr)`), and color-picker sizing.
6. Hardened `release.yml` to least-privilege `contents: read`, added `guard_local_post()` CSRF checks on local `POST` endpoints, and documented Privacy & Access Policy in `README*.md`.