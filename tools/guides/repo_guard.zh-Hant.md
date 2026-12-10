# 儲存庫安全與原圖檢查工具（Repository Guard）使用說明書

> 語言：[English](repo_guard.md) | **繁體中文**

唯讀掃描 Git 儲存庫，防止敏感憑證、本機備份與高解析原圖意外被提交或推送。

## 1. 檢查項目
- 誤追蹤的備份資料夾（`.backups/`、`.azu-backups/`）、本機狀態檔、`.env` 與私鑰。
- 疑似 API 金鑰／Token（僅標示位置，不外洩原文）與超過門檻的大檔案。
- 自訂禁用檔名／原圖規則（如 `*_ori.*`、`*_raw.*`、`*.psd`、`originals/`）。

## 2. 規則共用與快速處理
- 可將規則儲存至專案根目錄的 **`.repo_guard.json`**，讓本機 GUI、CLI 與 GitHub Actions CI 共用同一套標準。
- 提供一鍵寫入 `.gitignore`（附差異確認與備份）及複製 `git rm --cached` 指令（僅取消 Git 追蹤，不刪除本機檔案）。
- 命令列用法：`python -m tools.repo_guard <目錄> [--gui]`。
