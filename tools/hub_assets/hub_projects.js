(() => {
  const hubPill = (text, cls, cnt) => `<span class="pill ${cls}" style="font-size:11px;"><span>${esc(text)}</span>${cnt ? ` (${cnt})` : ''}</span>`;
  function bindHubModal(openBtn, modal, closeBtn, refreshBtn, onOpen) {
    if (!openBtn || !modal) return () => {};
    const closeModal = () => modal.classList.remove('open');
    openBtn.addEventListener('click', () => {
      document.getElementById('nav-menu-wrap')?.classList.remove('open');
      modal.classList.add('open');
      if (onOpen) onOpen();
    });
    refreshBtn?.addEventListener('click', () => { if (onOpen) onOpen(); });
    closeBtn?.addEventListener('click', closeModal);
    modal.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });
    return closeModal;
  }

  // Drift modal
  (() => {
    const openBtn = document.getElementById('hub-drift-btn');
    const modal = document.getElementById('hub-drift-backdrop');
    const bodyEl = document.getElementById('hub-drift-body');
    if (!openBtn || !modal || !bodyEl) return;
    let closeModal = () => modal.classList.remove('open');
    async function loadDrift() {
      bodyEl.innerHTML = '<div style="padding:18px;text-align:center;color:var(--muted);">正在掃描所有已登記專案…</div>';
      try {
        const data = await window.azuFetch('/api/hub/drift', { checkOk: false });
        const rows = data.repos || [];
        if (!rows.length) {
          bodyEl.innerHTML = '<div style="padding:18px;text-align:center;color:var(--muted);">尚未登記任何專案，請先於 Workflow Setup Wizard 開啟並套用專案。</div>';
          return;
        }
        const s = data.summary || {};
        const trHtml = rows.map((row) => {
          const wfBadge = !row.exists ? hubPill('找不到目錄', 'err') : (row.wf_changed > 0 || row.wf_status === 'outdated' || row.wf_status === 'drift' ? hubPill('有差異', 'warn', row.wf_changed || 1) : hubPill('最新', 'ok'));
          const libBadge = !row.exists ? hubPill('-', '') : (row.lib_status === 'unmanaged' ? hubPill('未託管', '') : (row.lib_changed > 0 || row.lib_status === 'outdated' || row.lib_status === 'drift' ? hubPill('落後', 'warn', row.lib_changed || 1) : hubPill('最新', 'ok')));
          const draftBadge = (row.draft_logs && row.draft_logs.length) ? hubPill(row.draft_logs.join(', '), 'warn') : hubPill('無草稿', 'ok');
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
          const acts = row.exists
            ? `<div style="display:flex;gap:6px;flex-wrap:wrap;"><button type="button" class="btn" style="padding:3px 8px;font-size:11.5px;" data-drift-tool="wizard" data-drift-dir="${esc(row.target_dir)}">${esc('開精靈')}</button><button type="button" class="btn" style="padding:3px 8px;font-size:11.5px;" data-drift-tool="shared-library" data-drift-dir="${esc(row.target_dir)}">${esc('開共用庫')}</button><button type="button" class="btn" style="padding:3px 8px;font-size:11.5px;" data-drift-tool="version-log" data-drift-dir="${esc(row.target_dir)}">${esc('開日誌')}</button></div>`
            : '-';
          return `<tr><td><strong>${esc(row.repo_name)}</strong><div style="font-size:11px;color:var(--muted);">${esc(row.target_dir)}</div></td><td>${gitBadge}</td><td>${wfBadge}</td><td>${libBadge}</td><td>${draftBadge}</td><td>${acts}</td></tr>`;
        }).join('');
        const sumBar = `<span>${esc('受管專案')}</span>: <strong>${s.total || 0}</strong> ｜ <span>${esc('Workflow 待同步')}</span>: <strong>${s.wf_drift || 0}</strong> ｜ <span>${esc('共用程式庫落後')}</span>: <strong>${s.lib_drift || 0}</strong> ｜ <span>${esc('含草稿日誌')}</span>: <strong>${s.with_drafts || 0}</strong>`;
        bodyEl.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:10px;font-size:12.5px;color:var(--muted);"><div>${sumBar}</div><div style="display:flex;gap:6px;"><button type="button" id="hub-drift-fetch-btn" class="btn" style="padding:4px 10px;font-size:12px;">全部 Fetch</button><button type="button" id="hub-drift-pull-btn" class="btn" style="padding:4px 10px;font-size:12px;" title="僅對工作區乾淨且落後遠端的專案執行 git pull --ff-only">安全 Pull</button></div></div>` +
          `<table class="azu-table"><thead><tr><th>專案</th><th>Git 狀態</th><th>Workflow 同步</th><th>共用函式庫</th><th>草稿日誌</th><th>操作</th></tr></thead><tbody>${trHtml}</tbody></table>`;
        const fetchBtn = document.getElementById('hub-drift-fetch-btn');
        if (fetchBtn) {
          fetchBtn.addEventListener('click', async () => {
            fetchBtn.disabled = true;
            hubToast('正在背景執行全部專案 git fetch…');
            try {
              const res = await window.azuFetch('/api/hub/git-fetch-all', { method: 'POST', body: {}, checkOk: false });
              hubToast(`Fetch 完成（成功 ${res.fetched || 0}、失敗 ${res.failed || 0}）`, !!(res && res.failed));
              await loadDrift();
            } catch (err) {
              hubToast('Fetch 失敗：' + (err && err.message || String(err)), true);
              fetchBtn.disabled = false;
            }
          });
        }
        const pullBtn = document.getElementById('hub-drift-pull-btn');
        if (pullBtn) {
          pullBtn.addEventListener('click', async () => {
            pullBtn.disabled = true;
            hubToast('正在執行安全 Pull (--ff-only)…');
            try {
              const res = await window.azuFetch('/api/hub/git-pull-all', { method: 'POST', body: {}, checkOk: false });
              hubToast(`安全 Pull 完成（更新 ${res.pulled || 0}、略過 ${res.skipped || 0}、失敗 ${res.failed || 0}）`, !!(res && res.failed));
              await loadDrift();
            } catch (err) {
              hubToast('安全 Pull 失敗：' + (err && err.message || String(err)), true);
              pullBtn.disabled = false;
            }
          });
        }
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
        bodyEl.innerHTML = `<div style="padding:16px;color:#f87171;"><span>${esc('載入失敗')}</span>: ${esc(err && err.message || String(err))}</div>`;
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
      hubToast(isPreview ? '正在啟動網站預覽…' : '正在啟動專案 Hub…');
      try {
        const endpoint = isPreview ? '/api/hub/open-project-preview' : '/api/hub/open-project-hub';
        const res = await api(endpoint, 'POST', { target_dir: dir });
        if (res && res.url) window.open(res.url, '_blank', 'noopener');
      } catch (err) {
        hubToast(`${isPreview ? '啟動網站預覽失敗' : '啟動專案 Hub 失敗'}：` + err.message, true);
      }
    }

    async function loadProjects() {
      bodyEl.innerHTML = '<div style="padding:18px;text-align:center;color:var(--muted);">正在載入已登記專案…</div>';
      try {
        const data = await window.azuFetch('/api/hub/managed-projects', { checkOk: false });
        const rows = (data && data.projects) || [];
        let html = '';
        if (pickedDir) {
          html += `<div style="margin-bottom:12px;padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--card-2);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <div><div style="font-size:11.5px;color:var(--muted);">已選擇資料夾</div><div style="font-weight:600;word-break:break-all;">${esc(pickedDir)}</div></div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn primary" style="padding:4px 10px;font-size:12px;" data-proj-act="hub" data-proj-dir="${esc(pickedDir)}">${esc('開啟專案 Hub')}</button>
              <button type="button" class="btn" style="padding:4px 10px;font-size:12px;" data-proj-act="preview" data-proj-dir="${esc(pickedDir)}">${esc('預覽網站')}</button>
            </div>
          </div>`;
        }
        if (!rows.length) {
          html += '<div style="padding:18px;text-align:center;color:var(--muted);">尚未登記任何專案，請點擊上方「瀏覽資料夾…」直接選擇網站或專案目錄。</div>';
        } else {
          const trHtml = rows.map((row) => {
            let badges = '';
            if (!row.exists) {
              badges = hubPill('找不到目錄', 'err');
            } else {
              const parts = [];
              if (row.has_site) parts.push(hubPill('含網站', 'ok'));
              if (row.has_logs) parts.push(hubPill('含日誌', ''));
              if (!parts.length) parts.push(hubPill('純資料夾', ''));
              badges = parts.join(' ');
            }
            const acts = row.exists
              ? `<div style="display:flex;gap:6px;flex-wrap:wrap;"><button type="button" class="btn primary" style="padding:3px 9px;font-size:11.5px;" data-proj-act="hub" data-proj-dir="${esc(row.target_dir)}">${esc('開啟 Hub')}</button>${row.has_site ? `<button type="button" class="btn" style="padding:3px 9px;font-size:11.5px;" data-proj-act="preview" data-proj-dir="${esc(row.target_dir)}">${esc('預覽網站')}</button>` : ''}</div>`
              : '-';
            return `<tr><td><strong>${esc(row.repo_name)}</strong><div style="font-size:11px;color:var(--muted);">${esc(row.target_dir)}</div></td><td>${badges}</td><td>${acts}</td></tr>`;
          }).join('');
          html += `<table class="azu-table"><thead><tr><th>專案</th><th>網站／日誌</th><th>操作</th></tr></thead><tbody>${trHtml}</tbody></table>`;
        }
        bodyEl.innerHTML = html;
        bodyEl.querySelectorAll('[data-proj-act]').forEach((btn) => {
          btn.addEventListener('click', () => {
            launchAction(btn.getAttribute('data-proj-act'), btn.getAttribute('data-proj-dir') || '');
          });
        });
        if (typeof window.azuApplyI18n === 'function') window.azuApplyI18n(bodyEl);
      } catch (err) {
        bodyEl.innerHTML = `<div style="padding:16px;color:#f87171;"><span>${esc('載入失敗')}</span>: ${esc(err && err.message || String(err))}</div>`;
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
        hubToast(`${'選擇資料夾失敗'}：${err.message}`, true);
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
        hubToast(payload.reset ? '已還原預設 Hub 標題與說明' : '已儲存 Hub 標題與說明');
      } catch (err) {
        hubToast(`${'儲存設定失敗'}：` + err.message, true);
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
  const broadcast = (dir) => {
    document.querySelectorAll('iframe.tool-frame').forEach((f) => {
      try { f.contentWindow.postMessage({ type: 'azu-active-repo', targetDir: dir }, '*'); } catch {}
    });
  };
  sel.addEventListener('change', () => {
    const val = sel.value || '';
    try { localStorage.setItem('azu_hub_active_repo', val); } catch {}
    if (val) broadcast(val);
  });
  let _repoSwitcherLoaded = false;
  window.loadHubRepoSwitcher = function loadHubRepoSwitcher(isProjectHub) {
    if (isProjectHub || _repoSwitcherLoaded) return;
    _repoSwitcherLoaded = true;
    api('/api/registry/list').then((data) => {
      const repos = (data && Array.isArray(data.repos)) ? data.repos : [];
      if (!repos.length) return;
      sel.innerHTML = `<option value="">-- 切換專案 --</option>` + repos.map((r) =>
        `<option value="${esc(r.target_dir || '')}">${esc(r.repo_name || r.target_dir || '')}</option>`
      ).join('');
      let saved = '';
      try { saved = localStorage.getItem('azu_hub_active_repo') || ''; } catch {}
      if (saved && repos.some((r) => r.target_dir === saved)) {
        sel.value = saved;
      }
      sel.style.display = '';
    }).catch(() => {});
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

