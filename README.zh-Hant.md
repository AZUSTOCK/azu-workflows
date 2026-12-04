# azu-workflows

> 語言：[English](README.md) | **繁體中文**

提供 `AZUSTOCK` 與外部 GitHub 專案共用的可重用 GitHub Actions Workflows、通用日誌發版與版本追蹤引擎，以及零外部依賴的本機 GUI 工具中心（Project Hub）。

![Discord Release 預覽](docs/discord-release-preview.svg)

## 核心特色

- **日誌驅動自動發版**：自動掃描 `logs/**/detail.json` 最新公開版本（支援三段／四段版號如 `U1.0.1.1`），略過草稿（`hidden: true`／`no_track: true`）並建立帶重試機制的 GitHub Release。
- **Discord Release Embed 推播**：支援狀態配色、Pre-release 專屬樣式（`prerelease_color`、`skip_prerelease`、`suppress_mention_on_prerelease`）、身分組提及與通用作者來源（`author_mode`: `actor` / `owner` / `custom` / `release`）。
- **GitHub Pages 與 PyPI 自動化**：防並行衝突的靜態網站部署，以及支援日誌版號同步與套件結構檢查的 PyPI Trusted Publishing（OIDC）。
- **統一本機 GUI 工具中心（Python 3.9+ 標準函式庫）**：單一視窗整合所有本機工具，支援即時英文／繁體中文切換、儲存前差異比對、自動備份與關閉分頁自動停止。

## 可重用 Workflows

| Workflow | 用途 |
| :--- | :--- |
| `.github/workflows/reusable-log-release.yml` | 解析 `logs/` 最新公開版本並建立 GitHub Release 與 Git Tag。 |
| `.github/workflows/reusable-discord-release.yml` | 格式化並發送 Discord Release Embed，支援單一專案覆寫與 `author_mode`。 |
| `.github/workflows/reusable-pages-deploy.yml` | 靜態網站建置、驗證、快取與 GitHub Pages 部署。 |
| `.github/workflows/reusable-pypi-publish.yml` | 執行測試、同步 `__version__`、打包驗證並銜接 PyPI OIDC 發佈。 |

## 快速開始（GitHub Actions）

在你的專案建立 `.github/workflows/release.yml`（或直接用 `init_workflow.bat` 視覺化產生）：

```yaml
name: Release & Discord Notify

on:
  push:
    branches: [main]
    paths: ["logs/**"]
  workflow_dispatch:

permissions:
  contents: write

jobs:
  log-release:
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-log-release.yml@U0.0.1
    with:
      logs_dir: "logs"
      tag_prefix: "v"

  discord-notify:
    needs: [log-release]
    if: needs.log-release.outputs.created == 'true'
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-discord-release.yml@U0.0.1
    with:
      tag: ${{ needs.log-release.outputs.tag }}
      author_mode: "actor" # actor | owner | custom | release
      site_url: "https://example.com"
      send: true
    secrets:
      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}
```

更多範例請參考 [`examples/`](examples/)。

## Release 附件區分

每次發版提供三種取用方式：
- **純用 GitHub Actions（免下載）**：直接於專案 workflow 引用 `uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-*.yml@<tag>`。
- **外部本機工具包（`azu-workflows-local-tools-<tag>.zip`）**：乾淨封裝 Hub、安裝精靈、Embed Studio、版本日誌工作台、EXIF 工具與雙語指南（自動排除內部測試與維護專用工具）。
- **完整原始碼（`Source code (zip)`）**：包含單元測試（`tests/`）與維護工具的完整儲存庫。

## 本機工具中心（Hub）

需求 **Python 3.9+**（核心零外部依賴）。雙擊 `azu_hub.bat` 或執行：

```bash
python -m tools.project_hub
```

| 工具 | 啟動檔 | 說明 |
| :--- | :--- | :--- |
| **Workflow 安裝精靈** | `init_workflow.bat` | 視覺化產生、差異預覽、寫入與一鍵同步各專案 `.github/workflows/*.yml`，附即時 YAML 與 Discord 預覽。 |
| **Discord Embed Studio** | `embed_studio.bat` | 編輯共用 `scripts/discord_embed_config.json`（狀態色票、版面文字、Pre-release 規則、預設 `author_mode`）。 |
| **版本＆發版日誌工作台** | `azu_version_log.bat` | 4 分頁整合工作台（發版日誌、版本追蹤、Embed 樣式、Workflow 設定），含即時 Markdown 目錄、Discord 預覽與隱藏草稿提醒。 |
| **圖片 EXIF 檢查工具** | 由 Hub 開啟 | 選擇本機資料夾掃描、依路徑／檔名篩選，並一鍵清除圖片 EXIF 資訊。 |
| **文字編碼與損毀檢查工具** | 由 Hub / CLI 開啟 | 掃描文字／Markdown／JSON 的 NUL 位元組、UTF-16 混碼、U+FFFD 亂碼、BOM 與未閉合程式碼區塊，支援備份後安全修復。 |

快捷鍵與進階操作請見 [本機工具使用指南（繁體中文）](tools/GUIDE.zh-Hant.md) | [Local Tools Guide (EN)](tools/GUIDE.md)。

## 執行測試

```bash
python -m tests.run_tests
```

## 授權條款

本專案採 [MIT License](LICENSE) 授權。
