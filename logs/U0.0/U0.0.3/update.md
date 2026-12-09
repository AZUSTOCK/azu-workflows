## add
1. Added `textareaExpand`, `textareaCollapse`, and `github` SVG icons to `tools/svgs.json` and localized tooltip/menu strings (`expandTextarea`, `collapseTextarea`, `前往 GitHub`, `前往 Azu-Workflows GitHub`) to `tools/i18n_packs.json`.
2. Added automatic multi-line `<textarea>` expand/collapse SVG toggle buttons (`azuEnhanceTextareas()`, `azuGetTaToggleSvg()`, `azuSyncTaToggleBtn()`) in `tools/shared_ui.js` and dark/light theme + instant hover tooltip styles in `tools/base_ui.css`, with live language sync via `azu:langchange` and `azuDebounce`-throttled DOM observation.
3. Added `resolve_github_repo_url()` in `tools/hub_server.py` (wired into `init_workflow.py` and `project_hub.py`) and dual GitHub repository menu links (`前往 GitHub (<repo>)` plus Project Hub's shared `前往 Azu-Workflows GitHub`) in `tools/hub.html`.

## change / update
1. Synced the Hub browser tab `<title>` (`document.title`) to the active Hub's `st.title` with live `azu:langchange` translation updates via `syncHubDocumentTitle()` in `tools/hub.html`.
2. Reorganized the Hub dropdown menu (`tools/hub.html`) by moving shared `UI 元件預覽…` and `檢查版本更新` into the `Azu-Workflows` group, widening the menu (`min-width: 250px`), and adding `white-space: nowrap` on menu items.

## fix
1. Fixed orphaned `.azu-ta-toggle-btn` when switching to Block View in `Version & Log Studio` by unwrapping `.azu-ta-wrap` inside `azuAttachMdHighlighter()`, skipping `.azu-md-hl-ta` / `resize: none`, and observing class/computed visibility in `syncVis`.
2. Removed 3 misplaced Chinese phrase keys from `shared_ui_ja` in `tools/i18n_packs.json` so `shared_ui_zh` and `shared_ui_ja` key sets stay strictly aligned.
