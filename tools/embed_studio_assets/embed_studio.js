const TEXT_FIELDS = [
  "title_suffix", "footer_template", "website_label", "repo_label", "pypi_label",
  "docs_label", "changelog_label", "link_separator", "summary_heading_prefix", "prerelease_title_suffix", "prerelease_footer_template", "prerelease_color", "scoped_mode", "author_mode", "author_name", "author_url", "author_icon_url"
];
const BOOL_FIELDS = [
  "show_repo_subtitle", "show_author", "show_timestamp", "include_bullets",
  "fallback_to_title", "ignore_code_fences", "allow_plain_text_tag", "suppress_mention_on_prerelease", "skip_prerelease"
];
const PANEL_IDS = ["sec-tags", "sec-layout", "sec-playground"];
const PRESETS = {
  refactor: "## [REFACTOR] Add Embed Studio and externalized config\n\n- Externalized status palette to JSON\n- Added local visual studio",
  feature: "## [FEATURE] Add keyboard shortcuts and live theme toggle\n\n- New command palette\n- Instant preview mode",
  hotfix: "## [HOTFIX] Fix webhook User-Agent 403 on Cloudflare\n\n- Switch to standard header\n- Add retry guidance",
  untagged: "Routine maintenance and dependency updates.\n\n- Bumped actions/checkout to v6",
  scoped: "# [FEATURE] Frontend Anti-Jitter, Shared Library Sync, and Build Minification\n\n## Frontend (Site & UX)\n\n### refactor\n1. Extracted system modal helpers into dedicated module.\n2. Batched spoiler layout reads/writes.\n\n### add\n1. Added prefers-reduced-motion support.\n\n### fix\n1. Fixed marquee zero-width duration guard.\n\n## Tooling & Build Pipeline\n\n### add\n1. Added shared atomic file writer.\n\n### change / update\n1. Minified staged JSON outputs before publish.\n\n### fix\n1. Fixed CRLF normalization test failures.",
  prerelease: "## [MAJOR] Beta preview for next major release\n\n- Experimental pre-release build for testing"
};

let config = null;
let lastPayload = null;
let loadedLocalDetail = null;
let previewTimer = null;
let undoStack = [];
let redoStack = [];
let lastCommittedSnapshot = null;
let historyTimer = null;
const MAX_HISTORY = 50;

function updateHistoryButtons() {
  $("undoBtn").disabled = undoStack.length === 0;
  $("redoBtn").disabled = redoStack.length === 0;
}
function resetHistory(initialCfg) {
  undoStack = [];
  redoStack = [];
  lastCommittedSnapshot = JSON.stringify(initialCfg);
  updateHistoryButtons();
}
function commitHistoryNow() {
  clearTimeout(historyTimer);
  const current = JSON.stringify(config);
  if (lastCommittedSnapshot !== null && current !== lastCommittedSnapshot) {
    undoStack.push(lastCommittedSnapshot);
    if (undoStack.length > MAX_HISTORY) undoStack.shift();
    redoStack = [];
    lastCommittedSnapshot = current;
    updateHistoryButtons();
  }
}
function scheduleHistoryCommit() {
  clearTimeout(historyTimer);
  historyTimer = setTimeout(commitHistoryNow, 260);
}
function performUndo() {
  commitHistoryNow();
  if (!undoStack.length) return;
  const prev = undoStack.pop();
  redoStack.push(lastCommittedSnapshot);
  lastCommittedSnapshot = prev;
  config = JSON.parse(prev);
  populateForm();
  syncDirtyState();
  updateHistoryButtons();
  schedulePreview();
  showToast(azuT('embed.undone', '已復原'));
}
function performRedo() {
  clearTimeout(historyTimer);
  if (!redoStack.length) return;
  const next = redoStack.pop();
  undoStack.push(lastCommittedSnapshot);
  lastCommittedSnapshot = next;
  config = JSON.parse(next);
  populateForm();
  syncDirtyState();
  updateHistoryButtons();
  schedulePreview();
  showToast(azuT('embed.redone', '已重做'));
}
const $ = (id) => document.getElementById(id);

function showToast(msg, isErr = false) {
  if (window.azuToast) window.azuToast(msg, Boolean(isErr));
}
let savedConfigJson = "";
let saveTracker = null;
function setDirty(flag) {
  const pill = $("dirtyPill");
  pill.textContent = flag ? azuT('common.status.unsaved_staged', '尚未儲存（暫存中）') : azuT('common.status.saved', '已儲存');
  pill.className = "pill " + (flag ? "dirty" : "saved");
}
function _configJson() {
  return JSON.stringify(config || {}, null, 2) + "\n";
}
function ensureSaveTracker() {
  if (typeof window.azuBindBeforeUnload === 'function' && !window._esUnloadBound) { window._esUnloadBound = true; window.azuBindBeforeUnload(() => Boolean(saveTracker && saveTracker.isDirty())); }
  if (!saveTracker && window.AzuSaveGuard) {
    saveTracker = window.AzuSaveGuard.createTracker({
      getSnapshot: _configJson,
      onDirtyChange: setDirty,
    });
  }
  return saveTracker;
}
function markCleanState() {
  savedConfigJson = _configJson();
  const tr = ensureSaveTracker();
  if (tr) tr.markClean(savedConfigJson);
  else setDirty(false);
}
function syncDirtyState() {
  const tr = ensureSaveTracker();
  if (tr) return tr.sync();
  const dirty = _configJson() !== savedConfigJson;
  setDirty(dirty);
  return dirty;
}
function escapeHtml(s) { return window.azuEsc(s); }
const _DC_CODE_STYLE = "background:rgba(255,255,255,0.08);padding:0 4px;border-radius:3px;font-size:0.9em;";
function renderMarkdownLinks(text) {
  return window.azuRenderDiscordInline(text, { codeStyle: _DC_CODE_STYLE });
}
function renderDescription(desc) {
  return window.azuRenderDiscordMd(desc, { codeStyle: _DC_CODE_STYLE });
}

/* Collapsible Left Panels + Top Tab Bar Sync */
function setPanelOpen(id, open) {
  const sec = $(id);
  const tab = document.querySelector(`[data-panel-tab="${id}"]`);
  if (!sec) return;
  sec.classList.toggle("collapsed", !open);
  if (tab) tab.classList.toggle("active", open);
}
function togglePanel(id) {
  const sec = $(id);
  if (!sec) return;
  setPanelOpen(id, sec.classList.contains("collapsed"));
}
function bindCollapsiblePanels() {
  document.querySelectorAll("[data-panel-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.panelTab;
      const sec = $(id);
      const willOpen = sec.classList.contains("collapsed");
      setPanelOpen(id, willOpen);
      if (willOpen) {
        if (typeof window.azuScrollCardIntoView === "function") window.azuScrollCardIntoView(null, sec, { align: "nearest", padTop: 12, sync: true });
        else sec.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
  });
  document.querySelectorAll("[data-toggle-panel]").forEach((head) => {
    head.addEventListener("click", () => togglePanel(head.dataset.togglePanel));
  });
  $("expandAllBtn").addEventListener("click", () => PANEL_IDS.forEach((id) => setPanelOpen(id, true)));
  $("collapseAllBtn").addEventListener("click", () => PANEL_IDS.forEach((id) => setPanelOpen(id, false)));
}

/* Live Embed Resize Observer */
function bindResizeObserver() {
  const wrap = $("dcEmbedWrap");
  const readout = $("embedSizeReadout");
  const update = () => {
    const rect = wrap.getBoundingClientRect();
    readout.textContent = `${Math.round(rect.width)} × ${Math.round(rect.height)} px`;
  };
  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(update).observe(wrap);
  }
  $("resetSizeBtn").addEventListener("click", () => {
    wrap.style.width = "460px";
    wrap.style.height = "";
    update();
  });
}

function renderBackups(backups) {
  const sel = $("backupSelect");
  sel.innerHTML = `<option value="">Backups (${backups.length})</option>` +
    backups.map((b) => `<option value="${escapeHtml(b.name)}">${escapeHtml(b.modified)}</option>`).join("");
}

function renderTagList() {
  const list = $("tagList");
  list.innerHTML = "";
  Object.entries(getActiveTarget().colors).forEach(([tag, hex]) => {
    const row = document.createElement("div");
    row.className = "tag-row";
    row.innerHTML = `
      <input type="color" value="${hex}" />
      <input type="text" value="${escapeHtml(tag)}" />
      <input type="text" value="${hex}" maxlength="7" />
      <button class="danger small">Del</button>
    `;
    const [picker, nameInput, hexInput, delBtn] = row.children;
    picker.addEventListener("input", () => {
      const v = picker.value.toUpperCase();
      hexInput.value = v; getActiveTarget().colors[tag] = v; markChanged();
    });
    hexInput.addEventListener("input", () => {
      const v = hexInput.value.trim();
      if (/^#[0-9A-Fa-f]{6}$/.test(v)) { picker.value = v; getActiveTarget().colors[tag] = v.toUpperCase(); markChanged(); }
    });
    nameInput.addEventListener("change", () => {
      const next = nameInput.value.trim().toUpperCase();
      if (!next || next === tag) { nameInput.value = tag; return; }
      getActiveTarget().colors = Object.fromEntries(Object.entries(getActiveTarget().colors).map(([k, v]) => (k === tag ? [next, v] : [k, v])));
      renderTagList(); markChanged();
    });
    delBtn.addEventListener("click", () => { delete getActiveTarget().colors[tag]; renderTagList(); markChanged(); });
    list.appendChild(row);
  });
}

function populateForm() {
  setTimeout(() => { if (typeof applyLockedReadOnlyState === 'function') applyLockedReadOnlyState(); }, 0);
  renderScopeSelect();
  const target = getActiveTarget(false);
  $("defaultColorPicker").value = target.default_color;
  $("defaultColorHex").value = target.default_color;
  $("description_limit").value = target.description_limit;
  $("max_bullets").value = target.layout.max_bullets ?? 5;
  $("mention_tags").value = (target.layout.mention_tags || []).join(", ");
  if (window._mentionTagsWidget) {
    window._mentionTagsWidget.setColors(target.colors || {});
    window._mentionTagsWidget.syncFromInput();
  }
  TEXT_FIELDS.forEach((k) => { $(k).value = target.layout[k] ?? ""; });
  const preCol = (target.layout.prerelease_color || "").trim();
  if ($("preColorPicker")) $("preColorPicker").value = /^#[0-9A-Fa-f]{6}$/.test(preCol) ? preCol : "#F59E0B";
  BOOL_FIELDS.forEach((k) => { $(k).checked = Boolean(target.layout[k]); });
  renderTagList();
}

function getSample() {
  return {
    tag: $("s_tag").value, repo: $("s_repo").value, author: $("s_author").value,
    pypi_package: $("s_pypi").value, site_url: $("s_site").value,
    docs_url: $("s_docs").value, changelog_url: $("s_changelog").value,
    mention_role_id: $("s_role").value, thumbnail_url: $("s_thumb").value,
    banner_url: $("s_banner").value, body: $("s_body").value,
    detail: loadedLocalDetail,
    prerelease: Boolean($("s_prerelease") && $("s_prerelease").checked),
  };
}
function schedulePreview() { clearTimeout(previewTimer); previewTimer = setTimeout(refreshPreview, 90); }
function markChanged() { syncDirtyState(); scheduleHistoryCommit(); schedulePreview(); }

function _esFetch(url, body) {
  return window.azuFetch(
    url,
    body !== undefined ? { method: "POST", body, label: false, silent: true } : { label: false, silent: true }
  );
}
let _embPreviewSeq = 0;
async function refreshPreview() {
  const seq = ++_embPreviewSeq;
  try {
    const data = await _esFetch("/api/preview", { config, sample: getSample() });
    if (seq !== _embPreviewSeq) return;
    lastPayload = data.payload;
    const meta = data.meta;

    $("unitCounter").textContent = `${meta.description_units} / ${meta.description_limit} UTF-16 units`;
    if (typeof meta.total_units === "number") {
      $("unitCounter").title = `Total Embed: ${meta.total_units} / ${meta.total_limit || 6000} UTF-16`;
    }
    const _setLimPill = (pillId, valId, cur, lim) => {
      const pill = $(pillId), val = $(valId);
      if (!pill || !val) return;
      val.textContent = `${cur} / ${lim}`;
      const ratio = lim > 0 ? (cur / lim) : 0;
      pill.classList.remove("ok", "warn", "err");
      pill.classList.add(cur > lim ? "err" : (ratio >= 0.85 ? "warn" : "ok"));
    };
    _setLimPill("limTotalPill", "limTotal", typeof meta.total_units === "number" ? meta.total_units : (meta.description_units || 0), meta.total_limit || 6000);
    _setLimPill("limDescPill", "limDesc", meta.description_units || 0, meta.description_limit || 4096);
    _setLimPill("limFieldsPill", "limFields", meta.field_count || 0, 25);
    $("rawJson").textContent = JSON.stringify(data.payload, null, 2);

    window.azuFillDiscordEmbedEls({
      borderEl: $("dcEmbedWrap"),
      mentionEl: $("dcMention"),
      authorEl: $("dcAuthor"),
      descEl: $("dcDesc"),
      fieldsEl: $("dcFields"),
      thumbEl: $("dcThumb"),
      bannerEl: $("dcBanner"),
      footerEl: $("dcFooter"),
    }, data.payload, {
      colorHex: meta.color_hex,
      avatarSize: 22,
      authorIconClass: "dc-author-icon",
      renderInline: renderMarkdownLinks,
      renderDesc: renderDescription,
      footerSep: "  •  ",
      hideEmptyFooter: true,
      bannerFallbackText: azuT('embed.banner_url_preview_unavailable', '無法預覽橫幅網址'),
    });

    const scopedChip = meta.changelog_mode === "scoped"
      ? `<span class="meta-chip">Scoped · <strong>${meta.field_count || 0}</strong> fields · ${meta.total_units || meta.description_units}/${meta.total_limit || 6000}</span>`
      : "";
    $("metaBar").innerHTML = `
      <span class="meta-chip"><span class="swatch-dot" style="background:${meta.color_hex}"></span>${meta.color_hex}</span>
      <span class="meta-chip">Detected tag: <strong>${escapeHtml(meta.status || "Default")}</strong></span>
      ${scopedChip}
    `;
  } catch (err) {
    showToast(err.message, true);
  }
}

async function loadConfig() {
  if (window.azuPageLoading) window.azuPageLoading(true, azuT('embed.loading_discord_embed_settings', '正在載入 Discord Embed 設定'));
  try {
  const data = await _esFetch("/api/config");
  config = data.config;
  trackedRepos = Array.isArray(data.tracked_repos) ? data.tracked_repos : [];
  if (data.locked_repo) {
    lockedRepoName = String(data.locked_repo);
    const ovMap = (config && config.repo_overrides) || {};
    activeScope = Object.prototype.hasOwnProperty.call(ovMap, lockedRepoName) ? lockedRepoName : '__global__';
    const backBtn = document.querySelector('[data-i18n="embed.dict.btn_back_wizard"]');
    if (backBtn && backBtn.parentElement) backBtn.parentElement.style.display = 'none';
    const addScopeBtn = $("addRepoScopeBtn");
    if (addScopeBtn) addScopeBtn.style.display = 'none';
    if ($("s_repo")) $("s_repo").value = lockedRepoName;
  } else {
    let initDir = _pendingActiveRepoDir || (typeof window.azuGetActiveRepo === "function" ? window.azuGetActiveRepo() : "");
    if (initDir && typeof window.azuNormPath === "function") {
      const target = window.azuNormPath(initDir);
      const matched = trackedRepos.find((r) => window.azuNormPath(r && r.target_dir) === target);
      if (matched && matched.full_name) {
        activeScope = matched.full_name;
      }
    }
    _pendingActiveRepoDir = "";
  }
  $("configPathPill").textContent = data.config_path;
  renderBackups(data.backups || []);
  resetHistory(config); populateForm(); markCleanState(); await hydrateRealRepoContext(); await refreshPreview();
  } catch (err) {
    showToast(err.message || azuT('common.shared.failed_to_load', '讀取失敗'), true);
  } finally { if (window.azuPageLoading) window.azuPageLoading(false); }
}

async function saveConfig() {
  commitHistoryNow();
  const nextJson = _configJson();
  const relPath = ($("configPathPill") && $("configPathPill").textContent.trim()) || "scripts/discord_embed_config.json";
  const doWrite = async () => {
    let data;
    try { data = await _esFetch("/api/config", { config }); }
    catch (err) { showToast(err.message || azuT('common.shared.save_failed', '儲存失敗'), true); return; }
    config = data.config; renderBackups(data.backups || []);
    populateForm(); markCleanState(); showToast(azuT('embed.settings_saved_and_backed_up', '已儲存設定並自動建立備份'));
    try { window.parent && window.parent !== window && window.parent.postMessage({ type: "azu-embed-config-saved" }, "*"); } catch {}
  };
  if (window.AzuSaveGuard) {
    await window.AzuSaveGuard.confirmAndSave({
      title: azuT('embed.review_discord_embed_changes_before', '儲存 Discord Embed 設定前差異比對'),
      files: [{ rel_path: relPath, old_text: savedConfigJson, new_text: nextJson }],
      confirmLabel: azuT('embed.save_and_create_a_backup', '確認儲存並備份'),
      emptyMessage: azuT('embed.settings_match_the_file_on_disk_no_c', '設定與磁碟內容完全一致，無須儲存'),
      onEmpty: (m) => showToast(m),
      onConfirm: doWrite,
    });
    return;
  }
  await doWrite();
}

function bindEvents() {
  bindCollapsiblePanels();
  bindResizeObserver();
  if (window.AzuSaveGuard) window.AzuSaveGuard.bindCtrlS(() => saveConfig());
  $("undoBtn").addEventListener("click", performUndo);
  $("redoBtn").addEventListener("click", performRedo);
  if (window.azuBindUndoRedoKeys) {
    window.azuBindUndoRedoKeys({ undo: performUndo, redo: performRedo });
  }

  $("defaultColorPicker").addEventListener("input", (e) => {
    const v = e.target.value.toUpperCase(); $("defaultColorHex").value = v; getActiveTarget().default_color = v; markChanged();
  });
  $("defaultColorHex").addEventListener("input", (e) => {
    const v = e.target.value.trim();
    if (/^#[0-9A-Fa-f]{6}$/.test(v)) { $("defaultColorPicker").value = v; getActiveTarget().default_color = v.toUpperCase(); markChanged(); }
  });
  $("description_limit").addEventListener("input", (e) => { getActiveTarget().description_limit = Number(e.target.value) || 4000; markChanged(); });
  $("max_bullets").addEventListener("input", (e) => { getActiveTarget().layout.max_bullets = Number(e.target.value) || 5; markChanged(); });
  if (window.azuCreateTagInput && !window._mentionTagsWidget) {
    window._mentionTagsWidget = window.azuCreateTagInput("mention_tags", {
      uppercase: true, prefix: "#", stripHash: true, splitRe: /[,，\s]+/,
      colors: { MAJOR: "#E11D48", HOTFIX: "#FF5722", FEATURE: "#10B981", FIX: "#FB923C", PATCH: "#64748B", UPDATED: "#38BDF8" },
      suggestions: ["MAJOR", "HOTFIX", "FEATURE", "FIX", "PATCH"],
    });
  }
  $("mention_tags").addEventListener("input", (e) => {
    getActiveTarget().layout.mention_tags = e.target.value.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
    markChanged();
  });
  TEXT_FIELDS.forEach((k) => {
    const el = $(k);
    if (!el) return;
    const onFld = (e) => { getActiveTarget().layout[k] = e.target.value; if (k === "prerelease_color" && /^#[0-9A-Fa-f]{6}$/.test(e.target.value.trim()) && $("preColorPicker")) $("preColorPicker").value = e.target.value.trim(); markChanged(); };
    el.addEventListener("input", onFld);
    if (el.tagName === "SELECT") el.addEventListener("change", onFld);
  });
  if ($("preColorPicker")) $("preColorPicker").addEventListener("input", (e) => { const v = e.target.value.toUpperCase(); $("prerelease_color").value = v; getActiveTarget().layout.prerelease_color = v; markChanged(); });
  if ($("s_prerelease")) $("s_prerelease").addEventListener("change", () => { if ($("embInlinePreCheck")) $("embInlinePreCheck").checked = $("s_prerelease").checked; schedulePreview(); });
  if ($("embInlinePreCheck")) $("embInlinePreCheck").addEventListener("change", () => { if ($("s_prerelease")) $("s_prerelease").checked = $("embInlinePreCheck").checked; schedulePreview(); });
  if ($("embGotoWorkflowBtn")) $("embGotoWorkflowBtn").addEventListener("click", () => { try { window.parent && window.parent !== window && window.parent.postMessage({ type: "azu-switch-tab", tab: "workflow" }, "*"); } catch {} });
  BOOL_FIELDS.forEach((k) => { $(k).addEventListener("change", (e) => { getActiveTarget().layout[k] = e.target.checked; markChanged(); }); });

  $("newTagColor").addEventListener("input", (e) => { $("newTagHex").value = e.target.value.toUpperCase(); });
  $("newTagHex").addEventListener("input", (e) => { if (/^#[0-9A-Fa-f]{6}$/.test(e.target.value.trim())) $("newTagColor").value = e.target.value.trim(); });
  $("addTagBtn").addEventListener("click", () => {
    const tag = $("newTagName").value.trim().toUpperCase().replace(/[^A-Z0-9_-]/g, "");
    const hex = $("newTagHex").value.trim().toUpperCase();
    if (!tag) { showToast(azuT('embed.enter_a_tag_name_first', '請先輸入標籤名稱'), true); return; }
    if (!/^#[0-9A-Fa-f]{6}$/.test(hex)) { showToast(azuT('embed.enter_a_valid_rrggbb_color', '請輸入有效的 #RRGGBB 色碼'), true); return; }
    getActiveTarget().colors[tag] = hex; $("newTagName").value = ""; renderTagList(); markChanged();
  });

  ["s_tag","s_repo","s_author","s_pypi","s_site","s_docs","s_changelog","s_role","s_thumb","s_banner","s_body"].forEach((id) => {
    $(id).addEventListener("input", () => {
      if (id === "s_body" || id === "s_tag") loadedLocalDetail = null;
      schedulePreview();
    });
  });
  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      loadedLocalDetail = null;
      $("s_body").value = PRESETS[btn.dataset.preset];
      if ($("s_prerelease")) $("s_prerelease").checked = (btn.dataset.preset === "prerelease");
      if (btn.dataset.preset === "prerelease" && !/-(alpha|beta|rc|pre|dev)/i.test($("s_tag").value)) $("s_tag").value = "v1.7.0-beta.1";
      schedulePreview();
    });
  });

  $("saveBtn").addEventListener("click", saveConfig);
  $("reloadBtn").addEventListener("click", () => loadConfig().then(() => showToast(azuT('embed.reloaded_from_disk', '已從磁碟重新載入'))));
  $("restoreBtn").addEventListener("click", async () => {
    const name = $("backupSelect").value;
    if (!name) { showToast(azuT('embed.select_a_backup_first', '請先選擇備份'), true); return; }
    let data;
    try { data = await _esFetch("/api/backups/restore", { name }); }
    catch (err) { showToast(err.message || azuT('common.shared.restore_failed', '還原失敗'), true); return; }
    commitHistoryNow();
    config = data.config; commitHistoryNow(); renderBackups(data.backups || []);
    populateForm(); markCleanState(); await refreshPreview(); showToast(azuT('embed.backup_restored', '已還原備份'));
  });
  $("syncDocsBtn").addEventListener("click", async () => {
    let data;
    try { data = await _esFetch("/api/sync-docs", { config }); }
    catch (err) { showToast(err.message || azuT('common.shared.sync_failed', '同步失敗'), true); return; }
    showToast(azuT('embed.synced', { p1: (data.updated || []).join(", ") }, '已同步：{p1}'));
  });
  $("fetchGhBtn").addEventListener("click", async () => {
    let data;
    try { data = await _esFetch("/api/fetch-release", { repo: $("s_repo").value.trim(), tag: $("s_tag").value.trim() }); }
    catch (err) { showToast(err.message || azuT('common.shared.failed_to_load', '讀取失敗'), true); return; }
    const r = data.release;
    loadedLocalDetail = null;
    $("s_tag").value = r.tag || $("s_tag").value;
    $("s_author").value = r.author || $("s_author").value;
    $("s_body").value = r.body || "";
    schedulePreview(); showToast(azuT('embed.loaded_from_github', { p1: r.tag }, '已從 GitHub 載入 {p1}'));
  });
  try {
    ["azu_embed_test_webhook", "azu_embed_test_thread_id", "azu_embed_webhook_profiles"].forEach((k) => {
      try { localStorage.removeItem(k); } catch (_) {}
    });
    const savedWh = sessionStorage.getItem("azu_embed_test_webhook");
    if (savedWh && $("testWebhookUrl")) $("testWebhookUrl").value = savedWh;
    const savedTid = sessionStorage.getItem("azu_embed_test_thread_id");
    if (savedTid && $("testThreadId")) $("testThreadId").value = savedTid;
  } catch (e) {}
  if ($("testWebhookUrl")) {
    $("testWebhookUrl").addEventListener("change", () => {
      try { sessionStorage.setItem("azu_embed_test_webhook", $("testWebhookUrl").value.trim()); } catch (e) {}
    });
  }
  if ($("testThreadId")) {
    $("testThreadId").addEventListener("change", () => {
      try { sessionStorage.setItem("azu_embed_test_thread_id", $("testThreadId").value.trim()); } catch (e) {}
    });
  }
  if ($("loadLocalLogBtn")) {
    $("loadLocalLogBtn").addEventListener("click", async () => {
      const repoVal = ($("s_repo").value || "").trim().toLowerCase();
      const matched = repoVal
        ? (trackedRepos || []).find(r =>
            (r.full_name || "").toLowerCase() === repoVal || (r.repo_name || "").toLowerCase() === repoVal.split("/").pop()
          )
        : null;
      const targetDir = hasPinnedTarget
        ? pinnedTargetDir
        : ((matched && matched.target_dir) || _lastResolvedTargetDir || ((trackedRepos || [])[0] && trackedRepos[0].target_dir) || "");
      const ok = await loadLocalVersion(targetDir, "");
      if (!ok) { showToast(azuT('embed.failed_to_load_local_log', '載入本機日誌失敗'), true); return; }
      const label = (matched && matched.repo_name) || _lastPreviewRepoSlug || $("s_repo").value || "local";
      showToast(azuT('embed.loaded_local_from', { p1: label, p2: $("s_tag").value }, '已從本機 {p1} 載入 {p2}'));
    });
  }
  const WH_PROFILES_KEY = "azu_embed_webhook_profiles";
  let lastTestSent = null;
  function _loadWebhookProfiles() {
    try {
      const raw = sessionStorage.getItem(WH_PROFILES_KEY);
      const arr = raw ? JSON.parse(raw) : [];
      return Array.isArray(arr) ? arr.filter(p => p && typeof p.name === "string" && typeof p.url === "string") : [];
    } catch { return []; }
  }
  function _saveWebhookProfiles(list) {
    try { sessionStorage.setItem(WH_PROFILES_KEY, JSON.stringify(list)); } catch {}
  }
  function _renderWebhookProfiles(selectedName = "") {
    const sel = $("webhookProfileSelect");
    if (!sel) return;
    const profiles = _loadWebhookProfiles();
    const placeholder = azuT('embed.select_saved_webhook_profile', '選擇已儲存的 Webhook 設定檔...');
    sel.innerHTML = `<option value="" data-i18n="embed.dict.opt_select_wh_profile">${escapeHtml(placeholder)}</option>` + profiles.map(p =>
      `<option value="${escapeHtml(p.name)}">${escapeHtml(p.name)}</option>`
    ).join("");
    if (selectedName && profiles.some(p => p.name === selectedName)) sel.value = selectedName;
  }
  _renderWebhookProfiles();
  if ($("webhookProfileSelect")) {
    $("webhookProfileSelect").addEventListener("change", () => {
      const name = $("webhookProfileSelect").value;
      if (!name) return;
      const found = _loadWebhookProfiles().find(p => p.name === name);
      if (!found) return;
      if ($("testWebhookUrl")) {
        $("testWebhookUrl").value = found.url || "";
        try { sessionStorage.setItem("azu_embed_test_webhook", found.url || ""); } catch {}
      }
      if ($("testThreadId")) {
        $("testThreadId").value = found.thread_id || "";
        try { sessionStorage.setItem("azu_embed_test_thread_id", found.thread_id || ""); } catch {}
      }
      showToast(azuT('embed.loaded_webhook_profile', { p1: found.name }, '已載入 Webhook 設定檔：{p1}'));
    });
  }
  if ($("saveWebhookProfileBtn")) {
    $("saveWebhookProfileBtn").addEventListener("click", async () => {
      const url = ($("testWebhookUrl") ? $("testWebhookUrl").value : "").trim();
      const threadId = ($("testThreadId") ? $("testThreadId").value : "").trim();
      if (!url) { showToast(azuT('embed.enter_a_webhook_url_first', '請先輸入 Webhook 網址'), true); return; }
      const currentName = ($("webhookProfileSelect") && $("webhookProfileSelect").value) || "";
      const promptMsg = azuT('embed.enter_a_webhook_profile_name_e_g_tes', '請輸入 Webhook 設定檔名稱（例如：測試頻道、正式公告）');
      const rawName = await window.azuPrompt(promptMsg, { defaultValue: currentName || azuT('embed.test_channel', '測試頻道'), title: azuT('embed.save_webhook_profile', '儲存 Webhook 設定檔') });
      const name = (rawName || "").trim();
      if (!name) return;
      const list = _loadWebhookProfiles().filter(p => p.name !== name);
      list.push({ name, url, thread_id: threadId });
      list.sort((a, b) => a.name.localeCompare(b.name));
      _saveWebhookProfiles(list);
      _renderWebhookProfiles(name);
      showToast(azuT('embed.saved_webhook_profile', { p1: name }, '已儲存 Webhook 設定檔：{p1}'));
    });
  }
  if ($("delWebhookProfileBtn")) {
    $("delWebhookProfileBtn").addEventListener("click", () => {
      const sel = $("webhookProfileSelect");
      const name = sel ? sel.value : "";
      if (!name) { showToast(azuT('embed.please_select_a_profile_to_delete_fi', '請先選擇要刪除的設定檔'), true); return; }
      const next = _loadWebhookProfiles().filter(p => p.name !== name);
      _saveWebhookProfiles(next);
      _renderWebhookProfiles("");
      showToast(azuT('embed.deleted_webhook_profile', { p1: name }, '已刪除 Webhook 設定檔：{p1}'));
    });
  }
  $("sendTestBtn").addEventListener("click", async () => {
    const url = $("testWebhookUrl").value.trim();
    const threadId = $("testThreadId") ? $("testThreadId").value.trim() : "";
    if (!url || !lastPayload) { showToast(azuT('embed.enter_a_webhook_url_first', '請先輸入 Webhook 網址'), true); return; }
    let data;
    try { data = await _esFetch("/api/test-webhook", { webhook_url: url, thread_id: threadId, payload: lastPayload }); }
    catch (err) { showToast(err.message || azuT('embed.webhook_test_failed', 'Webhook 測試失敗'), true); return; }
    if (data && data.message_id) {
      lastTestSent = { webhook_url: url, thread_id: threadId, message_id: String(data.message_id) };
      if ($("deleteLastTestBtn")) $("deleteLastTestBtn").style.display = "";
    }
    showToast(azuT('embed.test_message_sent_http', { p1: data.status }, '測試訊息已送出 (HTTP {p1})'));
  });
  if ($("deleteLastTestBtn")) {
    $("deleteLastTestBtn").addEventListener("click", async () => {
      if (!lastTestSent || !lastTestSent.message_id) return;
      try {
        await _esFetch("/api/delete-webhook-message", lastTestSent);
      } catch (err) {
        showToast(err.message || azuT('embed.failed_to_delete_test_message', '刪除測試訊息失敗'), true);
        return;
      }
      lastTestSent = null;
      $("deleteLastTestBtn").style.display = "none";
      showToast(azuT('embed.deleted_previous_test_message', '已刪除上一則測試訊息'));
    });
  }
}


// Semantic i18n dictionary lives in tools/locales/{zh-Hant,en,ja}.json under embed.dict.*
let esLang = "zh-TW";
function esT(k) { return typeof window.azuT === "function" ? window.azuT("embed.dict." + k, k) : k; }


function applyEsI18n() {
  document.documentElement.lang = esLang;
  $("esLangSelect").value = esLang;
  if (typeof window.azuApplyI18n === "function") window.azuApplyI18n();
  if (config) renderScopeSelect();
  const vsInp = $("embVerSearchInput");
  if (vsInp) vsInp.placeholder = esT("ph_search_ver");
  if (_repoVersionsLoaded && typeof renderVersionSelectOptions === "function") renderVersionSelectOptions();
  if (typeof syncPreviewScopeHint === "function") syncPreviewScopeHint();
  if (typeof window._syncEmbPvBtn === "function") window._syncEmbPvBtn();
}

function initEsI18n() {
  if (typeof window.azuPopulateLangSelect === "function") {
    window.azuPopulateLangSelect($("esLangSelect"), { zhValue: "zh-TW" });
  }
  const lang = window.azuGetLang();
  esLang = lang === "zh-Hant" ? "zh-TW" : lang;
  $("esLangSelect").addEventListener("change", (e) => window.azuSetLang(e.target.value));
  applyEsI18n();
}

let activeScope = "__global__";
let trackedRepos = [];
let _pendingActiveRepoDir = "";
let lockedRepoName = '';
const _embUrlParams = new URLSearchParams(location.search);
let hasPinnedTarget = _embUrlParams.has("target");
let pinnedTargetDir = hasPinnedTarget ? (_embUrlParams.get("target") || "") : "";
let _lastRepoVersions = [];
let _repoVersionsLoaded = false;
let _lastResolvedTargetDir = "";
let _lastPreviewRepoSlug = "";
let _embVerPicker = null;
let _hydrateSeq = 0;

function getActiveTarget(createIfMissing = true) {
  if (activeScope === "__global__") return config;
  config.repo_overrides = config.repo_overrides || {};
  if (!config.repo_overrides[activeScope]) {
    if (!createIfMissing) {
      return {
        default_color: config.default_color,
        description_limit: config.description_limit,
        colors: { ...config.colors },
        layout: JSON.parse(JSON.stringify(config.layout)),
      };
    }
    config.repo_overrides[activeScope] = {
      default_color: config.default_color,
      description_limit: config.description_limit,
      colors: { ...config.colors },
      layout: JSON.parse(JSON.stringify(config.layout)),
    };
  }
  const ov = config.repo_overrides[activeScope];
  ov.default_color = ov.default_color || config.default_color;
  ov.description_limit = ov.description_limit || config.description_limit;
  ov.colors = ov.colors || { ...config.colors };
  ov.layout = ov.layout || JSON.parse(JSON.stringify(config.layout));
  return ov;
}

function applyLockedReadOnlyState() {
  const isFollowGlobal = Boolean(lockedRepoName && activeScope === "__global__");
  ["sec-tags", "sec-layout"].forEach((secId) => {
    const el = $(secId);
    if (!el) return;
    el.querySelectorAll("input, textarea, select").forEach((ctrl) => {
      ctrl.disabled = isFollowGlobal;
    });
    el.querySelectorAll("button").forEach((btn) => {
      btn.disabled = isFollowGlobal;
    });
  });
  // Ensure preview playground & live preview stay interactive even when following global defaults
  ["sec-playground"].forEach((secId) => {
    const el = $(secId);
    if (!el) return;
    el.querySelectorAll("input, textarea, select, button").forEach((ctrl) => {
      ctrl.disabled = false;
    });
  });
}

let _repoScopePicker = null;
function _ensureRepoScopePicker() {
  if (_repoScopePicker) return _repoScopePicker;
  const wrap = $("repoScopePickerWrap");
  const trigger = $("repoScopePickerBtn");
  const listEl = $("repoScopePickerList");
  const sel = $("repoScopeSelect");
  if (wrap && trigger && listEl && typeof window.azuBindSearchPicker === "function") {
    _repoScopePicker = window.azuBindSearchPicker({
      wrap,
      trigger,
      labelEl: $("repoScopePickerLbl"),
      searchInput: $("repoScopePickerSearch"),
      listEl,
      backingSelect: sel,
      onSelect: () => {
        if (sel) sel.dispatchEvent(new Event("change", { bubbles: true }));
      },
    });
  }
  return _repoScopePicker;
}

function renderScopeSelect() {
  const sel = $("repoScopeSelect");
  const ovMap = (config && config.repo_overrides) || {};
  const picker = _ensureRepoScopePicker();
  if (lockedRepoName) {
    const isCustom = activeScope === lockedRepoName && Object.prototype.hasOwnProperty.call(ovMap, lockedRepoName);
    if (!isCustom) activeScope = "__global__";
    const customLbl = azuT('embed.repo_override_editable', { p1: lockedRepoName }, '自訂此專案：{p1}（可更改）');
    const nextVal = isCustom ? lockedRepoName : "__global__";
    if (picker) {
      picker.setItems([
        { value: "__global__", label: esT("scope_locked_global"), group: azuT('embed.edit_mode', '編輯模式') },
        { value: lockedRepoName, label: customLbl, group: azuT('embed.edit_mode', '編輯模式') },
      ], nextVal);
    } else {
      sel.innerHTML =
        `<option value="__global__">${escapeHtml(esT("scope_locked_global"))}</option>` +
        `<option value="${escapeHtml(lockedRepoName)}">${escapeHtml(customLbl)}</option>`;
      sel.value = nextVal;
    }
    if ($("delRepoScopeBtn")) $("delRepoScopeBtn").style.display = "none";
    if ($("addRepoScopeBtn")) $("addRepoScopeBtn").style.display = "none";
    setTimeout(applyLockedReadOnlyState, 0);
    return;
  }
  const overrides = Object.keys(ovMap).sort();
  const trackedKeys = new Set(trackedRepos.map((r) => r.full_name));
  const validChoices = new Set(["__global__", ...trackedKeys, ...overrides]);
  if (!validChoices.has(activeScope)) activeScope = "__global__";

  const items = [
    { value: "__global__", label: esT("scope_global"), group: azuT('embed.global', '全域') },
  ];
  if (trackedRepos.length) {
    const grpTracked = azuT('embed.tracked_repositories', '已追蹤專案');
    trackedRepos.forEach((r) => {
      const hasOv = Object.prototype.hasOwnProperty.call(ovMap, r.full_name);
      const badgeTxt = hasOv ? azuT('embed.overridden', '已覆寫') : azuT('embed.inherited', '沿用全域');
      const label = r.full_name === r.repo_name ? r.full_name : `${r.repo_name} (${r.full_name})`;
      items.push({
        value: r.full_name,
        label,
        group: grpTracked,
        badge: badgeTxt,
        triggerLabel: `${label} [${badgeTxt}]`,
        optionLabel: `${label} [${badgeTxt}]`,
        search: `${r.repo_name || ""} ${r.full_name || ""}`,
      });
    });
  }
  const extraOverrides = overrides.filter((k) => !trackedKeys.has(k));
  if (extraOverrides.length) {
    const grpExtra = azuT('embed.other_repository_overrides', '其他 Repo 覆寫');
    extraOverrides.forEach((r) => {
      items.push({ value: r, label: r, group: grpExtra, badge: azuT('embed.overridden', '已覆寫') });
    });
  }
  if (picker) {
    picker.setItems(items, activeScope);
  } else {
    sel.innerHTML = items.map((it) => `<option value="${escapeHtml(it.value)}">${escapeHtml(it.optionLabel || it.label)}</option>`).join("");
    sel.value = activeScope;
  }
  const hasActiveOv = activeScope !== "__global__" && Object.prototype.hasOwnProperty.call(ovMap, activeScope);
  $("delRepoScopeBtn").style.display = hasActiveOv ? "inline-block" : "none";
  $("addRepoScopeBtn").textContent = (activeScope !== "__global__" && !hasActiveOv)
    ? azuT('embed.create_an_override_for_this_reposito', '建立此專案覆寫')
    : esT("btn_add_scope");
  if (typeof syncPreviewScopeHint === "function") syncPreviewScopeHint();
}

function bindScopeControls() {
  $("repoScopeSelect").addEventListener("change", (e) => {
    const picked = e.target.value;
    if (lockedRepoName) {
      config.repo_overrides = config.repo_overrides || {};
      if (picked === lockedRepoName) {
        if (!config.repo_overrides[lockedRepoName]) {
          const seed = {};
          for (const [k, v] of Object.entries(config || {})) {
            if (k === "repo_overrides") continue;
            seed[k] = JSON.parse(JSON.stringify(v));
          }
          config.repo_overrides[lockedRepoName] = seed;
        }
        activeScope = lockedRepoName;
      } else {
        delete config.repo_overrides[lockedRepoName];
        activeScope = "__global__";
      }
      if ($("s_repo")) $("s_repo").value = lockedRepoName;
      renderScopeSelect();
      populateForm();
      applyLockedReadOnlyState();
      markChanged();
      schedulePreview();
      return;
    }
    activeScope = picked;
    if (activeScope !== "__global__") $("s_repo").value = activeScope;
    renderScopeSelect();
    populateForm();
    if (!hasPinnedTarget && typeof hydrateRealRepoContext === "function") {
      hydrateRealRepoContext();
    } else {
      schedulePreview();
    }
  });
  $("addRepoScopeBtn").addEventListener("click", async () => {
    const ovMap = (config && config.repo_overrides) || {};
    if (activeScope !== "__global__" && !Object.prototype.hasOwnProperty.call(ovMap, activeScope)) {
      getActiveTarget(true);
      renderScopeSelect();
      populateForm();
      markChanged();
      showToast(azuT('embed.created_repo_override_for', { p1: activeScope }, '已為 {p1} 建立專屬覆寫'));
      return;
    }
    const repo = await window.azuPrompt(azuT('embed.enter_an_untracked_repository_name_e', '輸入未追蹤的 Repo 名稱（例如 owner/my-repo）：'), $("s_repo").value || "owner/");
    const clean = (repo || "").trim();
    if (!clean) return;
    activeScope = clean;
    getActiveTarget(true);
    $("s_repo").value = clean;
    renderScopeSelect();
    populateForm();
    markChanged();
  });
  $("delRepoScopeBtn").addEventListener("click", () => {
    if (activeScope === "__global__") return;
    delete config.repo_overrides[activeScope];
    activeScope = "__global__";
    renderScopeSelect();
    populateForm();
    markChanged();
  });
}

initEsI18n();
bindScopeControls();
bindEvents();
loadConfig();



  window.addEventListener("azu:langchange", (e) => {
    const next = e.detail.lang === "zh-Hant" ? "zh-TW" : e.detail.lang;
    if (typeof esLang !== "undefined" && next !== esLang) {
      esLang = next;
      const sel = document.getElementById("esLangSelect");
      if (sel) sel.value = esLang;
      if (typeof applyEsI18n === "function") applyEsI18n();
    }
  });
  if (window.self !== window.top) {
    const sel = document.getElementById("esLangSelect");
    if (sel) sel.style.display = "none";
  }


function _findOverrideKeyForRepo(repoSlug) {
  const ovMap = (config && config.repo_overrides) || {};
  const target = String(repoSlug || "").trim().toLowerCase();
  if (!target) return "";
  const shortName = target.split("/").pop();
  for (const k of Object.keys(ovMap)) {
    const kl = k.toLowerCase();
    if (kl === target || kl === shortName) return k;
  }
  return "";
}

function syncPreviewScopeHint() {
  const pill = $("embPreviewRepoPill");
  const slug = String(_lastPreviewRepoSlug || "").trim();
  if (pill) {
    if (slug) {
      pill.textContent = slug;
      pill.style.display = "inline-block";
    } else {
      pill.style.display = "none";
    }
  }
  const btn = $("embScopeHintBtn");
  if (!btn) return;
  if (lockedRepoName || !slug || !document.body.classList.contains("embedded-tab")) {
    btn.className = "emb-scope-hint";
    btn.textContent = "";
    btn.onclick = null;
    return;
  }
  const ovKey = _findOverrideKeyForRepo(slug);
  const slugLow = slug.toLowerCase();
  const shortLow = slugLow.split("/").pop();
  const activeLow = String(activeScope || "").toLowerCase();
  const isEditingPreviewed = activeScope !== "__global__" && (activeLow === slugLow || activeLow === shortLow);
  if (activeScope === "__global__" && ovKey) {
    btn.className = "emb-scope-hint show warn";
    btn.textContent = esT("scope_hint_override");
    btn.title = ovKey;
    btn.onclick = () => {
      activeScope = ovKey;
      renderScopeSelect();
      populateForm();
      schedulePreview();
    };
  } else if (activeScope !== "__global__" && !isEditingPreviewed) {
    const switchTarget = ovKey || (trackedRepos || []).find(r => (r.full_name || "").toLowerCase() === slugLow || (r.repo_name || "").toLowerCase() === shortLow)?.full_name || "__global__";
    btn.className = "emb-scope-hint show warn";
    btn.textContent = esT("scope_hint_mismatch");
    btn.title = `${activeScope} / ${slug}`;
    btn.onclick = () => {
      activeScope = switchTarget;
      renderScopeSelect();
      populateForm();
      schedulePreview();
    };
  } else if (activeScope === "__global__") {
    btn.className = "emb-scope-hint show";
    btn.textContent = esT("scope_hint_global");
    btn.title = slug;
    btn.onclick = null;
  } else {
    btn.className = "emb-scope-hint";
    btn.textContent = "";
    btn.onclick = null;
  }
}

function _ensureEmbVerPicker() {
  if (!_embVerPicker && window.azuBindSearchPicker) {
    _embVerPicker = window.azuBindSearchPicker({
      wrap: $("embVerPickerWrap"),
      trigger: $("embVerPickerBtn"),
      labelEl: $("embVerPickerLbl"),
      searchInput: $("embVerSearchInput"),
      listEl: $("embVerPickerList"),
      backingSelect: $("embInlineVerSelect"),
      sidebarThreshold: 3,
      getStrings: () => ({
        empty: esT("no_local_logs"),
        noMatch: esT("ver_no_match"),
        search: esT("ph_search_ver"),
      }),
      onSelect: (ver) => {
        if (_localVerPicker) _localVerPicker.setValue(ver, true);
        else if ($("localVersionSelect")) $("localVersionSelect").value = ver;
        loadLocalVersion(_lastResolvedTargetDir, ver);
      },
    });
  }
  return _embVerPicker;
}

let _localVerPicker = null;
function _ensureLocalVerPicker() {
  if (_localVerPicker) return _localVerPicker;
  const wrap = $("localVerPickerWrap");
  const trigger = $("localVerPickerBtn");
  const listEl = $("localVerPickerList");
  const sel = $("localVersionSelect");
  if (wrap && trigger && listEl && typeof window.azuBindSearchPicker === "function") {
    _localVerPicker = window.azuBindSearchPicker({
      wrap,
      trigger,
      labelEl: $("localVerPickerLbl"),
      searchInput: $("localVerPickerSearch"),
      listEl,
      backingSelect: sel,
      sidebarThreshold: 12,
      getStrings: () => ({
        all: esT("grp_all_vers"),
        empty: esT("lbl_no_match_ver"),
        placeholder: esT("ph_search_ver"),
      }),
      onSelect: (ver) => {
        if (_embVerPicker) _embVerPicker.setValue(ver, true);
        loadLocalVersion(_lastResolvedTargetDir, ver);
      },
    });
  }
  return _localVerPicker;
}

function renderVersionSelectOptions(preferredVal = null) {
  const sel = $("localVersionSelect");
  const inl = $("embInlineVerSelect");
  const vers = Array.isArray(_lastRepoVersions) ? _lastRepoVersions : [];
  const archSuffix = " " + esT("tag_archived");
  const minorSeriesOf = (verStr) => {
    const m = String(verStr || "").trim().match(/^([A-Za-z]*\d+\.\d+)/);
    return m ? m[1] : "";
  };
  const distinctSeries = new Set(vers.map(v => minorSeriesOf(v.version)).filter(Boolean));
  const useMinorGroups = distinctSeries.size > 3;
  const items = vers.map(v => {
    const base = (v.display_version && v.display_version !== v.version)
      ? `${v.version} (${v.display_version})` : v.version;
    const fallbackGrp = v.archived ? esT("grp_archived_vers") : esT("grp_active_vers");
    return {
      value: v.version,
      label: base,
      group: useMinorGroups ? (minorSeriesOf(v.version) || fallbackGrp) : fallbackGrp,
      badge: v.archived ? esT("lbl_archived_short") : "",
      triggerLabel: base + (v.archived ? archSuffix : ""),
      optionLabel: base + (v.archived ? archSuffix : ""),
      search: `${v.version} ${v.display_version || ""}`,
    };
  });
  const picker = _ensureEmbVerPicker();
  const curVal = preferredVal !== null ? preferredVal : ((picker && picker.getValue()) || (sel && sel.value) || "");
  const pick = picker ? picker.setItems(items, curVal) : "";
  const localPicker = _ensureLocalVerPicker();
  const localWrap = $("localVerPickerWrap");
  if (localPicker) {
    if (vers.length) {
      localPicker.setItems(items, pick);
      if (localWrap) localWrap.style.display = "";
    } else {
      localPicker.setItems([], "");
      if (localWrap) localWrap.style.display = "none";
    }
  } else if (sel) {
    if (vers.length && inl) {
      sel.style.display = "";
      sel.disabled = false;
      sel.innerHTML = inl.innerHTML;
      sel.value = pick;
      sel.onchange = () => {
        if (picker) picker.setValue(sel.value);
        loadLocalVersion(_lastResolvedTargetDir, sel.value);
      };
    } else {
      sel.style.display = "none";
      sel.innerHTML = "";
      sel.onchange = null;
    }
  }
  return pick;
}

async function loadLocalVersion(targetDir, version) {
  const reqTarget = String(targetDir ?? "").trim();
  try {
    const data = await _esFetch("/api/load-local-log", { target_dir: reqTarget, version: version || "" });
    if (!data.release) return false;
    const r = data.release;
    loadedLocalDetail = (r.detail && typeof r.detail === "object") ? r.detail : null;
    if (r.repo) $("s_repo").value = r.repo;
    $("s_tag").value = r.tag || "";
    $("s_body").value = r.body || "";
    if ($("s_prerelease")) $("s_prerelease").checked = Boolean(r.prerelease);
    if (r.folder_version) {
      if (_localVerPicker) _localVerPicker.setValue(r.folder_version, true);
      else if ($("localVersionSelect")) $("localVersionSelect").value = r.folder_version;
      if (_embVerPicker) _embVerPicker.setValue(r.folder_version, true);
      else if ($("embInlineVerSelect")) $("embInlineVerSelect").value = r.folder_version;
    }
    if ($("embInlinePreCheck")) $("embInlinePreCheck").checked = Boolean(r.prerelease);
    await refreshPreview();
    return true;
  } catch { return false; }
}

async function hydrateRealRepoContext(preferredVersion = "") {
  const seq = ++_hydrateSeq;
  let reqTargetDir = "";
  if (hasPinnedTarget) {
    reqTargetDir = pinnedTargetDir;
  } else {
    const repoVal = (activeScope && activeScope !== "__global__" ? activeScope : (lockedRepoName || "")).toLowerCase();
    const matched = repoVal
      ? (trackedRepos || []).find(r =>
          (r.full_name || "").toLowerCase() === repoVal || (r.repo_name || "").toLowerCase() === repoVal.split("/").pop()
        )
      : (trackedRepos || [])[0];
    reqTargetDir = (matched && matched.target_dir) ? matched.target_dir : "";
    if (!reqTargetDir && !lockedRepoName && (trackedRepos || []).length > 0 && repoVal) return;
  }
  try {
    const data = await _esFetch("/api/repo-context", { target_dir: reqTargetDir });
    if (seq !== _hydrateSeq) return;
    if (!data.context) return;
    const c = data.context;
    _lastResolvedTargetDir = c.target_dir || reqTargetDir || "";
    _lastPreviewRepoSlug = c.repo || "";
    syncPreviewScopeHint();
    $("s_repo").value = c.repo || "";
    $("s_author").value = c.author || "";
    $("s_site").value = c.site_url || "";
    $("s_pypi").value = c.pypi_package || "";
    $("s_docs").value = c.docs_url || "";
    $("s_changelog").value = c.changelog_url || "";
    $("s_banner").value = c.banner_url || "";
    $("s_thumb").value = c.thumbnail_url || "";
    $("s_role").value = c.mention_role_id || "";
    const vers = Array.isArray(c.versions) ? c.versions : [];
    _lastRepoVersions = vers;
    _repoVersionsLoaded = true;
    const wanted = (preferredVersion && vers.some(v => v.version === preferredVersion))
      ? preferredVersion
      : (c.latest || (vers[0] && vers[0].version) || "");
    const pick = renderVersionSelectOptions(wanted);
    if (pick) {
      await loadLocalVersion(_lastResolvedTargetDir, pick);
      return;
    }
    $("s_tag").value = "";
    $("s_body").value = "";
    if ($("s_prerelease")) $("s_prerelease").checked = false;
    if ($("embInlinePreCheck")) $("embInlinePreCheck").checked = false;
    await refreshPreview();
  } catch {}
}

(() => {
  try {
    if (_embUrlParams.get("embedded_tab") === "1") {
      document.body.classList.add("embedded-tab");
      const pg = $("sec-playground");
      if (pg) pg.classList.add("collapsed");
    }
  } catch {}
  const _normDir = window.azuNormPath;
  window.addEventListener("message", (ev) => {
    const d = ev && ev.data;
    if (!d || typeof d !== "object") return;
    if (d.type === "azu-set-target") {
      hasPinnedTarget = true;
      pinnedTargetDir = String(d.target_dir ?? "");
      hydrateRealRepoContext(String(d.version || ""));
      return;
    }
    if (d.type === "azu-refresh-context") {
      if (Object.prototype.hasOwnProperty.call(d, "target_dir")) {
        hasPinnedTarget = true;
        pinnedTargetDir = String(d.target_dir ?? "");
      }
      hydrateRealRepoContext(String(d.version || ""));
      return;
    }
    if (d.type === "azu-select-version" && d.version) {
      if (Object.prototype.hasOwnProperty.call(d, "target_dir")) {
        const nextT = String(d.target_dir ?? "");
        if (!hasPinnedTarget || _normDir(nextT) !== _normDir(pinnedTargetDir)) {
          hasPinnedTarget = true;
          pinnedTargetDir = nextT;
          hydrateRealRepoContext(String(d.version));
          return;
        }
      }
      const hasVer = _lastRepoVersions.some(v => v.version === d.version);
      if (hasVer) {
        loadLocalVersion(_lastResolvedTargetDir, String(d.version));
      } else {
        hydrateRealRepoContext(String(d.version));
      }
    }
  });
})();


(() => {
  const mainEl = document.querySelector("main");
  const pvEl = document.getElementById("emb-pv-col");
  const spEl = document.getElementById("emb-splitter");
  const btn = document.getElementById("embTogglePvBtn");
  if (!mainEl || !pvEl) return;
  const pvCtrl = window.azuBindCollapse ? window.azuBindCollapse({
    target: mainEl,
    className: "pv-collapsed",
    storageKey: "azu_emb_pv_collapsed",
    toggleBtn: btn,
    getLabel: (closed) => closed ? esT("btn_show_preview") : esT("btn_hide_preview"),
  }) : null;
  if (window.azuBindDropdownMenu) {
    window.azuBindDropdownMenu(document.getElementById("embMoreWrap"), document.getElementById("embMoreBtn"));
  }
  const secTags = document.getElementById("sec-tags");
  const tagCtrl = window.azuBindExpandToggle ? window.azuBindExpandToggle({
    btn: "tagListExpandBtn",
    target: "tagList",
    getLabel: (exp) => exp ? esT("btn_raw_collapse") : esT("btn_raw_expand"),
    ensureOpen: () => {
      if (secTags && secTags.classList.contains("collapsed")) {
        setPanelOpen("sec-tags", true);
        return true;
      }
      return false;
    },
  }) : null;
  window._syncEmbPvBtn = () => { if (pvCtrl) pvCtrl.sync(); if (tagCtrl) tagCtrl.sync(); };
  if (window.azuBindSplitter && spEl) {
    window.azuBindSplitter({
      handle: spEl, target: mainEl, measureEl: pvEl,
      cssVar: "--emb-pv-w", side: "right", min: 320, max: 860,
      defaultValue: "minmax(380px, 46%)", storageKey: "azu_emb_pv_w",
    });
  }
})();


if (window.azuEnhanceSelect) {
  if ($('backupSelect')) window.azuEnhanceSelect('backupSelect', { get placeholder() { return azuT('embed.search_backups', '搜尋備份…'); }, minWidth: '130px', maxWidth: '210px' });
}
if (typeof window.azuOnActiveRepo === 'function') {
  window.azuOnActiveRepo((dir) => {
    const sel = document.getElementById('repoScopeSelect');
    if (!sel || (typeof lockedRepoName === 'string' && lockedRepoName)) return;
    if (!Array.isArray(trackedRepos) || !trackedRepos.length) {
      _pendingActiveRepoDir = String(dir || '').trim();
      return;
    }
    const target = window.azuNormPath(dir);
    const matched = trackedRepos.find(
      (r) => window.azuNormPath(r && r.target_dir) === target
    );
    const nextVal = matched ? matched.full_name : '';
    if (nextVal && sel.value !== nextVal && Array.from(sel.options || []).some((o) => o.value === nextVal)) {
      sel.value = nextVal;
      if (_repoScopePicker) _repoScopePicker.setValue(nextVal, true);
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    }
  });
}


/* ── Stage B: Stepper Wizard & Cross-tool Handoff ── */
(function initEmbedStudioWorkflowUi() {
  let _embHandoffDock = null;
  if (typeof window.azuCreateHandoffDock === 'function') {
    _embHandoffDock = window.azuCreateHandoffDock({ get title() { return azuT('embed.embed_cross_tool_handoff', 'Embed 跨工具傳遞'); } });
  }

  function openEmbedWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      if (typeof saveConfig === 'function') saveConfig();
      return;
    }
    const esc = (s) => (window.azuEsc ? window.azuEsc(s) : String(s == null ? '' : s));
    const scopeLbl = (document.getElementById('repoScopePickerLbl')?.textContent || 'Global').trim();
    const dirtyTxt = (document.getElementById('dirtyPill')?.textContent || '').trim();
    const isDirty = document.getElementById('dirtyPill')?.classList.contains('dirty');
    const limTotal = (document.getElementById('limTotal')?.textContent || '0 / 6000').trim();
    const limDesc = (document.getElementById('limDesc')?.textContent || '0 / 4096').trim();
    const limFields = (document.getElementById('limFields')?.textContent || '0 / 25').trim();
    const hasLimErr = Boolean(document.querySelector('#embLimitMeter .emb-limit-pill.err'));
    const whUrl = (document.getElementById('testWebhookUrl')?.value || '').trim();

    window.azuOpenStepperModal({
      id: 'embWizardBackdrop',
      title: azuT('embed.discord_embed_publish_verify_wizard', 'Discord Embed 發佈與驗證精靈'),
      icon: 'sparkle',
      doneText: azuT('common.action.close', '關閉'),
      initialLog: `[Embed Studio] Scope: ${scopeLbl} | Status: ${dirtyTxt}\nLimits: total=${limTotal}, desc=${limDesc}, fields=${limFields}\n`,
      steps: [
        {
          id: 'check',
          label: azuT('embed.limits_check', '限制檢核'),
          title: azuT('embed.scope_settings_discord_character_lim', '範圍設定與 Discord 字數上限檢核'),
          badge: hasLimErr ? azuT('embed.over_limit', '超出上限') : azuT('embed.within_limits', '符合規範'),
          state: hasLimErr ? 'err' : 'ok',
          bodyHtml: `<div class="azu-zone ${hasLimErr ? 'is-err' : 'is-info'}"><div class="azu-zone-body">`
            + `<div>${azuT('embed.edit_scope', '編輯範圍：')}<strong>${esc(scopeLbl)}</strong>${esc(azuT('embed.status_label', { p1: dirtyTxt || 'Saved' }, '（狀態：{p1}）'))}</div>`
            + `<div>${azuT('embed.discord_limit_total_chars', 'Discord 上限：總字數')} <code>${esc(limTotal)}</code> ${azuT('embed.description', '· 描述')} <code>${esc(limDesc)}</code> ${azuT('embed.fields', '· 欄位')} <code>${esc(limFields)}</code></div>`
            + (hasLimErr ? `<div style="color:var(--err);">${azuT('embed.warning_preview_exceeds_discord_embe', '提醒：目前預覽內容超出 Discord Embed 上限，發送前請調整長度或列點上限。')}</div>` : '')
            + `</div></div>`,
        },
        {
          id: 'save',
          label: azuT('embed.save_sync', '儲存與同步'),
          title: azuT('embed.save_settings_and_sync_doc_color_pal', '儲存設定並同步文件配色表'),
          badge: isDirty ? azuT('common.status.unsaved_changes', '有未儲存變更') : azuT('common.shared.synced', '已同步'),
          state: isDirty ? '' : 'ok',
          bodyHtml: `<div class="azu-zone is-accent"><div class="azu-zone-body">`
            + `<div>${azuT('embed.write_current_palette_and_layout_rul', '將目前配色與版面規則寫入')} <code>discord_embed_config.json</code>${azuT('embed.with_diff_preview_and_auto_backup_an', '（含差異預覽與自動備份），並可一鍵同步至 README 與預覽 SVG。')}</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="embWizSaveBtn" class="azu-btn small primary">${azuT('common.shared.save_layout', '儲存設定')}</button>`
            + `<button type="button" id="embWizSyncBtn" class="azu-btn small">${azuEsc(azuT('embed.sync_readme_amp_svg', '同步 README & SVG'))}</button>`
            + `</div></div></div>`,
        },
        {
          id: 'test',
          label: azuT('embed.test_send', '測試發送'),
          title: azuT('embed.send_test_webhook_cross_tool_handoff', '發送測試 Webhook 與跨工具接續'),
          badge: whUrl ? azuT('embed.webhook_filled', 'Webhook 已填') : azuT('embed.webhook_missing', '未填 Webhook'),
          bodyHtml: `<div class="azu-zone ${whUrl ? 'is-ok' : 'is-warn'}"><div class="azu-zone-body">`
            + `<div>${esc(azuT('embed.test_webhook_label', '測試 Webhook：'))}${whUrl ? `<code>${esc(azuT('common.status.set', '已設定'))}</code>` : azuT('embed.not_set_enter_discord_webhook_url_in', '尚未填寫（請於左側 Playground 填入 Discord Webhook URL）')}</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="embWizSendBtn" class="azu-btn small primary" ${whUrl ? '' : 'disabled'}>${azuT('embed.send_test_message', '發送測試訊息')}</button>`
            + `<button type="button" id="embWizHandoffBtn" class="azu-btn small">${azuT('embed.handoff_to_release_bundle', '交接至發版壓縮包')}</button>`
            + `</div></div></div>`,
        },
      ],
      onMount: (ctrl) => {
        document.getElementById('embWizSaveBtn')?.addEventListener('click', () => {
          ctrl.appendLog('[Save] Opening save diff confirmation...\n');
          ctrl.close();
          document.getElementById('saveBtn')?.click();
        });
        document.getElementById('embWizSyncBtn')?.addEventListener('click', () => {
          ctrl.appendLog('[Sync] Syncing README & preview SVG...\n');
          ctrl.close();
          document.getElementById('syncDocsBtn')?.click();
        });
        document.getElementById('embWizSendBtn')?.addEventListener('click', () => {
          ctrl.appendLog('[Webhook] Sending test embed...\n');
          ctrl.close();
          document.getElementById('sendTestBtn')?.click();
        });
        document.getElementById('embWizHandoffBtn')?.addEventListener('click', () => {
          ctrl.close();
          if (_embHandoffDock) {
            const tag = (document.getElementById('s_tag')?.value || '').trim();
            _embHandoffDock.setContext({
              title: azuT('embed.embed_style_cross_tool_handoff', 'Embed 樣式跨工具接續'),
              summary: azuT('embed.hand_off_current_version_tag_to_rele', '將目前版本標籤交接至發版壓縮包或文件工作室：'),
              items: [scopeLbl, tag ? `Tag: ${tag}` : ''].filter(Boolean),
              actions: [
                {
                  label: azuT('embed.send_to_release_bundle', '送往發版壓縮包'),
                  target: 'azu_release_bundle',
                  variant: 'primary',
                  payload: { tag },
                  onClick: () => window.azuToast && window.azuToast(azuT('embed.handed_off_to_release_bundle_studio', '已交接至發版壓縮包工作室')),
                },
                {
                  label: azuT('common.shared.send_to_repo_docs_studio', '送往文件工作室'),
                  target: 'azu_repo_docs',
                  payload: { tag },
                  onClick: () => window.azuToast && window.azuToast(azuT('embed.handed_off_to_repo_docs_studio', '已交接至文件工作室')),
                },
              ],
            });
          }
        });
      },
    });
  }

  document.getElementById('embWizardBtn')?.addEventListener('click', openEmbedWizard);

  window.addEventListener('DOMContentLoaded', () => {
    if (typeof window.azuConsumeHandoff !== 'function') return;
    const h = window.azuConsumeHandoff('azu_embed_studio');
    if (!h) return;
    setTimeout(() => {
      let applied = false;
      if (h.tag && document.getElementById('s_tag')) {
        document.getElementById('s_tag').value = String(h.tag);
        document.getElementById('s_tag').dispatchEvent(new Event('input', { bubbles: true }));
        applied = true;
      }
      if (h.repo && document.getElementById('s_repo') && !document.getElementById('s_repo').value) {
        document.getElementById('s_repo').value = String(h.repo);
        document.getElementById('s_repo').dispatchEvent(new Event('input', { bubbles: true }));
        applied = true;
      }
      if (applied && window.azuToast) window.azuToast(azuT('embed.received_release_preview_info_from_a', '已接收來自其他工具的發版預覽資訊'));
    }, 260);
  });
})();

(function _azuUpgradeSelectsAuto() {
  const apply = () => {
    if (typeof window.azuUpgradeSelectToPicker !== 'function') return;
    window.azuUpgradeSelectToPicker('webhookProfileSelect', { compact: true, minWidth: '150px', maxWidth: '280px' });
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', apply, { once: true });
  } else {
    apply();
  }
})();
