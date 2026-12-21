# i18n Studio — Localization Dictionary & Extension Guide

This guide explains the frontend localization architecture of **AzuWorkflows**, the schema of `tools/i18n_packs.json`, unified display defaults, external project phrase-table editing, and how to add new locales.

## 1. Architecture Overview (Zero CJK in Reusable Core)

* **Reusable core (`_azu_base/`) stays English-only**: `tools/shared_ui.js`, `tools/shared_ui_widgets.js`, `tools/shared_ui_layout.js`, `tools/shared_ui_modals.js`, `tools/diff_ui.js`, `tools/tool_runtime.py`, and `tools/i18n_studio.py` contain no hardcoded CJK strings; `tool_runtime.inject_shared_ui()` automatically detects and injects `tools/i18n_packs.json`.
* **English (`en`) default on first launch**: Local tools default to English on first open. Users can switch live between `English (EN)`, `繁體中文 (zh-Hant)`, and `日本語 (ja)` via Hub `Menu ▾ → Language` (or the floating language toggle in standalone mode), synced across iframes via `localStorage` and `postMessage` without reloading.

## 2. `tools/i18n_packs.json` Schema

| Section | Purpose |
| :--- | :--- |
| `zh_to_en` | Exact-match translation map for static UI text, placeholders, tooltips, buttons, and toasts (automatically strips `[N] ` index prefixes). |
| `zh_to_en_patterns` | Regex rule array `[pattern, replacement, optionalFixedLang]` for dynamic strings containing numbers, versions, or file paths. |
| `en_to_ja` / `en_to_<code>` | Unified English-pivot translation tables for Japanese and any additional locale `<code>` (keyed by English string from `zh_to_en` so all non-ZH locales share one canonical pivot). |
| `shared_ui_zh` / `shared_ui_ja` | Locale string overrides for shared components (`shared_ui.js`, `diff_ui.js`). |
| `display_defaults` | Per-entry fixed display language (`phrases` / `shared`, e.g. `"en"`, `"zh"`, `"ja"`) without deleting translations. |
| `policy` (optional) | Global display policy and locale registry: `default_display` (`"auto"` / `"en"` / `"zh"` / `"ja"`), `locales` (active, default `["en", "zh", "ja"]`), and `planned_locales`. |

## 3. Working in i18n Studio

1. **Unified Display Policy**: Choose a global display rule above the dictionary (follow user switcher, force English, or force Traditional Chinese); individual rows can override with Follow / Fixed EN / Fixed ZH without deleting translations.
2. **Scan Missing**: Click **Scan Missing** to statically inspect all tool HTML pages (including nested JS template literals), shared JS, scaffolder templates, `.azuworkflows/hub_config.json` (or `tools/hub_config.json`), and `.azuworkflows/.azu_versions.json` (or `tools/.azu_versions.json`), then add uncovered strings in one click.
3. **Bidirectional Live Lookup & Jump**: Search by Chinese or English; press `Enter` or click **Locate** to jump directly to and highlight the matching row.
4. **Empty-Field Fallback**: If one language is left blank, the non-empty language is displayed automatically; clearing all languages on the same row is prevented.
5. **Safe Save (`Ctrl+S`)**: Every save previews a Unified Diff first and writes an automatic backup to `tools/.backups/` (keeping the latest 5 backups).
6. **Switch Target Project**: Use the top-bar project switcher (`target_dir`) to edit another repository's localization files directly from **i18n Studio**.

## 4. Built-in Trilingual Support, Adding Locales & External Projects

- **Built-in `en` / `zh-Hant` / `ja`**: English, Traditional Chinese, and Japanese are built in across `tools/i18n_packs.json`, `tools/shared_ui.js`, and the Hub language menu.
- **Adding Another Locale**: Click **`+ Add Language`** inside **i18n Studio** to register a new locale code (e.g. `ko`, `fr`). The studio initializes its translation columns and updates `policy.locales` automatically.
- **External Project Phrase Tables (`phrase_table_js` / `phrase_table_json`)**: **i18n Studio** auto-detects external repositories that store a JSON phrase table either as a standalone `.json` file or embedded inside a `.js` file wrapped in marker comments (for example, AzuSVG's `src/js/draw_svg_i18n.js`):

```js
const PHRASES = /* AZU_I18N_PHRASES_START */ {
  "Save": { "zh-Hant": "儲存", "ja": "保存" }
} /* AZU_I18N_PHRASES_END */;
```

When editing an external phrase table, **i18n Studio** preserves all surrounding JavaScript code, shows a Unified Diff before writing, and creates an automatic backup in the target repository.
