// === Central Local Backup Manager Modal ===
(function () {
  let _bkItems = [];
  let _bkTotalSize = 0;
  let _canTrash = false;
  let _preferTrash = true;
  let _bkTargetDir = '';
  const _fmtBytes = (n) => (window.azuFmtSize ? window.azuFmtSize(n) : String(n || 0) + ' B');
  const modal = document.getElementById('backup-modal');
  const tbody = document.getElementById('bk-tbody');
  const sumEl = document.getElementById('bk-summary');
  const warnEl = document.getElementById('bk-warn-banner');
  const repoBar = document.getElementById('bk-repo-bar');
  const repoSel = document.getElementById('bk-repo-select');
  const bkRepoMenu = typeof window.hubBindSelectMenu === 'function'
    ? window.hubBindSelectMenu(
        repoSel,
        document.getElementById('bk-repo-wrap'),
        document.getElementById('bk-repo-btn'),
        document.getElementById('bk-repo-pop'),
        document.getElementById('bk-repo-label'),
        { align: 'left', fixed: true }
      )
    : { sync: () => {} };
  const delSelBtn = document.getElementById('bk-del-sel-btn');
  const delAllBtn = document.getElementById('bk-del-all-btn');
  const pruneBtn = document.getElementById('bk-prune-btn');
  const chkAll = document.getElementById('bk-chk-all');

  async function confirmBackupDelete(buildMsg) {
    let toTrash = Boolean(_canTrash && _preferTrash);
    const ok = await window.azuConfirm(buildMsg(toTrash), {
      danger: true,
      checkbox: _canTrash ? {
        label: azuT('hub.modals.bk_trash_label', '移至資源回收筒（Windows）'),
        checked: toTrash,
        onChange: (checked, ctx) => {
          toTrash = checked;
          _preferTrash = checked;
          ctx.setMessage(buildMsg(checked));
        },
      } : undefined,
    });
    return { ok: Boolean(ok), useTrash: Boolean(_canTrash && toTrash) };
  }

  function updateWarnBanner() {
    if (_canTrash) {
      warnEl.style.background = 'var(--warn-soft)';
      warnEl.style.borderColor = 'var(--warn-border)';
      warnEl.style.color = 'var(--warn)';
      warnEl.textContent = azuT('hub.ui.tip_on_windows_deleting_a', '提示：在 Windows 上刪除備份時，可在確認視窗中選擇移至資源回收筒（可還原）或永久刪除。');
    } else {
      warnEl.style.background = 'var(--err-soft)';
      warnEl.style.borderColor = 'var(--err-border)';
      warnEl.style.color = 'var(--err)';
      warnEl.textContent = azuT('hub.modals.bk_warn_perm', '警告：移除備份會直接從硬碟永久刪除（不會進入資源回收筒），且無法復原！請確認後再操作。');
    }
  }

  function updateBkBtns() {
    const cnt = tbody.querySelectorAll('.bk-chk:checked').length;
    delSelBtn.disabled = cnt === 0;
    delSelBtn.textContent = cnt > 0 ? azuT('hub.modals.bk_remove_selected_cnt', { count: cnt }, '移除已勾選 ({count})') : azuT('hub.modals.bk_remove_selected', '移除已勾選');
    delAllBtn.disabled = _bkItems.length === 0;
    if (pruneBtn) pruneBtn.disabled = _bkItems.length === 0;
    updateWarnBanner();
  }

  function renderBkList(items, totalSize, canTrash) {
    _bkItems = items || [];
    _bkTotalSize = Number(totalSize || 0);
    if (typeof canTrash === 'boolean') _canTrash = canTrash;
    sumEl.textContent = azuT('hub.modals.bk_summary', { count: _bkItems.length, size: _fmtBytes(totalSize || 0) }, '共 {count} 筆備份（合計 {size}）');
    if (!_bkItems.length) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:18px;">${esc(azuT('hub.modals.bk_empty', '目前沒有可清理的本機備份。'))}</td></tr>`;
      chkAll.checked = false;
      updateBkBtns();
      return;
    }
    tbody.innerHTML = _bkItems.map(it => {
      const samples = Array.isArray(it.sample_files) ? it.sample_files : [];
      const fc = Number(it.files || samples.length || 0);
      const previewTxt = samples.length
        ? `<div style="font-size:11px;color:var(--muted);margin-top:2px;">${esc(azuT('hub.modals.bk_files_prefix', { count: fc }, '{count} 個檔案：') + samples.slice(0, 3).join(', ') + (fc > 3 ? ' …' : ''))}</div>`
        : '';
      const actCell = it.restorable
        ? `<button type="button" class="azu-btn xs primary bk-restore-btn" data-rel="${esc(it.rel_path)}" title="${esc(azuT('hub.modals.bk_restore_title', '從此備份還原檔案至專案'))}">${esc(azuT('common.shared.restore', '還原'))}</button>`
        : `<span style="color:var(--muted);font-size:11px;">—</span>`;
      return `
      <tr style="border-top:1px solid var(--border);">
        <td style="padding:6px 8px;text-align:center;"><input type="checkbox" class="bk-chk" data-rel="${esc(it.rel_path)}" data-size="${it.size}" /></td>
        <td style="padding:6px 8px;font-family:var(--font-mono,monospace);word-break:break-all;"><div>${esc(it.rel_path)}</div>${previewTxt}</td>
        <td style="padding:6px 8px;text-align:right;white-space:nowrap;">${_fmtBytes(it.size)}</td>
        <td style="padding:6px 8px;color:var(--muted);white-space:nowrap;">${esc(it.modified)}</td>
        <td style="padding:6px 8px;text-align:center;white-space:nowrap;">${actCell}</td>
      </tr>`;
    }).join('');
    tbody.querySelectorAll('.bk-chk').forEach(c => c.addEventListener('change', updateBkBtns));
    tbody.querySelectorAll('.bk-restore-btn').forEach(b => b.addEventListener('click', () => doRestoreBackup(b.dataset.rel || '', b)));
    chkAll.checked = false;
    updateBkBtns();
  }

  function renderBkRepos(repos, activePath) {
    if (!repoBar || !repoSel) return;
    const list = Array.isArray(repos) ? repos : [];
    if (list.length <= 1) {
      repoBar.style.display = 'none';
      return;
    }
    repoBar.style.display = 'flex';
    const curTag = azuT('hub.modals.bk_current_proj_tag', '（目前專案）');
    repoSel.innerHTML = list.map((r) => {
      const lbl = `${r.name}${r.is_current ? curTag : ''} — ${r.path}`;
      return `<option value="${esc(r.path)}">${esc(lbl)}</option>`;
    }).join('');
    if (activePath && list.some((r) => r.path === activePath)) {
      repoSel.value = activePath;
      _bkTargetDir = activePath;
    }
    bkRepoMenu.sync();
  }

  async function loadBkList() {
    sumEl.textContent = azuT('hub.modals.bk_loading', '正在讀取備份清單…');
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--accent);padding:16px;">${esc(azuT('hub.modals.bk_scanning', '正在掃描備份目錄…'))}</td></tr>`;
    try {
      let d;
      try {
        const qs = _bkTargetDir ? ('?target_dir=' + encodeURIComponent(_bkTargetDir)) : '';
        d = await api('/api/hub/backups' + qs);
      } catch (firstErr) {
        if (!_bkTargetDir) throw firstErr;
        _bkTargetDir = '';
        d = await api('/api/hub/backups');
      }
      if (d.target_dir) _bkTargetDir = d.target_dir;
      renderBkRepos(d.repos, d.target_dir);
      renderBkList(d.items || [], d.total_size || 0, Boolean(d.can_trash));
    } catch (e) {
      sumEl.textContent = azuT('hub.modals.bk_load_failed', '讀取備份失敗');
      hubToast(e.message || azuT('hub.modals.bk_load_failed', '讀取備份失敗'), true);
    }
  }

  async function doRestoreBackup(rel, btnEl) {
    if (!rel) return;
    const item = _bkItems.find(x => x.rel_path === rel) || {};
    const samples = Array.isArray(item.sample_files) ? item.sample_files : [];
    const fc = Number(item.files || samples.length || 0);
    const lines = [
      azuT('hub.modals.bk_restore_confirm', '確定要從此備份還原檔案並覆寫專案目前內容嗎？（備份本身會保留）'),
      rel,
    ];
    if (samples.length) {
      lines.push(azuT('hub.modals.bk_includes_files', '包含檔案：') + samples.slice(0, 6).join(', ') + (fc > 6 ? ' …' : ''));
    }
    if (!(await window.azuConfirm(lines.join('\n')))) return;
    if (btnEl) btnEl.disabled = true;
    try {
      const payload = { rel_path: rel };
      if (_bkTargetDir) payload.target_dir = _bkTargetDir;
      const d = await api('/api/hub/restore-backup', 'POST', payload);
      if (!d || !d.ok) {
        hubToast((d && d.error) || azuT('hub.modals.bk_restore_failed', '還原備份失敗'), true);
        return;
      }
      const listPreview = Array.isArray(d.restored_files) ? d.restored_files.slice(0, 3).join(', ') : '';
      hubToast(azuT('hub.modals.bk_restored_toast', { count: d.count || 0 }, '已從備份還原 {count} 個檔案') + (listPreview ? `（${listPreview}${(d.count || 0) > 3 ? ' …' : ''}）` : ''));
    } catch (e) {
      hubToast(e.message || azuT('hub.modals.bk_restore_failed', '還原備份失敗'), true);
    } finally {
      if (btnEl) btnEl.disabled = false;
    }
  }

  async function doDeleteBackups(rels, totalBytes) {
    if (!rels.length) return;
    const { ok, useTrash: toTrash } = await confirmBackupDelete((useTrash) => (useTrash
      ? azuT('hub.modals.bk_trash_confirm', { count: rels.length, size: _fmtBytes(totalBytes) }, '警告：確定要將 {count} 筆備份（共 {size}）移至 Windows 資源回收筒嗎？')
      : azuT('hub.modals.bk_perm_confirm', { count: rels.length, size: _fmtBytes(totalBytes) }, '警告：即將永久刪除 {count} 筆備份（共 {size}），不會進入資源回收筒且無法復原！確定要繼續嗎？')));
    if (!ok) return;
    delSelBtn.disabled = true;
    delAllBtn.disabled = true;
    try {
      const payload = { rel_paths: rels, use_trash: toTrash };
      if (_bkTargetDir) payload.target_dir = _bkTargetDir;
      const d = await api('/api/hub/delete-backups', 'POST', payload);
      renderBkList(d.remaining || [], d.total_size || 0, typeof d.can_trash === 'boolean' ? d.can_trash : _canTrash);
      if (!d.ok && d.error) {
        hubToast(d.error, true);
      } else if (d.trashed) {
        hubToast(azuT('hub.modals.bk_trashed_toast', { count: d.count, size: _fmtBytes(d.freed_bytes || 0) }, '已將 {count} 筆備份移至資源回收筒（{size}）'));
      } else {
        hubToast(azuT('hub.modals.bk_deleted_toast', { count: d.count, size: _fmtBytes(d.freed_bytes || 0) }, '已永久刪除 {count} 筆備份（釋放 {size}）'));
      }
    } catch (e) {
      hubToast(e.message || azuT('hub.modals.bk_delete_failed', '刪除備份失敗'), true);
      updateBkBtns();
    }
  }

  const tabBk = document.getElementById('bk-tab-backups');
  const tabSt = document.getElementById('bk-tab-storage');
  const paneBk = document.getElementById('bk-pane-backups');
  const paneSt = document.getElementById('bk-pane-storage');
  const stSum = document.getElementById('st-summary');
  const stList = document.getElementById('st-list');
  const stLog = document.getElementById('st-log');
  const stCleanBtn = document.getElementById('st-clean-btn');
  const stCopyBtn = document.getElementById('st-copy-btn');
  let _bkTab = 'backups';

  function switchBkTab(tab) {
    _bkTab = tab === 'storage' ? 'storage' : 'backups';
    if (paneBk) paneBk.style.display = _bkTab === 'backups' ? 'flex' : 'none';
    if (paneSt) paneSt.style.display = _bkTab === 'storage' ? 'flex' : 'none';
    if (tabBk) tabBk.classList.toggle('active', _bkTab === 'backups');
    if (tabSt) tabSt.classList.toggle('active', _bkTab === 'storage');
    if (_bkTab === 'storage') loadStorageScan();
    else loadBkList();
  }

  function updateStBtn() {
    if (!stCleanBtn || !stList) return;
    const checked = stList.querySelectorAll('.st-chk:checked').length;
    stCleanBtn.disabled = checked === 0;
  }

  function renderStorageScan(d) {
    if (!stList || !stSum) return;
    const cats = Array.isArray(d.categories) ? d.categories : [];
    stSum.textContent = azuT('hub.modals.st_summary', { cache: _fmtBytes(d.total_reclaimable_bytes || 0), backup: _fmtBytes(d.total_backup_bytes || 0) }, '可清理快取共 {cache}，本機備份佔用 {backup}');
    stList.innerHTML = cats.map((c) => {
      const hasItems = (c.dir_count || 0) > 0 || (c.file_count || 0) > 0;
      const chk = c.cleanable
        ? `<input type="checkbox" class="st-chk" value="${esc(c.id)}" ${hasItems && c.id === 'pycache' ? 'checked' : ''} ${hasItems ? '' : 'disabled'} />`
        : `<span class="pill" style="font-size:10.5px;">${esc(azuT('hub.modals.st_backup_tab_pill', '備份分頁管理'))}</span>`;
      const pathsPreview = (c.paths && c.paths.length)
        ? `<div style="font-size:11px;color:var(--muted);font-family:var(--font-mono);margin-top:4px;word-break:break-all;">${esc(c.paths.slice(0, 6).join(', '))}${c.paths.length > 6 ? ` (+${c.paths.length - 6})` : ''}</div>`
        : '';
      return `<label style="display:flex;align-items:flex-start;justify-content:space-between;gap:10px;padding:9px 11px;border:1px solid var(--border);border-radius:8px;background:var(--panel-2);cursor:${c.cleanable && hasItems ? 'pointer' : 'default'};">
        <div style="display:flex;align-items:flex-start;gap:8px;flex:1;min-width:0;">
          <div style="padding-top:2px;">${chk}</div>
          <div style="min-width:0;">
            <div style="font-size:12.5px;font-weight:600;">${esc(c.label)}</div>
            <div style="font-size:11.5px;color:var(--muted);">${esc(azuT('hub.modals.st_dir_file_count', { dirs: c.dir_count || 0, files: c.file_count || 0 }, '{dirs} 個目錄 / {files} 個檔案'))}</div>
            ${pathsPreview}
          </div>
        </div>
        <div style="font-family:var(--font-mono);font-size:12px;font-weight:600;white-space:nowrap;color:${hasItems ? 'var(--text)' : 'var(--muted)'};">${_fmtBytes(c.bytes || 0)}</div>
      </label>`;
    }).join('');
    stList.querySelectorAll('.st-chk').forEach(el => el.addEventListener('change', updateStBtn));
    updateStBtn();
  }

  async function loadStorageScan() {
    if (!stSum || !stList) return;
    stSum.textContent = azuT('hub.modals.st_scanning', '正在掃描暫存與快取空間…');
    if (stLog) { stLog.style.display = 'none'; stLog.textContent = ''; }
    if (stCopyBtn) stCopyBtn.style.display = 'none';
    try {
      const qs = _bkTargetDir ? ('?target_dir=' + encodeURIComponent(_bkTargetDir)) : '';
      const d = await api('/api/hub/storage-scan' + qs);
      if (d.target_dir) _bkTargetDir = d.target_dir;
      renderBkRepos(d.repos, d.target_dir);
      renderStorageScan(d);
    } catch (e) {
      stSum.textContent = azuT('hub.modals.st_scan_failed', '掃描空間失敗');
      hubToast(e.message || azuT('hub.modals.st_scan_failed', '掃描空間失敗'), true);
    }
  }

  async function runStorageClean(dryRun) {
    if (!stList) return;
    const cats = Array.from(stList.querySelectorAll('.st-chk:checked')).map(el => el.value);
    if (!cats.length) return;
    if (!dryRun) {
      const ok = await window.azuConfirm(azuT('hub.modals.st_clean_confirm', '確定要清理已勾選的快取與建置暫存目錄嗎？（備份目錄不會受影響）'), { danger: true });
      if (!ok) return;
    }
    try {
      const payload = { categories: cats, dry_run: !!dryRun };
      if (_bkTargetDir) payload.target_dir = _bkTargetDir;
      const d = await api('/api/hub/storage-clean', 'POST', payload);
      if (d.scan) renderStorageScan(d.scan);
      if (stLog) {
        const lines = (d.removed || []).length
          ? (d.removed || []).map(x => (dryRun ? '[DRY-RUN] ' : '[REMOVED] ') + x)
          : [azuT('hub.modals.st_nothing_to_clean', '沒有需要清理的項目。')];
        stLog.textContent = lines.join('\n');
        stLog.style.display = 'block';
        if (stCopyBtn) stCopyBtn.style.display = '';
      }
      const msg = dryRun
        ? azuT('hub.modals.st_dryrun_toast', { count: d.removed_count || 0, size: _fmtBytes(d.reclaimed_bytes || 0) }, '模擬預覽：預計可清理 {count} 個項目（{size}）')
        : azuT('hub.modals.st_cleaned_toast', { count: d.removed_count || 0, size: _fmtBytes(d.reclaimed_bytes || 0) }, '已清理 {count} 個快取項目，釋放 {size}');
      hubToast(msg, !d.ok);
    } catch (e) {
      hubToast(e.message || azuT('hub.modals.st_clean_failed', '清理快取失敗'), true);
    }
  }

  window.openHubBackupsModal = function openHubBackupsModal(targetDir, tab) {
    if (typeof targetDir === 'string') _bkTargetDir = targetDir;
    modal.style.display = 'flex';
    modal.classList.add('open');
    switchBkTab(tab || 'backups');
  };

  if (tabBk) tabBk.addEventListener('click', () => switchBkTab('backups'));
  if (tabSt) tabSt.addEventListener('click', () => switchBkTab('storage'));
  const stRef = document.getElementById('st-refresh-btn');
  const stDry = document.getElementById('st-dryrun-btn');
  if (stRef) stRef.addEventListener('click', loadStorageScan);
  if (stDry) stDry.addEventListener('click', () => runStorageClean(true));
  if (stCleanBtn) stCleanBtn.addEventListener('click', () => runStorageClean(false));
  if (stCopyBtn) stCopyBtn.addEventListener('click', () => {
    if (typeof window.azuCopyTerminalOutput === 'function') window.azuCopyTerminalOutput(stLog ? stLog.textContent : '', stCopyBtn, { onNotify: (m, err) => hubToast(m, err) });
  });
  const stOpenUserBtn = document.getElementById('st-open-userdata-btn');
  if (stOpenUserBtn) stOpenUserBtn.addEventListener('click', async () => {
    stOpenUserBtn.disabled = true;
    try {
      const d = await api('/api/hub/open-user-data', 'POST', {});
      hubToast(d.ok ? azuT('hub.modals.userdata_opened', { path: d.path || '' }, '已開啟使用者資料夾：{path}') : azuT('hub.modals.userdata_open_failed', '無法開啟使用者資料夾'), !d.ok);
    } catch (e) {
      hubToast(e.message || azuT('hub.modals.userdata_open_failed', '無法開啟使用者資料夾'), true);
    } finally {
      stOpenUserBtn.disabled = false;
    }
  });
  const stClearMemBtn = document.getElementById('st-clear-browser-mem-btn');
  if (stClearMemBtn) stClearMemBtn.addEventListener('click', async () => {
    if (!(await window.azuConfirm(azuT('hub.modals.browser_mem_confirm', '確定要清除瀏覽器中的 AzuWorkflows 記憶（主題、語言、偏好與快取狀態）嗎？這不會刪除本機檔案或專案設定。'), { danger: true }))) return;
    const removed = typeof window.azuClearBrowserMemory === 'function' ? window.azuClearBrowserMemory() : 0;
    hubToast(removed ? azuT('hub.modals.browser_mem_cleared', { count: removed }, '已清除瀏覽器記憶，重新整理頁面後生效 ({count})') : azuT('hub.modals.browser_mem_empty', '目前沒有可清除的瀏覽器記憶'));
  });

  const openBtn = document.getElementById('hub-backups-btn');
  const closeBk = () => { modal.classList.remove('open'); modal.style.display = 'none'; };
  if (openBtn) openBtn.addEventListener('click', () => { modal.style.display = 'flex'; modal.classList.add('open'); switchBkTab(_bkTab); });
  document.getElementById('bk-close-btn').addEventListener('click', closeBk);
  modal.addEventListener('click', (e) => { if (e.target === modal) closeBk(); });
  document.getElementById('bk-refresh-btn').addEventListener('click', loadBkList);
  if (repoSel) repoSel.addEventListener('change', () => { _bkTargetDir = repoSel.value || ''; if (_bkTab === 'storage') loadStorageScan(); else loadBkList(); });
  chkAll.addEventListener('change', (e) => {
    tbody.querySelectorAll('.bk-chk').forEach(c => { c.checked = e.target.checked; });
    updateBkBtns();
  });
  delSelBtn.addEventListener('click', () => {
    const chks = Array.from(tbody.querySelectorAll('.bk-chk:checked'));
    doDeleteBackups(chks.map(c => c.dataset.rel), chks.reduce((a, c) => a + Number(c.dataset.size || 0), 0));
  });
  if (pruneBtn) pruneBtn.addEventListener('click', async () => {
    const { ok, useTrash: toTrash } = await confirmBackupDelete((useTrash) => (useTrash
      ? azuT('hub.modals.bk_prune30_trash_confirm', '確定要將 30 天前的舊備份移至 Windows 資源回收筒嗎？')
      : azuT('hub.modals.bk_prune30_perm_confirm', '警告：確定要永久刪除 30 天前的舊備份嗎？不會進入資源回收筒且無法復原。')));
    if (!ok) return;
    pruneBtn.disabled = true;
    try {
      const payload = { older_than_days: 30, use_trash: toTrash };
      if (_bkTargetDir) payload.target_dir = _bkTargetDir;
      const d = await api('/api/hub/prune-backups', 'POST', payload);
      renderBkList(d.remaining || [], d.total_size || 0, typeof d.can_trash === 'boolean' ? d.can_trash : _canTrash);
      hubToast(d.count ? azuT('hub.modals.bk_prune30_done', { count: d.count, size: _fmtBytes(d.freed_bytes || 0) }, '已清理 {count} 筆 30 天前舊備份（{size}）') : azuT('hub.modals.bk_prune30_none', '沒有超過 30 天的舊備份'));
    } catch (e) {
      hubToast(e.message || azuT('hub.modals.bk_prune30_failed', '清理舊備份失敗'), true);
      updateBkBtns();
    }
  });
  delAllBtn.addEventListener('click', () => {
    doDeleteBackups(_bkItems.map(i => i.rel_path), _bkItems.reduce((a, i) => a + Number(i.size || 0), 0));
  });
  window.addEventListener('azu:langchange', () => {
    if (!modal || !modal.classList.contains('open')) return;
    renderBkList(_bkItems, _bkTotalSize, _canTrash);
  });
})();

// === Global Theme Palette Modal ===
(function () {
  const modal = document.getElementById('palette-modal');
  if (!modal) return;
  const presetsWrap = document.getElementById('pal-presets');
  const grid = document.getElementById('pal-grid');
  const jsonTa = document.getElementById('pal-json');

  const TOKENS = [
    { key: '--accent', get label() { return azuT('hub.modals.theme_accent', '主要強調色'); }},
    { key: '--bg', get label() { return azuT('hub.modals.theme_bg', '頁面底色'); }},
    { key: '--panel', get label() { return azuT('hub.modals.theme_panel', '面板底色'); }},
    { key: '--syn-h1', get label() { return azuT('hub.modals.theme_syn_h1', '語法 H1 標題'); }},
    { key: '--syn-h2', get label() { return azuT('hub.modals.theme_syn_h2', '語法 H2 小節'); }},
    { key: '--syn-code', get label() { return azuT('hub.modals.theme_syn_code', '語法程式碼'); }},
    { key: '--syn-tag', get label() { return azuT('hub.modals.theme_syn_tag', '語法狀態標籤'); }},
  ];

  const PRESETS = [
    { id: 'default', get name() { return azuT('hub.modals.preset_default', '預設天藍'); }, dot: '#38bdf8', dark: null, light: null },
    {
      id: 'indigo', get name() { return azuT('hub.modals.preset_indigo', '靛紫霓虹'); }, dot: '#818cf8',
      dark: { '--accent': '#818cf8', '--bg': '#07071a', '--panel': '#10102b', '--syn-h1': '#818cf8', '--syn-h2': '#f472b6', '--syn-code': '#34d399', '--syn-tag': '#fbbf24' },
      light: { '--accent': '#4f46e5', '--bg': '#eef0fb', '--panel': '#ffffff', '--syn-h1': '#4338ca', '--syn-h2': '#be185d', '--syn-code': '#047857', '--syn-tag': '#b45309' },
    },
    {
      id: 'emerald', get name() { return azuT('hub.modals.preset_emerald', '翡翠薄荷'); }, dot: '#34d399',
      dark: { '--accent': '#34d399', '--bg': '#03120e', '--panel': '#0a1f1a', '--syn-h1': '#34d399', '--syn-h2': '#38bdf8', '--syn-code': '#a3e635', '--syn-tag': '#facc15' },
      light: { '--accent': '#059669', '--bg': '#ecf7f2', '--panel': '#ffffff', '--syn-h1': '#047857', '--syn-h2': '#0284c7', '--syn-code': '#4d7c0f', '--syn-tag': '#b45309' },
    },
    {
      id: 'rose', get name() { return azuT('hub.modals.preset_rose', '玫瑰石英'); }, dot: '#fb7185',
      dark: { '--accent': '#fb7185', '--bg': '#16070d', '--panel': '#240f18', '--syn-h1': '#fb7185', '--syn-h2': '#c084fc', '--syn-code': '#38bdf8', '--syn-tag': '#fbbf24' },
      light: { '--accent': '#e11d48', '--bg': '#fdf0f3', '--panel': '#ffffff', '--syn-h1': '#be123c', '--syn-h2': '#7e22ce', '--syn-code': '#0369a1', '--syn-tag': '#b45309' },
    },
    {
      id: 'amber', get name() { return azuT('hub.modals.preset_amber', '琥珀暖金'); }, dot: '#f59e0b',
      dark: { '--accent': '#f59e0b', '--bg': '#120d04', '--panel': '#1f1709', '--syn-h1': '#fbbf24', '--syn-h2': '#fb923c', '--syn-code': '#4ade80', '--syn-tag': '#38bdf8' },
      light: { '--accent': '#d97706', '--bg': '#fbf5ea', '--panel': '#ffffff', '--syn-h1': '#b45309', '--syn-h2': '#c2410c', '--syn-code': '#15803d', '--syn-tag': '#0369a1' },
    },
  ];

  function toHex6(val) {
    const s = String(val || '').trim();
    if (/^#[0-9a-fA-F]{6}$/.test(s)) return s.toLowerCase();
    if (/^#[0-9a-fA-F]{3}$/.test(s)) {
      return ('#' + s[1] + s[1] + s[2] + s[2] + s[3] + s[3]).toLowerCase();
    }
    const m = s.match(/^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i);
    if (m) {
      return '#' + [m[1], m[2], m[3]].map(n => Math.max(0, Math.min(255, Number(n))).toString(16).padStart(2, '0')).join('');
    }
    return '#38bdf8';
  }

  function syncUiFromTheme() {
    if (!window.azuTheme) return;
    const ov = window.azuTheme.getOverrides() || {};
    grid.querySelectorAll('[data-pal-key]').forEach((row) => {
      const k = row.dataset.palKey;
      const resolved = toHex6(ov[k] || window.azuTheme.getToken(k));
      const picker = row.querySelector('input[type="color"]');
      const txt = row.querySelector('input[type="text"]');
      if (picker && picker.value !== resolved) picker.value = resolved;
      if (txt && document.activeElement !== txt) txt.value = resolved;
    });
    jsonTa.value = Object.keys(ov).length ? JSON.stringify(ov, null, 2) : '{}';
  }

  function buildRows() {
    presetsWrap.innerHTML = '';
    PRESETS.forEach((p) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn';
      btn.style.cssText = 'display:inline-flex;align-items:center;gap:6px;padding:5px 10px;font-size:12px;';
      btn.innerHTML = `<span style="width:11px;height:11px;border-radius:50%;background:${p.dot};border:1px solid var(--border-strong);display:inline-block;"></span><span>${p.name}</span>`;
      btn.addEventListener('click', () => {
        if (!window.azuTheme) return;
        if (!p.dark && !p.light) {
          window.azuTheme.resetOverrides();
          syncUiFromTheme();
          hubToast(azuT('hub.modals.theme_reset_toast', '已重設為預設主題色盤'));
          return;
        }
        const mode = window.azuTheme.get() === 'light' ? 'light' : 'dark';
        window.azuTheme.resetOverrides(mode);
        window.azuTheme.setOverrides(p[mode], mode);
        syncUiFromTheme();
        hubToast(azuT('hub.modals.theme_preset_applied', { name: p.name }, '已套用預設色盤：{name}'));
      });
      presetsWrap.appendChild(btn);
    });

    grid.innerHTML = '';
    TOKENS.forEach((tk) => {
      const row = document.createElement('div');
      row.dataset.palKey = tk.key;
      row.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel-2);';
      row.innerHTML = `
        <div style="min-width:0;">
          <div style="font-size:12px;font-weight:600;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${tk.label}</div>
          <div style="font-size:10.5px;color:var(--muted);font-family:var(--font-mono);">${tk.key}</div>
        </div>
        <div style="display:inline-flex;align-items:center;gap:5px;flex-shrink:0;">
          <input type="color" aria-label="${tk.key}" style="width:28px;height:26px;padding:0;border:1px solid var(--border-strong);border-radius:5px;background:transparent;cursor:pointer;" />
          <input type="text" maxlength="7" spellcheck="false" style="width:68px;padding:3px 6px;font-size:11px;font-family:var(--font-mono);background:var(--code-bg);color:var(--text);border:1px solid var(--border);border-radius:5px;" />
        </div>`;
      const picker = row.querySelector('input[type="color"]');
      const txt = row.querySelector('input[type="text"]');
      picker.addEventListener('input', () => {
        if (!window.azuTheme) return;
        txt.value = picker.value.toLowerCase();
        const patch = {};
        patch[tk.key] = picker.value.toLowerCase();
        window.azuTheme.setOverrides(patch);
        const ov = window.azuTheme.getOverrides() || {};
        jsonTa.value = JSON.stringify(ov, null, 2);
      });
      txt.addEventListener('change', () => {
        const v = txt.value.trim();
        if (!/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(v)) {
          syncUiFromTheme();
          hubToast(azuT('hub.modals.theme_invalid_hex', '請輸入有效色碼（例如 #38bdf8）'), true);
          return;
        }
        const hex = toHex6(v);
        picker.value = hex;
        txt.value = hex;
        const patch = {};
        patch[tk.key] = hex;
        window.azuTheme.setOverrides(patch);
        const ov = window.azuTheme.getOverrides() || {};
        jsonTa.value = JSON.stringify(ov, null, 2);
      });
      grid.appendChild(row);
    });
  }

  let _palBuilt = false;
  const openBtn = document.getElementById('hub-palette-btn');
  if (openBtn) {
    openBtn.addEventListener('click', () => {
      if (!_palBuilt) {
        buildRows();
        _palBuilt = true;
      }
      if (window.azuApplyI18n) window.azuApplyI18n(modal);
      syncUiFromTheme();
      modal.style.display = 'flex';
    });
  }
  document.getElementById('pal-close-btn').addEventListener('click', () => { modal.style.display = 'none'; });
  modal.addEventListener('click', (e) => { if (e.target === modal) modal.style.display = 'none'; });

  document.getElementById('pal-copy-btn').addEventListener('click', async () => {
    const txt = jsonTa.value.trim() || '{}';
    if (await window.azuCopyText(txt)) {
      hubToast(azuT('hub.modals.theme_copied_json', '已複製主題調色盤 JSON'));
    } else {
      jsonTa.focus();
      jsonTa.select();
      hubToast(azuT('hub.modals.theme_copy_manual', '無法自動複製，已全選請按 Ctrl+C 複製'), true);
    }
  });

  document.getElementById('pal-import-btn').addEventListener('click', () => {
    if (!window.azuTheme) return;
    let parsed;
    try {
      parsed = JSON.parse(jsonTa.value.trim() || '{}');
    } catch (e) {
      hubToast(azuT('hub.modals.theme_json_error', { error: e.message }, 'JSON 格式錯誤：{error}'), true);
      return;
    }
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      hubToast(azuT('hub.modals.theme_json_must_obj', '調色盤 JSON 必須為物件'), true);
      return;
    }
    const clean = {};
    for (const [k, v] of Object.entries(parsed)) {
      if (!/^--[a-z0-9-]+$/i.test(k)) continue;
      if (typeof v !== 'string') continue;
      const val = v.trim();
      if (!val || /[;{}<>]/.test(val)) continue;
      clean[k] = val;
    }
    window.azuTheme.resetOverrides();
    if (Object.keys(clean).length) window.azuTheme.setOverrides(clean);
    syncUiFromTheme();
    hubToast(azuT('hub.modals.theme_applied_vars', { count: Object.keys(clean).length }, '已套用 {count} 個主題變數'));
  });

  document.getElementById('pal-reset-btn').addEventListener('click', () => {
    if (!window.azuTheme) return;
    window.azuTheme.resetOverrides();
    syncUiFromTheme();
    hubToast(azuT('hub.modals.theme_reset_toast', '已重設為預設主題色盤'));
  });
})();

document.getElementById('hub-settings-btn')?.addEventListener('click', () => { document.getElementById('nav-menu-wrap')?.classList.remove('open'); if (typeof window.azuOpenSettingsModal === 'function') window.azuOpenSettingsModal(); });
document.getElementById('hub-guide-btn')?.addEventListener('click', () => { document.getElementById('nav-menu-wrap')?.classList.remove('open'); openGuideModal('__hub_global__'); });
document.getElementById('hub-uikit-btn')?.addEventListener('click', () => { document.getElementById('nav-menu-wrap')?.classList.remove('open'); window.open('/ui-kit', '_blank'); });
/* ── Customize Tools Order & Visibility Modal ── */
(function initToolLayoutModal() {
  const modal = document.getElementById('tool-layout-modal');
  const listEl = document.getElementById('tl-list');
  const openBtn = document.getElementById('hub-customize-tools-btn');
  const closeBtn = document.getElementById('tl-close-btn');
  const cancelBtn = document.getElementById('tl-cancel-btn');
  const saveBtn = document.getElementById('tl-save-btn');
  const resetBtn = document.getElementById('tl-reset-btn');
  if (!modal || !listEl || !openBtn) return;

  let draft = [];

  function renderDraft() {
    listEl.innerHTML = draft.map((it, i) => `
      <div class="tl-row${it.hidden ? ' is-hidden' : ''}" data-tl-idx="${i}" tabindex="0">
        <span class="tl-grip" aria-hidden="true"></span>
        <input type="checkbox" data-tl-chk="${i}" ${it.hidden ? '' : 'checked'} aria-label="${esc(it.name)}" />
        <div class="tl-info">
          <div class="tl-name">${esc(it.name)}</div>
          <div class="tl-meta">
            <span class="tl-pill${it.is_shared ? '' : ' local'}">${esc(it.is_shared ? azuT('hub.modals.tl_shared', '共用工具') : azuT('hub.modals.tl_local', '本地工具'))}</span>
            <span>${esc(it.tag || it.category || '')}</span>
          </div>
        </div>
        <div class="tl-acts">
          <button type="button" class="btn" data-tl-up="${i}" ${i === 0 ? 'disabled' : ''} title="${esc(azuT('common.shared.move_up', '上移'))}">${azuSvg("arrowUp", "12px", "↑")}</button>
          <button type="button" class="btn" data-tl-dn="${i}" ${i === draft.length - 1 ? 'disabled' : ''} title="${esc(azuT('common.shared.move_down', '下移'))}">${azuSvg("arrowDown", "12px", "↓")}</button>
        </div>
      </div>`).join('');
    listEl.querySelectorAll('[data-tl-chk]').forEach((chk) => {
      chk.onchange = () => { draft[Number(chk.dataset.tlChk)].hidden = !chk.checked; renderDraft(); };
    });
    listEl.querySelectorAll('[data-tl-up]').forEach((b) => {
      b.onclick = () => {
        const i = Number(b.dataset.tlUp);
        if (i > 0) { [draft[i - 1], draft[i]] = [draft[i], draft[i - 1]]; renderDraft(); }
      };
    });
    listEl.querySelectorAll('[data-tl-dn]').forEach((b) => {
      b.onclick = () => {
        const i = Number(b.dataset.tlDn);
        if (i < draft.length - 1) { [draft[i], draft[i + 1]] = [draft[i + 1], draft[i]]; renderDraft(); }
      };
    });
    if (!listEl.dataset.azuTlSortBound && typeof window.azuBindBlockSort === 'function') {
      listEl.dataset.azuTlSortBound = '1';
      window.azuBindBlockSort(listEl, {
        itemSelector: '.tl-row',
        headSelector: '.tl-row',
        ignoreSelector: 'button, input, a',
        collapseOnDrag: false,
        scrollTarget: listEl.closest('.modal-body') || listEl,
        getIndex: (row) => Number(row.dataset.tlIdx),
        getLabel: (row) => (row.querySelector('.tl-name')?.textContent || '').trim(),
        onReorder: (fromIdx, destIdx) => {
          const [moved] = draft.splice(fromIdx, 1);
          draft.splice(destIdx, 0, moved);
          renderDraft();
        },
      });
    }
  }

  function closeModal() { modal.classList.remove('open'); }

  async function applyAndReload(payload, toastMsg) {
    try {
      const res = await api('/api/hub/tool-layout', 'POST', payload);
      if (!res || !res.ok) throw new Error((res && res.error) || 'Failed to save tool layout');
      const st = await api('/api/hub/status');
      hub.toolLayout = st.tool_layout || { tool_order: [], hidden_tools: [], category_order: [], all_tools: [] };
      hub.tools = normalizeGroupedToolOrder(st.tools || []);
      hub.tasks = (st.tasks || []).map((tk, idx) => ({ ...tk, num: String(hub.tools.length + idx + 1) }));
      renderQuickBar();
      renderHomeGrids();
      updateHubTabBadges();
      closeModal();
      hubToast(toastMsg);
    } catch (err) {
      hubToast((err && err.message) || azuT('hub.modals.tl_save_failed', '儲存工具設定失敗'), true);
    }
  }

  openBtn.onclick = () => {
    const navWrap = document.getElementById('nav-menu-wrap');
    if (navWrap) navWrap.classList.remove('open');
    const src = (hub.toolLayout && Array.isArray(hub.toolLayout.all_tools) && hub.toolLayout.all_tools.length)
      ? hub.toolLayout.all_tools
      : hub.tools.map((t) => ({ id: t.id, name: t.name, tag: t.tag, category: classifyToolCategory(t), is_shared: Boolean(t.is_shared), hidden: false }));
    draft = src.map((x) => ({ ...x }));
    renderDraft();
    modal.classList.add('open');
  };
  closeBtn.onclick = closeModal;
  cancelBtn.onclick = closeModal;
  modal.onclick = (e) => { if (e.target === modal) closeModal(); };
  saveBtn.onclick = () => {
    const tool_order = draft.map((x) => x.id);
    const hidden_tools = draft.filter((x) => x.hidden).map((x) => x.id);
    applyAndReload({ tool_order, hidden_tools }, azuT('hub.modals.tl_saved_toast', '已儲存工具順序與顯示設定至 hub_config.json'));
  };
  resetBtn.onclick = () => {
    applyAndReload({ reset: true }, azuT('hub.modals.tl_reset_toast', '已恢復預設工具順序（本地優先）'));
  };
})();

