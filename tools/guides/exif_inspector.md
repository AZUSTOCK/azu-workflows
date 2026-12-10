# EXIF Inspector — User Guide

> Language: **English** | [繁體中文](exif_inspector.zh-Hant.md)

Offline scanner for JPEG, PNG, WebP, and SVG images to inspect sensitive metadata (GPS, camera EXIF/XMP) and copyright signatures (`XPAuthor`/`XPComment`).

## 1. Scan & Filter
- Select a directory and scan to filter by risk status (GPS, sensitive EXIF, copyright-only, clean) or path keyword.
- Expand any image row to inspect full metadata fields.

## 2. Safe Stripping & Copyright Preservation
- Original files are automatically backed up to `.azu-backups/` before modification.
- Enable copyright preservation to remove GPS and camera metadata while keeping `Artist`/`Copyright` tags.
