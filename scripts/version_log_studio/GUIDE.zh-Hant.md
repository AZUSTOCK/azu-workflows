# Version & Log Studio 三合一使用說明書

> 語言：[English](GUIDE.md) | **繁體中文**

本工作台整合了發版作業最常交替使用的三個工具：**日誌與追蹤**、**Embed Studio** 與 **Workflow 設定**。可透過頂部左方的三個頁籤即時切換，不需重開分頁或中斷伺服器。

## 1. 日誌與追蹤（Version & Log Studio）

管理各專案的版本追蹤狀態、撰寫發版日誌（`detail.json` + `update.md`），並於發版前執行預檢與建置。

### 1.1 版本日誌編輯（文字檢視 / 積木檢視）
- **新增版本**：左側輸入版號（支援三段如 `U0.0.4` 或四段如 `U1.0.1.1`），或直接點 `+Patch` / `+Minor` / `+Major` 自動遞增，並可選擇單層 **Flat**（`## add`）或雙層 **Scoped**（`## Scope → ### add`）格式。
- **積木檢視與即時預覽**：
  - 支援拖曳排序、點 `↑` / `↓` 調整順序、切換數字編號／符號清單，以及新增條目、圖片媒體、程式碼區塊與原始 Markdown/HTML。
  - 點選或聚焦積木、調整順序或新增項目時，右側預覽會自動跳轉至對應段落並微閃提示（連續打字、刪除與收合小節不會強制重捲）。
  - 所有積木輸入框均自動撐高，僅在內容超出可視高度時顯示右上角展開／收合鈕。
- **帶入 Git 草稿**：點右上角「帶入 Git 草稿」可依上一個 Tag 以來的 Commit（支援 Conventional Commits）自動草擬 `update.md` 條目。
- **儲存與快捷鍵**：按 `Ctrl+S` 儲存目前日誌，並支援 `Ctrl+Z` / `Ctrl+Y` 復原與重做。

### 1.2 `detail.json` 中繼資料與草稿機制（重要）
點開編輯區上方的「版本中繼資料」可設定：
- **`status`**：狀態標籤（如 `FEATURE`、`UPDATED`、`FIX`、`PATCH`、`MAJOR`、`REFACTOR`、`WIP`），決定 GitHub Release 標記與 Discord 推播邊框色。
- **`description` / `discord_description`**：前者為主站與日誌摘要；若填寫 `discord_description`，則 GitHub Release 標題與 Discord Embed 會優先使用這欄（方便主站寫中文、Discord／GitHub 顯示英文）。
- **`hidden: true`（隱藏草稿）與 `draft: true`（GitHub Release 草稿）的差別**：
  - **`hidden: true`**（在日誌中繼資料設定）：代表這份日誌**還沒準備好發版**。推送到 GitHub 時，CI 會完全略過此版本，**不會建立 GitHub Release、也不會推播 Discord**；預覽區上方會顯示黃色提醒橫幅。
  - **`draft: true`**（在 Workflow 設定勾選）：當日誌取消 `hidden: true` 並推送到主分支時，CI 會自動在 GitHub 建立一筆 **Draft（草稿）Release**（並上傳打包資產），但**此時不會推播 Discord**。你可以先在 GitHub 檢查內容與附檔，確認無誤後按 **「Publish release」** 正式發布，才會觸發 Discord 推播與 PyPI 上架。

### 1.3 版本追蹤、發版前檢查與建置掛鉤
- **版本追蹤分頁**：讀取 `.azuworkflows/.azu_versions.json`（向下相容 `tools/.azu_versions.json`），以單次 `git log` 計算各模組與工具的狀態（`已發布`、`-dev` 有未發版改動、`+dev` 本機未提交、`snapshot` 靜態快照）。
- **發版前檢查（Preflight）**：檢查 `tools/tool_versions.json` 快照是否落後最新日誌、狀態標籤是否合法，並可在確認後寫入靜態快照。
- **執行建置（Build Action Hook）**：自動讀取目標專案的 `extensions.build_actions` 或 `.azuworkflows/hub_config.json`（向下相容 `tools/hub_config.json`）中標記的建置任務（例如主站建置），執行後會自動重整狀態。

## 2. Embed Studio（Discord 推播樣式編輯器）

視覺化編輯共用的 `scripts/discord_embed_config.json`，即時預覽 Discord 發版通知卡片的最終呈現效果。

- **狀態標籤配色**：自訂每個 `status` 標籤（`FEATURE`、`FIX`、`MAJOR` 等）的十六進位色票、顯示標題前綴與表情符號替代文字。
- **作者列來源（`author_mode`）**：設定全庫預設的 Embed 作者顯示方式：
  - `actor`：觸發推送／建 Tag 的 GitHub 使用者（Bot 觸發時自動退回組織擁有者）。
  - `owner`：儲存庫擁有者／組織名稱與頭像。
  - `custom`：固定顯示自訂名稱、連結與圖示。
  - `release`：顯示 GitHub Release 原作者。
- **Pre-release 專屬樣式**：可獨立設定預覽版的標題後綴、邊框顏色、頁尾模板、是否抑制 `@role` 提及（`suppress_mention_on_prerelease`），或完全略過預覽版推播（`skip_prerelease`）。
- **單一專案覆寫（`repo_overrides`）**：可針對特定儲存庫覆蓋連結、縮圖、橫幅或作者來源，不影響其他專案。
- **安全儲存**：按儲存前會先跳出前後差異比對確認框，並自動備份舊版設定。

## 3. Workflow 設定（Workflow 安裝精靈）

為目標專案一鍵產生、檢查與同步 `.github/workflows/*.yml`，無須手寫複雜 YAML。

### 3.1 選擇流程與預設範本
- 可直接點右上角預設按鈕（**靜態網站** / **Python 套件** / **一般專案**），或手動勾選：
  - **Discord Release 推播**：監聽 GitHub Release 正式發布並發送 Discord Embed。
  - **logs/ 自動建 Release**：監聽 `logs/**` 變更自動建立 GitHub Release。**勾選時預設會一併勾選「建立為草稿 (draft)」**，避免誤推半成品直接觸發 Discord。
  - **Python 套件 (PyPI)**：搭配 PyPI Trusted Publishing（OIDC）與選用 `TestPyPI` 預覽發布。
  - **GitHub Pages 部署**：支援建置快取、網站健康報告（`site_health_check`）、EXIF/GPS 掃描與未轉檔大圖（WebP）檢查。
  - **Python CI 檢查**：語法、文字編碼（`text_inspector`）、安全與原圖防護（`repo_guard` / `forbid_ori`）與單元測試。

### 3.2 草稿 Release 與 Discord 推播連動機制
- **勾選「建立為草稿 (draft)」時**：
  1. 推送非隱藏的 `logs/` 更新至主分支 → CI 自動建立 GitHub **Draft Release**（附帶資產與 `SHA256SUMS.txt`），**此時不會推播 Discord**，也不會觸發跨庫 `repository_dispatch`。
  2. 前往 GitHub Releases 頁面檢視草稿內容無誤 → 點擊 **Publish release** 轉為正式發布。
  3. GitHub 觸發 `release: published` 事件 → **此時才正式執行 Discord 推播**（若為 Python 套件，則會在 PyPI 上架成功後推播）。
- **取消勾選「建立為草稿 (draft)」時**：推送 `logs/` 後會直接建立正式 Release 並緊接著推播 Discord（適合全自動不需人工複查的流程）。

### 3.3 Release 資產與 `.gitattributes` 控管
- 可於步驟 3 展開「Release 資產與 `.gitattributes` 打包控管」，管理 `export-ignore` 排除清單、產生 `.release_bundle.json` 自訂 Release ZIP、自動上傳 `SHA256SUMS.txt`，以及設定發版後跨庫通知（`dispatch_repo`）。
- 寫入前可點擊「檢查並寫入」檢視完整檔案差異，覆寫既有檔案前會自動備份並支援一鍵還原。

## 4. GitHub Secrets 與 Discord Webhook 完整設定流程

要讓自動推播與進階 CI 正常運作，請依下列步驟在 Discord 與 GitHub 完成設定。

### 4.1 取得 Discord Webhook URL
1. 在 Discord 進入你要接收發版通知的文字頻道（或論壇頻道），點頻道右側的 **齒輪圖示（編輯頻道）**。
2. 左側選單點 **整合（Integrations） → Webhook**。
3. 點擊 **新 Webhook（New Webhook）**，可自訂名稱（例如 `Release Bot`）與頭像。
4. 點擊 **複製 Webhook 網址（Copy Webhook URL）**（格式為 `https://discord.com/api/webhooks/...`）。

> **安全提醒**：Webhook URL 等同於該頻道的發訊憑證，**切勿直接貼進程式碼、YAML 或公開日誌中**，一律存入 GitHub Actions Secrets。

### 4.2 在 GitHub 儲存庫新增 `DISCORD_WEBHOOK`
1. 開啟目標 GitHub 儲存庫頁面，點上方 **Settings**。
2. 左側選單展開 **Secrets and variables → Actions**。
3. 在 **Repository secrets** 區塊點 **New repository secret**。
4. **Name** 填入 `DISCORD_WEBHOOK`，**Secret** 貼上剛才複製的 Webhook URL，按 **Add secret** 儲存。

### 4.3 選用進階 Secrets 一覽

| Secret 名稱 | 適用情境 | 說明 |
| :--- | :--- | :--- |
| `DISCORD_WEBHOOK` | Discord Release 推播（必要） | 正式發版通知的目標頻道 Webhook URL |
| `PRERELEASE_DISCORD_WEBHOOK` | 預覽版雙頻道分流（選用） | 勾選「預覽版分流」時，Pre-release 會改發到此頻道 |
| `ALERT_DISCORD_WEBHOOK` | CI / Pages 失敗告警（選用） | 建置、測試或部署失敗時發送告警通知 |
| `GH_SYNC_TOKEN` | Pages 建置期跨庫同步（選用） | 供 `build_command` 讀取其他儲存庫中繼資料的 PAT |
| `MAIN_PAGE_DISPATCH_TOKEN` | 發版後跨庫通知重建（選用） | 勾選 `dispatch_repo` 時，用於發送 `repository_dispatch` 的 Fine-grained PAT（需目標庫 `Contents: Read and write` 權限） |

### 4.4 選用功能補充設定
- **提及特定身分組（`mention_role_id`）**：在 Discord 開啟「使用者設定 → 進階 → 開發者模式」，對身分組按右鍵選「複製身分組 ID」（純數字），填入 Workflow 設定的 `mention_role_id`。
- **發送至指定討論串 / 論壇頻道**：填入 `thread_id`（純數字）可固定回覆到既有討論串；若目標是論壇頻道且想自動開新貼文，改填 `thread_name`。
- **PyPI Trusted Publishing**：無須建立 API Token Secret，只需到 PyPI 專案後台 `Publishing → Add a new pending publisher`，填入 GitHub Owner、Repo、Workflow 檔名（`release.yml`）與 Environment 名稱（預設 `pypi`）。

### 4.5 一次完整發版的標準流程
1. 在 **日誌與追蹤** 新增或編輯版本日誌，尚未定稿前保持 `hidden: true`。
2. 準備發版時：取消 `hidden: true`，確認 `status`、`date`、`description`（與選填 `discord_description`），按 `Ctrl+S` 儲存。
3. 執行 **發版前檢查（Preflight）** 並同步更新版本快照（`tools/tool_versions.json`）。
4. Commit 並 Push 到主分支（`main`）：
   - 若啟用預設 **建立為草稿 (`draft: true`)**：CI 會建立 GitHub Draft Release（不推播 Discord）→ 到 GitHub Releases 確認內容與資產後點 **Publish release** → 自動觸發 Discord 推播（與 PyPI 上架）。
   - 若未勾選 `draft`：Push 後即直接建立正式 Release 並推播 Discord。
