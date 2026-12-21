# 在 AzuWorkflows 專案本身套用三大工作流指南

本文件說明如何在 `AZUSTOCK/azu-workflows` 自身啟用與操作 **Release + Discord 推播**、**版本監測（Version & Log Studio）** 與 **工具模板建置（Tool Scaffolder）**。

## 1. Release 自動發版與 Discord 推播

AzuWorkflows 本身已內建 `.github/workflows/release.yml`，會以本機相對路徑串接自家的 `reusable-log-release.yml` 與 `reusable-discord-release.yml`（含 `concurrency` 防併發、`draft` 草稿不誤推播與 3 次 API 重試）。

### 初次設定（只需做一次）
1. 前往 GitHub Repo 的 **Settings → Actions → General → Workflow permissions**，選擇 **Read and write permissions** 並儲存。
2. 前往 **Settings → Secrets and variables → Actions**，新增 Repository Secret：
   - Name：`DISCORD_WEBHOOK`
   - Value：你的 Discord 頻道 Webhook URL。
3. **注意**：請勿再使用 Workflow 安裝精靈為 AzuWorkflows 另建 `discord-release.yml`，否則推版時會觸發兩次 Discord 通知。

### 日常發版步驟
1. 雙擊 `azu_hub.bat` 開啟工具中心，進入 **[3] 版本＆發版日誌工作台**。
2. 在左上角專案選單選取 `azu-workflows`。
3. 新增下一版日誌（例如 `v0.0.3`），可點「從 Git Commits 產生草稿」，撰寫 `update.md` 與 `detail.json` 後按 `Ctrl+S` 檢視前後差異並儲存。
4. 執行「發版前檢查」與 **[5] 執行全部單元測試** 確認全數通過。
5. 將 `logs/v0.0/v0.0.3/` 推送到 `main` 分支：
   - GitHub Actions 會自動讀取最新日誌、建立 `v0.0.3` GitHub Release，並緊接著發送 Discord Embed 推播。
   - 若要手動測試推播或發草稿，可至 GitHub Actions → **Release & Discord Notify** → **Run workflow**（勾選 `draft` 時會自動略過 Discord 推播）。

## 2. 版本監測（Version & Log Studio）

本專案的版本追蹤設定位於 `config/projects/`，並遵守以下統一版本狀態機規則：

| 情境 | 顯示版本 | 說明 |
| :--- | :--- | :--- |
| 尚無 Git Tag 且檔案已修改 | `0.0.0-dev` | 尚未建立任何發版紀錄 |
| 已發版（例如 `U1.2.0` / `v0.0.2`）且未改檔 | `U1.2.0` | 與最新 Tag 對應 commit 一致 |
| 已發版後修改被追蹤檔案（尚未建新 log） | `U1.2.0-dev` | 標示目前處於開發中 |
| 在 `logs/` 新增新版號（例如 `U1.3.0`） | `U1.3.0` | 立即以新 log 版號作為目標版本 |
| 將 `logs/` 新版號改名（例如改為 `U1.2.1`） | `U1.2.1` | 儲存／改名後自動清快取並即時更新 |

### 在 AzuWorkflows 內操作方式
- 開啟 **[3] 版本＆發版日誌工作台**（或雙擊 `azu_version_log.bat`），選取 `azu-workflows`。
- 在左側「版本追蹤項目」管理各工具路徑（可設定 `exclude_paths` 排除測試或文件）。
- 編輯日誌時支援「編輯器 ↔ 右側預覽雙向跳轉」與右上角懸浮目錄（TOC），按 `Ctrl+S` 會先彈出 `update.md` 與 `detail.json` 前後差異比對框再寫入。

## 3. 工具模板建置（Tool Scaffolder）

- **AzuWorkflows 本身是共用底座的唯一來源**：`tools/` 目錄直接維護 `tool_runtime.py`、`base_ui.css`、`shared_ui.js`、`shared_ui_widgets.js`、`shared_ui_layout.js`、`shared_ui_modals.js`、`diff_ui.js`、`svgs.json`，因此**本專案內不需要建立 `tools/_azu_base/`**。
- **管理外部追蹤專案（如 `git_page`、`azucout`、`azubar`）**：
  1. 開啟 **[4] 工具模板建置器**（或雙擊 `tool_scaffolder.bat`）。
  2. 點頂部「檢查全部專案底座」，可一鍵預覽差異並批次導入／更新各專案的 `tools/_azu_base/`（自動寫入 `manifest.json` 並備份舊檔至 `.azu-backups/`）。
  3. 左欄管理目標專案既有工具（支援快篩、試跑、補建 `.bat` 差異預覽、暫存加入／取消追蹤後按 `Ctrl+S` 一次套用）；右欄可自動分配不衝突 Port 建立新工具骨架。

> 補充：`azu-workflows` 已內建 `tools/.azu_versions.json`（追蹤 7 個核心模組，採 `U` 前綴與 `logs/U0.0/U0.0.1/` 結構），開啟「版本＆發版日誌工作台」即可直接使用。
