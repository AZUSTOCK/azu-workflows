const hub = window.hub = {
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
function hubTr(s) { return typeof window.azuTranslateText === 'function' ? window.azuTranslateText(s) : s; }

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
  const cls = vi.status === 'released' ? '' : (vi.status === 'pending_release' ? 'pending' : (vi.status === 'local' ? 'local' : 'dev'));
  return `<span class="ver-pill ${cls}" title="${esc(azuT('hub.core.ver_status_tip', { status: vi.status || '-' }, '狀態：{status}'))}">${esc(vi.version)}</span>`;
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
  let _leaveTimer = null;
  const _LEAVE_DIST_PX = 48;
  const _LEAVE_DELAY_MS = 350;

  const _cancelLeaveTimer = () => {
    if (_leaveTimer) { clearTimeout(_leaveTimer); _leaveTimer = null; }
  };
  const _scheduleLeaveClose = () => {
    if (_leaveTimer || !_navMenuWrap.classList.contains('open')) return;
    _leaveTimer = setTimeout(() => {
      _leaveTimer = null;
      if (_navMenuWrap.classList.contains('open')) closeNavMenu();
    }, _LEAVE_DELAY_MS);
  };
  const _distToRect = (pt, r) => {
    const dx = pt.x < r.left ? r.left - pt.x : (pt.x > r.right ? pt.x - r.right : 0);
    const dy = pt.y < r.top ? r.top - pt.y : (pt.y > r.bottom ? pt.y - r.bottom : 0);
    return Math.hypot(dx, dy);
  };
  const _isNearNavMenu = (pt) => {
    const rects = [];
    if (_navMenuBtn) rects.push(_navMenuBtn.getBoundingClientRect());
    if (_navDropdown) rects.push(_navDropdown.getBoundingClientRect());
    const panel = _getActivePanel();
    if (panel) rects.push(panel.getBoundingClientRect());
    if (rects.some((r) => r.width > 0 && _distToRect(pt, r) <= _LEAVE_DIST_PX)) return true;
    const tri = _getSafeTri();
    if (tri && _azuPointInTriangle(pt, tri.p0, tri.p1, tri.p2)) return true;
    return false;
  };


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
    const vw = document.documentElement.clientWidth || window.innerWidth;
    const vh = document.documentElement.clientHeight || window.innerHeight;
    let left = menuRect.left - subRect.width - gap;
    if (left < 10) left = Math.min(vw - subRect.width - 10, menuRect.right + gap);
    let top = btnRect.top - 6;
    if (top + subRect.height > vh - 12) {
      top = Math.max(58, vh - subRect.height - 12);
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
    _cancelLeaveTimer();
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
    if (!_navMenuWrap.classList.contains('open')) return;
    const pt = { x: e.clientX, y: e.clientY };
    if (_isNearNavMenu(pt)) _cancelLeaveTimer();
    else _scheduleLeaveClose();
    if (!_activeCat) return;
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
  document.addEventListener('mouseover', (e) => {
    if (!_navMenuWrap.classList.contains('open')) return;
    const tgt = e.target;
    if (tgt && tgt.tagName === 'IFRAME') _scheduleLeaveClose();
    else if (tgt && _navMenuWrap.contains(tgt)) _cancelLeaveTimer();
  });
  document.addEventListener('mouseleave', () => {
    if (_navMenuWrap.classList.contains('open')) _scheduleLeaveClose();
  });

  window.addEventListener('resize', _positionActiveSubmenu);
  window.addEventListener('blur', () => {
    if (_navMenuWrap.classList.contains('open')) closeNavMenu();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && _navMenuWrap.classList.contains('open')) closeNavMenu();
  });

  if (typeof window.azuRegisterPopover === 'function') {
    window.azuRegisterPopover(_navMenuWrap, closeNavMenu);
  }
  _navMenuBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const willOpen = !_navMenuWrap.classList.contains('open');
    if (willOpen && typeof window.azuCloseAllPopovers === 'function') {
      window.azuCloseAllPopovers(_navMenuWrap);
    }
    const isOpen = _navMenuWrap.classList.toggle('open');
    if (!isOpen) _resetNavSubmenus();
    else _cancelLeaveTimer();
  });
  document.addEventListener('click', (e) => {
    if (!_navMenuWrap.contains(e.target)) closeNavMenu();
  });
  _navMenuWrap.addEventListener('click', (e) => {
    const item = e.target && e.target.closest && e.target.closest('.nav-menu-item:not(.nav-cat-btn)');
    if (item) closeNavMenu();
  });
}

let _lastHomeHealthRefresh = 0;
function showHome() {
  const fromTool = Boolean(hub.activeToolId);
  hub.activeToolId = '';
  try { sessionStorage.removeItem('azu_wf_hub_active_tool'); } catch {}
  document.getElementById('hub-home').style.display = 'block';
  document.getElementById('tool-stage').classList.remove('active');
  updateNavMenuState();
  renderHubTasksRepoBar();
  renderQuickBar();
  renderHomeGrids();
  if (fromTool && _hubHealthLoaded && typeof loadHubReposHealth === 'function') {
    const now = Date.now();
    if (now - _lastHomeHealthRefresh > 3000) {
      _lastHomeHealthRefresh = now;
      loadHubReposHealth(true, { silent: true }).catch(() => {});
    }
  }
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
    const closeVerb = azuT('common.action.close', '關閉');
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
  if (typeof window.azuEnableDragScroll === 'function') {
    window.azuEnableDragScroll(bar);
  }
  syncQuickBarArrows();
  const activeTabBtn = bar.querySelector('.btn.active');
  if (activeTabBtn && typeof window.azuScrollItemIfClipped === 'function') {
    const centerActiveTab = () => {
      window.azuScrollItemIfClipped(bar, activeTabBtn, {
        smooth: true,
        padLeft: 44,
        padRight: 44,
        tolerance: 1,
        forceCenter: true,
      });
      syncQuickBarArrows();
    };
    if (typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(centerActiveTab);
    } else {
      centerActiveTab();
    }
  }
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

function resolveHubTool(toolId) {
  const raw = String(toolId || '').trim();
  if (!raw) return null;
  const exact = hub.tools.find(t => t.id === raw);
  if (exact) return exact;
  const lower = raw.toLowerCase();
  const byAlias = hub.tools.find(t => Array.isArray(t.aliases) && t.aliases.some(a => String(a || '').toLowerCase() === lower));
  if (byAlias) return byAlias;
  const norm = (v) => String(v || '').toLowerCase().replace(/^azu[_-]/, '').replace(/_/g, '-');
  const targetNorm = norm(lower);
  const byNorm = hub.tools.find(t => norm(t.id) === targetNorm);
  if (byNorm) return byNorm;
  return hub.tools.find(t => String(t.url || '').split('?')[0].replace(/^\//, '').toLowerCase() === targetNorm) || null;
}

const HUB_MAX_LIVE_FRAMES = 6;
function pruneIdleToolFrames(keepId) {
  const entries = Object.entries(hub.openedFrames || {});
  if (entries.length <= HUB_MAX_LIVE_FRAMES) return;
  const candidates = entries
    .filter(([id]) => id !== keepId && id !== hub.activeToolId && !hub.loadingTools[id])
    .sort((a, b) => (Number(a[1].lastUsedAt || 0) - Number(b[1].lastUsedAt || 0)));
  let excess = entries.length - HUB_MAX_LIVE_FRAMES;
  for (const [id] of candidates) {
    if (excess <= 0) break;
    const t = (hub.tools || []).find(x => x.id === id);
    closeTool(id);
    if (typeof hubToast === 'function') {
      hubToast(azuT('hub.core.idle_tab_freed', { name: t ? t.name : id }, '已自動釋放閒置分頁：{name}'));
    }
    excess--;
  }
}

async function openTool(toolId, extraQuery = '') {
  const tool = resolveHubTool(toolId);
  if (!tool) return;
  toolId = tool.id;
  hubWorkbenchExpand.exit();
  hub.activeToolId = toolId;
  try { sessionStorage.setItem('azu_wf_hub_active_tool', toolId); } catch {}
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
    ltext.textContent = azuT('hub.core.starting_tool', { name: tool.name }, '正在啟動 {name}');
    mask.classList.add('show');
    try {
      const started = await api('/api/hub/start-tool', 'POST', { id: toolId });
      baseUrl = started.url;
    } catch (err) {
      delete hub.loadingTools[toolId];
      mask.classList.remove('show');
      hubToast(azuT('hub.core.start_tool_failed', { name: tool.name, error: err.message }, '啟動 {name} 失敗：{error}'), true);
      showHome();
      return;
    }
  } else if (tool.mode === 'subprocess' && hub.openedFrames[toolId]) {
    baseUrl = hub.openedFrames[toolId].baseUrl || hub.openedFrames[toolId].url;
  }

  const targetUrl = extraQuery ? (baseUrl + (baseUrl.includes('?') ? '&' : '?') + extraQuery) : baseUrl;
  const existing = hub.openedFrames[toolId];
  if (existing && (!extraQuery || existing.url === targetUrl)) {
    existing.lastUsedAt = Date.now();
    existing.iframe.classList.add('active');
    if (existing.loaded) {
      mask.classList.remove('show');
      if (existing.iframe.contentWindow) {
        try { existing.iframe.contentWindow.postMessage({ type: 'azu-tool-activated', toolId, query: extraQuery || '' }, '*'); } catch {}
      }
    } else {
      ltext.textContent = azuT('hub.core.loading_tool', { name: tool.name }, '正在載入 {name}');
      mask.classList.add('show');
    }
    renderQuickBar();
    return;
  }

  if (existing) existing.iframe.remove();
  const frame = document.createElement('iframe');
  frame.className = 'tool-frame active';
  frame.dataset.toolFrame = toolId;
  const rec = { iframe: frame, url: targetUrl, baseUrl, loaded: false, innerLoading: false, mode: tool.mode || 'route', lastUsedAt: Date.now() };
  hub.openedFrames[toolId] = rec;
  hub.loadingTools[toolId] = true;

  ltext.textContent = azuT('hub.core.loading_tool', { name: tool.name }, '正在載入 {name}');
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
    if (rec.pendingHandoff) {
      const ph = rec.pendingHandoff;
      delete rec.pendingHandoff;
      try { frame.contentWindow.postMessage({ type: 'azu-release-handoff', payload: ph }, '*'); } catch {}
    }
  };
  frame.src = targetUrl;
  container.appendChild(frame);
  pruneIdleToolFrames(toolId);
  renderQuickBar();
}

async function handoffToTool(toolId, payload) {
  const resolved = resolveHubTool(toolId || 'git-workbench');
  const tid = resolved ? resolved.id : (toolId || 'git-workbench');
  await openTool(tid);
  const rec = hub.openedFrames[tid];
  if (!rec || !rec.iframe) return;
  if (rec.loaded && rec.iframe.contentWindow) {
    try { rec.iframe.contentWindow.postMessage({ type: 'azu-release-handoff', payload: payload || {} }, '*'); } catch {}
  } else {
    rec.pendingHandoff = payload || {};
  }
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
  document.getElementById('loading-text').textContent = azuT('hub.core.reloading_tool', { name: tool ? tool.name : id }, '正在重新載入 {name}');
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
  const rect = m.getBoundingClientRect();
  const pt = typeof window.azuClampViewportPos === 'function'
    ? window.azuClampViewportPos(x, y, rect.width, rect.height, 8)
    : { x: Math.max(8, Math.min(x, window.innerWidth - rect.width - 8)), y: Math.max(8, Math.min(y, window.innerHeight - rect.height - 8)) };
  m.style.left = pt.x + 'px';
  m.style.top = pt.y + 'px';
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
  if (st.status === 'running') return `<span class="dot run"></span>${esc(azuT('hub.core.st_running_s', { sec: fmtElapsed(st.elapsed) }, '執行中 · {sec}s'))}`;
  if (st.status === 'ok') return `<span class="dot on"></span>${esc(azuT('hub.core.st_ok_s', { sec: fmtElapsed(st.elapsed) }, '成功 · {sec}s'))}`;
  if (st.status === 'failed') return `<span class="dot err"></span>${esc(azuT('hub.core.st_failed_s', { code: st.returncode, sec: fmtElapsed(st.elapsed) }, '失敗 ({code}) · {sec}s'))}`;
  if (st.status === 'stopped') return `<span class="dot"></span>${esc(azuT('hub.core.st_stopped_s', { sec: fmtElapsed(st.elapsed) }, '已停止 · {sec}s'))}`;
  return `<span class="dot"></span>${esc(azuT('hub.core.st_not_run', '尚未執行'))}`;
}

const _TOOL_CAT_DEFS = [
  { key: 'project', get label() { return azuT('hub.core.cat_project', '專案工具'); }},
  { key: 'release', get label() { return azuT('hub.core.cat_release', '流程與發版'); }},
  { key: 'guard', get label() { return azuT('hub.core.cat_guard', '檢查與防護'); }},
  { key: 'media', get label() { return azuT('hub.core.cat_media', '媒體處理'); }},
  { key: 'dev', get label() { return azuT('hub.core.cat_dev', '維護工具'); }},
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
const HUB_CORE_TOOL_IDS = ['wizard', 'git-workbench', 'version-log', 'embed-studio', 'repo-guard', 'repo-docs-studio'];
function getHubCoreTools() {
  const seen = new Set();
  const out = [];
  for (const id of HUB_CORE_TOOL_IDS) {
    const t = resolveHubTool(id);
    if (t && !seen.has(t.id)) {
      seen.add(t.id);
      out.push(t);
    }
  }
  return out;
}
function getVisibleToolList() {
  const grouped = groupToolsByCategory(hub.tools);
  const nonEmpty = getOrderedCatDefs().filter(d => (grouped.get(d.key) || []).length > 0);
  if (hub.activeToolCat === 'core') return getHubCoreTools();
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
        <span class="dot ${dotCls}"></span>${esc(isLoading ? azuT('common.status.loading', '載入中…') : (isOpen ? azuT('hub.core.tool_opened_cached', '已開啟（免重載）') : azuT('hub.core.tool_not_opened', '尚未開啟')))} 
      </span>
      <span style="font-size:12px;color:var(--accent);font-weight:600;">${esc(isOpen ? azuT('hub.core.tool_switch_arrow', '切換 →') : azuT('hub.core.tool_open_arrow', '開啟 →'))}</span>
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
  const coreTools = getHubCoreTools();
  if (hub.activeToolCat !== 'all' && hub.activeToolCat !== 'core' && !nonEmpty.some(d => d.key === hub.activeToolCat)) {
    hub.activeToolCat = 'all';
  }
  if (catBar) {
    if (nonEmpty.length > 1) {
      catBar.classList.add('show');
      const hasCoreChip = coreTools.length > 0 && coreTools.length < hub.tools.length;
      const allChipKeys = hasCoreChip ? ['all', 'core', ...nonEmpty.map(d => d.key)] : ['all', ...nonEmpty.map(d => d.key)];
      const curCatFocusKey = allChipKeys.includes(hub.catFocusKey) ? hub.catFocusKey : hub.activeToolCat;
      hub.catFocusKey = curCatFocusKey;
      const coreChipHtml = hasCoreChip
        ? `<button type="button" role="tab" aria-selected="${hub.activeToolCat === 'core'}" tabindex="${curCatFocusKey === 'core' ? '0' : '-1'}" class="cat-chip${hub.activeToolCat === 'core' ? ' active' : ''}" data-cat="core"><span>${esc(azuT('hub.core.cat_core', '精選常用'))}</span><span class="cat-chip-cnt">${coreTools.length}</span></button>`
        : '';
      catBar.innerHTML =
        `<button type="button" role="tab" aria-selected="${hub.activeToolCat === 'all'}" tabindex="${curCatFocusKey === 'all' ? '0' : '-1'}" class="cat-chip${hub.activeToolCat === 'all' ? ' active' : ''}" data-cat="all"><span>${esc(azuT('common.shared.all', '全部'))}</span><span class="cat-chip-cnt">${hub.tools.length}</span></button>` +
        coreChipHtml +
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
    const list = hub.activeToolCat === 'core' ? coreTools : (hub.activeToolCat === 'all' ? hub.tools : (grouped.get(hub.activeToolCat) || []));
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
    const optHtml = renderTaskOptionSelectHtml(task);
    card.innerHTML = `
      <div>
        <div class="card-top">
          <span class="num-pill">${esc(task.num)}</span>
          <span class="tag">${esc(azuT('hub.core.task_tag', '指令'))}</span>
        </div>
        <h3>${esc(task.name)}</h3>
        <p>${esc(task.desc)}</p>
      </div>
      <div class="card-foot-wrap">
        ${optHtml ? `<div class="card-task-mode-row"><span class="card-task-mode-lbl">${esc(azuT('hub.core.task_mode_lbl', '模式'))}</span>${optHtml}</div>` : ''}
        <div class="card-foot">
          <span data-task-badge="${esc(task.id)}" style="font-size:11.5px;color:var(--muted);display:inline-flex;align-items:center;gap:5px;">${taskBadgeHtml(task)}</span>
          <span class="card-foot-acts">
            <button type="button" class="btn ${st.status === 'running' ? 'danger' : 'run-btn'}" data-action="${st.status === 'running' ? 'stop' : 'run'}">${esc(st.status === 'running' ? azuT('common.shared.stop', '停止') : azuT('common.shared.run', '執行'))}</button>
          </span>
        </div>
      </div>`;
    card.onclick = () => selectTask(task.id, { toggle: true });
    card.querySelector('button[data-action]').onclick = (e) => {
      e.stopPropagation();
      const curSt = hub.taskCache[task.id] || task;
      if (curSt.status === 'running') stopTask(task.id);
      else runTask(task.id);
    };
    const optWrap = card.querySelector('[data-task-opt-wrap]');
    if (optWrap) {
      optWrap.addEventListener('click', (e) => e.stopPropagation());
      const optBtn = optWrap.querySelector('[data-task-opt-btn]');
      if (typeof window.azuBindDropdownMenu === 'function' && optBtn) {
        window.azuBindDropdownMenu(optWrap, optBtn, { align: 'right', fixed: true });
      }
      optWrap.querySelectorAll('[data-task-opt-val]').forEach(item => {
        item.addEventListener('click', () => {
          setTaskOptionValue(task, item.dataset.taskOptVal);
        });
      });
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
        <span style="font-size:11.5px;color:var(--muted);">${esc(azuT('hub.core.md_guide_lbl', 'Markdown 指南'))}</span>
        <button class="btn primary" style="padding:4px 10px;font-size:11.5px;">${esc(azuT('hub.core.btn_read', '閱讀'))}</button>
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
  if (!hub.selectedTaskId) { hubWorkbenchExpand.exit(card); card.classList.remove('show'); return; }
  const st = hub.taskCache[hub.selectedTaskId] || hub.tasks.find(t => t.id === hub.selectedTaskId);
  if (!st) return;
  card.classList.add('show');
  const title = document.getElementById('console-title');
  const pre = document.getElementById('console-pre');
  const runBtn = document.getElementById('console-run-btn');
  const stopBtn = document.getElementById('console-stop-btn');
  const clearBtn = document.getElementById('console-clear-btn');
  const statusMap = { running: azuT('common.shared.running_2', '執行中'), ok: azuT('common.shared.done', '完成'), failed: azuT('common.shared.failed', '失敗'), stopped: azuT('common.shared.stopped', '已停止') };
  const repoTag = (!hub.isProjectHub && hub.tasksTargetName) ? ` · ${hub.tasksTargetName}` : '';
  title.textContent = `[${statusMap[st.status] || azuT('common.shared.pending', '待執行')}] [${st.num}] ${st.name}${repoTag}${st.elapsed != null ? `（${fmtElapsed(st.elapsed)}s）` : ''}`;
  runBtn.style.display = st.status === 'running' ? 'none' : 'inline-flex';
  const cModeSel = document.getElementById('console-output-mode');
  const cModeWrap = document.getElementById('console-output-mode-wrap');
  const cModeBtn = document.getElementById('console-output-mode-btn');
  if (cModeSel) {
    const baseTask = hub.tasks.find(x => x.id === st.id) || st;
    const spec = getTaskOptionSpec(baseTask);
    if (spec) {
      const curVal = getTaskOptionValue(baseTask);
      const prefix = spec.label ? `${spec.label}：` : '';
      let needSync = false;
      if (cModeSel.dataset.taskId !== String(baseTask.id || '')) {
        cModeSel.dataset.taskId = String(baseTask.id || '');
        cModeSel.innerHTML = spec.options.map(o => `<option value="${esc(o.value)}"${o.value === curVal ? ' selected' : ''}>${esc(prefix + o.label)}</option>`).join('');
        const titleTxt = spec.title || spec.label || azuT('hub.core.select_run_opt', '選擇執行選項');
        cModeSel.title = titleTxt;
        if (cModeBtn) cModeBtn.title = titleTxt;
        needSync = true;
      }
      if (cModeWrap) cModeWrap.style.display = 'inline-flex';
      if (cModeSel.value !== curVal) {
        cModeSel.value = curVal;
        needSync = true;
      }
      cModeSel.onchange = () => setTaskOptionValue(baseTask, cModeSel.value);
      if (needSync && consoleOutputModeMenu) consoleOutputModeMenu.sync();
    } else {
      if (cModeWrap) cModeWrap.style.display = 'none';
    }
  }
  stopBtn.style.display = st.status === 'running' ? 'inline-flex' : 'none';
  clearBtn.disabled = st.status === 'running' || !st.output;
  const rawOut = st.output || (st.status === 'running' ? azuT('hub.core.waiting_output', '已啟動，等待輸出…') : azuT('hub.core.click_run_hint', '點擊「執行」開始執行此指令。'));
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
      const pollTarget = getHubActiveTargetDir();
      const ids = Object.values(hub.taskCache).filter(t => t && t.status === 'running').map(t => t.id);
      if (!ids.length) { ensurePolling(); return; }
      await Promise.all(ids.map(async (tid) => {
        const st = await api(_buildHubTaskStatusUrl(tid, pollTarget));
        if (getHubActiveTargetDir() !== pollTarget) return;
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
          btnEl.textContent = isRun ? azuT('common.shared.stop', '停止') : azuT('common.shared.run', '執行');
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
    if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, prevCard, { align: 'nearest', padTop: 12, sync: true });
    else prevCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    _focusCardEl(prevCard);
  }
  try { hub.taskCache[taskId] = await api(_buildHubTaskStatusUrl(taskId)); } catch {}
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
  default: 'table',
  get label() { return azuT('hub.core.test_out_lbl', '輸出'); },
  get title() { return azuT('hub.core.test_out_title', '選擇測試輸出引擎'); },
  options: [
    { value: 'table', get label() { return azuT('hub.core.test_out_table', '內建表格'); }},
    { value: 'unittest', get label() { return azuT('hub.core.test_out_unittest', '原生 unittest'); }},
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
  const nextOpt = spec.options.find(o => String(o.value) === next) || spec.options[0];
  try { localStorage.setItem(getTaskOptionStorageKey(task, spec), next); } catch {}
  const cSel = document.getElementById('console-output-mode');
  if (cSel && hub.selectedTaskId === task.id) {
    cSel.value = next;
    if (consoleOutputModeMenu) consoleOutputModeMenu.sync();
  }
  document.querySelectorAll(`[data-task-opt-wrap="${CSS.escape(task.id)}"]`).forEach(wrap => {
    const lbl = wrap.querySelector('[data-task-opt-lbl]');
    if (lbl && nextOpt) lbl.textContent = nextOpt.label;
    wrap.querySelectorAll('[data-task-opt-val]').forEach(it => {
      const act = it.dataset.taskOptVal === next;
      it.classList.toggle('active', act);
      it.setAttribute('aria-checked', act ? 'true' : 'false');
    });
  });
}

function renderTaskOptionSelectHtml(task) {
  const spec = getTaskOptionSpec(task);
  if (!spec) return '';
  const cur = getTaskOptionValue(task);
  const curOpt = spec.options.find(o => String(o.value) === cur) || spec.options[0];
  const items = spec.options.map(o => {
    const act = String(o.value) === cur;
    return `<button type="button" class="azu-menu-item${act ? ' active' : ''}" role="menuitemradio" aria-checked="${act ? 'true' : 'false'}" data-task-opt-val="${esc(o.value)}">${esc(o.label)}</button>`;
  }).join('');
  return `<div class="azu-menu-wrap card-task-opt-wrap" data-task-opt-wrap="${esc(task.id)}">`
    + `<button type="button" class="azu-btn xs card-task-opt-btn" data-task-opt-btn="${esc(task.id)}" aria-haspopup="menu" aria-expanded="false" title="${esc(spec.title || spec.label || azuT('hub.core.select_run_opt', '選擇執行選項'))}">`
    + `<span data-task-opt-lbl style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(curOpt ? curOpt.label : cur)}</span>`
    + `<span style="opacity:.75;flex-shrink:0;">▾</span></button>`
    + `<div class="azu-menu-pop" role="menu" data-task-opt-pop style="min-width:180px;">${items}</div></div>`;
}

function getHubActiveTargetDir() {
  if (hub.isProjectHub) return '';
  const sel = document.getElementById('hub-global-repo-sel');
  if (sel && sel.options && sel.options.length > 1) return sel.value || '';
  try { return localStorage.getItem('azu_hub_active_repo') || ''; } catch { return ''; }
}
window.getHubActiveTargetDir = getHubActiveTargetDir;
function _buildHubTaskStatusUrl(taskId, targetDir) {
  const tgt = targetDir !== undefined ? targetDir : getHubActiveTargetDir();
  return `/api/hub/task-status?id=${encodeURIComponent(taskId)}` + (tgt ? `&target_dir=${encodeURIComponent(tgt)}` : '');
}
function renderHubTasksRepoBar() {
  const bar = document.getElementById('hub-tasks-repo-bar');
  if (!bar) return;
  if (hub.isProjectHub || !hub.tasksTargetName) { bar.style.display = 'none'; return; }
  const nameEl = document.getElementById('hub-tasks-repo-name');
  const pathEl = document.getElementById('hub-tasks-repo-path');
  if (nameEl) nameEl.textContent = hub.tasksTargetName;
  if (pathEl) { pathEl.textContent = hub.tasksTargetDir || ''; pathEl.title = hub.tasksTargetDir || ''; }
  bar.style.display = 'flex';
}
let _tasksRefreshSeq = 0;
window.refreshHubTasksForActiveRepo = async function refreshHubTasksForActiveRepo(overrideTargetDir) {
  if (hub.isProjectHub) return;
  const seq = ++_tasksRefreshSeq;
  const tgt = overrideTargetDir !== undefined ? String(overrideTargetDir || '') : getHubActiveTargetDir();
  try {
    const st = await api(tgt ? `/api/hub/status?target_dir=${encodeURIComponent(tgt)}` : '/api/hub/status');
    if (seq !== _tasksRefreshSeq) return;
    hub.tasksTargetDir = st.tasks_target_dir || '';
    hub.tasksTargetName = st.tasks_target_name || '';
    hub.tasks = (st.tasks || []).map((tk, idx) => ({ ...tk, num: String(hub.tools.length + idx + 1) }));
    hub.taskCache = {};
    for (const t of hub.tasks) hub.taskCache[t.id] = { ...t };
    if (hub.selectedTaskId && !hub.tasks.some(t => t.id === hub.selectedTaskId)) {
      hub.selectedTaskId = '';
    }
    renderHubTasksRepoBar();
    renderHomeGrids();
    renderConsole();
    updateHubTabBadges();
    ensurePolling();
  } catch {}
};
async function runTask(taskId) {
  switchHubTab('tasks');
  hub.selectedTaskId = taskId;
  const taskObj = (hub.tasks || []).find(t => t.id === taskId) || { id: taskId };
  const spec = getTaskOptionSpec(taskObj);
  const payload = { id: taskId };
  const tgt = getHubActiveTargetDir();
  if (tgt) payload.target_dir = tgt;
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
  if (cCard && cCard.classList.contains('show')) {
    if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, cCard, { align: 'nearest', padTop: 12, sync: true });
    else if (cCard.scrollIntoView) cCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  ensurePolling();
}
async function stopTask(taskId) {
  const payload = { id: taskId };
  const tgt = getHubActiveTargetDir();
  if (tgt) payload.target_dir = tgt;
  try { hub.taskCache[taskId] = await api('/api/hub/stop-task', 'POST', payload); }
  catch (err) { hubToast(err.message, true); }
  renderHomeGrids();
  renderConsole();
  ensurePolling();
}

function getVisibleHubTabs() {
  const tabs = ['tools'];
  if (!hub.statusLoaded || (hub.tasks && hub.tasks.length > 0)) tabs.push('tasks');
  tabs.push('guides', 'health');
  return tabs;
}

let _hubHealthLoaded = false;
function _fmtHubBytes(b) {
  const n = Number(b || 0);
  if (n >= 1048576) return (n / 1048576).toFixed(2) + ' MB';
  if (n >= 1024) return (n / 1024).toFixed(1) + ' KB';
  return n + ' B';
}
async function loadHubReposHealth(force, opts) {
  const tbody = document.getElementById('hub-health-tbody');
  const kpiEl = document.getElementById('hub-health-kpi');
  if (!tbody) return;
  if (_hubHealthLoaded && !force) return;
  if (!(opts && opts.silent)) {
    tbody.innerHTML = `<tr><td colspan="7" style="padding:12px;color:var(--muted);text-align:center;">${esc(azuT('hub.core.health_scanning', '掃描追蹤專案中…'))}</td></tr>`;
  }
  try {
    const r = await api('/api/hub/repos-health');
    const repos = Array.isArray(r.repos) ? r.repos : [];
    const s = r.summary || {};
    _hubHealthLoaded = true;
    const cnt = document.getElementById('tab-count-health');
    if (cnt) cnt.textContent = String(repos.length);
    if (kpiEl && repos.length) {
      kpiEl.style.display = 'grid';
      kpiEl.innerHTML = `<div class="azu-stat"><b>${s.total || repos.length}</b><span>${esc(azuT('hub.core.health_kpi_total', '總專案數'))}</span></div>`
        + `<div class="azu-stat"><b style="color:var(--ok);">${s.clean || 0}</b><span>${esc(azuT('common.shared.clean_2', '工作區乾淨'))}</span></div>`
        + `<div class="azu-stat"><b style="color:${s.dirty ? 'var(--warn)' : 'var(--muted)'};">${s.dirty || 0}</b><span>${esc(azuT('hub.core.health_kpi_dirty', '有未提交'))}</span></div>`
        + `<div class="azu-stat"><b style="color:${s.wf_drift ? 'var(--warn)' : 'var(--muted)'};">${s.wf_drift || 0}</b><span>${esc(azuT('hub.proj.stat_wf_drift', 'Workflow 待同步'))}</span></div>`
        + `<div class="azu-stat"><b>${_fmtHubBytes(s.total_backup_bytes || 0)}</b><span>${esc(azuT('hub.core.health_kpi_backup', '總備份空間'))}</span></div>`;
    }
    if (!repos.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="padding:12px;color:var(--muted);text-align:center;">${esc(azuT('hub.core.health_empty', '尚無追蹤專案。'))}</td></tr>`;
      return;
    }
    tbody.innerHTML = repos.map(rp => {
      const dirtyPill = !rp.exists ? `<span class="pill err">${esc(azuT('hub.core.health_dir_missing', '目錄不存在'))}</span>`
        : (!rp.in_git ? `<span class="pill">${esc(azuT('hub.core.health_non_git', '非 Git'))}</span>`
          : (rp.dirty_count ? `<span class="pill warn">${esc(azuT('hub.core.health_dirty_cnt', { count: rp.dirty_count }, '{count} 筆未提交'))}</span>` : `<span class="pill ok">${esc(azuT('common.shared.clean', '乾淨'))}</span>`));
      const syncTxt = !rp.in_git ? '-' : (rp.ahead || rp.behind ? `↑${rp.ahead} / ↓${rp.behind}` : azuT('common.shared.synced', '已同步'));
      const wfPill = rp.wf_sync_status === 'synced' ? `<span class="pill ok">${esc(azuT('common.shared.up_to_date', '最新'))}</span>`
        : (rp.wf_sync_status === 'drift' ? `<span class="pill warn">${esc(azuT('hub.core.health_diff_cnt', { count: rp.wf_drift_count || 1 }, '差異 ({count})'))}</span>`
          : (rp.wf_sync_status === 'missing' ? `<span class="pill err">${esc(azuT('hub.core.health_missing', '遺失'))}</span>` : '<span style="color:var(--muted);">-</span>'));
      const verTxt = (rp.tool_version || rp.latest_log_version)
        ? (rp.version_synced
            ? `<span class="pill ok">${esc(rp.tool_version || rp.latest_log_version)}</span>`
            : `<span class="pill warn">${esc(rp.tool_version || '-')} ≠ ${esc(rp.latest_log_version || '-')}</span>`)
        : '<span style="color:var(--muted);">-</span>';
      const bkTxt = (rp.backup_count || 0) > 0
        ? `${_fmtHubBytes(rp.backup_bytes || 0)} (${rp.backup_count})`
        : '<span style="color:var(--muted);">0 B</span>';
      return `<tr>
        <td><b>${esc(rp.name)}</b><div style="font-size:10.5px;color:var(--muted);font-family:var(--font-mono);">${esc(rp.path)}</div></td>
        <td style="font-family:var(--font-mono);white-space:nowrap;"><div>${esc(rp.branch)}</div><div style="font-size:10.5px;color:var(--muted);">${esc(syncTxt)}</div></td>
        <td>${dirtyPill}</td>
        <td>${wfPill}</td>
        <td>${verTxt}</td>
        <td style="text-align:right;font-family:var(--font-mono);white-space:nowrap;">${bkTxt}</td>
        <td style="padding:7px 10px;text-align:right;white-space:nowrap;">
          <button type="button" class="btn hub-health-bk-btn" data-path="${esc(rp.path)}" style="padding:3px 7px;font-size:11px;">${esc(azuT('hub.core.health_btn_backup', '備份'))}</button>
          <button type="button" class="btn hub-health-ci-btn" data-path="${esc(rp.path)}" data-name="${esc(rp.name)}" style="padding:3px 7px;font-size:11px;">${esc(azuT('hub.core.health_btn_ci', '查 CI'))}</button>
          <button type="button" class="btn primary hub-health-use-btn" data-path="${esc(rp.path)}" style="padding:3px 7px;font-size:11px;">${esc(azuT('hub.proj.btn_switch', '切換'))}</button>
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
        } else if (window.azuNotifyActiveRepo) {
          window.azuNotifyActiveRepo(p);
        }
        if (window.azuToast) window.azuToast(azuT('hub.proj.switched_active_toast', { name: p }, '已切換作用中專案：{name}'));
      };
    });
    tbody.querySelectorAll('.hub-health-bk-btn').forEach(b => {
      b.onclick = () => {
        if (typeof window.openHubBackupsModal === 'function') window.openHubBackupsModal(b.dataset.path || '', 'backups');
      };
    });
    tbody.querySelectorAll('.hub-health-ci-btn').forEach(b => {
      b.onclick = () => loadHubGhRuns(b.dataset.path || '', b.dataset.name || '');
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" style="padding:12px;color:var(--err);">${esc(err.message || azuT('common.shared.failed_to_load', '讀取失敗'))}</td></tr>`;
  }
}

async function runHubReadiness() {
  const btn = document.getElementById('btn-run-readiness');
  const sumEl = document.getElementById('hub-rd-summary');
  const gridEl = document.getElementById('hub-rd-grid');
  const pillEl = document.getElementById('hub-rd-pill');
  if (!gridEl || !sumEl) return;
  const incTests = Boolean(document.getElementById('hub-rd-tests')?.checked);
  const incLinks = Boolean(document.getElementById('hub-rd-links')?.checked);
  const tgt = getHubActiveTargetDir();
  const rdDet = document.getElementById('hub-rd-collapse');
  if (rdDet) rdDet.open = true;
  if (btn) btn.disabled = true;
  sumEl.textContent = azuT('hub.core.rd_running', '正在平行執行發布前總檢，請稍候…');
  gridEl.innerHTML = '';
  try {
    const payload = { include_tests: incTests, include_links: incLinks };
    if (tgt) payload.target_dir = tgt;
    const d = await api('/api/hub/readiness', 'POST', payload);
    const s = d.summary || {};
    if (pillEl) {
      pillEl.style.display = 'inline-block';
      pillEl.className = 'pill ' + (d.status === 'pass' ? 'ok' : (d.status === 'warn' ? 'warn' : 'err'));
      pillEl.textContent = d.status === 'pass' ? 'ALL PASS' : (d.status === 'warn' ? 'WARN' : 'FAILED');
    }
    sumEl.textContent = azuT('hub.core.rd_done_summary', { repo: d.repo_name || '', sec: d.duration_s || 0, pass: s.pass || 0, warn: s.warn || 0, fail: s.fail || 0, skip: s.skip || 0 }, '{repo} 總檢完成（耗時 {sec}s）：通過 {pass}、警告 {warn}、失敗 {fail}、略過 {skip}');
    const rdMeta = document.getElementById('hub-rd-meta');
    if (rdMeta) rdMeta.textContent = `${s.pass || 0} PASS · ${s.warn || 0} WARN · ${s.fail || 0} FAIL (${d.duration_s || 0}s)`;
    gridEl.innerHTML = (d.checks || []).map(c => {
      const cls = c.status === 'pass' ? 'ok' : (c.status === 'warn' ? 'warn' : (c.status === 'fail' ? 'err' : ''));
      const lbl = c.status === 'pass' ? azuT('common.shared.passed', '通過') : (c.status === 'warn' ? azuT('common.shared.warn', '警告') : (c.status === 'fail' ? azuT('common.shared.failed', '失敗') : azuT('common.shared.skip', '略過')));
      const detHtml = (c.details && c.details.length)
        ? `<details style="margin-top:6px;font-size:11px;color:var(--muted);"><summary style="cursor:pointer;">${esc(azuT('hub.core.rd_view_details', { count: c.details.length }, '檢視明細 ({count})'))}</summary><pre style="margin:4px 0 0;white-space:pre-wrap;word-break:break-all;font-family:var(--font-mono);font-size:10.5px;">${esc(c.details.join('\n'))}</pre></details>`
        : '';
      const fixBtn = (c.tool_id && (c.status === 'fail' || c.status === 'warn'))
        ? `<button type="button" class="btn hub-rd-open-tool" data-tool="${esc(c.tool_id)}" data-check-key="${esc(c.id || c.label || c.tool_id)}" style="padding:2px 8px;font-size:11px;margin-top:6px;">${esc(azuT('hub.core.rd_go_fix', '前往修正'))}</button>`
        : '';
      return `<div style="border:1px solid var(--border);border-radius:8px;padding:9px 11px;background:var(--panel-2);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
          <strong style="font-size:12.5px;">${esc(c.label)}</strong>
          <span class="pill ${cls}" style="font-size:10.5px;">${lbl} · ${c.duration_s || 0}s</span>
        </div>
        <div style="font-size:11.5px;color:var(--muted);margin-top:4px;">${esc(c.message || '')}</div>
        ${detHtml}${fixBtn}
      </div>`;
    }).join('');
    const fixableChecks = (d.checks || []).filter(c => c.tool_id && (c.status === 'fail' || c.status === 'warn'));
    gridEl.querySelectorAll('.hub-rd-open-tool').forEach(b => {
      b.onclick = () => {
        if (typeof window.hubStartCustomScenario === 'function' && fixableChecks.length) {
          const key = b.dataset.checkKey || '';
          const startIdx = Math.max(0, fixableChecks.findIndex(c => String(c.id || c.label || c.tool_id) === key));
          window.hubStartCustomScenario({
            id: 'readiness-fix',
            icon: 'sparkle',
            title: azuT('hub.core.rd_fix_list_title', '總檢修正清單'),
            summary: azuT('hub.core.rd_fix_list_sum', '依序修正本次發布前總檢發現的警告與失敗項目。'),
            returnTo: { label: azuT('hub.core.rd_back_label', '返回總檢'), rerunLabel: azuT('hub.core.rd_rerun_label', '返回並重檢'), tab: 'health', detailsId: 'hub-rd-collapse', rerunBtnId: 'btn-run-readiness' },
            steps: fixableChecks.map(c => ({
              title: c.label || c.tool_id,
              desc: c.message || '',
              actionLabel: azuT('hub.core.rd_go_fix', '前往修正'),
              tool: c.tool_id,
            })),
          }, startIdx);
        } else if (typeof openTool === 'function' && b.dataset.tool) {
          openTool(b.dataset.tool);
        }
      };
    });
  } catch (err) {
    sumEl.textContent = azuT('hub.core.rd_failed_err', { error: err.message || String(err) }, '總檢失敗：{error}');
  } finally {
    if (btn) btn.disabled = false;
  }
}

function openHubReleaseReadinessWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    if (typeof runHubReadiness === 'function') runHubReadiness();
    return;
  }
  const defaultTarget = getHubActiveTargetDir();
  window.azuOpenStepperModal({
    id: 'hubReadinessWizBackdrop',
    title: azuT('hub.ui.release_readiness_wizard', '發版前總檢精靈'),
    footHint: azuT('hub.core.rd_wiz_foot', '平行執行多項發版健檢，通過後一鍵前往 Git 工作站或發版壓縮包工作台'),
    rightExtraTab: { id: 'checks', label: azuT('hub.core.rd_wiz_checks_tab', '檢查明細'), position: 'first', defaultActive: true },
    initialFocusStep: '1',
    steps: [
      {
        id: '1', label: azuT('hub.core.rd_wiz_s1_lbl', '執行總檢'), title: azuT('hub.core.rd_wiz_s1_title', '設定檢查範圍並執行總檢'),
        badge: azuT('common.shared.pending', '待執行'),
        bodyHtml: `<div style="display:flex;flex-direction:column;gap:8px;font-size:12px;">
          <label style="display:flex;align-items:center;gap:6px;cursor:pointer;"><input type="checkbox" id="hubRdWizTests" /> ${esc(azuT('hub.core.rd_wiz_inc_tests', '包含單元測試（較耗時）'))}</label>
          <label style="display:flex;align-items:center;gap:6px;cursor:pointer;"><input type="checkbox" id="hubRdWizLinks" /> ${esc(azuT('hub.core.rd_wiz_inc_links', '包含連結檢查'))}</label>
          <div><button type="button" class="azu-btn small primary" id="hubRdWizRunBtn">${esc(azuT('hub.core.rd_wiz_run_btn', '開始執行總檢'))}</button></div>
        </div>`,
      },
      {
        id: '2', label: azuT('hub.core.rd_wiz_s2_lbl', '總檢結論'), title: azuT('hub.core.rd_wiz_s2_title', '檢視總檢結論'),
        badge: azuT('hub.core.rd_wiz_waiting', '等待中'),
        bodyHtml: `<div id="hubRdWizVerdict" style="font-size:12px;color:var(--muted);">${esc(azuT('hub.core.rd_wiz_verdict_ph', '執行總檢後將在此顯示通過／警告／失敗摘要。'))}</div>`,
      },
      {
        id: '3', label: azuT('hub.core.rd_wiz_s3_lbl', '前往發版'), title: azuT('hub.core.rd_wiz_s3_title', '前往發版工作台'),
        badge: azuT('hub.core.rd_wiz_shortcut_badge', '快捷入口'),
        bodyHtml: `<div style="font-size:12px;color:var(--muted);margin-bottom:6px;">${esc(azuT('hub.core.rd_wiz_s3_desc', '總檢完成後可直接開啟對應工作台執行打包、Tag 與 Release。'))}</div>
          <div class="azu-row" style="gap:6px;flex-wrap:wrap;"><button type="button" class="azu-btn small" id="hubRdWizGoGitBtn">${esc(azuT('hub.core.rd_wiz_go_git', '開啟 Git 工作站'))}</button><button type="button" class="azu-btn small primary" id="hubRdWizGoBundleBtn">${esc(azuT('hub.core.rd_wiz_go_bundle', '開啟發版壓縮包工作台'))}</button><button type="button" class="azu-btn small" id="hubRdWizGoEmbedBtn">${esc(azuT('hub.core.rd_wiz_go_embed', '預覽 Discord Embed'))}</button></div>`,
      },
    ],
    onMount: (ctl) => {
      const q = (id) => ctl.backdrop.querySelector('#' + id);
      const extraPane = typeof ctl.getExtraPane === 'function' ? ctl.getExtraPane() : null;
      if (extraPane) extraPane.innerHTML = `<div id="hubRdWizChecksBox" style="padding:12px;font-size:12px;color:var(--muted);">${esc(azuT('hub.core.rd_wiz_not_run', '尚未執行總檢。'))}</div>`;
      const runCheck = async () => {
        ctl.setStep('1', { state: 'run', badge: azuT('common.shared.checking_2', '檢查中…') });
        ctl.setTermState(azuT('hub.core.rd_wiz_running_term', '總檢中…'), 'run');
        try {
          const payload = {
            include_tests: Boolean(q('hubRdWizTests') && q('hubRdWizTests').checked),
            include_links: Boolean(q('hubRdWizLinks') && q('hubRdWizLinks').checked),
          };
          if (defaultTarget) payload.target_dir = defaultTarget;
          const d = await api('/api/hub/readiness', 'POST', payload);
          const s = d.summary || {};
          const pass = d.status === 'pass';
          ctl.setStep('1', { state: 'ok', badge: `${d.duration_s || 0}s`, badgeCls: 'ok' });
          ctl.setStep('2', {
            state: pass ? 'ok' : (d.status === 'warn' ? 'warn' : 'err'),
            badge: pass ? 'ALL PASS' : (d.status === 'warn' ? 'WARN' : 'FAILED'),
            badgeCls: pass ? 'ok' : 'warn',
          });
          q('hubRdWizVerdict').innerHTML = `<strong>${esc(d.repo_name || '')}</strong>${esc(azuT('hub.core.rd_wiz_verdict_row', { pass: s.pass || 0, warn: s.warn || 0, fail: s.fail || 0, skip: s.skip || 0 }, '：通過 {pass}、警告 {warn}、失敗 {fail}、略過 {skip}'))}`;
          q('hubRdWizChecksBox').innerHTML = (d.checks || []).map(c => {
            const cls = c.status === 'pass' ? 'ok' : (c.status === 'warn' || c.status === 'fail' ? 'warn' : '');
            return `<div style="padding:8px;margin-bottom:6px;border:1px solid var(--border);border-radius:8px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <strong>${esc(c.label)}</strong>
                <span class="azu-pill ${cls}">${esc(c.status)} · ${c.duration_s || 0}s</span>
              </div>
              <div style="color:var(--muted);margin-top:4px;">${esc(c.message || '')}</div>
            </div>`;
          }).join('');
          ctl.appendLog(azuT('hub.core.rd_wiz_done_log', { sec: d.duration_s || 0, pass: s.pass || 0, warn: s.warn || 0, fail: s.fail || 0 }, '總檢完成（{sec}s）：pass={pass} warn={warn} fail={fail}'));
          ctl.setTermState(pass ? azuT('hub.core.rd_wiz_passed', '總檢通過') : azuT('hub.core.rd_wiz_needs_attn', '需留意項目'), pass ? 'ok' : 'warn');
        } catch (err) {
          ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('hub.core.rd_failed_err', { error: err.message || err }, '總檢失敗：{error}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
        }
      };
      q('hubRdWizRunBtn').onclick = runCheck;
      q('hubRdWizGoGitBtn').onclick = () => { ctl.close(); if (typeof openTool === 'function') openTool('git-workbench'); };
      q('hubRdWizGoBundleBtn').onclick = () => { ctl.close(); if (typeof openTool === 'function') openTool('release-bundle'); };
      q('hubRdWizGoEmbedBtn').onclick = () => { ctl.close(); if (typeof openTool === 'function') openTool('embed-studio'); };
      runCheck();
    },
  });
}
const _hubRdWizMenuBtn = document.getElementById('hub-rd-wiz-btn');
if (_hubRdWizMenuBtn) _hubRdWizMenuBtn.addEventListener('click', openHubReleaseReadinessWizard);

const bindQuickExpandRun = (quickBtnId, detailsId, runBtnId) => {
  const qb = document.getElementById(quickBtnId);
  if (!qb) return;
  qb.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopPropagation();
    const det = document.getElementById(detailsId);
    if (det) det.open = true;
    const rb = document.getElementById(runBtnId);
    if (rb && !rb.disabled) rb.click();
  });
};
bindQuickExpandRun('hub-tr-quick-run-btn', 'hub-tr-collapse', 'hub-tr-run-btn');
bindQuickExpandRun('hub-rd-quick-run-btn', 'hub-rd-collapse', 'btn-run-readiness');

window.hubBindSelectMenu = function hubBindSelectMenu(selEl, wrapEl, btnEl, popEl, labelEl, opts) {
  if (!selEl || !wrapEl || !btnEl || !popEl) return { sync: () => {} };
  if (typeof window.azuBindDropdownMenu === 'function') {
    window.azuBindDropdownMenu(wrapEl, btnEl, opts || { align: 'left', fixed: true });
  }
  const sync = () => {
    const curVal = selEl.value;
    const options = Array.from(selEl.options || []);
    const activeOpt = options.find((o) => o.value === curVal) || options[0];
    if (labelEl) labelEl.textContent = activeOpt ? activeOpt.textContent : '';
    popEl.innerHTML = options.map((o) => {
      const isAct = activeOpt && o.value === activeOpt.value;
      return `<button type="button" class="azu-menu-item${isAct ? ' active' : ''}" role="menuitemradio" aria-checked="${isAct ? 'true' : 'false'}" data-sel-val="${esc(o.value)}">${esc(o.textContent)}</button>`;
    }).join('');
  };
  popEl.addEventListener('click', (e) => {
    const item = e.target && e.target.closest('[data-sel-val]');
    if (!item) return;
    const nextVal = item.dataset.selVal ?? '';
    if (selEl.value !== nextVal) {
      selEl.value = nextVal;
      selEl.dispatchEvent(new Event('change', { bubbles: true }));
    }
  });
  selEl.addEventListener('change', sync);
  sync();
  return { sync };
};
window.hubBindSelectMenu(
  document.getElementById('hub-tr-jobs'),
  document.getElementById('hub-tr-jobs-wrap'),
  document.getElementById('hub-tr-jobs-btn'),
  document.getElementById('hub-tr-jobs-pop'),
  document.getElementById('hub-tr-jobs-label'),
  { align: 'left', fixed: true }
);
const consoleOutputModeMenu = window.hubBindSelectMenu(
  document.getElementById('console-output-mode'),
  document.getElementById('console-output-mode-wrap'),
  document.getElementById('console-output-mode-btn'),
  document.getElementById('console-output-mode-pop'),
  document.getElementById('console-output-mode-label'),
  { align: 'right', fixed: true }
);

const hubWorkbenchExpand = (() => {
  let active = null; // { el, onSync }
  const syncBodyLock = () => document.body.classList.toggle('hub-wb-lock', Boolean(active));
  const setExpanded = (el, expanded, onSync) => {
    if (!el) return false;
    if (expanded) {
      if (active && active.el && active.el !== el) {
        const prev = active;
        active = null;
        prev.el.classList.remove('hub-wb-expanded');
        if (typeof prev.onSync === 'function') prev.onSync(false);
      }
      if (el.tagName === 'DETAILS') el.open = true;
      el.classList.add('hub-wb-expanded');
      active = { el, onSync };
    } else {
      el.classList.remove('hub-wb-expanded');
      if (active && active.el === el) active = null;
    }
    syncBodyLock();
    if (typeof onSync === 'function') onSync(Boolean(expanded));
    return Boolean(expanded);
  };
  const toggle = (el, onSync) => setExpanded(el, !(el && el.classList.contains('hub-wb-expanded')), onSync);
  const exit = (el) => {
    const target = el || (active && active.el);
    if (!target || !target.classList.contains('hub-wb-expanded')) return;
    const cb = (active && active.el === target) ? active.onSync : null;
    setExpanded(target, false, cb);
  };
  const isExpanded = (el) => Boolean(el && el.classList.contains('hub-wb-expanded'));
  const hasActive = () => Boolean(active && active.el && active.el.classList.contains('hub-wb-expanded'));
  return { setExpanded, toggle, exit, isExpanded, hasActive };
})();
window.hubWorkbenchExpand = hubWorkbenchExpand;

let _hubTrRerender = null;
if (!window._hubTrLangBound) {
  window._hubTrLangBound = true;
  window.addEventListener('azu:langchange', () => {
    if (typeof _hubTrRerender === 'function') _hubTrRerender();
  });
}

function _hubTrGetModTests(m, skipMap, tbMap, fails, skipReasons) {
    if (Array.isArray(m.tests) && m.tests.length) {
      return m.tests.map(t => ({
        id: String(t.id || ''),
        status: t.status === 'err' ? 'fail' : String(t.status || 'ok'),
        time: Number(t.time || 0),
        reason: String(t.reason || skipMap.get(String(t.id || '')) || ''),
        tb: tbMap.get(String(t.id || '')) || '',
      }));
    }
    const fallback = [];
    for (const f of fails) {
      if (String(f.id || '').startsWith(m.module + '.')) fallback.push({ id: f.id, status: 'fail', time: 0, reason: '', tb: f.traceback || '' });
    }
    for (const s of skipReasons) {
      if (String(s.id || '').startsWith(m.module + '.')) fallback.push({ id: s.id, status: 'skip', time: 0, reason: s.reason || '', tb: '' });
    }
    return fallback;
}

function _hubTrRenderTcCard(t, showFullId) {
    const isFail = t.status === 'fail';
    const isSkip = t.status === 'skip';
    const cls = isFail ? 'is-fail' : (isSkip ? 'is-skip' : '');
    const pillCls = isFail ? 'err' : (isSkip ? 'warn' : 'ok');
    const pillLbl = isFail ? 'FAIL' : (isSkip ? 'SKIP' : 'OK');
    const shortName = showFullId ? t.id : t.id.split('.').slice(-2).join('.');
    const methodKey = t.id.split('.').pop() || t.id;
    return `<div class="hub-tr-tc ${cls}">
      <div class="hub-tr-tc-top">
        <div class="azu-row" style="gap:6px;min-width:0;flex:1;">
          <span class="hub-tr-pill ${pillCls}">${pillLbl}</span>
          <span class="hub-tr-tc-name" title="${esc(t.id)}">${esc(shortName)}</span>
        </div>
        <div class="azu-row" style="gap:6px;flex-shrink:0;">
          <span style="font-family:var(--font-mono);font-size:10.5px;color:var(--muted);">${t.time.toFixed(2)}s</span>
          <button type="button" class="hub-tr-rerun-ico hub-tr-tc-rerun" data-kw="${esc(methodKey)}" title="${esc(azuT('hub.core.tr_rerun_single', '僅重跑此單一測試'))}">${azuSvg("refresh", "12px", "↻")}</button>
        </div>
      </div>
      ${t.reason ? `<div class="hub-tr-tc-reason">${esc(azuT('hub.core.tr_skip_reason', { reason: t.reason }, '略過原因：{reason}'))}</div>` : ''}
      ${t.tb ? `<pre class="hub-tr-tc-tb">${esc(t.tb)}</pre>` : ''}
    </div>`;
}

async function runHubVisualTests(opts) {
  const detEl = document.getElementById('hub-tr-collapse');
  if (detEl) detEl.open = true;
  const runBtn = document.getElementById('hub-tr-run-btn');
  const chBtn = document.getElementById('hub-tr-changed-btn');
  const sumEl = document.getElementById('hub-tr-summary');
  const stEl = document.getElementById('hub-tr-status');
  const metaEl = document.getElementById('hub-tr-meta');
  const barsEl = document.getElementById('hub-tr-bars');
  if (!sumEl || !barsEl) return;
  const kw = (opts && typeof opts.keyword === 'string') ? opts.keyword : (document.getElementById('hub-tr-keyword')?.value || '').trim();
  const jobs = Number(document.getElementById('hub-tr-jobs')?.value || 0);
  const lastFailed = Boolean(opts && opts.lastFailed);
  const changedOnly = Boolean(opts && opts.changed);
  const targetDir = getHubActiveTargetDir();
  if (runBtn) runBtn.disabled = true;
  if (chBtn) chBtn.disabled = true;
  const splitEl = document.getElementById('hub-tr-split');
  const splitterEl = document.getElementById('hub-tr-splitter');
  const detailEl = document.getElementById('hub-tr-detail');
  const expandBtn = document.getElementById('hub-tr-expand-btn');
  sumEl.style.display = 'none';
  if (detEl) hubWorkbenchExpand.exit(detEl);
  if (splitEl) { splitEl.style.display = 'none'; splitEl.classList.remove('has-detail'); }
  if (splitterEl) splitterEl.style.display = 'none';
  if (detailEl) { detailEl.style.display = 'none'; detailEl.innerHTML = ''; }
  if (expandBtn) expandBtn.style.display = 'none';
  barsEl.innerHTML = '';

  const tStart = performance.now();
  const progState = {
    totalTests: 0,
    doneTests: 0,
    totalChunks: 0,
    doneChunks: 0,
    jobs: 0,
    passed: 0,
    failed: 0,
    skipped: 0,
    module: '',
  };
  const getBaseLabel = () => (changedOnly ? azuT('hub.core.tr_running_changed', '正在執行變動相關單元測試…') : (lastFailed ? azuT('hub.core.tr_running_failed', '正在重跑上次失敗的單元測試…') : azuT('hub.core.tr_running_all', '正在平行執行單元測試…')));
  const baseLabel = getBaseLabel();
  if (stEl) {
    stEl.style.display = 'block';
    stEl.innerHTML = `<div class="hub-tr-prog">
      <div class="hub-tr-prog-top">
        <span class="hub-tr-prog-left"><span class="hub-tr-dot" id="hub-tr-p-dot"></span><span id="hub-tr-p-lbl">${esc(baseLabel)}</span></span>
        <span class="hub-tr-prog-time" id="hub-tr-p-time">0.0s</span>
      </div>
      <div class="hub-tr-bar-track"><div class="hub-tr-bar-fill is-indeterminate" id="hub-tr-p-fill"></div></div>
      <div class="hub-tr-prog-meta">
        <span class="hub-tr-prog-mod" id="hub-tr-p-mod">${esc(azuT('hub.core.tr_discovering', '探索測試案例中…'))}</span>
        <span class="hub-tr-prog-counts" id="hub-tr-p-cnt"></span>
      </div>
    </div>`;
  }

  const updateProgUI = () => {
    const elapsed = ((performance.now() - tStart) / 1000).toFixed(1);
    const timeEl = document.getElementById('hub-tr-p-time');
    const fillEl = document.getElementById('hub-tr-p-fill');
    const dotEl = document.getElementById('hub-tr-p-dot');
    const lblEl = document.getElementById('hub-tr-p-lbl');
    const modEl = document.getElementById('hub-tr-p-mod');
    const cntEl = document.getElementById('hub-tr-p-cnt');
    if (timeEl) timeEl.textContent = `${elapsed}s`;
    const hasErr = progState.failed > 0;
    if (dotEl) dotEl.classList.toggle('is-err', hasErr);
    if (progState.totalTests > 0) {
      const pct = Math.min(100, Math.round((progState.doneTests / progState.totalTests) * 100));
      if (fillEl) {
        fillEl.classList.remove('is-indeterminate');
        fillEl.classList.toggle('is-err', hasErr);
        fillEl.style.width = `${Math.max(progState.doneTests > 0 ? 3 : 0, pct)}%`;
      }
      if (lblEl) {
        const wTag = progState.jobs > 1 ? ` (${progState.jobs}W)` : '';
        lblEl.textContent = `${getBaseLabel().replace(/[…\.]+$/, '')}${wTag} · ${pct}%`;
      }
      if (modEl) {
        modEl.textContent = progState.module
          ? azuT('hub.core.tr_latest_done', { mod: progState.module }, '最新完成：{mod}')
          : azuT('hub.core.tr_preparing', { count: progState.totalTests }, '{count} 項測試準備中…');
      }
      if (cntEl) {
        const chunkPart = progState.totalChunks > 0 ? `<span>${esc(azuT('hub.core.tr_chunk', '區塊'))} ${progState.doneChunks}/${progState.totalChunks}</span>` : '';
        const failPart = progState.failed > 0 ? `<span style="color:var(--err);font-weight:600;">${esc(azuT('common.shared.failed', '失敗'))} ${progState.failed}</span>` : '';
        const skipPart = progState.skipped > 0 ? `<span style="color:var(--warn);">${esc(azuT('common.shared.skip', '略過'))} ${progState.skipped}</span>` : '';
        cntEl.innerHTML = `<span style="color:var(--text);">${progState.doneTests}/${progState.totalTests}</span>`
          + `<span style="color:var(--ok);">${esc(azuT('common.shared.passed', '通過'))} ${progState.passed}</span>`
          + failPart + skipPart + chunkPart;
      }
      if (metaEl) metaEl.textContent = `${azuT('common.shared.running_2', '執行中')} · ${progState.doneTests}/${progState.totalTests} (${elapsed}s)`;
    } else {
      if (metaEl) metaEl.textContent = `${azuT('common.shared.running_2', '執行中')}… (${elapsed}s)`;
    }
  };

  updateProgUI();
  const timerId = setInterval(updateProgUI, 100);

  const reqPayload = { keyword: kw, jobs, last_failed: lastFailed, changed: changedOnly };
  if (targetDir) reqPayload.target_dir = targetDir;

  try {
    let d = null;
    try {
      const resp = await fetch('/api/hub/test-runner-stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(reqPayload),
      });
      if (resp.ok && resp.body && typeof resp.body.getReader === 'function') {
        const reader = resp.body.getReader();
        const dec = new TextDecoder('utf-8');
        let buf = '';
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let nl;
          while ((nl = buf.indexOf('\n')) >= 0) {
            const line = buf.slice(0, nl).trim();
            buf = buf.slice(nl + 1);
            if (!line) continue;
            let ev = null;
            try { ev = JSON.parse(line); } catch (_) { continue; }
            if (!ev || typeof ev !== 'object') continue;
            if (ev.event === 'start') {
              progState.totalTests = Number(ev.total_tests || 0);
              progState.totalChunks = Number(ev.total_chunks || 0);
              progState.jobs = Number(ev.jobs || 0);
              updateProgUI();
            } else if (ev.event === 'progress') {
              progState.doneTests = Number(ev.done_tests || 0);
              progState.totalTests = Number(ev.total_tests || progState.totalTests || 0);
              progState.doneChunks = Number(ev.done_chunks || 0);
              progState.totalChunks = Number(ev.total_chunks || progState.totalChunks || 0);
              progState.passed = Number(ev.passed || 0);
              progState.failed = Number(ev.failed || 0);
              progState.skipped = Number(ev.skipped || 0);
              if (ev.module) progState.module = String(ev.module);
              updateProgUI();
            } else if (ev.event === 'done' || Array.isArray(ev.modules) || ev.event === 'error') {
              d = ev;
            }
          }
        }
        const tail = buf.trim();
        if (tail && !d) {
          try { d = JSON.parse(tail); } catch (_) {}
        }
      }
    } catch (_) {
      d = null;
    }
    if (!d) {
      d = await api('/api/hub/test-runner', 'POST', reqPayload);
    }
    if (d.error && !Array.isArray(d.modules)) {
      if (stEl) { stEl.style.display = 'block'; stEl.textContent = azuT('hub.core.tr_exec_failed', { error: d.error }, '執行失敗：{error}'); }
      if (metaEl) metaEl.textContent = `FAIL (${((performance.now() - tStart) / 1000).toFixed(1)}s)`;
      return;
    }
    if (stEl) stEl.style.display = 'none';
    if (metaEl) metaEl.textContent = `${d.ok ? 'PASS' : 'FAIL'} · ${d.passed || 0}/${d.tests_run || 0} (${d.wall_time || 0}s)`;
    const mods = Array.isArray(d.modules) ? d.modules : [];
    const fails = Array.isArray(d.failures) ? d.failures : [];
    const skipReasons = Array.isArray(d.skip_reasons) ? d.skip_reasons : [];
    const tbMap = new Map(fails.map(f => [String(f.id || ''), String(f.traceback || '')]));
    const skipMap = new Map(skipReasons.map(s => [String(s.id || ''), String(s.reason || '')]));
    const totFail = (d.failed || 0) + (d.errors || 0);
    const totSkip = Number(d.skipped || 0);

    const viewState = {
      kpiFilter: 'all',
      selectedMod: totFail > 0 ? '__FAIL__' : null,
      detailTab: totFail > 0 ? 'fail' : 'all',
    };

    const getModTests = (m) => _hubTrGetModTests(m, skipMap, tbMap, fails, skipReasons);

    const initSplitter = () => {
      if (!splitEl || !splitterEl || typeof window.azuBindSplitter !== 'function') return;
      window.azuBindSplitter({
        handle: splitterEl,
        target: splitEl,
        container: splitEl,
        cssVar: '--tr-left-pct',
        unit: '%',
        min: 28,
        max: 74,
        defaultValue: '52%',
        storageKey: 'azu_hub_tr_split_pct',
      });
    };

    const renderTcCard = _hubTrRenderTcCard;

    const syncExpandButtons = () => {
      const exp = hubWorkbenchExpand.isExpanded(detEl);
      if (expandBtn) {
        expandBtn.style.display = mods.length ? '' : 'none';
        expandBtn.textContent = exp ? azuT('common.shared.collapse_list', '收合清單') : azuT('hub.core.tr_expand_all', { count: mods.length }, '展開全部 ({count})');
      }
      const dExpBtn = document.getElementById('hub-tr-detail-expand');
      if (dExpBtn) {
        dExpBtn.textContent = exp ? azuT('common.shared.collapse', '收合') : azuT('common.shared.expand', '展開');
        dExpBtn.title = exp ? azuT('hub.tasks.collapse_title', '恢復固定捲動高度') : azuT('hub.tasks.expand_title', '展開滿版工作台檢視');
      }
    };

    const toggleExpand = () => {
      hubWorkbenchExpand.toggle(detEl, syncExpandButtons);
    };

    const renderView = () => {
      sumEl.style.display = 'grid';
      sumEl.innerHTML = `<button type="button" class="azu-stat hub-tr-kpi ${viewState.kpiFilter === 'all' ? 'is-active' : ''}" data-kpi="all" title="${esc(azuT('hub.core.tr_kpi_all_tip', '顯示全部模組'))}"><b style="color:${d.ok ? 'var(--ok)' : 'var(--err)'};">${d.passed || 0}/${d.tests_run || 0}</b><span>${esc(azuT('common.shared.passed', '通過'))}</span></button>`
        + `<button type="button" class="azu-stat hub-tr-kpi is-err ${viewState.kpiFilter === 'fail' ? 'is-active' : ''}" data-kpi="fail" title="${esc(azuT('hub.core.tr_kpi_fail_tip', '點擊檢視全部失敗項目'))}"><b style="color:${totFail ? 'var(--err)' : 'var(--muted)'};">${totFail}</b><span>${esc(azuT('hub.core.tr_kpi_fail_lbl', '失敗／錯誤'))}${totFail ? ' ▾' : ''}</span></button>`
        + `<button type="button" class="azu-stat hub-tr-kpi is-warn ${viewState.kpiFilter === 'skip' ? 'is-active' : ''}" data-kpi="skip" title="${esc(azuT('hub.core.tr_kpi_skip_tip', '點擊檢視全部略過項目與原因'))}"><b style="color:${totSkip ? 'var(--warn)' : 'var(--muted)'};">${totSkip}</b><span>${esc(azuT('common.shared.skip', '略過'))}${totSkip ? ' ▾' : ''}</span></button>`
        + `<div class="azu-stat"><b>${d.wall_time || 0}s</b><span>${esc(azuT('hub.core.tr_kpi_elapsed', '耗時'))} (${d.jobs || 1}W / ${d.chunks || 0}C)</span></div>`;

      sumEl.querySelectorAll('.hub-tr-kpi').forEach(btn => {
        btn.onclick = () => {
          const k = btn.dataset.kpi || 'all';
          viewState.kpiFilter = (k !== 'all' && viewState.kpiFilter === k) ? 'all' : k;
          if (viewState.kpiFilter === 'skip') {
            viewState.selectedMod = '__SKIP__';
            viewState.detailTab = 'skip';
          } else if (viewState.kpiFilter === 'fail') {
            viewState.selectedMod = '__FAIL__';
            viewState.detailTab = 'fail';
          } else if (viewState.selectedMod === '__SKIP__' || viewState.selectedMod === '__FAIL__') {
            viewState.selectedMod = null;
          }
          renderView();
        };
      });

      if (splitEl) splitEl.style.display = mods.length ? 'flex' : 'none';
      const maxT = Math.max(0.01, ...mods.map(m => Number(m.time || 0)));
      const visMods = mods.filter(m => {
        if (viewState.kpiFilter === 'skip') return Number(m.skip || 0) > 0;
        if (viewState.kpiFilter === 'fail') return Number(m.fail || 0) + Number(m.err || 0) > 0;
        return true;
      });

      barsEl.innerHTML = visMods.length ? visMods.map(m => {
        const mOk = Number(m.ok || 0);
        const mSkip = Number(m.skip || 0);
        const mFail = Number(m.fail || 0) + Number(m.err || 0);
        const mTot = Math.max(1, mOk + mSkip + mFail);
        const totalW = Math.max(4, Math.round((Number(m.time || 0) / maxT) * 100));
        const okW = (mOk / mTot) * totalW;
        const skW = (mSkip / mTot) * totalW;
        const flW = (mFail / mTot) * totalW;
        const isSel = viewState.selectedMod === m.module;
        const badges = [
          `<span>${mOk} OK</span>`,
          mSkip ? `<span class="hub-tr-pill warn">${mSkip} SKIP</span>` : '',
          mFail ? `<span class="hub-tr-pill err">${mFail} FAIL</span>` : '',
          `<span>· ${Number(m.time || 0).toFixed(2)}s</span>`,
        ].filter(Boolean).join('');
        return `<div class="hub-tr-mod-row ${isSel ? 'selected' : ''}" data-mod="${esc(m.module)}" title="${esc(azuT('hub.core.tr_mod_tip', '點擊檢視此模組測試細項'))}">
          <div class="hub-tr-mod-name">${esc(m.module)}</div>
          <div class="hub-tr-bar" title="${esc(azuT('hub.core.tr_mod_bar_tip', { ok: mOk, skip: mSkip, fail: mFail }, '通過 {ok} / 略過 {skip} / 失敗 {fail}'))}">
            ${mOk ? `<div class="hub-tr-bar-ok" style="width:${okW.toFixed(1)}%;"></div>` : ''}
            ${mSkip ? `<div class="hub-tr-bar-skip" style="width:${Math.max(2.5, skW).toFixed(1)}%;"></div>` : ''}
            ${mFail ? `<div class="hub-tr-bar-fail" style="width:${Math.max(3, flW).toFixed(1)}%;"></div>` : ''}
          </div>
          <div class="hub-tr-mod-stat">${badges}</div>
          <button type="button" class="hub-tr-rerun-ico hub-tr-mod-rerun" data-mod="${esc(m.module)}" title="${esc(azuT('hub.core.tr_rerun_mod_tip', '單獨重跑此模組'))}">${azuSvg("refresh", "12px", "↻")}</button>
        </div>`;
      }).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('hub.core.tr_no_mods', '此篩選條件下無符合的模組。'))}</div>`;

      barsEl.querySelectorAll('.hub-tr-mod-row').forEach(row => {
        row.onclick = () => {
          const mod = row.dataset.mod || '';
          viewState.selectedMod = (viewState.selectedMod === mod) ? null : mod;
          viewState.detailTab = 'all';
          renderView();
        };
      });
      barsEl.querySelectorAll('.hub-tr-mod-rerun').forEach(btn => {
        btn.onclick = (ev) => {
          ev.stopPropagation();
          runHubVisualTests({ keyword: btn.dataset.mod || '' });
        };
      });

      const hasDetail = Boolean(viewState.selectedMod && detailEl);
      if (splitEl) splitEl.classList.toggle('has-detail', hasDetail);
      if (splitterEl) splitterEl.style.display = hasDetail ? 'flex' : 'none';
      if (detailEl) detailEl.style.display = hasDetail ? 'flex' : 'none';

      if (hasDetail && detailEl) {
        let title = '';
        let tcs = [];
        let showFull = false;
        if (viewState.selectedMod === '__SKIP__') {
          title = azuT('hub.core.tr_all_skipped', { count: totSkip }, '全部略過項目 ({count})');
          tcs = mods.flatMap(getModTests).filter(t => t.status === 'skip');
          showFull = true;
        } else if (viewState.selectedMod === '__FAIL__') {
          title = azuT('hub.core.tr_all_failed', { count: totFail }, '全部失敗／錯誤項目 ({count})');
          tcs = mods.flatMap(getModTests).filter(t => t.status === 'fail');
          showFull = true;
        } else {
          const mObj = mods.find(m => m.module === viewState.selectedMod);
          if (mObj) {
            const mFail = Number(mObj.fail || 0) + Number(mObj.err || 0);
            title = `${mObj.module} (${mObj.ok || 0} OK / ${mObj.skip || 0} SKIP / ${mFail} FAIL)`;
            tcs = getModTests(mObj);
          }
        }
        const cFail = tcs.filter(t => t.status === 'fail').length;
        const cSkip = tcs.filter(t => t.status === 'skip').length;
        const cOk = tcs.filter(t => t.status === 'ok').length;
        const shown = tcs.filter(t => viewState.detailTab === 'all' || t.status === viewState.detailTab);
        const isGlobalSel = String(viewState.selectedMod || '').startsWith('__');

        detailEl.innerHTML = `<div class="hub-tr-detail-head">
            <span class="hub-tr-detail-title" title="${esc(title)}">${esc(title)}</span>
            <div class="azu-row" style="gap:4px;flex-shrink:0;">
              ${!isGlobalSel ? `<button type="button" class="azu-btn xs" id="hub-tr-detail-rerun" title="${esc(azuT('hub.core.tr_rerun_mod_tip', '單獨重跑此模組'))}">${azuSvg("refresh", "12px", "↻")} ${esc(azuT('hub.core.tr_rerun_mod_btn', '重跑此模組'))}</button>` : ''}
              <button type="button" class="azu-btn xs" id="hub-tr-detail-expand"></button>
              <button type="button" class="azu-btn xs" id="hub-tr-detail-close" aria-label="${esc(azuT('hub.core.tr_close_detail', '關閉細項欄'))}" title="${esc(azuT('hub.core.tr_close_detail', '關閉細項欄'))}"><span data-svg="x"></span></button>
            </div>
          </div>
          <div class="hub-tr-detail-filters">
            <button type="button" class="hub-tr-fchip ${viewState.detailTab === 'all' ? 'active' : ''}" data-dtab="all">${esc(azuT('common.shared.all', '全部'))} (${tcs.length})</button>
            ${cFail ? `<button type="button" class="hub-tr-fchip ${viewState.detailTab === 'fail' ? 'active' : ''}" data-dtab="fail">${esc(azuT('common.shared.failed', '失敗'))} (${cFail})</button>` : ''}
            ${cSkip ? `<button type="button" class="hub-tr-fchip ${viewState.detailTab === 'skip' ? 'active' : ''}" data-dtab="skip">${esc(azuT('common.shared.skip', '略過'))} (${cSkip})</button>` : ''}
            ${cOk ? `<button type="button" class="hub-tr-fchip ${viewState.detailTab === 'ok' ? 'active' : ''}" data-dtab="ok">${esc(azuT('common.shared.passed', '通過'))} (${cOk})</button>` : ''}
            <button type="button" id="hub-tr-lf-btn" class="azu-btn xs hub-tr-lf-btn ${totFail ? 'danger' : 'is-muted'}" ${totFail ? '' : 'disabled aria-disabled="true"'} title="${esc(totFail ? azuT('hub.core.tr_lf_tip_ready', '僅重跑上次失敗項目 (--lf)') : azuT('hub.core.tr_lf_tip_empty', '目前無失敗項目可重跑 (--lf)'))}">${esc(azuT('hub.core.tr_lf_btn', '僅跑失敗 (--lf)'))}</button>
          </div>
          <div class="hub-tr-detail-list">
            ${shown.length ? shown.map(t => renderTcCard(t, showFull)).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('hub.core.tr_no_tests', '此篩選條件下無測試項目。'))}</div>`}
          </div>`;

        const dRerun = document.getElementById('hub-tr-detail-rerun');
        if (dRerun) dRerun.onclick = () => runHubVisualTests({ keyword: viewState.selectedMod || '' });
        const dExp = document.getElementById('hub-tr-detail-expand');
        if (dExp) dExp.onclick = toggleExpand;
        const dClose = document.getElementById('hub-tr-detail-close');
        if (dClose) dClose.onclick = () => { viewState.selectedMod = null; renderView(); };
        const dLf = document.getElementById('hub-tr-lf-btn');
        if (dLf && totFail > 0) dLf.onclick = () => runHubVisualTests({ lastFailed: true });
        detailEl.querySelectorAll('.hub-tr-fchip').forEach(ch => {
          ch.onclick = () => { viewState.detailTab = ch.dataset.dtab || 'all'; renderView(); };
        });
        detailEl.querySelectorAll('.hub-tr-tc-rerun').forEach(btn => {
          btn.onclick = () => runHubVisualTests({ keyword: btn.dataset.kw || '' });
        });
        if (typeof window.azuEnhanceTextareas === 'function') window.azuEnhanceTextareas(detailEl);
      }

      syncExpandButtons();
    };

    if (expandBtn) expandBtn.onclick = toggleExpand;
    if (detEl) detEl.ontoggle = () => { if (!detEl.open) hubWorkbenchExpand.exit(detEl); };
    _hubTrRerender = renderView;
    initSplitter();
    renderView();
  } catch (err) {
    if (stEl) { stEl.style.display = 'block'; stEl.textContent = azuT('hub.core.tr_exec_failed', { error: err.message || String(err) }, '執行失敗：{error}'); }
    if (metaEl) metaEl.textContent = `FAIL (${((performance.now() - tStart) / 1000).toFixed(1)}s)`;
  } finally {
    clearInterval(timerId);
    if (runBtn) runBtn.disabled = false;
    const curLf = document.getElementById('hub-tr-lf-btn');
    if (curLf && !curLf.classList.contains('is-muted')) curLf.disabled = false;
    if (chBtn) chBtn.disabled = false;
  }
}

async function loadHubGhRuns(targetPath, labelName) {
  const listEl = document.getElementById('hub-ci-runs-list');
  const logEl = document.getElementById('hub-ci-log-pre');
  const lblEl = document.getElementById('hub-ci-repo-label');
  if (!listEl) return;
  const ciDet = document.getElementById('hub-ci-collapse');
  if (ciDet) ciDet.open = true;
  const tgt = targetPath || getHubActiveTargetDir();
  if (lblEl) lblEl.textContent = labelName ? `（${labelName}）` : (tgt ? `（${tgt.split(/[\\/]/).pop()}）` : '');
  if (logEl) { logEl.style.display = 'none'; logEl.textContent = ''; }
  listEl.textContent = azuT('hub.core.ci_querying', '查詢 GitHub Actions 中…');
  try {
    const qs = tgt ? ('?limit=5&target_dir=' + encodeURIComponent(tgt)) : '?limit=5';
    const r = await api('/api/hub/gh-runs' + qs);
    if (!r.gh_available) { listEl.textContent = r.error || azuT('hub.core.ci_no_gh', '本機未安裝 gh CLI。'); return; }
    const runs = Array.isArray(r.runs) ? r.runs : [];
    if (!runs.length) { listEl.textContent = r.error || azuT('hub.core.ci_no_runs', '查無近期執行紀錄。'); return; }
    listEl.innerHTML = runs.map(run => {
      const stCls = run.conclusion === 'success' ? 'ok' : (run.status !== 'completed' ? 'warn' : 'err');
      const stTxt = run.conclusion || run.status || '-';
      const isFail = run.conclusion && run.conclusion !== 'success' && run.conclusion !== 'skipped';
      return `<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid var(--border);flex-wrap:wrap;">
        <span class="pill ${stCls}" style="font-size:10.5px;">${esc(stTxt)}</span>
        <span style="flex:1;min-width:160px;"><b>${esc(run.workflowName || 'Workflow')}</b> — ${esc(run.displayTitle || '')}</span>
        <span style="font-size:11px;color:var(--muted);font-family:var(--font-mono);">${esc(run.headBranch || '')}</span>
        ${isFail ? `<button type="button" class="btn hub-ci-fail-log" data-run-id="${esc(String(run.databaseId || ''))}" data-tgt="${esc(tgt)}" style="padding:2px 8px;font-size:11px;">${esc(azuT('hub.core.ci_fail_log_btn', '失敗 Log'))}</button>` : ''}
        ${isFail ? `<button type="button" class="btn hub-ci-rerun" data-run-id="${esc(String(run.databaseId || ''))}" data-tgt="${esc(tgt)}" style="padding:2px 8px;font-size:11px;">${esc(azuT('common.shared.rerun_failed', '重跑失敗'))}</button>` : ''}
        ${run.url ? `<a class="btn" href="${esc(run.url)}" target="_blank" rel="noopener" style="padding:2px 8px;font-size:11px;text-decoration:none;">${esc(azuT('hub.core.ci_open_btn', '開啟'))}</a>` : ''}
      </div>`;
    }).join('');
    listEl.querySelectorAll('.hub-ci-fail-log').forEach(btn => {
      btn.onclick = async () => {
        if (!logEl) return;
        logEl.style.display = 'block';
        logEl.textContent = azuT('hub.core.ci_loading_log', '載入失敗步驟 Log 中…');
        try {
          const lqs = '?run_id=' + encodeURIComponent(btn.dataset.runId || '') + (btn.dataset.tgt ? '&target_dir=' + encodeURIComponent(btn.dataset.tgt) : '');
          const lr = await api('/api/hub/gh-run-log' + lqs);
          logEl.textContent = lr.log || lr.error || azuT('hub.core.ci_no_output', '(無輸出)');
        } catch (err) { logEl.textContent = err.message || azuT('common.shared.failed_to_load', '讀取失敗'); }
      };
    });
    listEl.querySelectorAll('.hub-ci-rerun').forEach(btn => {
      btn.onclick = async () => {
        btn.disabled = true;
        try {
          await api('/api/hub/gh-rerun', 'POST', { run_id: btn.dataset.runId || '', target_dir: btn.dataset.tgt || '', failed_only: true });
          if (window.azuToast) window.azuToast(azuT('hub.core.ci_rerun_triggered', '已觸發重跑失敗工作'));
          setTimeout(() => loadHubGhRuns(btn.dataset.tgt || '', labelName || ''), 1200);
        } catch (err) {
          if (window.azuToast) window.azuToast(err.message || azuT('common.shared.rerun_failed', '重跑失敗'), true);
        } finally { btn.disabled = false; }
      };
    });
  } catch (err) {
    listEl.textContent = err.message || azuT('common.shared.query_failed', '查詢失敗');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const b1 = document.getElementById('btn-refresh-health');
  if (b1) b1.onclick = () => loadHubReposHealth(true);
  const b2 = document.getElementById('btn-refresh-hub-ci');
  if (b2) b2.onclick = () => loadHubGhRuns('', '');
  const bRd = document.getElementById('btn-run-readiness');
  if (bRd) bRd.onclick = () => runHubReadiness();
  const bTr = document.getElementById('hub-tr-run-btn');
  if (bTr) bTr.onclick = () => runHubVisualTests({ lastFailed: false });
  const bCh = document.getElementById('hub-tr-changed-btn');
  if (bCh) bCh.onclick = () => runHubVisualTests({ lastFailed: false, changed: true });
});

function switchHubTab(tabId, { toggle = false } = {}) {
  const valid = ['tools', 'tasks', 'guides', 'health'];
  const visible = getVisibleHubTabs();
  let next = valid.includes(tabId) ? tabId : 'tools';
  if (hub.statusLoaded && !visible.includes(next)) next = 'tools';
  if (toggle && hub.activeHubTab === next) next = '';
  if (hub.activeHubTab !== next) hubWorkbenchExpand.exit();
  hub.activeHubTab = next;
  try { sessionStorage.setItem('azu_wf_hub_tab', next); } catch {}
  const tabStop = next || 'tools';
  document.querySelectorAll('#hub-tabs [data-hub-tab]').forEach((btn) => {
    const on = btn.dataset.hubTab === next;
    btn.classList.toggle('active', on);
    btn.setAttribute('aria-selected', on ? 'true' : 'false');
    btn.tabIndex = btn.dataset.hubTab === tabStop ? 0 : -1;
  });
  if (typeof updateTabKbFocus === 'function') updateTabKbFocus();
  valid.forEach((id) => {
    const p = document.getElementById('tab-panel-' + id);
    if (p) p.classList.toggle('active', id === next);
  });
  if (next === 'health') loadHubReposHealth(false);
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
    ? [{ file: '__hub_global__', title: azuT('hub.core.guide_hub_title', '工具中心使用指南') }, ...(hub.guides || []).filter(g => g.file !== 'tools/GUIDE.md')]
    : (hub.guides || []);
  if (!hub._guidePicker && typeof window.azuBindSearchPicker === 'function') {
    const wrap = document.getElementById('guide-picker-wrap');
    const trigger = document.getElementById('guide-picker-btn');
    const listEl = document.getElementById('guide-picker-list');
    if (wrap && trigger && listEl) {
      hub._guidePicker = window.azuBindSearchPicker({
        wrap,
        trigger,
        labelEl: document.getElementById('guide-picker-lbl'),
        searchInput: document.getElementById('guide-picker-search'),
        listEl,
        backingSelect: select,
        onSelect: (val) => {
          if (val && val !== hub.activeGuideFile) openGuideModal(val);
        },
      });
    }
  }
  if (hub._guidePicker) {
    const items = guideOpts.map(g => ({
      value: g.file,
      label: g.title,
      group: g.file === '__hub_global__' ? azuT('hub.core.guide_grp_overview', '總覽') : azuT('hub.core.guide_grp_tools', '工具指南'),
      search: `${g.title || ''} ${g.file || ''}`,
    }));
    hub._guidePicker.setItems(items, file);
  } else {
    select.innerHTML = guideOpts.map(g => `<option value="${esc(g.file)}"${g.file === file ? ' selected' : ''}>${esc(g.title)}</option>`).join('');
  }
  hub.activeGuideFile = file;
  pill.textContent = isGlobalHub ? 'tools/GUIDE.md' : file;
  content.innerHTML = `<p style="color:var(--muted);">${esc(azuT('hub.core.guide_loading', '載入指南中…'))}</p>`;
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
    content.innerHTML = `<p style="color:var(--err);">${esc(azuT('hub.core.guide_load_failed', { error: err.message }, '讀取失敗：{error}'))}</p>`;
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
  sitePill.textContent = azuT('hub.core.ver_base_pill', { version: v.base_version || '-' }, '基準 {version}');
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
    <table class="ver-table"><thead><tr><th>${esc(azuT('hub.core.ver_col_item', '項目'))}</th><th>${esc(azuT('hub.core.ver_col_version', '版本'))}</th><th>${esc(azuT('common.shared.status', '狀態'))}</th></tr></thead><tbody>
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
    ? renderSec(azuT('hub.core.ver_sec_local', '本專案工具'), localToolRows) + renderSec(azuT('hub.core.ver_sec_shared', 'AzuWorkflows 共用工具'), borrowedToolRows, 'AzuWorkflows')
    : renderSec(azuT('hub.tasks.pal_grp_tools', '網頁互動工具'), localToolRows);
  body.innerHTML =
    '<div id="ver-update-banner" style="display:none;margin-bottom:14px;padding:10px 12px;border-radius:8px;border:1px solid var(--border);background:var(--panel-2);font-size:12.5px;line-height:1.55;"></div>' +
    toolsHtml +
    renderSec(azuT('hub.tasks.pal_grp_guides', '開發與協議指南'), hub.guides.map(g => ({ name: `${g.title} (${g.file})`, vi: v.targets['guide:' + g.file] })));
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
  const mkActionLink = (href, icon, label, primary = false) => {
    const clean = safeHref(href);
    return clean
      ? `<a href="${esc(clean)}" target="_blank" rel="noopener noreferrer" class="btn${primary ? ' primary' : ''}" style="padding:3px 9px;font-size:11.5px;text-decoration:none;"><span class="ico-svg" data-svg="${icon}"></span><span>${label}</span></a>`
      : '';
  };
  const relLink = mkActionLink(info.html_url || info.releases_url, 'externalLink', azuT('hub.core.upd_open_release', '前往 GitHub Release'));
  if (info.loading) {
    el.style.borderColor = 'var(--border)';
    el.style.background = 'var(--panel-2)';
    el.innerHTML = `<div style="display:flex;align-items:center;min-height:22px;"><span style="color:var(--muted);">${esc(azuT('hub.core.upd_checking', '正在向 GitHub Releases 檢查最新版本…'))}</span></div>`;
  } else if (!info.ok) {
    el.style.borderColor = 'var(--warn-border, rgba(245,158,11,0.45))';
    el.style.background = 'var(--warn-soft, rgba(245,158,11,0.08))';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <span style="color:var(--warn);">${esc(azuT('hub.core.upd_check_failed', { error: info.error || azuT('hub.core.upd_no_conn', '無法連線至 GitHub') }, '檢查更新失敗：{error}'))}</span>
      ${relLink}
    </div>`;
  } else if (info.status === 'restart_required') {
    const revSpan = (info.before && info.after) ? `（${esc(info.before)} → ${esc(info.after)}）` : '';
    el.style.borderColor = 'var(--ok-border, rgba(34,197,94,0.45))';
    el.style.background = 'var(--ok-soft, rgba(34,197,94,0.10))';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <span style="color:var(--ok);"><strong>${esc(azuT('hub.core.upd_done_restart', '更新完成，請重啟 Hub 套用新版'))}</strong><span>${revSpan}</span></span>
      ${relLink}
    </div>`;
  } else if (info.status === 'update_available') {
    const zipAsset = (info.assets || []).find(a => /local-tools.*\.zip$/i.test(a.name || ''));
    const portAsset = (info.assets || []).find(a => /win64-portable.*\.zip$/i.test(a.name || ''));
    const gitPullBtn = info.is_git_repo
      ? `<button type="button" id="hub-self-update-btn" class="btn primary" style="padding:3px 9px;font-size:11.5px;"><span class="ico-svg" data-svg="refresh"></span><span>${esc(azuT('hub.core.upd_git_pull_btn', '一鍵 git pull 更新'))}</span></button>`
      : '';
    const dlLink = mkActionLink(zipAsset && zipAsset.download_url, 'download', azuT('hub.core.upd_dl_zip', '下載更新包'), !info.is_git_repo);
    const portLink = mkActionLink(portAsset && portAsset.download_url, 'download', azuT('hub.core.upd_dl_portable', 'Windows 便攜包'), !info.is_git_repo && !zipAsset && Boolean(info.is_portable));
    const pub = info.published_at ? ` · ${esc(info.published_at.slice(0, 10))}` : '';
    el.style.borderColor = 'var(--accent)';
    el.style.background = 'color-mix(in srgb, var(--accent) 12%, var(--panel-2))';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <div><strong>${esc(azuT('hub.core.upd_new_ver_found', { tag: info.latest_tag }, '發現新版本 {tag}'))}</strong><span style="color:var(--muted);">${esc(azuT('hub.core.upd_cur_ver', { ver: info.current_version, pub }, '（目前 {ver}{pub}）'))}</span></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">${gitPullBtn}${dlLink}${portLink}${relLink}</div>
    </div>`;
    const pullBtn = el.querySelector('#hub-self-update-btn');
    if (pullBtn) {
      pullBtn.onclick = async () => {
        const confirmMsg = azuT('hub.core.upd_pull_confirm', '確定要執行 git pull --ff-only 更新本機 Hub 嗎？（更新完成後請重啟 Hub）');
        const ok = await window.azuConfirm(typeof window.azuTranslateText === 'function' ? window.azuTranslateText(confirmMsg) : confirmMsg);
        if (!ok) return;
        pullBtn.disabled = true;
        try {
          const r = await api('/api/hub/self-update', { method: 'POST', body: {} });
          if (r && r.ok) {
            if (r.updated) {
              hub.updateInfo = {
                ok: true,
                status: 'restart_required',
                before: r.before || '',
                after: r.after || '',
                html_url: info.html_url || info.releases_url || '',
                releases_url: info.releases_url || '',
              };
              renderUpdateBanner();
              syncHubUpdatePill(hub.updateInfo);
              hubToast(azuT('hub.core.upd_pull_done', { before: r.before, after: r.after }, '更新完成（{before} → {after}），請重啟 Hub 套用新版。'));
            } else {
              hubToast(azuT('hub.core.upd_pull_latest', '已是最新提交，無需更新。'));
              checkHubUpdates({ openModal: false, force: true });
            }
          } else {
            hubToast(azuT('hub.core.upd_failed_err', { error: (r && r.error) || azuT('hub.core.upd_unknown_err', '未知錯誤') }, '更新失敗：{error}'), true);
          }
        } catch (err) {
          hubToast(azuT('hub.core.upd_failed_err', { error: err.message || azuT('hub.core.upd_unknown_err', '未知錯誤') }, '更新失敗：{error}'), true);
        } finally {
          pullBtn.disabled = false;
        }
      };
    }
  } else if (info.status === 'no_release') {
    el.style.borderColor = 'var(--border)';
    el.style.background = 'var(--panel-2)';
    el.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <span style="color:var(--muted);">${esc(azuT('hub.core.upd_no_release', { repo: info.repo || '', ver: info.current_version }, '{repo} 尚未發布任何 GitHub Release（目前 {ver}）。'))}</span>
      ${relLink}
    </div>`;
  } else {
    const msgMap = {
      up_to_date: esc(azuT('hub.core.upd_st_latest', { ver: info.current_version }, '目前已是最新版本 {ver}')),
      dev: esc(azuT('hub.core.upd_st_dev', { ver: info.current_version, tag: info.latest_tag }, '目前為開發版本 {ver}（最新正式版 {tag}）')),
      ahead: esc(azuT('hub.core.upd_st_ahead', { ver: info.current_version, tag: info.latest_tag }, '目前版本 {ver} 高於最新正式版 {tag}')),
    };
    const msg = msgMap[info.status] || esc(azuT('hub.core.upd_st_fallback', { ver: info.current_version, tag: info.latest_tag || '-' }, '目前 {ver} ／ 最新 {tag}'));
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

function syncHubUpdatePill(res) {
  const pill = document.getElementById('hub-ver-pill');
  if (!pill || !res || !res.ok) return;
  if (!pill.dataset.origLabel) pill.dataset.origLabel = pill.textContent;
  if (res.status === 'restart_required') {
    pill.textContent = `${pill.dataset.origLabel} · ${azuT('hub.core.upd_pill_restart', '需重啟')}`;
    pill.title = azuT('hub.core.upd_done_restart', '更新完成，請重啟 Hub 套用新版');
  } else if (res.status === 'update_available') {
    pill.textContent = `${pill.dataset.origLabel} · ${azuT('hub.core.upd_pill_new', '有新版')} ${res.latest_tag}`;
    pill.title = azuT('hub.core.upd_new_ver_found', { tag: res.latest_tag }, '發現新版本 {tag}');
  } else {
    pill.textContent = pill.dataset.origLabel;
    pill.removeAttribute('title');
  }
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
    syncHubUpdatePill(res);
    if (res.ok && res.status === 'update_available') {
      hubToast(azuT('hub.core.upd_found_toast', { tag: res.latest_tag, ver: res.current_version }, '發現新版本 {tag}（目前 {ver}）'));
    } else if (res.ok && res.status === 'no_release') {
      hubToast(azuT('hub.core.upd_no_release_toast', '尚未發布任何 GitHub Release'));
    } else if (res.ok) {
      hubToast(azuT('hub.core.upd_latest_toast', { ver: res.latest_tag || res.current_version }, '已是最新版本（{ver}）'));
    } else {
      hubToast(azuT('hub.core.upd_check_failed', { error: res.error || azuT('hub.core.upd_no_conn_short', '無法連線') }, '檢查更新失敗：{error}'), true);
    }
  } catch (err) {
    hub.updateInfo = { ok: false, error: err.message || azuT('hub.core.upd_no_conn_short', '無法連線'), releases_url: 'https://github.com/AZUSTOCK/azu-workflows/releases' };
    renderUpdateBanner();
    hubToast(azuT('hub.core.upd_check_failed', { error: err.message }, '檢查更新失敗：{error}'), true);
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

  const initTarget = getHubActiveTargetDir();
  const st = await api(initTarget ? `/api/hub/status?target_dir=${encodeURIComponent(initTarget)}` : '/api/hub/status');
  hub.isProjectHub = Boolean(st.is_project_hub);
  hub.tasksTargetDir = st.tasks_target_dir || '';
  hub.tasksTargetName = st.tasks_target_name || '';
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
  if (typeof window.refreshHubGhUserPill === 'function') window.refreshHubGhUserPill(false);
  hub.title = st.title || azuT('hub.core.default_title', 'AzuWorkflows 本機工具中心');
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
    setTimeout(() => {
      if (hub.updateInfo) return;
      api('/api/hub/check-update').then((res) => {
        if (hub.updateInfo || !res || !res.ok) return;
        hub.updateInfo = res;
        syncHubUpdatePill(res);
      }).catch(() => {});
    }, 1500);
  }).catch(() => {});

  if (!hub._titleLangBound) {
    hub._titleLangBound = true;
    window.addEventListener('azu:langchange', () => {
      syncHubDocumentTitle();
      renderQuickBar();
      renderHomeGrids();
      if (hub.updateInfo) syncHubUpdatePill(hub.updateInfo);
      const guideOv = document.getElementById('guide-modal-overlay');
      if (guideOv && guideOv.classList.contains('show') && hub.activeGuideFile) openGuideModal(hub.activeGuideFile);
      const verOv = document.getElementById('ver-modal-overlay');
      if (verOv && verOv.classList.contains('show')) openVersionModal();
    });
  }

  // Deep-link support: ?tool=version-log&root=...
  const qs = new URLSearchParams(window.location.search);
  const initTool = qs.get('tool');
  const initRoot = qs.get('root');
  if (initTool) {
    openTool(initTool, initRoot ? ('root=' + encodeURIComponent(initRoot)) : '');
  } else {
    try {
      const savedTool = sessionStorage.getItem('azu_wf_hub_active_tool');
      if (savedTool && resolveHubTool(savedTool)) openTool(savedTool);
    } catch {}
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
  bar.addEventListener('scroll', syncQuickBarArrows, { passive: true });
  window.addEventListener('resize', syncQuickBarArrows, { passive: true });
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
  document.body.innerHTML = `<div style="padding:36px;color:var(--text);font-family:system-ui,sans-serif;">${esc(azuT('hub.core.server_shutdown', '已安全關閉本機工具伺服器，可關閉此分頁。'))}</div>`;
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


(function initHubUsabilityHelpers() {
  const filterInp = document.getElementById('hub-tool-filter');
  const applyToolFilter = () => {
    if (!filterInp) return;
    const q = (filterInp.value || '').trim().toLowerCase();
    const grid = document.getElementById('tools-grid');
    if (!grid) return;
    const cards = Array.from(grid.querySelectorAll('[data-tool-card], .card, .tool-card'));
    let visibleCount = 0;
    cards.forEach((el) => {
      const hit = !q || el.textContent.toLowerCase().includes(q);
      el.style.display = hit ? '' : 'none';
      if (hit) visibleCount += 1;
    });
    const groups = Array.from(grid.querySelectorAll('section.tool-group'));
    groups.forEach((sec) => {
      const grpCards = Array.from(sec.querySelectorAll('[data-tool-card], .card, .tool-card'));
      const matched = grpCards.filter((c) => c.style.display !== 'none').length;
      const head = sec.querySelector('.tool-group-head[data-group-key]');
      const gKey = head ? head.dataset.groupKey : '';
      const cntEl = sec.querySelector('.tool-group-cnt');
      if (cntEl) cntEl.textContent = String(q ? matched : grpCards.length);
      if (q) {
        sec.style.display = matched > 0 ? '' : 'none';
        if (matched > 0) sec.classList.remove('collapsed');
      } else {
        sec.style.display = '';
        if (gKey) sec.classList.toggle('collapsed', Boolean(hub.collapsedCats && hub.collapsedCats[gKey]));
      }
    });
    let emptyEl = document.getElementById('hub-tool-filter-empty');
    if (q && visibleCount === 0) {
      if (!emptyEl) {
        emptyEl = document.createElement('div');
        emptyEl.id = 'hub-tool-filter-empty';
        emptyEl.style.cssText = 'padding:24px 12px;text-align:center;color:var(--muted);font-size:13px;';
        emptyEl.textContent = azuT('hub.core.no_matching_tools', '找不到符合篩選條件的工具');
        grid.appendChild(emptyEl);
        if (typeof window.azuApplyI18n === 'function') window.azuApplyI18n(emptyEl);
      }
    } else if (emptyEl) {
      emptyEl.remove();
    }
  };
  window._hubApplyToolFilter = applyToolFilter;
  if (filterInp) {
    filterInp.addEventListener('input', applyToolFilter);
    filterInp.addEventListener('search', applyToolFilter);
    filterInp.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') { filterInp.value = ''; applyToolFilter(); filterInp.blur(); }
    });
  }
  const catBar = document.getElementById('tool-cat-bar');
  if (catBar) catBar.addEventListener('click', () => setTimeout(applyToolFilter, 0));
  if (window.azuBindDomTableSort) {
    const ht = document.getElementById('hub-health-table');
    if (ht) {
      const ths = ht.querySelectorAll('thead th');
      if (ths.length) ths[ths.length - 1].dataset.nosort = '1';
      window.azuBindDomTableSort(ht);
    }
    const bt = document.getElementById('bk-table');
    if (bt) {
      const ths = bt.querySelectorAll('thead th');
      if (ths.length) { ths[0].dataset.nosort = '1'; ths[ths.length - 1].dataset.nosort = '1'; }
      window.azuBindDomTableSort(bt);
    }
  }
})();

(function initHubGhAccountSwitcher() {
  let _ghBound = false;
  function closeGhCtxMenu() {
    const ctx = document.getElementById('hub-gh-ctx-menu');
    if (ctx) {
      ctx.classList.remove('open');
      ctx.dataset.ghCtxUser = '';
    }
  }
  function closeGhMenu() {
    closeGhCtxMenu();
    const menu = document.getElementById('hub-gh-user-menu');
    const pill = document.getElementById('hub-gh-user-pill');
    if (menu) menu.classList.remove('open');
    if (pill) pill.setAttribute('aria-expanded', 'false');
  }
  async function logoutHubGhAccount(uname) {
    const target = String(uname || '').trim();
    if (!target) return;
    const okGo = typeof window.azuConfirm === 'function'
      ? await window.azuConfirm(azuT('hub.core.gh_logout_confirm', { user: target }, '確定要登出 GitHub CLI 帳號 @{user}（github.com）嗎？'), { title: azuT('hub.core.gh_logout_title', '登出 GitHub CLI'), confirmText: azuT('common.shared.sign_out', '登出'), cancelText: azuT('common.action.cancel', '取消'), danger: true, confirmKey: 'git_wb.gh_logout', allowDontAsk: true })
      : true;
    if (!okGo) return;
    try {
      const res = await api('/api/hub/gh-logout', 'POST', { user: target, target_dir: getActiveRepo() });
      if (!res || !res.ok) throw new Error((res && res.error) || azuT('hub.core.gh_logout_failed', '登出失敗'));
      closeGhMenu();
      const fresh = await window.refreshHubGhUserPill(true);
      const nextUser = (fresh && fresh.user) || (res.gh_status && res.gh_status.active_user) || '';
      broadcastGhUserChanged(nextUser);
      toastGh(azuT('hub.core.gh_logged_out_toast', { user: target }, '已登出 GitHub 帳號：@{user}'));
    } catch (err) {
      toastGh((err && err.message) || azuT('hub.core.gh_logout_failed', '登出失敗'), true);
    }
  }
  function openGhAccountCtxMenu(ev, uname, isActive, anchorEl) {
    ev.preventDefault();
    ev.stopPropagation();
    let ctx = document.getElementById('hub-gh-ctx-menu');
    if (ctx && ctx.classList.contains('open') && ctx.dataset.ghCtxUser === uname) {
      closeGhCtxMenu();
      return;
    }
    if (!ctx) {
      ctx = document.createElement('div');
      ctx.id = 'hub-gh-ctx-menu';
      ctx.className = 'tab-ctx-menu';
      ctx.style.zIndex = '460';
      ctx.setAttribute('role', 'menu');
      document.body.appendChild(ctx);
    }
    const items = [];
    if (!isActive) {
      items.push(`<button type="button" class="nav-menu-item" role="menuitem" data-gh-ctx="switch"><span>${esc(azuT('hub.core.gh_ctx_switch', '切換至此帳號'))}</span><span class="nav-menu-sub">@${esc(uname)}</span></button>`);
    }
    items.push(`<button type="button" class="nav-menu-item" role="menuitem" data-gh-ctx="profile"><span>${esc(azuT('hub.core.gh_ctx_profile', '開啟 GitHub 個人主頁'))}</span></button>`);
    items.push(`<button type="button" class="nav-menu-item" role="menuitem" data-gh-ctx="tokens"><span>${esc(azuT('hub.core.gh_ctx_tokens', '開啟 GitHub Token／帳號設定'))}</span></button>`);
    items.push(`<button type="button" class="nav-menu-item" role="menuitem" data-gh-ctx="copy"><span>${esc(azuT('hub.core.gh_ctx_copy', '複製帳號名稱'))}</span><span class="nav-menu-sub">@${esc(uname)}</span></button>`);
    items.push('<div class="nav-menu-sep"></div>');
    items.push(`<button type="button" class="nav-menu-item danger" role="menuitem" data-gh-ctx="logout"><span>${esc(azuT('hub.core.gh_ctx_logout', '登出此帳號'))}</span><span class="nav-menu-sub">@${esc(uname)}</span></button>`);
    ctx.innerHTML = items.join('');
    if (window.azuApplyI18n) window.azuApplyI18n(ctx);
    ctx.style.left = '0px';
    ctx.style.top = '0px';
    ctx.dataset.ghCtxUser = uname;
    ctx.classList.add('open');
    const mw = ctx.offsetWidth || 220;
    const mh = ctx.offsetHeight || 165;
    let rawX = ev.clientX;
    let rawY = ev.clientY;
    if (anchorEl && typeof anchorEl.getBoundingClientRect === 'function') {
      const r = anchorEl.getBoundingClientRect();
      rawX = r.right + 6;
      rawY = r.top;
    }
    const pt = typeof window.azuClampViewportPos === 'function'
      ? window.azuClampViewportPos(rawX, rawY, mw, mh, 8)
      : { x: Math.max(8, Math.min(rawX, window.innerWidth - mw - 8)), y: Math.max(8, Math.min(rawY, window.innerHeight - mh - 8)) };
    ctx.style.left = `${pt.x}px`;
    ctx.style.top = `${pt.y}px`;
    ctx.querySelectorAll('[data-gh-ctx]').forEach((b) => {
      b.onclick = async (cev) => {
        cev.stopPropagation();
        const act = b.dataset.ghCtx;
        closeGhCtxMenu();
        if (act === 'switch') {
          switchHubGhAccount(uname);
        } else if (act === 'profile') {
          closeGhMenu();
          window.open(`https://github.com/${encodeURIComponent(uname)}`, '_blank', 'noopener,noreferrer');
        } else if (act === 'tokens') {
          closeGhMenu();
          window.open('https://github.com/settings/tokens', '_blank', 'noopener,noreferrer');
        } else if (act === 'copy') {
          await window.azuCopyText(uname);
          toastGh(azuT('hub.core.gh_copied_user', { user: uname }, '已複製帳號：@{user}'));
        } else if (act === 'logout') {
          logoutHubGhAccount(uname);
        }
      };
    });
  }
  function getActiveRepo() {
    return typeof window.getHubActiveTargetDir === 'function' ? window.getHubActiveTargetDir() : '';
  }
  function toastGh(msg, isErr) {
    if (typeof hubToast === 'function') hubToast(msg, !!isErr);
    else if (typeof window.azuToast === 'function') window.azuToast(msg, !!isErr);
  }
  function broadcastGhUserChanged(user) {
    for (const rec of Object.values(hub.openedFrames || {})) {
      if (rec && rec.iframe && rec.iframe.contentWindow) {
        try { rec.iframe.contentWindow.postMessage({ type: 'azu-gh-user-changed', user: user || '' }, '*'); } catch (_) {}
      }
    }
  }
  async function switchHubGhAccount(uname) {
    const menu = document.getElementById('hub-gh-user-menu');
    if (menu) menu.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    try {
      const activeRepo = getActiveRepo();
      const res = await api('/api/hub/gh-auth-switch', 'POST', { user: uname, target_dir: activeRepo });
      if (!res || !res.ok) throw new Error((res && res.error) || azuT('hub.core.gh_switch_failed', '切換帳戶失敗'));
      const nextUser = res.active_user || uname;
      closeGhMenu();
      await window.refreshHubGhUserPill(true);
      broadcastGhUserChanged(nextUser);
      const au = res.git_author || {};
      const hasAuthor = Boolean(au.name || au.email);
      const msg = hasAuthor
        ? azuT('hub.core.gh_switched_with_cfg', { user: nextUser }, '已切換 GitHub 帳號：@{user}（Commit 作者仍依本機 git config）')
        : azuT('hub.core.gh_switched', { user: nextUser }, '已切換 GitHub 帳號：@{user}');
      toastGh(msg);
    } catch (err) {
      toastGh((err && err.message) || azuT('hub.core.gh_switch_failed', '切換帳戶失敗'), true);
      if (menu) menu.querySelectorAll('button').forEach((b) => { b.disabled = false; });
    }
  }
  function openHubGhManager(autoStartLogin, initialStatus) {
    closeGhMenu();
    if (typeof window.azuOpenGhSetupModal === 'function') {
      window.azuOpenGhSetupModal({
        statusUrl: '/api/hub/gh-status',
        logoutUrl: '/api/hub/gh-logout',
        switchUrl: '/api/hub/gh-auth-switch',
        setupGitUrl: '/api/hub/gh-setup-git',
        setAuthorUrl: '/api/hub/git-author-set',
        jobStartUrl: '/api/hub/gh-job-start',
        jobPollUrl: '/api/hub/gh-job-poll',
        targetDir: () => getActiveRepo(),
        initialStatus: initialStatus || null,
        autoStartLogin: Boolean(autoStartLogin),
        onUserChanged: async (nextUser) => {
          await window.refreshHubGhUserPill(true);
          broadcastGhUserChanged(nextUser || '');
        },
        onDone: async () => {
          const fresh = await window.refreshHubGhUserPill(true);
          broadcastGhUserChanged((fresh && fresh.user) || '');
        },
        onToast: toastGh,
      });
    } else if (typeof openTool === 'function') {
      openTool('git-workbench', 'tab=github');
    }
  }
  function renderGhMenu(d) {
    const menu = document.getElementById('hub-gh-user-menu');
    if (!menu) return;
    const rawAccs = Array.isArray(d && d.accounts) ? d.accounts : [];
    const accs = rawAccs.length ? rawAccs : (d && d.user ? [{ user: d.user, active: true }] : []);
    const activeUname = (d && d.user) || (accs.find(a => a.active) || {}).user || '';
    const httpsBound = Boolean(d && d.git_https_bound);
    const curInitStatus = {
      gh_available: true,
      authenticated: Boolean(d && d.authenticated),
      active_user: activeUname,
      accounts: accs,
      git_https_bound: httpsBound,
      token_scopes: Array.isArray(d && d.token_scopes) ? d.token_scopes : [],
    };
    const itemsHtml = accs.map((a) => {
      const av = typeof window.azuRenderGhAvatar === 'function' ? window.azuRenderGhAvatar(a.user, 18) : '';
      const rowTip = a.active ? azuT('hub.core.gh_row_tip_active', '點擊開啟操作選單') : azuT('hub.core.gh_row_tip_switch', '點擊切換帳號');
      return `<div class="hub-gh-acc-row">` +
        `<button type="button" class="hub-gh-item${a.active ? ' active' : ''}" role="menuitem" data-gh-switch-user="${esc(a.user)}" title="${rowTip}">${av}<span>@${esc(a.user)}</span>${a.active ? '<span class="hub-gh-check">✓</span>' : ''}</button>` +
        `<button type="button" class="hub-gh-more" data-gh-more-user="${esc(a.user)}" data-gh-more-active="${a.active ? '1' : '0'}" title="${esc(azuT('hub.core.gh_more_title', '操作選單'))}" aria-label="${esc(azuT('hub.core.gh_more_aria', '帳號操作'))}">${azuSvg("moreHorizontal", "14px", "⋯")}</button>` +
      `</div>`;
    }).join('');
    const hintHtml = accs.length <= 1
      ? `<div class="hub-gh-hint">${esc(azuT('hub.core.gh_hint_single', '點擊作用中帳號或 ⋯ 開啟操作選單；Commit 作者可在管理視窗套用。'))}</div>`
      : `<div class="hub-gh-hint">${esc(azuT('hub.core.gh_hint_multi', '點擊帳號切換，再點作用中帳號或 ⋯ 開啟操作選單。'))}</div>`;
    const setupGitItemHtml = (d && d.git_https_bound === false)
      ? `<button type="button" class="hub-gh-item" role="menuitem" data-gh-setup-git="1"><span>${esc(azuT('hub.core.gh_setup_git_item', '啟用 Git 推送憑證同步（HTTPS 未綁定）'))}</span></button>`
      : '';
    menu.innerHTML = `<div class="hub-gh-head">${esc(azuT('hub.core.gh_menu_head', 'GitHub CLI 帳號'))}</div>${itemsHtml}${hintHtml}<div class="hub-gh-sep"></div>` +
      `<button type="button" class="hub-gh-item" role="menuitem" data-gh-manage-modal="1"><span>${esc(azuT('hub.core.gh_manage_item', '管理 GitHub 帳號與 CLI…'))}</span></button>` +
      `<button type="button" class="hub-gh-item" role="menuitem" data-gh-add-account="1"><span>${esc(azuT('hub.core.gh_add_item', '＋ 登入其他 GitHub 帳號…'))}</span></button>` +
      setupGitItemHtml +
      (activeUname ? `<div class="hub-gh-sep"></div><button type="button" class="hub-gh-item danger" role="menuitem" data-gh-logout-active="1"><span>${esc(azuT('hub.core.gh_logout_active', { user: activeUname }, '登出 @{user}'))}</span></button>` : '');
    menu.querySelectorAll('[data-gh-switch-user]').forEach((btn) => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const target = btn.dataset.ghSwitchUser || '';
        if (!target) { closeGhMenu(); return; }
        if (btn.classList.contains('active')) {
          openGhAccountCtxMenu(ev, target, true, btn.closest('.hub-gh-acc-row') || btn);
          return;
        }
        switchHubGhAccount(target);
      };
      btn.addEventListener('contextmenu', (ev) => {
        const target = btn.dataset.ghSwitchUser || '';
        if (!target) return;
        openGhAccountCtxMenu(ev, target, btn.classList.contains('active'));
      });
    });
    menu.querySelectorAll('[data-gh-more-user]').forEach((btn) => {
      btn.onclick = (ev) => {
        const target = btn.dataset.ghMoreUser || '';
        if (!target) return;
        openGhAccountCtxMenu(ev, target, btn.dataset.ghMoreActive === '1', btn.closest('.hub-gh-acc-row') || btn);
      };
    });
    const mgrBtn = menu.querySelector('[data-gh-manage-modal]');
    if (mgrBtn) mgrBtn.onclick = (ev) => { ev.stopPropagation(); openHubGhManager(false, curInitStatus); };
    const addAccBtn = menu.querySelector('[data-gh-add-account]');
    if (addAccBtn) addAccBtn.onclick = (ev) => { ev.stopPropagation(); openHubGhManager(true, curInitStatus); };
    const setupGitBtn = menu.querySelector('[data-gh-setup-git]');
    if (setupGitBtn) {
      setupGitBtn.onclick = async (ev) => {
        ev.stopPropagation();
        setupGitBtn.disabled = true;
        try {
          const res = await api('/api/hub/gh-setup-git', 'POST', {});
          if (res && res.ok) {
            toastGh(azuT('hub.core.gh_setup_git_ok', '已啟用 Git 推送憑證同步（HTTPS）'));
            await window.refreshHubGhUserPill(true);
          } else {
            toastGh((res && res.error) || azuT('hub.core.gh_setup_git_failed', '啟用 Git 推送憑證同步失敗'), true);
          }
        } catch (err) {
          toastGh((err && err.message) || azuT('hub.core.gh_setup_git_failed', '啟用 Git 推送憑證同步失敗'), true);
        } finally {
          setupGitBtn.disabled = false;
          closeGhMenu();
        }
      };
    }
    const logoutActiveBtn = menu.querySelector('[data-gh-logout-active]');
    if (logoutActiveBtn && activeUname) {
      logoutActiveBtn.onclick = (ev) => {
        ev.stopPropagation();
        logoutHubGhAccount(activeUname);
      };
    }
    if (window.azuApplyI18n) window.azuApplyI18n(menu);
  }
  window.refreshHubGhUserPill = async function refreshHubGhUserPill(force = false) {
    const pill = document.getElementById('hub-gh-user-pill');
    const menu = document.getElementById('hub-gh-user-menu');
    if (!pill) return;
    try {
      const r = await fetch(force ? '/api/hub/gh-user?force=1' : '/api/hub/gh-user', { cache: 'no-store' });
      const d = r.ok ? await r.json() : null;
      if (!d) {
        pill.style.display = 'none';
        closeGhMenu();
        return null;
      }
      if (!d.authenticated || !d.user) {
        pill.innerHTML = `<span>${esc(azuT('hub.core.gh_not_logged_in', 'GitHub 未登入'))}</span>`;
        pill.className = 'azu-pill warn';
        pill.style.display = 'inline-flex';
        pill.title = azuT('hub.core.gh_not_logged_in_tip', '點擊開啟 GitHub 帳號與 CLI 管理視窗進行登入');
        closeGhMenu();
        pill.onclick = (ev) => {
          ev.stopPropagation();
          openHubGhManager(false, { gh_available: d.gh_available !== false, authenticated: false, active_user: '', accounts: [] });
        };
        return d;
      }
      pill.className = 'azu-pill ok';
      const badgeHtml = typeof window.azuRenderGhUserBadge === 'function' ? window.azuRenderGhUserBadge(d.user, 18) : ('@' + esc(d.user));
      const accCount = Array.isArray(d.accounts) ? d.accounts.length : 1;
      pill.innerHTML = badgeHtml + '<span style="font-size:10px;opacity:.75;margin-left:1px;">▾</span>';
      pill.style.display = 'inline-flex';
      pill.title = accCount > 1 ? azuT('hub.core.gh_pill_multi_tip', { user: d.user, count: accCount }, '@{user} — GitHub CLI（點擊切換帳號，共 {count} 個）') : `@${d.user} — GitHub CLI`;
      renderGhMenu(d);
      if (menu && typeof window.azuRegisterPopover === 'function') {
        window.azuRegisterPopover(menu, closeGhMenu);
      }
      pill.onclick = (ev) => {
        ev.stopPropagation();
        if (!menu) { if (typeof openTool === 'function') openTool('git-workbench', 'tab=github'); return; }
        const openNow = !menu.classList.contains('open');
        if (openNow && typeof window.azuCloseAllPopovers === 'function') {
          window.azuCloseAllPopovers(menu);
        }
        menu.classList.toggle('open', openNow);
        pill.setAttribute('aria-expanded', openNow ? 'true' : 'false');
      };
      if (!_ghBound) {
        _ghBound = true;
        document.addEventListener('click', (ev) => {
          const ctx = document.getElementById('hub-gh-ctx-menu');
          if (ctx && !ctx.contains(ev.target)) closeGhCtxMenu();
          const wrap = document.getElementById('hub-gh-wrap');
          if (wrap && !wrap.contains(ev.target) && (!ctx || !ctx.contains(ev.target))) closeGhMenu();
        });
        document.addEventListener('keydown', (ev) => {
          if (ev.key === 'Escape') closeGhMenu();
        });
        window.addEventListener('blur', closeGhCtxMenu);
      }
      return d;
    } catch (_) {
      return null;
    }
  };
})();

(function initHubOnboardingCard() {
  const card = document.getElementById('hub-onboarding-card');
  if (!card) return;
  const DISMISS_KEY = 'azu_hub_onboard_dismissed';
  window.showHubOnboardingCard = function showHubOnboardingCard(shouldShow) {
    if (!shouldShow) {
      card.style.display = 'none';
      return;
    }
    let dismissed = false;
    try { dismissed = localStorage.getItem(DISMISS_KEY) === '1'; } catch {}
    card.style.display = dismissed ? 'none' : '';
  };
  const dismissBtn = document.getElementById('hub-onboard-dismiss-btn');
  if (dismissBtn) {
    dismissBtn.addEventListener('click', () => {
      try { localStorage.setItem(DISMISS_KEY, '1'); } catch {}
      card.style.display = 'none';
    });
  }
  const s1 = document.getElementById('hub-onboard-step1-btn');
  if (s1) s1.addEventListener('click', () => { if (typeof openTool === 'function') openTool('wizard'); });
  const s2 = document.getElementById('hub-onboard-step2-btn');
  if (s2) s2.addEventListener('click', () => { if (typeof switchHubTab === 'function') switchHubTab('health'); });
  const s3 = document.getElementById('hub-onboard-step3-btn');
  if (s3) s3.addEventListener('click', () => { const btn = document.getElementById('hub-scenario-btn'); if (btn) btn.click(); });
  const coreBtn = document.getElementById('hub-onboard-core-btn');
  if (coreBtn) {
    coreBtn.addEventListener('click', () => {
      hub.activeToolCat = 'core';
      hub.catFocusKey = 'core';
      hub.focusedGroupKey = '';
      if (typeof renderHomeGrids === 'function') renderHomeGrids();
    });
  }
})();
