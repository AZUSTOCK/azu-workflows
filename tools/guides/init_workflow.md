# Workflow Setup Wizard — User Guide

> Language: **English** | [繁體中文](init_workflow.zh-Hant.md)

Generate, inspect, diff, and sync `.github/workflows/*.yml` for any local repository without writing boilerplate YAML by hand.

## 1. Four-Step Workflow
1. **Select Target Repository Folder**: Click **Browse...** or paste a path and click **Inspect** to auto-detect existing `.github/workflows/`, `logs/`, `pyproject.toml`, and `.gitattributes`.
2. **Choose Workflows**: Use presets (**Static Site** / **Python Package** / **General Repo**) or toggle individual workflows (`Discord Release Notify`, `Log-Driven Release`, `PyPI`, `GitHub Pages`, `Python CI`). Enabling **`logs/`** defaults **`Create as draft (draft)`** to checked.
3. **Configure Parameters**: Only panels required by selected workflows are shown; filled indicators highlight modified sections.
4. **Review & Write**: Displays a full diff preview before writing and automatically backs up overwritten files to `azu-workflows/tools/.backups/` with one-click rollback.

## 2. Draft Releases (`draft: true`) & Discord Trigger Timing
- **With `Create as draft (draft)` enabled (default)**: Pushing a non-hidden `logs/` update creates a **GitHub Draft Release** (with assets & `SHA256SUMS.txt`) **without notifying Discord** or triggering cross-repo `repository_dispatch`. Review the draft on GitHub and click **Publish release** to trigger Discord (and PyPI publishing).
- **With `draft` unchecked**: Pushing `logs/` publishes the Release immediately and chains Discord notification right away.
- **Auto-Update `CHANGELOG.md` (`generate_changelog`)**: Toggle **Auto-update `CHANGELOG.md`** in Step 3 (`reusable-log-release.yml`) to rebuild and commit/push `CHANGELOG.md` with `[skip ci]` automatically on release.

## 3. Release Assets & `.gitattributes`
- Expand **Release Assets & `.gitattributes` Bundle Control** in Step 3 to manage `export-ignore` rules, generate `.release_bundle.json`, upload `SHA256SUMS.txt`, preview exported/excluded files, or configure post-release `dispatch_repo` triggers.

## 4. 3-Way Template Merge & Customization Protection
- **Grouped Tracked List & Streamlined Actions**: Tracked repositories are grouped into **Needs Update / Attention** vs. **Synced**, keeping primary actions visible while tucking secondary actions into the **`⋯`** menu.
- **True 3-Way Merge (`git merge-file`)**: Baseline snapshots stored under `template_bases/` let the wizard distinguish upstream template updates from your local edits (`Synced`, `Synced · N customized`, `Template Update`, `Both Modified`). Non-overlapping local edits merge cleanly (`auto_merged_files`), while overlapping edits emit standard conflict markers (`conflict_files`) and show a confirmation guard before writing unresolved `<<<<<<< Local (Disk)` markers to disk.
- **Preserved Custom Blocks**: Wrap hand-edited YAML lines between `# azu:custom-start` and `# azu:custom-end` to preserve them automatically across template updates.
- **Per-File Opt-Out & Pinning**: Add `# azu-workflows: ignore` to a workflow header to opt out of syncing, or use **Pin / Unpin** and **Keep Current as Baseline** (available both in the repo list and inside the Diff Modal) to lock customized workflows without false drift alerts.

## 5. GitHub Wiki Auto-Sync & 3-Step Setup Modal
- Enable **GitHub Wiki Auto-Sync** in Step 2 to generate `.github/workflows/wiki-sync.yml` calling `reusable-wiki-sync.yml` (syncs `docs/` and `README.md` to `.wiki.git`, auto-generates `_Sidebar.md`, and rewrites relative image links to `raw.githubusercontent.com`).
- Checking the option (or clicking **Wiki Check**) opens a 3-step progress modal to verify GitHub Wiki status, enable Wiki via `gh repo edit --enable-wiki`, check `.wiki.git` initialization, and run an offline local dry-run preview.

## 6. 4-Step PyPI Package Publishing Wizard (OIDC)
- When **Python Package (PyPI)** is enabled, click **PyPI Publishing Wizard** (with live `N/4` badge) in the PyPI panel header to walk through four sequential steps: (1) check/scaffold `pyproject.toml` and package `__init__.py`, (2) preview and write the PyPI workflow (`release.yml` or `pypi-publish.yml`), (3) build a local Wheel and run a clean-venv smoke import, and (4) copy GitHub/PyPI OIDC Trusted Publishing fields from the right-hand reference tab and persist confirmation.

## 7. GitHub Secrets & Discord Webhook Setup
1. In Discord, open **Edit Channel -> Integrations -> Webhooks -> New Webhook** and copy the Webhook URL.
2. In GitHub, open **Settings -> Secrets and variables -> Actions -> New repository secret**, add **`DISCORD_WEBHOOK`**, and paste the URL.
3. Optional secrets: `PRERELEASE_DISCORD_WEBHOOK`, `ALERT_DISCORD_WEBHOOK`, `GH_SYNC_TOKEN`, and `MAIN_PAGE_DISPATCH_TOKEN`.
