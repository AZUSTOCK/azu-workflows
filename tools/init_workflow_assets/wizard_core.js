const $ = (id) => document.getElementById(id);

const I18N = {
  "zh-TW": {
    app_title: "AZUSTOCK · Workflow 安裝精靈",
    btn_shutdown: "關閉工具",
    step1_title: "1. 選擇目標專案資料夾",
    btn_browse: "選擇資料夾...",
    btn_inspect: "檢查",
    target_placeholder: "例如：C:\\Projects\\my-app（可點右上按鈕選擇）",
    step2_title: "2. 選擇要套用的流程",
    preset_pages: "靜態網站",
    preset_pypi: "Python 套件",
    preset_general: "一般專案",
    wf_discord: "Discord Release 推播",
    wf_log: "logs/ 自動建 Release",
    wf_pypi: "Python 套件 (PyPI)",
    wf_pages: "GitHub Pages 部署",
    wf_scaffold_logs: "初始化 logs/ 結構（初始版本 + LOG_CONVENTION.md + 空白模板並加入 .gitignore）",
    grp_scaffold: "logs/ 初始結構與空白模板",
    lbl_init_ver: "初始版號 (init_version)",
    lbl_init_status: "狀態標籤 (status)",
    lbl_init_desc: "初始版本簡述 (description)",
    gi_added: "已自動加入 .gitignore：",
    lbl_sync_ver: "CI 建置前自動從 logs/ 同步 __version__（免手動改 __init__.py）",
    tracked_title: "已追蹤的本機專案（更新時一鍵同步）",
    btn_refresh: "↻ 手動重整",
    toast_refreshed: "已重新整理專案狀態與預覽",
    btn_sync_all: "全部一鍵同步",
    btn_load: "載入",
    btn_sync_one: "同步",
    btn_remove: "移除",
    toast_synced_one: "已合併同步最新 Workflow：",
    toast_synced_all: "已完成全部同步（成功 {ok} / {total}）",
    toast_loaded: "已載入專案設定：",
    btn_embed_studio: "Embed 樣式編輯器",
    dc_preview_title: "Discord Embed 即時預覽",
    btn_edit_style: "編輯樣式 →",
    sync_done_detail: "已合併同步 {name}（更新：{files}）",
    sync_all_detail: "全部同步完成：成功 {ok} / {total} 個專案（{names}）",
    state_ok: "已最新",
    state_missing: "找不到資料夾",
    btn_rollback: "回復備份",
    rollback_done: "已回復 {name} 先前的 Workflow（{files}）",
    lbl_pypi_test: "test_command（選填）",
    lbl_ver_chk: "version_check_command（選填）",
    lbl_log_draft: "建立為草稿 (draft)",
    lbl_log_update_draft: "若已有草稿，更新草稿內容與資產 (update_draft)",
    lbl_log_pre: "標記為預覽版 (prerelease)",
    lbl_skip_gh: "加入手動 skip_github 除錯開關",
    lbl_pages_dispatch: "repository_dispatch 事件（選填，逗號分隔）",
    grp_ext: "進階與未來擴充設定（鎖定版本 Ref / 自訂額外 with 參數）",
    wf_python_ci: "Python CI 檢查（語法／編碼／安全／測試）",
    wf_node_ci: "Node.js CI 檢查（Lint／測試／建置）",
    wf_link_check: "死鏈掃描（排程／手動檢查斷鏈）",
    wf_wiki_sync: "GitHub Wiki 自動同步（docs/ → Wiki）",
    btn_wiki_setup: "啟用／檢查 Wiki",
    grp_wiki_sync: "GitHub Wiki 自動同步 (reusable-wiki-sync.yml)",
    lbl_wiki_docs_dir: "來源文件目錄 (docs_dir)",
    lbl_wiki_exclude: "排除 Glob（逗號分隔，選填）",
    lbl_wiki_py_ver: "Python 版本 (python_version)",
    btn_wiki_check_preview: "檢查 Wiki 狀態並預覽同步頁面",
    lbl_wiki_sync_readme: "同步 README.md 為 Wiki 首頁 (Home.md)",
    lbl_wiki_gen_sidebar: "自動產生側邊欄導覽 (_Sidebar.md)",
    lbl_wiki_rewrite_img: "自動將相對路徑圖片轉為 raw.githubusercontent.com 連結",
    wf_dependabot: "Dependabot 自動依賴更新（.github/dependabot.yml）",
    wf_community: "開源治理範本（Issue／PR 模板 + SECURITY.md）",
    grp_node_ci: "Node.js CI 檢查 (reusable-node-ci.yml)",
    grp_link_check: "死鏈掃描 (reusable-link-check.yml)",
    lbl_lc_target_dir: "掃描目錄 (target_dir)",
    lbl_lc_schedule: "排程 Cron（留空則僅手動觸發）",
    lbl_lc_ignore_paths: "略過路徑（逗號分隔，選填）",
    lbl_lc_ignore_domains: "略過網域（逗號分隔，選填）",
    lbl_lc_include_html: "同時掃描 HTML 檔案 (include_html)",
    lbl_lc_strict: "發現死鏈時使 Job 失敗 (strict)",
    lbl_lc_strict_warn: "將警告視為失敗 (strict_warn)",
    lbl_lc_discord_alert: "失敗時推送 Discord 告警 (DISCORD_WEBHOOK)",
    grp_dependabot: "Dependabot 自動依賴更新 (.github/dependabot.yml)",
    lbl_node_pm: "套件管理器 (package_manager)",
    lbl_node_workdir: "工作目錄 (working_directory)",
    lbl_node_install: "自訂安裝指令（選填）",
    lbl_node_lint: "lint_command（選填）",
    lbl_node_test: "test_command（留空則略過）",
    lbl_node_build: "build_command（選填）",
    lbl_dep_interval: "檢查週期 (schedule.interval)",
    lbl_dep_pip: "同時追蹤 pip 套件",
    lbl_dep_npm: "同時追蹤 npm 套件",
    wf_scaffold_bat: "一併建立本機 .bat 工具入口（關閉分頁自動停止、切換分頁不中斷）",
    lbl_default_branch: "主分支 (default_branch)",
    lbl_title_format: "Release 標題格式 (title_format)",
    lbl_require_ci: "發版前先執行 CI 驗證門檻（ci.yml）",
    grp_python_ci: "Python CI 檢查 (reusable-python-ci.yml)",
    lbl_ci_editable: "以可編輯模式安裝 (pip install -e .)",
    grp_gates: "共用檢查門檻（文字編碼 & Repo Guard）",
    lbl_chk_text: "啟用文字與編碼檢查 (check_text_encoding)",
    lbl_strict_text: "編碼警告視為失敗 (strict_text_warnings)",
    lbl_chk_guard: "啟用安全與原圖檢查 (check_repo_guard)",
    lbl_forbid_ori: "禁用 *_ori.* 媒體原圖 (forbid_ori)",
    lbl_forbid_patterns: "自訂禁用檔名／路徑規則 (forbid_patterns，逗號或換行分隔)",
    lbl_owner_repo: "共用模板來源 Repo（Fork 用，預設 AZUSTOCK/azu-workflows）",
    lbl_wf_ref: "共用模板版本 Ref（預設 main，可鎖定 Tag 或 SHA）",
    lbl_extra_with: "自訂額外 with: 參數（每行一組 key: value，保留未來擴充彈性）",
    step3_title: "3. 參數設定",
    step3_sub: "只顯示已勾選流程所需的欄位",
    grp_discord: "Discord 推播（選填）",
    grp_pypi: "Python 套件 / PyPI Trusted Publishing",
    grp_log: "logs/ 自動建 Release",
    grp_pages: "GitHub Pages 部署",
    lbl_role_id: "mention_role_id（純數字）",
    lbl_pkg_name: "package_name *（Python import 名稱）",
    lbl_pypi_pkg: "pypi_package（PyPI 套件名稱，留空同上）",
    lbl_tag_prefix: "tag_prefix（如 v 或 U）",
    lbl_trigger_branches: "trigger_branches（逗號分隔）",
    lbl_pages_py_ver: "python_version（留空略過 Python 環境）",
    lbl_node_ver: "node_version（選填）",
    lbl_req_file: "requirements_file（選填）",
    lbl_inv_dir: "inventory_dir（選填）",
    lbl_test_cmd: "test_command（選填）",
    lbl_cache_prefix: "cache_key_prefix（選填）",
    lbl_build_cmd: "build_command（選填）",
    btn_mode_visual: "視覺化步驟", btn_mode_raw: "原始腳本", btn_add_cmd_step: "+ 新增指令", btn_add_if_step: "+ 新增條件分支",
    btn_mode_kv: "視覺化鍵值表", btn_mode_raw_yaml: "原始 YAML", btn_add_kv_row: "+ 新增參數",
    lbl_cache_paths: "cache_paths（選填，一行一個路徑）",
    lbl_chain: "建立 Release 後緊接著推播 Discord（防 GITHUB_TOKEN 不連鎖）",
    lbl_gh_sync: "傳入 GH_SYNC_TOKEN 給 build_command",
    step4_title: "4. 套用寫入",
    step4_sub: "覆寫前會自動備份舊檔至 azu-workflows/tools/.backups/",
    lbl_overwrite: "允許修改已存在的 Workflow",
    lbl_remove_deselected: "同時移除已取消勾選的受管 Workflow（刪除前自動備份）",
    btn_write: "寫入並同步 .github/workflows/",
    btn_write_mixed: "檢查並寫入設定檔（含 .github/workflows/）",
    btn_write_cfg: "檢查並寫入專案設定檔",
    preview_title: "即時預覽產生的 Workflow",
    btn_copy: "複製目前 YAML",
    checklist_title: "寫入後在 GitHub 需完成的設定清單",
    modal_title: "確認寫入 Workflow 檔案",
    btn_cancel: "取消",
    btn_confirm: "確認寫入",
    btn_confirm_count: "確認寫入 ({n})",
    btn_restore_all: "還原全部變更",
    hint_unapplied: "（未套用 {n} 檔）",
    hint_skipped: "（已略過 {n} 檔）",
    empty_preview: "# 請在左側至少勾選一個流程",
    no_extra: "無額外設定。",
    badge_git_ok: "Git Repo",
    badge_git_warn: "非 Git 目錄",
    badge_py: "Python 專案",
    badge_logs: "偵測到 logs/",
    conflict_msg: "目標已存在同名檔：",
    conflict_hint: "（未勾選覆寫將會略過）",
    no_conflict: "無檔案衝突，可直接寫入",
    tag_new: "新增",
    tag_overwrite: "覆寫（自動備份舊檔）",
    tag_skip: "略過（已存在）",
    modal_target: "目標目錄：",
    modal_non_git: "注意：目標資料夾不含 .git，請再次確認路徑無誤。",
    toast_copied: "已複製 ",
    toast_py_hint: "偵測到 Python 專案，可點擊「Python 套件」預設套用",
    toast_written: "完成寫入（{n} 個檔案）",
    toast_removed: "已備份並移除 {n} 個工作流",
    removed_wf_label: "已備份並移除工作流：",
    write_done: "寫入完成：新增／更新 {w} 個、略過 {s} 個",
    backup_at: "舊檔備份位置：",
    grp_dispatch: "跨庫通知 (repository_dispatch)",
    grp_release_bundle: "Release 資產與 .gitattributes 打包控管",
    lbl_gen_release_notes: "附加 GitHub 自動產生 Notes",
    lbl_gen_changelog: "發版時自動生成並提交 CHANGELOG.md (generate_changelog)",
    lbl_gen_sha256: "產生並上傳 SHA256SUMS.txt",
    lbl_log_manual_only: "純手動觸發（不監聽 push，改於 workflow_dispatch 執行時自選 draft／prerelease）",
      lbl_allow_tag_override: "手動觸發支援指定 Tag 重建／補傳資產 (tag_override)",
      lbl_build_portable_bundle: "建置 Windows 免安裝可攜包（含嵌入式 Python，附加至 GitHub Release）",
    lbl_asset_files: "額外上傳資產 Glob (asset_files，逗號或換行分隔)",
    lbl_dispatch_repo: "發版後通知目標倉庫 (dispatch_repo，可多筆、留空停用)",
    lbl_dispatch_secret: "跨庫通知 Secret 名稱 (dispatch_token)",
    lbl_dispatch_event: "Dispatch 事件名稱 (dispatch_event_type)",
    dispatch_linked: "已連結：{repo}",
    dispatch_linked_multi: "已連結 {n} 項",
    gh_setup_guide_btn: "安裝與登入引導",
    dispatch_invalid: "格式應為 owner/repo",
    dispatch_self_warn: "目標與目前倉庫相同（CI 將略過）",
    dispatch_ready: "跨庫通知已就緒 → {repo}",
    dispatch_missing_secret: "跨庫通知缺少 Secret: {secret} → {repo}",
    btn_open_gh_secrets: "前往設定 Secrets ↗",
    lbl_manage_gitattributes: "管理 .gitattributes 的 export-ignore 區塊（保留既有換行設定）",
    lbl_manage_gitignore: "管理 .gitignore 的託管區塊（保留既有手動規則）",
    btn_load_existing_gi: "載入現有規則",
    lbl_gitignore_entries: ".gitignore 託管規則（一行一個）",
    btn_rt_refresh: "重新掃描檔案樹",
    lbl_rt_quick_pat: "格式快選：",
    btn_rt_add_pat: "加入規則",
    rt_empty_hint: "選擇目標專案後即可點選檔案或資料夾切換忽略狀態",
    rt_badge_managed: "託管",
    rt_badge_manual: "手動",
    rt_badge_tracked: "已追蹤",
    rt_manual_ro: "此項目由既有手動規則控制，請直接編輯原檔",
    rt_no_files: "（無可顯示檔案）",
    rt_load_err: "無法載入檔案樹（若剛更新程式，請重啟本地伺服器後再試）",
    btn_rt_enable_managed: "尚未勾選託管 · 點此加入預覽",
    rt_flt_all: "全部",
    rt_flt_kept: "僅保留",
    rt_flt_ignored: "僅忽略",
    rt_flt_warn: "僅警告",
    rt_expand_all: "展開",
    rt_collapse_all: "收合",
    rt_copied_rm: "已複製 git rm --cached 指令（{0} 個檔案）",
    gi_none_found: "目標專案尚無 .gitignore 規則",
    gi_loaded_tpl: "已載入 {0} 條 .gitignore 規則",
    btn_load_existing_ei: "載入現有規則",
    lbl_gitattributes_ei: "export-ignore 排除路徑（一行一個）",
    lbl_manage_bundle: "產生 .release_bundle.json 自訂 Release ZIP 打包設定",
    lbl_bundle_zip_name: "ZIP 檔名模板 (zip_name)",
    lbl_bundle_wrap_root: "包裝在頂層同名資料夾 (wrap_root_dir)",
    lbl_bundle_version_json: "自動寫入 version.json",
    lbl_bundle_include: "包含路徑 (include_paths，留空表示全專案)",
    lbl_bundle_exclude: "排除規則 (exclude_globs，一行一個)",
    hint_bundle_preview: "依照上方規則模擬目標專案的匯出與排除檔案清單",
    btn_preview_bundle: "預覽匯出／排除檔案",
    lbl_dc_thread_id: "thread_id（純數字，選填）",
    lbl_dc_thread_name: "thread_name（論壇頻道標題，選填）",
    lbl_dc_silent_tags: "silent_tags（靜音狀態標籤，按 Enter 新增）",
    lbl_dc_prerelease_wh: "預覽版分流至 PRERELEASE_DISCORD_WEBHOOK",
    lbl_dc_suppress: "強制靜音推播 (flags: 4096)",
    lbl_dc_include_assets: "自動附加 Release 附檔清單、大小與下載連結",
    lbl_pypi_smoke: "建置後在乾淨 venv 執行 smoke_import",
    lbl_pypi_testpypi: "加入手動 TestPyPI 預覽發布工作",
    btn_open_pypi_wiz: "PyPI 發佈精靈",
    pypi_wiz_title: "PyPI 套件發佈精靈",
    pypi_wiz_tab_oidc: "OIDC 對照表",
    pypi_wiz_hint: "依序完成套件結構、工作流寫入、本機 Wheel 驗證與 OIDC 綁定；已完成步驟將自動收合。",
    pypi_wiz_step1_lbl: "套件結構",
    pypi_wiz_step1_title: "套件設定與結構檢查",
    pypi_wiz_step1_desc: "偵測 pyproject.toml（PEP 621/639）與套件 __init__.py 版本入口，缺少時可原地建立基礎骨架。",
    pypi_wiz_step2_lbl: "寫入工作流",
    pypi_wiz_step2_title: "寫入 pypi-publish.yml",
    pypi_wiz_step2_desc: "套用精靈參數並預覽差異後寫入 .github/workflows/pypi-publish.yml。",
    pypi_wiz_step3_lbl: "本機驗證",
    pypi_wiz_step3_title: "本機 Wheel 建置與安裝驗證",
    pypi_wiz_step3_desc: "於乾淨虛擬環境執行 python -m build 與 smoke_import，確認打包無漏檔。",
    pypi_wiz_step4_lbl: "OIDC 綁定",
    pypi_wiz_step4_title: "GitHub Environment 與 PyPI OIDC",
    pypi_wiz_step4_desc: "依據右側 OIDC 對照表完成一次性平台綁定（免 API Token），完成後可標記記憶於此專案。",
    lbl_pages_dry_run: "僅建置與檢查，略過部署 (dry_run)",
    lbl_site_health: "輸出網站健康與大小摘要報告",
    lbl_check_exif: "掃描圖片 EXIF／GPS (check_exif)",
    lbl_strict_exif: "EXIF 檢出視為失敗 (strict_exif)",
    lbl_check_webp: "檢查大型未轉檔 WebP (check_webp)",
    lbl_strict_webp: "超標圖片視為失敗 (strict_webp)",
    lbl_webp_warn_kb: "webp_warn_kb（KiB 門檻，預設 500）",
    lbl_req_site_files: "必要輸出檔 (required_site_files)",
    lbl_notify_pages: "部署成功後推播網址至 Discord",
    lbl_pages_alert_wh: "失敗告警至 ALERT_DISCORD_WEBHOOK",
    lbl_ci_py_matrix: "python_versions 矩陣（選填）",
    lbl_ci_os_list: "os_list 矩陣（選填）",
    lbl_ci_timeout: "timeout_minutes（預設 10）",
    lbl_ci_paths_ignore: "paths-ignore（逗號分隔，選填）",
    lbl_ci_ruff: "執行 ruff check 檢查 (run_ruff)",
    lbl_ci_pip_audit: "執行 pip-audit 漏洞掃描",
    lbl_ci_alert_wh: "CI 失敗告警至 ALERT_DISCORD_WEBHOOK",
    closed_msg: "工具已安全關閉，可以直接關閉此瀏覽器分頁。",
  },
  "en": {
    app_title: "AZUSTOCK · Workflow Setup Wizard",
    btn_shutdown: "Close Tool",
    step1_title: "1. Select Target Repository Folder",
    btn_browse: "Browse...",
    btn_inspect: "Inspect",
    target_placeholder: "e.g. C:\\Projects\\my-app (or click Browse)",
    step2_title: "2. Choose Workflows to Install",
    preset_pages: "Static Site",
    preset_pypi: "Python Package",
    preset_general: "General Repo",
    wf_discord: "Discord Release Notify",
    wf_log: "Log-Driven Release (logs/)",
    wf_pypi: "Python Package (PyPI)",
    wf_pages: "GitHub Pages Deploy",
    wf_scaffold_logs: "Scaffold logs/ (initial log + LOG_CONVENTION.md + blank _template/ in .gitignore)",
    grp_scaffold: "logs/ Initial Scaffold & Blank Template",
    lbl_init_ver: "Initial version",
    lbl_init_status: "Status tag",
    lbl_init_desc: "Initial description",
    gi_added: "Added to .gitignore: ",
    lbl_sync_ver: "Auto-sync __version__ from logs/ in CI before build",
    tracked_title: "Tracked Local Repos (One-Click Update)",
    btn_refresh: "↻ Refresh",
    toast_refreshed: "Refreshed repo statuses and preview",
    btn_sync_all: "Sync All",
    btn_load: "Load",
    btn_sync_one: "Sync",
    btn_remove: "Remove",
    toast_synced_one: "Merge-synced workflows: ",
    toast_synced_all: "Sync All finished ({ok} / {total} succeeded)",
    toast_loaded: "Loaded saved config: ",
    btn_embed_studio: "Embed Studio",
    dc_preview_title: "Live Discord Embed Preview",
    btn_edit_style: "Edit Styles →",
    sync_done_detail: "Merge-synced {name} (updated: {files})",
    sync_all_detail: "Sync All complete: {ok} / {total} repos ({names})",
    state_ok: "Up to date",
    state_missing: "Folder missing",
    btn_rollback: "Rollback",
    rollback_done: "Rolled back {name} workflows ({files})",
    lbl_pypi_test: "test_command (optional)",
    lbl_ver_chk: "version_check_command (optional)",
    lbl_log_draft: "Create as draft",
    lbl_log_update_draft: "Update existing draft & assets (update_draft)",
    lbl_log_pre: "Mark as prerelease",
    lbl_skip_gh: "Add manual skip_github debug input",
    lbl_pages_dispatch: "repository_dispatch events (optional, comma-separated)",
    grp_ext: "Advanced & Extensibility (Pin Ref / Custom with: inputs)",
    wf_python_ci: "Python CI checks (syntax / encoding / guard / tests)",
    wf_node_ci: "Node.js CI checks (lint / test / build)",
    wf_link_check: "Broken Link Check (scheduled / manual)",
    wf_wiki_sync: "GitHub Wiki Auto-Sync (docs/ → Wiki)",
    btn_wiki_setup: "Enable / Check Wiki",
    grp_wiki_sync: "GitHub Wiki Auto-Sync (reusable-wiki-sync.yml)",
    lbl_wiki_docs_dir: "Source docs directory (docs_dir)",
    lbl_wiki_exclude: "Exclude globs (comma-separated, optional)",
    lbl_wiki_py_ver: "Python version (python_version)",
    btn_wiki_check_preview: "Check Wiki Status & Preview Pages",
    lbl_wiki_sync_readme: "Sync README.md as Wiki Home.md",
    lbl_wiki_gen_sidebar: "Auto-generate sidebar (_Sidebar.md)",
    lbl_wiki_rewrite_img: "Rewrite relative image paths to raw.githubusercontent.com",
    wf_dependabot: "Dependabot dependency updates (.github/dependabot.yml)",
    wf_community: "Open-source templates (Issue/PR + SECURITY.md)",
    grp_node_ci: "Node.js CI checks (reusable-node-ci.yml)",
    grp_link_check: "Broken Link Check (reusable-link-check.yml)",
    lbl_lc_target_dir: "Target directory (target_dir)",
    lbl_lc_schedule: "Schedule Cron (leave empty for manual only)",
    lbl_lc_ignore_paths: "Ignore paths (comma-separated, optional)",
    lbl_lc_ignore_domains: "Ignore domains (comma-separated, optional)",
    lbl_lc_include_html: "Also scan HTML files (include_html)",
    lbl_lc_strict: "Fail job on broken links (strict)",
    lbl_lc_strict_warn: "Treat warnings as errors (strict_warn)",
    lbl_lc_discord_alert: "Send Discord alert on failure (DISCORD_WEBHOOK)",
    grp_dependabot: "Dependabot dependency updates (.github/dependabot.yml)",
    lbl_node_pm: "Package manager (package_manager)",
    lbl_node_workdir: "Working directory (working_directory)",
    lbl_node_install: "Custom install command (optional)",
    lbl_node_lint: "lint_command (optional)",
    lbl_node_test: "test_command (leave blank to skip)",
    lbl_node_build: "build_command (optional)",
    lbl_dep_interval: "Check interval (schedule.interval)",
    lbl_dep_pip: "Also monitor pip packages",
    lbl_dep_npm: "Also monitor npm packages",
    wf_scaffold_bat: "Also create local .bat launcher (auto-stop on tab close, tab-switch safe)",
    lbl_default_branch: "Default branch (default_branch)",
    lbl_title_format: "Release title format (title_format)",
    lbl_require_ci: "Run CI verification gate before release (ci.yml)",
    grp_python_ci: "Python CI Checks (reusable-python-ci.yml)",
    lbl_ci_editable: "Install in editable mode (pip install -e .)",
    grp_gates: "Shared Check Gates (Text Encoding & Repo Guard)",
    lbl_chk_text: "Enable text & encoding check (check_text_encoding)",
    lbl_strict_text: "Treat encoding warnings as failures (strict_text_warnings)",
    lbl_chk_guard: "Enable security & original-media guard (check_repo_guard)",
    lbl_forbid_ori: "Forbid *_ori.* original media files (forbid_ori)",
    lbl_forbid_patterns: "Custom forbidden filename/path patterns (forbid_patterns, comma or newline separated)",
    lbl_owner_repo: "Reusable workflow source repo (for forks; default AZUSTOCK/azu-workflows)",
    lbl_wf_ref: "Reusable workflow @ref (default: main, or tag/SHA)",
    lbl_extra_with: "Extra with: inputs (one key: value per line for future extensions)",
    step3_title: "3. Configure Parameters",
    step3_sub: "Only shows fields for selected workflows",
    grp_discord: "Discord Notification (optional)",
    grp_pypi: "Python Package / PyPI Trusted Publishing",
    grp_log: "Log-Driven GitHub Release",
    grp_pages: "GitHub Pages Deployment",
    lbl_role_id: "mention_role_id (numeric)",
    lbl_pkg_name: "package_name * (Python import name)",
    lbl_pypi_pkg: "pypi_package (PyPI distribution name, blank = same)",
    lbl_tag_prefix: "tag_prefix (e.g. v or U)",
    lbl_trigger_branches: "trigger_branches (comma-separated)",
    lbl_pages_py_ver: "python_version (blank to skip Python setup)",
    lbl_node_ver: "node_version (optional)",
    lbl_req_file: "requirements_file (optional)",
    lbl_inv_dir: "inventory_dir (optional)",
    lbl_test_cmd: "test_command (optional)",
    lbl_cache_prefix: "cache_key_prefix (optional)",
    lbl_build_cmd: "build_command (optional)",
    btn_mode_visual: "Visual Steps", btn_mode_raw: "Raw Script", btn_add_cmd_step: "+ Add Command", btn_add_if_step: "+ Add If/Else",
    btn_mode_kv: "Visual Table", btn_mode_raw_yaml: "Raw YAML", btn_add_kv_row: "+ Add Param",
    lbl_cache_paths: "cache_paths (optional, one per line)",
    lbl_chain: "Chain Discord notify right after log release (bypasses GITHUB_TOKEN non-chaining)",
    lbl_gh_sync: "Pass GH_SYNC_TOKEN to build_command",
    step4_title: "4. Apply & Write",
    step4_sub: "Overwritten files are auto-backed up to azu-workflows/tools/.backups/",
    lbl_overwrite: "Allow modifying existing workflows",
    lbl_remove_deselected: "Also remove deselected managed workflows (auto-backed up first)",
    btn_write: "Write & Sync .github/workflows/",
    btn_write_mixed: "Review & Write Config & Workflow Files",
    btn_write_cfg: "Review & Write Project Config Files",
    preview_title: "Live Workflow YAML Preview",
    btn_copy: "Copy Current YAML",
    checklist_title: "Required GitHub Setup Checklist",
    modal_title: "Confirm Writing Workflow Files",
    btn_cancel: "Cancel",
    btn_confirm: "Confirm Write",
    btn_confirm_count: "Confirm Write ({n})",
    btn_restore_all: "Restore All",
    hint_unapplied: "({n} not applied)",
    hint_skipped: "({n} skipped)",
    empty_preview: "# Select at least one workflow on the left",
    no_extra: "No extra setup required.",
    badge_git_ok: "Git Repo",
    badge_git_warn: "Not a Git Repo",
    badge_py: "Python Project",
    badge_logs: "logs/ detected",
    conflict_msg: "Existing files found: ",
    conflict_hint: " (will be skipped unless overwrite is checked)",
    no_conflict: "No file conflicts, ready to write",
    tag_new: "NEW",
    tag_overwrite: "OVERWRITE (auto-backup)",
    tag_skip: "SKIP (exists)",
    modal_target: "Target folder: ",
    modal_non_git: "Warning: No .git folder found. Double-check the target path.",
    toast_copied: "Copied ",
    toast_py_hint: "Python project detected — try the 'Python Package' preset",
    toast_written: "Written {n} file(s)",
    toast_removed: "Backed up and removed {n} workflow(s)",
    removed_wf_label: "Backed up and removed workflow(s): ",
    write_done: "Done: written {w}, skipped {s}",
    backup_at: "Backup saved to: ",
    grp_dispatch: "Cross-Repo Dispatch (repository_dispatch)",
    grp_release_bundle: "Release Assets & .gitattributes Bundle Control",
    lbl_gen_release_notes: "Append GitHub auto-generated release notes",
    lbl_gen_changelog: "Auto-generate & commit CHANGELOG.md on release (generate_changelog)",
    lbl_gen_sha256: "Generate and upload SHA256SUMS.txt",
    lbl_log_manual_only: "Manual dispatch only (disable push trigger; choose draft/prerelease at runtime)",
      lbl_allow_tag_override: "Allow manual tag override to rebuild/re-upload assets (tag_override)",
      lbl_build_portable_bundle: "Build Windows portable bundle (embedded Python, attached to GitHub Release)",
    lbl_asset_files: "Extra asset file globs (asset_files, comma or newline separated)",
    lbl_dispatch_repo: "Notify target repo(s) on release (dispatch_repo, comma-separated, blank to disable)",
    lbl_dispatch_secret: "Cross-repo dispatch secret name (dispatch_token)",
    lbl_dispatch_event: "Dispatch event type (dispatch_event_type)",
    dispatch_linked: "Linked: {repo}",
    dispatch_linked_multi: "Linked {n}",
    gh_setup_guide_btn: "Install & Login Guide",
    dispatch_invalid: "Use owner/repo format",
    dispatch_self_warn: "Same as current repo (CI will skip)",
    dispatch_ready: "Cross-repo dispatch ready → {repo}",
    dispatch_missing_secret: "Missing dispatch secret: {secret} → {repo}",
    btn_open_gh_secrets: "Open Repo Secrets ↗",
    lbl_manage_gitattributes: "Manage .gitattributes export-ignore block (preserves existing EOL rules)",
    lbl_manage_gitignore: "Manage .gitignore managed block (preserves manual rules)",
    btn_load_existing_gi: "Load existing rules",
    lbl_gitignore_entries: ".gitignore managed rules (one per line)",
    btn_rt_refresh: "Rescan file tree",
    lbl_rt_quick_pat: "Quick patterns:",
    btn_rt_add_pat: "Add rule",
    rt_empty_hint: "Select a target project to click files or folders and toggle ignore rules",
    rt_badge_managed: "Managed",
    rt_badge_manual: "Manual",
    rt_badge_tracked: "Tracked",
    rt_manual_ro: "Controlled by an existing manual rule; edit the file directly",
    rt_no_files: "(No files to display)",
    rt_load_err: "Failed to load file tree (if you just updated, restart the local server and try again)",
    btn_rt_enable_managed: "Not managed yet · Click to preview",
    rt_flt_all: "All",
    rt_flt_kept: "Kept",
    rt_flt_ignored: "Ignored",
    rt_flt_warn: "Warnings",
    rt_expand_all: "Expand",
    rt_collapse_all: "Collapse",
    rt_copied_rm: "Copied git rm --cached command ({0} file(s))",
    gi_none_found: "No .gitignore rules found in target project",
    gi_loaded_tpl: "Loaded {0} .gitignore rule(s)",
    btn_load_existing_ei: "Load existing rules",
    lbl_gitattributes_ei: "export-ignore excluded paths (one per line)",
    lbl_manage_bundle: "Generate .release_bundle.json for custom Release ZIP packaging",
    lbl_bundle_zip_name: "ZIP filename template (zip_name)",
    lbl_bundle_wrap_root: "Wrap inside top-level folder (wrap_root_dir)",
    lbl_bundle_version_json: "Auto-include version.json",
    lbl_bundle_include: "Include paths (include_paths; blank = whole repo)",
    lbl_bundle_exclude: "Exclude globs (exclude_globs, one per line)",
    hint_bundle_preview: "Simulate exported and excluded files on the target repository",
    btn_preview_bundle: "Preview exported / excluded files",
    lbl_dc_thread_id: "thread_id (numeric, optional)",
    lbl_dc_thread_name: "thread_name (Forum thread title, optional)",
    lbl_dc_silent_tags: "silent_tags (silent status tags, press Enter to add)",
    lbl_dc_prerelease_wh: "Route prereleases to PRERELEASE_DISCORD_WEBHOOK",
    lbl_dc_suppress: "Force silent notification (flags: 4096)",
    lbl_dc_include_assets: "Auto-attach Release asset list, sizes & download links",
    lbl_pypi_smoke: "Run smoke_import in a clean venv after build",
    lbl_pypi_testpypi: "Add manual TestPyPI preview publish job",
    btn_open_pypi_wiz: "PyPI Publish Wizard",
    pypi_wiz_title: "PyPI Package Publish Wizard",
    pypi_wiz_tab_oidc: "OIDC Mapping",
    pypi_wiz_hint: "Complete package structure, workflow write, local wheel verification, and OIDC binding in sequence; done steps collapse automatically.",
    pypi_wiz_step1_lbl: "Structure",
    pypi_wiz_step1_title: "Package Structure & pyproject.toml",
    pypi_wiz_step1_desc: "Check pyproject.toml (PEP 621/639) and package __init__.py version entry; scaffold missing files in place.",
    pypi_wiz_step2_lbl: "Workflow",
    pypi_wiz_step2_title: "Write pypi-publish.yml",
    pypi_wiz_step2_desc: "Apply wizard parameters, review diff, and write .github/workflows/pypi-publish.yml.",
    pypi_wiz_step3_lbl: "Verify",
    pypi_wiz_step3_title: "Local Wheel Build & Smoke Import",
    pypi_wiz_step3_desc: "Run python -m build and clean-venv smoke_import locally to catch packaging issues before release.",
    pypi_wiz_step4_lbl: "OIDC Setup",
    pypi_wiz_step4_title: "GitHub Environment & PyPI OIDC",
    pypi_wiz_step4_desc: "Use the right-hand OIDC Mapping tab to configure Trusted Publishing once (no API token needed), then mark confirmed.",
    lbl_pages_dry_run: "Build and check only, skip deploy (dry_run)",
    lbl_site_health: "Write site health & size summary report",
    lbl_check_exif: "Scan images for EXIF/GPS (check_exif)",
    lbl_strict_exif: "Fail on detected EXIF (strict_exif)",
    lbl_check_webp: "Check large un-converted WebP (check_webp)",
    lbl_strict_webp: "Fail on oversized pending images (strict_webp)",
    lbl_webp_warn_kb: "webp_warn_kb (KiB threshold, default 500)",
    lbl_req_site_files: "Required output files (required_site_files)",
    lbl_notify_pages: "Notify Discord with live URL after deploy",
    lbl_pages_alert_wh: "Alert failures to ALERT_DISCORD_WEBHOOK",
    lbl_ci_py_matrix: "python_versions matrix (optional)",
    lbl_ci_os_list: "os_list matrix (optional)",
    lbl_ci_timeout: "timeout_minutes (default 10)",
    lbl_ci_paths_ignore: "paths-ignore (comma-separated, optional)",
    lbl_ci_ruff: "Run ruff check linter (run_ruff)",
    lbl_ci_pip_audit: "Run pip-audit vulnerability scan",
    lbl_ci_alert_wh: "Alert CI failures to ALERT_DISCORD_WEBHOOK",
    closed_msg: "Wizard server stopped safely. You can close this browser tab.",
  },
  "ja": {
    app_title: "AZUSTOCK · Workflow セットアップウィザード",
    btn_shutdown: "ツールを終了",
    step1_title: "1. 対象リポジトリフォルダを選択",
    btn_browse: "参照...",
    btn_inspect: "チェック",
    target_placeholder: "例：C:\\Projects\\my-app（右上の「参照...」からも選択可能）",
    step2_title: "2. 導入するワークフローを選択",
    preset_pages: "静的サイト",
    preset_pypi: "Python パッケージ",
    preset_general: "一般リポジトリ",
    wf_discord: "Discord リリース通知",
    wf_log: "logs/ 自動リリース作成",
    wf_pypi: "Python パッケージ (PyPI)",
    wf_pages: "GitHub Pages デプロイ",
    wf_scaffold_logs: "logs/ 構成を自動生成（初期ログ + LOG_CONVENTION.md + _template/ を .gitignore へ追加）",
    grp_scaffold: "logs/ 初期構成・テンプレート設定",
    lbl_init_ver: "初期バージョン",
    lbl_init_status: "ステータスタグ",
    lbl_init_desc: "初期バージョンの説明",
    gi_added: ".gitignore に追記：",
    lbl_sync_ver: "CI ビルド前に logs/ から __version__ を自動同期",
    tracked_title: "登録済みローカルリポジトリ（ワンクリック同期）",
    btn_refresh: "↻ 更新",
    toast_refreshed: "リポジトリ状態とプレビューを更新しました",
    btn_sync_all: "すべて一括同期",
    btn_load: "読込",
    btn_sync_one: "同期",
    btn_remove: "削除",
    toast_synced_one: "ワークフローをマージ同期しました：",
    toast_synced_all: "一括同期完了（成功 {ok} / {total}）",
    toast_loaded: "保存済み設定を読み込みました：",
    btn_embed_studio: "Embed スタジオ",
    dc_preview_title: "Discord Embed リアルタイムプレビュー",
    btn_edit_style: "スタイル編集 →",
    sync_done_detail: "{name} をマージ同期しました（更新：{files}）",
    sync_all_detail: "一括同期完了：{ok} / {total} 件（{names}）",
    state_ok: "最新",
    state_missing: "フォルダなし",
    btn_rollback: "元に戻す",
    rollback_done: "{name} のワークフローをバックアップから復元しました（{files}）",
    lbl_pypi_test: "test_command（任意）",
    lbl_ver_chk: "version_check_command（任意）",
    lbl_log_draft: "ドラフトとして作成 (draft)",
    lbl_log_update_draft: "既存ドラフトの内容とアセットを更新 (update_draft)",
    lbl_log_pre: "プレリリース指定 (prerelease)",
    lbl_skip_gh: "手動 skip_github デバッグ入力を追加",
    lbl_pages_dispatch: "repository_dispatch イベント（任意・カンマ区切り）",
    grp_ext: "詳細・拡張設定（@ref 固定 / カスタム with: パラメータ）",
    wf_python_ci: "Python CI チェック（構文／文字コード／保護／テスト）",
    wf_node_ci: "Node.js CI チェック（Lint／テスト／ビルド）",
    wf_link_check: "リンク切れチェック（定期／手動スキャン）",
    wf_wiki_sync: "GitHub Wiki 自動同期（docs/ → Wiki）",
    btn_wiki_setup: "Wiki を有効化／確認",
    grp_wiki_sync: "GitHub Wiki 自動同期 (reusable-wiki-sync.yml)",
    lbl_wiki_docs_dir: "ドキュメントディレクトリ (docs_dir)",
    lbl_wiki_exclude: "除外 Glob（カンマ区切り・任意）",
    lbl_wiki_py_ver: "Python バージョン (python_version)",
    btn_wiki_check_preview: "Wiki 状態の確認とページプレビュー",
    lbl_wiki_sync_readme: "README.md を Wiki の Home.md に同期",
    lbl_wiki_gen_sidebar: "サイドバー (_Sidebar.md) を自動生成",
    lbl_wiki_rewrite_img: "相対画像パスを raw.githubusercontent.com へ自動変換",
    wf_dependabot: "Dependabot 依存関係自動更新（.github/dependabot.yml）",
    wf_community: "OSS テンプレート（Issue／PR + SECURITY.md）",
    grp_node_ci: "Node.js CI チェック (reusable-node-ci.yml)",
    grp_link_check: "リンク切れチェック (reusable-link-check.yml)",
    lbl_lc_target_dir: "スキャン対象ディレクトリ (target_dir)",
    lbl_lc_schedule: "定期実行 Cron（空欄で手動のみ）",
    lbl_lc_ignore_paths: "除外パス（カンマ区切り・任意）",
    lbl_lc_ignore_domains: "除外ドメイン（カンマ区切り・任意）",
    lbl_lc_include_html: "HTML ファイルもスキャン (include_html)",
    lbl_lc_strict: "リンク切れ検出時に失敗させる (strict)",
    lbl_lc_strict_warn: "警告も失敗扱いとする (strict_warn)",
    lbl_lc_discord_alert: "失敗時に Discord 通知 (DISCORD_WEBHOOK)",
    grp_dependabot: "Dependabot 依存関係自動更新 (.github/dependabot.yml)",
    lbl_node_pm: "パッケージマネージャー (package_manager)",
    lbl_node_workdir: "作業ディレクトリ (working_directory)",
    lbl_node_install: "カスタムインストールコマンド（任意）",
    lbl_node_lint: "lint_command（任意）",
    lbl_node_test: "test_command（空欄でスキップ）",
    lbl_node_build: "build_command（任意）",
    lbl_dep_interval: "チェック間隔 (schedule.interval)",
    lbl_dep_pip: "pip パッケージも監視",
    lbl_dep_npm: "npm パッケージも監視",
    wf_scaffold_bat: "ローカル .bat ランチャーも作成（全タブ終了で自動停止・タブ切替対応）",
    lbl_default_branch: "メインブランチ (default_branch)",
    lbl_title_format: "Release タイトル形式 (title_format)",
    lbl_require_ci: "リリース前に CI 検証ゲートを実行（ci.yml）",
    grp_python_ci: "Python CI チェック (reusable-python-ci.yml)",
    lbl_ci_editable: "編集可能モードでインストール (pip install -e .)",
    grp_gates: "共通チェックゲート（文字コード & Repo Guard）",
    lbl_chk_text: "テキスト・文字コード検査を有効化 (check_text_encoding)",
    lbl_strict_text: "文字コード警告を失敗扱いにする (strict_text_warnings)",
    lbl_chk_guard: "セキュリティ・原画保護検査を有効化 (check_repo_guard)",
    lbl_forbid_ori: "*_ori.* 原画メディアを禁止 (forbid_ori)",
    lbl_forbid_patterns: "カスタム禁止ファイル名／パス規則 (forbid_patterns、カンマまたは改行区切り)",
    lbl_owner_repo: "共通テンプレート元 Repo（Fork 用、既定 AZUSTOCK/azu-workflows）",
    lbl_wf_ref: "共通テンプレートの @ref（既定 main、タグや SHA 指定可）",
    lbl_extra_with: "追加の with: パラメータ（1行1組 key: value、将来の拡張用）",
    step3_title: "3. パラメータ設定",
    step3_sub: "選択中のワークフローに必要な項目のみ表示",
    grp_discord: "Discord 通知（任意）",
    grp_pypi: "Python パッケージ / PyPI Trusted Publishing",
    grp_log: "logs/ 自動リリース作成",
    grp_pages: "GitHub Pages デプロイ",
    lbl_role_id: "mention_role_id（数字のみ）",
    lbl_pkg_name: "package_name *（Python import 名）",
    lbl_pypi_pkg: "pypi_package（PyPI 配布名、空欄なら上記と同じ）",
    lbl_tag_prefix: "tag_prefix（例：v または U）",
    lbl_trigger_branches: "trigger_branches（カンマ区切り）",
    lbl_pages_py_ver: "python_version（空欄で Python 設定をスキップ）",
    lbl_node_ver: "node_version（任意）",
    lbl_req_file: "requirements_file（任意）",
    lbl_inv_dir: "inventory_dir（任意）",
    lbl_test_cmd: "test_command（任意）",
    lbl_cache_prefix: "cache_key_prefix（任意）",
    lbl_build_cmd: "build_command（任意）",
    btn_mode_visual: "ビジュアル手順", btn_mode_raw: "生スクリプト", btn_add_cmd_step: "+ コマンド追加", btn_add_if_step: "+ 条件分岐追加",
    btn_mode_kv: "キー値テーブル", btn_mode_raw_yaml: "生 YAML", btn_add_kv_row: "+ パラメータ追加",
    lbl_cache_paths: "cache_paths（任意・1行につき1パス）",
    lbl_chain: "リリース作成直後に Discord 通知を実行（GITHUB_TOKEN 連鎖制限を回避）",
    lbl_gh_sync: "build_command に GH_SYNC_TOKEN を渡す",
    step4_title: "4. 書き込み実行",
    step4_sub: "上書き前の既存ファイルは azu-workflows/tools/.backups/ に自動バックアップ",
    lbl_overwrite: "既存のワークフローの変更を許可する",
    lbl_remove_deselected: "選択解除された管理対象ワークフローも削除（削除前に自動バックアップ）",
    btn_write: ".github/workflows/ に書き込み・同期",
    btn_write_mixed: "確認して設定・ワークフローを書き込む",
    btn_write_cfg: "確認してプロジェクト設定を書き込む",
    preview_title: "生成される Workflow YAML プレビュー",
    btn_copy: "表示中の YAML をコピー",
    checklist_title: "GitHub 側で必要な設定チェックリスト",
    modal_title: "ワークフロー書き込みの確認",
    btn_cancel: "キャンセル",
    btn_confirm: "書き込む",
    btn_confirm_count: "書き込む ({n})",
    btn_restore_all: "すべて復元",
    hint_unapplied: "（{n} 件未適用）",
    hint_skipped: "（{n} 件スキップ）",
    empty_preview: "# 左側で少なくとも1つのワークフローを選択してください",
    no_extra: "追加設定は不要です。",
    badge_git_ok: "Git リポジトリ",
    badge_git_warn: "Git 管理外",
    badge_py: "Python プロジェクト",
    badge_logs: "logs/ を検出",
    conflict_msg: "既存の同名ファイルがあります：",
    conflict_hint: "（上書き未チェックの場合はスキップ）",
    no_conflict: "競合なし・そのまま書き込み可能",
    tag_new: "新規",
    tag_overwrite: "上書き（自動バックアップ）",
    tag_skip: "スキップ（既存）",
    modal_target: "出力先フォルダ：",
    modal_non_git: "注意：.git フォルダが見つかりません。パスを再確認してください。",
    toast_copied: "コピーしました：",
    toast_py_hint: "Python プロジェクトを検出しました。「Python パッケージ」プリセットが使えます",
    toast_written: "{n} 件のファイルを書き込みました",
    toast_removed: "{n} 件のワークフローをバックアップして削除しました",
    removed_wf_label: "バックアップして削除したワークフロー：",
    write_done: "完了：書き込み {w} 件、スキップ {s} 件",
    backup_at: "バックアップ保存先：",
    grp_dispatch: "クロスリポジトリ通知 (repository_dispatch)",
    grp_release_bundle: "Release アセット & .gitattributes パッケージ管理",
    lbl_gen_release_notes: "GitHub 自動生成ノートを追加",
    lbl_gen_changelog: "リリース時に CHANGELOG.md を自動生成・コミット (generate_changelog)",
    lbl_gen_sha256: "SHA256SUMS.txt を生成してアップロード",
    lbl_log_manual_only: "手動実行のみ（push トリガー無効、実行時に draft／prerelease を選択）",
      lbl_allow_tag_override: "手動実行時にタグ指定でアセット再ビルド／再アップロード (tag_override)",
      lbl_build_portable_bundle: "Windows ポータブル版バンドルをビルド（組込 Python 付、GitHub Release に添付）",
    lbl_asset_files: "追加アセット Glob (asset_files、カンマまたは改行区切り)",
    lbl_dispatch_repo: "リリース後に通知する対象リポジトリ (dispatch_repo、複数指定可・空欄で無効)",
    lbl_dispatch_secret: "クロスリポジトリ通知 Secret 名 (dispatch_token)",
    lbl_dispatch_event: "Dispatch イベント名 (dispatch_event_type)",
    dispatch_linked: "連携済み：{repo}",
    dispatch_linked_multi: "{n} 件連携済み",
    gh_setup_guide_btn: "インストール・ログイン案内",
    dispatch_invalid: "owner/repo 形式で入力",
    dispatch_self_warn: "現在のリポジトリと同一（CI でスキップ）",
    dispatch_ready: "クロスリポジトリ通知準備完了 → {repo}",
    dispatch_missing_secret: "通知用 Secret 未設定: {secret} → {repo}",
    btn_open_gh_secrets: "Secrets 設定を開く ↗",
    lbl_manage_gitattributes: ".gitattributes の export-ignore ブロックを管理（既存の改行設定を維持）",
    lbl_manage_gitignore: ".gitignore の管理ブロックを管理（手動ルールを維持）",
    btn_load_existing_gi: "既存ルールを読込",
    lbl_gitignore_entries: ".gitignore 管理ルール（1行に1つ）",
    btn_rt_refresh: "ファイルツリーを再スキャン",
    lbl_rt_quick_pat: "形式クイック追加：",
    btn_rt_add_pat: "ルール追加",
    rt_empty_hint: "対象プロジェクトを選択するとファイル／フォルダをクリックして除外切替できます",
    rt_badge_managed: "管理",
    rt_badge_manual: "手動",
    rt_badge_tracked: "追跡中",
    rt_manual_ro: "既存の手動ルールで制御されています（元ファイルを直接編集してください）",
    rt_no_files: "（表示できるファイルがありません）",
    rt_load_err: "ファイルツリーを読み込めませんでした（更新直後の場合はローカルサーバーを再起動してください）",
    btn_rt_enable_managed: "未管理 · クリックしてプレビューに追加",
    rt_flt_all: "すべて",
    rt_flt_kept: "保持のみ",
    rt_flt_ignored: "除外のみ",
    rt_flt_warn: "警告のみ",
    rt_expand_all: "展開",
    rt_collapse_all: "折畳",
    rt_copied_rm: "git rm --cached コマンドをコピーしました（{0} 件）",
    gi_none_found: "対象プロジェクトに .gitignore ルールがありません",
    gi_loaded_tpl: ".gitignore ルールを {0} 件読み込みました",
    btn_load_existing_ei: "既存ルールを読込",
    lbl_gitattributes_ei: "export-ignore 除外パス（1行1件）",
    lbl_manage_bundle: ".release_bundle.json を生成してカスタム Release ZIP を作成",
    lbl_bundle_zip_name: "ZIP ファイル名テンプレート (zip_name)",
    lbl_bundle_wrap_root: "最上位フォルダでラップ (wrap_root_dir)",
    lbl_bundle_version_json: "version.json を自動同梱",
    lbl_bundle_include: "含めるパス (include_paths、空欄で全体)",
    lbl_bundle_exclude: "除外ルール (exclude_globs、1行1件)",
    hint_bundle_preview: "上記のルールで対象リポジトリの出力・除外ファイルを試算します",
    btn_preview_bundle: "出力／除外ファイルをプレビュー",
    lbl_dc_thread_id: "thread_id（数字のみ・任意）",
    lbl_dc_thread_name: "thread_name（フォーラムスレッド名・任意）",
    lbl_dc_silent_tags: "silent_tags（サイレント通知タグ・Enter で追加）",
    lbl_dc_prerelease_wh: "プレリリースを PRERELEASE_DISCORD_WEBHOOK に振分",
    lbl_dc_suppress: "サイレント通知を強制 (flags: 4096)",
    lbl_dc_include_assets: "Release アセット一覧・サイズ・DL リンクを自動添付",
    lbl_pypi_smoke: "ビルド後にクリーン venv で smoke_import を実行",
    lbl_pypi_testpypi: "手動 TestPyPI プレビュー公開ジョブを追加",
    btn_open_pypi_wiz: "PyPI 公開ウィザード",
    pypi_wiz_title: "PyPI パッケージ公開ウィザード",
    pypi_wiz_tab_oidc: "OIDC 設定一覧",
    pypi_wiz_hint: "構成・ワークフロー書込・ローカル Wheel 検証・OIDC 連携を順に完了します（完了ステップは自動折畳）。",
    pypi_wiz_step1_lbl: "構成",
    pypi_wiz_step1_title: "パッケージ構成と pyproject.toml",
    pypi_wiz_step1_desc: "pyproject.toml（PEP 621/639）と __init__.py のバージョン定義を確認し、不足分を自動生成します。",
    pypi_wiz_step2_lbl: "ワークフロー",
    pypi_wiz_step2_title: "pypi-publish.yml を書き込み",
    pypi_wiz_step2_desc: "設定を反映し差分プレビュー後に .github/workflows/pypi-publish.yml を書き込みます。",
    pypi_wiz_step3_lbl: "ローカル検証",
    pypi_wiz_step3_title: "Wheel ビルド＆インポート検証",
    pypi_wiz_step3_desc: "クリーン venv で python -m build と smoke_import を実行し、同梱漏れを事前検出します。",
    pypi_wiz_step4_lbl: "OIDC 連携",
    pypi_wiz_step4_title: "GitHub Environment と PyPI OIDC",
    pypi_wiz_step4_desc: "右側の OIDC 設定一覧を使って Trusted Publishing を一度設定し、完了として記録します。",
    lbl_pages_dry_run: "ビルドと検査のみ実行しデプロイをスキップ (dry_run)",
    lbl_site_health: "サイト健全性・サイズサマリーを出力",
    lbl_check_exif: "画像の EXIF／GPS を検査 (check_exif)",
    lbl_strict_exif: "EXIF 検出時に失敗扱い (strict_exif)",
    lbl_check_webp: "未変換の大容量 WebP を検査 (check_webp)",
    lbl_strict_webp: "上限超過の未変換画像で失敗扱い (strict_webp)",
    lbl_webp_warn_kb: "webp_warn_kb（KiB しきい値・既定 500）",
    lbl_req_site_files: "必須出力ファイル (required_site_files)",
    lbl_notify_pages: "デプロイ成功後に公開 URL を Discord へ通知",
    lbl_pages_alert_wh: "失敗時に ALERT_DISCORD_WEBHOOK へ通知",
    lbl_ci_py_matrix: "python_versions マトリクス（任意）",
    lbl_ci_os_list: "os_list マトリクス（任意）",
    lbl_ci_timeout: "timeout_minutes（既定 10）",
    lbl_ci_paths_ignore: "paths-ignore（カンマ区切り・任意）",
    lbl_ci_ruff: "ruff check リンターを実行 (run_ruff)",
    lbl_ci_pip_audit: "pip-audit 脆弱性スキャンを実行",
    lbl_ci_alert_wh: "CI 失敗時に ALERT_DISCORD_WEBHOOK へ通知",
    closed_msg: "ウィザードを安全に終了しました。このタブを閉じて構いません。",
  }
};

window.azuRegisterPageMessages([
  ["寫入失敗", "Write failed", "書き込みに失敗しました"],
  ["同步失敗", "Sync failed", "同期に失敗しました"],
  ["還原失敗", "Rollback failed", "ロールバックに失敗しました"],
  ["使用說明書", "User guide", "使い方"],
  ["工具使用說明書", "Tool user guide", "ツールの使い方"],
  ["工具 …", "Tool …", "ツール …"],
  ["載入中…", "Loading…", "読み込み中…"],
  ["關閉", "Close", "閉じる"],
  ["語言", "Language", "言語"],
  ["今天上午 10:36", "Today at 10:36 AM", "今日 10:36"],
  ["版本與日誌管理", "Version and log manager", "バージョンとログの管理"],
  ["匯出設定", "Export settings", "設定をエクスポート"],
  ["匯入設定", "Import settings", "設定をインポート"],
  ["匯出所有追蹤專案與配色設定為備份 JSON", "Export all tracked projects and color settings as a JSON backup", "追跡中の全プロジェクトと配色設定を JSON にバックアップ"],
  ["從備份 JSON 還原所有追蹤專案與配色設定", "Restore all tracked projects and color settings from a JSON backup", "バックアップ JSON から全プロジェクトと配色設定を復元"],
  ["一併建立本機 .bat 工具入口（關閉分頁自動停止、切換分頁不中斷）", "Create a local .bat launcher (stops when tabs close)", "ローカルの .bat ランチャーも作成（タブを閉じると自動停止）"],
  ["請先於上方「2. 選擇流程」勾選任一工作流，對應的參數設定與預覽區塊將自動顯示。", "Select a workflow in step 2 to show its settings and preview.", "手順 2 でワークフローを選ぶと、設定とプレビューが表示されます。"],
  ["勾選左側流程後，右側將即時顯示對應的 Workflow YAML 與 Discord 預覽。", "Select workflows on the left to preview their YAML and Discord messages.", "左側で選んだワークフローの YAML と Discord メッセージをプレビューします。"],
  ["# 請在左側勾選流程", "# Select a workflow on the left", "# 左側でワークフローを選択してください"],
  ["同步自樣式設定", "Synced from Embed settings", "スタイル設定から同期"],
  ["同步最新樣式", "Sync latest style", "最新スタイルを同期"],
  ["同步自本機日誌 {0}", "Synced from local log {0}", "ローカルログ {0} から同期"],
  ["同步自 Embed 樣式 (範例)", "Synced from Embed settings (sample)", "Embed 設定から同期（サンプル）"],
  ["同步自 Embed 樣式 ({0})", "Synced from Embed settings ({0})", "Embed 設定から同期（{0}）"],
  ["載入預覽中…", "Loading preview…", "プレビューを読み込み中…"],
  ["預覽載入失敗", "Preview failed to load", "プレビューの読み込みに失敗しました"],
  ["日誌", "Logs", "ログ"],
  ["有修改 / 待同步", "Modified / pending sync", "変更あり・同期待ち"],
  ["有修改 / 待同步 ({0} 檔 +{1}/-{2})", "Modified / pending sync ({0} files +{1}/-{2})", "変更あり・同期待ち（{0} ファイル +{1}/-{2}）"],
  ["預覽差異", "Preview diff", "差分を表示"],
  ["正在載入已追蹤專案與同步狀態", "Loading tracked projects and sync status", "追跡中のプロジェクトと同期状態を読み込み中"],
  ["正在計算前後差異", "Computing differences", "差分を計算中"],
  ["無法取得差異", "Could not load the diff", "差分を取得できませんでした"],
  ["前後差異預覽：{0}", "Review changes: {0}", "変更の確認：{0}"],
  ["{0} · 共 {1} 個檔案有變更 (+{2} / -{3})", "{0} · {1} changed file(s) (+{2} / -{3})", "{0}・{1} ファイルに変更 (+{2} / -{3})"],
  ["確認套用同步", "Apply sync", "同期を適用"],
  ["正在同步 專案", "Syncing project", "プロジェクトを同期中"],
  ["正在同步 {0}", "Syncing {0}", "{0} を同期中"],
  ["合併同步：保留目標專案磁碟既有設定並套用最新範本，同時更新追蹤紀錄", "Merge sync: preserve existing disk options, apply latest templates, and update saved record", "マージ同期：ディスク上の既存設定を保持したまま最新テンプレートを適用し記録を更新"],
  ["目前已是最新，仍可強制重新合併同步並更新追蹤紀錄", "Already up to date; click to re-merge and update saved record", "最新ですが再マージして追跡記録を更新できます"],
  ["有 {0} 個已追蹤專案與最新範本有差異，點擊「同步」將自動保留專案既有設定並合併套用最新範本。", "{0} tracked repo(s) differ from latest templates; click 'Sync' to merge existing repo options with the latest templates.", "{0} 件の追跡リポジトリに差分があります。「同期」をクリックすると既存設定を保持したまま最新テンプレートをマージ適用します。"],
  ["已匯出設定備份檔", "Settings backup exported", "設定のバックアップをエクスポートしました"],
  ["匯入失敗", "Import failed", "インポートに失敗しました"],
  ["已還原設定（{0} 個專案設定）", "Restored settings for {0} project(s)", "{0} 件のプロジェクト設定を復元しました"],
  ["無效的備份 JSON", "Invalid backup JSON", "バックアップ JSON が無効です"],
  ["所有已追蹤專案皆為最新，無需同步", "All tracked projects are up to date", "追跡中の全プロジェクトは最新です"],
  ["全部專案同步前後差異預覽", "Review sync changes for all projects", "全プロジェクトの同期差分を確認"],
  ["共 {0} 個檔案將更新（更新前會自動備份）", "{0} file(s) will be backed up and updated", "{0} ファイルをバックアップして更新します"],
  ["確認全部同步", "Sync all projects", "すべて同期"],
  ["與磁碟現有檔案完全一致，無內容差異。", "Contents match the file on disk.", "ディスク上の内容と一致しています。"],
  ["請先選擇目標專案資料夾", "Please select a target repository folder first", "先に対象リポジトリフォルダを選択してください"],
  ["目標專案尚無 export-ignore 規則", "No export-ignore rules found in target .gitattributes", "対象 .gitattributes に export-ignore ルールがありません"],
  ["已載入 {0} 條 export-ignore 規則", "Loaded {0} export-ignore rule(s)", "{0} 件の export-ignore ルールを読み込みました"],
  ["正在掃描專案檔案…", "Scanning repository files…", "リポジトリファイルをスキャン中…"],
  ["已掃描 {0} 檔", "Scanned {0} file(s)", "{0} ファイルをスキャン"],
  ["保留 {0} 檔", "Keep {0}", "出力 {0}"],
  ["排除 {0} 檔", "Exclude {0}", "除外 {0}"],
  ["打包 {0} 檔", "Pack {0}", "同梱 {0}"],
  ["檢視排除清單", "View excluded files", "除外リストを表示"],
  ["檢視打包清單", "View bundled files", "同梱リストを表示"],
  ["（僅顯示前 {0} 筆）", "(showing first {0})", "（先頭 {0} 件のみ表示）"],
  ["已達掃描上限，僅顯示部分結果", "Scan limit reached; partial preview shown", "スキャン上限に達したため一部のみ表示"],
  ["（無）", "(none)", "（なし）"],
  ["已託管 {0} 條", "Managed ({0})", "管理中 {0} 件"],
  ["已自動帶入 {0} 條規則", "Auto-imported {0} rule(s)", "{0} 件のルールを自動読込"],
  ["內建打包腳本", "Built-in bundle script", "内蔵パッケージスクリプト"],
  ["已自 {0} 自動帶入參考規則（勾選上方即產生 .release_bundle.json）", "Auto-filled reference rules from {0} (check above to generate .release_bundle.json)", "{0} から参考ルールを自動入力しました（上をチェックすると .release_bundle.json を生成）"],
  ["檢視參考規則", "View reference rules", "参考ルールを表示"],
  ["隱藏參考規則", "Hide reference rules", "参考ルールを非表示"],
  ["參考預覽", "Reference preview", "参考プレビュー"],
  ["自動啟用", "Auto-enabled", "自動有効"],
  ["尚未設定任何 Release 資產（asset_files 或 .release_bundle.json），CI 將略過 SHA256SUMS.txt。", "No Release assets configured (asset_files or .release_bundle.json); CI will skip SHA256SUMS.txt.", "Release アセット（asset_files / .release_bundle.json）が未設定のため SHA256SUMS.txt はスキップされます。"],
  ["靜音推播 (flags: 4096)", "Silent (flags: 4096)", "サイレント通知 (flags: 4096)"],
  ["預覽版分流頻道", "Prerelease channel", "プレリリース用チャンネル"],
  ["已啟用預覽版雙頻道", "Dual-channel prerelease", "プレリリース2チャンネル対応"],
  ["討論串 #{0}", "Thread #{0}", "スレッド #{0}"],
  ["論壇標題：{0}", "Forum title: {0}", "フォーラム名：{0}"],
  ["已指定 thread_id，Discord 將略過此欄", "Ignored when thread_id is set", "thread_id 指定時は無視されます"],
]);

const initialLang = window.azuGetLang();
let currentLang = initialLang === "zh-Hant" ? "zh-TW" : initialLang;
let generatedFiles = {};
let activeFile = "";
let validationErrors = [];
let targetInfo = { valid: false, conflicts: [], warnings: [] };
let refreshTimer = null;

function t(key) {
  return (I18N[currentLang] && I18N[currentLang][key]) || I18N["zh-TW"][key] || key;
}

function esc(s) { return window.azuEsc(s); }
function toast(msg, isErr = false) { if (window.azuToast) window.azuToast(msg, Boolean(isErr)); }
function _wizFetch(url, body, extra) {
  const opts = Object.assign({ label: false, silent: true }, extra || {});
  if (body !== undefined) {
    opts.method = "POST";
    opts.body = body;
  }
  return window.azuFetch(url, opts);
}

if (typeof window.azuRegisterI18nDict === "function") window.azuRegisterI18nDict(I18N);

function applyI18n() {
  document.documentElement.lang = currentLang;
  document.title = t("app_title");
  $("langSelect").value = currentLang;
  $("targetDir").placeholder = t("target_placeholder");
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    if (I18N[currentLang] && I18N[currentLang][k]) {
      el.textContent = I18N[currentLang][k];
    }
  });
}

const _WIZ_WF_BOXES = [
  ["wf_discord", "discord"],
  ["wf_log", "log_release"],
  ["wf_pypi", "pypi"],
  ["wf_pages", "pages"],
  ["wf_python_ci", "python_ci"],
  ["wf_node_ci", "node_ci"],
  ["wf_link_check", "link_check"],
  ["wf_wiki_sync", "wiki_sync"],
  ["wf_dependabot", "dependabot"],
  ["wf_community", "community"],
];

// Declarative field schema: [domId, optionKey, type ("val"|"trim"|"chk"), defaultVal, nullishFallback?, scaffoldOnly?]
const _WIZ_FIELDS = [
  ["p_site_url", "site_url", "val", ""],
  ["p_banner_url", "banner_url", "val", ""],
  ["p_docs_url", "docs_url", "val", ""],
  ["p_thumb_url", "thumbnail_url", "val", ""],
  ["p_changelog_url", "changelog_url", "val", ""],
  ["p_role_id", "mention_role_id", "val", ""],
  ["p_author_mode", "author_mode", "val", ""],
  ["p_author_name", "author_name", "val", ""],
  ["p_author_url", "author_url", "val", ""],
  ["p_author_icon_url", "author_icon_url", "val", ""],
  ["p_package_name", "package_name", "val", ""],
  ["p_pypi_package", "pypi_package", "trim", ""],
  ["p_env_name", "environment_name", "val", "pypi"],
  ["p_exclude_dirs", "exclude_dirs", "val", "logs", true],
  ["p_py_ver", "python_version", "val", "3.12"],
  ["p_sync_ver", "sync_version_from_logs", "chk", false],
  ["p_pypi_test_cmd", "test_command", "val", "python -m unittest discover -s tests -v"],
  ["p_ver_chk_cmd", "version_check_command", "val", ""],
  ["p_log_draft", "draft", "chk", true],
  ["p_log_update_draft", "update_draft", "chk", true],
  ["p_log_pre", "prerelease", "chk", false],
  ["p_skip_gh", "include_skip_github_input", "chk", false],
  ["p_pages_dispatch_types", "pages_dispatch_types", "val", ""],
  ["p_owner_repo", "owner_repo", "trim", ""],
  ["p_wf_ref", "ref", "val", "main"],
  ["p_default_branch", "default_branch", "trim", "main"],
  ["p_title_format", "title_format", "val", "tag"],
  ["p_require_ci", "require_ci", "chk", true],
  ["p_node_ci_ver", "node_ci_version", "trim", "22"],
  ["p_node_ci_pm", "node_ci_pm", "val", "npm"],
  ["p_node_ci_workdir", "node_ci_workdir", "trim", "."],
  ["p_node_ci_install", "node_ci_install_cmd", "trim", ""],
  ["p_node_ci_lint", "node_ci_lint_cmd", "trim", ""],
  ["p_node_ci_test", "node_ci_test_cmd", "val", "npm test", true],
  ["p_node_ci_build", "node_ci_build_cmd", "trim", ""],
  ["p_lc_target_dir", "link_check_target_dir", "trim", "."],
  ["p_lc_schedule", "link_check_schedule", "trim", "0 2 * * 1", true],
  ["p_lc_ignore_paths", "link_check_ignore_paths", "trim", ""],
  ["p_lc_ignore_domains", "link_check_ignore_domains", "trim", ""],
  ["p_lc_include_html", "link_check_include_html", "chk", false],
  ["p_lc_strict", "link_check_strict", "chk", true],
  ["p_lc_strict_warn", "link_check_strict_warn", "chk", false],
  ["p_lc_discord_alert", "link_check_discord_alert", "chk", false],
  ["p_wiki_docs_dir", "wiki_docs_dir", "trim", "docs"],
  ["p_wiki_exclude", "wiki_exclude_patterns", "trim", ""],
  ["p_wiki_py_ver", "wiki_python_version", "trim", "3.12"],
  ["p_wiki_sync_readme", "wiki_sync_readme", "chk", true],
  ["p_wiki_gen_sidebar", "wiki_generate_sidebar", "chk", true],
  ["p_wiki_rewrite_img", "wiki_rewrite_images", "chk", true],
  ["p_dep_interval", "dependabot_interval", "val", "weekly"],
  ["p_dep_pip", "dependabot_pip", "chk", false],
  ["p_dep_npm", "dependabot_npm", "chk", false],
  ["p_ci_py_ver", "ci_python_version", "trim", "3.12"],
  ["p_ci_req_file", "ci_requirements_file", "trim", ""],
  ["p_ci_editable", "install_editable", "chk", false],
  ["p_ci_compile_paths", "compile_paths", "trim", ".", true],
  ["p_ci_test_cmd", "ci_test_command", "trim", "python -m unittest discover -s tests", true],
  ["p_chk_text", "check_text_encoding", "chk", true],
  ["p_strict_text", "strict_text_warnings", "chk", false],
  ["p_chk_guard", "check_repo_guard", "chk", true],
  ["p_forbid_ori", "forbid_ori", "chk", false],
  ["p_forbid_patterns", "forbid_patterns", "trim", ""],
  ["p_extra_with", "extra_with_yaml", "val", ""],
  ["p_logs_dir", "logs_dir", "val", "logs"],
  ["p_tag_prefix", "tag_prefix", "val", "v"],
  ["p_log_release_manual_only", "log_release_manual_only", "chk", false],
    ["p_chain_discord", "chain_discord_from_log", "chk", true],
  ["p_deploy_branch", "deploy_branch", "val", "main"],
  ["p_trigger_branches", "trigger_branches", "val", "main"],
  ["p_publish_dir", "publish_dir", "val", ".gh-pages-temp"],
  ["p_pages_py_ver", "pages_python_version", "trim", "3.12", true],
  ["p_node_ver", "pages_node_version", "val", ""],
  ["p_req_file", "requirements_file", "val", ""],
  ["p_inv_dir", "inventory_dir", "val", ""],
  ["p_pages_test_cmd", "pages_test_command", "val", ""],
  ["p_cache_prefix", "cache_key_prefix", "val", ""],
  ["p_build_cmd", "build_command", "val", ""],
  ["p_cache_paths", "cache_paths", "val", ""],
  ["p_gh_sync", "use_gh_sync_token", "chk", false],
  ["wf_scaffold_logs", "scaffold_logs", "chk", false, false, true],
  ["wf_scaffold_bat", "scaffold_dev_bat", "chk", false, false, true],
  ["p_init_ver", "init_version", "val", "", false, true],
  ["p_init_status", "init_status", "val", "", false, true],
  ["p_init_desc", "init_description", "val", "", false, true],
  ["p_gen_release_notes", "generate_release_notes", "chk", false],
  ["p_gen_changelog", "generate_changelog", "chk", false],
  ["p_gen_sha256", "generate_sha256", "chk", false],
  ["p_allow_tag_override", "allow_tag_override", "chk", false],
  ["p_build_portable_bundle", "build_portable_bundle", "chk", false],
  ["p_asset_files", "asset_files", "trim", ""],
  ["p_dispatch_repo", "dispatch_repo", "trim", ""],
  ["p_dispatch_token_secret", "dispatch_token_secret", "trim", "MAIN_PAGE_DISPATCH_TOKEN"],
  ["p_dispatch_event_type", "dispatch_event_type", "trim", "sync-github-metadata"],
  ["p_manage_gitattributes", "manage_gitattributes", "chk", false],
  ["p_gitattributes_ei", "gitattributes_export_ignore", "val", ""],
  ["p_manage_gitignore", "manage_gitignore", "chk", false],
  ["p_gitignore_entries", "gitignore_entries", "val", ""],
  ["p_manage_bundle", "manage_release_bundle", "chk", false],
  ["p_bundle_zip_name", "bundle_zip_name", "trim", "{repo}-{tag}.zip"],
  ["p_bundle_wrap_root", "bundle_wrap_root_dir", "chk", true],
  ["p_bundle_version_json", "bundle_version_json", "chk", false],
  ["p_bundle_include", "bundle_include_paths", "val", ""],
  ["p_bundle_exclude", "bundle_exclude_globs", "val", ""],
  ["p_dc_thread_id", "discord_thread_id", "trim", ""],
  ["p_dc_thread_name", "discord_thread_name", "trim", ""],
  ["p_dc_silent_tags", "discord_silent_tags", "trim", ""],
  ["p_dc_prerelease_wh", "use_prerelease_webhook", "chk", false],
  ["p_dc_suppress", "discord_suppress_notifications", "chk", false],
  ["p_dc_include_assets", "discord_include_assets", "chk", false],
  ["p_pypi_smoke", "pypi_smoke_import", "chk", false],
  ["p_pypi_testpypi", "enable_testpypi", "chk", false],
  ["p_pages_dry_run", "pages_dry_run", "chk", false],
  ["p_site_health", "site_health_check", "chk", false],
  ["p_check_exif", "check_exif", "chk", false],
  ["p_strict_exif", "strict_exif", "chk", false],
  ["p_check_webp", "check_webp", "chk", false],
  ["p_strict_webp", "strict_webp", "chk", false],
  ["p_webp_warn_kb", "webp_warn_kb", "trim", "500"],
  ["p_req_site_files", "required_site_files", "trim", ""],
  ["p_notify_pages", "notify_pages_deploy", "chk", false],
  ["p_pages_alert_wh", "pages_alert_webhook", "chk", false],
  ["p_ci_py_matrix", "ci_python_versions", "trim", ""],
  ["p_ci_os_list", "ci_os_list", "trim", ""],
  ["p_ci_timeout", "ci_timeout_minutes", "trim", "10"],
  ["p_ci_paths_ignore", "ci_paths_ignore", "trim", ""],
  ["p_ci_ruff", "ci_run_ruff", "chk", false],
  ["p_ci_pip_audit", "ci_run_pip_audit", "chk", false],
  ["p_ci_alert_wh", "ci_alert_webhook", "chk", false],
];

function getOptions() {
  const wfs = _WIZ_WF_BOXES.filter(([id]) => $(id) && $(id).checked).map(([, wf]) => wf);
  const out = { workflows: wfs };
  for (const [id, key, kind, defVal, useNullish] of _WIZ_FIELDS) {
    const el = $(id);
    if (!el) { out[key] = defVal; continue; }
    if (kind === "chk") {
      out[key] = Boolean(el.checked);
    } else {
      const raw = kind === "trim" ? el.value.trim() : el.value;
      out[key] = useNullish ? raw : (defVal && !raw ? defVal : raw);
    }
  }
  const hasPypi = $("wf_pypi") && $("wf_pypi").checked;
  const pkg = hasPypi ? ($("p_package_name").value || "").trim() : "";
  const pypiDist = hasPypi && $("p_pypi_package") ? ($("p_pypi_package").value || "").trim() : "";
  out.package_name = pkg;
  out.pypi_package = pypiDist || pkg;
  return out;
}

function applyOptionsToDom(o, { includeScaffold = false } = {}) {
  const srcObj = o || {};
  const wfs = new Set(srcObj.workflows || []);
  for (const [id, wf] of _WIZ_WF_BOXES) {
    const el = $(id);
    if (el) el.checked = wfs.has(wf);
  }
  for (const [id, key, kind, defVal, useNullish, scaffoldOnly] of _WIZ_FIELDS) {
    if (scaffoldOnly && !includeScaffold) {
      if (id === "wf_scaffold_logs" && $(id)) $(id).checked = false;
      continue;
    }
    const el = $(id);
    if (!el) continue;
    const v = srcObj[key];
    if (kind === "chk") {
      if (key === "build_portable_bundle" && v === undefined && srcObj.self_hosted) {
        el.checked = true;
      } else {
        el.checked = defVal === true ? (v !== false) : Boolean(v);
      }
    } else if (useNullish) {
      el.value = v ?? defVal;
    } else {
      el.value = v || defVal;
    }
  }
  if (typeof syncEiPresetChips === "function") syncEiPresetChips();
  if (typeof syncGiPresetChips === "function") syncGiPresetChips();
  if (typeof syncSilentTagsFromHidden === "function") syncSilentTagsFromHidden();
  if (typeof syncOptPanelGlow === "function") syncOptPanelGlow();
}

let _detectedBundleSource = "";
let _bundleRefOpen = false;

function _setToggleDisabled(inputId, disabled) {
  const el = $(inputId);
  if (!el) return;
  el.disabled = Boolean(disabled);
  const wrap = el.closest(".toggle, .field");
  if (wrap) wrap.classList.toggle("is-disabled", Boolean(disabled));
}

function syncDependentControls() {
  const hasExif = $("p_check_exif") ? $("p_check_exif").checked : false;
  const hasWebp = $("p_check_webp") ? $("p_check_webp").checked : false;
  const hasText = $("p_chk_text") ? $("p_chk_text").checked : true;
  const hasGuard = $("p_chk_guard") ? $("p_chk_guard").checked : true;
  _setToggleDisabled("p_strict_exif", !hasExif);
  _setToggleDisabled("p_strict_webp", !hasWebp);
  _setToggleDisabled("p_webp_warn_kb", !hasWebp);
  _setToggleDisabled("p_strict_text", !hasText);
  _setToggleDisabled("p_forbid_ori", !hasGuard);
  _setToggleDisabled("p_forbid_patterns", !hasGuard);

  const hasTid = Boolean($("p_dc_thread_id") && $("p_dc_thread_id").value.trim());
  const tnEl = $("p_dc_thread_name");
  if (tnEl) {
    if (!tnEl.dataset.origPlaceholder) tnEl.dataset.origPlaceholder = tnEl.placeholder || "";
    _setToggleDisabled("p_dc_thread_name", hasTid);
    tnEl.placeholder = hasTid ? "已指定 thread_id，Discord 將略過此欄" : tnEl.dataset.origPlaceholder;
    if (window.azuApplyI18n && tnEl.parentElement) window.azuApplyI18n(tnEl.parentElement);
  }

  const reqFiles = Boolean($("p_req_site_files") && $("p_req_site_files").value.trim());
  const shNote = $("siteHealthAutoNote");
  if (shNote) shNote.classList.toggle("hidden", !(reqFiles && !$("p_site_health").checked));

  const shaOn = Boolean($("p_gen_sha256") && $("p_gen_sha256").checked);
  const hasAssets = Boolean(
    ($("p_manage_bundle") && $("p_manage_bundle").checked) ||
    ($("p_build_portable_bundle") && $("p_build_portable_bundle").checked) ||
    ($("p_asset_files") && $("p_asset_files").value.trim()) ||
    (targetInfo && targetInfo.self_hosted)
  );
  if ($("sha256NoAssetHint")) {
    $("sha256NoAssetHint").classList.toggle("hidden", !(shaOn && $("wf_log").checked && !hasAssets));
  }
}

const _DISPATCH_REPO_RE = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;

function normalizeDispatchRepo(raw) {
  const s = String(raw || "").trim();
  if (!s) return "";
  const m = s.match(/^(?:https?:\/\/)?(?:www\.)?github\.com\/([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+?)(?:\.git)?(?:[\/?#].*)?$/i);
  return m ? m[1] : s;
}

function parseDispatchRepos(raw) {
  const seen = new Set();
  const out = [];
  String(raw || "")
    .split(/[,，;\r\n]+/)
    .forEach((part) => {
      const norm = normalizeDispatchRepo(part);
      if (!norm) return;
      const key = norm.toLowerCase();
      if (seen.has(key)) return;
      seen.add(key);
      out.push(norm);
    });
  return out;
}

function getDispatchLinkState() {
  const raw = ($("p_dispatch_repo") && $("p_dispatch_repo").value || "").trim();
  const repos = parseDispatchRepos(raw);
  const currentSlug = (typeof targetInfo === "object" && targetInfo && targetInfo.github_slug) ? String(targetInfo.github_slug).trim() : "";
  const selfKey = currentSlug.toLowerCase();
  const validRepos = [];
  const invalidRepos = [];
  const selfRepos = [];
  repos.forEach((r) => {
    if (!_DISPATCH_REPO_RE.test(r)) invalidRepos.push(r);
    else if (selfKey && r.toLowerCase() === selfKey) selfRepos.push(r);
    else validRepos.push(r);
  });
  const repo = validRepos.length ? validRepos.join(", ") : repos.join(", ");
  const valid = repos.length > 0 && invalidRepos.length === 0;
  const isSelf = repos.length > 0 && validRepos.length === 0 && selfRepos.length > 0;
  const secret = ($("p_dispatch_token_secret") && $("p_dispatch_token_secret").value || "").trim() || "MAIN_PAGE_DISPATCH_TOKEN";
  return { repo, repos, validRepos, invalidRepos, selfRepos, valid, isSelf, secret, currentSlug };
}

function syncDispatchRepoDatalist() {
  const selfSlug = (typeof targetInfo === "object" && targetInfo && targetInfo.github_slug)
    ? String(targetInfo.github_slug).trim().toLowerCase() : "";
  const seen = new Set();
  const candidates = [];
  const addSlug = (raw) => {
    parseDispatchRepos(raw).forEach((s) => {
      if (!_DISPATCH_REPO_RE.test(s)) return;
      const key = s.toLowerCase();
      if (key === selfSlug || seen.has(key)) return;
      seen.add(key);
      candidates.push(s);
    });
  };
  (typeof trackedRepos !== "undefined" && trackedRepos ? trackedRepos : []).forEach((r) => {
    if (!r) return;
    addSlug(r.github_slug);
    if (r.options) {
      addSlug(r.options.dispatch_repo);
      if (String(r.options.site_url || "").includes("github.com/")) addSlug(r.options.site_url);
    }
  });
  if (window._dispatchTagWidget && typeof window._dispatchTagWidget.setSuggestions === "function") {
    window._dispatchTagWidget.setSuggestions(candidates);
  }
}

function updateReleaseBundlePill() {
  const pill = $("relBundleHintPill");
  if (!pill) return;
  const gaManaged = Boolean($("p_manage_gitattributes") && $("p_manage_gitattributes").checked);
  const giManaged = Boolean($("p_manage_gitignore") && $("p_manage_gitignore").checked);
  const bundleManaged = Boolean($("p_manage_bundle") && $("p_manage_bundle").checked);
  const eiCount = typeof _getEiLines === "function" ? _getEiLines().length : 0;
  const giCount = typeof _getGiLines === "function" ? _getGiLines().length : 0;
  const badges = [];
  if (gaManaged && eiCount) badges.push(["ok", `export-ignore ${eiCount}`]);
  else if (eiCount) badges.push(["info", `export-ignore ${eiCount}`]);
  if (giManaged && giCount) badges.push(["ok", `.gitignore ${giCount}`]);
  else if (giCount) badges.push(["info", `.gitignore ${giCount}`]);
  if (bundleManaged) badges.push(["ok", ".release_bundle.json"]);
  else if (_detectedBundleSource) badges.push(["info", "內建打包腳本"]);
  if ($("p_build_portable_bundle") && $("p_build_portable_bundle").checked) badges.push(["ok", "win64-portable"]);
  const st = getDispatchLinkState();
  if ($("dispatchExtraFields")) $("dispatchExtraFields").classList.toggle("hidden", !st.repo);
  const sumPill = $("dispatchSummaryPill");
  const setDispPills = (cls, txt) => {
    if (sumPill) { sumPill.className = cls ? `pill ${cls}` : "pill hidden"; sumPill.textContent = txt; }
  };
  if (st.repos && st.repos.length) {
    if (st.invalidRepos.length) setDispPills("warn", t("dispatch_invalid"));
    else if (!st.validRepos.length && st.selfRepos.length) setDispPills("warn", t("dispatch_self_warn"));
    else setDispPills("ok", t("dispatch_linked_multi").replace("{n}", String(st.validRepos.length)));
  } else {
    setDispPills("", "");
  }
  if (badges.length) {
    pill.style.display = "inline-flex";
    pill.innerHTML = badges.map(([cls, txt]) => `<span class="pill ${cls}" style="font-size:11px;font-weight:500;">${esc(txt)}</span>`).join("");
    if (window.azuApplyI18n) window.azuApplyI18n(pill);
  } else {
    pill.style.display = "none";
    pill.innerHTML = "";
  }
}

function updateGroupVisibility() {
  const hasDiscord = $("wf_discord").checked || ($("wf_log").checked && $("p_chain_discord").checked);
  const hasPypi = $("wf_pypi").checked;
  const hasLog = $("wf_log").checked;
  const hasScaffold = $("wf_scaffold_logs").checked;
  const hasPages = $("wf_pages").checked;
  const hasPyCi = $("wf_python_ci").checked;
  const hasNodeCi = $("wf_node_ci").checked;
  const hasLinkCheck = $("wf_link_check") ? $("wf_link_check").checked : false;
  const hasWikiSync = $("wf_wiki_sync") ? $("wf_wiki_sync").checked : false;
  const hasDependabot = $("wf_dependabot").checked;
  const hasCommunity = $("wf_community") ? $("wf_community").checked : false;
  $("grp-discord").classList.toggle("hidden", !hasDiscord);
  $("dcPreviewCard").classList.toggle("hidden", !hasDiscord);
  $("grp-pypi").classList.toggle("hidden", !hasPypi);
  if (hasPypi && typeof window.refreshPypiWizBadge === "function") window.refreshPypiWizBadge();
  $("grp-log").classList.toggle("hidden", !hasLog && !hasScaffold);
  $("grp-scaffold").classList.toggle("hidden", !hasScaffold);
  $("grp-pages").classList.toggle("hidden", !hasPages);
  $("grp-python-ci").classList.toggle("hidden", !hasPyCi);
  $("grp-node-ci").classList.toggle("hidden", !hasNodeCi);
  if ($("grp-link-check")) $("grp-link-check").classList.toggle("hidden", !hasLinkCheck);
  if ($("grp-wiki-sync")) $("grp-wiki-sync").classList.toggle("hidden", !hasWikiSync);
  $("grp-dependabot").classList.toggle("hidden", !hasDependabot);
  $("grp-gates").classList.toggle("hidden", !hasPages && !hasPyCi);
  if ($("relLogReleaseOpts")) $("relLogReleaseOpts").classList.toggle("hidden", !hasLog);
  if ($("grp-dispatch")) $("grp-dispatch").classList.toggle("hidden", !hasLog && !hasDiscord);
  if ($("wrap_require_ci")) {
    const isSelfHosted = Boolean(targetInfo && targetInfo.self_hosted);
    $("wrap_require_ci").classList.toggle("hidden", !(isSelfHosted || hasPyCi || hasNodeCi));
  }
  const hasBat = $("wf_scaffold_bat") ? $("wf_scaffold_bat").checked : false;
  const hasGa = $("p_manage_gitattributes") ? $("p_manage_gitattributes").checked : false;
  const hasGi = $("p_manage_gitignore") ? $("p_manage_gitignore").checked : false;
  const hasBundle = $("p_manage_bundle") ? $("p_manage_bundle").checked : false;
  if ($("bundleConfigFields")) $("bundleConfigFields").classList.toggle("hidden", !hasBundle && !_bundleRefOpen);
  if ($("bundleAutoHintWrap")) $("bundleAutoHintWrap").style.display = (!hasBundle && _detectedBundleSource) ? "flex" : "none";
  const refBtn = $("toggleBundleRefBtn");
  if (refBtn) {
    const lbl = _bundleRefOpen ? "隱藏參考規則" : "檢視參考規則";
    if (window.azuSetText) window.azuSetText(refBtn, lbl); else refBtn.textContent = lbl;
  }
  const anyOn = hasDiscord || hasPypi || hasLog || hasScaffold || hasPages || hasPyCi || hasNodeCi || hasLinkCheck || hasWikiSync || hasDependabot || hasCommunity || hasGa || hasGi || hasBundle;
  const anyPreview = anyOn || hasBat;
  if ($("noOptHint")) $("noOptHint").classList.toggle("hidden", anyOn);
  if ($("wfPreviewCard")) $("wfPreviewCard").classList.toggle("hidden", !anyPreview);
  if ($("rightEmptyHint")) $("rightEmptyHint").classList.toggle("hidden", anyPreview);
  syncDependentControls();
  updateReleaseBundlePill();
  syncDispatchRepoDatalist();
  if (typeof syncOptPanelGlow === "function") syncOptPanelGlow();
}

function updateWriteButtonState() {
  const names = Object.keys(generatedFiles);
  const canWrite = targetInfo.valid && validationErrors.length === 0 && names.length > 0;
  const btn = $("openConfirmBtn");
  btn.disabled = !canWrite;
  const hasWf = names.some((n) => n.startsWith(".github/workflows/"));
  const hasRoot = names.some((n) => !n.startsWith(".github/workflows/"));
  const key = (hasWf && hasRoot) ? "btn_write_mixed" : ((!hasWf && hasRoot) ? "btn_write_cfg" : "btn_write");
  btn.setAttribute("data-i18n", key);
  btn.textContent = t(key);
}

function renderTabs() {
  const names = Object.keys(generatedFiles);
  if (!names.length) {
    $("fileTabs").innerHTML = "";
    $("codePreview").translate = true;
    $("codePreview").textContent = t("empty_preview");
    activeFile = "";
    return;
  }
  if (!generatedFiles[activeFile]) activeFile = names[0];
  $("fileTabs").innerHTML = names.map((n) =>
    `<button class="tab-btn ${n === activeFile ? "active" : ""}" data-file="${esc(n)}">${esc(n.replace(".github/workflows/", ""))}</button>`
  ).join("");
  $("codePreview").translate = false;
  $("codePreview").textContent = generatedFiles[activeFile];
  document.querySelectorAll("[data-file]").forEach((b) => {
    b.addEventListener("click", () => { activeFile = b.dataset.file; renderTabs(); });
  });
}

function renderTargetStatus() {
  const box = $("targetStatus");
  const raw = $("targetDir").value.trim();
  if (!raw) { box.style.display = "none"; return; }
  box.style.display = "flex";
  if (!targetInfo.valid) {
    box.className = "status-box err";
    box.innerHTML = `<div>${esc(targetInfo.error || "")}</div>`;
    return;
  }
  const hasWarn = (targetInfo.warnings && targetInfo.warnings.length > 0) || (targetInfo.conflicts && targetInfo.conflicts.length > 0);
  box.className = "status-box " + (hasWarn ? "warn" : "ok");
  const pySuffix = targetInfo.detected_package ? ` (${esc(targetInfo.detected_package)})` : "";
  const badges = [
    `<span class="pill ${targetInfo.is_git ? "ok" : "warn"}">${esc(targetInfo.is_git ? t("badge_git_ok") : t("badge_git_warn"))}</span>`,
    targetInfo.has_pyproject ? `<span class="pill ok">${esc(t("badge_py"))}${pySuffix}</span>` : "",
    targetInfo.has_logs ? `<span class="pill ok">${esc(t("badge_logs"))}</span>` : "",
  ].filter(Boolean).join("");
  const warns = (targetInfo.warnings || []).map((w) => `<div>${esc(w)}</div>`).join("");
  const conflicts = (targetInfo.conflicts || []).length
    ? `<div>${esc(t("conflict_msg"))}<strong>${esc(targetInfo.conflicts.join(", "))}</strong>${esc(t("conflict_hint"))}</div>`
    : `<div style="color:#34d399;">${esc(t("no_conflict"))}</div>`;
  box.innerHTML = `<div class="badges">${badges}</div>${warns}${conflicts}`;
}

async function refreshAll(inspectDir = true) {
  updateGroupVisibility();
  const opts = getOptions();
  const tDir = ($("targetDir") && $("targetDir").value || "").trim();
  const wantInspect = Boolean(inspectDir && tDir);
  let data;
  try {
    data = await _wizFetch("/api/generate", { ...opts, target_dir: tDir, lang: currentLang, include_inspect: wantInspect }, { checkOk: false });
  } catch (err) {
    toast(err.message || "產生失敗", true);
    return;
  }
  generatedFiles = data.files || {};
  validationErrors = data.errors || [];
  if (wantInspect) {
    if (data.target_info) {
      targetInfo = data.target_info;
    } else {
      try {
        targetInfo = await _wizFetch("/api/inspect-target", { target_dir: tDir, options: opts, lang: currentLang }, { checkOk: false });
      } catch (err) {
        targetInfo = { valid: false, conflicts: [], warnings: [] };
        toast(err.message || "檢查失敗", true);
      }
    }
    if (targetInfo.valid && targetInfo.detected_package && !$("p_package_name").value.trim()) {
      $("p_package_name").value = targetInfo.detected_package;
    }
    if (targetInfo.valid && targetInfo.detected_pypi_package && $("p_pypi_package") && !$("p_pypi_package").value.trim()
        && targetInfo.detected_pypi_package !== $("p_package_name").value.trim()) {
      $("p_pypi_package").value = targetInfo.detected_pypi_package;
    }
  } else if (!tDir) {
    targetInfo = { valid: false, conflicts: [], warnings: [] };
  }
  renderTabs();
  const hasFiles = Object.keys(generatedFiles).length > 0;
  $("wfPreviewCard").classList.toggle("collapsed", !hasFiles || wfCardManualCollapsed);
  refreshDiscordEmbedPreview(opts);
  $("checklist").innerHTML = (data.checklist || []).map((c) => `<li>${esc(c)}</li>`).join("") || `<li>${esc(t("no_extra"))}</li>`;

  const vBox = $("validationBox");
  if (validationErrors.length) {
    vBox.style.display = "flex";
    vBox.innerHTML = validationErrors.map((e) => `<div>${esc(e)}</div>`).join("");
  } else {
    vBox.style.display = "none";
  }
  renderTargetStatus();
  updateGroupVisibility();
  updateWriteButtonState();
  if (tDir && typeof refreshRuleTree === "function" && _rtLoadedDir !== tDir) {
    refreshRuleTree();
  }
}

function scheduleRefresh() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(() => refreshAll(true), 120);
}

if (typeof window.azuPopulateLangSelect === "function") window.azuPopulateLangSelect($("langSelect"), { zhValue: "zh-TW" });
  $("langSelect").addEventListener("change", (e) => window.azuSetLang(e.target.value));

const _DC_AUTO_FILL_IDS = [
  "p_author_mode", "p_author_name", "p_author_url", "p_author_icon_url",
];
if ($("dcSyncStyleBtn")) {
  $("dcSyncStyleBtn").addEventListener("click", () => {
    _DC_AUTO_FILL_IDS.forEach((id) => {
      if ($(id)) delete $(id).dataset.userCleared;
    });
    _lastDcPreviewKey = "";
    if (typeof refreshAll === "function") refreshAll(true);
  });
}
_DC_AUTO_FILL_IDS.forEach((id) => {
  const el = $(id);
  if (!el) return;
  const ev = el.tagName === "SELECT" ? "change" : "input";
  el.addEventListener(ev, () => {
    if (!el.value.trim()) el.dataset.userCleared = "1";
    else delete el.dataset.userCleared;
  });
});


function resetDetectedReleaseFields() {
  $("p_manage_gitattributes").checked = false;
  $("p_gitattributes_ei").value = "";
  if ($("p_manage_gitignore")) $("p_manage_gitignore").checked = false;
  if ($("p_gitignore_entries")) $("p_gitignore_entries").value = "";
  $("p_manage_bundle").checked = false;
  $("p_bundle_zip_name").value = "{repo}-{tag}.zip";
  $("p_bundle_include").value = "";
  $("p_bundle_exclude").value = "";
  $("p_bundle_wrap_root").checked = true;
  $("p_bundle_version_json").checked = false;
  _detectedBundleSource = "";
  _bundleRefOpen = false;
  if ($("bundlePreviewBox")) $("bundlePreviewBox").style.display = "none";
}

function applyDetectedReleaseConfig(parsed, opts) {
  const hint = $("bundleAutoHint");
  const o = opts || {};
  const p = parsed || {};
  const detEi = Array.isArray(p.detected_export_ignore) ? p.detected_export_ignore : [];
  const gaManaged = Boolean(p.gitattributes_managed || o.manage_gitattributes);

  if (!gaManaged && !String(o.gitattributes_export_ignore || "").trim() && detEi.length) {
    $("p_gitattributes_ei").value = detEi.join("\n");
    $("p_manage_gitattributes").checked = false;
  }
  const detGi = Array.isArray(p.detected_gitignore) ? p.detected_gitignore : [];
  const giManaged = Boolean(p.gitignore_managed || o.manage_gitignore);
  if (!giManaged && !String(o.gitignore_entries || "").trim() && detGi.length && $("p_gitignore_entries")) {
    $("p_gitignore_entries").value = detGi.join("\n");
    if ($("p_manage_gitignore")) $("p_manage_gitignore").checked = false;
  }

  const detB = p.detected_bundle && typeof p.detected_bundle === "object" ? p.detected_bundle : null;
  _detectedBundleSource = (!o.manage_release_bundle && detB) ? (detB.source || "scripts/build_release_bundle.py") : "";
  _bundleRefOpen = false;
  if (_detectedBundleSource && detB) {
    if (detB.zip_name) $("p_bundle_zip_name").value = detB.zip_name;
    if (Array.isArray(detB.include_paths)) $("p_bundle_include").value = detB.include_paths.join("\n");
    if (Array.isArray(detB.exclude_globs)) $("p_bundle_exclude").value = detB.exclude_globs.join("\n");
    $("p_bundle_wrap_root").checked = detB.wrap_root_dir !== false;
    $("p_bundle_version_json").checked = Boolean(detB.version_json);
    if (hint) {
      const hTxt = `已自 ${_detectedBundleSource} 自動帶入參考規則（勾選上方即產生 .release_bundle.json）`;
      if (window.azuSetText) window.azuSetText(hint, hTxt); else hint.textContent = hTxt;
    }
  }
  syncEiPresetChips();
  if (typeof syncGiPresetChips === "function") syncGiPresetChips();
  if (typeof scheduleRuleTreeRefresh === "function") scheduleRuleTreeRefresh();
  updateGroupVisibility();
}

if ($("toggleBundleRefBtn")) {
  $("toggleBundleRefBtn").addEventListener("click", () => {
    _bundleRefOpen = !_bundleRefOpen;
    updateGroupVisibility();
  });
}

window.azuBindBrowseFolder(
  $("browseBtn"),
  $("targetDir"),
  async () => {
    await loadExistingFromTargetDir();
    if (targetInfo.has_pyproject && !$("wf_pypi").checked) {
      toast(t("toast_py_hint"));
    }
  },
  { getExtraBody: () => ({ lang: currentLang }) }
);

async function loadExistingFromTargetDir() {
  if (typeof resetPerProjectUiState === "function") resetPerProjectUiState();
  const dir = $("targetDir").value.trim();
  if (!dir) return;
  try {
    const parsed = await _wizFetch("/api/read-existing", { target_dir: dir });
    if (parsed && parsed.found) {
      await loadRepoFromRegistry(
        { target_dir: dir, repo_name: dir.split(/[\\/]/).pop(), options: parsed.options },
        { preloadedParsed: parsed }
      );
      return;
    }
    resetDetectedReleaseFields();
    if (parsed) applyDetectedReleaseConfig(parsed, {});
  } catch (e) {}
  await refreshAll(true);
}
$("inspectBtn").addEventListener("click", loadExistingFromTargetDir);
$("targetDir").addEventListener("change", loadExistingFromTargetDir);
if (typeof window.azuConsumeHandoff === "function") {
  const _ho = window.azuConsumeHandoff("azu_init_workflow");
  const _hoDir = _ho && (_ho.target_dir || (Array.isArray(_ho.paths) && _ho.paths[0]));
  if (_hoDir && $("targetDir")) {
    $("targetDir").value = String(_hoDir);
    setTimeout(() => { loadExistingFromTargetDir(); }, 0);
  }
}

document.querySelectorAll("[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const p = btn.dataset.preset;
    $("wf_discord").checked = true;
    $("wf_pages").checked = (p === "pages");
    $("wf_pypi").checked = (p === "pypi");
    $("wf_python_ci").checked = (p === "pypi");
    $("wf_log").checked = (p !== "pages");
    refreshAll(true);
  });
});

[..._WIZ_WF_BOXES.map(([id]) => id), ..._WIZ_FIELDS.map(([id]) => id)].forEach((id) => {
  const el = $(id);
  if (!el) return;
  el.addEventListener("input", scheduleRefresh);
  el.addEventListener("change", scheduleRefresh);
});
if ($("p_dispatch_repo")) {
  $("p_dispatch_repo").addEventListener("input", updateReleaseBundlePill);
  $("p_dispatch_repo").addEventListener("change", updateReleaseBundlePill);
}

function _bindRulePresetGroup(cfg) {
  const getLines = () => {
    const el = $(cfg.textareaId);
    return String(el ? el.value : "")
      .split(/[\r\n]+/)
      .map(cfg.normalizeLine)
      .filter(Boolean);
  };
  const syncChips = () => {
    const active = new Set(getLines());
    document.querySelectorAll(`[${cfg.presetAttr}]`).forEach((btn) => {
      btn.classList.toggle("active", active.has(btn.getAttribute(cfg.presetAttr)));
    });
    updateReleaseBundlePill();
  };
  document.querySelectorAll(`[${cfg.presetAttr}]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = btn.getAttribute(cfg.presetAttr);
      const lines = getLines();
      const idx = lines.indexOf(val);
      if (idx >= 0) lines.splice(idx, 1);
      else lines.push(val);
      $(cfg.textareaId).value = lines.join("\n");
      if (lines.length && !$(cfg.checkboxId).checked) $(cfg.checkboxId).checked = true;
      syncChips();
      scheduleRefresh();
      if (typeof scheduleRuleTreeRefresh === "function") scheduleRuleTreeRefresh();
    });
  });
  if ($(cfg.textareaId)) {
    $(cfg.textareaId).addEventListener("input", () => {
      syncChips();
      if (typeof scheduleRuleTreeRefresh === "function") scheduleRuleTreeRefresh();
    });
  }
  if ($(cfg.loadBtnId)) {
    $(cfg.loadBtnId).addEventListener("click", async () => {
      const dir = ($("targetDir").value || "").trim();
      if (!dir) { toast("請先選擇目標專案資料夾", true); return; }
      try {
        const data = await _wizFetch("/api/read-existing", { target_dir: dir });
        const rules = data[cfg.detectedKey] || [];
        if (!rules.length) { toast(cfg.emptyMsg()); return; }
        $(cfg.textareaId).value = rules.join("\n");
        $(cfg.checkboxId).checked = true;
        syncChips();
        scheduleRefresh();
        if (typeof scheduleRuleTreeRefresh === "function") scheduleRuleTreeRefresh();
        toast(cfg.loadedMsg(rules.length));
      } catch (err) {
        toast(err.message || "載入失敗", true);
      }
    });
  }
  return { getLines, syncChips };
}

const _eiGroup = _bindRulePresetGroup({
  textareaId: "p_gitattributes_ei",
  checkboxId: "p_manage_gitattributes",
  presetAttr: "data-ei-preset",
  loadBtnId: "loadExistingEiBtn",
  detectedKey: "detected_export_ignore",
  normalizeLine: (s) => s.replace(/\s+export-ignore\s*$/, "").trim(),
  emptyMsg: () => "目標專案尚無 export-ignore 規則",
  loadedMsg: (n) => `已載入 ${n} 條 export-ignore 規則`,
});
const _getEiLines = _eiGroup.getLines;
const syncEiPresetChips = _eiGroup.syncChips;

const _giGroup = _bindRulePresetGroup({
  textareaId: "p_gitignore_entries",
  checkboxId: "p_manage_gitignore",
  presetAttr: "data-gi-preset",
  loadBtnId: "loadExistingGiBtn",
  detectedKey: "detected_gitignore",
  normalizeLine: (s) => { const c = s.trim(); return (c && !c.startsWith("#")) ? c : ""; },
  emptyMsg: () => t("gi_none_found"),
  loadedMsg: (n) => t("gi_loaded_tpl").replace("{0}", String(n)),
});
const _getGiLines = _giGroup.getLines;
const syncGiPresetChips = _giGroup.syncChips;

// GitHub Wiki setup & dry-run preview modal triggers
function openWizardWikiSetupModal() {
  if (typeof window.azuOpenWikiSetupModal !== "function") return;
  window.azuOpenWikiSetupModal({
    getTargetDir: () => ($("targetDir") ? $("targetDir").value.trim() : ""),
    getOptions: () => ({
      docsDir: $("p_wiki_docs_dir") ? $("p_wiki_docs_dir").value.trim() || "docs" : "docs",
      excludePatterns: $("p_wiki_exclude") ? $("p_wiki_exclude").value.trim() : "",
      syncReadme: $("p_wiki_sync_readme") ? $("p_wiki_sync_readme").checked : true,
      generateSidebar: $("p_wiki_gen_sidebar") ? $("p_wiki_gen_sidebar").checked : true,
      rewriteImages: $("p_wiki_rewrite_img") ? $("p_wiki_rewrite_img").checked : true,
    }),
    onExcludePattern: (pat) => {
      const el = $("p_wiki_exclude");
      if (!el || !pat) return;
      if (el._azuTagInput && typeof el._azuTagInput.add === "function") {
        el._azuTagInput.add(pat);
      } else {
        const cur = el.value.split(/[,，\r\n]+/).map((s) => s.trim()).filter(Boolean);
        if (!cur.includes(pat)) {
          cur.push(pat);
          el.value = cur.join(",");
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
        }
      }
      if (typeof scheduleRefresh === "function") scheduleRefresh();
    },
  });
}
if ($("wf_wiki_sync")) {
  $("wf_wiki_sync").addEventListener("change", (e) => {
    if (e && e.isTrusted && $("wf_wiki_sync").checked) {
      openWizardWikiSetupModal();
    }
  });
}
if ($("wfWikiSetupBtn")) {
  $("wfWikiSetupBtn").addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    openWizardWikiSetupModal();
  });
}
if ($("grpWikiCheckBtn")) {
  $("grpWikiCheckBtn").addEventListener("click", () => openWizardWikiSetupModal());
}

(function initWizardDeepLinkFocus() {
  const applyFocus = (rawQuery) => {
    try {
      const focus = new URLSearchParams(rawQuery || '').get('focus');
      if (focus === 'workflows') {
        const card = document.getElementById('step2Card');
        if (card) {
          if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, card, { align: 'start', padTop: 12, sync: true });
          else card.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      }
    } catch (_) {}
  };
  window.addEventListener('DOMContentLoaded', () => setTimeout(() => applyFocus(window.location.search), 180));
  window.addEventListener('message', (ev) => {
    if (ev && ev.data && ev.data.type === 'azu-tool-activated' && ev.data.query) {
      applyFocus(ev.data.query);
    }
  });
})();
