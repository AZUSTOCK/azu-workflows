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
  sourceMode: 'locales',
  availableModes: [],
  tableLayout: 'subline',
  showToolChips: false,
};

function apiUrl(base) {
  const qs = [];
  if (state.targetDir) qs.push(`target_dir=${encodeURIComponent(state.targetDir)}`);
  if (state.sourceMode) qs.push(`source_mode=${encodeURIComponent(state.sourceMode)}`);
  return qs.length ? `${base}?${qs.join('&')}` : base;
}

function isExternalTableMode() {
  return state.projectMode === 'phrase_table_js' || state.projectMode === 'phrase_table_json' || state.projectMode === 'locales_json_dir';
}

function isSemanticLocalesMode() {
  return state.projectMode === 'locales_json_dir';
}

function resolveLocaleKey(lang) {
  if (!lang) return 'en';
  if (lang === 'zh' && state.packs && Object.hasOwn(state.packs, 'zh_to_zh-Hant')) return 'zh-Hant';
  return lang;
}

function extractPlaceholders(str) {
  const m = String(str || '').match(/\{[a-zA-Z0-9_]+\}/g);
  return m ? Array.from(new Set(m)) : [];
}

function defaultLeftLocale(locs) {
  if (!isSemanticLocalesMode()) return 'zh';
  const list = Array.isArray(locs) ? locs : getAvailableLocales();
  return list.includes('zh-Hant') ? 'zh-Hant' : (list[0] || 'zh-Hant');
}

function resetSearchAndFilters({ resetEmpty = false, resetGroup = false } = {}) {
  if (resetEmpty) {
    state.onlyEmpty = false;
    byId('onlyEmptyBtn')?.classList.remove('active');
  }
  if (resetGroup) state.toolGroup = 'all';
  if (state.query) {
    state.query = '';
    const si = byId('searchInput');
    if (si) si.value = '';
  }
}

function syncProjectModeUi() {
  const isPhrase = isExternalTableMode();
  const polWrap = byId('unifiedPolicyWrap');
  if (polWrap) polWrap.style.display = isPhrase ? 'none' : 'flex';
  const tabsWrap = document.querySelector('.tabs-bar .tabs');
  if (tabsWrap) tabsWrap.style.display = isPhrase ? 'none' : '';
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

function refreshEditor(rebuild, renderOpts) {
  byId('undoBtn').disabled = !undoStack.length || loading;
  byId('redoBtn').disabled = !redoStack.length || loading;
  if (rebuild) syncPolicyUi();
  renderTable(renderOpts);
  syncDirty();
  runTester();
}

function changeDraft(edit, rebuild = true, renderOpts = null) {
  if (loading) return;
  const before = getSnapshot();
  edit();
  if (before === getSnapshot()) return;
  undoStack.push(before);
  if (undoStack.length > historyLimit) undoStack.shift();
  redoStack.length = 0;
  refreshEditor(rebuild, renderOpts);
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
  resetSearchAndFilters();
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

  // 2. Reverse lookup (exact then partial across all locales in semantic mode)
  const searchMaps = isSemanticLocalesMode()
    ? Object.keys(state.packs || {})
        .filter((k) => k.startsWith('zh_to_') && !k.endsWith('_patterns'))
        .map((k) => [k.slice(6).toUpperCase(), state.packs[k] || {}])
    : [['EN', zh2en]];
  if (!_lastTesterMatch) {
    for (const [locLabel, map] of searchMaps) {
      for (const [k, v] of Object.entries(map)) {
        if (String(v || '').trim().toLowerCase() === low) {
          _lastTesterMatch = { tab: 'zh_to_en', key: k };
          out.textContent = `[${locLabel}] ${k}`;
          break;
        }
      }
      if (_lastTesterMatch) break;
    }
  }
  if (!_lastTesterMatch) {
    for (const [locLabel, map] of searchMaps) {
      for (const [k, v] of Object.entries(map)) {
        if (k.toLowerCase().includes(low) || String(v || '').toLowerCase().includes(low)) {
          _lastTesterMatch = { tab: 'zh_to_en', key: k };
          out.textContent = `[partial ${locLabel}] ${k} -> ${v || '(blank)'}`;
          break;
        }
      }
      if (_lastTesterMatch) break;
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
  const scopeWrap = byId('toolScopeWrap');
  const sel = byId('toolGroupSel');
  const toggleBtn = byId('toggleToolChipsBtn');
  if (!bar) return;
  const tgs = state.toolGroups || [];
  if (state.tab !== 'zh_to_en' || !tgs.length) {
    bar.style.display = 'none';
    if (scopeWrap) scopeWrap.style.display = 'none';
    return;
  }
  const curTg = state.toolGroup || 'all';
  const allKeys = Object.keys((state.packs && state.packs.zh_to_en) || {});
  const counts = { all: allKeys.length };
  for (const k of allKeys) {
    const gs = (state.toolIndex && state.toolIndex[k]) || ['other'];
    for (const g of gs) counts[g] = (counts[g] || 0) + 1;
  }
  const pills = [{ id: 'all', label: azuT('common.shared.all', '全部') }, ...tgs].filter(g => g.id === 'all' || (counts[g.id] || 0) > 0);
  if (scopeWrap && sel) {
    scopeWrap.style.display = 'inline-flex';
    const mkOpt = (g) => `<option value="${esc(g.id)}" data-badge="${counts[g.id] || 0}">${esc(g.label)}</option>`;
    const htmlGrp = pills.filter((g) => g.id !== 'all' && /\.html?$/i.test(g.label));
    const jsGrp = pills.filter((g) => g.id !== 'all' && /\.m?js$/i.test(g.label));
    const miscGrp = pills.filter((g) => g.id !== 'all' && !/\.html?$/i.test(g.label) && !/\.m?js$/i.test(g.label));
    let optsHtml = mkOpt(pills[0]);
    if (htmlGrp.length) optsHtml += `<optgroup label="HTML">${htmlGrp.map(mkOpt).join('')}</optgroup>`;
    if (jsGrp.length) optsHtml += `<optgroup label="JS">${jsGrp.map(mkOpt).join('')}</optgroup>`;
    if (miscGrp.length) optsHtml += miscGrp.map(mkOpt).join('');
    if (sel.innerHTML !== optsHtml) sel.innerHTML = optsHtml;
    sel.value = pills.some(g => g.id === curTg) ? curTg : 'all';
    if (sel._azuPickerApi) {
      sel._azuPickerApi.sync();
    } else if (typeof window.azuUpgradeSelectToPicker === 'function') {
      window.azuUpgradeSelectToPicker(sel, { compact: true, minWidth: '170px', maxWidth: '240px', popWidth: '290px' });
    }
  }
  if (toggleBtn) toggleBtn.classList.toggle('active', Boolean(state.showToolChips));
  bar.style.display = 'flex';
  bar.classList.toggle('is-collapsed', !state.showToolChips);
  bar.innerHTML = pills.map(g =>
    `<button type="button" class="tool-pill${curTg === g.id ? ' active' : ''}" data-tg="${esc(g.id)}"><span>${esc(g.label)}</span><span class="cnt">(${counts[g.id] || 0})</span></button>`
  ).join('');
  bar.querySelectorAll('.tool-pill').forEach(btn => {
    btn.onclick = () => { const next = btn.dataset.tg || 'all'; state.toolGroup = (next !== 'all' && state.toolGroup === next) ? 'all' : next; renderTable(); };
  });
}

function _buildTableRowHtml(row) {
  const { key, source, value, isCustomPair, isSem, isMatrix, lLang, rLang, isEnTo, tab, isUnused } = row;
  const mode = (isEnTo || isSem) ? null : getChoice(tab, key);
  const hasSrc = Boolean(String(source || '').trim());
  const hasVal = Boolean(String(value || '').trim());
  const srcTag = (isCustomPair || isSem) ? lLang.toUpperCase() : azuT('i18n.zh', '繁中');
  const valTag = (isCustomPair || isSem) ? rLang.toUpperCase() : azuT('i18n.en', '英文');
  const fbLabel = mode
    ? (mode === 'zh' ? azuT('i18n.fixed_zh', '固定繁中') : (mode === 'en' ? azuT('i18n.fixed_en', '固定英文') : azuT('i18n.fixed', { p1: mode.toUpperCase() }, '固定 {p1}')))
    : (hasSrc && hasVal ? azuT('i18n.bilingual', '雙語') : (isEnTo ? azuT('i18n.missing_trans', '缺譯文') : (hasSrc ? azuT('i18n.only', { p1: srcTag }, '僅{p1}') : azuT('i18n.only', { p1: valTag }, '僅{p1}'))));
  const fbCls = mode ? 'single' : (hasSrc && hasVal ? 'bi' : 'single');
  const action = mode ? 'Follow Switcher' : 'Pin Display Language';
  const actBtn = (isEnTo || isSem) ? '' : `<button type="button" class="azu-btn small btn-del" aria-label="${action}" title="${action}"><span data-svg="globe"></span></button>`;
  const rowCls = isUnused ? ' class="row-unused"' : (!hasVal ? ' class="row-missing"' : '');
  const orphanPill = isUnused ? `<span class="fb-pill err">${esc(azuT('i18n.orphan_pill', '孤兒'))}</span>` : '';
  if (isSem) {
    const phHtml = extractPlaceholders(String(source || '') + ' ' + String(value || ''))
      .map(p => `<span class="ph-badge">${esc(p)}</span>`).join('');
    const keyTagHtml = `<span class="key-tag" data-copy-key="${esc(key)}" title="${esc(key)}">${esc(key)}</span>`;
    const lHint = esc(getFallbackHint(key, lLang));
    const rHint = esc(getFallbackHint(key, rLang));
    if (isMatrix) {
      return `<tr data-key="${esc(key)}"${rowCls}>
        <td class="sem-align-top"><div class="key-subline">${keyTagHtml}${phHtml}</div></td>
        <td><input class="in-k is-sem-val" value="${esc(source)}" placeholder="${lHint}"></td>
        <td><input class="in-v is-sem-val" value="${esc(value)}" placeholder="${rHint}"></td>
        <td><div class="row-actions">${orphanPill}<span class="fb-pill ${fbCls}">${fbLabel}</span></div></td></tr>`;
    }
    return `<tr data-key="${esc(key)}"${rowCls}>
      <td class="sem-align-top"><div class="key-subline">${keyTagHtml}${phHtml}</div><input class="in-k is-sem-val" value="${esc(source)}" placeholder="${lHint}"></td>
      <td class="sem-align-top sem-val-offset"><input class="in-v is-sem-val" value="${esc(value)}" placeholder="${rHint}"></td>
      <td class="sem-align-top sem-val-offset"><div class="row-actions">${orphanPill}<span class="fb-pill ${fbCls}">${fbLabel}</span></div></td></tr>`;
  }
  return `<tr data-key="${esc(key)}"${rowCls}>
      <td><input class="in-k" value="${esc(source)}"${isCustomPair && lLang !== 'zh' ? ` readonly title="${esc(azuT('i18n.base_key_zh_readonly_tip', '基準鍵為繁中原文，請於右側編輯目標語系'))}"` : ''}></td>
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
      ? azuT('i18n.showing_lazy_scroll_load', { p1: renderedCount.toLocaleString(), p2: totalCount.toLocaleString() }, '顯示中：{p1} / {p2} 筆（分批捲動載入）')
      : azuT('i18n.total_item_s', { p1: totalCount.toLocaleString() }, '共 {p1} 筆');
  }
  if (moreBtn) moreBtn.style.display = hasMore ? '' : 'none';
  if (allBtn) allBtn.style.display = hasMore ? '' : 'none';
  if (sentEl) {
    sentEl.style.display = hasMore ? '' : 'none';
    if (hasMore) sentEl.textContent = azuT('i18n.scroll_down_to_auto_load_more_remain', { p1: (totalCount - renderedCount).toLocaleString() }, '往下捲動自動載入下一批（剩餘 {p1} 筆）…');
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
  const isSem = isSemanticLocalesMode() && tab === 'zh_to_en';
  const isMatrix = isSem && state.tableLayout === 'matrix';
  const semHdr = byId('colSemKeyHdr');
  const kh = byId('colKeyHdr');
  const vh = byId('colValHdr');
  if (semHdr) semHdr.style.display = isMatrix ? '' : 'none';
  if (kh) kh.style.width = isMatrix ? '32%' : '45%';
  if (vh) vh.style.width = isMatrix ? '32%' : '43%';
  const curTg = state.toolGroup || 'all';
  const lLang = state.cmpLeft || defaultLeftLocale();
  const rLang = state.cmpRight || 'en';
  const isCustomPair = (tab === 'zh_to_en' && (lLang !== 'zh' || rLang !== 'en'));
  const q = state.query.trim().toLowerCase();
  const entries = isPattern ? state.packs[tab].map((pair, idx) => [idx, pair[0], pair[1]])
    : Object.entries(state.packs[tab] || {}).map(([key, val]) => [
        key,
        (isSem || isCustomPair) ? getLocaleValue(key, lLang) : key,
        (isSem || isCustomPair) ? getLocaleValue(key, rLang) : val,
      ]);
  const isEnTo = tab.startsWith('en_to_');
  let emptyCount = 0;
  const filtered = [];
  for (const [key, source, value] of entries) {
    if (tab === 'zh_to_en' && curTg !== 'all') {
      const gs = (state.toolIndex && state.toolIndex[key]) || ['other'];
      if (!gs.includes(curTg)) continue;
    }
    const isEmptyVal = !String(value || '').trim();
    if (isEmptyVal) emptyCount++;
    if (state.onlyEmpty && !isEmptyVal) continue;
    if (q && !String(key).toLowerCase().includes(q) && !String(source).toLowerCase().includes(q) && !String(value).toLowerCase().includes(q)) continue;
    const isUnused = !isPattern && state.unusedSet.has(`${tab}::${key}`);
    filtered.push({ key, source, value, isCustomPair, isSem, isMatrix, lLang, rLang, isEnTo, tab, isUnused });
  }
  const oeBtn = byId('onlyEmptyBtn');
  if (oeBtn) {
    oeBtn.classList.toggle('active', Boolean(state.onlyEmpty));
    oeBtn.textContent = emptyCount > 0 ? azuT('i18n.missing_only', { p1: emptyCount }, '僅顯示缺譯文 ({p1})') : azuT('i18n.missing_only_2', '僅顯示缺譯文');
  }
  state._filteredRows = filtered;
  if (!cfg.keepLimit) state.renderLimit = state.renderChunkSize;
  const shown = filtered.slice(0, state.renderLimit);
  const body = byId('dictBody');
  body.innerHTML = shown.map(_buildTableRowHtml).join('') || `<tr><td colspan="${isMatrix ? 4 : 3}">No entries</td></tr>`;
  window.azuHydrateSvgs(body);
  const tblWrap = byId('dictTblWrap');
  if (tblWrap && !cfg.keepScroll) tblWrap.scrollTop = 0;
  _syncLazyBar(shown.length, filtered.length);
}
function rowKey(tr) {
  return state.tab === patternTab ? Number(tr.dataset.key) : tr.dataset.key;
}
byId('dictBody').addEventListener('click', e => {
  const keyTag = e.target.closest('.key-tag[data-copy-key]');
  if (keyTag) {
    const k = keyTag.dataset.copyKey || '';
    if (k && navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(k).catch(() => {});
    }
    toast(azuT('i18n.copied_key', { p1: k }, '已複製鍵名：{p1}'));
    return;
  }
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
    toast(azuT('i18n.cannot_leave_all_languages_blank_kee', '不可所有語言皆留空，請至少保留一個語言有內容'), true);
    return;
  }
  if (isSemanticLocalesMode() && tab === 'zh_to_en') {
    const targetLang = resolveLocaleKey(isKey ? (state.cmpLeft || defaultLeftLocale()) : (state.cmpRight || 'en'));
    const mapName = 'zh_to_' + targetLang;
    const nextVal = input.value;
    changeDraft(() => {
      state.packs[mapName] = { ...(state.packs[mapName] || {}) };
      state.packs[mapName][key] = nextVal;
    }, false, { keepLimit: true, keepScroll: true });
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
        toast(azuT('i18n.please_fill_in_the_english_translati', '請先填寫此項目的英文譯文 (EN)，再填寫其他語系'), true);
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
    }, false, { keepLimit: true, keepScroll: true });
    return;
  }
  const map = (state.packs[tab] = state.packs[tab] || {}), mode = getChoice(tab, key);
  if (isKey && (!value || (key !== value && Object.hasOwn(map, value)))) {
    input.value = key; toast(azuT('i18n.choose_a_unique_nonempty_key', '請輸入不重複且非空白的鍵值。'), true); return;
  }
  if (isKey && key === value) return;
  if (!isKey && !value && ((tab === 'zh_to_en' && mode === 'en') || (tab === 'shared_ui_zh' && mode === 'zh'))) {
    input.value = map[key]; toast(azuT('i18n.the_selected_default_needs_a_value', '目前的預設語系欄位不可為空。'), true); return;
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
  }, false, { keepLimit: true, keepScroll: true });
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
  const rLang = resolveLocaleKey(state.cmpRight || 'en');
  const isPair = tab === 'zh_to_en';
  const isSem = isSemanticLocalesMode() && isPair;
  const isMatrix = isSem && state.tableLayout === 'matrix';
  const keyPh = tab === patternTab
    ? azuT('i18n.ph_regex_pattern', '輸入正則樣式（例：^共\\s*(\\d+)\\s*筆$）')
    : (tab.startsWith('shared_ui_')
      ? azuT('i18n.ph_component_key', '輸入元件鍵名 (Key)')
      : (tab.startsWith('en_to_')
        ? azuT('i18n.ph_en_source', '輸入英文原文 (EN)')
        : (isSem ? azuT('i18n.ph_semantic_key', '輸入語意鍵名（例：hub.my_key）') : azuT('i18n.enter_chinese_source_key', '輸入中文原文 / Key'))));
  tr.innerHTML =
    `<td${isMatrix ? ' colspan="2"' : ''}><input class="in-new-k" placeholder="${esc(keyPh)}" /></td>` +
    `<td><input class="in-new-v" placeholder="${esc(tab === patternTab ? azuT('i18n.ph_en_replace_fmt', '輸入英文替換格式（例：Total $1）') : azuT('i18n.enter_translation_leave_blank_to_fal', { p1: isPair ? rLang.toUpperCase() : tab.replace(/^(?:shared_ui_|en_to_)/, '').toUpperCase() }, '輸入目標譯文 ({p1})，留空將依 EN → ZH → JA 回退'))}" /></td>` +
    `<td><div class="row-actions">` +
      `<button type="button" class="azu-btn small primary btn-commit-new" title="${azuT('i18n.stage_change_diff_on_save', '加入暫存（儲存時可比對差異）')}">${azuT('common.shared.add', '加入')}</button>` +
      `<button type="button" class="azu-btn small btn-cancel-new" title="${azuT('common.action.cancel', '取消')}"><span data-svg="x"></span></button>` +
    `</div></td>`;
  body.prepend(tr);
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(tr);
  const kIn = tr.querySelector('.in-new-k');
  const vIn = tr.querySelector('.in-new-v');
  const commitNew = () => {
    const k = (kIn.value || '').trim();
    const v = (vIn.value || '').trim();
    if (!k) { toast(azuT('i18n.please_enter_source_text_or_key_firs', '請先輸入原文或 Key'), true); kIn.focus(); return; }
    changeDraft(() => {
      if (tab === patternTab) {
        state.packs[tab] = [[k, v], ...(state.packs[tab] || [])];
      } else if (isSem) {
        for (const loc of getAvailableLocales()) {
          const mapName = 'zh_to_' + resolveLocaleKey(loc);
          const cur = state.packs[mapName] || {};
          const nextVal = resolveLocaleKey(loc) === rLang ? v : (Object.hasOwn(cur, k) ? cur[k] : '');
          state.packs[mapName] = { [k]: nextVal, ...cur };
        }
        if (state.toolGroup && state.toolGroup !== 'all') state.toolIndex[k] = [state.toolGroup];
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
    toast(azuT('i18n.added_to_staging_click_save_to_revie', '已加入暫存列，按下儲存即可檢視差異並寫入'));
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
    const res = await window.azuFetch(apiUrl('/api/i18n-studio/state'), { mask: true, label: azuT('i18n.loading_i18n_dictionary', '正在載入多語系對照表') });
    state.projectMode = (res && res.project_mode) || 'azu_packs';
    state.sourceMode = (res && res.source_mode) || (state.projectMode === 'locales_json_dir' ? 'locales' : 'packs');
    state.availableModes = Array.isArray(res && res.available_modes) ? res.available_modes : [];
    state.packsPath = (res && res.packs_path) || 'tools/i18n_packs.json';
    state.targetDir = (res && res.target_dir) || '';
    const smSel = byId('sourceModeSel');
    if (smSel) {
      if (state.availableModes.length > 1) {
        smSel.innerHTML = state.availableModes.map((m) =>
          `<option value="${m}">${m === 'locales' ? 'tools/locales/*.json' : 'tools/i18n_packs.json'}</option>`
        ).join('');
        smSel.value = state.sourceMode;
        smSel.style.display = '';
      } else {
        smSel.style.display = 'none';
      }
    }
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
    const ok = await window.azuConfirm(azuT('i18n.you_have_unsaved_changes_switch_proj', '尚有未儲存的修改，確定要切換專案並捨棄目前的變更嗎？'));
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
        badge.textContent = azuT('i18n.all_clean', '全部乾淨');
        badge.className = 'scan-badge ok';
        scanBtn.classList.add('all-clean');
      } else {
        badge.textContent = azuT('i18n.missing_orphan', { p1: m, p2: u }, '{p1} 漏譯 · {p2} 孤兒');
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
        `<span class="azu-pill"><span>${azuT('i18n.scanned_files', '掃描檔案：')}</span>${sum.scanned_files || 0}</span>`,
        `<span class="azu-pill ${m ? 'warn' : 'ok'}"><span>${azuT('i18n.missing', '漏譯項目：')}</span>${m}</span>`,
        `<span class="azu-pill ${u ? 'err' : 'ok'}"><span>${azuT('i18n.unused_orphan', '未使用（孤兒）：')}</span>${u}</span>`,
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
  resetSearchAndFilters({ resetEmpty: true, resetGroup: true });
  if (item.section === 'en_to_ja') {
    state.enToLang = 'ja';
    setActiveTab('en_to_lang');
  } else {
    state.cmpLeft = defaultLeftLocale();
    setActiveTab('zh_to_en');
  }
  closeAuditDrawer(true);
  renderTable();
  focusRowValue(item.key);
}

function removeUnusedEntries(targets) {
  if (!targets || !targets.length) return;
  const removeKeys = new Set(targets.map((it) => `${it.section}::${it.key}`));
  const isSem = isSemanticLocalesMode();
  changeDraft(() => {
    for (const it of targets) {
      const sections = (isSem && it.section === 'zh_to_en')
        ? Object.keys(state.packs || {}).filter((k) => k.startsWith('zh_to_') && !k.endsWith('_patterns'))
        : [it.section];
      for (const sec of sections) {
        const map = state.packs && state.packs[sec];
        if (map && Object.hasOwn(map, it.key)) {
          const next = { ...map };
          delete next[it.key];
          state.packs[sec] = next;
        }
      }
    }
  }, false, { keepLimit: true, keepScroll: true });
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
    filesPill.textContent = azuT('i18n.file_s', { p1: state.auditSummary.scanned_files || 0 }, '{p1} 檔');
  }
  if (!body) return;

  if (isMissing) {
    const items = state.missingItems || [];
    if (hint) hint.textContent = azuT('i18n.click_add_to_insert_into_the_diction', '點「加入對照」可直接寫入詞庫並定位至該列。');
    if (addAllBtn) addAllBtn.style.display = items.length > 1 ? '' : 'none';
    if (selSafeBtn) selSafeBtn.style.display = 'none';
    if (batchRmBtn) batchRmBtn.style.display = 'none';

    if (!items.length) {
      body.innerHTML = '<div class="audit-item" style="color:var(--ok);border-color:var(--ok-border);">' + azuT('i18n.no_missing_translations_found_in_the', '掃描範圍內未發現缺少對照的介面字串。') + '</div>';
    } else {
      body.innerHTML = items.map((it, idx) => `
        <div class="audit-item is-missing">
          <div class="audit-item-top">
            <span class="audit-item-key">${esc(it.text)}</span>
            <span class="azu-pill warn">${esc(it.kind || 'text')}</span>
          </div>
          <div class="audit-item-actions">
            <span class="audit-item-meta">${esc(it.source || '')}</span>
            <button type="button" class="azu-btn small primary" data-add-miss="${idx}">${azuT('i18n.add_2', '+ 加入對照')}</button>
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
          resetSearchAndFilters({ resetEmpty: true, resetGroup: true });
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
          toast(azuT('i18n.added_all_entries_to_mapping_filtere', { p1: itemsNow.length }, '已全部加入對照（共 {p1} 筆），已自動篩選缺譯文'));
        }
      };
    }
  } else {
    const items = state.unusedItems || [];
    const checkedCnt = items.filter((x) => x.checked).length;
    if (hint) hint.textContent = azuT('i18n.orphan_entries_not_found_in_project', '未在專案原始碼中出現的孤兒條目；動態拼接字串已自動標記且預設不勾選。');
    if (addAllBtn) addAllBtn.style.display = 'none';
    if (selSafeBtn) selSafeBtn.style.display = items.length ? '' : 'none';
    if (batchRmBtn) {
      batchRmBtn.style.display = items.length ? '' : 'none';
      batchRmBtn.disabled = checkedCnt === 0;
      batchRmBtn.textContent = azuT('i18n.remove_selected', { p1: checkedCnt }, '移除已勾選 ({p1})');
    }
    if (!items.length) {
      body.innerHTML = '<div class="audit-item" style="color:var(--ok);border-color:var(--ok-border);">' + azuT('i18n.no_unused_orphan_strings_found_in_th', '詞庫中沒有未使用的孤兒字串。') + '</div>';
    } else {
      const slice = items.slice(0, state.unusedRenderLimit);
      const cardsHtml = slice.map((it, idx) => {
        const badge = it.dynamic_risk
          ? '<span class="azu-pill warn" title="' + azuT('i18n.this_string_may_be_assembled_dynamic', '此字串可能由程式動態拼接，請先確認再移除') + '">' + azuT('i18n.dynamic_risk', '疑似動態拼接') + '</span>'
          : '<span class="azu-pill err">' + azuT('i18n.unreferenced', '未引用') + '</span>';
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
              <span>${esc(azuT('i18n.section_label', { p1: it.section }, '區段：{p1}'))}</span>
              <span>·</span>
              <span>${esc(it.value || azuT('i18n.empty', '（空譯文）'))}</span>
            </div>
            <div class="audit-item-actions">
              <button type="button" class="azu-btn small" data-unused-loc="${idx}">${azuT('i18n.locate_row', '左側定位')}</button>
              <button type="button" class="azu-btn small danger" data-unused-rm="${idx}">${azuT('common.shared.remove', '移除')}</button>
            </div>
          </div>
        `;
      }).join('');
      const moreHtml = items.length > slice.length
        ? `<button type="button" id="auditLoadMoreUnusedBtn" class="azu-btn small" style="align-self:center;">${esc(azuT('i18n.load_more_orphans', { p1: slice.length, p2: items.length }, '載入更多孤兒項目（已顯示 {p1} / {p2}）'))}</button>`
        : '';
      body.innerHTML = cardsHtml + moreHtml;

      body.querySelectorAll('[data-unused-chk]').forEach((cb) => {
        cb.onchange = () => {
          const it = state.unusedItems[Number(cb.dataset.unusedChk)];
          if (it) it.checked = cb.checked;
          const cnt = state.unusedItems.filter((x) => x.checked).length;
          if (batchRmBtn) {
            batchRmBtn.disabled = cnt === 0;
            batchRmBtn.textContent = azuT('i18n.remove_selected', { p1: cnt }, '移除已勾選 ({p1})');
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
          toast(azuT('i18n.removed_1_unused_entry_from_draft', '已從草稿移除 1 筆未使用條目'));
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
  const res = await window.azuFetch(apiUrl('/api/i18n-studio/scan'), { label: azuT('i18n.scanning_missing_unused_strings', '正在掃描詞庫漏譯與孤兒字串') });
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
  const body = { packs };
  if (state.targetDir) body.target_dir = state.targetDir;
  if (state.sourceMode) body.source_mode = state.sourceMode;
  const prev = await window.azuFetch('/api/i18n-studio/preview', { method: 'POST', body, label: azuT('i18n.generating_diff_preview', '正在產生差異預覽') });
  window.AzuSaveGuard.confirmAndSave({
    title: azuT('i18n.save_translation_table', { p1: state.packsPath || 'tools/i18n_packs.json' }, '儲存多語系對照表 ({p1})'),
    files: prev.files || [],
    emptyMessage: azuT('i18n.no_changes_compared_to_disk_nothing', '目前內容與磁碟完全一致，無須儲存'),
    confirmLabel: azuT('i18n.confirm_save', '確認儲存'),
    onConfirm: async () => {
      const saved = await window.azuFetch('/api/i18n-studio/save', { method: 'POST', body, label: azuT('i18n.saving_i18n_dictionary', '正在儲存多語系對照表') });
      if (!state.targetDir && state.projectMode === 'azu_packs') {
        window.AZU_I18N_PACKS = packs;
        if (window.azuApplyI18n) window.azuApplyI18n();
      }
      state.tracker.markClean(snapshot);
      state.tracker.sync();
      toast(azuT('i18n.saved_i18n_dictionary', '已儲存多語系對照表'));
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
  if (!(await window.azuConfirm(azuT('i18n.remove_selected_unused_entry_s_from', { p1: picked.length }, '確定要從詞庫草稿移除已勾選的 {p1} 筆未使用條目嗎？按 Ctrl+S 儲存後才會寫入磁碟。'), { danger: true }))) return;
  removeUnusedEntries(picked);
  toast(azuT('i18n.removed_unused_entry_s_press_ctrl_s', { p1: picked.length }, '已移除 {p1} 筆未使用條目（按 Ctrl+S 儲存）'));
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && state.auditOpen) closeAuditDrawer(true);
});
document.getElementById('reloadBtn').onclick = () => loadState(false);
if (byId('sourceModeSel')) {
  byId('sourceModeSel').addEventListener('change', (e) => {
    state.sourceMode = String(e.target.value || 'locales');
    loadState(true);
  });
}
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
  const optsHtml = '<option value="auto">' + azuT('i18n.follow_language_switcher_default', '跟隨語系切換（預設）') + '</option>'
    + locs.map((c) => `<option value="${esc(c)}">${esc(azuT('i18n.display_all_as_locale', { p1: localeLabel(c) }, '統一以 {p1} 顯示'))}</option>`).join('');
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




const LOCALE_LABELS = {
  get zh() { return azuT('i18n.traditional_chinese_zh_hant', '繁體中文 (zh-Hant)'); },
  get 'zh-Hant'() { return azuT('i18n.traditional_chinese_zh_hant', '繁體中文 (zh-Hant)'); },
  en: 'English (EN)',
  get ja() { return azuT('i18n.japanese_ja', '日本語 (JA)'); },
};
function getAvailableLocales() {
  const p = state.packs || {};
  if (isSemanticLocalesMode()) {
    const found = new Set();
    const pol = (p.policy && Array.isArray(p.policy.locales)) ? p.policy.locales : [];
    pol.forEach((c) => {
      const clean = String(c || '').trim();
      if (clean) found.add(clean === 'zh' ? 'zh-Hant' : clean);
    });
    Object.keys(p).forEach((k) => {
      if (k.startsWith('zh_to_') && !k.endsWith('_patterns')) {
        const loc = k.slice(6);
        if (loc) found.add(loc === 'zh' ? 'zh-Hant' : loc);
      }
    });
    if (!found.size) { found.add('zh-Hant'); found.add('en'); found.add('ja'); }
    const preferred = ['zh-Hant', 'en', 'ja'];
    const ordered = preferred.filter((c) => found.has(c));
    for (const c of found) if (!ordered.includes(c)) ordered.push(c);
    return ordered;
  }
  const set = new Set(['en', 'zh', 'ja']);
  Object.keys(p).forEach((k) => {
    if (k.startsWith('en_to_')) set.add(k.slice(6));
    if (k.startsWith('zh_to_') && !k.endsWith('_patterns')) {
      const loc = k.slice(6);
      if (loc && loc !== 'zh-Hant') set.add(loc);
    }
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
  if (isSemanticLocalesMode()) {
    const loc = resolveLocaleKey(lang);
    const map = state.packs['zh_to_' + loc];
    return (map && Object.hasOwn(map, zhKey) && map[zhKey] != null) ? String(map[zhKey]) : '';
  }
  if (lang === 'zh') return zhKey;
  const enVal = (state.packs.zh_to_en && state.packs.zh_to_en[zhKey]) || '';
  if (lang === 'en') return enVal;
  const enMap = state.packs['en_to_' + lang];
  if (enVal && enMap && enMap[enVal]) return enMap[enVal];
  const zhMap = state.packs['zh_to_' + lang];
  return (zhMap && zhMap[zhKey]) || '';
}
function getFallbackHint(zhKey, targetLang) {
  const normTgt = resolveLocaleKey(targetLang);
  const order = (isSemanticLocalesMode() ? ['en', 'zh-Hant', 'ja'] : ['en', 'zh', 'ja']).filter((c) => c !== normTgt);
  for (const c of order) {
    const v = getLocaleValue(zhKey, c);
    if (v) return azuT('i18n.reuse', { p1: c.toUpperCase(), p2: v }, '[沿用 {p1}] {p2}');
  }
  return '';
}
function renderLocaleControls() {
  const locs = getAvailableLocales();
  const defLeft = defaultLeftLocale(locs);
  const defRight = locs.includes('en') ? 'en' : (locs[1] || locs[0]);
  state.cmpLeft = state.cmpLeft || defLeft;
  state.cmpRight = state.cmpRight || defRight;
  if (!locs.includes(state.cmpLeft)) state.cmpLeft = defLeft;
  if (!locs.includes(state.cmpRight)) state.cmpRight = defRight;

  syncPolicyUi();
  const slots = byId('extraLocaleSlots');
  if (slots) {
    slots.innerHTML = locs.map((c) => {
      const isCore = c === 'en' || c === 'zh' || c === 'zh-Hant';
      const hasAny = isCore
        || Object.values((state.packs && state.packs['en_to_' + c]) || {}).some(Boolean)
        || Object.values((state.packs && state.packs['zh_to_' + c]) || {}).some(Boolean)
        || Object.values((state.packs && state.packs['shared_ui_' + c]) || {}).some(Boolean);
      const label = c === 'en' ? 'EN' : (c === 'zh' ? 'zh-Hant' : c);
      return `<span class="azu-pill${isCore ? ' ok' : ''}" title="${esc(azuT('i18n.enabled_locale_tip', { p1: label }, '已啟用語系：{p1}'))}">${esc(label)}${hasAny ? '' : ' ' + azuT('i18n.blank_fallback', '(留空回退)')}</span>`;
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
  }
  const seg = byId('layoutModeSeg');
  if (seg) {
    seg.style.display = (isSemanticLocalesMode() && state.tab === 'zh_to_en') ? 'inline-flex' : 'none';
    seg.querySelectorAll('button[data-layout]').forEach((b) => {
      const active = b.dataset.layout === state.tableLayout;
      b.classList.toggle('active', active);
      b.setAttribute('aria-selected', active ? 'true' : 'false');
    });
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
      kh.textContent = azuT('i18n.regex_pattern', '正則樣式 (Pattern)');
      vh.textContent = azuT('i18n.replacement', '替換格式 (Replacement)');
    } else if (state.tab === 'en_to_lang') {
      const lc = state.enToLang || 'zh';
      kh.textContent = azuT('i18n.english_source_en', '英文原文 (EN)');
      vh.textContent = azuT('i18n.translation', { p1: localeLabel(lc) }, '{p1} 譯文');
    } else if (state.tab === 'shared_ui') {
      const lc = state.sharedUiLang || 'zh';
      kh.textContent = azuT('i18n.component_key', '元件鍵名 (Key)');
      vh.textContent = azuT('i18n.display_text', { p1: localeLabel(lc) }, '{p1} 顯示文字');
    } else {
      kh.textContent = azuT('i18n.source_language', { p1: localeLabel(state.cmpLeft) }, '來源語言：{p1}');
      vh.textContent = azuT('i18n.mapping_edit_target', { p1: localeLabel(state.cmpRight) }, '對照／編輯目標：{p1}');
    }
  }
}
byId('cmpLeftLang')?.addEventListener('change', (e) => { state.cmpLeft = e.target.value; renderTable(); });
byId('cmpRightLang')?.addEventListener('change', (e) => { state.cmpRight = e.target.value; renderTable(); });
byId('swapCmpLangBtn')?.addEventListener('click', () => {
  const prevL = state.cmpLeft;
  state.cmpLeft = state.cmpRight;
  state.cmpRight = prevL;
  renderTable();
});
byId('toolGroupSel')?.addEventListener('change', (e) => {
  state.toolGroup = e.target.value || 'all';
  renderTable();
});
byId('toggleToolChipsBtn')?.addEventListener('click', () => {
  state.showToolChips = !state.showToolChips;
  byId('toggleToolChipsBtn')?.classList.toggle('active', state.showToolChips);
  byId('toolFilterBar')?.classList.toggle('is-collapsed', !state.showToolChips);
});
byId('layoutModeSeg')?.querySelectorAll('button[data-layout]').forEach((b) => {
  b.addEventListener('click', () => {
    if (state.tableLayout === b.dataset.layout) return;
    state.tableLayout = b.dataset.layout;
    renderTable({ keepLimit: true, keepScroll: true });
  });
});

if (byId('addLocaleBtn')) {
  byId('addLocaleBtn').addEventListener('click', async () => {
    const raw = await window.azuPrompt(azuT('i18n.enter_locale_code_to_add_e_g_ja_ko_f', '請輸入要新增的語言代碼（例如 ja、ko、fr、de；預設全留空，依 EN → ZH → JA 自動回退）：'), 'ko');
    if (!raw) return;
    const code = raw.trim().toLowerCase().replace(/[^a-z0-9_-]/g, '');
    const existingLower = new Set(getAvailableLocales().map((c) => c.toLowerCase()));
    if (!code || code === 'zh' || code === 'en' || code === 'zh-hant' || existingLower.has(code)) {
      toast(azuT('i18n.please_enter_a_valid_locale_code_not', '請輸入尚未內建的有效語言代碼（例如 ko、fr、de）'), true);
      return;
    }
    changeDraft(() => {
      const isSem = isSemanticLocalesMode();
      if (isSem) {
        const seed = {};
        for (const k of Object.keys((state.packs && state.packs.zh_to_en) || {})) seed[k] = '';
        state.packs['zh_to_' + code] = seed;
      } else {
        if (isExternalTableMode()) state.packs['zh_to_' + code] = state.packs['zh_to_' + code] || {};
        state.packs['en_to_' + code] = state.packs['en_to_' + code] || {};
        state.packs['shared_ui_' + code] = state.packs['shared_ui_' + code] || {};
      }
      state.packs.policy = state.packs.policy || { default_display: 'auto' };
      const curLocs = Array.isArray(state.packs.policy.locales) ? state.packs.policy.locales.slice() : ['en', 'zh-Hant', 'ja'];
      if (!curLocs.some((c) => String(c).toLowerCase() === code)) curLocs.push(code);
      state.packs.policy.locales = curLocs;
    });
    state.cmpRight = code;
    renderTable();
    toast(azuT('i18n.added_language_blank_by_default_auto', { p1: code }, '已新增語言「{p1}」（預設全留空，依 EN → ZH → JA 自動回退），按儲存即可寫入'));
  });
}
if (window.azuBindExpandToggle) {
  window.azuBindExpandToggle({ btn: 'tblExpandBtn', target: 'dictTblWrap' });
}

  if (window.azuBindDomTableSort) { document.querySelectorAll('table.azu-table, table').forEach(window.azuBindDomTableSort); }

if (typeof window.azuRegisterCommands === 'function') {
  window.azuRegisterCommands([
    { id: 'i18n-run-scan', get label() { return azuT('i18n.scan_untranslated_strings', '掃描未翻譯字串'); }, cat: 'i18n Studio', keywords: 'scan untranslated i18n', run: () => { const b = document.getElementById('scanBtn'); if (b) b.click(); } },
  ]);
}

window.addEventListener('azu:langchange', () => { try { syncProjectModeUi(); syncDirty(); renderToolFilterBar(); renderLocaleControls(); syncAuditBadges(); renderTable(); } catch (_) {} });
