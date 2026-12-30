# <img src="https://raw.githubusercontent.com/AZUSTOCK/azu-workflows/main/assets/favicon.svg" width="28" height="28" align="absmiddle" alt="AzuWorkflows Logo" /> AzuWorkflows

> 語言：[English](README.md) | **繁體中文** | [日本語](README.ja.md)

提供 `AZUSTOCK` 與外部 GitHub 專案共用的可重用 GitHub Actions Workflows、通用日誌發版與版本追蹤引擎，以及零外部依賴的本機 GUI 工具中心（Project Hub）。

![Discord Release 預覽](docs/discord-release-preview.svg)

## 選擇你的導入方式（兩條獨立路徑）

AzuWorkflows 可依需求**分開導入**，不需要一次全部採用：

1. **純用 GitHub Actions 工作流（免下載）**：直接在你的專案引用 `.github/workflows/reusable-*.yml@U0.2.0`，完全不需要 clone 或安裝本機 GUI 工具。若專案原本採用標準 SemVer（`v1.2.3`）與 Keep a Changelog 格式的 `CHANGELOG.md`，可用一行指令無痛匯入既有版本紀錄：
   ```bash
   azu changelog CHANGELOG.md --prefix v --dry-run
   azu changelog CHANGELOG.md --prefix v
   # 原始碼環境：python scripts/import_changelog.py CHANGELOG.md --prefix v
   ```
2. **純用本機 GUI 工具中心（透過 PyPI 安裝，免 clone、免設定 CI/CD）**：用 `pipx` 或 `uv` 全域安裝後，進到任意本機專案直接執行 `azu` 即可啟動 Git、文件、SEO、圖片與安全檢查工具：
   ```bash
   pipx install azu-workflows            # 或：uv tool install azu-workflows / pip install azu-workflows
   pip install "azu-workflows[media]"    # 選配：安裝 Pillow 以啟用 WebP 批次轉檔與 EXIF 清除
   cd /path/to/your-repo
   azu                                   # 啟動本機 Project Hub（自動鎖定最近的 .git 根目錄）
   azu --root /path/to/repo --no-open    # 鎖定指定專案目錄且不自動開啟瀏覽器
   azu init                              # 啟動 GitHub Actions Workflow 設定精靈
   azu git --check --json                # 執行非互動 Git Workbench 狀態檢查
   # 免安裝直接試用：uvx azu-workflows
   ```

### CLI 指令速查

安裝 `azu-workflows` 後，`azu`、`azu-workflows` 與 `python -m azu_workflows` 皆對應同一個統一 CLI：

| 指令 | 用途 | 常用參數與範例 |
| :--- | :--- | :--- |
| `azu` / `azu hub` | 啟動當前專案的本機 Universal Project Hub（自動鎖定最近的 `.git` 根目錄）。 | `--root <dir>`、`--port <port>`、`--no-open` |
| `azu init` | 啟動 GitHub Actions Workflow 設定精靈（支援 GUI 與非互動 CLI 模式）。 | `--target <dir> --workflows python_ci,pypi --package-name my_pkg --overwrite`、`--open <tool>` |
| `azu git` | 啟動 Git Workbench，或執行非互動狀態檢查。 | `azu git --check --json`、`--root <dir>`、`--port <port>`、`--no-open` |
| `azu docs` | 啟動 Repo Docs Studio（README 與 LICENSE 產生／檢查）。 | `--root <dir>`、`--host 127.0.0.1`、`--port <port>`、`--no-open` |
| `azu changelog <file>` | 將既有 Keep a Changelog 格式的 `CHANGELOG.md` 匯入至 `logs/`。 | `--logs-dir logs`、`--prefix v`、`--layout {nested,flat}`、`--dry-run`、`--overwrite`、`--include-unreleased` |
| `azu tool <add\|list\|remove>` | 在 `.azuworkflows/hub_config.json` 註冊、列出或移除專案自有工具與 CLI 任務。 | `azu tool add my_tool tools/my_tool.py`、`--task --cmd "..."`、`--force`、`--dry-run`、`--json` |
| `azu paths [--json]` | 顯示套件路徑、`AZU_HOME` 使用者資料目錄、備份與工作根目錄。 | `azu paths --json` |
| `azu help [command]` / `--help` | 顯示總說明或查詢特定子指令參數。 | `azu help init`、`azu git --help` |
| `azu --version`（`-V`） | 顯示目前安裝的 `azu-workflows` 版本號。 | `azu -V` |

- **其他具 CLI 的工具（PyPI 安裝環境）**：下表標註為 `Hub / CLI` 的工具（如 `repo_guard`、`text_inspector`、`link_checker`、`seo_inspector`、`seo_studio`、`svg_auditor`、`dep_auditor`、`webp_converter`、`shared_lib`、`release_bundle`、`launcher_builder`）皆可透過 `python -m azu_workflows.tools.<模組> --help` 執行（例如 `python -m azu_workflows.tools.repo_guard .` 或 `python -m azu_workflows.tools.text_inspector . --fix`）。
- **環境變數與資料目錄（`AZU_HOME`）**：透過 PyPI 安裝時，專案清單、備份與快取預設存於 `%LOCALAPPDATA%\azu-workflows`（Windows）、`~/Library/Application Support/azu-workflows`（macOS）或 `~/.local/share/azu-workflows`（Linux），不寫入唯讀 `site-packages`；可設定 `AZU_HOME`（或 `AZU_WORKFLOWS_HOME`）覆寫路徑，並以 `azu paths` 檢視目前生效目錄。

## 核心特色

- **日誌驅動自動發版**：自動掃描 `logs/**/detail.json` 最新公開版本（支援三段／四段版號如 `U1.0.1.1`），略過草稿（`hidden: true`／`no_track: true`）並建立帶重試機制的 GitHub Release。
- **Discord Release Embed 推播**：支援狀態配色、Pre-release 專屬樣式（`prerelease_color`、`skip_prerelease`、`suppress_mention_on_prerelease`）、身分組提及與通用作者來源（`author_mode`: `actor` / `owner` / `custom` / `release`）。
- **GitHub Pages 與 PyPI 自動化**：防並行衝突的靜態網站部署，以及支援日誌版號同步與套件結構檢查的 PyPI Trusted Publishing（OIDC）。
- **統一本機 GUI 工具中心（Python 3.10+ 標準函式庫）**：單一視窗整合所有本機工具，支援即時英文／繁體中文／日文切換、儲存前差異比對、自動備份與關閉分頁自動停止。

## 系統架構速覽

| 層級 | 核心元件 | 職責 |
| :--- | :--- | :--- |
| **CI/CD 與發版管線** | 12 支 GitHub Actions（`reusable-*.yml`）、`scripts/` | 日誌驅動發版、`CHANGELOG.md` 自動同步、OIDC PyPI、Pages、Wiki 與 Discord |
| **Python 核心與 CLI** | `azu_workflows/`、`tools/cli.py`、`tools/paths.py` | 零外部相依 Python 3.10+ CLI、命名空間隔離與 `AZU_HOME` 資料解耦 |
| **本機工具群** | 21 項 localhost 工具（`hub_server.py`、`git_workbench`、`init_workflow`、`seo_studio`…） | 視覺化 Git／PR 操作、三向範本合併、SEO／EXIF／安全／連結／SVG 稽核 |
| **共用 UI 設計系統** | `shared_ui*.js`、`diff_ui.js`、`base_ui.css` | 原生 Vanilla JS Top-layer Portal、可搜尋 `.azu-picker`、Diff UI 與三語系即時切換 |

完整模組邊界、資料流與設計取捨請見 [`docs/ARCHITECTURE.md`](https://github.com/AZUSTOCK/azu-workflows/blob/main/docs/ARCHITECTURE.md)。

## 可重用 Workflows

| Workflow | 用途 |
| :--- | :--- |
| `.github/workflows/reusable-log-release.yml` | 解析 `logs/` 最新公開版本並建立 GitHub Release 與 Git Tag。 |
| `.github/workflows/reusable-discord-release.yml` | 格式化並發送 Discord Release Embed，支援單一專案覆寫與 `author_mode`。 |
| `.github/workflows/reusable-pages-deploy.yml` | 靜態網站建置、驗證、快取與 GitHub Pages 部署。 |
| `.github/workflows/reusable-pypi-publish.yml` | 執行測試、同步 `__version__`、打包驗證並銜接 PyPI OIDC 發佈。 |
| `.github/workflows/reusable-python-ci.yml` | 執行 Python 語法檢查、文字編碼門檻、repo guard 與單元測試。 |
| `.github/workflows/reusable-node-ci.yml` | 執行 Node.js 相依安裝、建置／語法檢查與自動化測試。 |
| `.github/workflows/reusable-link-check.yml` | 掃描 Markdown、JSON 與 HTML 外部連結並驗證即時 HTTP 狀態。 |
| `.github/workflows/reusable-wiki-sync.yml` | 將 `docs/` 與 `README.md` 自動同步至 GitHub Wiki（`.wiki.git`），自動產生 `_Sidebar.md` 並改寫相對圖片連結。 |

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
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-log-release.yml@U0.2.0
    with:
      logs_dir: "logs"
      tag_prefix: "v"

  discord-notify:
    needs: [log-release]
    if: needs.log-release.outputs.created == 'true'
    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-discord-release.yml@U0.2.0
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

每次發版提供四種取用方式：
- **純用 GitHub Actions（免下載）**：直接於專案 workflow 引用 `uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-*.yml@<tag>`（或浮動主版號 `@U0`）。
- **Windows 免安裝可攜包（`azu-workflows-hub-win64-portable-<tag>.zip`）**：內嵌 Python 3.12（`runtime/python/`）與完整本機工具中心，解壓後直接雙擊 `azu_hub.bat` 即可使用，無需預先安裝系統 Python。
- **外部本機工具包（`azu-workflows-local-tools-<tag>.zip`）**：含版本頂層資料夾與預先過濾重編的 Hub 設定，封裝安裝精靈、Embed Studio、版本日誌工作台、EXIF／文字檢查、儲存庫安全與原圖檢查、圖片裁切與 WebP 轉檔工具及雙語指南（自動排除內部測試與維護專用工具）。
- **發版原始碼（`Source code (zip)`）**：依 `.gitattributes` `export-ignore` 精簡匯出（Hub 啟動時會自動隱藏未納入的維護卡片）。若需含 `tests/` 與維護工具的完整儲存庫，請改用 `git clone`。

## 本機工具中心（Hub）

需求 **Python 3.10+**（或直接使用內嵌 Python 的 Windows 免安裝可攜包；核心零外部依賴，選用套件見 `requirements-optional.txt`）。雙擊 `azu_hub.bat`（Windows）／執行 `./azu_hub.sh`（macOS／Linux）——Git 複製版內建背景版本檢查與 Hub 一鍵 `git pull` 自我更新——或直接執行：

```bash
python tools/init_workflow.py
# 或透過標準套件安裝統一 CLI 入口（支援 pip / pipx）：
pip install -e . && azu init
```

若要針對單一外部專案開啟 Project Hub，請執行 `azu --root <專案目錄>`（或 `python -m azu_workflows.tools.project_hub --root <專案目錄>`；原始碼環境可用 `python -m tools.project_hub --root <專案目錄>`）。

| 工具 | 啟動檔 | 說明 |
| :--- | :--- | :--- |
| **Workflow 安裝精靈** | `init_workflow.bat` / `.sh` | 視覺化產生、差異預覽、寫入與一鍵同步各專案 `.github/workflows/*.yml`，附即時 YAML／Discord 預覽、**4 步驟 PyPI 套件發佈精靈（OIDC）**與 **三方基準同步（3-Way Baseline Sync）**（`# azu:custom-start` 客製保護區塊、`# azu-workflows: ignore`、釘選與基準更新）。 |
| **Discord Embed Studio** | `embed_studio.bat` / `.sh` | 編輯共用 `scripts/discord_embed_config.json`（狀態色票、版面文字、Pre-release 規則、預設 `author_mode`）。 |
| **版本＆發版日誌工作台** | `azu_version_log.bat` / `.sh` | 4 分頁整合工作台（發版日誌、版本追蹤、Embed 樣式、Workflow 設定），含即時 Markdown 目錄、Discord 預覽與隱藏草稿提醒。 |
| **Git 工作台** | 由 Hub / CLI 開啟 | 整合日常 Git 與 GitHub CLI（`gh`）操作：三模式變更檢視與單段還原、一鍵全部暫存並提交／Pull、4 步驟快速 PR 與合併精靈（即時 CI 輪詢）、雙向分支合併與分支樹、Tag 雲端同步、`.gitignore`/`.gitattributes` 雙向規則管理、備份還原與底部互動終端機。 |
| **圖片 EXIF 檢查工具** | 由 Hub 開啟 | 選擇本機資料夾掃描、依路徑／檔名篩選、批次署名作者與版權（自動略過第三方版權）、安全清除 EXIF，並支援中繼資料備份還原。 |
| **文字編碼與損毀檢查工具** | 由 Hub / CLI 開啟 | 掃描文字／Markdown／JSON 的 NUL 位元組、UTF-16 混碼、U+FFFD 亂碼、BOM 與未閉合程式碼區塊，支援備份後安全修復。 |
| **圖片裁切與尺寸工具** | 由 Hub 開啟 | 純離線瀏覽器端圖片裁切、等比縮放與 PNG／JPG／WebP 匯出、參數 JSON 匯入匯出，並內建 **Favicon / App Icon 一鍵打包模式**（`?tab=favicon` → `favicon.ico`、`favicon.svg`、`apple-touch-icon.png`、PWA 圖示、`site.webmanifest`、HTML `<head>` 片段與 ZIP）。 |
| **媒體管線工具（Media Pipeline）** | 由 Hub 開啟 | 串聯 EXIF 檢查／署名、WebP 批次轉檔與圖片最佳化流程，支援預設方案與整批掃描處理。 |
| **WebP 批次轉檔工具** | 由 Hub 開啟 | 多核心批次將 PNG／JPG／JPEG 轉為 WebP，支援 `_ori` 原圖保護、版權 EXIF 與覆寫前自動備份。 |
| **儲存庫安全與原圖檢查工具** | 由 Hub / CLI 開啟 | 掃描誤追蹤備份、`.env`／金鑰、疑似密鑰與大檔，並支援自訂多筆禁用檔名／原圖規則（如 `*_ori.*`、`*_raw.*`、`*.psd`）。 |
| **共用函式庫（Shared Library）** | 由 Hub / CLI 開啟 | 瀏覽跨專案通用 Python／JS 函式模組，支援單檔／ZIP 下載、動態橋接（`azu_bridge.py`）、`path_map` 落地與跨專案差異更新。 |
| **工具模板建置器（Tool Scaffolder）** | 由 Hub 開啟 | 在任意專案建立共用基礎執行環境（`tools/_azu_base/`）與輕量自訂工具骨架，附自動版本追蹤。 |
| **多語系對照工具（i18n Studio）** | 由 Hub 開啟 | 檢視與編輯全工具翻譯對照表與正規規則、即時測試轉換並掃描未翻譯介面字串。 |
| **SVG 圖示工作台** | 由 Hub / CLI 開啟 | 視覺化瀏覽 `svgs.json` 圖示、追蹤全專案引用、清理未使用 Key，並以 `currentColor` 最佳化 SVG。 |
| **Meta / OG 與 SEO／PWA 檢查工具** | 由 Hub / CLI 開啟 | 稽核靜態網頁 OG／Twitter／Canonical 標籤、PWA Manifest 與 Service Worker 快取、`robots.txt` AI 防護與 `sitemap.xml`。 |
| **SEO 與 Sitemap 工作台** | 由 Hub / CLI 開啟 | 雙模式管理 `sitemap.xml`、`robots.txt`、AI 爬蟲封鎖、媒體索引策略與可配置安全鎖定規則（含 Hub 雙層欄位選單、即時 Diff 與備份還原）。 |
| **Workflow 與相依套件稽核工具** | 由 Hub / CLI 開啟 | 稽核 `.github/workflows` Actions（含 Reusable Workflows）與 Python／Node 相依套件並支援一鍵主版本升級。 |
| **外部連結檢查工具** | 由 Hub / CLI 開啟 | 掃描 Markdown、JSON 與 HTML 外部連結並執行即時 HTTP 狀態檢查，支援單筆重試與報告匯出。 |
| **Windows 啟動器與 PWA 橋接工具** | 由 Hub / CLI 開啟 | 透過 Windows `csc.exe` 編譯無黑窗原生 `.exe` 啟動器、註冊白名單 `azu://` 協議供 PWA 喚起工具，並批次解除下載驗證。 |
| **發版壓縮包工作台** | 由 Hub / CLI 開啟 | 預覽 `.release_bundle.json` 收錄檔案與體積分布、以真實 `git archive`（`zip`／`tar.gz`）實測 `.gitattributes` `export-ignore` 打包內容、切換完整／精簡預設、建立 ZIP＋合併 `SHA256SUMS.txt` 與 GitHub Draft Release（`gh` CLI）。 |
| **儲存庫文件工作台（Repo Docs Studio）** | 由 Hub / CLI 開啟 | 視覺化／原始碼雙模式生成多語系 `README` 與 SPDX `LICENSE`，支援非破壞性標記區塊更新、儲存前差異比對與自動備份還原。 |

> Hub 另內建 **追蹤專案與 5 項就緒檢查**（`.git`、`.gitignore`、`.github/workflows/`、`README.md`、`LICENSE` 與直達子分頁導引）、互動式 **情境引導精靈與工具速查**（支援 `Ctrl+K` 指令面板、全站可拖拉調整寬高並記憶尺寸與視窗夾限、設定匯出／匯入）、跟隨右上角專案切換的 **建置與驗證指令** 與 **視覺化單元測試面板**（各專案獨立隔離執行狀態、即時進度串流、Master-Detail 雙欄檢視、KPI 篩選與單項／單模組重跑）、共用 **滿版工作台展開**（測試面板、指令輸出主控台與 GitHub Actions CI 面板，支援 `Esc` 退出）、GitHub Actions 一鍵「重跑失敗」（`gh` CLI），以及備份管理中心「本地備份還原」與「清理 30 天前舊備份」。

快捷鍵與進階操作請見 [本機工具使用指南（繁體中文）](tools/GUIDE.zh-Hant.md) | [Local Tools Guide (EN)](tools/GUIDE.md)。

## 執行測試

```bash
python -m tests.run_tests
```

## 隱私權與存取權聲明

- **純本機工具與零遙測**：所有本機 Studio 與 Hub 伺服器預設僅綁定 `127.0.0.1`，並對 `POST` 請求檢查 `Host`／`Origin`／`Sec-Fetch-Site` 以阻擋跨站請求，絕不收集或上傳任何遙測資料。
- **本機狀態與備份隔離**：含本機目錄路徑的 `tools/.managed_repos.json` 與寫入前安全備份（`.azu-backups/`、`tools/.backups/`）均已透過 `.gitignore` 排除，不會進入 Git 版本追蹤；Embed Studio 的本機測試 Webhook URL 僅暫存於瀏覽器 `sessionStorage`（關閉分頁即清除），且不會隨偏好匯出外流。
- **最小權限 CI/CD 與 Secret 原則**：GitHub Actions 預設僅授予 `contents: read` 並關閉 `persist-credentials`，僅在實際建立 Release 或部署 Pages 的 Job 才開啟 `contents: write`、`pages: write` 或 `id-token: write`；選用的 `MAIN_PAGE_DISPATCH_TOKEN` 建議使用 Fine-grained PAT，並僅限縮於目標倉庫的 `Contents: Read and write` 權限。
- **選配 GitHub CLI（`gh`）授權登入**：透過本機 Hub 精靈登入 GitHub 時，係直接呼叫官方 `gh auth login --web` 瀏覽器 OAuth 裝置授權流程，憑證由官方 `gh` CLI 存於作業系統憑證管理員（Windows Credential Manager／macOS Keychain）；AzuWorkflows 絕不讀取、儲存或傳輸你的 GitHub 密碼與 Token，僅於你主動點選功能時透過 `gh` 查詢或執行，隨時可執行 `gh auth logout` 撤銷。

## 授權條款

本專案採 [MIT License](LICENSE) 授權。

### 第三方開源致謝

- **[CodeMirror 6](https://codemirror.net/) 與 [Lezer](https://lezer.codemirror.net/)**（MIT License，Copyright (C) Marijn Haverbeke and contributors）— 以離線單檔打包於 `scripts/version_log_studio/assets/cm6_md_editor.min.js`，提供 Markdown 語法高亮與軟換行懸掛縮排。
- **[Pillow](https://python-pillow.org/)**（MIT-CMU License）— 選配 Python 影像處理套件，用於 WebP 批次轉檔與 EXIF 清除（見 `requirements-optional.txt`）。
- **[packaging](https://packaging.pypa.io/)**（Apache-2.0 / BSD-2-Clause License）— 選配 Python PEP 440 版本號比對工具。
