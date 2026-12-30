const $ = (id) => document.getElementById(id);

// Semantic i18n dictionary lives in tools/locales/{zh-Hant,en,ja}.json under init.dict.*
const initialLang = window.azuGetLang();
let currentLang = initialLang === "zh-Hant" ? "zh-TW" : initialLang;
let generatedFiles = {};
let activeFile = "";
let validationErrors = [];
let targetInfo = { valid: false, conflicts: [], warnings: [] };
let refreshTimer = null;

function t(key) {
  return typeof window.azuT === "function" ? window.azuT("init.dict." + key, key) : key;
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


function applyI18n() {
  document.documentElement.lang = currentLang;
  document.title = t("app_title");
  $("langSelect").value = currentLang;
  $("targetDir").placeholder = t("target_placeholder");
  if (typeof window.azuApplyI18n === "function") window.azuApplyI18n();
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
    tnEl.placeholder = hasTid ? azuT('init.thread_id_ignores_name', '已指定 thread_id，Discord 將略過此欄') : tnEl.dataset.origPlaceholder;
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
  else if (_detectedBundleSource) badges.push(["info", azuT('init.built_in_bundle_script', '內建打包腳本')]);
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
    const lbl = _bundleRefOpen ? azuT('init.hide_reference_rules', '隱藏參考規則') : azuT('init.view_reference_rules', '檢視參考規則');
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
  btn.setAttribute("data-i18n", "init.dict." + key);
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
    toast(err.message || azuT('init.generate_failed', '產生失敗'), true);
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
        toast(err.message || azuT('init.checks_failed', '檢查失敗'), true);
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
      const hTxt = azuT('init.auto_filled_reference_rules_from_che', { p1: _detectedBundleSource }, '已自 {p1} 自動帶入參考規則（勾選上方即產生 .release_bundle.json）');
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

function _syncPypiChangelogDefault() {
  const genCl = $("p_gen_changelog");
  if ($("wf_pypi") && $("wf_pypi").checked && $("wf_log") && $("wf_log").checked && genCl && !genCl.checked && !genCl.dataset.userTouched) {
    genCl.checked = true;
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
    _syncPypiChangelogDefault();
    refreshAll(true);
  });
});

if ($("p_gen_changelog")) {
  $("p_gen_changelog").addEventListener("change", () => {
    $("p_gen_changelog").dataset.userTouched = "1";
  });
}
if ($("wf_pypi")) {
  $("wf_pypi").addEventListener("change", _syncPypiChangelogDefault);
}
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
      if (!dir) { toast(azuT('init.please_select_a_target_repository_fo', '請先選擇目標專案資料夾'), true); return; }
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
        toast(err.message || azuT('common.shared.failed_to_load_2', '載入失敗'), true);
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
  emptyMsg: () => azuT('init.no_export_ignore_rules_found_in_targ', '目標專案尚無 export-ignore 規則'),
  loadedMsg: (n) => azuT('init.loaded_export_ignore_rule_s', { p1: n }, '已載入 {p1} 條 export-ignore 規則'),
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
