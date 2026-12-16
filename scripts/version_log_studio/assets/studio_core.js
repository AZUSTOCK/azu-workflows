const _rawTok = window.AZU_VLS_TOKEN;
const TOKEN = (_rawTok && _rawTok !== '__STUDIO_TOKEN__') ? _rawTok : '';
const _rawPrefix = window.AZU_VLS_API_PREFIX;
const API_PREFIX = (_rawPrefix && _rawPrefix !== '__VLS_API_PREFIX__') ? _rawPrefix : '/api';
const IS_HOSTED = API_PREFIX === '/api/vls';
const state = { root: '', data: null, activeVer: '', origMd: '', origDetailJson: '', dirty: false,
  edMode: (function(){ try { return localStorage.getItem('azu_vls_ed_mode') === 'blocks' ? 'blocks' : 'raw'; } catch { return 'raw'; } })(), palette: {}, discoverList: [] };
let _embedCfg = null;
let _embedRawCfg = null;
let _repoCtx = null;
let _dcPreviewTimer = null;
let _embedSyncSeq = 0;
function bumpEmbedSyncSeq() { _embedSyncSeq += 1; }
function syncEmbedTabTarget(forceReloadList = false) {
  const ifr = document.getElementById('embed-tab-iframe');
  if (!ifr || !ifr.dataset.loaded) return;
  const targetDir = state.root || '';
  const ver = state.activeVer || '';
  const targetChanged = ifr.dataset.loadedTarget !== targetDir;
  const seqChanged = Number(ifr.dataset.syncedSeq || 0) !== _embedSyncSeq;
  if (!targetChanged && !seqChanged && !forceReloadList && ifr.dataset.syncedVer === ver) return;
  ifr.dataset.loadedTarget = targetDir;
  ifr.dataset.syncedSeq = String(_embedSyncSeq);
  ifr.dataset.syncedVer = ver;
  if (!ifr.contentWindow) return;
  try {
    if (targetChanged || seqChanged || forceReloadList) {
      ifr.contentWindow.postMessage({ type: 'azu-set-target', target_dir: targetDir, version: ver }, '*');
    } else if (ver) {
      ifr.contentWindow.postMessage({ type: 'azu-select-version', target_dir: targetDir, version: ver }, '*');
    }
  } catch {}
}
function syncWorkflowTabTarget() {
  const wfrNow = document.getElementById('workflow-tab-iframe');
  if (wfrNow && wfrNow.src && wfrNow.src !== 'about:blank' && wfrNow.dataset.loadedTarget !== (state.root || '')) {
    wfrNow.src = '/wizard?embedded_tab=1&locked_repo=1&target=' + encodeURIComponent(state.root || '');
    wfrNow.dataset.loadedTarget = state.root || '';
  }
}

const _bkLink = document.getElementById('back-wizard-link');
if (_bkLink) {
  _bkLink.addEventListener('click', (e) => {
    const wfTab = document.querySelector('.mode-tabs .tab[data-tab="workflow"]');
    if (IS_HOSTED && wfTab && !wfTab.disabled && wfTab.style.display !== 'none') {
      e.preventDefault();
      wfTab.click();
    }
  });
}
if (!IS_HOSTED) {
  if (_bkLink) _bkLink.style.display = 'none';
  document.querySelectorAll('.mode-tabs .tab[data-tab="embed"], .mode-tabs .tab[data-tab="workflow"]').forEach((b) => {
    b.style.display = 'none';
    b.disabled = true;
  });
  const sh = document.getElementById('standalone-hub-hint');
  if (sh) sh.classList.add('show');
}

function esc(s) { return window.azuEsc(s); }

function parseSemver(v) {
  const m = String(v || '').trim().match(/^[A-Za-z]?(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?$/);
  return m ? [Number(m[1]), Number(m[2]), Number(m[3]), Number(m[4] || 0)] : null;
}
function cmpSemver(a, b) {
  const ta = parseSemver(a), tb = parseSemver(b);
  if (!ta || !tb) return 0;
  for (let i = 0; i < 4; i++) { if (ta[i] !== tb[i]) return ta[i] - tb[i]; }
  return 0;
}

let _loadingCount = 0;
function setLoading(on, label = '正在處理') {
  const bar = document.getElementById('loading-bar');
  const lbl = document.getElementById('loading-label');
  const pfDlg = document.getElementById('preflightModal');
  const pfPill = document.getElementById('pf-busy-pill');
  const pfLbl = document.getElementById('pf-busy-label');
  _loadingCount = Math.max(0, _loadingCount + (on ? 1 : -1));
  const active = _loadingCount > 0;
  const inPf = Boolean(pfDlg && pfDlg.open);
  if (on && lbl) window.azuSetText(lbl, label);
  if (on && pfLbl) window.azuSetText(pfLbl, label);
  if (pfPill) pfPill.classList.toggle('show', active && inPf);
  if (bar) bar.classList.toggle('show', active && !inPf);
}

function toast(msg, isErr = false) { if (window.azuToast) window.azuToast(msg, Boolean(isErr)); }

function withRoot(url) {
  if (!state.root) return url;
  return url + (url.includes('?') ? '&' : '?') + 'root=' + encodeURIComponent(state.root);
}

async function api(subPath, method = 'GET', body = null) {
  const full = API_PREFIX + subPath;
  const opts = { method, headers: {}, label: false, silent: true, checkOk: false };
  if (body !== null) {
    if (TOKEN && TOKEN !== ('__STUDIO_' + 'TOKEN__')) opts.headers['X-Studio-Token'] = TOKEN;
    opts.body = state.root ? Object.assign({ root: state.root }, body) : body;
  }
  return window.azuFetch(method === 'GET' ? withRoot(full) : full, opts);
}

// === Undo / Redo History Engine for #log-editor (Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y) ===
const edHistory = { stack: [], idx: -1, timer: null };
function _isComposing(e) {
  return window.azuIsComposing ? window.azuIsComposing(e) : Boolean(e && e.isComposing);
}
function _isPlainEnter(e) {
  return window.azuIsPlainEnter ? window.azuIsPlainEnter(e) : Boolean(e && e.key === 'Enter' && !_isComposing(e));
}
function _captureEditorSnap(ta) {
  const start = ta ? (ta.selectionStart || 0) : 0;
  const end = ta ? (ta.selectionEnd ?? start) : start;
  return {
    val: ta ? String(ta.value || '') : '',
    pos: start,
    selStart: start,
    selEnd: end,
    scrollTop: ta ? (ta.scrollTop || 0) : 0,
  };
}
function _commitEditorSnap(snap) {
  const cur = edHistory.stack[edHistory.idx];
  if (cur && cur.val === snap.val) return false;
  edHistory.stack = edHistory.stack.slice(0, edHistory.idx + 1);
  edHistory.stack.push(snap);
  if (edHistory.stack.length > 80) edHistory.stack.shift();
  edHistory.idx = edHistory.stack.length - 1;
  return true;
}
function _hasPendingEditorDelta() {
  const ta = document.getElementById('log-editor');
  const cur = edHistory.stack[edHistory.idx];
  return Boolean(ta && cur && ta.value !== cur.val);
}
function syncUndoButtons() {
  const undoBtn = document.getElementById('undo-btn');
  const redoBtn = document.getElementById('redo-btn');
  const hasPending = _hasPendingEditorDelta();
  if (undoBtn) undoBtn.disabled = edHistory.idx <= 0 && !hasPending;
  if (redoBtn) redoBtn.disabled = hasPending || edHistory.idx < 0 || edHistory.idx >= edHistory.stack.length - 1;
}
function resetEditorHistory(val) {
  clearTimeout(edHistory.timer);
  edHistory.timer = null;
  edHistory.stack = [{ val: String(val || ''), pos: 0, selStart: 0, selEnd: 0, scrollTop: 0 }];
  edHistory.idx = 0;
  syncUndoButtons();
}
function flushEditorSnapshot() {
  clearTimeout(edHistory.timer);
  edHistory.timer = null;
  const ta = document.getElementById('log-editor');
  if (!ta) return false;
  const committed = _commitEditorSnap(_captureEditorSnap(ta));
  syncUndoButtons();
  return committed;
}
function pushEditorSnapshot(immediate = false) {
  const ta = document.getElementById('log-editor');
  if (!ta) return;
  clearTimeout(edHistory.timer);
  edHistory.timer = null;
  if (immediate) {
    _commitEditorSnap(_captureEditorSnap(ta));
    syncUndoButtons();
    return;
  }
  syncUndoButtons();
  edHistory.timer = setTimeout(() => {
    edHistory.timer = null;
    const curTa = document.getElementById('log-editor');
    if (curTa) _commitEditorSnap(_captureEditorSnap(curTa));
    syncUndoButtons();
  }, 350);
}
function applyEditorStep(dir) {
  if (dir < 0) {
    flushEditorSnapshot();
  } else {
    clearTimeout(edHistory.timer);
    edHistory.timer = null;
  }
  const next = edHistory.idx + dir;
  if (next < 0 || next >= edHistory.stack.length) {
    syncUndoButtons();
    return false;
  }
  edHistory.idx = next;
  const snap = edHistory.stack[next];
  const ta = document.getElementById('log-editor');
  ta.value = snap.val;
  if (state.edMode === 'blocks') {
    if (ta._azuMdHl) ta._azuMdHl.sync();
    renderLogBlocks();
  } else {
    ta.focus();
    const sPos = Math.min(snap.selStart ?? snap.pos ?? 0, snap.val.length);
    const ePos = Math.min(snap.selEnd ?? sPos, snap.val.length);
    ta.selectionStart = sPos;
    ta.selectionEnd = ePos;
    ta.scrollTop = snap.scrollTop || 0;
    if (ta._azuMdHl) ta._azuMdHl.sync();
  }
  syncUndoButtons();
  syncLogDirty();
  updateLivePreview(true);
  return true;
}

// === Markdown renderer with data-src-line for live scroll sync ===
function _matchFenceLine(line) {
  const m = String(line || '').match(/^ {0,3}(`{3,}|~{3,})(.*)$/);
  return m ? { marker: m[1], tail: m[2] || '' } : null;
}
function _isFenceClose(fm, openMark) {
  return Boolean(fm && openMark && fm.marker[0] === openMark[0] && fm.marker.length >= openMark.length && !fm.tail.trim());
}
function mapScopeTabLabel(title) {
  const raw = String(title || '').trim().replace(/[ \t]+#+[ \t]*$/, '').trim();
  if (/^frontend\b/i.test(raw)) return '前端';
  if (/^(?:tooling|backend|build|pipeline|dev\s*tools)\b/i.test(raw)) return '工具與建置';
  if (/^docs?\b/i.test(raw)) return '文件';
  const stripped = raw.replace(/\s*\([^)]*\)\s*$/, '').trim();
  return stripped || raw;
}
function _slugifyHeading(text) {
  const s = String(text || '').trim().toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]+/g, '-').replace(/^-+|-+$/g, '');
  return s || 'sec';
}
let _pvActiveScopeTab = 'all';
function enhancePreviewScopeTabs(pv) {
  if (!pv) return;
  const children = Array.from(pv.children);
  const h2Indices = [];
  children.forEach((el, idx) => { if (el.tagName === 'H2') h2Indices.push(idx); });
  if (h2Indices.length < 2) { _pvActiveScopeTab = 'all'; return; }
  const groups = h2Indices.map((startIdx, gIdx) => {
    const endIdx = gIdx + 1 < h2Indices.length ? h2Indices[gIdx + 1] : children.length;
    const nodes = children.slice(startIdx, endIdx);
    const hasH3 = nodes.some(n => n.tagName === 'H3');
    return { h2: nodes[0], nodes, hasH3 };
  });
  if (!groups.every(g => g.hasH3)) { _pvActiveScopeTab = 'all'; return; }

  const preambleNodes = children.slice(0, h2Indices[0]);
  const usedIds = new Map();
  const makeUniqueId = (base) => {
    const n = (usedIds.get(base) || 0) + 1;
    usedIds.set(base, n);
    return n === 1 ? base : `${base}-${n}`;
  };

  let totalItems = 0;
  const tabMeta = [];
  const scopeSections = groups.map((g, idx) => {
    const title = (g.h2.textContent || '').trim();
    const label = mapScopeTabLabel(title);
    const scopeSlug = _slugifyHeading(title);
    g.h2.id = makeUniqueId(`md-sys-${scopeSlug}`);
    const secEl = document.createElement('section');
    secEl.className = 'azu-preview-scope-sec';
    secEl.dataset.scopeIdx = String(idx);
    g.nodes.forEach(n => {
      if (n.tagName === 'H3') {
        const subSlug = _slugifyHeading((n.textContent || '').trim());
        n.id = makeUniqueId(`md-sys-${scopeSlug}-${subSlug}`);
      }
      secEl.appendChild(n);
    });
    const cnt = secEl.querySelectorAll('ol > li, ul > li').length;
    totalItems += cnt;
    tabMeta.push({ key: String(idx), label, count: cnt });
    return secEl;
  });

  if (_pvActiveScopeTab !== 'all' && !tabMeta.some(t => t.key === _pvActiveScopeTab)) {
    _pvActiveScopeTab = 'all';
  }
  const tabBar = document.createElement('div');
  tabBar.className = 'azu-preview-tabs';
  tabBar.setAttribute('role', 'tablist');
  const allTabs = [{ key: 'all', label: '全部', count: totalItems }, ...tabMeta];
  allTabs.forEach(t => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'azu-preview-tab' + (t.key === _pvActiveScopeTab ? ' active' : '');
    btn.setAttribute('role', 'tab');
    btn.setAttribute('aria-selected', t.key === _pvActiveScopeTab ? 'true' : 'false');
    btn.dataset.scopeTab = t.key;
    const trLbl = window.azuTranslateText ? window.azuTranslateText(t.label) : t.label;
    btn.innerHTML = `<span>${esc(trLbl)}</span><span class="azu-preview-tab-cnt">(${t.count})</span>`;
    btn.onclick = () => {
      _pvActiveScopeTab = t.key;
      tabBar.querySelectorAll('.azu-preview-tab').forEach(b => {
        const on = b.dataset.scopeTab === t.key;
        b.classList.toggle('active', on);
        b.setAttribute('aria-selected', on ? 'true' : 'false');
      });
      scopeSections.forEach((sec, sIdx) => {
        const hide = t.key !== 'all' && String(sIdx) !== t.key;
        sec.hidden = hide;
      });
      _refreshPreviewLineCache(pv);
      renderPreviewToc();
      const scroller = document.getElementById('md-preview-scroll') || document.getElementById('preview-col');
      if (scroller) {
        const sRect = scroller.getBoundingClientRect();
        const bRect = tabBar.getBoundingClientRect();
        if (bRect.top <= sRect.top + 1 && scroller.scrollTop > tabBar.offsetTop) {
          scroller.scrollTo({ top: Math.max(0, tabBar.offsetTop), behavior: 'smooth' });
        }
      }
    };
    tabBar.appendChild(btn);
  });

  pv.innerHTML = '';
  preambleNodes.forEach(n => pv.appendChild(n));
  pv.appendChild(tabBar);
  scopeSections.forEach((sec, sIdx) => {
    sec.hidden = _pvActiveScopeTab !== 'all' && String(sIdx) !== _pvActiveScopeTab;
    pv.appendChild(sec);
  });
}

function renderMd(md) {
  return window.azuRenderMarkdown(md, { headingPrefix: 'vls-h-', sourceLineAttr: true }).html;
}

let _lastFlashEl = null;
function _flashPreviewNode(node) {
  if (!node) return;
  if (_lastFlashEl) _lastFlashEl.classList.remove('sync-flash');
  node.classList.add('sync-flash');
  _lastFlashEl = node;
  setTimeout(() => node.classList.remove('sync-flash'), 750);
}

function _scrollPreviewColTo(node) {
  const scroller = document.getElementById('md-preview-scroll') || document.getElementById('preview-col');
  if (!scroller || !node || node.closest('[hidden]')) return;
  const tabBar = scroller.querySelector('.azu-preview-tabs');
  const stickyOffset = tabBar ? (tabBar.offsetHeight + 8) : 0;
  const sRect = scroller.getBoundingClientRect();
  const tRect = node.getBoundingClientRect();
  const pad = Math.max(stickyOffset, scroller.clientHeight * 0.24);
  const nextTop = scroller.scrollTop + (tRect.top - sRect.top) - pad;
  scroller.scrollTo({ top: Math.max(0, nextTop), behavior: 'smooth' });
}

let _tocBtnEntries = [];
let _activeTocBtn = null;
let _pvLineEntries = [];

function _bsearchFloor(entries, targetLine) {
  let lo = 0, hi = entries.length - 1, ans = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (entries[mid].line <= targetLine) { ans = mid; lo = mid + 1; }
    else hi = mid - 1;
  }
  return entries[ans] || null;
}

function _refreshPreviewLineCache(pv) {
  if (!pv) { _pvLineEntries = []; return; }
  _pvLineEntries = Array.from(pv.querySelectorAll('[data-src-line]'))
    .filter(n => !n.closest('[hidden]'))
    .map(el => ({ el, line: Number(el.getAttribute('data-src-line') || 0) }));
}

function _highlightTocForLine(curLine) {
  if (!_tocBtnEntries.length) return;
  const hit = _bsearchFloor(_tocBtnEntries, curLine);
  const nextEl = hit ? hit.el : null;
  if (_activeTocBtn === nextEl) return;
  if (_activeTocBtn) _activeTocBtn.classList.remove('active');
  if (nextEl) nextEl.classList.add('active');
  _activeTocBtn = nextEl;
}

function renderPreviewToc() {
  const tocBox = document.getElementById('preview-toc');
  const tocList = document.getElementById('preview-toc-list');
  const tocCount = document.getElementById('preview-toc-count');
  const pv = document.getElementById('md-preview');
  if (!tocBox || !tocList || !pv) return;
  _activeTocBtn = null;
  const headings = Array.from(pv.querySelectorAll('h1[data-src-line], h2[data-src-line], h3[data-src-line]')).filter(h => !h.closest('[hidden]'));
  if (!headings.length) {
    _tocBtnEntries = [];
    tocBox.classList.remove('show');
    tocList.innerHTML = '';
    return;
  }
  tocBox.classList.add('show');
  if (tocCount) tocCount.textContent = `${headings.length} 節`;
  tocList.innerHTML = headings.map((h, idx) => {
    const lvl = Number(h.tagName.slice(1)) || 1;
    const ln = Number(h.getAttribute('data-src-line') || 1);
    return `<button type="button" class="preview-toc-item lvl-${lvl}" data-toc-line="${ln}" data-toc-idx="${idx}" title="跳至第 ${ln} 行">${esc(h.textContent.trim())}</button>`;
  }).join('');
  _tocBtnEntries = Array.from(tocList.querySelectorAll('.preview-toc-item')).map(btn => {
    const ln = Number(btn.dataset.tocLine || 1);
    btn.onclick = () => {
      const targetHeading = headings[Number(btn.dataset.tocIdx || 0)];
      _scrollPreviewColTo(targetHeading);
      _flashPreviewNode(targetHeading);
      jumpEditorToLine(ln);
      _highlightTocForLine(ln);
      const wrap = document.getElementById('toc-wrap');
      if (wrap) wrap.classList.remove('open');
    };
    return { el: btn, line: ln };
  });
}

function _measureTextareaOffsetTop(ta, charIndex) {
  const style = window.getComputedStyle(ta);
  const mirror = document.createElement('div');
  mirror.setAttribute('aria-hidden', 'true');
  mirror.style.cssText = [
    'position:fixed',
    'top:-99999px',
    'left:-99999px',
    'visibility:hidden',
    'pointer-events:none',
    'white-space:pre-wrap',
    'overflow-wrap:break-word',
    'word-wrap:break-word',
    'box-sizing:border-box',
    `width:${ta.clientWidth}px`,
    `font:${style.font}`,
    `font-family:${style.fontFamily}`,
    `font-size:${style.fontSize}`,
    `font-weight:${style.fontWeight}`,
    `line-height:${style.lineHeight}`,
    `letter-spacing:${style.letterSpacing}`,
    `tab-size:${style.tabSize || 4}`,
    `padding:${style.paddingTop} ${style.paddingRight} ${style.paddingBottom} ${style.paddingLeft}`,
    'border:0',
  ].join(';');
  mirror.appendChild(document.createTextNode(ta.value.slice(0, charIndex)));
  const marker = document.createElement('span');
  marker.textContent = '\u200b';
  mirror.appendChild(marker);
  document.body.appendChild(mirror);
  const y = marker.offsetTop;
  mirror.remove();
  return y;
}

function scrollTextareaToChar(ta, start, end = start) {
  if (!ta) return;
  const exactY = _measureTextareaOffsetTop(ta, start);
  ta.focus({ preventScroll: true });
  ta.setSelectionRange(start, end);
  const targetTop = Math.max(0, exactY - ta.clientHeight * 0.28);
  ta.scrollTo({ top: targetTop, behavior: 'smooth' });
}

function _jumpBlocksViewToLine(lines, lineNo) {
  const wrap = document.getElementById('log-blocks-wrap');
  if (!wrap) return;
  const txt = String(lines[lineNo - 1] || '').trim();
  const findSectionCard = (scopeGroups, parentTitle, secTitle) => {
    if (parentTitle && scopeGroups.length) {
      const scopeEl = scopeGroups.find(g => (g.querySelector('.azu-scope-title-inp')?.value || '').trim() === parentTitle);
      if (scopeEl) {
        const hit = Array.from(scopeEl.querySelectorAll('.lb-card[data-lb-section]')).find(
          c => (c.dataset.lbSection || '').trim() === secTitle
        );
        if (hit) return hit;
      }
    }
    return Array.from(wrap.querySelectorAll('.lb-card[data-lb-section]')).find(
      c => (c.dataset.lbSection || '').trim() === secTitle
    ) || null;
  };
  const findTarget = () => {
    const scopeGroups = Array.from(wrap.querySelectorAll('.azu-scope-group'));
    if (/^#\s+/.test(txt)) return wrap.querySelector('[data-lb-role="preamble"]');
    const hm = txt.match(/^(#{2,3})\s+(.+?)\s*$/);
    if (hm) {
      const level = hm[1].length;
      const title = hm[2].trim();
      if (level === 2 && scopeGroups.length) {
        return scopeGroups.find(g => (g.querySelector('.azu-scope-title-inp')?.value || '').trim() === title) || null;
      }
      let parentTitle = '';
      if (level === 3 && scopeGroups.length) {
        for (let i = lineNo - 2; i >= 0; i--) {
          const sm = String(lines[i] || '').trim().match(/^##\s+(.+?)\s*$/);
          if (sm) { parentTitle = sm[1].trim(); break; }
        }
      }
      return findSectionCard(scopeGroups, parentTitle, title);
    }
    let secTitle = '';
    let secLineIdx = -1;
    let parentTitle = '';
    for (let i = lineNo - 2; i >= 0; i--) {
      const cur = String(lines[i] || '').trim();
      const h3 = cur.match(/^###\s+(.+?)\s*$/);
      const h2 = cur.match(/^##\s+(.+?)\s*$/);
      if (!secTitle && (h3 || (h2 && !scopeGroups.length))) {
        secTitle = (h3 || h2)[1].trim();
        secLineIdx = i;
        if (!scopeGroups.length) break;
      } else if (h2 && scopeGroups.length) {
        parentTitle = h2[1].trim();
        break;
      }
    }
    if (!secTitle) return wrap.querySelector('[data-lb-role="preamble"]');
    const card = findSectionCard(scopeGroups, parentTitle, secTitle);
    if (!card) return null;
    const rows = Array.from(card.querySelectorAll('.lb-row'));
    if (!rows.length) return card;
    const stripped = txt.replace(/^(?:\d+\.|[-*+])\s+/, '').trim();
    if (stripped) {
      const byText = rows.find((r) => {
        const val = (r.querySelector('[data-lb-txt], [data-lb-raw], [data-lb-code]')?.value || '').trim();
        if (val && (val === stripped || val.startsWith(stripped) || stripped.startsWith(val.split('\n')[0].trim()))) return true;
        const src = (r.querySelector('[data-lb-src]')?.value || '').trim();
        return Boolean(src && stripped.includes(src));
      });
      if (byText) return byText;
    }
    let itemOrd = -1;
    for (let i = secLineIdx + 1; i < lineNo; i++) {
      if (/^\s*(?:\d+\.|[-*+])\s+/.test(String(lines[i] || ''))) itemOrd++;
    }
    return rows[itemOrd] || card;
  };
  let target = findTarget();
  if (!target) return;
  let needRerender = false;
  const parentScope = target.closest('.azu-scope-group.collapsed');
  if (parentScope && parentScope.dataset.lbCollapseKey) {
    _lbCollapsedMap[parentScope.dataset.lbCollapseKey] = false;
    needRerender = true;
  }
  const parentCard = target.closest('.lb-card.collapsed');
  if (parentCard && parentCard.dataset.lbCollapseKey) {
    _lbCollapsedMap[parentCard.dataset.lbCollapseKey] = false;
    needRerender = true;
  }
  if (needRerender) {
    renderLogBlocks();
    target = findTarget();
    if (!target) return;
  }
  const wrapRect = wrap.getBoundingClientRect();
  const targetRect = target.getBoundingClientRect();
  const nextTop = Math.max(0, wrap.scrollTop + (targetRect.top - wrapRect.top) - 12);
  wrap.scrollTo({ top: nextTop, behavior: 'smooth' });
  _flashPreviewNode(target);
}

function jumpEditorToLine(lineNo) {
  const ta = document.getElementById('log-editor');
  if (!ta) return;
  const lines = ta.value.split('\n');
  const clamped = Math.max(1, Math.min(lines.length, Number(lineNo) || 1));
  if (state.edMode === 'blocks') {
    _jumpBlocksViewToLine(lines, clamped);
    return;
  }
  let start = 0;
  for (let i = 0; i < clamped - 1; i++) start += lines[i].length + 1;
  const end = start + (lines[clamped - 1] || '').length;
  scrollTextareaToChar(ta, start, end);
}

function syncPreviewScrollToLine(lineNo, { scopeIdx = null, flash = true, onlyIfOffscreen = false } = {}) {
  const pv = document.getElementById('md-preview');
  if (!pv) return;
  const targetLine = Math.max(1, Number(lineNo) || 1);
  if (scopeIdx !== null && scopeIdx !== undefined && _pvActiveScopeTab !== 'all' && _pvActiveScopeTab !== String(scopeIdx)) {
    const tabBtn = pv.querySelector(`.azu-preview-tab[data-scope-tab="${CSS.escape(String(scopeIdx))}"]`);
    if (tabBtn) tabBtn.click();
  }
  _highlightTocForLine(targetLine);
  if (!_pvLineEntries.length) _refreshPreviewLineCache(pv);
  if (!_pvLineEntries.length) return;
  const hit = _bsearchFloor(_pvLineEntries, targetLine);
  const target = hit ? hit.el : _pvLineEntries[0].el;
  const scroller = document.getElementById('md-preview-scroll') || document.getElementById('preview-col');
  let shouldScroll = true;
  if (onlyIfOffscreen && scroller && target && !target.closest('[hidden]')) {
    const tabBar = scroller.querySelector('.azu-preview-tabs');
    const stickyOffset = tabBar ? (tabBar.offsetHeight + 8) : 0;
    const sRect = scroller.getBoundingClientRect();
    const tRect = target.getBoundingClientRect();
    if (tRect.top >= sRect.top + stickyOffset + 8 && tRect.bottom <= sRect.bottom - 16) {
      shouldScroll = false;
    }
  }
  if (shouldScroll) _scrollPreviewColTo(target);
  if (flash) _flashPreviewNode(target);
}

function syncPreviewScrollToCursor() {
  const ta = document.getElementById('log-editor');
  if (!ta || ta.offsetParent === null) return;
  const pos = ta.selectionStart || 0;
  const curLine = ta.value.slice(0, pos).split('\n').length;
  syncPreviewScrollToLine(curLine, { flash: true, onlyIfOffscreen: false });
}

function renderTagPaletteControls() {
  const pal = state.palette || {};
  const keys = Object.keys(pal).length ? Object.keys(pal) : ['FEATURE','UPDATED','PATCH','FIX','MAJOR','REFACTOR','WIP'];
  const sel = document.getElementById('det-status');
  const prev = sel.value;
  sel.innerHTML = keys.map(k => `<option value="${esc(k)}">${esc(k)}</option>`).join('');
  if (prev && keys.includes(prev)) sel.value = prev;
  window.syncVlsStatusPills = function syncVlsStatusPills() {
    const wrap = document.getElementById('det-status-pills');
    const curSel = document.getElementById('det-status');
    if (!wrap || !curSel) return;
    const curVal = String(curSel.value || '').trim().toUpperCase();
    const curPal = state.palette || {};
    const curKeys = Object.keys(curPal).length ? Object.keys(curPal) : ['FEATURE','UPDATED','PATCH','FIX','MAJOR','REFACTOR','WIP'];
    wrap.innerHTML = '<span class="vls-status-quick-label">狀態快選：</span>' + curKeys.map(k => {
      const col = curPal[k] || '#38bdf8';
      const isAct = curVal === String(k).toUpperCase();
      return `<button type="button" class="vls-status-pill${isAct ? ' active' : ''}" style="--tag-col:${esc(col)};" data-vls-status="${esc(k)}"><span class="vls-dot" style="background:${esc(col)};"></span><span>${esc(k)}</span></button>`;
    }).join('');
    wrap.querySelectorAll('[data-vls-status]').forEach(btn => {
      btn.onclick = () => {
        curSel.value = btn.dataset.vlsStatus;
        curSel.dispatchEvent(new Event('change', { bubbles: true }));
        curSel.dispatchEvent(new Event('input', { bubbles: true }));
        window.syncVlsStatusPills();
      };
    });
  };
  if (!sel._vlsPillBound) {
    sel._vlsPillBound = true;
    sel.addEventListener('change', () => { if (typeof window.syncVlsStatusPills === 'function') window.syncVlsStatusPills(); });
  }
  window.syncVlsStatusPills();
  const presets = getLogSectionPresets();
  const bar = document.getElementById('tag-bar');
  const secItems = presets.map(sec =>
    `<button class="tag-menu-item" data-sec="${esc(sec.name)}" type="button" title="依標準順序插入或跳轉至 ## ${esc(sec.name)} 小節"><span class="tm-left"><span class="tm-dot" style="background:${esc(sec.color)};"></span><span>## ${esc(sec.name)}</span></span></button>`
  ).join('');
  const secMenuHtml = `<div class="azu-menu-wrap" id="sec-menu-wrap">
    <button type="button" class="tag-menu-btn" id="sec-menu-btn" title="插入或跳轉至預設 ## H2 小節"><span>## 插入小節 (${presets.length}) ▾</span></button>
    <div class="azu-menu-pop left tag-menu-pop" role="menu">
      ${secItems}
      <div class="tag-menu-div"></div>
      <button type="button" id="add-scope-menu-btn" class="tag-menu-item ui-font" title="新增 ## Scope 分組（雙層 Scoped Changelog 格式）"><span>+ 新增分組 (Scope)</span></button>
      <button type="button" id="sec-cfg-btn" class="tag-menu-item ui-font" title="自訂 H2 預設小節名稱、順序與色票"><span>自訂小節…</span></button>
    </div>
  </div>`;
  const tagItems = keys.map(k => {
    const col = pal[k] || '#38bdf8';
    return `<button class="tag-menu-item" data-ins="# [${esc(k)}] " type="button"><span class="tm-left"><span class="tm-dot" style="background:${esc(col)};"></span><span>[${esc(k)}]</span></span><span class="tm-hex">${esc(col.toUpperCase())}</span></button>`;
  }).join('');
  const tagMenuHtml = `<div class="azu-menu-wrap" id="tag-menu-wrap">
    <button type="button" class="tag-menu-btn" id="tag-menu-btn" title="插入狀態標籤（積木檢視會取代首行 H1 標籤）"><span>+ [TAG] (${keys.length}) ▾</span></button>
    <div class="azu-menu-pop left tag-menu-pop" role="menu">
      ${tagItems}
    </div>
  </div>`;
  const sortHtml = `<button type="button" id="sort-h2-btn" class="tag-menu-btn" title="將所有 ## H2 小節依預設順序自動重排"><span>整理 H2</span></button>`;
  const modeHtml = `<span class="ed-mode-group">
    <button type="button" id="mode-raw-btn" class="ed-mode-btn ${state.edMode !== 'blocks' ? 'active' : ''}">文字檢視</button>
    <button type="button" id="mode-blocks-btn" class="ed-mode-btn ${state.edMode === 'blocks' ? 'active' : ''}">積木檢視</button>
  </span>`;
  bar.innerHTML = secMenuHtml + tagMenuHtml + sortHtml + modeHtml;
  const insertAtCursor = (ins) => {
    if (state.edMode === 'blocks') {
      const ta = document.getElementById('log-editor');
      const doc = parseLogMdToDoc(ta.value || '');
      const tagMatch = String(ins || '').match(/^#\s+\[([^\]]+)\]\s*$/);
      if (tagMatch) {
        const newTag = tagMatch[1];
        const pre = String(doc.preamble || '');
        if (/^#{1,2}\s+\[[^\]]+\]/m.test(pre)) {
          doc.preamble = pre.replace(/^(#{1,2}\s+)\[[^\]]+\]/m, `# [${newTag}]`);
        } else if (pre.trim()) {
          doc.preamble = `# [${newTag}] ` + pre.replace(/^\s+/, '');
        } else {
          doc.preamble = `# [${newTag}] `;
        }
        applyMdFromBlocks(serializeLogDocToMd(doc), true);
        return;
      }
      const cur = ta.value || '';
      const next = cur.trim() ? ins + '\n\n' + cur.replace(/^\s+/, '') : ins;
      applyMdFromBlocks(next, true);
      return;
    }
    pushEditorSnapshot(true);
    const ta = document.getElementById('log-editor');
    const s = ta.selectionStart, e = ta.selectionEnd;
    const before = ta.value.slice(0, s);
    const needLead = before.length > 0 && !before.endsWith('\n\n') ? (before.endsWith('\n') ? '\n' : '\n\n') : '';
    const text = needLead + ins;
    ta.value = before + text + ta.value.slice(e);
    ta.selectionStart = ta.selectionEnd = s + text.length;
    ta.focus();
    pushEditorSnapshot(true);
    syncLogDirty();
    updateLivePreview(true);
  };
  bar.querySelectorAll('[data-sec]').forEach(btn => {
    btn.onclick = () => insertOrFocusCanonicalSection(btn.dataset.sec);
  });
  bar.querySelectorAll('[data-ins]').forEach(btn => {
    btn.onclick = () => insertAtCursor(btn.dataset.ins);
  });
  if (window.azuBindDropdownMenu) {
    window.azuBindDropdownMenu(document.getElementById('sec-menu-wrap'), document.getElementById('sec-menu-btn'));
    window.azuBindDropdownMenu(document.getElementById('tag-menu-wrap'), document.getElementById('tag-menu-btn'));
  }
  const addScopeMenuBtn = document.getElementById('add-scope-menu-btn');
  if (addScopeMenuBtn) addScopeMenuBtn.onclick = () => addNewLogScope();
  const cfgBtn = document.getElementById('sec-cfg-btn');
  if (cfgBtn) cfgBtn.onclick = () => toggleSectionPresetsPanel();
  const sortBtn = document.getElementById('sort-h2-btn');
  if (sortBtn) sortBtn.onclick = () => sortLogSectionsCanonical();
  const rawBtn = document.getElementById('mode-raw-btn');
  const blkBtn = document.getElementById('mode-blocks-btn');
  if (rawBtn) rawBtn.onclick = () => setLogEditorMode('raw');
  if (blkBtn) blkBtn.onclick = () => setLogEditorMode('blocks');
  if (window.azuAttachMdHighlighter && document.getElementById('log-editor')) {
    window.azuAttachMdHighlighter(document.getElementById('log-editor'), {
      getSectionColor: getLogSectionColor,
      onBeforeEdit: () => pushEditorSnapshot(true),
      onAfterEdit: () => pushEditorSnapshot(true),
    });
  }
  setLogEditorMode(state.edMode);
}


const DEFAULT_LOG_SECTIONS = [
  { name: 'refactor', color: '#a855f7' },
  { name: 'add', color: '#22c55e' },
  { name: 'change / update', color: '#38bdf8' },
  { name: 'adjust', color: '#6366f1' },
  { name: 'fix', color: '#f43f5e' },
  { name: 'remove', color: '#fb923c' },
  { name: 'notice', color: '#f59e0b' },
];
function normalizeLogCategory(heading) {
  return String(heading || '').trim().replace(/[ \t]+#+[ \t]*$/, '').trim().toLowerCase().replace(/\s*\/\s*/g, ' / ').replace(/[ \t]+/g, ' ');
}
let _sectionPresetsCache = null;
function _invalidateSectionPresetsCache() { _sectionPresetsCache = null; }
function _getSectionPresetsCache() {
  if (_sectionPresetsCache) return _sectionPresetsCache;
  let list = null;
  try {
    const raw = JSON.parse(localStorage.getItem('azu_vls_h2_presets') || 'null');
    if (Array.isArray(raw) && raw.length) {
      list = raw.filter(x => x && String(x.name || '').trim()).map(x => ({
        name: String(x.name).trim(),
        color: /^#[0-9a-fA-F]{6}$/.test(String(x.color || '')) ? String(x.color) : '#14b8a6',
      }));
    }
  } catch {}
  if (!list || !list.length) list = DEFAULT_LOG_SECTIONS.map(x => ({ ...x }));
  const colorMap = new Map();
  const rankMap = new Map();
  list.forEach((item, idx) => {
    const norm = normalizeLogCategory(item.name);
    if (!colorMap.has(norm)) colorMap.set(norm, item.color);
    if (!rankMap.has(norm)) rankMap.set(norm, idx);
  });
  _sectionPresetsCache = { list, colorMap, rankMap };
  return _sectionPresetsCache;
}
function getLogSectionPresets() {
  return _getSectionPresetsCache().list.map(x => ({ ...x }));
}
function saveLogSectionPresets(list) {
  try { localStorage.setItem('azu_vls_h2_presets', JSON.stringify(list)); } catch {}
  _invalidateSectionPresetsCache();
  renderTagPaletteControls();
  if (state.edMode === 'blocks') renderLogBlocks();
  const _ed = document.getElementById('log-editor'); if (_ed && _ed._azuMdHl) _ed._azuMdHl.sync();
}
function getLogSectionColor(heading) {
  return _getSectionPresetsCache().colorMap.get(normalizeLogCategory(heading)) || '#14b8a6';
}
function _h2Rank(heading) {
  const idx = _getSectionPresetsCache().rankMap.get(normalizeLogCategory(heading));
  return idx === undefined ? 999 : idx;
}
function toggleSectionPresetsPanel(forceOpen = null) {
  const panel = document.getElementById('sec-cfg-panel');
  if (!panel) return;
  const open = forceOpen === null ? !panel.classList.contains('open') : Boolean(forceOpen);
  panel.classList.toggle('open', open);
  if (open) renderSectionPresetsPanel();
}
function renderSectionPresetsPanel() {
  const panel = document.getElementById('sec-cfg-panel');
  if (!panel) return;
  const list = getLogSectionPresets();
  panel.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
      <strong>自訂 H2 預設小節與色票（順序即自動排序基準）</strong>
      <span style="display:inline-flex;gap:6px;">
        <button type="button" class="azu-block-btn lb-act-btn" id="sec-cfg-reset">還原預設</button>
        <button type="button" class="azu-block-btn lb-act-btn" id="sec-cfg-close">關閉</button>
      </span>
    </div>` +
    `<div class="azu-block-list" id="sec-cfg-list">` +
    list.map((s, idx) => `<div class="azu-block sec-cfg-row" data-sec-idx="${idx}" tabindex="0">
      <span class="azu-block-grip" title="拖曳調整順序（聚焦後可按 Alt + ↑ / ↓）">&#10303;</span>
      <input type="color" value="${esc(s.color)}" data-sc-col="${idx}" />
      <input type="text" value="${esc(s.name)}" data-sc-name="${idx}" />
      <button type="button" class="azu-block-btn lb-act-btn" data-sc-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑</button>
      <button type="button" class="azu-block-btn lb-act-btn" data-sc-dn="${idx}" ${idx === list.length - 1 ? 'disabled' : ''}>↓</button>
      <button type="button" class="azu-block-btn lb-act-btn del" data-sc-del="${idx}" ${list.length <= 1 ? 'disabled' : ''}>×</button>
    </div>`).join('') + `</div>` +
    `<div class="sec-cfg-row" style="padding-top:4px;border-top:1px dashed var(--border);">
      <input type="color" id="sec-cfg-new-col" value="#14b8a6" />
      <input type="text" id="sec-cfg-new-name" placeholder="新增小節名稱（如 docs / perf）" />
      <button type="button" class="azu-block-btn lb-act-btn" id="sec-cfg-add">+ 新增預設小節</button>
    </div>`;
  panel.querySelector('#sec-cfg-close').onclick = () => toggleSectionPresetsPanel(false);
  panel.querySelector('#sec-cfg-reset').onclick = () => {
    try { localStorage.removeItem('azu_vls_h2_presets'); } catch {}
    _invalidateSectionPresetsCache();
    renderTagPaletteControls();
    if (state.edMode === 'blocks') renderLogBlocks();
    renderSectionPresetsPanel();
    toast('已還原預設 H2 小節與色票');
  };
  panel.querySelectorAll('[data-sc-col]').forEach(el => {
    el.onchange = () => { list[Number(el.dataset.scCol)].color = el.value; saveLogSectionPresets(list); };
  });
  panel.querySelectorAll('[data-sc-name]').forEach(el => {
    el.onchange = () => {
      const v = el.value.trim();
      if (!v) return;
      list[Number(el.dataset.scName)].name = v;
      saveLogSectionPresets(list);
      renderSectionPresetsPanel();
    };
  });
  panel.querySelectorAll('[data-sc-up]').forEach(el => {
    el.onclick = () => {
      const i = Number(el.dataset.scUp);
      if (i <= 0) return;
      [list[i - 1], list[i]] = [list[i], list[i - 1]];
      saveLogSectionPresets(list);
      renderSectionPresetsPanel();
    };
  });
  panel.querySelectorAll('[data-sc-dn]').forEach(el => {
    el.onclick = () => {
      const i = Number(el.dataset.scDn);
      if (i >= list.length - 1) return;
      [list[i + 1], list[i]] = [list[i], list[i + 1]];
      saveLogSectionPresets(list);
      renderSectionPresetsPanel();
    };
  });
  panel.querySelectorAll('[data-sc-del]').forEach(el => {
    el.onclick = () => {
      if (list.length <= 1) return;
      list.splice(Number(el.dataset.scDel), 1);
      saveLogSectionPresets(list);
      renderSectionPresetsPanel();
    };
  });
  const secListEl = panel.querySelector('#sec-cfg-list');
  if (secListEl && typeof window.azuBindBlockSort === 'function') {
    window.azuBindBlockSort(secListEl, {
      itemSelector: '.sec-cfg-row[data-sec-idx]',
      headSelector: '.sec-cfg-row[data-sec-idx]',
      collapseOnDrag: false,
      scrollTarget: panel,
      getIndex: (el) => Number(el.dataset.secIdx),
      getLabel: (el, idx) => (el.querySelector('[data-sc-name]')?.value || '').trim() || `H2 #${idx + 1}`,
      onReorder: (fromIdx, destIdx) => {
        const [moved] = list.splice(fromIdx, 1);
        list.splice(destIdx, 0, moved);
        saveLogSectionPresets(list);
        renderSectionPresetsPanel();
      },
    });
  }
  const doAddSec = () => {
    const name = panel.querySelector('#sec-cfg-new-name').value.trim();
    const color = panel.querySelector('#sec-cfg-new-col').value || '#14b8a6';
    if (!name) return;
    if (list.some(x => x.name.toLowerCase() === name.toLowerCase())) { toast('該小節名稱已存在', true); return; }
    list.push({ name, color });
    saveLogSectionPresets(list);
    renderSectionPresetsPanel();
  };
  panel.querySelector('#sec-cfg-add').onclick = doAddSec;
  panel.querySelector('#sec-cfg-new-name').addEventListener('keydown', e => { if (_isPlainEnter(e)) { e.preventDefault(); doAddSec(); } });
}

function _parseSectionBlocks(sLines) {
  const blocks = [];
  let orderedCnt = 0, bulletCnt = 0;
  let i = 0;
  while (i < sLines.length) {
    const ln = sLines[i];
    if (!ln.trim()) { i++; continue; }

    // Fenced code block (``` or ~~~, optional leading indent)
    const fm = ln.match(/^([ ]{0,4})(`{3,}|~{3,})(.*)$/);
    if (fm) {
      const indent = fm[1].length >= 2;
      const fence = fm[2];
      const lang = (fm[3] || '').trim();
      const codeLines = [];
      i++;
      while (i < sLines.length) {
        const cm = sLines[i].match(/^[ ]{0,4}(`{3,}|~{3,})(.*)$/);
        if (cm && cm[1][0] === fence[0] && cm[1].length >= fence.length && !cm[2].trim()) break;
        codeLines.push(indent && sLines[i].startsWith(fm[1]) ? sLines[i].slice(fm[1].length) : sLines[i]);
        i++;
      }
      if (i < sLines.length) i++;
      blocks.push({ type: 'code', lang, fence, code: codeLines.join('\n'), indent });
      continue;
    }

    // Standalone media line ![alt](src) (optional leading indent)
    const mm = ln.match(/^([ ]{0,4})!\[([^\]]*)\]\(([^)]+)\)\s*$/);
    if (mm) {
      blocks.push({ type: 'media', alt: mm[2], src: mm[3], indent: mm[1].length >= 2 });
      i++;
      continue;
    }

    // Ordered or bullet list item
    const om = ln.match(/^\s*(\d+)\.\s+(.*)$/);
    const bm = !om ? ln.match(/^\s*[-*+]\s+(.*)$/) : null;
    if (om || bm) {
      if (om) orderedCnt++; else bulletCnt++;
      const itemLines = [om ? om[2] : bm[1]];
      i++;
      while (i < sLines.length && sLines[i].trim() !== '' &&
             !/^\s*(\d+\.\s+|[-*+]\s+)/.test(sLines[i]) &&
             !/^[ ]{0,4}(?:`{3,}|~{3,})/.test(sLines[i]) &&
             !/^[ ]{0,4}!\[[^\]]*\]\([^)]+\)\s*$/.test(sLines[i])) {
        itemLines.push(sLines[i].replace(/^\s{2,4}/, ''));
        i++;
      }
      blocks.push({ type: 'item', text: itemLines.join('\n') });
      continue;
    }

    // Raw HTML / custom Markdown escape hatch block (also preserves ### in mixed flat logs)
    const indent = /^[ ]{2,}/.test(ln);
    const rawLines = [indent ? ln.replace(/^[ ]{2,4}/, '') : ln];
    i++;
    while (i < sLines.length && sLines[i].trim() !== '' &&
           !/^\s*(\d+\.\s+|[-*+]\s+)/.test(sLines[i]) &&
           !/^[ ]{0,4}(?:`{3,}|~{3,})/.test(sLines[i]) &&
           !/^[ ]{0,4}!\[[^\]]*\]\([^)]+\)\s*$/.test(sLines[i])) {
      rawLines.push(indent ? sLines[i].replace(/^[ ]{2,4}/, '') : sLines[i]);
      i++;
    }
    blocks.push({ type: 'raw', text: rawLines.join('\n'), indent });
  }
  const listStyle = (bulletCnt > orderedCnt) ? 'bullet' : 'ordered';
  return { listStyle, collapsed: false, blocks };
}

function _serializeSingleBlock(blk, isBullet, itemNum) {
  const pad = blk.indent ? '   ' : '';
  if (blk.type === 'item') {
    const lines = String(blk.text || '').split('\n');
    const prefix = isBullet ? '- ' : `${itemNum}. `;
    const contPad = ' '.repeat(prefix.length);
    return prefix + (lines[0] || '') + (lines.length > 1 ? '\n' + lines.slice(1).map(l => contPad + l).join('\n') : '');
  }
  if (blk.type === 'media') return `${pad}![${blk.alt || ''}](${blk.src || ''})`;
  if (blk.type === 'code') {
    const fence = (blk.fence && /^(?:`{3,}|~{3,})$/.test(blk.fence)) ? blk.fence : '```';
    const codeBody = String(blk.code || '').split('\n').map(l => pad + l).join('\n');
    return `${pad}${fence}${blk.lang || ''}\n${codeBody}\n${pad}${fence}`;
  }
  return String(blk.text || '').split('\n').map(l => pad + l).join('\n');
}

function _serializeSectionBlocks(sec, headingPrefix) {
  const out = [`${headingPrefix} ${sec.heading}`];
  let num = 1;
  const isBullet = sec.listStyle === 'bullet';
  for (const blk of (sec.blocks || [])) {
    out.push(_serializeSingleBlock(blk, isBullet, blk.type === 'item' ? num++ : num));
  }
  return out.join('\n');
}

function _computeBlockLineMap(doc) {
  const map = new Map();
  let line = 1;
  let hasPart = false;
  const stepPart = (str) => {
    if (hasPart) line += 1; // blank separator line from '\n\n'
    const startLine = line;
    line += String(str).split('\n').length;
    hasPart = true;
    return startLine;
  };
  const walkSection = (sec, scopeKey, sIdx) => {
    if (hasPart) line += 1;
    map.set(`sec:${scopeKey}:${sIdx}`, line);
    line += 1; // heading line
    let num = 1;
    const isBullet = sec.listStyle === 'bullet';
    (sec.blocks || []).forEach((blk, bIdx) => {
      map.set(`blk:${scopeKey}:${sIdx}:${bIdx}`, line);
      const txt = _serializeSingleBlock(blk, isBullet, blk.type === 'item' ? num++ : num);
      line += txt.split('\n').length;
    });
    hasPart = true;
  };
  const pre = String(doc.preamble || '').trimEnd();
  if (pre) map.set('preamble', stepPart(pre));
  if (doc.mode === 'scoped' && Array.isArray(doc.scopes)) {
    doc.scopes.forEach((scope, spIdx) => {
      const safeTitle = String(scope.heading || '').trim() || 'Untitled Scope';
      map.set(`scope:${spIdx}`, stepPart(`## ${safeTitle}`));
      const sp = String(scope.preamble || '').trim();
      if (sp) stepPart(sp);
      (scope.sections || []).forEach((sec, sIdx) => walkSection(sec, String(spIdx), sIdx));
    });
  } else {
    (doc.sections || []).forEach((sec, sIdx) => walkSection(sec, 'flat', sIdx));
  }
  return map;
}

function _splitScopeH3(sLines) {
  const introLines = [];
  const rawH3s = [];
  let cur = null;
  let fenceMark = '';
  for (const line of sLines) {
    const fm = _matchFenceLine(line);
    if (fm && !fenceMark) fenceMark = fm.marker;
    else if (fenceMark && _isFenceClose(fm, fenceMark)) fenceMark = '';
    if (!fenceMark && /^###[ \t]+(.+)$/.test(line)) {
      const heading = line.replace(/^###[ \t]+/, '').trim();
      cur = { heading, lines: [] };
      rawH3s.push(cur);
      continue;
    }
    if (cur) cur.lines.push(line);
    else introLines.push(line);
  }
  return { intro: introLines.join('\n').trim(), rawH3s };
}

function parseLogMdToDoc(mdText) {
  const lines = String(mdText || '').replace(/^\ufeff/, '').replace(/\r\n/g, '\n').split('\n');
  const preambleLines = [];
  const rawSections = [];
  let curSec = null;
  let fenceMark = '';

  for (const line of lines) {
    const fm = _matchFenceLine(line);
    if (fm && !fenceMark) fenceMark = fm.marker;
    else if (fenceMark && _isFenceClose(fm, fenceMark)) fenceMark = '';
    if (!fenceMark && /^##[ \t]+(.+)$/.test(line)) {
      const heading = line.replace(/^##[ \t]+/, '').trim();
      curSec = { heading, lines: [] };
      rawSections.push(curSec);
      continue;
    }
    if (curSec) curSec.lines.push(line);
    else preambleLines.push(line);
  }

  const preamble = preambleLines.join('\n').trimEnd();
  const split = rawSections.map((rs) => ({ heading: rs.heading, ..._splitScopeH3(rs.lines) }));
  const isScoped = split.length >= 2 && split.every((s) => s.rawH3s.length >= 1);

  if (isScoped) {
    const scopes = split.map((sp) => ({
      heading: sp.heading,
      preamble: sp.intro,
      sections: sp.rawH3s.map((h3) => ({ heading: h3.heading, ..._parseSectionBlocks(h3.lines) })),
    }));
    return { mode: 'scoped', preamble, scopes, sections: [] };
  }

  const sections = rawSections.map((rs) => ({ heading: rs.heading, ..._parseSectionBlocks(rs.lines) }));
  return { mode: 'flat', preamble, scopes: [], sections };
}

function serializeLogDocToMd(doc) {
  const parts = [];
  const pre = String(doc.preamble || '').trimEnd();
  if (pre) parts.push(pre);
  if (doc.mode === 'scoped' && Array.isArray(doc.scopes)) {
    for (const scope of doc.scopes) {
      const safeTitle = String(scope.heading || '').trim() || 'Untitled Scope';
      const scopeParts = [`## ${safeTitle}`];
      const sp = String(scope.preamble || '').trim();
      if (sp) scopeParts.push(sp);
      for (const sec of (scope.sections || [])) {
        scopeParts.push(_serializeSectionBlocks(sec, '###'));
      }
      parts.push(scopeParts.join('\n\n'));
    }
    return parts.join('\n\n') + (parts.length ? '\n' : '');
  }
  for (const sec of (doc.sections || [])) {
    parts.push(_serializeSectionBlocks(sec, '##'));
  }
  return parts.join('\n\n') + (parts.length ? '\n' : '');
}

function applyMdFromBlocks(md, reRenderBlocks = false) {
  const ta = document.getElementById('log-editor');
  if (!ta) return;
  flushEditorSnapshot();
  ta.value = md;
  if (ta._azuMdHl) ta._azuMdHl.sync();
  pushEditorSnapshot(true);
  syncLogDirty();
  updateLivePreview(true);
  if (reRenderBlocks && state.edMode === 'blocks') renderLogBlocks();
}

function sortLogSectionsCanonical() {
  const ta = document.getElementById('log-editor');
  if (!ta) return;
  const doc = parseLogMdToDoc(ta.value);
  if (doc.mode === 'scoped') {
    doc.scopes.forEach(sp => sp.sections.sort((a, b) => _h2Rank(a.heading) - _h2Rank(b.heading)));
    applyMdFromBlocks(serializeLogDocToMd(doc), true);
    toast('已依標準順序整理各分組 H3 小節');
    return;
  }
  doc.sections.sort((a, b) => _h2Rank(a.heading) - _h2Rank(b.heading));
  applyMdFromBlocks(serializeLogDocToMd(doc), true);
  toast('已依預設順序整理 H2 小節');
}

async function addNewLogScope(customTitle = '') {
  const ta = document.getElementById('log-editor');
  if (!ta) return;
  const doc = parseLogMdToDoc(ta.value);
  if (doc.mode === 'scoped') {
    const title = (customTitle || await window.azuPrompt(window.azuTranslateText('請輸入新分組 (Scope) 名稱：'), 'Docs & Guides') || '').trim();
    if (!title) return;
    doc.scopes.push({
      heading: title,
      preamble: '',
      sections: [{ heading: 'add', listStyle: 'ordered', collapsed: false, blocks: [{ type: 'item', text: '' }] }],
    });
    applyMdFromBlocks(serializeLogDocToMd(doc), true);
    toast(`已新增分組「${title}」`);
    return;
  }
  // Upgrade Flat -> Scoped cleanly without losing existing sections
  const existingSecs = doc.sections.length
    ? doc.sections
    : [{ heading: 'add', listStyle: 'ordered', collapsed: false, blocks: [{ type: 'item', text: '' }] }];
  const secondTitle = (customTitle || 'Tooling & Build Pipeline').trim();
  const upgraded = {
    mode: 'scoped',
    preamble: doc.preamble || '',
    scopes: [
      { heading: 'Frontend (Site & UX)', preamble: '', sections: existingSecs },
      { heading: secondTitle, preamble: '', sections: [{ heading: 'add', listStyle: 'ordered', collapsed: false, blocks: [{ type: 'item', text: '' }] }] },
    ],
    sections: [],
  };
  applyMdFromBlocks(serializeLogDocToMd(upgraded), true);
  toast('已轉換為雙層 Scoped 分組格式');
}

function _scopeCollapseKey(scopes, spIdx) {
  const sp = scopes[spIdx];
  const base = String((sp && sp.heading) || '').trim().toLowerCase();
  let occ = 0;
  for (let i = 0; i < spIdx; i++) {
    if (String((scopes[i] && scopes[i].heading) || '').trim().toLowerCase() === base) occ++;
  }
  return `scope:${base}#${occ}`;
}
function _sectionCollapseKey(doc, scopeIdx, sIdx) {
  if (doc.mode === 'scoped') {
    const sp = doc.scopes[scopeIdx];
    const secs = (sp && sp.sections) || [];
    const norm = normalizeLogCategory(secs[sIdx] ? secs[sIdx].heading : '');
    let occ = 0;
    for (let i = 0; i < sIdx; i++) {
      if (normalizeLogCategory(secs[i].heading) === norm) occ++;
    }
    return `sec:${_scopeCollapseKey(doc.scopes, scopeIdx)}::${norm}#${occ}`;
  }
  const secs = doc.sections || [];
  const norm = normalizeLogCategory(secs[sIdx] ? secs[sIdx].heading : '');
  let occ = 0;
  for (let i = 0; i < sIdx; i++) {
    if (normalizeLogCategory(secs[i].heading) === norm) occ++;
  }
  return `flat:${norm}#${occ}`;
}
function _findHeadingOffsetInRawMd(mdText, targetNorm, { isScoped = false, scopeIdx = 0 } = {}) {
  const raw = String(mdText || '');
  const lines = raw.split('\n');
  let offset = 0;
  let fenceMark = '';
  let curScopeIdx = -1;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const clean = line.endsWith('\r') ? line.slice(0, -1) : line;
    const fm = _matchFenceLine(clean);
    if (fm && !fenceMark) fenceMark = fm.marker;
    else if (fenceMark && _isFenceClose(fm, fenceMark)) fenceMark = '';
    else if (!fenceMark) {
      const h2m = clean.match(/^##[ \t]+(.+)$/);
      if (h2m) {
        curScopeIdx++;
        if (!isScoped && normalizeLogCategory(h2m[1]) === targetNorm) {
          return { start: offset, end: offset + clean.length };
        }
      } else if (isScoped && curScopeIdx === scopeIdx) {
        const h3m = clean.match(/^###[ \t]+(.+)$/);
        if (h3m && normalizeLogCategory(h3m[1]) === targetNorm) {
          return { start: offset, end: offset + clean.length };
        }
      }
    }
    offset += line.length + 1;
  }
  return null;
}

function insertOrFocusCanonicalSection(secName, targetScopeIdx = 0) {
  const ta = document.getElementById('log-editor');
  if (!ta) return;
  const doc = parseLogMdToDoc(ta.value);
  const norm = normalizeLogCategory(secName);
  if (doc.mode === 'scoped' && doc.scopes.length) {
    const spIdx = Math.max(0, Math.min(doc.scopes.length - 1, Number(targetScopeIdx) || 0));
    const scope = doc.scopes[spIdx];
    const spKey = _scopeCollapseKey(doc.scopes, spIdx);
    const existingIdx = scope.sections.findIndex(s => normalizeLogCategory(s.heading) === norm);
    const addKey = `s${spIdx}:${norm}#0`;
    if (existingIdx >= 0) {
      _lbCollapsedMap[spKey] = false;
      _lbCollapsedMap[_sectionCollapseKey(doc, spIdx, existingIdx)] = false;
      if (state.edMode === 'blocks') {
        renderLogBlocks(doc);
        const inp = document.querySelector(`[data-lb-sec-add="${CSS.escape(addKey)}"]`);
        if (inp) inp.focus();
      } else {
        const hit = _findHeadingOffsetInRawMd(ta.value, norm, { isScoped: true, scopeIdx: spIdx });
        if (hit) scrollTextareaToChar(ta, hit.start, hit.end);
      }
      return;
    }
    scope.sections.push({
      heading: secName,
      listStyle: 'ordered',
      collapsed: false,
      blocks: state.edMode === 'blocks' ? [] : [{ type: 'item', text: '' }],
    });
    scope.sections.sort((a, b) => _h2Rank(a.heading) - _h2Rank(b.heading));
    _lbCollapsedMap[spKey] = false;
    applyMdFromBlocks(serializeLogDocToMd(doc), true);
    if (state.edMode === 'blocks') {
      const inp = document.querySelector(`[data-lb-sec-add="${CSS.escape(addKey)}"]`);
      if (inp) inp.focus();
    }
    return;
  }
  const existingIdx = doc.sections.findIndex(s => normalizeLogCategory(s.heading) === norm);
  const flatAddKey = `flat:${norm}#0`;
  if (existingIdx >= 0) {
    _lbCollapsedMap[_sectionCollapseKey(doc, null, existingIdx)] = false;
    if (state.edMode === 'blocks') {
      renderLogBlocks(doc);
      const inp = document.querySelector(`[data-lb-sec-add="${CSS.escape(flatAddKey)}"]`);
      if (inp) inp.focus();
    } else {
      const hit = _findHeadingOffsetInRawMd(ta.value, norm, { isScoped: false });
      if (hit) scrollTextareaToChar(ta, hit.start, hit.end);
    }
    return;
  }
  const newSec = { heading: secName, listStyle: 'ordered', collapsed: false, blocks: state.edMode === 'blocks' ? [] : [{ type: 'item', text: '' }] };
  doc.sections.push(newSec);
  doc.sections.sort((a, b) => _h2Rank(a.heading) - _h2Rank(b.heading));
  applyMdFromBlocks(serializeLogDocToMd(doc), true);
  if (state.edMode === 'blocks') {
    const inp = document.querySelector(`[data-lb-sec-add="${CSS.escape(flatAddKey)}"]`);
    if (inp) inp.focus();
  }
}

function setLogEditorMode(mode) {
  state.edMode = mode === 'blocks' ? 'blocks' : 'raw';
  try { localStorage.setItem('azu_vls_ed_mode', state.edMode); } catch {}
  const ta = document.getElementById('log-editor');
  const wrap = document.getElementById('log-blocks-wrap');
  const rawBtn = document.getElementById('mode-raw-btn');
  const blkBtn = document.getElementById('mode-blocks-btn');
  if (rawBtn) rawBtn.classList.toggle('active', state.edMode === 'raw');
  if (blkBtn) blkBtn.classList.toggle('active', state.edMode === 'blocks');
  if (ta && ta._azuMdHl) ta._azuMdHl.setVisible(state.edMode !== 'blocks');
  else if (ta) ta.style.display = state.edMode === 'blocks' ? 'none' : '';
  if (wrap) wrap.classList.toggle('active', state.edMode === 'blocks');
  if (state.edMode === 'blocks') renderLogBlocks();
}

function _bindMediaBlockPreview(row, blk, commitDoc) {
  const altInp = row.querySelector('[data-lb-alt]');
  const srcInp = row.querySelector('[data-lb-src]');
  const thumbImg = row.querySelector('[data-lb-thumb]');
  const hintEl = row.querySelector('[data-lb-mhint]');
  let thumbTimer = null;
  const resolveThumb = (raw) => {
    let s = String(raw || '').trim();
    if (!s) return '';
    if (s.startsWith('<')) {
      const endGt = s.indexOf('>');
      if (endGt !== -1) s = s.slice(1, endGt).trim();
    } else {
      const mt = s.match(/^(\S+)(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?$/);
      if (mt) s = mt[1];
    }
    if (!s) return '';
    if (/^(?:https?:\/\/|data:image\/)/i.test(s)) return s;
    if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(s)) return '';
    const verQ = state.activeVer ? '&version=' + encodeURIComponent(state.activeVer) : '';
    return withRoot(API_PREFIX + '/media?rel=' + encodeURIComponent(s) + verQ);
  };
  const updateThumb = () => {
    const raw = (srcInp.value || '').trim();
    const url = resolveThumb(raw);
    if (!raw) {
      thumbImg.classList.remove('loaded');
      thumbImg.removeAttribute('src');
      hintEl.textContent = '';
      hintEl.classList.remove('err');
      return;
    }
    if (!url) {
      thumbImg.classList.remove('loaded');
      thumbImg.removeAttribute('src');
      hintEl.textContent = '不支援的圖片網址協定';
      hintEl.classList.add('err');
      return;
    }
    thumbImg.alt = altInp.value || '';
    hintEl.textContent = '載入預覽中…';
    hintEl.classList.remove('err');
    thumbImg.onload = () => {
      thumbImg.classList.add('loaded');
      hintEl.textContent = `${thumbImg.naturalWidth}×${thumbImg.naturalHeight}`;
      hintEl.classList.remove('err');
    };
    thumbImg.onerror = () => {
      thumbImg.classList.remove('loaded');
      hintEl.textContent = '無法載入圖片，請確認路徑或 URL';
      hintEl.classList.add('err');
    };
    thumbImg.src = url;
  };
  altInp.addEventListener('input', (e) => { blk.alt = e.target.value; thumbImg.alt = blk.alt; commitDoc(false); });
  srcInp.addEventListener('input', (e) => {
    blk.src = e.target.value;
    commitDoc(false);
    clearTimeout(thumbTimer);
    thumbTimer = setTimeout(updateThumb, 180);
  });
  updateThumb();
}

let _lbCollapsedMap = {};

function renderLogBlocks(preParsedDoc = null) {
  const wrap = document.getElementById('log-blocks-wrap');
  const ta = document.getElementById('log-editor');
  if (!wrap || !ta) return;
  const doc = preParsedDoc || parseLogMdToDoc(ta.value);
  const isScoped = doc.mode === 'scoped';

  const getSectionRef = (scopeIdx, sIdx) => {
    if (isScoped) {
      const sp = doc.scopes[scopeIdx];
      return sp ? sp.sections[sIdx] : null;
    }
    return doc.sections[sIdx] || null;
  };
  const getSiblings = (scopeIdx) => (isScoped ? (doc.scopes[scopeIdx]?.sections || []) : doc.sections);

  let _cachedLineMap = null;
  const syncBlockTarget = (target, opts = {}) => {
    if (!target) return;
    const lineMap = _cachedLineMap || (_cachedLineMap = _computeBlockLineMap(doc));
    const scopeKey = (target.scopeIdx === null || target.scopeIdx === undefined) ? 'flat' : String(target.scopeIdx);
    let key = 'preamble';
    if (target.type === 'blk') key = `blk:${scopeKey}:${target.sIdx}:${target.bIdx}`;
    else if (target.type === 'sec') key = `sec:${scopeKey}:${target.sIdx}`;
    else if (target.type === 'scope') key = `scope:${target.scopeIdx}`;
    const ln = lineMap.get(key);
    if (ln) syncPreviewScrollToLine(ln, { scopeIdx: target.scopeIdx ?? null, flash: opts.flash !== false, onlyIfOffscreen: true });
  };

  const commitDoc = (reRender = false, focusTarget = null, syncOpts = {}) => {
    const nextMd = serializeLogDocToMd(doc);
    _cachedLineMap = null;
    ta.value = nextMd;
    if (ta._azuMdHl) ta._azuMdHl.sync();
    pushEditorSnapshot(reRender);
    syncLogDirty();
    if (reRender) {
      updateLivePreview(false);
      renderLogBlocks(doc);
    } else {
      scheduleLivePreview(false);
    }
    if (focusTarget) syncBlockTarget(focusTarget, syncOpts);
  };

  const prevScrollTop = wrap.scrollTop;
  const autoSizeTa = (el, minPx = 30, maxPx = 220) => {
    if (!el) return;
    if (el.dataset.azuTaExpanded === '1') {
      el.style.height = 'auto';
      el.style.height = Math.min(6000, Math.max((el.scrollHeight || minPx) + 2, minPx)) + 'px';
      return;
    }
    if (window.azuAutoResizeTextarea) { window.azuAutoResizeTextarea(el, { minPx, maxPx }); return; }
    el.style.height = 'auto';
    el.style.height = Math.max(minPx, Math.min((el.scrollHeight || minPx) + 2, maxPx)) + 'px';
  };
  const clearDragClasses = () => {
    wrap.querySelectorAll('.drag-over, .drop-tail, .block-drag-into, .sec-drag-over, .scope-drag-over, .sec-drag-into').forEach(el => {
      el.classList.remove('drag-over', 'drop-tail', 'block-drag-into', 'sec-drag-over', 'scope-drag-over', 'sec-drag-into');
    });
  };
  wrap.innerHTML = '';

  // Preamble card (optional H1 [TAG] summary + intro)
  const preCard = document.createElement('div');
  preCard.className = 'azu-block-card lb-card';
  preCard.dataset.lbRole = 'preamble';
  preCard.innerHTML = `<div class="azu-block-head lb-head"><span class="lb-head-left"><span>標題與前言（H1 [TAG] 摘要）</span></span><span class="lb-type-pill">Header</span></div>
    <div class="azu-block-body lb-body"><div class="azu-block-main lb-main"><textarea rows="2" data-azu-expand="overflow" placeholder="選填前言或 # [FEATURE] 本次更新摘要...">${esc(doc.preamble || '')}</textarea></div></div>`;
  const preTa = preCard.querySelector('textarea');
  preTa.addEventListener('input', () => { autoSizeTa(preTa, 44, 180); doc.preamble = preTa.value; commitDoc(false, { type: 'preamble', scopeIdx: null }, { flash: false }); });
  preTa.addEventListener('focus', () => syncBlockTarget({ type: 'preamble', scopeIdx: null }));
  wrap.appendChild(preCard);
  autoSizeTa(preTa, 44, 180);

  // Shared section card builder (renders ## in Flat mode, ### inside Scope in Scoped mode)
  const buildSectionCard = (sec, scopeIdx, sIdx) => {
    const prefix = isScoped ? '###' : '##';
    const collapseKey = _sectionCollapseKey(doc, scopeIdx, sIdx);
    const occSuffix = collapseKey.slice(collapseKey.lastIndexOf('#'));
    const normKey = normalizeLogCategory(sec.heading);
    const addKey = isScoped ? `s${scopeIdx}:${normKey}${occSuffix}` : `flat:${normKey}${occSuffix}`;
    const isCollapsed = Boolean(_lbCollapsedMap[collapseKey]);
    const secCol = getLogSectionColor(sec.heading);
    const card = document.createElement('div');
    card.className = 'azu-block-card lb-card' + (isCollapsed ? ' collapsed' : '');
    card.dataset.lbSection = sec.heading;
    card.dataset.lbCollapseKey = collapseKey;
    card.dataset.lbSecScope = scopeIdx === null ? '' : String(scopeIdx);
    card.dataset.lbSecIdx = String(sIdx);
    card.style.borderLeft = `3px solid ${secCol}`;
    const styleLbl = sec.listStyle === 'bullet' ? '• 符號' : '1.2.3 編號';
    const dragHint = isScoped ? '拖曳調整 H3 小節順序（可跨分組）' : '拖曳調整 H2 小節順序';
    const delHint = isScoped ? '刪除此 H3 小節' : '刪除此 H2 小節';
    card.innerHTML = `
      <div class="azu-block-head lb-head">
        <span class="lb-head-left">
          <span class="azu-block-handle lb-sec-handle" title="${dragHint}">::</span>
          <span style="color:${esc(secCol)};">${isCollapsed ? '▸' : '▾'}</span>
          <span style="color:${esc(secCol)};">${prefix} ${esc(sec.heading)}</span>
          <span class="lb-type-pill">${sec.blocks.length}</span>
        </span>
        <span class="lb-head-right">
          <button type="button" class="azu-block-btn lb-act-btn" data-lb-style title="切換此小節為數字編號或項目符號">${styleLbl}</button>
          <button type="button" class="azu-block-btn lb-act-btn del" data-lb-del-sec title="${delHint}">×</button>
        </span>
      </div>
      <div class="azu-block-body lb-body"></div>`;

    const secHandle = card.querySelector('.lb-sec-handle');
    if (secHandle) secHandle.addEventListener('click', (e) => e.stopPropagation());
    card.querySelector('.lb-head').addEventListener('click', (e) => {
      if (e.target.closest('button') || e.target.closest('.lb-sec-handle')) return;
      _lbCollapsedMap[collapseKey] = !isCollapsed;
      renderLogBlocks(doc);
    });
    card.querySelector('[data-lb-style]').addEventListener('click', (e) => {
      e.stopPropagation();
      sec.listStyle = sec.listStyle === 'bullet' ? 'ordered' : 'bullet';
      commitDoc(true);
    });
    card.querySelector('[data-lb-del-sec]').addEventListener('click', (e) => {
      e.stopPropagation();
      const sibs = getSiblings(scopeIdx);
      if (isScoped && sibs.length <= 1) {
        toast('每個 Scope 至少需保留 1 個 H3 小節以維持 Scoped 格式', true);
        return;
      }
      sibs.splice(sIdx, 1);
      commitDoc(true);
    });

    const body = card.querySelector('.lb-body');
    if (!sec.blocks.length) {
      const hint = document.createElement('div');
      hint.className = 'azu-empty-drop lb-empty-drop';
      hint.textContent = '將條目拖放至此，或在下方點選新增';
      body.appendChild(hint);
    }
    let itemNum = 1;
    sec.blocks.forEach((blk, bIdx) => {
      const row = document.createElement('div');
      row.className = 'azu-block-row lb-row' + (blk.indent ? ' indented' : '');
      row.dataset.lbBlkKey = `${addKey}:${bIdx}`;
      row.dataset.lbBlkScope = scopeIdx === null ? '' : String(scopeIdx);
      row.dataset.lbBlkSec = String(sIdx);
      row.dataset.lbBlkIdx = String(bIdx);

      const badge = blk.type === 'item'
        ? (sec.listStyle === 'bullet' ? '•' : `${itemNum++}.`)
        : blk.type.toUpperCase();

      const indentHtml = `<label style="font-size:11px;color:var(--muted);display:inline-flex;align-items:center;gap:5px;"><input type="checkbox" data-lb-ind ${blk.indent ? 'checked' : ''} style="width:auto;" /> 附屬上一條（縮排不中斷編號）</label>`;
      let innerHtml = '';
      if (blk.type === 'item') {
        innerHtml = `<textarea rows="1" data-azu-expand="overflow" data-lb-txt placeholder="輸入更新項目內容...">${esc(blk.text || '')}</textarea>`;
      } else if (blk.type === 'media') {
        innerHtml = `<div style="display:flex;gap:6px;"><input data-lb-alt placeholder="圖片說明 (alt)" value="${esc(blk.alt || '')}" style="flex:1;" /><input data-lb-src placeholder="圖片路徑或 URL" value="${esc(blk.src || '')}" style="flex:2;" /></div><div class="lb-media-preview"><img class="lb-media-thumb" data-lb-thumb alt="" loading="lazy" /><span class="lb-media-hint" data-lb-mhint></span></div>` + indentHtml;
      } else if (blk.type === 'code') {
        innerHtml = `<input data-lb-lang placeholder="語言（如 bash / python / yaml）" value="${esc(blk.lang || '')}" /><textarea rows="1" class="mono" data-azu-expand="overflow" data-lb-code placeholder="程式碼內容...">${esc(blk.code || '')}</textarea>` + indentHtml;
      } else {
        innerHtml = `<textarea rows="1" class="mono" data-azu-expand="overflow" data-lb-raw placeholder="原始 HTML 或自訂 Markdown...">${esc(blk.text || '')}</textarea>` + indentHtml;
      }

      row.innerHTML = `<span class="azu-block-handle lb-handle" title="拖曳排序">::</span><span class="azu-block-num lb-num">${esc(badge)}</span><div class="azu-block-main lb-main">${innerHtml}</div>
        <div class="azu-block-acts lb-acts">
          <button type="button" class="azu-block-btn lb-act-btn" data-lb-up title="上移" ${bIdx === 0 ? 'disabled' : ''}>↑</button>
          <button type="button" class="azu-block-btn lb-act-btn" data-lb-dn title="下移" ${bIdx === sec.blocks.length - 1 ? 'disabled' : ''}>↓</button>
          <button type="button" class="azu-block-btn lb-act-btn del" data-lb-del title="刪除">×</button>
        </div>`;

      let _lastRowSyncTs = 0;
      const syncThisRow = (ev) => {
        if (ev && ev.target && ev.target.closest && ev.target.closest('[data-lb-up], [data-lb-dn], [data-lb-del], .azu-ta-toggle-btn')) return;
        const now = Date.now();
        if (now - _lastRowSyncTs < 150) return;
        _lastRowSyncTs = now;
        syncBlockTarget({ type: 'blk', scopeIdx, sIdx, bIdx });
      };
      row.addEventListener('click', syncThisRow);
      row.addEventListener('focusin', syncThisRow);

      if (blk.type === 'item') {
        const t = row.querySelector('[data-lb-txt]');
        t.addEventListener('input', () => { autoSizeTa(t, 30, 220); blk.text = t.value; commitDoc(false, { type: 'blk', scopeIdx, sIdx, bIdx }, { flash: false }); });
      } else if (blk.type === 'media') {
        _bindMediaBlockPreview(row, blk, commitDoc);
      } else if (blk.type === 'code') {
        const cTa = row.querySelector('[data-lb-code]');
        row.querySelector('[data-lb-lang]').addEventListener('input', (e) => { blk.lang = e.target.value; commitDoc(false); });
        cTa.addEventListener('input', () => { autoSizeTa(cTa, 30, 220); blk.code = cTa.value; commitDoc(false, { type: 'blk', scopeIdx, sIdx, bIdx }, { flash: false }); });
      } else {
        const rTa = row.querySelector('[data-lb-raw]');
        rTa.addEventListener('input', () => { autoSizeTa(rTa, 30, 220); blk.text = rTa.value; commitDoc(false, { type: 'blk', scopeIdx, sIdx, bIdx }, { flash: false }); });
      }
      const indCb = row.querySelector('[data-lb-ind]');
      if (indCb) indCb.addEventListener('change', (e) => { blk.indent = e.target.checked; commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx }); });

      row.querySelector('[data-lb-up]').addEventListener('click', () => {
        if (bIdx === 0) return;
        [sec.blocks[bIdx - 1], sec.blocks[bIdx]] = [sec.blocks[bIdx], sec.blocks[bIdx - 1]];
        commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx: bIdx - 1 });
      });
      row.querySelector('[data-lb-dn]').addEventListener('click', () => {
        if (bIdx >= sec.blocks.length - 1) return;
        [sec.blocks[bIdx + 1], sec.blocks[bIdx]] = [sec.blocks[bIdx], sec.blocks[bIdx + 1]];
        commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx: bIdx + 1 });
      });
      row.querySelector('[data-lb-del]').addEventListener('click', () => {
        sec.blocks.splice(bIdx, 1);
        commitDoc(true);
      });
      body.appendChild(row);
    });

    const addBar = document.createElement('div');
    addBar.className = 'lb-add-bar';
    addBar.innerHTML = `<button type="button" class="azu-block-btn lb-act-btn" data-add-item>+ 條目</button>
      <button type="button" class="azu-block-btn lb-act-btn" data-add-media>+ 媒體</button>
      <button type="button" class="azu-block-btn lb-act-btn" data-add-code>+ 程式碼</button>
      <button type="button" class="azu-block-btn lb-act-btn" data-add-raw>+ HTML/原始</button>`;
    const addBlockAndFocus = (blk, focusSel) => {
      sec.blocks.push(blk);
      const nextIdx = sec.blocks.length - 1;
      commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx: nextIdx });
      const nextRow = document.querySelector(`.lb-row[data-lb-blk-key="${CSS.escape(`${addKey}:${nextIdx}`)}"]`);
      const field = nextRow && nextRow.querySelector(focusSel);
      if (field) {
        field.focus();
        field.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    };
    addBar.querySelector('[data-add-item]').addEventListener('click', () => addBlockAndFocus({ type: 'item', text: '' }, '[data-lb-txt]'));
    addBar.querySelector('[data-add-media]').addEventListener('click', () => addBlockAndFocus({ type: 'media', alt: '', src: '', indent: false }, '[data-lb-alt]'));
    addBar.querySelector('[data-add-code]').addEventListener('click', () => addBlockAndFocus({ type: 'code', lang: '', fence: '```', code: '', indent: false }, '[data-lb-code]'));
    addBar.querySelector('[data-add-raw]').addEventListener('click', () => addBlockAndFocus({ type: 'raw', text: '', indent: false }, '[data-lb-raw]'));
    body.appendChild(addBar);
    return card;
  };

  if (isScoped) {
    const totalSecs = doc.scopes.reduce((a, sp) => a + sp.sections.length, 0);
    const totalBlocks = doc.scopes.reduce((a, sp) => a + sp.sections.reduce((b, s) => b + s.blocks.length, 0), 0);
    const allKeys = [];
    doc.scopes.forEach((sp, spIdx) => {
      allKeys.push(_scopeCollapseKey(doc.scopes, spIdx));
      sp.sections.forEach((s, sIdx) => allKeys.push(_sectionCollapseKey(doc, spIdx, sIdx)));
    });
    const anyCollapsed = allKeys.some(k => Boolean(_lbCollapsedMap[k]));
    const anyExpanded = allKeys.some(k => !_lbCollapsedMap[k]);
    const tb = document.createElement('div');
    tb.className = 'azu-block-toolbar lb-toolbar';
    tb.innerHTML = `<span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;"><span class="azu-scope-pill">Scoped</span><span>${doc.scopes.length} 個分組 · ${totalSecs} 個小節 · ${totalBlocks} 筆項目</span></span>
      <span class="lb-toolbar-acts">
        <button type="button" class="azu-block-btn lb-act-btn" id="lb-add-scope-btn" title="新增一個 ## Scope 分組">+ 新增分組</button>
        <button type="button" class="azu-block-btn lb-act-btn" id="lb-expand-all-btn" ${anyCollapsed ? '' : 'disabled'}>全部展開</button>
        <button type="button" class="azu-block-btn lb-act-btn" id="lb-collapse-all-btn" ${anyExpanded ? '' : 'disabled'}>全部收合</button>
      </span>`;
    tb.querySelector('#lb-add-scope-btn').onclick = () => addNewLogScope();
    tb.querySelector('#lb-expand-all-btn').onclick = () => { allKeys.forEach(k => { _lbCollapsedMap[k] = false; }); renderLogBlocks(doc); };
    tb.querySelector('#lb-collapse-all-btn').onclick = () => { allKeys.forEach(k => { _lbCollapsedMap[k] = true; }); renderLogBlocks(doc); };
    wrap.appendChild(tb);

    const presets = getLogSectionPresets();
    doc.scopes.forEach((scope, spIdx) => {
      const spKey = _scopeCollapseKey(doc.scopes, spIdx);
      const spCollapsed = Boolean(_lbCollapsedMap[spKey]);
      const spItemCnt = scope.sections.reduce((a, s) => a + s.blocks.filter(b => b.type === 'item').length, 0);
      const grp = document.createElement('div');
      grp.className = 'azu-scope-group' + (spCollapsed ? ' collapsed' : '');
      grp.dataset.lbCollapseKey = spKey;
      grp.dataset.lbScopeIdx = String(spIdx);
      const tabLbl = mapScopeTabLabel(scope.heading);
      const optHtml = presets.map(p => `<option value="${esc(p.name)}">### ${esc(p.name)}</option>`).join('');
      grp.innerHTML = `
        <div class="azu-scope-head">
          <span class="azu-scope-head-left">
            <span class="azu-block-handle lb-scope-handle" title="拖曳調整 Scope 分組順序">::</span>
            <span style="color:var(--accent);font-weight:700;">${spCollapsed ? '▸' : '▾'}</span>
            <span style="font-size:11.5px;color:var(--muted);font-family:var(--font-mono);">##</span>
            <input type="text" class="azu-scope-title-inp" value="${esc(scope.heading)}" aria-label="Scope 名稱" />
            <span class="lb-type-pill" data-sp-pill title="頁籤名稱與條目數">${esc(tabLbl)} · ${spItemCnt}</span>
          </span>
          <span class="azu-scope-head-right">
            <select class="azu-scope-sec-sel" data-sp-add-sel title="在此分組新增或跳轉至 ### 小節">
              <option value="">+ 小節…</option>
              ${optHtml}
            </select>
            <button type="button" class="azu-block-btn lb-act-btn" data-sp-sort title="依標準順序整理此分組的 H3 小節">整理 H3</button>
            <button type="button" class="azu-block-btn lb-act-btn del" data-sp-del title="刪除此 Scope 分組">×</button>
          </span>
        </div>
        <div class="azu-scope-body"></div>`;

      const scopeHandle = grp.querySelector('.lb-scope-handle');
      scopeHandle.addEventListener('click', (e) => e.stopPropagation());

      const titleInp = grp.querySelector('.azu-scope-title-inp');
      const pillEl = grp.querySelector('[data-sp-pill]');
      titleInp.addEventListener('click', (e) => e.stopPropagation());
      titleInp.addEventListener('input', (e) => {
        const oldKey = _scopeCollapseKey(doc.scopes, spIdx);
        const wasCollapsed = _lbCollapsedMap[oldKey];
        scope.heading = e.target.value;
        const newKey = _scopeCollapseKey(doc.scopes, spIdx);
        if (oldKey !== newKey && wasCollapsed !== undefined) {
          delete _lbCollapsedMap[oldKey];
          _lbCollapsedMap[newKey] = wasCollapsed;
        }
        if (pillEl) {
          const nextLbl = mapScopeTabLabel(scope.heading.trim() || 'Untitled Scope');
          pillEl.textContent = `${window.azuTranslateText ? window.azuTranslateText(nextLbl) : nextLbl} · ${spItemCnt}`;
        }
        commitDoc(false);
      });
      titleInp.addEventListener('blur', () => {
        if (!String(titleInp.value || '').trim()) {
          scope.heading = 'Untitled Scope';
          titleInp.value = scope.heading;
          commitDoc(true);
        }
      });
      grp.querySelector('.azu-scope-head').addEventListener('click', (e) => {
        if (e.target.closest('button, select, input, .lb-scope-handle')) return;
        _lbCollapsedMap[spKey] = !spCollapsed;
        renderLogBlocks(doc);
      });
      grp.querySelector('[data-sp-add-sel]').addEventListener('change', (e) => {
        const val = e.target.value;
        e.target.value = '';
        if (!val) return;
        insertOrFocusCanonicalSection(val, spIdx);
      });
      grp.querySelector('[data-sp-sort]').addEventListener('click', (e) => {
        e.stopPropagation();
        scope.sections.sort((a, b) => _h2Rank(a.heading) - _h2Rank(b.heading));
        commitDoc(true);
        toast(`已整理「${scope.heading}」的 H3 小節`);
      });
      grp.querySelector('[data-sp-del]').addEventListener('click', async (e) => {
        e.stopPropagation();
        if (doc.scopes.length <= 2) {
          if (!(await window.azuConfirm(window.azuTranslateText(`刪除「${scope.heading}」後分組數將少於 2 個並轉為單層 Flat，確定嗎？`), { danger: true }))) return;
        } else if (spItemCnt > 0) {
          if (!(await window.azuConfirm(window.azuTranslateText(`確定刪除分組「${scope.heading}」（含 ${spItemCnt} 筆條目）？`), { danger: true }))) return;
        }
        doc.scopes.splice(spIdx, 1);
        const nextMd = serializeLogDocToMd(doc);
        applyMdFromBlocks(nextMd, true);
      });

      const spBody = grp.querySelector('.azu-scope-body');
      scope.sections.forEach((sec, sIdx) => {
        spBody.appendChild(buildSectionCard(sec, spIdx, sIdx));
      });
      wrap.appendChild(grp);
    });
  } else {
    if (!doc.sections.length) {
      const empty = document.createElement('div');
      empty.style.cssText = 'text-align:center;color:var(--muted);font-size:12px;padding:14px;border:1px dashed var(--border);border-radius:8px;display:flex;flex-direction:column;gap:8px;align-items:center;';
      empty.innerHTML = '<span>尚無 H2 分類小節，請從上方「## 插入小節」清單選擇新增，或建立雙層 Scoped 分組。</span><button type="button" class="azu-block-btn lb-act-btn" id="lb-empty-add-scope">+ 新增分組 (Scope)</button>';
      empty.querySelector('#lb-empty-add-scope').onclick = () => addNewLogScope();
      wrap.appendChild(empty);
    } else {
      const totalBlocks = doc.sections.reduce((acc, s) => acc + (s.blocks ? s.blocks.length : 0), 0);
      const flatKeys = doc.sections.map((s, sIdx) => _sectionCollapseKey(doc, null, sIdx));
      const anyCollapsed = flatKeys.some(k => Boolean(_lbCollapsedMap[k]));
      const anyExpanded = flatKeys.some(k => !_lbCollapsedMap[k]);
      const tb = document.createElement('div');
      tb.className = 'azu-block-toolbar lb-toolbar';
      tb.innerHTML = `<span>${doc.sections.length} 個小節 · ${totalBlocks} 筆項目</span>
        <span class="lb-toolbar-acts">
          <button type="button" class="azu-block-btn lb-act-btn" id="lb-add-scope-btn" title="將目前日誌升格為雙層 Scoped 分組格式">+ 新增分組 (Scope)</button>
          <button type="button" class="azu-block-btn lb-act-btn" id="lb-expand-all-btn" ${anyCollapsed ? '' : 'disabled'}>全部展開</button>
          <button type="button" class="azu-block-btn lb-act-btn" id="lb-collapse-all-btn" ${anyExpanded ? '' : 'disabled'}>全部收合</button>
        </span>`;
      tb.querySelector('#lb-add-scope-btn').onclick = () => addNewLogScope();
      tb.querySelector('#lb-expand-all-btn').onclick = () => { flatKeys.forEach(k => { _lbCollapsedMap[k] = false; }); renderLogBlocks(doc); };
      tb.querySelector('#lb-collapse-all-btn').onclick = () => { flatKeys.forEach(k => { _lbCollapsedMap[k] = true; }); renderLogBlocks(doc); };
      wrap.appendChild(tb);
      doc.sections.forEach((sec, sIdx) => {
        wrap.appendChild(buildSectionCard(sec, null, sIdx));
      });
    }
  }

  wrap.querySelectorAll('textarea[data-lb-txt], textarea[data-lb-code], textarea[data-lb-raw]').forEach((t) => autoSizeTa(t, 30, 220));
  wrap._azuDragCtx = { doc, isScoped, getSiblings, getSectionRef, commitDoc, clearDragClasses };
  if (!wrap.dataset.azuPtrDragBound && typeof window.azuBindPointerDrag === 'function') {
    wrap.dataset.azuPtrDragBound = '1';
    const parseOptInt = (v) => (v === '' || v === undefined || v === null ? null : Number(v));
    window.azuBindPointerDrag(wrap, {
      ignoreSelector: 'input, textarea, select, option, button, a, label',
      scrollTarget: wrap,
      onStart: (downEv) => {
        const ctx = wrap._azuDragCtx;
        if (!ctx) return false;
        const scHandle = downEv.target.closest('.lb-scope-handle');
        if (scHandle) {
          const grp = scHandle.closest('.azu-scope-group');
          if (!grp) return false;
          const spIdx = Number(grp.dataset.lbScopeIdx);
          const title = grp.querySelector('.azu-scope-title-inp')?.value || 'Scope';
          return { kind: 'scope', scopeIdx: spIdx, label: `## ${title}`, collapseSelector: '.azu-scope-group > .azu-scope-body' };
        }
        const secHandle = downEv.target.closest('.lb-sec-handle');
        if (secHandle) {
          const card = secHandle.closest('.lb-card[data-lb-sec-idx]');
          if (!card) return false;
          return {
            kind: 'sec',
            scopeIdx: parseOptInt(card.dataset.lbSecScope),
            sIdx: Number(card.dataset.lbSecIdx),
            label: card.dataset.lbSection || 'Section',
            collapseSelector: '.lb-card > .azu-block-body',
          };
        }
        const row = downEv.target.closest('.lb-row[data-lb-blk-idx]');
        if (row) {
          const numTxt = row.querySelector('.lb-num')?.textContent || '';
          const rawVal = (row.querySelector('[data-lb-txt], [data-lb-code], [data-lb-raw], [data-lb-alt]')?.value || '').replace(/\s+/g, ' ').trim();
          const preview = rawVal.length > 22 ? `${rawVal.slice(0, 22).trimEnd()}...` : rawVal;
          const blkLabel = preview ? `${numTxt} ${preview}`.trim() : (numTxt || 'Block');
          row.classList.add('is-dragging');
          return {
            kind: 'blk',
            scopeIdx: parseOptInt(row.dataset.lbBlkScope),
            sIdx: Number(row.dataset.lbBlkSec),
            bIdx: Number(row.dataset.lbBlkIdx),
            label: blkLabel,
          };
        }
        return false;
      },
      onMove: (x, y, hitEl, session) => {
        const ctx = wrap._azuDragCtx;
        if (!ctx) return;
        ctx.clearDragClasses();
        if (!hitEl) return;
        if (session.kind === 'scope') {
          const grp = hitEl.closest('.azu-scope-group');
          if (grp && Number(grp.dataset.lbScopeIdx) !== session.scopeIdx) grp.classList.add('scope-drag-over');
        } else if (session.kind === 'sec') {
          const card = hitEl.closest('.lb-card[data-lb-sec-idx]');
          if (card) {
            const tScope = parseOptInt(card.dataset.lbSecScope);
            const tIdx = Number(card.dataset.lbSecIdx);
            if (!(tScope === session.scopeIdx && tIdx === session.sIdx)) card.classList.add('sec-drag-over');
          } else {
            const grp = hitEl.closest('.azu-scope-group');
            if (grp && Number(grp.dataset.lbScopeIdx) !== session.scopeIdx) grp.classList.add('sec-drag-into');
          }
        } else if (session.kind === 'blk') {
          const row = hitEl.closest('.lb-row[data-lb-blk-idx]');
          if (row) {
            row.classList.add('drag-over');
            return;
          }
          const card = hitEl.closest('.lb-card[data-lb-sec-idx]');
          if (card && card.classList.contains('collapsed')) {
            card.classList.add('block-drag-into');
            return;
          }
          const body = hitEl.closest('.lb-body');
          if (body && body.closest('.lb-card[data-lb-sec-idx]')) body.classList.add('drop-tail');
        }
      },
      onDrop: (x, y, hitEl, session) => {
        const ctx = wrap._azuDragCtx;
        if (!ctx) return;
        ctx.clearDragClasses();
        wrap.querySelectorAll('.lb-row.is-dragging').forEach(el => el.classList.remove('is-dragging'));
        if (!hitEl) return;
        if (session.kind === 'scope') {
          const grp = hitEl.closest('.azu-scope-group');
          if (!grp) return;
          const spIdx = Number(grp.dataset.lbScopeIdx);
          if (session.scopeIdx === spIdx || !ctx.doc.scopes[session.scopeIdx]) return;
          const [movedSp] = ctx.doc.scopes.splice(session.scopeIdx, 1);
          const insIdx = session.scopeIdx < spIdx ? spIdx - 1 : spIdx;
          ctx.doc.scopes.splice(insIdx, 0, movedSp);
          ctx.commitDoc(true, { type: 'scope', scopeIdx: insIdx });
        } else if (session.kind === 'sec') {
          const card = hitEl.closest('.lb-card[data-lb-sec-idx]');
          if (card) {
            const tScope = parseOptInt(card.dataset.lbSecScope);
            const tIdx = Number(card.dataset.lbSecIdx);
            const fromList = ctx.getSiblings(session.scopeIdx);
            const toList = ctx.getSiblings(tScope);
            const sameList = session.scopeIdx === tScope;
            if (!fromList[session.sIdx] || (sameList && session.sIdx === tIdx)) return;
            if (!sameList && ctx.isScoped && fromList.length <= 1) {
              toast('每個 Scope 至少需保留 1 個 H3 小節以維持 Scoped 格式', true);
              return;
            }
            const [movedSec] = fromList.splice(session.sIdx, 1);
            const insIdx = (sameList && session.sIdx < tIdx) ? tIdx - 1 : tIdx;
            toList.splice(insIdx, 0, movedSec);
            ctx.commitDoc(true, { type: 'sec', scopeIdx: tScope, sIdx: insIdx });
            return;
          }
          const grp = hitEl.closest('.azu-scope-group');
          if (grp) {
            const spIdx = Number(grp.dataset.lbScopeIdx);
            if (session.scopeIdx === spIdx) return;
            const fromList = ctx.doc.scopes[session.scopeIdx]?.sections;
            const toScope = ctx.doc.scopes[spIdx];
            if (!fromList || !fromList[session.sIdx] || !toScope) return;
            if (fromList.length <= 1) {
              toast('每個 Scope 至少需保留 1 個 H3 小節以維持 Scoped 格式', true);
              return;
            }
            const [movedSec] = fromList.splice(session.sIdx, 1);
            toScope.sections.push(movedSec);
            if (grp.dataset.lbCollapseKey) _lbCollapsedMap[grp.dataset.lbCollapseKey] = false;
            ctx.commitDoc(true, { type: 'sec', scopeIdx: spIdx, sIdx: toScope.sections.length - 1 });
          }
        } else if (session.kind === 'blk') {
          const fromSec = ctx.getSectionRef(session.scopeIdx, session.sIdx);
          if (!fromSec || !fromSec.blocks[session.bIdx]) return;
          const row = hitEl.closest('.lb-row[data-lb-blk-idx]');
          if (row) {
            const tScope = parseOptInt(row.dataset.lbBlkScope);
            const tSecIdx = Number(row.dataset.lbBlkSec);
            const tBlkIdx = Number(row.dataset.lbBlkIdx);
            const toSec = ctx.getSectionRef(tScope, tSecIdx);
            if (!toSec) return;
            const sameSec = session.scopeIdx === tScope && session.sIdx === tSecIdx;
            if (sameSec && session.bIdx === tBlkIdx) return;
            const [moved] = fromSec.blocks.splice(session.bIdx, 1);
            const insIdx = (sameSec && session.bIdx < tBlkIdx) ? tBlkIdx - 1 : tBlkIdx;
            toSec.blocks.splice(insIdx, 0, moved);
            ctx.commitDoc(true, { type: 'blk', scopeIdx: tScope, sIdx: tSecIdx, bIdx: insIdx });
            return;
          }
          const card = hitEl.closest('.lb-card[data-lb-sec-idx]');
          if (card && card.classList.contains('collapsed')) {
            const tScope = parseOptInt(card.dataset.lbSecScope);
            const tSecIdx = Number(card.dataset.lbSecIdx);
            const toSec = ctx.getSectionRef(tScope, tSecIdx);
            if (!toSec) return;
            const [moved] = fromSec.blocks.splice(session.bIdx, 1);
            toSec.blocks.push(moved);
            if (card.dataset.lbCollapseKey) _lbCollapsedMap[card.dataset.lbCollapseKey] = false;
            ctx.commitDoc(true, { type: 'blk', scopeIdx: tScope, sIdx: tSecIdx, bIdx: toSec.blocks.length - 1 });
            return;
          }
          const body = hitEl.closest('.lb-body');
          const parentCard = body && body.closest('.lb-card[data-lb-sec-idx]');
          if (parentCard) {
            const tScope = parseOptInt(parentCard.dataset.lbSecScope);
            const tSecIdx = Number(parentCard.dataset.lbSecIdx);
            const toSec = ctx.getSectionRef(tScope, tSecIdx);
            if (!toSec) return;
            const [moved] = fromSec.blocks.splice(session.bIdx, 1);
            toSec.blocks.push(moved);
            ctx.commitDoc(true, { type: 'blk', scopeIdx: tScope, sIdx: tSecIdx, bIdx: toSec.blocks.length - 1 });
          }
        }
      },
      onCancel: () => {
        if (wrap._azuDragCtx) wrap._azuDragCtx.clearDragClasses();
        wrap.querySelectorAll('.lb-row.is-dragging').forEach(el => el.classList.remove('is-dragging'));
      },
    });
  }
  wrap.scrollTop = prevScrollTop;
}

