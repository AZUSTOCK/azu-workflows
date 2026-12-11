# Tool Scaffolder — User Guide

## What It Does
Bootstraps a consistent local web tool architecture inside any repository by installing or updating the shared runtime base (`tools/_azu_base/`) and generating minimal custom tool scaffolds (`tools/<id>/`) with built-in theme sync, auto-close lifecycle, and version tracking.

## Quick Steps
1. Select or enter the target repository path at the top of the page.
2. Check the **Shared Base Status** banner:
   - If the repository dynamically bridges `../azu-workflows`, no local `_azu_base/` copy is needed.
   - Otherwise, select optional packs and click **Install / Update Base** to preview diffs and write `tools/_azu_base/`.
3. Under **Create Custom Tool Scaffold**, enter a tool ID (e.g. `asset_checker`), display name, port, and description, then preview and generate the `.py`, `.html`, and `.bat` starter files.
4. Click **Check All Project Bases** in the top bar to audit `_azu_base/` version drift across all registered repositories.
