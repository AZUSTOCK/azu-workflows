# Shared Library — User Guide

## What It Does
Browse, download, attach, and synchronize reusable Python and JavaScript utility modules maintained in **AzuWorkflows** across all of your repositories, with diff previews, version tracking, and automatic pre-overwrite backups.

## Integration Modes
- **Hybrid (`hybrid`, recommended)**: Combines a lightweight dynamic bridge (`azu_bridge.py` / `version_bridge.py`) with offline copies. Locally it loads the latest **AzuWorkflows** modules first; in CI or offline environments it falls back to the bundled copies automatically.
- **Vendor Copy (`vendor`)**: Copies selected modules directly into the target repository (e.g. `tools/_azu_base/` or custom paths via `path_map`) and tracks versions in `.azuworkflows/.azu_lib_manifest.json` (automatic fallback to legacy `tools/.azu_lib_manifest.json`).
- **Dynamic Bridge (`bridge`)**: Writes only `azu_bridge.py` and loads local **AzuWorkflows** modules at runtime with zero duplicated files.

## Quick Steps
1. Browse modules in **Library Catalog** (filter by category or search by name/API) and optionally download single files, ZIP bundles, or bridge snippets.
2. Switch to **Attach Project**, choose a target repository, select your integration mode and modules (with optional `path_map` for existing layouts), then click **Preview Diff & Apply**.
3. Review every file change in the diff modal before writing. Every apply creates a restorable snapshot under `.azu-backups/shared_lib_*`.
4. Use **Updates Overview** to check all tracked repositories at once and batch-sync outdated modules.
