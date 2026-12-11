# i18n Studio — Localization Dictionary & Extension Guide

This guide explains the frontend localization architecture of **AzuWorkflows**, the schema of `tools/i18n_packs.json`, unified display defaults, and how to extend support to additional locales (such as Japanese `ja`).

## 1. Architecture Overview (Zero CJK in Reusable Core)

* **Reusable core (`_azu_base/`) stays English-only**: `tools/shared_ui.js`, `tools/diff_ui.js`, `tools/tool_runtime.py`, and `tools/i18n_studio.py` contain no hardcoded CJK strings; `tool_runtime.inject_shared_ui()` automatically detects and injects `tools/i18n_packs.json`.
* **English (`en`) default on first launch**: Local tools default to English on first open. Users can switch live between `English (EN)` and `繁體中文` via Hub `Menu ▾ → Language` (or the floating language toggle in standalone mode), synced across iframes via `localStorage` and `postMessage` without reloading.

## 2. `tools/i18n_packs.json` Schema

| Section | Purpose |
| :--- | :--- |
| `zh_to_en` | Exact-match translation map for static UI text, placeholders, tooltips, buttons, and toasts (automatically strips `[N] ` index prefixes). |
| `zh_to_en_patterns` | Regex rule array `[pattern, replacement, optionalFixedLang]` for dynamic strings containing numbers, versions, or file paths. |
| `shared_ui_zh` / `shared_ui_ja` | Locale string overrides for shared components (`shared_ui.js`, `diff_ui.js`). |
| `display_defaults` | Per-entry fixed display language (`phrases` / `shared`, `"en"` or `"zh"`) without deleting translations. |
| `policy` (optional) | Global display policy and locale registry: `default_display` (`"auto"` / `"en"` / `"zh"`), `locales` (active), and `planned_locales` (e.g. `["ja"]`). |

## 3. Working in i18n Studio

1. **Unified Display Policy**: Choose a global display rule above the dictionary (follow user switcher, force English, or force Traditional Chinese); individual rows can override with Follow / Fixed EN / Fixed ZH without deleting translations.
2. **Scan Missing**: Click **Scan Missing** to statically inspect all tool HTML pages (including nested JS template literals), shared JS, scaffolder templates, `tools/hub_config.json`, and `tools/.azu_versions.json`, then add uncovered strings in one click.
3. **Bidirectional Live Lookup & Jump**: Search by Chinese or English; press `Enter` or click **Locate** to jump directly to and highlight the matching row.
4. **Empty-Field Fallback**: If one language is left blank, the non-empty language is displayed automatically; clearing all languages on the same row is prevented.
5. **Safe Save (`Ctrl+S`)**: Every save previews a Unified Diff first and writes an automatic backup to `tools/.backups/` (keeping the latest 5 backups).

## 4. Adding a New Locale (e.g. Japanese `ja`)

`_normalize_packs()` already preserves extensible locale keys, so enabling a new locale takes just three steps:
1. Add `zh_to_ja` and `zh_to_ja_patterns` in `tools/i18n_packs.json` (`shared_ui_ja` is already reserved) and move `"ja"` from `policy.planned_locales` to `policy.locales`.
2. Add the `ja` branch in `_normLang()` and `azuApplyI18n()` inside `tools/shared_ui.js` to read `packs.zh_to_ja` / `packs.zh_to_ja_patterns`.
3. Add a `日本語` option to Hub's `Menu ▾ → Language` menu.
