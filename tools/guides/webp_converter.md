# WebP Batch Converter — User Guide

> Language: **English** | [繁體中文](webp_converter.zh-Hant.md)

Multi-core batch converter from PNG/JPG/JPEG to WebP (requires `Pillow` from `requirements-optional.txt`).

## 1. Safety Rules
- **Original Protection**: Automatically skips `*_ori.*` files and `*_ori` directories (case-insensitive) without false-skipping words like `origin` or `original`.
- **EXIF Orientation & Backups**: Applies EXIF transpose before resizing/saving and backs up overwritten files to `.azu-backups/`.

## 2. Usage
- Choose a directory, adjust quality and optional copyright EXIF fields, preview pending files, then convert.
- CLI usage: `python -m tools.webp_converter <dir> [--scan-only] [--gui] [--exclude-glob <pattern>]` (repeat `--exclude-glob` to skip custom paths or filenames).

## Advanced Workflow & Cross-Tool Integration

- **Floating Selection Bar**: Selecting images opens a bottom bar for one-click conversion, wizard launch, or cross-tool handoff.
- **Stepper Wizard**: Walks through quality/size protection checks, file selection review, and batch conversion.
- **Cross-Tool Handoff**: Consumes incoming directory handoffs from `media_pipeline`, `exif_inspector`, or `image_tool`, and sends results onward via the handoff dock.
