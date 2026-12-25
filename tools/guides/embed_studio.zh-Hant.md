# Discord Embed Studio 使用說明書

> 語言：[English](embed_studio.md) | **繁體中文**

視覺化編輯共用的 `scripts/discord_embed_config.json`，即時預覽 GitHub Release 推播至 Discord 的 Embed 卡片外觀。

## 1. 核心設定項目
- **狀態標籤色票**：自訂 `FEATURE`、`UPDATED`、`FIX`、`PATCH`、`MAJOR`、`REFACTOR`、`WIP` 等狀態的邊框顏色、標題前綴與顯示規則。
- **作者列來源（`author_mode`）**：設定全庫共用預設：
  - `actor`：觸發推送者（Bot 時自動退回組織擁有者）。
  - `owner`：儲存庫擁有者／組織名稱與頭像。
  - `custom`：固定顯示自訂名稱、連結與圖示。
  - `release`：顯示 GitHub Release 原作者。
- **Pre-release 專屬樣式**：獨立設定預覽版標題後綴、邊框色、頁尾模板、抑制 `@role` 提及（`suppress_mention_on_prerelease`）或直接略過預覽版（`skip_prerelease`）。
- **單一專案覆寫（`repo_overrides`）**：為特定儲存庫覆蓋網站連結、縮圖、橫幅或作者來源，不影響其他專案。

## 2. 即時預覽、儲存與備份
- 右側同步預覽目前本機日誌或範例資料的 Discord 卡片呈現效果。
- 點擊儲存（或 `Ctrl+S`）前會顯示差異比對確認框並自動備份舊版設定，可隨時從備份清單還原。

## 3. Discord Webhook 設定提醒
- 在本機工具中輸入的測試 Webhook URL 與測試設定檔僅暫存於瀏覽器 `sessionStorage`（關閉分頁即自動清除，不會寫入硬碟或隨偏好匯出）。
- 在目標 Discord 頻道開啟 **編輯頻道 → 整合 → Webhook → 新 Webhook** 複製網址。
- 到目標 GitHub 儲存庫 **Settings → Secrets and variables → Actions** 新增 **`DISCORD_WEBHOOK`**（若啟用預覽版分流則另加 `PRERELEASE_DISCORD_WEBHOOK`）。

## 進階流程與跨工具整合

- **發佈與驗證精靈**：點擊頂部「發佈精靈」可依序檢核 Discord 字數與欄位上限、儲存並同步 README／SVG，最後發送測試 Webhook 驗證。
- **跨工具交接**：支援自動接收來自 `release_bundle_studio` 的 Repo 與 Tag 預覽資訊，並可將目前版本標籤交接至發版壓縮包或文件工作室。
