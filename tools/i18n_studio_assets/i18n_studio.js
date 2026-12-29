window.azuRegisterPageMessages([
  ["復原", "Undo"],
  ["重做", "Redo"],
  ["復原 (Ctrl+Z)", "Undo (Ctrl+Z)"],
  ["重做 (Ctrl+Shift+Z / Ctrl+Y)", "Redo (Ctrl+Shift+Z / Ctrl+Y)"],
  ["這個詞條要顯示哪個語言版本？", "Which language should this entry display?"],
  ["保留這個詞條，命中此規則時顯示所選語言。", "Keep the entry and use the selected language when this rule matches."],
  ["採用中文版", "Use Chinese"],
  ["採用英文版", "Use English"],
  ["使用元件內建的英文預設值。", "Use the component’s English default."],
  ["取消", "Cancel"],
  ["固定英文", "Fixed English"],
  ["沒有符合的項目", "No entries"],
  ["請填寫未使用的鍵名。", "Choose a unique, nonempty key."],
  ["採用的預設版本需要有內容。", "The selected default needs a value."],
  ["目標專案", "Target Project"],
  ["留空使用 AzuWorkflows 內建詞庫，或選擇外部專案資料夾…", "Leave blank for AzuWorkflows built-in dictionary, or pick an external project folder…"],
  ["瀏覽", "Browse"],
  ["載入專案", "Load Project"],
  ["切回內建", "Reset to Built-in"],
  ["尚有未儲存的修改，確定要切換專案並捨棄目前的變更嗎？", "You have unsaved changes. Switch project and discard them?"],
]);

const state = {
  packs: { shared_ui_zh: {}, zh_to_en: {}, zh_to_en_patterns: [] },
  tab: 'zh_to_en',
  enToLang: 'zh',
  sharedUiLang: 'zh',
  onlyEmpty: false,
  query: '',
  tracker: null,
  targetDir: '',
  projectMode: 'azu_packs',
  packsPath: 'tools/i18n_packs.json',
  renderChunkSize: 80,
  renderLimit: 80,
  _filteredRows: [],
  auditOpen: false,
  auditHasScanned: false,
  auditTab: 'missing',
  auditSummary: null,
  missingItems: [],
  unusedItems: [],
  unusedSet: new Set(),
  unusedRenderLimit: 80,
};

function apiUrl(base) {
  return state.targetDir ? `${base}?target_dir=${encodeURIComponent(state.targetDir)}` : base;
}

function isExternalTableMode() {
  return state.projectMode === 'phrase_table_js' || state.projectMode === 'phrase_table_json' || state.projectMode === 'locales_json_dir';
}

function syncProjectModeUi() {
  const isPhrase = isExternalTableMode();
  const polWrap = byId('unifiedPolicyWrap');
  if (polWrap) polWrap.style.display = isPhrase ? 'none' : 'flex';
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    const t = btn.dataset.tab;
    if (t !== 'zh_to_en') btn.style.display = isPhrase ? 'none' : '';
  });
  if (isPhrase && state.tab !== 'zh_to_en') setActiveTab('zh_to_en');
  const pill = byId('projectModePill');
  if (pill) {
    pill.textContent = state.packsPath || 'tools/i18n_packs.json';
    pill.className = 'azu-pill ' + (isPhrase ? 'warn' : 'ok');
  }
  const resetBtn = byId('resetTargetBtn');
  if (resetBtn) resetBtn.style.display = state.targetDir ? '' : 'none';
}

function esc(s) { return window.azuEsc(s); }
function toast(msg, isErr) { if (window.azuToast) window.azuToast(msg, Boolean(isErr)); }

function getSnapshot() {
  return JSON.stringify(state.packs);
}
function syncDirty() {
  if (!state.tracker && window.AzuSaveGuard) {
    state.tracker = window.AzuSaveGuard.createTracker({
      getSnapshot,
      onDirtyChange: (d) => {
        const pill = document.getElementById('dirtyPill');
        if (pill) pill.classList.toggle('show', !!d);
      },
    });
  }
  if (state.tracker) state.tracker.sync();
}

const byId = id => document.getElementById(id);
const historyLimit = 60;
const undoStack = [];
const redoStack = [];
let loading = true;

function refreshEditor(rebuild) {
  byId('undoBtn').disabled = !undoStack.length || loading;
  byId('redoBtn').disabled = !redoStack.length || loading;
  if (rebuild) syncPolicyUi();
  renderTable();
  syncDirty();
  runTester();
}

function changeDraft(edit, rebuild = true) {
  if (loading) return;
  const before = getSnapshot();
  edit();
  if (before === getSnapshot()) return;
  undoStack.push(before);
  if (undoStack.length > historyLimit) undoStack.shift();
  redoStack.length = 0;
  refreshEditor(rebuild);
}

function stepHistory(from, to) {
  if (!from.length || loading) return;
  to.push(getSnapshot());
  state.packs = JSON.parse(from.pop());
  refreshEditor(true);
}

let _lastTesterMatch = null;
function activePackTab() {
  if (state.tab === 'shared_ui') return 'shared_ui_' + (state.sharedUiLang || 'zh');
  if (state.tab === 'en_to_lang') return 'en_to_' + (state.enToLang || 'zh');
  return state.tab;
}
function setActiveTab(tab) {
  state.tab = tab;
  document.querySelectorAll('.tab-btn').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
}
function focusRowValue(key) {
  const kStr = String(key);
  if (Array.isArray(state._filteredRows)) {
    const idx = state._filteredRows.findIndex((r) => String(r.key) === kStr);
    if (idx >= state.renderLimit) {
      state.renderLimit = idx + state.renderChunkSize;
      renderTable({ keepLimit: true, keepScroll: true });
    }
  }
  const body = byId('dictBody');
  const rows = body ? Array.from(body.querySelectorAll('tr[data-key]')) : [];
  const targetTr = rows.find(tr => tr.dataset.key === kStr);
  if (targetTr) {
    if (typeof window.azuScrollCardIntoView === 'function') {
      window.azuScrollCardIntoView(null, targetTr, { align: 'center', padTop: 12, sync: true });
    } else {
      targetTr.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
    targetTr.classList.remove('row-flash');
    void targetTr.offsetWidth;
    targetTr.classList.add('row-flash');
    const inp = targetTr.querySelector('.in-v') || targetTr.querySelector('.in-k');
    if (inp) inp.focus({ preventScroll: true });
  }
}
function locateMatchedRow(hit) {
  if (!hit) return;
  let targetTab = hit.tab;
  if (targetTab && targetTab.startsWith('shared_ui_')) {
    state.sharedUiLang = targetTab.slice(10) || 'zh';
    targetTab = 'shared_ui';
  } else if (targetTab && targetTab.startsWith('en_to_')) {
    state.enToLang = targetTab.slice(6) || 'zh';
    targetTab = 'en_to_lang';
  }
  if (state.tab !== targetTab) setActiveTab(targetTab);
  if (state.query) {
    state.query = '';
    const si = byId('searchInput');
    if (si) si.value = '';
  }
  renderTable();
  focusRowValue(hit.key);
}

function runTester(autoLocate = false) {
  const raw = byId('testerInput').value.trim();
  const out = byId('testerOut');
  const locBtn = byId('testerLocateBtn');
  _lastTesterMatch = null;
  if (locBtn) locBtn.disabled = true;
  if (!raw) { out.textContent = '—'; return; }

  const zh2en = state.packs.zh_to_en || {};
  const pats = state.packs.zh_to_en_patterns || [];
  const low = raw.toLowerCase();

  // 1. Forward lookup (ZH -> EN via exact, prefix, regex)
  if (Object.hasOwn(zh2en, raw)) {
    const val = zh2en[raw];
    _lastTesterMatch = { tab: 'zh_to_en', key: raw };
    out.textContent = `[exact] ${val || raw + ' (ZH fallback)'}`;
  } else {
    const pref = raw.match(/^(\[\d+\]\s+)(.+)$/);
    if (pref && Object.hasOwn(zh2en, pref[2])) {
      _lastTesterMatch = { tab: 'zh_to_en', key: pref[2] };
      out.textContent = `[prefix] ${pref[1]}${zh2en[pref[2]] || pref[2]}`;
    } else {
      for (let i = 0; i < pats.length; i++) {
        try {
          const re = new RegExp(pats[i][0]);
          if (re.test(raw)) {
            _lastTesterMatch = { tab: 'zh_to_en_patterns', key: i };
            out.textContent = `[regex] ${pats[i][1] ? raw.replace(re, pats[i][1]) : raw + ' (ZH fallback)'}`;
            break;
          }
        } catch (_) {}
      }
    }
  }

  // 2. Reverse lookup (EN -> ZH in zh_to_en, shared_ui_zh, shared_ui_ja)
  if (!_lastTesterMatch) {
    for (const [k, v] of Object.entries(zh2en)) {
      if (String(v || '').trim().toLowerCase() === low) {
        _lastTesterMatch = { tab: 'zh_to_en', key: k };
        out.textContent = `[EN -> ZH] ${k}`;
        break;
      }
    }
  }
  if (!_lastTesterMatch) {
    for (const [k, v] of Object.entries(zh2en)) {
      if (k.toLowerCase().includes(low) || String(v || '').toLowerCase().includes(low)) {
        _lastTesterMatch = { tab: 'zh_to_en', key: k };
        out.textContent = `[partial] ${k} -> ${v || '(blank -> ZH)'}`;
        break;
      }
    }
  }
  if (!_lastTesterMatch) {
    const packKeys = Object.keys(state.packs || {});
    const enToTabs = packKeys.filter(k => k.startsWith('en_to_'));
    const sharedTabs = packKeys.filter(k => k.startsWith('shared_ui_'));
    const extraTabs = [...enToTabs, ...(sharedTabs.length ? sharedTabs : ['shared_ui_zh', 'shared_ui_ja'])];
    for (const tabName of extraTabs) {
      const obj = state.packs[tabName] || {};
      for (const [k, v] of Object.entries(obj)) {
        if (k.toLowerCase().includes(low) || String(v || '').toLowerCase().includes(low)) {
          _lastTesterMatch = { tab: tabName, key: k };
          out.textContent = `[${tabName}] ${k} -> ${v || '(blank)'}`;
          break;
        }
      }
      if (_lastTesterMatch) break;
    }
  }
  if (!_lastTesterMatch) {
    out.textContent = `[unmatched] ${raw}`;
  } else {
    if (locBtn) locBtn.disabled = false;
    if (autoLocate === true) locateMatchedRow(_lastTesterMatch);
  }
}

const patternTab = 'zh_to_en_patterns';
function groupFor(tab) {
  return tab === 'zh_to_en' ? 'phrases' : 'shared';
}
function getChoice(tab, key) {
  if (!tab || tab.startsWith('en_to_')) return null;
  if (tab === patternTab) return state.packs[tab][key][2];
  const choices = state.packs.display_defaults?.[groupFor(tab)] || {};
  return Object.hasOwn(choices, key) ? choices[key] : null;
}
function setChoice(tab, key, lang) {
  if (!tab || tab.startsWith('en_to_')) return;
  if (tab === patternTab) {
    // Replace the array as well as the tuple to invalidate the regex cache.
    state.packs[tab] = state.packs[tab].map((row, i) => {
      if (i !== key) return row;
      return lang ? [row[0], row[1], lang] : row.slice(0, 2);
    });
    return;
  }
  const group = groupFor(tab);
  const defaults = state.packs.display_defaults ||= {};
  const choices = defaults[group] ||= {};
  if (lang) Object.defineProperty(choices, key, {value: lang, enumerable: true, configurable: true, writable: true});
  else delete choices[key];
  if (!Object.keys(choices).length) delete defaults[group];
  if (!Object.keys(defaults).length) delete state.packs.display_defaults;
}

let pendingChoice;
function chooseDefault(tab, key) {
  const dialog = byId('defaultDialog');
  const shared = groupFor(tab) === 'shared' && tab !== patternTab;
  const row = tab === patternTab ? state.packs[tab][key] : [key, state.packs[tab][key]];
  const chinese = shared ? state.packs.shared_ui_zh?.[key] : row[0];
  const english = shared ? null : row[1];
  byId('defaultKey').textContent = row[0];
  byId('zhPreview').textContent = chinese || '—';
  byId('enPreview').textContent = english || '';
  byId('sharedEnglishHint').hidden = !shared;
  byId('keepZh').disabled = !chinese;
  byId('keepEn').disabled = !shared && !english;
  pendingChoice = {tab, key};
  dialog.showModal();
}
function finishChoice(lang) {
  const pending = pendingChoice;
  if (!pending) return;
  byId('defaultDialog').close();
  if (!lang) return;
  changeDraft(() => setChoice(pending.tab, pending.key, lang));
  const row = [...byId('dictBody').rows].find(r => r.dataset.key === String(pending.key));
  row?.querySelector('.btn-del')?.focus();
}

function renderToolFilterBar() {
  const bar = byId('toolFilterBar');
  if (!bar) return;
  const tgs = state.toolGroups || [];
  if (state.tab !== 'zh_to_en' || !tgs.length) {
    bar.style.display = 'none';
    return;
  }
  bar.style.display = 'flex';
  const curTg = state.toolGroup || 'all';
  const allKeys = Object.keys((state.packs && state.packs.zh_to_en) || {});
  const counts = { all: allKeys.length };
  for (const k of allKeys) {
    const gs = (state.toolIndex && state.toolIndex[k]) || ['other'];
    for (const g of gs) counts[g] = (counts[g] || 0) + 1;
  }
  const pills = [{ id: 'all', label: '全部' }, ...tgs].filter(g => g.id === 'all' || (counts[g.id] || 0) > 0);
  bar.innerHTML = pills.map(g =>
    `<button type="button" class="tool-pill${curTg === g.id ? ' active' : ''}" data-tg="${esc(g.id)}"><span>${esc(g.label)}</span><span class="cnt">(${counts[g.id] || 0})</span></button>`
  ).join('');
  bar.querySelectorAll('.tool-pill').forEach(btn => {
    btn.onclick = () => { const next = btn.dataset.tg || 'all'; state.toolGroup = (next !== 'all' && state.toolGroup === next) ? 'all' : next; renderTable(); };
  });
}

function _buildTableRowHtml(row) {
  const { key, source, value, isCustomPair, lLang, rLang, isEnTo, tab, isUnused } = row;
  const mode = isEnTo ? null : getChoice(tab, key);
  const hasSrc = Boolean(String(source || '').trim());
  const hasVal = Boolean(String(value || '').trim());
  const srcTag = isCustomPair ? lLang.toUpperCase() : '繁中';
  const valTag = isCustomPair ? rLang.toUpperCase() : '英文';
  const fbLabel = mode
    ? (mode === 'zh' ? '固定繁中' : (mode === 'en' ? '固定英文' : `固定 ${mode.toUpperCase()}`))
    : (hasSrc && hasVal ? '雙語' : (isEnTo ? '缺譯文' : (hasSrc ? `僅${srcTag}` : `僅${valTag}`)));
  const fbCls = mode ? 'single' : (hasSrc && hasVal ? 'bi' : 'single');
  const action = mode ? 'Follow Switcher' : 'Pin Display Language';
  const actBtn = isEnTo ? '' : `<button type="button" class="azu-btn small btn-del" aria-label="${action}" title="${action}"><span data-svg="globe"></span></button>`;
  const rowCls = isUnused ? ' class="row-unused"' : (!hasVal ? ' class="row-missing"' : '');
  const orphanPill = isUnused ? '<span class="fb-pill err">孤兒</span>' : '';
  return `<tr data-key="${esc(key)}"${rowCls}>
      <td><input class="in-k" value="${esc(source)}"${isCustomPair && lLang !== 'zh' ? ' readonly title="基準鍵為繁中原文，請於右側編輯目標語系"' : ''}></td>
      <td><input class="in-v" value="${esc(value)}" placeholder="${isCustomPair ? esc(getFallbackHint(key, rLang)) : ''}"></td>
      <td><div class="row-actions">${orphanPill}<span class="fb-pill ${fbCls}">${fbLabel}</span>${actBtn}</div></td></tr>`;
}

function _syncLazyBar(renderedCount, totalCount) {
  const stEl = byId('lazyRenderStatus');
  const moreBtn = byId('loadMoreRowsBtn');
  const allBtn = byId('loadAllRowsBtn');
  const sentEl = byId('dictLoadSentinel');
  const hasMore = renderedCount < totalCount;
  if (stEl) {
    stEl.textContent = totalCount > state.renderChunkSize
      ? `顯示中：${renderedCount.toLocaleString()} / ${totalCount.toLocaleString()} 筆（分批捲動載入）`
      : `共 ${totalCount.toLocaleString()} 筆`;
  }
  if (moreBtn) moreBtn.style.display = hasMore ? '' : 'none';
  if (allBtn) allBtn.style.display = hasMore ? '' : 'none';
  if (sentEl) {
    sentEl.style.display = hasMore ? '' : 'none';
    if (hasMore) sentEl.textContent = `往下捲動自動載入下一批（剩餘 ${(totalCount - renderedCount).toLocaleString()} 筆）…`;
  }
}

function appendNextRowsChunk(loadAll = false) {
  const list = state._filteredRows || [];
  if (state.renderLimit >= list.length) return;
  const prev = state.renderLimit;
  state.renderLimit = loadAll ? list.length : Math.min(list.length, state.renderLimit + state.renderChunkSize);
  const body = byId('dictBody');
  if (!body) return;
  const slice = list.slice(prev, state.renderLimit);
  if (!slice.length) return;
  const tpl = document.createElement('template');
  tpl.innerHTML = slice.map(_buildTableRowHtml).join('');
  const frag = tpl.content;
  window.azuHydrateSvgs(frag);
  body.appendChild(frag);
  _syncLazyBar(state.renderLimit, list.length);
}

function renderTable(opts) {
  const cfg = opts || {};
  renderLocaleControls();
  renderToolFilterBar();
  const tab = activePackTab(), isPattern = tab === patternTab;
  const curTg = state.toolGroup || 'all';
  const lLang = state.cmpLeft || 'zh';
  const rLang = state.cmpRight || 'en';
  const isCustomPair = (tab === 'zh_to_en' && (lLang !== 'zh' || rLang !== 'en'));
  const q = state.query.trim().toLowerCase();
  const entries = isPattern ? state.packs[tab].map((pair, idx) => [idx, pair[0], pair[1]])
    : Object.entries(state.packs[tab] || {}).map(([key, val]) => [
        key,
        isCustomPair ? getLocaleValue(key, lLang) : key,
        isCustomPair ? getLocaleValue(key, rLang) : val,
      ]);
  const isEnTo = tab.startsWith('en_to_');
  let emptyCount = 0;
  for (const [key, source, value] of entries) {
    if (tab === 'zh_to_en' && curTg !== 'all') {
      const gs = (state.toolIndex && state.toolIndex[key]) || ['other'];
      if (!gs.includes(curTg)) continue;
    }
    if (!String(value || '').trim()) emptyCount++;
  }
  const oeBtn = byId('onlyEmptyBtn');
  if (oeBtn) {
    oeBtn.classList.toggle('active', Boolean(state.onlyEmpty));
    oeBtn.textContent = emptyCount > 0 ? `僅顯示缺譯文 (${emptyCount})` : '僅顯示缺譯文';
  }
  const filtered = [];
  for (const [key, source, value] of entries) {
    if (tab === 'zh_to_en' && curTg !== 'all') {
      const gs = (state.toolIndex && state.toolIndex[key]) || ['other'];
      if (!gs.includes(curTg)) continue;
    }
    if (state.onlyEmpty && String(value || '').trim()) continue;
    if (q && !String(key).toLowerCase().includes(q) && !String(source).toLowerCase().includes(q) && !String(value).toLowerCase().includes(q)) continue;
    const isUnused = !isPattern && state.unusedSet.has(`${tab}::${key}`);
    filtered.push({ key, source, value, isCustomPair, lLang, rLang, isEnTo, tab, isUnused });
  }
  state._filteredRows = filtered;
  if (!cfg.keepLimit) state.renderLimit = state.renderChunkSize;
  const shown = filtered.slice(0, state.renderLimit);
  const body = byId('dictBody');
  body.innerHTML = shown.map(_buildTableRowHtml).join('') || '<tr><td colspan="3">No entries</td></tr>';
  window.azuHydrateSvgs(body);
  const tblWrap = byId('dictTblWrap');
  if (tblWrap && !cfg.keepScroll) tblWrap.scrollTop = 0;
  _syncLazyBar(shown.length, filtered.length);
}
function rowKey(tr) {
  return state.tab === patternTab ? Number(tr.dataset.key) : tr.dataset.key;
}
byId('dictBody').addEventListener('click', e => {
  const button = e.target.closest('.btn-del');
  if (!button) return;
  const key = rowKey(button.closest('tr')), tab = activePackTab();
  if (getChoice(tab, key)) changeDraft(() => setChoice(tab, key, null));
  else chooseDefault(tab, key);
});
byId('dictBody').addEventListener('change', e => {
  const input = e.target, tab = activePackTab(), tr = input.closest('tr');
  if (!tr || !input.matches('.in-k,.in-v')) return;
  const key = rowKey(tr), isKey = input.classList.contains('in-k');
  const otherEl = tr.querySelector(isKey ? '.in-v' : '.in-k');
  if (!input.value.trim() && (!otherEl || !otherEl.value.trim())) {
    renderTable();
    toast('不可所有語言皆留空，請至少保留一個語言有內容', true);
    return;
  }
  const value = isKey ? input.value.trim() : input.value;
  if (tab === 'zh_to_en' && !isKey && (state.cmpRight || 'en') !== 'en') {
    const rLang = state.cmpRight;
    if (rLang === 'zh') { renderTable(); return; }
    const isPhraseMode = isExternalTableMode();
    if (isPhraseMode) {
      changeDraft(() => {
        const mapName = 'zh_to_' + rLang;
        state.packs[mapName] = { ...(state.packs[mapName] || {}) };
        if (value) state.packs[mapName][key] = value;
        else delete state.packs[mapName][key];
      });
    } else {
      const enKey = String((state.packs.zh_to_en && state.packs.zh_to_en[key]) || '').trim();
      if (!enKey) {
        renderTable();
        toast('請先填寫此項目的英文譯文 (EN)，再填寫其他語系', true);
        return;
      }
      changeDraft(() => {
        const mapName = 'en_to_' + rLang;
        state.packs[mapName] = { ...(state.packs[mapName] || {}) };
        if (value) state.packs[mapName][enKey] = value;
        else delete state.packs[mapName][enKey];
      });
    }
    return;
  }
  if (tab === patternTab) {
    const old = state.packs[tab][key];
    if ((isKey && !value) || (!isKey && !value && old[2] === 'en')) {
      input.value = old[isKey ? 0 : 1];
      return;
    }
    changeDraft(() => {
      const rows = state.packs[tab].slice();
      rows[key] = [...old];
      rows[key][isKey ? 0 : 1] = value;
      state.packs[tab] = rows;
    }, false);
    return;
  }
  const map = (state.packs[tab] = state.packs[tab] || {}), mode = getChoice(tab, key);
  if (isKey && (!value || (key !== value && Object.hasOwn(map, value)))) {
    input.value = key; toast('請輸入不重複且非空白的鍵值。', true); return;
  }
  if (isKey && key === value) return;
  if (!isKey && !value && ((tab === 'zh_to_en' && mode === 'en') || (tab === 'shared_ui_zh' && mode === 'zh'))) {
    input.value = map[key]; toast('目前的預設語系欄位不可為空。', true); return;
  }
  changeDraft(() => {
    if (!isKey) { map[key] = value; return; }
    const old = map[key];
    delete map[key];
    Object.defineProperty(map, value, {value: old, enumerable: true, configurable: true, writable: true});
    if (mode) {
      const other = tab === 'shared_ui_zh' ? 'shared_ui_ja' : 'shared_ui_zh';
      if (tab === 'zh_to_en' || !Object.hasOwn(state.packs[other] || {}, key)) setChoice(tab, key, null);
      if (mode !== 'zh' || tab !== 'shared_ui_ja' || state.packs.shared_ui_zh?.[value]) setChoice(tab, value, mode);
    }
    tr.dataset.key = value;
  }, false);
});

function addEntry() {
  const tab = activePackTab();
  const body = byId('dictBody');
  if (!body) return;
  const existingNew = body.querySelector('tr[data-new-row="1"]');
  if (existingNew) {
    const firstIn = existingNew.querySelector('.in-new-k');
    if (firstIn) firstIn.focus();
    return;
  }
  const tr = document.createElement('tr');
  tr.dataset.newRow = '1';
  tr.style.background = 'rgba(56,189,248,.07)';
  const rLang = (state.cmpRight || 'en').toLowerCase();
  const isPair = tab === 'zh_to_en';
  tr.innerHTML =
    `<td><input class="in-new-k" placeholder="${tab === patternTab ? '輸入正則樣式（例：^共\\s*(\\d+)\\s*筆$）' : (tab.startsWith('shared_ui_') ? '輸入元件鍵名 (Key)' : (tab.startsWith('en_to_') ? '輸入英文原文 (EN)' : '輸入中文原文 / Key'))}" /></td>` +
    `<td><input class="in-new-v" placeholder="${tab === patternTab ? '輸入英文替換格式（例：Total $1）' : `輸入目標譯文 (${isPair ? rLang.toUpperCase() : tab.replace(/^(?:shared_ui_|en_to_)/, '').toUpperCase()})，留空將依 EN → ZH → JA 回退`}" /></td>` +
    `<td><div class="row-actions">` +
      `<button type="button" class="azu-btn small primary btn-commit-new" title="加入暫存（儲存時可比對差異）">加入</button>` +
      `<button type="button" class="azu-btn small btn-cancel-new" title="取消"><span data-svg="x"></span></button>` +
    `</div></td>`;
  body.prepend(tr);
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(tr);
  const kIn = tr.querySelector('.in-new-k');
  const vIn = tr.querySelector('.in-new-v');
  const commitNew = () => {
    const k = (kIn.value || '').trim();
    const v = (vIn.value || '').trim();
    if (!k) { toast('請先輸入原文或 Key', true); kIn.focus(); return; }
    changeDraft(() => {
      if (tab === patternTab) {
        state.packs[tab] = [[k, v], ...(state.packs[tab] || [])];
      } else if (isPair && rLang !== 'en' && rLang !== 'zh') {
        const isPhraseMode = isExternalTableMode();
        if (isPhraseMode) {
          const tgtMap = 'zh_to_' + rLang;
          state.packs[tgtMap] = { [k]: v, ...(state.packs[tgtMap] || {}) };
          if (!(k in (state.packs.zh_to_en || {}))) state.packs.zh_to_en = { [k]: '', ...(state.packs.zh_to_en || {}) };
        } else {
          const enKey = String((state.packs.zh_to_en && state.packs.zh_to_en[k]) || k).trim();
          const tgtMap = 'en_to_' + rLang;
          state.packs[tgtMap] = { [enKey]: v, ...(state.packs[tgtMap] || {}) };
        }
      } else {
        state.packs[tab] = { [k]: v, ...(state.packs[tab] || {}) };
        if (tab === 'zh_to_en' && state.toolGroup && state.toolGroup !== 'all') {
          state.toolIndex[k] = [state.toolGroup];
        }
      }
    });
    toast('已加入暫存列，按下儲存即可檢視差異並寫入');
  };
  tr.querySelector('.btn-commit-new').onclick = commitNew;
  tr.querySelector('.btn-cancel-new').onclick = () => tr.remove();
  [kIn, vIn].forEach(el => el.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter') { ev.preventDefault(); commitNew(); }
    else if (ev.key === 'Escape') { tr.remove(); }
  }));
  kIn.focus();
}

async function loadState(resetHistory = false) {
  if (loadState.pending) return;
  loading = loadState.pending = true;
  document.querySelector('.wrap').inert = true;
  try {
    const res = await window.azuFetch(apiUrl('/api/i18n-studio/state'), { mask: true, label: '正在載入多語系對照表' });
    state.projectMode = (res && res.project_mode) || 'azu_packs';
    state.packsPath = (res && res.packs_path) || 'tools/i18n_packs.json';
    state.targetDir = (res && res.target_dir) || '';
    const tdIn = byId('targetDir');
    if (tdIn && tdIn.value.trim() !== state.targetDir) tdIn.value = state.targetDir;
    state.toolGroup = resetHistory ? 'all' : (state.toolGroup || 'all');
    state.toolGroups = (res && res.tool_groups) || [];
    state.toolIndex = (res && res.tool_index) || {};
    if (resetHistory) {
      undoStack.length = 0;
      redoStack.length = 0;
      closeAuditDrawer(false);
      state.auditHasScanned = false;
      state.missingItems = [];
      state.unusedItems = [];
      state.unusedSet = new Set();
      syncAuditBadges();
    } else if (state.tracker && getSnapshot() !== JSON.stringify(res.packs)) {
      undoStack.push(getSnapshot());
      if (undoStack.length > historyLimit) undoStack.shift();
      redoStack.length = 0;
    }
    state.packs = res.packs;
    syncProjectModeUi();
    syncDirty();
    state.tracker.markClean();
  } finally {
    loading = loadState.pending = false;
    document.querySelector('.wrap').inert = false;
    refreshEditor(true);
  }
}

function syncTargetInputs(dir) {
  const val = String(dir || '').trim();
  const tdIn = byId('targetDir');
  if (tdIn && tdIn.value.trim() !== val) tdIn.value = val;
  const sel = byId('repoSelect');
  if (sel && typeof window.azuSyncSelectByPath === 'function') {
    window.azuSyncSelectByPath(sel, val, { clearIfUnmatched: true });
  }
}

async function switchTargetProject(nextDir) {
  const cleanDir = String(nextDir || '').trim();
  if (state.tracker && state.tracker.isDirty()) {
    const ok = await window.azuConfirm('尚有未儲存的修改，確定要切換專案並捨棄目前的變更嗎？');
    if (!ok) {
      syncTargetInputs(state.targetDir);
      return;
    }
  }
  const prevDir = state.targetDir;
  state.targetDir = cleanDir;
  try {
    await loadState(true);
    syncTargetInputs(state.targetDir);
  } catch (err) {
    state.targetDir = prevDir;
    syncTargetInputs(prevDir);
    syncProjectModeUi();
    // If no entries were loaded yet (e.g. initial load failed), fall back to built-in packs
    const hasData = Object.keys((state.packs && state.packs.zh_to_en) || {}).length > 0
      || Object.keys((state.packs && state.packs.shared_ui_zh) || {}).length > 0;
    if (!hasData && prevDir !== '') {
      state.targetDir = '';
      syncTargetInputs('');
      try { await loadState(true); } catch (_) {}
    } else {
      refreshEditor(true);
    }
  }
}

function rebuildUnusedSet() {
  const s = new Set();
  for (const it of (state.unusedItems || [])) {
    s.add(`${it.section}::${it.key}`);
  }
  state.unusedSet = s;
}

function syncAuditBadges() {
  const m = (state.missingItems || []).length;
  const u = (state.unusedItems || []).length;
  const scanBtn = byId('scanBtn');
  const badge = byId('scanBadge');
  const mCnt = byId('auditTabMissingCnt');
  const uCnt = byId('auditTabUnusedCnt');
  const strip = byId('auditStrip');
  const stripStats = byId('auditStripStats');
  if (mCnt) {
    mCnt.textContent = String(m);
    mCnt.classList.toggle('ok', m === 0);
  }
  if (uCnt) {
    uCnt.textContent = String(u);
    uCnt.classList.toggle('ok', u === 0);
    uCnt.classList.toggle('err', u > 0);
  }
  if (badge && scanBtn) {
    if (!state.auditHasScanned) {
      badge.style.display = 'none';
      scanBtn.classList.remove('all-clean');
    } else {
      badge.style.display = 'inline-flex';
      if (m === 0 && u === 0) {
        badge.textContent = '全部乾淨';
        badge.className = 'scan-badge ok';
        scanBtn.classList.add('all-clean');
      } else {
        badge.textContent = `${m} 漏譯 · ${u} 孤兒`;
        badge.className = 'scan-badge';
        scanBtn.classList.remove('all-clean');
      }
    }
  }
  if (strip && stripStats) {
    if (!state.auditHasScanned) {
      strip.style.display = 'none';
    } else {
      const sum = state.auditSummary || { scanned_files: 0 };
      strip.style.display = 'flex';
      stripStats.innerHTML = [
        `<span class="azu-pill"><span>掃描檔案：</span>${sum.scanned_files || 0}</span>`,
        `<span class="azu-pill ${m ? 'warn' : 'ok'}"><span>漏譯項目：</span>${m}</span>`,
        `<span class="azu-pill ${u ? 'err' : 'ok'}"><span>未使用（孤兒）：</span>${u}</span>`,
      ].join('');
    }
  }
}

function openAuditDrawer(tab) {
  if (tab) state.auditTab = tab;
  state.auditOpen = true;
  byId('auditDrawer')?.classList.add('open');
  byId('auditBackdrop')?.classList.add('open');
  renderAuditDrawer();
}

function closeAuditDrawer(showStrip = true) {
  state.auditOpen = false;
  byId('auditDrawer')?.classList.remove('open');
  byId('auditBackdrop')?.classList.remove('open');
  if (showStrip) syncAuditBadges();
}

function _insertMissingItem(it) {
  const isPhrase = isExternalTableMode();
  const isJaMissing = !isPhrase && it.direction === 'en_to_ja';
  const isEnMissing = !isPhrase && (isJaMissing || it.direction === 'en_to_zh' || String(it.kind || '').startsWith('hardcoded-en'));
  const dynamic = !isPhrase && !isEnMissing && /\$\{[^{}]*\}/.test(it.text);
  if (isEnMissing) {
    if (isJaMissing) {
      state.packs.en_to_ja = state.packs.en_to_ja || {};
      if (!Object.hasOwn(state.packs.en_to_ja, it.text)) state.packs.en_to_ja = { [it.text]: '', ...state.packs.en_to_ja };
      return { tab: 'en_to_lang', enToLang: 'ja', key: it.text, query: it.text };
    }
    state.packs.en_to_zh = state.packs.en_to_zh || {};
    if (!Object.hasOwn(state.packs.en_to_zh, it.text)) state.packs.en_to_zh = { [it.text]: '', ...state.packs.en_to_zh };
    return { tab: 'en_to_lang', enToLang: 'zh', key: it.text, query: it.text };
  }
  if (dynamic) {
    const source = it.text.split(/(\$\{[^{}]*\})/).map(part =>
      part.startsWith('${') ? '(.+?)' : part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('');
    const pattern = '^' + source + '$';
    if (!state.packs.zh_to_en_patterns.some(row => row[0] === pattern)) {
      state.packs.zh_to_en_patterns = [[pattern, ''], ...state.packs.zh_to_en_patterns];
    }
    return { tab: 'zh_to_en_patterns', key: 0, query: source };
  }
  if (!Object.hasOwn(state.packs.zh_to_en, it.text)) state.packs.zh_to_en = { [it.text]: '', ...state.packs.zh_to_en };
  let cmpRight = null;
  if (isPhrase) {
    const dir = String(it.direction || '');
    if (dir.startsWith('locale_') && dir !== 'locale_key') cmpRight = dir.slice(7);
    else if (dir.startsWith('zh_to_')) cmpRight = dir.slice(6);
    if (cmpRight && cmpRight !== 'en') {
      const mapName = 'zh_to_' + cmpRight;
      state.packs[mapName] = state.packs[mapName] || {};
      if (!Object.hasOwn(state.packs[mapName], it.text)) state.packs[mapName] = { [it.text]: '', ...state.packs[mapName] };
    }
  }
  return { tab: 'zh_to_en', cmpRight, key: it.text, query: it.text };
}

function locateUnusedItem(item) {
  if (!item) return;
  state.onlyEmpty = false;
  byId('onlyEmptyBtn')?.classList.remove('active');
  state.toolGroup = 'all';
  if (item.section === 'en_to_ja') {
    state.enToLang = 'ja';
    setActiveTab('en_to_lang');
  } else {
    state.cmpLeft = 'zh';
    setActiveTab('zh_to_en');
  }
  if (state.query) {
    state.query = '';
    const searchEl = byId('searchInput');
    if (searchEl) searchEl.value = '';
  }
  closeAuditDrawer(true);
  renderTable();
  focusRowValue(item.key);
}

function removeUnusedEntries(targets) {
  if (!targets || !targets.length) return;
  const removeKeys = new Set(targets.map((it) => `${it.section}::${it.key}`));
  changeDraft(() => {
    for (const it of targets) {
      const map = state.packs && state.packs[it.section];
      if (map && Object.hasOwn(map, it.key)) {
        const next = { ...map };
        delete next[it.key];
        state.packs[it.section] = next;
      }
    }
  }, false);
  state.unusedItems = state.unusedItems.filter((it) => !removeKeys.has(`${it.section}::${it.key}`));
  rebuildUnusedSet();
  renderTable({ keepLimit: true, keepScroll: true });
  renderAuditDrawer();
}

function renderAuditDrawer() {
  syncAuditBadges();
  const isMissing = state.auditTab !== 'unused';
  byId('auditTabMissing')?.classList.toggle('active', isMissing);
  byId('auditTabUnused')?.classList.toggle('active', !isMissing);
  const body = byId('auditDrawerBody');
  const hint = byId('auditDrawerHint');
  const addAllBtn = byId('addAllMissBtn');
  const selSafeBtn = byId('selectSafeUnusedBtn');
  const batchRmBtn = byId('batchRemoveUnusedBtn');
  const filesPill = byId('auditFilesPill');
  if (filesPill && state.auditSummary) {
    filesPill.style.display = '';
    filesPill.textContent = `${state.auditSummary.scanned_files || 0} 檔`;
  }
  if (!body) return;

  if (isMissing) {
    const items = state.missingItems || [];
    if (hint) hint.textContent = '點「加入對照」可直接寫入詞庫並定位至該列。';
    if (addAllBtn) addAllBtn.style.display = items.length > 1 ? '' : 'none';
    if (selSafeBtn) selSafeBtn.style.display = 'none';
    if (batchRmBtn) batchRmBtn.style.display = 'none';

    if (!items.length) {
      body.innerHTML = '<div class="audit-item" style="color:var(--ok);border-color:var(--ok-border);">掃描範圍內未發現缺少對照的介面字串。</div>';
    } else {
      body.innerHTML = items.map((it, idx) => `
        <div class="audit-item is-missing">
          <div class="audit-item-top">
            <span class="audit-item-key">${esc(it.text)}</span>
            <span class="azu-pill warn">${esc(it.kind || 'text')}</span>
          </div>
          <div class="audit-item-actions">
            <span class="audit-item-meta">${esc(it.source || '')}</span>
            <button type="button" class="azu-btn small primary" data-add-miss="${idx}">+ 加入對照</button>
          </div>
        </div>
      `).join('');
      body.querySelectorAll('[data-add-miss]').forEach((b) => {
        b.onclick = () => {
          const idx = Number(b.dataset.addMiss);
          const it = state.missingItems[idx];
          if (!it) return;
          let resInfo = null;
          changeDraft(() => { resInfo = _insertMissingItem(it); }, false);
          if (!resInfo) return;
          state.missingItems.splice(idx, 1);
          if (resInfo.tab === 'en_to_lang') state.enToLang = resInfo.enToLang || 'zh';
          else if (resInfo.cmpRight) state.cmpRight = resInfo.cmpRight;
          state.onlyEmpty = false;
          byId('onlyEmptyBtn')?.classList.remove('active');
          state.toolGroup = 'all';
          if (state.query) {
            state.query = '';
            const si = byId('searchInput');
            if (si) si.value = '';
          }
          setActiveTab(resInfo.tab);
          closeAuditDrawer(true);
          renderTable();
          focusRowValue(resInfo.key);
        };
      });
    }
    if (addAllBtn) {
      addAllBtn.onclick = () => {
        const itemsNow = state.missingItems.slice();
        let firstInfo = null;
        changeDraft(() => {
          for (const it of itemsNow) {
            const info = _insertMissingItem(it);
            if (!firstInfo) firstInfo = info;
          }
        }, false);
        state.missingItems = [];
        if (firstInfo) {
          if (firstInfo.tab === 'en_to_lang') state.enToLang = firstInfo.enToLang || 'zh';
          else if (firstInfo.cmpRight) state.cmpRight = firstInfo.cmpRight;
          state.onlyEmpty = true;
          state.toolGroup = 'all';
          state.query = '';
          byId('searchInput').value = '';
          setActiveTab(firstInfo.tab);
          closeAuditDrawer(true);
          renderTable();
          focusRowValue(firstInfo.key);
          toast(`已全部加入對照（共 ${itemsNow.length} 筆），已自動篩選缺譯文`);
        }
      };
    }
  } else {
    const items = state.unusedItems || [];
    const checkedCnt = items.filter((x) => x.checked).length;
    if (hint) hint.textContent = '未在專案原始碼中出現的孤兒條目；動態拼接字串已自動標記且預設不勾選。';
    if (addAllBtn) addAllBtn.style.display = 'none';
    if (selSafeBtn) selSafeBtn.style.display = items.length ? '' : 'none';
    if (batchRmBtn) {
      batchRmBtn.style.display = items.length ? '' : 'none';
      batchRmBtn.disabled = checkedCnt === 0;
      batchRmBtn.textContent = `移除已勾選 (${checkedCnt})`;
    }
    if (!items.length) {
      body.innerHTML = '<div class="audit-item" style="color:var(--ok);border-color:var(--ok-border);">詞庫中沒有未使用的孤兒字串。</div>';
    } else {
      const slice = items.slice(0, state.unusedRenderLimit);
      const cardsHtml = slice.map((it, idx) => {
        const badge = it.dynamic_risk
          ? '<span class="azu-pill warn" title="此字串可能由程式動態拼接，請先確認再移除">疑似動態拼接</span>'
          : '<span class="azu-pill err">未引用</span>';
        return `
          <div class="audit-item is-unused">
            <div class="audit-item-top">
              <label style="display:flex;align-items:flex-start;gap:7px;cursor:pointer;flex:1;">
                <input type="checkbox" data-unused-chk="${idx}" ${it.checked ? 'checked' : ''} style="margin-top:3px;" />
                <span class="audit-item-key">${esc(it.key)}</span>
              </label>
              ${badge}
            </div>
            <div class="audit-item-meta">
              <span>區段：${esc(it.section)}</span>
              <span>·</span>
              <span>${esc(it.value || '（空譯文）')}</span>
            </div>
            <div class="audit-item-actions">
              <button type="button" class="azu-btn small" data-unused-loc="${idx}">左側定位</button>
              <button type="button" class="azu-btn small danger" data-unused-rm="${idx}">移除</button>
            </div>
          </div>
        `;
      }).join('');
      const moreHtml = items.length > slice.length
        ? `<button type="button" id="auditLoadMoreUnusedBtn" class="azu-btn small" style="align-self:center;">載入更多孤兒項目（已顯示 ${slice.length} / ${items.length}）</button>`
        : '';
      body.innerHTML = cardsHtml + moreHtml;

      body.querySelectorAll('[data-unused-chk]').forEach((cb) => {
        cb.onchange = () => {
          const it = state.unusedItems[Number(cb.dataset.unusedChk)];
          if (it) it.checked = cb.checked;
          const cnt = state.unusedItems.filter((x) => x.checked).length;
          if (batchRmBtn) {
            batchRmBtn.disabled = cnt === 0;
            batchRmBtn.textContent = `移除已勾選 (${cnt})`;
          }
        };
      });
      body.querySelectorAll('[data-unused-loc]').forEach((btn) => {
        btn.onclick = () => locateUnusedItem(state.unusedItems[Number(btn.dataset.unusedLoc)]);
      });
      body.querySelectorAll('[data-unused-rm]').forEach((btn) => {
        btn.onclick = () => {
          const it = state.unusedItems[Number(btn.dataset.unusedRm)];
          if (!it) return;
          removeUnusedEntries([it]);
          toast('已從草稿移除 1 筆未使用條目');
        };
      });
      const moreBtn = byId('auditLoadMoreUnusedBtn');
      if (moreBtn) {
        moreBtn.onclick = () => {
          state.unusedRenderLimit += 80;
          renderAuditDrawer();
        };
      }
    }
  }
  if (window.azuApplyI18n) window.azuApplyI18n(byId('auditDrawer'));
}

async function scanMissing() {
  const res = await window.azuFetch(apiUrl('/api/i18n-studio/scan'), { label: '正在掃描詞庫漏譯與孤兒字串' });
  state.missingItems = Array.isArray(res.missing) ? res.missing : [];
  state.unusedItems = (Array.isArray(res.unused) ? res.unused : []).map((it) => ({ ...it, checked: false }));
  state.unusedRenderLimit = 80;
  rebuildUnusedSet();
  state.auditSummary = res.summary || {
    scanned_files: 0,
    missing: state.missingItems.length,
    unused: state.unusedItems.length,
  };
  state.auditHasScanned = true;
  state.auditTab = state.missingItems.length > 0 ? 'missing' : (state.unusedItems.length > 0 ? 'unused' : 'missing');
  renderTable({ keepLimit: true, keepScroll: true });
  openAuditDrawer(state.auditTab);
}

async function saveWithDiff() {
  if (loading) return;
  if (document.activeElement?.closest('#dictBody')) document.activeElement.blur();
  const snapshot = getSnapshot();
  const packs = JSON.parse(snapshot);
  const body = state.targetDir ? { packs, target_dir: state.targetDir } : { packs };
  const prev = await window.azuFetch('/api/i18n-studio/preview', { method: 'POST', body, label: '正在產生差異預覽' });
  window.AzuSaveGuard.confirmAndSave({
    title: `儲存多語系對照表 (${state.packsPath || 'tools/i18n_packs.json'})`,
    files: prev.files || [],
    emptyMessage: '目前內容與磁碟完全一致，無須儲存',
    confirmLabel: '確認儲存',
    onConfirm: async () => {
      const saved = await window.azuFetch('/api/i18n-studio/save', { method: 'POST', body, label: '正在儲存多語系對照表' });
      if (!state.targetDir) {
        window.AZU_I18N_PACKS = packs;
        if (window.azuApplyI18n) window.azuApplyI18n();
      }
      state.tracker.markClean(snapshot);
      state.tracker.sync();
      toast('已儲存多語系對照表');
      return saved;
    },
  });
}

document.querySelectorAll('.tab-btn').forEach((btn) => {
  btn.onclick = () => {
    setActiveTab(btn.dataset.tab);
    renderTable();
  };
});
let _searchDebounce = null;
document.getElementById('searchInput').addEventListener('input', (e) => {
  const val = e.target.value;
  clearTimeout(_searchDebounce);
  _searchDebounce = setTimeout(() => { state.query = val; renderTable(); }, 120);
});
if (byId('onlyEmptyBtn')) byId('onlyEmptyBtn').onclick = () => { state.onlyEmpty = !state.onlyEmpty; renderTable(); };
byId('loadMoreRowsBtn')?.addEventListener('click', () => appendNextRowsChunk(false));
byId('loadAllRowsBtn')?.addEventListener('click', () => appendNextRowsChunk(true));
byId('dictTblWrap')?.addEventListener('scroll', (e) => {
  const el = e.currentTarget;
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 100) appendNextRowsChunk(false);
}, { passive: true });
document.getElementById('testerInput').addEventListener('input', runTester);
document.getElementById('scanBtn').onclick = scanMissing;
byId('reopenAuditBtn')?.addEventListener('click', () => openAuditDrawer());
byId('auditRescanBtn')?.addEventListener('click', scanMissing);
byId('closeAuditBtn')?.addEventListener('click', () => closeAuditDrawer(true));
byId('auditBackdrop')?.addEventListener('click', () => closeAuditDrawer(true));
document.querySelectorAll('.audit-dtab').forEach((btn) => {
  btn.onclick = () => { state.auditTab = btn.dataset.auditTab || 'missing'; renderAuditDrawer(); };
});
byId('selectSafeUnusedBtn')?.addEventListener('click', () => {
  const targets = state.unusedItems.filter((x) => !x.dynamic_risk);
  const allChecked = targets.length > 0 && targets.every((x) => x.checked);
  targets.forEach((x) => { x.checked = !allChecked; });
  renderAuditDrawer();
});
byId('batchRemoveUnusedBtn')?.addEventListener('click', async () => {
  const picked = state.unusedItems.filter((x) => x.checked);
  if (!picked.length) return;
  if (!(await window.azuConfirm(`確定要從詞庫草稿移除已勾選的 ${picked.length} 筆未使用條目嗎？按 Ctrl+S 儲存後才會寫入磁碟。`, { danger: true }))) return;
  removeUnusedEntries(picked);
  toast(`已移除 ${picked.length} 筆未使用條目（按 Ctrl+S 儲存）`);
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && state.auditOpen) closeAuditDrawer(true);
});
document.getElementById('reloadBtn').onclick = () => loadState(false);
document.getElementById('saveBtn').onclick = saveWithDiff;
byId('addRowBtn').onclick = addEntry;
byId('undoBtn').onclick = () => stepHistory(undoStack, redoStack);
byId('redoBtn').onclick = () => stepHistory(redoStack, undoStack);
byId('keepZh').onclick = () => finishChoice('zh');
byId('keepEn').onclick = () => finishChoice('en');
byId('cancelDefault').onclick = () => finishChoice(null);
byId('defaultDialog').onclose = () => { pendingChoice = null; };
if (window.azuBindUndoRedoKeys) {
  window.azuBindUndoRedoKeys({
    undo: () => byId('undoBtn').click(),
    redo: () => byId('redoBtn').click(),
    shouldIgnore: () => byId('defaultDialog').open,
  });
}
if (window.AzuSaveGuard) window.AzuSaveGuard.bindCtrlS(saveWithDiff);
  if (typeof window.azuBindBeforeUnload === 'function') window.azuBindBeforeUnload(() => Boolean(state.tracker && state.tracker.isDirty()));
document.addEventListener('DOMContentLoaded', async () => {
  // Bind all project-switching controls first so an initial load error never freezes the UI
  if (window.azuBindBrowseFolder) {
    window.azuBindBrowseFolder(byId('browseDirBtn'), byId('targetDir'), async (picked) => {
      if (picked) await switchTargetProject(picked);
    });
  }
  if (byId('loadTargetBtn')) {
    byId('loadTargetBtn').onclick = () => switchTargetProject(byId('targetDir').value);
  }
  if (byId('resetTargetBtn')) {
    byId('resetTargetBtn').onclick = () => {
      syncTargetInputs('');
      switchTargetProject('');
    };
  }
  if (byId('targetDir')) {
    byId('targetDir').addEventListener('keydown', (e) => {
      if (window.azuIsPlainEnter && window.azuIsPlainEnter(e)) {
        e.preventDefault();
        switchTargetProject(byId('targetDir').value);
      }
    });
  }
  if (window.azuPopulateRepoSelect) {
    try {
      await window.azuPopulateRepoSelect(byId('repoSelect'), byId('targetDir'), async (picked) => {
        if (picked) await switchTargetProject(picked);
      });
    } catch (_) {}
  }
  if (!state.targetDir && byId('targetDir') && byId('targetDir').value.trim()) {
    state.targetDir = byId('targetDir').value.trim();
  }
  try {
    await loadState(false);
    syncTargetInputs(state.targetDir);
  } catch (err) {
    // If initial target_dir failed, gracefully fall back to AzuWorkflows built-in dictionary
    if (state.targetDir) {
      state.targetDir = '';
      syncTargetInputs('');
      try {
        await loadState(false);
        syncTargetInputs(state.targetDir);
      } catch (_) {}
    } else {
      syncProjectModeUi();
    }
  }
});

function syncPolicyUi() {
  const sel = document.getElementById('unifiedPolicySel');
  if (!sel) return;
  const locs = getAvailableLocales();
  const optsHtml = '<option value="auto">跟隨語系切換（預設）</option>'
    + locs.map((c) => `<option value="${esc(c)}">統一以 ${esc(localeLabel(c))} 顯示</option>`).join('');
  if (sel.innerHTML !== optsHtml) sel.innerHTML = optsHtml;
  const rawMode = String((state.packs.policy && state.packs.policy.default_display) || 'auto').trim();
  const normMode = rawMode === 'zh-Hant' ? 'zh' : rawMode;
  sel.value = (normMode === 'auto' || locs.includes(normMode)) ? normMode : 'auto';
}
const _polSel = document.getElementById('unifiedPolicySel');
if (_polSel) {
  _polSel.addEventListener('change', () => {
    const v = _polSel.value;
    changeDraft(() => {
      if (v === 'auto') {
        if (state.packs.policy) {
          const nextPol = { ...state.packs.policy };
          delete nextPol.default_display;
          if (!Object.keys(nextPol).length) delete state.packs.policy;
          else state.packs.policy = nextPol;
        }
      } else {
        state.packs.policy = Object.assign({}, state.packs.policy || {}, { default_display: v });
      }
    }, false);
    syncPolicyUi();
  });
}


const _locBtn = byId('testerLocateBtn');
if (_locBtn) _locBtn.onclick = () => locateMatchedRow(_lastTesterMatch);
const _tInp = byId('testerInput');
if (_tInp) _tInp.addEventListener('keydown', (e) => { if (window.azuIsPlainEnter(e)) { e.preventDefault(); runTester(true); } });




const LOCALE_LABELS = { zh: '繁體中文 (zh-Hant)', en: 'English (EN)', ja: '日本語 (JA)' };
function getAvailableLocales() {
  const set = new Set(['en', 'zh', 'ja']);
  const p = state.packs || {};
  Object.keys(p).forEach((k) => {
    if (k.startsWith('en_to_')) set.add(k.slice(6));
    if (k.startsWith('zh_to_') && !k.endsWith('_patterns')) set.add(k.slice(6));
    if (k.startsWith('shared_ui_')) set.add(k.slice(10));
  });
  const pol = (p.policy && Array.isArray(p.policy.locales)) ? p.policy.locales : [];
  pol.forEach((c) => {
    const clean = String(c || '').trim();
    if (clean && clean !== 'zh-Hant') set.add(clean.toLowerCase());
  });
  return Array.from(set);
}
function localeLabel(code) {
  return LOCALE_LABELS[code] || code.toUpperCase();
}
function getLocaleValue(zhKey, lang) {
  if (lang === 'zh') return zhKey;
  const enVal = (state.packs.zh_to_en && state.packs.zh_to_en[zhKey]) || '';
  if (lang === 'en') return enVal;
  const enMap = state.packs['en_to_' + lang];
  if (enVal && enMap && enMap[enVal]) return enMap[enVal];
  const zhMap = state.packs['zh_to_' + lang];
  return (zhMap && zhMap[zhKey]) || '';
}
function getFallbackHint(zhKey, targetLang) {
  // Fallback hierarchy: EN -> ZH -> JA
  const order = ['en', 'zh', 'ja'].filter((c) => c !== targetLang);
  for (const c of order) {
    const v = getLocaleValue(zhKey, c);
    if (v) return `[沿用 ${c.toUpperCase()}] ${v}`;
  }
  return '';
}
function renderLocaleControls() {
  const locs = getAvailableLocales();
  state.cmpLeft = state.cmpLeft || 'zh';
  state.cmpRight = state.cmpRight || 'en';
  if (!locs.includes(state.cmpLeft)) state.cmpLeft = 'zh';
  if (!locs.includes(state.cmpRight)) state.cmpRight = 'en';

  syncPolicyUi();
  const slots = byId('extraLocaleSlots');
  if (slots) {
    const extras = locs.filter((c) => c !== 'en' && c !== 'zh');
    slots.innerHTML = extras.map((c) => {
      const hasAny = Object.values((state.packs && state.packs['en_to_' + c]) || {}).some(Boolean)
        || Object.values((state.packs && state.packs['zh_to_' + c]) || {}).some(Boolean)
        || Object.values((state.packs && state.packs['shared_ui_' + c]) || {}).some(Boolean);
      return `<span class="azu-pill" title="已啟用語系：${esc(c)}">${esc(c)}${hasAny ? '' : ' (留空回退)'}</span>`;
    }).join('');
  }
  const bar = byId('comparePairBar');
  const lSel = byId('cmpLeftLang');
  const rSel = byId('cmpRightLang');
  if (bar && lSel && rSel) {
    bar.style.display = state.tab === 'zh_to_en' ? 'flex' : 'none';
    const optsHtml = locs.map((c) => `<option value="${esc(c)}">${esc(localeLabel(c))}</option>`).join('');
    if (lSel.innerHTML !== optsHtml) lSel.innerHTML = optsHtml;
    if (rSel.innerHTML !== optsHtml) rSel.innerHTML = optsHtml;
    lSel.value = state.cmpLeft;
    rSel.value = state.cmpRight;
    lSel.onchange = () => { state.cmpLeft = lSel.value; renderTable(); };
    rSel.onchange = () => { state.cmpRight = rSel.value; renderTable(); };
  }
  const nonEnLocs = locs.filter((c) => c !== 'en');
  function renderSingleLangBar(barId, selId, visible, stateKey) {
    const b = byId(barId), s = byId(selId);
    if (!b || !s) return;
    b.style.display = visible ? 'flex' : 'none';
    if (!nonEnLocs.includes(state[stateKey])) state[stateKey] = nonEnLocs[0] || 'zh';
    const html = nonEnLocs.map((c) => `<option value="${esc(c)}">${esc(localeLabel(c))}</option>`).join('');
    if (s.innerHTML !== html) s.innerHTML = html;
    s.value = state[stateKey];
    s.onchange = () => { state[stateKey] = s.value; renderTable(); };
  }
  renderSingleLangBar('enToLangBar', 'enToLangSel', state.tab === 'en_to_lang', 'enToLang');
  renderSingleLangBar('sharedUiLangBar', 'sharedUiLangSel', state.tab === 'shared_ui', 'sharedUiLang');
  // Update column headers cleanly per tab (#4)
  const kh = byId('colKeyHdr');
  const vh = byId('colValHdr');
  if (kh && vh) {
    if (state.tab === patternTab) {
      kh.textContent = '正則樣式 (Pattern)';
      vh.textContent = '替換格式 (Replacement)';
    } else if (state.tab === 'en_to_lang') {
      const lc = state.enToLang || 'zh';
      kh.textContent = '英文原文 (EN)';
      vh.textContent = `${localeLabel(lc)} 譯文`;
    } else if (state.tab === 'shared_ui') {
      const lc = state.sharedUiLang || 'zh';
      kh.textContent = '元件鍵名 (Key)';
      vh.textContent = `${localeLabel(lc)} 顯示文字`;
    } else {
      kh.textContent = `來源語言：${localeLabel(state.cmpLeft)}`;
      vh.textContent = `對照／編輯目標：${localeLabel(state.cmpRight)}`;
    }
  }
}
if (byId('addLocaleBtn')) {
  byId('addLocaleBtn').addEventListener('click', async () => {
    const raw = await window.azuPrompt('請輸入要新增的語言代碼（例如 ja、ko、fr、de；預設全留空，依 EN → ZH → JA 自動回退）：', 'ko');
    if (!raw) return;
    const code = raw.trim().toLowerCase().replace(/[^a-z0-9_-]/g, '');
    if (!code || code === 'zh' || code === 'en') {
      toast('請輸入尚未內建的有效語言代碼（例如 ko、fr、de）', true);
      return;
    }
    changeDraft(() => {
      const isPhraseMode = isExternalTableMode();
      if (isPhraseMode) state.packs['zh_to_' + code] = state.packs['zh_to_' + code] || {};
      state.packs['en_to_' + code] = state.packs['en_to_' + code] || {};
      state.packs['shared_ui_' + code] = state.packs['shared_ui_' + code] || {};
      state.packs.policy = state.packs.policy || { default_display: 'auto' };
      const curLocs = Array.isArray(state.packs.policy.locales) ? state.packs.policy.locales.slice() : ['en', 'zh-Hant', 'ja'];
      if (!curLocs.includes(code)) curLocs.push(code);
      state.packs.policy.locales = curLocs;
    });
    state.cmpRight = code;
    renderTable();
    toast(`已新增語言「${code}」（預設全留空，依 EN → ZH → JA 自動回退），按儲存即可寫入`);
  });
}
if (window.azuBindExpandToggle) {
  window.azuBindExpandToggle({ btn: 'tblExpandBtn', target: 'dictTblWrap' });
}

  if (window.azuBindDomTableSort) { document.querySelectorAll('table.azu-table, table').forEach(window.azuBindDomTableSort); }

if (typeof window.azuRegisterCommands === 'function') {
  window.azuRegisterCommands([
    { id: 'i18n-run-scan', label: '掃描未翻譯字串', cat: 'i18n Studio', keywords: 'scan untranslated i18n', run: () => { const b = document.getElementById('scanBtn'); if (b) b.click(); } },
  ]);
}
