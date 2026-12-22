## refactor

1. **Template UI Component Unification**: Migrated Git Workbench split-commit menu to `.azu-menu-wrap` + `azuBindDropdownMenu()`, branch switcher popover to `.azu-picker-pop`, Actions job accordions to `details.azu-collapse`, Hub global repo switcher and 4 high-frequency selects (`#commitBranchSel`, `#repoScopeSelect`, `#localVersionSelect`, `#guide-select`) to `.azu-picker` + `azuBindSearchPicker()`, and standardized all 28 legacy `<select class="azu-input">` elements across 8 tools to `.azu-select`.

2. **Shared Helper Extraction & Popover Consolidation**: Added `azuSyncDatalist()` in `tools/shared_ui.js` to replace 4 duplicated `<datalist>` builders across `shared_ui.js`, `gw_core.js`, `release_bundle.js`, and `exif_inspector.js`; wired `_ensurePopoverDocListeners()` directly into `azuRegisterPopover()` and removed redundant popover CSS/JS.

## add

1. **GitHub Actions Split-Pane Step Log Viewer**: Upgraded the Actions Run Detail modal into a resizable two-column layout with `azu-splitter` (`--gw-gh-run-left`), expandable `details.azu-collapse` job cards, clickable steps, and live step-level vs. full-job log streaming via `gh_run_job_log` with copy and failed-summary toggles.

2. **Inline Commit Panel & Branch Switcher Popover**: Redesigned the Git Workbench Changes commit box with a 1-line collapsed quick bar (expand/draft preview/Pull/Push), split Commit dropdown (`全部暫存並提交` / `修補上筆` / `提交並推送`), collapsible Conventional Commit prefix chips, and a clickable "目前分支" KPI popover for quick branch filtering, checkout, and creation.

3. **Datalist Auto-Suggestions, Drag-to-Scroll & Animated Loaders**: Added `<datalist>` auto-suggestions to `#targetDir`, Release Bundle `#versionTagInput`/`#archRefInput`, EXIF Inspector `#pathSearchInput`, and Git Workbench `#gwChangesSearch`; added touch-like pointer drag-to-scroll on horizontal scroll strips and animated dot indicators for loading states.

## adjust

1. **Suite-Wide Scrollbar Anti-Jitter**: Standardized `scrollbar-gutter: stable` across `tools/base_ui.css` (`html` and all shared scroll containers) and tool-specific scroll panes (`git_workbench.css`, `embed_studio.css`, `image_tool.css`, `shared_lib.css`, `release_bundle_studio.html`) while keeping `html:has(body.azu-viewport-lock)` gutter-free so appearing/disappearing scrollbars never shift layout.

2. **Diff, Branch Graph & Commit UX Refinements**: Added right-side red indicator bars for deleted blocks in `diff_ui.js`, refined horizontal tab/chip scrolling (`azuScrollItemIfClipped`) to center only clipped items without redundant re-jumps, improved Branch Tree badge wrapping, and removed the redundant `#gwRecentCommitMsgSel` dropdown.

## fix

1. **Actions Modal Layout & Flex-Shrink Guard**: Added `flex: 0 0 auto` to `details.azu-collapse` in `tools/base_ui.css` so collapsible cards never compress vertically inside flex-column scroll containers, and wrapped Actions job summary titles/chevrons in a left-aligned flex group so status pills stay cleanly pinned to the right.

2. **Git Workbench, Hub Popover & Audit Fixes**: Fixed `fileObj is not defined` in the Changes diff preview, prevented overlapping Hub topbar popovers via unified `azuCloseAllPopovers()`, and resolved remaining i18n/encoding/audit regressions.
