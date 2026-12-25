## add

1. **Dual-Mode SEO & Sitemap Studio (`/seo-studio`)**: Added `tools/seo_core.py`, `tools/seo_studio.py`, `tools/seo_studio.html`, `tools/seo_studio_assets/`, `tools/guides/seo_studio.md`, and `tests/test_seo_studio.py` with automatic `azustock_site` vs. `generic_static` detection, `sitemap.include_articles` whitelist mode, `robots.block_source_files` (`/*.md$`, `/tools/`, `/src/`, `/locales/`, `/logs/`), live `AzuDiffUI` review, `.azu-backups/seo_studio/` restore, quick link to `/seo-inspector`, and full Hub/Router/Launcher registration.

2. **Repo Docs Studio Hybrid Block Mode**: Upgraded `tools/repo_docs_studio.html` and `tools/repo_docs_studio_assets/repo_docs_studio.js` with visual block type pills, `↑`/`↓` reordering, selected-block insertion, 6 freeform Markdown templates, and a 3-drawer compact Markdown toolbar.

## adjust

1. **SVG Studio Separate Multi-Icon Previews**: Split multi-variant SVG preview in `tools/svg_studio.html` and `tools/svg_studio_assets/svg_studio.js` into independent per-variant 16/28/48px cards with bidirectional highlight.

2. **SEO Studio Compact Multi-Layer Left Pane**: Compressed media policies into single-line rows, folded category exclusions and advanced Allow/Disallow rules into `<details>` sub-drawers, and added a category filter to the content tree.

## fix

1. **i18n Studio Target Switch Fallback**: Fixed `DOMContentLoaded` listener binding order and added state fallback on failed target loads in `tools/i18n_studio_assets/i18n_studio.js`.

2. **Repo Docs Studio Precheck Bar & CSS**: Prevented `#rdsPrecheckBar` from overlapping block cards and removed invalid `font: ... inherit;` CSS shorthand.

3. **SEO Studio Topbar Drawer, Stats Pill & Modal**: Migrated `⋯ 更多` to `.azu-more-drawer`, aligned `stats` keys (`total_urls`, `project_urls`, `article_urls`), and ensured `[hidden]` modal dismissal via backdrop click and `Escape`.
