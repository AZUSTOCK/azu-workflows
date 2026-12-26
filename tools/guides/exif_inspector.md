# EXIF Inspector — User Guide

> Language: **English** | [繁體中文](exif_inspector.zh-Hant.md)

Offline scanner for JPEG, PNG, WebP, and SVG images to inspect sensitive metadata (GPS, camera EXIF/XMP) and copyright signatures (`XPAuthor`/`XPComment`).

## 1. Scan & Filter
- Select a directory and scan to filter by risk status (GPS, sensitive EXIF, copyright-only, clean) or path keyword.
- Expand any image row to inspect full metadata fields.

## 2. Safe Stripping & Copyright Preservation
- Original files are automatically backed up to `.azu-backups/` before modification.
- Enable copyright preservation to remove GPS and camera metadata while keeping `Artist`/`Copyright` tags.

## 3. Batch Author & Copyright Signing
- Batch-write author and copyright metadata across selected images with quick `©` templates.
- Existing third-party copyright tags are automatically detected and skipped by default so other creators' credits are never overwritten.

## 4. Metadata Backup Manager & Restore
- Every metadata edit or strip records a snapshot in `.azu-backups/exif_meta_backups.json`.
- Open the built-in **Metadata Backups** manager to inspect backup history and restore original metadata per image or in batch.

## Advanced Workflow & Cross-Tool Integration

- **Floating Selection Bar**: Selecting rows reveals quick actions for EXIF stripping, author signing, wizard launch, and handoff (with automatic disabled states).
- **Stepper Wizard**: Three-step flow covering directory/author checks, privacy risk review, and batch execution.
- **Cross-Tool Handoff**: Bidirectional directory and selection handoff with `webp_converter`, `media_pipeline`, and `image_tool`.
