## add

1. **Repo Docs Studio (`repo-docs-studio`)**: Added Hub tool #20 for hybrid SPDX `LICENSE` generation and modular bilingual `README` building (`<!-- azu:xxx:start/end -->` non-destructive updates), with 3-way preview (`即時渲染` / `原始碼` / `AzuDiffUI` pre-save diff), dual-mode editing, atomic `.azu-backups`, Hub Readiness integration, and bilingual guides.

2. **Git Workbench 0→1 Bootstrap, Clone & Git LFS**: Added topbar **新建 / Clone** entry and upgraded stepper wizards supporting auto-folder creation (`create_dir`), `git clone` (branch & `--depth 1`), `gh repo create` (Private/Public + origin push with `azuConfirm`), cross-tool handoff to Repo Docs Studio / Init Workflow, live `$ git ...` command previews, `commit -s`/`--no-verify`, `pull --rebase`, `push --force-with-lease`, and a dedicated **Git LFS** panel (`/api/git-wb/lfs-status`, `/api/git-wb/lfs-action`).

3. **Git Workbench Inline Commit, Actions Step Logs & Branch Popover**: Redesigned the Changes commit box with a 1-line collapsed quick bar, split commit menu, collapsible Conventional Commit chips, clickable branch-switcher popover, and a resizable split-pane Actions Run Detail modal streaming step-level vs. full-job logs (`gh_run_job_log`).

4. **Level-2 Shared UI Primitives & Suite-Wide Rollout**: Added `.azu-zone`, `azuCreateFloatingActionBar()`, `azuCreateHandoffDock()` / `azuPublishHandoff()` / `azuConsumeHandoff()`, and `azuBindDualModeEditor()` in `base_ui.css` / `shared_ui_widgets.js`; rolled out floating batch bars (Git Workbench Changes + 4 media/text tools), stepper wizards, 4-way media handoff loop, and `UI_DESIGN_GUIDE` (EN / zh-Hant).

5. **Hub Quick Actions, Readiness Fix Loop & Release Handoff**: Added `Ctrl+K` `>` command mode, themed `.azu-menu-wrap` dropdowns, collapsible-header quick-run buttons, Readiness Dashboard persistent fix checklist loop (`#hub-scen-dock`), and zero-reload `azu-release-handoff` from Version & Log Studio to Git Workbench + one-click Actions tracking.

6. **Cancellable Progress Pills & Datalist Auto-Suggestions**: Upgraded WebP Converter and Media Pipeline to cancellable `azuRunBatched()` progress pills, added stepped `azuLoading()` feedback on Git/Hub/Init batch ops, and added `<datalist>` suggestions plus horizontal drag-to-scroll.

## adjust

1. **Parallel Search, Chunked Git Ops & Full Command Visibility**: Parallelized `cross_repo_search` (`ThreadPoolExecutor`), batched `git_stage_files` / `git_discard_paths` via `_run_git_chunked()`, and routed all `git_workbench_deep` / `git_workbench_insights` Git calls (including interactive rebase) through shared `run_git()` so 100% of commands appear in the Terminal panel.

2. **Stepper Modal Ergonomics & Toolbar De-Cluttering**: Enlarged `azuOpenStepperModal` (`min(1520px, 100vw - 20px)` × `min(93vh, 960px)`, left column `440px`), enabled default `autoAdvance: true` with double-rAF full-card visibility scrolling, and folded secondary toolbar actions into `.azu-more-drawer` / `.azu-menu-wrap`.

3. **Suite-Wide Anti-Jitter & Diff Polish**: Standardized `scrollbar-gutter: stable` across scroll containers (gutter-free on `azu-viewport-lock`), added right-side deletion bars in `diff_ui.js`, and tightened Branch Tree badge wrapping and `azuScrollItemIfClipped`.

## refactor

1. **Template UI & Helper Consolidation**: Standardized menus, branch/repo pickers, and selects on `.azu-menu-wrap`, `.azu-picker`, and `.azu-select`; extracted `azuSyncDatalist()`, `azuBuildHandoffActions()`, `_validate_remote_url()`, and `_is_valid_branch_name()`; replaced remaining `window.prompt()` / direct clipboard calls with shared helpers.

2. **Race-Free Handoff Init & Site Preview Tokenization**: Added native `handoffTool` / `onHandoff` support to `azuInitRepoTool()`, synced `init_workflow` handoff consumption, and injected `base_ui.css` into `site_preview_shell.html` (0 hardcoded theme hexes).

## fix

1. **Modal, Scroll & Layout Guards**: Fixed `setStep`/`setOverall` aliases across stepper wizards, eliminated narrow-viewport and `#advHistList` double scrollbars, capped `#initRepoCard` at `46vh`, added `flex: 0 0 auto` on `details.azu-collapse`, escaped `.azu-picker-pop` clipping via `position: fixed`, and hardened floating bar / dock / `.azu-zone` bottom clearance and narrow-viewport wrapping.

2. **Safety Guards, Pre-Save Diffs & API Contracts**: Added `azuConfirm` guards on remote tag push, protocol unregister, MOTW unblock, `gh repo create`, and `--force-with-lease`; wired `AzuSaveGuard` pre-save diffs in `release_bundle_studio` and `svg_studio`; fixed floating bar `variant`/`formatCount` and `azuPublishHandoff` 2-arg contracts, Clone/Commit live command preview sync, and `i18n_packs.json` coverage (324/324 tests passing).
