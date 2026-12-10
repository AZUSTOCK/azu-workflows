# WebP 批次轉檔工具 使用說明書

> 語言：[English](webp_converter.md) | **繁體中文**

多核心平行將目錄內的 PNG／JPG／JPEG 批次轉換為 WebP 格式（需安裝 `requirements-optional.txt` 中的 `Pillow`）。

## 1. 安全保護規則
- **原圖自動保護**：自動略過檔名結尾為 `_ori`（不分大小寫）的檔案與資料夾，不會誤跳過 `origin`、`original` 等一般單字。
- **EXIF 方向校正與備份**：轉檔前自動套用 EXIF 旋轉校正；若覆寫既有檔案，會先備份至 `.azu-backups/`。

## 2. 使用方式
- 在介面選擇目錄、調整畫質與選填版權 EXIF 欄位後，可先預覽掃描清單再執行批次轉檔。
- 命令列用法：`python -m tools.webp_converter <目錄> [--scan-only] [--gui]`。
