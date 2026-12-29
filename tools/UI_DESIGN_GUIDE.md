# AzuWorkflows UI Design System & Template Principles Guide

This guide is the **Single Source of Truth** for UI design across all AzuWorkflows local tools, structured into **Level 1 (Foundational Design)** and **Level 2 (Advanced Workbench Patterns)**. When building a new tool or updating an existing interface, always reuse components from `tools/base_ui.css` and `tools/shared_ui*.js` instead of reinventing styles or behaviors per page.

> Live component showcase is available via the Hub top-right menu under **UI Kit Preview** (`tools/ui_kit.html`).

---

## Core Rules (Non-Negotiable Across All Tools)

1. **Fix at the Template Layer**: Fix shared visual issues, clipping, and interaction bugs in `tools/base_ui.css` or `tools/shared_ui*.js`—never patch around them per page with `!important` overrides.
2. **Zero Hardcoded Colors**: Never hardcode dark-only hex colors (e.g., `#0d1117`, `#1e293b`, `#fff`) in tool CSS. Always use semantic tokens from `base_ui.css` (`--bg`, `--panel`, `--panel-2`, `--panel-3`, `--border`, `--text`, `--muted`, `--accent`, `--ok`, `--warn`, `--err`) so light and dark themes stay consistent.
3. **Zero Emojis & Zero Inline SVGs**: Render all icons via `data-svg="<key>"` (auto-hydrated by `shared_ui.js`) or `window.azuSvg(key, size)`.
4. **Anti-Jitter Layout**: Every scrollable container and viewport uses `scrollbar-gutter: stable` (applied globally in `base_ui.css`) so appearing/disappearing scrollbars never shift layout horizontally.
5. **No Static Prose Clutter**: Move non-dynamic explanations to `tools/guides/<tool>.md` or `title` / `data-azu-tip` tooltips; keep the main UI focused on live status, counts, and pre-action warnings.
6. **i18n Boundary**: `tools/shared_ui.js` must contain zero literal CJK characters (all translations live in `i18n_packs.json` and resolve via `azuTranslateText` / `azuSetText`).

---

## Part 1: Foundational Design (Level 1 — Layout, Forms & Feedback)

Use these primitives for standard tool pages, settings panels, auditors, and single-view utilities.

### 1. Layout Containers & Density
- **Full-Width Canvas**: Use `max-width: none; width: 100%` with `10px` horizontal padding across all tools.
- **Core Structure**:
  - Top bar: `.azu-topbar` (title + status pills on the left; Guide button, secondary actions, and primary CTA on the right).
  - Surface cards: `.azu-card` / `.card` using the 4-tier elevation scale (`--bg` → `--panel` → `--panel-2` → `--panel-3`).
  - Horizontal groups: `.azu-row` with `gap` and `flex-wrap: wrap`.
  - Compact metrics row: `.azu-stats.is-compact` for 2–6 key counters.

### 2. Button Hierarchy & 3-Tier Height Contract (`.azu-btn`)
- **3-Tier Height Tokens (`base_ui.css`)**:
  - `--azu-h-bar: 30px`: All controls inside `.azu-topbar` and `.azu-path-bar` (`.azu-btn`, `<a>.azu-btn`, icon Undo/Redo, `.azu-select`, `.azu-input`, `.azu-picker-trigger`) automatically lock to uniform `30px` height via container contracts—never hand-tune inline `padding` on topbar buttons.
  - `--azu-h-ctrl: 26px`: In-card secondary buttons, filter bars, and `.azu-seg` segmented controls.
  - `--azu-h-xs: 22px`: Inline table row and micro header actions (`.azu-btn.xs`).
- **Topbar Single-Primary Rule**: Limit `<header>` / `.azu-topbar` to **at most 1 `.primary` CTA** (e.g., Save / Scan / Write). Back-navigation links (e.g., `← Back to Setup Wizard`) must use neutral secondary styling (`.azu-btn.small`).
- **Unified Folder Picker Bar (`.azu-path-bar`)**: Directory browse triggers (`#browseDirBtn` / `#btnBrowseDir`) must use `.azu-btn.small` with `<span data-svg="folder"></span><span>瀏覽…</span>` (no inline `white-space:nowrap`).
- **No Duplicate `<pre>` Expand Controls**: `shared_ui.js` automatically injects the corner `[Copy][↕]` action bar on `<pre>` blocks. Never add a second manual Expand/Collapse button above a `<pre>` unless the `<pre>` explicitly opts out with `data-azu-no-expand="1"`.
- **Semantic Variants**:
  - Default neutral button for routine actions.
  - `.primary`: limit to 1 primary CTA per visual region.
  - `.danger`: destructive actions (delete, reset, force-overwrite), **always** paired with `window.azuConfirm(..., { danger: true })`.
  - `.azu-icon-btn`: icon-only buttons, **always** paired with `title` (or `data-azu-tip`) and `aria-label`.
- **Busy State**: Wrap async button actions in `await window.azuWithBtnBusy(btn, 'Processing...', fn)` rather than manually toggling `disabled`.

### 3. Form Controls & Inputs
- **Text Inputs**: Use `.azu-input`. Multi-line `<textarea>` elements automatically receive an expand/collapse toggle via `azuEnhanceTextareas`.
- **Static Dropdowns (`.azu-select`)**:
  - Always style native `<select>` with `.azu-select`—never `.azu-input`.
  - **Threshold**: Use `.azu-select` only for **≤ 6 fixed static options** that do not need search or grouping. Upgrade larger or dynamic lists to `.azu-picker`.
- **Free Input + Quick Suggestions**: Pair `<input class="azu-input" list="...">` with `window.azuSyncDatalist(listEl, values)`.
- **Checkboxes & Toggles**: Use `.azu-check`, `.azu-switch`, and `.azu-toggle-pill`.

### 4. Tabs, Pills, Lists & Tables
- **Navigation**: `.azu-tabs` for main sub-views; `.azu-seg` for compact segmented toggles.
- **Status vs. Filter**: Read-only status uses `.azu-pill` (`.ok` / `.warn` / `.err` / `.info`) and `.azu-badge`; clickable filter tags use `.azu-chip`.
- **Lists & Tables**: `.azu-list` / `.azu-list-group` / `.azu-list-item`, `.azu-empty` for empty states, and `.azu-table` + `window.azuBindTableSort()` for sortable tables.

### 5. Loading Indicators, Toasts, Dialogs & Clipboard
- **Animated Loading**:
  - Full-page mask: `window.azuPageLoading(true, 'Loading tool')`
  - Top floating pill: `window.azuLoading(true, 'Loading data')` (or automatic via `window.azuFetch()`)
  - Inline badge: `window.azuInlineLoading(el, true, 'Scanning')`
  - Plain text statuses: Any in-progress status phrase ending with `...` or `…` (e.g., `Loading...`, `Scanning...`, `載入細項資訊中...`) is automatically upgraded by `shared_ui.js` to animated `.azu-loading-dots` (or call `window.azuLoadingHtml(label)` explicitly).
- **Notifications**: Always use `window.azuToast(msg, isError)`.
- **Confirmations & Prompts**: Always use top-layer `<dialog>` via `await window.azuConfirm()` / `await window.azuPrompt()`—never native `alert()` / `confirm()` / `prompt()`.
- **Clipboard**: Always use `window.azuCopyText()` / `window.azuCopyTextWithToast()` (includes `execCommand('copy')` fallback) instead of raw `navigator.clipboard.writeText()`.

---

## Part 2: Advanced Design (Level 2 — Workbenches, Split Panes & Hub Sync)

Use these patterns for multi-pane workbenches (Git Workbench, Embed Studio, Version & Log Studio, Hub).

### 1. Searchable Grouped Picker (`.azu-picker` + `azuBindSearchPicker` / `azuUpgradeSelectToPicker`)
- **When to use**: Branch switchers, project/scope selectors, version lists, guide pickers, or any dynamic list with > 6 items or groups.
- **Implementation**:
  - For custom markup, keep a hidden `<select>` as `backingSelect` and bind `.azu-picker` via `window.azuBindSearchPicker(...)`.
  - To upgrade an existing dynamic `<select>` in place without rewriting its `innerHTML` / `value` / `selectedIndex` / `change` listeners, call `window.azuUpgradeSelectToPicker(selectOrId, { compact, mono, minWidth, maxWidth, width, align })` (automatically invoked by `azuPopulateRepoSelect` and hidden in locked mode via `azuLockRepoInputs`).
- **Built-in Guarantees**: Portals `.azu-picker-pop` into `window.azuGetPortalHost(originEl)` (`closest('dialog[open]')` or `document.body`) with `position: fixed; z-index: 99990`, clamps to viewport edges, flips upward near the bottom, suppresses global tooltips while open, repositions on scroll/resize, restores back to its owner wrapper on close, and supports keyboard navigation.

### 2. Floating Action Menus & Shared Portal Helpers (`.azu-menu-wrap` + `azuBindDropdownMenu`)
- **When to use**: Overflow "More..." menus, clickable status popovers (e.g., Current Branch switcher), and grouped sub-tab menus.
- **Mutual Exclusion & Shared Portals**: Managed globally via `azuRegisterPopover` / `azuCloseAllPopovers` so opening one popover cleanly closes any other. Custom floating panels (e.g., block style menus or inline drawers) must delegate mounting/clamping/cleanup to `window.azuPortalPopover(anchorEl, popEl, { align, offset, openClass })` and `window.azuRestorePopover(ownerWrap, popEl, { openClass })` (using `window.azuGetPortalHost()` so popovers inside native `<dialog open>` stay in the top layer).

### 3. Draggable Split Panes (`.azu-splitter` + `azuBindSplitter`)
- **When to use**: Master-detail layouts (list + Diff / preview / Actions step log) and horizontal terminal splits.
- **Rules**: Both panes must set `min-width: 0` (or `min-height: 0`) with independent `overflow: auto`. Persist ratios with `data-azu-split-key` and support double-click reset.

### 4. Collapsible Sections (`details.azu-collapse` + `azuBindCollapse`)
- **When to use**: Workflow Job step cards, collapsible commit composer, and advanced option drawers.
- **Rules**: `base_ui.css` enforces `flex: 0 0 auto` so items never squash in column flex lists; `summary.azu-collapse-head` keeps titles left-aligned with right-aligned badges; high-frequency drawers (like Commit) should keep a single-line quick bar visible when collapsed.

### 5. Sticky Toolbars & Master-Detail Ergonomics
- Place list filters and batch actions in `.azu-sticky-bar`.
- Clicking an already-selected item in a single-select master list must deselect it and restore the default right-pane prompt.
- Diff/detail and block-jump scrolling must operate only on inner containers via `window.azuScrollCardIntoView(container, target, { align: 'start' | 'nearest' | 'center', padTop: 12 })` (auto-measures top sticky toolbars via `stickyOffset: 'auto'`, with optional `stickyOffset` / `stickySelector` override); never call raw `scrollIntoView()` which scrolls outer frames or hardcode small top offsets without clearing sticky bars.
- Scroll containers with internal `position: sticky; top: 0` toolbars (such as `.azu-block-wrap` and `.azu-list`) must declare `scroll-padding-top` so native Tab-focus scrolling also clears the sticky bar.

### 6. Draggable Block Cards (`.azu-block-*` + `azuBindPointerDrag`)
- Use `azuBindPointerDrag` for reorderable fields/rules (includes wheel-scroll support and drag ghost preview).

### 7. Stepper Wizards & Resizable Modals
- Use `window.azuOpenStepperModal()` for multi-step guided workflows with live terminal streaming.
- Use `window.azuPersistModalSize(modalEl, storageKey)` on resizable inspection modals, keeping `.azu-modal-body` at `flex: 1 1 auto; min-height: 0;`.

### 8. Hub Active-Project Sync (`azuOnActiveRepo`)
- Tools embedded in Hub must:
  1. Read `_pendingActiveRepoDir || localStorage.getItem('azu_hub_active_repo')` after loading tracked repos and match via `window.azuNormPath()`.
  2. Subscribe to `window.azuOnActiveRepo(dir => ...)` (queuing `_pendingActiveRepoDir` if data is still loading) and sync both the backing `<select>` and `.azu-picker` (`picker.setValue(val, true)`).

### 9. Safe Saving & Unified Diff Preview (`AzuSaveGuard` + `AzuDiffUI`)
- File-editing tools must integrate `window.AzuSaveGuard` (real diff check, unsaved warning, `Ctrl+S` diff-preview before write) and render diffs with `window.AzuDiffUI.renderFileDiffs()`.

---

### 10. Semantic Zones, Floating Selection Bars & Cross-Tool Handoff (`.azu-zone` / `shared_ui_widgets.js`)
- **Semantic Zones (`.azu-zone`)**: Use `is-info`, `is-ok`, `is-warn`, `is-err`, or `is-accent` for 3px left semantic accent stripes, soft tinted backgrounds, `min-width: 0` flex guards, and `code` wrapping inside stepper modals and status banners.
- **Floating Selection Bar (`azuCreateFloatingActionBar`)**: Batch checkbox tools call `.update(count)` to reveal a centered bottom action bar when `count > 0`, toggle individual buttons via `.setActionDisabled(id, disabled)`, and automatically reserve bottom scroll padding via `body:has(.azu-float-bar.is-open)`.
- **Cross-Tool Handoff Dock (`azuCreateHandoffDock`)**: Positioned at `bottom: 76px` (clearing both toasts and floating bars) with `max-height` scrolling; pairs with `azuPublishHandoff()`, `azuConsumeHandoff()`, `azuBuildHandoffActions()`, and race-free `azuInitRepoTool({ handoffTool, onHandoff })`.

### 11. Visual / Raw Dual-Mode Editor (`azuBindDualModeEditor`)
- Tools supporting both structured/block editing and raw source editing (such as `repo_docs_studio`) use `.azu-dual-wrap` with `azuBindDualModeEditor(rootEl, { toRaw, fromRaw })`, guarding against parse errors before switching back to visual mode.

## Part 3: Component Selection Matrix

| Scenario | Recommended Pattern (Level 1 / Level 2) | Avoid |
|---|---|---|
| 2–6 fixed static options | **L1**: `<select class="azu-select">` | Putting `.azu-input` on `<select>` |
| > 6 items, dynamic, or grouped/searchable | **L2**: `.azu-picker` + `azuBindSearchPicker` | Oversized native `<select>` |
| Free text + quick suggestions | **L1**: `.azu-input` + `datalist` + `azuSyncDatalist` | Custom ad-hoc dropdowns |
| Overflow actions / quick switcher | **L2**: `.azu-menu-wrap` + `azuBindDropdownMenu` | Unregistered manual popovers |
| Master-detail split view | **L2**: `.azu-splitter` + `azuBindSplitter` | Hardcoded fixed-px columns |
| Expandable cards / step groups | **L2**: `details.azu-collapse` + `azuBindCollapse` | Manual `div` show/hide toggles |
| Destructive confirmation / prompt | **L1**: `azuConfirm()` / `azuPrompt()` | Native `confirm()` / `prompt()` |
| Copy to clipboard | **L1**: `azuCopyText()` / `azuCopyTextWithToast()` | Raw `navigator.clipboard.writeText()` |
| Async button lock | **L1**: `azuWithBtnBusy(btn, 'Processing...', fn)` | Manual `disabled` without `finally` |
| Loading indicators | **L1**: `azuLoading()` / `azuLoadingHtml()` / status + `…` | Static `...` or duplicate `@keyframes` |

---

## Part 4: Pre-Flight UI Checklist

- [ ] **Shared Base**: Loads `base_ui.css` + `shared_ui.js`; zero hardcoded dark hex, zero emojis, zero inline SVGs.
- [ ] **Dropdown Compliance**: All `<select>` use `.azu-select`; high-frequency/dynamic lists use `azuBindSearchPicker`.
- [ ] **Zero Jitter**: No horizontal shift when scrollbars appear/disappear or sections expand/collapse.
- [ ] **No Clipping**: Popovers and pickers inside `.card` or modals render cleanly above borders.
- [ ] **Animated Loading**: All loading states display animated dots with no static `...` leftovers.
- [ ] **Hub Repo Sync**: Switching the active project in Hub updates the tool on both initial load and live switches.
- [ ] **Keyboard & Focus**: `Esc` closes popovers/modals; interactive controls preserve the unified focus ring.
- [ ] **Shared Helpers**: Uses `azuCopyText`, `azuConfirm`, `azuWithBtnBusy`, and `azuNormPath`.
- [ ] **i18n Cleanliness**: Zero literal CJK in `shared_ui.js`; verified across `zh-TW`, `en`, and `ja`.
- [ ] **Container & Topbar Contracts**: `<header class="azu-topbar">` has `<= 1` `.primary` CTA, uniform `30px` heights, standardized folder browse markup, and zero duplicate `<pre>` expand toggles.
- [ ] **Tests Pass**: `python3 tests/run_tests.py` (including `test_ui_standards` and `test_i18n`) passes 100%.
