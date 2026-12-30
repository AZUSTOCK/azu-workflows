function resetPerProjectUiState() {
  ["ghHealthBox", "bundlePreviewBox", "writeResultBox", "syncStatusBox"].forEach((id) => {
    const el = $(id);
    if (el) { el.style.display = "none"; el.innerHTML = ""; }
  });
  const tokPill = $("dispatchTokenStatusPill");
  if (tokPill) { tokPill.className = "pill hidden"; tokPill.textContent = ""; }
  if ($("p_gen_changelog")) delete $("p_gen_changelog").dataset.userTouched;
  const secModal = document.getElementById("wizMissingSecretsModal");
  if (secModal) {
    secModal.querySelectorAll("[data-sec-input]").forEach((inp) => { inp.value = ""; });
    secModal.remove();
  }
}

async function loadRepoFromRegistry(entry, extra) {
  if (!entry) return;
  let o = { ...(entry.options || {}) };
  let parsed = (extra && extra.preloadedParsed) || null;
  if (!parsed && entry.target_dir) {
    try {
      parsed = await _wizFetch("/api/read-existing", { target_dir: entry.target_dir });
    } catch (e) {}
  }
  if (parsed && parsed.found) {
    o = { ...o, ...(parsed.options || {}) };
  }
  $("targetDir").value = entry.target_dir || "";
  activeRepoDir = entry.target_dir || "";
  renderTrackedRepos();
  applyOptionsToDom(o, { includeScaffold: false });
  applyDetectedReleaseConfig(parsed, o);
  if (window._wizResetHistory) setTimeout(() => window._wizResetHistory(), 0);
  resetPerProjectUiState();
  if (typeof refreshPreCommitStatus === "function") refreshPreCommitStatus();
  toast(t("toast_loaded") + entry.repo_name);
  await refreshAll(true);
}

async function fetchRegistry() {
  const tCard = $("trackedCard");
  const tBody = tCard ? (tCard.querySelector(".card-body") || tCard) : null;
  if (tCard) {
    tCard.style.display = "block";
    if (window.azuInlineLoading) window.azuInlineLoading(tBody, true, azuT('init.loading_tracked_projects_and_sync_st', '正在載入已追蹤專案與同步狀態'));
  }
  try {
    const data = await _wizFetch("/api/registry");
    trackedRepos = data.repos || [];
    renderTrackedRepos();
  } finally {
    if (tBody && window.azuInlineLoading) window.azuInlineLoading(tBody, false);
  }
}

function showSyncBanner(msg, isErr = false, sub = "") {
  const box = $("syncStatusBox");
  box.style.display = "flex";
  box.className = "status-box " + (isErr ? "err" : "ok");
  box.innerHTML = `<div>${esc(msg)}</div>` + (sub ? `<div class="sub">${esc(sub)}</div>` : "");
}

async function previewRepoDiff(entry) {
  if (!entry || !window.AzuDiffUI) return;
  let data;
  try {
    data = await window.azuFetch("/api/registry/diff", { method: "POST", body: { target_dir: entry.target_dir }, label: azuT('init.computing_differences', '正在計算前後差異') });
  } catch { return; }
  if (!data || !data.ok) { toast((data && data.error) || azuT('init.could_not_load_the_diff', '無法取得差異'), true); return; }
  const d = data.diff || {};
  const autoMerged = Array.isArray(data.auto_merged_files) ? data.auto_merged_files : [];
  const conflictFiles = Array.isArray(data.conflict_files) ? data.conflict_files : [];
  const mergeNotes = [];
  if (autoMerged.length) mergeNotes.push(azuT('init.file_s_auto_3_way_merged', { p1: autoMerged.length }, '{p1} 檔已自動三向合併'));
  if (conflictFiles.length) mergeNotes.push(azuT('init.file_s_contain_conflict_markers_plea', { p1: conflictFiles.length }, '{p1} 檔含衝突標記，請先確認'));
  const mergeSuffix = mergeNotes.length ? ` · ${mergeNotes.join("、")}` : "";
  window.AzuDiffUI.openDiffModal({
    title: azuT('init.diff_preview', { p1: data.repo_name || entry.repo_name }, '前後差異預覽：{p1}'),
    subtitle: azuT('init.file_s_changed', { p1: entry.target_dir, p2: d.changed_count || 0, p3: d.added_total || 0, p4: d.removed_total || 0, p5: mergeSuffix }, '{p1} · 共 {p2} 個檔案有變更 (+{p3} / -{p4}){p5}'),
    files: d.files || [],
    allowDiscard: true,
    confirmLabel: azuT('init.apply_sync', '確認套用同步'),
    extraActions: [
      {
        label: azuT('init.pin_current_file_never_sync', '鎖定目前檔案（永不同步）'),
        title: azuT('init.add_the_currently_viewed_file_to_the', '將目前檢視的檔案加入鎖定清單，往後一鍵同步將永久略過此檔'),
        onClick: async (ctx) => {
          const f = ctx && ctx.activeFile;
          if (!f || !f.rel_path) return;
          await pinRepoFile(entry, f.rel_path, true);
          ctx.close();
        },
      },
      {
        label: azuT('init.keep_disk_as_baseline', '保留磁碟並設為基準'),
        title: azuT('init.keep_disk_files_untouched_and_record', '保留磁碟現有內容不覆寫，並將目前範本設為基準；下次範本更新時才會再提示'),
        onClick: async (ctx) => {
          await acceptRepoBaseline(entry);
          ctx.close();
        },
      },
    ],
    onConfirm: async (modalFiles, extra) => {
      const ex = extra || {};
      const skipSet = new Set((ex.skip_files || []).map((x) => String(x).replace(/\\/g, "/").replace(/^\.\//, "")));
      const overrides = ex.file_overrides || {};
      const unresolved = (Array.isArray(modalFiles) ? modalFiles : []).filter((f) => {
        if (!f || !f.rel_path) return false;
        const norm = String(f.rel_path).replace(/\\/g, "/").replace(/^\.\//, "");
        if (skipSet.has(norm)) return false;
        const txt = typeof overrides[norm] === "string"
          ? overrides[norm]
          : (typeof f.new_content === "string" ? f.new_content : "");
        return txt.includes("<<<<<<< Local (Disk)") || txt.includes(">>>>>>> New Template");
      });
      if (unresolved.length) {
        const names = unresolved.map((f) => f.rel_path).join("\n");
        const msg = azuT('init.the_following_file_s_still_contain_u', { p1: names }, '以下檔案仍包含未解決的衝突標記（可能會導致 YAML 語法錯誤）：\n\n{p1}\n\n是否仍要寫入這些檔案？');
        const ok = (typeof window.azuConfirm === "function")
          ? await window.azuConfirm(msg, { title: azuT('init.conflict_markers_detected', '偵測到衝突標記'), confirmText: azuT('init.write_anyway', '仍要寫入'), danger: true })
          : window.confirm(msg);
        if (!ok) return;
      }
      await syncOneRepo(entry, extra);
    },
  });
}

async function pinRepoFile(entry, relPath, pinned = true) {
  if (!entry || !relPath) return;
  try {
    const data = await _wizFetch("/api/registry/pin-file", { target_dir: entry.target_dir, rel_path: relPath, pinned: Boolean(pinned) });
    trackedRepos = data.repos || trackedRepos;
    renderTrackedRepos();
    const shortName = String(relPath).split("/").pop();
    toast(pinned ? azuT('init.locked_will_be_skipped_on_future_syn', { p1: shortName }, '已鎖定 {p1}（往後同步將略過）') : azuT('init.unlocked', { p1: shortName }, '已解除鎖定 {p1}'));
  } catch (err) {
    toast((err && err.message) || azuT('common.shared.action_failed', '操作失敗'), true);
  }
}

async function acceptRepoBaseline(entry, files = null) {
  if (!entry) return;
  try {
    const payload = { target_dir: entry.target_dir };
    if (Array.isArray(files) && files.length) payload.files = files;
    const data = await _wizFetch("/api/registry/accept-baseline", payload);
    trackedRepos = data.repos || trackedRepos;
    renderTrackedRepos();
    toast(azuT('init.kept_disk_edits_for_and_set_as_basel', { p1: entry.repo_name || azuT('common.shared.repository', '專案') }, '已保留 {p1} 磁碟修改並設為基準'));
  } catch (err) {
    toast((err && err.message) || azuT('common.shared.action_failed', '操作失敗'), true);
  }
}

async function syncOneRepo(entry, extra = null) {
  if (window.azuLoading) window.azuLoading(true, azuT('init.syncing', { p1: entry.repo_name || azuT('common.shared.repository', '專案') }, '正在同步 {p1}'));
  try {
  let data;
  const payload = { target_dir: entry.target_dir };
  if (extra && Array.isArray(extra.discarded) && extra.discarded.length) payload.skip_files = extra.discarded;
  if (extra && extra.overrides && Object.keys(extra.overrides).length) payload.file_overrides = extra.overrides;
  try {
    data = await _wizFetch("/api/registry/sync-one", payload, { checkOk: false });
  } catch (err) {
    data = err.data || { ok: false, error: err.message };
  }
  trackedRepos = data.repos || trackedRepos;
  renderTrackedRepos();
  if (!data.ok) {
    const errMsg = (data.result && data.result.error) || data.error || "Sync failed";
    showSyncBanner("" + entry.repo_name + ": " + errMsg, true);
    toast(errMsg, true);
    return;
  }
  const files = (data.result && data.result.written || []).join(", ");
  const msg = t("sync_done_detail").replace("{name}", entry.repo_name).replace("{files}", files);
  const sub = data.result && data.result.backup_path ? (t("backup_at") + data.result.backup_path) : "";
  showSyncBanner(msg, false, sub);
  toast(t("toast_synced_one") + entry.repo_name);
  if (activeRepoDir && activeRepoDir.toLowerCase() === String(entry.target_dir || "").toLowerCase()) {
    refreshAll(true);
  }
  } finally { if (window.azuLoading) window.azuLoading(false); }
}


async function rollbackOneRepo(entry) {
  let data;
  try {
    data = await _wizFetch("/api/registry/rollback", { target_dir: entry.target_dir }, { checkOk: false });
  } catch (err) {
    data = err.data || { ok: false, error: err.message };
  }
  trackedRepos = data.repos || trackedRepos;
  renderTrackedRepos();
  if (!data.ok) {
    const errMsg = (data.result && data.result.error) || data.error || "Rollback failed";
    showSyncBanner("" + entry.repo_name + ": " + errMsg, true);
    toast(errMsg, true);
    return;
  }
  const files = (data.result && data.result.restored || []).join(", ");
  const msg = t("rollback_done").replace("{name}", entry.repo_name).replace("{files}", files);
  showSyncBanner(msg, false);
  toast(msg);
}

async function deleteTrackedRepo(entry) {
  try {
    const data = await _wizFetch("/api/registry/delete", { target_dir: entry.target_dir });
    trackedRepos = data.repos || [];
    renderTrackedRepos();
    if (window.parent && window.parent !== window) {
      try { window.parent.postMessage({ type: "azu-registry-changed" }, "*"); } catch {}
    }
  } catch (err) {
    toast(err.message || azuT('init.delete_failed', '刪除失敗'), true);
  }
}

$("refreshAllBtn").addEventListener("click", async () => {
  _lastDcPreviewKey = "";
  await fetchRegistry();
  await refreshAll(true);
  toast(t("toast_refreshed"));
});

if ($("fetchAllTagsBtn")) {
  $("fetchAllTagsBtn").addEventListener("click", () => window.azuWithBtnBusy($("fetchAllTagsBtn"), azuT('init.pulling', '拉取中…'), async () => {
    if (window.azuLoading) window.azuLoading(true, azuT('init.fetching_remote_tags', '正在拉取遠端 Tag'));
    try {
      const data = await _wizFetch("/api/hub/git-fetch-all", {}, { checkOk: false });
      if (!data.ok) { toast(data.error || azuT('init.failed_to_fetch_remote_tags', '拉取遠端 Tag 失敗'), true); return; }
      if (window.azuLoadingUpdate) window.azuLoadingUpdate(azuT('init.refreshing_tracked_repositories', '正在更新已追蹤專案狀態'));
      await fetchRegistry();
      toast(azuT('init.remote_tag_sync_complete_succeeded_f', { p1: data.fetched || 0, p2: data.failed || 0 }, '已完成遠端 Tag 同步（成功 {p1}、失敗 {p2}）'), Boolean(data.failed));
    } catch (err) {
      toast(err.message || azuT('init.failed_to_fetch_remote_tags', '拉取遠端 Tag 失敗'), true);
    } finally {
      if (window.azuLoading) window.azuLoading(false);
    }
  }));
}

$("exportBundleBtn").addEventListener("click", async () => {
  try {
    const data = await _wizFetch("/api/export-bundle", undefined, { checkOk: false });
    if (!data.ok) { toast(data.error || azuT('init.export_failed', '匯出失敗'), true); return; }
    window.azuDownloadFile("azu-workflows-backup.json", data.bundle, "application/json");
    toast(azuT('init.settings_backup_exported', '已匯出設定備份檔'));
  } catch (err) {
    toast(err.message || azuT('init.export_failed', '匯出失敗'), true);
  }
});
$("importBundleBtn").addEventListener("click", () => $("importBundleFile").click());
$("importBundleFile").addEventListener("change", async (e) => {
  const file = e.target.files && e.target.files[0];
  if (!file) return;
  let bundle;
  try {
    bundle = JSON.parse(await file.text());
  } catch {
    toast(azuT('init.invalid_backup_json', '無效的備份 JSON'), true);
    e.target.value = "";
    return;
  }
  try {
    const data = await _wizFetch("/api/import-bundle", { bundle }, { checkOk: false });
    if (!data.ok) { toast(data.error || azuT('init.import_failed', '匯入失敗'), true); return; }
    trackedRepos = data.repos || trackedRepos;
    renderTrackedRepos();
    toast(azuT('init.restored_settings_repo_profile_s', { p1: data.restored_projects || 0 }, '已還原設定（{p1} 個專案設定）'));
  } catch (err) {
    toast(err.message || azuT('init.import_failed', '匯入失敗'), true);
  } finally {
    e.target.value = "";
  }
});

async function runSyncAllNow(perRepoOverrides = null) {
  if (window.azuLoading) window.azuLoading(true, azuT('init.batch_syncing_all_tracked_repositori', '正在批次同步所有已追蹤專案'));
  try {
    const payload = perRepoOverrides && Object.keys(perRepoOverrides).length ? { per_repo_overrides: perRepoOverrides } : {};
    const data = await _wizFetch("/api/registry/sync-all", payload);
    trackedRepos = data.repos || trackedRepos;
    renderTrackedRepos();
    const results = data.results || [];
    const okCount = results.filter((r) => r.ok).length;
    const names = results.map((r) => (r.ok ? r.repo_name : r.repo_name + " (ERR)")).join(", ");
    const msg = t("sync_all_detail").replace("{ok}", okCount).replace("{total}", results.length).replace("{names}", names);
    showSyncBanner(msg, okCount !== results.length);
    toast(t("toast_synced_all").replace("{ok}", okCount).replace("{total}", results.length), okCount !== results.length);
  } catch (err) {
    toast(err.message || azuT('common.shared.sync_failed', '同步失敗'), true);
  } finally {
    if (window.azuLoading) window.azuLoading(false);
  }
}

$("syncAllBtn").addEventListener("click", async () => {
  if (window.AzuDiffUI) {
    try {
      const ddata = await _wizFetch("/api/registry/diff-all", {}, { checkOk: false });
      if (ddata.ok && ddata.files) {
        if (!ddata.files.length) {
          toast(azuT('init.all_tracked_projects_are_up_to_date', '所有已追蹤專案皆為最新，無需同步'));
          return;
        }
        window.AzuDiffUI.openDiffModal({
          title: azuT('init.review_sync_changes_for_all_projects', '全部專案同步前後差異預覽'),
          subtitle: azuT('init.file_s_will_be_updated_auto_backed_u', { p1: ddata.files.length }, '共 {p1} 個檔案將更新（更新前會自動備份）'),
          files: ddata.files,
          allowDiscard: true,
          confirmLabel: azuT('init.sync_all_projects', '確認全部同步'),
          onConfirm: async (modalFiles, extra) => {
            const perRepo = {};
            const discSet = new Set((extra && extra.discarded) || []);
            const ovMap = (extra && extra.overrides) || {};
            for (const f of (modalFiles || [])) {
              const tdir = f && f.repo_target_dir;
              const origRel = f && f.orig_rel_path;
              if (!tdir || !origRel) continue;
              if (discSet.has(f.rel_path)) {
                if (!perRepo[tdir]) perRepo[tdir] = { skip_files: [], file_overrides: {} };
                perRepo[tdir].skip_files.push(origRel);
              } else if (Object.prototype.hasOwnProperty.call(ovMap, f.rel_path)) {
                if (!perRepo[tdir]) perRepo[tdir] = { skip_files: [], file_overrides: {} };
                perRepo[tdir].file_overrides[origRel] = ovMap[f.rel_path];
              }
            }
            await runSyncAllNow(perRepo);
          },
        });
        return;
      }
    } catch (e) {}
  }
  await runSyncAllNow();
});


let wfCardManualCollapsed = false;
let dcCardManualCollapsed = false;

$("wfPreviewHead").addEventListener("click", () => {
  const card = $("wfPreviewCard");
  const nextCollapsed = !card.classList.contains("collapsed");
  card.classList.toggle("collapsed", nextCollapsed);
  wfCardManualCollapsed = nextCollapsed;
});
$("dcPreviewHead").addEventListener("click", () => {
  const card = $("dcPreviewCard");
  const nextCollapsed = !card.classList.contains("collapsed");
  card.classList.toggle("collapsed", nextCollapsed);
  dcCardManualCollapsed = nextCollapsed;
});

const _WIZ_DC_CODE_STYLE = "background:rgba(255,255,255,0.08);padding:0 4px;border-radius:3px;font-size:0.9em;";
function renderDcInline(text) {
  return window.azuRenderDiscordInline(text, { codeStyle: _WIZ_DC_CODE_STYLE });
}
function renderDcDesc(desc) {
  return window.azuRenderDiscordMd(desc, {
    codeStyle: _WIZ_DC_CODE_STYLE,
    classes: { h2: "h2", h3: "h3", sub: "sub", bullet: "bl", line: "" },
  });
}

let _dcPreviewSeq = 0;
let _lastDcPreviewKey = "";
async function refreshDiscordEmbedPreview(opts) {
  const hasDiscord = $("wf_discord").checked || ($("wf_log").checked && $("p_chain_discord").checked);
  const dcCard = $("dcPreviewCard");
  if (!hasDiscord) {
    dcCard.classList.add("collapsed");
    return;
  }
  dcCard.classList.toggle("collapsed", dcCardManualCollapsed);
  const tDir = (targetInfo && (targetInfo.path || targetInfo.target_dir)) || ($("targetDir") && $("targetDir").value.trim()) || "";
  const repoNm = (targetInfo && targetInfo.repo_name) || opts.package_name || "project-repo";
  const dcKey = JSON.stringify([
    tDir, repoNm, opts.site_url, opts.banner_url, opts.thumbnail_url, opts.docs_url, opts.changelog_url,
    opts.mention_role_id, opts.author_mode, opts.author_name, opts.author_url, opts.author_icon_url,
    opts.package_name, opts.pypi_package, opts.logs_dir, opts.tag_prefix, opts.init_version,
    opts.init_status, opts.init_description, opts.prerelease, opts.use_prerelease_webhook,
    opts.discord_thread_id, opts.discord_thread_name, opts.discord_silent_tags,
    opts.discord_suppress_notifications, opts.discord_include_assets, opts.bundle_zip_name,
    opts.generate_sha256, opts.workflows,
  ]);
  if (dcKey === _lastDcPreviewKey) return;
  _lastDcPreviewKey = dcKey;
  const seq = ++_dcPreviewSeq;
  const srcPill = $("dcSourcePill");
  try {
    if (srcPill) {
      if (!srcPill.dataset.loaded) srcPill.textContent = azuT('common.shared.loading_preview', '載入預覽中…');
      srcPill.classList.add("is-refreshing");
    }
    const data = await _wizFetch("/api/embed-preview", {
      options: opts,
      target_dir: tDir,
      repo_name: targetInfo.repo_name || opts.package_name || "project-repo",
    });
    if (seq !== _dcPreviewSeq) return;

    // Auto-fill blank Discord author inputs from Embed Studio / repo_overrides layout defaults
    const liveColors = (data.meta && data.meta.status_colors) || null;
    if (liveColors && typeof liveColors === "object" && _silentTagWidget) {
      _silentTagWidget.setColors(liveColors);
    }
    const defs = (data.meta && data.meta.resolved_defaults) || {};
    const autoMap = [
      ["p_author_mode", defs.author_mode],
      ["p_author_name", defs.author_name],
      ["p_author_url", defs.author_url],
      ["p_author_icon_url", defs.author_icon_url],
    ];
    for (const [elId, val] of autoMap) {
      const el = $(elId);
      if (el && !el.value.trim() && val && !el.dataset.userCleared) {
        el.value = val;
      }
    }

    if (srcPill) {
      srcPill.classList.remove("is-refreshing");
      if (data.meta) {
        srcPill.dataset.loaded = "1";
        srcPill.textContent = data.meta.source === "local_log"
          ? azuT('init.synced_from_local_log', { p1: data.meta.tag || "" }, '同步自本機日誌 {p1}')
          : azuT('init.synced_from_embed_studio', { p1: data.meta.tag || azuT('init.sample', '範例') }, '同步自 Embed 樣式 ({p1})');
      }
    }

    const dbEl = $("dcDeliveryBadges");
    if (dbEl) {
      const dm = (data.meta && data.meta.delivery) || {};
      const items = [];
      if (dm.silent) items.push(["warn", azuT('init.silent_flags_4096', '靜音推播 (flags: 4096)')]);
      if (dm.prerelease_channel) items.push(["info", azuT('init.prerelease_channel', '預覽版分流頻道')]);
      else if (dm.prerelease_routing) items.push(["", azuT('init.dual_channel_prerelease', '已啟用預覽版雙頻道')]);
      if (dm.thread_id) items.push(["info", azuT('init.thread', { p1: dm.thread_id }, '討論串 #{p1}')]);
      else if (dm.thread_name) items.push(["info", azuT('init.forum_title', { p1: dm.thread_name }, '論壇標題：{p1}')]);
      if (items.length) {
        dbEl.style.display = "flex";
        dbEl.innerHTML = items.map(([cls, txt]) => `<span class="pill ${cls}">${esc(txt)}</span>`).join("");
        if (window.azuApplyI18n) window.azuApplyI18n(dbEl);
      } else {
        dbEl.style.display = "none";
        dbEl.innerHTML = "";
      }
    }

    window.azuFillDiscordEmbedEls({
      borderEl: $("dcEmbed"),
      mentionEl: $("dcMention"),
      authorEl: $("dcAuthor"),
      titleEl: $("dcTitle"),
      descEl: $("dcDesc"),
      fieldsEl: $("dcFields"),
      thumbEl: $("dcThumb"),
      bannerEl: $("dcBanner"),
      footerEl: $("dcFooter"),
    }, data.payload, {
      colorHex: data.meta.color_hex,
      avatarSize: 18,
      renderInline: renderDcInline,
      renderDesc: renderDcDesc,
      footerSep: " • ",
    });
  } catch (e) {
    _lastDcPreviewKey = "";
    if (seq === _dcPreviewSeq && srcPill) srcPill.textContent = azuT('init.preview_failed_to_load', '預覽載入失敗');
  }
}

applyI18n();
fetchRegistry();
refreshAll(false);



if (window.AzuSaveGuard) {
  window.AzuSaveGuard.bindCtrlS(() => {
    const dir = (document.getElementById("targetDir") && document.getElementById("targetDir").value || "").trim();
    const match = (typeof trackedRepos !== "undefined" ? trackedRepos : []).find(r => r && r.target_dir === dir);
    if (match && typeof previewRepoDiff === "function") { previewRepoDiff(match); return; }
    const btn = document.getElementById("openConfirmBtn");
    if (btn && !btn.disabled) btn.click();
  });
}

  const _FLOW_BOUND_OPT_PANELS = new Set([
    "grp-discord", "grp-pypi", "grp-scaffold", "grp-log", "grp-pages",
    "grp-python-ci", "grp-node-ci", "grp-link-check", "grp-wiki-sync", "grp-dependabot",
  ]);
  function syncOptPanelGlow() {
    document.querySelectorAll('details.opt-panel').forEach((det) => {
      if (det.classList.contains('hidden')) {
        det.classList.remove('has-filled');
        return;
      }
      if (det.id && _FLOW_BOUND_OPT_PANELS.has(det.id)) {
        det.classList.add('has-filled');
        return;
      }
      const fields = det.querySelectorAll('input, textarea, select');
      const active = Array.from(fields).some((el) => {
        if (el.disabled) return false;
        const hiddenParent = el.closest('.hidden');
        if (hiddenParent && hiddenParent !== det) return false;
        if (el.closest('#bundleConfigFields') && !($('p_manage_bundle') && $('p_manage_bundle').checked)) return false;
        if (el.type === 'checkbox' || el.type === 'radio') return el.checked;
        if (el.tagName === 'SELECT') {
          const defOpt = Array.from(el.options).find((o) => o.defaultSelected) || el.options[0];
          return Boolean(defOpt) && el.value !== defOpt.value;
        }
        const cur = String(el.value || '').trim();
        const def = String(el.defaultValue || '').trim();
        return def ? cur !== def : cur.length > 0;
      });
      det.classList.toggle('has-filled', active);
    });
  }
  window.syncOptPanelGlow = syncOptPanelGlow;
  document.addEventListener('input', (e) => {
    if (e.target && e.target.closest && e.target.closest('details.opt-panel')) syncOptPanelGlow();
  });
  document.addEventListener('change', (e) => {
    if (e.target && e.target.closest && e.target.closest('details.opt-panel')) syncOptPanelGlow();
  });
  setTimeout(syncOptPanelGlow, 250);


  window.addEventListener("azu:langchange", (e) => {
    const next = e.detail.lang === "zh-Hant" ? "zh-TW" : e.detail.lang;
    if (next !== currentLang) { currentLang = next; applyI18n(); updateGroupVisibility(); updateWriteButtonState(); renderTrackedRepos(); scheduleRefresh(); }
  });
  if (window.self !== window.top && $("langSelect")) { $("langSelect").style.display = "none"; }


(async () => {
  try {
    const qs = new URLSearchParams(location.search);
    if (qs.get("embedded_tab") === "1") {
    document.body.classList.add("embedded-tab");
    const backBtn = $("embBackBtn");
    if (backBtn) {
      backBtn.style.display = "inline-flex";
      backBtn.addEventListener("click", () => {
        try { window.parent && window.parent !== window && window.parent.postMessage({ type: "azu-vls-switch-tab", tab: "workspace" }, "*"); } catch {}
      });
    }
  }
    const qsTargetDir = qs.get("target_dir") || "";
    if (qs.get("locked_repo") !== "1" && qsTargetDir) {
      const inp = document.getElementById("targetDir");
      if (inp) inp.value = qsTargetDir;
      const parsed = await _wizFetch("/api/read-existing", { target_dir: qsTargetDir }).catch(() => null);
      if (parsed && parsed.found && typeof loadRepoFromRegistry === "function") {
        await loadRepoFromRegistry({
          target_dir: qsTargetDir,
          repo_name: qsTargetDir.split(/[\\/]/).pop(),
          options: parsed.options || {},
        }, { preloadedParsed: parsed });
      } else if (typeof refreshAll === "function") {
        await refreshAll(true);
      }
    }
    if (qs.get("locked_repo") === "1") {
      const qTarget = qs.get("target") || "";
      const ctx = await _wizFetch("/api/wizard-context" + (qTarget ? ("?target=" + encodeURIComponent(qTarget)) : "")).catch(() => null);
      if (ctx) {
        if (ctx.locked_target_dir) {
          const dir = ctx.locked_target_dir;
          const inp = document.getElementById("targetDir");
          if (inp) inp.value = dir;
          const parsed = await _wizFetch("/api/read-existing", { target_dir: dir }).catch(() => null);
          if (parsed && parsed.found && typeof loadRepoFromRegistry === "function") {
            await loadRepoFromRegistry({
              target_dir: dir,
              repo_name: ctx.repo_name || dir.split(/[\\/]/).pop(),
              options: parsed.options || {},
            }, { preloadedParsed: parsed });
          } else {
            if (parsed && typeof applyDetectedReleaseConfig === "function") applyDetectedReleaseConfig(parsed, {});
            if (typeof refreshAll === "function") await refreshAll(true);
            showMissingWorkflowModal(ctx.repo_name || dir.split(/[\\/]/).pop());
          }
        }
      }
    }
  } catch {}
})();

function showMissingWorkflowModal(repoName) {
  let dlg = document.getElementById("azu-no-wf-modal");
  if (!dlg) {
    dlg = document.createElement("dialog");
    dlg.id = "azu-no-wf-modal";
    dlg.style.cssText = "border:1px solid var(--border);border-radius:12px;background:var(--card);color:var(--text);padding:18px 20px;max-width:440px;width:92%;box-shadow:0 20px 50px rgba(0,0,0,.55);";
    dlg.innerHTML =
      '<h3 style="margin:0 0 8px;font-size:15px;">' + azuT('init.no_workflow_configuration_detected', '尚未偵測到專案 Workflow 設定') + '</h3>' +
      '<p style="margin:0 0 14px;font-size:13px;color:var(--muted);line-height:1.55;">' + azuT('common.shared.current_project', '目前專案') + ' <strong id="azu-no-wf-name"></strong> ' + azuT('init.has_no_azustock_github_actions_workf', '尚未建立 AZUSTOCK GitHub Actions Workflow，要從哪種範本快速開始？') + '</p>' +
      '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px;">' +
        '<button type="button" class="primary small" data-init-preset="pages">' + azuT('init.static_site_pages_discord', '靜態網站 (Pages + Discord)') + '</button>' +
        '<button type="button" class="primary small" data-init-preset="pypi">' + azuT('init.python_package_pypi_release', 'Python 套件 (PyPI + Release)') + '</button>' +
        '<button type="button" class="small" data-init-preset="general">' + azuT('init.general_repo_log_discord', '一般專案 (Log + Discord)') + '</button>' +
      '</div>' +
      '<div style="display:flex;justify-content:flex-end;"><button type="button" class="small" id="azu-no-wf-close">' + azuT('init.configure_manually_later', '稍後自行勾選') + '</button></div>';
    document.body.appendChild(dlg);
    dlg.querySelectorAll("[data-init-preset]").forEach((b) => {
      b.onclick = () => {
        const targetBtn = document.querySelector(`[data-preset="${b.dataset.initPreset}"]`);
        if (targetBtn) targetBtn.click();
        dlg.close();
      };
    });
    dlg.querySelector("#azu-no-wf-close").onclick = () => dlg.close();
  }
  const nm = dlg.querySelector("#azu-no-wf-name");
  if (nm) nm.textContent = repoName || "";
  if (typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
}


(() => {
  const mainEl = document.querySelector("main");
  const pvEl = document.getElementById("wiz-pv-col");
  const spEl = document.getElementById("wiz-splitter");
  if (!mainEl || !pvEl) return;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "wizTogglePvBtn";
  const isEmb = document.body.classList.contains("embedded-tab");
  btn.className = "small";
  btn.title = azuT('init.collapse_or_expand_right_preview', '收合或展開右側預覽區');
  if (window.azuBindCollapse) {
    window.azuBindCollapse({
      target: mainEl,
      className: "pv-collapsed",
      storageKey: "azu_wiz_pv_collapsed",
      toggleBtn: btn,
      labelOpen: azuT('common.shared.hide_preview', '收合預覽'),
      labelClosed: azuT('init.show_preview', '展開預覽'),
    });
  }
  const embActRow = isEmb && document.getElementById("embRepoActions");
  const hdrRow = !isEmb && document.querySelector("header .row");
  const shutBtn = document.getElementById("shutdownBtn");
  if (embActRow) {
    const sep = document.createElement("span");
    sep.id = "embBarSep";
    sep.className = "wiz-emb-bar-sep";
    sep.style.display = "none";
    sep.setAttribute("aria-hidden", "true");
    embActRow.appendChild(sep);
    embActRow.appendChild(btn);
  } else if (hdrRow && shutBtn && shutBtn.parentNode === hdrRow) {
    hdrRow.insertBefore(btn, shutBtn);
  } else if (hdrRow) {
    hdrRow.appendChild(btn);
  }
  if (window.azuBindDropdownMenu) {
    window.azuBindDropdownMenu(document.getElementById("trackedMoreWrap"), document.getElementById("trackedMoreBtn"));
  }
  const _pruneBtn = document.getElementById("pruneMissingBtn");
  if (_pruneBtn) {
    _pruneBtn.addEventListener("click", async () => {
      try {
        const res = await _wizFetch("/api/registry/prune-missing", {});
        const removed = Number(res && res.removed_count || 0);
        if (Array.isArray(res && res.repos)) {
          trackedRepos = res.repos;
          renderTrackedRepos();
          if (window.parent && window.parent !== window) {
            try { window.parent.postMessage({ type: "azu-registry-changed" }, "*"); } catch {}
          }
        }
        _lastDcPreviewKey = "";
        await refreshAll(true);
        const msg = removed > 0
          ? azuT('init.pruned_missing_repository_ies', { p1: removed }, '已清理 {p1} 個失效專案')
          : azuT('init.no_missing_tracked_projects', '目前沒有失效的追蹤專案');
        showSyncBanner(msg, false);
        toast(msg);
      } catch (err) {
        toast(err.message || azuT('init.prune_failed', '清理失敗'), true);
      }
    });
  }
  const _codeExpBtn = document.getElementById("codeExpandBtn");
  const _codePreEl = document.getElementById("codePreview");
  if (_codeExpBtn && _codePreEl) {
    let _codeExp = false;
    const _syncCodeExp = () => {
      _codePreEl.classList.toggle("azu-expanded", _codeExp);
      if (window.azuSyncTaToggleBtn) window.azuSyncTaToggleBtn(_codeExpBtn, _codeExp);
    };
    _codeExpBtn.addEventListener("click", () => {
      const card = document.getElementById("wfPreviewCard");
      if (card && card.classList.contains("collapsed")) {
        card.classList.remove("collapsed");
        wfCardManualCollapsed = false;
      }
      _codeExp = !_codeExp;
      _syncCodeExp();
    });
    _syncCodeExp();
    window.addEventListener("azu:langchange", _syncCodeExp);
  }
  if (window.azuBindExpandToggle) {
    window.azuBindExpandToggle({
      btn: "trackedExpandBtn", target: "trackedList",
      ensureOpen: () => {
        const tc = document.getElementById("trackedCard");
        const tb = document.getElementById("toggleTrackedBtn");
        if (tc && tc.classList.contains("collapsed")) {
          if (tb) tb.click(); else tc.classList.remove("collapsed");
          return true;
        }
        return false;
      },
    });
  }
  if (window.azuBindSplitter && spEl) {
    window.azuBindSplitter({
      handle: spEl, target: mainEl, measureEl: pvEl,
      cssVar: "--wiz-pv-w", side: "right", min: 300, max: 1100,
      defaultValue: "minmax(380px, 48%)", storageKey: "azu_wiz_pv_w",
    });
  }
})();

(() => {
  let sharedLayout = { author_mode: "actor", author_name: "", author_url: "", author_icon_url: "" };
  const getRepoOwner = () => {
    const slug = (typeof targetInfo === "object" && targetInfo && targetInfo.github_slug) ? targetInfo.github_slug : "";
    if (slug && slug.includes("/")) return slug.split("/")[0];
    return "owner";
  };
  const syncAuthorPlaceholders = () => {
    const modeSel = $("p_author_mode");
    const defOpt = modeSel ? modeSel.querySelector('option[value=""]') : null;
    const nameEl = $("p_author_name");
    const urlEl = $("p_author_url");
    const iconEl = $("p_author_icon_url");
    if (!modeSel || !nameEl || !urlEl || !iconEl) return;
    const defMode = (sharedLayout.author_mode || "actor").trim() || "actor";
    if (defOpt) {
      const defLabel = azuT('init.follow_shared_default_current', { p1: defMode }, '跟隨共用預設（目前：{p1}）');
      if (window.azuSetText) window.azuSetText(defOpt, defLabel);
      else defOpt.textContent = defLabel;
    }
    const effMode = (modeSel.value || defMode).toLowerCase();
    const owner = getRepoOwner();
    const defName = (sharedLayout.author_name || "").trim();
    const defUrl = (sharedLayout.author_url || "").trim();
    const defIcon = (sharedLayout.author_icon_url || "").trim();
    let phName = "", phUrl = "", phIcon = "";
    if (effMode === "owner") {
      phName = azuT('init.auto', { p1: owner }, '自動：{p1}');
      phUrl = azuT('init.auto_https_github_com', { p1: owner }, '自動：https://github.com/{p1}');
      phIcon = azuT('init.auto_https_github_com_png', { p1: owner }, '自動：https://github.com/{p1}.png');
    } else if (effMode === "custom") {
      phName = defName ? azuT('init.shared_default', { p1: defName }, '共用預設：{p1}') : azuT('init.optional_e_g_org_or_custom_name', '選填，例如組織或自訂名稱');
      phUrl = defUrl ? azuT('init.shared_default', { p1: defUrl }, '共用預設：{p1}') : `EX: https://github.com/${owner}`;
      phIcon = defIcon ? azuT('init.shared_default', { p1: defIcon }, '共用預設：{p1}') : azuT('common.shared.leave_blank_to_auto_use_github_a', '留空自動取 GitHub 頭像');
    } else if (effMode === "release") {
      phName = azuT('init.auto_github_release_author', '自動：GitHub Release 原作者');
      phUrl = azuT('init.auto_release_author_url', '自動：Release 作者連結');
      phIcon = azuT('init.auto_release_author_avatar', '自動：Release 作者頭像');
    } else {
      phName = azuT('init.auto_triggering_pusher_github_actor', { p1: owner }, '自動：觸發推送者 (github.actor，Bot 時退回 {p1})');
      phUrl = azuT('init.auto_actor_url', '自動：https://github.com/<actor>');
      phIcon = azuT('init.auto_actor_icon', '自動：https://github.com/<actor>.png');
    }
    nameEl.placeholder = phName;
    urlEl.placeholder = phUrl;
    iconEl.placeholder = phIcon;
    if (window.azuApplyI18n) {
      window.azuApplyI18n(nameEl.parentElement);
      window.azuApplyI18n(urlEl.parentElement);
      window.azuApplyI18n(iconEl.parentElement);
    }
  };
  const loadSharedAuthorDefaults = () => {
    _wizFetch("/api/config", undefined, { cache: "no-store" })
      .then((d) => {
        if (d && d.config && d.config.layout) {
          sharedLayout = d.config.layout;
          syncAuthorPlaceholders();
        }
      })
      .catch(() => {});
  };
  const modeSel = $("p_author_mode");
  if (modeSel) modeSel.addEventListener("change", syncAuthorPlaceholders);
  window.addEventListener("azu:langchange", syncAuthorPlaceholders);
  loadSharedAuthorDefaults();
  syncAuthorPlaceholders();
})();

(() => {
  const MAX_WIZ_HISTORY = 50;
  let wizUndo = [];
  let wizRedo = [];
  let wizLastSnap = "";
  let wizHistTimer = null;
  let wizRestoring = false;

  const snapOpts = () => JSON.stringify(getOptions());
  const syncUndoBtns = () => {
    ["wizUndoBtn", "embUndoBtn"].forEach((id) => { const el = $(id); if (el) el.disabled = wizUndo.length === 0; });
    ["wizRedoBtn", "embRedoBtn"].forEach((id) => { const el = $(id); if (el) el.disabled = wizRedo.length === 0; });
  };
  const resetWizHistory = () => {
    if (wizHistTimer) { clearTimeout(wizHistTimer); wizHistTimer = null; }
    wizUndo = [];
    wizRedo = [];
    wizLastSnap = snapOpts();
    syncUndoBtns();
  };
  const commitWizHistory = () => {
    if (wizRestoring) return;
    const cur = snapOpts();
    if (!wizLastSnap) { wizLastSnap = cur; return; }
    if (cur === wizLastSnap) return;
    wizUndo.push(wizLastSnap);
    if (wizUndo.length > MAX_WIZ_HISTORY) wizUndo.shift();
    wizRedo = [];
    wizLastSnap = cur;
    syncUndoBtns();
  };
  const scheduleWizHistory = () => {
    if (wizRestoring) return;
    if (wizHistTimer) clearTimeout(wizHistTimer);
    wizHistTimer = setTimeout(commitWizHistory, 260);
  };
  const restoreSnap = (snapStr) => {
    wizRestoring = true;
    try {
      applyOptionsToDom(JSON.parse(snapStr), { includeScaffold: true });
      wizLastSnap = snapStr;
      refreshAll(false);
    } finally {
      wizRestoring = false;
      syncUndoBtns();
    }
  };
  const doUndo = () => {
    commitWizHistory();
    if (!wizUndo.length) return;
    const prev = wizUndo.pop();
    wizRedo.push(wizLastSnap);
    restoreSnap(prev);
  };
  const doRedo = () => {
    if (!wizRedo.length) return;
    const next = wizRedo.pop();
    wizUndo.push(wizLastSnap);
    restoreSnap(next);
  };
  window._wizResetHistory = resetWizHistory;
  ["wizUndoBtn", "embUndoBtn"].forEach((id) => { const el = $(id); if (el) el.addEventListener("click", doUndo); });
  ["wizRedoBtn", "embRedoBtn"].forEach((id) => { const el = $(id); if (el) el.addEventListener("click", doRedo); });
  document.addEventListener("input", (e) => {
    if (e.target && e.target.closest("main")) scheduleWizHistory();
  });
  document.addEventListener("change", (e) => {
    if (e.target && e.target.closest("main")) commitWizHistory();
  });
  if (window.azuBindUndoRedoKeys) {
    window.azuBindUndoRedoKeys({ undo: doUndo, redo: doRedo });
  }
  setTimeout(resetWizHistory, 120);
})();


(() => {
  const tc = $('trackedCard');
  const tBtn = $('toggleTrackedBtn');
  if (tc && tBtn) {
    const apply = (col) => {
      tc.classList.toggle('collapsed', col);
      tBtn.textContent = col ? '▸' : '▾';
      tBtn.setAttribute('aria-expanded', col ? 'false' : 'true');
    };
    try { apply(localStorage.getItem('azu_wiz_tracked_collapsed') === '1'); } catch {}
    tBtn.addEventListener('click', () => {
      const next = !tc.classList.contains('collapsed');
      apply(next);
      try { localStorage.setItem('azu_wiz_tracked_collapsed', next ? '1' : '0'); } catch {}
    });
  }
  const exBtn = $('wizExpandAllBtn');
  const coBtn = $('wizCollapseAllBtn');
  if (exBtn) exBtn.addEventListener('click', () => {
    document.querySelectorAll('details.opt-panel:not(.hidden)').forEach((d) => { d.open = true; });
  });
  if (coBtn) coBtn.addEventListener('click', () => {
    document.querySelectorAll('details.opt-panel:not(.hidden)').forEach((d) => { d.open = false; });
  });
})();

// --- GH Health, Pre-Commit Hook, Option Search & Hub Repo Sync ---
async function refreshPreCommitStatus() {
  const dir = ($("targetDir") && $("targetDir").value || "").trim();
  const pill = $("preCommitStatus");
  if (!pill) return;
  if (!dir) { pill.className = "pill"; pill.textContent = azuT('init.select_a_project_first', '請先選擇專案'); return; }
  try {
    const res = await _wizFetch("/api/pre-commit", { target_dir: dir, action: "status" });
    if (!res.ok || !res.is_git) {
      pill.className = "pill warn";
      pill.textContent = azuT('init.not_a_git_repository', '非 Git 儲存庫');
    } else if (res.installed && res.managed) {
      pill.className = "pill ok";
      pill.textContent = azuT('init.installed_azuworkflows', '已安裝 (AzuWorkflows)');
    } else if (res.installed) {
      pill.className = "pill warn";
      pill.textContent = azuT('init.custom_hook_present', '已存在自訂 Hook');
    } else {
      pill.className = "pill";
      pill.textContent = azuT('init.not_installed', '未安裝');
    }
  } catch {
    pill.className = "pill";
    pill.textContent = azuT('init.checks_failed', '檢查失敗');
  }
}

async function runPreCommitAction(action) {
  const dir = ($("targetDir") && $("targetDir").value || "").trim();
  if (!dir) { toast(azuT('init.please_select_a_target_repository_fo', '請先選擇目標專案資料夾'), true); return; }
  try {
    const res = await _wizFetch("/api/pre-commit", { target_dir: dir, action });
    if (!res.ok) throw new Error(res.error || azuT('common.shared.action_failed', '操作失敗'));
    await refreshPreCommitStatus();
    toast(action === "uninstall" ? azuT('init.removed_pre_commit_hook', '已移除 pre-commit Hook') : azuT('init.installed_updated_pre_commit_hook', '已安裝 / 更新 pre-commit Hook'), false);
  } catch (err) {
    toast(err.message || String(err), true);
  }
}

const _SECRET_GUIDES = {
  DISCORD_WEBHOOK: {
    optional: false,
    hint: "Discord channel webhook URL for release or deploy notifications.",
    steps: [
      "Open the target Discord channel: Edit Channel (gear) -> Integrations -> Webhooks.",
      "Click New Webhook, choose a name/channel, and click Copy Webhook URL.",
      "Paste the URL below (starts with https://discord.com/api/webhooks/) and click Apply Secrets.",
    ],
    formatRe: /^https:\/\/(?:(?:canary|ptb)\.)?discord(?:app)?\.com\/api\/webhooks\/\d+\//i,
    formatWarn: "Expected a Discord Webhook URL starting with https://discord.com/api/webhooks/...",
  },
  PRERELEASE_DISCORD_WEBHOOK: {
    optional: true,
    hint: "Optional Discord webhook URL for pre-release announcements.",
    steps: [
      "Open the Discord channel for pre-releases: Edit Channel (gear) -> Integrations -> Webhooks.",
      "Create or select a webhook and click Copy Webhook URL.",
      "Paste the URL below, or leave blank to skip (uncheck pre-release routing on the left if unused).",
    ],
    formatRe: /^https:\/\/(?:(?:canary|ptb)\.)?discord(?:app)?\.com\/api\/webhooks\/\d+\//i,
    formatWarn: "Expected a Discord Webhook URL starting with https://discord.com/api/webhooks/...",
  },
  ALERT_DISCORD_WEBHOOK: {
    optional: true,
    hint: "Optional Discord webhook URL for CI or Pages failure alerts.",
    steps: [
      "Open the Discord channel for alerts: Edit Channel (gear) -> Integrations -> Webhooks.",
      "Click New Webhook and click Copy Webhook URL.",
      "Paste the URL below, or leave blank to skip (uncheck failure alerts on the left if unused).",
    ],
    formatRe: /^https:\/\/(?:(?:canary|ptb)\.)?discord(?:app)?\.com\/api\/webhooks\/\d+\//i,
    formatWarn: "Expected a Discord Webhook URL starting with https://discord.com/api/webhooks/...",
  },
  MAIN_PAGE_DISPATCH_TOKEN: {
    optional: false,
    hint: "GitHub PAT (contents: write) to trigger cross-repo dispatch sync.",
    steps: [
      "Open GitHub Fine-grained Personal Access Tokens using the button below.",
      "Select the target repository and grant Repository permissions -> Contents: Read and write.",
      "Generate the token, copy the github_pat_... value, and paste it below.",
    ],
    linkUrl: "https://github.com/settings/personal-access-tokens/new",
    linkLabel: "Create GitHub Token",
    formatRe: /^(?:github_pat_|ghp_)[A-Za-z0-9_]{16,}$/,
    formatWarn: "Expected a GitHub token starting with github_pat_ or ghp_.",
  },
  GH_SYNC_TOKEN: {
    optional: true,
    hint: "Optional read-only GitHub PAT passed to Pages build_command.",
    steps: [
      "Open GitHub Fine-grained Personal Access Tokens using the button below.",
      "Select the repositories to read and grant Contents: Read-only (and Metadata: Read-only).",
      "Generate and paste the token below, or leave blank if your build does not read private repos.",
    ],
    linkUrl: "https://github.com/settings/personal-access-tokens/new",
    linkLabel: "Create GitHub Token",
    formatRe: /^(?:github_pat_|ghp_)[A-Za-z0-9_]{16,}$/,
    formatWarn: "Expected a GitHub token starting with github_pat_ or ghp_.",
  },
  PYPI_API_TOKEN: {
    optional: true,
    hint: "PyPI API token if not using Trusted Publishing (OIDC).",
    steps: [
      "Open PyPI Account Settings -> API tokens using the button below.",
      "Click Add API token, set scope, and copy the generated pypi-... token.",
      "Paste it below, or leave blank if you use PyPI Trusted Publishing (OIDC).",
    ],
    linkUrl: "https://pypi.org/manage/account/token/",
    linkLabel: "Open PyPI Tokens",
    formatRe: /^pypi-[A-Za-z0-9_-]{16,}$/,
    formatWarn: "Expected a PyPI token starting with pypi-.",
  },
};

function openMissingSecretsModal(missSec, targetDir, secretsUrl) {
  const tr = (s) => (typeof window.azuTranslateText === "function" ? window.azuTranslateText(s) : s);
  const old = document.getElementById("wizMissingSecretsModal");
  if (old) old.remove();
  const bd = document.createElement("div");
  bd.id = "wizMissingSecretsModal";
  bd.className = "azu-modal-backdrop open";
  const autoOpenGuide = missSec.length === 1;
  const rowsHtml = missSec.map((name, i) => {
    const g = _SECRET_GUIDES[name] || null;
    const isOpt = g ? !!g.optional : false;
    const hint = g ? tr(g.hint) : tr("GitHub Actions repository secret.");
    const reqTag = isOpt
      ? `<span class="pill" style="font-size:10.5px;opacity:.85;">${esc(tr("Optional"))}</span>`
      : `<span class="pill warn" style="font-size:10.5px;">${esc(tr("Required"))}</span>`;
    const stepsHtml = g && g.steps && g.steps.length
      ? `<details${autoOpenGuide ? " open" : ""} style="background:rgba(2,6,23,.38);border:1px solid rgba(148,163,184,.18);border-radius:8px;padding:8px 12px;">
          <summary style="cursor:pointer;font-size:11.5px;font-weight:600;color:var(--accent,#38bdf8);user-select:none;">${esc(tr("How to get this value"))}</summary>
          <ol style="margin:8px 0 2px 18px;padding:0;font-size:11.5px;line-height:1.6;color:var(--muted);display:flex;flex-direction:column;gap:3px;">
            ${g.steps.map((st) => `<li>${esc(tr(st))}</li>`).join("")}
          </ol>
          ${g.linkUrl ? `<div style="margin-top:8px;"><a href="${esc(g.linkUrl)}" target="_blank" rel="noopener" class="btn small" style="text-decoration:none;font-size:11px;padding:3px 10px;">${esc(tr(g.linkLabel || "Open Setup Page"))} ↗</a></div>` : ""}
        </details>`
      : "";
    return `
      <div data-sec-row="${i}" style="border:1px solid var(--border);border-radius:10px;padding:14px 16px;background:rgba(15,23,42,.55);display:flex;flex-direction:column;gap:8px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <div style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <code style="font-size:13px;font-weight:700;color:var(--text);">${esc(name)}</code>
            ${reqTag}
          </div>
          <span data-sec-badge="${i}" class="pill" style="font-size:11px;">${esc(tr("Pending"))}</span>
        </div>
        <div style="font-size:12px;color:var(--muted);line-height:1.5;">${esc(hint)}</div>
        ${stepsHtml}
        <div style="display:flex;align-items:center;gap:8px;margin-top:2px;">
          <input type="password" data-sec-input="${i}" data-sec-name="${esc(name)}" autocomplete="new-password" placeholder="${esc(tr(isOpt ? "Paste secret value (leave blank to skip)" : "Paste secret value"))}" style="flex:1;min-width:0;padding:8px 12px;border-radius:8px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-family:monospace;font-size:12px;" />
          <button type="button" data-sec-eye="${i}" class="btn small" style="padding:7px 11px;font-size:11.5px;">${esc(tr("Show"))}</button>
        </div>
        <div data-sec-warn="${i}" style="display:none;font-size:11.5px;color:var(--warn);"></div>
        <div data-sec-err="${i}" style="display:none;font-size:11.5px;color:var(--err);"></div>
      </div>`;
  }).join("");
  const extLink = secretsUrl
    ? `<a href="${esc(secretsUrl)}" target="_blank" rel="noopener" class="btn small" style="text-decoration:none;">${esc(tr("Open GitHub Secrets"))} ↗</a>`
    : "";
  bd.innerHTML = `
    <div class="azu-modal" role="dialog" aria-modal="true" style="width:min(680px,96vw);max-height:88vh;display:flex;flex-direction:column;overflow:hidden;padding:0;">
      <div style="padding:16px 22px;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:12px;">
        <div style="font-size:15px;font-weight:700;">${esc(tr("Set Missing Secrets"))} (${missSec.length})</div>
        <button type="button" id="wizSecCloseX" class="azu-btn small" aria-label="Close" title="Close"><span data-svg="x"></span></button>
      </div>
      <div style="padding:16px 22px;flex:1;min-height:0;overflow-y:auto;scrollbar-gutter:stable;display:flex;flex-direction:column;gap:12px;">
        <div style="font-size:12px;color:var(--muted);line-height:1.55;">${esc(tr("Values are written directly via gh CLI stdin and are never stored in browser storage or logs. Leave optional items blank to skip."))}</div>
        <div id="wizSecProgWrap" style="display:none;flex-direction:column;gap:6px;">
          <div style="display:flex;justify-content:space-between;font-size:11.5px;color:var(--muted);">
            <span id="wizSecProgText">${esc(tr("Applying secrets..."))}</span>
            <span id="wizSecProgPct">0%</span>
          </div>
          <div style="height:6px;border-radius:999px;background:rgba(148,163,184,.2);overflow:hidden;">
            <div id="wizSecProgBar" style="height:100%;width:0%;background:var(--accent,#38bdf8);transition:width .2s ease;"></div>
          </div>
        </div>
        ${rowsHtml}
      </div>
      <div style="padding:14px 22px;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div>${extLink}</div>
        <div style="display:flex;gap:8px;">
          <button type="button" id="wizSecCancelBtn" class="btn small">${esc(tr("Cancel"))}</button>
          <button type="button" id="wizSecApplyBtn" class="btn small primary">${esc(tr("Apply Secrets"))}</button>
        </div>
      </div>
    </div>`;
  document.body.appendChild(bd);
  let busy = false;
  const clearAll = () => {
    bd.querySelectorAll("[data-sec-input]").forEach((inp) => { inp.value = ""; });
  };
  const onKeyDown = (e) => { if (e.key === "Escape") close(); };
  const close = () => {
    if (busy) return;
    document.removeEventListener("keydown", onKeyDown);
    clearAll();
    bd.remove();
  };
  document.addEventListener("keydown", onKeyDown);
  const dlgEl = bd.querySelector(".azu-modal");
  if (dlgEl && typeof window.azuPersistModalSize === "function") {
    window.azuPersistModalSize(dlgEl, "wiz-missing-secrets-modal");
  }
  bd.querySelector("#wizSecCloseX").onclick = close;
  bd.querySelector("#wizSecCancelBtn").onclick = close;
  bd.addEventListener("click", (e) => { if (e.target === bd) close(); });
  bd.querySelectorAll("[data-sec-input]").forEach((inp) => {
    inp.addEventListener("input", () => {
      const idx = inp.getAttribute("data-sec-input");
      const name = inp.getAttribute("data-sec-name") || "";
      const warnEl = bd.querySelector(`[data-sec-warn="${idx}"]`);
      if (!warnEl) return;
      const g = _SECRET_GUIDES[name];
      const v = inp.value.trim();
      if (v && g && g.formatRe && !g.formatRe.test(v)) {
        warnEl.textContent = tr(g.formatWarn);
        warnEl.style.display = "block";
      } else {
        warnEl.textContent = "";
        warnEl.style.display = "none";
      }
    });
  });
  bd.querySelectorAll("[data-sec-eye]").forEach((btn) => {
    btn.onclick = () => {
      const idx = btn.getAttribute("data-sec-eye");
      const inp = bd.querySelector(`[data-sec-input="${idx}"]`);
      if (!inp) return;
      const show = inp.type === "password";
      inp.type = show ? "text" : "password";
      btn.textContent = show ? tr("Hide") : tr("Show");
    };
  });
  bd.querySelector("#wizSecApplyBtn").onclick = async () => {
    if (busy) return;
    const inputs = Array.from(bd.querySelectorAll("[data-sec-input]"));
    const filled = inputs.filter((inp) => inp.value.trim().length > 0);
    if (!filled.length) {
      toast(tr("Enter at least one secret value to apply."), true);
      return;
    }
    busy = true;
    const applyBtn = bd.querySelector("#wizSecApplyBtn");
    const cancelBtn = bd.querySelector("#wizSecCancelBtn");
    const closeX = bd.querySelector("#wizSecCloseX");
    const progWrap = bd.querySelector("#wizSecProgWrap");
    const progBar = bd.querySelector("#wizSecProgBar");
    const progPct = bd.querySelector("#wizSecProgPct");
    const progText = bd.querySelector("#wizSecProgText");
    applyBtn.disabled = true;
    cancelBtn.disabled = true;
    closeX.disabled = true;
    inputs.forEach((inp) => { inp.disabled = true; });
    progWrap.style.display = "flex";
    let okCount = 0;
    let failCount = 0;
    const total = inputs.length;
    for (let i = 0; i < total; i++) {
      const inp = inputs[i];
      const name = inp.getAttribute("data-sec-name") || "";
      const val = inp.value.trim();
      const badge = bd.querySelector(`[data-sec-badge="${i}"]`);
      const errEl = bd.querySelector(`[data-sec-err="${i}"]`);
      if (errEl) { errEl.style.display = "none"; errEl.textContent = ""; }
      if (!val) {
        if (badge) { badge.className = "pill"; badge.textContent = tr("Skipped"); }
      } else {
        if (badge) { badge.className = "pill info"; badge.textContent = tr("Setting..."); }
        progText.textContent = `${tr("Setting...")} ${name} (${i + 1}/${total})`;
        try {
          const r = await _wizFetch("/api/gh-secret-set", { target_dir: targetDir, name, value: val });
          if (r && r.ok) {
            okCount += 1;
            inp.value = "";
            if (badge) { badge.className = "pill ok"; badge.textContent = tr("Saved"); }
          } else {
            failCount += 1;
            if (badge) { badge.className = "pill warn"; badge.textContent = tr("Failed"); }
            if (errEl) { errEl.textContent = (r && r.error) || tr("Failed"); errEl.style.display = "block"; }
          }
        } catch (err) {
          failCount += 1;
          if (badge) { badge.className = "pill warn"; badge.textContent = tr("Failed"); }
          if (errEl) { errEl.textContent = (err && err.message) || String(err); errEl.style.display = "block"; }
        }
      }
      const pct = Math.round(((i + 1) / total) * 100);
      progBar.style.width = `${pct}%`;
      progPct.textContent = `${pct}%`;
    }
    busy = false;
    cancelBtn.disabled = false;
    closeX.disabled = false;
    inputs.forEach((inp) => { inp.disabled = false; });
    applyBtn.disabled = false;
    progText.textContent = failCount ? tr("Finished with errors") : tr("All selected secrets saved");
    if (okCount > 0) {
      await checkGhHealth();
    }
    if (failCount === 0) {
      toast(`${tr("All selected secrets saved")} (${okCount})`);
      setTimeout(() => { if (document.body.contains(bd)) close(); }, 650);
    } else {
      toast(`${tr("Finished with errors")} (${okCount} / ${okCount + failCount})`, true);
    }
  };
}

async function checkGhHealth() {
  const dir = ($("targetDir") && $("targetDir").value || "").trim();
  const box = $("ghHealthBox");
  if (!box) return;
  if (!dir) { toast(azuT('init.please_select_a_target_repository_fo', '請先選擇目標專案資料夾'), true); return; }
  box.style.display = "block";
  box.className = "status-box";
  box.textContent = azuT('init.checking_github_secrets_and_actions', '檢查 GitHub Secrets 與 Actions 狀態中...');
  try {
    const res = await _wizFetch("/api/gh-health", { target_dir: dir });
    if ((($("targetDir") && $("targetDir").value) || "").trim() !== dir) return;
    if (!res.ok) throw new Error(res.error || azuT('init.checks_failed', '檢查失敗'));
    const reqSec = res.required_secrets || [];
    const missSec = res.missing_secrets || [];
    const cfgSec = res.configured_secrets || [];
    const runs = res.recent_runs || [];
    const needGhSetup = !res.gh_available || res.gh_authenticated === false;
    const ghGuideBtnHtml = needGhSetup
      ? ` <button type="button" id="wizGhSetupGuideBtn" class="btn small" style="border-color:var(--warn);color:var(--warn);background:rgba(245,158,11,.12);padding:3px 10px;font-size:11.5px;display:inline-flex;align-items:center;gap:5px;"><span data-svg="help"></span><span>${esc(t("gh_setup_guide_btn"))}</span></button>`
      : "";
    const matchedSecCount = Math.max(0, reqSec.length - missSec.length);
    const canSetSecrets = !!(missSec.length && res.gh_available && res.gh_authenticated !== false);
    const setSecBtnHtml = canSetSecrets
      ? ` <button type="button" id="wizSetMissingSecretsBtn" class="btn small primary" style="padding:3px 10px;font-size:11.5px;">${esc(window.azuTranslateText ? window.azuTranslateText("Set Missing Secrets") : "Set Missing Secrets")}</button>`
      : "";
    const secHtml = !res.gh_available
      ? `<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;color:var(--warn);"><span>${esc(azuT('init.gh_cli_missing_secrets', '未偵測到 gh CLI；需要 Secrets：'))} ${reqSec.map(s => `<code>${esc(s)}</code>`).join(" ") || "-"}</span>${ghGuideBtnHtml}</div>`
      : `<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;"><span><strong>Secrets</strong> (${matchedSecCount}/${reqSec.length})` +
        (missSec.length ? ` · <span style="color:var(--err);"><span>${azuT('common.shared.missing', '缺少')}</span>: ${missSec.map(s => `<code>${esc(s)}</code>`).join(", ")}</span>` : ` · <span style="color:var(--ok);">${azuT('init.all_configured', '全數齊備')}</span>`) +
        `</span><span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">${setSecBtnHtml}${ghGuideBtnHtml}</span></div>`;
    const runHtml = res.error ? `<div style="color:var(--muted);margin-top:4px;">${esc(res.error)}</div>` : "";
    const st = typeof getDispatchLinkState === "function" ? getDispatchLinkState() : { repo: "", repos: [], validRepos: [], invalidRepos: [], selfRepos: [], valid: false, isSelf: false, secret: "MAIN_PAGE_DISPATCH_TOKEN", currentSlug: "" };
    const secretsUrl = st.currentSlug ? `https://github.com/${encodeURI(st.currentSlug)}/settings/secrets/actions` : "";
    const openSecLink = secretsUrl
      ? ` <a class="pill info" href="${esc(secretsUrl)}" target="_blank" rel="noopener" style="text-decoration:none;font-size:11px;">${esc(t("btn_open_gh_secrets"))}</a>`
      : "";
    let dispatchHtml = "";
    const dispLabel = st.validRepos && st.validRepos.length > 1
      ? azuT('init.repo_s', { p1: st.validRepos.length, p2: st.validRepos.join(", ") }, '{p1} 個倉庫 ({p2})')
      : (st.validRepos && st.validRepos[0]) || st.repo;
    const tokPill = $("dispatchTokenStatusPill");
    if (tokPill) {
      if (st.validRepos && st.validRepos.length && res.gh_available) {
        const hasTok = cfgSec.includes(st.secret);
        tokPill.className = "pill " + (hasTok ? "ok" : "warn");
        tokPill.textContent = hasTok ? azuT('common.status.set', '已設定') : azuT('common.shared.not_set', '尚未設定');
      } else {
        tokPill.className = "pill hidden";
        tokPill.textContent = "";
      }
    }
    if (st.validRepos && st.validRepos.length && res.gh_available) {
      const hasDispSec = cfgSec.includes(st.secret);
      dispatchHtml = hasDispSec
        ? `<div style="margin-top:4px;"><span class="pill ok" style="font-size:11px;">${esc(t("dispatch_ready").replace("{repo}", dispLabel))}</span></div>`
        : `<div style="margin-top:4px;display:flex;align-items:center;flex-wrap:wrap;gap:6px;"><span class="pill warn" style="font-size:11px;">${esc(t("dispatch_missing_secret").replace("{secret}", st.secret).replace("{repo}", dispLabel))}</span>${openSecLink}</div>`;
    } else if (st.repo && st.isSelf) {
      dispatchHtml = `<div style="margin-top:4px;"><span class="pill warn" style="font-size:11px;">${esc(t("dispatch_self_warn"))}</span></div>`;
    }
    const secRowHtml = (missSec.length && secretsUrl)
      ? secHtml.replace("</span></div>", `${openSecLink}</span></div>`)
      : secHtml;
    box.className = "status-box " + ((missSec.length || needGhSetup) ? "warn" : "ok");
    box.innerHTML = secRowHtml + dispatchHtml + runHtml;
    if (typeof window.azuHydrateSvgs === "function") window.azuHydrateSvgs(box);
    const setSecBtn = $("wizSetMissingSecretsBtn");
    if (setSecBtn) {
      setSecBtn.onclick = () => openMissingSecretsModal(missSec, dir, secretsUrl);
    }
    const guideBtn = $("wizGhSetupGuideBtn");
    if (guideBtn && typeof window.azuOpenGhSetupModal === "function") {
      guideBtn.onclick = () => window.azuOpenGhSetupModal({
        statusUrl: "/api/gh-status",
        logoutUrl: "/api/gh-logout",
        jobStartUrl: "/api/gh-job-start",
        jobPollUrl: "/api/gh-job-poll",
        targetDir: () => ($("targetDir") && $("targetDir").value || "").trim(),
        initialStatus: {
          gh_available: !!res.gh_available,
          authenticated: !!res.gh_authenticated,
          install_cmd: res.install_cmd || "",
          can_auto_install: !!res.can_auto_install,
          login_cmd: res.login_cmd || "",
        },
        onDone: async (latest) => {
          await checkGhHealth();
          if (window.parent && window.parent !== window) {
            try { window.parent.postMessage({ type: "azu-gh-user-changed", user: (latest && latest.active_user) || "" }, "*"); } catch (_) {}
          }
        },
        onToast: toast,
      });
    }
  } catch (err) {
    box.className = "status-box err";
    box.textContent = err.message || String(err);
  }
}

(function bindExtraWizardEnhancements() {
  const ghBtn = $("ghHealthBtn");
  if (ghBtn) ghBtn.addEventListener("click", checkGhHealth);
  const embGhBtn = $("embGhHealthBtn");
  if (embGhBtn) embGhBtn.addEventListener("click", checkGhHealth);
  const pcIns = $("preCommitInstallBtn");
  const pcRem = $("preCommitRemoveBtn");
  if (pcIns) pcIns.addEventListener("click", () => runPreCommitAction("install"));
  if (pcRem) pcRem.addEventListener("click", () => runPreCommitAction("uninstall"));
  const td = $("targetDir");
  if (td) {
    td.addEventListener("change", refreshPreCommitStatus);
    const hubActive = typeof window.azuGetActiveRepo === "function" ? window.azuGetActiveRepo() : "";
    if (hubActive && !td.value.trim()) {
      td.value = hubActive;
      if (typeof loadExistingFromTargetDir === "function") loadExistingFromTargetDir();
    }
  }
  setTimeout(refreshPreCommitStatus, 400);

  const optSearch = $("wizOptSearch");
  if (optSearch) {
    optSearch.addEventListener("input", () => {
      const q = optSearch.value.trim().toLowerCase();
      document.querySelectorAll("details.opt-panel").forEach((panel) => {
        if (panel.classList.contains("hidden")) return;
        const items = panel.querySelectorAll(".field, .toggle");
        if (!q) {
          items.forEach((it) => { it.style.display = ""; });
          panel.style.display = "";
          return;
        }
        let anyHit = false;
        items.forEach((it) => {
          const hit = (it.textContent || "").toLowerCase().includes(q) || (it.innerHTML || "").toLowerCase().includes(q);
          it.style.display = hit ? "" : "none";
          if (hit) anyHit = true;
        });
        panel.style.display = anyHit ? "" : "none";
        if (anyHit) panel.open = true;
      });
    });
  }

  if (typeof window.azuOnActiveRepo === "function") {
    window.azuOnActiveRepo((dir) => {
      const inp = $("targetDir");
      if (!inp || inp.value.trim() === dir) return;
      inp.value = dir;
      if (typeof loadExistingFromTargetDir === "function") loadExistingFromTargetDir();
      refreshPreCommitStatus();
    });
  }
})();

