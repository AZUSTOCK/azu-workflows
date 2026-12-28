# 圖片裁切與尺寸工具 使用說明書

> 語言：[English](image_tool.md) | **繁體中文**

純瀏覽器端離線執行的圖片裁切、等比縮放、多格式匯出與 Favicon / App Icon 一鍵打包工具，圖片不會上傳至任何遠端伺服器。

## 1. 主要功能
- **拖放匯入**：支援 PNG、JPEG、WebP、SVG（自動高解析度點陣化並保留原始向量檔）、GIF、BMP 與 AVIF。
- **裁切與縮放管線**：支援自由裁切、固定長寬比鎖定、像素尺寸調整與邊界留白／夾限模式。
- **多格式匯出與參數預設**：可輸出 PNG、JPEG 或 WebP 並調整壓縮品質，支援將常用裁切參數匯出／匯入 JSON。
- **Favicon / App Icon 一鍵打包（`Favicon` 分頁／`?tab=favicon`）**：直接由目前裁切區產出多尺寸 `favicon.ico`（16／32／48 px）、`favicon.svg`（原檔為 SVG 時自動附帶）、`favicon-32x32.png`、`apple-touch-icon.png`（180×180，可填實心底色避免 iOS 透明變黑）、PWA `icon-192.png` 與 `icon-512.png`、`site.webmanifest` 及可直接複製的 HTML `<head>` 片段，並一鍵打包為 `favicon-bundle.zip`。

## 2. 獨立啟動
- 可於 Hub 內開啟，或執行 `python -m tools.image_tool` 獨立啟動。
