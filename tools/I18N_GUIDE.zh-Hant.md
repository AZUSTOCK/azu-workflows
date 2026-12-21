# i18n Studio 多語系對照與擴充指南

本指南說明 **AzuWorkflows** 的前端多語系架構、`tools/i18n_packs.json` 資料格式、統一顯示設定、外部專案詞條表編輯，以及新增語系的標準作法。

## 1. 架構概覽（守住 Reusable 層零中文）

* **共用程式碼（`_azu_base/`）維持純英文**：`tools/shared_ui.js`、`tools/shared_ui_widgets.js`、`tools/shared_ui_layout.js`、`tools/shared_ui_modals.js`、`tools/diff_ui.js`、`tools/tool_runtime.py` 與 `tools/i18n_studio.py` 不含硬編碼中文；`tool_runtime.inject_shared_ui()` 會自動偵測並注入 `tools/i18n_packs.json`。
* **首次預設英文（`en`）**：所有本機工具首次開啟預設以英文顯示；使用者可在 Hub 頂部 `Menu ▾ → Language`（或獨立開啟工具時的右下角 語系切換鈕）即時切換 `English (EN)`、`繁體中文 (zh-Hant)` 與 `日本語 (ja)`，並透過 `localStorage` 與 `postMessage` 跨 `iframe` 同步，不重載頁面。

## 2. `tools/i18n_packs.json` 欄位說明

| 區塊 | 用途 |
| :--- | :--- |
| `zh_to_en` | 精確文字對照表（靜態文字、placeholder、title、按鈕與 Toast）。支援自動剝離 `[N] ` 編號前綴。 |
| `zh_to_en_patterns` | 正則規則陣列 `[pattern, replacement, optionalFixedLang]`，用於含動態數字／版號／路徑的字串。 |
| `en_to_ja` / `en_to_<code>` | 統一以英文為樞紐（English Pivot）的日文與擴充語系對照表（以 `zh_to_en` 的英文為鍵值，讓所有多語系共用單一對照基準）。 |
| `shared_ui_zh` / `shared_ui_ja` | 共用元件（`shared_ui.js`、`diff_ui.js`）的各語系介面字串覆寫表。 |
| `display_defaults` | 單一詞條的固定顯示語言（`phrases` / `shared`，如 `"en"`、`"zh"`、`"ja"`），不刪除詞條即可固定呈現特定語言。 |
| `policy`（選用） | 統一顯示策略與語系註冊表：`default_display`（`"auto"`／`"en"`／`"zh"`／`"ja"`）、`locales`（目前啟用語系，預設 `["en", "zh", "ja"]`）與 `planned_locales`。 |

## 3. 在 i18n Studio 中的操作流程

1. **統一顯示設定**：在字典卡片上方可選擇全站統一策略（跟隨使用者切換、統一以英文顯示、或統一以繁體中文顯示）；個別詞條則可在每列右側下拉選單設為「跟隨切換 / 固定 EN / 固定 繁中」，**不會破壞或刪除既有翻譯**。
2. **掃描未翻譯中文（Scan Missing）**：點右上角掃描鈕會靜態分析所有工具 HTML、共用 JS、腳手架範本、`.azuworkflows/hub_config.json`（或 `tools/hub_config.json`）與 `.azuworkflows/.azu_versions.json`（或 `tools/.azu_versions.json`），列出尚未覆蓋的中文字串並支援一鍵加入。
3. **雙向即時測試與定位**：支援輸入中文或英文雙向查詢，命中後按 `Enter` 或點「定位到該列」會自動切換分頁並捲動高亮該詞條。
4. **留空自動降級規則**：任一詞條若只填單一語言（另一語言留空），系統會自動以有填內容的語言呈現，並禁止將同一列的所有語言同時清空。
5. **安全存檔（`Ctrl+S`）**：套用前一律彈出前後 Unified Diff 預覽，寫入前自動備份至 `tools/.backups/` 並保留最近 5 份。
6. **切換外部專案**：透過頂部專案切換器（`target_dir`），可直接在 **i18n Studio** 內開啟並編輯其他專案的語系檔。

## 4. 內建三語支援、新增語系與外部專案整合

- **內建英／繁中／日文**：`en`、`zh-Hant` 與 `ja` 已完整內建於 `tools/i18n_packs.json`、`tools/shared_ui.js` 與 Hub 語系選單。
- **新增其他語系**：在 **i18n Studio** 介面點擊 **`+ 新增語系（+ Add Language）`** 即可註冊新語系代碼（如 `ko`、`fr`），工具會自動建立對應欄位並更新 `policy.locales`。
- **外部專案詞條表模式（`phrase_table_js` / `phrase_table_json`）**：**i18n Studio** 會自動偵測外部專案的獨立 `.json` 詞條表，或內嵌於 `.js` 並以標記註解包夾的標準 JSON 區塊（例如 AzuSVG 的 `src/js/draw_svg_i18n.js`）：

```js
const PHRASES = /* AZU_I18N_PHRASES_START */ {
  "Save": { "zh-Hant": "儲存", "ja": "保存" }
} /* AZU_I18N_PHRASES_END */;
```

儲存外部專案詞條表時，工具會完整保留標記外的 JavaScript 程式碼、顯示 Unified Diff 差異預覽，並自動於目標專案建立備份。
