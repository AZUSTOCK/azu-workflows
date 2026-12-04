# Azu Version & Release Log Studio

Cross-repository local version tracking and release log studio built with pure Python 3.9+ standard library (zero external dependencies).

## Quick Install into a Target Repository

Run once from the `azu-workflows` root (replace the target path with your repository path):

```bash
python -m scripts.version_log_studio.install_to_project "C:\Projects\my-repo"
```

This creates:
1. **`azu_log_manager.bat`**: Double-click launcher for that repository's Version & Release Log Studio.
2. **`.azu_versions.json`** (or `tools/.azu_versions.json`): Tracks monitored paths, log layout (`nested`, `folder`, or `file`), and snapshot output path.
3. **`logs/_template/`**: Local starter templates (`detail.json`, `update.md`, `LOG_CONVENTION.md`), automatically ignored via `.gitignore`.

You can also drag any repository folder onto `azu-workflows/azu_version_log.bat` to open it directly.

## Core Capabilities

- **Dynamic Path Version Tracking**: Manage tracked items in `tools/.azu_versions.json` and compute live statuses (`released`, `-dev`, `+dev`, `snapshot`) in a single `git log` pass.
- **Release Log Authoring & Live Preview**: Create and edit release logs with synchronized Markdown rendering and `azu-workflows` Discord Release Embed preview.
- **One-Click Version Rename**: Rename a draft version (e.g., `U0.0.1` -> `U0.1.0`) across folders and `detail.json` in one step.
- **Static Version Snapshots**: Export `tools/tool_versions.json` via the UI or CLI:

```bash
python -m scripts.version_log_studio.studio_server --root . --write-snapshot --release-tag U0.0.1
```

## Standard Section Order & Bilingual Discord Summary

- **Ordered Sections**: `refactor` -> `add` -> `change / update` -> `adjust` -> `fix` -> `remove` -> `notice` (available as one-click preset buttons in the studio editor).
- **Optional `discord_description`**: Add `discord_description` in `detail.json` (the Discord icon row beneath `description` in the studio) to publish an English GitHub Release title and Discord embed summary while keeping `description` in another language for your site.
