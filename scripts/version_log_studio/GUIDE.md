# Version & Log Studio — 3-in-1 User Guide

> Language: **English** | [繁體中文](GUIDE.zh-Hant.md)

This studio integrates the three tools used together for every release: **Logs & Tracking**, **Embed Studio**, and **Workflow Setup**. Switch between them anytime using the top-left sub-tabs without restarting the server.

## 1. Logs & Tracking (Version & Log Studio)

Manage per-module version tracking, author release logs (`detail.json` + `update.md`), and run preflight checks or local build hooks before releasing.

### 1.1 Editing Release Logs (Text / Block View)
- **Create a Version**: Enter a version string (3-segment like `U0.0.4` or 4-segment like `U1.0.1.1`) or click `+Patch` / `+Minor` / `+Major`, choosing either **Flat** (`## add`) or **Scoped** (`## Scope -> ### add`) layout.
- **Block Editor & Live Preview Sync**:
  - Drag to reorder blocks/sections/scopes, click `↑` / `↓`, toggle ordered vs. bullet lists, and add items, media, code blocks, or raw Markdown/HTML.
  - Clicking/focusing a block, reordering, or adding an item automatically scrolls and flashes the matching section in the right preview (typing, deleting, and collapsing do not force-scroll).
  - All block textareas auto-resize and display the top-right expand/collapse button only when content overflows the height cap.
- **Import Git Draft**: Click **Import Git Draft** to generate draft entries from commits since the previous Git tag (supports Conventional Commits).
- **Shortcuts**: `Ctrl+S` saves the active log; `Ctrl+Z` / `Ctrl+Y` undo and redo edits.

### 1.2 `detail.json` Metadata & Draft Safety
Open the **Version Metadata** strip above the editor to configure:
- **`status`**: Release badge tag (`FEATURE`, `UPDATED`, `FIX`, `PATCH`, `MAJOR`, `REFACTOR`, `WIP`), controlling both Release labeling and Discord embed color.
- **`description` / `discord_description`**: `description` is used on your site and log list; when `discord_description` is set, GitHub Release titles and Discord embeds use it instead (ideal for localized site summaries + English release announcements).
- **`hidden: true` (Hidden Log Draft) vs. `draft: true` (GitHub Draft Release)**:
  - **`hidden: true`** (in `detail.json`): Marks the log as work-in-progress. Pushing to GitHub skips this version completely — **no GitHub Release is created and no Discord notification is sent**.
  - **`draft: true`** (in Workflow Setup): Once `hidden: true` is removed and pushed to the default branch, CI creates a **GitHub Draft Release** (with assets attached) **without sending Discord notifications**. Review the draft on GitHub and click **Publish release** to trigger Discord (and PyPI publishing).

### 1.3 Version Tracking, Preflight & Build Action Hook
- **Version Tracking**: Reads `.azuworkflows/.azu_versions.json` (fallback: `tools/.azu_versions.json`) and computes live statuses (`released`, `-dev`, `+dev`, `snapshot`) in a single `git log` pass.
- **Preflight**: Checks whether `tools/tool_versions.json` is behind the latest log and validates the status tag before writing a static snapshot.
- **Run Build**: Automatically exposes whitelisted build commands from `extensions.build_actions` or `.azuworkflows/hub_config.json` (fallback: `tools/hub_config.json`) and refreshes statuses after completion.

## 2. Embed Studio (Discord Release Embed Editor)

Visually customize the shared `scripts/discord_embed_config.json` with live Discord card previews.

- **Status Colors & Labels**: Configure hex colors, title prefixes, and formatting per status tag.
- **Author Source (`author_mode`)**: Choose the default embed author: `actor` (triggering pusher, falling back to repo owner for bots), `owner` (repository owner/org), `custom` (fixed name/URL/icon), or `release` (GitHub Release author).
- **Pre-release Styling**: Configure distinct title suffix, color, footer template, mention suppression (`suppress_mention_on_prerelease`), or skip prereleases entirely (`skip_prerelease`).
- **Per-Repo Overrides (`repo_overrides`)**: Override links, thumbnails, banners, or author settings for individual repositories without affecting shared defaults.
- **Safe Save**: Displays a diff confirmation dialog and creates an automatic backup before writing.

## 3. Workflow Setup (Workflow Setup Wizard)

Generate, inspect, diff, and sync `.github/workflows/*.yml` for any repository.

### 3.1 Workflows & Presets
- Use quick presets (**Static Site** / **Python Package** / **General Repo**) or toggle individual workflows:
  - **Discord Release Notify**: Listens for published GitHub Releases and posts the formatted Discord embed.
  - **Log-Driven Release (`logs/`)**: Watches `logs/**` on push to create Releases automatically. **Enabling this defaults "Create as draft (`draft`)" to checked** for safer release reviews.
  - **Python Package (PyPI)**: Supports OIDC Trusted Publishing and optional manual `TestPyPI` preview jobs.
  - **GitHub Pages Deploy**: Includes build caching, `site_health_check`, EXIF/GPS scanning, and large un-converted WebP checks.
  - **Python CI**: Runs syntax, text encoding (`text_inspector`), security/original-media guard (`repo_guard` / `forbid_ori`), and unit tests.

### 3.2 How Draft Releases Chain with Discord
- **With `Create as draft (draft)` enabled (default)**:
  1. Push a non-hidden `logs/` update to your default branch -> CI creates a **GitHub Draft Release** (with assets & `SHA256SUMS.txt`). **Discord is NOT notified yet**, and cross-repo `repository_dispatch` is skipped.
  2. Review the draft on GitHub Releases and click **Publish release**.
  3. GitHub fires `release: published` -> **Discord notification runs now** (for Python packages, right after PyPI publish succeeds).
- **With `draft` unchecked**: Pushing `logs/` creates a published Release immediately and chains Discord notification right away.

### 3.3 Release Assets & `.gitattributes`
- Expand **Release Assets & `.gitattributes` Bundle Control** in Step 3 to manage `export-ignore` rules, generate `.release_bundle.json`, upload `SHA256SUMS.txt`, or configure cross-repo `dispatch_repo` rebuild triggers.

## 4. GitHub Secrets & Discord Webhook Setup Guide

### 4.1 Create a Discord Webhook URL
1. Open the target Discord text or forum channel and click the **gear icon (Edit Channel)**.
2. Go to **Integrations -> Webhooks** and click **New Webhook**.
3. Set a name (e.g., `Release Bot`) and avatar, then click **Copy Webhook URL** (`https://discord.com/api/webhooks/...`).

> **Security Note**: Never commit a Webhook URL into source files, YAML, or public logs. Always store it in GitHub Actions Secrets.

### 4.2 Add `DISCORD_WEBHOOK` in GitHub
1. Open your GitHub repository and go to **Settings**.
2. In the left sidebar, navigate to **Secrets and variables -> Actions**.
3. Under **Repository secrets**, click **New repository secret**.
4. Set **Name** to `DISCORD_WEBHOOK`, paste the Webhook URL into **Secret**, and click **Add secret**.

### 4.3 Optional Advanced Secrets

| Secret Name | When Needed | Purpose |
| :--- | :--- | :--- |
| `DISCORD_WEBHOOK` | Discord Release Notify (required) | Target channel Webhook URL for official releases |
| `PRERELEASE_DISCORD_WEBHOOK` | Dual-channel prereleases (optional) | Separate channel for pre-release announcements |
| `ALERT_DISCORD_WEBHOOK` | CI / Pages failure alerts (optional) | Receives failure alerts from CI or Pages workflows |
| `GH_SYNC_TOKEN` | Pages build-time sync (optional) | PAT passed to `build_command` for cross-repo metadata |
| `MAIN_PAGE_DISPATCH_TOKEN` | Post-release `dispatch_repo` (optional) | Fine-grained PAT (`Contents: Read and write` on target repo) to trigger `repository_dispatch` |

### 4.4 Extra Configuration Notes
- **Role Mentions (`mention_role_id`)**: Enable Discord **User Settings -> Advanced -> Developer Mode**, right-click the role -> **Copy Role ID** (numeric), and paste into `mention_role_id`.
- **Threads / Forum Channels**: Provide numeric `thread_id` to post into an existing thread, or `thread_name` to create a new forum post.
- **PyPI Trusted Publishing**: No API token secret needed — register a Trusted Publisher on PyPI (`Publishing -> Add a new pending publisher`) with your GitHub owner, repo, workflow filename (`release.yml`), and environment (`pypi`).

### 4.5 Standard End-to-End Release Checklist
1. Draft your version log in **Logs & Tracking** with `hidden: true` while work is in progress.
2. When ready, uncheck `hidden: true`, verify `status`, `date`, and `description` / `discord_description`, and save (`Ctrl+S`).
3. Run **Preflight** and update `tools/tool_versions.json` if needed.
4. Commit and push to `main`:
   - With **`draft: true` (default)**: CI creates a Draft Release -> review it on GitHub and click **Publish release** -> Discord notification (and PyPI publish) runs automatically.
   - With `draft: false`: Release is published immediately and Discord is notified right away.
