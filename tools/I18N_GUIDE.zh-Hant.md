# i18n Studio 多語系對照與擴充指南

本指南說明 **AzuWorkflows** 的前端多語系架構、`tools/i18n_packs.json` 資料格式、統一顯示設定，以及未來擴充新語系（如日文 `ja`）的標準作法。

## 1. 架構概覽（守住 Reusable 層零中文）

* **共用程式碼（`_azu_base/`）維持純英文**：`tools/shared_ui.js`、`tools/diff_ui.js`、`tools/tool_runtime.py` 與 `tools/i18n_studio.py` 不含硬編碼中文；`tool_runtime.inject_shared_ui()` 會自動偵測並注入 `tools/i18n_packs.json`。
* **首次預設英文（`en`）**：所有本機工具首次開啟預設以英文顯示；使用者可在 Hub 頂部 `Menu ▾ → Language`（或獨立開啟工具時的右下角 語系切換鈕）即時切換 `English (EN)` 與 `繁體中文`，並透過 `localStorage` 與 `postMessage` 跨 `iframe` 同步，不重載頁面。

## 2. `tools/i18n_packs.json` 欄位說明

| 區塊 | 用途 |
| :--- | :--- |
| `zh_to_en` | 精確文字對照表（靜態文字、placeholder、title、按鈕與 Toast）。支援自動剝離 `[N] ` 編號前綴。 |
| `zh_to_en_patterns` | 正則規則陣列 `[pattern, replacement, optionalFixedLang]`，用於含動態數字／版號／路徑的字串。 |
| `shared_ui_zh` / `shared_ui_ja` | 共用元件（`shared_ui.js`、`diff_ui.js`）的各語系介面字串覆寫表。 |
| `display_defaults` | 單一詞條的固定顯示語言（`phrases` / `shared`，值為 `"en"` 或 `"zh"`），不刪除詞條即可固定呈現特定語言。 |
| `policy`（選用） | 統一顯示策略與語系註冊表：`default_display`（`"auto"`／`"en"`／`"zh"`）、`locales`（目前啟用語系）與 `planned_locales`（預留擴充，如 `["ja"]`）。 |

## 3. 在 i18n Studio 中的操作流程

1. **統一顯示設定**：在字典卡片上方可選擇全站統一策略（跟隨使用者切換、統一以英文顯示、或統一以繁體中文顯示）；個別詞條則可在每列右側下拉選單設為「跟隨切換 / 固定 EN / 固定 繁中」，**不會破壞或刪除既有翻譯**。
2. **掃描未翻譯中文（Scan Missing）**：點右上角掃描鈕會靜態分析所有工具 HTML、共用 JS、腳手架範本與 `hub_config.json`，列出尚未覆蓋的中文字串並支援一鍵加入。
3. **雙向即時測試與定位**：支援輸入中文或英文雙向查詢，命中後按 `Enter` 或點「定位到該列」會自動切換分頁並捲動高亮該詞條。
4. **留空自動降級規則**：任一詞條若只填單一語言（另一語言留空），系統會自動以有填內容的語言呈現，並禁止將同一列的所有語言同時清空。
4. **安全存檔（`Ctrl+S`）**：套用前一律彈出前後 Unified Diff 預覽，寫入前自動備份至 `tools/.backups/` 並保留最近 5 份。

## 4. 未來擴充新語系（例如日文 `ja`）

`_normalize_packs()` 已保留任意語系擴充鍵，未來要正式啟用日文（或其他語系 `<code>`）時，**不需重寫核心架構**，只需三步：
1. 在 `tools/i18n_packs.json` 補上 `zh_to_ja`、`zh_to_ja_patterns`（`shared_ui_ja` 已預留）並將 `"ja"` 從 `policy.planned_locales` 移入 `policy.locales`。
2. 在 `tools/shared_ui.js` 的 `_normLang()` 與 `azuApplyI18n()` 補上 `ja` 分支讀取 `packs.zh_to_ja` / `packs.zh_to_ja_patterns`。
3. 在 Hub 的 `Menu ▾ → Language` 補上一顆 `日本語` 選項即可全站生效。
