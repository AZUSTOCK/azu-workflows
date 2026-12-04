# azu-workflows 本機工具使用指南

> 語言：[English](GUIDE.md) | **繁體中文**

本指南說明 **本機工具中心（Project Hub）**、**Workflow 安裝精靈**、**Discord Embed Studio**、**版本＆發版日誌工作台** 、**圖片 EXIF 檢查工具** 與 **文字編碼與損毀檢查工具** 的操作方式與最新功能。

## 1. 啟動、自動停止與語系切換

- **推薦入口**：雙擊 `azu_hub.bat`（或執行 `python -m tools.project_hub`）即可在單一視窗內切換全部工具；右上角「選單 ▾ → Language」可即時切換英文／繁體中文（指南視窗也會自動跟著切換）。
- **獨立啟動器**：`init_workflow.bat`、`embed_studio.bat`、`azu_version_log.bat` 可直接開啟對應工具。
- **自動停止**：關閉瀏覽器分頁或在終端機按 `Ctrl+C` 即可自動結束背景伺服器；切換分頁或按 `F5` 重整不會中斷服務。

## 2. Hub 鍵盤快捷鍵

| 快捷鍵 | 功能 |
| :--- | :--- |
| `1`–`9` / `0` | 選取卡片（按 `Enter` 啟動／執行、`Shift+Enter` 停止） |
| `Ctrl+K` 或 `/` | 開啟分類快速跳轉面板（依工具／指令／指南分組，`Esc` 收合） |
| `↑` `↓` `←` `→` | 在頂部導覽列、分頁列與卡片格間移動焦點 |
| `Shift+Esc` | 從工具內嵌畫面將焦點切回 Hub |

## 3. 主要工具功能速查

### Workflow 安裝精靈（`init_workflow.bat`）
- 選擇本機專案資料夾後會自動偵測既有 `.github/workflows/*.yml`。
- 可一鍵設定 `reusable-log-release`、`reusable-discord-release`、`reusable-pages-deploy` 與 `reusable-pypi-publish`。
- 支援單一 repo 獨立設定 Discord 連結欄位與 **作者來源覆寫**（`author_mode`：跟隨共用預設／`actor` 推送者／`owner` 組織擁有者／`custom` 自訂／`release` 原作者，含 `author_name`、`author_url`、`author_icon_url`）。
- 右側提供可收合、可拖曳調整寬度的 YAML 與即時 Discord Embed 預覽。

### Discord Embed Studio（`embed_studio.bat`）
- 視覺化編輯共用的 `scripts/discord_embed_config.json`（狀態標籤配色、版面文字、提及規則）。
- 支援 **Pre-release 專屬樣式**（`prerelease_title_suffix`、`prerelease_color`、`prerelease_footer_template`、`suppress_mention_on_prerelease`、`skip_prerelease`）與 **全庫預設 `author_mode`**。
- 儲存前均會顯示差異比對確認框並自動備份。

### 版本＆發版日誌工作台（`azu_version_log.bat`）
- 整合 4 個頂部分頁：**發版日誌**、**版本追蹤**、**Embed 樣式**、**Workflow 設定**（自動鎖定目前專案）。
- 支援編輯 `detail.json`（`status`、`date`、對外版號 `version` 覆寫、隱藏草稿 `hidden`、`description`、`discord_description` 與自訂擴充鍵值）與 `update.md`，右側同步呈現可收合的 Discord 預覽與即時 Markdown 預覽。
- 勾選 `hidden: true`（或 `no_track: true`）時會顯示提醒橫幅，明確標示正式發版時將略過 GitHub Release 與 Discord 推播。
- 完整支援三段與四段版號（如 `U1.0.1` → `U1.0.1.1`）；跨專案整合時若目標專案已使用動態橋接（`tools/common/version_bridge.py`），會自動偵測並不提示重複安裝 `_azu_base/`。

### 圖片 EXIF 檢查工具
- 支援本機選擇資料夾掃描、依路徑與檔名即時篩選，以及一鍵清除圖片 EXIF 資訊。

### 文字編碼與損毀檢查工具
- 可透過 Hub 分頁 `[7]` 或 CLI（`python -m tools.text_inspector <目錄> [--fix]`）掃描 NUL 位元組、UTF-16 混碼、`U+FFFD` 亂碼、BOM、隱形字元、JSON 語法與未閉合 Markdown 區塊，並支援備份後安全修復。
