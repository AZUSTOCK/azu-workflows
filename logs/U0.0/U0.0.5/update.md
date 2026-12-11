## add
1. Upgraded Hub Quick Jump (`Ctrl+K`) in `tools/hub.html` to a two-column category browse layout with safe-triangle hover protection (`_azuPointInTriangle`) that automatically switches to flat search results on input.
2. Added pure manual-dispatch mode (`log_release_manual_only`, disabling `on.push` and exposing runtime `draft` / `prerelease` / `tag_override` inputs) to `tools/workflow_generator.py`, `tools/init_workflow.py`, and `tools/init_workflow.html` with full round-trip parsing.
3. Mounted built-in Guide buttons (`#openGuideBtn`) and modals (`#guideModal`) across all remaining 7 web tools (`repo_guard.html`, `text_inspector.html`, `exif_inspector.html`, `webp_converter.html`, `image_tool.html`, `shared_lib.html`, `tool_scaffolder.html`), added bilingual guides (`tools/guides/shared_lib*.md`, `tool_scaffolder*.md`), and enabled automatic `/api/guide` fallback resolution in `tool_runtime.make_tool_handler()`.
4. Registered `site_preview` (`site_preview.py` + `site_preview_shell.html`) in `tools/shared_lib.py` (`SHARED_CATALOG` and `OPTIONAL_PACKS`) with trilingual descriptions in `tools/i18n_packs.json`.
5. Added `_extract_md_title()` in `tools/project_hub.py` to auto-extract Markdown `# H1` titles for discovered project guides, added `st.i18n.zh` merge support in `tools/hub.html`, and added regression test `test_check_remote_release_update_signature` in `tests/test_shared_lib.py`.
6. Added auto-generated localized per-module reference documentation to `/api/guide?tool=shared-library` (`append_catalog_reference_markdown()` in `tools/shared_lib.py` and `tools/tool_runtime.py`) covering all 19 shared modules (metadata, AST-extracted API signatures, bridge snippets, and embedded standalone tool guides), paired with `window.azuOpenGuide(sectionHint)` direct section jumping in `tools/shared_ui.js` and Guide buttons on both Catalog cards and Attach checkboxes in `tools/shared_lib.html`.
7. Added single and batch backup deletion (`POST /api/lib/backups/delete`, preferring Recycle Bin with path-traversal protection) and selection toolbar controls in `tools/shared_lib.py`, `tools/shared_lib.html`, and `tools/i18n_packs.json`.

## change / update
1. Standardized tool/platform brand display names to **AzuWorkflows** across README files, Hub metadata, Shared Library / Tool Scaffolder UI, `tools/i18n_packs.json`, and documentation guides while keeping Git repository slugs and filesystem paths unchanged.
2. Added human-readable bilingual mode badges and tooltips (`Hybrid`, `Vendor Copy`, `Dynamic Bridge`) in `tools/shared_lib.html` and expanded `_mountAutoThemeToggleBtn()` guards in `tools/shared_ui.js`.
3. Adjusted Shared Library backup auto-pruning retention (`backup_files` in `tools/shared_lib.py`) to keep the latest 5 snapshots.

## fix
1. Fixed `TypeError` in `tools/shared_lib.py` (`check_repo_update(root, force=force)`), `NameError` in `tools/hub_server.py` (`/api/hub/drift` calling `tool_runtime.send_json`), and `switchTab('project')` -> `switchTab('attach')` blank-screen bug on `?target_dir=` in `tools/shared_lib.html`.
2. Fixed property mismatches in `tools/diff_ui.js` (`buildFileReviewItems()` reading `rel_path` / `diff_text` / `added` / `removed` / `has_changes` / `old_text` / `new_text`) so diff review modals no longer falsely report `+0 -0` on real file changes.
3. Wired remaining hardcoded English UI strings in `tools/diff_ui.js` (`openReviewModal`, `openHistoryModal`, `renderRichPreview`), `tools/shared_lib.html`, `tools/shared_ui.js`, and `tools/hub.html` (Multi-Repo Drift table headers) to `tx()` / `tools/i18n_packs.json`, and re-rendered apply results and remote update banners live on `azu:langchange`.
4. Added `tools.build.bundle_frontend` fallback in `tools/site_preview.py` (`_ensure_fresh_main_js`) so standalone preview execution inside downstream sites reliably auto-bundles `main.js`.

## remove
1. Removed duplicate manual `#btnThemeToggle` from `tools/shared_lib.html`, dead CSS rule `.nav-menu-lbl` and redundant `_ptInTri` alias from `tools/hub.html`.
