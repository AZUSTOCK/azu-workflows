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
  showToast("已復原");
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
  showToast("已重做");
}
const $ = (id) => document.getElementById(id);

function showToast(msg, isErr = false) {
  if (window.azuToast) window.azuToast(msg, Boolean(isErr));
}
let savedConfigJson = "";
let saveTracker = null;
function setDirty(flag) {
  const pill = $("dirtyPill");
  pill.textContent = flag ? "尚未儲存（暫存中）" : "已儲存";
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
      bannerFallbackText: window.azuTranslateText ? window.azuTranslateText("無法預覽橫幅網址") : "Banner URL preview unavailable",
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
  if (window.azuPageLoading) window.azuPageLoading(true, "正在載入 Discord Embed 設定");
  try {
  const data = await _esFetch("/api/config");
  config = data.config;
  trackedRepos = Array.isArray(data.tracked_repos) ? data.tracked_repos : [];
  if (data.locked_repo) {
    lockedRepoName = String(data.locked_repo);
    const ovMap = (config && config.repo_overrides) || {};
    activeScope = Object.prototype.hasOwnProperty.call(ovMap, lockedRepoName) ? lockedRepoName : '__global__';
    const backBtn = document.querySelector('[data-i18n="btn_back_wizard"]');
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
    showToast(err.message || "讀取失敗", true);
  } finally { if (window.azuPageLoading) window.azuPageLoading(false); }
}

async function saveConfig() {
  commitHistoryNow();
  const nextJson = _configJson();
  const relPath = ($("configPathPill") && $("configPathPill").textContent.trim()) || "scripts/discord_embed_config.json";
  const doWrite = async () => {
    let data;
    try { data = await _esFetch("/api/config", { config }); }
    catch (err) { showToast(err.message || "儲存失敗", true); return; }
    config = data.config; renderBackups(data.backups || []);
    populateForm(); markCleanState(); showToast("已儲存設定並自動建立備份");
    try { window.parent && window.parent !== window && window.parent.postMessage({ type: "azu-embed-config-saved" }, "*"); } catch {}
  };
  if (window.AzuSaveGuard) {
    await window.AzuSaveGuard.confirmAndSave({
      title: "儲存 Discord Embed 設定前差異比對",
      files: [{ rel_path: relPath, old_text: savedConfigJson, new_text: nextJson }],
      confirmLabel: "確認儲存並備份",
      emptyMessage: "設定與磁碟內容完全一致，無須儲存",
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
    if (!tag) { showToast("請先輸入標籤名稱", true); return; }
    if (!/^#[0-9A-Fa-f]{6}$/.test(hex)) { showToast("請輸入有效的 #RRGGBB 色碼", true); return; }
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
  $("reloadBtn").addEventListener("click", () => loadConfig().then(() => showToast("已從磁碟重新載入")));
  $("restoreBtn").addEventListener("click", async () => {
    const name = $("backupSelect").value;
    if (!name) { showToast("請先選擇備份", true); return; }
    let data;
    try { data = await _esFetch("/api/backups/restore", { name }); }
    catch (err) { showToast(err.message || "還原失敗", true); return; }
    commitHistoryNow();
    config = data.config; commitHistoryNow(); renderBackups(data.backups || []);
    populateForm(); markCleanState(); await refreshPreview(); showToast("已還原備份");
  });
  $("syncDocsBtn").addEventListener("click", async () => {
    let data;
    try { data = await _esFetch("/api/sync-docs", { config }); }
    catch (err) { showToast(err.message || "同步失敗", true); return; }
    showToast((typeof azuTr === "function" ? azuTr("已同步：{0}", (data.updated || []).join(", ")) : "已同步：{0}".replace("{0}", (data.updated || []).join(", "))));
  });
  $("fetchGhBtn").addEventListener("click", async () => {
    let data;
    try { data = await _esFetch("/api/fetch-release", { repo: $("s_repo").value.trim(), tag: $("s_tag").value.trim() }); }
    catch (err) { showToast(err.message || "讀取失敗", true); return; }
    const r = data.release;
    loadedLocalDetail = null;
    $("s_tag").value = r.tag || $("s_tag").value;
    $("s_author").value = r.author || $("s_author").value;
    $("s_body").value = r.body || "";
    schedulePreview(); showToast(`已從 GitHub 載入 ${r.tag}`);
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
      if (!ok) { showToast("載入本機日誌失敗", true); return; }
      const label = (matched && matched.repo_name) || _lastPreviewRepoSlug || $("s_repo").value || "local";
      showToast(`已從本機 ${label} 載入 ${$("s_tag").value}`);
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
    const placeholder = window.azuTranslateText ? window.azuTranslateText("選擇已儲存的 Webhook 設定檔...") : "Select saved webhook profile...";
    sel.innerHTML = `<option value="" data-i18n="opt_select_wh_profile">${escapeHtml(placeholder)}</option>` + profiles.map(p =>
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
      showToast(`已載入 Webhook 設定檔：${found.name}`);
    });
  }
  if ($("saveWebhookProfileBtn")) {
    $("saveWebhookProfileBtn").addEventListener("click", async () => {
      const url = ($("testWebhookUrl") ? $("testWebhookUrl").value : "").trim();
      const threadId = ($("testThreadId") ? $("testThreadId").value : "").trim();
      if (!url) { showToast("請先輸入 Webhook 網址", true); return; }
      const currentName = ($("webhookProfileSelect") && $("webhookProfileSelect").value) || "";
      const promptMsg = window.azuTranslateText ? window.azuTranslateText("請輸入 Webhook 設定檔名稱（例如：測試頻道、正式公告）") : "Webhook profile name:";
      const rawName = await window.azuPrompt(promptMsg, { defaultValue: currentName || "測試頻道", title: "儲存 Webhook 設定檔" });
      const name = (rawName || "").trim();
      if (!name) return;
      const list = _loadWebhookProfiles().filter(p => p.name !== name);
      list.push({ name, url, thread_id: threadId });
      list.sort((a, b) => a.name.localeCompare(b.name));
      _saveWebhookProfiles(list);
      _renderWebhookProfiles(name);
      showToast(`已儲存 Webhook 設定檔：${name}`);
    });
  }
  if ($("delWebhookProfileBtn")) {
    $("delWebhookProfileBtn").addEventListener("click", () => {
      const sel = $("webhookProfileSelect");
      const name = sel ? sel.value : "";
      if (!name) { showToast("請先選擇要刪除的設定檔", true); return; }
      const next = _loadWebhookProfiles().filter(p => p.name !== name);
      _saveWebhookProfiles(next);
      _renderWebhookProfiles("");
      showToast(`已刪除 Webhook 設定檔：${name}`);
    });
  }
  $("sendTestBtn").addEventListener("click", async () => {
    const url = $("testWebhookUrl").value.trim();
    const threadId = $("testThreadId") ? $("testThreadId").value.trim() : "";
    if (!url || !lastPayload) { showToast("請先輸入 Webhook 網址", true); return; }
    let data;
    try { data = await _esFetch("/api/test-webhook", { webhook_url: url, thread_id: threadId, payload: lastPayload }); }
    catch (err) { showToast(err.message || "Webhook 測試失敗", true); return; }
    if (data && data.message_id) {
      lastTestSent = { webhook_url: url, thread_id: threadId, message_id: String(data.message_id) };
      if ($("deleteLastTestBtn")) $("deleteLastTestBtn").style.display = "";
    }
    showToast(`測試訊息已送出 (HTTP ${data.status})`);
  });
  if ($("deleteLastTestBtn")) {
    $("deleteLastTestBtn").addEventListener("click", async () => {
      if (!lastTestSent || !lastTestSent.message_id) return;
      try {
        await _esFetch("/api/delete-webhook-message", lastTestSent);
      } catch (err) {
        showToast(err.message || "刪除測試訊息失敗", true);
        return;
      }
      lastTestSent = null;
      $("deleteLastTestBtn").style.display = "none";
      showToast("已刪除上一則測試訊息");
    });
  }
}


const ES_I18N = {
  "zh-TW": {
    btn_back_wizard: "← 返回 Workflow 安裝精靈",
    es_title: "Embed 樣式編輯器",
    btn_restore: "還原備份",
    btn_sync_docs: "同步 README & SVG",
    btn_reload: "重新載入",
    btn_save: "儲存設定",
    tab_tags: "標籤與色碼", tab_layout: "版面與行為", tab_play: "模擬測試區",
    lbl_default: "預設", btn_add_tag: "+ 新增", btn_load_local: "載入本機日誌",
    f_scoped_mode: "雙層日誌欄位模式 (scoped_mode)", opt_scoped_fields: "依 Scope 分欄 (scope_fields)", opt_scoped_merge: "扁平合併同名分類 (flat_merge)", opt_scoped_off: "關閉欄位輸出 (off)",
    f_author_mode: "預設作者來源 (author_mode)", f_author_name: "預設作者名稱 (author_name)",
    f_author_url: "預設作者連結 (author_url)", f_author_icon: "預設作者圖示 (author_icon_url)",
    sum_webhook: "發送即時測試至 Discord Webhook（僅暫存於本機瀏覽器）", btn_send_test: "發送測試",
    btn_save_wh_profile: "儲存設定檔", btn_del_wh_profile: "刪除設定檔", btn_del_last_test: "刪除上次測試", opt_select_wh_profile: "選擇已儲存的 Webhook 設定檔...",
    lim_total: "總字數", lim_desc: "描述", lim_fields: "欄位",
    lbl_preview_ver: "預覽版本", tag_archived: "[封存]", no_local_logs: "(尚無本機日誌)",
    btn_goto_workflow: "Workflow 設定 →", btn_hide_preview: "收合預覽", btn_show_preview: "展開預覽",
    btn_raw_expand: "展開", btn_raw_collapse: "收合", btn_more: "更多 ▾", lbl_backups: "備份與還原",
    scope_locked_global: "隨全域預設（不可更改）",
    grp_active_vers: "活躍版本", grp_archived_vers: "封存區", ph_search_ver: "搜尋版本號...",
    ver_no_match: "無符合版本", lbl_archived_short: "封存",
    scope_hint_global: "目前預覽套用全域預設", scope_hint_override: "此專案已有覆寫 → 切換編輯",
    scope_hint_mismatch: "預覽與編輯對象不同 → 切換至預覽專案",
    hint_resize: "拖曳預覽框右下角可調整尺寸（寬 280–520 px、高 150–760 px）",
    sum_raw_json: "檢視原始 Discord JSON Payload",
    btn_expand: "全部展開",
    btn_collapse: "全部收合",
    sec_tags: "狀態標籤與邊條色碼",
    sec_layout: "Embed 版面與解析行為",
    sec_play: "測試 Release 模擬區",
    sec_preview: "Discord Embed 即時預覽",
    btn_reset_size: "重設尺寸",
    btn_fetch_gh: "從 GitHub 載入",
    lbl_scope: "編輯對象",
    btn_add_scope: "+ 新增 Repo 覆寫",
    btn_del_scope: "刪除此覆寫",
    scope_global: "Global (全域預設)",
    f_title_suffix: "標題後綴 (title_suffix)",
    f_footer_tpl: "頁尾模板 ({tag}, {repo}, {status})",
    f_web_lbl: "網站連結文字", f_repo_lbl: "儲存庫連結文字",
    f_pypi_lbl: "PyPI 連結文字",
    f_docs_lbl: "文件連結文字",
    f_chg_lbl: "更新紀錄連結文字",
    f_link_sep: "連結分隔符號",
    f_sum_pre: "摘要標題前綴",
    f_max_bul: "最多擷取條列數 (1–20)",
    f_desc_lim: "描述字元上限 (UTF-16)",
    f_mention_tags: "觸發角色通知的標籤（逗號分隔）",
    f_pre_suffix: "Pre-release 標題後綴", f_pre_footer: "Pre-release 頁尾模板", f_pre_color: "Pre-release 邊條色碼（留空則沿用狀態標籤色）",
    t_sup_pre_mention: "Pre-release 時不觸發 @角色通知", t_skip_pre: "Pre-release 時略過發送 Discord", t_sim_pre: "模擬 Pre-release",
    t_repo_sub: "顯示儲存庫副標題 (-# repo)",
    t_author: "顯示發佈者頭像與名稱",
    t_ts: "顯示時間戳記",
    t_bullets: "擷取更新條列 (bullets)",
    t_fallback: "無標籤時退回使用 Release 標題",
    t_fences: "忽略程式碼區塊內的文字",
    t_plain: "允許純文字行的 [TAG]",
  },
  "en": {
    btn_back_wizard: "← Back to Setup Wizard",
    es_title: "Embed Studio",
    btn_restore: "Restore",
    btn_sync_docs: "Sync README & SVG",
    btn_reload: "Reload",
    btn_save: "Save Config",
    tab_tags: "Tags & Colors", tab_layout: "Layout & Behavior", tab_play: "Sample Playground",
    lbl_default: "Default", btn_add_tag: "+ Add", btn_load_local: "Load Local Log",
    f_scoped_mode: "Scoped Log Field Mode (scoped_mode)", opt_scoped_fields: "Group by Scope (scope_fields)", opt_scoped_merge: "Flat Merge Categories (flat_merge)", opt_scoped_off: "Disable Fields (off)",
    f_author_mode: "Default Author Mode (author_mode)", f_author_name: "Default Author Name (author_name)",
    f_author_url: "Default Author URL (author_url)", f_author_icon: "Default Author Icon URL (author_icon_url)",
    sum_webhook: "Send live test to a Discord Webhook (saved locally in browser only)", btn_send_test: "Send Test",
    btn_save_wh_profile: "Save Profile", btn_del_wh_profile: "Delete Profile", btn_del_last_test: "Delete Last Test", opt_select_wh_profile: "Select saved webhook profile...",
    lim_total: "Total", lim_desc: "Description", lim_fields: "Fields",
    lbl_preview_ver: "Preview Version", tag_archived: "[Archived]", no_local_logs: "(No local logs)",
    btn_goto_workflow: "Workflow Setup →", btn_hide_preview: "Hide Preview", btn_show_preview: "Show Preview",
    btn_raw_expand: "Expand", btn_raw_collapse: "Collapse", btn_more: "More ▾", lbl_backups: "Backups & Restore",
    scope_locked_global: "Follow Global Default (Read-only)",
    grp_active_vers: "Active Versions", grp_archived_vers: "Archived", ph_search_ver: "Filter versions...",
    ver_no_match: "No matching versions", lbl_archived_short: "Archived",
    scope_hint_global: "Preview uses global defaults", scope_hint_override: "Override active → Edit repo",
    scope_hint_mismatch: "Editing another scope → Switch to previewed",
    hint_resize: "Drag bottom-right corner of the embed to resize (W: 280–520 px, H: 150–760 px)",
    sum_raw_json: "Inspect raw Discord JSON payload",
    btn_expand: "Expand All",
    btn_collapse: "Collapse All",
    sec_tags: "Status Tags & Accent Colors",
    sec_layout: "Embed Layout & Behavior",
    sec_play: "Sample Release Playground",
    sec_preview: "Live Discord Embed Preview",
    btn_reset_size: "Reset Size",
    btn_fetch_gh: "Load from GitHub",
    lbl_scope: "Editing Scope",
    btn_add_scope: "+ Add Repo Override",
    btn_del_scope: "Delete Override",
    scope_global: "Global (Default)",
    f_title_suffix: "Title Suffix",
    f_footer_tpl: "Footer Template ({tag}, {repo}, {status})",
    f_web_lbl: "Website Link Label", f_repo_lbl: "Repo Link Label",
    f_pypi_lbl: "PyPI Link Label",
    f_docs_lbl: "Docs Link Label",
    f_chg_lbl: "Changelog Link Label",
    f_link_sep: "Link Separator",
    f_sum_pre: "Summary Heading Prefix",
    f_max_bul: "Max Bullets (1–20)",
    f_desc_lim: "Description UTF-16 Limit",
    f_mention_tags: "Mention Tags (comma-separated)",
    f_pre_suffix: "Pre-release Title Suffix", f_pre_footer: "Pre-release Footer Template", f_pre_color: "Pre-release Color (blank = use status tag color)",
    t_sup_pre_mention: "Suppress role mention on pre-release", t_skip_pre: "Skip Discord post on pre-release", t_sim_pre: "Simulate Pre-release",
    t_repo_sub: "Show repo subtitle",
    t_author: "Show release author",
    t_ts: "Show timestamp",
    t_bullets: "Include release bullets",
    t_fallback: "Fallback to release title",
    t_fences: "Ignore fenced code blocks",
    t_plain: "Allow plain-text [TAG]",
  },
  "ja": {
    btn_back_wizard: "← セットアップウィザードに戻る",
    es_title: "Embed スタイル編集",
    btn_restore: "復元",
    btn_sync_docs: "README & SVG 同期",
    btn_reload: "再読込",
    btn_save: "設定を保存",
    tab_tags: "タグと色", tab_layout: "レイアウト", tab_play: "プレビュー検証",
    lbl_default: "既定", btn_add_tag: "+ 追加", btn_load_local: "ローカルログ読込",
    f_scoped_mode: "階層ログのフィールド形式 (scoped_mode)", opt_scoped_fields: "Scope 別に分割 (scope_fields)", opt_scoped_merge: "同名カテゴリを統合 (flat_merge)", opt_scoped_off: "フィールド出力なし (off)",
    f_author_mode: "既定の著者ソース (author_mode)", f_author_name: "既定の著者名 (author_name)",
    f_author_url: "既定の著者URL (author_url)", f_author_icon: "既定の著者アイコン (author_icon_url)",
    sum_webhook: "Discord Webhook へテスト送信（ブラウザ内のみ保存）", btn_send_test: "テスト送信",
    btn_save_wh_profile: "プロファイル保存", btn_del_wh_profile: "削除", btn_del_last_test: "直前のテストを削除", opt_select_wh_profile: "保存済み Webhook プロファイルを選択...",
    lim_total: "合計", lim_desc: "説明", lim_fields: "フィールド",
    lbl_preview_ver: "プレビュー版", tag_archived: "[アーカイブ]", no_local_logs: "(ローカルログなし)",
    btn_goto_workflow: "Workflow 設定 →", btn_hide_preview: "プレビューを隠す", btn_show_preview: "プレビューを表示",
    btn_raw_expand: "すべて表示", btn_raw_collapse: "高さを戻す", btn_more: "その他 ▾", lbl_backups: "バックアップと復元",
    scope_locked_global: "共通設定を使用（変更不可）",
    grp_active_vers: "アクティブ版", grp_archived_vers: "アーカイブ", ph_search_ver: "バージョンを検索...",
    ver_no_match: "一致するバージョンがありません", lbl_archived_short: "保管",
    scope_hint_global: "プレビューは共通設定を使用", scope_hint_override: "個別設定あり → 編集に切替",
    scope_hint_mismatch: "別スコープを編集中 → プレビュー対象へ切替",
    hint_resize: "右下をドラッグしてサイズ変更（幅 280–520 px / 高さ 150–760 px）",
    sum_raw_json: "生の Discord JSON ペイロードを確認",
    btn_expand: "すべて展開",
    btn_collapse: "すべて折りたたむ",
    sec_tags: "ステータスタグとカラー設定",
    sec_layout: "Embed レイアウト・動作",
    sec_play: "リリースプレビュー検証",
    sec_preview: "Discord Embed リアルタイムプレビュー",
    btn_reset_size: "サイズ初期化",
    btn_fetch_gh: "GitHub から読込",
    lbl_scope: "編集対象",
    btn_add_scope: "+ リポジトリ別設定を追加",
    btn_del_scope: "この上書きを削除",
    scope_global: "Global (デフォルト)",
    f_title_suffix: "タイトル接尾辞",
    f_footer_tpl: "フッターテンプレート ({tag}, {repo}, {status})",
    f_web_lbl: "Webサイトリンク表記", f_repo_lbl: "リポジトリリンク表記",
    f_pypi_lbl: "PyPI リンク表記",
    f_docs_lbl: "ドキュメントリンク表記",
    f_chg_lbl: "変更履歴リンク表記",
    f_link_sep: "リンク区切り文字",
    f_sum_pre: "要約見出しプレフィックス",
    f_max_bul: "箇条書き最大数 (1–20)",
    f_desc_lim: "説明文 UTF-16 上限",
    f_mention_tags: "ロール通知トリガータグ（カンマ区切り）",
    f_pre_suffix: "Pre-release タイトル接尾辞", f_pre_footer: "Pre-release フッターテンプレート", f_pre_color: "Pre-release カラー（空欄でタグ色を継承）",
    t_sup_pre_mention: "Pre-release 時はロール通知を抑制", t_skip_pre: "Pre-release 時は Discord 送信をスキップ", t_sim_pre: "Pre-release をシミュレート",
    t_repo_sub: "リポジトリ副題を表示",
    t_author: "リリース作成者を表示",
    t_ts: "タイムスタンプを表示",
    t_bullets: "更新の箇条書きを含める",
    t_fallback: "タグ無し時はタイトルを使用",
    t_fences: "コードブロック内を無視",
    t_plain: "プレーンテキスト行の [TAG] を許可",
  },
};

window.azuRegisterPageMessages([
  ["使用說明書", "User guide", "使い方"],
  ["工具使用說明書", "Tool user guide", "ツールの使い方"],
  ["工具 …", "Tool …", "ツール …"],
  ["載入中…", "Loading…", "読み込み中…"],
  ["關閉", "Close", "閉じる"],
  ["語言", "Language", "言語"],
  ["今天上午 10:36", "Today at 10:36 AM", "今日 10:36"],
  ["尚未儲存（暫存中）", "Unsaved (staged)", "未保存（一時保存中）"],
  ["已儲存", "Saved", "保存済み"],
  ["已儲存設定並自動建立備份", "Settings saved and backed up", "設定を保存し、バックアップを作成しました"],
  ["正在載入 Discord Embed 設定", "Loading Discord Embed settings", "Discord Embed の設定を読み込み中"],
  ["儲存 Discord Embed 設定前差異比對", "Review Discord Embed changes before saving", "Discord Embed 設定の差分を確認"],
  ["確認儲存並備份", "Save and create a backup", "保存してバックアップを作成"],
  ["設定與磁碟內容完全一致，無須儲存", "Settings match the file on disk. No changes to save.", "ディスク上の設定と一致しています。保存する変更はありません。"],
  ["已追蹤專案", "Tracked repositories", "追跡中のリポジトリ"],
  ["其他 Repo 覆寫", "Other repository overrides", "その他のリポジトリ別設定"],
  ["{0} [已覆寫]", "{0} [Overridden]", "{0}［個別設定］"],
  ["{0} [沿用全域]", "{0} [Uses global defaults]", "{0}［共通設定］"],
  ["{0} [封存]", "{0} [Archived]", "{0} [アーカイブ]"],
  ["(尚無本機日誌)", "(No local logs)", "(ローカルログなし)"],
  ["隨全域預設（不可更改）", "Follow Global Default (Read-only)", "共通設定を使用（変更不可）"],
  ["自訂此專案：{0}（可更改）", "Custom for {0} (Editable)", "個別設定：{0}（変更可）"],
  ["Workflow 設定 →", "Workflow Setup →", "Workflow 設定 →"],
  ["展開", "Expand", "展開"],
  ["收合", "Collapse", "折りたたむ"],
  ["更多 ▾", "More ▾", "その他 ▾"],
  ["備份與還原", "Backups & Restore", "バックアップと復元"],
  ["收合預覽", "Hide Preview", "プレビューを隠す"],
  ["展開預覽", "Show Preview", "プレビューを表示"],
  ["目前預覽專案", "Previewed repository", "プレビュー中のリポジトリ"],
  ["搜尋版本號...", "Filter versions...", "バージョンを検索..."],
  ["建立此專案覆寫", "Create an override for this repository", "このリポジトリの個別設定を作成"],
  ["已為 {0} 建立專屬覆寫", "Created an override for {0}", "{0} の個別設定を作成しました"],
  ["輸入未追蹤的 Repo 名稱（例如 owner/my-repo）：", "Enter an untracked repository name (e.g. owner/my-repo):", "未追跡のリポジトリ名を入力してください（例：owner/my-repo）"],
  ["已復原", "Undone", "元に戻しました"],
  ["已重做", "Redone", "やり直しました"],
  ["標籤與配色", "Tags & Colors", "タグと配色"],
  ["版面與行為", "Layout & Behavior", "レイアウトと動作"],
  ["測試區", "Sample Playground", "テストエリア"],
  ["預設", "Default", "デフォルト"],
  ["+ 新增", "+ Add", "+ 追加"],
  ["刪除", "Del", "削除"],
  ["新增標籤（如 DOCS）", "NEW_TAG (e.g. DOCS)", "新しいタグ（例：DOCS）"],
  ["從已追蹤的本機專案載入最新未發版 update.md", "Load the latest unreleased update.md from a tracked local project", "追跡中のローカルプロジェクトから最新の未公開 update.md を読み込む"],
  ["載入本機日誌", "Load local log", "ローカルログを読み込む"],
  ["無標籤", "Untagged", "タグなし"],
  ["儲存庫 (owner/repo)", "Repository (owner/repo)", "リポジトリ (owner/repo)"],
  ["發版標籤（留白取 GitHub 最新版）", "Release Tag (blank = latest on GitHub)", "リリースタグ（空欄で GitHub の最新版）"],
  ["發布者帳號", "Author Login", "投稿者のアカウント"],
  ["PyPI 套件", "PyPI Package", "PyPI パッケージ"],
  ["發版內容 (Markdown)", "Release Body (Markdown)", "リリース本文 (Markdown)"],
  ["傳送測試訊息到 Discord Webhook（網址僅儲存在本機瀏覽器）", "Send live test to a Discord Webhook (saved locally in browser only)", "Discord Webhook にテスト送信（URL はブラウザーにのみ保存）"],
  ["傳送測試", "Send Test", "テスト送信"],
  ["檢視原始 Discord JSON 資料", "Inspect raw Discord JSON payload", "Discord に送る JSON を表示"],
  ["備份 ({0})", "Backups ({0})", "バックアップ ({0})"],
  ["請先輸入標籤名稱", "Enter a tag name first", "タグ名を入力してください"],
  ["請輸入有效的 #RRGGBB 色碼", "Enter a valid #RRGGBB color", "有効な #RRGGBB 形式の色を入力してください"],
  ["已從磁碟重新載入", "Reloaded from disk", "ディスクから再読み込みしました"],
  ["請先選擇備份", "Select a backup first", "先にバックアップを選択してください"],
  ["備份已還原", "Backup restored", "バックアップを復元しました"],
  ["還原失敗", "Restore failed", "復元に失敗しました"],
  ["同步失敗", "Sync failed", "同期に失敗しました"],
  ["已同步：{0}", "Synced: {0}", "同期しました：{0}"],
  ["讀取失敗", "Fetch failed", "取得に失敗しました"],
  ["已從 GitHub 載入 {0}", "Loaded {0} from GitHub", "GitHub から {0} を読み込みました"],
  ["找不到符合的本機追蹤專案。", "No tracked local repository matched.", "該当するローカルリポジトリが見つかりません。"],
  ["無法載入本機日誌", "Failed to load local log", "ローカルログを読み込めませんでした"],
  ["已從 {1} 載入本機版本 {0}", "Loaded local {0} from {1}", "{1} からローカル版 {0} を読み込みました"],
  ["請先輸入 Webhook 網址", "Enter a webhook URL first", "Webhook URL を入力してください"],
  ["Webhook 測試失敗", "Webhook test failed", "Webhook テストに失敗しました"],
  ["測試訊息已送出 (HTTP {0})", "Test message sent (HTTP {0})", "テストメッセージを送信しました (HTTP {0})"],
  ["儲存失敗", "Save failed", "保存に失敗しました"],
  ["編輯區段", "Editor sections", "編集セクション"],
  ["復原 (Ctrl+Z)", "Undo (Ctrl+Z)", "元に戻す (Ctrl+Z)"],
  ["重做 (Ctrl+Shift+Z / Ctrl+Y)", "Redo (Ctrl+Shift+Z / Ctrl+Y)", "やり直す (Ctrl+Shift+Z / Ctrl+Y)"],
  ["還原之前的備份", "Restore previous backup", "以前のバックアップを復元"],
  ["還原選取的備份", "Restore selected backup", "選んだバックアップを復元"],
  ["將配色表同步至 README.md 和預覽 SVG", "Sync palette table to README.md and preview SVG", "配色表を README.md とプレビュー SVG に同期"],
  ["依下方儲存庫與標籤從 GitHub API 載入發版資料", "Fetch real release from GitHub API using Repo & Tag below", "指定したリポジトリとタグで GitHub API からリリースを取得"],
  ["重設 Embed 預覽尺寸", "Reset embed preview size", "Embed プレビューのサイズを戻す"],
  ["拖曳右下角調整大小（最大 520 × 760 px）", "Drag bottom-right corner to resize (max 520 × 760 px)", "右下隅をドラッグしてサイズ変更（最大 520 × 760 px）"],
  ["拖曳 Embed 右下角調整尺寸（寬 280–520 px，高 150–760 px）", "Drag bottom-right corner of the embed to resize (W: 280–520 px, H: 150–760 px)", "Embed の右下隅をドラッグしてサイズ変更（幅 280–520 px、高さ 150–760 px）"],
  ["偵測到的標籤：", "Detected tag:", "検出したタグ："],
  ["{0} / {1} 個 UTF-16 單位", "{0} / {1} UTF-16 units", "{0} / {1} UTF-16 単位"],
  ["無法預覽橫幅網址", "Banner URL preview unavailable", "バナー画像をプレビューできません"],
]);

let esLang = "zh-TW";
function esT(k) { return (ES_I18N[esLang] && ES_I18N[esLang][k]) || ES_I18N["zh-TW"][k] || k; }

function applyEsI18n() {
  document.documentElement.lang = esLang;
  $("esLangSelect").value = esLang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    if (ES_I18N[esLang] && ES_I18N[esLang][k]) el.textContent = ES_I18N[esLang][k];
  });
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
    const customLbl = window.azuTranslateText(`自訂此專案：${lockedRepoName}（可更改）`);
    const nextVal = isCustom ? lockedRepoName : "__global__";
    if (picker) {
      picker.setItems([
        { value: "__global__", label: esT("scope_locked_global"), group: window.azuTranslateText("編輯模式") },
        { value: lockedRepoName, label: customLbl, group: window.azuTranslateText("編輯模式") },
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
    { value: "__global__", label: esT("scope_global"), group: window.azuTranslateText("全域") },
  ];
  if (trackedRepos.length) {
    const grpTracked = window.azuTranslateText("已追蹤專案");
    trackedRepos.forEach((r) => {
      const hasOv = Object.prototype.hasOwnProperty.call(ovMap, r.full_name);
      const badgeTxt = window.azuTranslateText(hasOv ? "已覆寫" : "沿用全域");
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
    const grpExtra = window.azuTranslateText("其他 Repo 覆寫");
    extraOverrides.forEach((r) => {
      items.push({ value: r, label: r, group: grpExtra, badge: window.azuTranslateText("已覆寫") });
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
    ? window.azuTranslateText("建立此專案覆寫")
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
      showToast(`已為 ${activeScope} 建立專屬覆寫`);
      return;
    }
    const repo = await window.azuPrompt(window.azuTranslateText("輸入未追蹤的 Repo 名稱（例如 owner/my-repo）："), $("s_repo").value || "owner/");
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
  const rawDetails = document.getElementById("rawJsonDetails");
  const rawCtrl = window.azuBindExpandToggle ? window.azuBindExpandToggle({
    btn: "rawJsonExpandBtn",
    target: "rawJson",
    getLabel: (exp) => exp ? esT("btn_raw_collapse") : esT("btn_raw_expand"),
    ensureOpen: () => {
      if (rawDetails && !rawDetails.open) { rawDetails.open = true; return true; }
      return false;
    },
  }) : null;
  if (rawDetails && rawCtrl) {
    rawDetails.addEventListener("toggle", () => {
      if (!rawDetails.open && rawCtrl.isExpanded()) rawCtrl.setExpanded(false);
    });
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
  window._syncEmbPvBtn = () => { if (pvCtrl) pvCtrl.sync(); if (rawCtrl) rawCtrl.sync(); if (tagCtrl) tagCtrl.sync(); };
  if (window.azuBindSplitter && spEl) {
    window.azuBindSplitter({
      handle: spEl, target: mainEl, measureEl: pvEl,
      cssVar: "--emb-pv-w", side: "right", min: 320, max: 860,
      defaultValue: "minmax(380px, 46%)", storageKey: "azu_emb_pv_w",
    });
  }
})();


if (window.azuEnhanceSelect) {
  if ($('backupSelect')) window.azuEnhanceSelect('backupSelect', { placeholder: '搜尋備份…', minWidth: '130px', maxWidth: '210px' });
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
    _embHandoffDock = window.azuCreateHandoffDock({ title: 'Embed 跨工具傳遞' });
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
      title: 'Discord Embed 發佈與驗證精靈',
      icon: 'sparkle',
      doneText: '關閉',
      initialLog: `[Embed Studio] Scope: ${scopeLbl} | Status: ${dirtyTxt}\nLimits: total=${limTotal}, desc=${limDesc}, fields=${limFields}\n`,
      steps: [
        {
          id: 'check',
          label: '限制檢核',
          title: '範圍設定與 Discord 字數上限檢核',
          badge: hasLimErr ? '超出上限' : '符合規範',
          state: hasLimErr ? 'err' : 'ok',
          bodyHtml: `<div class="azu-zone ${hasLimErr ? 'is-err' : 'is-info'}"><div class="azu-zone-body">`
            + `<div>編輯範圍：<strong>${esc(scopeLbl)}</strong>（狀態：${esc(dirtyTxt || 'Saved')}）</div>`
            + `<div>Discord 上限：總字數 <code>${esc(limTotal)}</code> · 描述 <code>${esc(limDesc)}</code> · 欄位 <code>${esc(limFields)}</code></div>`
            + (hasLimErr ? `<div style="color:var(--err);">提醒：目前預覽內容超出 Discord Embed 上限，發送前請調整長度或列點上限。</div>` : '')
            + `</div></div>`,
        },
        {
          id: 'save',
          label: '儲存與同步',
          title: '儲存設定並同步文件配色表',
          badge: isDirty ? '有未儲存變更' : '已同步',
          state: isDirty ? '' : 'ok',
          bodyHtml: `<div class="azu-zone is-accent"><div class="azu-zone-body">`
            + `<div>將目前配色與版面規則寫入 <code>discord_embed_config.json</code>（含差異預覽與自動備份），並可一鍵同步至 README 與預覽 SVG。</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="embWizSaveBtn" class="azu-btn small primary">儲存設定</button>`
            + `<button type="button" id="embWizSyncBtn" class="azu-btn small">同步 README &amp; SVG</button>`
            + `</div></div></div>`,
        },
        {
          id: 'test',
          label: '測試發送',
          title: '發送測試 Webhook 與跨工具接續',
          badge: whUrl ? 'Webhook 已填' : '未填 Webhook',
          bodyHtml: `<div class="azu-zone ${whUrl ? 'is-ok' : 'is-warn'}"><div class="azu-zone-body">`
            + `<div>測試 Webhook：${whUrl ? '<code>已設定</code>' : '尚未填寫（請於左側 Playground 填入 Discord Webhook URL）'}</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="embWizSendBtn" class="azu-btn small primary" ${whUrl ? '' : 'disabled'}>發送測試訊息</button>`
            + `<button type="button" id="embWizHandoffBtn" class="azu-btn small">交接至發版壓縮包</button>`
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
              title: 'Embed 樣式跨工具接續',
              summary: '將目前版本標籤交接至發版壓縮包或文件工作室：',
              items: [scopeLbl, tag ? `Tag: ${tag}` : ''].filter(Boolean),
              actions: [
                {
                  label: '送往發版壓縮包',
                  target: 'azu_release_bundle',
                  variant: 'primary',
                  payload: { tag },
                  onClick: () => window.azuToast && window.azuToast('已交接至發版壓縮包工作室'),
                },
                {
                  label: '送往文件工作室',
                  target: 'azu_repo_docs',
                  payload: { tag },
                  onClick: () => window.azuToast && window.azuToast('已交接至文件工作室'),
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
      if (applied && window.azuToast) window.azuToast('已接收來自其他工具的發版預覽資訊');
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
