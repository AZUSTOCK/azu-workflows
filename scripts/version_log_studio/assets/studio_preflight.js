window.setPfRightTab = function setPfRightTab(tab) {
  const next = tab === 'term' ? 'term' : 'diff';
  document.querySelectorAll('#preflightModal [data-pf-tab]').forEach((btn) => {
    const on = btn.dataset.pfTab === next;
    btn.classList.toggle('active', on);
    btn.setAttribute('aria-selected', String(on));
  });
  document.querySelectorAll('#preflightModal [data-pf-pane]').forEach((pane) => {
    pane.classList.toggle('active', pane.dataset.pfPane === next);
  });
};
document.querySelectorAll('#preflightModal [data-pf-tab]').forEach((btn) => {
  btn.addEventListener('click', () => window.setPfRightTab(btn.dataset.pfTab));
});

async function openPreflightWizard() {
  setLoading(true, azuT('vls.running_preflight_checks', '正在執行發版前檢查'));
  try {
    const res = await api('/preflight');
    if (typeof resetPreflightWizardUiState === 'function') resetPreflightWizardUiState();
    const dlg = document.getElementById('preflightModal');
    if (dlg && typeof dlg.showModal === 'function' && !dlg.open) dlg.showModal();
    renderPreflightWizard(res, { initialOpen: true });
    if (window.azuInitSplitters) window.azuInitSplitters();
  } catch (err) { toast(err.message, true); }
  finally { setLoading(false); }
}

document.getElementById('preflight-btn').onclick = openPreflightWizard;
document.getElementById('pf-recheck-btn').onclick = async () => {
  setLoading(true, azuT('vls.re_checking', '正在重新檢查'));
  try { renderPreflightWizard(await api('/preflight')); }
  catch (err) { toast(err.message, true); }
  finally { setLoading(false); }
};
let _activePfJobId = '';

function setPfTermCollapsed(collapsed) {
  const wrap = document.getElementById('pf-term-wrap');
  const btn = document.getElementById('pf-term-toggle');
  if (wrap) wrap.classList.toggle('collapsed', Boolean(collapsed));
  if (btn) {
    const lbl = collapsed ? azuT('common.shared.expand', '展開') : azuT('common.shared.collapse', '收合');
    setUiText(btn, lbl);
  }
}

function setPfStopVisible(show, disabled = false) {
  const btn = document.getElementById('pf-term-stop');
  if (!btn) return;
  btn.style.display = show ? '' : 'none';
  btn.disabled = Boolean(disabled);
}

const _PF_STEP_TERM_LABELS = {
  get 1() { return azuT('vls.step_1_status_version', '步驟 1 · 狀態與版號'); },
  get 2() { return azuT('vls.step_2_version_snapshot', '步驟 2 · 版本快照'); },
  get 3() { return azuT('vls.step_3_build_verify', '步驟 3 · 建置驗證'); },
  get 4() { return azuT('vls.step_4_review_commit', '步驟 4 · 檢視並 Commit'); },
  get 5() { return azuT('vls.step_5_push_to_remote', '步驟 5 · Push 遠端'); },
};
let _pfStepLogs = Object.create(null);
let _pfActiveTermStep = 0;

function _pfRenderTermView(stepNum) {
  const step = Number(stepNum) || _pfActiveTermStep || 0;
  const entry = step ? _pfStepLogs[step] : null;
  const logEl = document.getElementById('pf-live-term');
  const stEl = document.getElementById('pf-term-status');
  const headEl = document.querySelector('#pf-term-wrap .pf-term-head > span');
  if (headEl) {
    const lbl = _PF_STEP_TERM_LABELS[step];
    headEl.textContent = lbl ? (azuT('vls.live_terminal_output', '終端機即時輸出 ·') + ' ' + lbl) : azuT('vls.live_terminal_output_preview', '終端機即時輸出預覽');
  }
  if (logEl) {
    logEl.textContent = (entry && entry.text) ? entry.text : (step ? azuT('vls.no_term_output_yet', '此步驟尚未產生終端機輸出。') : '');
    logEl.scrollTop = logEl.scrollHeight;
  }
  if (stEl) {
    if (entry && entry.status) {
      stEl.className = 'pill ' + (entry.cls || '');
      stEl.textContent = entry.status;
    } else {
      stEl.className = 'pill';
      stEl.textContent = azuT('vls.idle', '待機');
    }
  }
}

window.pfHasStepLog = function pfHasStepLog(stepNum) {
  const entry = _pfStepLogs[Number(stepNum)];
  return Boolean(entry && entry.text);
};

window.pfShowStepLog = function pfShowStepLog(stepNum, opts = {}) {
  const step = Number(stepNum);
  if (!step) return false;
  const hasLog = window.pfHasStepLog(step);
  const termPane = document.getElementById('pf-pane-term');
  const termActive = Boolean(termPane && termPane.classList.contains('active'));
  if (!hasLog && !termActive && !opts.forceSwitch) {
    return false;
  }
  _pfActiveTermStep = step;
  _pfRenderTermView(step);
  if (opts.forceSwitch || (opts.switchTabIfPresent && hasLog)) {
    setPfTermCollapsed(false);
    if (window.setPfRightTab) window.setPfRightTab('term');
  }
  return hasLog;
};

function pfTermReset(statusText, cls, stepNum, opts = {}) {
  const step = Number(stepNum) || _pfActiveTermStep || 3;
  _pfActiveTermStep = step;
  _pfStepLogs[step] = { text: '', status: statusText || azuT('common.shared.running_2', '執行中'), cls: cls || 'warn' };
  if (opts.switchTab !== false) {
    setPfTermCollapsed(false);
    if (window.setPfRightTab) window.setPfRightTab('term');
  }
  _pfRenderTermView(step);
}

function pfTermAppend(line, statusText, cls, stepNum) {
  const step = Number(stepNum) || _pfActiveTermStep || 3;
  if (!_pfStepLogs[step]) _pfStepLogs[step] = { text: '', status: azuT('vls.idle', '待機'), cls: '' };
  const entry = _pfStepLogs[step];
  if (line !== undefined && line !== null) {
    entry.text += (entry.text ? '\n' : '') + String(line);
  }
  if (statusText) {
    entry.status = statusText;
    entry.cls = cls || '';
  }
  if (_pfActiveTermStep === step || !_pfActiveTermStep) {
    _pfActiveTermStep = step;
    _pfRenderTermView(step);
  }
}

function pfTermSetText(fullText, statusText, cls, stepNum) {
  const step = Number(stepNum) || _pfActiveTermStep || 3;
  if (!_pfStepLogs[step]) _pfStepLogs[step] = { text: '', status: azuT('vls.idle', '待機'), cls: '' };
  const entry = _pfStepLogs[step];
  entry.text = String(fullText || '');
  if (statusText) {
    entry.status = statusText;
    entry.cls = cls || '';
  }
  if (_pfActiveTermStep === step) {
    _pfRenderTermView(step);
  }
}

async function runPreflightBuildLive(actionId, label, opts = {}) {
  const keepLog = Boolean(opts.keepLog);
  const stepNum = Number(opts.step) || 3;
  const displayLabel = (label && typeof window.azuTranslateText === 'function')
    ? window.azuTranslateText(label)
    : (label || actionId);
  if (!keepLog) pfTermReset(azuT('common.shared.running_2', '執行中'), 'warn', stepNum);
  pfTermAppend(`$ [BUILD] ${displayLabel}`, azuT('common.shared.running_2', '執行中'), 'warn', stepNum);
  setLoading(true, azuT('vls.running_build_verification', '正在執行建置／驗證'));
  try {
    const start = await api('/run-action', 'POST', { action_id: actionId, async: true });
    let st = start;
    if (start && start.command) pfTermAppend('$ ' + start.command, null, null, stepNum);
    const basePrefix = (_pfStepLogs[stepNum] && _pfStepLogs[stepNum].text) ? _pfStepLogs[stepNum].text : '';
    if (start && start.job_id) {
      _activePfJobId = start.job_id;
      setPfStopVisible(true, false);
      while (true) {
        await new Promise(r => setTimeout(r, 350));
        st = await api('/action-status?job_id=' + encodeURIComponent(start.job_id));
        if (!st || st.error) throw new Error((st && st.error) || azuT('vls.build_failed', '建置失敗'));
        const outTxt = (st.output || '').trim();
        const statusTxt = st.done
          ? (st.cancelled ? azuT('common.shared.stopped', '已停止') : (st.ok ? 'OK' : `EXIT ${st.returncode}`))
          : azuT('vls.running_s', { p1: st.duration_sec }, '執行中 ({p1}s)');
        const statusCls = st.done ? (st.ok ? 'ok' : 'err') : 'warn';
        if (outTxt) {
          pfTermSetText((basePrefix ? basePrefix + '\n' : '') + outTxt, statusTxt, statusCls, stepNum);
        } else {
          pfTermAppend(null, statusTxt, statusCls, stepNum);
        }
        if (st.done) break;
      }
    }
    _activePfJobId = '';
    setPfStopVisible(false, false);
    _pfBuildState = st.ok
      ? { status: 'ok', label: displayLabel, detail: '' }
      : { status: 'error', label: displayLabel, detail: st.cancelled ? azuT('vls.manually_stopped', '已手動停止') : (st.stderr || st.error || `EXIT ${st.returncode}`) };
    if (!keepLog) {
      renderPreflightWizard(await api('/preflight'), { focusStep: st.ok ? 4 : 3, autoCollapseBefore: Boolean(st.ok) });
      toast(st.ok ? azuT('vls.build_verification_passed', '建置／驗證通過') : azuT('vls.build_verification_failed', '建置／驗證失敗'), !st.ok);
    }
    return st;
  } catch (err) {
    _pfBuildState = { status: 'error', label: displayLabel, detail: err.message };
    pfTermAppend('[ERROR] ' + err.message, azuT('common.shared.failed', '失敗'), 'err', stepNum);
    if (!keepLog) toast(err.message, true);
    return { ok: false, error: err.message };
  } finally {
    _activePfJobId = '';
    setPfStopVisible(false, false);
    setLoading(false);
  }
}

document.getElementById('pf-term-toggle')?.addEventListener('click', () => {
  const wrap = document.getElementById('pf-term-wrap');
  setPfTermCollapsed(!(wrap && wrap.classList.contains('collapsed')));
});

document.getElementById('pf-term-stop')?.addEventListener('click', async () => {
  setPfStopVisible(true, true);
  if (_activePfJobId) {
    try {
      await api('/action-cancel', 'POST', { job_id: _activePfJobId });
      pfTermAppend('[STOP] Cancelling running build job...', azuT('common.shared.stopped', '已停止'), 'err');
      toast(azuT('vls.stop_signal_sent', '已送出停止指令'));
    } catch (err) { toast(err.message, true); }
  }
});

document.getElementById('pf-term-copy')?.addEventListener('click', () => {
  const pre = document.getElementById('pf-live-term');
  const btn = document.getElementById('pf-term-copy');
  if (typeof window.azuCopyTerminalOutput === 'function') {
    window.azuCopyTerminalOutput(pre ? pre.textContent : '', btn, { onNotify: (msg, isErr) => toast(msg, !!isErr) });
  }
});

document.getElementById('pf-term-clear')?.addEventListener('click', () => {
  if (_pfActiveTermStep && _pfStepLogs[_pfActiveTermStep]) {
    delete _pfStepLogs[_pfActiveTermStep];
  }
  _pfRenderTermView(_pfActiveTermStep);
});

document.getElementById('pf-prepare-btn').onclick = async () => {
  if (state.dirty && !(await window.azuConfirm(azuT('vls.the_editor_has_unsaved_changes_that', '編輯器尚有未儲存變更，這些修改不會包含在本次操作中。確定仍要繼續嗎？')))) return;
  pfTermReset(azuT('common.shared.running_2', '執行中'), 'warn', 1);
  pfTermAppend('[1/3] Checking release status & version sync...', azuT('common.shared.running_2', '執行中'), 'warn', 1);
  setLoading(true, azuT('vls.running_quick_prepare_steps_1_3', '正在執行一鍵準備（步驟 1～3）'));
  try {
    let res = await api('/preflight');
    const s = res.summary || {};
    if (s.has_version_json && s.version_synced === false && s.latest_log) {
      pfTermAppend(`-> Syncing version.json to ${s.latest_log}`, null, null, 1);
      res = (await api('/preflight/sync-version', 'POST', { version: s.latest_log })).preflight;
      pfTermAppend('[OK] version.json synced', 'OK', 'ok', 1);
    } else {
      pfTermAppend('[OK] Version sync check complete', 'OK', 'ok', 1);
    }
    pfTermReset(azuT('common.shared.running_2', '執行中'), 'warn', 2);
    pfTermAppend('[2/3] Checking & updating version snapshot...', azuT('common.shared.running_2', '執行中'), 'warn', 2);
    if (s.has_items && !s.snapshot_synced && s.latest_log) {
      pfTermAppend(`-> Writing snapshot ${s.snapshot_file || ''} (${s.latest_log})`, null, null, 2);
      res = (await api('/snapshot', 'POST', { release_tag: s.latest_log })).preflight || await api('/preflight');
      pfTermAppend('[OK] Version snapshot updated', 'OK', 'ok', 2);
    } else {
      pfTermAppend('[OK] Version snapshot is up to date', 'OK', 'ok', 2);
    }
    const actions = (res.summary && res.summary.build_actions) || [];
    let step3Passed = true;
    pfTermReset(azuT('common.shared.running_2', '執行中'), 'warn', 3);
    if (actions.length) {
      pfTermAppend('[3/3] Running build / verification gate...', azuT('common.shared.running_2', '執行中'), 'warn', 3);
      const r = await runPreflightBuildLive(actions[0].id, actions[0].label || actions[0].id, { keepLog: true, step: 3 });
      step3Passed = Boolean(r && r.ok);
      res = await api('/preflight');
      pfTermAppend(step3Passed ? '[DONE] Steps 1-3 complete. Review files in Step 4 before committing.' : '[FAIL] Step 3 build / verification failed. Inspect output above.', step3Passed ? azuT('common.shared.completed', '已完成') : azuT('common.shared.failed', '失敗'), step3Passed ? 'ok' : 'err', 3);
    } else {
      pfTermAppend('[3/3] No build hooks configured (skipped)', null, null, 3);
      pfTermAppend('[DONE] Steps 1-3 complete. Review files in Step 4 before committing.', azuT('common.shared.completed', '已完成'), 'ok', 3);
    }
    renderPreflightWizard(res, { focusStep: step3Passed ? 4 : 3, autoCollapseBefore: step3Passed });
    toast(step3Passed ? azuT('vls.steps_1_3_ready_toast', '已完成步驟 1～3 準備，請確認第 4 步檔案清單後 Commit') : azuT('vls.step_3_build_verification_failed_che', '步驟 3 建置／驗證失敗，請檢視右側終端機輸出'), !step3Passed);
  } catch (err) {
    pfTermAppend('[ERROR] ' + err.message, azuT('common.shared.failed', '失敗'), 'err');
    toast(err.message, true);
  }
  finally { setLoading(false); }
};
['pf-close-x', 'pf-close-btn'].forEach(id => {
  const el = document.getElementById(id);
  if (el) el.onclick = () => {
    const dlg = document.getElementById('preflightModal');
    if (dlg && dlg.open) dlg.close();
    const p = document.getElementById('pf-busy-pill');
    if (p) p.classList.remove('show');
  };
});

document.getElementById('git-draft-btn').onclick = async () => {
  setLoading(true, azuT('vls.generating_draft_from_git_commits', '正在從 Git Commits 產生草稿'));
  try {
    const res = await api('/logs/draft', 'POST', { version: state.activeVer || '' });
    const ed = document.getElementById('log-editor');
    flushEditorSnapshot();
    const draft = res.markdown || '';
    if (ed.value.trim()) {
      const appendBody = /^#\s+/m.test(ed.value) ? draft.replace(/^#[^\n]*\n+/, '') : draft;
      ed.value = ed.value.trimEnd() + '\n\n' + appendBody.trimStart();
    } else {
      ed.value = draft;
    }
    if (ed._azuMdHl) ed._azuMdHl.sync();
    if (state.edMode === 'blocks') renderLogBlocks();
    pushEditorSnapshot(true);
    syncLogDirty();
    updateLivePreview(true);
    toast(azuT('vls.imported_commit_draft_s_auto_grouped', { p1: res.commit_count || 0 }, '已帶入 {p1} 筆 commit 草稿（已自動依 Conventional Commits 分類）'));
  } catch (err) { toast(err.message, true); }
  finally { setLoading(false); }
};

const _VLS_BG_FETCH_TTL_MS = 60 * 1000;
const _vlsBgFetchAt = new Map();
let _vlsBgFetchInFlight = '';
function _vlsScheduleBgGitFetch(opts) {
  const rootKey = String(state.root || '__default__');
  const force = Boolean(opts && opts.force);
  const lastAt = _vlsBgFetchAt.get(rootKey) || 0;
  if (!force && (Date.now() - lastAt) < _VLS_BG_FETCH_TTL_MS) return;
  if (_vlsBgFetchInFlight === rootKey) return;
  _vlsBgFetchInFlight = rootKey;
  api('/preflight/fetch', 'POST', {}).then((res) => {
    _vlsBgFetchAt.set(rootKey, Date.now());
    if (String(state.root || '__default__') !== rootKey) return;
    if (res && res.ok && res.changed && !state.dirty) {
      refreshState(false).catch(() => {});
    }
  }).catch(() => {}).finally(() => {
    if (_vlsBgFetchInFlight === rootKey) _vlsBgFetchInFlight = '';
  });
}
window._vlsScheduleBgGitFetch = _vlsScheduleBgGitFetch;

async function reloadCurrentStudioData(forceActiveReload, opts) {
  bumpEmbedSyncSeq();
  await refreshState(forceActiveReload);
  if (typeof window._reloadRealEmbedConfig === 'function') await window._reloadRealEmbedConfig();
  syncEmbedTabTarget(true);
  _vlsScheduleBgGitFetch({ force: Boolean(opts && opts.forceFetch) });
}

document.getElementById('refresh-btn').onclick = () => reloadCurrentStudioData(!state.dirty, { forceFetch: true });

const reloadLogBtn = document.getElementById('reload-log-btn');
if (reloadLogBtn) {
  reloadLogBtn.onclick = async () => {
    if (state.dirty) {
      const ok = await window.azuConfirm(azuT('vls.current_log_has_unsaved_changes_relo', '目前日誌有未儲存變更，重新載入將捨棄草稿，確定繼續？'), { title: azuT('vls.reload_current_log', '重新載入目前日誌'), confirmText: azuT('vls.reload', '重新載入'), cancelText: azuT('common.action.cancel', '取消'), danger: true });
      if (!ok) return;
    }
    await reloadCurrentStudioData(true);
    toast(azuT('vls.reloaded_current_log', '已重新載入目前日誌'));
  };
}



const _CORE_DET_KEYS = new Set(['version', 'status', 'date', 'description', 'discord_description', 'hidden']);
function parseDetailVal(raw) {
  const s = String(raw ?? '').trim();
  if (s === 'true') return true;
  if (s === 'false') return false;
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  if ((s.startsWith('[') && s.endsWith(']')) || (s.startsWith('{') && s.endsWith('}'))) {
    try { return JSON.parse(s); } catch {}
  }
  return s;
}
function formatDetailVal(val) {
  if (val === null || val === undefined) return '';
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}
function renderExtraDetailRows(detObj) {
  const mount = document.getElementById('det-extra-rows');
  const cnt = document.getElementById('det-extra-cnt');
  if (!mount) return;
  mount.innerHTML = '';
  const entries = Object.entries(detObj || {}).filter(([k]) => !_CORE_DET_KEYS.has(k));
  const updateExtraCount = () => {
    const n = mount.querySelectorAll('.det-kv-row').length;
    if (cnt) cnt.textContent = String(n);
    const exEl = document.getElementById('meta-sum-extra');
    if (exEl) {
      exEl.style.display = n > 0 ? 'inline-block' : 'none';
      if (n > 0) exEl.textContent = `+${n}`;
    }
  };
  const addRow = (k = '', v = '') => {
    const row = document.createElement('div');
    row.className = 'det-kv-row';
    row.innerHTML = `<input class="det-kv-k" style="width:36%;" placeholder="${azuT('vls.key_e_g_hidden_group', '鍵名 (例: hidden, group)')}" value="${esc(k)}" />` +
      `<input class="det-kv-v" style="flex:1;" placeholder="${azuT('vls.value_true_number_text', '值 (true / 數字 / 文字)')}" value="${esc(v)}" />` +
      `<button type="button" class="series-act det-kv-del" title="${azuT('vls.delete_this_key_value_pair', '刪除此鍵值')}">×</button>`;
    row.querySelector('.det-kv-k').oninput = () => syncLogDirty(true);
    row.querySelector('.det-kv-v').oninput = () => syncLogDirty(true);
    row.querySelector('.det-kv-del').onclick = () => { row.remove(); updateExtraCount(); syncLogDirty(true); };
    mount.appendChild(row);
    updateExtraCount();
  };
  entries.forEach(([k, v]) => addRow(k, formatDetailVal(v)));
  updateExtraCount();
  const addBtn = document.getElementById('det-add-kv-btn');
  if (addBtn) addBtn.onclick = () => { addRow('', ''); syncLogDirty(true); };
  const presetSel = document.getElementById('det-preset-sel');
  if (presetSel) {
    presetSel.onchange = () => {
      const raw = presetSel.value;
      presetSel.value = '';
      if (!raw) return;
      const [pk, pv] = raw.split('|');
      const existing = Array.from(mount.querySelectorAll('.det-kv-k')).find(inp => inp.value.trim() === pk);
      if (existing) { existing.focus(); return; }
      addRow(pk, pv ?? '');
      syncLogDirty(true);
    };
  }
}
function collectExtraDetailMap() {
  const out = {};
  document.querySelectorAll('#det-extra-rows .det-kv-row').forEach(row => {
    const k = (row.querySelector('.det-kv-k')?.value || '').trim();
    const v = row.querySelector('.det-kv-v')?.value ?? '';
    if (k && !_CORE_DET_KEYS.has(k)) out[k] = parseDetailVal(v);
  });
  return out;
}
(() => {
  const msb = document.getElementById('meta-strip-box');
  const msh = document.getElementById('meta-sum-hint');
  const syncMetaHint = () => {
    if (!msb || !msh) return;
    const lbl = msb.open ? azuT('common.shared.collapse', '收合') : azuT('common.shared.expand', '展開');
    setUiText(msh, lbl);
  };
  if (msb) {
    try { if (localStorage.getItem('azu_vls_meta_open') === '0') msb.open = false; } catch {}
    syncMetaHint();
    msb.addEventListener('toggle', () => {
      try { localStorage.setItem('azu_vls_meta_open', msb.open ? '1' : '0'); } catch {}
      syncMetaHint();
    });
    window.addEventListener('azu:langchange', () => {
  try { syncMetaHint(); } catch (_) {}
  try {
    const dlg = document.getElementById('preflightModal');
    if (dlg && dlg.open) {
      _pfRenderTermView(_pfActiveTermStep);
      const wrap = document.getElementById('pf-term-wrap');
      if (wrap) setPfTermCollapsed(wrap.classList.contains('collapsed'));
    }
  } catch (_) {}
});
  }
  const cb = document.getElementById('create-log-box');
  if (cb) {
    try {
      const saved = localStorage.getItem('azu_vls_create_open');
      if (saved === '0' || (saved === null && window.innerWidth <= 860)) cb.open = false;
    } catch {}
    cb.addEventListener('toggle', () => { try { localStorage.setItem('azu_vls_create_open', cb.open ? '1' : '0'); } catch {} });
  }
  const pvCol = document.getElementById('preview-col');
  const pvTabs = Array.from(document.querySelectorAll('[data-pv-tab]'));
  const pvPanes = Array.from(document.querySelectorAll('[data-pv-pane]'));
  window.setPreviewTab = function setPreviewTab(tab, persist = true) {
    const next = tab === 'discord' ? 'discord' : 'md';
    if (pvCol) pvCol.setAttribute('data-pv-active', next);
    pvTabs.forEach((b) => {
      const on = b.dataset.pvTab === next;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', String(on));
    });
    pvPanes.forEach((p) => p.classList.toggle('active', p.dataset.pvPane === next));
    const tocWrap = document.getElementById('toc-wrap');
    if (next !== 'md' && tocWrap) tocWrap.classList.remove('open');
    if (persist) {
      try { localStorage.setItem('azu_vls_pv_tab', next); } catch {}
    }
  };
  if (pvTabs.length) {
    pvTabs.forEach((b) => b.addEventListener('click', () => window.setPreviewTab(b.dataset.pvTab, true)));
    let initPvTab = 'md';
    try {
      const savedPv = localStorage.getItem('azu_vls_pv_tab');
      if (savedPv === 'discord' || savedPv === 'md') initPvTab = savedPv;
    } catch {}
    window.setPreviewTab(initPvTab, false);
  }
  const lb = document.getElementById('logs-list');
  if (lb) {
    lb.addEventListener('toggle', (e) => {
      const det = e.target;
      if (det && det.matches && det.matches('details.series-group[data-series-key]')) {
        try {
          const cur = JSON.parse(sessionStorage.getItem('azu_vls_series_open') || '{}');
          cur[det.dataset.seriesKey] = det.open;
          sessionStorage.setItem('azu_vls_series_open', JSON.stringify(cur));
        } catch {}
      }
    }, true);
  }
})();

(async () => {
  if (window.azuPageLoading) window.azuPageLoading(true, azuT('vls.loading_version_log_studio', '正在載入版本與發版日誌工作台'));
  try {
    await Promise.all([loadManagedProjects(), refreshState()]);
  } finally {
    if (window.azuPageLoading) window.azuPageLoading(false);
  }
  // Load secondary path picker, background git fetch & first log asynchronously without blocking the main page mask
  refreshPathPicker('').catch(() => {});
  _vlsScheduleBgGitFetch({ force: false });
  if (!state.activeVer && state.data && Array.isArray(state.data.logs) && state.data.logs.length) {
    openLog(state.data.logs[0].version).catch(() => {});
  }

  // Unified Discord Embed 3rd tab + real config preview sync
  async function loadRealEmbedConfig() {
    try {
      const data = await window.azuFetch('/api/config', { label: false, silent: true });
      const raw = data && data.config;
      if (!raw) return;
      _embedRawCfg = raw;
      try {
        const _tokHdr = (typeof TOKEN === 'string' && TOKEN && TOKEN !== ('__STUDIO_' + 'TOKEN__')) ? { 'X-Studio-Token': TOKEN } : {};
        const cd = await window.azuFetch('/api/repo-context', {
          method: 'POST', headers: _tokHdr, body: { target_dir: state.root || '' }, label: false, silent: true,
        });
        if (cd && cd.context) _repoCtx = cd.context;
      } catch {
        _repoCtx = null;
      }
      const dcTabBtn = document.getElementById('pv-tab-dc');
      const pvTabWrap = document.querySelector('.preview-tabs');
      if (dcTabBtn) {
        const showDc = !(_repoCtx && _repoCtx.has_discord_workflow === false);
        dcTabBtn.style.display = showDc ? '' : 'none';
        if (pvTabWrap) pvTabWrap.classList.toggle('single-tab', !showDc);
        if (!showDc && typeof window.setPreviewTab === 'function') window.setPreviewTab('md', false);
      }
      const locked = ((_repoCtx && _repoCtx.repo) || data.locked_repo || '').toLowerCase();
      const ovs = raw.repo_overrides || {};
      let ov = null;
      for (const [k, v] of Object.entries(ovs)) {
        if (k.toLowerCase() === locked || k.toLowerCase() === locked.split('/').pop()) { ov = v; break; }
      }
      _embedCfg = {
        default_color: (ov && ov.default_color) || raw.default_color || '#44D4BE',
        colors: { ...(raw.colors || {}), ...((ov && ov.colors) || {}) },
        layout: { ...(raw.layout || {}), ...((ov && ov.layout) || {}) },
      };
      if (state.palette) Object.assign(state.palette, _embedCfg.colors);
      if (typeof updateLivePreview === 'function') updateLivePreview(false);
    } catch {}
  }
  window._reloadRealEmbedConfig = loadRealEmbedConfig;
  loadRealEmbedConfig();
  window.addEventListener('message', (ev) => {
    const d = ev && ev.data;
    if (!d) return;
    if (d.type === 'azu-embed-config-saved') {
      loadRealEmbedConfig();
    } else if (d.type === 'azu-switch-tab' && d.tab) {
      if (typeof activateModeTab === 'function') activateModeTab(d.tab);
    } else if (d.type === 'azu-vls-switch-tab') {
      activateModeTab(d.tab || 'workspace');
    } else if (d.type === 'azu-workflow-saved') {
      loadRealEmbedConfig();
      const emb = document.getElementById('embed-tab-iframe');
      if (emb && emb.contentWindow) {
        try { emb.contentWindow.postMessage({ type: 'azu-refresh-context', target_dir: state.root || '', version: state.activeVer || '' }, '*'); } catch {}
      }
    }
  });
  let activeSideTab = (() => {
    try { return sessionStorage.getItem('azu_vls_side_tab') === 'items' ? 'items' : 'logs'; } catch { return 'logs'; }
  })();
  function activateSidebarTab(st) {
    activeSideTab = (st === 'items') ? 'items' : 'logs';
    try { sessionStorage.setItem('azu_vls_side_tab', activeSideTab); } catch {}
    document.querySelectorAll('.side-tabs .side-tab[data-side-tab]').forEach((b) => {
      b.classList.toggle('active', b.dataset.sideTab === activeSideTab);
    });
    ['logs', 'items'].forEach((k) => {
      const p = document.getElementById('pane-' + k);
      if (p) p.classList.toggle('active', k === activeSideTab);
    });
  }
  document.querySelectorAll('.side-tabs .side-tab[data-side-tab]').forEach((btn) => {
    btn.addEventListener('click', () => activateSidebarTab(btn.dataset.sideTab));
  });
  activateSidebarTab(activeSideTab);

  function activateModeTab(t) {
    let mode = t;
    if (t === 'logs' || t === 'items') {
      activateSidebarTab(t);
      mode = 'workspace';
    }
    if (!IS_HOSTED && (mode === 'embed' || mode === 'workflow')) {
      toast(azuT('vls.unavailable_in_standalone_mode_launc', '獨立模式不支援此分頁，請從 Hub 開啟以使用 Embed Studio 與 Workflow 設定'), true);
      mode = 'workspace';
    }
    if (mode !== 'embed' && mode !== 'workflow') mode = 'workspace';
    document.querySelectorAll('.mode-tabs .tab[data-tab]').forEach((b) => b.classList.toggle('active', b.dataset.tab === mode));
    const guideBtn = document.getElementById('openGuideBtn');
    if (guideBtn) guideBtn.dataset.guideSection = (mode === 'embed') ? '2.' : (mode === 'workflow') ? '3.' : '1.';
    const isFull = (mode === 'embed' || mode === 'workflow');
    const bodyEl = document.getElementById('studio-body');
    const actEl = document.getElementById('mode-layout-actions');
    if (bodyEl) bodyEl.classList.toggle('full-pane-mode', isFull);
    if (actEl) actEl.style.display = isFull ? 'none' : 'inline-flex';
    if (!isFull) activateSidebarTab(activeSideTab);
    const embPane = document.getElementById('full-embed-pane');
    const wfPane = document.getElementById('full-workflow-pane');
    if (embPane) embPane.classList.toggle('active', mode === 'embed');
    if (wfPane) wfPane.classList.toggle('active', mode === 'workflow');

    if (mode === 'embed') {
      const ifr = document.getElementById('embed-tab-iframe');
      if (ifr && !ifr.dataset.loaded) {
        const targetDir = state.root || '';
        ifr.dataset.loaded = '1';
        ifr.dataset.loadedTarget = targetDir;
        ifr.dataset.syncedSeq = String(_embedSyncSeq);
        ifr.dataset.syncedVer = state.activeVer || '';
        ifr.src = '/embed-studio?embedded_tab=1&target=' + encodeURIComponent(targetDir);
        ifr.addEventListener('load', () => {
          try {
            if (window.azuGetLang) ifr.contentWindow.postMessage({ type: 'azu-lang', lang: window.azuGetLang() }, '*');
          } catch {}
          syncEmbedTabTarget(true);
        });
      } else {
        syncEmbedTabTarget(false);
      }
    } else if (mode === 'workflow') {
      const wfr = document.getElementById('workflow-tab-iframe');
      if (wfr && (!wfr.dataset.loaded || wfr.dataset.loadedTarget !== (state.root || ''))) {
        wfr.dataset.loaded = '1';
        wfr.src = '/wizard?embedded_tab=1&locked_repo=1&target=' + encodeURIComponent(state.root || '');
        wfr.dataset.loadedTarget = state.root || '';
      }
    }
  }
  document.querySelectorAll('.mode-tabs .tab[data-tab]').forEach((btn) => {
    btn.addEventListener('click', () => activateModeTab(btn.dataset.tab));
  });

  // Sidebar & Preview collapse toggles + draggable splitters (persisted in localStorage)
  const bodyEl = document.getElementById('studio-body');
  const splitEl = document.querySelector('.split');
  const sideBtn = document.getElementById('toggle-side-btn');
  const sideInlineCollapseBtn = document.getElementById('side-collapse-btn');
  const sideInlineExpandBtn = document.getElementById('side-expand-inline-btn');
  const pvBtn = document.getElementById('toggle-pv-btn');
  const syncVerBtn = document.getElementById('det-sync-ver-btn');
  if (syncVerBtn) {
    syncVerBtn.onclick = () => {
      if (state.activeVer) {
        if (typeof window._vlsSetDetVersionParts === 'function') window._vlsSetDetVersionParts(state.activeVer);
        else {
          const inp = document.getElementById('det-version');
          if (inp) inp.value = state.activeVer;
        }
        syncLogDirty(true);
        updateLivePreview(false);
      }
    };
  }
  const sideCtrl = window.azuBindCollapse && bodyEl ? window.azuBindCollapse({
    target: bodyEl,
    className: 'side-collapsed',
    storageKey: 'azu_vls_side_collapsed',
    toggleBtn: sideBtn,
    collapseBtn: sideInlineCollapseBtn,
    expandBtn: sideInlineExpandBtn,
    labelOpen: azuT('common.shared.hide_sidebar', '收合側欄'),
    labelClosed: azuT('common.shared.show_sidebar', '展開側欄'),
  }) : null;
  if (window.azuBindCollapse && splitEl) {
    window.azuBindCollapse({
      target: splitEl,
      className: 'pv-collapsed',
      storageKey: 'azu_vls_pv_collapsed',
      toggleBtn: pvBtn,
      labelOpen: azuT('common.shared.hide_preview', '收合預覽'),
      labelClosed: azuT('vls.show_preview', '展開預覽'),
    });
    if (pvBtn) {
      pvBtn.addEventListener('click', () => {
        if (!splitEl.classList.contains('pv-collapsed') && _previewMdDirty) {
          updateLivePreview(false);
        }
      });
    }
  }
  window._revealLogsSidebar = () => {
    activateModeTab('workspace');
    activateSidebarTab('logs');
    if (sideCtrl) sideCtrl.setCollapsed(false);
  };
  window._revealTrackingSidebar = () => {
    activateModeTab('workspace');
    activateSidebarTab('items');
    if (sideCtrl) sideCtrl.setCollapsed(false);
  };
  if (window.azuBindSplitter && bodyEl && splitEl) {
    window.azuBindSplitter({
      handle: document.getElementById('body-splitter'),
      target: bodyEl,
      measureEl: document.getElementById('studio-sidebar'),
      cssVar: '--vls-side-w',
      side: 'left', min: 220, max: 560, defaultValue: '340px',
      storageKey: 'azu_vls_side_w',
    });
    window.azuBindSplitter({
      handle: document.getElementById('split-resizer'),
      target: splitEl,
      measureEl: document.getElementById('preview-col'),
      cssVar: '--vls-pv-w',
      side: 'right', min: 260, max: 960, defaultValue: '48%',
      storageKey: 'azu_vls_pv_w',
    });
  }

})();

const _morePresetsBtn = document.getElementById('more-presets-btn');
if (_morePresetsBtn) {
  _morePresetsBtn.onclick = () => {
    document.getElementById('studio-more-wrap')?.classList.remove('open');
    if (typeof toggleSectionPresetsPanel === 'function') toggleSectionPresetsPanel(true);
  };
}
const _gotoSnapBtn = document.getElementById('goto-snap-btn');
if (_gotoSnapBtn) {
  _gotoSnapBtn.onclick = () => {
    if (typeof window._revealTrackingSidebar === 'function') window._revealTrackingSidebar();
    const inp = document.getElementById('snap-tag-input');
    if (inp) { inp.focus(); inp.select(); }
  };
}
['det-ver-prefix', 'det-ver-core', 'det-ver-suffix'].forEach((id) => {
  const el = document.getElementById(id);
  if (!el) return;
  el.addEventListener('keydown', (e) => {
    if (_isPlainEnter(e)) {
      e.preventDefault();
      document.getElementById('rename-log-btn')?.click();
    }
  });
});
document.addEventListener('keydown', (e) => {
  if (_isComposing(e)) return;
  const mod = e.ctrlKey || e.metaKey;
  if (!mod || e.altKey) return;
  const k = String(e.key || '').toLowerCase();
  const active = document.activeElement;
  const tag = (active && active.tagName || '').toUpperCase();
  const inText = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (active && active.isContentEditable);
  const bodyEl = document.getElementById('studio-body');
  if (!bodyEl || bodyEl.classList.contains('full-pane-mode')) return;
  if (document.querySelector('.azu-diff-backdrop, dialog[open], .guide-backdrop.open')) return;

  // Unified Undo / Redo for both Raw mode (#log-editor / non-text focus) and Block View (excludes quick-add drafts & unrelated sidebar/meta inputs)
  if (k === 'z' || (k === 'y' && !e.shiftKey)) {
    const isRawEditor = active === logEditorEl || Boolean(active && active.closest && active.closest('.azu-cm6-host'));
    const isBlockField = Boolean(state.edMode === 'blocks' && active && active.closest && active.closest('#log-blocks-wrap'));
    if (isRawEditor || isBlockField || !inText) {
      e.preventDefault();
      if (k === 'z' && !e.shiftKey) applyEditorStep(-1);
      else applyEditorStep(1);
      return;
    }
  }

  if (k === 'b' && (e.shiftKey || !inText)) {
    e.preventDefault();
    document.getElementById('toggle-side-btn')?.click();
  } else if ((e.key === '\\' || e.code === 'Backslash') && !e.shiftKey) {
    e.preventDefault();
    document.getElementById('toggle-pv-btn')?.click();
  } else if (k === 'm' && e.shiftKey) {
    e.preventDefault();
    const msb = document.getElementById('meta-strip-box');
    if (msb) msb.open = !msb.open;
  }
});
let _lastBuildRun = null;

function renderBuildActions() {
  const wrap = document.getElementById('build-action-wrap');
  const btn = document.getElementById('build-action-btn');
  const lbl = document.getElementById('build-action-label');
  const menu = document.getElementById('build-action-menu');
  if (!wrap || !btn || !menu) return;
  const actions = (state.data && Array.isArray(state.data.build_actions)) ? state.data.build_actions : [];
  if (!actions.length) {
    wrap.style.display = 'none';
    menu.innerHTML = '';
    return;
  }
  wrap.style.display = '';
  const singleDirect = actions.length === 1 && !(actions[0].modes && actions[0].modes.length);
  lbl.textContent = singleDirect ? azuT('vls.run_build_direct', '執行建置') : azuT('vls.run_build', '執行建置 ▾');
  btn.title = actions[0].desc || azuT('vls.run_registered_build_command_for_thi', '執行此專案註冊的建置指令');
  if (singleDirect) {
    menu.innerHTML = '';
    menu.style.display = 'none';
    wrap.classList.remove('open');
    btn.setAttribute('aria-expanded', 'false');
    btn.onclick = (e) => {
      if (e && typeof e.stopImmediatePropagation === 'function') e.stopImmediatePropagation();
      wrap.classList.remove('open');
      runBuildAction(actions[0].id, '');
    };
    return;
  }
  menu.style.display = '';
  btn.onclick = null;
  if (window.azuBindDropdownMenu) window.azuBindDropdownMenu(wrap, btn);
  const rows = [];
  for (const act of actions) {
    const modes = Array.isArray(act.modes) ? act.modes : [];
    if (modes.length) {
      for (const m of modes) {
        const prefixHtml = actions.length > 1 ? `<span>${esc(act.label)}</span><span> · </span>` : '';
        const suffixHtml = m.value === act.default_mode ? ` <span>${esc(azuT('vls.default_paren', '(預設)'))}</span>` : '';
        rows.push(`<button class="btn" type="button" data-build-id="${esc(act.id)}" data-build-mode="${esc(m.value)}" title="${esc(act.desc || act.label)}">${prefixHtml}<span>${esc(m.label)}</span>${suffixHtml}</button>`);
      }
    } else {
      rows.push(`<button class="btn" type="button" data-build-id="${esc(act.id)}" data-build-mode="" title="${esc(act.desc || act.label)}"><span>${esc(act.label)}</span></button>`);
    }
  }
  menu.innerHTML = rows.join('');
  menu.querySelectorAll('button[data-build-id]').forEach(b => {
    b.onclick = () => {
      wrap.classList.remove('open');
      runBuildAction(b.dataset.buildId, b.dataset.buildMode || '');
    };
  });
}

async function runBuildAction(actionId, mode) {
  const btn = document.getElementById('build-action-btn');
  const rerunBtn = document.getElementById('build-output-rerun');
  const dlg = document.getElementById('build-output-dialog');
  const badge = document.getElementById('build-output-badge');
  const title = document.getElementById('build-output-title');
  const meta = document.getElementById('build-output-meta');
  const cmdEl = document.getElementById('build-output-cmd');
  const logEl = document.getElementById('build-output-log');
  _lastBuildRun = { actionId, mode };
  if (btn) btn.disabled = true;
  if (rerunBtn) rerunBtn.disabled = true;
  const actObj = ((state.data && state.data.build_actions) || []).find(a => a.id === actionId);
  if (badge) { badge.className = 'pill warn'; badge.textContent = azuT('common.shared.running', '執行中…'); }
  if (title) title.textContent = (actObj && actObj.label) || azuT('vls.build_output', '建置輸出');
  if (meta) meta.textContent = `${mode ? `[${mode}] ` : ''}0.0s`;
  if (cmdEl) cmdEl.textContent = '$ ...';
  if (logEl) logEl.textContent = azuT('vls.starting_build_process', '正在啟動建置程序…');
  if (dlg && typeof dlg.showModal === 'function' && !dlg.open) dlg.showModal();
  try {
    const start = await api('/run-action', 'POST', { action_id: actionId, mode: mode || '', async: true });
    if (!start || start.error) throw new Error((start && start.error) || azuT('vls.build_failed', '建置失敗'));
    if (title && start.label) title.textContent = start.label;
    if (cmdEl && start.command) cmdEl.textContent = `$ ${start.command}`;
    let st = null;
    if (!start.job_id) {
      const combined = [start.stdout || '', start.stderr ? `\n--- stderr ---\n${start.stderr}` : ''].join('').trim();
      st = { ok: Boolean(start.ok), returncode: start.returncode, duration_sec: start.duration_sec || 0, mode: start.mode || mode || '', output: combined, done: true };
      if (meta) meta.textContent = `${st.mode ? `[${st.mode}] ` : ''}${st.duration_sec}s`;
      if (logEl) logEl.textContent = st.output || azuT('vls.no_output', '(無輸出)');
    } else {
      while (true) {
        await new Promise(r => setTimeout(r, 350));
        st = await api('/action-status?job_id=' + encodeURIComponent(start.job_id));
        if (!st || st.error) throw new Error((st && st.error) || azuT('vls.build_failed', '建置失敗'));
        if (meta) meta.textContent = `${st.mode ? `[${st.mode}] ` : ''}${st.duration_sec}s`;
        if (logEl) {
          const atBottom = (logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight) < 40;
          logEl.textContent = (st.output || '').trim() || azuT('vls.running_3', '正在執行中…');
          if (atBottom) logEl.scrollTop = logEl.scrollHeight;
        }
        if (st.done) break;
      }
    }
    if (badge) {
      badge.className = 'pill ' + (st.ok ? 'ok' : 'err');
      badge.textContent = st.ok ? 'OK' : `EXIT ${st.returncode}`;
    }
    if (logEl && !(st.output || '').trim()) logEl.textContent = azuT('vls.no_output', '(無輸出)');
    toast(st.ok ? azuT('vls.build_completed', '建置完成') : azuT('vls.build_failed', '建置失敗'), !st.ok);
    await refreshState();
  } catch (e) {
    if (badge) { badge.className = 'pill err'; badge.textContent = 'ERROR'; }
    if (logEl) logEl.textContent = e.message || azuT('vls.build_failed', '建置失敗');
    toast(e.message || azuT('vls.build_failed', '建置失敗'), true);
  } finally {
    if (btn) btn.disabled = false;
    if (rerunBtn) rerunBtn.disabled = false;
  }
}

document.getElementById('build-output-close')?.addEventListener('click', () => document.getElementById('build-output-dialog')?.close());
document.getElementById('build-output-close-x')?.addEventListener('click', () => document.getElementById('build-output-dialog')?.close());
document.getElementById('build-output-dialog')?.addEventListener('click', (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });
document.getElementById('build-output-rerun')?.addEventListener('click', () => {
  if (_lastBuildRun) runBuildAction(_lastBuildRun.actionId, _lastBuildRun.mode);
});

if (window.azuBindDropdownMenu) {
  window.azuBindDropdownMenu(document.getElementById('studio-more-wrap'), document.getElementById('studio-more-btn'));
  window.azuBindDropdownMenu(document.getElementById('ed-more-wrap'), document.getElementById('ed-more-btn'));
}
if (typeof window.azuOnActiveRepo === 'function') {
  window.azuOnActiveRepo((dir) => {
    if (typeof window._vlsSwitchProject === 'function') {
      window._vlsSwitchProject(dir, { notifyHub: false });
    }
  });
}
