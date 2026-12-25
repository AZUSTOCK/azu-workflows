# SVG Icon Studio — User Guide

> Language: **English** | [繁體中文](svg_studio.zh-Hant.md)

Visual manager and auditor for centralized `svgs.json` icon registries (zero inline `<svg>` workflow).

## 1. Key Features
- Visually browse every icon key in `tools/svgs.json` with multi-size live previews (`16px`, `28px`, `48px`).
- Trace exact file references across HTML/JS sources and highlight unused keys or broken `data-svg` references.
- Paste raw SVG markup to auto-optimize (strip comments/metadata/fixed width-height) and convert fills/strokes to `currentColor`.
- Safely delete unused keys and export Markdown or JSON audit reports.

## 2. CLI & CI Usage
- Audit and fail on unused or missing SVG references:
  `python tools/svg_studio.py --root . --check`
- Output machine-readable JSON report:
  `python tools/svg_studio.py --root . --check --json`

## Safe Write Protection

- **Pre-Save Diff Review**: Saving SVG additions or edits runs through `AzuSaveGuard` to review the exact diff before writing; deletions and referenced renames are guarded by `azuConfirm`.
