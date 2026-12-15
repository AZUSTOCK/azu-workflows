# Meta / OG、PWA 與 SEO 檢查器 — 使用說明書

> 語言：[English](seo_inspector.md) | **繁體中文**

離線掃描靜態網站 HTML 社群標籤、PWA Manifest、Service Worker、`robots.txt` 與 `sitemap.xml` 的綜合檢查工具。

## 1. HTML 頁面與社群卡片分頁
- 檢查各頁 `<title>`、Description、Canonical、Open Graph（`og:*`）、Twitter Card 與本機 `og:image` 檔案是否存在。
- 直接載入本機圖片即時預覽 **X / Twitter** 與 **Discord** 分享卡片效果。
- 同步檢查 `robots.txt` AI 爬蟲防護規則、`sitemap.xml` 網址與磁碟檔案一致性、`404.html`、RSS Feed 與 `CNAME`。

## 2. PWA / Manifest 與 Service Worker 分頁
- 檢查 `manifest.json` / `site.webmanifest` 必備欄位、圖示實際存在與否，以及 `192x192`、`512x512` 與 `maskable` 標記。
- 偵測 `sw.js` / `service-worker.js`、註冊呼叫、快取名稱與靜態預快取清單是否缺檔。

## 3. CLI 用法
- 執行自動化檢查：
  `python tools/seo_inspector.py --root . --check`
- 輸出 JSON 報告：
  `python tools/seo_inspector.py --root . --check --json`
