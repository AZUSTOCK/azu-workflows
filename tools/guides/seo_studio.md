# SEO & Sitemap Studio 使用指南

SEO & Sitemap Studio 是 AzuWorkflows 的雙模式 `sitemap.xml`、`robots.txt` 與媒體封鎖規則工作台，能自動偵測目標專案型態並提供即時預覽、差異檢視與備份還原。

## 雙模式自動偵測

- **Azustock 站台模式**：目標資料夾內存在 `tools/config/site_config.json` 時自動啟用。完整支援專案與文章樹狀收錄控制、SPA 網址模式、分類排除、安全底線鎖定（`hidden` / `lock_mode=hidden` / `required_key` / `sensitive`）與 `projects/` 媒體稽核。儲存時寫回 `tools/config/site_config.json` 並產生 `sitemap.xml` 與 `robots.txt`。
- **通用靜態網站模式**：適用於任意靜態 HTML 或 GitHub Pages 專案。自動掃描專案內的 `.html` 頁面（讀取 `<title>`、`<meta name="description">` 與 `noindex` 宣告），並依序由 `.azu-seo.json`、`CNAME`、`index.html` canonical 或既有 `sitemap.xml` 推斷站台網址。儲存時將設定寫入 `.azu-seo.json` 並產生 `sitemap.xml` 與 `robots.txt`。

## 主要操作流程

1. 在工具列選擇或瀏覽目標專案資料夾，點選「載入專案」。
2. 調整全站 Sitemap 策略、AI 爬蟲封鎖、媒體索引策略與自訂 Allow / Disallow 規則。
3. 在右側分頁即時預覽 `sitemap.xml`、`robots.txt`、媒體稽核、SEO 健檢與變更差異，或使用「路徑規則即時測試」驗證特定路徑是否被允許抓取。
4. 按下右上角「儲存」（`Ctrl+S`），於 Diff 視窗確認變更後寫入磁碟；所有變更前都會自動備份至目標專案的 `.azu-backups/seo_studio/`，可隨時由「⋯ 更多 → 備份還原」回復。
5. 若需檢查單頁 Meta / Open Graph 分享卡片，可直接點選工具列右側的「↗ OG 健檢」前往 SEO Inspector。
