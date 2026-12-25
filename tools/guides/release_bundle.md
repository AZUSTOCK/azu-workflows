# Release Bundle Studio Guide

Release Bundle Studio lets you visually configure `.release_bundle.json`, inspect which files and folders take up space, build reproducible ZIP archives with `SHA256SUMS.txt`, and optionally publish a GitHub Draft Release via `gh` CLI.

## Key Features
- **Live Inclusion & Size Preview**: See total included/excluded file counts, uncompressed size, per-folder breakdown, and the largest files before building.
- **Bundle Variant Presets & Quick Excludes**: Switch between **Full** and **Slim** (excluding `tests/`, `.github/`, `docs/`, `tools/guides/`, `dist/`) presets or toggle individual patterns (`*.map`, `*.log`, etc.) with one click.
- **ZIP + Merged Checksums**: Generate `{repo}-{tag}.zip` with optional root-folder wrapping, `version.json` injection, and `SHA256SUMS.txt` (optionally merging all sibling `.zip` files in the output folder).
- **GitHub Draft Release**: Upload the built ZIP and `SHA256SUMS.txt` directly as assets into a GitHub Draft Release (requires local `gh` CLI).

## CLI Usage
```bash
python tools/release_bundle.py --root /path/to/repo
python tools/release_bundle.py --check --json --root /path/to/repo
```

## Advanced Workflow & Safety Guards

- **Pre-Save Diff Review**: Saving `.release_bundle.json` runs through `AzuSaveGuard` to inspect changes before writing.
- **Remote Tag Push Confirmation**: Step 3 of the Release Wizard prompts with `azuConfirm` before pushing an irreversible remote Git tag.
- **Cross-Tool Handoff**: After building a bundle, hand off the project and tag directly to `launcher_builder`, `embed_studio`, or `repo_docs_studio`.
