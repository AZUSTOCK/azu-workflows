# Windows 啟動器打包與 PWA 橋接工具 — 使用說明書

> 語言：[English](launcher_builder.md) | **繁體中文**

解決 Windows 執行 `.bat` 反覆跳出安全性驗證、閃黑窗，以及 PWA 無法直接呼叫本機腳本的整合工具。

## 1. 輕量原生 `.exe` 打包（~10 KB）
- 直接呼叫 Windows 內建 `.NET Framework` 的 `csc.exe`，將任意 `.bat` 或 `.py` 編譯成無黑窗（WinExe）原生啟動器，可嵌入自訂 `.ico` 圖示。
- 因在本機直接編譯，不帶下載來源標記（Mark-of-the-Web），體積僅約 10 KB 且不像大型打包器容易被防毒誤判。

## 2. PWA 專用 `azu://` 協定橋接（免系統管理員）
- 將 `azu://` 寫入目前使用者的 `HKCU\Software\Classes\azu`，讓 PWA 點擊 `azu://hub`、`azu://studio?repo=...`、`azu://svg-studio` 即可靜默喚起對應工具。
- 內建嚴格白名單分派器（`--dispatch`），僅允許啟動內建工具，不會執行任意指令；另支援下載 `.reg` 檔與複製 PWA 端 HTML／JS 呼叫範例。

## 3. 桌面捷徑（`.lnk`）與批次解除驗證（Unblock）
- 一鍵在桌面或開始功能表建立 `pythonw.exe` 靜默捷徑。
- 自動偵測專案中帶有 `Zone.Identifier` 下載驗證標記的腳本檔並透過 PowerShell `Unblock-File` 批次清除。

## 進階流程與安全保護

- **流程精靈與語意狀態區**：整合環境／驗證標記檢核、原生 `.exe` 編譯與協定／捷徑部署三步驟，狀態回饋全面採用 `.azu-zone` 呈現。
- **跨工具交接**：支援接收來自 `release_bundle_studio` 的專案交接，編譯完成後可直接交接回發版壓縮包或文件工作室。
- **不可逆操作確認**：解除 `azu://` 登錄檔協定與批次解除下載驗證標記（MOTW）前皆會彈出 `azuConfirm` 二次確認。
