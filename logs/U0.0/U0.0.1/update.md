# U0.0.1

## [NEW] Initial Public Release of `azu-workflows`

First baseline release of the shared reusable GitHub Actions workflows, universal version & changelog engine, Discord embed studio, and unified local tools hub.

### Reusable GitHub Actions Workflows
- **`reusable-log-release.yml`**: Discovers the latest public `logs/**/detail.json` entry (supporting 3- and 4-segment versions such as `U1.0.1.1`, skipping `hidden: true` and `no_track: true` drafts) and creates the Git tag and GitHub Release with exponential-backoff retries.
- **`reusable-discord-release.yml`**: Publishes styled Discord Release Embeds with status color mapping, pre-release styling (`prerelease_color`, `skip_prerelease`, `suppress_mention_on_prerelease`), role mentions, clean version-free PyPI links, and generic author resolution (`author_mode`: `actor` / `owner` / `custom` / `release`).
- **`reusable-pages-deploy.yml`**: Concurrency-safe static site build, verification, caching, and GitHub Pages deployment workflow.
- **`reusable-pypi-publish.yml`**: Python package testing, log-to-`__version__` sync, distribution verification, and PyPI Trusted Publishing (OIDC).

### Unified Local Tools Hub & Shared Base
- **Project Hub (`azu_hub.bat`)**: Single-row navigation hub with `Ctrl+K` categorized Quick Jump palette, full keyboard navigation, automatic idle/tab-close shutdown, and live `en` / `zh-Hant` i18n switching (including bilingual `/api/guide?lang=` guides).
- **Workflow Setup Wizard (`init_workflow.bat`)**: Visual generator, diff-preview confirmation, backup & rollback, one-click tracked repo sync, Undo/Redo history, and dynamic `git remote` / local actor detection.
- **Discord Embed Studio (`embed_studio.bat`)**: Live resizable Discord Embed preview, pre-release & default `author_mode` controls, and diff-gated config saving.
- **Version & Log Studio (`azu_version_log.bat`)**: 4-tab workspace (`Logs`, `Tracking`, `Embed Style`, `Workflow Setup`) with single-pass `git log` dynamic versioning, custom `detail.json` `version` override, `hidden` draft warning, auto-hiding Discord preview when Discord release is not configured, and dynamic bridge auto-detection (`../azu-workflows`).
- **EXIF Inspector, Tool Scaffolder & i18n Studio**: Local image EXIF inspection/stripping with folder browser & path filter, `_azu_base` scaffolder, and multi-language translation manager.

### Packaging & Verification
- **External Release Bundle (`scripts/build_release_bundle.py`)**: Automatically attaches a clean `azu-workflows-local-tools-<tag>.zip` asset to each GitHub Release containing external local tools and bilingual guides while excluding internal tests and maintainer-only utilities.
- **Automated CI & Tests**: Self-hosted `ci.yml`, `release.yml`, and **95 unit tests** (`python -m tests.run_tests`).
