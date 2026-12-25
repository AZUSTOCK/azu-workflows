## refactor

1. **Template UI Component Unification**: Migrated Git Workbench split-commit menu to `.azu-menu-wrap` + `azuBindDropdownMenu()`, branch switcher popover to `.azu-picker-pop`, Actions job accordions to `details.azu-collapse`, Hub global repo switcher, Release Bundle `#repoSel`, and 4 high-frequency selects (`#commitBranchSel`, `#repoScopeSelect`, `#localVersionSelect`, `#guide-select`) to `.azu-picker` + `azuBindSearchPicker()`, and standardized all remaining legacy `<select>` elements across the suite to `.azu-select`.

2. **Shared Helper Extraction, Prompt & Clipboard Cleanup**: Added `azuSyncDatalist()` in `tools/shared_ui.js` to replace 4 duplicated `<datalist>` builders; wired `_ensurePopoverDocListeners()` directly into `azuRegisterPopover()`; replaced the last 2 native `window.prompt()` calls (`embed_studio.js`, `gw_terminal.js`) with `azuPrompt` / `promptDialog`, and unified direct `navigator.clipboard.writeText` calls to `azuCopyText` / `azuCopyTextWithToast`.

## add

1. **GitHub Actions Split-Pane Step Log Viewer**: Upgraded the Actions Run Detail modal into a resizable two-column layout with `azu-splitter` (`--gw-gh-run-left`), expandable `details.azu-collapse` job cards, clickable steps, and live step-level vs. full-job log streaming via `gh_run_job_log` with copy and failed-summary toggles.

2. **Inline Commit Panel & Branch Switcher Popover**: Redesigned the Git Workbench Changes commit box with a 1-line collapsed quick bar (expand/draft preview/Pull/Push), split Commit dropdown (`全部暫存並提交` / `修補上筆` / `提交並推送`), collapsible Conventional Commit prefix chips, and a clickable "目前分支" KPI popover for quick branch filtering, checkout, and creation.

3. **Cancellable Progress Pills & Stepped Operation Feedback**: Upgraded WebP Converter (`doConvert`) and Media Pipeline (`doRun`) to `azuRunBatched()` with cancellable live progress pills, and added stepped `azuLoading()` / `azuLoadingUpdate()` progress feedback to Git Workbench commit/push (`runCommitAction`), Hub batch audit (`runBatchAudit`), and Init Workflow multi-repo sync (`runSyncAllNow`).

4. **Hub Ctrl+K Quick Actions (`>` Command Mode)**: Added a dedicated `常用動作指令` group and `>` prefix filter to the Hub `Ctrl+K` command palette for one-keystroke execution of unit tests, `git fetch --all` / safe `--ff-only` pull across tracked repos, theme/palette toggles, drift overview, preflight wizard, cross-repo search, `.env` editor, port monitor, backups, and VS Code / Explorer launchers.

5. **Datalist Auto-Suggestions, Drag-to-Scroll & Bilingual UI Design Guide**: Added `<datalist>` auto-suggestions to `#targetDir`, Release Bundle `#versionTagInput`/`#archRefInput`, EXIF Inspector `#pathSearchInput`, and Git Workbench `#gwChangesSearch`; added pointer drag-to-scroll on horizontal strips, animated loading dots, and bilingual `tools/UI_DESIGN_GUIDE.zh-Hant.md` / `tools/UI_DESIGN_GUIDE.md` (Level 1 & Level 2 UI principles).

6. **Cross-Tool Release Handoff Flow**: Added `azu-release-handoff` Hub relay (`handoffToTool`) so Version & Log Studio's **送至 Git 發版** button seamlessly switches to Git Workbench without reloading an open iframe, pre-filling `#commitMsgInp`, `#newTagName`, `#newTagMsg`, `#ghRelTag`, `#ghRelTitle`, and Tag Release Wizard Draft Notes; pushing a Tag now surfaces a one-click **前往 Actions 追蹤** action (in both Tag panel and Release Wizard Step 3) that jumps directly to GitHub Actions with automatic run refresh.

7. **Hub Themed Dropdowns, Readiness Fix Dock Loop & Panel Quick-Run Actions**: Upgraded all remaining Hub dropdowns (task card options, visual test worker selector `#hub-tr-jobs`, backup manager repo selector `#bk-repo-select`, and console output mode selector `#console-output-mode`) to themed `.azu-menu-wrap` menus powered by a reusable `hubBindSelectMenu()` helper and delegated menu closing in `shared_ui.js`; wired Pre-release Readiness Dashboard `前往修正` buttons to launch a persistent `#hub-scen-dock` checklist (`總檢修正清單`) with a **返回總檢** / **返回並重檢** loop button that returns to the dashboard and auto-reruns verification once all steps are checked off; and added collapsible-header **展開並執行** shortcut buttons (auto-hidden when expanded) to both the Visual Unit Test and Readiness Dashboard panels.

8. **Repo Docs Studio (`repo-docs-studio`, README & LICENSE Generator)**: Added Hub tool #20 with hybrid SPDX license generation (bundled offline MIT + structured metadata for 8 common SPDX licenses, searchable `.azu-picker` selector, and on-demand GitHub Licenses API fetch with local cache under `~/.cache/azu_workflows/licenses/`), automatic repo/stack/workflow/copyright-holder detection (with existing `LICENSE` holder fallback and outdated-year warnings), modular bilingual README builder (`README.md` + `README.zh-Hant.md`) with non-destructive `<!-- azu:xxx:start/end -->` marker updates, 3-way preview (`即時渲染` / `原始碼` / `AzuDiffUI` 寫入前 Diff), native folder browser (`#browseDirBtn`), Hub active-repo sync (`azuOnActiveRepo`), keyboard shortcuts (`Enter` detect / `Ctrl+S` write), `.azu-backups` atomic write + auto-prune, Pre-release Readiness Dashboard `Docs & License` check card, Hub Scenario Guide (`release` & `onboard`), Project Hub mount + `wf_paths` tracking, Launcher Builder preset + `azu://` `--root` support, bilingual guides (`tools/guides/repo_docs_studio*.md`) with `#openGuideBtn` modal, and standalone HTTP server wiring.

## adjust

1. **Parallel Cross-Repo Search & Chunked Git Batch Ops**: Parallelized `cross_repo_search` in `tools/hub_workspace_ops.py` with `ThreadPoolExecutor`, and added `_run_git_chunked()` (chunk size 60) in `tools/git_workbench.py` so `git_stage_files` and `git_discard_paths` batch multi-file operations (single `ls-tree` + chunked `checkout HEAD` / `rm --cached`) instead of spawning per-file subprocesses.

2. **Drawer Overflow De-Cluttering & Compact Toolbars**: Folded secondary actions into `.azu-more-drawer` / `.azu-menu-wrap` across the Git Workbench Terminal quick-command bar (keeping `git status`, `git pull`, `git push`, `git add -A`, `git commit -m`, `git checkout -b`, `cls`, and custom snippets directly visible while moving 7 secondary Git/`gh` commands into `⋯ 更多指令 ▾`), Git Workbench Patch toolbar, Repo Guard custom rules toolbar, i18n Studio topbar, and Init Workflow embedded action bar; tightened `.gw-changes-filter-bar` spacing for higher vertical density.

3. **Suite-Wide Scrollbar Anti-Jitter**: Standardized `scrollbar-gutter: stable` across `tools/base_ui.css` (`html` and all shared scroll containers) and tool-specific scroll panes (`git_workbench.css`, `embed_studio.css`, `image_tool.css`, `shared_lib.css`, `release_bundle_studio.html`) while keeping `html:has(body.azu-viewport-lock)` gutter-free so appearing/disappearing scrollbars never shift layout.

4. **Diff, Branch Graph & Commit UX Refinements**: Added right-side red indicator bars for deleted blocks in `diff_ui.js`, refined horizontal tab/chip scrolling (`azuScrollItemIfClipped`) to center only clipped items without redundant re-jumps, improved Branch Tree badge wrapping, and removed the redundant `#gwRecentCommitMsgSel` dropdown.

## fix

1. **Actions Modal Layout & Flex-Shrink Guard**: Added `flex: 0 0 auto` to `details.azu-collapse` in `tools/base_ui.css` so collapsible cards never compress vertically inside flex-column scroll containers, and wrapped Actions job summary titles/chevrons in a left-aligned flex group so status pills stay cleanly pinned to the right.

2. **Picker Clipping, Embed Hub Sync & Loading Dots**: Escaped `.azu-picker-pop` overflow clipping via `position: fixed` in `tools/shared_ui.js`, synced Embed Studio scope with Hub active-repo switches, fixed `_AZU_LOADING_TEXT_RE` (`{1,40}` regex bug) so animated loading dots render consistently, and consolidated `@keyframes azuDot` in `tools/base_ui.css`.

3. **Git Workbench, Hub Popover & Audit Fixes**: Fixed `fileObj is not defined` in the Changes diff preview and `commitSearchInput`/`commitAuthorInput` DOM ID typos in `gw_core.js`, prevented overlapping Hub topbar popovers via unified `azuCloseAllPopovers()`, and resolved remaining i18n/encoding/audit regressions.
