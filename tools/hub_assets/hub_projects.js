(() => {
  const hubPill = (text, cls, cnt) => `<span class="pill ${cls}" style="font-size:11px;"><span>${esc(text)}</span>${cnt ? ` (${cnt})` : ''}</span>`;
  function bindHubModal(openBtn, modal, closeBtn, refreshBtn, onOpen) {
    if (!modal) return () => {};
    const closeModal = () => modal.classList.remove('open');
    if (openBtn) {
      openBtn.addEventListener('click', () => {
        document.getElementById('nav-menu-wrap')?.classList.remove('open');
        modal.classList.add('open');
        if (onOpen) onOpen();
      });
    }
    refreshBtn?.addEventListener('click', () => { if (onOpen) onOpen(); });
    closeBtn?.addEventListener('click', closeModal);
    modal.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && modal.classList.contains('open')) closeModal();
    });
    return closeModal;
  }
  window.bindHubModal = bindHubModal;

  // Drift modal
  (() => {
    const openBtn = document.getElementById('hub-drift-btn');
    const modal = document.getElementById('hub-drift-backdrop');
    const bodyEl = document.getElementById('hub-drift-body');
    if (!openBtn || !modal || !bodyEl) return;
    let closeModal = () => modal.classList.remove('open');
    async function loadDrift() {
      bodyEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);">${esc(azuT('hub.proj.scanning_registered', '正在掃描所有已登記專案…'))}</div>`;
      try {
        const data = await window.azuFetch('/api/hub/drift', { checkOk: false });
        const _isPinned = (dir) => typeof window.azuIsPinnedRepo === 'function' && window.azuIsPinnedRepo(dir);
        const rows = (data.repos || []).slice().sort((a, b) => Number(_isPinned(b.target_dir)) - Number(_isPinned(a.target_dir)));
        if (!rows.length) {
          bodyEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);">${esc(azuT('hub.proj.no_registered_hint', '尚未登記任何專案，請先於 Workflow Setup Wizard 開啟並套用專案。'))}</div>`;
          return;
        }
        const s = data.summary || {};
        const trHtml = rows.map((row) => {
          const wfBadge = !row.exists ? hubPill(azuT('hub.proj.dir_not_found', '找不到目錄'), 'err') : (row.wf_changed > 0 || row.wf_status === 'outdated' || row.wf_status === 'drift' ? hubPill(azuT('hub.proj.has_diff', '有差異'), 'warn', row.wf_changed || 1) : hubPill(azuT('common.shared.up_to_date', '最新'), 'ok'));
          const libBadge = !row.exists ? hubPill('-', '') : (row.lib_status === 'unmanaged' ? hubPill(azuT('hub.proj.unmanaged', '未託管'), '') : (row.lib_changed > 0 || row.lib_status === 'outdated' || row.lib_status === 'drift' ? hubPill(azuT('hub.proj.behind', '落後'), 'warn', row.lib_changed || 1) : hubPill(azuT('common.shared.up_to_date', '最新'), 'ok')));
          const draftBadge = (row.draft_logs && row.draft_logs.length) ? hubPill(row.draft_logs.join(', '), 'warn') : hubPill(azuT('hub.proj.no_drafts', '無草稿'), 'ok');
          const g = row.git || {};
          const gitParts = [];
          if (g.in_git) {
            if (g.branch) gitParts.push(hubPill(g.branch, ''));
            if (g.ahead) gitParts.push(hubPill(`+${g.ahead}`, 'ok'));
            if (g.behind) gitParts.push(hubPill(`-${g.behind}`, 'warn'));
            if (g.dirty) gitParts.push(hubPill(`${g.dirty} dirty`, 'warn'));
            if (g.stash) gitParts.push(hubPill(`${g.stash} stash`, ''));
          }
          const gitBadge = g.in_git ? `<div style="display:flex;gap:4px;flex-wrap:wrap;">${gitParts.join('')}</div>` : hubPill('-', '');
          const pinned = _isPinned(row.target_dir);
          const pinBtn = `<button type="button" class="azu-btn xs${pinned ? ' primary' : ''}" data-pin-repo-dir="${esc(row.target_dir)}" data-pin-repo-name="${esc(row.repo_name)}" title="${esc(azuT('hub.proj.pin_title', '釘選至清單頂部與 Ctrl+K 指令面板'))}">${esc(pinned ? azuT('hub.proj.pinned', '已釘選') : azuT('hub.proj.pin', '釘選'))}</button>`;
          const acts = row.exists
            ? `<div style="display:flex;gap:6px;flex-wrap:wrap;">${pinBtn}<button type="button" class="azu-btn xs" data-drift-tool="git-workbench" data-drift-dir="${esc(row.target_dir)}">${esc('Git')}</button><button type="button" class="azu-btn xs" data-drift-tool="wizard" data-drift-dir="${esc(row.target_dir)}">${esc(azuT('hub.proj.open_wizard', '開精靈'))}</button><button type="button" class="azu-btn xs" data-drift-tool="shared-library" data-drift-dir="${esc(row.target_dir)}">${esc(azuT('hub.proj.open_shared_lib', '開共用庫'))}</button><button type="button" class="azu-btn xs" data-drift-tool="version-log" data-drift-dir="${esc(row.target_dir)}">${esc(azuT('hub.proj.open_logs', '開日誌'))}</button></div>`
            : pinBtn;
          return `<tr><td><strong>${esc(row.repo_name)}</strong><div style="font-size:11px;color:var(--muted);">${esc(row.target_dir)}</div></td><td>${gitBadge}</td><td>${wfBadge}</td><td>${libBadge}</td><td>${draftBadge}</td><td>${acts}</td></tr>`;
        }).join('');
        const dirtyRepos = rows.filter((r) => r.git && r.git.dirty > 0).length;
        const aheadRepos = rows.filter((r) => r.git && r.git.ahead > 0).length;
        const sumBar = `<span>${esc(azuT('hub.proj.stat_managed', '受管專案'))}</span>: <strong>${s.total || 0}</strong> ｜ <span>${esc(azuT('hub.proj.stat_dirty', '未提交'))}</span>: <strong>${dirtyRepos}</strong> ｜ <span>${esc(azuT('hub.proj.stat_ahead', '待推送'))}</span>: <strong>${aheadRepos}</strong> ｜ <span>${esc(azuT('hub.proj.stat_wf_drift', 'Workflow 待同步'))}</span>: <strong>${s.wf_drift || 0}</strong> ｜ <span>${esc(azuT('hub.proj.stat_lib_drift', '共用程式庫落後'))}</span>: <strong>${s.lib_drift || 0}</strong> ｜ <span>${esc(azuT('hub.proj.stat_drafts', '含草稿日誌'))}</span>: <strong>${s.with_drafts || 0}</strong>`;
        bodyEl.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:10px;font-size:12.5px;color:var(--muted);"><div>${sumBar}</div><div style="display:flex;gap:6px;flex-wrap:wrap;"><button type="button" id="hub-drift-fetch-btn" class="azu-btn small">${esc(azuT('hub.proj.btn_fetch_all', '全部 Fetch'))}</button><button type="button" id="hub-drift-pull-btn" class="azu-btn small" title="${esc(azuT('hub.proj.btn_safe_pull_title', '僅對工作區乾淨且落後遠端的專案執行 git pull --ff-only'))}">${esc(azuT('hub.proj.btn_safe_pull', '安全 Pull'))}</button><button type="button" id="hub-batch-rg-btn" class="azu-btn small">${esc(azuT('hub.proj.btn_batch_rg', '批次 Repo Guard'))}</button><button type="button" id="hub-batch-dep-btn" class="azu-btn small">${esc(azuT('hub.proj.btn_batch_dep', '批次依賴稽核'))}</button></div></div>` +
          `<div style="overflow-x:auto;width:100%;"><table class="azu-table"><thead><tr><th>${esc(azuT('common.shared.repository', '專案'))}</th><th>${esc(azuT('hub.proj.col_git_status', 'Git 狀態'))}</th><th>${esc(azuT('hub.proj.col_wf_sync', 'Workflow 同步'))}</th><th>${esc(azuT('hub.proj.col_shared_lib', '共用函式庫'))}</th><th>${esc(azuT('hub.proj.col_draft_logs', '草稿日誌'))}</th><th>${esc(azuT('common.shared.action', '操作'))}</th></tr></thead><tbody>${trHtml}</tbody></table></div><div id="hub-batch-audit-out" style="margin-top:10px;"></div>`;
        const bindGitBatchBtn = (btnId, endpoint, loadingLabel, formatDone, failPrefix) => {
          const btnEl = document.getElementById(btnId);
          if (!btnEl) return;
          btnEl.addEventListener('click', () => window.azuWithBtnBusy(btnEl, '', async () => {
            if (window.azuLoading) window.azuLoading(true, loadingLabel);
            try {
              const res = await window.azuFetch(endpoint, { method: 'POST', body: {}, label: false, checkOk: false });
              hubToast(formatDone(res || {}), !!(res && res.failed));
              await loadDrift();
            } catch (err) {
              hubToast(failPrefix + (err && err.message || String(err)), true);
            } finally {
              if (window.azuLoading) window.azuLoading(false);
            }
          }));
        };
        bindGitBatchBtn(
          'hub-drift-fetch-btn',
          '/api/hub/git-fetch-all',
          azuT('hub.tasks.pal_fetching_tags', '正在拉取遠端 Tag'),
          (res) => azuT('hub.tasks.pal_fetch_done', { ok: res.fetched || 0, fail: res.failed || 0 }, 'Fetch 完成（成功 {ok}、失敗 {fail}）'),
          azuT('hub.tasks.pal_fetch_failed_prefix', 'Fetch 失敗：'),
        );
        bindGitBatchBtn(
          'hub-drift-pull-btn',
          '/api/hub/git-pull-all',
          azuT('hub.tasks.pal_safe_pulling', '正在執行安全 Pull (--ff-only)…'),
          (res) => azuT('hub.tasks.pal_safe_pull_done', { pulled: res.pulled || 0, skipped: res.skipped || 0, failed: res.failed || 0 }, '安全 Pull 完成（更新 {pulled}、略過 {skipped}、失敗 {failed}）'),
          azuT('hub.tasks.pal_safe_pull_failed_prefix', '安全 Pull 失敗：'),
        );
        const runBatchAudit = async (mode, btnEl, label) => {
          const outEl = document.getElementById('hub-batch-audit-out');
          if (btnEl) btnEl.disabled = true;
          if (outEl) outEl.innerHTML = `<div class="azu-empty">${esc(azuT('hub.proj.batch_running', { label }, '正在跨專案執行 {label}…'))}</div>`;
          if (window.azuLoading) window.azuLoading(true, azuT('hub.proj.batch_running', { label }, '正在跨專案執行 {label}…'));
          try {
            const res = await window.azuFetch('/api/hub/batch-audit', { method: 'POST', body: { mode }, label: false, checkOk: false });
            const items = (res && res.results) || [];
            if (outEl) {
              outEl.innerHTML = `<div style="font-size:12px;font-weight:700;margin-bottom:6px;">${esc(azuT('hub.proj.batch_result', { label, clean: res.clean || 0, total: res.total || 0 }, '{label}結果（通過 {clean} / {total}）'))}</div>`
                + items.map((it) => `<div class="azu-list-item" style="display:flex;justify-content:space-between;gap:8px;font-size:12px;"><span><strong>${esc(it.repo_name)}</strong></span><span class="azu-pill ${it.ok && !it.warnings ? 'ok' : 'warn'}">${esc(it.summary)}</span></div>`).join('');
            }
            hubToast(azuT('hub.proj.batch_done_toast', { label, clean: res.clean || 0, total: res.total || 0 }, '{label}完成：通過 {clean} / {total}'), !!(res && res.issues));
            if (typeof window.azuNotifyDone === 'function') window.azuNotifyDone(azuT('hub.proj.batch_done_title', { label }, '{label}完成'), azuT('hub.proj.batch_passed_count', { clean: res.clean || 0, total: res.total || 0 }, '通過 {clean} / {total}'));
          } catch (err) {
            hubToast(azuT('hub.proj.batch_failed_toast', { label, error: (err && err.message) || String(err) }, '{label}失敗：{error}'), true);
          } finally {
            if (window.azuLoading) window.azuLoading(false);
            if (btnEl) btnEl.disabled = false;
          }
        };
        const rgBtn = document.getElementById('hub-batch-rg-btn');
        if (rgBtn) rgBtn.addEventListener('click', () => runBatchAudit('repo_guard', rgBtn, azuT('hub.proj.batch_rg_label', 'Repo Guard 批次稽核')));
        const depBtn = document.getElementById('hub-batch-dep-btn');
        if (depBtn) depBtn.addEventListener('click', () => runBatchAudit('dep_auditor', depBtn, azuT('hub.proj.batch_dep_label', '依賴版本批次稽核')));
        bodyEl.querySelectorAll('[data-pin-repo-dir]').forEach((btn) => {
          btn.addEventListener('click', () => {
            if (typeof window.azuTogglePinnedRepo === 'function') {
              window.azuTogglePinnedRepo(btn.getAttribute('data-pin-repo-name') || '', btn.getAttribute('data-pin-repo-dir') || '');
              loadDrift();
            }
          });
        });
        bodyEl.querySelectorAll('[data-drift-tool]').forEach((btn) => {
          btn.addEventListener('click', () => {
            const tid = btn.getAttribute('data-drift-tool');
            const dir = btn.getAttribute('data-drift-dir') || '';
            closeModal();
            if (typeof openTool === 'function' && tid) openTool(tid, dir ? ('target_dir=' + encodeURIComponent(dir)) : '');
          });
        });
        if (typeof window.azuApplyI18n === 'function') window.azuApplyI18n(bodyEl);
      } catch (err) {
        bodyEl.innerHTML = `<div style="padding:16px;color:#f87171;"><span>${esc(azuT('common.shared.failed_to_load_2', '載入失敗'))}</span>: ${esc(err && err.message || String(err))}</div>`;
      }
    }
    closeModal = bindHubModal(openBtn, modal, document.getElementById('hub-drift-close-btn'), document.getElementById('hub-drift-refresh-btn'), loadDrift);
  })();

  // Project Hub / Site Preview launcher modal
  (() => {
    const openBtn = document.getElementById('hub-open-project-btn');
    const modal = document.getElementById('hub-projects-backdrop');
    const bodyEl = document.getElementById('hub-projects-body');
    const browseBtn = document.getElementById('hub-projects-browse-btn');
    if (!openBtn || !modal || !bodyEl) return;
    let pickedDir = '';

    async function launchAction(kind, dir) {
      if (!dir) return;
      const isPreview = kind === 'preview';
      hubToast(isPreview ? azuT('hub.proj.launching_preview', '正在啟動網站預覽…') : azuT('hub.proj.launching_hub', '正在啟動專案 Hub…'));
      try {
        const endpoint = isPreview ? '/api/hub/open-project-preview' : '/api/hub/open-project-hub';
        const res = await api(endpoint, 'POST', { target_dir: dir });
        if (res && res.url) window.open(res.url, '_blank', 'noopener');
      } catch (err) {
        hubToast(isPreview ? azuT('hub.proj.launch_preview_failed', { error: err.message }, '啟動網站預覽失敗：{error}') : azuT('hub.proj.launch_hub_failed', { error: err.message }, '啟動專案 Hub 失敗：{error}'), true);
      }
    }

    async function loadProjects() {
      bodyEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);">${esc(azuT('hub.proj.loading_registered', '正在載入已登記專案…'))}</div>`;
      try {
        const data = await window.azuFetch('/api/hub/managed-projects', { checkOk: false });
        const _isProjPinned = (dir) => typeof window.azuIsPinnedRepo === 'function' && window.azuIsPinnedRepo(dir);
        const rows = ((data && data.projects) || []).slice().sort((a, b) => Number(_isProjPinned(b.target_dir)) - Number(_isProjPinned(a.target_dir)));
        let html = '';
        if (pickedDir) {
          html += `<div style="margin-bottom:12px;padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--card-2);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <div><div style="font-size:11.5px;color:var(--muted);">${esc(azuT('hub.proj.selected_folder', '已選擇資料夾'))}</div><div style="font-weight:600;word-break:break-all;">${esc(pickedDir)}</div></div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn primary" style="padding:4px 10px;font-size:12px;" data-proj-act="hub" data-proj-dir="${esc(pickedDir)}">${esc(azuT('hub.proj.open_project_hub', '開啟專案 Hub'))}</button>
              <button type="button" class="azu-btn small" data-proj-act="preview" data-proj-dir="${esc(pickedDir)}">${esc(azuT('hub.proj.preview_site', '預覽網站'))}</button>
            </div>
          </div>`;
        }
        if (!rows.length) {
          html += `<div style="padding:18px;text-align:center;color:var(--muted);">${esc(azuT('hub.proj.no_registered_browse_hint', '尚未登記任何專案，請點擊上方「瀏覽資料夾…」直接選擇網站或專案目錄。'))}</div>`;
        } else {
          const trHtml = rows.map((row) => {
            let badges = '';
            if (!row.exists) {
              badges = hubPill(azuT('hub.proj.dir_not_found', '找不到目錄'), 'err');
            } else {
              const parts = [];
              if (row.has_site) parts.push(hubPill(azuT('hub.proj.has_site', '含網站'), 'ok'));
              if (row.has_logs) parts.push(hubPill(azuT('hub.proj.has_logs', '含日誌'), ''));
              if (!parts.length) parts.push(hubPill(azuT('hub.proj.plain_folder', '純資料夾'), ''));
              badges = parts.join(' ');
            }
            const pPinned = _isProjPinned(row.target_dir);
            const pPinBtn = `<button type="button" class="azu-btn xs${pPinned ? ' primary' : ''}" data-proj-pin-dir="${esc(row.target_dir)}" data-proj-pin-name="${esc(row.repo_name)}" title="${esc(azuT('hub.proj.pin_short_title', '釘選至頂部與 Ctrl+K'))}">${esc(pPinned ? azuT('hub.proj.pinned', '已釘選') : azuT('hub.proj.pin', '釘選'))}</button>`;
            const acts = row.exists
              ? `<div style="display:flex;gap:6px;flex-wrap:wrap;">${pPinBtn}<button type="button" class="btn primary" style="padding:3px 9px;font-size:11.5px;" data-proj-act="hub" data-proj-dir="${esc(row.target_dir)}">${esc(azuT('hub.proj.open_hub_short', '開啟 Hub'))}</button>${row.has_site ? `<button type="button" class="btn" style="padding:3px 9px;font-size:11.5px;" data-proj-act="preview" data-proj-dir="${esc(row.target_dir)}">${esc(azuT('hub.proj.preview_site', '預覽網站'))}</button>` : ''}</div>`
              : pPinBtn;
            return `<tr><td><strong>${esc(row.repo_name)}</strong><div style="font-size:11px;color:var(--muted);">${esc(row.target_dir)}</div></td><td>${badges}</td><td>${acts}</td></tr>`;
          }).join('');
          html += `<table class="azu-table"><thead><tr><th>${esc(azuT('common.shared.repository', '專案'))}</th><th>${esc(azuT('hub.proj.col_site_logs', '網站／日誌'))}</th><th>${esc(azuT('common.shared.action', '操作'))}</th></tr></thead><tbody>${trHtml}</tbody></table>`;
        }
        bodyEl.innerHTML = html;
        bodyEl.querySelectorAll('[data-proj-pin-dir]').forEach((btn) => {
          btn.addEventListener('click', () => {
            if (typeof window.azuTogglePinnedRepo === 'function') {
              window.azuTogglePinnedRepo(btn.getAttribute('data-proj-pin-name') || '', btn.getAttribute('data-proj-pin-dir') || '');
              loadProjects();
            }
          });
        });
        bodyEl.querySelectorAll('[data-proj-act]').forEach((btn) => {
          btn.addEventListener('click', () => {
            launchAction(btn.getAttribute('data-proj-act'), btn.getAttribute('data-proj-dir') || '');
          });
        });
        if (typeof window.azuApplyI18n === 'function') window.azuApplyI18n(bodyEl);
      } catch (err) {
        bodyEl.innerHTML = `<div style="padding:16px;color:#f87171;"><span>${esc(azuT('common.shared.failed_to_load_2', '載入失敗'))}</span>: ${esc(err && err.message || String(err))}</div>`;
      }
    }

    bindHubModal(openBtn, modal, document.getElementById('hub-projects-close-btn'), document.getElementById('hub-projects-refresh-btn'), loadProjects);
    browseBtn?.addEventListener('click', async () => {
      try {
        const res = await api('/api/browse-folder', 'POST', {});
        if (res && res.path) {
          pickedDir = res.path;
          loadProjects();
        }
      } catch (err) {
        hubToast(azuT('hub.proj.browse_folder_failed', { error: err.message }, '選擇資料夾失敗：{error}'), true);
      }
    });
  })();

  // Hub metadata (brand / title / subtitle) editor modal
  (() => {
    const openBtn = document.getElementById('hub-edit-meta-btn');
    const modal = document.getElementById('hub-meta-backdrop');
    const brandEl = document.getElementById('hub-meta-brand');
    const titleEl = document.getElementById('hub-meta-title-input');
    const subEl = document.getElementById('hub-meta-subtitle');
    const saveBtn = document.getElementById('hub-meta-save-btn');
    const resetBtn = document.getElementById('hub-meta-reset-btn');
    const cancelBtn = document.getElementById('hub-meta-cancel-btn');
    if (!openBtn || !modal || !brandEl || !titleEl || !subEl) return;

    const fillFields = () => {
      brandEl.value = (document.getElementById('home-brand-btn')?.textContent || '').trim();
      titleEl.value = (document.getElementById('hub-title-text')?.textContent || '').trim();
      subEl.value = (document.getElementById('hub-subtitle-text')?.textContent || '').trim();
    };
    const closeModal = bindHubModal(openBtn, modal, document.getElementById('hub-meta-close-btn'), null, fillFields);
    cancelBtn?.addEventListener('click', closeModal);

    async function submitMeta(payload) {
      try {
        await api('/api/hub/metadata', 'POST', payload);
        const st = await api('/api/hub/status');
        hub.brand = st.brand || hub.brand;
        hub.title = st.title || hub.title;
        document.getElementById('home-brand-btn').textContent = hub.brand;
        document.getElementById('hub-title-text').textContent = hub.title;
        document.getElementById('hub-subtitle-text').textContent = st.subtitle || '';
        syncHubDocumentTitle();
        closeModal();
        hubToast(payload.reset ? azuT('hub.proj.meta_reset_toast', '已還原預設 Hub 標題與說明') : azuT('hub.proj.meta_saved_toast', '已儲存 Hub 標題與說明'));
      } catch (err) {
        hubToast(azuT('hub.proj.save_settings_failed', { error: err.message }, '儲存設定失敗：{error}'), true);
      }
    }

    saveBtn?.addEventListener('click', () => {
      submitMeta({ brand: brandEl.value, title: titleEl.value, subtitle: subEl.value });
    });
    resetBtn?.addEventListener('click', () => {
      submitMeta({ reset: true });
    });
  })();
})();

(function initHubGlobalRepoSwitcher() {
  const sel = document.getElementById('hub-global-repo-sel');
  if (!sel) return;
  const wrap = document.getElementById('hub-repo-wrap');
  const trigger = document.getElementById('hub-repo-trigger');
  const labelEl = document.getElementById('hub-repo-label');
  const searchInput = document.getElementById('hub-repo-search');
  const listEl = document.getElementById('hub-repo-list');
  const normPath = window.azuNormPath;
  const broadcast = (dir, force = false, excludeWin = null) => {
    document.querySelectorAll('iframe.tool-frame').forEach((f) => {
      try {
        if (excludeWin && f.contentWindow === excludeWin) return;
        f.contentWindow.postMessage({ type: 'azu-active-repo', targetDir: dir, force: Boolean(force) }, '*');
      } catch {}
    });
  };
  const picker = (wrap && trigger && listEl && typeof window.azuBindSearchPicker === 'function')
    ? window.azuBindSearchPicker({
        wrap,
        trigger,
        labelEl,
        searchInput,
        listEl,
        popClass: 'is-repo-picker',
        backingSelect: sel,
        onSelect: () => {
          sel.dispatchEvent(new Event('change'));
        },
      })
    : null;
  sel.addEventListener('change', () => {
    const val = sel.value || '';
    try { localStorage.setItem('azu_hub_active_repo', val); } catch {}
    if (picker) picker.setValue(val, true);
    if (val) broadcast(val, true);
    if (typeof window.refreshHubTasksForActiveRepo === 'function') window.refreshHubTasksForActiveRepo(val);
  });
  let _latestRepos = [];
  let _isProjectHubMode = false;
  const broadcastRegistryChanged = (excludeWin) => {
    document.querySelectorAll('iframe.tool-frame').forEach((f) => {
      try {
        if (excludeWin && f.contentWindow === excludeWin) return;
        f.contentWindow.postMessage({ type: 'azu-registry-changed' }, '*');
      } catch {}
    });
    if (typeof window.loadHubReposHealth === 'function' && window._hubHealthLoaded) {
      window.loadHubReposHealth(true, { silent: true }).catch(() => {});
    }
  };
  const manageBadgeEl = document.getElementById('hub-repo-manage-badge');
  const applyReposToSwitcher = (repos) => {
    _latestRepos = Array.isArray(repos) ? repos : [];
    if (manageBadgeEl) {
      const missCnt = _latestRepos.filter((r) => r && r.exists === false).length;
      manageBadgeEl.textContent = missCnt > 0 ? azuT('hub.proj.missing_count_badge', { count: missCnt }, '{count} 失效') : String(_latestRepos.length);
      manageBadgeEl.classList.toggle('is-warn', missCnt > 0);
    }
    if (typeof window.showHubOnboardingCard === 'function') window.showHubOnboardingCard(!_latestRepos.length);
    let saved = '';
    try { saved = localStorage.getItem('azu_hub_active_repo') || ''; } catch {}
    const savedNorm = saved ? normPath(saved) : '';
    const savedHit = savedNorm ? _latestRepos.find((r) => normPath(r.target_dir) === savedNorm) : null;
    const initialVal = savedHit ? savedHit.target_dir : '';
    if (saved && !initialVal) {
      try { localStorage.setItem('azu_hub_active_repo', ''); } catch {}
      if (typeof window.refreshHubTasksForActiveRepo === 'function') window.refreshHubTasksForActiveRepo('');
    }
    if (picker) {
      const items = (typeof window.azuBuildTrackedRepoItems === 'function')
        ? window.azuBuildTrackedRepoItems(_latestRepos, {
            leadingGroup: azuT('hub.proj.global_mode', '全域模式'),
            leadingItem: { value: '', label: azuT('hub.proj.switch_proj_independent', '切換專案（各分頁獨立）'), icon: 'globe', inlineSub: '' },
            groupLabel: azuT('hub.proj.tracked_group', '已追蹤專案'),
          })
        : [
            { value: '', label: azuT('hub.proj.switch_proj_independent', '切換專案（各分頁獨立）'), group: azuT('hub.proj.global_mode', '全域模式') },
            ..._latestRepos.map((r) => ({
              value: r.target_dir || '',
              label: r.repo_name || r.target_dir || '',
              group: azuT('hub.proj.tracked_group', '已追蹤專案'),
            })),
          ];
      picker.setItems(items, initialVal);
    } else {
      sel.innerHTML = `<option value="">${esc(azuT('hub.proj.switch_proj_placeholder', '-- 切換專案 --'))}</option>` + _latestRepos.map((r) =>
        `<option value="${esc(r.target_dir || '')}">${esc(r.repo_name || r.target_dir || '')}</option>`
      ).join('');
      sel.value = initialVal;
    }
    if (wrap) wrap.style.display = '';
    else sel.style.display = '';
  };

  window.addEventListener('azu:langchange', () => {
    if (!_isProjectHubMode && Array.isArray(_latestRepos)) applyReposToSwitcher(_latestRepos);
  });

  window.refreshHubRepoSwitcher = async function refreshHubRepoSwitcher(opts) {
    const cfg = opts || {};
    if (_isProjectHubMode) return [];
    try {
      const data = await api('/api/registry');
      const repos = (data && Array.isArray(data.repos)) ? data.repos : [];
      applyReposToSwitcher(repos);
      if (cfg.broadcast) broadcastRegistryChanged(cfg.excludeWin || null);
      return repos;
    } catch {
      return _latestRepos;
    }
  };

  window.addEventListener('message', (ev) => {
    const d = ev && ev.data;
    if (!d) return;
    if (d.type === 'azu-registry-changed') {
      window.refreshHubRepoSwitcher({ broadcast: true, excludeWin: ev.source });
      return;
    }
    if (d.type !== 'azu-repo-changed' || !d.targetDir) return;
    const dir = String(d.targetDir).trim();
    if (!dir) return;
    const targetNorm = normPath(dir);
    const hit = Array.from(sel.options || []).find((o) => normPath(o.value) === targetNorm);
    if (!hit) return;
    try { localStorage.setItem('azu_hub_active_repo', hit.value); } catch {}
    if (sel.value !== hit.value) {
      sel.value = hit.value;
      if (picker) picker.setValue(hit.value, true);
      if (typeof window.refreshHubTasksForActiveRepo === 'function') window.refreshHubTasksForActiveRepo(hit.value);
    }
    broadcast(hit.value, false, ev.source);
  });

  let _repoSwitcherLoaded = false;
  window.loadHubRepoSwitcher = function loadHubRepoSwitcher(isProjectHub) {
    _isProjectHubMode = Boolean(isProjectHub);
    if (_isProjectHubMode || _repoSwitcherLoaded) return;
    _repoSwitcherLoaded = true;
    window.refreshHubRepoSwitcher({ broadcast: false });
  };

  const commitRegistryUpdate = (repos, opts = {}) => {
    const list = Array.isArray(repos) ? repos : [];
    applyReposToSwitcher(list);
    broadcastRegistryChanged(opts.excludeWin || null);
    if (opts.refreshModal) renderTrackedModalList(list);
    return list;
  };

  const runBtnTask = (btn, fn) => (typeof window.azuWithBtnBusy === 'function' ? window.azuWithBtnBusy(btn, '', fn) : fn());
  const trackedModal = document.getElementById('hub-tracked-backdrop');
  const trackedBody = document.getElementById('hub-tracked-body');
  const trackedPathInput = document.getElementById('hub-tracked-path-input');
  const trackedBrowseBtn = document.getElementById('hub-tracked-browse-btn');
  const trackedAddBtn = document.getElementById('hub-tracked-add-btn');
  const trackedPruneBtn = document.getElementById('hub-tracked-prune-btn');

  async function addTrackedFolderByPath(rawPath, opts = {}) {
    const tdir = String(rawPath || '').trim();
    if (!tdir) {
      hubToast(azuT('hub.proj.enter_path_warn', '請先輸入或瀏覽專案資料夾路徑'), true);
      return null;
    }
    try {
      const res = await api('/api/hub/registry/add', 'POST', { target_dir: tdir });
      if (!res || !res.ok) throw new Error((res && res.error) || azuT('hub.proj.track_failed', '加入追蹤失敗'));
      const list = commitRegistryUpdate(res.repos || [], { refreshModal: Boolean(opts.refreshModal) });
      if (trackedPathInput) trackedPathInput.value = '';
      const name = (res.entry && res.entry.repo_name) || tdir;
      hubToast(res.already_tracked ? azuT('hub.proj.already_tracked', { name }, '{name} (已在追蹤清單中)') : azuT('hub.proj.tracked_toast', { name }, '已加入追蹤專案：{name}'));
      return list;
    } catch (err) {
      hubToast(azuT('hub.proj.track_failed_err', { error: err.message || err }, '加入追蹤失敗：{error}'), true);
      return null;
    }
  }

  const renderTrackedModalList = (repos) => {
    if (!trackedBody) return;
    const list = Array.isArray(repos) ? repos : [];
    const missingCnt = list.filter((r) => r && r.exists === false).length;
    const activeNorm = normPath(typeof window.azuGetActiveRepo === 'function' ? window.azuGetActiveRepo() : '');
    if (trackedPruneBtn) {
      trackedPruneBtn.disabled = missingCnt === 0;
      trackedPruneBtn.textContent = missingCnt > 0 ? azuT('hub.proj.prune_missing_cnt', { count: missingCnt }, '清理失效路徑 ({count})') : azuT('hub.proj.prune_missing', '清理失效路徑');
    }
    if (!list.length) {
      trackedBody.innerHTML = `<div style="padding:20px;text-align:center;color:var(--muted);font-size:13px;">${esc(azuT('hub.proj.no_tracked_empty', '尚未追蹤任何專案資料夾，請於上方貼上路徑或點擊「瀏覽…」加入。'))}</div>`;
      return;
    }
    trackedBody.innerHTML = '<div class="hub-rm-list">' + list.map((r, idx) => {
      const isActive = Boolean(activeNorm && normPath(r.target_dir) === activeNorm);
      const activePill = isActive ? `<span class="azu-pill ok">${esc(azuT('hub.proj.active_pill', '目前作用中'))}</span>` : '';
      const missingPill = r.exists === false ? `<span class="azu-pill warn">${esc(azuT('hub.proj.path_missing_pill', '路徑不存在'))}</span>` : '';
      const rd = r.readiness && typeof r.readiness === 'object' ? r.readiness : null;
      const rdMissing = rd && Number.isFinite(Number(rd.missing_count)) ? Number(rd.missing_count) : 0;
      const setupBtn = r.exists !== false
        ? (rdMissing > 0
          ? `<button type="button" class="azu-btn xs hub-rm-setup-btn is-missing" data-hub-readiness="${idx}">${esc(azuT('hub.proj.setup_missing_cnt', { count: rdMissing }, '尚缺設定 ({count})'))}</button>`
          : `<button type="button" class="azu-btn xs hub-rm-setup-btn is-ready" data-hub-readiness="${idx}">${esc(azuT('common.shared.ready', '已就緒'))}</button>`)
        : `<button type="button" class="azu-btn xs hub-rm-setup-btn hub-rm-switch-placeholder" disabled tabindex="-1" aria-hidden="true">${esc(azuT('hub.proj.setup_missing', '尚缺設定'))}</button>`;
      const switchBtn = (r.exists !== false && !isActive)
        ? `<button type="button" class="azu-btn xs" data-hub-switch="${idx}">${esc(azuT('hub.proj.btn_switch', '切換'))}</button>`
        : `<button type="button" class="azu-btn xs hub-rm-switch-placeholder" disabled tabindex="-1" aria-hidden="true">${esc(azuT('hub.proj.btn_switch', '切換'))}</button>`;
      return `
        <div class="hub-rm-row">
          <div class="hub-rm-info">
            <div class="hub-rm-name">
              <span class="ico-svg" data-svg="folder"></span>
              <span>${esc(r.repo_name || r.target_dir || '')}</span>
              ${activePill}${missingPill}
            </div>
            <div class="hub-rm-path" title="${esc(r.target_dir || '')}"><bdi>${esc(r.target_dir || '')}</bdi></div>
          </div>
          <div class="hub-rm-acts">
            ${setupBtn}
            ${switchBtn}
            <button type="button" class="azu-btn xs danger" data-hub-untrack="${idx}">${esc(azuT('common.shared.untrack', '取消追蹤'))}</button>
          </div>
        </div>
      `;
    }).join('') + '</div>';
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(trackedBody);
    trackedBody.querySelectorAll('[data-hub-readiness]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const entry = list[Number(btn.dataset.hubReadiness)];
        if (entry && entry.target_dir && typeof window.hubOpenRepoReadiness === 'function') {
          window.hubOpenRepoReadiness(entry.target_dir);
        }
      });
    });
    trackedBody.querySelectorAll('[data-hub-switch]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const entry = list[Number(btn.dataset.hubSwitch)];
        if (!entry || !entry.target_dir) return;
        try { localStorage.setItem('azu_hub_active_repo', entry.target_dir); } catch {}
        applyReposToSwitcher(list);
        broadcast(entry.target_dir, true);
        if (typeof window.refreshHubTasksForActiveRepo === 'function') window.refreshHubTasksForActiveRepo(entry.target_dir);
        renderTrackedModalList(list);
        hubToast(azuT('hub.proj.switched_active_toast', { name: entry.repo_name || entry.target_dir }, '已切換作用中專案：{name}'));
      });
    });
    trackedBody.querySelectorAll('[data-hub-untrack]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const entry = list[Number(btn.dataset.hubUntrack)];
        if (!entry) return;
        const ok = typeof window.azuConfirm === 'function'
          ? await window.azuConfirm(`${entry.repo_name || entry.target_dir}
${azuT('hub.proj.untrack_confirm_body', '確定要取消追蹤此專案？本機資料夾與檔案皆不會被刪除。')}`, { title: azuT('hub.proj.untrack_confirm_title', '取消追蹤專案'), confirmText: azuT('common.shared.untrack', '取消追蹤'), danger: true })
          : true;
        if (!ok) return;
        await runBtnTask(btn, async () => {
          try {
            const res = await api('/api/hub/registry/delete', 'POST', { target_dir: entry.target_dir });
            commitRegistryUpdate((res && res.repos) || [], { refreshModal: true });
            hubToast(azuT('hub.proj.untracked_toast', { name: entry.repo_name || entry.target_dir }, '已取消追蹤：{name}'));
          } catch (err) {
            hubToast(azuT('hub.proj.untrack_failed_err', { error: err.message || err }, '取消追蹤失敗：{error}'), true);
          }
        });
      });
    });
  };

  if (trackedModal) {
    const manageBtn = document.getElementById('hub-repo-manage-btn');
    window.bindHubModal(
      manageBtn,
      trackedModal,
      document.getElementById('hub-tracked-close-btn'),
      null,
      async () => {
        if (picker && typeof picker.close === 'function') picker.close();
        const repos = await window.refreshHubRepoSwitcher({ broadcast: false });
        renderTrackedModalList(repos);
      },
    );
    trackedBrowseBtn?.addEventListener('click', () => runBtnTask(trackedBrowseBtn, async () => {
      try {
        const pick = await api('/api/browse-folder', 'POST', {});
        if (!pick || pick.cancelled || !pick.path) return;
        await addTrackedFolderByPath(pick.path, { refreshModal: true });
      } catch (err) {
        hubToast(azuT('hub.proj.track_failed_err', { error: err.message || err }, '加入追蹤失敗：{error}'), true);
      }
    }));
    trackedAddBtn?.addEventListener('click', () => runBtnTask(trackedAddBtn, () => addTrackedFolderByPath(trackedPathInput ? trackedPathInput.value : '', { refreshModal: true })));
    trackedPathInput?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        runBtnTask(trackedAddBtn, () => addTrackedFolderByPath(trackedPathInput.value, { refreshModal: true }));
      }
    });
    trackedPruneBtn?.addEventListener('click', () => runBtnTask(trackedPruneBtn, async () => {
      try {
        const res = await api('/api/hub/registry/prune-missing', 'POST', {});
        const removed = Number((res && res.removed_count) || 0);
        commitRegistryUpdate((res && res.repos) || [], { refreshModal: true });
        hubToast(removed > 0 ? azuT('hub.proj.pruned_toast', { count: removed }, '已清理失效路徑 ({count})') : azuT('hub.proj.no_missing_toast', '目前沒有失效的追蹤專案'));
      } catch (err) {
        hubToast(azuT('hub.proj.prune_failed_err', { error: err.message || err }, '清理失效路徑失敗：{error}'), true);
      }
    }));
  }

  const readinessModal = document.getElementById('hub-readiness-backdrop');
  const readinessTitle = document.getElementById('hub-readiness-title');
  const readinessSub = document.getElementById('hub-readiness-sub');
  const readinessBody = document.getElementById('hub-readiness-body');
  const readinessRefreshBtn = document.getElementById('hub-readiness-refresh-btn');
  const readinessCloseBtn = document.getElementById('hub-readiness-close-btn');
  let currentReadinessDir = '';

  const READINESS_SPECS = [
    { key: 'git', get title() { return azuT('hub.proj.rd_git_title', 'Git 儲存庫（.git）'); }, get desc() { return azuT('hub.proj.rd_git_desc', '本機版本控制基礎，可直接原地初始化或開啟 Git 工作台。'); }, inlineAction: 'git', get inlineLabel() { return azuT('hub.proj.rd_git_inline', '直接初始化'); }, tool: 'git-workbench', query: 'tab=changes', get toolLabel() { return azuT('hub.proj.rd_git_tool', '前往工作區變更'); }},
    { key: 'gitignore', get title() { return azuT('hub.proj.rd_gi_title', '忽略規則（.gitignore）'); }, get desc() { return azuT('hub.proj.rd_gi_desc', '避免快取與暫存檔進入版控，可原地建立基礎範本或開啟 Git 工作台調整。'); }, inlineAction: 'gitignore', get inlineLabel() { return azuT('hub.proj.rd_gi_inline', '建立基礎範本'); }, tool: 'git-workbench', query: 'tab=rules&rt=gitignore', get toolLabel() { return azuT('hub.proj.rd_gi_tool', '前往 .gitignore 規則'); }},
    { key: 'workflows', title: 'GitHub Actions Workflows', get desc() { return azuT('hub.proj.rd_wf_desc', '透過安裝精靈挑選工作流範本並預覽差異。'); }, inlineAction: '', inlineLabel: '', tool: 'wizard', query: 'focus=workflows', get toolLabel() { return azuT('hub.proj.rd_wf_tool', '前往流程選擇'); }},
    { key: 'readme', get title() { return azuT('hub.proj.rd_readme_title', '專案說明文件（README.md）'); }, get desc() { return azuT('hub.proj.rd_readme_desc', '透過 Repo Docs Studio 偵測專案上下文並生成雙語 README。'); }, inlineAction: '', inlineLabel: '', tool: 'repo-docs-studio', query: 'tab=readme', get toolLabel() { return azuT('hub.proj.rd_readme_tool', '前往 README 編輯'); }},
    { key: 'license', get title() { return azuT('hub.proj.rd_lic_title', '授權條款（LICENSE）'); }, get desc() { return azuT('hub.proj.rd_lic_desc', '透過 Repo Docs Studio 挑選適合的 SPDX 授權條款建立 LICENSE。'); }, inlineAction: '', inlineLabel: '', tool: 'repo-docs-studio', query: 'tab=license', get toolLabel() { return azuT('hub.proj.rd_lic_tool', '前往 LICENSE 選擇'); }},
  ];

  const launchReadinessToolFlow = (rd, startIdx) => {
    const targetDir = (rd && rd.target_dir) || currentReadinessDir;
    const repoName = (rd && rd.repo_name) || targetDir;
    if (!targetDir) return;
    try { localStorage.setItem('azu_hub_active_repo', targetDir); } catch {}
    broadcast(targetDir, true);
    if (typeof window.refreshHubRepoSwitcher === 'function') window.refreshHubRepoSwitcher({ broadcast: false });
    if (readinessModal) readinessModal.classList.remove('open');
    if (trackedModal) trackedModal.classList.remove('open');
    const checks = (rd && rd.checks) || {};
    const preDone = [];
    const steps = READINESS_SPECS.map((sp, i) => {
      if (checks[sp.key]) preDone.push(i);
      return {
        title: hubTr(sp.title),
        desc: hubTr(sp.desc),
        actionLabel: hubTr(sp.toolLabel),
        tool: sp.tool,
        query: sp.query || '',
      };
    });
    if (typeof window.hubStartCustomScenario === 'function') {
      window.hubStartCustomScenario({
        id: 'repo-readiness:' + repoName,
        icon: 'folder',
        title: azuT('hub.proj.rd_scen_title', { name: repoName }, '專案設定：{name}'),
        summary: azuT('hub.proj.rd_scen_summary', '完成專案就緒設定後，可點返回設定清單自動重新偵測狀態。'),
        steps,
        returnTo: { label: azuT('hub.proj.rd_back_checklist', '返回設定清單'), readinessRepo: targetDir },
      }, startIdx, preDone);
    }
  };

  const renderReadinessModal = (rd) => {
    if (!readinessBody) return;
    if (!rd || !rd.exists) {
      readinessBody.innerHTML = `<div style="padding:20px;text-align:center;color:var(--muted);font-size:13px;">${esc(azuT('hub.proj.rd_dir_missing', '找不到此專案資料夾，請確認路徑是否存在。'))}</div>`;
      return;
    }
    const checks = rd.checks || {};
    const done = Number(rd.done_count || 0);
    const total = Number(rd.total_count || READINESS_SPECS.length);
    const pct = total > 0 ? Math.round((done / total) * 100) : 0;
    const allDone = done >= total;
    if (readinessTitle) readinessTitle.textContent = azuT('hub.proj.rd_modal_title', { name: rd.repo_name || '' }, '專案就緒設定：{name}');
    if (readinessSub) {
      readinessSub.textContent = rd.target_dir || '';
      readinessSub.title = rd.target_dir || '';
    }
    const rowsHtml = READINESS_SPECS.map((sp, idx) => {
      const isDone = Boolean(checks[sp.key]);
      const pill = isDone
        ? `<span class="azu-pill ok">${esc(azuT('common.shared.completed', '已完成'))}</span>`
        : `<span class="azu-pill warn">${esc(azuT('common.shared.not_configured', '待設定'))}</span>`;
      const inlineBtn = (!isDone && sp.inlineAction)
        ? `<button type="button" class="azu-btn xs primary" data-rd-inline="${esc(sp.inlineAction)}">${esc(hubTr(sp.inlineLabel))}</button>`
        : '';
      const jumpCls = (!isDone && !sp.inlineAction) ? 'azu-btn xs primary' : 'azu-btn xs';
      const jumpBtn = `<button type="button" class="${jumpCls}" data-rd-jump="${idx}">${esc(hubTr(sp.toolLabel))}</button>`;
      return `
        <div class="hub-rd-row">
          <div class="hub-rd-info">
            <div class="hub-rd-title"><span>${esc(hubTr(sp.title))}</span>${pill}</div>
            <div class="hub-rd-desc">${esc(hubTr(sp.desc))}</div>
          </div>
          <div class="hub-rd-acts">${inlineBtn}${jumpBtn}</div>
        </div>
      `;
    }).join('');
    readinessBody.innerHTML = `
      <div class="hub-rd-prog-card">
        <div class="hub-rd-prog-head">
          <span>${esc(azuT('hub.proj.rd_progress', '就緒進度'))}：${done} / ${total} (${pct}%)</span>
          <span class="azu-pill ${allDone ? 'ok' : 'warn'}">${esc(allDone ? azuT('common.shared.ready', '已就緒') : azuT('hub.proj.setup_missing_cnt', { count: total - done }, '尚缺設定 ({count})'))}</span>
        </div>
        <div class="hub-rd-prog-track"><div class="hub-rd-prog-fill${allDone ? ' is-done' : ''}" style="width:${pct}%;"></div></div>
      </div>
      <div class="hub-rd-list">${rowsHtml}</div>
    `;
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(readinessBody);
    readinessBody.querySelectorAll('[data-rd-inline]').forEach((btn) => {
      btn.addEventListener('click', () => runBtnTask(btn, async () => {
        const item = btn.dataset.rdInline;
        try {
          const res = await api('/api/hub/registry/quick-init', 'POST', { target_dir: rd.target_dir, item });
          if (!res || !res.ok) throw new Error((res && res.error) || azuT('hub.proj.rd_init_failed', '初始化失敗'));
          if (Array.isArray(res.repos)) commitRegistryUpdate(res.repos, { refreshModal: Boolean(trackedModal && trackedModal.classList.contains('open')) });
          renderReadinessModal(res.readiness);
          hubToast(res.already_exists ? azuT('hub.proj.rd_already_exists', '此項目已存在') : azuT('hub.proj.rd_init_ok', '已完成初始化設定'));
        } catch (err) {
          hubToast(azuT('hub.proj.rd_init_failed_err', { error: err.message || err }, '初始化失敗：{error}'), true);
        }
      }));
    });
    readinessBody.querySelectorAll('[data-rd-jump]').forEach((btn) => {
      btn.addEventListener('click', () => launchReadinessToolFlow(rd, Number(btn.dataset.rdJump) || 0));
    });
  };

  const loadReadinessForDir = async (targetDir) => {
    currentReadinessDir = String(targetDir || '').trim();
    if (!readinessBody || !currentReadinessDir) return;
    readinessBody.innerHTML = `<div style="padding:20px;text-align:center;color:var(--muted);font-size:13px;">${esc(azuT('hub.proj.rd_detecting', '正在偵測專案設定狀態…'))}</div>`;
    try {
      const res = await api('/api/hub/registry/readiness', 'POST', { target_dir: currentReadinessDir });
      if (!res || !res.ok) throw new Error((res && res.error) || azuT('hub.proj.rd_detect_failed', '偵測失敗'));
      renderReadinessModal(res.readiness);
    } catch (err) {
      readinessBody.innerHTML = `<div style="padding:20px;text-align:center;color:var(--err);font-size:13px;">${esc(err.message || String(err))}</div>`;
    }
  };

  if (readinessModal) {
    window.bindHubModal(null, readinessModal, readinessCloseBtn, null, null);
    readinessRefreshBtn?.addEventListener('click', () => runBtnTask(readinessRefreshBtn, async () => {
      await loadReadinessForDir(currentReadinessDir);
      if (typeof window.refreshHubRepoSwitcher === 'function') {
        const repos = await window.refreshHubRepoSwitcher({ broadcast: false });
        if (trackedModal && trackedModal.classList.contains('open')) renderTrackedModalList(repos);
      }
    }));
  }

  window.hubOpenRepoReadiness = async (targetDir) => {
    if (!readinessModal || !targetDir) return;
    readinessModal.classList.add('open');
    await loadReadinessForDir(targetDir);
  };
})();

(function initConsoleLogFilter() {
  const pre = document.getElementById('console-pre');
  const fpre = document.getElementById('console-pre-filtered');
  const bar = document.getElementById('console-filter-bar');
  const errCnt = document.getElementById('cf-err-cnt');
  const warnCnt = document.getElementById('cf-warn-cnt');
  if (!pre || !fpre || !bar) return;
  let mode = 'all';
  const ERR_RE = /(\bERROR\b|\bFAIL(?:ED)?:|\[BROKEN\]|\[MISSING\]|\[INLINE\]|Traceback|AssertionError)/i;
  const WARN_RE = /(\bWARN(?:ING)?\b|\[WARN\])/i;
  const apply = () => {
    const raw = pre.textContent || '';
    const lines = raw.split('\n');
    const errLines = lines.filter((l) => ERR_RE.test(l));
    const warnLines = lines.filter((l) => !ERR_RE.test(l) && WARN_RE.test(l));
    if (errCnt) errCnt.textContent = String(errLines.length);
    if (warnCnt) warnCnt.textContent = String(warnLines.length);
    const hasFindings = errLines.length > 0 || warnLines.length > 0;
    bar.style.display = hasFindings ? 'flex' : 'none';
    if (!hasFindings) mode = 'all';
    bar.querySelectorAll('[data-cf]').forEach((b) => b.classList.toggle('active', b.dataset.cf === mode));
    if (mode === 'all') {
      pre.style.display = '';
      fpre.style.display = 'none';
    } else {
      const picked = mode === 'err' ? errLines : warnLines;
      pre.style.display = 'none';
      fpre.style.display = '';
      fpre.textContent = picked.length ? picked.join('\n') : '(0)';
    }
  };
  bar.querySelectorAll('[data-cf]').forEach((b) => {
    b.addEventListener('click', () => { mode = b.dataset.cf || 'all'; apply(); });
  });
  if (typeof MutationObserver === 'function') {
    new MutationObserver(apply).observe(pre, { childList: true, characterData: true, subtree: true });
  }
})();



  // Guided Workflow Scenario Wizard & Quick-Reference Table
  (() => {
    const modal = document.getElementById('hub-scenario-backdrop');
    const bodyEl = document.getElementById('hub-scenario-body');
    const guideBtn = document.getElementById('hub-scen-mode-guide');
    const tableBtn = document.getElementById('hub-scen-mode-table');
    if (!modal || !bodyEl) return;

    const HUB_SCENARIOS = [
      {
        id: 'daily-dev',
        icon: 'gitBranch',
        get title() { return azuT('hub.proj.sc1_title', '日常改程式與提交'); },
        get summary() { return azuT('hub.proj.sc1_sum', '檢視工作區變更、篩選檔案與分段暫存、撰寫 Commit 並安全推送。'); },
        steps: [
          { get title() { return azuT('hub.proj.sc1_s1_t', '檢視變更、篩選檔案與分段暫存'); }, get desc() { return azuT('hub.proj.sc1_s1_d', '用檔名搜尋與 M/A/D/U 篩選定位異動，必要時逐區塊暫存。'); }, get actionLabel() { return azuT('hub.proj.sc1_s1_a', '開啟 Git 工作台'); }, tool: 'git-workbench' },
          { get title() { return azuT('hub.proj.sc1_s2_t', '撰寫提交訊息並推送遠端'); }, get desc() { return azuT('hub.proj.sc1_s2_d', '使用 Conventional Commits 快捷標籤與 Push，或檢查分支差異。'); }, get actionLabel() { return azuT('hub.proj.sc1_s2_a', '切至提交紀錄'); }, tool: 'git-workbench', query: 'tab=commits' },
          { get title() { return azuT('hub.proj.sc1_s3_t', '提交前安全掃描（選用）'); }, get desc() { return azuT('hub.proj.sc1_s3_d', '確認沒有誤把私鑰、大型檔案或暫存檔納入追蹤。'); }, get actionLabel() { return azuT('hub.proj.sc1_s3_a', '開啟 Repo Guard'); }, tool: 'repo-guard' },
        ],
      },
      {
        id: 'release',
        icon: 'tag',
        get title() { return azuT('hub.proj.sc2_title', '準備發佈新版本'); },
        get summary() { return azuT('hub.proj.sc2_sum', '整理版本日誌、跑完發版前總檢、打包發版壓縮檔與設定 Discord 通知。'); },
        steps: [
          { get title() { return azuT('hub.proj.sc2_s1_t', '撰寫或整理版本更新日誌'); }, get desc() { return azuT('hub.proj.sc2_s1_d', '從 Git Commit 自動產生草稿，調整版號與分類。'); }, get actionLabel() { return azuT('hub.proj.sc2_s1_a', '開啟版本日誌工作室'); }, tool: 'version-log' },
          { get title() { return azuT('hub.proj.sc2_s2_t', '檢查與同步 README／LICENSE'); }, get desc() { return azuT('hub.proj.sc2_s2_d', '更新 Badges、專案結構與授權年份，並保留手寫段落。'); }, get actionLabel() { return azuT('hub.proj.sc2_s2_a', '開啟 Repo Docs Studio'); }, tool: 'repo-docs-studio' },
          { get title() { return azuT('hub.proj.sc2_s3_t', '執行發版前總檢精靈'); }, get desc() { return azuT('hub.proj.sc2_s3_d', '一次跑完 Repo Guard、文字編碼、SVG 與單元測試確認。'); }, get actionLabel() { return azuT('hub.proj.sc2_s3_a', '開啟發版前總檢精靈'); }, clickId: 'hub-rd-wiz-btn' },
          { get title() { return azuT('hub.proj.sc2_s4_t', '建置發版壓縮包（含 SHA-256）'); }, get desc() { return azuT('hub.proj.sc2_s4_d', '預覽打包規則並產出乾淨的發佈 ZIP 與校驗碼。'); }, get actionLabel() { return azuT('hub.proj.sc2_s4_a', '開啟 Release Bundle'); }, tool: 'release-bundle' },
          { get title() { return azuT('hub.proj.sc2_s5_t', '確認 Discord 發版公告樣式'); }, get desc() { return azuT('hub.proj.sc2_s5_d', '預覽或微調發版卡片欄位與顏色設定。'); }, get actionLabel() { return azuT('hub.proj.sc2_s5_a', '開啟 Discord Embed'); }, tool: 'embed-studio' },
        ],
      },
      {
        id: 'media',
        icon: 'palette',
        get title() { return azuT('hub.proj.sc3_title', '圖片與媒體素材上架'); },
        get summary() { return azuT('hub.proj.sc3_sum', '一條龍清理 EXIF／版權標記、裁切縮圖、批次轉 WebP 與整理 SVG 圖示。'); },
        steps: [
          { get title() { return azuT('hub.proj.sc3_s1_t', '一條龍媒體發佈流水線（推薦）'); }, get desc() { return azuT('hub.proj.sc3_s1_d', '整合清除 EXIF、尺寸調整與轉 WebP，不需在多個工具間來回切換。'); }, get actionLabel() { return azuT('hub.proj.sc3_s1_a', '開啟媒體發佈流水線'); }, tool: 'media-pipeline' },
          { get title() { return azuT('hub.proj.sc3_s2_t', '單獨檢查 EXIF 與版權資訊'); }, get desc() { return azuT('hub.proj.sc3_s2_d', '需要針對個別圖檔寫入或驗證作者版權欄位時使用。'); }, get actionLabel() { return azuT('hub.proj.sc3_s2_a', '開啟 EXIF 檢查器'); }, tool: 'exif-inspector' },
          { get title() { return azuT('hub.proj.sc3_s3_t', '管理專案 SVG 圖示庫'); }, get desc() { return azuT('hub.proj.sc3_s3_d', '檢查未使用的圖示鍵值或新增統一 SVG 資產。'); }, get actionLabel() { return azuT('hub.proj.sc3_s3_a', '開啟 SVG Studio'); }, tool: 'svg-studio' },
        ],
      },
      {
        id: 'onboard',
        icon: 'sparkle',
        get title() { return azuT('hub.proj.sc4_title', '新專案接入或同步 CI/CD'); },
        get summary() { return azuT('hub.proj.sc4_sum', '為新儲存庫產生 GitHub Actions、同步共用程式庫並檢查工作流依賴版本。'); },
        steps: [
          { get title() { return azuT('hub.proj.sc4_s1_t', '產生或更新 GitHub Workflows'); }, get desc() { return azuT('hub.proj.sc4_s1_d', '套用發版、Pages 部署、CI 測試與 .gitignore 託管區塊。'); }, get actionLabel() { return azuT('hub.proj.sc4_s1_a', '開啟 Workflow 精靈'); }, tool: 'wizard' },
          { get title() { return azuT('hub.proj.sc4_s2_t', '建立 README 與 SPDX 授權檔'); }, get desc() { return azuT('hub.proj.sc4_s2_d', '自動偵測專案技術棧，產生雙語 README 與標準 LICENSE。'); }, get actionLabel() { return azuT('hub.proj.sc2_s2_a', '開啟 Repo Docs Studio'); }, tool: 'repo-docs-studio' },
          { get title() { return azuT('hub.proj.sc4_s3_t', '同步共用前端／工具程式庫'); }, get desc() { return azuT('hub.proj.sc4_s3_d', '比對與更新共用底座檔案並保留本機客製區塊。'); }, get actionLabel() { return azuT('hub.proj.sc4_s3_a', '開啟共用程式庫'); }, tool: 'shared-library' },
          { get title() { return azuT('hub.proj.sc4_s4_t', '稽核 Action 與套件依賴版本'); }, get desc() { return azuT('hub.proj.sc4_s4_d', '檢查工作流 pin 版本與過期依賴。'); }, get actionLabel() { return azuT('hub.proj.sc4_s4_a', '開啟依賴稽核器'); }, tool: 'dep-auditor' },
        ],
      },
      {
        id: 'multi-repo',
        icon: 'refresh',
        get title() { return azuT('hub.proj.sc5_title', '多專案總檢與日常同步'); },
        get summary() { return azuT('hub.proj.sc5_sum', '一次掌握所有受管專案的未提交數、領先／落後與草稿狀態，並批次同步。'); },
        steps: [
          { get title() { return azuT('hub.proj.sc5_s1_t', '檢視多庫同步總覽與釘選常用專案'); }, get desc() { return azuT('hub.proj.sc5_s1_d', '查看全部專案 Git 狀態，一鍵全部 Fetch、安全 Pull 或批次稽核。'); }, get actionLabel() { return azuT('hub.proj.sc5_s1_a', '開啟多庫同步總覽'); }, clickId: 'hub-drift-btn' },
          { get title() { return azuT('hub.proj.sc5_s2_t', '快速開啟指定專案 Hub 或網站預覽'); }, get desc() { return azuT('hub.proj.sc5_s2_d', '切換至個別專案專屬 Hub 或本機靜態預覽伺服器。'); }, get actionLabel() { return azuT('hub.proj.sc5_s2_a', '開啟專案啟動器'); }, clickId: 'hub-open-project-btn' },
        ],
      },
      {
        id: 'site-qa',
        icon: 'search',
        get title() { return azuT('hub.proj.sc6_title', '網站品質、SEO 與翻譯檢查'); },
        get summary() { return azuT('hub.proj.sc6_sum', '發佈前掃描亂碼、外部斷連、Meta／OG／PWA 標籤與介面缺漏翻譯。'); },
        steps: [
          { get title() { return azuT('hub.proj.sc6_s1_t', '檢查文字編碼與 Markdown 語法'); }, get desc() { return azuT('hub.proj.sc6_s1_d', '抓出 BOM、亂碼、未閉合程式碼區塊與無效本地連結。'); }, get actionLabel() { return azuT('hub.proj.sc6_s1_a', '開啟文字編碼檢查'); }, tool: 'text-inspector' },
          { get title() { return azuT('hub.proj.sc6_s2_t', '檢查 SEO、OG 圖與 PWA 設定'); }, get desc() { return azuT('hub.proj.sc6_s2_d', '驗證各頁標題、描述、robots.txt、sitemap 與 manifest。'); }, get actionLabel() { return azuT('hub.proj.sc6_s2_a', '開啟 SEO 檢查器'); }, tool: 'seo-inspector' },
          { get title() { return azuT('hub.proj.sc6_s3_t', '管理 Sitemap、robots.txt 與媒體封鎖規則'); }, get desc() { return azuT('hub.proj.sc6_s3_d', '雙模式配置 sitemap.xml、AI 爬蟲防護、媒體索引與安全鎖定規則。'); }, get actionLabel() { return azuT('hub.proj.sc6_s3_a', '開啟 SEO 工作台'); }, tool: 'seo-studio' },
          { get title() { return azuT('hub.proj.sc6_s4_t', '掃描外部斷連與多語系缺漏'); }, get desc() { return azuT('hub.proj.sc6_s4_d', '確認外部連結可達並補齊介面翻譯鍵值。'); }, get actionLabel() { return azuT('hub.proj.sc6_s4_a', '開啟斷連檢查器'); }, tool: 'link-checker' },
          { get title() { return azuT('hub.proj.sc6_s5_t', '補齊介面多語系翻譯'); }, get desc() { return azuT('hub.proj.sc6_s5_d', '檢視並編輯未翻譯字串與語系包。'); }, get actionLabel() { return azuT('hub.proj.sc6_s5_a', '開啟 i18n Studio'); }, tool: 'i18n-studio' },
        ],
      },
    ];

    let viewMode = 'guide';
    let activeScenId = '';
    const doneKey = 'azu_hub_scen_done_v1';
    const activeKey = 'azu_hub_scen_active_v1';
    const readDone = () => {
      try { return new Set(JSON.parse(sessionStorage.getItem(doneKey) || '[]')); } catch (_) { return new Set(); }
    };
    const saveDone = (setObj) => {
      try { sessionStorage.setItem(doneKey, JSON.stringify(Array.from(setObj))); } catch (_) {}
    };
    const parsePos = (v) => {
      if (v && Number.isFinite(Number(v.x)) && Number.isFinite(Number(v.y))) {
        return { x: Math.round(Number(v.x)), y: Math.round(Number(v.y)) };
      }
      return null;
    };
    const serializeActive = (raw) => {
      const out = {
        id: String(raw.id),
        stepIdx: Number(raw.stepIdx) || 0,
        collapsed: Boolean(raw.collapsed),
        anchor: parsePos(raw.anchor) || parsePos(raw.fabPos),
      };
      if (raw.customScen && Array.isArray(raw.customScen.steps) && raw.customScen.steps.length) {
        out.customScen = raw.customScen;
      }
      return out;
    };
    const readActive = () => {
      try {
        const raw = JSON.parse(sessionStorage.getItem(activeKey) || 'null');
        const hasBuiltin = raw && raw.id && HUB_SCENARIOS.some((s) => s.id === raw.id);
        const hasCustom = raw && raw.id && raw.customScen && Array.isArray(raw.customScen.steps) && raw.customScen.steps.length;
        if (hasBuiltin || hasCustom) return serializeActive(raw);
      } catch (_) {}
      return null;
    };
    const stopActiveRun = () => {
      activeRun = null;
      dockPositioned = false;
      saveActive(null);
      renderDock();
      if (modal.classList.contains('open')) render();
    };
    const saveActive = (st) => {
      try {
        if (!st) sessionStorage.removeItem(activeKey);
        else sessionStorage.setItem(activeKey, JSON.stringify(serializeActive(st)));
      } catch (_) {}
    };
    const hydrateEl = (el) => {
      if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(el);
      if (typeof window.azuApplyI18n === 'function') window.azuApplyI18n(el);
    };
    const setDockXY = (el, pt) => {
      el.style.setProperty('--dock-x', pt.x + 'px');
      el.style.setProperty('--dock-y', pt.y + 'px');
    };
    let activeRun = readActive();
    let dockPositioned = false;
    let suppressDockClickUntil = 0;

    const getScenarioProgress = (sc, doneSet) => {
      let done = 0;
      sc.steps.forEach((_, i) => { if (doneSet.has(sc.id + ':' + i)) done += 1; });
      return { done, total: sc.steps.length };
    };
    const findNextStepIdx = (sc, currentIdx, doneSet) => {
      for (let i = currentIdx + 1; i < sc.steps.length; i += 1) {
        if (!doneSet.has(sc.id + ':' + i)) return i;
      }
      for (let i = 0; i < sc.steps.length; i += 1) {
        if (i !== currentIdx && !doneSet.has(sc.id + ':' + i)) return i;
      }
      return currentIdx + 1 < sc.steps.length ? currentIdx + 1 : -1;
    };

    const getViewportSize = () => ({
      vw: document.documentElement.clientWidth || window.innerWidth,
      vh: document.documentElement.clientHeight || window.innerHeight,
    });
    const clampDockXY = (x, y, w, h) => {
      if (typeof window.azuClampViewportPos === 'function') {
        const pt = window.azuClampViewportPos(x, y, w, h, 8);
        return { x: pt.x, y: pt.y };
      }
      const pad = 8;
      const { vw, vh } = getViewportSize();
      const maxX = Math.max(pad, vw - w - pad);
      const maxY = Math.max(pad, vh - h - pad);
      return {
        x: Math.round(Math.min(Math.max(pad, x), maxX)),
        y: Math.round(Math.min(Math.max(pad, y), maxY)),
      };
    };
    const measureDockTargetSize = (el, isCollapsed) => {
      if (isCollapsed) return { w: 52, h: 52 };
      const { vw } = getViewportSize();
      const maxW = Math.min(880, Math.max(240, vw - 32));
      const bar = el.querySelector('.hub-scen-dock-bar');
      if (bar) {
        const prevPos = bar.style.position;
        const prevVis = bar.style.visibility;
        const prevW = bar.style.width;
        const prevMaxW = bar.style.maxWidth;
        bar.style.position = 'fixed';
        bar.style.visibility = 'hidden';
        bar.style.width = 'max-content';
        bar.style.maxWidth = (maxW - 26) + 'px';
        const r = bar.getBoundingClientRect();
        bar.style.position = prevPos;
        bar.style.visibility = prevVis;
        bar.style.width = prevW;
        bar.style.maxWidth = prevMaxW;
        const w = Math.min(maxW, Math.max(240, Math.ceil(r.width) + 26));
        const h = Math.max(46, Math.min(120, Math.ceil(r.height) + 16));
        return { w, h };
      }
      const w = Math.min(maxW, Math.max(240, el.offsetWidth || 520));
      const h = Math.max(46, Math.min(120, el.offsetHeight || 46));
      return { w, h };
    };
    const getAnchorSide = (anchorPt) => {
      if (!anchorPt) return 'right';
      const { vw } = getViewportSize();
      return (anchorPt.x + 26) < (vw / 2) ? 'left' : 'right';
    };
    const applyDockPosition = (el, instant) => {
      if (!el || !activeRun) return;
      const { vw, vh } = getViewportSize();
      const isCol = Boolean(activeRun.collapsed);
      const { w, h } = measureDockTargetSize(el, isCol);
      let rawX;
      let rawY;
      let side = 'right';
      if (activeRun.anchor) {
        const a = clampDockXY(activeRun.anchor.x, activeRun.anchor.y, 52, 52);
        side = getAnchorSide(a);
        if (isCol) {
          rawX = a.x;
          rawY = a.y;
        } else {
          rawX = side === 'left' ? a.x : (a.x + 52 - w);
          rawY = a.y + Math.round((52 - h) / 2);
        }
      } else if (isCol) {
        side = 'left';
        rawX = 16;
        rawY = vh - h - 16;
      } else {
        side = 'right';
        rawX = Math.round((vw - w) / 2);
        rawY = vh - h - 16;
      }
      el.classList.toggle('anchor-left', side === 'left');
      const pt = clampDockXY(rawX, rawY, w, h);
      if (instant) {
        el.classList.add('no-trans');
        setDockXY(el, pt);
        void el.offsetWidth;
        el.classList.remove('no-trans');
      } else {
        setDockXY(el, pt);
      }
      dockPositioned = true;
    };

    const bindDockDrag = (el) => {
      if (el.dataset.dragBound) return;
      el.dataset.dragBound = '1';
      let dragState = null;
      const onMove = (e) => {
        if (!dragState || e.pointerId !== dragState.pid) return;
        const dx = e.clientX - dragState.sx;
        const dy = e.clientY - dragState.sy;
        if (!dragState.moved) {
          if (Math.hypot(dx, dy) < 5) return;
          dragState.moved = true;
          el.classList.add('dragging');
          try { el.setPointerCapture(e.pointerId); } catch (_) {}
        }
        const pt = clampDockXY(dragState.ox + dx, dragState.oy + dy, dragState.w, dragState.h);
        dragState.nx = pt.x;
        dragState.ny = pt.y;
        setDockXY(el, pt);
      };
      const finish = (e) => {
        if (!dragState || e.pointerId !== dragState.pid) return;
        const wasMoved = dragState.moved;
        const nx = dragState.nx;
        const ny = dragState.ny;
        dragState = null;
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', finish);
        window.removeEventListener('pointercancel', finish);
        if (wasMoved) {
          el.classList.remove('dragging');
          suppressDockClickUntil = Date.now() + 260;
          if (activeRun && Number.isFinite(nx) && Number.isFinite(ny)) {
            if (activeRun.collapsed) {
              activeRun.anchor = clampDockXY(nx, ny, 52, 52);
            } else {
              const bw = el.offsetWidth || 52;
              const bh = el.offsetHeight || 52;
              const isLeft = (nx + bw / 2) < (getViewportSize().vw / 2);
              const ax = isLeft ? nx : (nx + bw - 52);
              const ay = ny + Math.round((bh - 52) / 2);
              activeRun.anchor = clampDockXY(ax, ay, 52, 52);
              el.classList.toggle('anchor-left', isLeft);
            }
            saveActive(activeRun);
          }
        }
      };
      el.addEventListener('pointerdown', (e) => {
        if (e.button !== 0 || !activeRun) return;
        if (!activeRun.collapsed && e.target.closest('.hub-scen-dock-actions')) return;
        const rect = el.getBoundingClientRect();
        const varX = parseFloat(el.style.getPropertyValue('--dock-x'));
        const varY = parseFloat(el.style.getPropertyValue('--dock-y'));
        const ox = Number.isFinite(varX) ? varX : rect.left;
        const oy = Number.isFinite(varY) ? varY : rect.top;
        dragState = {
          pid: e.pointerId,
          sx: e.clientX,
          sy: e.clientY,
          ox,
          oy,
          w: el.offsetWidth || rect.width,
          h: el.offsetHeight || rect.height,
          nx: ox,
          ny: oy,
          moved: false,
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', finish);
        window.addEventListener('pointercancel', finish);
      });
    };

    let dockEl = document.getElementById('hub-scen-dock');
    const ensureDock = () => {
      if (dockEl && document.body.contains(dockEl)) return dockEl;
      dockEl = document.createElement('div');
      dockEl.id = 'hub-scen-dock';
      dockEl.className = 'hub-scen-dock hidden';
      dockEl.setAttribute('role', 'region');
      dockEl.setAttribute('aria-label', azuT('hub.proj.dock_aria', '情境引導進度列'));
      document.body.appendChild(dockEl);
      bindDockDrag(dockEl);
      return dockEl;
    };

    const syncDockListBtn = () => {
      if (!dockEl) return;
      const listBtn = dockEl.querySelector('#hub-scen-dock-list');
      if (!listBtn) return;
      const isOpen = modal.classList.contains('open');
      const sp = listBtn.querySelector('span');
      const label = isOpen ? azuT('common.shared.collapse_list', '收合清單') : azuT('common.shared.expand_list', '展開清單');
      if (sp) {
        if (typeof window.azuSetText === 'function') window.azuSetText(sp, label);
        else sp.textContent = label;
      }
      listBtn.classList.toggle('primary', isOpen);
    };

    const closeModal = () => {
      modal.classList.remove('open');
      syncDockListBtn();
    };
    const launchStep = (step) => {
      closeModal();
      if (step.clickId) {
        const targetBtn = document.getElementById(step.clickId);
        if (targetBtn) targetBtn.click();
        return;
      }
      if (step.tool && typeof openTool === 'function') {
        const dir = (typeof window.getHubActiveTargetDir === 'function' ? window.getHubActiveTargetDir() : '').trim();
        const qParts = [];
        if (step.query) qParts.push(step.query);
        if (dir) qParts.push('target_dir=' + encodeURIComponent(dir));
        openTool(step.tool, qParts.join('&'));
      }
    };

    const getScenarioById = (id) => HUB_SCENARIOS.find((x) => x.id === id)
      || (activeRun && activeRun.id === id && activeRun.customScen ? activeRun.customScen : null);

    window.hubStartCustomScenario = (scenObj, startIdx = 0, preDoneIndices = null) => {
      if (!scenObj || !scenObj.id || !Array.isArray(scenObj.steps) || !scenObj.steps.length) return;
      const ds = readDone();
      const prefix = scenObj.id + ':';
      Array.from(ds).forEach((k) => { if (k.startsWith(prefix)) ds.delete(k); });
      if (Array.isArray(preDoneIndices)) {
        preDoneIndices.forEach((i) => { if (Number.isInteger(i) && i >= 0 && i < scenObj.steps.length) ds.add(prefix + i); });
      }
      saveDone(ds);
      const idx = Math.max(0, Math.min(Number(startIdx) || 0, scenObj.steps.length - 1));
      activeRun = {
        id: scenObj.id,
        stepIdx: idx,
        collapsed: false,
        anchor: activeRun ? activeRun.anchor : null,
        customScen: scenObj,
      };
      saveActive(activeRun);
      launchStep(scenObj.steps[idx]);
      renderDock();
    };

    const renderDock = () => {
      const el = ensureDock();
      if (!activeRun) {
        el.classList.add('hidden');
        el.classList.remove('collapsed');
        return;
      }
      const sc = getScenarioById(activeRun.id);
      if (!sc) {
        activeRun = null;
        saveActive(null);
        el.classList.add('hidden');
        return;
      }
      const stepIdx = Math.max(0, Math.min(activeRun.stepIdx, sc.steps.length - 1));
      activeRun.stepIdx = stepIdx;
      const st = sc.steps[stepIdx];
      const doneSet = readDone();
      const prog = getScenarioProgress(sc, doneSet);
      const isStepDone = doneSet.has(sc.id + ':' + stepIdx);
      const allDone = prog.done >= prog.total;
      const nextIdx = findNextStepIdx(sc, stepIdx, doneSet);

      const isModalOpen = modal.classList.contains('open');
      el.classList.remove('hidden');
      el.classList.toggle('collapsed', Boolean(activeRun.collapsed));
      el.innerHTML =
        `<button type="button" class="hub-scen-dock-fab" id="hub-scen-dock-expand" title="${esc(azuT('hub.proj.dock_expand_title', '展開情境引導進度列'))}" aria-label="${esc(azuT('hub.proj.dock_expand_title', '展開情境引導進度列'))}">` +
          `<span class="ico-svg" data-svg="sparkle"></span>` +
          `<span class="hub-scen-dock-fab-prog">${prog.done}/${prog.total}</span>` +
        `</button>` +
        `<div class="hub-scen-dock-bar">` +
          `<div class="hub-scen-dock-info" id="hub-scen-dock-info" title="${esc(azuT('hub.proj.dock_reopen_step', '重新開啟目前步驟'))}">` +
            `<span class="hub-scen-dock-ico" data-svg="sparkle"></span>` +
            `<span class="hub-scen-dock-scen">${esc(sc.title)}</span>` +
            `<span class="hub-scen-dock-prog${allDone ? ' all-done' : ''}">${prog.done}/${prog.total}</span>` +
            `<span class="hub-scen-dock-sep">·</span>` +
            `<span class="hub-scen-dock-step">${stepIdx + 1}. ${esc(st.title)}</span>` +
          `</div>` +
          `<div class="hub-scen-dock-actions">` +
            `<button type="button" id="hub-scen-dock-done" class="azu-btn xs${isStepDone ? ' hub-scen-dock-undo' : ' primary'}"><span data-svg="${isStepDone ? 'undo' : 'check'}"></span><span>${esc(isStepDone ? azuT('hub.proj.dock_undo_done', '取消完成') : azuT('hub.proj.dock_mark_done', '標記完成'))}</span></button>` +
            (nextIdx >= 0 ? `<button type="button" id="hub-scen-dock-next" class="azu-btn xs"><span>${esc(azuT('hub.proj.dock_next', '下一步'))}</span><span data-svg="chevronRight"></span></button>` : '') +
            `<button type="button" id="hub-scen-dock-list" class="azu-btn xs${isModalOpen ? ' primary' : ''}"><span>${esc(isModalOpen ? azuT('common.shared.collapse_list', '收合清單') : azuT('common.shared.expand_list', '展開清單'))}</span></button>` +
            (sc.returnTo ? `<button type="button" id="hub-scen-dock-back" class="azu-btn xs${allDone ? ' primary' : ''}"><span data-svg="${allDone && sc.returnTo.rerunBtnId ? 'refresh' : 'arrowLeft'}"></span><span>${esc(allDone && sc.returnTo.rerunBtnId ? (sc.returnTo.rerunLabel || sc.returnTo.label || azuT('common.shared.back', '返回')) : (sc.returnTo.label || azuT('common.shared.back', '返回')))}</span></button>` : '') +
            `<button type="button" id="hub-scen-dock-close" class="azu-btn xs hub-scen-dock-icon-btn" title="${esc(azuT('hub.proj.dock_close_title', '結束情境引導'))}" aria-label="${esc(azuT('hub.proj.dock_close_title', '結束情境引導'))}"><span data-svg="x"></span></button>` +
            `<button type="button" id="hub-scen-dock-min" class="azu-btn xs hub-scen-dock-icon-btn" title="${esc(azuT('hub.proj.dock_min_title', '收合引導'))}" aria-label="${esc(azuT('hub.proj.dock_min_title', '收合引導'))}"><span data-svg="chevronsDown"></span></button>` +
          `</div>` +
        `</div>`;

      const fabBtn = el.querySelector('#hub-scen-dock-expand');
      if (fabBtn) fabBtn.onclick = () => {
        if (Date.now() < suppressDockClickUntil) return;
        activeRun.collapsed = false;
        saveActive(activeRun);
        el.classList.remove('collapsed');
        applyDockPosition(el, false);
      };
      const infoEl = el.querySelector('#hub-scen-dock-info');
      if (infoEl) infoEl.onclick = () => {
        if (Date.now() < suppressDockClickUntil) return;
        launchStep(st);
      };
      const doneBtn = el.querySelector('#hub-scen-dock-done');
      if (doneBtn) doneBtn.onclick = () => {
        const ds = readDone();
        const k = sc.id + ':' + stepIdx;
        if (ds.has(k)) {
          ds.delete(k);
        } else {
          ds.add(k);
          const nextAfter = findNextStepIdx(sc, stepIdx, ds);
          const newProg = getScenarioProgress(sc, ds);
          if (newProg.done >= newProg.total) {
            if (typeof window.azuToast === 'function') window.azuToast(azuT('hub.proj.dock_all_done_toast', '已完成此情境的全部步驟！'));
          } else if (nextAfter >= 0) {
            activeRun.stepIdx = nextAfter;
            saveActive(activeRun);
          }
        }
        saveDone(ds);
        renderDock();
        if (modal.classList.contains('open')) render();
      };
      const nextBtn = el.querySelector('#hub-scen-dock-next');
      if (nextBtn) nextBtn.onclick = () => {
        if (nextIdx >= 0 && sc.steps[nextIdx]) {
          activeRun.stepIdx = nextIdx;
          saveActive(activeRun);
          launchStep(sc.steps[nextIdx]);
          renderDock();
        }
      };
      const listBtn = el.querySelector('#hub-scen-dock-list');
      if (listBtn) listBtn.onclick = () => {
        if (modal.classList.contains('open')) {
          closeModal();
        } else {
          activeScenId = sc.id;
          viewMode = 'guide';
          modal.classList.add('open');
          render();
          syncDockListBtn();
        }
      };
      const backDockBtn = el.querySelector('#hub-scen-dock-back');
      if (backDockBtn && sc.returnTo) backDockBtn.onclick = () => {
        if (sc.returnTo.readinessRepo && typeof window.hubOpenRepoReadiness === 'function') {
          closeModal();
          window.hubOpenRepoReadiness(sc.returnTo.readinessRepo);
          if (typeof window.refreshHubRepoSwitcher === 'function') window.refreshHubRepoSwitcher({ broadcast: false });
          return;
        }
        const shouldRerun = Boolean(allDone && sc.returnTo.rerunBtnId);
        const rerunId = sc.returnTo.rerunBtnId;
        closeModal();
        if (typeof showHome === 'function' && hub.activeToolId) showHome();
        if (sc.returnTo.tab && typeof switchHubTab === 'function') switchHubTab(sc.returnTo.tab);
        if (sc.returnTo.detailsId) {
          const det = document.getElementById(sc.returnTo.detailsId);
          if (det) {
            det.open = true;
            if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, det, { align: 'nearest', padTop: 12, sync: true });
            else det.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
          }
        }
        if (shouldRerun) {
          stopActiveRun();
          const rb = document.getElementById(rerunId);
          if (rb && !rb.disabled) rb.click();
        }
      };
      const minBtn = el.querySelector('#hub-scen-dock-min');
      if (minBtn) minBtn.onclick = () => {
        activeRun.collapsed = true;
        saveActive(activeRun);
        el.classList.add('collapsed');
        applyDockPosition(el, false);
      };
      const closeBtn = el.querySelector('#hub-scen-dock-close');
      if (closeBtn) closeBtn.onclick = stopActiveRun;

      hydrateEl(el);
      applyDockPosition(el, !dockPositioned);
    };

    const render = () => {
      if (guideBtn) guideBtn.classList.toggle('primary', viewMode === 'guide');
      if (tableBtn) tableBtn.classList.toggle('primary', viewMode === 'table');

      if (viewMode === 'table') {
        const rowsHtml = HUB_SCENARIOS.map((sc) => {
          const btns = sc.steps.map((st, idx) => `<button type="button" class="azu-btn xs" data-scen-quick="${esc(sc.id)}:${idx}">${esc(st.actionLabel)}</button>`).join('');
          return `<tr><td><strong>${esc(sc.title)}</strong><div style="font-size:11.5px;color:var(--muted);margin-top:2px;">${esc(sc.summary)}</div></td><td><div style="display:flex;gap:5px;flex-wrap:wrap;">${btns}</div></td></tr>`;
        }).join('');
        bodyEl.innerHTML = `<div style="font-size:12px;color:var(--muted);margin-bottom:8px;">${esc(azuT('hub.proj.quick_ref_hint', '點擊右側任一工具按鈕即可直接開啟對應功能（若頂部已選取專案將自動帶入）。'))}</div>` +
          `<div style="overflow-x:auto;"><table class="azu-table"><thead><tr><th style="width:42%;">${esc(azuT('hub.proj.col_scenario', '使用情境'))}</th><th>${esc(azuT('hub.proj.col_rec_tools', '建議開啟工具（依序）'))}</th></tr></thead><tbody>${rowsHtml}</tbody></table></div>`;
        bodyEl.querySelectorAll('[data-scen-quick]').forEach((b) => {
          b.onclick = () => {
            const [sid, sidx] = String(b.getAttribute('data-scen-quick') || '').split(':');
            const sc = HUB_SCENARIOS.find((x) => x.id === sid);
            if (sc && sc.steps[Number(sidx)]) launchStep(sc.steps[Number(sidx)]);
          };
        });
      } else if (!activeScenId) {
        const doneSet = readDone();
        bodyEl.innerHTML = `<div style="font-size:12.5px;color:var(--muted);margin-bottom:10px;">${esc(azuT('hub.proj.pick_task_hint', '選擇你現在想完成的任務，系統會列出建議步驟與一鍵入口：'))}</div>` +
          `<div class="hub-scen-grid">` +
          HUB_SCENARIOS.map((sc) => {
            const prog = getScenarioProgress(sc, doneSet);
            const isCurrent = Boolean(activeRun && activeRun.id === sc.id);
            const allDone = prog.done >= prog.total;
            const badge = isCurrent
              ? `<span class="hub-scen-badge${allDone ? ' ok' : ''}"><span>${esc(allDone ? azuT('common.shared.all_done', '全部完成') : azuT('hub.proj.badge_in_progress', '進行中'))}</span><span>${prog.done}/${prog.total}</span></span>`
              : (prog.done > 0 ? `<span class="hub-scen-badge${allDone ? ' ok' : ''}">${prog.done}/${prog.total}</span>` : '');
            return `<button type="button" class="hub-scen-card${isCurrent ? ' active' : ''}" data-scen-pick="${esc(sc.id)}">
            <div class="hub-scen-card-title"><span data-svg="${esc(sc.icon)}"></span><span>${esc(sc.title)}</span>${badge}</div>
            <div class="hub-scen-card-desc">${esc(sc.summary)}</div>
            <div style="margin-top:auto;padding-top:4px;font-size:11px;color:var(--accent);font-weight:600;">${esc(azuT('hub.proj.steps_count_link', { count: sc.steps.length }, '{count} 個建議步驟 →'))}</div>
          </button>`;
          }).join('') +
          `</div>`;
        bodyEl.querySelectorAll('[data-scen-pick]').forEach((card) => {
          card.onclick = () => { activeScenId = card.getAttribute('data-scen-pick') || ''; render(); };
        });
      } else {
        const sc = getScenarioById(activeScenId) || HUB_SCENARIOS[0];
        const doneSet = readDone();
        const prog = getScenarioProgress(sc, doneSet);
        const allDone = prog.done >= prog.total;
        const stepsHtml = sc.steps.map((st, idx) => {
          const k = sc.id + ':' + idx;
          const isDone = doneSet.has(k);
          const isCur = Boolean(activeRun && activeRun.id === sc.id && activeRun.stepIdx === idx);
          return `<div class="hub-scen-step${isDone ? ' done' : ''}${isCur ? ' current' : ''}">
            <div class="hub-scen-step-left">
              <input type="checkbox" data-scen-chk="${esc(k)}" ${isDone ? 'checked' : ''} style="margin-top:4px;cursor:pointer;" aria-label="${esc(azuT('hub.proj.mark_step_aria', '標記步驟完成'))}" />
              <span class="hub-scen-step-num">${idx + 1}</span>
              <div style="min-width:0;">
                <div style="font-size:13px;font-weight:600;display:flex;align-items:center;gap:6px;flex-wrap:wrap;"><span>${esc(st.title)}</span>${isCur && !isDone ? `<span class="hub-scen-badge">${esc(azuT('hub.proj.badge_in_progress', '進行中'))}</span>` : ''}</div>
                <div style="font-size:12px;color:var(--muted);margin-top:2px;">${esc(st.desc)}</div>
              </div>
            </div>
            <button type="button" class="azu-btn small primary" data-scen-run="${idx}">${esc(st.actionLabel)}</button>
          </div>`;
        }).join('');
        bodyEl.innerHTML = `<div class="azu-row" style="justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
            <div class="azu-row" style="gap:8px;align-items:center;">
              <button type="button" id="hub-scen-back-btn" class="azu-btn small"><span data-svg="arrowLeft"></span><span>${esc(azuT('hub.proj.btn_all_scenarios', '所有情境'))}</span></button>
              <strong style="font-size:14px;">${esc(sc.title)}</strong>
              <span class="hub-scen-badge${allDone ? ' ok' : ''}">${prog.done}/${prog.total}</span>
            </div>
            <button type="button" id="hub-scen-reset-chk" class="azu-btn xs">${esc(azuT('hub.proj.btn_reset_checks', '重設勾選'))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">${stepsHtml}</div>`;
        const backBtn = document.getElementById('hub-scen-back-btn');
        if (backBtn) backBtn.onclick = () => { activeScenId = ''; render(); };
        const resetChk = document.getElementById('hub-scen-reset-chk');
        if (resetChk) resetChk.onclick = () => {
          const ds = readDone();
          sc.steps.forEach((_, idx) => ds.delete(sc.id + ':' + idx));
          saveDone(ds);
          render();
          renderDock();
        };
        bodyEl.querySelectorAll('[data-scen-chk]').forEach((chk) => {
          chk.onchange = () => {
            const ds = readDone();
            const k = chk.getAttribute('data-scen-chk') || '';
            if (chk.checked) ds.add(k); else ds.delete(k);
            saveDone(ds);
            render();
            renderDock();
          };
        });
        bodyEl.querySelectorAll('[data-scen-run]').forEach((btn) => {
          btn.onclick = () => {
            const idx = Number(btn.getAttribute('data-scen-run'));
            activeRun = {
              id: sc.id,
              stepIdx: idx,
              collapsed: false,
              anchor: activeRun ? activeRun.anchor : null,
            };
            saveActive(activeRun);
            if (sc.steps[idx]) launchStep(sc.steps[idx]);
            renderDock();
          };
        });
      }
      hydrateEl(bodyEl);
    };

    const openScenarioModal = (mode) => {
      document.getElementById('nav-menu-wrap')?.classList.remove('open');
      if (mode) viewMode = mode;
      activeScenId = (activeRun && activeRun.id) ? activeRun.id : '';
      modal.classList.add('open');
      render();
      syncDockListBtn();
    };
    let resizeRaf = 0;
    window.addEventListener('resize', () => {
      if (resizeRaf || !activeRun || !dockEl || dockEl.classList.contains('hidden')) return;
      resizeRaf = window.requestAnimationFrame(() => {
        resizeRaf = 0;
        if (activeRun && dockEl && !dockEl.classList.contains('hidden')) applyDockPosition(dockEl, true);
      });
    });
    if (activeRun) renderDock();
    window.hubOpenScenarioGuide = openScenarioModal;
    document.getElementById('hub-scenario-btn')?.addEventListener('click', () => openScenarioModal('guide'));
    document.getElementById('hub-scenario-menu-btn')?.addEventListener('click', () => openScenarioModal('guide'));
    document.getElementById('hub-scenario-close-btn')?.addEventListener('click', closeModal);
    modal.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && modal.classList.contains('open')) closeModal(); });
    if (guideBtn) guideBtn.onclick = () => { viewMode = 'guide'; render(); };
    if (tableBtn) tableBtn.onclick = () => { viewMode = 'table'; render(); };
  })();

if (typeof window.azuRegisterCommands === 'function') {
  window.azuRegisterCommands([
    { id: 'hub-scenario-guide', get label() { return azuT('hub.ui.scenario_guide_quick_reference', '情境引導與工具速查'); }, cat: 'Hub', keywords: 'scenario guide wizard quickstart help', run: () => { if (typeof window.hubOpenScenarioGuide === 'function') window.hubOpenScenarioGuide('guide'); } },
    { id: 'hub-open-drift', get label() { return azuT('hub.proj.cmd_open_drift', '開啟多庫同步與漂移總覽'); }, get cat() { return azuT('hub.proj.cmd_cat_hub', 'Hub 中控台'); }, keywords: 'drift sync multi repo', run: () => { const b = document.getElementById('hub-drift-btn'); if (b) b.click(); } },
  ]);
}

// Bind drag-resize size persistence for all Hub modals
(function bindHubModalSizePersistence() {
  if (typeof window.azuPersistModalSize !== 'function') return;
  const specs = [
    ['tool-layout-modal', 'azu_modal_size_hub_tool_layout'],
    ['backup-modal', 'azu_modal_size_hub_backup'],
    ['hub-drift-backdrop', 'azu_modal_size_hub_drift'],
    ['hub-meta-backdrop', 'azu_modal_size_hub_meta'],
    ['hub-projects-backdrop', 'azu_modal_size_hub_projects'],
    ['hub-scenario-backdrop', 'azu_modal_size_hub_scenario'],
  ];
  for (const [bdId, key] of specs) {
    const bd = document.getElementById(bdId);
    const card = bd ? bd.querySelector('.azu-modal') : null;
    if (bd && card && !card.dataset.azuSizeBound) {
      card.dataset.azuSizeBound = '1';
      window.azuPersistModalSize(card, key, () => bd.classList.contains('open') || bd.style.display === 'flex');
    }
  }
})();
