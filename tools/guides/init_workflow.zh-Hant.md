# Workflow 安裝精靈 使用說明書

> 語言：[English](init_workflow.md) | **繁體中文**

為本機專案一鍵產生、檢查、比對並同步 `.github/workflows/*.yml`，無須手寫複雜 YAML。

## 1. 四步驟操作流程
1. **選擇目標專案資料夾**：點「選擇資料夾...」或直接貼上路徑後點「檢查」，工具會自動偵測既有的 `.github/workflows/`、`logs/`、`pyproject.toml` 與 `.gitattributes`。
2. **選擇要套用的流程**：可點右上角預設範本（**靜態網站** / **Python 套件** / **一般專案**），或自行勾選：
   - **Discord Release 推播**：監聽 GitHub Release 正式發布並推播格式化 Embed。
   - **logs/ 自動建 Release**：監聽 `logs/**` 變更自動建立 Release。**預設會一併勾選「建立為草稿 (draft)」**，讓你在 GitHub 確認後再按「Publish release」觸發 Discord。
   - **Python 套件 (PyPI)**：使用 OIDC Trusted Publishing，可選用乾淨 venv `smoke_import` 與手動 `TestPyPI` 預覽發布。
   - **GitHub Pages 部署**：支援建置快取、`site_health_check`、EXIF/GPS 掃描與未轉檔大圖（WebP）檢查。
   - **Python CI 檢查**：執行語法檢查、文字編碼（`text_inspector`）、安全與原圖防護（`repo_guard` / `forbid_ori`）與單元測試。
3. **參數設定**：只會顯示已勾選流程所需的面板，左側點亮綠點代表有修改過預設值。
4. **檢查並寫入**：寫入前會顯示完整前後差異比對，覆寫舊檔前自動備份至 `azu-workflows/tools/.backups/`，並支援一鍵還原。

## 2. 草稿 Release（`draft: true`）與 Discord 推播時機
- **勾選 `建立為草稿 (draft)`（預設）**：推送非隱藏的 `logs/` 更新後，CI 只會建立 **GitHub Draft Release**（附帶打包資產與 `SHA256SUMS.txt`），**不會立即推播 Discord**，也不會觸發跨庫 `repository_dispatch`。到 GitHub Releases 檢視無誤後點 **Publish release**，才會觸發 Discord 推播（Python 套件則於 PyPI 上架成功後推播）。
- **取消勾選 `draft`**：推送 `logs/` 後直接建立正式 Release 並緊接著推播 Discord。
- **自動更新 `CHANGELOG.md`（`generate_changelog`）**：可在步驟 3 開啟「自動更新 `CHANGELOG.md`」，讓 `reusable-log-release.yml` 於發版時自動重建並以 `[skip ci]` commit／push 最新 `CHANGELOG.md`。

## 3. Release 資產與 `.gitattributes` 控管
- 展開步驟 3 的「Release 資產與 `.gitattributes` 打包控管」，可託管 `.gitattributes` 的 `export-ignore` 區塊、產生 `.release_bundle.json` 自訂 Release ZIP、自動產生 `SHA256SUMS.txt`，並點擊「預覽匯出／排除檔案」即時試算結果。
- 可設定 `dispatch_repo` 在正式發版後透過 `repository_dispatch` 通知其他儲存庫（如主站）自動重建。

## 4. 三向範本合併（3-Way Merge）與客製化保護
- **狀態分群與精簡操作列**：已追蹤專案清單自動分為「待更新／需處理」與「已同步」兩組，保留主要動作按鈕並將次要操作收納進 **`⋯`** 下拉選單。
- **真三向合併（`git merge-file`）與衝突寫入防護**：工具會於 `template_bases/` 保存上次範本基準快照，區分上游範本更新與本機自行修改（`已同步`、`已同步 · N 項客製`、`模板有更新`、`雙方皆修改`）。互不重疊的修改會自動乾淨合併，重疊修改則保留標準衝突標記並於預覽差異中顯示數量，在寫入未解決的 `<<<<<<< Local (Disk)` 標記前亦會跳出二次確認防護。
- **客製保護區塊**：在手寫的 YAML 區段前後加上 `# azu:custom-start` 與 `# azu:custom-end`，日後一鍵同步模板時會自動保留該區塊內容。
- **單檔退出同步與釘選**：可在檔案開頭加上 `# azu-workflows: ignore` 標記退出同步，或在專案清單／差異比對彈窗中使用 **釘選／取消釘選（Pin）** 與 **以目前檔案作為基準（Keep Current as Baseline）**，避免刻意客製的流程反覆出現更新提示。

## 5. GitHub Wiki 自動同步與 3 步驟設定彈窗
- 於步驟 2 勾選 **GitHub Wiki 自動同步** 即可產生呼叫 `reusable-wiki-sync.yml` 的 `.github/workflows/wiki-sync.yml`（將 `docs/` 與 `README.md` 同步至 `.wiki.git`、自動產生 `_Sidebar.md` 並改寫相對圖片連結為 `raw.githubusercontent.com`）。
- 勾選後（或點擊旁邊的 **Wiki 檢查** 按鈕）可開啟 3 步驟進度彈窗：檢查 GitHub Wiki 狀態並一鍵 `gh repo edit --enable-wiki`、確認 `.wiki.git` 是否已初始化，以及執行本機離線乾跑預覽。

## 6. 4 步驟 PyPI 套件發佈精靈（OIDC）
- 勾選 **Python 套件 (PyPI)** 後，可隨時點擊 PyPI 參數面板標題列的 **PyPI 發佈精靈**（附即時 `N/4` 進度徽章），依序完成：（1）`pyproject.toml` 與套件 `__init__.py` 結構檢查／骨架補齊、（2）預覽並寫入 `release.yml` 或 `pypi-publish.yml` 工作流、（3）本機建置 Wheel 並於乾淨 venv 執行 smoke import 驗證、（4）右側 OIDC 對照表一鍵複製欄位與持久化確認。

## 7. GitHub Secrets 與 Discord Webhook 設定
1. 在目標 Discord 頻道開啟 **編輯頻道 → 整合 → Webhook → 新 Webhook**，複製 Webhook URL。
2. 到目標 GitHub 儲存庫 **Settings → Secrets and variables → Actions → New repository secret**，新增 **`DISCORD_WEBHOOK`** 並貼上 URL。
3. 選用 Secrets：`PRERELEASE_DISCORD_WEBHOOK`（預覽版雙頻道分流）、`ALERT_DISCORD_WEBHOOK`（CI／Pages 失敗告警）、`GH_SYNC_TOKEN`（Pages 建置同步）、`MAIN_PAGE_DISPATCH_TOKEN`（跨庫通知重建）。
