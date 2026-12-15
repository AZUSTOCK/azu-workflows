# Git 工作台使用指南

Git 工作台提供日常最常用的進階 Git 操作，搭配即時 Diff 預覽與自動備份保護機制，避免誤刪未提交的修改。

## 主要功能
- **暫存區管理（Stash）**：一鍵暫存工作區變更（支援包含未追蹤檔案與自訂說明），並可預覽 Stash Diff、套用（Apply）、彈出（Pop）或刪除（Drop）。
- **分支切換與清理**：建立新分支、切換本機分支，並只允許安全刪除已合併的分支（使用 `git branch -d`，不強制刪除未合併變更）。
- **提交歷史與 Diff 預覽**：檢視近期提交紀錄、遠端推送狀態與完整變更內容（`git show --stat --patch`）。
- **Tag 管理**：列出本機 Tag、建立 Annotated Tag（`git tag -a`）、推送單一 Tag 至遠端，以及安全刪除本機 Tag（`git tag -d`）。
- **附帶備份的還原檔案**：還原已修改或已暫存的檔案至 `HEAD`（`git checkout HEAD --`）前，系統會先自動備份原檔至 `.azu-backups/git_discard/`。
- **安全撤銷與 Revert**：僅針對「尚未推送至遠端」的最後一筆提交提供軟撤銷（`git reset --soft HEAD~1`）；已推送的歷史則改用安全的 `git revert --no-edit`。
- **加入忽略並取消追蹤**：將規則寫入 `.gitignore`，並可選擇執行 `git rm --cached` 解除索引追蹤（保留本機檔案不刪除）。

## 命令列用法
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```
