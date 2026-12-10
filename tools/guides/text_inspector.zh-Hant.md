# 文字編碼與損毀檢查工具 使用說明書

> 語言：[English](text_inspector.md) | **繁體中文**

掃描專案內文字、程式碼、Markdown 與 JSON 檔案的編碼與結構異常，防止亂碼或格式損毀進入版本庫。

## 1. 檢查項目
- **編碼異常**：NUL 位元組、UTF-16 混碼、`U+FFFD` 替換亂碼、UTF-8 BOM 與不可見零寬字元。
- **格式與結構**：JSON 語法錯誤、失效的本機 Markdown 連結與未閉合的程式碼區塊（fence）。

## 2. 安全修復與 CLI
- 勾選項目點擊修復前會自動建立備份，支援檢視修復前後差異。
- 命令列用法：`python -m tools.text_inspector <目錄> [--fix]`。
