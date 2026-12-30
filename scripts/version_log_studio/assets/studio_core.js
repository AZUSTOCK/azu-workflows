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
function setLoading(on, label = azuT('vls.processing', '正在處理')) {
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
    if (typeof ta.setSelectionRange === 'function') ta.setSelectionRange(sPos, ePos);
    else { ta.selectionStart = sPos; ta.selectionEnd = ePos; }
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
  const _t = (k, fb) => (typeof azuT === 'function' ? azuT(k, fb) : fb);
  const raw = String(title || '').trim().replace(/[ \t]+#+[ \t]*$/, '').trim();
  if (/^frontend\b/i.test(raw)) return _t('vls.frontend', '前端');
  if (/^(?:tooling|backend|build|pipeline|dev\s*tools)\b/i.test(raw)) return _t('vls.tooling_build', '工具與建置');
  if (/^docs?\b/i.test(raw)) return _t('vls.docs', '文件');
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
  const allTabs = [{ key: 'all', label: azuT('common.shared.all', '全部'), count: totalItems }, ...tabMeta];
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
        const prevSib = tabBar.previousElementSibling;
        const naturalTop = prevSib ? Math.max(0, scroller.scrollTop + (prevSib.getBoundingClientRect().bottom - sRect.top)) : 0;
        if (bRect.top <= sRect.top + 1 && scroller.scrollTop > naturalTop + 1) {
          scroller.scrollTo({ top: naturalTop, behavior: 'smooth' });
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

function setUiText(el, text) {
  if (!el) return;
  if (window.azuSetText) window.azuSetText(el, text);
  else el.textContent = text;
}
let _lastFlashEl = null;
let _lastFlashTimer = 0;
function _flashPreviewNode(node) {
  if (!node) return;
  if (_lastFlashTimer) clearTimeout(_lastFlashTimer);
  if (_lastFlashEl) _lastFlashEl.classList.remove('sync-flash');
  void node.offsetWidth;
  node.classList.add('sync-flash');
  _lastFlashEl = node;
  _lastFlashTimer = setTimeout(() => {
    node.classList.remove('sync-flash');
    if (_lastFlashEl === node) _lastFlashEl = null;
    _lastFlashTimer = 0;
  }, 750);
}
let _lastEdFlashEl = null;
let _lastEdFlashTimer = 0;
function _flashEditorLine(ta, charPos) {
  const cm = ta && ta._azuCm6;
  if (!cm || !cm.view) return;
  const tryFlash = (attempt) => {
    try {
      const view = cm.view;
      const pos = Math.max(0, Math.min(view.state.doc.length, Number(charPos) || 0));
      const domInfo = view.domAtPos(pos);
      const rawNode = domInfo && domInfo.node;
      const el = rawNode && (rawNode.nodeType === 1 ? rawNode : rawNode.parentElement);
      const lineEl = el && el.closest ? el.closest('.cm-line') : null;
      if (!lineEl) {
        if (attempt < 4) requestAnimationFrame(() => tryFlash(attempt + 1));
        return;
      }
      if (_lastEdFlashTimer) clearTimeout(_lastEdFlashTimer);
      if (_lastEdFlashEl) _lastEdFlashEl.classList.remove('azu-cm-line-flash');
      void lineEl.offsetWidth;
      lineEl.classList.add('azu-cm-line-flash');
      _lastEdFlashEl = lineEl;
      _lastEdFlashTimer = setTimeout(() => {
        lineEl.classList.remove('azu-cm-line-flash');
        if (_lastEdFlashEl === lineEl) _lastEdFlashEl = null;
        _lastEdFlashTimer = 0;
      }, 950);
    } catch {}
  };
  requestAnimationFrame(() => requestAnimationFrame(() => tryFlash(0)));
}

function _scrollPreviewColTo(node) {
  const scroller = document.getElementById('md-preview-scroll') || document.getElementById('preview-col');
  if (!scroller || !node || node.closest('[hidden]')) return;
  const stickyH = typeof window.azuMeasureStickyTop === 'function'
    ? window.azuMeasureStickyTop(scroller, null, node)
    : ((scroller.querySelector('.azu-preview-tabs')?.offsetHeight) || 0);
  const stickyOffset = stickyH ? (stickyH + 10) : 0;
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
  if (tocCount) tocCount.textContent = azuT('vls.section_s', { p1: headings.length }, '{p1} 節');
  tocList.innerHTML = headings.map((h, idx) => {
    const lvl = Number(h.tagName.slice(1)) || 1;
    const ln = Number(h.getAttribute('data-src-line') || 1);
    return `<button type="button" class="preview-toc-item lvl-${lvl}" data-toc-line="${ln}" data-toc-idx="${idx}" title="${esc(azuT('vls.jump_to_line_tip', { p1: ln }, '跳至第 {p1} 行'))}">${esc(h.textContent.trim())}</button>`;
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

function scrollTextareaToChar(ta, start, end = start, opts = {}) {
  if (!ta) return;
  const doFlash = Boolean(opts && opts.flash);
  if (ta._azuCm6 && typeof ta._azuCm6.scrollToRange === 'function') {
    ta._azuCm6.scrollToRange(start, end);
    if (doFlash) _flashEditorLine(ta, start);
    return;
  }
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
  if (typeof window.azuScrollCardIntoView === 'function') {
    window.azuScrollCardIntoView(wrap, target, { align: 'start', padTop: 12, sync: true });
  } else {
    const tb = wrap.querySelector(':scope > .azu-block-toolbar');
    const stickyOffset = tb ? tb.offsetHeight : 0;
    const wrapRect = wrap.getBoundingClientRect();
    const targetRect = target.getBoundingClientRect();
    const nextTop = Math.max(0, wrap.scrollTop + (targetRect.top - wrapRect.top) - stickyOffset - 12);
    wrap.scrollTo({ top: nextTop, behavior: 'smooth' });
  }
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
  scrollTextareaToChar(ta, start, start, { flash: true });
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
    const stickyH = typeof window.azuMeasureStickyTop === 'function'
      ? window.azuMeasureStickyTop(scroller, null, target)
      : ((scroller.querySelector('.azu-preview-tabs')?.offsetHeight) || 0);
    const stickyOffset = stickyH ? (stickyH + 8) : 0;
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
  if (typeof window.azuEnhanceColorSelect === 'function') {
    window.azuEnhanceColorSelect(sel, {
      getColor: (v) => (state.palette && state.palette[String(v || '').toUpperCase()]) || '#38bdf8',
    });
  }
  if (!sel._vlsPillBound) {
    sel._vlsPillBound = true;
    sel.addEventListener('change', () => {
      if (sel._azuColorSelect) sel._azuColorSelect.sync();
    });
  }
  if (sel._azuColorSelect) sel._azuColorSelect.sync();
  const presets = getLogSectionPresets();
  const bar = document.getElementById('tag-bar');
  const curEdVal = (document.getElementById('log-editor')?.value || '');
  const curIsScoped = typeof parseLogMdToDoc === 'function' && parseLogMdToDoc(curEdVal).mode === 'scoped';
  const secPrefix = curIsScoped ? '###' : '##';
  const secLvlTag = curIsScoped ? 'H3' : 'H2';
  bar.dataset.vlsScoped = curIsScoped ? '1' : '0';
  const secItems = presets.map(sec =>
    `<button class="tag-menu-item" data-sec="${esc(sec.name)}" type="button" title="${esc(azuT('vls.insert_or_jump_h2_tip', { p1: sec.name }, '依標準順序插入或跳轉至 ## {p1} 小節'))}"><span class="tm-left"><span class="tm-dot" style="background:${esc(sec.color)};"></span><span>${secPrefix} ${esc(sec.name)}</span></span><span class="tm-lvl">${secLvlTag}</span></button>`
  ).join('');
  const secMenuHtml = `<div class="azu-menu-wrap" id="sec-menu-wrap">
    <button type="button" class="tag-menu-btn" id="sec-menu-btn" title="${azuT('vls.insert_or_jump_to_a_preset_h2_sectio', '插入或跳轉至預設 ## H2 小節')}"><span>${esc(azuT('vls.insert_section_btn', { p1: presets.length }, '## 插入小節 ({p1}) ▾'))}</span></button>
    <div class="azu-menu-pop left tag-menu-pop" role="menu">
      ${secItems}
      <div class="tag-menu-div"></div>
      <button type="button" id="sec-cfg-btn" class="tag-menu-item ui-font" title="${azuT('vls.customize_default_section_colors_sco', '自訂預設小節色票與分組 (Scope) 模板')}"><span>${azuT('vls.customize_sections_scopes', '自訂小節與分組…')}</span></button>
    </div>
  </div>`;
  const scopePresets = typeof getLogScopePresets === 'function' ? getLogScopePresets() : [];
  const scopePresetItems = scopePresets.map(sp => {
    const spName = String(typeof sp === 'string' ? sp : (sp && sp.name) || '').trim();
    if (!spName) return '';
    return `<button class="tag-menu-item" data-add-scope="${esc(spName)}" type="button" title="${azuT('vls.quickly_add_this_scope_group', '快速新增此 Scope 分組')}"><span class="tm-left"><span class="tm-scope-ico">§</span><span>${esc(spName)}</span></span><span class="tm-lvl scope">Scope</span></button>`;
  }).filter(Boolean).join('');
  const scopeMenuHtml = `<div class="azu-menu-wrap" id="scope-menu-wrap">
    <button type="button" class="tag-menu-btn" id="scope-menu-btn" title="${azuT('vls.add_or_manage_scope_groups', '新增或管理 ## Scope 雙層分組')}"><span>Scope ▾</span></button>
    <div class="azu-menu-pop left tag-menu-pop" role="menu">
      <button type="button" id="add-scope-menu-btn" class="tag-menu-item ui-font" title="${azuT('vls.add_a_scope_group_dual_level_scoped', '新增 ## Scope 分組（雙層 Scoped Changelog 格式）')}"><span>${azuT('vls.add_scope', '+ 新增分組 (Scope)')}</span></button>
      ${scopePresetItems ? `<div class="tag-menu-div"></div>${scopePresetItems}` : ''}
      <div class="tag-menu-div"></div>
      <button type="button" id="scope-cfg-btn" class="tag-menu-item ui-font" title="${azuT('vls.customize_default_section_and_scope', '自訂預設小節與分組 (Scope) 模板')}"><span>${azuT('vls.scope_presets', '分組模板…')}</span></button>
    </div>
  </div>`;
  const tagItems = keys.map(k => {
    const col = pal[k] || '#38bdf8';
    return `<button class="tag-menu-item" data-ins="# [${esc(k)}] " type="button"><span class="tm-left"><span class="tm-dot" style="background:${esc(col)};"></span><span>[${esc(k)}]</span></span><span class="tm-hex">${esc(col.toUpperCase())}</span></button>`;
  }).join('');
  const tagMenuHtml = `<div class="azu-menu-wrap" id="tag-menu-wrap">
    <button type="button" class="tag-menu-btn" id="tag-menu-btn" title="${azuT('vls.insert_status_tag_replaces_h1_tag_in', '插入狀態標籤（積木檢視會取代首行 H1 標籤）')}"><span>+ [TAG] (${keys.length}) ▾</span></button>
    <div class="azu-menu-pop left tag-menu-pop" role="menu">
      ${tagItems}
    </div>
  </div>`;
  const sortHtml = `<button type="button" id="sort-h2-btn" class="tag-menu-btn" title="${azuT('vls.auto_sort_all_h2_sections_by_preset', '將所有 ## H2 小節依預設順序自動重排')}"><span>${azuT('vls.sort_h2', '整理 H2')}</span></button>`;
  const modeHtml = `<span class="ed-mode-group">
    <button type="button" id="mode-raw-btn" class="ed-mode-btn ${state.edMode !== 'blocks' ? 'active' : ''}">${azuT('vls.raw_view', '文字檢視')}</button>
    <button type="button" id="mode-blocks-btn" class="ed-mode-btn ${state.edMode === 'blocks' ? 'active' : ''}">${azuT('vls.block_view', '積木檢視')}</button>
  </span>`;
  bar.innerHTML = secMenuHtml + scopeMenuHtml + tagMenuHtml + sortHtml + modeHtml;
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
  bar.querySelectorAll('[data-add-scope]').forEach(btn => {
    btn.onclick = () => addNewLogScope(btn.dataset.addScope || '');
  });
  if (window.azuBindDropdownMenu) {
    window.azuBindDropdownMenu(document.getElementById('sec-menu-wrap'), document.getElementById('sec-menu-btn'));
    window.azuBindDropdownMenu(document.getElementById('scope-menu-wrap'), document.getElementById('scope-menu-btn'));
    window.azuBindDropdownMenu(document.getElementById('tag-menu-wrap'), document.getElementById('tag-menu-btn'));
  }
  const addScopeMenuBtn = document.getElementById('add-scope-menu-btn');
  if (addScopeMenuBtn) addScopeMenuBtn.onclick = () => addNewLogScope();
  const scopeCfgBtn = document.getElementById('scope-cfg-btn');
  if (scopeCfgBtn) scopeCfgBtn.onclick = () => toggleSectionPresetsPanel(true, 'scope');
  const cfgBtn = document.getElementById('sec-cfg-btn');
  if (cfgBtn) cfgBtn.onclick = () => toggleSectionPresetsPanel();
  const sortBtn = document.getElementById('sort-h2-btn');
  if (sortBtn) sortBtn.onclick = () => sortLogSectionsCanonical();
  const rawBtn = document.getElementById('mode-raw-btn');
  const blkBtn = document.getElementById('mode-blocks-btn');
  if (rawBtn) rawBtn.onclick = () => setLogEditorMode('raw');
  if (blkBtn) blkBtn.onclick = () => setLogEditorMode('blocks');
  const _logEd = document.getElementById('log-editor');
  let _cm6LoadPromise = null;
  function ensureCm6MdEditor() {
    if (!_logEd) return Promise.resolve(false);
    if (window.AzuCm6MdEditor && typeof window.AzuCm6MdEditor.attach === 'function') {
      if (!_logEd.dataset.azuCm6Attached) {
        _logEd.dataset.azuCm6Attached = '1';
        window.AzuCm6MdEditor.attach(_logEd);
      }
      return Promise.resolve(true);
    }
    if (_cm6LoadPromise) return _cm6LoadPromise;
    _cm6LoadPromise = new Promise((resolve) => {
      const s = document.createElement('script');
      s.src = '/assets/vls/cm6_md_editor.min.js';
      s.async = true;
      s.onload = () => {
        if (window.AzuCm6MdEditor && typeof window.AzuCm6MdEditor.attach === 'function' && !_logEd.dataset.azuCm6Attached) {
          _logEd.dataset.azuCm6Attached = '1';
          window.AzuCm6MdEditor.attach(_logEd);
        }
        resolve(true);
      };
      s.onerror = () => {
        _cm6LoadPromise = null;
        if (window.azuAttachMdHighlighter && !_logEd.dataset.azuFallbackAttached) {
          _logEd.dataset.azuFallbackAttached = '1';
          window.azuAttachMdHighlighter(_logEd, {
            getSectionColor: getLogSectionColor,
            onBeforeEdit: () => pushEditorSnapshot(true),
            onAfterEdit: () => pushEditorSnapshot(true),
          });
        }
        resolve(false);
      };
      document.head.appendChild(s);
    });
    return _cm6LoadPromise;
  }
  window.azuEnsureCm6MdEditor = ensureCm6MdEditor;
  if (_logEd) {
    const _triggerCm6 = () => { ensureCm6MdEditor(); };
    _logEd.addEventListener('focus', _triggerCm6, { once: true });
    _logEd.addEventListener('pointerdown', _triggerCm6, { once: true });
    if (rawBtn) rawBtn.addEventListener('click', _triggerCm6, { once: true });
    if (state.edMode === 'raw') {
      if (typeof window.requestIdleCallback === 'function') {
        window.requestIdleCallback(_triggerCm6, { timeout: 1200 });
      } else {
        setTimeout(_triggerCm6, 400);
      }
    }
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
const DEFAULT_LOG_SCOPES = [
  'Frontend (Site & UX)',
  'Tooling & Build Pipeline',
  'Docs & Guides',
];
let _scopePresetsCache = null;
function _invalidateScopePresetsCache() { _scopePresetsCache = null; }
function getLogScopePresets() {
  if (_scopePresetsCache) return _scopePresetsCache.slice();
  try {
    const raw = JSON.parse(localStorage.getItem('azu_vls_scope_presets') || 'null');
    if (Array.isArray(raw) && raw.length) {
      const clean = raw.map(s => String(s || '').trim()).filter(Boolean);
      if (clean.length) {
        _scopePresetsCache = clean;
        return _scopePresetsCache.slice();
      }
    }
  } catch {}
  _scopePresetsCache = DEFAULT_LOG_SCOPES.slice();
  return _scopePresetsCache.slice();
}
function saveLogScopePresets(list) {
  const clean = (Array.isArray(list) ? list : []).map(s => String(s || '').trim()).filter(Boolean);
  if (!clean.length) return;
  try { localStorage.setItem('azu_vls_scope_presets', JSON.stringify(clean)); } catch {}
  _scopePresetsCache = clean;
}

function toggleSectionPresetsPanel(forceOpen = null, focusTarget = '') {
  const dlg = document.getElementById('sec-cfg-dialog');
  const panel = document.getElementById('sec-cfg-panel');
  if (!panel) return;
  const isOpen = dlg ? dlg.open : panel.classList.contains('open');
  const open = forceOpen === null ? !isOpen : Boolean(forceOpen);
  if (dlg) {
    if (!dlg.dataset.azuBound) {
      dlg.dataset.azuBound = '1';
      dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
      const xBtn = document.getElementById('sec-cfg-x-btn');
      const closeBtn = document.getElementById('sec-cfg-close');
      if (xBtn) xBtn.onclick = () => dlg.close();
      if (closeBtn) closeBtn.onclick = () => dlg.close();
    }
    if (open) {
      renderSectionPresetsPanel();
      if (!dlg.open) {
        if (typeof dlg.showModal === 'function') dlg.showModal();
        else dlg.setAttribute('open', '');
      }
      if (focusTarget === 'scope') {
        const target = panel.querySelector('#scope-cfg-reset') || panel.querySelector('#scope-cfg-list');
        if (target) {
          if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, target, { align: 'start', padTop: 12, sync: true });
          else target.scrollIntoView({ block: 'start' });
        }
      }
    } else if (dlg.open) {
      dlg.close();
    }
  }
}
function renderSectionPresetsPanel() {
  const panel = document.getElementById('sec-cfg-panel');
  if (!panel) return;
  const scrollHost = panel.closest('.build-dialog-body') || panel;
  const prevScrollTop = scrollHost.scrollTop;
  const list = getLogSectionPresets();
  const scopeList = getLogScopePresets();
  panel.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
      <strong>${azuT('vls.customize_h2_section_presets_colors', '自訂 H2 預設小節與色票（順序即自動排序基準）')}</strong>
      <button type="button" class="azu-block-btn lb-act-btn" id="sec-cfg-reset">${azuT('vls.reset_defaults', '還原預設')}</button>
    </div>` +
    `<div class="azu-block-list" id="sec-cfg-list">` +
    list.map((s, idx) => `<div class="azu-block sec-cfg-row" data-sec-idx="${idx}" tabindex="0">
      <span class="azu-block-grip" title="${azuT('vls.drag_to_reorder_alt_when_focused', '拖曳調整順序（聚焦後可按 Alt + ↑ / ↓）')}">&#10303;</span>
      <input type="color" value="${esc(s.color)}" data-sc-col="${idx}" />
      <input type="text" value="${esc(s.name)}" data-sc-name="${idx}" />
      <button type="button" class="azu-block-btn lb-act-btn" data-sc-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑</button>
      <button type="button" class="azu-block-btn lb-act-btn" data-sc-dn="${idx}" ${idx === list.length - 1 ? 'disabled' : ''}>↓</button>
      <button type="button" class="azu-block-btn lb-act-btn del" data-sc-del="${idx}" ${list.length <= 1 ? 'disabled' : ''}>×</button>
    </div>`).join('') + `</div>` +
    `<div class="sec-cfg-row" style="padding-top:4px;border-top:1px dashed var(--border);">
      <input type="color" id="sec-cfg-new-col" value="#14b8a6" />
      <input type="text" id="sec-cfg-new-name" placeholder="${azuT('vls.new_section_name_e_g_docs_perf', '新增小節名稱（如 docs / perf）')}" />
      <button type="button" class="azu-block-btn lb-act-btn" id="sec-cfg-add">${azuT('vls.add_preset_section', '+ 新增預設小節')}</button>
    </div>` +
    `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:10px;padding-top:10px;border-top:1px solid var(--border);">
      <strong>${azuT('vls.default_scope_templates_first_two_ap', '自訂分組 (Scope) 預設模板（升格雙層時依序套用前兩項）')}</strong>
      <button type="button" class="azu-block-btn lb-act-btn" id="scope-cfg-reset">${azuT('vls.reset_scopes', '還原預設分組')}</button>
    </div>` +
    `<div class="azu-block-list" id="scope-cfg-list">` +
    scopeList.map((sc, idx, arr) => `<div class="azu-block sec-cfg-row" data-scope-cfg-idx="${idx}" tabindex="0">
      <span class="azu-block-grip" title="${azuT('vls.drag_to_reorder_alt_when_focused', '拖曳調整順序（聚焦後可按 Alt + ↑ / ↓）')}">&#10303;</span>
      <span style="opacity:.55;font-size:11px;min-width:18px;text-align:center;flex:0 0 auto;">#${idx + 1}</span>
      <input type="text" value="${esc(sc)}" data-scope-name="${idx}" />
      <button type="button" class="azu-block-btn lb-act-btn" data-scope-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑</button>
      <button type="button" class="azu-block-btn lb-act-btn" data-scope-dn="${idx}" ${idx === arr.length - 1 ? 'disabled' : ''}>↓</button>
      <button type="button" class="azu-block-btn lb-act-btn del" data-scope-del="${idx}" ${arr.length <= 1 ? 'disabled' : ''}>×</button>
    </div>`).join('') + `</div>` +
    `<div class="sec-cfg-row" style="padding-top:4px;border-top:1px dashed var(--border);">
      <input type="text" id="scope-cfg-new-name" placeholder="${azuT('vls.new_preset_scope_name_e_g_backend_ui', '新增預設分組名稱（如 Backend / UI）')}" />
      <button type="button" class="azu-block-btn lb-act-btn" id="scope-cfg-add">${azuT('vls.add_preset_scope', '+ 新增預設分組')}</button>
    </div>`;

  const bindPresetListOps = (items, saveFn, cfg) => {
    const commit = () => { saveFn(items); renderSectionPresetsPanel(); };
    panel.querySelectorAll(`[data-${cfg.prefix}-name]`).forEach(el => {
      el.onchange = () => {
        const v = el.value.trim();
        if (!v) return;
        cfg.setName(items, Number(el.dataset[cfg.nameKey]), v);
        commit();
      };
    });
    panel.querySelectorAll(`[data-${cfg.prefix}-up]`).forEach(el => {
      el.onclick = () => {
        const i = Number(el.dataset[cfg.upKey]);
        if (i <= 0) return;
        [items[i - 1], items[i]] = [items[i], items[i - 1]];
        commit();
      };
    });
    panel.querySelectorAll(`[data-${cfg.prefix}-dn]`).forEach(el => {
      el.onclick = () => {
        const i = Number(el.dataset[cfg.dnKey]);
        if (i >= items.length - 1) return;
        [items[i + 1], items[i]] = [items[i], items[i + 1]];
        commit();
      };
    });
    panel.querySelectorAll(`[data-${cfg.prefix}-del]`).forEach(el => {
      el.onclick = () => {
        if (items.length <= 1) return;
        items.splice(Number(el.dataset[cfg.delKey]), 1);
        commit();
      };
    });
    const listEl = panel.querySelector(cfg.listSel);
    if (listEl && typeof window.azuBindBlockSort === 'function') {
      window.azuBindBlockSort(listEl, {
        itemSelector: cfg.rowSel,
        headSelector: cfg.rowSel,
        collapseOnDrag: false,
        scrollTarget: scrollHost,
        getIndex: (el) => Number(el.dataset[cfg.idxKey]),
        getLabel: (el, idx) => (el.querySelector(`[data-${cfg.prefix}-name]`)?.value || '').trim() || `${cfg.fallbackLabel} #${idx + 1}`,
        onReorder: (fromIdx, destIdx) => {
          const [moved] = items.splice(fromIdx, 1);
          items.splice(destIdx, 0, moved);
          commit();
        },
      });
    }
  };

  panel.querySelector('#sec-cfg-reset').onclick = () => {
    try { localStorage.removeItem('azu_vls_h2_presets'); } catch {}
    _invalidateSectionPresetsCache();
    renderTagPaletteControls();
    if (state.edMode === 'blocks') renderLogBlocks();
    renderSectionPresetsPanel();
    toast(azuT('vls.reset_h2_section_presets_and_colors', '已還原預設 H2 小節與色票'));
  };
  panel.querySelectorAll('[data-sc-col]').forEach(el => {
    el.onchange = () => { list[Number(el.dataset.scCol)].color = el.value; saveLogSectionPresets(list); };
  });
  bindPresetListOps(list, saveLogSectionPresets, {
    prefix: 'sc', nameKey: 'scName', upKey: 'scUp', dnKey: 'scDn', delKey: 'scDel',
    listSel: '#sec-cfg-list', rowSel: '.sec-cfg-row[data-sec-idx]', idxKey: 'secIdx',
    fallbackLabel: 'H2', setName: (arr, i, v) => { arr[i].name = v; },
  });

  const scopeResetBtn = panel.querySelector('#scope-cfg-reset');
  if (scopeResetBtn) {
    scopeResetBtn.onclick = () => {
      try { localStorage.removeItem('azu_vls_scope_presets'); } catch {}
      _invalidateScopePresetsCache();
      renderSectionPresetsPanel();
      toast(azuT('vls.default_scope_templates_restored', '已還原預設分組模板'));
    };
  }
  bindPresetListOps(scopeList, saveLogScopePresets, {
    prefix: 'scope', nameKey: 'scopeName', upKey: 'scopeUp', dnKey: 'scopeDn', delKey: 'scopeDel',
    listSel: '#scope-cfg-list', rowSel: '.sec-cfg-row[data-scope-cfg-idx]', idxKey: 'scopeCfgIdx',
    fallbackLabel: 'Scope', setName: (arr, i, v) => { arr[i] = v; },
  });

  const addScopePresetBtn = panel.querySelector('#scope-cfg-add');
  const addScopePresetInp = panel.querySelector('#scope-cfg-new-name');
  if (addScopePresetBtn && addScopePresetInp) {
    const commitScopePreset = () => {
      const v = addScopePresetInp.value.trim();
      if (!v) return;
      scopeList.push(v);
      saveLogScopePresets(scopeList);
      renderSectionPresetsPanel();
    };
    addScopePresetBtn.onclick = commitScopePreset;
    addScopePresetInp.addEventListener('keydown', (e) => { if (_isPlainEnter(e)) { e.preventDefault(); commitScopePreset(); } });
  }
  const doAddSec = () => {
    const name = panel.querySelector('#sec-cfg-new-name').value.trim();
    const color = panel.querySelector('#sec-cfg-new-col').value || '#14b8a6';
    if (!name) return;
    if (list.some(x => x.name.toLowerCase() === name.toLowerCase())) { toast(azuT('vls.section_name_already_exists', '該小節名稱已存在'), true); return; }
    list.push({ name, color });
    saveLogSectionPresets(list);
    renderSectionPresetsPanel();
  };
  panel.querySelector('#sec-cfg-add').onclick = doAddSec;
  panel.querySelector('#sec-cfg-new-name').addEventListener('keydown', e => { if (_isPlainEnter(e)) { e.preventDefault(); doAddSec(); } });
  scrollHost.scrollTop = prevScrollTop;
}

function _parseSectionBlocks(sLines) {
  const baseLine = Number(arguments[1]) || 1;
  const blocks = [];
  const orderedByLvl = [0, 0, 0, 0];
  const bulletByLvl = [0, 0, 0, 0];
  let indentStack = [0];
  let i = 0;
  const _indentCols = (s) => {
    let n = 0;
    for (let k = 0; k < s.length; k++) n += (s[k] === '\t' ? 2 : 1);
    return n;
  };
  while (i < sLines.length) {
    const ln = sLines[i];
    if (!ln.trim()) { i++; continue; }

    const blkLine = baseLine + i;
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
      blocks.push({ type: 'code', lang, fence, code: codeLines.join('\n'), indent, _srcLine: blkLine });
      continue;
    }

    // Standalone media line ![alt](src) (optional leading indent)
    const mm = ln.match(/^([ ]{0,4})!\[([^\]]*)\]\(([^)]+)\)\s*$/);
    if (mm) {
      blocks.push({ type: 'media', alt: mm[2], src: mm[3], indent: mm[1].length >= 2, _srcLine: blkLine });
      i++;
      continue;
    }

    // Ordered or bullet list item (preserving nesting level & style)
    const om = ln.match(/^([ \t]*)(\d+)\.\s+(.*)$/);
    const bm = !om ? ln.match(/^([ \t]*)[-*+]\s+(.*)$/) : null;
    if (om || bm) {
      const rawIndent = _indentCols(om ? om[1] : bm[1]);
      let level = 0;
      if (rawIndent === 0) {
        indentStack = [0];
        level = 0;
      } else if (rawIndent > indentStack[indentStack.length - 1]) {
        if (indentStack.length < 4) indentStack.push(rawIndent);
        level = indentStack.length - 1;
      } else {
        while (indentStack.length > 1 && indentStack[indentStack.length - 1] > rawIndent) indentStack.pop();
        if (rawIndent > indentStack[indentStack.length - 1] && indentStack.length < 4) indentStack.push(rawIndent);
        level = indentStack.length - 1;
      }
      const parsedStyle = om ? 'ordered' : 'bullet';
      if (om) orderedByLvl[level]++; else bulletByLvl[level]++;
      const stripRe = new RegExp(`^[ \\t]{0,${rawIndent + (om ? om[2].length + 2 : 2)}}`);
      const itemLines = [om ? om[3] : bm[2]];
      i++;
      while (i < sLines.length && sLines[i].trim() !== '' &&
             !/^[ \t]*(\d+\.\s+|[-*+]\s+)/.test(sLines[i]) &&
             !/^[ ]{0,4}(?:`{3,}|~{3,})/.test(sLines[i]) &&
             !/^[ ]{0,4}!\[[^\]]*\]\([^)]+\)\s*$/.test(sLines[i])) {
        itemLines.push(sLines[i].replace(stripRe, ''));
        i++;
      }
      blocks.push({ type: 'item', text: itemLines.join('\n'), level, _parsedStyle: parsedStyle, _srcLine: blkLine });
      continue;
    }

    // Raw HTML / custom Markdown escape hatch block (also preserves ### in mixed flat logs)
    const indent = /^[ ]{2,}/.test(ln);
    const rawLines = [indent ? ln.replace(/^[ ]{2,4}/, '') : ln];
    i++;
    while (i < sLines.length && sLines[i].trim() !== '' &&
           !/^[ \t]*(\d+\.\s+|[-*+]\s+)/.test(sLines[i]) &&
           !/^[ ]{0,4}(?:`{3,}|~{3,})/.test(sLines[i]) &&
           !/^[ ]{0,4}!\[[^\]]*\]\([^)]+\)\s*$/.test(sLines[i])) {
      rawLines.push(indent ? sLines[i].replace(/^[ ]{2,4}/, '') : sLines[i]);
      i++;
    }
    blocks.push({ type: 'raw', text: rawLines.join('\n'), indent, _srcLine: blkLine });
  }
  const levelStyles = [0, 1, 2, 3].map((lvl) => {
    if (bulletByLvl[lvl] > orderedByLvl[lvl]) return 'bullet';
    if (orderedByLvl[lvl] > 0) return 'ordered';
    return lvl === 0 ? 'ordered' : 'bullet';
  });
  _normalizeSectionLevels(blocks);
  blocks.forEach((blk) => {
    if (blk.type === 'item') {
      const defStyle = levelStyles[blk.level || 0];
      if (blk._parsedStyle && blk._parsedStyle !== defStyle) blk.style = blk._parsedStyle;
      delete blk._parsedStyle;
    }
  });
  const listStyle = _detectSectionListStyle(levelStyles);
  return { listStyle, levelStyles, collapsed: false, blocks };
}

function _normalizeSectionLevels(blocks) {
  let prevLvl = -1;
  for (const blk of (blocks || [])) {
    if (blk.type !== 'item') continue;
    let lvl = Math.max(0, Math.min(3, Number(blk.level) || 0));
    if (prevLvl < 0) lvl = 0;
    else if (lvl > prevLvl + 1) lvl = prevLvl + 1;
    blk.level = lvl;
    prevLvl = lvl;
  }
}

function _detectSectionListStyle(levelStyles) {
  const ls = Array.isArray(levelStyles) && levelStyles.length >= 4 ? levelStyles : ['ordered', 'bullet', 'bullet', 'bullet'];
  if (ls.every(s => s === 'bullet')) return 'bullet';
  if (ls.every(s => s === 'ordered')) return 'ordered';
  if (ls[0] === 'ordered' && ls[1] === 'bullet' && ls[2] === 'bullet' && ls[3] === 'bullet') return 'mixed';
  return 'custom';
}

function _ensureSectionLevelStyles(sec) {
  if (!Array.isArray(sec.levelStyles) || sec.levelStyles.length < 4) {
    if (sec.listStyle === 'bullet') sec.levelStyles = ['bullet', 'bullet', 'bullet', 'bullet'];
    else if (sec.listStyle === 'ordered') sec.levelStyles = ['ordered', 'ordered', 'ordered', 'ordered'];
    else sec.levelStyles = ['ordered', 'bullet', 'bullet', 'bullet'];
  }
  return sec.levelStyles;
}

function _resolveSectionLevelStyle(sec, lvl) {
  const idx = Math.max(0, Math.min(3, Number(lvl) || 0));
  return _ensureSectionLevelStyles(sec)[idx] || (idx === 0 ? 'ordered' : 'bullet');
}

function _effectiveItemStyle(sec, blk) {
  if (blk && (blk.style === 'ordered' || blk.style === 'bullet')) return blk.style;
  return _resolveSectionLevelStyle(sec, (blk && blk.level) || 0);
}

function _sectionStyleBadge(sec) {
  const _t = (k, fb) => (typeof azuT === 'function' ? azuT(k, fb) : fb);
  const mode = _detectSectionListStyle(_ensureSectionLevelStyles(sec));
  if (mode === 'bullet') return _t('vls.bullets', '• 符號');
  if (mode === 'ordered') return _t('vls.k_1_2_3_numbered', '1.2.3 編號');
  if (mode === 'mixed') return _t('vls.k_1_mixed', '1. → • 混合');
  return _t('vls.custom_levels', '自訂層級');
}

function _serializeSingleBlock(blk, isBullet, itemNum, leadPad = '') {
  const pad = blk.indent ? '   ' : '';
  if (blk.type === 'item') {
    const lines = String(blk.text || '').split('\n');
    const prefix = isBullet ? '- ' : `${itemNum}. `;
    const contPad = ' '.repeat(leadPad.length + prefix.length);
    return leadPad + prefix + (lines[0] || '') + (lines.length > 1 ? '\n' + lines.slice(1).map(l => contPad + l).join('\n') : '');
  }
  if (blk.type === 'media') return `${pad}![${blk.alt || ''}](${blk.src || ''})`;
  if (blk.type === 'code') {
    const fence = (blk.fence && /^(?:`{3,}|~{3,})$/.test(blk.fence)) ? blk.fence : '```';
    const codeBody = String(blk.code || '').split('\n').map(l => pad + l).join('\n');
    return `${pad}${fence}${blk.lang || ''}\n${codeBody}\n${pad}${fence}`;
  }
  return String(blk.text || '').split('\n').map(l => pad + l).join('\n');
}

function _walkSectionItemMeta(sec, onBlock) {
  _normalizeSectionLevels(sec.blocks);
  const nums = [1, 1, 1, 1];
  const indentCols = [0, 0, 0, 0];
  (sec.blocks || []).forEach((blk, bIdx) => {
    if (blk.type === 'item') {
      const lvl = Math.max(0, Math.min(3, Number(blk.level) || 0));
      for (let d = lvl + 1; d < 4; d++) nums[d] = 1;
      const isBullet = _effectiveItemStyle(sec, blk) === 'bullet';
      const itemNum = isBullet ? 0 : nums[lvl]++;
      const leadLen = lvl === 0 ? 0 : indentCols[lvl];
      const leadPad = ' '.repeat(leadLen);
      const markerWidth = isBullet ? 2 : (`${itemNum}. `).length;
      if (lvl + 1 < 4) indentCols[lvl + 1] = leadLen + markerWidth;
      onBlock(blk, bIdx, { lvl, isBullet, itemNum, leadPad });
    } else {
      onBlock(blk, bIdx, { lvl: 0, isBullet: false, itemNum: 0, leadPad: '' });
    }
  });
}

function _serializeSectionBlocks(sec, headingPrefix) {
  const out = [`${headingPrefix} ${sec.heading}`];
  _walkSectionItemMeta(sec, (blk, _idx, m) => {
    out.push(_serializeSingleBlock(blk, m.isBullet, m.itemNum, m.leadPad));
  });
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
    _walkSectionItemMeta(sec, (blk, bIdx, m) => {
      map.set(`blk:${scopeKey}:${sIdx}:${bIdx}`, line);
      const txt = _serializeSingleBlock(blk, m.isBullet, m.itemNum, m.leadPad);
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

function _splitScopeH3(sLines, baseLine = 1) {
  const introLines = [];
  const rawH3s = [];
  let cur = null;
  let fenceMark = '';
  for (let idx = 0; idx < sLines.length; idx++) {
    const line = sLines[idx];
    const lineNo = baseLine + idx;
    const fm = _matchFenceLine(line);
    if (fm && !fenceMark) fenceMark = fm.marker;
    else if (fenceMark && _isFenceClose(fm, fenceMark)) fenceMark = '';
    if (!fenceMark && /^###[ \t]+(.+)$/.test(line)) {
      const heading = line.replace(/^###[ \t]+/, '').trim();
      cur = { heading, lines: [], srcLine: lineNo, bodyStartLine: lineNo + 1 };
      rawH3s.push(cur);
      continue;
    }
    if (cur) cur.lines.push(line);
    else introLines.push(line);
  }
  return { intro: introLines.join('\n').trim(), rawH3s };
}

function _buildParsedLineMap(doc) {
  const map = new Map();
  if (doc._preambleSrcLine) map.set('preamble', doc._preambleSrcLine);
  if (doc.mode === 'scoped' && Array.isArray(doc.scopes)) {
    doc.scopes.forEach((scope, spIdx) => {
      if (scope._srcLine) map.set(`scope:${spIdx}`, scope._srcLine);
      (scope.sections || []).forEach((sec, sIdx) => {
        if (sec._srcLine) map.set(`sec:${spIdx}:${sIdx}`, sec._srcLine);
        (sec.blocks || []).forEach((blk, bIdx) => {
          if (blk._srcLine) map.set(`blk:${spIdx}:${sIdx}:${bIdx}`, blk._srcLine);
        });
      });
    });
  } else {
    (doc.sections || []).forEach((sec, sIdx) => {
      if (sec._srcLine) map.set(`sec:flat:${sIdx}`, sec._srcLine);
      (sec.blocks || []).forEach((blk, bIdx) => {
        if (blk._srcLine) map.set(`blk:flat:${sIdx}:${bIdx}`, blk._srcLine);
      });
    });
  }
  return map;
}

function parseLogMdToDoc(mdText) {
  const lines = String(mdText || '').replace(/^\ufeff/, '').replace(/\r\n/g, '\n').split('\n');
  const preambleLines = [];
  let preambleSrcLine = 0;
  const rawSections = [];
  let curSec = null;
  let fenceMark = '';

  for (let idx = 0; idx < lines.length; idx++) {
    const line = lines[idx];
    const lineNo = idx + 1;
    const fm = _matchFenceLine(line);
    if (fm && !fenceMark) fenceMark = fm.marker;
    else if (fenceMark && _isFenceClose(fm, fenceMark)) fenceMark = '';
    if (!fenceMark && /^##[ \t]+(.+)$/.test(line)) {
      const heading = line.replace(/^##[ \t]+/, '').trim();
      curSec = { heading, lines: [], srcLine: lineNo, bodyStartLine: lineNo + 1 };
      rawSections.push(curSec);
      continue;
    }
    if (curSec) curSec.lines.push(line);
    else {
      if (!preambleSrcLine && line.trim()) preambleSrcLine = lineNo;
      preambleLines.push(line);
    }
  }

  const preamble = preambleLines.join('\n').trimEnd();
  const split = rawSections.map((rs) => ({
    heading: rs.heading,
    srcLine: rs.srcLine,
    ..._splitScopeH3(rs.lines, rs.bodyStartLine),
  }));
  const isScoped = split.length >= 2 && split.every((s) => s.rawH3s.length >= 1);

  if (isScoped) {
    const scopes = split.map((sp) => ({
      heading: sp.heading,
      preamble: sp.intro,
      _srcLine: sp.srcLine,
      sections: sp.rawH3s.map((h3) => ({
        heading: h3.heading,
        _srcLine: h3.srcLine,
        ..._parseSectionBlocks(h3.lines, h3.bodyStartLine),
      })),
    }));
    const doc = { mode: 'scoped', preamble, _preambleSrcLine: preambleSrcLine, scopes, sections: [] };
    doc._parsedLineMap = _buildParsedLineMap(doc);
    return doc;
  }

  const sections = rawSections.map((rs) => ({
    heading: rs.heading,
    _srcLine: rs.srcLine,
    ..._parseSectionBlocks(rs.lines, rs.bodyStartLine),
  }));
  const doc = { mode: 'flat', preamble, _preambleSrcLine: preambleSrcLine, scopes: [], sections };
  doc._parsedLineMap = _buildParsedLineMap(doc);
  return doc;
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
    toast(azuT('vls.sorted_h3_subsections_across_all_sco', '已依標準順序整理各分組 H3 小節'));
    return;
  }
  doc.sections.sort((a, b) => _h2Rank(a.heading) - _h2Rank(b.heading));
  applyMdFromBlocks(serializeLogDocToMd(doc), true);
  toast(azuT('vls.sorted_h2_sections_by_preset_order', '已依預設順序整理 H2 小節'));
}

async function addNewLogScope(customTitle = '') {
  const ta = document.getElementById('log-editor');
  if (!ta) return;
  const doc = parseLogMdToDoc(ta.value);
  const scopePresets = getLogScopePresets();
  if (doc.mode === 'scoped') {
    const used = new Set((doc.scopes || []).map(s => String(s.heading || '').trim().toLowerCase()));
    const suggested = scopePresets.find(p => !used.has(p.toLowerCase())) || scopePresets[scopePresets.length - 1] || 'Docs & Guides';
    const title = (customTitle || await window.azuPrompt(azuT('vls.enter_new_scope_name', '請輸入新分組 (Scope) 名稱：'), suggested) || '').trim();
    if (!title) return;
    doc.scopes.push({
      heading: title,
      preamble: '',
      sections: [{ heading: 'add', listStyle: 'ordered', collapsed: false, blocks: [{ type: 'item', text: '' }] }],
    });
    applyMdFromBlocks(serializeLogDocToMd(doc), true);
    toast(azuT('vls.added_scope', { p1: title }, '已新增分組「{p1}」'));
    return;
  }
  // Upgrade Flat -> Scoped cleanly without losing existing sections
  const existingSecs = doc.sections.length
    ? doc.sections
    : [{ heading: 'add', listStyle: 'ordered', collapsed: false, blocks: [{ type: 'item', text: '' }] }];
  const firstTitle = scopePresets[0] || 'Frontend (Site & UX)';
  const secondTitle = (customTitle || scopePresets[1] || 'Tooling & Build Pipeline').trim();
  const upgraded = {
    mode: 'scoped',
    preamble: doc.preamble || '',
    scopes: [
      { heading: firstTitle, preamble: '', sections: existingSecs },
      { heading: secondTitle, preamble: '', sections: [{ heading: 'add', listStyle: 'ordered', collapsed: false, blocks: [{ type: 'item', text: '' }] }] },
    ],
    sections: [],
  };
  applyMdFromBlocks(serializeLogDocToMd(upgraded), true);
  toast(azuT('vls.converted_to_dual_level_scoped_forma', '已轉換為雙層 Scoped 分組格式'));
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
        if (hit) scrollTextareaToChar(ta, hit.start, hit.start, { flash: true });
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
      if (hit) scrollTextareaToChar(ta, hit.start, hit.start, { flash: true });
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
  if (state.edMode === 'blocks') {
    renderLogBlocks();
  } else {
    _syncBlockMeterControls(null);
  }
}

function _syncBlockMeterControls(opts) {
  const lbl = document.getElementById('ed-char-meter-lbl');
  const stats = document.getElementById('ed-block-stats');
  const acts = document.getElementById('ed-block-acts');
  const expBtn = document.getElementById('lb-expand-all-btn');
  const colBtn = document.getElementById('lb-collapse-all-btn');
  if (!opts || state.edMode !== 'blocks') {
    if (lbl) lbl.style.display = '';
    if (stats) { stats.style.display = 'none'; stats.innerHTML = ''; }
    if (acts) acts.style.display = 'none';
    return;
  }
  if (lbl) lbl.style.display = 'none';
  if (stats) {
    stats.innerHTML = opts.statsHtml || '';
    stats.style.display = opts.statsHtml ? 'inline-flex' : 'none';
    if (typeof window.azuTranslateTree === 'function') window.azuTranslateTree(stats);
  }
  if (acts) acts.style.display = 'inline-flex';
  if (expBtn) {
    expBtn.disabled = !opts.anyCollapsed;
    expBtn.onclick = opts.onExpandAll || null;
  }
  if (colBtn) {
    colBtn.disabled = !opts.anyExpanded;
    colBtn.onclick = opts.onCollapseAll || null;
  }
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
      hintEl.textContent = azuT('vls.unsupported_image_url_protocol', '不支援的圖片網址協定');
      hintEl.classList.add('err');
      return;
    }
    thumbImg.alt = altInp.value || '';
    hintEl.textContent = azuT('common.shared.loading_preview', '載入預覽中…');
    hintEl.classList.remove('err');
    thumbImg.onload = () => {
      thumbImg.classList.add('loaded');
      hintEl.textContent = `${thumbImg.naturalWidth}×${thumbImg.naturalHeight}`;
      hintEl.classList.remove('err');
    };
    thumbImg.onerror = () => {
      thumbImg.classList.remove('loaded');
      hintEl.textContent = azuT('vls.failed_to_load_image_check_path_or_u', '無法載入圖片，請確認路徑或 URL');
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

function _studioAutoSizeTa(el, minPx = 30, maxPx = 220) {
  if (!el) return;
  const limit = el.dataset.azuTaExpanded === '1' ? 6000 : maxPx;
  if (window.azuAutoResizeTextarea) { window.azuAutoResizeTextarea(el, { minPx, maxPx: limit }); return; }
  el.style.height = 'auto';
  const rawH = (el.scrollHeight || minPx) + 2;
  el.style.height = Math.max(minPx, Math.min(rawH, limit)) + 'px';
  el.style.overflowY = rawH > limit ? 'auto' : 'hidden';
}

function _studioClearDragClasses(wrap) {
  if (!wrap) return;
  wrap.querySelectorAll('.drag-over, .drop-tail, .block-drag-into, .sec-drag-over, .scope-drag-over, .sec-drag-into').forEach(el => {
    el.classList.remove('drag-over', 'drop-tail', 'block-drag-into', 'sec-drag-over', 'scope-drag-over', 'sec-drag-into');
  });
}

function _studioBuildLogSectionCard(ctx, sec, scopeIdx, sIdx) {
  const { doc, isScoped, getSectionRef, getSiblings, syncBlockTarget, commitDoc, autoSizeTa, clearDragClasses } = ctx;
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
  const lvStyles = _ensureSectionLevelStyles(sec);
  const curMode = _detectSectionListStyle(lvStyles);
  const styleLbl = _sectionStyleBadge(sec);
  const dragHint = isScoped ? azuT('vls.drag_h3_hint', '拖曳調整 H3 小節順序（可跨分組）') : azuT('vls.drag_to_reorder_h2_section', '拖曳調整 H2 小節順序');
  const delHint = isScoped ? azuT('vls.delete_h3_hint', '刪除此 H3 小節') : azuT('vls.delete_this_h2_section', '刪除此 H2 小節');
  card.innerHTML = `
    <div class="azu-block-head lb-head">
      <span class="lb-head-left">
        <span class="azu-block-handle lb-sec-handle" title="${dragHint}">::</span>
        <span style="color:${esc(secCol)};">${isCollapsed ? '▸' : '▾'}</span>
        <span style="color:${esc(secCol)};">${prefix} ${esc(sec.heading)}</span>
        <span class="lb-type-pill">${sec.blocks.length}</span>
      </span>
      <span class="lb-head-right">
        <span class="lb-style-wrap">
          <button type="button" class="azu-block-btn lb-act-btn" data-lb-style aria-haspopup="true" aria-expanded="false" title="${azuT('vls.configure_per_level_numbering_and_bu', '設定此小節的各層編號與項目符號')}"><span>${esc(styleLbl)}</span> ▾</button>
          <div class="lb-style-menu" hidden>
            <div class="lb-style-presets">
              <button type="button" class="lb-style-opt${curMode === 'mixed' ? ' active' : ''}" data-lb-preset="mixed">${azuT('vls.k_1_mixed_levels', '1. → • 混合層級')}</button>
              <button type="button" class="lb-style-opt${curMode === 'ordered' ? ' active' : ''}" data-lb-preset="ordered">${azuT('vls.k_1_1_all_numbered', '1. → 1. 全部編號')}</button>
              <button type="button" class="lb-style-opt${curMode === 'bullet' ? ' active' : ''}" data-lb-preset="bullet">${azuT('vls.all_bullets', '• → • 全部符號')}</button>
            </div>
            <div class="lb-style-levels">
              ${[0, 1, 2].map((lv) => `
                <div class="lb-style-lv-row">
                  <span>L${lv + 1}</span>
                  <span class="lb-style-lv-btns">
                    <button type="button" class="lb-style-lv-btn${lvStyles[lv] === 'ordered' ? ' active' : ''}" data-lb-lv="${lv}" data-lb-lv-val="ordered">1.2.3</button>
                    <button type="button" class="lb-style-lv-btn${lvStyles[lv] === 'bullet' ? ' active' : ''}" data-lb-lv="${lv}" data-lb-lv-val="bullet">•</button>
                  </span>
                </div>`).join('')}
            </div>
          </div>
        </span>
        <button type="button" class="azu-block-btn lb-act-btn del" data-lb-del-sec title="${delHint}">×</button>
      </span>
    </div>
    <div class="azu-block-body lb-body"></div>`;

  const secHandle = card.querySelector('.lb-sec-handle');
  if (secHandle) secHandle.addEventListener('click', (e) => e.stopPropagation());
  card.querySelector('.lb-head').addEventListener('click', (e) => {
    if (e.target.closest('button') || e.target.closest('.lb-sec-handle') || e.target.closest('.lb-style-wrap')) return;
    _lbCollapsedMap[collapseKey] = !isCollapsed;
    renderLogBlocks(doc);
  });
  const styleWrap = card.querySelector('.lb-style-wrap');
  const styleBtn = card.querySelector('[data-lb-style]');
  const styleMenu = card.querySelector('.lb-style-menu');
  styleMenu._lbOwnerWrap = styleWrap;
  styleMenu._lbOwnerBtn = styleBtn;
  const closeLbStyleMenu = (m) => {
    if (!m) return;
    m.hidden = true;
    if (m._lbOwnerBtn) m._lbOwnerBtn.setAttribute('aria-expanded', 'false');
    if (typeof window.azuRestorePopover === 'function') window.azuRestorePopover(m._lbOwnerWrap, m);
    if (document._azuOpenLbStyleMenu === m) document._azuOpenLbStyleMenu = null;
  };
  styleBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const willOpen = styleMenu.hidden;
    if (document._azuOpenLbStyleMenu) closeLbStyleMenu(document._azuOpenLbStyleMenu);
    if (willOpen) {
      styleMenu.hidden = false;
      styleBtn.setAttribute('aria-expanded', 'true');
      document._azuOpenLbStyleMenu = styleMenu;
      if (typeof window.azuPortalPopover === 'function') {
        window.azuPortalPopover(styleBtn, styleMenu, { align: 'right', offset: 4, fallbackWidth: 196, fallbackHeight: 160 });
      }
    }
  });
  styleMenu.addEventListener('click', (e) => e.stopPropagation());
  styleWrap.addEventListener('click', (e) => e.stopPropagation());
  styleMenu.querySelectorAll('[data-lb-preset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = btn.dataset.lbPreset;
      sec.listStyle = p;
      sec.levelStyles = p === 'bullet'
        ? ['bullet', 'bullet', 'bullet', 'bullet']
        : (p === 'ordered' ? ['ordered', 'ordered', 'ordered', 'ordered'] : ['ordered', 'bullet', 'bullet', 'bullet']);
      (sec.blocks || []).forEach((b) => { if (b.type === 'item') delete b.style; });
      commitDoc(true);
    });
  });
  styleMenu.querySelectorAll('[data-lb-lv]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const lv = Number(btn.dataset.lbLv);
      const val = btn.dataset.lbLvVal;
      const ls = _ensureSectionLevelStyles(sec);
      ls[lv] = val;
      if (lv === 2) ls[3] = val;
      sec.listStyle = _detectSectionListStyle(ls);
      (sec.blocks || []).forEach((b) => { if (b.type === 'item' && (b.level || 0) === lv) delete b.style; });
      commitDoc(true);
    });
  });
  card.querySelector('[data-lb-del-sec]').addEventListener('click', (e) => {
    e.stopPropagation();
    const sibs = getSiblings(scopeIdx);
    if (isScoped && sibs.length <= 1) {
      toast(azuT('vls.each_scope_must_keep_at_least_one_h3', '每個 Scope 至少需保留 1 個 H3 小節以維持 Scoped 格式'), true);
      return;
    }
    sibs.splice(sIdx, 1);
    commitDoc(true);
  });

  const body = card.querySelector('.lb-body');
  if (!sec.blocks.length) {
    const hint = document.createElement('div');
    hint.className = 'azu-empty-drop lb-empty-drop';
    hint.textContent = azuT('vls.drop_items_here_or_click_below_to_ad', '將條目拖放至此，或在下方點選新增');
    body.appendChild(hint);
  }
  let prevItemLvl = -1;
  _walkSectionItemMeta(sec, (blk, bIdx, m) => {
    const row = document.createElement('div');
    const isItem = blk.type === 'item';
    const lvl = isItem ? m.lvl : 0;
    const canOutdent = isItem && lvl > 0;
    const canIndent = isItem && prevItemLvl >= 0 && lvl < 3 && lvl <= prevItemLvl;
    if (isItem) prevItemLvl = lvl;

    row.className = 'azu-block-row lb-row' + (blk.indent ? ' indented' : '');
    if (isItem && lvl > 0) row.dataset.lbLevel = String(lvl);
    row.dataset.lbBlkKey = `${addKey}:${bIdx}`;
    row.dataset.lbBlkScope = scopeIdx === null ? '' : String(scopeIdx);
    row.dataset.lbBlkSec = String(sIdx);
    row.dataset.lbBlkIdx = String(bIdx);

    const badge = isItem ? (m.isBullet ? '•' : `${m.itemNum}.`) : blk.type.toUpperCase();
    const badgeHtml = isItem
      ? `<button type="button" class="azu-block-num lb-num lb-num-btn${blk.style ? ' is-override' : ''}" data-lb-item-style title="${azuT('vls.click_to_toggle_item_between_numbere', '點擊切換此條目為編號或符號')}">${esc(badge)}</button>`
      : `<span class="azu-block-num lb-num">${esc(badge)}</span>`;

    const indentHtml = `<label style="font-size:11px;color:var(--muted);display:inline-flex;align-items:center;gap:5px;"><input type="checkbox" data-lb-ind ${blk.indent ? 'checked' : ''} style="width:auto;" /> ${azuT('vls.indent_under_previous_item_keeps_num', '附屬上一條（縮排不中斷編號）')}</label>`;
    let innerHtml = '';
    if (isItem) {
      innerHtml = `<textarea rows="1" data-azu-expand="none" data-lb-txt placeholder="${azuT('vls.enter_changelog_item', '輸入更新項目內容...')}">${esc(blk.text || '')}</textarea>`;
    } else if (blk.type === 'media') {
      innerHtml = `<div style="display:flex;gap:6px;"><input data-lb-alt placeholder="${azuT('vls.image_alt_text', '圖片說明 (alt)')}" value="${esc(blk.alt || '')}" style="flex:1;" /><input data-lb-src placeholder="${azuT('vls.image_path_or_url', '圖片路徑或 URL')}" value="${esc(blk.src || '')}" style="flex:2;" /></div><div class="lb-media-preview"><img class="lb-media-thumb" data-lb-thumb alt="" loading="lazy" /><span class="lb-media-hint" data-lb-mhint></span></div>` + indentHtml;
    } else if (blk.type === 'code') {
      innerHtml = `<input data-lb-lang placeholder="${azuT('vls.language_e_g_bash_python_yaml', '語言（如 bash / python / yaml）')}" value="${esc(blk.lang || '')}" /><textarea rows="1" class="mono" data-azu-expand="overflow" data-lb-code placeholder="${azuT('vls.code_block_content', '程式碼內容...')}">${esc(blk.code || '')}</textarea>` + indentHtml;
    } else {
      innerHtml = `<textarea rows="1" class="mono" data-azu-expand="overflow" data-lb-raw placeholder="${azuT('vls.raw_html_or_custom_markdown', '原始 HTML 或自訂 Markdown...')}">${esc(blk.text || '')}</textarea>` + indentHtml;
    }

    const levelBtnsHtml = isItem
      ? `<button type="button" class="azu-block-btn lb-act-btn" data-lb-outdent title="${azuT('vls.outdent_shift_tab', '減少縮排 (Shift+Tab)')}" ${canOutdent ? '' : 'disabled'}>←</button>
         <button type="button" class="azu-block-btn lb-act-btn" data-lb-indent title="${azuT('vls.indent_tab', '增加縮排 (Tab)')}" ${canIndent ? '' : 'disabled'}>→</button>`
      : '';

    row.innerHTML = `<span class="azu-block-handle lb-handle" title="${azuT('vls.drag_to_reorder', '拖曳排序')}">::</span>${badgeHtml}<div class="azu-block-main lb-main">${innerHtml}</div>
      <div class="azu-block-acts lb-acts">
        ${levelBtnsHtml}
        <button type="button" class="azu-block-btn lb-act-btn" data-lb-up title="${azuT('common.shared.move_up', '上移')}" ${bIdx === 0 ? 'disabled' : ''}>↑</button>
        <button type="button" class="azu-block-btn lb-act-btn" data-lb-dn title="${azuT('common.shared.move_down', '下移')}" ${bIdx === sec.blocks.length - 1 ? 'disabled' : ''}>↓</button>
        <button type="button" class="azu-block-btn lb-act-btn del" data-lb-del title="${azuT('common.action.delete', '刪除')}">×</button>
      </div>`;

    let _lastRowSyncTs = 0;
    const syncThisRow = (ev) => {
      if (ev && ev.target && ev.target.closest && ev.target.closest('[data-lb-up], [data-lb-dn], [data-lb-del], [data-lb-outdent], [data-lb-indent], [data-lb-item-style], .azu-ta-toggle-btn')) return;
      const now = Date.now();
      if (now - _lastRowSyncTs < 150) return;
      _lastRowSyncTs = now;
      syncBlockTarget({ type: 'blk', scopeIdx, sIdx, bIdx });
    };
    row.addEventListener('click', syncThisRow);
    row.addEventListener('focusin', syncThisRow);

    const refocusThisItem = () => {
      const nextRow = document.querySelector(`.lb-row[data-lb-blk-key="${CSS.escape(`${addKey}:${bIdx}`)}"]`);
      const field = nextRow && nextRow.querySelector('[data-lb-txt]');
      if (field) field.focus();
    };

    if (isItem) {
      const t = row.querySelector('[data-lb-txt]');
      t.addEventListener('input', () => { autoSizeTa(t, 30, 1200); blk.text = t.value; commitDoc(false, { type: 'blk', scopeIdx, sIdx, bIdx }, { flash: false }); });
      t.addEventListener('keydown', (ev) => {
        if (ev.key === 'Tab' && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
          ev.preventDefault();
          if (ev.shiftKey) {
            if (canOutdent) { blk.level = Math.max(0, lvl - 1); commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx }); refocusThisItem(); }
          } else {
            if (canIndent) { blk.level = Math.min(3, lvl + 1); commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx }); refocusThisItem(); }
          }
        }
      });
      const outBtn = row.querySelector('[data-lb-outdent]');
      const inBtn = row.querySelector('[data-lb-indent]');
      if (outBtn) outBtn.addEventListener('click', () => { if (!canOutdent) return; blk.level = Math.max(0, lvl - 1); commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx }); refocusThisItem(); });
      if (inBtn) inBtn.addEventListener('click', () => { if (!canIndent) return; blk.level = Math.min(3, lvl + 1); commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx }); refocusThisItem(); });
      const itemStyleBtn = row.querySelector('[data-lb-item-style]');
      if (itemStyleBtn) itemStyleBtn.addEventListener('click', () => {
        const next = m.isBullet ? 'ordered' : 'bullet';
        const def = _resolveSectionLevelStyle(sec, lvl);
        if (next === def) delete blk.style; else blk.style = next;
        commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx });
      });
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
  addBar.innerHTML = `<button type="button" class="azu-block-btn lb-act-btn" data-add-item>${azuT('vls.item', '+ 條目')}</button>
    <button type="button" class="azu-block-btn lb-act-btn" data-add-media>${azuT('vls.media', '+ 媒體')}</button>
    <button type="button" class="azu-block-btn lb-act-btn" data-add-code>${azuT('vls.code', '+ 程式碼')}</button>
    <button type="button" class="azu-block-btn lb-act-btn" data-add-raw>${azuT('vls.html_raw', '+ HTML/原始')}</button>`;
  const addBlockAndFocus = (blk, focusSel) => {
    sec.blocks.push(blk);
    const nextIdx = sec.blocks.length - 1;
    commitDoc(true, { type: 'blk', scopeIdx, sIdx, bIdx: nextIdx });
    const nextRow = document.querySelector(`.lb-row[data-lb-blk-key="${CSS.escape(`${addKey}:${nextIdx}`)}"]`);
    const field = nextRow && nextRow.querySelector(focusSel);
    if (field) {
      const blocksWrap = document.getElementById('log-blocks-wrap');
      if (blocksWrap && typeof window.azuScrollCardIntoView === 'function') {
        try { field.focus({ preventScroll: true }); } catch { field.focus(); }
        window.azuScrollCardIntoView(blocksWrap, nextRow || field, { align: 'nearest', padTop: 12, padBottom: 20, sync: true });
      } else {
        field.focus();
        field.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    }
  };
  addBar.querySelector('[data-add-item]').addEventListener('click', () => addBlockAndFocus({ type: 'item', text: '' }, '[data-lb-txt]'));
  addBar.querySelector('[data-add-media]').addEventListener('click', () => addBlockAndFocus({ type: 'media', alt: '', src: '', indent: false }, '[data-lb-alt]'));
  addBar.querySelector('[data-add-code]').addEventListener('click', () => addBlockAndFocus({ type: 'code', lang: '', fence: '```', code: '', indent: false }, '[data-lb-code]'));
  addBar.querySelector('[data-add-raw]').addEventListener('click', () => addBlockAndFocus({ type: 'raw', text: '', indent: false }, '[data-lb-raw]'));
  body.appendChild(addBar);
  return card;
}

function renderLogBlocks(preParsedDoc = null) {
  const wrap = document.getElementById('log-blocks-wrap');
  const ta = document.getElementById('log-editor');
  if (!wrap || !ta) return;
  const doc = preParsedDoc || parseLogMdToDoc(ta.value);
  const isScoped = doc.mode === 'scoped';
  const _tbar = document.getElementById('tag-bar');
  if (_tbar && _tbar.dataset.vlsScoped !== (isScoped ? '1' : '0')) renderTagPaletteControls();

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
    const lineMap = doc._parsedLineMap || _cachedLineMap || (_cachedLineMap = _computeBlockLineMap(doc));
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
    doc._parsedLineMap = null;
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
  const _getLbTaKey = (el) => {
    if (!el) return '';
    if (el.closest && el.closest('[data-lb-role="preamble"]')) return 'preamble';
    const row = el.closest && el.closest('.lb-row[data-lb-blk-key]');
    if (!row) return '';
    const kind = el.hasAttribute('data-lb-code') ? 'code' : (el.hasAttribute('data-lb-raw') ? 'raw' : 'txt');
    return `${row.dataset.lbBlkKey}:${kind}`;
  };
  const expandedTaKeys = typeof window.azuCaptureTaExpandState === 'function'
    ? window.azuCaptureTaExpandState(wrap, _getLbTaKey)
    : null;
  const activeEl = document.activeElement;
  const activeTaKey = (activeEl && activeEl.tagName === 'TEXTAREA' && wrap.contains(activeEl)) ? _getLbTaKey(activeEl) : '';
  const activeSelStart = activeTaKey && typeof activeEl.selectionStart === 'number' ? activeEl.selectionStart : null;
  const activeSelEnd = activeTaKey && typeof activeEl.selectionEnd === 'number' ? activeEl.selectionEnd : null;
  const autoSizeTa = _studioAutoSizeTa;
  const clearDragClasses = () => _studioClearDragClasses(wrap);
  document._azuOpenLbStyleMenu = null;
  document.querySelectorAll('.lb-style-menu').forEach((m) => { if (m._lbOwnerWrap && m.parentNode !== m._lbOwnerWrap) m.parentNode.removeChild(m); });
  wrap.innerHTML = '';

  // Preamble card (optional H1 [TAG] summary + intro; collapsed by default when empty)
  const preHasText = Boolean((doc.preamble || '').trim());
  const preCollapsed = Object.prototype.hasOwnProperty.call(_lbCollapsedMap, '__preamble__')
    ? Boolean(_lbCollapsedMap.__preamble__)
    : !preHasText;
  const preCard = document.createElement('div');
  preCard.className = 'azu-block-card lb-card' + (preCollapsed ? ' collapsed' : '');
  preCard.dataset.lbRole = 'preamble';
  preCard.innerHTML = `<div class="azu-block-head lb-head" title="${azuT('vls.click_to_expand_or_collapse_header_i', '點擊展開或收合標題與前言')}"><span class="lb-head-left"><span class="azu-block-chev lb-chev"></span><span>${azuT('vls.header_intro_h1_tag_summary', '標題與前言（H1 [TAG] 摘要）')}</span></span><span class="lb-type-pill">${preHasText ? 'Header' : azuT('vls.header_optional', 'Header · 選填')}</span></div>
    <div class="azu-block-body lb-body"><div class="azu-block-main lb-main"><textarea rows="2" data-azu-expand="overflow" placeholder="${azuT('vls.optional_preamble_or_feature_release', '選填前言或 # [FEATURE] 本次更新摘要...')}">${esc(doc.preamble || '')}</textarea></div></div>`;
  preCard.querySelector('.lb-head').addEventListener('click', () => {
    const nextCollapsed = !preCard.classList.contains('collapsed');
    _lbCollapsedMap.__preamble__ = nextCollapsed;
    preCard.classList.toggle('collapsed', nextCollapsed);
    if (!nextCollapsed) {
      const pTa = preCard.querySelector('textarea');
      if (pTa) autoSizeTa(pTa, 44, 180);
    }
  });
  const preTa = preCard.querySelector('textarea');
  preTa.addEventListener('input', () => { autoSizeTa(preTa, 44, 180); doc.preamble = preTa.value; commitDoc(false, { type: 'preamble', scopeIdx: null }, { flash: false }); });
  preTa.addEventListener('focus', () => syncBlockTarget({ type: 'preamble', scopeIdx: null }));
  wrap.appendChild(preCard);

  const _secCtx = { doc, isScoped, getSectionRef, getSiblings, syncBlockTarget, commitDoc, autoSizeTa, clearDragClasses };
  const buildSectionCard = (sec, scopeIdx, sIdx) => _studioBuildLogSectionCard(_secCtx, sec, scopeIdx, sIdx);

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
    _syncBlockMeterControls({
      statsHtml: `<span class="azu-scope-pill">Scoped</span><span>${esc(azuT('vls.stats_scoped', { p1: doc.scopes.length, p2: totalSecs, p3: totalBlocks }, '{p1} 個分組 · {p2} 個小節 · {p3} 筆項目'))}</span>`,
      anyCollapsed,
      anyExpanded,
      onExpandAll: () => { allKeys.forEach(k => { _lbCollapsedMap[k] = false; }); renderLogBlocks(doc); },
      onCollapseAll: () => { allKeys.forEach(k => { _lbCollapsedMap[k] = true; }); renderLogBlocks(doc); },
    });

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
            <span class="azu-block-handle lb-scope-handle" title="${azuT('vls.drag_to_reorder_scope_groups', '拖曳調整 Scope 分組順序')}">::</span>
            <span style="color:var(--accent);font-weight:700;">${spCollapsed ? '▸' : '▾'}</span>
            <span style="font-size:11.5px;color:var(--muted);font-family:var(--font-mono);">##</span>
            <input type="text" class="azu-scope-title-inp" value="${esc(scope.heading)}" aria-label="${azuT('vls.scope_name', 'Scope 名稱')}" />
            <span class="lb-type-pill" data-sp-pill title="${azuT('vls.tab_label_and_item_count', '頁籤名稱與條目數')}">${esc(tabLbl)} · ${spItemCnt}</span>
          </span>
          <span class="azu-scope-head-right">
            <select class="azu-scope-sec-sel" data-sp-add-sel title="${azuT('vls.insert_or_jump_to_a_subsection_in_th', '在此分組新增或跳轉至 ### 小節')}">
              <option value="">${azuT('vls.section', '+ 小節…')}</option>
              ${optHtml}
            </select>
            <button type="button" class="azu-block-btn lb-act-btn" data-sp-sort title="${azuT('vls.sort_h3_subsections_in_this_scope_in', '依標準順序整理此分組的 H3 小節')}">${azuT('vls.sort_h3', '整理 H3')}</button>
            <button type="button" class="azu-block-btn lb-act-btn del" data-sp-del title="${azuT('vls.delete_this_scope_group', '刪除此 Scope 分組')}">×</button>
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
        toast(azuT('vls.organized_h3_sections_in', { p1: scope.heading }, '已整理「{p1}」的 H3 小節'));
      });
      grp.querySelector('[data-sp-del]').addEventListener('click', async (e) => {
        e.stopPropagation();
        if (doc.scopes.length <= 2) {
          if (!(await window.azuConfirm(azuT('vls.deleting_leaves_fewer_than_2_scopes', { p1: scope.heading }, '刪除「{p1}」後分組數將少於 2 個並轉為單層 Flat，確定嗎？'), { danger: true }))) return;
        } else if (spItemCnt > 0) {
          if (!(await window.azuConfirm(azuT('vls.delete_scope_item_s', { p1: scope.heading, p2: spItemCnt }, '確定刪除分組「{p1}」（含 {p2} 筆條目）？'), { danger: true }))) return;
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
      _syncBlockMeterControls(null);
      const empty = document.createElement('div');
      empty.style.cssText = 'text-align:center;color:var(--muted);font-size:12px;padding:14px;border:1px dashed var(--border);border-radius:8px;display:flex;flex-direction:column;gap:8px;align-items:center;';
      empty.innerHTML = '<span>' + azuT('vls.no_h2_category_sections_yet_use_the', '尚無 H2 分類小節，請從上方「## 插入小節」清單選擇新增，或建立雙層 Scoped 分組。') + '</span><button type="button" class="azu-block-btn lb-act-btn" id="lb-empty-add-scope">' + azuT('vls.add_scope', '+ 新增分組 (Scope)') + '</button>';
      empty.querySelector('#lb-empty-add-scope').onclick = () => addNewLogScope();
      wrap.appendChild(empty);
    } else {
      const totalBlocks = doc.sections.reduce((acc, s) => acc + (s.blocks ? s.blocks.length : 0), 0);
      const flatKeys = doc.sections.map((s, sIdx) => _sectionCollapseKey(doc, null, sIdx));
      const anyCollapsed = flatKeys.some(k => Boolean(_lbCollapsedMap[k]));
      const anyExpanded = flatKeys.some(k => !_lbCollapsedMap[k]);
      _syncBlockMeterControls({
        statsHtml: `<span>${esc(azuT('vls.stats_flat', { p1: doc.sections.length, p2: totalBlocks }, '{p1} 個小節 · {p2} 筆項目'))}</span>`,
        anyCollapsed,
        anyExpanded,
        onExpandAll: () => { flatKeys.forEach(k => { _lbCollapsedMap[k] = false; }); renderLogBlocks(doc); },
        onCollapseAll: () => { flatKeys.forEach(k => { _lbCollapsedMap[k] = true; }); renderLogBlocks(doc); },
      });
      doc.sections.forEach((sec, sIdx) => {
        wrap.appendChild(buildSectionCard(sec, null, sIdx));
      });
    }
  }

  if (typeof window.azuEnhanceTextareas === 'function') window.azuEnhanceTextareas(wrap);
  const resizeAllBlockTas = () => {
    if (!wrap.isConnected || wrap.offsetParent === null) return;
    const savedTop = wrap.scrollTop;
    const pTa = wrap.querySelector('[data-lb-role="preamble"] textarea');
    if (pTa) autoSizeTa(pTa, 44, 180);
    wrap.querySelectorAll('textarea[data-lb-txt]').forEach((t) => autoSizeTa(t, 30, 1200));
    wrap.querySelectorAll('textarea[data-lb-code], textarea[data-lb-raw]').forEach((t) => autoSizeTa(t, 30, 220));
    if (wrap.scrollTop !== savedTop) wrap.scrollTop = savedTop;
  };
  wrap._azuResizeBlockTas = resizeAllBlockTas;
  resizeAllBlockTas();
  if (expandedTaKeys && expandedTaKeys.size && typeof window.azuRestoreTaExpandState === 'function') {
    window.azuRestoreTaExpandState(wrap, expandedTaKeys, _getLbTaKey);
  }
  if (activeTaKey) {
    const matchTa = Array.from(wrap.querySelectorAll('textarea')).find((t) => _getLbTaKey(t) === activeTaKey);
    if (matchTa) {
      try { matchTa.focus({ preventScroll: true }); } catch { matchTa.focus(); }
      if (activeSelStart !== null && typeof matchTa.setSelectionRange === 'function') {
        const len = (matchTa.value || '').length;
        matchTa.setSelectionRange(Math.min(activeSelStart, len), Math.min(activeSelEnd ?? activeSelStart, len));
      }
    }
  }
  requestAnimationFrame(resizeAllBlockTas);
  if (!wrap.dataset.azuFontsBound && document.fonts && document.fonts.ready) {
    wrap.dataset.azuFontsBound = '1';
    document.fonts.ready.then(() => requestAnimationFrame(() => {
      if (typeof wrap._azuResizeBlockTas === 'function') wrap._azuResizeBlockTas();
    })).catch(() => {});
  }
  if (!wrap.dataset.azuResizeBound && typeof ResizeObserver === 'function') {
    wrap.dataset.azuResizeBound = '1';
    let lastW = wrap.clientWidth;
    let rafId = 0;
    const ro = new ResizeObserver(() => {
      const w = wrap.clientWidth;
      if (!w || Math.abs(w - lastW) < 2) return;
      lastW = w;
      if (rafId) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        if (typeof wrap._azuResizeBlockTas === 'function') wrap._azuResizeBlockTas();
      });
    });
    ro.observe(wrap);
  }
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
              toast(azuT('vls.each_scope_must_keep_at_least_one_h3', '每個 Scope 至少需保留 1 個 H3 小節以維持 Scoped 格式'), true);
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
              toast(azuT('vls.each_scope_must_keep_at_least_one_h3', '每個 Scope 至少需保留 1 個 H3 小節以維持 Scoped 格式'), true);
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
  if (!document._azuLbStyleMenuBound) {
    document._azuLbStyleMenuBound = true;
    const hideAllLbMenus = () => {
      const m = document._azuOpenLbStyleMenu;
      if (!m) return;
      document._azuOpenLbStyleMenu = null;
      m.hidden = true;
      const ownerBtn = m._lbOwnerBtn || (m.parentElement && m.parentElement.querySelector('[data-lb-style]'));
      if (ownerBtn) ownerBtn.setAttribute('aria-expanded', 'false');
      if (typeof window.azuRestorePopover === 'function') window.azuRestorePopover(m._lbOwnerWrap, m);
    };
    document.addEventListener('click', hideAllLbMenus);
    window.addEventListener('resize', hideAllLbMenus, { passive: true });
    window.addEventListener('scroll', hideAllLbMenus, { passive: true, capture: true });
  }
  wrap.scrollTop = prevScrollTop;
}

