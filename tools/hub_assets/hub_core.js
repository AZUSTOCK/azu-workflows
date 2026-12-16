const hub = {
  brand: 'AzuWorkflows',
  tools: [],
  tasks: [],
  guides: [],
  versions: null,
  statusLoaded: false,
  updateInfo: null,
  activeToolCat: 'all',
  catFocusKey: 'all',
  focusedGroupKey: '',
  navFocusIdx: 0,
  collapsedCats: {},
  openedFrames: {},
  mruStack: [],   // toolId -> { iframe, url, loaded }
  loadingTools: {},   // toolId -> true while starting subprocess or loading iframe
  depPromptedRuns: {}, // taskId -> run signature already prompted
  depModalCtx: null,   // { taskId, packages }
  taskCache: {},
  activeHubTab: 'tools',
  activeToolId: '',
  selectedToolId: '',
  selectedTaskId: '',
  selectedGuideFile: '',
  activeGuideFile: '',
  focusZone: 'grid',
  pollTimer: null,
};

function esc(s) { return window.azuEsc(s); }

function hubToast(msg, isErr = false) {
  const hud = document.getElementById('digit-hud');
  if (hud) hud.classList.remove('show');
  if (window.azuToast) window.azuToast(msg, Boolean(isErr));
}

async function api(path, method = 'GET', body = null) {
  const opts = { method, label: false, silent: true, checkOk: false };
  if (method !== 'GET') opts.body = body || {};
  return window.azuFetch(path, opts);
}

function getTheme() {
  return window.azuTheme ? window.azuTheme.get() : (document.documentElement.getAttribute('data-theme') || 'dark');
}
function applyTheme(theme) {
  if (window.azuTheme) {
    window.azuTheme.set(theme, true);
    return;
  }
  document.documentElement.setAttribute('data-theme', theme);
  Object.values(hub.openedFrames).forEach(({ iframe }) => {
    try { iframe.contentWindow.postMessage({ type: 'azu-theme', theme }, '*'); } catch {}
    try { iframe.contentWindow.postMessage({ type: 'azu-tool-theme', theme }, '*'); } catch {}
  });
}

function renderVerPill(vi) {
  if (!vi || !vi.version) return '<span class="ver-pill" style="opacity:.45;">…</span>';
  const cls = vi.status === 'released' ? '' : 'dev';
  return `<span class="ver-pill ${cls}" title="狀態：${esc(vi.status || '-')}">${esc(vi.version)}</span>`;
}

function updateNavMenuState() {
  const hasTool = Boolean(hub.activeToolId);
  const closeAllEl = document.getElementById('close-all-tools-btn');
  if (closeAllEl) closeAllEl.disabled = Object.keys(hub.openedFrames || {}).length === 0;
  ['back-menu-btn', 'reload-tool-btn', 'open-newtab-btn', 'close-tool-btn'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = !hasTool;
  });
}
function _azuPointInTriangle(p, a, b, c) {
  return window.azuPointInTriangle ? window.azuPointInTriangle(p, a, b, c) : false;
}
let _resetNavSubmenus = () => {};
function closeNavMenu() {
  const w = document.getElementById('nav-menu-wrap');
  if (w) w.classList.remove('open');
  _resetNavSubmenus();
}
const _navMenuBtn = document.getElementById('nav-menu-btn');
const _navMenuWrap = document.getElementById('nav-menu-wrap');
if (_navMenuBtn && _navMenuWrap) {
  const _navDropdown = document.getElementById('nav-menu-dropdown');
  const _subGroups = Array.from(_navMenuWrap.querySelectorAll('.nav-menu-group'));
  let _activeCat = '';
  let _clickLocked = false;
  let _anchorPt = null;
  let _pendingCat = '';
  let _hoverTimer = null;


  const _getActivePanel = () => {
    const grp = _subGroups.find((g) => g.getAttribute('data-sub-group') === _activeCat);
    return grp ? grp.querySelector('.nav-submenu-panel') : null;
  };

  const _getSafeTri = () => {
    if (!_navMenuWrap.classList.contains('open') || !_activeCat || !_navDropdown) return null;
    const panel = _getActivePanel();
    const btn = _navMenuWrap.querySelector(`.nav-cat-btn[data-cat="${_activeCat}"]`);
    if (!panel || !btn) return null;
    const subRect = panel.getBoundingClientRect();
    const menuRect = _navDropdown.getBoundingClientRect();
    if (!subRect.width) return null;
    const isLeft = subRect.right <= menuRect.left + 8;
    const cornerX = isLeft ? subRect.right : subRect.left;
    const padY = 14;
    const p1 = { x: cornerX, y: Math.max(8, subRect.top - padY) };
    const p2 = { x: cornerX, y: Math.min(window.innerHeight - 8, subRect.bottom + padY) };
    let p0 = _anchorPt;
    if (!p0) {
      const r = btn.getBoundingClientRect();
      p0 = { x: isLeft ? r.right - 14 : r.left + 14, y: r.top + r.height / 2 };
    }
    return { p0, p1, p2 };
  };

  const _positionActiveSubmenu = () => {
    if (!_navMenuWrap.classList.contains('open') || !_activeCat || !_navDropdown) return;
    const panel = _getActivePanel();
    const btn = _navMenuWrap.querySelector(`.nav-cat-btn[data-cat="${_activeCat}"]`);
    if (!panel || !btn) return;
    const menuRect = _navDropdown.getBoundingClientRect();
    const btnRect = btn.getBoundingClientRect();
    const subRect = panel.getBoundingClientRect();
    const gap = 8;
    let left = menuRect.left - subRect.width - gap;
    if (left < 10) left = Math.min(window.innerWidth - subRect.width - 10, menuRect.right + gap);
    let top = btnRect.top - 6;
    if (top + subRect.height > window.innerHeight - 12) {
      top = Math.max(58, window.innerHeight - subRect.height - 12);
    }
    panel.style.left = `${Math.round(left)}px`;
    panel.style.top = `${Math.round(top)}px`;
  };

  const _activateCat = (cid) => {
    _activeCat = cid;
    _pendingCat = '';
    _subGroups.forEach((grp) => {
      const on = grp.getAttribute('data-sub-group') === cid;
      grp.classList.toggle('sub-open', on);
      const btn = grp.querySelector('.nav-cat-btn');
      if (btn) {
        btn.classList.toggle('cat-active', on);
        btn.setAttribute('aria-expanded', String(on));
      }
    });
    if (cid) _positionActiveSubmenu();
  };

  _resetNavSubmenus = () => {
    clearTimeout(_hoverTimer);
    _activeCat = '';
    _clickLocked = false;
    _anchorPt = null;
    _pendingCat = '';
    _subGroups.forEach((grp) => {
      grp.classList.remove('sub-open');
      const btn = grp.querySelector('.nav-cat-btn');
      if (btn) {
        btn.classList.remove('cat-active');
        btn.setAttribute('aria-expanded', 'false');
      }
    });
  };

  _subGroups.forEach((grp) => {
    const cid = grp.getAttribute('data-sub-group') || '';
    const btn = grp.querySelector('.nav-cat-btn');
    if (!btn) return;
    btn.addEventListener('mouseenter', (e) => {
      if (cid === _activeCat) {
        clearTimeout(_hoverTimer);
        _pendingCat = '';
        _anchorPt = { x: e.clientX, y: e.clientY };
        return;
      }
      if (_clickLocked) return;
      const pt = { x: e.clientX, y: e.clientY };
      const tri = _getSafeTri();
      if (tri && _azuPointInTriangle(pt, tri.p0, tri.p1, tri.p2)) {
        _pendingCat = cid;
        clearTimeout(_hoverTimer);
        _hoverTimer = setTimeout(() => {
          if (_pendingCat === cid && !_clickLocked && _navMenuWrap.classList.contains('open')) {
            _anchorPt = pt;
            _activateCat(cid);
          }
        }, 300);
        return;
      }
      clearTimeout(_hoverTimer);
      _anchorPt = pt;
      _activateCat(cid);
    });
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      clearTimeout(_hoverTimer);
      if (_activeCat === cid && _clickLocked) {
        _clickLocked = false;
        return;
      }
      _clickLocked = true;
      _anchorPt = { x: e.clientX, y: e.clientY };
      _activateCat(cid);
    });
  });

  document.addEventListener('mousemove', (e) => {
    if (!_navMenuWrap.classList.contains('open') || !_activeCat) return;
    const pt = { x: e.clientX, y: e.clientY };
    const tgt = e.target;
    if (tgt && tgt.closest && tgt.closest(`.nav-cat-btn[data-cat="${_activeCat}"]`)) {
      _anchorPt = pt;
      return;
    }
    if (tgt && tgt.closest && tgt.closest('.nav-submenu-panel')) {
      clearTimeout(_hoverTimer);
      _pendingCat = '';
      return;
    }
    const tri = _getSafeTri();
    if (tri && _pendingCat && !_clickLocked && !_azuPointInTriangle(pt, tri.p0, tri.p1, tri.p2)) {
      clearTimeout(_hoverTimer);
      const nextCid = _pendingCat;
      _anchorPt = pt;
      _activateCat(nextCid);
    }
  });

  window.addEventListener('resize', _positionActiveSubmenu);

  _navMenuBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const isOpen = _navMenuWrap.classList.toggle('open');
    if (!isOpen) _resetNavSubmenus();
  });
  document.addEventListener('click', (e) => {
    if (!_navMenuWrap.contains(e.target)) closeNavMenu();
  });
  _navMenuWrap.querySelectorAll('.nav-menu-item:not(.nav-cat-btn)').forEach(item => {
    item.addEventListener('click', () => closeNavMenu());
  });
}

function showHome() {
  hub.activeToolId = '';
  document.getElementById('hub-home').style.display = 'block';
  document.getElementById('tool-stage').classList.remove('active');
  updateNavMenuState();
  renderQuickBar();
  renderHomeGrids();
}

function renderQuickBar() {
  const bar = document.getElementById('quick-switch-bar');
  bar.innerHTML = '';
  for (const t of hub.tools) {
    const rec = hub.openedFrames[t.id];
    const isLoading = Boolean(hub.loadingTools[t.id] || (rec && (!rec.loaded || rec.innerLoading)));
    const isOpen = Boolean(rec);
    const dotCls = isLoading ? 'run' : (isOpen ? 'on' : '');
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn' + (t.id === hub.activeToolId ? ' active' : '');
    const tName = typeof window.azuTranslateText === 'function' ? window.azuTranslateText(t.name) : t.name;
    const closeVerb = typeof window.azuTranslateText === 'function' ? window.azuTranslateText('關閉') : '關閉';
    btn.innerHTML = `<span class="dot ${dotCls}"></span><span class="q-num">[${esc(t.num)}]</span><span class="q-name">${esc(t.name)}</span>${isOpen ? `<span class="q-close" data-close-tid="${esc(t.id)}" title="${esc(closeVerb + ' ' + tName)}">×</span>` : ''}`;
    btn.dataset.tid = t.id;
    btn.onclick = (e) => {
      const xBtn = e.target.closest('[data-close-tid]');
      if (xBtn) { e.stopPropagation(); closeTool(xBtn.dataset.closeTid); return; }
      openTool(t.id);
    };
    btn.addEventListener('auxclick', (e) => {
      if (e.button === 1 && hub.openedFrames[t.id]) {
        e.preventDefault();
        closeTool(t.id);
      }
    });
    btn.addEventListener('mousedown', (e) => {
      if (e.button === 1 && hub.openedFrames[t.id]) e.preventDefault();
    });
    btn.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      openTabContextMenu(t.id, e.clientX, e.clientY);
    });
    bar.appendChild(btn);
  }
  if (window.azuApplyI18n) window.azuApplyI18n(bar);
  const activeTabBtn = bar.querySelector('.btn.active');
  if (activeTabBtn) {
    const pad = 28;
    const barRect = bar.getBoundingClientRect();
    const btnRect = activeTabBtn.getBoundingClientRect();
    let nextScroll = null;
    if (btnRect.left < barRect.left + pad) {
      nextScroll = Math.max(0, bar.scrollLeft + (btnRect.left - barRect.left) - pad);
    } else if (btnRect.right > barRect.right - pad) {
      nextScroll = Math.min(
        Math.max(0, bar.scrollWidth - bar.clientWidth),
        bar.scrollLeft + (btnRect.right - barRect.right) + pad
      );
    }
    if (nextScroll !== null) {
      if (typeof bar.scrollTo === 'function') {
        bar.scrollTo({ left: nextScroll, behavior: 'smooth' });
      } else {
        bar.scrollLeft = nextScroll;
      }
    }
  }
  syncQuickBarArrows();
}

function syncQuickBarArrows() {
  const bar = document.getElementById('quick-switch-bar');
  const prev = document.getElementById('qs-prev');
  const next = document.getElementById('qs-next');
  if (!bar || !prev || !next) return;
  const overflow = bar.scrollWidth > bar.clientWidth + 4;
  const canPrev = overflow && bar.scrollLeft > 4;
  const canNext = overflow && (bar.scrollLeft + bar.clientWidth) < (bar.scrollWidth - 4);
  prev.classList.toggle('show', canPrev);
  next.classList.toggle('show', canNext);
  const wrap = bar.closest('.qs-wrap');
  if (wrap) {
    wrap.classList.toggle('can-prev', canPrev);
    wrap.classList.toggle('can-next', canNext);
  }
}

async function openTool(toolId, extraQuery = '') {
  const tool = hub.tools.find(t => t.id === toolId);
  if (!tool) return;
  hub.activeToolId = toolId;
  hub.mruStack = [toolId, ...(hub.mruStack || []).filter(id => id !== toolId)];
  document.getElementById('hub-home').style.display = 'none';
  document.getElementById('tool-stage').classList.add('active');
  updateNavMenuState();

  const container = document.getElementById('tool-frames');
  const mask = document.getElementById('loading-mask');
  const ltext = document.getElementById('loading-text');

  Object.entries(hub.openedFrames).forEach(([id, rec]) => {
    rec.iframe.classList.toggle('active', id === toolId);
  });

  let baseUrl = tool.url || '';
  if (tool.mode === 'subprocess' && !hub.openedFrames[toolId]) {
    hub.loadingTools[toolId] = true;
    renderQuickBar();
    renderHomeGrids();
    ltext.textContent = `正在啟動 ${tool.name}`;
    mask.classList.add('show');
    try {
      const started = await api('/api/hub/start-tool', 'POST', { id: toolId });
      baseUrl = started.url;
    } catch (err) {
      delete hub.loadingTools[toolId];
      mask.classList.remove('show');
      hubToast(`啟動 ${tool.name} 失敗：${err.message}`, true);
      showHome();
      return;
    }
  } else if (tool.mode === 'subprocess' && hub.openedFrames[toolId]) {
    baseUrl = hub.openedFrames[toolId].baseUrl || hub.openedFrames[toolId].url;
  }

  const targetUrl = extraQuery ? (baseUrl + (baseUrl.includes('?') ? '&' : '?') + extraQuery) : baseUrl;
  const existing = hub.openedFrames[toolId];
  if (existing && (!extraQuery || existing.url === targetUrl)) {
    existing.iframe.classList.add('active');
    if (existing.loaded) mask.classList.remove('show');
    else { ltext.textContent = `正在載入 ${tool.name}`; mask.classList.add('show'); }
    renderQuickBar();
    return;
  }

  if (existing) existing.iframe.remove();
  const frame = document.createElement('iframe');
  frame.className = 'tool-frame active';
  frame.dataset.toolFrame = toolId;
  const rec = { iframe: frame, url: targetUrl, baseUrl, loaded: false, innerLoading: false, mode: tool.mode || 'route' };
  hub.openedFrames[toolId] = rec;
  hub.loadingTools[toolId] = true;

  ltext.textContent = `正在載入 ${tool.name}`;
  mask.classList.add('show');
  frame.onload = () => {
    try { frame.contentWindow.postMessage({ type: 'azu-lang', lang: window.azuGetLang ? window.azuGetLang() : 'en' }, '*'); } catch (_) {}
    rec.loaded = true;
    delete hub.loadingTools[toolId];
    if (hub.activeToolId === toolId) mask.classList.remove('show');
    renderQuickBar();
    renderHomeGrids();
    const curTheme = getTheme();
    const curOv = window.azuTheme ? window.azuTheme.getOverrides(curTheme) : {};
    try { frame.contentWindow.postMessage({ type: 'azu-theme', theme: curTheme, overrides: curOv }, '*'); } catch {}
    try { frame.contentWindow.postMessage({ type: 'azu-tool-theme', theme: curTheme, overrides: curOv }, '*'); } catch {}
    try { const ar = localStorage.getItem('azu_hub_active_repo') || ''; if (ar) frame.contentWindow.postMessage({ type: 'azu-active-repo', targetDir: ar }, '*'); } catch {}
  };
  frame.src = targetUrl;
  container.appendChild(frame);
  renderQuickBar();
}

function reloadActiveTool() {
  const id = hub.activeToolId;
  if (!id || !hub.openedFrames[id]) return;
  const tool = hub.tools.find(t => t.id === id);
  const rec = hub.openedFrames[id];
  rec.loaded = false;
  hub.loadingTools[id] = true;
  renderQuickBar();
  renderHomeGrids();
  document.getElementById('loading-text').textContent = `正在重新載入 ${tool ? tool.name : id}`;
  document.getElementById('loading-mask').classList.add('show');
  rec.iframe.src = rec.url;
}

async function closeTool(toolId) {
  const rec = hub.openedFrames[toolId];
  if (rec) {
    if (rec.mode === 'subprocess') {
      try { await api('/api/hub/stop-tool', 'POST', { id: toolId }); } catch {}
    }
    rec.iframe.remove();
    delete hub.openedFrames[toolId];
    delete hub.loadingTools[toolId];
  }
  hub.mruStack = (hub.mruStack || []).filter(id => id !== toolId && hub.openedFrames[id]);
  if (hub.activeToolId === toolId) {
    const nextId = hub.mruStack[0] || Object.keys(hub.openedFrames)[0] || '';
    if (nextId) openTool(nextId);
    else showHome();
  } else {
    renderQuickBar();
    renderHomeGrids();
  }
}

let _tabCtxTargetId = '';
function closeTabContextMenu() {
  const m = document.getElementById('tab-ctx-menu');
  if (m) m.classList.remove('open');
  _tabCtxTargetId = '';
}
function openTabContextMenu(toolId, x, y) {
  const m = document.getElementById('tab-ctx-menu');
  if (!m) return;
  _tabCtxTargetId = toolId;
  const isOpen = Boolean(hub.openedFrames[toolId]);
  const openIds = Object.keys(hub.openedFrames || {});
  const setDis = (act, dis) => {
    const b = m.querySelector(`[data-tab-act="${act}"]`);
    if (b) b.disabled = dis;
  };
  setDis('reload', !isOpen);
  setDis('newtab', !isOpen);
  setDis('close', !isOpen);
  setDis('close-others', openIds.filter(id => id !== toolId).length === 0);
  setDis('close-all', openIds.length === 0);
  m.classList.add('open');
  const vw = window.innerWidth, vh = window.innerHeight;
  const rect = m.getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(x, vw - rect.width - 8)) + 'px';
  m.style.top = Math.max(8, Math.min(y, vh - rect.height - 8)) + 'px';
  if (window.azuHydrateSvgs) window.azuHydrateSvgs(m);
  if (window.azuApplyI18n) window.azuApplyI18n(m);
}
async function closeOtherTools(keepId) {
  const ids = Object.keys(hub.openedFrames || {}).filter(id => id !== keepId);
  for (const id of ids) await closeTool(id);
}
function cycleOpenToolTab(delta) {
  const openOrdered = (hub.tools || []).map(t => t.id).filter(id => hub.openedFrames[id]);
  if (openOrdered.length < 2) return;
  const idx = openOrdered.indexOf(hub.activeToolId);
  const nextIdx = idx < 0 ? 0 : (idx + delta + openOrdered.length) % openOrdered.length;
  openTool(openOrdered[nextIdx]);
}

function fmtElapsed(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(1) : '0.0';
}

function taskBadgeHtml(task) {
  const st = hub.taskCache[task.id] || task;
  if (st.status === 'running') return `<span class="dot run"></span>執行中 · ${fmtElapsed(st.elapsed)}s`;
  if (st.status === 'ok') return `<span class="dot on"></span>成功 · ${fmtElapsed(st.elapsed)}s`;
  if (st.status === 'failed') return `<span class="dot err"></span>失敗 (${st.returncode}) · ${fmtElapsed(st.elapsed)}s`;
  if (st.status === 'stopped') return `<span class="dot"></span>已停止 · ${fmtElapsed(st.elapsed)}s`;
  return `<span class="dot"></span>尚未執行`;
}

const _TOOL_CAT_DEFS = [
  { key: 'project', label: '專案工具' },
  { key: 'release', label: '流程與發版' },
  { key: 'guard', label: '檢查與防護' },
  { key: 'media', label: '媒體處理' },
  { key: 'dev', label: '維護工具' },
];

const _TOOL_CAT_KEYS = new Set(_TOOL_CAT_DEFS.map(d => d.key));
function getOrderedCatDefs() {
  const order = Array.isArray(hub.toolLayout && hub.toolLayout.category_order) ? hub.toolLayout.category_order : [];
  if (!order.length) return _TOOL_CAT_DEFS;
  const byKey = new Map(_TOOL_CAT_DEFS.map(d => [d.key, d]));
  const out = [];
  for (const k of order) {
    const d = byKey.get(String(k || '').toLowerCase());
    if (d && !out.includes(d)) out.push(d);
  }
  for (const d of _TOOL_CAT_DEFS) if (!out.includes(d)) out.push(d);
  return out;
}
function classifyToolCategory(t) {
  const explicit = String((t && t.category) || '').trim().toLowerCase();
  if (explicit && _TOOL_CAT_KEYS.has(explicit)) return explicit;
  const tag = String((t && t.tag) || '').trim().toLowerCase();
  const id = String((t && t.id) || '').trim().toLowerCase();
  if (['ci/cd', 'discord', 'logs'].includes(tag) || id.includes('wizard') || id.includes('embed') || id.includes('version_log') || id.includes('version-log')) return 'release';
  if (['guard', 'lint'].includes(tag) || id.includes('repo_guard') || id.includes('repo-guard') || id.includes('text_inspector') || id.includes('text-inspector')) return 'guard';
  if (tag === 'media' || id.includes('exif') || id.includes('webp') || id.includes('image_tool') || id.includes('image-tool')) return 'media';
  if (['template', 'i18n'].includes(tag) || id.includes('scaffolder') || id.includes('i18n')) return 'dev';
  return 'project';
}
function groupToolsByCategory(list) {
  const grouped = new Map();
  for (const def of getOrderedCatDefs()) grouped.set(def.key, []);
  for (const t of (Array.isArray(list) ? list : [])) grouped.get(classifyToolCategory(t)).push(t);
  return grouped;
}
function normalizeGroupedToolOrder(rawTools) {
  const list = Array.isArray(rawTools) ? rawTools : [];
  if (!list.length) return [];
  const customOrd = Array.isArray(hub.toolLayout && hub.toolLayout.tool_order) ? hub.toolLayout.tool_order : [];
  if (customOrd.length) {
    return list.map((t, idx) => ({ ...t, num: String(idx + 1) }));
  }
  const grouped = groupToolsByCategory(list);
  const ordered = [];
  for (const def of getOrderedCatDefs()) ordered.push(...grouped.get(def.key));
  return ordered.map((t, idx) => ({ ...t, num: String(idx + 1) }));
}
function getVisibleToolList() {
  const grouped = groupToolsByCategory(hub.tools);
  const nonEmpty = getOrderedCatDefs().filter(d => (grouped.get(d.key) || []).length > 0);
  if (hub.activeToolCat !== 'all' && nonEmpty.some(d => d.key === hub.activeToolCat)) {
    return grouped.get(hub.activeToolCat) || [];
  }
  if (nonEmpty.length > 1) {
    const out = [];
    for (const def of nonEmpty) {
      if (!hub.collapsedCats[def.key]) out.push(...grouped.get(def.key));
    }
    return out;
  }
  return hub.tools.slice();
}

function buildToolCardEl(t) {
  const rec = hub.openedFrames[t.id];
  const isLoading = Boolean(hub.loadingTools[t.id] || (rec && (!rec.loaded || rec.innerLoading)));
  const isOpen = Boolean(rec && rec.loaded && !rec.innerLoading);
  const dotCls = isLoading ? 'run' : (isOpen ? 'on' : '');
  const card = document.createElement('div');
  card.className = 'card' + (hub.selectedToolId === t.id ? ' selected' : '');
  card.dataset.toolCard = t.id;
  card.tabIndex = -1;
  const vi = hub.versions && hub.versions.targets && hub.versions.targets['tool:' + t.id];
  card.innerHTML = `
    <div>
      <div class="card-top">
        <span class="num-pill">${esc(t.num)}</span>
        <span style="display:inline-flex;gap:5px;align-items:center;">
          ${renderVerPill(vi)}
          <span class="tag">${esc(t.tag)}</span>
        </span>
      </div>
      <h3>${esc(t.name)}</h3>
      <p>${esc(t.desc)}</p>
    </div>
    <div class="card-foot">
      <span style="font-size:11.5px;color:var(--muted);display:inline-flex;align-items:center;gap:5px;">
        <span class="dot ${dotCls}"></span>${isLoading ? '載入中…' : (isOpen ? '已開啟（免重載）' : '尚未開啟')}
      </span>
      <span style="font-size:12px;color:var(--accent);font-weight:600;">${isOpen ? '切換 →' : '開啟 →'}</span>
    </div>`;
  card.onclick = () => openTool(t.id);
  return card;
}

function renderHomeGrids() {
  const tGrid = document.getElementById('tools-grid');
  const catBar = document.getElementById('tool-cat-bar');
  tGrid.innerHTML = '';

  const grouped = groupToolsByCategory(hub.tools);
  const nonEmpty = getOrderedCatDefs().filter(d => (grouped.get(d.key) || []).length > 0);
  if (hub.activeToolCat !== 'all' && !nonEmpty.some(d => d.key === hub.activeToolCat)) {
    hub.activeToolCat = 'all';
  }
  if (catBar) {
    if (nonEmpty.length > 1) {
      catBar.classList.add('show');
      const allChipKeys = ['all', ...nonEmpty.map(d => d.key)];
      const curCatFocusKey = allChipKeys.includes(hub.catFocusKey) ? hub.catFocusKey : hub.activeToolCat;
      hub.catFocusKey = curCatFocusKey;
      catBar.innerHTML =
        `<button type="button" role="tab" aria-selected="${hub.activeToolCat === 'all'}" tabindex="${curCatFocusKey === 'all' ? '0' : '-1'}" class="cat-chip${hub.activeToolCat === 'all' ? ' active' : ''}" data-cat="all"><span>全部</span><span class="cat-chip-cnt">${hub.tools.length}</span></button>` +
        nonEmpty.map(d => `<button type="button" role="tab" aria-selected="${hub.activeToolCat === d.key}" tabindex="${curCatFocusKey === d.key ? '0' : '-1'}" class="cat-chip${hub.activeToolCat === d.key ? ' active' : ''}" data-cat="${esc(d.key)}"><span>${esc(d.label)}</span><span class="cat-chip-cnt">${grouped.get(d.key).length}</span></button>`).join('');
      catBar.querySelectorAll('[data-cat]').forEach(btn => {
        btn.onclick = () => {
          const pickedCat = btn.dataset.cat || 'all';
          hub.activeToolCat = pickedCat;
          hub.catFocusKey = pickedCat;
          hub.focusedGroupKey = '';
          renderHomeGrids();
          if (hub.focusZone === 'catbar') updateCatBarKbFocus(true);
        };
      });
    } else {
      catBar.classList.remove('show');
      catBar.innerHTML = '';
    }
  }

  if (hub.activeToolCat === 'all' && nonEmpty.length > 1) {
    tGrid.className = 'tool-groups';
    for (const def of nonEmpty) {
      const list = grouped.get(def.key);
      const isCol = Boolean(hub.collapsedCats[def.key]);
      const sec = document.createElement('section');
      sec.className = 'tool-group' + (isCol ? ' collapsed' : '');
      const head = document.createElement('button');
      head.type = 'button';
      head.className = 'tool-group-head';
      head.dataset.groupKey = def.key;
      head.setAttribute('aria-expanded', isCol ? 'false' : 'true');
      head.innerHTML = `<span class="grp-chev" data-svg="chevronRight"></span><span>${esc(def.label)}</span><span class="tool-group-cnt">${list.length}</span>`;
      head.onclick = () => {
        const next = !hub.collapsedCats[def.key];
        hub.collapsedCats[def.key] = next;
        sec.classList.toggle('collapsed', next);
        head.setAttribute('aria-expanded', next ? 'false' : 'true');
        try { localStorage.setItem('azu_hub_collapsed_cats', JSON.stringify(hub.collapsedCats)); } catch {}
        if (next && hub.selectedToolId && list.some(t => t.id === hub.selectedToolId)) {
          hub.selectedToolId = '';
          _syncCardSelectedClasses();
        }
      };
      const subGrid = document.createElement('div');
      subGrid.className = 'grid';
      for (const t of list) subGrid.appendChild(buildToolCardEl(t));
      sec.appendChild(head);
      sec.appendChild(subGrid);
      tGrid.appendChild(sec);
    }
  } else {
    tGrid.className = 'grid';
    const list = hub.activeToolCat === 'all' ? hub.tools : (grouped.get(hub.activeToolCat) || []);
    for (const t of list) tGrid.appendChild(buildToolCardEl(t));
  }

  const cGrid = document.getElementById('tasks-grid');
  cGrid.innerHTML = '';
  for (const task of hub.tasks) {
    const st = hub.taskCache[task.id] || task;
    const card = document.createElement('div');
    card.className = 'card' + (hub.selectedTaskId === task.id ? ' selected' : '');
    card.dataset.taskCard = task.id;
    card.tabIndex = -1;
    card.innerHTML = `
      <div>
        <div class="card-top">
          <span class="num-pill">${esc(task.num)}</span>
          <span class="tag">指令</span>
        </div>
        <h3>${esc(task.name)}</h3>
        <p>${esc(task.desc)}</p>
      </div>
      <div class="card-foot">
        <span data-task-badge="${esc(task.id)}" style="font-size:11.5px;color:var(--muted);display:inline-flex;align-items:center;gap:5px;">${taskBadgeHtml(task)}</span>
        <span class="card-foot-acts">
          ${renderTaskOptionSelectHtml(task)}
          <button type="button" class="btn ${st.status === 'running' ? 'danger' : 'run-btn'}" data-action="${st.status === 'running' ? 'stop' : 'run'}">${st.status === 'running' ? '停止' : '執行'}</button>
        </span>
      </div>`;
    card.onclick = () => selectTask(task.id, { toggle: true });
    card.querySelector('button[data-action]').onclick = (e) => {
      e.stopPropagation();
      const curSt = hub.taskCache[task.id] || task;
      if (curSt.status === 'running') stopTask(task.id);
      else runTask(task.id);
    };
    const modeSel = card.querySelector('[data-task-opt-sel]');
    if (modeSel) {
      modeSel.onchange = (e) => {
        e.stopPropagation();
        setTaskOptionValue(task, modeSel.value);
      };
    }
    cGrid.appendChild(card);
  }

  const gGrid = document.getElementById('guides-grid');
  gGrid.innerHTML = '';
  for (const g of hub.guides) {
    const card = document.createElement('div');
    card.className = 'card' + (hub.selectedGuideFile === g.file ? ' selected' : '');
    card.dataset.guideCard = g.file;
    card.tabIndex = -1;
    const vi = hub.versions && hub.versions.targets && hub.versions.targets['guide:' + g.file];
    card.innerHTML = `
      <div>
        <div class="card-top">
          <span class="num-pill"><span class="ico-svg" data-svg="book"></span></span>
          <span style="display:inline-flex;gap:5px;align-items:center;flex-wrap:wrap;justify-content:flex-end;">
            ${renderVerPill(vi)}
            <span class="tag">${esc(g.file.split('/').pop())}</span>
          </span>
        </div>
        <h3>${esc(g.title)}</h3>
        <p>${esc(g.summary)}</p>
      </div>
      <div class="card-foot">
        <span style="font-size:11.5px;color:var(--muted);">Markdown 指南</span>
        <button class="btn primary" style="padding:4px 10px;font-size:11.5px;">閱讀</button>
      </div>`;
    card.onclick = () => openGuideModal(g.file);
    gGrid.appendChild(card);
  }
  if (window.azuHydrateSvgs) window.azuHydrateSvgs(document.getElementById('hub-home'));
  if (window.azuApplyI18n) window.azuApplyI18n(document.getElementById('hub-home'));
}

function renderAnsiHtml(raw) {
  const s = esc(String(raw || ''));
  const colorMap = {
    '30': '#64748b', '31': '#f87171', '32': '#34d399', '33': '#fbbf24',
    '34': '#60a5fa', '35': '#c084fc', '36': '#38bdf8', '37': '#e2e8f0',
    '90': '#94a3b8', '91': '#fca5a5', '92': '#6ee7b7', '93': '#fde047',
    '94': '#93c5fd', '95': '#d8b4fe', '96': '#67e8f9', '97': '#ffffff',
  };
  let open = false;
  let color = '';
  let bold = false;
  let dim = false;
  const out = s.replace(/\x1b\[([0-9;]*)m/g, (_, seq) => {
    const codes = (seq || '0').split(';');
    for (const c of codes) {
      if (c === '0' || c === '') { color = ''; bold = false; dim = false; }
      else if (c === '1') { bold = true; }
      else if (c === '2') { dim = true; }
      else if (colorMap[c]) { color = colorMap[c]; }
    }
    let tag = open ? '</span>' : '';
    const styles = [];
    if (color) styles.push('color:' + color);
    if (bold) styles.push('font-weight:700');
    if (dim) styles.push('opacity:0.75');
    if (styles.length) {
      tag += `<span style="${styles.join(';')}">`;
      open = true;
    } else {
      open = false;
    }
    return tag;
  }).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '');
  return open ? out + '</span>' : out;
}

function renderConsole() {
  const card = document.getElementById('console-card');
  if (!hub.selectedTaskId) { card.classList.remove('show'); return; }
  const st = hub.taskCache[hub.selectedTaskId] || hub.tasks.find(t => t.id === hub.selectedTaskId);
  if (!st) return;
  card.classList.add('show');
  const title = document.getElementById('console-title');
  const pre = document.getElementById('console-pre');
  const runBtn = document.getElementById('console-run-btn');
  const stopBtn = document.getElementById('console-stop-btn');
  const clearBtn = document.getElementById('console-clear-btn');
  const statusMap = { running: '執行中', ok: '完成', failed: '失敗', stopped: '已停止' };
  title.textContent = `[${statusMap[st.status] || '待執行'}] [${st.num}] ${st.name}${st.elapsed != null ? `（${fmtElapsed(st.elapsed)}s）` : ''}`;
  runBtn.style.display = st.status === 'running' ? 'none' : 'inline-flex';
  const cModeSel = document.getElementById('console-output-mode');
  if (cModeSel) {
    const baseTask = hub.tasks.find(x => x.id === st.id) || st;
    const spec = getTaskOptionSpec(baseTask);
    if (spec) {
      const curVal = getTaskOptionValue(baseTask);
      const prefix = spec.label ? `${spec.label}：` : '';
      if (cModeSel.dataset.taskId !== String(baseTask.id || '')) {
        cModeSel.dataset.taskId = String(baseTask.id || '');
        cModeSel.innerHTML = spec.options.map(o => `<option value="${esc(o.value)}"${o.value === curVal ? ' selected' : ''}>${esc(prefix + o.label)}</option>`).join('');
        cModeSel.title = spec.title || spec.label || '選擇執行選項';
      }
      cModeSel.style.display = 'inline-block';
      if (cModeSel.value !== curVal) cModeSel.value = curVal;
      cModeSel.onchange = () => setTaskOptionValue(baseTask, cModeSel.value);
    } else {
      cModeSel.style.display = 'none';
    }
  }
  stopBtn.style.display = st.status === 'running' ? 'inline-flex' : 'none';
  clearBtn.disabled = st.status === 'running' || !st.output;
  const rawOut = st.output || (st.status === 'running' ? '已啟動，等待輸出…' : '點擊「執行」開始執行此指令。');
  pre.translate = !st.output;
  if (pre._lastRawOut !== rawOut) {
    pre._lastRawOut = rawOut;
    pre.innerHTML = renderAnsiHtml(rawOut);
    if (st.status === 'running') pre.scrollTop = pre.scrollHeight;
  }
}

function ensurePolling() {
  const running = Object.values(hub.taskCache).filter(t => t && t.status === 'running');
  if (!running.length) {
    if (hub.pollTimer) { clearInterval(hub.pollTimer); hub.pollTimer = null; }
    updateHubTabBadges();
    return;
  }
  if (hub.pollTimer) return;
  hub.pollTimer = setInterval(async () => {
    try {
      const ids = Object.values(hub.taskCache).filter(t => t && t.status === 'running').map(t => t.id);
      if (!ids.length) { ensurePolling(); return; }
      await Promise.all(ids.map(async (tid) => {
        const st = await api(`/api/hub/task-status?id=${encodeURIComponent(tid)}`);
        hub.taskCache[tid] = st;
        if (st.status === 'failed' && Array.isArray(st.missing_packages) && st.missing_packages.length) {
          const runSig = `${tid}:${st.elapsed}:${st.returncode}:${st.missing_packages.join(',')}`;
          if (hub.depPromptedRuns[tid] !== runSig) {
            hub.depPromptedRuns[tid] = runSig;
            openDepModal(tid, st);
          }
        }
        const badgeEl = document.querySelector(`[data-task-badge="${CSS.escape(tid)}"]`);
        const baseTask = hub.tasks.find(x => x.id === tid) || st;
        if (badgeEl) badgeEl.innerHTML = taskBadgeHtml(baseTask);
        const cardEl = document.querySelector(`[data-task-card="${CSS.escape(tid)}"]`);
        const btnEl = cardEl && cardEl.querySelector('button[data-action]');
        if (btnEl) {
          const isRun = st.status === 'running';
          btnEl.className = 'btn ' + (isRun ? 'danger' : 'run-btn');
          btnEl.dataset.action = isRun ? 'stop' : 'run';
          btnEl.textContent = isRun ? '停止' : '執行';
        }
      }));
      renderConsole();
      updateHubTabBadges();
      hub.pollFailCount = 0;
      ensurePolling();
    } catch {
      hub.pollFailCount = (hub.pollFailCount || 0) + 1;
      if (hub.pollFailCount >= 2) {
        if (hub.pollTimer) { clearInterval(hub.pollTimer); hub.pollTimer = null; }
        if (window.azuReportDisconnect) window.azuReportDisconnect();
      }
    }
  }, 400);
}

function _focusCardEl(cardEl) {
  if (!cardEl) return;
  const act = document.activeElement;
  if (act && cardEl.contains(act) && act !== cardEl) return;
  if (typeof cardEl.focus === 'function') cardEl.focus({ preventScroll: true });
}

async function selectTask(taskId, opts) {
  if (opts && opts.toggle && hub.selectedTaskId === taskId) {
    hub.selectedTaskId = '';
    _syncCardSelectedClasses();
    renderConsole();
    return;
  }
  if (hub.activeToolId) showHome();
  switchHubTab('tasks');
  hub.focusZone = 'grid';
  hub.selectedToolId = '';
  hub.selectedGuideFile = '';
  hub.selectedTaskId = taskId;
  updateTabKbFocus();
  _syncCardSelectedClasses();
  const prevCard = document.querySelector(`[data-task-card="${CSS.escape(taskId)}"]`);
  if (prevCard) {
    prevCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    _focusCardEl(prevCard);
  }
  try { hub.taskCache[taskId] = await api(`/api/hub/task-status?id=${encodeURIComponent(taskId)}`); } catch {}
  const curAct = document.activeElement;
  const hadInnerFocus = Boolean(prevCard && curAct && prevCard.contains(curAct) && curAct !== prevCard);
  renderHomeGrids();
  renderConsole();
  ensurePolling();
  if (!hadInnerFocus && hub.selectedTaskId === taskId && hub.focusZone === 'grid') {
    const freshCard = document.querySelector(`[data-task-card="${CSS.escape(taskId)}"]`);
    _focusCardEl(freshCard);
  }
}
const DEFAULT_TEST_OPTION_SPEC = {
  param: 'output_mode',
  env: 'AZU_TEST_OUTPUT',
  default: 'azucout',
  label: '輸出',
  title: '選擇測試輸出引擎',
  options: [
    { value: 'azucout', label: 'azucout' },
    { value: 'table', label: '內建表格' },
    { value: 'unittest', label: '原生 unittest' },
  ],
};

function getTaskOptionSpec(task) {
  if (!task) return null;
  if (task.option_select && Array.isArray(task.option_select.options) && task.option_select.options.length) {
    return task.option_select;
  }
  if (task.id === 'unittest') return DEFAULT_TEST_OPTION_SPEC;
  return null;
}

function getTaskOptionStorageKey(task, spec) {
  if (spec && spec.param === 'output_mode' && task.id === 'unittest') return 'azu_test_output_mode';
  return `azu_task_opt_${task.id}`;
}

function getTaskOptionValue(task) {
  const spec = getTaskOptionSpec(task);
  if (!spec) return '';
  const valid = spec.options.map(o => String(o.value));
  const fallback = valid.includes(String(spec.default || '')) ? String(spec.default) : valid[0];
  try {
    const saved = localStorage.getItem(getTaskOptionStorageKey(task, spec));
    return (saved && valid.includes(saved)) ? saved : fallback;
  } catch { return fallback; }
}

function setTaskOptionValue(task, val) {
  const spec = getTaskOptionSpec(task);
  if (!spec) return;
  const valid = spec.options.map(o => String(o.value));
  const next = valid.includes(String(val)) ? String(val) : valid[0];
  try { localStorage.setItem(getTaskOptionStorageKey(task, spec), next); } catch {}
  const cSel = document.getElementById('console-output-mode');
  if (cSel && hub.selectedTaskId === task.id) cSel.value = next;
  document.querySelectorAll(`[data-task-opt-sel="${CSS.escape(task.id)}"]`).forEach(el => { el.value = next; });
}

function renderTaskOptionSelectHtml(task) {
  const spec = getTaskOptionSpec(task);
  if (!spec) return '';
  const cur = getTaskOptionValue(task);
  const opts = spec.options.map(o => `<option value="${esc(o.value)}"${String(o.value) === cur ? ' selected' : ''}>${esc(o.label)}</option>`).join('');
  return `<select class="btn" data-task-opt-sel="${esc(task.id)}" style="padding:3px 7px;font-size:11px;background:var(--panel-2);color:var(--text);" onclick="event.stopPropagation()" title="${esc(spec.title || spec.label || '選擇執行選項')}">${opts}</select>`;
}

async function runTask(taskId) {
  switchHubTab('tasks');
  hub.selectedTaskId = taskId;
  const taskObj = (hub.tasks || []).find(t => t.id === taskId) || { id: taskId };
  const spec = getTaskOptionSpec(taskObj);
  const payload = { id: taskId };
  if (spec) {
    const val = getTaskOptionValue(taskObj);
    if (spec.param) payload[spec.param] = val;
    if (spec.env) payload.env = { [spec.env]: val };
  }
  try { hub.taskCache[taskId] = await api('/api/hub/run-task', 'POST', payload); }
  catch (err) { hubToast(err.message, true); }
  renderHomeGrids();
  renderConsole();
  const cCard = document.getElementById('console-card');
  if (cCard && cCard.classList.contains('show') && cCard.scrollIntoView) {
    cCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  ensurePolling();
}
async function stopTask(taskId) {
  try { hub.taskCache[taskId] = await api('/api/hub/stop-task', 'POST', { id: taskId }); }
  catch (err) { hubToast(err.message, true); }
  renderHomeGrids();
  renderConsole();
  ensurePolling();
}

function getVisibleHubTabs() {
  const tabs = ['tools'];
  if (!hub.statusLoaded || (hub.tasks && hub.tasks.length > 0)) tabs.push('tasks');
  tabs.push('guides');
  return tabs;
}

let _hubHealthLoaded = false;
async function loadHubReposHealth(force) {
  const tbody = document.getElementById('hub-health-tbody');
  if (!tbody) return;
  if (_hubHealthLoaded && !force) return;
  tbody.innerHTML = '<tr><td colspan="6" style="padding:12px;color:var(--muted);text-align:center;">掃描追蹤專案中…</td></tr>';
  try {
    const r = await api('/api/hub/repos-health');
    const repos = Array.isArray(r.repos) ? r.repos : [];
    _hubHealthLoaded = true;
    const cnt = document.getElementById('tab-count-health');
    if (cnt) cnt.textContent = String(repos.length);
    if (!repos.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="padding:12px;color:var(--muted);text-align:center;">尚無追蹤專案。</td></tr>';
      return;
    }
    tbody.innerHTML = repos.map(rp => {
      const dirtyPill = !rp.exists ? '<span class="pill err">目錄不存在</span>'
        : (!rp.in_git ? '<span class="pill">非 Git</span>'
          : (rp.dirty_count ? `<span class="pill warn">${rp.dirty_count} 筆未提交</span>` : '<span class="pill ok">乾淨</span>'));
      const syncTxt = !rp.in_git ? '-' : (rp.ahead || rp.behind ? `↑${rp.ahead} / ↓${rp.behind}` : '已同步');
      const verTxt = (rp.tool_version || rp.latest_log_version)
        ? (rp.version_synced
            ? `<span class="pill ok">${esc(rp.tool_version || rp.latest_log_version)}</span>`
            : `<span class="pill warn">${esc(rp.tool_version || '-')} ≠ ${esc(rp.latest_log_version || '-')}</span>`)
        : '<span style="color:var(--muted);">-</span>';
      return `<tr style="border-top:1px solid var(--border);">
        <td style="padding:7px 10px;"><b>${esc(rp.name)}</b><div style="font-size:10.5px;color:var(--muted);font-family:var(--font-mono);">${esc(rp.path)}</div></td>
        <td style="padding:7px 10px;font-family:var(--font-mono);">${esc(rp.branch)}</td>
        <td style="padding:7px 10px;">${dirtyPill}</td>
        <td style="padding:7px 10px;font-family:var(--font-mono);">${esc(syncTxt)}</td>
        <td style="padding:7px 10px;">${verTxt}</td>
        <td style="padding:7px 10px;text-align:right;white-space:nowrap;">
          <button type="button" class="btn hub-health-ci-btn" data-path="${esc(rp.path)}" data-name="${esc(rp.name)}" style="padding:3px 8px;font-size:11px;">查 CI</button>
          <button type="button" class="btn primary hub-health-use-btn" data-path="${esc(rp.path)}" style="padding:3px 8px;font-size:11px;">切換</button>
        </td>
      </tr>`;
    }).join('');
    tbody.querySelectorAll('.hub-health-use-btn').forEach(b => {
      b.onclick = () => {
        const p = b.dataset.path || '';
        const sel = document.getElementById('hub-global-repo-sel');
        if (sel && p) {
          if (!Array.from(sel.options).some(o => o.value === p)) {
            const opt = document.createElement('option'); opt.value = p; opt.textContent = p; sel.appendChild(opt);
          }
          sel.value = p;
          sel.dispatchEvent(new Event('change'));
        } else if (window.azuSetActiveRepo) {
          window.azuSetActiveRepo(p);
        }
        if (window.azuToast) window.azuToast('已切換作用中專案：' + p);
      };
    });
    tbody.querySelectorAll('.hub-health-ci-btn').forEach(b => {
      b.onclick = () => loadHubGhRuns(b.dataset.path || '', b.dataset.name || '');
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" style="padding:12px;color:var(--err);">${esc(err.message || '讀取失敗')}</td></tr>`;
  }
}

async function loadHubGhRuns(targetPath, labelName) {
  const listEl = document.getElementById('hub-ci-runs-list');
  const logEl = document.getElementById('hub-ci-log-pre');
  const lblEl = document.getElementById('hub-ci-repo-label');
  if (!listEl) return;
  const activeSel = document.getElementById('hub-global-repo-sel');
  const tgt = targetPath || (activeSel && activeSel.value) || '';
  if (lblEl) lblEl.textContent = labelName ? `（${labelName}）` : (tgt ? `（${tgt.split(/[\\/]/).pop()}）` : '');
  if (logEl) { logEl.style.display = 'none'; logEl.textContent = ''; }
  listEl.textContent = '查詢 GitHub Actions 中…';
  try {
    const qs = tgt ? ('?limit=5&target_dir=' + encodeURIComponent(tgt)) : '?limit=5';
    const r = await api('/api/hub/gh-runs' + qs);
    if (!r.gh_available) { listEl.textContent = r.error || '本機未安裝 gh CLI。'; return; }
    const runs = Array.isArray(r.runs) ? r.runs : [];
    if (!runs.length) { listEl.textContent = r.error || '查無近期執行紀錄。'; return; }
    listEl.innerHTML = runs.map(run => {
      const stCls = run.conclusion === 'success' ? 'ok' : (run.status !== 'completed' ? 'warn' : 'err');
      const stTxt = run.conclusion || run.status || '-';
      const isFail = run.conclusion && run.conclusion !== 'success' && run.conclusion !== 'skipped';
      return `<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid var(--border);flex-wrap:wrap;">
        <span class="pill ${stCls}" style="font-size:10.5px;">${esc(stTxt)}</span>
        <span style="flex:1;min-width:160px;"><b>${esc(run.workflowName || 'Workflow')}</b> — ${esc(run.displayTitle || '')}</span>
        <span style="font-size:11px;color:var(--muted);font-family:var(--font-mono);">${esc(run.headBranch || '')}</span>
        ${isFail ? `<button type="button" class="btn hub-ci-fail-log" data-run-id="${esc(String(run.databaseId || ''))}" data-tgt="${esc(tgt)}" style="padding:2px 8px;font-size:11px;">失敗 Log</button>` : ''}
        ${isFail ? `<button type="button" class="btn hub-ci-rerun" data-run-id="${esc(String(run.databaseId || ''))}" data-tgt="${esc(tgt)}" style="padding:2px 8px;font-size:11px;">重跑失敗</button>` : ''}
        ${run.url ? `<a class="btn" href="${esc(run.url)}" target="_blank" rel="noopener" style="padding:2px 8px;font-size:11px;text-decoration:none;">開啟</a>` : ''}
      </div>`;
    }).join('');
    listEl.querySelectorAll('.hub-ci-fail-log').forEach(btn => {
      btn.onclick = async () => {
        if (!logEl) return;
        logEl.style.display = 'block';
        logEl.textContent = '載入失敗步驟 Log 中…';
        try {
          const lqs = '?run_id=' + encodeURIComponent(btn.dataset.runId || '') + (btn.dataset.tgt ? '&target_dir=' + encodeURIComponent(btn.dataset.tgt) : '');
          const lr = await api('/api/hub/gh-run-log' + lqs);
          logEl.textContent = lr.log || lr.error || '(無輸出)';
        } catch (err) { logEl.textContent = err.message || '讀取失敗'; }
      };
    });
    listEl.querySelectorAll('.hub-ci-rerun').forEach(btn => {
      btn.onclick = async () => {
        btn.disabled = true;
        try {
          await api('/api/hub/gh-rerun', 'POST', { run_id: btn.dataset.runId || '', target_dir: btn.dataset.tgt || '', failed_only: true });
          if (window.azuToast) window.azuToast('已觸發重跑失敗工作');
          setTimeout(() => loadHubGhRuns(btn.dataset.tgt || '', labelName || ''), 1200);
        } catch (err) {
          if (window.azuToast) window.azuToast(err.message || '重跑失敗', true);
        } finally { btn.disabled = false; }
      };
    });
  } catch (err) {
    listEl.textContent = err.message || '查詢失敗';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const b1 = document.getElementById('btn-refresh-health');
  if (b1) b1.onclick = () => loadHubReposHealth(true);
  const b2 = document.getElementById('btn-refresh-hub-ci');
  if (b2) b2.onclick = () => loadHubGhRuns('', '');
});

function switchHubTab(tabId, { toggle = false } = {}) {
  const valid = ['tools', 'tasks', 'guides'];
  const visible = getVisibleHubTabs();
  let next = valid.includes(tabId) ? tabId : 'tools';
  if (hub.statusLoaded && !visible.includes(next)) next = 'tools';
  if (toggle && hub.activeHubTab === next) next = '';
  hub.activeHubTab = next;
  try { sessionStorage.setItem('azu_wf_hub_tab', next); } catch {}
  const tabStop = next || 'tools';
  document.querySelectorAll('#hub-tabs [data-hub-tab]').forEach((btn) => {
    const on = btn.dataset.hubTab === next;
    btn.classList.toggle('active', on);
    btn.setAttribute('aria-selected', on ? 'true' : 'false');
    btn.tabIndex = btn.dataset.hubTab === tabStop ? 0 : -1;
  });
  valid.forEach((id) => {
    const p = document.getElementById('tab-panel-' + id);
    if (p) p.classList.toggle('active', id === next);
  });
}

function updateHubTabBadges() {
  document.getElementById('tab-count-tools').textContent = String(hub.tools.length);
  document.getElementById('tab-count-tasks').textContent = String(hub.tasks.length);
  document.getElementById('tab-count-guides').textContent = String(hub.guides.length);
  const hasTasks = !hub.statusLoaded || hub.tasks.length > 0;
  const tasksBtn = document.querySelector('#hub-tabs [data-hub-tab="tasks"]');
  const tasksPanel = document.getElementById('tab-panel-tasks');
  if (tasksBtn) tasksBtn.style.display = hasTasks ? '' : 'none';
  if (tasksPanel) tasksPanel.style.display = hasTasks ? '' : 'none';
  if (!hasTasks && hub.activeHubTab === 'tasks') switchHubTab('tools');
  const dot = document.getElementById('tab-dot-tasks');
  const anyRun = hasTasks && Object.values(hub.taskCache).some(t => t && t.status === 'running');
  dot.style.display = anyRun ? 'inline-block' : 'none';
  dot.className = anyRun ? 'dot run' : 'dot';
}

async function openGuideModal(file) {
  const overlay = document.getElementById('guide-modal-overlay');
  const select = document.getElementById('guide-select');
  const pill = document.getElementById('guide-file-pill');
  const toc = document.getElementById('guide-toc-list');
  const content = document.getElementById('guide-content');
  const isGlobalHub = file === '__hub_global__';
  const guideOpts = isGlobalHub
    ? [{ file: '__hub_global__', title: window.azuTranslateText ? window.azuTranslateText('工具中心使用指南') : '工具中心使用指南' }, ...(hub.guides || []).filter(g => g.file !== 'tools/GUIDE.md')]
    : (hub.guides || []);
  select.innerHTML = guideOpts.map(g => `<option value="${esc(g.file)}"${g.file === file ? ' selected' : ''}>${esc(g.title)}</option>`).join('');
  hub.activeGuideFile = file;
  pill.textContent = isGlobalHub ? 'tools/GUIDE.md' : file;
  content.innerHTML = '<p style="color:var(--muted);">載入指南中…</p>';
  toc.innerHTML = '';
  if (window.azuApplyI18n) window.azuApplyI18n(overlay);
  overlay.classList.add('show');
  try {
    const curLang = window.azuGetLang ? window.azuGetLang() : 'en';
    const data = file === '__hub_global__'
      ? await api(`/api/guide?tool=hub&lang=${encodeURIComponent(curLang)}`)
      : await api(`/api/hub/guide?file=${encodeURIComponent(file)}&lang=${encodeURIComponent(curLang)}`);
    const rendered = window.azuRenderMarkdown(data.content || '', { headingPrefix: 'gh-', enableGuideLinks: true });
    content.innerHTML = rendered.html;
    content.scrollTop = 0;
    content.querySelectorAll('a[data-guide-link]').forEach(a => {
      a.addEventListener('click', (ev) => {
        ev.preventDefault();
        const rawTarget = (a.getAttribute('data-guide-link') || '').split('#')[0];
        const hit = (hub.guides || []).find(g => g.file === rawTarget || g.file.endsWith('/' + rawTarget));
        if (hit) openGuideModal(hit.file);
      });
    });
    window.azuMountGuideToc(toc, content, rendered.headings);
  } catch (err) {
    content.innerHTML = `<p style="color:var(--err);">讀取失敗：${esc(err.message)}</p>`;
  }
}

function closeGuideModal() {
  hub.activeGuideFile = '';
  document.getElementById('guide-modal-overlay').classList.remove('show');
}

function openVersionModal() {
  const overlay = document.getElementById('ver-modal-overlay');
  const body = document.getElementById('ver-modal-body');
  const sitePill = document.getElementById('ver-modal-site-pill');
  const v = hub.versions || { base_version: '-', targets: {} };
  sitePill.textContent = `基準 ${v.base_version || '-'}`;
  const isBorrowedTool = (t, vi) => Boolean((t && t.is_shared) || (vi && vi.version_source === 'azu-workflows'));
  const renderSec = (title, rows, badgeText = '') => {
    if (!rows.length) return '';
    const badge = badgeText
      ? `<span class="guide-file-pill" style="margin-left:6px;font-size:10.5px;vertical-align:middle;">${esc(badgeText)}</span>`
      : '';
    return `
    <h4 style="margin:0 0 8px;font-size:13px;color:var(--accent);display:flex;align-items:center;gap:6px;">
      <span>${esc(title)}</span>
      <span style="font-size:11.5px;color:var(--muted);font-weight:500;">(${rows.length})</span>${badge}
    </h4>
    <table class="ver-table"><thead><tr><th>項目</th><th>版本</th><th>狀態</th></tr></thead><tbody>
      ${rows.map(r => `<tr><td>${esc(r.name)}</td><td>${renderVerPill(r.vi)}</td><td style="color:var(--muted);">${esc((r.vi && r.vi.status) || '-')}</td></tr>`).join('')}
    </tbody></table>`;
  };
  const localToolRows = [{ name: hub.brand, vi: v.targets.hub }];
  const borrowedToolRows = [];
  hub.tools.forEach(t => {
    const vi = v.targets['tool:' + t.id];
    if (isBorrowedTool(t, vi)) borrowedToolRows.push({ name: t.name, vi });
    else localToolRows.push({ name: t.name, vi });
  });
  const toolsHtml = borrowedToolRows.length
    ? renderSec('本專案工具', localToolRows) + renderSec('AzuWorkflows 共用工具', borrowedToolRows, 'AzuWorkflows')
    : renderSec('網頁互動工具', localToolRows);
  body.innerHTML =
    '<div id="ver-update-banner" style="display:none;margin-bottom:14px;padding:10px 12px;border-radius:8px;border:1px solid var(--border);background:var(--panel-2);font-size:12.5px;line-height:1.55;"></div>' +
    toolsHtml +
    renderSec('開發與協議指南', hub.guides.map(g => ({ name: `${g.title} (${g.file})`, vi: v.targets['guide:' + g.file] })));
  renderUpdateBanner();
  if (window.azuHydrateSvgs) window.azuHydrateSvgs(overlay);
  if (window.azuApplyI18n) window.azuApplyI18n(overlay);
  overlay.classList.add('show');
}

function renderUpdateBanner() {
  const el = document.getElementById('ver-update-banner');
  if (!el) return;
  const info = hub.updateInfo;
  if (!info) { el.style.display = 'none'; el.innerHTML = ''; return; }
  el.style.display = 'block';
  const safeHref = (u) => (typeof u === 'string' && u.startsWith('https://')) ? u : '';
  const relHref = safeHref(info.html_url || info.releases_url);
  const relLink = relHref
    ? `<a href="${esc(relHref)}" target="_blank" rel="noopener noreferrer" class="btn" style="padding:3px 9px;font-size:11.5px;text-decoration:none;"><span class="ico-svg" data-svg="externalLink"></span><span>前往 GitHub Release</span></a>`
    : '';
  if (info.loading) {
    el.style.borderColor = 'var(--border)';
    el.style.background = 'var(--panel-2)';
    el.innerHTML = `<span style="color:var(--muted);">正在向 GitHub Releases 檢查最新版本…</span>`;
  } else if (!info.ok) {
    el.style.borderColor = 'var(--warn-border, rgba(245,158,11,0.45))';
    el.style.background = 'var(--warn-soft, rgba(245,158,11,0.08))';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <span style="color:var(--warn);">檢查更新失敗：${esc(info.error || '無法連線至 GitHub')}</span>
      ${relLink}
    </div>`;
  } else if (info.status === 'update_available') {
    const zipAsset = (info.assets || []).find(a => /local-tools.*\.zip$/i.test(a.name || ''));
    const dlHref = zipAsset ? safeHref(zipAsset.download_url) : '';
    const dlLink = dlHref
      ? `<a href="${esc(dlHref)}" target="_blank" rel="noopener noreferrer" class="btn primary" style="padding:3px 9px;font-size:11.5px;text-decoration:none;"><span class="ico-svg" data-svg="download"></span><span>下載 ${esc(zipAsset.name)}</span></a>`
      : '';
    const pub = info.published_at ? ` · ${esc(info.published_at.slice(0, 10))}` : '';
    el.style.borderColor = 'var(--accent)';
    el.style.background = 'color-mix(in srgb, var(--accent) 12%, var(--panel-2))';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <div><strong>發現新版本 ${esc(info.latest_tag)}</strong><span style="color:var(--muted);">（目前 ${esc(info.current_version)}${pub}）</span></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">${dlLink}${relLink}</div>
    </div>`;
  } else if (info.status === 'no_release') {
    el.style.borderColor = 'var(--border)';
    el.style.background = 'var(--panel-2)';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <span style="color:var(--muted);">${esc(info.repo || '')} 尚未發布任何 GitHub Release（目前 ${esc(info.current_version)}）。</span>
      ${relLink}
    </div>`;
  } else {
    const msgMap = {
      up_to_date: `目前已是最新版本 ${esc(info.current_version)}`,
      dev: `目前為開發版本 ${esc(info.current_version)}（最新正式版 ${esc(info.latest_tag)}）`,
      ahead: `目前版本 ${esc(info.current_version)} 高於最新正式版 ${esc(info.latest_tag)}`,
    };
    const msg = msgMap[info.status] || `目前 ${esc(info.current_version)} ／ 最新 ${esc(info.latest_tag || '-')}`;
    el.style.borderColor = 'var(--ok-border, rgba(34,197,94,0.4))';
    el.style.background = 'var(--ok-soft, rgba(34,197,94,0.08))';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <span style="color:var(--ok);">${msg}</span>
      ${relLink}
    </div>`;
  }
  if (window.azuHydrateSvgs) window.azuHydrateSvgs(el);
  if (window.azuApplyI18n) window.azuApplyI18n(el);
}

async function checkHubUpdates({ openModal = false, force = false } = {}) {
  if (openModal) openVersionModal();
  const btn = document.getElementById('ver-modal-check-update');
  if (btn) btn.disabled = true;
  hub.updateInfo = { loading: true };
  renderUpdateBanner();
  try {
    const res = await api('/api/hub/check-update' + (force ? '?force=1' : ''));
    hub.updateInfo = res;
    renderUpdateBanner();
    const pill = document.getElementById('hub-ver-pill');
    if (res.ok && res.status === 'update_available') {
      if (pill && !pill.dataset.origLabel) pill.dataset.origLabel = pill.textContent;
      if (pill) {
        pill.textContent = `${pill.dataset.origLabel || pill.textContent} · 有新版 ${res.latest_tag}`;
        pill.title = `發現新版本 ${res.latest_tag}（點擊查看）`;
      }
      hubToast(`發現新版本 ${res.latest_tag}（目前 ${res.current_version}）`);
    } else if (res.ok && res.status === 'no_release') {
      hubToast('尚未發布任何 GitHub Release');
    } else if (res.ok) {
      hubToast(`已是最新版本（${res.latest_tag || res.current_version}）`);
    } else {
      hubToast(`檢查更新失敗：${res.error || '無法連線'}`, true);
    }
  } catch (err) {
    hub.updateInfo = { ok: false, error: err.message || '無法連線', releases_url: 'https://github.com/AZUSTOCK/azu-workflows/releases' };
    renderUpdateBanner();
    hubToast(`檢查更新失敗：${err.message}`, true);
  } finally {
    if (btn) btn.disabled = false;
  }
}

function closeVersionModal() {
  document.getElementById('ver-modal-overlay').classList.remove('show');
}

async function initHub() {
  try {
    const legacyTheme = localStorage.getItem('azu_wf_theme');
    const savedTheme = localStorage.getItem('azu-theme') || localStorage.getItem('azu-tool-theme') || legacyTheme;
    if (savedTheme === 'light' || savedTheme === 'dark') applyTheme(savedTheme);
    if (legacyTheme) localStorage.removeItem('azu_wf_theme');
  } catch {}
  try {
    const savedTab = sessionStorage.getItem('azu_wf_hub_tab');
    if (savedTab !== null) switchHubTab(savedTab);
  } catch {}

  const st = await api('/api/hub/status');
  hub.brand = st.brand || hub.brand;
  hub.toolLayout = st.tool_layout || { tool_order: [], hidden_tools: [], category_order: [], all_tools: [] };
  hub.tools = normalizeGroupedToolOrder(st.tools || []);
  hub.tasks = (st.tasks || []).map((tk, idx) => ({ ...tk, num: String(hub.tools.length + idx + 1) }));
  hub.guides = st.guides || [];
  if (st.i18n && typeof st.i18n === 'object' && window.AZU_I18N_PACKS) {
    if (st.i18n.en && typeof st.i18n.en === 'object') {
      window.AZU_I18N_PACKS.zh_to_en = Object.assign({}, window.AZU_I18N_PACKS.zh_to_en || {}, st.i18n.en);
    }
    if (st.i18n.zh && typeof st.i18n.zh === 'object') {
      window.AZU_I18N_PACKS.en_to_zh = Object.assign({}, window.AZU_I18N_PACKS.en_to_zh || {}, st.i18n.zh);
    }
    if (st.i18n.ja && typeof st.i18n.ja === 'object') {
      window.AZU_I18N_PACKS.shared_ui_ja = Object.assign({}, window.AZU_I18N_PACKS.shared_ui_ja || {}, st.i18n.ja);
    }
    if (typeof renderHubLangMenu === 'function') renderHubLangMenu();
  }
  hub.statusLoaded = true;
  setupProjectHubMenu(Boolean(st.is_project_hub), st.has_scaffolder !== false || st.has_shared_lib === true);
  if (typeof window.loadHubRepoSwitcher === 'function') window.loadHubRepoSwitcher(Boolean(st.is_project_hub));
  hub.title = st.title || 'AzuWorkflows 本機工具中心';
  document.getElementById('home-brand-btn').textContent = hub.brand;
  document.getElementById('hub-title-text').textContent = hub.title;
  syncHubDocumentTitle();
  document.getElementById('hub-subtitle-text').textContent = st.subtitle || '';
  hub.repoUrl = String(st.repo_url || '').trim();
  hub.wfRepoUrl = String(st.wf_repo_url || '').trim();
  const _repoMenuBtn = document.getElementById('hub-open-repo-btn');
  const _repoNameEl = document.getElementById('hub-repo-name');
  if (_repoMenuBtn) {
    const _hasRepo = /^https?:\/\//i.test(hub.repoUrl);
    _repoMenuBtn.style.display = _hasRepo ? '' : 'none';
    _repoMenuBtn.title = hub.repoUrl || '';
    if (_repoNameEl) {
      const _seg = _hasRepo ? hub.repoUrl.replace(/\/+$/, '').split('/').pop() : '';
      _repoNameEl.textContent = _seg ? `(${_seg})` : '';
    }
  }
  const _wfRepoBtn = document.getElementById('hub-open-wf-repo-btn');
  if (_wfRepoBtn) {
    const _showWfRepo = Boolean(st.is_project_hub) && /^https?:\/\//i.test(hub.wfRepoUrl) && hub.wfRepoUrl !== hub.repoUrl;
    _wfRepoBtn.style.display = _showWfRepo ? '' : 'none';
    _wfRepoBtn.title = hub.wfRepoUrl || '';
  }
  for (const t of hub.tasks) hub.taskCache[t.id] = { ...(hub.taskCache[t.id] || {}), ...t };

  renderQuickBar();
  renderHomeGrids();
  updateHubTabBadges();

  // Load versions asynchronously so initial paint is instant
  api('/api/hub/versions').then((v) => {
    hub.versions = v;
    const pill = document.getElementById('hub-ver-pill');
    const hv = v && v.targets && v.targets.hub;
    if (pill && hv) {
      pill.dataset.origLabel = `Hub ${hv.version} · ${v.base_version}`;
      pill.textContent = pill.dataset.origLabel;
    }
    renderHomeGrids();
  }).catch(() => {});

  if (!hub._titleLangBound) {
    hub._titleLangBound = true;
    window.addEventListener('azu:langchange', () => { syncHubDocumentTitle(); renderQuickBar(); });
  }

  // Deep-link support: ?tool=version-log&root=...
  const qs = new URLSearchParams(window.location.search);
  const initTool = qs.get('tool');
  const initRoot = qs.get('root');
  if (initTool) {
    openTool(initTool, initRoot ? ('root=' + encodeURIComponent(initRoot)) : '');
  }
}

try { const _sc = JSON.parse(localStorage.getItem('azu_hub_collapsed_cats') || '{}'); if (_sc && typeof _sc === 'object' && !Array.isArray(_sc)) hub.collapsedCats = _sc; } catch {}
(function bindQuickBarScroll() {
  const bar = document.getElementById('quick-switch-bar');
  const prev = document.getElementById('qs-prev');
  const next = document.getElementById('qs-next');
  if (!bar) return;
  bar.addEventListener('wheel', (e) => {
    if (bar.scrollWidth <= bar.clientWidth + 4) return;
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      e.preventDefault();
      bar.scrollLeft += e.deltaY;
      syncQuickBarArrows();
    }
  }, { passive: false });
  bar.addEventListener('scroll', syncQuickBarArrows);
  window.addEventListener('resize', syncQuickBarArrows);
  if (prev) prev.onclick = () => { bar.scrollBy({ left: -220, behavior: 'smooth' }); };
  if (next) next.onclick = () => { bar.scrollBy({ left: 220, behavior: 'smooth' }); };
})();
document.getElementById('home-brand-btn').onclick = showHome;
document.getElementById('back-menu-btn').onclick = showHome;
document.getElementById('reload-tool-btn').onclick = reloadActiveTool;
document.getElementById('open-newtab-btn').onclick = () => {
  const rec = hub.openedFrames[hub.activeToolId];
  if (rec) window.open(rec.url, '_blank');
};
document.getElementById('close-tool-btn').onclick = () => { if (hub.activeToolId) closeTool(hub.activeToolId); };
document.getElementById('shutdown-hub-btn').onclick = async () => {
  try { await api('/api/shutdown', 'POST', {}); } catch {}
  document.body.innerHTML = '<div style="padding:36px;color:var(--text);font-family:system-ui,sans-serif;">已安全關閉本機工具伺服器，可關閉此分頁。</div>';
};
document.getElementById('hub-theme-btn').onclick = () => applyTheme(getTheme() === 'dark' ? 'light' : 'dark');
document.getElementById('hub-tabs').onclick = (e) => {
  const b = e.target.closest('[data-hub-tab]');
  if (b) switchHubTab(b.dataset.hubTab, { toggle: true });
};
document.getElementById('hub-ver-pill').onclick = openVersionModal;
document.getElementById('ver-modal-close').onclick = closeVersionModal;
const _verChkBtn = document.getElementById('ver-modal-check-update');
if (_verChkBtn) _verChkBtn.onclick = () => checkHubUpdates({ openModal: false, force: true });
const _navChkUpdBtn = document.getElementById('hub-check-update-btn');
if (_navChkUpdBtn) _navChkUpdBtn.onclick = () => checkHubUpdates({ openModal: true, force: false });

let _depPollTimer = null;
