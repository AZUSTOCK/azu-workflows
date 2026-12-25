# SVG 圖示工作台 — 使用說明書

> 語言：[English](svg_studio.md) | **繁體中文**

集中管理 `svgs.json` 圖示清冊的視覺化工作台，搭配零內嵌 `<svg>` 規範使用。

## 1. 核心功能
- 視覺化瀏覽 `tools/svgs.json` 內的所有圖示 Key，支援多尺寸（`16px`、`28px`、`48px`）即時預覽。
- 自動追蹤 HTML／JS 中的 `data-svg` 引用出處，標出未使用的 Key 與斷裂參照。
- 貼上原始 SVG 即可自動清理註解與固定寬高、並轉換為 `currentColor` 以便隨深淺色主題變色。
- 一鍵移除未使用 Key，並支援複製 Markdown 或下載 JSON 稽核報告。

## 2. CLI 與 CI 用法
- 檢查未使用或斷裂引用（有異常時回傳非 0 狀態碼）：
  `python tools/svg_studio.py --root . --check`
- 輸出 JSON 稽核報告：
  `python tools/svg_studio.py --root . --check --json`

## 安全寫入保護

- **儲存前 Diff 預覽**：新增或修改 SVG 圖示寫入註冊檔前統一經由 `AzuSaveGuard` 顯示前後差異並確認後寫入；刪除與改名引用亦具備 `azuConfirm` 二次確認。
