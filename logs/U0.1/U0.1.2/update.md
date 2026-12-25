## refactor

1. **Template UI & Shared Helpers**: Standardized menus, searchable pickers, accordions, and `<select>` controls onto shared `.azu-*` primitives; extracted `azuSyncDatalist()` and unified prompt/clipboard/popover helpers in `shared_ui.js`.
2. **SEO & Version Engine Modularization**: Split `seo_studio_assets/app.js` into `rules.js`, `preview.js`, and `app.js`, shared `AI_CRAWLER_USER_AGENTS` with `seo_inspector.py`, and extracted `_read_git_semver_tags` / `_pending_or_dev_result` in `version_engine.py`.

## add

1. **Repo Docs Studio (`/repo-docs-studio`, Hub #20)**: Added README & SPDX LICENSE workbench with offline/GitHub API license lookup, repo/stack auto-detection, marker-safe bilingual README updates, 3-way diff preview, and Pre-release Readiness checks.
2. **Dual-Mode SEO & Sitemap Studio (`/seo-studio`, Hub #21)**: Added structured and generic static `sitemap.xml` / `robots.txt` / media-policy workbench with Publish Root detection, strategy presets, 0→1 onboarding, decoupled `lock_rules` with cascading field picker, and bilingual guides.
3. **SEO & OG Inspector Upgrades (`/seo-inspector`)**: Added non-public page exemptions, OG share-page scoring, error/advice breakdown, inline search/sort/status filters, and multi-level folder tree grouping.
4. **Git Workbench & Release Handoff**: Added resizable Actions split-pane step log viewer, collapsible inline Commit panel with branch switcher popover, and cross-tool `azu-release-handoff` flow (Log Studio → Git Workbench → Actions).
5. **Hub Productivity**: Added `Ctrl+K` `>` quick actions, themed dropdowns, Pre-release Readiness fix-dock loop, quick-run panel buttons, cancellable batched progress pills, datalist auto-suggestions, and bilingual `UI_DESIGN_GUIDE`.

## adjust

1. **Batch & Snapshot Speedups**: Batched `git log` calls in `version_engine.py` and `tool_runtime.py` to cut version-snapshot scanning from >10s to sub-second; parallelized cross-repo search (`ThreadPoolExecutor`) and chunked Git stage/discard ops (`_run_git_chunked`).
2. **Toolbar Ergonomics & Anti-Jitter**: Promoted i18n Studio's **Scan Untranslated** button to the top toolbar, folded secondary actions into compact drawers, standardized `scrollbar-gutter: stable` suite-wide, and refined Diff/Branch Graph UX.

## fix

1. **Full i18n Coverage**: Fixed `i18n_studio.py` skipping `*_assets/*.js` during untranslated scans and completed translations across all 19 external tool scripts (0 untranslated strings).
2. **UI, SEO & Cross-Platform Fixes**: Fixed `details.azu-collapse` flex-shrink clipping, `.azu-picker-pop` overflow clipping, overlapping Hub popovers, Embed Studio repo sync, `#link-seo-inspector` Hub jump, 3-state `dirty-badge`, subdir media scanning, and Windows UTF-8 subprocess encoding.
