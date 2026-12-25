# SEO & Sitemap Studio 使用指南

> 語言：[English](seo_studio.md) | **繁體中文**

**SEO & Sitemap Studio**（`/seo-studio`）是 AzuWorkflows 的雙模式 `sitemap.xml`、`robots.txt` 與媒體封鎖規則工作台，支援即時預覽、寫入前差異比對與自動備份還原。

## 雙模式自動偵測

- **結構化站台模式**（`tools/config/site_config.json`）：目標專案含 `tools/config/site_config.json` 時自動啟用。支援專案與文章樹狀收錄控制、SPA／API 網址模式、分類排除、由專案自行宣告的安全鎖定規則（搭配 Hub 風格雙層欄位選單），以及媒體檔案稽核；儲存時寫回設定檔並產出 `sitemap.xml` 與 `robots.txt`。
- **通用靜態網站模式**（`.azu-seo.json`）：適用於任意靜態 HTML 或 GitHub Pages 專案。自動偵測發佈根目錄（`dist` / `docs` / `public` / `build` / `out` / `_site`）、掃描 HTML `<title>` / `description` / `noindex`，並支援 `.html`／無副檔名／尾斜線網址風格、Git `lastmod` 與額外 Sitemap 宣告。

## 規則優先順序與解耦安全鎖定

1. **① 安全鎖定（最高，不可覆寫）**：由各專案於 `seo.sitemap.lock_rules` 自行宣告（`meta_noindex`、`path_glob`、`meta_match`、`field_truthy`、`field_equals`）；結構化模式未設定時預設為空，不綁死特定專案欄位。
2. **② 單頁手動覆寫**：針對單一專案、文章或靜態頁面設定強制收錄或手動排除。
3. **③ 整批規則**：分類排除、WIP 開關與專案／文章預設收錄開關。

## 主要操作流程

1. 在工具列選擇或瀏覽目標專案資料夾，點選「載入專案」。
2. 套用預設策略或調整 Sitemap、AI 爬蟲封鎖、媒體策略與安全鎖定條件（點擊每條鎖定規則的「命中 N 筆」可立即篩選受影響項目）。
3. 在右側分頁即時預覽 `sitemap.xml`、`robots.txt`、媒體稽核、SEO 健檢與變更差異，或使用「路徑規則即時測試」驗證抓取結果。
4. 按下右上角「儲存」（`Ctrl+S`），於 Diff 視窗確認變更後寫入磁碟；寫入前自動備份至目標專案的 `.azu-backups/seo_studio/`，可隨時由「⋯ 更多 → 備份還原」回復。
5. 點選工具列右側的「↗ OG 健檢」可直接帶著目前專案路徑跳轉至 `/seo-inspector`。
