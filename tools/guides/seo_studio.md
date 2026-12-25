# SEO & Sitemap Studio Guide

> Language: **English** | [繁體中文](seo_studio.zh-Hant.md)

**SEO & Sitemap Studio** (`/seo-studio`) is AzuWorkflows' dual-mode workbench for managing `sitemap.xml`, `robots.txt`, AI crawler guards, media indexing policies, and configurable safety lock rules with live diff previews and automatic backups.

## Dual-Mode Auto-Detection

- **Structured Site Mode** (`tools/config/site_config.json`): Automatically enabled for structured portfolio/content repositories. Supports project & article tree inclusion controls, SPA/API URL modes, category exclusion, project-declared `lock_rules` with a Hub-style two-level cascading field picker, and media audit. Saves back to `tools/config/site_config.json` and regenerates `sitemap.xml` and `robots.txt`.
- **Generic Static Site Mode** (`.azu-seo.json`): Works on any static HTML or GitHub Pages repository. Auto-detects publish roots (`dist`, `docs`, `public`, `build`, `out`, `_site`), scans HTML pages for `<title>`, `<meta name="description">`, and `noindex`, supports `.html` / clean / trailing-slash URL styles, Git `lastmod`, and extra sitemap URLs.

## Rule Priority & Decoupled Safety Lock Rules

1. **① Safety Lock Rules (Highest, cannot be overridden)**: Declared per project in `seo.sitemap.lock_rules` (`meta_noindex`, `path_glob`, `meta_match`, `field_truthy`, `field_equals`). Structured mode defaults to empty (`[]`) until configured so no project-specific schema is hardcoded.
2. **② Per-Item Manual Override**: Force-include or exclude individual pages/projects/articles (`overrides`).
3. **③ Batch Rules**: Category exclusion, WIP toggle, and project/article default toggles.

## Workflow

1. Select or browse a target repository and click **Load Project**.
2. Choose a strategy preset or customize Sitemap, AI crawler, media, and lock rules (click any rule's hit badge to filter matching items in the tree).
3. Inspect live previews (`sitemap.xml`, `robots.txt`, Media Audit, SEO Audit, Diff) and test any URL path with the live robots tester.
4. Press **Save** (`Ctrl+S`) to review unified diffs before writing; prior files are automatically backed up to `.azu-backups/seo_studio/`.
5. Click **↗ OG Inspector** to jump directly to `/seo-inspector` for the active repository.
