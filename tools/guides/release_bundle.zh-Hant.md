# 發版壓縮包工作台使用指南

發版壓縮包工作台讓你可以視覺化編輯 `.release_bundle.json` 打包規則、預覽收錄與排除檔案及各資料夾體積佔比、一鍵產出 ZIP 與 `SHA256SUMS.txt`，並可直接透過 `gh` CLI 建立 GitHub Draft Release。

## 主要功能
- **即時收錄與體積分析**：打包前先看清楚收錄／排除檔案數、原始總大小、資料夾體積排行與最大檔案清單。
- **打包變體預設與快速排除**：一鍵切換 **完整版** 與 **精簡版**（自動排除 `tests/`、`.github/`、`docs/`、`tools/guides/`、`dist/`），並可自由開關常見排除規則（`*.map`、`*.log` 等）。
- **產出 ZIP 與合併校驗碼**：依 `{repo}-{tag}.zip` 模板打包，支援包一層根目錄、自動寫入 `version.json`，以及將同目錄所有變體 ZIP 一併寫入 `SHA256SUMS.txt`。
- **建立 GitHub Draft Release**：打包完成後可直接將產出的 ZIP 與 `SHA256SUMS.txt` 作為附件上傳至 GitHub 草稿發版（需本機已安裝並登入 `gh` CLI）。

## 命令列用法
```bash
python tools/release_bundle.py --root /path/to/repo
python tools/release_bundle.py --check --json --root /path/to/repo
```

## 進階流程與安全保護

- **儲存前 Diff 預覽**：儲存 `.release_bundle.json` 前統一經由 `AzuSaveGuard` 檢視差異並確認後寫入。
- **遠端標籤推送確認**：發版精靈 Step 3 建立並推送遠端 Git Tag 前會跳出 `azuConfirm` 二次確認，避免誤觸遠端發版流程。
- **跨工具接續**：打包完成後可透過結果區的「跨工具接續」將專案與 Tag 交接至 `launcher_builder`、`embed_studio` 或 `repo_docs_studio`。
