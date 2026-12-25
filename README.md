# azu-workflows

<!-- azu:badges:start -->
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Release](https://img.shields.io/github/v/release/AZUSTOCK/azu-workflows?include_prereleases)](https://github.com/AZUSTOCK/azu-workflows/releases) [![Actions](https://img.shields.io/github/actions/workflow/status/AZUSTOCK/azu-workflows/ci.yml)](https://github.com/AZUSTOCK/azu-workflows/actions)
<!-- azu:badges:end -->

## 特色亮點

- 輕量零相依核心設計
- 完整單元測試與自動化檢查

## 安裝與快速開始

```bash
git clone https://github.com/AZUSTOCK/azu-workflows.git
cd azu-workflows
```

## 目錄結構

<!-- azu:tree:start -->
```text
azu-workflows/
├── .github/
│   └── workflows/
├── config/
│   └── projects/
├── docs/
│   └── discord-release-preview.svg
├── examples/
│   ├── azustock.github.io/
│   ├── log-release/
│   ├── pages-site/
│   ├── python-ci/
│   └── python-package/
├── logs/
│   ├── _template/
│   ├── U0.0/
│   └── U0.1/
├── scripts/
│   ├── version_log_studio/
│   ├── build_changelog.py
│   ├── build_release_bundle.py
│   ├── clean_pycache.py
│   ├── discord_embed_config.json
│   ├── discord_notify_event.py
│   ├── discord_release.py
│   ├── local_ci_check.py
│   ├── log_release.py
│   ├── log_utils.py
│   ├── notify_dispatch.py
│   ├── site_health_check.py
│   ├── sync_version_from_logs.py
│   ├── update_major_tag.py
│   ├── verify_distributions.py
│   └── wiki_sync.py
├── tests/
│   ├── run_tests.py
│   ├── test_clean_pycache.py
│   ├── test_discord_enhancements.py
│   ├── test_git_enhancements.py
│   ├── test_hub_enhancements.py
│   ├── test_i18n.py
│   ├── test_link_checker.py
│   ├── test_new_tools.py
│   ├── test_repo_docs_studio.py
│   ├── test_repo_guard.py
│   ├── test_scoped_changelog.py
└── …
```
<!-- azu:tree:end -->

## 開發與測試

```bash
# Run project checks here
```

## 授權條款

<!-- azu:license:start -->
本專案採用 [MIT](LICENSE) 授權條款釋出（© AZUSTOCK）。
<!-- azu:license:end -->
