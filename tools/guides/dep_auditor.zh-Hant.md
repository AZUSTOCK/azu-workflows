# Workflow 與依賴版本稽核器 — 使用說明書

> 語言：[English](dep_auditor.md) | **繁體中文**

掃描 `.github/workflows/*.yml` 的 GitHub Actions 版本（含內部 Reusable Workflow）以及 Python／Node 依賴清單。

## 1. 核心功能
- 偵測常見官方 Action（如 `actions/checkout`、`actions/setup-python`、`actions/setup-node`）的過舊主版本與未鎖定 `@main` / `@master` 風險。
- 針對可安全升級的 Action 提供一鍵更新至建議主版本。
- 同步彙整 `pyproject.toml`、`requirements*.txt` 與 `package.json` 的依賴項目，並支援匯出 Markdown／JSON 報告。

## 2. CLI 與 CI 用法
- 於 CI 檢查是否有過舊或風險 Action 引用：
  `python tools/dep_auditor.py --root . --check`
- 輸出 JSON 報告：
  `python tools/dep_auditor.py --root . --check --json`
