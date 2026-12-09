## add
1. Added automatic expand/collapse toggle buttons for multi-line `<textarea>` fields across Hub tools, with live language switching and theme-aware tooltips.
2. Added GitHub repository quick links in the Hub dropdown menu (active repository plus `Azu-Workflows` in Project Hub).
3. Added a universal **Run Build** hook interface in `Version & Log Studio` (supporting `extensions.build_actions` in `tools/.azu_versions.json` and auto-bridging `tools/hub_config.json`) with an immediate live-streaming output dialog.
4. Added `--pre-release` CLI mode in `studio_server.py` and registered `azu-workflows` build hooks to sync `tools/tool_versions.json` and run unit tests from **Run Build**.

## change / update
1. Synced the Hub browser tab title to the active Hub name with live language updates, and reorganized the Hub dropdown menu grouping and width.
2. Locked `Version & Log Studio` to the active repository inside Project Hub and unified the **User Guide** button across all three studio tabs.

## fix
1. Fixed orphaned textarea toggle buttons in `Version & Log Studio` Block View and aligned `shared_ui_zh` / `shared_ui_ja` key sets in `tools/i18n_packs.json`.
2. Fixed preview click-to-jump in `Version & Log Studio` Block View so clicking individual list items unfolds and scrolls to the exact item block.
3. Fixed duplicate theme toggle buttons, hardened build-hook command validation, and added error/sync-fallback guards to the build-output polling loop so it never hangs on error or un-restarted servers.
