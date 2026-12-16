# Meta / OG, PWA & SEO Inspector — User Guide

> Language: **English** | [繁體中文](seo_inspector.zh-Hant.md)

Offline static-site auditor for HTML social metadata, PWA manifests, Service Workers, `robots.txt`, and `sitemap.xml`.

## 1. HTML & Social Cards Tab
- Audits `<title>`, meta description, canonical URL, Open Graph (`og:*`), Twitter Card tags, and local `og:image` assets.
- Previews **X / Twitter** and **Discord** share cards directly using local image files.
- Checks `robots.txt` AI crawler directives, `sitemap.xml` disk consistency, `404.html`, `feed.xml`, and `CNAME`.

## 2. PWA / Manifest & Service Worker Tab
- Inspects `manifest.json` / `site.webmanifest` required fields (`name`, `short_name`, `start_url`, `display`, `theme_color`, `background_color`).
- Verifies declared icons exist on disk, including `192x192`, `512x512`, and `maskable` entries.
- Detects `sw.js` / `service-worker.js`, registration calls, cache names, and missing precache assets.

## 3. CLI Usage
- Run SEO & sitemap consistency check:
  `python tools/seo_inspector.py --root . --check`
- Export JSON report:
  `python tools/seo_inspector.py --root . --check --json`
