(function () {
  'use strict';

  const packs = window.AZU_I18N_PACKS || {};
  if (typeof window.azuRegisterPageMessages === 'function' && Array.isArray(packs.shared_lib_messages)) {
    window.azuRegisterPageMessages(packs.shared_lib_messages);
  }

  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc(s);
  const fmtSize = (n) => window.azuFmtSize(n);
  const hydrate = (root) => window.azuHydrateSvgs(root || document);
  const apiGet = (url) => window.azuFetch(url);
  const apiPost = (url, body) => window.azuFetch(url, { method: 'POST', body: body || {} });

  function t(enTemplate) {
    const args = Array.prototype.slice.call(arguments, 1);
    const filled = args.length
      ? String(enTemplate).replace(/\{(\d+)\}/g, (_, i) => (args[Number(i)] == null ? '' : String(args[Number(i)])))
      : String(enTemplate);
    return typeof window.azuTranslateText === 'function' ? window.azuTranslateText(filled) : filled;
  }

  const toast = (msg, isErr) => window.azuToast(msg, isErr);

  const MODE_META = {
    hybrid: {
      label: 'Hybrid',
      tip: 'Keeps both dynamic bridge and offline copy: loads latest local AzuWorkflows first and falls back offline or in CI',
    },
    vendor: {
      label: 'Vendor Copy',
      tip: 'Copies selected modules and manifest into the project for fully offline and standalone CI usage',
    },
    bridge: {
      label: 'Dynamic Bridge',
      tip: 'Writes only azu_bridge.py to load local AzuWorkflows dynamically with zero duplicated files',
    },
    none: {
      label: 'Not attached',
      tip: 'This project is not attached to Shared Library yet',
    },
  };
  function formatModeLabel(mode) {
    const meta = MODE_META[mode];
    return meta ? t(meta.label) : String(mode || '-');
  }
  function renderModeBadge(mode, cls) {
    const meta = MODE_META[mode];
    const lbl = formatModeLabel(mode);
    const tip = meta ? t(meta.tip) : '';
    const tipAttr = tip ? ' title="' + esc(tip) + '"' : '';
    return '<span class="' + (cls || 'badge accent') + '" translate="no"' + tipAttr + '>' + esc(lbl) + '</span>';
  }

  let catalogData = { version: '', categories: [], items: [] };
  let activeCategory = 'all';
  const selectedIds = new Set();
  const expandedSymbols = new Set();
  let currentMode = 'vendor';
  const attachSelected = new Set(['atomic_io', 'json_utils', 'build_cache', 'markdown_code', 'path_utils']);
  let updatesLoaded = false;
  let lastInspectedInfo = null;
  let lastUpdatesData = null;
  let lastApplyRenderer = null;
  let lastRemoteData = null;

  let activeTabId = 'catalog';
  function switchTab(tabId) {
    activeTabId = tabId;
    document.querySelectorAll('.tab-btn').forEach((btn) => {
      const on = btn.dataset.tab === tabId;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-selected', String(on));
      btn.tabIndex = on ? 0 : -1;
    });
    document.querySelectorAll('.tab-panel').forEach((panel) => {
      panel.classList.toggle('active', panel.id === 'tab-' + tabId);
    });
    if (tabId === 'updates' && !updatesLoaded) {
      checkAllProjects();
    }
  }

  function setMode(mode) {
    currentMode = (mode === 'bridge' || mode === 'hybrid' || mode === 'vendor') ? mode : 'vendor';
    document.querySelectorAll('#modeGrid .mode-card').forEach((card) => {
      const on = card.dataset.mode === currentMode;
      card.classList.toggle('active', on);
      card.setAttribute('aria-checked', String(on));
      card.tabIndex = on ? 0 : -1;
    });
  }

  function updateSelBar() {
    const has = selectedIds.size > 0;
    window.azuSetText($('selCountLabel'), selectedIds.size + ' module(s) selected');
    $('btnDlZip').disabled = !has;
    if ($('btnClearSel')) $('btnClearSel').disabled = !has;
    if ($('selBar')) $('selBar').classList.toggle('has-selection', has);
  }

  function renderCategoryPills() {
    const box = $('catPills');
    const items = catalogData.items || [];
    box.innerHTML = (catalogData.categories || []).map((c) => {
      const cls = c.id === activeCategory ? 'cat-pill active' : 'cat-pill';
      const cnt = c.id === 'all' ? items.length : items.filter((it) => it.category === c.id).length;
      const tIdx = c.id === activeCategory ? '0' : '-1';
      return '<button type="button" class="' + cls + '" data-cat="' + esc(c.id) + '" role="tab" aria-selected="' + String(c.id === activeCategory) + '" tabindex="' + tIdx + '"><span>' + esc(c.label) + '</span><span class="cat-cnt" translate="no">' + cnt + '</span></button>';
    }).join('');
    box.querySelectorAll('.cat-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        activeCategory = btn.dataset.cat;
        renderCategoryPills();
        renderCatalogGrid();
      });
    });
  }

  function renderCatalogGrid() {
    const q = String($('catSearch').value || '').trim().toLowerCase();
    const list = (catalogData.items || []).filter((it) => {
      if (activeCategory !== 'all' && it.category !== activeCategory) return false;
      if (!q) return true;
      const hay = [
        it.id, it.name, it.summary, t(it.summary),
        ...(it.file_names || []),
        ...(it.symbols || []).map((s) => s.name),
      ].join(' ').toLowerCase();
      return hay.includes(q);
    });

    if (!list.length) {
      $('catalogGrid').innerHTML = '<div class="empty-state">' + esc('No shared modules match the current filter.') + '</div>';
      return;
    }

    $('catalogGrid').innerHTML = list.map((it, idx) => {
      const checked = selectedIds.has(it.id);
      const cls = 'mod-card' + (checked ? ' selected' : '') + (it.available ? '' : ' missing');
      const isSingle = (it.file_names || []).length === 1;
      const symOpen = expandedSymbols.has(it.id);
      const statusBadge = it.available
        ? '<span class="badge ok status-dot">Available</span>'
        : (it.partial ? '<span class="badge warn status-dot">Partial</span>' : '<span class="badge err status-dot">Not Bundled</span>');
      const depBadges = (it.deps || []).map((d) => '<span class="badge dep mono" translate="no">dep: ' + esc(d) + '</span>').join('');
      const pipBadges = (it.optional_pip || []).map((p) => '<span class="badge warn mono" translate="no">pip: ' + esc(p) + '</span>').join('');
      const filesLine = (it.files || []).map((f) =>
        f.exists ? (esc(f.name) + ' · ' + f.lines + 'L · ' + fmtSize(f.size)) : (esc(f.name) + ' (' + esc(azuT('slib.missing', 'missing')) + ')')
      ).join(' | ');
      const symHtml = symOpen && (it.symbols || []).length
        ? '<div class="mod-sym-box" translate="no">' + it.symbols.map((s) =>
            '<div><code>' + esc(s.signature) + '</code>' + (s.doc ? ' — ' + esc(s.doc) : '') + '</div>'
          ).join('') + '</div>'
        : '';

      return '' +
        '<div class="' + cls + '" data-mod="' + esc(it.id) + '" tabindex="' + (idx === 0 ? '0' : '-1') + '">' +
          '<div class="mod-head">' +
            '<label class="mod-title">' +
              '<input type="checkbox" class="azu-check mod-chk" data-id="' + esc(it.id) + '"' + (checked ? ' checked' : '') + (it.available || it.partial ? '' : ' disabled') + ' />' +
              '<span translate="no">' + esc(it.name) + '</span>' +
            '</label>' +
            statusBadge +
          '</div>' +
          '<div class="meta-tags">' +
            '<span class="badge mono" translate="no">' + esc(it.id) + '</span>' +
            '<span class="badge pack" translate="no">pack: ' + esc(it.pack) + '</span>' +
            depBadges + pipBadges +
          '</div>' +
          '<div class="mod-desc">' + esc(it.summary) + '</div>' +
          '<div class="mod-files" translate="no">' + filesLine + '</div>' +
          symHtml +
          '<div class="mod-actions">' +
            (it.available && isSingle
              ? '<button type="button" class="azu-btn small act-dl-file" data-id="' + esc(it.id) + '"><span class="icon-inline" data-svg="download"></span><span>Download File</span></button>'
              : '') +
            (it.available || it.partial
              ? '<button type="button" class="azu-btn small act-dl-zip" data-id="' + esc(it.id) + '"><span class="icon-inline" data-svg="download"></span><span translate="no">ZIP</span></button>'
              : '') +
            '<button type="button" class="azu-btn small act-snip" data-id="' + esc(it.id) + '"><span class="icon-inline" data-svg="copy"></span><span>Bridge Snippet</span></button>' +
            '<button type="button" class="azu-btn small ghost act-guide" data-id="' + esc(it.id) + '"><span class="icon-inline" data-svg="book"></span><span>Guide</span></button>' +
            ((it.symbols || []).length
              ? '<button type="button" class="azu-btn small ' + (symOpen ? 'active ' : 'ghost ') + 'act-sym" data-id="' + esc(it.id) + '"><span>' + (symOpen ? 'Hide API' : ('API (' + it.symbols.length + ')')) + '</span></button>'
              : '') +
          '</div>' +
        '</div>';
    }).join('');

    const grid = $('catalogGrid');
    hydrate(grid);

    grid.querySelectorAll('.mod-chk').forEach((chk) => {
      chk.addEventListener('change', () => {
        if (chk.checked) selectedIds.add(chk.dataset.id);
        else selectedIds.delete(chk.dataset.id);
        chk.closest('.mod-card').classList.toggle('selected', chk.checked);
        updateSelBar();
      });
    });
    grid.querySelectorAll('.act-dl-file').forEach((b) => {
      b.addEventListener('click', () => triggerDownload([b.dataset.id], 'file'));
    });
    grid.querySelectorAll('.act-dl-zip').forEach((b) => {
      b.addEventListener('click', () => triggerDownload([b.dataset.id], 'zip'));
    });
    grid.querySelectorAll('.act-snip').forEach((b) => {
      b.addEventListener('click', () => openSnippetModal([b.dataset.id]));
    });
    grid.querySelectorAll('.act-guide').forEach((b) => {
      b.addEventListener('click', () => {
        if (typeof window.azuOpenGuide === 'function') window.azuOpenGuide('(' + b.dataset.id + ')');
      });
    });
    grid.querySelectorAll('.act-sym').forEach((b) => {
      b.addEventListener('click', () => {
        const id = b.dataset.id;
        const hadFocus = document.activeElement === b;
        if (expandedSymbols.has(id)) expandedSymbols.delete(id);
        else expandedSymbols.add(id);
        renderCatalogGrid();
        const cards = Array.from(document.querySelectorAll('#catalogGrid .mod-card'));
        const card = cards.find((c) => c.dataset.mod === id);
        if (card) {
          cards.forEach((c) => { c.tabIndex = c === card ? 0 : -1; });
          const nextBtn = hadFocus ? card.querySelector('.act-sym') : null;
          if (nextBtn) nextBtn.focus({ preventScroll: true });
        }
      });
    });
  }

  function renderAttachModGrid() {
    const box = $('attachModGrid');
    box.innerHTML = (catalogData.items || []).map((it, idx) => {
      const on = attachSelected.has(it.id);
      const disabled = !(it.available || it.partial);
      const depPart = (it.deps || []).length ? (' · ' + azuT('slib.deps', { p0: it.deps.join(', ') }, 'deps: {p0}')) : '';
      const missPart = disabled ? (' (' + azuT('slib.missing', 'missing') + ')') : '';
      return '' +
        '<label class="chk-box" tabindex="' + (idx === 0 ? '0' : '-1') + '" style="' + (disabled ? 'opacity:.55;' : '') + '">' +
          '<input type="checkbox" tabindex="-1" class="azu-check att-chk" value="' + esc(it.id) + '"' + (on ? ' checked' : '') + (disabled ? ' disabled' : '') + ' />' +
          '<div class="chk-box-info">' +
            '<div style="font-weight:700;" translate="no">' + esc(it.name) + '</div>' +
            '<div class="hint mono" translate="no">' + esc(it.id + depPart + missPart) + '</div>' +
          '</div>' +
          '<button type="button" class="chk-guide-btn" data-id="' + esc(it.id) + '" title="' + esc(azuT('slib.module_guide', 'Module Guide')) + '" aria-label="' + esc(azuT('slib.module_guide', 'Module Guide')) + '"><span class="icon-inline" data-svg="book"></span></button>' +
        '</label>';
    }).join('');
    hydrate(box);
    box.querySelectorAll('.att-chk').forEach((chk) => {
      chk.addEventListener('change', () => {
        if (chk.checked) attachSelected.add(chk.value);
        else attachSelected.delete(chk.value);
      });
    });
    box.querySelectorAll('.chk-guide-btn').forEach((b) => {
      b.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (typeof window.azuOpenGuide === 'function') window.azuOpenGuide('(' + b.dataset.id + ')');
      });
    });
  }

  function triggerDownload(ids, fmt) {
    const incDeps = $('chkIncludeDeps').checked ? '1' : '0';
    const q = new URLSearchParams({ ids: ids.join(','), format: fmt, deps: incDeps });
    window.location.href = '/api/lib/download?' + q.toString();
  }

  async function openSnippetModal(ids) {
    try {
      const list = ids && ids.length ? ids : Array.from(selectedIds);
      const q = new URLSearchParams({ ids: list.join(',') });
      const d = await apiGet('/api/lib/snippet?' + q.toString());
      $('snipCode').textContent = d.snippet || '';
      window.azuSetText(
        $('snipTitle'),
        list.length ? ('Dynamic Bridge Usage Example: ' + list.join(', ')) : 'Dynamic Bridge Usage Example'
      );
      $('snippetDialog').showModal();
    } catch (err) {
      toast(err.message || azuT('slib.failed_to_generate_snippet', 'Failed to generate snippet'), true);
    }
  }

  function parsePathMapInput() {
    const raw = String($('pathMapInput').value || '').trim();
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error(azuT('slib.path_map_must_be_a_json_object_e_g', 'path_map must be a JSON object, e.g. {"markdown.js": "tools/common/assets/markdown.js"}'));
    }
    return parsed;
  }

  function showApplyResult(titleOrRender, lines) {
    lastApplyRenderer = typeof titleOrRender === 'function'
      ? titleOrRender
      : () => ({ title: titleOrRender, lines: lines || [] });
    const out = lastApplyRenderer();
    window.azuSetText($('applyResultTitle'), out.title || '');
    $('applyResultLog').textContent = (out.lines || []).join('\n');
    $('applyResultCard').style.display = 'block';
  }

  const selectedBackupIds = new Set();
  let currentBackupTarget = '';
  let currentBackups = [];

  function updateBackupsToolbar() {
    const tb = $('backupsToolbar');
    const delBtn = $('btnBkDeleteSelected');
    const delLbl = $('btnBkDeleteSelectedLbl');
    const allBtn = $('btnBkSelectAll');
    if (!tb) return;
    if (!currentBackups.length) {
      tb.style.display = 'none';
      return;
    }
    tb.style.display = 'flex';
    const cnt = selectedBackupIds.size;
    if (delBtn) delBtn.disabled = cnt === 0;
    if (delLbl) {
      delLbl.setAttribute('translate', 'no');
      delLbl.textContent = cnt > 0 ? azuT('slib.delete_selected', { p0: cnt }, 'Delete Selected ({p0})') : azuT('slib.delete_selected_2', 'Delete Selected');
    }
    if (allBtn) {
      allBtn.setAttribute('translate', 'no');
      allBtn.textContent = cnt === currentBackups.length ? azuT('slib.clear', 'Clear') : azuT('common.shared.all_2', 'Select All');
    }
  }

  async function deleteBackups(targetDir, ids) {
    const list = (ids || []).filter(Boolean);
    if (!list.length) return;
    const msg = list.length === 1
      ? azuT('slib.delete_backup', { p0: list[0] }, 'Delete backup {p0}?')
      : azuT('slib.delete_selected_backup_s', { p0: list.length }, 'Delete {p0} selected backup(s)?');
    if (!(await window.azuConfirm(msg, { danger: true }))) return;
    try {
      const res = await apiPost('/api/lib/backups/delete', { target_dir: targetDir, backup_ids: list, use_trash: true });
      if (res.error && !res.deleted_count) throw new Error(res.error);
      list.forEach((id) => selectedBackupIds.delete(id));
      toast(azuT('slib.deleted_backup_s', { p0: res.deleted_count || 0 }, 'Deleted {p0} backup(s)'));
      if (lastInspectedInfo && lastInspectedInfo.target_dir === targetDir) {
        lastInspectedInfo.backups = res.backups || [];
      }
      renderBackups(targetDir, res.backups || []);
    } catch (err) {
      toast(err.message || azuT('slib.delete_failed', 'Delete failed'), true);
    }
  }

  function renderBackups(targetDir, backups) {
    const box = $('backupsList');
    currentBackupTarget = targetDir || '';
    currentBackups = Array.isArray(backups) ? backups : [];
    const validSet = new Set(currentBackups.map((b) => b.id));
    Array.from(selectedBackupIds).forEach((id) => { if (!validSet.has(id)) selectedBackupIds.delete(id); });
    if (!currentBackups.length) {
      box.innerHTML = '<span class="hint">No Shared Library backups found.</span>';
      updateBackupsToolbar();
      return;
    }
    box.innerHTML = currentBackups.map((b) => {
      const checked = selectedBackupIds.has(b.id) ? ' checked' : '';
      return '<div class="backup-row">' +
        '<label class="row" style="cursor:pointer;gap:8px;">' +
          '<input type="checkbox" class="azu-check bk-chk" data-bid="' + esc(b.id) + '"' + checked + ' />' +
          '<span><span class="mono" style="font-weight:600;" translate="no">' + esc(b.id) + '</span> <span class="hint" translate="no">(' + esc(azuT('slib.file_s', { p0: b.file_count }, '{p0} file(s)')) + ')</span></span>' +
        '</label>' +
        '<div class="row">' +
          '<button type="button" class="azu-btn small act-restore" data-bid="' + esc(b.id) + '"><span class="icon-inline" data-svg="undo"></span><span>Preview Restore</span></button>' +
          '<button type="button" class="azu-btn small ghost act-bk-del" data-bid="' + esc(b.id) + '"><span class="icon-inline" data-svg="trash"></span><span>Delete</span></button>' +
        '</div>' +
      '</div>';
    }).join('');
    hydrate(box);
    box.querySelectorAll('.bk-chk').forEach((chk) => {
      chk.addEventListener('change', () => {
        if (chk.checked) selectedBackupIds.add(chk.dataset.bid);
        else selectedBackupIds.delete(chk.dataset.bid);
        updateBackupsToolbar();
      });
    });
    box.querySelectorAll('.act-restore').forEach((btn) => {
      btn.addEventListener('click', () => previewRestore(targetDir, btn.dataset.bid));
    });
    box.querySelectorAll('.act-bk-del').forEach((btn) => {
      btn.addEventListener('click', () => deleteBackups(targetDir, [btn.dataset.bid]));
    });
    updateBackupsToolbar();
  }

  async function previewRestore(targetDir, backupId) {
    try {
      const diff = await apiPost('/api/lib/backups/preview', { target_dir: targetDir, backup_id: backupId });
      if (!diff.has_changes) {
        toast(azuT('slib.current_files_are_already_identical', 'Current files are already identical to this backup.'));
        return;
      }
      const doRestore = async () => {
        const res = await apiPost('/api/lib/backups/restore', { target_dir: targetDir, backup_id: backupId });
        showApplyResult(() => ({
          title: azuT('slib.restored_backup', { p0: backupId }, 'Restored backup {p0}'),
          lines: [
            ...(res.safety_backup ? ['[SAFETY BACKUP] ' + res.safety_backup] : []),
            ...(res.restored || []).map((f) => '[RESTORED] ' + f),
          ],
        }));
        toast(azuT('slib.restored_file_s', { p0: (res.restored || []).length }, 'Restored {p0} file(s)'));
        await inspectProject();
      };
      window.AzuDiffUI.openDiffModal({
        title: azuT('slib.restore_backup', { p0: backupId }, 'Restore backup: {p0}'),
        subtitle: azuT('slib.will_restore_file_s_a_safety_backup', { p0: diff.changed_count }, 'Will restore {p0} file(s) (a safety backup is created first)'),
        files: diff.files,
        confirmLabel: azuT('slib.confirm_restore', 'Confirm Restore'),
        onConfirm: doRestore,
      });
    } catch (err) {
      toast(err.message || azuT('common.shared.restore_failed', 'Restore failed'), true);
    }
  }

  function renderProjectBanner(info) {
    if (!info) return;
    const banner = $('projectStatusBanner');
    banner.style.display = 'flex';
    banner.className = 'banner ' + (info.outdated ? 'warn' : (info.mode !== 'none' ? 'ok' : ''));
    const modCount = (info.locally_modified || []).length;
    let statusText = azuT('slib.not_attached_to_shared_library', 'Not attached to Shared Library');
    if (info.mode === 'bridge') {
      statusText = azuT('slib.dynamic_bridge_mode_bridge', 'Dynamic bridge mode (bridge)');
    } else if (info.mode !== 'none') {
      statusText = info.outdated
        ? (modCount
          ? azuT('slib.file_s_to_update_locally_modified', { p0: info.changed_count, p1: info.current_version, p2: info.latest_version, p3: modCount }, '{p0} file(s) to update ({p1} -> {p2}, {p3} locally modified)')
          : azuT('slib.file_s_to_update', { p0: info.changed_count, p1: info.current_version, p2: info.latest_version }, '{p0} file(s) to update ({p1} -> {p2})'))
        : azuT('slib.up_to_date', { p0: info.current_version }, 'Up to date ({p0})');
    }
    banner.innerHTML =
      '<div><strong translate="no">' + esc(info.repo_name) + '</strong> · <span translate="no">' + esc(statusText) + '</span>' +
      (info.manifest_rel ? ' <span class="badge mono" translate="no">' + esc(info.manifest_rel) + '</span>' : '') + '</div>' +
      renderModeBadge(info.mode, 'badge accent');
  }

  async function inspectProject() {
    const tdir = $('targetDir').value.trim();
    if (!tdir) return toast(azuT('slib.please_enter_or_select_a_target_proj', 'Please enter or select a target project directory'), true);
    try {
      const info = await apiPost('/api/lib/project/inspect', { target_dir: tdir });
      lastInspectedInfo = info;
      renderProjectBanner(info);

      if (info.mode !== 'none') setMode(info.mode);
      if (info.vendor_dir) $('vendorDirInput').value = info.vendor_dir;
      if (info.bridge_path) $('bridgePathInput').value = info.bridge_path;
      $('chkPreserveBridge').checked = Boolean(info.preserve_bridge);
      $('pathMapInput').value = JSON.stringify(info.path_map || {}, null, 2);
      if (info.modules && info.modules.length) {
        attachSelected.clear();
        info.modules.forEach((m) => attachSelected.add(m));
        renderAttachModGrid();
      }
      renderBackups(info.target_dir, info.backups || []);
    } catch (err) {
      toast(err.message || azuT('slib.project_inspection_failed', 'Project inspection failed'), true);
    }
  }

  async function commitApply(payload, selectedFiles) {
    const body = selectedFiles ? Object.assign({}, payload, { selected_files: selectedFiles }) : payload;
    const res = await apiPost('/api/lib/project/apply', body);
    showApplyResult(() => {
      const keptTag = ' (' + azuT('slib.kept', 'kept') + ')';
      return {
        title: azuT('slib.applied_to', { p0: res.target_dir, p1: formatModeLabel(res.mode), p2: res.version }, 'Applied to {p0} ({p1} · {p2})'),
        lines: [
          ...(res.backup_dir ? ['[BACKUP]  ' + res.backup_dir] : []),
          ...(res.written || []).map((f) => '[WRITTEN] ' + f),
          ...(res.removed || []).map((f) => '[REMOVED] ' + f),
          ...(res.orphaned_files || []).map((f) => '[ORPHAN]  ' + f + keptTag),
        ],
      };
    });
    const wCnt = (res.written || []).length;
    const rmCnt = (res.removed || []).length;
    toast(rmCnt ? azuT('slib.updated_file_s_removed_legacy_file_s', { p0: wCnt, p1: rmCnt }, 'Updated {p0} file(s), removed {p1} legacy file(s)') : azuT('slib.updated_file_s', { p0: wCnt }, 'Updated {p0} file(s)'));
    if ($('targetDir').value.trim() === res.target_dir) await inspectProject();
    if (updatesLoaded) await checkAllProjects();
  }

  async function previewAndApplyProject(overrideTarget) {
    const tdir = (overrideTarget || $('targetDir').value).trim();
    if (!tdir) return toast(azuT('slib.please_enter_or_select_a_target_proj', 'Please enter or select a target project directory'), true);
    let pmap;
    try {
      pmap = overrideTarget ? undefined : parsePathMapInput();
    } catch (err) {
      return toast(err.message, true);
    }
    const payload = overrideTarget
      ? { target_dir: tdir }
      : {
          target_dir: tdir,
          mode: currentMode,
          modules: Array.from(attachSelected),
          vendor_dir: $('vendorDirInput').value.trim() || 'tools/_azu_base',
          bridge_path: $('bridgePathInput').value.trim() || 'tools/common/azu_bridge.py',
          path_map: pmap,
          include_deps: $('chkAttachDeps').checked,
          preserve_bridge: $('chkPreserveBridge').checked,
          remove_orphans: $('chkRemoveOrphans').checked,
        };
    try {
      const diff = await apiPost('/api/lib/project/preview', payload);
      const changedFiles = (diff.files || []).filter((f) => f.status !== 'unchanged');
      const orphanCnt = (!diff.remove_orphans && Array.isArray(diff.orphaned_files)) ? diff.orphaned_files.length : 0;
      const orphanNote = orphanCnt ? (' ' + azuT('slib.deselected_legacy_file_s_kept', { p0: orphanCnt }, '({p0} deselected legacy file(s) kept)')) : '';
      if (!changedFiles.length) {
        if (orphanCnt) {
          showApplyResult(() => ({
            title: azuT('slib.detected_untracked_legacy_file_s', { p0: orphanCnt }, 'Detected {p0} untracked legacy file(s)'),
            lines: diff.orphaned_files.map((f) => '[ORPHAN]  ' + f),
          }));
        }
        toast(azuT('slib.target_project_is_already_up_to_date', 'Target project is already up to date.') + orphanNote);
        return;
      }
      if (window.AzuDiffUI && typeof window.AzuDiffUI.openReviewModal === 'function') {
        const items = window.AzuDiffUI.buildFileReviewItems(changedFiles, { localModifiedTag: azuT('slib.local_modified', '[Local Modified]') + ' ' });
        const review = await window.AzuDiffUI.openReviewModal({
          title: azuT('slib.shared_library_apply_preview', { p0: formatModeLabel(diff.mode), p1: diff.current_version, p2: diff.latest_version }, 'Shared Library Apply Preview ({p0} · {p1} -> {p2})') + orphanNote,
          items,
          confirmText: azuT('common.shared.apply_selected_updates_auto_back', 'Apply Selected Updates (Auto Backup)'),
          cancelText: azuT('common.action.cancel', 'Cancel'),
        });
        if (!review || !review.accepted.length) return;
        await commitApply(payload, review.accepted.map((x) => x.id));
        return;
      }
      window.AzuDiffUI.openDiffModal({
        title: azuT('slib.shared_library_apply_preview_file_s', { p0: diff.changed_count }, 'Shared Library Apply Preview ({p0} file(s))') + orphanNote,
        subtitle: formatModeLabel(diff.mode) + ' · ' + diff.current_version + ' -> ' + diff.latest_version,
        files: diff.files,
        confirmLabel: azuT('slib.apply_updates_auto_backup', 'Apply Updates (Auto Backup)'),
        onConfirm: () => commitApply(payload, null),
      });
    } catch (err) {
      toast(err.message || azuT('slib.preview_apply_failed', 'Preview/apply failed'), true);
    }
  }

  async function checkAllProjects() {
    updatesLoaded = true;
    const tb = $('updatesTbody');
    tb.innerHTML = '<tr><td colspan="6" class="hint">Scanning all tracked repositories...</td></tr>';
    try {
      const d = await apiPost('/api/lib/check-all', {});
      lastUpdatesData = d;
      renderUpdatesTable(d);
    } catch (err) {
      tb.innerHTML = '<tr><td colspan="6" class="hint">' + esc(err.message || azuT('common.shared.scan_failed', 'Scan failed')) + '</td></tr>';
    }
  }

  function renderUpdatesTable(d) {
    if (!d) return;
    const tb = $('updatesTbody');
    const pill = $('outdatedPill');
    if (d.outdated_count > 0) {
      pill.textContent = String(d.outdated_count);
      pill.style.display = 'inline-flex';
    } else {
      pill.style.display = 'none';
    }
    const rows = d.repos || [];
    if (!rows.length) {
      tb.innerHTML = '<tr><td colspan="6" class="hint" translate="no">' + esc(azuT('slib.no_tracked_repositories_registered_i', 'No tracked repositories registered in Workflow Setup Wizard yet.')) + '</td></tr>';
      return;
    }
    tb.innerHTML = rows.map((r, idx) => {
      const modeBadge = renderModeBadge(r.mode, r.mode === 'none' ? 'badge' : 'badge accent');
      let st = '<span class="badge ok status-dot" translate="no">' + esc(azuT('common.shared.up_to_date', 'Up to date')) + '</span>';
      if (!r.exists) st = '<span class="badge err status-dot" translate="no">' + esc(azuT('slib.missing_directory', 'Missing directory')) + '</span>';
      else if (r.mode === 'none') st = '<span class="badge" translate="no">' + esc(azuT('slib.not_attached', 'Not attached')) + '</span>';
      else if (r.mode === 'bridge') st = '<span class="badge accent" translate="no">' + esc(azuT('slib.dynamic_bridge', 'Dynamic bridge')) + '</span>';
      else if (r.outdated) st = '<span class="badge warn" translate="no">' + esc(azuT('slib.file_s_to_update_2', { p0: r.changed_count }, '{p0} file(s) to update')) + '</span>';
      const modCnt = (r.locally_modified || []).length;
      const modCell = modCnt ? ('<span class="badge warn" translate="no">' + esc(azuT('slib.file_s', { p0: modCnt }, '{p0} file(s)')) + '</span>') : '<span class="hint">0</span>';
      const actions = r.exists
        ? ('<div class="row">' +
            '<button type="button" class="azu-btn small act-open-proj" data-dir="' + esc(r.target_dir) + '" translate="no">' + esc(azuT('slib.configure', 'Configure')) + '</button>' +
            ((r.mode === 'vendor' || r.mode === 'hybrid') && r.outdated
              ? '<button type="button" class="azu-btn small primary act-sync-one" data-dir="' + esc(r.target_dir) + '" translate="no">' + esc(azuT('slib.sync', 'Sync')) + '</button>'
              : '') +
           '</div>')
        : '<span class="hint">-</span>';
      return '<tr tabindex="' + (idx === 0 ? '0' : '-1') + '">' +
        '<td><strong translate="no">' + esc(r.repo_name) + '</strong><div class="hint mono" translate="no">' + esc(r.target_dir) + '</div></td>' +
        '<td>' + modeBadge + '</td>' +
        '<td class="mono" translate="no">' + esc(t(r.current_version || '-')) + '</td>' +
        '<td>' + st + '</td>' +
        '<td>' + modCell + '</td>' +
        '<td>' + actions + '</td>' +
      '</tr>';
    }).join('');
    tb.querySelectorAll('.act-open-proj').forEach((btn) => {
      btn.addEventListener('click', async () => {
        $('targetDir').value = btn.dataset.dir;
        switchTab('attach');
        await inspectProject();
      });
    });
    tb.querySelectorAll('.act-sync-one').forEach((btn) => {
      btn.addEventListener('click', () => previewAndApplyProject(btn.dataset.dir));
    });
  }

  function openBatchSyncWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      previewAllSync();
      return;
    }
    let lastDiff = null;
    window.azuOpenStepperModal({
      title: azuT('slib.batch_3_way_sync_wizard', 'Batch 3-Way Sync Wizard'),
      subtitle: azuT('slib.scan_all_managed_projects_inspect_3', 'Scan all managed projects, inspect 3-way diffs, then sync with automatic backup'),
      steps: [
        {
          id: '1', num: '1', title: azuT('slib.scan_managed_projects', 'Scan Managed Projects'),
          badge: azuT('common.shared.pending', 'Pending'),
          bodyHtml: `<div id="slWizScanBox" style="font-size:12px;color:var(--muted);">${esc(azuT('slib.scanning_managed_repositories', 'Scanning managed repositories...'))}</div>`,
          actionsHtml: `<button type="button" class="azu-btn small" id="slWizRescanBtn">${esc(azuT('common.shared.rescan', 'Rescan'))}</button>`,
        },
        {
          id: '2', num: '2', title: azuT('slib.preview_cross_repo_diff', 'Preview Cross-Repo Diff'),
          badge: azuT('common.shared.pending', 'Pending'),
          bodyHtml: `<div id="slWizDiffInfo" style="font-size:12px;color:var(--muted);">${esc(azuT('slib.generate_a_unified_diff_across_all_o', 'Generate a unified diff across all outdated repositories before writing.'))}</div>`,
          actionsHtml: `<button type="button" class="azu-btn small primary" id="slWizPreviewBtn">${esc(azuT('slib.preview_all_changes', 'Preview All Changes'))}</button>`,
        },
        {
          id: '3', num: '3', title: azuT('slib.execute_batch_sync', 'Execute Batch Sync'),
          badge: azuT('common.shared.pending', 'Pending'),
          bodyHtml: `<div style="font-size:12px;color:var(--muted);">${esc(azuT('slib.preserves_each_project_packs_and_pat', 'Preserves each project packs and path_map, skips bridge repos, and creates automatic backups.'))}</div>`,
          actionsHtml: `<button type="button" class="azu-btn small primary" id="slWizApplyBtn">${esc(azuT('slib.confirm_batch_sync_auto_backup', 'Confirm Batch Sync (Auto Backup)'))}</button>`,
        },
      ],
      rightTabs: [
        { id: 'files', label: azuT('slib.changed_files', 'Changed Files'), html: `<div id="slWizFilesBox" style="padding:12px;font-size:12px;color:var(--muted);">${esc(azuT('slib.no_preview_generated_yet', 'No preview generated yet.'))}</div>` },
      ],
      onMount: (ctl) => {
        const q = (id) => ctl.el.querySelector('#' + id);
        const doScan = async () => {
          ctl.setStep('1', { state: 'run', badge: azuT('common.shared.scanning', 'Scanning...') });
          try {
            const d = await apiPost('/api/lib/check-all', {});
            const items = d.projects || d.items || [];
            const outdated = items.filter(x => x.status === 'outdated' || x.outdated || x.has_updates || x.status === 'conflict');
            const conflicts = items.filter(x => x.status === 'conflict' || x.has_conflicts);
            q('slWizScanBox').innerHTML = `${esc(azuT('slib.scanned', 'Scanned'))}: <strong>${items.length}</strong> · ${esc(azuT('slib.outdated', 'Outdated'))}: <strong>${outdated.length}</strong> · ${esc(azuT('slib.conflicts', 'Conflicts'))}: <strong>${conflicts.length}</strong>`;
            ctl.setStep('1', { state: 'ok', badge: `${outdated.length}/${items.length}`, badgeCls: outdated.length ? 'warn' : 'ok' });
            ctl.appendLog(`check-all: ${items.length} projects, ${outdated.length} outdated, ${conflicts.length} conflicts`);
            return true;
          } catch (err) {
            ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', 'Failed'), badgeCls: 'warn' });
            ctl.appendLog(err.message || String(err));
            return false;
          }
        };
        const doPreview = async () => {
          ctl.setStep('2', { state: 'run', badge: azuT('slib.previewing', 'Previewing...') });
          try {
            const diff = await apiPost('/api/lib/preview-all', {});
            lastDiff = diff;
            const files = diff.files || [];
            if (!diff.has_changes) {
              q('slWizDiffInfo').textContent = azuT('slib.all_vendor_hybrid_projects_are_alrea', 'All vendor/hybrid projects are already up to date.');
              q('slWizFilesBox').innerHTML = `<div style="color:var(--ok);">${esc(azuT('slib.all_vendor_hybrid_projects_are_alrea', 'All vendor/hybrid projects are already up to date.'))}</div>`;
              ctl.setStep('2', { state: 'ok', badge: azuT('common.shared.up_to_date', 'Up to date'), badgeCls: 'ok' });
              ctl.setTermState(azuT('common.shared.up_to_date', 'Up to date'), 'ok');
              return false;
            }
            q('slWizDiffInfo').textContent = azuT('slib.batch_sync_preview_repo_s_file_s', { p0: diff.target_count, p1: diff.changed_count }, 'Batch Sync Preview ({p0} repo(s) / {p1} file(s))');
            q('slWizFilesBox').innerHTML = files.slice(0, 80).map(f =>
              `<div class="mono" style="font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border);">${esc(f.path || f.rel_path || '')} <span style="color:var(--muted);">(${esc(f.status || 'mod')})</span></div>`
            ).join('');
            ctl.setStep('2', { state: 'ok', badge: `${diff.changed_count} files`, badgeCls: 'ok' });
            ctl.appendLog(`preview-all: ${diff.target_count} repos, ${diff.changed_count} files (+${diff.added_total} / -${diff.removed_total})`);
            return true;
          } catch (err) {
            ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', 'Failed'), badgeCls: 'warn' });
            ctl.appendLog(err.message || String(err));
            return false;
          }
        };
        const doSync = async () => {
          ctl.setStep('3', { state: 'run', badge: azuT('slib.syncing', 'Syncing...') });
          ctl.setTermState(azuT('slib.syncing', 'Syncing...'), 'run');
          try {
            const res = await apiPost('/api/lib/sync-all', {});
            ctl.setStep('3', { state: 'ok', badge: `${res.updated_count || 0} repos`, badgeCls: 'ok' });
            ctl.appendLog(azuT('slib.batch_sync_complete_updated_repo_s', { p0: res.updated_count || 0 }, 'Batch sync complete: updated {p0} repo(s)'));
            ctl.setTermState(azuT('common.shared.done', 'Done'), 'ok');
            toast(azuT('slib.batch_sync_complete_updated_repo_s', { p0: res.updated_count || 0 }, 'Batch sync complete: updated {p0} repo(s)'));
            await checkAllProjects();
          } catch (err) {
            ctl.setStep('3', { state: 'err', badge: azuT('common.shared.failed', 'Failed'), badgeCls: 'warn' });
            ctl.appendLog(err.message || String(err));
            ctl.setTermState(azuT('common.shared.failed', 'Failed'), 'warn');
          }
        };
        q('slWizRescanBtn').onclick = doScan;
        q('slWizPreviewBtn').onclick = doPreview;
        q('slWizApplyBtn').onclick = doSync;
        doScan();
      },
    });
  }

  async function previewAllSync() {
    try {
      const diff = await apiPost('/api/lib/preview-all', {});
      const skipList = diff.skipped_bridge || [];
      if (!diff.has_changes) {
        const sk = skipList.length ? (' ' + azuT('slib.skipped_pure_bridge_repo_s', { p0: skipList.length }, '(skipped {p0} pure bridge repo(s))')) : '';
        toast(azuT('slib.all_vendor_hybrid_projects_are_alrea', 'All vendor/hybrid projects are already up to date.') + sk);
        return;
      }
      const skipNote = skipList.length ? (' · ' + azuT('slib.skipped_bridge', { p0: skipList.join(', ') }, 'skipped bridge: {p0}')) : '';
      window.AzuDiffUI.openDiffModal({
        title: azuT('slib.batch_sync_preview_repo_s_file_s', { p0: diff.target_count, p1: diff.changed_count }, 'Batch Sync Preview ({p0} repo(s) / {p1} file(s))'),
        subtitle: '+' + diff.added_total + ' / -' + diff.removed_total + skipNote,
        files: diff.files,
        confirmLabel: azuT('slib.confirm_batch_sync_auto_backup', 'Confirm Batch Sync (Auto Backup)'),
        onConfirm: async () => {
          const res = await apiPost('/api/lib/sync-all', {});
          toast(azuT('slib.batch_sync_complete_updated_repo_s', { p0: res.updated_count }, 'Batch sync complete: updated {p0} repo(s)'));
          await checkAllProjects();
        },
      });
    } catch (err) {
      toast(err.message || azuT('slib.batch_preview_failed', 'Batch preview failed'), true);
    }
  }

  function renderRemoteBanner(d) {
    if (!d) return;
    const banner = $('remoteBanner');
    banner.style.display = 'flex';
    if (d.update_available) {
      banner.className = 'banner warn';
      banner.innerHTML =
        '<div><strong translate="no">' + esc(azuT('slib.new_release_available', 'New release available:')) + '</strong> <span translate="no">' + esc(d.current || '-') + ' -> <strong>' + esc(d.latest || '-') + '</strong></span></div>' +
        (d.url ? '<a class="azu-btn small primary" href="' + esc(d.url) + '" target="_blank" rel="noopener noreferrer" translate="no">' + esc(azuT('slib.open_release', 'Open Release')) + '</a>' : '');
    } else {
      banner.className = 'banner ok';
      const cur = d.current || catalogData.version || '-';
      const detail = d.latest ? azuT('slib.local_latest_release', { p0: cur, p1: d.latest }, 'Local {p0} (latest release: {p1})') : azuT('slib.local_no_release_info', { p0: cur }, 'Local {p0} (no release info)');
      banner.innerHTML = '<div><strong translate="no">' + esc(azuT('slib.remote_version_check', 'Remote Version Check:')) + '</strong> <span translate="no">' + esc(detail) + '</span></div>';
    }
  }

  async function checkRemoteUpdate(force) {
    try {
      const d = await apiGet('/api/lib/remote-update?force=' + (force ? '1' : '0'));
      lastRemoteData = d;
      renderRemoteBanner(d);
      if (force) switchTab('updates');
    } catch (err) {
      if (force) toast(err.message || azuT('slib.unable_to_reach_github_releases', 'Unable to reach GitHub Releases'), true);
    }
  }

  async function loadCatalog() {
    try {
      catalogData = await apiGet('/api/lib/catalog');
      $('libVerBadge').textContent = catalogData.version || 'dev';
      renderCategoryPills();
      renderCatalogGrid();
      renderAttachModGrid();
      updateSelBar();
    } catch (err) {
      toast(err.message || azuT('slib.failed_to_load_module_catalog', 'Failed to load module catalog'), true);
    }
  }

  async function initProjectContext() {
    if (typeof window.azuPopulateRepoSelect === 'function') {
      await window.azuPopulateRepoSelect($('repoSelect'), $('targetDir'), inspectProject);
    }
    try {
      const dr = await apiGet('/api/lib/default-root');
      const qsDir = new URLSearchParams(location.search).get('target_dir') || '';
      if (dr && dr.locked && dr.target_dir) {
        $('targetDir').value = dr.target_dir;
        await inspectProject();
      } else if (qsDir) {
        $('targetDir').value = qsDir;
        if (typeof switchTab === 'function') switchTab('attach');
        await inspectProject();
      } else if ($('targetDir') && $('targetDir').value.trim()) {
        await inspectProject();
      }
    } catch (err) {}
  }

  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });
  document.querySelectorAll('#modeGrid .mode-card').forEach((card) => {
    card.addEventListener('click', () => setMode(card.dataset.mode));
  });
  $('catSearch').addEventListener('input', renderCatalogGrid);
  $('btnReloadCatalog').addEventListener('click', loadCatalog);
  $('btnBkSelectAll').addEventListener('click', () => {
    if (selectedBackupIds.size === currentBackups.length) selectedBackupIds.clear();
    else currentBackups.forEach((b) => selectedBackupIds.add(b.id));
    renderBackups(currentBackupTarget, currentBackups);
  });
  $('btnBkDeleteSelected').addEventListener('click', () => {
    deleteBackups(currentBackupTarget, Array.from(selectedBackupIds));
  });
  $('btnRemoteCheck').addEventListener('click', () => checkRemoteUpdate(true));
  $('btnDlZip').addEventListener('click', () => triggerDownload(Array.from(selectedIds), 'zip'));
  $('btnDlBridge').addEventListener('click', () => triggerDownload(Array.from(selectedIds), 'bridge'));
  $('btnShowSnippet').addEventListener('click', () => openSnippetModal(Array.from(selectedIds)));
  $('btnClearSel').addEventListener('click', () => { selectedIds.clear(); renderCatalogGrid(); updateSelBar(); });
  $('btnCloseSnip').addEventListener('click', () => $('snippetDialog').close());
  if (window.azuBindExpandToggle) {
    window.azuBindExpandToggle({ btn: 'btnExpandResult', target: 'applyResultLog' });
    window.azuBindExpandToggle({
      btn: 'btnExpandSnip', target: 'snipCode',
      onChange: (exp) => { const d = $('snippetDialog'); if (d) d.classList.toggle('wide', exp); },
    });
  }
  $('btnCopySnip').addEventListener('click', () => {
    window.azuCopyWithReset('btnCopySnip', $('snipCode').textContent, {
      copiedText: azuT('slib.copied', 'Copied'),
      failedText: azuT('common.shared.copy_failed', 'Copy failed'),
      resetText: azuT('common.shared.copy_code', 'Copy Code'),
    });
  });
  window.azuBindBrowseFolder($('btnBrowseDir'), $('targetDir'), inspectProject);
  $('btnInspectProject').addEventListener('click', inspectProject);
  $('btnPresetPure').addEventListener('click', () => {
    attachSelected.clear();
    ['atomic_io', 'json_utils', 'build_cache', 'markdown_code', 'path_utils'].forEach((id) => attachSelected.add(id));
    renderAttachModGrid();
  });
  $('btnPresetCore').addEventListener('click', () => {
    attachSelected.clear();
    (catalogData.items || []).filter((i) => i.pack === 'core' && (i.available || i.partial)).forEach((i) => attachSelected.add(i.id));
    renderAttachModGrid();
  });
  $('btnPresetAll').addEventListener('click', () => {
    attachSelected.clear();
    (catalogData.items || []).filter((i) => i.available || i.partial).forEach((i) => attachSelected.add(i.id));
    renderAttachModGrid();
  });
  $('btnPresetNone').addEventListener('click', () => { attachSelected.clear(); renderAttachModGrid(); });
  $('btnAttachSnippet').addEventListener('click', () => openSnippetModal(Array.from(attachSelected)));
  $('btnPreviewApply').addEventListener('click', () => previewAndApplyProject());
  $('btnCopyResult')?.addEventListener('click', () => {
    const pre = $('applyResultLog');
    if (typeof window.azuCopyTerminalOutput === 'function') window.azuCopyTerminalOutput(pre ? pre.textContent : '', $('btnCopyResult'));
    else if (typeof window.azuCopyTextWithToast === 'function') window.azuCopyTextWithToast(pre ? pre.textContent : '');
  });
  $('btnCloseResult').addEventListener('click', () => { $('applyResultCard').style.display = 'none'; lastApplyRenderer = null; });
  $('btnCheckAll').addEventListener('click', checkAllProjects);
  $('btnSyncAll').addEventListener('click', previewAllSync);
  if ($('btnBatchSyncWiz')) $('btnBatchSyncWiz').addEventListener('click', openBatchSyncWizard);

  window.addEventListener('azu:langchange', () => {
    renderCategoryPills();
    renderCatalogGrid();
    renderAttachModGrid();
    updateSelBar();
    if (lastInspectedInfo) {
      renderProjectBanner(lastInspectedInfo);
      renderBackups(lastInspectedInfo.target_dir, lastInspectedInfo.backups || []);
    }
    if (lastUpdatesData) renderUpdatesTable(lastUpdatesData);
    if (lastApplyRenderer && $('applyResultCard').style.display !== 'none') showApplyResult(lastApplyRenderer);
    if (lastRemoteData) renderRemoteBanner(lastRemoteData);
  });


  // === Keyboard Navigation (Roving Tab + 2D Arrow Grid + Enter/Space) ===
  function _focusRoving(list, target) {
    if (!target) return;
    list.forEach((el) => { el.tabIndex = el === target ? 0 : -1; });
    target.focus({ preventScroll: true });
    if (typeof window.azuScrollCardIntoView === 'function') {
      window.azuScrollCardIntoView(null, target, { align: 'nearest', padTop: 12, instant: true, sync: true });
    } else if (typeof target.scrollIntoView === 'function') {
      target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  }
  function _findGridNeighbor(items, curIdx, key) {
    if (!items.length || curIdx < 0) return null;
    if (key === 'Home') return items[0];
    if (key === 'End') return items[items.length - 1];
    if (key === 'ArrowRight') return items[Math.min(items.length - 1, curIdx + 1)];
    if (key === 'ArrowLeft') return items[Math.max(0, curIdx - 1)];
    const curRect = items[curIdx].getBoundingClientRect();
    const curCx = (curRect.left + curRect.right) / 2;
    const isDown = key === 'ArrowDown';
    const candidates = [];
    for (let i = 0; i < items.length; i++) {
      if (i === curIdx) continue;
      const r = items[i].getBoundingClientRect();
      if (isDown ? (r.top >= curRect.bottom - 6) : (r.bottom <= curRect.top + 6)) {
        candidates.push({ el: items[i], dy: isDown ? (r.top - curRect.bottom) : (curRect.top - r.bottom), dx: Math.abs(((r.left + r.right) / 2) - curCx) });
      }
    }
    if (!candidates.length) return null;
    const minDy = Math.min.apply(null, candidates.map((c) => c.dy));
    const sameRow = candidates.filter((c) => Math.abs(c.dy - minDy) <= 18);
    sameRow.sort((a, b) => a.dx - b.dx);
    return sameRow[0].el;
  }
  function _focusActiveTabBtn() {
    const tabs = Array.from(document.querySelectorAll('.tab-btn'));
    const cur = tabs.find((b) => b.dataset.tab === activeTabId) || tabs[0];
    _focusRoving(tabs, cur);
  }
  function _focusActivePanelEntry() {
    if (activeTabId === 'catalog') {
      const pills = Array.from(document.querySelectorAll('#catPills .cat-pill'));
      const cur = pills.find((b) => b.classList.contains('active')) || pills[0];
      if (cur) { _focusRoving(pills, cur); return; }
      const firstCard = document.querySelector('#catalogGrid .mod-card');
      if (firstCard) _focusRoving(Array.from(document.querySelectorAll('#catalogGrid .mod-card')), firstCard);
    } else if (activeTabId === 'attach') {
      const modes = Array.from(document.querySelectorAll('#modeGrid .mode-card'));
      const cur = modes.find((m) => m.classList.contains('active')) || modes[0];
      if (cur) _focusRoving(modes, cur);
    } else if (activeTabId === 'updates') {
      const rows = Array.from(document.querySelectorAll('#updatesTbody tr[tabindex]'));
      if (rows.length) _focusRoving(rows, rows[0]);
      else if ($('btnCheckAll')) $('btnCheckAll').focus();
    }
  }
  function _toggleModCardSelection(card) {
    const chk = card && card.querySelector('.mod-chk');
    if (!chk || chk.disabled) return;
    chk.checked = !chk.checked;
    chk.dispatchEvent(new Event('change', { bubbles: true }));
  }

  $('catSearch').addEventListener('keydown', (e) => {
    if (window.azuIsComposing(e) || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'ArrowDown') {
      const cards = Array.from(document.querySelectorAll('#catalogGrid .mod-card'));
      if (cards.length) { e.preventDefault(); _focusRoving(cards, cards[0]); }
    } else if (e.key === 'Escape' && $('catSearch').value) {
      e.preventDefault();
      $('catSearch').value = '';
      renderCatalogGrid();
    }
  });

  document.addEventListener('keydown', (e) => {
    if (window.azuIsComposing(e) || e.ctrlKey || e.metaKey || e.altKey) return;
    const dlg = $('snippetDialog');
    if (dlg && dlg.open) return;
    if (document.querySelector('.azu-diff-backdrop, .guide-backdrop.open')) return;

    const active = document.activeElement;
    const tag = (active && active.tagName || '').toUpperCase();
    const isTextField = (tag === 'INPUT' && active.type !== 'checkbox' && active.type !== 'radio') || tag === 'TEXTAREA' || tag === 'SELECT' || (active && active.isContentEditable);
    if (isTextField) return;

    // Quick main-tab cycling via [ / ] or Shift+ArrowLeft / Shift+ArrowRight
    if (e.key === '[' || e.key === ']' || (e.shiftKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight'))) {
      const tabs = Array.from(document.querySelectorAll('.tab-btn'));
      if (!tabs.length) return;
      const curIdx = Math.max(0, tabs.findIndex((b) => b.dataset.tab === activeTabId));
      const step = (e.key === '[' || e.key === 'ArrowLeft') ? -1 : 1;
      const next = tabs[(curIdx + step + tabs.length) % tabs.length];
      e.preventDefault();
      switchTab(next.dataset.tab);
      _focusRoving(tabs, next);
      return;
    }

    const isNavKey = e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'ArrowUp' || e.key === 'ArrowDown' || e.key === 'Home' || e.key === 'End';
    const isActKey = e.key === 'Enter' || e.key === ' ';

    const isHorizKey = e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'Home' || e.key === 'End';

    // Zone 1: Main .tab-bar
    if (active && active.classList && active.classList.contains('tab-btn')) {
      const tabs = Array.from(document.querySelectorAll('.tab-btn'));
      if (isHorizKey) {
        const nextIdx = window.azuNextRovingIndex(tabs.length, tabs.indexOf(active), e.key, true);
        if (nextIdx >= 0) {
          e.preventDefault();
          const nextBtn = tabs[nextIdx];
          switchTab(nextBtn.dataset.tab);
          _focusRoving(tabs, nextBtn);
        }
        return;
      }
      if (e.key === 'ArrowDown' || isActKey) {
        e.preventDefault();
        if (active.dataset.tab !== activeTabId) switchTab(active.dataset.tab);
        _focusActivePanelEntry();
        return;
      }
    }

    // Zone 2 (Catalog): #catPills
    if (active && active.classList && active.classList.contains('cat-pill')) {
      const pills = Array.from(document.querySelectorAll('#catPills .cat-pill'));
      if (isHorizKey) {
        const nextIdx = window.azuNextRovingIndex(pills.length, pills.indexOf(active), e.key, true);
        if (nextIdx >= 0) { e.preventDefault(); _focusRoving(pills, pills[nextIdx]); }
        return;
      }
      if (isActKey) {
        e.preventDefault();
        const targetCat = active.dataset.cat;
        activeCategory = targetCat;
        renderCategoryPills();
        renderCatalogGrid();
        const refreshed = Array.from(document.querySelectorAll('#catPills .cat-pill'));
        const hit = refreshed.find((b) => b.dataset.cat === targetCat) || refreshed[0];
        _focusRoving(refreshed, hit);
        return;
      }
      if (e.key === 'ArrowUp') { e.preventDefault(); _focusActiveTabBtn(); return; }
      if (e.key === 'ArrowDown') {
        const cards = Array.from(document.querySelectorAll('#catalogGrid .mod-card'));
        if (cards.length) { e.preventDefault(); _focusRoving(cards, cards[0]); }
        return;
      }
    }

    // Zone 3 (Catalog): #catalogGrid .mod-card (including inner .mod-chk for arrow keys)
    const modCard = active && active.classList
      ? (active.classList.contains('mod-card') ? active : (active.classList.contains('mod-chk') ? active.closest('.mod-card') : null))
      : null;
    if (modCard) {
      const cards = Array.from(document.querySelectorAll('#catalogGrid .mod-card'));
      const curIdx = cards.indexOf(modCard);
      const onInnerChk = active !== modCard;
      if (isNavKey) {
        e.preventDefault();
        const target = _findGridNeighbor(cards, curIdx, e.key);
        if (target) {
          _focusRoving(cards, target);
        } else if (e.key === 'ArrowUp') {
          const pills = Array.from(document.querySelectorAll('#catPills .cat-pill'));
          const curPill = pills.find((b) => b.classList.contains('active')) || pills[0];
          if (curPill) _focusRoving(pills, curPill);
          else _focusActiveTabBtn();
        }
        return;
      }
      if ((isActKey && !onInnerChk) || (e.key === 'Enter' && onInnerChk)) {
        e.preventDefault();
        _toggleModCardSelection(modCard);
        return;
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        const pills = Array.from(document.querySelectorAll('#catPills .cat-pill'));
        const curPill = pills.find((b) => b.classList.contains('active')) || pills[0];
        if (curPill) _focusRoving(pills, curPill);
        return;
      }
    }

    // Zone 2 (Attach): #modeGrid .mode-card
    if (active && active.classList && active.classList.contains('mode-card')) {
      const modes = Array.from(document.querySelectorAll('#modeGrid .mode-card'));
      if (isHorizKey) {
        const nextIdx = window.azuNextRovingIndex(modes.length, modes.indexOf(active), e.key, true);
        if (nextIdx >= 0) { e.preventDefault(); _focusRoving(modes, modes[nextIdx]); }
        return;
      }
      if (isActKey) { e.preventDefault(); setMode(active.dataset.mode); _focusRoving(modes, active); return; }
      if (e.key === 'ArrowUp') { e.preventDefault(); _focusActiveTabBtn(); return; }
      if (e.key === 'ArrowDown') {
        const chks = Array.from(document.querySelectorAll('#attachModGrid .chk-box'));
        if (chks.length) { e.preventDefault(); _focusRoving(chks, chks[0]); }
        return;
      }
    }

    // Zone 3 (Attach): #attachModGrid .chk-box (including inner .att-chk)
    const chkBox = active && active.classList
      ? (active.classList.contains('chk-box') ? active : (active.classList.contains('att-chk') ? active.closest('.chk-box') : null))
      : null;
    if (chkBox) {
      const chks = Array.from(document.querySelectorAll('#attachModGrid .chk-box'));
      const curIdx = chks.indexOf(chkBox);
      const onInnerChk = active !== chkBox;
      if (isNavKey) {
        e.preventDefault();
        const target = _findGridNeighbor(chks, curIdx, e.key);
        if (target) {
          _focusRoving(chks, target);
        } else if (e.key === 'ArrowUp') {
          const modes = Array.from(document.querySelectorAll('#modeGrid .mode-card'));
          const curMode = modes.find((m) => m.classList.contains('active')) || modes[0];
          if (curMode) _focusRoving(modes, curMode);
        }
        return;
      }
      if ((isActKey && !onInnerChk) || (e.key === 'Enter' && onInnerChk)) {
        e.preventDefault();
        const inp = chkBox.querySelector('.att-chk');
        if (inp && !inp.disabled) {
          inp.checked = !inp.checked;
          inp.dispatchEvent(new Event('change', { bubbles: true }));
        }
        return;
      }
    }

    // Zone 2 (Updates): #updatesTbody tr
    if (active && active.tagName === 'TR' && active.closest && active.closest('#updatesTbody')) {
      const rows = Array.from(document.querySelectorAll('#updatesTbody tr[tabindex]'));
      const curIdx = rows.indexOf(active);
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Home' || e.key === 'End') {
        e.preventDefault();
        if (e.key === 'ArrowUp' && curIdx <= 0) { _focusActiveTabBtn(); return; }
        const nextIdx = window.azuNextRovingIndex(rows.length, curIdx, e.key, false);
        if (nextIdx >= 0) _focusRoving(rows, rows[nextIdx]);
        return;
      }
      if (e.key === 'Enter') {
        const cfgBtn = active.querySelector('.act-open-proj');
        if (cfgBtn) { e.preventDefault(); cfgBtn.click(); }
        return;
      }
    }

    // Global entry when focus is on document.body (no specific button focused yet)
    if (isNavKey && (!active || active === document.body || active === document.documentElement)) {
      e.preventDefault();
      if (e.key === 'ArrowDown') _focusActivePanelEntry();
      else _focusActiveTabBtn();
    }
  });

  hydrate(document);
  if (typeof window.azuApplyI18n === 'function') window.azuApplyI18n(document.body);
  loadCatalog();
  initProjectContext();
})();
