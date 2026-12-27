# WebP 批次轉檔工具 使用說明書

> 語言：[English](webp_converter.md) | **繁體中文**

多核心平行將目錄內的 PNG／JPG／JPEG 批次轉換為 WebP 格式（需安裝 `requirements-optional.txt` 中的 `Pillow`）。

## 1. 安全保護規則
- **原圖自動保護**：自動略過檔名結尾為 `_ori`（不分大小寫）的檔案與資料夾，不會誤跳過 `origin`、`original` 等一般單字。
- **EXIF 方向校正與備份**：轉檔前自動套用 EXIF 旋轉校正；若覆寫既有檔案，會先備份至 `.azu-backups/`。

## 2. 使用方式
- 在介面選擇目錄、調整畫質與選填版權 EXIF 欄位後，可先預覽掃描清單再執行批次轉檔。
- 命令列用法：`python -m tools.webp_converter <目錄> [--scan-only] [--gui] [--exclude-glob <pattern>]`（可重複傳入 `--exclude-glob` 略過自訂路徑或檔名）。

## 進階流程與跨工具整合

- **底部浮動選取列**：勾選待轉檔圖片後自動浮現快捷列，可一鍵批次轉檔、開啟流程精靈或送往其他媒體工具。
- **流程精靈**：整合轉檔參數／原圖保護檢核、清單確認與批次轉檔執行。
- **跨工具交接**：支援接收來自 `media_pipeline`、`exif_inspector`、`image_tool` 的目錄交接，並可反向將結果目錄送往其他媒體工具。
