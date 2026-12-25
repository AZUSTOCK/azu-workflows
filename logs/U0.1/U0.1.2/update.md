## refactor

1. **Template UI Unification**: Standardized menus, searchable pickers, accordions, and `<select>` controls across Hub, Git Workbench, Release Bundle, and local tools onto shared `.azu-*` primitives.
2. **Shared Helpers & SEO Modularization**: Extracted `azuSyncDatalist()` and unified prompt/clipboard/popover helpers in `shared_ui.js`; removed 5 unused legacy functions from `seo_core.py`, shared `AI_CRAWLER_USER_AGENTS` with `seo_inspector.py`, and split `seo_studio_assets/app.js` into `rules.js`, `preview.js`, and `app.js`.

## add

1. **Repo Docs Studio (`/repo-docs-studio`, Hub #20)**: Added README & SPDX LICENSE workbench with offline/GitHub Licenses API lookup, repo/stack auto-detection, marker-safe bilingual `README.md` updates, 3-way diff preview, automatic `.azu-backups`, and Pre-release Readiness integration.
2. **Dual-Mode SEO & Sitemap Studio (`/seo-studio`, Hub #21)**: Integrated structured and generic static `sitemap.xml` / `robots.txt` / media-policy workbench with Publish Root auto-detection, strategy presets, 0→1 onboarding, decoupled `lock_rules` engine with Hub-style two-level cascading field picker, per-rule hit filters, `decision_reason` notes, main Hub registration, Scenario Guide, and bilingual docs.
3. **SEO & OG Inspector Upgrades (`/seo-inspector`)**: Added non-public page exemptions (`noindex, nofollow`, `404.html`, `*_local.html`, `private/`, `robots.txt` & `lock_rules`), public OG share-page scoring (`noindex, follow`), error/advice breakdown, inline search/sort/status filters, and nested multi-level folder tree grouping.
4. **Git Workbench & Release Handoff**: Added resizable Actions Run split-pane step log viewer, collapsible inline Commit panel with split actions and branch switcher popover, and cross-tool `azu-release-handoff` flow (Log Studio → Git Workbench → GitHub Actions).
5. **Hub Productivity & Progress Feedback**: Added Hub `Ctrl+K` `>` quick actions, themed dropdown menus, Pre-release Readiness fix-dock loop, collapsible quick-run shortcuts, cancellable `azuRunBatched()` / stepped progress pills, datalist auto-suggestions, drag-to-scroll strips, and bilingual `UI_DESIGN_GUIDE`.

## adjust

1. **Batch Performance**: Parallelized cross-repo search with `ThreadPoolExecutor` and chunked multi-file Git stage/discard operations (`_run_git_chunked`) to eliminate per-file subprocess overhead.
2. **Toolbar Ergonomics & Anti-Jitter**: Promoted i18n Studio's **Scan Untranslated Strings** button out of `⋯ More` onto the top toolbar, folded secondary actions into compact drawers across other tools, standardized `scrollbar-gutter: stable` suite-wide, and refined Diff/Branch Graph UX.

## fix

1. **i18n Scanner Blind Spot & Full Coverage**: Fixed `i18n_studio.py` skipping `*_assets/*.js` during Chinese string scans (while ignoring bilingual command-palette search aliases) and completed translations across all 19 external tool scripts to achieve 0 untranslated strings repo-wide.
2. **UI Layout, Popover & Picker Fixes**: Fixed `details.azu-collapse` flex-shrink clipping, `.azu-picker-pop` overflow clipping, overlapping Hub popovers, Embed Studio repo sync, loading-dot regex, and `gw_core.js` diff/DOM ID typos.
3. **SEO Studio, Inspector & Cross-Platform Fixes**: Fixed `#link-seo-inspector` Hub jump, Hub return signal, card scroll-shift, `_unified_diff` header newlines, 3-state `dirty-badge`, subdir media scanning, `seo_core.py` Windows UTF-8 subprocess encoding, and `seo_inspector.py` narrow exception handling.
