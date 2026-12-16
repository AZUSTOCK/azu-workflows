# 外連與死鏈巡檢工具 — 使用說明書

> 語言：[English](link_checker.md) | **繁體中文**

支援平行 HTTP 驗證的外部死鏈巡檢工具，同時提供本機網頁介面與 CI 命令列模式。

## 1. 核心功能
- 掃描 Markdown（自動略過程式碼區塊）、JSON 字串與選配 HTML 的 `href`/`src` 外部連結。
- 支援快速 **Dry-run**（僅彙整唯一網址、不發送請求）與實際平行連線檢查（自動 `HEAD` 失敗降級 `GET` 並重試暫時性錯誤）。
- 可依 **失效 Broken**、**警告 403/429**、**正常 OK** 篩選，支援單條連結即時重試與匯出 Markdown／JSON 報告。
- 在該行加上 `link-check: ignore` 即可刻意略過指定連結。

## 2. CLI 與 GUI 用法
- 啟動本機網頁介面：
  `python tools/link_checker.py . --serve`
- 執行嚴格 CI 檢查：
  `python tools/link_checker.py . --include-html --strict`
