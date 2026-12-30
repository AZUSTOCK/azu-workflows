function stopDepPoll() {
  if (_depPollTimer) { clearInterval(_depPollTimer); _depPollTimer = null; }
}
async function loadDepPythonEnvs(taskId, pkgs) {
  const wrap = document.getElementById('dep-modal-envs-wrap');
  const listEl = document.getElementById('dep-modal-envs');
  if (!wrap || !listEl) return;
  wrap.style.display = 'none';
  listEl.innerHTML = '';
  try {
    const res = await api(`/api/hub/python-envs?packages=${encodeURIComponent(pkgs.join(','))}`);
    const envs = (res && res.envs) || [];
    const others = envs.filter(e => !e.active);
    if (!others.length) return;
    wrap.style.display = 'flex';
    listEl.innerHTML = others.map((env, idx) => {
      const badge = env.has_all
        ? `<span class="tag" style="border-color:rgba(34,197,94,0.5);color:#4ade80;">${esc(azuT('hub.tasks.dep_has_pkgs', '已具備所需套件'))}</span>`
        : `<span class="tag" style="opacity:.75;">${esc(azuT('hub.tasks.dep_still_missing', { missing: (env.missing || []).join(', ') }, '仍缺 {missing}'))}</span>`;
      return `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);">
        <div style="min-width:0;flex:1;">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <strong style="font-size:12px;">Python ${esc(env.version || '?')}</strong>${badge}
          </div>
          <code style="font-size:11px;color:var(--muted);word-break:break-all;">${esc(env.executable)}</code>
        </div>
        <button type="button" class="btn small" data-switch-py-idx="${idx}" style="white-space:nowrap;">${esc(azuT('hub.tasks.dep_switch_py_btn', '改用此版本並重跑'))}</button>
      </div>`;
    }).join('');
    listEl.querySelectorAll('[data-switch-py-idx]').forEach(btn => {
      btn.onclick = async () => {
        const picked = others[Number(btn.dataset.switchPyIdx)];
        if (!picked) return;
        btn.disabled = true;
        btn.textContent = azuT('hub.tasks.dep_switching', '切換中…');
        try {
          await api('/api/hub/set-python', 'POST', { python_executable: picked.executable });
          hubToast(azuT('hub.tasks.dep_switched_toast', { version: picked.version }, '已切換專案 Python 為 {version}，正在重新執行…'));
          closeDepModal();
          runTask(taskId);
        } catch (err) {
          hubToast(azuT('hub.tasks.dep_switch_failed', { error: err.message }, '切換失敗：{error}'), true);
          btn.disabled = false;
          btn.textContent = azuT('hub.tasks.dep_switch_py_btn', '改用此版本並重跑');
        }
      };
    });
  } catch {}
}
function openDepModal(taskId, st) {
  const pkgs = Array.isArray(st.missing_packages) ? st.missing_packages : [];
  if (!pkgs.length) return;
  stopDepPoll();
  hub.depModalCtx = { taskId, packages: pkgs };
  const overlay = document.getElementById('dep-modal-overlay');
  document.getElementById('dep-modal-py-pill').textContent = `Python ${st.python_version || ''}`.trim();
  document.getElementById('dep-modal-py-path').textContent = st.python_executable || 'python';
  const reqHint = st.requirements_file ? azuT('hub.tasks.dep_req_hint', { file: st.requirements_file }, '（已一併比對 {file} 缺少的依賴）') : '';
  document.getElementById('dep-modal-desc').textContent =
    azuT('hub.tasks.dep_missing_desc', { name: st.name || taskId, hint: reqHint }, '任務「{name}」因缺少必要套件而中止{hint}。可以直接安裝到目前環境，或切換成下方本機已裝好套件的 Python 版本。');
  document.getElementById('dep-modal-pkgs').innerHTML = pkgs
    .map(p => `<span class="tag" style="border-color:rgba(245,158,11,0.45);color:var(--accent-2);">${esc(p)}</span>`)
    .join('');
  document.getElementById('dep-modal-cmd').textContent = `python -m pip install ${pkgs.join(' ')}`;
  const logEl = document.getElementById('dep-modal-log');
  logEl.style.display = 'none';
  logEl.textContent = '';
  const depCopyBtn = document.getElementById('dep-modal-copy-btn');
  if (depCopyBtn) depCopyBtn.style.display = 'none';
  const instBtn = document.getElementById('dep-modal-install');
  const cancelBtn = document.getElementById('dep-modal-cancel');
  instBtn.disabled = false;
  cancelBtn.disabled = false;
  instBtn.textContent = azuT('hub.tasks.dep_install_rerun_btn', '立即安裝並重新執行');
  overlay.classList.add('show');
  loadDepPythonEnvs(taskId, pkgs);
}
function closeDepModal() {
  stopDepPoll();
  document.getElementById('dep-modal-overlay').classList.remove('show');
}
document.getElementById('dep-modal-close').onclick = closeDepModal;
const _depCopyEl = document.getElementById('dep-modal-copy-btn');
if (_depCopyEl) _depCopyEl.onclick = () => {
  const pre = document.getElementById('dep-modal-log');
  if (typeof window.azuCopyTerminalOutput === 'function') window.azuCopyTerminalOutput(pre ? pre.textContent : '', _depCopyEl, { onNotify: (m, err) => hubToast(m, err) });
};
document.getElementById('dep-modal-cancel').onclick = closeDepModal;
document.getElementById('dep-modal-overlay').onclick = (e) => { if (e.target.id === 'dep-modal-overlay') closeDepModal(); };
document.getElementById('dep-modal-install').onclick = async () => {
  const ctx = hub.depModalCtx;
  if (!ctx || !ctx.packages.length) return;
  const instBtn = document.getElementById('dep-modal-install');
  const cancelBtn = document.getElementById('dep-modal-cancel');
  const logEl = document.getElementById('dep-modal-log');
  instBtn.disabled = true;
  cancelBtn.disabled = true;
  instBtn.textContent = azuT('hub.tasks.dep_installing_pip', '正在透過 pip 安裝…');
  logEl.style.display = 'block';
  const depCopyBtn = document.getElementById('dep-modal-copy-btn');
  if (depCopyBtn) depCopyBtn.style.display = '';
  logEl.textContent = azuT('hub.tasks.dep_start_pip_log', { pkgs: ctx.packages.join(' ') }, '啟動 pip 安裝：{pkgs} ...\n');
  try {
    const startRes = await api('/api/hub/install-packages', 'POST', { packages: ctx.packages, stream: true });
    const iid = startRes.install_id;
    if (!iid) {
      logEl.textContent = startRes.output || azuT('hub.tasks.dep_install_done_log', '安裝完成。');
      if (startRes.ok) {
        instBtn.textContent = azuT('hub.tasks.dep_install_done_rerun', '安裝完成！正在重新執行…');
        setTimeout(() => { closeDepModal(); runTask(ctx.taskId); }, 1100);
      } else {
        instBtn.disabled = false; cancelBtn.disabled = false; instBtn.textContent = azuT('hub.tasks.dep_retry_btn', '重試安裝');
      }
      return;
    }
    logEl.textContent = startRes.output || logEl.textContent;
    stopDepPoll();
    _depPollTimer = setInterval(async () => {
      try {
        const st = await api(`/api/hub/install-status?id=${encodeURIComponent(iid)}`);
        logEl.textContent = st.output || '';
        logEl.scrollTop = logEl.scrollHeight;
        if (st.status === 'running') {
          instBtn.textContent = azuT('hub.tasks.dep_installing_elapsed', { sec: fmtElapsed(st.elapsed) }, '安裝中 ({sec}s)…');
          return;
        }
        stopDepPoll();
        if (st.status === 'ok') {
          logEl.textContent += azuT('hub.tasks.dep_install_ok_log', '\n[完成] 套件安裝成功，即將關閉視窗並重新執行任務...\n');
          logEl.scrollTop = logEl.scrollHeight;
          instBtn.textContent = azuT('hub.tasks.dep_install_done_btn', '安裝完成！');
          hubToast(azuT('hub.tasks.dep_installed_toast', { pkgs: ctx.packages.join(', ') }, '已安裝 {pkgs}，正在重新執行任務…'));
          setTimeout(() => {
            closeDepModal();
            runTask(ctx.taskId);
          }, 1200);
        } else {
          instBtn.disabled = false;
          cancelBtn.disabled = false;
          instBtn.textContent = azuT('hub.tasks.dep_retry_btn', '重試安裝');
          hubToast(azuT('hub.tasks.dep_install_failed_toast', '套件安裝失敗，請查看終端輸出。'), true);
        }
      } catch (pollErr) {
        stopDepPoll();
        instBtn.disabled = false;
        cancelBtn.disabled = false;
        instBtn.textContent = azuT('hub.tasks.dep_retry_btn', '重試安裝');
        if (window.azuReportDisconnect) window.azuReportDisconnect();
      }
    }, 300);
  } catch (err) {
    logEl.textContent += azuT('hub.tasks.dep_install_failed_log', { error: err.message }, '\n安裝失敗：{error}');
    instBtn.disabled = false;
    cancelBtn.disabled = false;
    instBtn.textContent = azuT('hub.tasks.dep_retry_btn', '重試安裝');
    hubToast(azuT('hub.tasks.dep_install_failed_err', { error: err.message }, '安裝失敗：{error}'), true);
  }
};

document.getElementById('ver-modal-overlay').onclick = (e) => { if (e.target.id === 'ver-modal-overlay') closeVersionModal(); };
document.getElementById('ver-modal-copy').onclick = async () => {
  const v = hub.versions || { base_version: '-', targets: {} };
  const hasBorrowed = hub.tools.some(t => Boolean(t.is_shared || (v.targets['tool:' + t.id] && v.targets['tool:' + t.id].version_source === 'azu-workflows')));
  const srcLabel = (t, vi) => (t && (t.is_shared || (vi && vi.version_source === 'azu-workflows'))) ? 'AzuWorkflows' : azuT('hub.tasks.src_this_project', '本專案');
  const rows = hasBorrowed ? [
    azuT('hub.tasks.ver_md_title', { brand: hub.brand, version: v.base_version }, '# {brand} 版本總覽（{version}）'), '',
    azuT('hub.tasks.ver_md_header_4', '| 項目 | 來源 | 版本 | 狀態 |'), '| :--- | :--- | :--- | :--- |',
    ...hub.tools.map(t => { const vi = v.targets['tool:' + t.id] || {}; return `| ${window.azuTranslateText(t.name)} | ${srcLabel(t, vi)} | \`${vi.version || '-'}\` | ${vi.status || '-'} |`; }),
    ...hub.guides.map(g => { const vi = v.targets['guide:' + g.file] || {}; return `| ${window.azuTranslateText(g.title)} | ${azuT('hub.tasks.src_this_project', '本專案')} | \`${vi.version || '-'}\` | ${vi.status || '-'} |`; }),
  ].join('\n') : [
    azuT('hub.tasks.ver_md_title', { brand: hub.brand, version: v.base_version }, '# {brand} 版本總覽（{version}）'), '',
    azuT('hub.tasks.ver_md_header_3', '| 項目 | 版本 | 狀態 |'), '| :--- | :--- | :--- |',
    ...hub.tools.map(t => { const vi = v.targets['tool:' + t.id] || {}; return `| ${window.azuTranslateText(t.name)} | \`${vi.version || '-'}\` | ${vi.status || '-'} |`; }),
    ...hub.guides.map(g => { const vi = v.targets['guide:' + g.file] || {}; return `| ${window.azuTranslateText(g.title)} | \`${vi.version || '-'}\` | ${vi.status || '-'} |`; }),
  ].join('\n');
  if (await window.azuCopyText(rows)) hubToast(azuT('hub.tasks.ver_copied_toast', '已複製版本總覽 Markdown'));
  else hubToast(azuT('common.shared.copy_failed', '複製失敗'), true);
};
document.getElementById('guide-modal-close').onclick = closeGuideModal;
document.getElementById('guide-modal-overlay').onclick = (e) => { if (e.target.id === 'guide-modal-overlay') closeGuideModal(); };
document.getElementById('guide-select').onchange = (e) => { if (e.target.value) openGuideModal(e.target.value); };
document.getElementById('console-run-btn').onclick = () => { if (hub.selectedTaskId) runTask(hub.selectedTaskId); };
document.getElementById('console-stop-btn').onclick = () => { if (hub.selectedTaskId) stopTask(hub.selectedTaskId); };
document.getElementById('console-copy-btn').onclick = async () => {
  if (await window.azuCopyText(document.getElementById('console-pre').textContent || '')) hubToast(azuT('hub.tasks.output_copied_toast', '已複製輸出'));
};
document.getElementById('console-clear-btn').onclick = async () => {
  if (!hub.selectedTaskId) return;
  const payload = { id: hub.selectedTaskId };
  const tgt = typeof getHubActiveTargetDir === 'function' ? getHubActiveTargetDir() : '';
  if (tgt) payload.target_dir = tgt;
  try { hub.taskCache[hub.selectedTaskId] = await api('/api/hub/clear-task', 'POST', payload); renderHomeGrids(); renderConsole(); } catch {}
};
document.getElementById('console-close-btn').onclick = () => { hub.selectedTaskId = ''; renderHomeGrids(); renderConsole(); };

window.addEventListener('message', (e) => {
  if (!e.data || typeof e.data !== 'object') return;
  if (e.data.type === 'azu-hub-home' && hub.activeToolId) showHome();
  if (e.data.type === 'azu-hub-close-tool') {
    let targetId = '';
    for (const [tid, rec] of Object.entries(hub.openedFrames)) {
      if (rec && rec.iframe && rec.iframe.contentWindow === e.source) { targetId = tid; break; }
    }
    if (!targetId && hub.activeToolId) targetId = hub.activeToolId;
    if (targetId) closeTool(targetId);
  }
  if (e.data.type === 'azu-hub-open' && e.data.tool) openTool(e.data.tool, e.data.query || '');
  if (e.data.type === 'azu-release-handoff' && typeof handoffToTool === 'function') {
    handoffToTool(e.data.tool || 'git-workbench', e.data.payload || {});
  }
  if (e.data.type === 'azu-gh-user-changed' && typeof window.refreshHubGhUserPill === 'function') window.refreshHubGhUserPill(true);
  if (e.data.type === 'azu-tool-loading') {
    for (const [tid, rec] of Object.entries(hub.openedFrames)) {
      if (rec && rec.iframe && rec.iframe.contentWindow === e.source) {
        rec.innerLoading = Boolean(e.data.loading);
        renderQuickBar();
        renderHomeGrids();
        break;
      }
    }
  }
});

function getGridColumnCount(gridEl, activeCardEl) {
  if (!gridEl) return 1;
  let container = gridEl;
  if (gridEl.classList && gridEl.classList.contains('tool-groups')) {
    const activeGrid = activeCardEl && activeCardEl.closest ? activeCardEl.closest('.tool-group:not(.collapsed) > .grid') : null;
    container = activeGrid || gridEl.querySelector('.tool-group:not(.collapsed) > .grid') || gridEl;
  }
  const cards = Array.from(container.children).filter(el => el.classList && el.classList.contains('card'));
  if (cards.length <= 1) return 1;
  const firstTop = cards[0].offsetTop;
  let cols = 0;
  for (const c of cards) {
    if (Math.abs(c.offsetTop - firstTop) <= 4) cols++;
    else break;
  }
  return Math.max(1, cols);
}

function getCatBarChips() {
  const bar = document.getElementById('tool-cat-bar');
  if (!bar || !bar.classList.contains('show')) return [];
  return Array.from(bar.querySelectorAll('.cat-chip[data-cat]'));
}
function getToolGroupHeads() {
  return Array.from(document.querySelectorAll('#tools-grid .tool-group-head[data-group-key]'));
}
function updateCatBarKbFocus(moveDomFocus = false) {
  const chips = getCatBarChips();
  const focusKey = hub.catFocusKey || hub.activeToolCat || 'all';
  let hit = null;
  chips.forEach((btn) => {
    const on = hub.focusZone === 'catbar' && btn.dataset.cat === focusKey;
    btn.classList.toggle('kb-focus', on);
    btn.tabIndex = btn.dataset.cat === focusKey ? 0 : -1;
    if (on) hit = btn;
  });
  if (hit && moveDomFocus) {
    hit.focus({ preventScroll: true });
    if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, hit, { align: 'nearest', padTop: 12, sync: true });
    else if (hit.scrollIntoView) hit.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
  }
}
function updateGroupHeadKbFocus(moveDomFocus = false) {
  const heads = getToolGroupHeads();
  let hit = null;
  heads.forEach((btn) => {
    const on = hub.focusZone === 'grouphead' && btn.dataset.groupKey === hub.focusedGroupKey;
    btn.classList.toggle('kb-focus', on);
    if (on) hit = btn;
  });
  if (hit && moveDomFocus) {
    hit.focus({ preventScroll: true });
    if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, hit, { align: 'nearest', padTop: 12, sync: true });
    else if (hit.scrollIntoView) hit.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
}
function enterCatBarFocus(preferredKey) {
  const chips = getCatBarChips();
  if (!chips.length) { enterGridFocus(0); return; }
  hub.focusZone = 'catbar';
  const targetKey = preferredKey && chips.some(c => c.dataset.cat === preferredKey)
    ? preferredKey
    : (chips.some(c => c.dataset.cat === hub.activeToolCat) ? hub.activeToolCat : chips[0].dataset.cat);
  hub.catFocusKey = targetKey;
  hub.focusedGroupKey = '';
  clearNavBarFocus();
  updateTabKbFocus();
  updateGroupHeadKbFocus(false);
  updateCatBarKbFocus(true);
}
function enterGroupHeadFocus(groupKey) {
  const heads = getToolGroupHeads();
  if (!heads.length) { enterGridFocus(0); return; }
  const target = heads.find(h => h.dataset.groupKey === groupKey) || heads[0];
  hub.focusZone = 'grouphead';
  hub.focusedGroupKey = target.dataset.groupKey;
  hub.selectedToolId = '';
  _syncCardSelectedClasses();
  clearNavBarFocus();
  updateTabKbFocus();
  updateCatBarKbFocus(false);
  updateGroupHeadKbFocus(true);
}
function _blurDomIfZoneBtn() {
  const act = document.activeElement;
  if (act && ((act.matches && act.matches('.cat-chip, .tool-group-head, .hub-tab')) || (act.closest && act.closest('#hub-nav-bar')))) {
    act.blur();
  }
}
function updateTabKbFocus() {
  const curTab = hub.activeHubTab || 'tools';
  document.querySelectorAll('#hub-tabs [data-hub-tab]').forEach((btn) => {
    const isCur = btn.dataset.hubTab === curTab;
    btn.classList.toggle('kb-focus', hub.focusZone === 'tabs' && isCur);
    btn.tabIndex = isCur ? 0 : -1;
  });
  if (hub.focusZone !== 'catbar') {
    document.querySelectorAll('#tool-cat-bar .cat-chip.kb-focus').forEach(el => el.classList.remove('kb-focus'));
  }
  if (hub.focusZone !== 'grouphead') {
    document.querySelectorAll('#tools-grid .tool-group-head.kb-focus').forEach(el => el.classList.remove('kb-focus'));
  }
}

function _syncCardSelectedClasses() {
  document.querySelectorAll('#tools-grid [data-tool-card].selected, #tasks-grid [data-task-card].selected, #guides-grid [data-guide-card].selected')
    .forEach(el => el.classList.remove('selected'));
  if (hub.selectedToolId) {
    const el = document.querySelector(`[data-tool-card="${CSS.escape(hub.selectedToolId)}"]`);
    if (el) el.classList.add('selected');
  }
  if (hub.selectedTaskId) {
    const el = document.querySelector(`[data-task-card="${CSS.escape(hub.selectedTaskId)}"]`);
    if (el) el.classList.add('selected');
  }
  if (hub.selectedGuideFile) {
    const el = document.querySelector(`[data-guide-card="${CSS.escape(hub.selectedGuideFile)}"]`);
    if (el) el.classList.add('selected');
  }
}

function selectToolCard(toolId, { toast = true } = {}) {
  switchHubTab('tools');
  let needRender = false;
  const pickedTool = hub.tools.find(x => x.id === toolId);
  if (pickedTool) {
    const cat = classifyToolCategory(pickedTool);
    if (hub.activeToolCat !== 'all' && hub.activeToolCat !== cat) {
      hub.activeToolCat = 'all';
      needRender = true;
    }
    if (hub.collapsedCats[cat]) {
      hub.collapsedCats[cat] = false;
      try { localStorage.setItem('azu_hub_collapsed_cats', JSON.stringify(hub.collapsedCats)); } catch {}
      needRender = true;
    }
  }
  hub.selectedToolId = toolId;
  hub.selectedTaskId = '';
  hub.selectedGuideFile = '';
  let cardEl = document.querySelector(`[data-tool-card="${CSS.escape(toolId)}"]`);
  if (needRender || !cardEl) {
    renderHomeGrids();
    cardEl = document.querySelector(`[data-tool-card="${CSS.escape(toolId)}"]`);
  } else {
    _syncCardSelectedClasses();
  }
  hub.focusZone = 'grid';
  updateTabKbFocus();
  if (cardEl) {
    (typeof window.azuScrollCardIntoView === 'function' ? window.azuScrollCardIntoView(null, cardEl, { align: 'nearest', padTop: 12, sync: true }) : cardEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
    _focusCardEl(cardEl);
  }
  if (toast && pickedTool) hubToast(azuT('hub.tasks.picked_tool_toast', { num: pickedTool.num, name: pickedTool.name }, '已選取 [{num}] {name} — 按 Enter 啟動 / Esc 取消'));
}

function selectGuideCard(filename, { toast = true } = {}) {
  switchHubTab('guides');
  hub.selectedToolId = '';
  hub.selectedTaskId = '';
  hub.selectedGuideFile = filename;
  let cardEl = document.querySelector(`[data-guide-card="${CSS.escape(filename)}"]`);
  if (!cardEl) {
    renderHomeGrids();
    cardEl = document.querySelector(`[data-guide-card="${CSS.escape(filename)}"]`);
  } else {
    _syncCardSelectedClasses();
  }
  hub.focusZone = 'grid';
  updateTabKbFocus();
  if (cardEl) {
    (typeof window.azuScrollCardIntoView === 'function' ? window.azuScrollCardIntoView(null, cardEl, { align: 'nearest', padTop: 12, sync: true }) : cardEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
    _focusCardEl(cardEl);
  }
  const g = hub.guides.find(x => x.file === filename);
  if (toast && g) hubToast(azuT('hub.tasks.picked_guide_toast', { title: g.title }, '已選取指南：{title} — 按 Enter 閱讀 / Esc 取消'));
}

function enterTabsFocus() {
  hub.focusZone = 'tabs';
  hub.focusedGroupKey = '';
  if (!hub.activeHubTab) switchHubTab('tools');
  clearNavBarFocus();
  updateTabKbFocus();
  const activeBtn = document.querySelector(`#hub-tabs [data-hub-tab="${hub.activeHubTab}"]`);
  if (activeBtn) {
    activeBtn.focus({ preventScroll: true });
    if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, activeBtn, { align: 'nearest', padTop: 12, sync: true });
    else if (activeBtn.scrollIntoView) activeBtn.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
}

function getNavBarFocusables() {
  const bar = document.getElementById('hub-nav-bar');
  if (!bar) return [];
  return Array.from(bar.querySelectorAll('#home-brand-btn, #quick-switch-bar > .btn, #cmd-palette-btn, #nav-menu-btn, #shutdown-hub-btn'))
    .filter(el => el && el.offsetParent !== null && !el.disabled);
}
document.addEventListener('focusin', (e) => {
  if (hub.activeToolId) return;
  const el = e.target;
  if (!el || !el.closest) return;
  const chip = el.closest('#tool-cat-bar .cat-chip[data-cat]');
  if (chip) {
    hub.focusZone = 'catbar';
    hub.catFocusKey = chip.dataset.cat;
    hub.focusedGroupKey = '';
    clearNavBarFocus();
    updateTabKbFocus();
    updateCatBarKbFocus(false);
    return;
  }
  const head = el.closest('#tools-grid .tool-group-head[data-group-key]');
  if (head) {
    hub.focusZone = 'grouphead';
    hub.focusedGroupKey = head.dataset.groupKey;
    clearNavBarFocus();
    updateTabKbFocus();
    updateGroupHeadKbFocus(false);
    return;
  }
  const tabBtn = el.closest('#hub-tabs [data-hub-tab]');
  if (tabBtn) {
    hub.focusZone = 'tabs';
    hub.focusedGroupKey = '';
    clearNavBarFocus();
    updateTabKbFocus();
    return;
  }
  const navBtns = getNavBarFocusables();
  const navHit = navBtns.findIndex(b => b === el || b.contains(el));
  if (navHit >= 0) {
    hub.focusZone = 'navbar';
    hub.navFocusIdx = navHit;
    hub.focusedGroupKey = '';
    updateTabKbFocus();
    updateNavBarKbFocus();
    return;
  }
  if (hub.focusZone !== 'grid') {
    hub.focusZone = 'grid';
    hub.focusedGroupKey = '';
    clearNavBarFocus();
    updateTabKbFocus();
  }
});

function clearNavBarFocus() {
  document.querySelectorAll('#hub-nav-bar .kb-focus').forEach(el => el.classList.remove('kb-focus'));
}
function updateNavBarKbFocus(moveDomFocus = false) {
  clearNavBarFocus();
  if (hub.focusZone !== 'navbar') return;
  const btns = getNavBarFocusables();
  if (!btns.length) return;
  hub.navFocusIdx = Math.max(0, Math.min(hub.navFocusIdx || 0, btns.length - 1));
  const cur = btns[hub.navFocusIdx];
  cur.classList.add('kb-focus');
  if (moveDomFocus && typeof cur.focus === 'function' && document.activeElement !== cur) {
    cur.focus({ preventScroll: true });
  }
  const navRail = cur.closest ? cur.closest('.qs-rail') : null;
  if (navRail && typeof window.azuScrollItemIfClipped === 'function') window.azuScrollItemIfClipped(navRail, cur, { padLeft: 18, padRight: 18 });
  else if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, cur, { align: 'nearest', padTop: 8, sync: true });
  else if (cur.scrollIntoView) cur.scrollIntoView({ behavior: 'smooth', inline: 'nearest', block: 'nearest' });
}
function enterNavBarFocus(idx) {
  hub.focusZone = 'navbar';
  updateTabKbFocus();
  const btns = getNavBarFocusables();
  if (typeof idx === 'number') hub.navFocusIdx = idx;
  else if (typeof hub.navFocusIdx !== 'number' || hub.navFocusIdx >= btns.length) hub.navFocusIdx = 0;
  updateNavBarKbFocus(true);
}

function enterGridFocus(pickIndex = 0) {
  hub.focusZone = 'grid';
  updateTabKbFocus();
  const tab = hub.activeHubTab || 'tools';
  if (tab === 'tools') {
    const visibleTools = getVisibleToolList();
    const pool = visibleTools.length ? visibleTools : hub.tools;
    const target = pool[Math.min(pickIndex, pool.length - 1)];
    if (target) selectToolCard(target.id, { toast: false });
  } else if (tab === 'tasks') {
    const target = hub.tasks[Math.min(pickIndex, hub.tasks.length - 1)];
    if (target) {
      hub.selectedToolId = '';
      hub.selectedGuideFile = '';
      selectTask(target.id);
      const cardEl = document.querySelector(`[data-task-card="${CSS.escape(target.id)}"]`);
      if (cardEl) (typeof window.azuScrollCardIntoView === 'function' ? window.azuScrollCardIntoView(null, cardEl, { align: 'nearest', padTop: 12, sync: true }) : cardEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
    }
  } else if (tab === 'guides') {
    const target = hub.guides[Math.min(pickIndex, hub.guides.length - 1)];
    if (target) selectGuideCard(target.file, { toast: false });
  }
}

function navigateActiveGrid(key) {
  const tabs = getVisibleHubTabs();
  if (hub.focusZone === 'navbar') {
    const navBtns = getNavBarFocusables();
    if (!navBtns.length) { enterTabsFocus(); return; }
    if (key === 'ArrowLeft' || key === 'ArrowRight') {
      const nextIdx = window.azuNextRovingIndex(navBtns.length, hub.navFocusIdx || 0, key, true);
      if (nextIdx >= 0) {
        hub.navFocusIdx = nextIdx;
        updateNavBarKbFocus(true);
      }
      return;
    }
    if (key === 'ArrowDown') {
      clearNavBarFocus();
      enterTabsFocus();
      return;
    }
    return;
  }
  if (hub.focusZone === 'tabs') {
    if (key === 'ArrowLeft' || key === 'ArrowRight') {
      const cur = tabs.indexOf(hub.activeHubTab || 'tools');
      const nextIdx = window.azuNextRovingIndex(tabs.length, cur, key, true);
      if (nextIdx >= 0) switchHubTab(tabs[nextIdx]);
      enterTabsFocus();
      return;
    }
    if (key === 'ArrowUp') { _blurDomIfZoneBtn(); enterNavBarFocus(); return; }
    if (key === 'ArrowDown') {
      _enterBelowTabs();
      return;
    }
    return;
  }
  if (hub.focusZone === 'catbar') {
    const chips = getCatBarChips();
    if (!chips.length) { enterTabsFocus(); return; }
    const curIdx = Math.max(0, chips.findIndex(c => c.dataset.cat === (hub.catFocusKey || hub.activeToolCat)));
    if (key === 'ArrowLeft' || key === 'ArrowRight' || key === 'Home' || key === 'End') {
      const nextIdx = window.azuNextRovingIndex(chips.length, curIdx, key, true);
      if (nextIdx >= 0) {
        hub.catFocusKey = chips[nextIdx].dataset.cat;
        updateCatBarKbFocus(true);
      }
      return;
    }
    if (key === 'ArrowUp') { enterTabsFocus(); return; }
    if (key === 'ArrowDown') {
      const heads = getToolGroupHeads();
      if (heads.length) enterGroupHeadFocus(heads[0].dataset.groupKey);
      else { _blurDomIfZoneBtn(); enterGridFocus(0); }
      return;
    }
    return;
  }
  if (hub.focusZone === 'grouphead') {
    const heads = getToolGroupHeads();
    if (!heads.length) {
      if (key === 'ArrowUp') enterCatBarFocus(hub.activeToolCat);
      else { _blurDomIfZoneBtn(); enterGridFocus(0); }
      return;
    }
    const gIdx = Math.max(0, heads.findIndex(h => h.dataset.groupKey === hub.focusedGroupKey));
    const curHead = heads[gIdx];
    const gKey = curHead.dataset.groupKey;
    const isCollapsed = Boolean(hub.collapsedCats[gKey]);
    if (key === 'ArrowRight' && isCollapsed) {
      curHead.click();
      updateGroupHeadKbFocus(true);
      return;
    }
    if (key === 'ArrowLeft' && !isCollapsed) {
      curHead.click();
      updateGroupHeadKbFocus(true);
      return;
    }
    if (key === 'Home') { enterGroupHeadFocus(heads[0].dataset.groupKey); return; }
    if (key === 'End') { enterGroupHeadFocus(heads[heads.length - 1].dataset.groupKey); return; }
    if (key === 'ArrowDown') {
      const sec = curHead.closest('.tool-group');
      const cards = (!isCollapsed && sec) ? Array.from(sec.querySelectorAll('[data-tool-card]')) : [];
      if (cards.length) {
        _blurDomIfZoneBtn();
        hub.focusZone = 'grid';
        hub.focusedGroupKey = '';
        updateTabKbFocus();
        selectToolCard(cards[0].dataset.toolCard, { toast: false });
      } else if (gIdx + 1 < heads.length) {
        enterGroupHeadFocus(heads[gIdx + 1].dataset.groupKey);
      }
      return;
    }
    if (key === 'ArrowUp') {
      if (gIdx === 0) {
        if (getCatBarChips().length) enterCatBarFocus(hub.activeToolCat);
        else enterTabsFocus();
        return;
      }
      const prevHead = heads[gIdx - 1];
      const prevCollapsed = Boolean(hub.collapsedCats[prevHead.dataset.groupKey]);
      const prevSec = prevHead.closest('.tool-group');
      const prevCards = (!prevCollapsed && prevSec) ? Array.from(prevSec.querySelectorAll('[data-tool-card]')) : [];
      if (prevCards.length) {
        _blurDomIfZoneBtn();
        hub.focusZone = 'grid';
        hub.focusedGroupKey = '';
        updateTabKbFocus();
        selectToolCard(prevCards[prevCards.length - 1].dataset.toolCard, { toast: false });
      } else {
        enterGroupHeadFocus(prevHead.dataset.groupKey);
      }
      return;
    }
    return;
  }

  const tab = hub.activeHubTab || 'tools';
  if (!hub.activeHubTab) switchHubTab('tools');
  let items = [], gridId = '', curIdx = -1;
  if (tab === 'tools') {
    items = getVisibleToolList(); gridId = 'tools-grid';
    curIdx = items.findIndex(t => t.id === hub.selectedToolId);
  } else if (tab === 'tasks') {
    items = hub.tasks; gridId = 'tasks-grid';
    curIdx = items.findIndex(t => t.id === hub.selectedTaskId);
  } else if (tab === 'guides') {
    items = hub.guides; gridId = 'guides-grid';
    curIdx = items.findIndex(g => g.file === hub.selectedGuideFile);
  }

  const groupHeads = tab === 'tools' ? getToolGroupHeads() : [];
  if (!items.length) {
    if (tab === 'tools' && groupHeads.length) {
      enterGroupHeadFocus(groupHeads[0].dataset.groupKey);
    } else if (key === 'ArrowUp') {
      if (tab === 'tools' && getCatBarChips().length) enterCatBarFocus(hub.activeToolCat);
      else enterTabsFocus();
    }
    return;
  }

  const activeCard = (tab === 'tools' && hub.selectedToolId) ? document.querySelector(`[data-tool-card="${CSS.escape(hub.selectedToolId)}"]`) : null;
  // In grouped Tools view, step smoothly between each group's cards and collapsible .tool-group-head buttons
  if (tab === 'tools' && groupHeads.length && activeCard) {
    const curSec = activeCard.closest('.tool-group');
    const secCards = curSec ? Array.from(curSec.querySelectorAll('[data-tool-card]')) : [];
    const localIdx = secCards.indexOf(activeCard);
    const localCols = getGridColumnCount(curSec ? curSec.querySelector('.grid') : document.getElementById(gridId), activeCard);
    const curHead = curSec ? curSec.querySelector('.tool-group-head[data-group-key]') : null;
    const gIdx = curHead ? groupHeads.indexOf(curHead) : -1;
    if (key === 'ArrowUp' && localIdx >= 0 && localIdx - localCols < 0 && curHead) {
      enterGroupHeadFocus(curHead.dataset.groupKey);
      return;
    }
    if (key === 'ArrowDown' && localIdx >= 0 && localIdx + localCols >= secCards.length) {
      if (Math.floor(localIdx / localCols) < Math.floor((secCards.length - 1) / localCols)) {
        selectToolCard(secCards[secCards.length - 1].dataset.toolCard, { toast: false });
        return;
      }
      if (gIdx >= 0 && gIdx + 1 < groupHeads.length) {
        enterGroupHeadFocus(groupHeads[gIdx + 1].dataset.groupKey);
        return;
      }
    }
  }
  const cols = getGridColumnCount(document.getElementById(gridId), activeCard);
  let nextIdx = curIdx;
  if (curIdx < 0) {
    if (key === 'ArrowUp') { enterTabsFocus(); return; }
    nextIdx = key === 'ArrowLeft' ? items.length - 1 : 0;
  } else if (key === 'ArrowRight') {
    nextIdx = (curIdx + 1) % items.length;
  } else if (key === 'ArrowLeft') {
    nextIdx = (curIdx - 1 + items.length) % items.length;
  } else if (key === 'ArrowDown') {
    if (curIdx + cols < items.length) nextIdx = curIdx + cols;
    else if (Math.floor(curIdx / cols) < Math.floor((items.length - 1) / cols)) nextIdx = items.length - 1;
    else nextIdx = curIdx % cols;
  } else if (key === 'ArrowUp') {
    if (curIdx - cols >= 0) nextIdx = curIdx - cols;
    else {
      if (tab === 'tools' && getCatBarChips().length) enterCatBarFocus(hub.activeToolCat);
      else enterTabsFocus();
      return;
    }
  }

  hub.focusZone = 'grid';
  updateTabKbFocus();
  const picked = items[nextIdx];
  if (!picked) return;
  if (tab === 'tools') {
    selectToolCard(picked.id, { toast: false });
  } else if (tab === 'tasks') {
    hub.selectedToolId = ''; hub.selectedGuideFile = '';
    selectTask(picked.id);
    const cardEl = document.querySelector(`[data-task-card="${CSS.escape(picked.id)}"]`);
    if (cardEl) (typeof window.azuScrollCardIntoView === 'function' ? window.azuScrollCardIntoView(null, cardEl, { align: 'nearest', padTop: 12, sync: true }) : cardEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
  } else if (tab === 'guides') {
    selectGuideCard(picked.file, { toast: false });
  }
}

function _isTypingTarget(el) {
  const tag = (el && el.tagName) ? el.tagName.toUpperCase() : '';
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || Boolean(el && el.isContentEditable);
}
function _isNavMenuOpen() {
  const navWrap = document.getElementById('nav-menu-wrap');
  return Boolean(navWrap && navWrap.classList.contains('open'));
}
function _hasBlockingHubModal() {
  if (hub.activeGuideFile) return true;
  const dep = document.getElementById('dep-modal-overlay');
  if (dep && dep.classList.contains('show')) return true;
  const ver = document.getElementById('ver-modal-overlay');
  if (ver && ver.classList.contains('show')) return true;
  const cmdPal = document.getElementById('cmd-palette-backdrop');
  if (cmdPal && cmdPal.classList.contains('show')) return true;
  const palM = document.getElementById('palette-modal');
  if (palM && palM.style.display === 'flex') return true;
  const bkM = document.getElementById('backup-modal');
  if (bkM && bkM.style.display === 'flex') return true;
  return false;
}
function _isOutsideZoneInteractive(active, zone) {
  if (!active || active === document.body || active === document.documentElement) return false;
  if (!active.closest) return false;
  const ctrl = active.closest('button, a[href], [role="menuitem"]');
  if (!ctrl) return false;
  if (zone === 'catbar') return !ctrl.closest('#tool-cat-bar .cat-chip[data-cat]');
  if (zone === 'grouphead') return !ctrl.closest('#tools-grid .tool-group-head[data-group-key]');
  if (zone === 'tabs') return !ctrl.closest('#hub-tabs [data-hub-tab]');
  if (zone === 'navbar') return !getNavBarFocusables().some(b => b === ctrl || b.contains(ctrl));
  return true;
}
function _enterBelowTabs() {
  if ((hub.activeHubTab || 'tools') === 'tools' && getCatBarChips().length) {
    enterCatBarFocus(hub.activeToolCat);
  } else if ((hub.activeHubTab || 'tools') === 'tools' && getToolGroupHeads().length) {
    enterGroupHeadFocus(getToolGroupHeads()[0].dataset.groupKey);
  } else {
    _blurDomIfZoneBtn();
    enterGridFocus(0);
  }
}
function _activateFocusedZoneItem(key) {
  const act = document.activeElement;
  if (hub.focusZone === 'navbar') {
    if (_isOutsideZoneInteractive(act, 'navbar')) return false;
    const btns = getNavBarFocusables();
    const target = btns[hub.navFocusIdx || 0];
    if (target) { target.click(); return true; }
    return false;
  }
  if (hub.focusZone === 'catbar') {
    if (_isOutsideZoneInteractive(act, 'catbar')) return false;
    const chip = document.querySelector(`#tool-cat-bar .cat-chip[data-cat="${CSS.escape(hub.catFocusKey || hub.activeToolCat || 'all')}"]`);
    if (chip) { chip.click(); return true; }
    return false;
  }
  if (hub.focusZone === 'grouphead') {
    if (_isOutsideZoneInteractive(act, 'grouphead')) return false;
    const head = document.querySelector(`#tools-grid .tool-group-head[data-group-key="${CSS.escape(hub.focusedGroupKey || '')}"]`);
    if (head) { head.click(); updateGroupHeadKbFocus(true); return true; }
    return false;
  }
  if (hub.focusZone === 'tabs' && key === 'Enter') {
    if (_isOutsideZoneInteractive(act, 'tabs')) return false;
    const focusedTab = act && act.closest ? act.closest('#hub-tabs [data-hub-tab]') : null;
    if (focusedTab && focusedTab.dataset.hubTab && focusedTab.dataset.hubTab !== hub.activeHubTab) {
      switchHubTab(focusedTab.dataset.hubTab);
      updateTabKbFocus();
    }
    _enterBelowTabs();
    return true;
  }
  return false;
}

window.addEventListener('keydown', (e) => {
  const isTyping = _isTypingTarget(e.target);
  const depOpen = document.getElementById('dep-modal-overlay').classList.contains('show');
  if (depOpen && e.key === 'Escape') { e.preventDefault(); closeDepModal(); return; }
  const verOpen = document.getElementById('ver-modal-overlay').classList.contains('show');

  if (e.key === 'Escape') {
    if (_digitBuf) {
      clearTimeout(_digitTimer);
      _digitTimer = null;
      _digitBuf = '';
      const hud = document.getElementById('digit-hud');
      if (hud) hud.classList.remove('show');
      return;
    }
    const palM = document.getElementById('palette-modal');
    if (palM && palM.style.display === 'flex') { palM.style.display = 'none'; return; }
    const bkM = document.getElementById('backup-modal');
    if (bkM && bkM.style.display === 'flex') { bkM.style.display = 'none'; return; }
    if (verOpen) { closeVersionModal(); return; }
    if (hub.activeGuideFile) { closeGuideModal(); return; }
    if (e.defaultPrevented) return;
    if (window.hubWorkbenchExpand && window.hubWorkbenchExpand.hasActive()) {
      e.preventDefault();
      window.hubWorkbenchExpand.exit();
      return;
    }
    if (hub.activeToolId) { showHome(); return; }
    if (hub.focusZone === 'navbar' || hub.focusZone === 'tabs' || hub.focusZone === 'catbar' || hub.focusZone === 'grouphead' || hub.selectedToolId || hub.selectedTaskId || hub.selectedGuideFile) {
      hub.focusZone = 'grid';
      hub.focusedGroupKey = '';
      hub.selectedToolId = '';
      hub.selectedTaskId = '';
      hub.selectedGuideFile = '';
      _blurDomIfZoneBtn();
      clearNavBarFocus();
      updateTabKbFocus();
      renderHomeGrids();
      renderConsole();
      hubToast(azuT('hub.tasks.selection_cleared', '已取消選取'));
    }
    return;
  }

  if (isTyping || hub.activeToolId || _hasBlockingHubModal() || _isNavMenuOpen()) return;
  if (e.ctrlKey || e.metaKey || e.altKey) return;

  if (e.key === '[' || e.key === ']' || (e.shiftKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight'))) {
    const tabs = getVisibleHubTabs();
    const cur = tabs.indexOf(hub.activeHubTab || 'tools');
    const step = (e.key === '[' || e.key === 'ArrowLeft') ? -1 : 1;
    e.preventDefault();
    switchHubTab(tabs[(cur + step + tabs.length) % tabs.length]);
    updateTabKbFocus();
    return;
  }

  if (e.key === 'ArrowUp' || e.key === 'ArrowDown' || e.key === 'ArrowLeft' || e.key === 'ArrowRight' || ((e.key === 'Home' || e.key === 'End') && (hub.focusZone === 'catbar' || hub.focusZone === 'grouphead'))) {
    e.preventDefault();
    navigateActiveGrid(e.key);
    return;
  }

  if ((e.key === ' ' || e.key === 'Enter') && !window.azuIsComposing(e)) {
    if (_activateFocusedZoneItem(e.key)) {
      e.preventDefault();
      return;
    }
  }

  if (window.azuIsPlainEnter(e)) {
    if (_isOutsideZoneInteractive(document.activeElement, 'grid')) return;
    const curTab = hub.activeHubTab || 'tools';
    if (curTab === 'tools' && hub.selectedToolId) { e.preventDefault(); openTool(hub.selectedToolId); return; }
    if (curTab === 'tasks' && hub.selectedTaskId) {
      e.preventDefault();
      const st = hub.taskCache[hub.selectedTaskId] || hub.tasks.find(t => t.id === hub.selectedTaskId);
      if (st && st.status === 'running') {
        if (e.shiftKey) stopTask(hub.selectedTaskId);
        else hubToast(azuT('hub.tasks.cmd_running_hint', '此指令正在執行中（按 Shift+Enter 可停止）'));
      } else {
        runTask(hub.selectedTaskId);
      }
      return;
    }
    if (curTab === 'guides' && hub.selectedGuideFile) { e.preventDefault(); openGuideModal(hub.selectedGuideFile); return; }
    if (hub.selectedToolId) { e.preventDefault(); openTool(hub.selectedToolId); return; }
    if (hub.selectedTaskId) { e.preventDefault(); runTask(hub.selectedTaskId); return; }
    if (hub.selectedGuideFile) { e.preventDefault(); openGuideModal(hub.selectedGuideFile); return; }
  }

  if (e.key === 'v' || e.key === 'V') { e.preventDefault(); openVersionModal(); }
});


/* ── Multi-digit shortcut buffer (supports >9 tools) & Ctrl+K / '/' Quick Command Palette ── */
let _digitBuf = '';
let _digitTimer = null;
function _jumpByNumStr(numStr) {
  const n = numStr === '0' ? '10' : numStr;
  const tool = (hub.tools || []).find(t => String(t.num) === n);
  if (tool) {
    clearNavBarFocus();
    switchHubTab('tools');
    hub.focusZone = 'grid';
    updateTabKbFocus();
    selectToolCard(tool.id, { toast: true });
    return true;
  }
  const task = (hub.tasks || []).find(t => String(t.num) === n);
  if (task) {
    clearNavBarFocus();
    hub.focusZone = 'grid';
    updateTabKbFocus();
    hub.selectedToolId = '';
    hub.selectedGuideFile = '';
    selectTask(task.id);
    const cardEl = document.querySelector(`[data-task-card="${CSS.escape(task.id)}"]`);
    if (cardEl) (typeof window.azuScrollCardIntoView === 'function' ? window.azuScrollCardIntoView(null, cardEl, { align: 'nearest', padTop: 12, sync: true }) : cardEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
    hubToast(azuT('hub.tasks.picked_task_toast', { num: task.num, name: task.name }, '已選取 [{num}] {name}（按 Enter 執行）'));
    return true;
  }
  return false;
}
function _pushDigitKey(d) {
  if (window.azuDismissToast) window.azuDismissToast(true);
  const hud = document.getElementById('digit-hud');
  const totalCount = (hub.tools || []).length + (hub.tasks || []).length;
  _digitBuf += d;
  clearTimeout(_digitTimer);
  const canHaveMore = totalCount >= 10 && _digitBuf.length === 1 && Number(_digitBuf) * 10 <= totalCount;
  if (!canHaveMore) {
    const code = _digitBuf;
    _digitBuf = '';
    if (hud) hud.classList.remove('show');
    _jumpByNumStr(code);
    return;
  }
  if (hud) { hud.textContent = azuT('hub.tasks.jump_num_hud', { buf: _digitBuf }, '跳轉編號：{buf}_'); hud.classList.add('show'); }
  _digitTimer = setTimeout(() => {
    const code = _digitBuf;
    _digitBuf = '';
    if (hud) hud.classList.remove('show');
    if (code) _jumpByNumStr(code);
  }, 450);
}

function _clickMenuBtn(id) {
  const el = document.getElementById(id);
  if (el && !el.disabled && el.style.display !== 'none') el.click();
}
async function _runPaletteGitBatch(endpoint, loadingLabel, formatDone, failPrefix) {
  if (window.azuLoading) window.azuLoading(true, loadingLabel);
  try {
    const res = await window.azuFetch(endpoint, { method: 'POST', body: {}, label: false, checkOk: false });
    hubToast(formatDone(res || {}), !!(res && res.failed));
  } catch (err) {
    hubToast(failPrefix + ((err && err.message) || String(err)), true);
  } finally {
    if (window.azuLoading) window.azuLoading(false);
  }
}
function _buildPaletteActions() {
  const actions = [];
  const addBtnAct = (id, label, sub, opts) => {
    const el = document.getElementById(id);
    if (!el || el.disabled || el.style.display === 'none') return;
    const keys = typeof opts === 'string' ? opts : ((opts && opts.keys) || '');
    actions.push({ kind: 'action', num: '', label, sub, keys, run: () => _clickMenuBtn(id) });
  };
  const testTask = (hub.tasks || []).find(t => t.id === 'unittest') || (hub.tasks || []).find(t => /test/i.test(String(t.id || '')));
  if (testTask) {
    actions.push({
      kind: 'action',
      num: '',
      label: azuT('hub.tasks.pal_act_run_tests', '執行全部單元測試'),
      sub: 'unittest',
      keys: 'test unittest 測試 單元測試 run',
      run: () => {
        if (typeof selectTask === 'function') selectTask(testTask.id);
        if (typeof runTask === 'function') runTask(testTask.id);
      },
    });
  }
  actions.push({
    kind: 'action',
    num: '',
    label: azuT('hub.tasks.pal_act_fetch_tags', '拉取全部遠端 Tag'),
    sub: 'git fetch --all',
    keys: 'fetch tag git remote 拉取 同步',
    run: () => _runPaletteGitBatch(
      '/api/hub/git-fetch-all',
      azuT('hub.tasks.pal_fetching_tags', '正在拉取遠端 Tag'),
      (res) => azuT('hub.tasks.pal_fetch_done', { ok: res.fetched || 0, fail: res.failed || 0 }, 'Fetch 完成（成功 {ok}、失敗 {fail}）'),
      azuT('hub.tasks.pal_fetch_failed_prefix', 'Fetch 失敗：'),
    ),
  });
  actions.push({
    kind: 'action',
    num: '',
    label: azuT('hub.tasks.pal_act_safe_pull', '安全 Pull 全部追蹤專案'),
    sub: '--ff-only',
    keys: 'pull git ff-only 更新 全部',
    run: () => _runPaletteGitBatch(
      '/api/hub/git-pull-all',
      azuT('hub.tasks.pal_safe_pulling', '正在執行安全 Pull (--ff-only)…'),
      (res) => azuT('hub.tasks.pal_safe_pull_done', { pulled: res.pulled || 0, skipped: res.skipped || 0, failed: res.failed || 0 }, '安全 Pull 完成（更新 {pulled}、略過 {skipped}、失敗 {failed}）'),
      azuT('hub.tasks.pal_safe_pull_failed_prefix', '安全 Pull 失敗：'),
    ),
  });
  addBtnAct('hub-theme-btn', azuT('common.shared.toggle_theme', '切換深／淺色'), 'Theme', { keys: 'theme dark light 主題 深色 淺色' });
  addBtnAct('hub-palette-btn', azuT('hub.tasks.pal_act_palette', '主題調色盤…'), 'Palette', { keys: 'palette color 配色 調色盤' });
  addBtnAct('hub-drift-btn', azuT('hub.tasks.pal_act_drift', '多庫同步總覽…'), 'Repos', { keys: 'drift sync 多庫 同步 總覽' });
  addBtnAct('hub-rd-wiz-btn', azuT('hub.ui.release_readiness_wizard', '發版前總檢精靈'), 'Preflight', { keys: 'preflight release 發版 檢查' });
  addBtnAct('hub-cross-search-btn', azuT('hub.ui.cross_repo_keyword_todo_search', '跨專案關鍵字／TODO 搜尋…'), 'Search', { keys: 'search grep todo 搜尋 跨專案' });
  addBtnAct('hub-env-editor-btn', azuT('hub.ui.env_diff_editor', '.env 環境檔對照編輯器…'), '.env', { keys: 'env secret 環境變數' });
  addBtnAct('hub-ports-monitor-btn', azuT('hub.ui.background_tools_port_monitor', '背景工具與 Port 監控…'), 'Ports', { keys: 'port process 監控 背景' });
  addBtnAct('hub-quick-explorer-btn', azuT('hub.ui.open_project_in_file_explorer', '在檔案總管開啟專案'), 'Explorer', { keys: 'explorer folder 資料夾 檔案總管' });
  addBtnAct('hub-quick-vscode-btn', azuT('hub.ui.open_project_in_vs_code', '用 VS Code 開啟專案'), 'VS Code', { keys: 'vscode code 編輯器' });
  addBtnAct('hub-backups-btn', azuT('hub.tasks.pal_act_backups', '管理／移除本機備份…'), 'Backups', { keys: 'backup 備份 清理' });
  addBtnAct('hub-check-update-btn', azuT('hub.tasks.pal_act_check_update', '檢查版本更新'), 'Update', { keys: 'update version 更新 版本' });
  addBtnAct('hub-check-base-btn', azuT('hub.tasks.pal_act_check_base', '檢查共用底座更新'), 'Shared Base', { keys: 'base shared 共用 底座 更新' });
  addBtnAct('back-menu-btn', azuT('hub.tasks.pal_act_home', '返回工具首頁'), 'Home', { keys: 'home back 首頁 返回' });
  addBtnAct('reload-tool-btn', azuT('hub.tasks.pal_act_reload_tool', '重載目前工具'), 'Reload', { keys: 'reload refresh 重載 重新整理' });
  addBtnAct('close-all-tools-btn', azuT('hub.tasks.pal_act_close_all', '關閉全部已開啟工具'), 'Tabs', { keys: 'close tabs 關閉 分頁' });
  return actions;
}

let _paletteItems = [];
let _paletteIdx = 0;
function _buildPaletteItems(q) {
  const raw = String(q || '').trim();
  const actionOnly = raw.startsWith('>');
  const kw = (actionOnly ? raw.slice(1).trim() : raw).toLowerCase();
  const actions = _buildPaletteActions();
  const all = actionOnly ? actions : [
    ...(hub.tools || []).map(t => ({ kind: 'tool', num: t.num, label: `[${t.num}] ${t.name}`, sub: t.tag || '', keys: '', run: () => openTool(t.id) })),
    ...actions,
    ...(hub.tasks || []).map(t => ({ kind: 'task', num: t.num, label: `[${t.num}] ${t.name}`, sub: 'CLI', keys: '', run: () => selectTask(t.id) })),
    ...(hub.guides || []).map(g => ({ kind: 'guide', num: '', label: g.title, sub: g.file, keys: '', run: () => openGuideModal(g.file) })),
  ];
  return all.filter(it => !kw || `${it.num} ${it.label} ${window.azuTranslateText(it.label)} ${it.sub} ${it.keys || ''} ${it.kind} ${window.azuTranslateText(it.kind)}`.toLowerCase().includes(kw));
}
const _PAL_GROUPS = [
  { kind: 'tool', titleKey: 'hub.tasks.pal_grp_tools', titleFb: '網頁互動工具' },
  { kind: 'action', titleKey: 'hub.tasks.pal_grp_actions', titleFb: '常用動作指令' },
  { kind: 'task', titleKey: 'hub.tasks.pal_grp_tasks', titleFb: '建置與驗證指令' },
  { kind: 'guide', titleKey: 'hub.tasks.pal_grp_guides', titleFb: '開發與協議指南' },
];
const _palKindLabel = (k) => k === 'tool' ? azuT('hub.tasks.pal_kind_tool', '工具') : k === 'action' ? azuT('hub.tasks.pal_kind_action', '動作') : k === 'task' ? azuT('hub.tasks.pal_kind_task', '指令') : azuT('hub.tasks.pal_kind_guide', '指南');
let _activePalGroup = 'tool';
let _palAnchorPt = null;
let _palPendingGroup = '';
let _palHoverTimer = null;

function _getPalSafeTri() {
  const bd = document.getElementById('cmd-palette-backdrop');
  const inp = document.getElementById('cmd-palette-input');
  const list = document.getElementById('cmd-palette-list');
  if (!bd || !bd.classList.contains('show') || (inp && inp.value.trim()) || !list) return null;
  const itemsEl = list.querySelector('.cmd-palette-items');
  const activeGrp = list.querySelector(`.cmd-palette-group[data-pal-grp="${_activePalGroup}"]`);
  if (!itemsEl || !activeGrp) return null;
  const rightRect = itemsEl.getBoundingClientRect();
  if (!rightRect.width) return null;
  const p1 = { x: rightRect.left, y: rightRect.top };
  const p2 = { x: rightRect.left, y: rightRect.bottom };
  let p0 = _palAnchorPt;
  if (!p0) {
    const r = activeGrp.getBoundingClientRect();
    p0 = { x: r.left + 14, y: r.top + r.height / 2 };
  }
  return { p0, p1, p2 };
}

function _renderPalette() {
  const list = document.getElementById('cmd-palette-list');
  if (!list) return;
  if (!_paletteItems.length) {
    list.classList.remove('split-mode');
    list.innerHTML = `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12.5px;">${esc(azuT('hub.tasks.pal_empty', '找不到符合的工具、指令或指南'))}</div>`;
    if (window.azuApplyI18n) window.azuApplyI18n(list);
    return;
  }
  const inp = document.getElementById('cmd-palette-input');
  const searching = !!(inp && inp.value.trim());

  if (searching) {
    list.classList.remove('split-mode');
    _paletteIdx = Math.max(0, Math.min(_paletteIdx, _paletteItems.length - 1));
    list.innerHTML = _paletteItems.map((it, idx) =>
      `<button type="button" class="cmd-palette-item${idx === _paletteIdx ? ' active' : ''}" data-pal-idx="${idx}"><span>${esc(it.label)}</span><span style="font-size:11px;color:var(--muted);">${esc(it.sub || _palKindLabel(it.kind))}</span></button>`
    ).join('');
  } else {
    const grouped = _PAL_GROUPS
      .map(grp => ({ ...grp, entries: _paletteItems.map((it, idx) => ({ it, idx })).filter(x => x.it.kind === grp.kind) }))
      .filter(g => g.entries.length > 0);
    if (!grouped.some(g => g.kind === _activePalGroup) && grouped.length) {
      _activePalGroup = grouped[0].kind;
    }
    const activeGrpObj = grouped.find(g => g.kind === _activePalGroup) || grouped[0];
    const activeEntries = activeGrpObj ? activeGrpObj.entries : [];
    if (activeEntries.length && !activeEntries.some(e => e.idx === _paletteIdx)) {
      _paletteIdx = activeEntries[0].idx;
    }
    list.classList.add('split-mode');
    const catsHtml = grouped.map(g =>
      `<button type="button" class="cmd-palette-group${g.kind === _activePalGroup ? ' active' : ''}" data-pal-grp="${esc(g.kind)}"><span>${esc(azuT(g.titleKey, g.titleFb))}</span><span style="font-size:11px;opacity:.75;">${g.entries.length}</span></button>`
    ).join('');
    const itemsHtml = activeEntries.map(({ it, idx }) =>
      `<button type="button" class="cmd-palette-item${idx === _paletteIdx ? ' active' : ''}" data-pal-idx="${idx}"><span>${esc(it.label)}</span><span style="font-size:11px;color:var(--muted);">${esc(it.sub || _palKindLabel(it.kind))}</span></button>`
    ).join('');
    list.innerHTML = `<div class="cmd-palette-cats">${catsHtml}</div><div class="cmd-palette-items">${itemsHtml}</div>`;
  }

  if (window.azuHydrateSvgs) window.azuHydrateSvgs(list);
  if (window.azuApplyI18n) window.azuApplyI18n(list);
  const act = list.querySelector('.cmd-palette-item.active');
  if (act) {
    if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, act, { align: 'nearest', padTop: 6, padBottom: 6, instant: true, sync: true });
    else if (act.scrollIntoView) act.scrollIntoView({ block: 'nearest' });
  }

  list.querySelectorAll('[data-pal-grp]').forEach(btn => {
    const k = btn.dataset.palGrp;
    btn.addEventListener('mouseenter', (e) => {
      if (k === _activePalGroup) {
        clearTimeout(_palHoverTimer);
        _palPendingGroup = '';
        _palAnchorPt = { x: e.clientX, y: e.clientY };
        return;
      }
      const pt = { x: e.clientX, y: e.clientY };
      const tri = _getPalSafeTri();
      if (tri && _azuPointInTriangle(pt, tri.p0, tri.p1, tri.p2)) {
        _palPendingGroup = k;
        clearTimeout(_palHoverTimer);
        _palHoverTimer = setTimeout(() => {
          if (_palPendingGroup === k) {
            _palPendingGroup = '';
            _palAnchorPt = pt;
            _activePalGroup = k;
            _renderPalette();
          }
        }, 280);
        return;
      }
      clearTimeout(_palHoverTimer);
      _palPendingGroup = '';
      _palAnchorPt = pt;
      _activePalGroup = k;
      _renderPalette();
    });
    btn.onclick = (e) => {
      clearTimeout(_palHoverTimer);
      _palPendingGroup = '';
      _palAnchorPt = { x: e.clientX, y: e.clientY };
      const hadFocus = document.activeElement === btn;
      _activePalGroup = k;
      _renderPalette();
      if (hadFocus) {
        const same = list.querySelector(`[data-pal-grp="${k}"]`);
        if (same) same.focus();
      }
    };
  });
  list.querySelectorAll('[data-pal-idx]').forEach(btn => {
    btn.addEventListener('mouseenter', () => _syncPaletteActiveFromEl(btn));
    btn.onclick = () => {
      const it = _paletteItems[Number(btn.dataset.palIdx)];
      closeCmdPalette();
      if (it) it.run();
    };
  });
}

document.addEventListener('mousemove', (e) => {
  const bd = document.getElementById('cmd-palette-backdrop');
  const inp = document.getElementById('cmd-palette-input');
  if (!bd || !bd.classList.contains('show') || (inp && inp.value.trim())) return;
  const pt = { x: e.clientX, y: e.clientY };
  const tgt = e.target;
  if (tgt && tgt.closest && tgt.closest(`.cmd-palette-group[data-pal-grp="${_activePalGroup}"]`)) {
    _palAnchorPt = pt;
    return;
  }
  if (tgt && tgt.closest && tgt.closest('.cmd-palette-items')) {
    clearTimeout(_palHoverTimer);
    _palPendingGroup = '';
    return;
  }
  const tri = _getPalSafeTri();
  if (tri && _palPendingGroup && !_azuPointInTriangle(pt, tri.p0, tri.p1, tri.p2)) {
    clearTimeout(_palHoverTimer);
    const nextK = _palPendingGroup;
    _palPendingGroup = '';
    _palAnchorPt = pt;
    _activePalGroup = nextK;
    _renderPalette();
  }
});

function openCmdPalette() {
  const bd = document.getElementById('cmd-palette-backdrop');
  const inp = document.getElementById('cmd-palette-input');
  if (!bd || !inp) return;
  bd.classList.add('show');
  inp.value = '';
  _paletteIdx = 0;
  _activePalGroup = 'tool';
  _palAnchorPt = null;
  _palPendingGroup = '';
  clearTimeout(_palHoverTimer);
  _lastPalListEl = null;
  _paletteItems = _buildPaletteItems('');
  _renderPalette();
  inp.focus();
}
function closeCmdPalette() {
  clearTimeout(_palHoverTimer);
  _palPendingGroup = '';
  const bd = document.getElementById('cmd-palette-backdrop');
  if (bd) bd.classList.remove('show');
}
const _palBtn = document.getElementById('cmd-palette-btn');
if (_palBtn) _palBtn.onclick = openCmdPalette;
const _palBd = document.getElementById('cmd-palette-backdrop');
if (_palBd) _palBd.addEventListener('click', (e) => { if (e.target === _palBd) closeCmdPalette(); });
const _palCloseBtn = document.getElementById('cmd-palette-close');
if (_palCloseBtn) _palCloseBtn.onclick = closeCmdPalette;
let _lastPalListEl = null;
function _getPaletteListTarget() {
  const list = document.getElementById('cmd-palette-list');
  if (!list) return null;
  if (_lastPalListEl && list.contains(_lastPalListEl)) return _lastPalListEl;
  return list.querySelector('.cmd-palette-item.active') || list.querySelector('.cmd-palette-group, .cmd-palette-item');
}
function _getPaletteZoneStops() {
  const inp = document.getElementById('cmd-palette-input');
  const closeBtn = document.getElementById('cmd-palette-close');
  const listTarget = _getPaletteListTarget();
  const stops = [];
  if (inp) stops.push({ zone: 'input', el: inp });
  if (closeBtn) stops.push({ zone: 'close', el: closeBtn });
  if (listTarget) stops.push({ zone: 'list', el: listTarget });
  return stops;
}
function _syncPaletteActiveFromEl(el) {
  if (!el || !el.dataset || el.dataset.palIdx === undefined) return;
  _paletteIdx = Number(el.dataset.palIdx);
  const list = document.getElementById('cmd-palette-list');
  if (list) {
    list.querySelectorAll('.cmd-palette-item').forEach(b => b.classList.toggle('active', Number(b.dataset.palIdx) === _paletteIdx));
  }
  if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, el, { align: 'nearest', padTop: 6, padBottom: 6, instant: true, sync: true });
  else if (typeof el.scrollIntoView === 'function') el.scrollIntoView({ block: 'nearest' });
}
const _palList = document.getElementById('cmd-palette-list');
if (_palList) {
  _palList.addEventListener('focusin', (e) => {
    const row = e.target.closest('.cmd-palette-group, .cmd-palette-item');
    if (row) _lastPalListEl = row;
    _syncPaletteActiveFromEl(e.target.closest('.cmd-palette-item'));
  });
}
const _palInp = document.getElementById('cmd-palette-input');
if (_palInp) {
  _palInp.addEventListener('input', () => { _paletteIdx = 0; _lastPalListEl = null; _paletteItems = _buildPaletteItems(_palInp.value); _renderPalette(); });
  _palInp.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { e.preventDefault(); closeCmdPalette(); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const rows = _palList ? Array.from(_palList.querySelectorAll('.cmd-palette-group, .cmd-palette-item')) : [];
      if (rows.length) {
        const target = e.key === 'ArrowDown' ? rows[0] : rows[rows.length - 1];
        target.focus();
        _syncPaletteActiveFromEl(target);
      }
    } else if (window.azuIsPlainEnter(e) && _paletteItems[_paletteIdx]) {
      e.preventDefault();
      const it = _paletteItems[_paletteIdx];
      closeCmdPalette();
      it.run();
    }
  });
}
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Tab' || !_palBd || !_palBd.classList.contains('show')) return;
  const stops = _getPaletteZoneStops();
  if (!stops.length) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  const act = document.activeElement;
  let curZoneIdx = -1;
  if (act === _palInp) curZoneIdx = stops.findIndex(s => s.zone === 'input');
  else if (act === _palCloseBtn) curZoneIdx = stops.findIndex(s => s.zone === 'close');
  else if (_palList && _palList.contains(act)) {
    _lastPalListEl = act.closest('.cmd-palette-group, .cmd-palette-item') || act;
    curZoneIdx = stops.findIndex(s => s.zone === 'list');
  }
  const next = e.shiftKey
    ? (curZoneIdx <= 0 ? stops.length - 1 : curZoneIdx - 1)
    : (curZoneIdx < 0 || curZoneIdx >= stops.length - 1 ? 0 : curZoneIdx + 1);
  const target = stops[next].el;
  target.focus();
  _syncPaletteActiveFromEl(target);
}, true);
if (_palBd) {
  _palBd.addEventListener('keydown', (e) => {
    if (!_palBd.classList.contains('show')) return;
    const activeEl = document.activeElement;
    if (activeEl === _palCloseBtn) {
      if (e.key === 'ArrowLeft' && _palInp) {
        e.preventDefault();
        _palInp.focus();
      } else if (e.key === 'ArrowDown' && _palList) {
        e.preventDefault();
        const firstRow = _palList.querySelector('.cmd-palette-group, .cmd-palette-item');
        if (firstRow) { firstRow.focus(); _syncPaletteActiveFromEl(firstRow); }
      }
      return;
    }
    if (activeEl && activeEl !== _palInp && _palList && _palList.contains(activeEl)) {
      const inCats = activeEl.classList.contains('cmd-palette-group');
      const isSplit = _palList.classList.contains('split-mode');
      const colRows = isSplit
        ? Array.from(_palList.querySelectorAll(inCats ? '.cmd-palette-group' : '.cmd-palette-item'))
        : Array.from(_palList.querySelectorAll('.cmd-palette-item'));
      const rIdx = colRows.indexOf(activeEl);
      if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && colRows.length) {
        e.preventDefault();
        const nextR = e.key === 'ArrowDown' ? (rIdx + 1) % colRows.length : (rIdx - 1 + colRows.length) % colRows.length;
        const target = colRows[nextR];
        if (inCats && isSplit) {
          _activePalGroup = target.dataset.palGrp || _activePalGroup;
          _renderPalette();
          const refreshed = _palList.querySelector(`.cmd-palette-group[data-pal-grp="${_activePalGroup}"]`);
          if (refreshed) refreshed.focus();
        } else {
          target.focus();
          _syncPaletteActiveFromEl(target);
        }
      } else if (isSplit && e.key === 'ArrowRight' && inCats) {
        e.preventDefault();
        const firstIt = _palList.querySelector('.cmd-palette-item.active') || _palList.querySelector('.cmd-palette-item');
        if (firstIt) { firstIt.focus(); _syncPaletteActiveFromEl(firstIt); }
      } else if (isSplit && e.key === 'ArrowLeft' && !inCats) {
        e.preventDefault();
        const actGrp = _palList.querySelector(`.cmd-palette-group[data-pal-grp="${_activePalGroup}"]`) || _palList.querySelector('.cmd-palette-group');
        if (actGrp) actGrp.focus();
      } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey && e.key !== ' ' && _palInp) {
        _palInp.focus();
      }
    }
  });
}

// Wire tab right-click context menu & Alt+[/]/W shortcuts
const _tabCtxEl = document.getElementById('tab-ctx-menu');
if (_tabCtxEl) {
  _tabCtxEl.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-tab-act]');
    if (!btn || btn.disabled) return;
    const act = btn.dataset.tabAct;
    const tid = _tabCtxTargetId;
    closeTabContextMenu();
    if (act === 'reload' && tid) {
      if (hub.activeToolId !== tid) openTool(tid);
      reloadActiveTool();
    } else if (act === 'newtab' && tid && hub.openedFrames[tid]) {
      window.open(hub.openedFrames[tid].url, '_blank', 'noopener');
    } else if (act === 'close' && tid) {
      await closeTool(tid);
    } else if (act === 'close-others' && tid) {
      await closeOtherTools(tid);
    } else if (act === 'close-all') {
      const allBtn = document.getElementById('close-all-tools-btn');
      if (allBtn) allBtn.click();
    }
  });
}
document.addEventListener('click', (e) => {
  if (_tabCtxEl && _tabCtxEl.classList.contains('open') && !_tabCtxEl.contains(e.target)) closeTabContextMenu();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && _tabCtxEl && _tabCtxEl.classList.contains('open')) {
    e.preventDefault();
    closeTabContextMenu();
    return;
  }
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  if (e.key === '[') { e.preventDefault(); cycleOpenToolTab(-1); }
  else if (e.key === ']') { e.preventDefault(); cycleOpenToolTab(1); }
  else if (e.key.toLowerCase() === 'w' && hub.activeToolId) { e.preventDefault(); closeTool(hub.activeToolId); }
});
document.addEventListener('keydown', (e) => {
  const palBd = document.getElementById('cmd-palette-backdrop');
  if (e.key === 'Escape' && palBd && palBd.classList.contains('show')) {
    e.preventDefault();
    e.stopImmediatePropagation();
    closeCmdPalette();
    return;
  }
  const navWrap = document.getElementById('nav-menu-wrap');
  if (e.key === 'Escape' && navWrap && navWrap.classList.contains('open')) {
    e.preventDefault();
    e.stopImmediatePropagation();
    closeNavMenu();
    return;
  }
  if (!window.azuIsComposing(e) && (e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    openCmdPalette();
    return;
  }
  if (_isTypingTarget(document.activeElement) || _hasBlockingHubModal() || _isNavMenuOpen()) return;
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    openCmdPalette();
    return;
  }
  if (!hub.activeToolId && /^[0-9]$/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    e.stopImmediatePropagation();
    _pushDigitKey(e.key);
  }
}, true);

(function bindHubWorkbenchPanels() {
  if (!window.hubWorkbenchExpand) return;
  const wirePanel = (btnId, panelId, isSummaryBtn) => {
    const btn = document.getElementById(btnId);
    const panel = document.getElementById(panelId);
    if (!btn || !panel) return;
    const syncBtn = (exp) => {
      btn.textContent = exp ? azuT('common.shared.collapse', '收合') : azuT('common.shared.expand', '展開');
      btn.title = exp ? azuT('hub.tasks.collapse_title', '恢復固定捲動高度') : azuT('hub.tasks.expand_title', '展開滿版工作台檢視');
    };
    btn.addEventListener('click', (e) => {
      if (isSummaryBtn) { e.preventDefault(); e.stopPropagation(); }
      window.hubWorkbenchExpand.toggle(panel, syncBtn);
    });
    if (panel.tagName === 'DETAILS') {
      panel.addEventListener('toggle', () => { if (!panel.open) window.hubWorkbenchExpand.exit(panel); });
    }
    window.addEventListener('azu:langchange', () => syncBtn(window.hubWorkbenchExpand.isExpanded(panel)));
    syncBtn(false);
  };
  wirePanel('console-expand-btn', 'console-card', false);
  wirePanel('hub-ci-expand-btn', 'hub-ci-collapse', true);
})();
window.addEventListener('azu-reconnected', () => { hub.pollFailCount = 0; ensurePolling(); });

function setupProjectHubMenu(isProjectHub, hasScaffolder = true) {
  const show = Boolean(isProjectHub);
  const showBase = show && Boolean(hasScaffolder);
  const chk = document.getElementById('hub-check-base-btn');
  const op = document.getElementById('hub-open-wf-btn');
  const opp = document.getElementById('hub-open-project-btn');
  if (chk) chk.style.display = showBase ? '' : 'none';
  if (op) op.style.display = show ? '' : 'none';
  if (opp) opp.style.display = show ? 'none' : '';
}
const _chkBaseBtn = document.getElementById('hub-check-base-btn');
if (_chkBaseBtn) {
  _chkBaseBtn.onclick = async () => {
    try {
      const diff = await api('/api/hub/base-update');
      const changed = (diff.files || []).filter(f => f.status !== 'unchanged');
      if (!changed.length) {
        hubToast(azuT('hub.tasks.base_up_to_date', { version: diff.latest_base_version || '' }, '共用底座 tools/_azu_base/ 已是最新版（{version}）'));
        return;
      }
      if (!window.AzuDiffUI || typeof window.AzuDiffUI.openReviewModal !== 'function') {
        hubToast(azuT('hub.tasks.base_updates_avail', { count: changed.length }, '偵測到 {count} 個底座檔案可更新，請開啟 AzuWorkflows 更新。'));
        return;
      }
      const items = window.AzuDiffUI.buildFileReviewItems(changed, { stripPrefix: 'tools/_azu_base/', localModifiedTag: azuT('hub.tasks.base_local_modified_tag', '[本地已修改] ') });
      const review = await window.AzuDiffUI.openReviewModal({
        title: azuT('hub.tasks.base_review_title', { cur: diff.current_base_version, latest: diff.latest_base_version }, '共用底座更新審查（{cur} -> {latest}）'),
        items,
        confirmText: azuT('common.shared.apply_selected_updates_auto_back', '確認套用勾選更新（自動備份）'),
        cancelText: azuT('common.action.cancel', '取消'),
      });
      if (!review || !review.accepted.length) return;
      const res = await api('/api/hub/base-sync', 'POST', { selected_files: review.accepted.map(x => x.id) });
      hubToast(azuT('hub.tasks.base_updated_toast', { count: (res.written || []).length, version: res.base_version || '' }, '已更新 {count} 個底座檔案至 {version}'));
    } catch (err) {
      hubToast(azuT('hub.tasks.base_check_failed', { error: err.message }, '檢查底座更新失敗：{error}'), true);
    }
  };
}
function syncHubDocumentTitle() {
  if (!hub.title) return;
  document.title = window.azuTranslateText ? window.azuTranslateText(hub.title) : hub.title;
}
function bindExternalMenuLink(btnId, getUrl) {
  const btn = document.getElementById(btnId);
  if (!btn) return;
  btn.onclick = () => {
    if (typeof closeNavMenu === 'function') closeNavMenu();
    const url = String(getUrl() || '');
    if (/^https?:\/\//i.test(url)) window.open(url, '_blank', 'noopener,noreferrer');
  };
}
bindExternalMenuLink('hub-open-repo-btn', () => hub.repoUrl);
bindExternalMenuLink('hub-open-wf-repo-btn', () => hub.wfRepoUrl);
const _openWfBtn = document.getElementById('hub-open-wf-btn');
if (_openWfBtn) {
  _openWfBtn.onclick = async () => {
    hubToast(azuT('hub.tasks.launching_wf_toast', '正在啟動 AzuWorkflows…'));
    try {
      const res = await api('/api/hub/open-workflows-hub', 'POST', {});
      if (res && res.url) window.open(res.url, '_blank', 'noopener');
    } catch (err) {
      hubToast(azuT('hub.tasks.launch_wf_failed', { error: err.message }, '開啟 AzuWorkflows 失敗：{error}'), true);
    }
  };
}


const _closeAllBtn = document.getElementById('close-all-tools-btn');
if (_closeAllBtn) {
  _closeAllBtn.onclick = async () => {
    const ids = Object.keys(hub.openedFrames || {});
    for (const id of ids) {
      await closeTool(id);
    }
    updateNavMenuState();
    hubToast(azuT('hub.tasks.closed_all_tools_toast', '已關閉全部開啟中的工具'));
  };
}

initHub();

  function renderHubLangMenu() {
    const panel = document.getElementById('hub-lang-submenu');
    if (!panel) return;
    const langs = typeof window.azuGetAvailableLangs === 'function'
      ? window.azuGetAvailableLangs()
      : [{ code: 'en', label: 'English (EN)' }, { code: 'zh-Hant', label: '繁體中文' }];
    const curLang = window.azuGetLang ? window.azuGetLang() : 'en';
    panel.innerHTML = langs.map((l) =>
      `<button type="button" class="nav-menu-item nav-lang-opt${l.code === curLang ? ' active-lang' : ''}" data-lang-opt="${l.code}"><span translate="no">${l.label}</span><span class="ico-svg lang-chk" data-svg="check"></span></button>`
    ).join('');
    if (window.azuHydrateSvgs) window.azuHydrateSvgs(panel);
    panel.querySelectorAll('.nav-lang-opt').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (window.azuSetLang) window.azuSetLang(btn.getAttribute('data-lang-opt'));
        closeNavMenu();
      });
    });
  }
  renderHubLangMenu();
  window.addEventListener('azu:langchange', () => {
    const curLang = window.azuGetLang ? window.azuGetLang() : 'en';
    document.querySelectorAll('.nav-lang-opt').forEach((b) => b.classList.toggle('active-lang', b.getAttribute('data-lang-opt') === curLang));
  });

