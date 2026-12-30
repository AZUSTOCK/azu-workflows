# AzuWorkflows 本機工具使用指南

> 語言：[English](GUIDE.md) | **繁體中文**

本指南說明 **本機工具中心（Project Hub）** 與旗下 21 項本機開發工具（涵蓋 Workflow、發版日誌、Git 工作台、Discord Embed、媒體與圖片處理、儲存庫／文字／SEO／相依性／連結稽核、共用函式庫、多語系與 SVG 工具等）的操作方式。

## 1. 啟動、自動停止、更新檢查與語系切換

- **Windows（推薦入口／支援免安裝可攜包）**：雙擊 `azu_hub.bat` 即可在單一視窗內切換全部工具（若使用 Release 提供的 `azu-workflows-hub-win64-portable-<TAG>.zip` 免安裝可攜包，`azu_hub.bat` 會自動偵測內嵌 Python 環境，免另外安裝 Python）；右上角「選單 ▾ → Language」可即時切換英文／繁體中文／日文（指南視窗也會自動跟著切換）。
- **macOS / Linux**：執行 `./azu_hub.sh`（首次使用若無執行權限，先執行 `chmod +x *.sh`）；獨立啟動腳本為 `./init_workflow.sh`、`./embed_studio.sh`、`./azu_version_log.sh`。
- **Windows 獨立啟動器**：`init_workflow.bat`、`embed_studio.bat`、`azu_version_log.bat` 可直接開啟對應工具（同樣支援免安裝可攜包內嵌 Python 自動偵測）。
- **單一專案 Hub**：執行 `azu --root <專案目錄>`（或 `python -m azu_workflows.tools.project_hub --root <專案目錄>`；原始碼環境可用 `python -m tools.project_hub --root <專案目錄>`）可鎖定單一儲存庫（依專案自動掛載發版日誌／Discord Studio，並內建 Git 工作台、EXIF、文字編碼、儲存庫安全、圖片裁切、WebP 轉檔與共用函式庫等通用工具，靜態網站亦會自動掛載 Site Live Preview）。
- **自動停止**：關閉瀏覽器分頁或在終端機按 `Ctrl+C` 約 2 秒後會自動結束背景伺服器；切換分頁或按 `F5` 重整不會中斷服務。
- **檢查版本更新與一鍵自我更新**：啟動後會以低干擾方式於背景靜默檢查是否有新版（亦可隨時從「選單 ▾ → 檢查版本更新」或版本膠囊手動觸發）；Git 複製版支援於更新彈窗一鍵執行 **線上自我更新**（`git fetch --tags && git pull --ff-only`，具未提交變更保護與重啟提醒）。
- **PyPI／CLI 安裝（`pip install azu-workflows`）**：安裝後可在任意目錄以 `azu`（或 `python -m azu_workflows`）啟動工具；如需 Pillow WebP 轉檔支援，可執行 `pip install "azu-workflows[media]"`（或 `"azu-workflows[all]"`）。
- **選用套件（原始碼環境）**：核心工具僅依賴 Python 3.10+ 標準函式庫；如需 WebP 批次轉檔或彩色測試報表，執行 `pip install -r requirements-optional.txt`（`Pillow`、`azucout`）。

### CLI 指令速查表（`azu` / `python -m azu_workflows`）

| 指令 | 說明 | 常用參數 |
| :--- | :--- | :--- |
| `azu` / `azu hub` | 啟動本機 Project Hub 視覺化中心（預設執行 `hub`）。 | `--root <dir>`、`--port <port>`、`--no-open` |
| `azu init [options]` | 啟動 Workflow 安裝精靈（支援 GUI 與非互動 CLI）。 | `--target <dir>`、`--workflows ...`、`--package-name`、`--overwrite`、`--open <tool>` |
| `azu git [options]` | 啟動 Git 工作台或執行非互動狀態檢查。 | `--root <dir>`、`--check`、`--json`、`--port`、`--no-open` |
| `azu docs [options]` | 啟動 Repo Docs Studio 文件工作台。 | `--root <dir>`、`--host`、`--port`、`--no-open` |
| `azu changelog <file> [options]` | 匯入 Keep-a-Changelog Markdown 至 `logs/` 結構。 | `--logs-dir`、`--prefix`、`--layout {nested,flat}`、`--dry-run`、`--overwrite`、`--include-unreleased` |
| `azu tool <add\|list\|remove> [options]` | 在 `.azuworkflows/hub_config.json` 註冊、列出或移除自有工具與 CLI 任務（不存在時自動建立）。 | `--task --cmd`、`--port`、`--tag`、`--vls-expose`、`--force`、`--dry-run`、`--json` |
| `azu paths [--json]` | 顯示安裝模式、`AZU_HOME`、快取、備份與工作根目錄路徑。 | `--json`、`--help` |
| `azu help [command]` / `--help` | 顯示總覽或指定子指令的使用說明。 | `azu help <command>`、`azu <command> --help` |
| `azu --version`（`-V`） | 顯示目前安裝的 `azu-workflows` 版本。 | `-V` |

> **PyPI 模組呼叫與 `AZU_HOME` 說明**：所有 CLI 子指令統一由 `azu <command>`（或 `azu-workflows`、`python -m azu_workflows`）進入；其餘具 CLI 的工具於 PyPI 安裝環境可執行 `python -m azu_workflows.tools.<模組> --help`（原始碼環境為 `python -m tools.<模組>`）。設定 `AZU_HOME`（或 `AZU_WORKFLOWS_HOME`）可自訂資料與備份目錄。

## 2. AzuWorkflows 操作說明

- **頂部工具列與 GitHub 多帳號快捷選單**：開啟工具後會出現在頂部標籤列，點擊可在多個工具間**即時切換且背景不重載**（右鍵可重載／開新分頁／關閉分頁）。右側 `@帳號 ▾` 選單支援即時切換已登入的 `gh CLI` 帳號（在帳號列按右鍵可快速切換、綁定 Git HTTPS 或登出，並跨工具同步），並內建 **＋ 登入其他 GitHub 帳號…**（瀏覽器 OAuth 登入精靈支援 `gh >= 2.40` 版本檢查與 `已登入(N)` 帳號清單浮層）與 **綁定 Git HTTPS 憑證**（執行 `gh auth setup-git` 讓 `git push` 自動跟隨目前作用中帳號）。
- **三大主頁籤**：首頁分為 **網頁互動工具**（支援依分類膠囊與關鍵字搜尋框即時篩選，搜尋時自動展開命中分類並隱藏空分類）、**建置與驗證指令**（任務卡片與內嵌主控台會同步跟隨右上角全域專案切換器，各自隔離執行狀態；切換至外部專案時優先載入該庫 `hub_config.json` 自訂任務，未定義則自動偵測 `tests/run_tests.py` 或 `tools/tests/run_tests.py`、`log_release.py`、`svg_auditor.py`、`link_checker.py`、`build_changelog` 與 `clean_pycache`，並於分頁頂部與主控台標題顯示目前執行目標專案）與 **開發與協議指南**（瀏覽專案技術文件）。
- **快速跳轉（`Ctrl+K` / `/`）**：隨時開啟全域搜尋面板，輸入關鍵字即可快速啟動工具、執行指令或開啟指南。
- **視覺化單元測試面板與滿版工作台展開**：於「建置與驗證指令」分頁可即時串流執行單元測試，查看百分比進度條、各模組通過／略過／失敗分段長條、點擊 KPI 篩選與 Master-Detail 錯誤詳情／單項重跑；測試面板、指令輸出主控台與 GitHub Actions CI 面板皆支援「展開」進入視窗鎖定的 **滿版工作台檢視**（固定標頭＋左右／上下獨立捲軸，按 `Esc` 退出）。
- **右上角「選單 ▾」**：整合目前工具操作、**專案與備份**（在檔案總管／VS Code 開啟專案、**跨專案關鍵字／TODO 搜尋**、**`.env` 環境檔對照編輯器**、**背景工具與 Port 監控**、本機備份管理與清理 30 天前舊備份）、深／淺色主題與調色盤、自訂工具順序與顯示、**AzuWorkflows 設定（確認提示與偏好匯出入）**、開啟本 **工具中心使用指南**、手動檢查版本更新與介面語系切換。
- **各工具專屬說明書**：進入個別工具後，點工具頁內的「使用說明書」會開啟該工具專屬的獨立說明；本份全域指南隨時可從 Hub 右上角「選單 ▾ → 工具中心使用指南」開啟。
- **追蹤專案管理與 5 項就緒檢查**：可由 Hub 專案列開啟「管理追蹤專案」新增／切換／取消追蹤或清理失效路徑並同步至所有已開啟工具；點擊各專案的「待設定／已就緒」可檢視 `.git`、`.gitignore`、`.github/workflows/`、`README.md`、`LICENSE` 狀態，原地初始化 `.git`／`.gitignore`，或直接透過 `hub-scen-dock` 跳轉至對應工具子分頁完成設定。
- **情境引導精靈與可拖曳浮動進度列**：可從 Hub 首頁、選單或 `Ctrl+K` 指令面板開啟，提供 6 大常見情境的步驟勾選與一鍵啟動；啟動步驟後會顯示可自由拖曳的浮動進度列（支援標記完成、下一步、展開／收合清單切換，並可點擊「收合引導」平滑變形為圓形按鈕，再次點擊依所在左右半邊朝螢幕中央展開）。
- **可拖拉尺寸記憶與偏好匯出入**：分隔線、可調高度區塊與 Hub／工具彈窗均支援拖拉調整並自動記憶尺寸（視窗縮小時自動夾限），可於 **選單 → 設定** 匯出／匯入可攜式偏好或一鍵重設所有版面尺寸。

## 3. Hub 鍵盤快捷鍵

| 快捷鍵 | 功能 |
| :--- | :--- |
| `1`–`9` / `0` | 選取卡片（按 `Enter` 啟動／執行、`Shift+Enter` 停止） |
| `Ctrl+K` 或 `/` | 開啟分類快速跳轉面板（依工具／指令／指南分組，`Esc` 收合） |
| `↑` `↓` `←` `→` | 在頂部導覽列、分頁列與卡片格間移動焦點（無指令時會自動隱藏空白分頁） |
| `[` / `]` | 循環切換目前顯示的分頁 |
| `Shift+Esc` | 從工具內嵌畫面將焦點切回 Hub |

## 4. 主要工具功能速查

### Workflow 安裝精靈（`init_workflow.bat` / `init_workflow.sh`）
- 內建非阻塞 **4 步驟 PyPI 套件發佈精靈**（`PyPI` 面板標題列 `PyPI 發佈精靈` 與即時 `N/4` 徽章）：（1）套件結構與 `pyproject.toml` 檢查／骨架補齊、（2）寫入 `release.yml`／`pypi-publish.yml` 差異預覽、（3）本機 Wheel 建置與乾淨 venv smoke import 實測、（4）右側 OIDC 對照表一鍵複製與 GitHub／PyPI 後台導引。
- 支援勾選 **GitHub Wiki 自動同步**（`reusable-wiki-sync.yml`／`scripts/wiki_sync.py`），並內建 3 步驟 **GitHub Wiki 啟用與同步檢查** 進度彈窗（一鍵 `gh repo edit --enable-wiki`、`.wiki.git` 初始化檢查與本機乾跑預覽）。
- 選擇本機專案資料夾後會自動偵測既有 `.github/workflows/*.yml`；已啟用流程的參數面板圓點會自動亮燈，並可在「Release 資產與 .gitattributes 打包控管」中獨立勾選 **建置 Windows 免安裝可攜包**（`build_portable_bundle`，支援自託管與外部專案自動打包 `<repo>-win64-portable-<TAG>.zip`）。
- 可一鍵設定 `reusable-log-release`、`reusable-discord-release`、`reusable-pages-deploy`、`reusable-pypi-publish` 與 `reusable-python-ci`（支援 `text_inspector`、`repo_guard`、`forbid_ori` 與自訂 `forbid_patterns` 檢查閘門）。
- 支援單一 repo 獨立設定 Discord 連結欄位、`owner_repo`、`default_branch`、`title_format`、`require_ci`，以及 **作者來源覆寫**（`author_mode`：跟隨共用預設／`actor` 推送者／`owner` 組織擁有者／`custom` 自訂／`release` 原作者）。
- 右側提供可收合、可拖曳調整寬度的 YAML 與即時 Discord Embed 預覽，寫入前附差異比對、自動備份與還原，並支援 **三方基準同步（3-Way Baseline Sync）**（`template_hashes` 狀態偵測、`# azu:custom-start` … `# azu:custom-end` 客製區塊保護、`# azu-workflows: ignore` 退出同步、單檔 **釘選／取消釘選** 與 **以目前檔案作為基準**）。

### Discord Embed Studio（`embed_studio.bat` / `embed_studio.sh`）
- 本機測試用 Webhook URL 與設定檔僅暫存於瀏覽器 `sessionStorage`（關閉分頁即清除，絕不寫入檔案或隨設定匯出）。
- 視覺化編輯共用的 `scripts/discord_embed_config.json`（狀態標籤配色、版面文字、提及規則）。
- 支援 **Pre-release 專屬樣式**（`prerelease_title_suffix`、`prerelease_color`、`prerelease_footer_template`、`suppress_mention_on_prerelease`、`skip_prerelease`）與 **全庫預設 `author_mode`**。
- 儲存前均會顯示差異比對確認框並自動備份。

### 版本＆發版日誌工作台（`azu_version_log.bat` / `azu_version_log.sh`）
- 整合 4 個頂部分頁：**發版日誌**、**版本追蹤**、**Embed 樣式**、**Workflow 設定**（於各專案 Project Hub 內自動鎖定單一儲存庫並隱藏多庫切換選單；多庫切換僅限 AzuWorkflows 本庫 Hub 使用）。
- 支援編輯 `detail.json`（`status`、`date`、對外版號 `version` 覆寫、隱藏草稿 `hidden`、`description`、`discord_description` 與自訂擴充鍵值）與 `update.md`，右側同步呈現可收合的 Discord 預覽與即時 Markdown 預覽。
- 勾選 `hidden: true`（或 `no_track: true`）時會顯示提醒橫幅，明確標示正式發版時將略過 GitHub Release 與 Discord 推播。
- 完整支援三段與四段版號（如 `U1.0.1` → `U1.0.1.1`）；跨專案整合時若目標專案已使用動態橋接（`tools/common/version_bridge.py`），會自動偵測並不提示重複安裝 `_azu_base/`。
- 內建 **執行建置（Build Action Hook）** 接口：會自動讀取目標專案 `.azuworkflows/.azu_versions.json`（向下相容 `tools/.azu_versions.json`）的 `extensions.build_actions`，或自動銜接 `.azuworkflows/hub_config.json`（向下相容 `tools/hub_config.json`） 中 `id: "build"`（或標記 `vls_expose: true`）的任務與建置模式；執行結果以彈窗顯示 stdout/stderr 並自動重整版本與快照狀態。

### Git 工作台（`/git-workbench`）
- 內建**進階與深度 Git 功能組**（Compare Refs、File Blame、Hunk 局部暫存、視覺化 Bisect、Reflog／安全重設、區塊級衝突解決器、視覺化互動式 Rebase、Pre-commit Hooks、Remote／Config／Patch／Worktree，以及單檔歷史與還原、SSH／GPG 簽章、`.git` Top 20 大檔健檢與 90 天 Repo Insights）、Conventional Commits `+ Scope` 自動推斷、`M/A/D/U` 狀態篩選、視窗聚焦自動重整、GitHub 多帳號切換與頭像徽章，以及 GitHub 分頁的 3 步驟 **Wiki 檢查** 進度彈窗。
- **工作區變更與快速提交**：支援清單／變更樹／檔案總管三模式檢視、AzuDiffUI 即時左右對比與單段還原、一鍵 **全部暫存並提交（`git add -A && commit`）**、**Pull（`--ff-only`）** 與 Push；整檔還原前一律自動備份至 `.azu-backups/git_discard/`。
- **GitHub CLI（`gh`）與快速 PR 精靈**：內建 4 步驟 **快速 PR 與合併精靈**（`add . & Commit` → `Push & 建立 PR` → 即時 CI 檢查輪詢與安全合併 → 同步目標分支），並整合 PR／Actions Workflow（含 Workflow 與狀態篩選、自動解析 `workflow_dispatch` 參數手動觸發、取消／刪除／重跑 Run、啟用／停用 Workflow 與 Log 檢視）／Release／Secrets 管理、Issues、Actions Variables、Repo Meta／Topics／Pages／Token Scopes、Branch Protection、PR Diff & Review，以及支援多終端機分頁與自訂常用指令片段（Saved Snippets）的底部互動式 `git`／`gh` 終端機。
- **分支、Tag、安全撤銷與規則雙向管理**：支援 Stash 暫存、本地／遠端分支分頁管理（遠端檢出追蹤、同步／直接刪遠端與每 Repo 可自訂分支保護）、雙向分支合併（衝突自動中止還原）、已合併分支清理、Canvas 分支樹與 Commit Diff、本機／遠端 Tag 同步、未推送軟撤銷（`reset --soft`）與安全 `revert`，以及 `.gitignore`／`.gitattributes`／`.release_bundle.json` 積木＋即時檔案樹雙向編輯器。
- CLI／GUI：`azu git --root <專案目錄>`（`--check --json` 可供腳本檢查；原始碼環境可用 `python -m tools.git_workbench --root <專案目錄>`）。

### 圖片 EXIF 與版權檢查工具
- 掃描 JPEG／PNG／WebP／SVG 的 `EXIF`、`GPS`、`XMP` 與 `XPAuthor`／`XPComment` 版權簽章，支援依路徑與檔名即時篩選，清理前自動備份並可選擇保留版權欄位。
- 支援 **批次作者／版權署名**（內建 `©` 常用模板，並自動略過既有第三方版權避免誤覆寫）以及 **中繼資料備份管理員**（`.azu-backups/exif_meta_backups.json`），可單筆或整批一鍵還原。

### 文字編碼與損毀檢查工具
- 可透過 Hub 或 CLI（`python -m azu_workflows.tools.text_inspector <目錄> [--fix]`，原始碼環境為 `python -m tools.text_inspector`）掃描 NUL 位元組、UTF-16 混碼、`U+FFFD` 亂碼、BOM、隱形字元、JSON 語法、失效的本機 Markdown 連結與未閉合程式碼區塊，修復前自動備份。

### 圖片裁切與尺寸工具
- 純離線瀏覽器端圖片裁切、比例鎖定、等比縮放、安全邊距與多格式（PNG／JPEG／WebP）匯出工具，支援拖放批次處理與參數 JSON 匯入匯出。
- 獨立啟動：`python -m azu_workflows.tools.image_tool`（原始碼環境為 `python -m tools.image_tool`）。

### WebP 批次轉檔工具
- 多核心平行將 PNG／JPG／JPEG 轉為 WebP（需先安裝 `requirements-optional.txt` 內的選用套件 `Pillow`）。
- 自動略過 `*_ori.*` 原圖、可選填版權 EXIF 欄位，覆寫既有檔案前會自動備份至 `.azu-backups/`。
- CLI／GUI：`python -m azu_workflows.tools.webp_converter <目錄> [--scan-only] [--gui]`（原始碼環境為 `python -m tools.webp_converter`）。

### 媒體發布管線（`/media-pipeline`）
- 串聯圖片裁切縮放、WebP 批次轉檔、EXIF 清理與版權署名的一站式靜態網站媒體發布流程，保留 `*_ori.*` 原圖保護與備份還原。

### 儲存庫安全與原圖檢查工具（Repository Guard）
- 唯讀掃描工具（Hub 或 CLI `python -m azu_workflows.tools.repo_guard <目錄> [--gui]`，原始碼環境為 `python -m tools.repo_guard`），可偵測誤追蹤的備份資料夾、本機狀態檔、`.env`／私鑰、疑似密鑰（不外洩原文）與超大檔案。
- 支援 **自訂多筆禁用檔名／原圖規則**（如 `*_ori.*`、`*_raw.*`、`*.psd`、`originals/`），點擊標籤即可行內修改，並附常用快捷切換。
- 可將規則存成目標專案的 **`.repo_guard.json`**，讓 GUI、CLI 與 CI 共用同一份規則（CLI 預設自動合併，可用 `--no-config` 略過）。
- 提供一鍵 **寫入 `.gitignore`**（附差異比對確認、去重與自動備份），以及整批／單檔 **`git rm --cached`** 指令複製（僅取消 Git 追蹤，不刪除本機檔案）。

### 共用函式庫（Shared Library）
- 獨立 3 分頁管理器（**函式庫目錄**、**專案接入**、**更新總覽**），統一分發零反向依賴的通用 Python／JS 模組（`atomic_io`、`json_utils`、`build_cache`、`markdown_code`、`path_utils`、`azu_bridge_template`、`markdown.js`、`diff_ui.js` 等）。
- 支援三種取用模式：**`bridge`**（僅放 `azu_bridge.py` 動態隔離載入）、**`vendor`**（直接下載／複製落地並寫入 schema v2 `manifest.json`）、**`hybrid`**（本機優先動態橋接，無相鄰 repo 時自動降級）。
- 支援自訂 `path_map`（對應既有 `tools/common/` 等目錄）、本地修改偵測、`orphaned_files` 舊檔提示與備份後移除（`.azu-backups/shared_lib_*`），批次同步會保留各專案 `packs` 並自動略過純 `bridge` 專案。
- CLI／GUI：`python -m azu_workflows.tools.shared_lib [catalog | download <ids> -o <out> | inspect <dir> | sync <dir> [--dry-run] [--remove-orphans]]`（原始碼環境為 `python -m tools.shared_lib`）。

### 工具模板建置器（`/tool-scaffolder`）
- 在目標專案快速建立共用基礎執行環境（`tools/_azu_base/`）與輕量自訂工具骨架，並自動納入版本追蹤。

### 多語系對照工具（`/i18n-studio`）
- 檢視與編輯 `tools/i18n_packs.json` 翻譯字典與正規規則、即時測試語系轉換，並掃描全工具未翻譯的介面字串。

### SVG 圖示工作台（`/svg-studio`）
- 視覺化瀏覽 `tools/svgs.json`、追蹤全專案圖示引用、一鍵清理未使用圖示，並以 `currentColor` 最佳化 SVG 標記。

### Meta / OG 與 SEO／PWA 檢查工具（`/seo-inspector`）
- 稽核靜態網站 Open Graph／Twitter／Canonical 標籤、PWA Manifest 與 Service Worker 快取、`robots.txt` AI 爬蟲防護與 `sitemap.xml`。

### SEO 與 Sitemap 工作台（`/seo-studio`）
- 雙模式管理 `sitemap.xml`、`robots.txt`（支援 RFC 9309 查詢字串規則）、AI 爬蟲封鎖、媒體索引策略與可配置安全鎖定規則，附即時 Diff 預覽與備份還原。

### Workflow 與相依套件稽核工具（`/dep-auditor`）
- 掃描 `.github/workflows` 的 GitHub Actions 版本（含 Reusable Workflows）與 Python／Node 相依套件，並支援一鍵升級主版本。

### 外部連結檢查工具（`/link-checker`）
- 掃描 Markdown、JSON 與 HTML 中的外部連結並執行即時 HTTP 狀態檢查，支援單筆重試與報告匯出。

### Windows 啟動器與 PWA 橋接工具（`/launcher-builder`）
- 透過 Windows 內建 `csc.exe` 編譯輕量原生 `.exe` 啟動器、註冊白名單 `azu://` 協議供 PWA 喚起本機工具、建立桌面／開始功能表捷徑與執行 `Unblock-File`。

### 發版壓縮包工作台（`/release-bundle`）
- 視覺化編輯 `.release_bundle.json`、切換完整版／精簡版變體預設、分析資料夾體積佔比、透過真實 **`git archive`（`zip`／`tar.gz`）實測分頁**驗證 `.gitattributes` `export-ignore` 實際打包內容（並可輸出 `test-release.zip`／`test-release.tar.gz` 測試檔）、產出 ZIP 與合併版 `SHA256SUMS.txt`，以及透過 `gh` CLI 建立 GitHub Draft Release。

### 儲存庫文件工作台（`/repo-docs`）
- 視覺化／原始碼雙模式生成與維護多語系 `README` 與 SPDX `LICENSE`，支援非破壞性標記區塊更新、儲存前差異比對與自動備份還原。

> **Hub 進階操作**：Hub 內建 GitHub Actions 失敗紀錄一鍵「重跑失敗」（`gh` CLI），以及備份管理中心「清理 30 天前舊備份」。

## 5. Workflow 進階擴充與 Release 打包控管

- **Release 資產與 `.gitattributes` 控管**（安裝精靈步驟 3「Release 資產與 `.gitattributes` 打包控管」）：
  - 以獨立標記區塊託管 `.gitattributes` 的 `export-ignore` 規則（保留既有換行設定），並可即時點擊 **預覽匯出／排除檔案** 查看保留與排除清單。
  - 選擇資料夾或載入專案時會**自動導入**既有 `.gitattributes` 手寫規則與 `scripts/build_release_bundle.py` 打包常數作為參考（未勾選託管前不寫回磁碟、不污染追蹤狀態，避免誤判 `待同步`）。
  - 可產生 **`.release_bundle.json`** 控管自訂 Release ZIP（`zip_name`、`include_paths`、`exclude_globs`、`wrap_root_dir`、`version_json`、`sha256`），並支援額外 `asset_files` Glob、`generate_release_notes`、自動產生 **`SHA256SUMS.txt`**、選用 **浮動主版本 Tag（`update_major_tag` / `scripts/update_major_tag.py`，如 `@U0` / `@v1`）**，以及手動指定 **`tag_override`** 重建／補傳資產。
- **GitHub Pages 檢查門檻**（`reusable-pages-deploy.yml`）：
  - 支援 `dry_run` 預覽檢查模式、**`site_health_check`**（檢查 `index.html`、`404.html`、`CNAME`、`robots.txt`、`sitemap.xml`、檔案總數、總大小與前五大檔案並寫入 `$GITHUB_STEP_SUMMARY`）、`required_site_files`、EXIF／GPS 掃描（`check_exif` / `strict_exif`，預設保留純 `Artist`／`Copyright` 版權標籤不誤殺），以及大型未轉檔圖片警告（`check_webp` / `webp_warn_kb` / `strict_webp`，自動排除 `publish_dir` 避免重複計數）。
- **Python CI 與 PyPI**（`reusable-python-ci.yml` / `reusable-pypi-publish.yml`）：
  - 支援 `python_versions` 與 `os_list` 矩陣（`compileall` 排除正則相容 Windows／Linux）、可調 `timeout_minutes`、`paths-ignore`、選用 `run_ruff` / `run_pip_audit`、乾淨 venv wheel **`smoke_import`** 驗證，以及手動 **`TestPyPI`** 預覽發布（`publish-testpypi` 工作與 `testpypi` Environment）。
- **Discord 通知與失敗告警**（`reusable-discord-release.yml` & `scripts/discord_notify_event.py`）：
  - 支援 **`PRERELEASE_DISCORD_WEBHOOK`** 預覽版雙頻道分流、討論串（`thread_id`）與論壇頻道標題（`thread_name`）、靜音推播（`suppress_notifications` 或 `silent_tags`，Discord `flags: 4096`），以及自動附加 Release 附檔清單與下載連結（`include_assets`）。
  - 可於 CI／Pages 啟用 `alert_on_failure` 搭配 **`ALERT_DISCORD_WEBHOOK`** 發送失敗告警，並於 Pages 啟用 `notify_pages_deploy` 在部署成功後推播即時網址。

## 6. GitHub Secrets 與 Discord Webhook 完整設定流程

### 步驟 1：建立並複製 Discord Webhook URL
1. 進入目標 Discord 頻道 → 點擊右側 **齒輪圖示（編輯頻道）** → **整合（Integrations） → Webhook**。
2. 點擊 **新 Webhook**，設定名稱（如 `Release Bot`）與頭像後，按 **複製 Webhook 網址**。
3. 請勿將 Webhook URL 寫入任何程式碼或公開檔案，一律透過 GitHub Secrets 保管。

### 步驟 2：在 GitHub 儲存庫加入 Secret
1. 開啟目標 GitHub 儲存庫 → **Settings → Secrets and variables → Actions**。
2. 點擊 **New repository secret**，**Name** 填 `DISCORD_WEBHOOK`，**Secret** 貼上剛才複製的 Webhook URL 並儲存。

### 步驟 3：常用進階 Secrets 與設定
- **`PRERELEASE_DISCORD_WEBHOOK`**（選用）：勾選預覽版分流時，將 Pre-release 推播至獨立頻道。
- **`ALERT_DISCORD_WEBHOOK`**（選用）：於 CI 或 Pages 啟用失敗告警時接收通知。
- **`GH_SYNC_TOKEN`**（選用）：供 Pages 建置腳本讀取跨庫資料的 PAT。
- **`MAIN_PAGE_DISPATCH_TOKEN`**（選用）：設定 `dispatch_repo` 時用於觸發跨庫 `repository_dispatch` 的 Fine-grained PAT（目標庫需 `Contents: Read and write` 權限）。
- **`mention_role_id` / `thread_id`**：開啟 Discord「開發者模式」後右鍵複製純數字 ID 填入安裝精靈；論壇頻道欲開新貼文則改填 `thread_name`。

### 步驟 4：草稿 Release（`draft: true`）與 Discord 推播時機
- 在安裝精靈勾選 **`logs/ 自動建 Release`** 時，預設會一併勾選 **`建立為草稿 (draft)`**。
- 推送非隱藏（非 `hidden: true`）的 `logs/` 更新後，CI 只會先建立 **GitHub Draft Release**（上傳資產，**不推播 Discord**）；等你到 GitHub Releases 確認無誤並點 **Publish release** 正式發布後，才會觸發 Discord 推播（Python 套件則於 PyPI 上架成功後推播）。

### 步驟 5：內建 Actions Workflow 觸發條件對照
Git 工作台「手動觸發」下拉選單只會列出宣告了 `workflow_dispatch` 的工作流；各工作流的自動觸發時機如下：

| Workflow | 檔案 | 自動觸發條件 | 支援手動觸發 |
| --- | --- | --- | --- |
| **CI** | `ci.yml` | `push` 或 `pull_request` 至 `main`（涵蓋 Ubuntu 3.10／3.12／3.13、Windows 3.12、macOS 3.12；或由 `release.yml` 透過 `workflow_call` 呼叫） | 否 |
| **Release & Discord Notify** | `release.yml` | `push` 至 `main` 且異動包含 `logs/**`，或 GitHub Release 正式發布（`release: published`） | 是（`workflow_dispatch`） |
| **Publish Python package** | `pypi-publish.yml` | 僅於 GitHub Release 正式發布（`release: published`）時執行（`push`／`merge` 不會觸發） | 是（`workflow_dispatch`，可選 `build-only`／`testpypi`／`pypi`） |
| **Wiki Sync** | `wiki-sync.yml` | `push` 至 `main` 且異動包含 `tools/**/*.md` 或 `README.md` | 是（`workflow_dispatch`） |

> 提示：若 CI 中 Ubuntu／Windows 皆已通過但 `macos-latest` 顯示 `Waiting for a runner to pick up this job...`，代表 GitHub 雲端 macOS 託管機器池正在排隊（非程式卡死，`timeout-minutes` 於機器接手後才起算）；等待配對或於 GitHub Actions 取消重跑即可。
