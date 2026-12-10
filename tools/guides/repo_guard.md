# Repository Guard — User Guide

> Language: **English** | [繁體中文](repo_guard.zh-Hant.md)

Read-only repository scanner that prevents secrets, local backup folders, and raw/original media assets from being committed.

## 1. Checks Performed
- Accidentally tracked backup directories (`.backups/`, `.azu-backups/`), local state files, `.env`, and private keys.
- Suspected API keys/tokens (redacted, never printed in plaintext) and oversized files.
- Custom forbidden filename/path patterns (e.g., `*_ori.*`, `*_raw.*`, `*.psd`, `originals/`).

## 2. Shared Rules & Quick Actions
- Save rules to **`.repo_guard.json`** so GUI, CLI, and GitHub Actions CI share the exact same policy.
- One-click `.gitignore` updates (with diff confirmation & backup) and copyable `git rm --cached` commands (untracks without deleting local files).
- CLI usage: `python -m tools.repo_guard <dir> [--gui]`.
