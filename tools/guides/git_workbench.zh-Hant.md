# Git 工作台使用指南

Git 工作台提供完整的日常 Git 與 GitHub CLI 操作介面，整合檔案總管、即時 Diff 與單段還原、直接 Commit/Push、分支樹視覺化、Tag 雲端同步、規則檔案雙向管理器、自動備份保護與底部互動終端機。

## 主要功能
- **工作區變更與三模式切換**：支援「清單」、「變更樹」與「檔案總管」三種檢視模式（可瀏覽整個儲存庫並即時預覽未變更檔案），並可直接在上方執行全選/取消全選暫存（Stage）、一鍵「全部暫存並提交（`git add -A && commit`）」、撰寫 Commit 訊息（附 `feat:`/`fix:`/`refactor:`/`docs:` 前綴快捷鈕與首行 `72` 字元提醒）、Commit 與 Push。
- **即時 Diff 與單段還原（AzuDiffUI）**：點選變更檔案可於右側檢視左右對比或單欄 Diff，支援針對單一變更區塊個別還原，或執行整檔「備份並還原」（還原前一律自動備份原檔至 `.azu-backups/git_discard/`）。
- **規則預覽與雙向管理器（`.gitignore` / `.gitattributes` / `.release_bundle.json`）**：
  - 採**左右可拖曳分割**版面：左側即時預覽真實專案檔案樹（含保留比例、預估體積、大檔 `>5MB` 與已追蹤卻被忽略的警告提示，點擊檔案可執行 `git check-ignore -v` 查明命中來源）。
  - 右側提供 **`積木模式` / `純文字` / `差異 (Diff)`** 三段切換：積木自動依 `# === 群組 ===` 折疊分群，支援**整組拖曳排序（可放於任意群組前／後）**、**單條規則跨群組拖曳（含直接拖入已收合群組）**、雙擊群組標題改名與雙擊規則行內修改、例外保留 `!` 切換、規則命中數篩選（`全部 / 有命中 / 0 命中`），以及 `.release_bundle.json` 一鍵套用預設範本。
  - 所有編輯皆先在草稿中即時預覽左側檔案樹，並可於「差異 (Diff)」頁籤核對增刪行，確認無誤後按 **儲存**（或 `Ctrl+S`）才寫入磁碟，也可隨時按 **還原** 回復磁碟內容。
- **暫存區管理（Stash）**：一鍵暫存工作區變更（支援包含未追蹤檔案與自訂說明），並可預覽 Stash Diff、套用（Apply）、彈出（Pop）或刪除（Drop）。
- **分支管理與分支樹**：建立新分支、切換本機分支、雙向合併（`← 合入目前` 與 `合進此分支 →`，衝突自動中止並還原）、安全清理已合併分支（`git branch -d`），並提供 Canvas 分支樹與 Commit 歷史 Diff 預覽。
- **Tag 管理與雲端同步**：左右分割顯示所有本機與遠端 Tag 狀態（`已同步` / `僅本機` / `僅雲端`），支援一鍵 `同步雲端 Tags`、點擊檢視 Tag 細項資訊、建立 Annotated Tag（`git tag -a`）、推送至遠端及安全刪除本機/遠端 Tag。
- **安全撤銷與 Revert**：僅對「尚未推送至遠端」的最後一筆提交提供軟撤銷（`git reset --soft HEAD~1`）；已推送的歷史則改用安全的 `git revert --no-edit`。
- **GitHub 操作、快速 PR 流程與細項彈窗**：整合 GitHub CLI（`gh`）安裝/登入/登出精靈、**快速 PR 與合併精靈**（四步驟整合 `add . & Commit` → `Push & 建立 PR` → 即時 CI 檢查輪詢與合併 → 切換回目標分支並 `git pull --ff-only`，右側附即時終端機輸出）、PR 列表即時顯示 Actions 建置/測試徽章、單一區塊專注檢視，以及 PR / Actions / Release / Secrets 點擊細項彈窗（立即顯示「在 GitHub 開啟」、Release/PR 支援 Markdown 預覽與複製、失敗 Actions Run 以兩段式背景載入失敗 Log）。
- **底部互動終端機與安全確認設定**：可折疊的底部安全終端機支援 `git` / `gh` 自動補全、快捷指令與執行後自動即時刷新畫面；中風險操作的「不再顯示確認提示」偏好可隨時於 Hub 右上角 **選單 → AzuWorkflows → 設定 → 確認提示** 還原。

## 命令列用法
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```
