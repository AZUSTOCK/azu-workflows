# AzuWorkflows UI 設計系統與模板統一原則指南

本指南為 AzuWorkflows 全套本機工具的 **UI 唯一真相來源（Single Source of Truth）**，區分為「初級設計（日常元件）」與「進階設計（複合互動與工作台模式）」。新增工具或修改現有介面時，應直接套用 `tools/base_ui.css` 與 `tools/shared_ui*.js` 既有元件，避免重複實作或造成跨工具視覺分裂。

> 即時元件展示可透過 Hub 右上角選單開啟 **`UI 元件預覽`（`tools/ui_kit.html`）**。

---

## 核心鐵律（所有工具無條件遵守）

1. **模板優先，禁止個案硬改**：所有通用外觀、防呆與裁切修正一律修在 `tools/base_ui.css` 或 `tools/shared_ui*.js`，不在單一工具用 `!important` 或覆寫核心 class 補洞。
2. **零硬編碼色碼**：禁止在工具 CSS 寫死暗色 hex（如 `#0d1117`、`#1e293b`、`#fff`）。一律使用 `base_ui.css` 語意 Token（`--bg`、`--panel`、`--panel-2`、`--panel-3`、`--border`、`--text`、`--muted`、`--accent`、`--ok`、`--warn`、`--err`），確保深／淺色主題自動一致。
3. **零 Emoji、零內嵌 SVG**：所有圖示一律使用 `data-svg="<key>"`（由 `shared_ui.js` 自動水合）或 `window.azuSvg(key, size)`。
4. **防抖動（Anti-Jitter）**：所有可捲動容器與頁面一律套用 `scrollbar-gutter: stable`（`base_ui.css` 已全域啟用），捲軸出現與消失不得造成畫面水平位移；固定高度欄位不得因文字長度或狀態切換造成按鈕跳動。
5. **靜態說明不佔主版面**：不隨狀態變動的教學與介紹一律寫進 `tools/guides/<tool>.md` 或按鈕的 `title` / `data-azu-tip`，主介面僅保留即時狀態、計數與操作前警示。
6. **多語系邊界**：`tools/shared_ui.js` 嚴禁出現字面 CJK 字元（由 `i18n_packs.json` 與 `azuTranslateText` 統一處理），新增字串須同步維持雙語／多語相容。

---

## 第一部：初級設計規範（Level 1 — 基礎版面、表單與回饋）

適用於一般工具頁、設定面板、掃描器與單頁檢視器。

### 1. 版面容器與間距
- **全寬留白**：所有工具採用全寬容器（`max-width: none; width: 100%`）與左右 `10px` 內距，禁止窄版置中浪費寬螢幕空間。
- **基礎結構**：
  - 頂部工具列：`.azu-topbar`（左側工具標題與狀態徽章，右側「使用說明書」、次要動作、主動作按鈕）。
  - 區塊卡片：`.azu-card` / `.card`（使用四層表面色 `--bg` → `--panel` → `--panel-2` → `--panel-3` 建立層次）。
  - 橫向排列：`.azu-row`（搭配 `gap` 與 `flex-wrap: wrap`）。
  - 精簡數據列：`.azu-stats.is-compact`（呈現 2–6 項核心計數）。

### 2. 按鈕階層（`.azu-btn`）
- **尺寸**：
  - `.azu-btn.xs`：行內微操作（清單列按鈕、卡片標頭快捷鍵）。
  - `.azu-btn.small`：工具列、篩選列與次級動作。
  - `.azu-btn`（預設）：頁面主動作與 Modal 確認鈕。
- **語意**：
  - 預設中性鈕：一般操作。
  - `.primary`：每個視覺區塊最多保留 1–2 個主動作，避免整排亮藍失焦。
  - `.danger`：刪除、強制覆寫、重置等破壞性操作，**必須**搭配 `window.azuConfirm(..., { danger: true })`。
  - `.azu-icon-btn`：純圖示鈕，**必須**提供 `title`（或 `data-azu-tip`）與 `aria-label`。
- **忙碌態鎖定**：非同步按鈕一律透過 `await window.azuWithBtnBusy(btn, '處理中…', async () => { ... })` 鎖定與還原，禁止手寫只改 `disabled` 卻漏掉 `finally` 還原的邏輯。

### 3. 表單與輸入控制
- **文字輸入**：單行與多行統一用 `.azu-input`。多行 `<textarea>` 會由 `azuEnhanceTextareas` 自動掛載右上角展開／收合鈕。
- **靜態下拉選單（`.azu-select`）**：
  - 所有原生 `<select>` **一律使用 `.azu-select`**，禁止對 `<select>` 套用 `.azu-input`。
  - **使用上限**：僅限 **≤ 6 個固定且不需搜尋的靜態選項**；若選項動態載入、超過 6 項或需要分組搜尋，必須改用進階的 `.azu-picker`。
- **自由輸入 + 快速建議**：需要允許自由輸入同時提供常用候選值時，使用 `<input class="azu-input" list="...">` 並呼叫 `window.azuSyncDatalist(listEl, values)`，不要手寫重複的 `<option>` 組裝迴圈。
- **勾選與開關**：核取方塊用 `.azu-check`、二元開關用 `.azu-switch`、篩選開關用 `.azu-toggle-pill`。

### 4. 頁籤、徽章、清單與表格
- **頁籤切換**：主分頁用 `.azu-tabs`，緊湊二態／三態切換用 `.azu-seg`。
- **狀態標記**：
  - 唯讀狀態用 `.azu-pill`（修飾 class：`.ok` / `.warn` / `.err` / `.info`）與 `.azu-badge`。
  - 可點擊篩選標籤用 `.azu-chip`。
- **清單與表格**：
  - 標準項目列表：`.azu-list` / `.azu-list-group` / `.azu-list-item`。
  - 無資料狀態：統一使用 `.azu-empty`，呈現單行置中引導文字。
  - 資料表：`.azu-table` 搭配 `window.azuBindTableSort()` 提供標題點擊排序。

### 5. 載入動畫、通知、對話框與剪貼簿
- **載入提示（統一波浪點點動畫）**：
  - 整頁初始化遮罩：`window.azuPageLoading(true, '載入工具中')`
  - 頂部浮動進度膠囊：`window.azuLoading(true, '載入資料')`（或直接用 `window.azuFetch()` 自動管理）
  - 局部區塊載入：`window.azuInlineLoading(el, true, '掃描中')`
  - 純文字載入狀態：只要文字符合進行中語句並以 `...` 或 `…` 結尾（如 `載入細項資訊中...`、`正在掃描…`、`Loading...`），`shared_ui.js` 的自動觀察器會自動升級為 `.azu-loading-dots` 動畫；若需手動組裝 HTML，使用 `window.azuLoadingHtml(label)`。
- **通知**：一律呼叫 `window.azuToast(message, isError)`。
- **確認與輸入**：一律使用 Top-Layer `<dialog>` 的 `await window.azuConfirm(msg, opts)` 與 `await window.azuPrompt(msg, opts)`，**禁止**使用瀏覽器原生 `alert()` / `confirm()` / `prompt()`。
- **剪貼簿**：一律使用 `window.azuCopyText(text)` 或 `window.azuCopyTextWithToast(text, okMsg)`（內建 `execCommand('copy')` 降級保護），禁止直接裸寫 `navigator.clipboard.writeText()`。

---

## 第二部：進階設計規範（Level 2 — 複合互動、工作台佈局與跨工具整合）

適用於多面板工作台（Git Workbench、Embed Studio、Version & Log Studio、Hub 等）。

### 1. 可搜尋分組下拉選單（`.azu-picker` + `azuBindSearchPicker` / `azuUpgradeSelectToPicker`）
- **適用場景**：分支切換、專案／編輯對象切換、版本清單、使用指南選擇、任何動態或 > 6 項的選擇器。
- **標準寫法**：
  - 自訂標記時，保留隱藏 `<select>` 作為 `backingSelect` 維持表單與事件相容，並透過 `window.azuBindSearchPicker(...)` 綁定。
  - 既有動態 `<select>` 若不想重寫 `innerHTML`／`value`／`selectedIndex`／`change` 監聽，直接呼叫 `window.azuUpgradeSelectToPicker(selectOrId, { compact, mono, minWidth, maxWidth, width, align })` 原地升級（`azuPopulateRepoSelect` 已內建自動升級，且 `azuLockRepoInputs` 會同步隱藏鎖定狀態下的外框）。
- **模板內建保障**：
  - 開啟時自動透過 `window.azuGetPortalHost(originEl)` 將彈出層 Portal 掛載至 `closest('dialog[open]')` 或 `document.body`（`position: fixed; z-index: 99990`），徹底避開卡片裁切與原生 `<dialog>` top-layer 遮擋，並於展開時自動抑制全域 Tooltip。
  - 自動處理視窗左右防溢出、接近底部向上翻轉、捲動／縮放即時重算、關閉後歸位與孤兒節點清理，以及鍵盤上下／`Enter`／`Esc` 操作。

### 2. 浮動動作選單與共用 Portal 工具（`.azu-menu-wrap` + `azuBindDropdownMenu`）
- **適用場景**：工具列「更多…」收斂、狀態卡點擊快速切換（如「目前分支」Popover）、群組型子頁籤選單。
- **互斥與共用 Portal 規範**：所有彈出選單與 Picker 皆透過 `azuRegisterPopover` 納入全域互斥管理；工具內若有客製浮動面板（例如積木樣式選單或行內抽屜），一律改用 `window.azuPortalPopover(anchorEl, popEl, { align, offset, openClass })` 與 `window.azuRestorePopover(ownerWrap, popEl, { openClass })`（搭配 `window.azuGetPortalHost()`）統一掛載、定位與歸位，禁止各別手寫 `position: fixed` 邊界計算。

### 3. 可拖曳分割視窗（`.azu-splitter` + `azuBindSplitter`）
- **適用場景**：主從式雙欄（左清單、右預覽／Diff／Step Log）或上下分欄（清單 + 終端機）。
- **版面鐵律**：
  - 兩側面板必須設定 `min-width: 0`（橫向分割）或 `min-height: 0`（縱向分割）並各自獨立 `overflow: auto`，確保內容不撐破外框且捲動隔離。
  - 透過 `data-azu-split-key` 記憶使用者拖曳比例至 `localStorage`，並支援雙擊分隔線重設預設寬度。

### 4. 可收合區塊（`details.azu-collapse` + `azuBindCollapse`）
- **適用場景**：GitHub Actions Jobs 步驟卡、提交訊息面板、進階選項折疊區。
- **版面鐵律**：
  - 在 `flex-direction: column` 捲動清單內，`base_ui.css` 已固定 `flex: 0 0 auto`，避免展開時被 Flexbox 壓扁。
  - `summary.azu-collapse-head` 保持標題靠左對齊、次要計數與狀態徽章靠右。
  - 高頻核心區（如工作區 Commit 區）折疊時應保留單行快捷條，避免使用者找不到展開入口。

### 5. 黏性工具列與主從互動守則
- **黏性條（`.azu-sticky-bar`）**：長清單頂部的搜尋框、狀態篩選 chip 與批次按鈕應置於 `.azu-sticky-bar`，捲動時維持可見。
- **再次點擊取消選取**：單選主從清單點擊已選取的項目時，應清除選取態並將右側預覽回復為預設空狀態提示。
- **捲動隔離與黏性避讓**：詳情檢視與積木跳轉應統一呼叫 `window.azuScrollCardIntoView(container, target, { align: 'start' | 'nearest' | 'center', padTop: 12 })`（預設 `stickyOffset: 'auto'` 會自動量測容器頂部的 sticky 工具列高度，亦支援手動指定 `stickyOffset`／`stickySelector`），**禁止**使用會連帶捲動外層頁面的原生 `scrollIntoView()`，也避免寫死固定 `padTop` 導致目標被黏性條裁切；含內部 `position: sticky; top: 0` 工具列的捲動容器（如 `.azu-block-wrap`、`.azu-list`）應同步宣告 `scroll-padding-top` 作為原生 Tab 焦點捲動的防線。

### 6. 積木卡片與拖曳排序（`.azu-block-*` + `azuBindPointerDrag`）
- 適用可重排欄位、規則清單或流程積木；`azuBindPointerDrag` 已內建拖曳時的滾輪自動捲動與幽靈預覽，禁止自行手寫 `HTML5 dragover` 造成跨瀏覽器異常。

### 7. 多步驟精靈與可記憶尺寸 Modal
- **引導式精靈**：跨步驟作業（PR 發布、簽章設定、Workflow 安裝、發版流程）統一使用 `window.azuOpenStepperModal()`，整合步驟進度徽章與即時串流終端機輸出。
- **大型檢視視窗**：需檢視長日誌或雙欄內容的 Modal（如 Actions Run Detail）應啟用 `resize` 並掛載 `window.azuPersistModalSize(modalEl, storageKey)`，確保 `.azu-modal-body` 使用 `flex: 1 1 auto; min-height: 0;` 不塌陷。

### 8. Hub 專案切換同步協議（`azuOnActiveRepo`）
- 所有可於 Hub iframe 內開啟的專案工具，必須同時處理兩個時機點：
  1. **初始化讀取**：載入專案清單後，讀取 `_pendingActiveRepoDir || localStorage.getItem('azu_hub_active_repo')` 並以 `window.azuNormPath()` 比對自動預選。
  2. **即時切換監聽**：註冊 `window.azuOnActiveRepo(dir => ...)`；若清單尚未載入完成須先暫存 `_pendingActiveRepoDir`，已載入時同步更新隱藏 `<select>` 與 `.azu-picker`（`picker.setValue(val, true)`）。

### 9. 安全儲存與統一 Diff 預覽（`AzuSaveGuard` + `AzuDiffUI`）
- 會寫回磁碟檔案的編輯工具，統一接入 `window.AzuSaveGuard`（真實差異比對、未儲存提示、`Ctrl+S` 先看 Diff 再確認寫入）。
- 檔案差異與還原區塊一律呼叫 `window.AzuDiffUI.renderFileDiffs()`，避免各工具自製不同風格的 `<pre>` Diff。

---

### 10. 語意區塊、浮動選取列與跨工具傳遞（`.azu-zone` / `shared_ui_widgets.js`）
- **語意區塊（`.azu-zone`）**：搭配 `is-info`、`is-ok`、`is-warn`、`is-err`、`is-accent` 呈現 3px 左側語意色條與柔和底色，內建 `min-width: 0` 與 `code` 自動斷行，適用於流程精靈步驟與狀態摘要。
- **底部浮動批次操作列（`azuCreateFloatingActionBar`）**：批次勾選工具在 `count > 0` 時呼叫 `.update(n)` 自動浮現底部置中操作列，支援 `.setActionDisabled(id, disabled)` 依條件動態啟停按鈕，且 `base_ui.css` 透過 `body:has(.azu-float-bar.is-open)` 自動預留底部 84px 捲動空間避免遮擋。
- **跨工具傳遞面板（`azuCreateHandoffDock`）**：固定於右下角 `bottom: 76px`（避開 Toast 與浮動列），搭配 `azuPublishHandoff()`、`azuConsumeHandoff()`、`azuBuildHandoffActions()`，以及 `azuInitRepoTool({ handoffTool, onHandoff })` 原生無競態交接初始化。

### 11. 視覺／原始碼雙模式編輯器（`azuBindDualModeEditor`）
- 支援同時提供積木／表單視覺編輯與原始碼編輯的工具（如 `repo_docs_studio`），統一使用 `.azu-dual-wrap` 搭配 `azuBindDualModeEditor(rootEl, { toRaw, fromRaw })`，切換回視覺模式時具備解析錯誤防呆保護。

## 第三部：元件選型決策速查表

| 需求情境 | 建議採用（初級 / 進階） | 禁止事項 |
|---|---|---|
| 2–6 個固定靜態選項 | **初級**：`<select class="azu-select">` | 對 `<select>` 套 `.azu-input` |
| > 6 項、動態清單或需搜尋／分組 | **進階**：`.azu-picker` + `azuBindSearchPicker` | 用超長原生 `<select>` 強塞 |
| 可自由輸入 + 常用建議值 | **初級**：`.azu-input` + `datalist` + `azuSyncDatalist` | 自寫非標準下拉浮層 |
| 收斂次要操作／快捷面板 | **進階**：`.azu-menu-wrap` + `azuBindDropdownMenu` | 手寫 `display: block` 不納入 `azuRegisterPopover` |
| 左清單右預覽／詳情 | **進階**：`.azu-splitter` + `azuBindSplitter` | 固定死 `px` 寬度且不可拖曳調整 |
| 步驟清單／折疊區塊 | **進階**：`details.azu-collapse` + `azuBindCollapse` | 手寫 `div` + `display: none` 折疊 |
| 破壞性操作確認 / 單行輸入 | **初級**：`azuConfirm()` / `azuPrompt()` | 原生 `confirm()` / `prompt()` |
| 複製文字到剪貼簿 | **初級**：`azuCopyText()` / `azuCopyTextWithToast()` | 裸寫 `navigator.clipboard.writeText()` |
| 非同步按鈕防連點 | **初級**：`azuWithBtnBusy(btn, '處理中…', fn)` | 手動改 `disabled` 忘記 `finally` 還原 |
| 載入中提示 | **初級**：`azuLoading()` / `azuLoadingHtml()` / 進行中語句 + `…` | 自造靜態 `...` 或重複寫 `@keyframes` |

---

## 第四部：新工具與改版自檢清單（Pre-Flight Checklist）

交付任何 UI 變更前，請逐項確認：

- [ ] **已引入共用樣式**：頁面載入 `base_ui.css` 與 `shared_ui.js`，無硬編碼暗色 hex、無 Emoji、無內嵌 SVG。
- [ ] **下拉選單合規**：所有 `<select>` 皆為 `.azu-select`；動態或高頻清單已升級為 `azuBindSearchPicker`。
- [ ] **防抖動檢查**：切換內容、展開折疊、捲軸出現／消失時，頁面與標題列無水平位移。
- [ ] **裁切檢查**：卡片（`.card`）或 Modal 內的彈出選單與 Picker 展開時不會被底邊或側邊裁切。
- [ ] **動畫點點檢查**：所有載入狀態皆顯示動態波浪點點，無殘留靜態 `...`。
- [ ] **專案同步檢查**：在 Hub 頂部切換專案時，工具會自動跟隨（含首次開啟與即時切換）。
- [ ] **鍵盤與可及性**：支援 `Esc` 關閉彈出層／Modal、表單控制保留統一 Focus Ring。
- [ ] **共用工具複用**：複製用 `azuCopyText`、確認用 `azuConfirm`、防連點用 `azuWithBtnBusy`、路徑正規化用 `azuNormPath`。
- [ ] **雙語與語系檢查**：`shared_ui.js` 零字面 CJK；切換 `zh-TW` / `en` / `ja` 無跑版或漏譯。
- [ ] **自動化測試通過**：執行 `python3 tests/run_tests.py`（含 `test_ui_standards` 與 `test_i18n`）全數綠燈。
