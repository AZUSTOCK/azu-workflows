# azu-workflows Local Tools Guide

> Language: **English** | [繁體中文](GUIDE.zh-Hant.md)

This guide covers the **Project Hub**, **Workflow Setup Wizard**, **Discord Embed Studio**, **Version & Log Studio**, **EXIF Inspector**, and **Text & Encoding Inspector**.

## 1. Launch, Auto-Stop & Language Switching

- **Recommended Entry**: Double-click `azu_hub.bat` (or run `python -m tools.project_hub`) to open all tools in one unified top bar (`Menu` → `Language` switches between English and Traditional Chinese live without reload).
- **Direct Launchers**: `init_workflow.bat`, `embed_studio.bat`, and `azu_version_log.bat` open their respective tools directly.
- **Auto-Stop**: Closing the browser tab (or pressing `Ctrl+C` in the terminal) automatically stops the local server after ~2 seconds. Switching tabs or refreshing (`F5`) keeps the server running.

## 2. Hub Keyboard Navigation

| Shortcut | Action |
| :--- | :--- |
| `1`–`9` / `0` | Select a tool/command card (`Enter` to open/run, `Shift+Enter` to stop) |
| `Ctrl+K` or `/` | Open Quick Jump palette across tools, CLI commands, and guides (`Esc` to close) |
| `↑` `↓` `←` `→` | Navigate between top nav bar, tabs, and cards |
| `Shift+Esc` | Return focus from a tool iframe back to the Hub |

## 3. Core Tools Overview

### Workflow Setup Wizard (`init_workflow.bat`)
- Select any local repository folder to auto-detect existing `.github/workflows/*.yml`.
- Configure `reusable-log-release`, `reusable-discord-release`, `reusable-pages-deploy`, and `reusable-pypi-publish`.
- Supports per-repo Discord links (`site_url`, `banner_url`, `thumbnail_url`, `docs_url`, `changelog_url`, `mention_role_id`) and **per-repo author override** (`author_mode`: follow default / `actor` / `owner` / `custom` / `release`, plus `author_name`, `author_url`, `author_icon_url`).
- Includes collapsible, drag-resizable YAML + live Discord Embed preview.

### Discord Embed Studio (`embed_studio.bat`)
- Edits shared `scripts/discord_embed_config.json` (status colors, layout labels, mention tags).
- Supports **Pre-release styling** (`prerelease_title_suffix`, `prerelease_color`, `prerelease_footer_template`, `suppress_mention_on_prerelease`, `skip_prerelease`) and **global default `author_mode`**.
- Every save opens a diff confirmation dialog and creates an automatic timestamped backup.

### Version & Log Studio (`azu_version_log.bat`)
- Unified 4-tab workspace: **Logs**, **Tracking**, **Embed Style**, and **Workflow Setup** (locked to the active repo).
- Edit `logs/**/detail.json` (`status`, `date`, `version` override, `hidden` draft flag, `description`, `discord_description`, custom keys) and `update.md` with live Markdown + collapsible Discord Release preview.
- When `hidden: true` or `no_track: true` is enabled, a warning badge confirms GitHub Release & Discord notifications will be skipped.
- Supports 3- and 4-segment versions (`U1.0.1` → `U1.0.1.1`) and dynamic bridge auto-detection (`../azu-workflows`).

### EXIF Inspector
- Inspect image metadata locally, browse any folder via **Choose Folder**, filter results by path/filename, and strip EXIF cleanly.

### Text & Encoding Inspector
- Scan local repos via Hub (`[7]`) or CLI (`python -m tools.text_inspector <dir> [--fix]`) for NUL bytes, mixed UTF-16, `U+FFFD` mojibake, BOM, invisible characters, JSON syntax, and unclosed Markdown fences with automatic backup before fixing.
