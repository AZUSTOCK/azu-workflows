# Windows Launcher & PWA Bridge — User Guide

> Language: **English** | [繁體中文](launcher_builder.zh-Hant.md)

Eliminates `.bat` security prompts and enables one-click PWA-to-local launching on Windows without third-party packagers.

## 1. Lightweight Native `.exe` Builder
- Uses Windows built-in `.NET Framework` `csc.exe` to compile a ~10 KB native WinExe launcher for any `.bat` or `.py` script (supports custom `.ico` icon and silent windowless execution).
- Because it compiles locally on your machine, it carries no Mark-of-the-Web download warning and avoids bloated bundler false positives.

## 2. PWA Custom Protocol (`azu://`)
- Registers `HKCU\Software\Classes\azu` (no admin rights required) so web apps and PWAs can launch allowlisted local tools via links like `azu://hub`, `azu://studio?repo=...`, or `azu://svg-studio`.
- Only allowlisted built-in tool IDs can be dispatched; arbitrary shell commands are rejected.
- Also provides `.reg` file export and copy-pasteable HTML/JS bridge snippets for your PWA.

## 3. Desktop Shortcuts (`.lnk`) & Batch Unblock
- Creates silent `pythonw.exe` Desktop or Start Menu shortcuts.
- Scans and removes Windows `Zone.Identifier` (Mark-of-the-Web) tags via PowerShell `Unblock-File`.

## Advanced Workflow & Safety Guards

- **Stepper Wizard & Semantic Zones**: Guides environment/MOTW inspection, native `.exe` compilation, and protocol/shortcut setup with `.azu-zone` status panels.
- **Cross-Tool Handoff**: Consumes incoming project handoffs from `release_bundle_studio` and hands built outputs back to release or docs tools.
- **Confirmation Guards**: Unregistering the `azu://` registry protocol and batch MOTW unblocking require explicit `azuConfirm` confirmation.
