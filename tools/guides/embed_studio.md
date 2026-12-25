# Discord Embed Studio — User Guide

> Language: **English** | [繁體中文](embed_studio.zh-Hant.md)

Visually edit the shared `scripts/discord_embed_config.json` with live Discord Release Embed previews.

## 1. Core Settings
- **Status Colors & Labels**: Customize hex border colors and title prefixes per release status (`FEATURE`, `UPDATED`, `FIX`, `PATCH`, `MAJOR`, `REFACTOR`, `WIP`).
- **Author Source (`author_mode`)**: Configure the default embed author (`actor`, `owner`, `custom`, or `release`).
- **Pre-release Styling**: Configure distinct prerelease title suffix, color, footer template, mention suppression (`suppress_mention_on_prerelease`), or `skip_prerelease`.
- **Per-Repo Overrides (`repo_overrides`)**: Override links, thumbnails, banners, or author settings for specific repositories.

## 2. Live Preview, Diff Save & Backups
- Preview embeds live against local release logs or sample payloads.
- Saving (`Ctrl+S`) opens a diff confirmation dialog and creates an automatic backup before writing.

## 3. Discord Webhook Reminder
- Local test Webhook URLs and test profiles entered in the studio are stored strictly in browser `sessionStorage` (cleared automatically when the tab closes and excluded from preference exports).
- Create a Webhook in Discord (**Edit Channel -> Integrations -> Webhooks**) and store its URL as **`DISCORD_WEBHOOK`** (and optional `PRERELEASE_DISCORD_WEBHOOK`) under GitHub **Settings -> Secrets and variables -> Actions**.

## Advanced Workflow & Cross-Tool Integration

- **Publish & Verification Wizard**: Click **Publish Wizard** in the header to verify Discord character/field limits, save and sync README/SVG, and send a test webhook.
- **Cross-Tool Handoff**: Consumes incoming repo/tag handoffs from `release_bundle_studio` and hands off version tags to release or docs tools.
