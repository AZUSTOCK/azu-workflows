# Git 工作台使用指南

Git 工作台提供完整的日常 Git 與 GitHub CLI 操作介面，整合檔案總管、即時 Diff 與單段還原、直接 Commit/Push、分支樹視覺化、自動備份保護與底部互動終端機。

## 主要功能
- **工作區變更與三模式切換**：支援「清單」、「變更樹」與「檔案總管」三種檢視模式（可瀏覽整個儲存庫並即時預覽未變更檔案），並可直接在上方執行全選/取消全選暫存（Stage）、撰寫 Commit 訊息（附 `feat:`/`fix:`/`refactor:`/`docs:` 前綴快捷鈕與首行 `72` 字元提醒）、Commit 與 Push。
- **即時 Diff 與單段還原（AzuDiffUI）**：點選變更檔案可於右側檢視左右對比或單欄 Diff，支援針對單一變更區塊個別還原，或執行整檔「備份並還原」（還原前一律自動備份原檔至 `.azu-backups/git_discard/`）。
- **加入忽略（.gitignore）**：將檔案加入 `.gitignore`；若檔案已在 Git 追蹤索引中，系統會先跳出確認再解除追蹤（`git rm --cached`，保留本機實體檔案）。
- **暫存區管理（Stash）**：一鍵暫存工作區變更（支援包含未追蹤檔案與自訂說明），並可預覽 Stash Diff、套用（Apply）、彈出（Pop）或刪除（Drop）。
- **分支管理與分支樹**：建立新分支、切換本機分支、安全清理已合併分支（`git branch -d`），並提供 Canvas 分支樹與 Commit 歷史 Diff 預覽。
- **Tag 管理**：列出本機 Tag、建立 Annotated Tag（`git tag -a`）、推送單一 Tag 至遠端，以及安全刪除本機 Tag（`git tag -d`）。
- **安全撤銷與 Revert**：僅對「尚未推送至遠端」的最後一筆提交提供軟撤銷（`git reset --soft HEAD~1`）；已推送的歷史則改用安全的 `git revert --no-edit`。
- **GitHub 操作與底部終端機**：整合 GitHub CLI（`gh`）Issue / PR / Actions 操作與登入引導，並內建可折疊的底部安全終端機（支援 `git` / `gh` 指令自動補全、`help`、`cls`/`clear`）。

## 命令列用法
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```
