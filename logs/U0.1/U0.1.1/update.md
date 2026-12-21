## add

1. **Git Workbench Advanced, Deep Git & Insights**: Added Compare Refs, File Blame, Hunk Partial Staging, Visual Git Bisect, Reflog Time-Machine, Block-Level Conflict Resolver, Visual Interactive Rebase (`pick`/`squash`/`reword`/`drop`), Managed Pre-Commit Hooks, Remote/Config/Patch/Submodule/Worktree panels, Single-File History (`git log --follow`), SSH/GPG Commit Signing, Top-20 `.git` Large Objects scanner, 90-Day Repo Insights, and 3 guided stepper wizards.

2. **GitHub Ops, Multi-Terminal & Bidirectional Branch Graph**: Added multi-account `gh` switching with avatar badges and quick login/HTTPS credential binding, collapsible multi-terminal sidebar with Saved Snippets, PR Diff/Checks/Review, Issues, Actions Variables, Repo Meta/Branch Protection, unified `target_commit` chip navigation with one-click jump-back, and clickable Branch Tree badges (Published/Draft Releases, Open/Draft PRs, Actions CI status, Tags, Branches).

3. **Real `git archive` Preview & Draft Release Management**: Added `preview_git_archive()` honoring `.gitattributes` `export-ignore` rules with optional test archive export (`zip`/`tar.gz`) in Release Bundle Studio and Git Workbench; surfaced GitHub `Source code (zip/tar.gz)` links on published releases; added split-pane Release Detail modal with inline Markdown Release Notes editor (`gh release edit`), interactive archive filter, and Draft publish/delete actions.

4. **Hub Workspace Ops, Self-Update & Portable Windows Bundle**: Added Cross-Repo Search, `.env` Diff Editor, Background Tools & Port Monitor, Pinned Repos (`Ctrl+K`), Batch Audit, Guided Scenario floating step dock/FAB, `POST /api/hub/self-update` with background update checks, Windows embedded-Python portable Hub bundle (`build_portable_bundle`), and floating major tag automation (`update_major_tag`).

5. **GitHub Wiki Auto-Sync & Shared UI Upgrades**: Added zero-dependency `reusable-wiki-sync.yml` + `scripts/wiki_sync.py` with a 3-step setup modal; added SVG Studio key renaming, array-variant editing, and Markdown `:svg[...]:` scanning; added reusable toolbar overflow drawer (`azu-more-drawer`), double-click inline tag chip editing, and persistent resizable modals (`azuPersistModalSize`).

## adjust

1. **Hub Active-Repo Task Sync & Tag-Anchored Versioning**: Scoped Hub Build & Verification task state per `(repo_root, task_id)` so the Tasks tab follows the top-right global project switcher (loading repo `hub_config.json` or auto-detecting standard tasks); unified `tool_runtime.resolve_repo_versions()` with `version_engine.py` so unmodified tools/guides stay on their earliest containing Git Tag (`released`) while modified targets show the upcoming release version (`pending_release`, `.ver-pill.pending`) or `{latest_tag}-dev` (`dev`); aligned test output default to `'table'`.

2. **Performance, Memory & Backup Hardening**: Accelerated cross-repo search (`git grep --untracked`), `.git` large-object scanning (O(K) min-heap), Release commit lookup (single `git show-ref --dereference` batch), `svg_auditor.py` (single-pass token-set matching), disk-streamed `preview_git_archive()`, batched Node syntax checks in `test_ui_standards.py`, LPT test chunk scheduling, bounded log/terminal/cache buffers, and streaming `BackupStore.create()` with automatic `.gitignore` + 20-snapshot pruning.

3. **UI Anti-Jitter & Layout Polish**: Standardized `scrollbar-gutter: stable`, eliminated sticky-header top-leak and border clipping (`overflow: clip`), hid redundant embedded theme toggles, added mouse-leave/Escape auto-close to Hub menus, refined Branch Tree badge hover states to zero-displacement styling, and updated Workflow Setup Wizard flow indicator glow and `update_draft` toggle.

## refactor

1. **Suite-Wide Modularization & Complexity Reduction**: Extracted inline scripts from 5 large HTML tools (`repo_guard`, `exif_inspector`, `tool_scaffolder`, `release_bundle_studio`, `svg_studio`) into external `tools/<ns>_assets/*.js` modules; split `shared_ui.js` into 3 core modules (`shared_ui.js`, `shared_ui_widgets.js`, `shared_ui_layout.js`); split Git Workbench and Hub ops into dedicated backend/frontend modules; and reduced cyclomatic complexity of 5 backend dispatchers/normalizers from CC 64–96 down to CC 2–8.

2. **Shared Helper Consolidation & Dead Code Removal**: Unified `window.getHubActiveTargetDir`, `window.azuWithBtnBusy`, `azuClampViewportPos()`, `createAutocompletePopover()`, `window.gwCreateModal`, `diff_utils.build_unified_diff()`, `tool_runtime.resolve_git_repo()` / `run_git()` / `mask_url_credentials()` / `build_commit_earliest_tag_map()` / `semver_tuple()`, and Hub GET/POST dispatchers; removed dead routes, unused CSS selectors (`.azu-diff-line`), and duplicate helpers.

## fix

1. **Security, Privacy & Backup Guards**: Moved Embed Studio local test Webhook profiles to `sessionStorage`, masked URL credentials in Git/Wiki outputs, blocked symlink traversal in `wiki_sync.py`, rejected negative `Content-Length`, clamped locked Project Hub `target_dir`, and switched `update_major_tag.py` to `http.extraheader` auth.

2. **Release Workflows, Runtime & Windows Compatibility**: Fixed `draft`/`prerelease` ternary inversion and portable ZIP nesting in `release.yml` / `workflow_generator.py`; implemented missing `tool_runtime.run_tool_server()` and `backup_store.backup_file()`; enforced LF line endings for temporary `.patch` files on Windows; fixed multi-account `gh auth login` exit codes, relative archive downloads, Draft Release `0001-01-01` zero-dates, and `azu_hub.bat` errorlevel fallback.

3. **Frontend & Interactive Tool Fixes**: Fixed `embed_studio.js` calling non-existent `window.azuEscHtml` (`window.azuEsc`), broken `window.azuSetActiveRepo` fallback in `hub_core.js` (`window.azuNotifyActiveRepo`), and dead `window.azuFmt` branch in `wizard_core.js`; fixed single-layer scrolling in Diff/PR/Hunk/Conflict modals, unified diff trailing-newline merging, full-hunk active-change cyan indicator bar in `diff_ui.js`, i18n Studio `policy` revert phantom dirty state, GitHub Ops grid row clipping, and grouped Hub tool search filtering.