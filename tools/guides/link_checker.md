# External Link Checker — User Guide

> Language: **English** | [繁體中文](link_checker.zh-Hant.md)

Concurrent external HTTP(S) dead-link checker for Markdown, JSON, and HTML files with both web GUI and CI CLI modes.

## 1. Key Features
- Scans Markdown (ignoring fenced/inline code blocks), JSON string values, and optional HTML `href`/`src` attributes.
- Supports fast **Dry-run** (list unique URLs without sending HTTP requests) and live concurrent HTTP verification with `HEAD` -> `GET` fallback.
- Filter by **Broken**, **Warn (403/429)**, or **OK**, retry individual URLs inline, and export Markdown or JSON reports.
- Add `link-check: ignore` on a line to intentionally skip a URL.

## 2. CLI & GUI Usage
- Launch local web GUI:
  `python tools/link_checker.py . --serve`
- Run strict CI check:
  `python tools/link_checker.py . --include-html --strict`
