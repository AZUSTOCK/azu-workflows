# Repo Docs Studio（README & LICENSE 生成器）— 使用說明書

> 語言：[English](repo_docs_studio.md) | **繁體中文**

自動偵測專案資訊，快速產生或非破壞局部更新 `README.md`（可選同步產出雙語 `README.zh-Hant.md`）與標準 SPDX `LICENSE` 授權檔案。

## 1. 核心功能
- **專案自動偵測**：自動讀取 `git remote`、`git config user.name`、`pyproject.toml`、`package.json`、`.github/workflows/*.yml`、最新 Git Tag 與既有 `README.md`／`LICENSE`（包含 SPDX 類型、版權作者與年份是否過期）。
- **混合式 SPDX 授權引擎**：內建離線 MIT 條款與 8 種常見 SPDX 授權結構化摘要（允許／條件／限制），並支援按需調用 GitHub Licenses API 取得完整標準條款且自動快取至 `~/.cache/azu_workflows/licenses/`。
- **模組化與非破壞局部更新**：可自由勾選與調整 README 區塊順序（標頭、Shields.io Badges、特色、快速開始、目錄樹、授權），開啟「僅更新標記區塊」時只更新 `<!-- azu:xxx:start -->`／`<!-- azu:xxx:end -->` 區間，完整保留既有手寫段落。
- **三視圖預覽與安全寫入**：寫入前可切換「即時渲染」、「原始碼」與「寫入前 Diff」（支援並排／逐行檢視），覆寫既有檔案前會自動備份至 `.azu-backups/`。

## 2. Hub 整合與獨立啟動
- 已掛載於主 Hub 與獨立 Project Hub（`/repo-docs-studio`），並接入「一鍵發布前總檢儀表板」的 `Docs & License` 檢核卡，發版前自動提醒缺檔或授權年份過期。
- 獨立啟動指令：
  `python tools/repo_docs_studio.py --root .`

## 進階流程與跨工具整合

- **視覺／原始碼雙模式編輯**：透過 `azuBindDualModeEditor` 在模組積木與原始 Markdown 間無縫切換，並附帶語法防呆保護。
- **跨工具交接接收**：支援自動接收來自 `release_bundle_studio`、`launcher_builder` 與 `embed_studio` 的專案目錄交接。
