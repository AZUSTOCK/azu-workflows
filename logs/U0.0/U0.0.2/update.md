## add
1. Added `text_inspector`, `image_tool`, `webp_converter`, `repo_guard` GUI (`.repo_guard.json`, masked preview modal, OS file reveal, one-click ignore, `git rm --cached` copy), and **`Shared Library`** (`shared_lib.py` / `shared_lib.html`, schema v2 `manifest.json` with `bridge`/`vendor`/`hybrid` modes and `path_map`) to Hub.
2. Added zero-dependency shared modules (`atomic_io.py`, `azu_bridge_template.py`, `markdown_code.py`, `path_utils.py`) and runtime helpers (`tool_runtime.py`: `parallel_map`, `reveal_path_in_os`, `append_step_summary`, glob/token utilities).
3. Added `tools/svg_auditor.py`, `tools/link_checker.py` (dry-run/live HTTP modes + `reusable-link-check.yml`), and `scripts/site_health_check.py` (publish-size baseline diffing, `feed.xml`, EXIF, and WebP gates).
4. Added `reusable-python-ci.yml`, `tools/release_bundle.py` (`.release_bundle.json`, `--sha256`, Wizard Step 3 import/preview), POSIX `.sh` launchers, `requirements-optional.txt`, and `.gitattributes`.
5. Expanded `reusable-pages-deploy.yml`, `reusable-pypi-publish.yml` (`smoke_import`, TestPyPI), and Discord notifications (`PRERELEASE_DISCORD_WEBHOOK`, `ALERT_DISCORD_WEBHOOK`, threads, silent flags, asset lists).
6. Added Hub ergonomics: local-first tool ordering, drag-and-drop `Customize Tools & Order` modal (`/api/hub/tool-layout` saving to `hub_config.json`), on-demand GitHub update checker, Global Theme Palette sync, tab UX (auto-scroll, middle-click close, MRU return, right-click menu, `Alt+[`/`]`/`W`), `Ctrl+K` Palette `Tab` cycling, project `i18n` passthrough, `{azu_workflows}` task path expansion, `azuBindBeforeUnload()`, unified `Esc` modal closing, and compact auto-injected header theme/close buttons (`azuRequestCloseTool()`).

## change / update
1. Standardized all Hub tools onto `base_ui.css` (`100%` test coverage), unified grouped sequential tool/task numbering, added `svg_auditor` and `link_checker` tasks to `hub_config.json`, and switched `tests/run_tests.py` to emoji-free subcategory table output (defaulting to built-in `table`, **155** tests total).
2. Decoupled `json_utils.py` / `build_cache.py` via `atomic_io.py`, upgraded `exif_inspector` (XP UTF-16LE, PNG/XMP/SVG, `preserve_copyright`), and accelerated scanning/Wizard/registry operations with caching and parallel workers.
3. Standardized core code to English-only (`0` CJK in `shared_ui.js`, `0` untranslated strings in `tools/i18n_packs.json`), updated `local-tools` ZIP bundling, and refreshed bilingual guides and examples.

## fix
1. Fixed `diff_ui.js` review/history modals (`azu-diff-dialog` styling, split-pane scrollbars, badge classes, light-theme overrides), sticky header scroll bleed in Version Log Studio, and remaining hardcoded dark backgrounds across tools.
2. Fixed `tool_scaffolder` / `init_workflow` manifest `packs` & bridge handling, `markdown.js` URL double-escaping, `shared_lib` non-git version fallback, Python 3.9 PEP 604 & UTF-8 subprocess issues, and `repo_guard` blank `max_file_mb` (`0` = disabled) & self-scan false positives.
3. Fixed GitHub Actions workflow/script edge cases (`alert_on_failure`, Windows `compileall`, `reusable-log-release.yml` path safety, `site_health_check` EXIF/publish exclusions, Wizard disabled gates & registry sync cleanup), image/EXIF handling, and dead routes/code.
