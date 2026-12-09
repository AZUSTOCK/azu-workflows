# azu-workflows 本機工具使用指南

> 語言：[English](GUIDE.md) | **繁體中文**

本指南說明 **本機工具中心（Project Hub）**、**Workflow 安裝精靈**、**Discord Embed Studio**、**版本＆發版日誌工作台**、**圖片 EXIF 檢查工具**、**文字編碼與損毀檢查工具**、**圖片裁切與尺寸工具**、**WebP 批次轉檔工具** 與 **儲存庫安全與原圖檢查工具** 的操作方式。

## 1. 啟動、自動停止、更新檢查與語系切換

- **Windows（推薦入口）**：雙擊 `azu_hub.bat` 即可在單一視窗內切換全部工具；右上角「選單 ▾ → Language」可即時切換英文／繁體中文（指南視窗也會自動跟著切換）。
- **macOS / Linux**：執行 `./azu_hub.sh`（首次使用若無執行權限，先執行 `chmod +x *.sh`）；獨立啟動腳本為 `./init_workflow.sh`、`./embed_studio.sh`、`./azu_version_log.sh`。
- **Windows 獨立啟動器**：`init_workflow.bat`、`embed_studio.bat`、`azu_version_log.bat` 可直接開啟對應工具。
- **單一專案 Hub**：執行 `python -m tools.project_hub --root <專案目錄>` 可鎖定單一儲存庫（依專案自動掛載發版日誌／Discord Studio，並內建 EXIF、文字編碼、儲存庫安全、圖片裁切與 WebP 轉檔 5 個通用工具）。
- **自動停止**：關閉瀏覽器分頁或在終端機按 `Ctrl+C` 約 2 秒後會自動結束背景伺服器；切換分頁或按 `F5` 重整不會中斷服務。
- **檢查版本更新**：預設純離線不主動連線；點選「選單 ▾ → 檢查版本更新」（或點擊版本膠囊 →「檢查更新」）才會向 GitHub `releases/latest` 查詢。
- **選用套件**：核心工具僅依賴 Python 3.9+ 標準函式庫；如需 WebP 批次轉檔或彩色測試報表，執行 `pip install -r requirements-optional.txt`（`Pillow`、`azucout`）。

## 2. Hub 鍵盤快捷鍵

| 快捷鍵 | 功能 |
| :--- | :--- |
| `1`–`9` / `0` | 選取卡片（按 `Enter` 啟動／執行、`Shift+Enter` 停止） |
| `Ctrl+K` 或 `/` | 開啟分類快速跳轉面板（依工具／指令／指南分組，`Esc` 收合） |
| `↑` `↓` `←` `→` | 在頂部導覽列、分頁列與卡片格間移動焦點（無指令時會自動隱藏空白分頁） |
| `[` / `]` | 循環切換目前顯示的分頁 |
| `Shift+Esc` | 從工具內嵌畫面將焦點切回 Hub |

## 3. 主要工具功能速查

### Workflow 安裝精靈（`init_workflow.bat` / `init_workflow.sh`）
- 選擇本機專案資料夾後會自動偵測既有 `.github/workflows/*.yml`。
- 可一鍵設定 `reusable-log-release`、`reusable-discord-release`、`reusable-pages-deploy`、`reusable-pypi-publish` 與 `reusable-python-ci`（支援 `text_inspector`、`repo_guard`、`forbid_ori` 與自訂 `forbid_patterns` 檢查閘門）。
- 支援單一 repo 獨立設定 Discord 連結欄位、`owner_repo`、`default_branch`、`title_format`、`require_ci`，以及 **作者來源覆寫**（`author_mode`：跟隨共用預設／`actor` 推送者／`owner` 組織擁有者／`custom` 自訂／`release` 原作者）。
- 右側提供可收合、可拖曳調整寬度的 YAML 與即時 Discord Embed 預覽，寫入前附差異比對、自動備份與還原。

### Discord Embed Studio（`embed_studio.bat` / `embed_studio.sh`）
- 視覺化編輯共用的 `scripts/discord_embed_config.json`（狀態標籤配色、版面文字、提及規則）。
- 支援 **Pre-release 專屬樣式**（`prerelease_title_suffix`、`prerelease_color`、`prerelease_footer_template`、`suppress_mention_on_prerelease`、`skip_prerelease`）與 **全庫預設 `author_mode`**。
- 儲存前均會顯示差異比對確認框並自動備份。

### 版本＆發版日誌工作台（`azu_version_log.bat` / `azu_version_log.sh`）
- 整合 4 個頂部分頁：**發版日誌**、**版本追蹤**、**Embed 樣式**、**Workflow 設定**（於各專案 Project Hub 內自動鎖定單一儲存庫並隱藏多庫切換選單；多庫切換僅限 `azu-workflows` 本庫 Hub 使用）。
- 支援編輯 `detail.json`（`status`、`date`、對外版號 `version` 覆寫、隱藏草稿 `hidden`、`description`、`discord_description` 與自訂擴充鍵值）與 `update.md`，右側同步呈現可收合的 Discord 預覽與即時 Markdown 預覽。
- 勾選 `hidden: true`（或 `no_track: true`）時會顯示提醒橫幅，明確標示正式發版時將略過 GitHub Release 與 Discord 推播。
- 完整支援三段與四段版號（如 `U1.0.1` → `U1.0.1.1`）；跨專案整合時若目標專案已使用動態橋接（`tools/common/version_bridge.py`），會自動偵測並不提示重複安裝 `_azu_base/`。
- 內建 **執行建置（Build Action Hook）** 接口：會自動讀取目標專案 `tools/.azu_versions.json` 的 `extensions.build_actions`，或自動銜接 `tools/hub_config.json` 中 `id: "build"`（或標記 `vls_expose: true`）的任務與建置模式；執行結果以彈窗顯示 stdout/stderr 並自動重整版本與快照狀態。

### 圖片 EXIF 與版權檢查工具
- 掃描 JPEG／PNG／WebP／SVG 的 `EXIF`、`GPS`、`XMP` 與 `XPAuthor`／`XPComment` 版權簽章，支援依路徑與檔名即時篩選，清理前自動備份並可選擇保留版權欄位。

### 文字編碼與損毀檢查工具
- 可透過 Hub 或 CLI（`python -m tools.text_inspector <目錄> [--fix]`）掃描 NUL 位元組、UTF-16 混碼、`U+FFFD` 亂碼、BOM、隱形字元、JSON 語法、失效的本機 Markdown 連結與未閉合程式碼區塊，修復前自動備份。

### 圖片裁切與尺寸工具
- 純離線瀏覽器端圖片裁切、比例鎖定、等比縮放、安全邊距與多格式（PNG／JPEG／WebP）匯出工具，支援拖放批次處理與參數 JSON 匯入匯出。
- 獨立啟動：`python -m tools.image_tool`。

### WebP 批次轉檔工具
- 多核心平行將 PNG／JPG／JPEG 轉為 WebP（需先安裝 `requirements-optional.txt` 內的選用套件 `Pillow`）。
- 自動略過 `*_ori.*` 原圖、可選填版權 EXIF 欄位，覆寫既有檔案前會自動備份至 `.azu-backups/`。
- CLI／GUI：`python -m tools.webp_converter <目錄> [--scan-only] [--gui]`。

### 儲存庫安全與原圖檢查工具（Repository Guard）
- 唯讀掃描工具（Hub 或 CLI `python -m tools.repo_guard <目錄> [--gui]`），可偵測誤追蹤的備份資料夾、本機狀態檔、`.env`／私鑰、疑似密鑰（不外洩原文）與超大檔案。
- 支援 **自訂多筆禁用檔名／原圖規則**（如 `*_ori.*`、`*_raw.*`、`*.psd`、`originals/`），點擊標籤即可行內修改，並附常用快捷切換。
- 可將規則存成目標專案的 **`.repo_guard.json`**，讓 GUI、CLI 與 CI 共用同一份規則（CLI 預設自動合併，可用 `--no-config` 略過）。
- 提供一鍵 **寫入 `.gitignore`**（附差異比對確認、去重與自動備份），以及整批／單檔 **`git rm --cached`** 指令複製（僅取消 Git 追蹤，不刪除本機檔案）。

### 共用函式庫（Shared Library）
- 獨立 3 分頁管理器（**函式庫目錄**、**專案接入**、**更新總覽**），統一分發零反向依賴的通用 Python／JS 模組（`atomic_io`、`json_utils`、`build_cache`、`markdown_code`、`path_utils`、`azu_bridge_template`、`markdown.js`、`diff_ui.js` 等）。
- 支援三種取用模式：**`bridge`**（僅放 `azu_bridge.py` 動態隔離載入）、**`vendor`**（直接下載／複製落地並寫入 schema v2 `manifest.json`）、**`hybrid`**（本機優先動態橋接，無相鄰 repo 時自動降級）。
- 支援自訂 `path_map`（對應既有 `tools/common/` 等目錄）、本地修改偵測、`orphaned_files` 舊檔提示與備份後移除（`.azu-backups/shared_lib_*`），批次同步會保留各專案 `packs` 並自動略過純 `bridge` 專案。
- CLI／GUI：`python -m tools.shared_lib [catalog | download <ids> -o <out> | inspect <dir> | sync <dir> [--dry-run] [--remove-orphans]]`。

## 4. Workflow 進階擴充與 Release 打包控管

- **Release 資產與 `.gitattributes` 控管**（安裝精靈步驟 3「Release 資產與 `.gitattributes` 打包控管」）：
  - 以獨立標記區塊託管 `.gitattributes` 的 `export-ignore` 規則（保留既有換行設定），並可即時點擊 **預覽匯出／排除檔案** 查看保留與排除清單。
  - 選擇資料夾或載入專案時會**自動導入**既有 `.gitattributes` 手寫規則與 `scripts/build_release_bundle.py` 打包常數作為參考（未勾選託管前不寫回磁碟、不污染追蹤狀態，避免誤判 `待同步`）。
  - 可產生 **`.release_bundle.json`** 控管自訂 Release ZIP（`zip_name`、`include_paths`、`exclude_globs`、`wrap_root_dir`、`version_json`、`sha256`），並支援額外 `asset_files` Glob、`generate_release_notes`、自動產生 **`SHA256SUMS.txt`**，以及手動指定 **`tag_override`** 重建／補傳資產。
- **GitHub Pages 檢查門檻**（`reusable-pages-deploy.yml`）：
  - 支援 `dry_run` 預覽檢查模式、**`site_health_check`**（檢查 `index.html`、`404.html`、`CNAME`、`robots.txt`、`sitemap.xml`、檔案總數、總大小與前五大檔案並寫入 `$GITHUB_STEP_SUMMARY`）、`required_site_files`、EXIF／GPS 掃描（`check_exif` / `strict_exif`，預設保留純 `Artist`／`Copyright` 版權標籤不誤殺），以及大型未轉檔圖片警告（`check_webp` / `webp_warn_kb` / `strict_webp`，自動排除 `publish_dir` 避免重複計數）。
- **Python CI 與 PyPI**（`reusable-python-ci.yml` / `reusable-pypi-publish.yml`）：
  - 支援 `python_versions` 與 `os_list` 矩陣（`compileall` 排除正則相容 Windows／Linux）、可調 `timeout_minutes`、`paths-ignore`、選用 `run_ruff` / `run_pip_audit`、乾淨 venv wheel **`smoke_import`** 驗證，以及手動 **`TestPyPI`** 預覽發布（`publish-testpypi` 工作與 `testpypi` Environment）。
- **Discord 通知與失敗告警**（`reusable-discord-release.yml` & `scripts/discord_notify_event.py`）：
  - 支援 **`PRERELEASE_DISCORD_WEBHOOK`** 預覽版雙頻道分流、討論串（`thread_id`）與論壇頻道標題（`thread_name`）、靜音推播（`suppress_notifications` 或 `silent_tags`，Discord `flags: 4096`），以及自動附加 Release 附檔清單與下載連結（`include_assets`）。
  - 可於 CI／Pages 啟用 `alert_on_failure` 搭配 **`ALERT_DISCORD_WEBHOOK`** 發送失敗告警，並於 Pages 啟用 `notify_pages_deploy` 在部署成功後推播即時網址。
