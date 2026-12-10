# 圖片 EXIF 與版權檢查工具 使用說明書

> 語言：[English](exif_inspector.md) | **繁體中文**

離線掃描專案內的 JPEG、PNG、WebP 與 SVG 圖片，檢查隱私中繼資料（GPS、相機資訊、EXIF／XMP）與版權簽章（`XPAuthor`／`XPComment`）。

## 1. 掃描與篩選
- 選擇專案目錄後點擊掃描，可依狀態（含 GPS／敏感 EXIF／僅版權／乾淨）與路徑關鍵字即時篩選。
- 點選單張圖片可展開檢視完整中繼資料欄位。

## 2. 安全清理與保留版權
- 清理前會自動將原檔備份至 `.azu-backups/`，不覆寫無法復原的資料。
- 可勾選「保留版權欄位」在清除 GPS 與裝置資訊的同時保留 `Artist`／`Copyright` 署名。
