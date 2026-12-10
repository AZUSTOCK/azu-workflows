## add
1. Added `repository_dispatch` trigger support to `.github/workflows/reusable-log-release.yml` and exposed dispatch configuration in the Setup Wizard (`tools/init_workflow.html`, `tools/init_workflow.py`, `tools/workflow_generator.py`).
2. Added `fixed` anti-clipping dropdown positioning to `azuBindDropdownMenu(wrapEl, btnEl, opts)` in `tools/shared_ui.js` (defaulting to `fixed: 'auto'` with automatic clipping-ancestor detection, viewport-edge flipping, and live scroll/resize repositioning) along with `.azu-menu-pop.azu-menu-fixed` in `tools/base_ui.css`.

## change / update
1. Upgraded `.azu-ta-wrap` and `.azu-ta-toggle-btn` in `tools/base_ui.css` to a single-cell CSS Grid flush top-right sticky layout (`--azu-ta-sticky-top`, default `0px`) so expand/collapse toggles stay flush with zero top/right gap and clamp strictly at the textarea bottom edge.

## fix
1. Fixed Hub number-key jump focus in `tools/hub.html` so jumping to a tool card synchronously moves DOM focus to the selected card (`Enter` runs it immediately and `Tab` enters its dropdown menu).
2. Upgraded Quick Jump (`Ctrl+K`) `Tab` navigation in `tools/hub.html` to a 3-zone cycle (`search input → close button → list`, remembering the active list item) so focus no longer loops indefinitely inside the list.

## remove
1. Removed obsolete legacy root workflows (`.github/workflows/release-from-logs.yml` and `.github/workflows/discord-release.yml`) now superseded by the unified `.github/workflows/release.yml`.
