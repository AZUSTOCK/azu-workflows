# Git 工作台使用指南

Git 工作台提供完整的日常 Git 與 GitHub CLI 操作介面，整合檔案總管、即時 Diff 與單段還原、直接 Commit/Push、分支樹視覺化、Tag 雲端同步、規則檔案雙向管理器、深度 Git 操作與儲存庫洞察、自動備份保護與多終端機工作列。

## 主要功能
- **工作區變更、背景自動 Fetch 與 Pull 智慧修復**：支援「清單」、「變更樹」與「檔案總管」三種檢視模式（可瀏覽整個儲存庫並即時預覽未變更檔案），內建即時檔名搜尋、`M / A / D / U` 狀態與暫存範圍篩選、視窗聚焦自動重整、一鍵「全部暫存並提交（`git add -A && commit`）」、撰寫 Commit 訊息（附 `feat:`/`fix:`/`refactor:`/`docs:` 前綴、`+ Scope` 依暫存路徑自動推斷、首行 `72` 字元提醒與草稿自動保存）、Commit 與 Push。啟動、重整或切換專案時會於背景執行節流靜默 `git fetch --prune`（亦提供獨立 `↻` Fetch 按鈕）以維持 `↓ Pull`／`↑ Push` 狀態即時；若 `↓ Pull` 因分支分歧無法 fast-forward，會自動引導 `--rebase` 或同步精靈修復。
- **即時 Diff、忽略空白與單段還原（AzuDiffUI）**：點選變更檔案可於右側檢視左右對比或單欄 Diff（支援忽略空白 `-w` 與 Hunk 局部暫存），支援針對單一變更區塊個別還原，或執行整檔「備份並還原」（還原前一律自動備份原檔至 `.azu-backups/git_discard/`）。
- **規則預覽與雙向管理器（`.gitignore` / `.gitattributes` / `.release_bundle.json`）**：
  - 採**左右可拖曳分割**版面：左側即時預覽真實專案檔案樹（含保留比例、預估體積、大檔 `>5MB` 與已追蹤卻被忽略的警告提示，點擊檔案可執行 `git check-ignore -v` 查明命中來源）。
  - 右側提供 **`積木模式` / `純文字` / `差異 (Diff)`** 三段切換：積木自動依 `# === 群組 ===` 折疊分群，支援**整組拖曳排序（可放於任意群組前／後）**、**單條規則跨群組拖曳（含直接拖入已收合群組）**、雙擊群組標題改名與雙擊規則行內修改、例外保留 `!` 切換、規則命中數篩選（`全部 / 有命中 / 0 命中`），以及 `.release_bundle.json` 一鍵套用預設範本。
  - 所有編輯皆先在草稿中即時預覽左側檔案樹，並可於「差異 (Diff)」頁籤核對增刪行，確認無誤後按 **儲存**（或 `Ctrl+S`）才寫入磁碟，也可隨時按 **還原** 回復磁碟內容。
- **暫存區管理（Stash）**：一鍵暫存工作區變更（支援包含未追蹤檔案與自訂說明），並可預覽 Stash Diff、套用（Apply）、彈出（Pop）或刪除（Drop）。
- **本地／遠端分支管理與分支樹**：以標籤切換「本地分支」與「遠端分支」，支援建立與切換分支、雙向合併（`← 合入目前` 與 `合進此分支 →`，衝突自動中止並還原）、遠端分支一鍵**檢出追蹤**（`git checkout --track -b`）與直接刪除、刪除本地分支或清理已合併分支時可選填同步刪除遠端分支（`git push origin --delete`），內建主要分支保護（預設保護 `main`／`master`／`develop`／`gh-pages` 與遠端預設分支，並可在各 Repo 分支列一鍵切換保護／取消保護，設定寫入本地 `.git/config`），並提供 Canvas 分支樹與 Commit 歷史 Diff 預覽。
- **Tag 管理與雲端同步**：左右分割顯示所有本機與遠端 Tag 狀態（`已同步` / `僅本機` / `僅雲端`），支援一鍵 `同步雲端 Tags`、點擊檢視 Tag 細項資訊、建立 Annotated Tag（`git tag -a`）、推送至遠端及安全刪除本機/遠端 Tag。
- **安全撤銷與 Revert**：僅對「尚未推送至遠端」的最後一筆提交提供軟撤銷（`git reset --soft HEAD~1`）；已推送的歷史則改用安全的 `git revert --no-edit`。
- **GitHub 操作、多帳號切換與擴充管理**：
  - 頂部顯示 GitHub 登入頭像徽章與 **多帳號 `gh` 切換選單**，並內建 `gh` 安裝／登入／登出精靈與 3 步驟 **Wiki 檢查** 進度彈窗。於 Hub 頂部 `@帳號 ▾` 選單可直接點 **＋ 登入其他 GitHub 帳號…**（或在終端機快速指令點 `gh auth login`）登入多個帳號，點一次 **綁定 Git HTTPS 憑證（`gh auth setup-git`）** 後，切換帳號時 HTTPS `git push`／`fetch` 即會自動跟隨目前作用中帳號（專案 Commit 作者仍獨立由「進階工具 → 遠端與設定」控管）。
  - 整合 4 步驟 **快速 PR 與合併精靈**（`add . & Commit` → `Push & 建立 PR` → 即時 CI 檢查輪詢與合併 → 同步目標分支）、**PR Diff & Checks 檢視與 PR Review（Comment / Approve / Request Changes）**、**Issues**、**Actions Workflow 與 Variables**（含僅列出支援 `workflow_dispatch` 的手動觸發選單、背景自動輪詢、檢視彈窗即時更新、重跑／取消與兩段式失敗 Log 載入）、**Release**、**Secrets**、**Repo Meta／重新命名庫／Topics／Pages／Token Scopes** 與 **Branch Protection（分支保護規則）** 檢視。
- **多終端機側邊欄與常用指令片段**：可折疊的底部安全終端機支援多終端機分頁（新增／切換／關閉與背景未讀輸出提示點）、`git` / `gh` 自動補全、**自訂常用指令片段（Saved Snippets）** 儲存與一鍵執行，以及執行後自動即時刷新畫面。基於安全限制，內建終端機僅允許執行 `git`、`gh` 與 `winget install --id GitHub.cli`（並阻擋 `git -c` 與 `--config-env`/`--exec-path`/`--upload-pack`/`--receive-pack` 等執行旗標）；中風險操作的「不再顯示確認提示」偏好可隨時於 Hub 右上角 **選單 → AzuWorkflows → 設定 → 確認提示** 還原。

## 進階工具操作指南

### 兩點比較
用於比對任意兩個分支、Tag（Release）或 Commit SHA 之間的變更差異（等同 `git diff base..head`）。
1. 點擊「基準 Ref」與「目標 Ref」輸入框，從分類選單選擇 **常用 / 分支 / 標籤 (Release)**，或直接貼上 Commit SHA。
2. 按「開始比較」檢視 Commit 清單、增刪行數統計，並點選左側檔案查看單檔 Diff。

### 單檔 Blame
逐行追查檔案中每一行最後是由哪一筆 Commit 與作者修改，並支援將單檔一鍵還原至該歷史版本。
1. 在路徑欄輸入或從自動補全清單選擇專案內相對路徑（也可從「工作區變更」點擊檔案直接跳轉）。
2. 指定版本 Ref（預設 `HEAD`）後按「檢視 Blame」，即可逐行檢視或點右側「還原」。

### Reflog 時光機
檢視本機 `HEAD` 的所有移動紀錄，適合在誤刪分支或誤執行 Reset 後快速救回提交。
- **從此建分支（最安全）**：直接從該紀錄建立新分支並切換過去，不會覆蓋目前進度。
- **Soft Reset**：只移動 `HEAD`，保留暫存區與工作區所有變更。
- **Mixed Reset**：移動 `HEAD` 並取消暫存，但保留工作區檔案修改。
- **Hard Reset**：強制將暫存區與工作區重置至該 Commit，**未提交的修改會遺失**。

### 遠端與設定
集中管理專案的遠端 Remote（支援一鍵 `HTTPS ↔ SSH` 協定切換）與 `.git/config` 本機覆寫設定。
- 若欄位留空代表沿用全域 `git config`；卡片上方會顯示目前生效的全域預設作者與 `credential.helper` 憑證助手狀態。
- 切換 `gh CLI` 帳號不會自動覆寫本機 Commit 作者；若需替特定專案指定不同署名，可在此填寫 `user.name` 與 `user.email` 並儲存。

### Patch・子模組・Worktree
- **Patch 匯出與套用**：將工作區或已暫存變更匯出為 `.patch` 檔分享，或在套用前先執行 **Dry-run 檢查** 確認無衝突。
- **Submodule 子模組**：檢視 `.gitmodules` 狀態並一鍵初始化與同步全部子模組。
- **Worktree 多工作樹**：在同一份儲存庫建立額外工作目錄同時開發不同分支，不需反覆 Stash 切換。

### Bisect 二分除錯
透過二分搜尋法快速定位引入 Bug 的那一筆 Commit：
1. 填入「已知有問題 Ref（預設 `HEAD`）」與「已知正常 Ref（例如舊版 Tag 或 Commit SHA）」，點擊 **開始 Bisect**。
2. 測試目前自動檢出的中間 Commit：正常點 **標記 Good**、有問題點 **標記 Bad**、無法測試點 **Skip**。
3. 重複數次即可自動定位出第一個引入問題的 Commit；完成後點擊 **結束並還原** 回到原分支。

### 衝突・Rebase・Hooks
- **區塊級衝突解決器**：遇到合併衝突時，可逐段比對「目前 (Current)」與「傳入 (Incoming)」，針對每個衝突區塊選擇保留目前、採用傳入或兩者保留，確認後自動寫回並 `git add`。
- **未推送 Commit 視覺化 Rebase**：針對尚未 Push 的提交，支援上下調整順序、選擇 `pick` / `squash` / `reword` / `drop`，不需手動編輯終端機 todo 檔；若過程發生衝突會自動中止並還原。
- **Pre-commit Hooks 一鍵管理**：可勾選在 `git commit` 前自動執行 `Repo Guard`、`Text Inspector` 或單元測試；若偵測到使用者既有的自訂 Hook，不會未經確認直接覆蓋。

### 單檔歷史・簽章・洞察
- **單檔追蹤歷史（`git log --follow`）**：輸入或選取檔案路徑即可跨更名追蹤完整歷史 Commit，並支援一鍵還原該檔案至指定歷史版本（`git checkout <sha> -- <file>`）。
- **SSH / GPG Commit 簽章設定**：檢視與設定專案本機的 `commit.gpgsign`、`gpg.format` 與 `user.signingkey`，並自動掃描 `~/.ssh/*.pub` 公鑰供快速選取。
- **`.git` 大檔健檢與維護**：串流掃描整個歷史紀錄中佔用空間前 20 大的物件，並提供一鍵 `git gc --prune=now` 與 `git fsck --no-dangling` 維護操作。
- **90 天 Repo Insights**：單次串流統計最近 90 天每日提交頻率、作者貢獻分布與 Top 15 異動熱點檔案。

## 命令列用法
```bash
python tools/git_workbench.py --root /path/to/repo
python tools/git_workbench.py --check --json --root /path/to/repo
```

## 從 0 建庫與 Clone 遠端庫

隨時可點擊頂部列的 **新建 / Clone** 按鈕：
- **從 0 建庫（0→1）**：自動建立尚不存在的本機資料夾、執行 `git init -b <分支>`、套用基礎 `.gitignore`、建立首筆 Commit，並可直接在步驟 4 透過 `gh repo create` 建立 Private / Public GitHub 雲端儲存庫並綁定 `origin` 首次推送。
- **Clone 遠端庫**：貼上 HTTPS / SSH 遠端網址並指定目標路徑（可選指定分支或 `--depth 1` 淺複製），完成後自動切換目標並載入 Git 工作台。

## Actions Workflow 觸發條件速查
「手動觸發」下拉選單僅顯示有宣告 `workflow_dispatch` 的工作流（不含僅自動執行的 `CI`）：

| Workflow | 自動觸發條件 | 手動觸發 |
| --- | --- | --- |
| **CI**（`ci.yml`） | `push`／`pull_request` 至 `main`（或由發版流程呼叫） | 否 |
| **Release & Discord Notify**（`release.yml`） | `push` 至 `main` 且改動 `logs/**`，或 Release 正式發布（`release: published`） | 是 |
| **Publish Python package**（`pypi-publish.yml`） | 僅於 Release 正式發布（`release: published`）時執行 | 是（`build-only`／`testpypi`／`pypi`） |
| **Wiki Sync**（`wiki-sync.yml`） | `push` 至 `main` 且改動 `tools/**/*.md` 或 `README.md` | 是 |

- 執行中的 Run 於列表（每 15 秒）與檢視彈窗（每 8 秒）皆會自動即時更新，並在完成或達到安全上限後自動停止。
