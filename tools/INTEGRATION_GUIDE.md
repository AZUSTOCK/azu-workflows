# AZUSTOCK `.bat` 模板、本機工具與版本接口協議指南

本指南整理 `AZUSTOCK/azu-workflows` 的 `.bat` 啟動器規範、HTML ↔ Python 智慧關閉與 UI 注入協議，以及跨專案版本監測通用接口，供主站（`azustock.github.io`）與各子專案整合對照。

## 1. `.bat` 啟動器標準協議

所有本機工具 `.bat` 統一採以下規範（可由 `version_engine.render_standard_bat()` 產生）：

```bat
@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 <target_script_or_module> %*
) else (
    python <target_script_or_module> %*
)
if errorlevel 1 pause
endlocal
```

### Windows 批次檔注意事項
- **禁止直接傳 `--root "%~dp0"`**：`%~dp0` 結尾必帶反斜線 `\`，在 Windows 命令列會形成 `\"` 跳脫引號。傳遞自身目錄時一律改用：
  ```bat
  for %%I in ("%~dp0.") do set "PROJECT_ROOT=%%~fI"
  ```
- **拖曳資料夾支援**：若要支援把資料夾直接拖曳到 `.bat`，目標 Python 入口的 `argparse` 需接受可選位置參數（例如 `pos_root`），不可只認 `--root`。
- **編碼與錯誤保留**：必備 `chcp 65001 >nul` 與 `set "PYTHONUTF8=1"`，並在結尾保留 `if errorlevel 1 pause` 方便看錯誤訊息。

## 2. HTML ↔ Python 智慧關閉協議（Smart Auto-Close）

本機 Web 工具（`init_workflow.py`、`embed_studio.py`、`studio_server.py`、`dev_panel.py`）皆遵循同一套多分頁智慧關閉協議：

### HTTP 端點
| Method & Path | Request JSON | 用途 |
| :--- | :--- | :--- |
| `POST /api/heartbeat` | `{ "visible": true\|false, "client_id": "<tab_id>" }` | 前端每 `2.5s`、切換分頁（`visibilitychange`）與回復（`pageshow`）時發送 |
| `POST /api/client-bye` | `{ "client_id": "<tab_id>" }` | 分頁關閉／離開（`pagehide` / `beforeunload`）透過 `navigator.sendBeacon` 發送 |
| `POST /api/shutdown` | `{}` | 使用者點擊「關閉工具」時立即停止背景伺服器 |

### 後端存活判定規則（`tools/tool_runtime.py`）
- **尚未有任何分頁連線**：啟動 `30s` 後自動關閉。
- **單一分頁存活條件**：
  - 收到該 `client_id` 的 `client-bye` 後寬限 `2.2s`（保留 `F5` 重整時間）；逾時視為該分頁已關閉。
  - 未收到 `client-bye` 時，前景分頁（`visible: true`）寬限 `15s`；背景分頁（`visible: false`）寬限 `1800s`（30 分鐘）。
- **多分頁保護**：只要仍有任一 `client_id` 存活，伺服器就保持運作；當所有開啟過的工具分頁皆關閉後，背景伺服器自動 `shutdown()` 並結束 `.bat`。

### 前端實作注意事項
- 若 HTML 由 `tool_runtime.inject_shared_ui()` 注入 `tools/shared_ui.js`，**禁止在 HTML 內重複撰寫 `startHeartbeat()`**，避免雙重心跳與重複 `sendBeacon`。
- 獨立專案若自建伺服器（例如主站 `tools/common/web_server.py`），務必監聽 `visibilitychange` 並帶入每個分頁唯一的 `client_id`。

## 3. 共用 UI 注入協議（`tools/shared_ui.js` & `tools/diff_ui.js`）

後端回傳 HTML 時呼叫 `tool_runtime.inject_shared_ui(html_bytes, ROOT)`，會在 `</head>` 前注入：
- `window.AZU_WF_SVGS`（來自 `tools/svgs.json`）、`window.azuSvg(key, size)`、`window.azuHydrateSvgs(root)`
- `window.AzuDiffUI`（`renderDiffHtml`、`renderFileDiffs`、`openDiffModal`）
- 自動綁定 `[data-svg]` 圖示水合、說明書彈窗與智慧關閉心跳

### HTML 預留掛載點（選用）
| 元素 ID / 屬性 | 用途 |
| :--- | :--- |
| `<span data-svg="book" data-size="14px"></span>` | 自動注入對應向量圖示（工具 HTML 維持零 Emoji、零手寫內嵌 `<svg>`） |
| `#openGuideBtn` / `#guideModal` / `#closeGuideBtn` / `#guideBody` | 自動綁定說明書開關並呼叫 `GET /api/guide` 渲染 Markdown |
| `#toolVersionPill` / `#guideVersionPill` | 自動呼叫 `GET /api/versions` 填入工具與指南版號 |

### `studio.html` 內嵌與獨立模式切換佔位符
- `__VLS_API_PREFIX__`：獨立模式為 `/api`，掛載在 `init_workflow.py` 下為 `/api/vls`。
- `__STUDIO_TOKEN__`：獨立模式注入隨機 `X-Studio-Token`，掛載模式為空字串。

## 4. 版本監測通用接口協議

系統內有兩層版本接口，整合時需留意結構差異：

### A. 跨專案標準合約（`schema_version: 1`）
來源：`scripts/version_log_studio/version_engine.py` 的 `resolve_project_versions(root_dir)` 或 CLI `python -m scripts.version_log_studio.studio_server --root <專案路徑> --versions-json`

```json
{
  "schema_version": 1,
  "project_name": "azustock.github.io",
  "site_version": "U1.7.6",
  "latest_tag": "U1.7.5",
  "in_git": true,
  "items": {
    "hub": {
      "name": "Azustock Tools Hub",
      "category": "tool",
      "version": "U1.7.5",
      "status": "released",
      "latest_tag": "U1.7.5",
      "paths": ["tools/launcher.py", "tools/launcher.html", "azustock_tools.bat"]
    }
  }
}
```

#### `status` 狀態語意
| `status` | 說明 |
| :--- | :--- |
| `released` | 追蹤路徑無未提交修改，且最後修改 commit 已被某語意化 Git Tag 收錄 |
| `pending_release` | 有新變更或未收錄於 Tag，且最新日誌版號大於最新 Tag（顯示當次待發版號 `<log_ver>`） |
| `dev` | 有未提交修改或領先最新 Tag（顯示 `<latest_tag>+dev`） |
| `snapshot` | 無 `.git` 或尚無 Tag 時，由靜態快照 `tools/tool_versions.json` 還原 |
| `missing` | 該項目設定的追蹤路徑在磁碟上全部不存在 |
| `fallback` | 無 `.git` 且無快照時回退至 `site_version` |

#### 外部專案（如主站）建議三段降級嫁接順序
1. 若本機可找到 `AZU_WORKFLOWS_DIR` 或上層 `../azu-workflows`（`../azu-workflow`），直接 import `resolve_project_versions(ROOT)`。
2. 找不到時讀取專案內的靜態快照 `tools/tool_versions.json`（保留在 Git 內，發版前點「產出快照」更新）。
3. 最後回退讀取根目錄 `version.json`。

### B. AzuWorkflows 自身工具列 `/api/versions`
來源：`tools/tool_runtime.py` 的 `resolve_repo_versions(ROOT, targets)`，回傳格式為：
```json
{
  "base_version": "v0.0.2",
  "targets": {
    "tool": { "version": "v0.0.2", "status": "released", "label": "v0.0.2 (abc1234)" },
    "guide": { "version": "v0.0.2", "status": "released", "label": "v0.0.2 (abc1234)" }
  }
}
```
前端讀取時一律從 `v.targets.tool` 與 `v.targets.guide` 取值（`shared_ui.js` 已相容）。

## 5. 日誌與封存目錄協議

- **三種版面皆支援**：`nested`（`logs/vX.Y/vX.Y.Z/`）、`folder`（`logs/U1.7.6/`）、`file`（`logs/v1.0.0.md`）。
- **封存目錄不忽略、持續追蹤**：可於設定檔或工作台自訂 `archive_dir`（如 `_archive`、`_archived`、`archive`、`old`、`history`、`legacy` 或任意容器名），僅 `_template/` 與 `.` 開頭目錄不納入追蹤。
- **Git 路徑編碼**：所有本機 Git 查詢皆須加 `-c core.quotepath=false` 與 UTF-8 編碼，避免中文檔名比對失效；項目路徑一律以相對於 repo root 的 `/` 路徑儲存（不含前導 `./` 或 `/`）。

## 6. 通用 Hub 模板與「新建工具」4 步標準設定 SOP

`tools/hub.html` + `tools/hub_config.json` 提供與主站 `launcher.html` 一致的鍵盤導覽、Keep-Alive 多 iframe（已開啟工具互切零重載）與載入遮罩，並同時支援兩種工具啟動模式：
- **`mode: "route"`（預設）**：同伺服器內部路徑（如 `/wizard`、`/embed-studio`、`/version-log`）。
- **`mode: "subprocess"`**：獨立 Python 模組（指定 `module`、`base_args`，Hub 會透過 `/api/hub/start-tool` 動態分配 port 並帶 `--port <p> --no-open` 啟動，關閉工具或 Hub 時自動回收子行程）。

### 新建一個工具的 4 步標準流程
1. **建立工具模組（`tools/<tool_id>/`）**：
   - Python 入口接受 `--port` 與 `--no-open`（並尊重 `AZUSTOCK_NO_BROWSER=1`）。
   - HTML 透過共用層注入 `svgs.json` 與 `shared_ui.js`（維持零 Emoji、零內嵌 `<svg>`，切勿在子頁面重複寫 `startHeartbeat()`；在 iframe 內時自動由外層 Hub 負責心跳）。
   - 主題同步相容 `azu-theme` 與 `azu-tool-theme` 兩種 `postMessage` 事件。
2. **註冊到 `hub_config.json`**：
   - 在 `tools[]` 新增一筆設定（`id`、`num`、`name`、`tag`、`desc`、`mode`、`url` 或 `module`、`paths`）；CLI 指令放 `tasks[]`；文件放 `guides[]`。
3. **加入版本追蹤**：
   - 在版本工作台點「自動掃描推薦項目」加入 `tools/<tool_id>`，必要時設定 `exclude_paths`（如 `*.md, tests/*`）。
   - 外部專案（如 `azustock.github.io`）透過 `tools/common/version_bridge.py` 呼叫 `resolve_project_versions(ROOT, use_cache=True)`，無 `azu-workflows` 時自動降級讀取 `tools/tool_versions.json`。
4. **產生 `.bat` 與建置期快照同步**：
   - 子資料夾啟動檔使用 `render_standard_bat("-m tools.<tool_id>.<tool_id>", chdir_rel="..\\..")`。
   - 建置腳本呼叫 `sync_version_snapshot_for_build(ROOT)`：僅當 `logs/` 最新版號大於最新 Git Tag 時才更新 `tools/tool_versions.json`，平常開發不汙染工作目錄。

### Version & Log Studio 建置動作接口（Build Action Hook）
若希望在版本＆發版日誌工作台右上角直接執行專案建置腳本（例如主站的 `generate_projects.py`），有兩種零重複接入方式（優先序由高到低）：
1. **顯式宣告（`.azuworkflows/.azu_versions.json`，向下相容 `tools/.azu_versions.json` → `extensions.build_actions`）**：以陣列宣告 `id`、`label`、`desc`、`cmd`（傳給 `sys.executable -u` 的參數清單），並可選填 `env_key`、`default_mode` 與 `modes`（`[{value, label}]`）。
2. **自動銜接（`.azuworkflows/hub_config.json`，向下相容 `tools/hub_config.json` → `tasks[]`）**：若未設定 `extensions.build_actions`，引擎會自動橋接 `id == "build"` 或標記 `"vls_expose": true` 的 Hub 任務，並自動轉換其 `option_select` 選項。
- **安全性與自動同步**：`POST /run-action` 採嚴格白名單驗證（僅允許執行專案設定檔宣告的 `action_id` 與 `mode`，並阻擋跳脫 repo root 的腳本路徑），執行完成後自動清除版本快取並重整工作台狀態。
- **單庫鎖定隔離**：在目標專案的 Project Hub（`project_hub.py`）開啟工作台時，`/api/vls/managed-projects` 會回傳 `locked: true`，前端自動隱藏跨庫下拉選單與「切換資料夾…」按鈕並顯示唯讀專案標籤；僅 `azu-workflows` 本庫 Hub 允許同時操作多專案。

## 7. 一鍵建立新工具與 `tools/_azu_base/` 自動同步

使用 `tools/tool_scaffolder.py`（或在 Workflow 安裝精靈展開「建立新工具模板」）即可在任意目標專案產生只含客製邏輯的新工具：

```bash
python -m tools.tool_scaffolder "<目標專案路徑>" --id my_tool --name "My Tool" --port 8780
```

- **寫入共用底座**：自動複製 `tools/_azu_base/`（`tool_runtime.py`、`base_ui.css`、`shared_ui.js`、`shared_ui_widgets.js`、`shared_ui_layout.js`、`shared_ui_modals.js`、`diff_ui.js`、`svgs.json`、`i18n_packs.json`），讓目標專案在無 `azu-workflows` 或 Download ZIP 下仍可獨立執行。
- **客製骨架極簡化**：`tools/<id>/<id>.py` 僅需呼叫 `serve_tool(HTML_PATH, root_dir=ROOT, on_get=..., on_post=...)`（約 25 行），HTML 自動注入 `base_ui.css`、`window.azuToast`、`window.azuLoading`、`data-svg` 與智慧關閉。
- **底座自動追蹤升級**：只要目標專案含有 `tools/_azu_base/`，`init_workflow` 就會自動偵測底座是否有新版本，並在「預覽差異」／「同步」中一併顯示 diff 與備份升級。

### `tools/_azu_base/manifest.json` 版本清單協議
每次透過工具模板建置器建立或同步共用底座時，會自動寫入確定性版本清單 `tools/_azu_base/manifest.json`：
```json
{
  "schema": 1,
  "source": "AZUSTOCK/azu-workflows",
  "base_version": "v0.0.2-dev",
  "files": {
    "tool_runtime.py": "<sha256-12>",
    "base_ui.css": "<sha256-12>",
    "shared_ui.js": "<sha256-12>",
    "diff_ui.js": "<sha256-12>",
    "svgs.json": "<sha256-12>"
  }
}
```
- 掃描目標專案時會比對 `manifest.json` 與各檔內容，顯示「目前底座版號 → 最新版號」與異動檔案數。
- 所有建立、覆寫或更新底座操作均採「差異預覽（`AzuDiffUI`）→ 確認後自動備份至 `.azu-backups/scaffolder_<timestamp>/` → 寫入」流程，並支援從建置器直接預覽差異並還原備份。

## 8. 統一測試執行器與 `azucout` 報表橋接

`tests/run_tests.py` 提供與主站一致的結構化測試報表：
- 優先載入已安裝於目前 Python 環境的 `azucout` 套件，使用 `stage()`、`timer()`、`table()` 輸出分模組通過／略過／失敗／錯誤與耗時統計。
- 若執行環境尚未安裝 `azucout`，自動降級至零依賴內建引擎維持相同報表版面。
- 在 Hub 內執行「執行全部單元測試」時，`hub_server.py` 會傳入 `PYTHONUTF8=1`、`FORCE_COLOR=1`，前端自動將 ANSI 色碼安全渲染為彩色輸出。

## 9. 統一暫存、真實差異判定與 `Ctrl+S` 差異預覽儲存協議（`AzuSaveGuard`）

透過 `tools/_azu_base/diff_ui.js`（由 `tool_runtime.serve_tool()` 自動注入），AzuWorkflows 與所有使用共用底座模板的追蹤庫工具皆可直接呼叫全域 `window.AzuSaveGuard` 與 `window.AzuDiffUI`。

### 核心行為規範（所有本機工具一致遵守）
1. **未確認前皆為暫存**：使用者在畫面上的任何輸入、Undo／Redo、拖拉或草稿套用都只停留在前端暫存狀態，**絕不靜默寫入磁碟**。
2. **「尚未儲存」僅依真實差異判定**：透過基準快照比對（`currentSnapshot !== cleanSnapshot`）決定是否顯示未儲存提示；即使有操作歷史（Undo／Redo），只要內容回到與磁碟完全一致，未儲存提示必須自動熄滅。
3. **儲存／`Ctrl+S` 必經前後差異比對框**：按下「儲存」鈕或 `Ctrl+S`（macOS 為 `Cmd+S`）時，統一開啟 `AzuDiffUI` 前後差異比對視窗（支援選配視覺預覽摘要 + 行級 Unified Diff 分頁）；無真實變動時不寫檔並以 Toast 告知；按「取消（維持暫存）」保留編輯內容不寫入；按「確認儲存」後才呼叫寫檔 API 並呼叫 `tracker.markClean()`。

### 前端標準接口（`window.AzuSaveGuard`）

| 方法 | 用途 | 參數說明 |
| :--- | :--- | :--- |
| `AzuSaveGuard.createTracker(opts)` | 建立真實差異追蹤器 | `getSnapshot(): string`（回傳目前待存內容快照）、`onDirtyChange(dirty: boolean)`；回傳 `{ markClean, sync, isDirty, getCleanSnapshot }` |
| `AzuSaveGuard.bindCtrlS(handler)` | 攔截全域 `Ctrl+S` / `Cmd+S` | 阻止瀏覽器另存網頁並呼叫 `handler`（包含輸入框焦點狀態） |
| `AzuSaveGuard.confirmAndSave(opts)` | 計算差異並彈出比對確認框 | `title`、`subtitle?`、`previewHtml?`、`files`（或 `getFiles()`，每筆可給 `{ rel_path, old_text, new_text }` 或已算好的 `diff_text`）、`confirmLabel?`、`emptyMessage?`、`onConfirm()` |
| `AzuDiffUI.buildLocalDiff(oldText, newText, relPath)` | 純前端產生標準 Unified Diff | 回傳 `{ rel_path, status, has_changes, added, removed, diff_text }` |

### 追蹤庫客製工具接入範例（直接複製使用）
只要目標專案已透過工具模板建置器導入 `tools/_azu_base/`，在客製工具 HTML 內即可直接串接：

```js
// 1. 建立基準快照追蹤器（將所有會寫入磁碟的欄位序列化為同一份快照）
const tracker = window.AzuSaveGuard.createTracker({
  getSnapshot: () => JSON.stringify(currentData, null, 2) + '\n',
  onDirtyChange: (dirty) => {
    dirtyPill.style.display = dirty ? 'inline-flex' : 'none';
  },
});

// 載入磁碟資料後標記基準點（此時 dirty = false）
tracker.markClean();

// 任何輸入、Undo、Redo 後呼叫 sync()，只有真實內容不同才亮起未儲存提示
inputEl.addEventListener('input', () => tracker.sync());

// 2. 儲存動作統一經由前後差異比對框確認
async function saveWithPreview() {
  const nextText = JSON.stringify(currentData, null, 2) + '\n';
  await window.AzuSaveGuard.confirmAndSave({
    title: '儲存設定前差異比對',
    previewHtml: '<strong>預覽摘要：</strong>確認下方變更後寫入磁碟',
    files: [{ rel_path: 'config/my_tool.json', old_text: tracker.getCleanSnapshot(), new_text: nextText }],
    confirmLabel: '確認儲存',
    onConfirm: async () => {
      await fetch('/api/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: nextText });
      tracker.markClean(nextText);
      window.azuToast('已儲存');
    },
  });
}

// 3. 綁定按鈕與 Ctrl+S
saveBtn.onclick = saveWithPreview;
window.AzuSaveGuard.bindCtrlS(saveWithPreview);
```

## 10. 統一頁面載入遮罩與 Fetch 載入提示模板（`azuPageLoading` / `azuLoading` / `azuFetch`）

`tools/_azu_base/shared_ui.js` 內建與主站 `launcher.html` 一致的半透明毛玻璃遮罩與波浪動態點（`.azu-loading-dots`），支援深／淺色主題與多筆請求併發計數：

| API | 使用時機 | 效果 |
| :--- | :--- | :--- |
| `window.azuPageLoading(true / false, label)` | 頁面初始化、切換專案、跨專案大量掃描 | 顯示全區毛玻璃遮罩（同主站 `.loading-mask`），防止載入期間誤觸 |
| `window.azuLoading(true / false, label)` | 單筆預覽、儲存、草稿產生等局部作業 | 顯示頂部中置懸浮載入膠囊（帶波浪點），不遮擋編輯視線 |
| `window.azuFetch(url, opts)` | 所有 JSON API 呼叫 | 自動序列化 `body`、自動顯示／關閉載入提示（`mask: true` 走全區遮罩，預設走輕量膠囊，`label: false` 靜音）、失敗自動跳統一錯誤 Toast |

```js
// 局部資料請求（自動顯示懸浮膠囊＋失敗自動 Toast）
const data = await window.azuFetch('/api/items', { method: 'POST', body: { id: 'demo' }, label: '讀取項目' });

// 整頁重載或耗時掃描（自動顯示全頁毛玻璃遮罩）
const full = await window.azuFetch('/api/scan', { label: '掃描專案目錄', mask: true });
```

## 11. 共用介面多語系（`window.AZU_UI_STRINGS`，選用）

`tools/_azu_base/` 中的 `shared_ui.js` 與 `diff_ui.js` 預設使用純英文介面字串，以確保被複製到公開／英文專案時不含硬編碼中文；若本機工具 HTML 想顯示繁體中文（或其他語言），可在載入共用腳本前於 `<script>` 定義 `window.AZU_UI_STRINGS` 覆寫對應鍵值（例如 `loading`、`confirmSave`、`cancelKeepStaged`、`diffTitle`、`close`、`status_added`、`status_modified` 等）。

## 12. `.azuworkflows/` 集中託管目錄協議

外部專案可將向 **AzuWorkflows** 借用的設定檔、記錄檔與託管工具集中放置於專案根目錄的 `.azuworkflows/` 資料夾，與專案自有腳本（`tools/`）清楚分離：
- **解析順序（`tools/tool_runtime.py`）**：`resolve_azu_file(root, filename)` 優先讀取 `<root>/.azuworkflows/<filename>`，找不到時自動向下相容讀取 `<root>/tools/<filename>`（或根目錄舊路徑）。
- **寫入路徑**：`resolve_azu_write_path(root, filename)` 若 `.azuworkflows/` 已存在則寫入 `.azuworkflows/`，否則沿用既有位置，確保既有專案無痛相容。
- **適用檔案**：`hub_config.json`、`.azu_versions.json`、`.azu_lib_manifest.json`、`site_preview.py`、`site_preview_shell.html`、`TOOL_SETUP_GUIDE.md`。

## 13. 統一 Top-Layer `<dialog>` 確認與輸入視窗（`azuConfirm` / `azuPrompt`）

`tools/shared_ui.js` 內建基於原生 HTML `<dialog>` Top-Layer（`showModal()`）的非阻塞式確認與輸入介面，供所有工具取代瀏覽器原生 `window.confirm()` / `window.prompt()`：
- **`await window.azuConfirm(message, opts)`**：顯示帶深／淺色主題同步與多語系按鈕的確認視窗，回傳 `Promise<boolean>`（支援 `title`、`confirmLabel`、`cancelLabel`、`danger` 樣式）。
- **`await window.azuPrompt(message, opts)`**：顯示單行輸入視窗，回傳 `Promise<string | null>`（支援 `title`、`defaultValue`、`placeholder`、`confirmLabel`、`cancelLabel`）。
- 由於使用原生 `<dialog>` Top-Layer，即使在既有遮罩或全螢幕 Modal 上方開啟，也能保持正確層級與鍵盤焦點（`Enter` 確認、`Esc` 取消）。


## UI 排版與互動守則（Wave 49）
1. **靜態說明不佔版面**：不會隨狀態變動的介紹文字一律移入 `tools/guides/<tool>.md`（或改掛標題/按鈕 `title` tooltip），僅保留即時動態狀態、計數與操作前警示。
2. **全寬 10px 留白與統一元件**：所有工具採用全寬容器（`max-width: none; width: 100%`）與左右 `10px` 內距，並統一使用 `tools/base_ui.css` 的 `.azu-list` / `.azu-list-group` / `.azu-list-item` / `.azu-icon-btn` / `.azu-stats.is-compact`。
3. **主從清單支援再次點擊取消選取**：單選清單點擊已選取項目時須清除選取態並回復右側預覽預設提示；`diff_ui.js` 捲動僅操作內部容器，禁止使用會連帶捲動外層頁面的 `scrollIntoView()`。
4. **完整設計系統與初／進階元件選型**：詳見 [`tools/UI_DESIGN_GUIDE.md`](UI_DESIGN_GUIDE.md)（繁體中文版：`tools/UI_DESIGN_GUIDE.zh-Hant.md`），即時視覺預覽請開啟 `tools/ui_kit.html`。
