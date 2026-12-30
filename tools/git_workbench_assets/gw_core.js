// Git Workbench — core helpers, state, commit graph, changes/branches/tags/stash/backups
const $ = (id) => document.getElementById(id);
const esc = (s) => window.azuEsc ? window.azuEsc(s) : String(s == null ? '' : s);
const toast = (msg, err) => { if (window.azuToast) window.azuToast(msg, !!err); };
const termState = { lastSeq: 0, count: 0, history: [], histIdx: -1, syncing: false };
const api = async (url, body) => {
  try {
    return await window.azuApiJson(url, body);
  } finally {
    if (!url.includes('/term-')) syncTermLog();
  }
};
const confirmDialog = (msg, opts) => (typeof window.azuConfirm === 'function' ? window.azuConfirm(msg, opts) : Promise.resolve(window.confirm(msg)));
const promptDialog = (msg, defVal, opts) => (typeof window.azuPrompt === 'function' ? window.azuPrompt(msg, defVal || '', opts) : Promise.resolve(window.prompt(msg, defVal || '')));

function withBtnBusy(btn, busyText, fn) {
  return window.azuWithBtnBusy(btn, busyText, fn);
}

function classifyPrCheck(c) {
  const raw = String((c && (c.conclusion || c.state || c.status)) || '').toUpperCase();
  const name = (c && (c.name || c.context)) || 'Check';
  if (raw === 'SUCCESS' || raw === 'NEUTRAL' || raw === 'SKIPPED') return { bucket: 'pass', cls: 'ok', label: raw, name };
  if (raw === 'FAILURE' || raw === 'ERROR' || raw === 'TIMED_OUT' || raw === 'CANCELLED' || raw === 'ACTION_REQUIRED' || raw === 'STARTUP_FAILURE') {
    return { bucket: 'fail', cls: 'warn', label: raw, name };
  }
  return { bucket: 'pending', cls: 'info', label: raw || 'PENDING', name };
}

function summarizePrChecks(rollup) {
  const list = Array.isArray(rollup) ? rollup : [];
  let pass = 0, fail = 0, pending = 0;
  const tipLines = [];
  for (const c of list) {
    const info = classifyPrCheck(c);
    if (info.bucket === 'pass') pass++;
    else if (info.bucket === 'fail') fail++;
    else pending++;
    tipLines.push(info.name + ': ' + info.label);
  }
  const total = list.length;
  if (!total) return { total: 0, pass: 0, fail: 0, pending: 0, cls: '', label: '', html: '' };
  let cls = 'ok', text = ['檢查通過', pass + '/' + total].join(' ');
  if (fail > 0) { cls = 'warn'; text = ['檢查失敗', fail + '/' + total].join(' '); }
  else if (pending > 0) { cls = 'info'; text = ['檢查中…', pass + '/' + total].join(' '); }
  return {
    total,
    pass,
    fail,
    pending,
    cls,
    label: text,
    html: `<span class="azu-pill ${cls}" style="font-size:10px;" title="${esc(tipLines.join('\n'))}">${esc(text)}</span>`,
  };
}
const savedView = (() => { try { const v = localStorage.getItem('azu_gw_changes_view'); return (v === 'flat' || v === 'tree' || v === 'explorer') ? v : 'flat'; } catch (_) { return 'flat'; } })();
const state = { data: null, selectedCommit: '', selectedCommitFiles: 0, selectedChangePath: '', selectedChangePaths: new Set(), activeTab: 'changes', jumpBackCtx: null, returnToGraphCtx: null, graphLayout: null, commits: [], commitsHasMore: false, commitsLoading: false, commitBranch: '', commitQuery: '', commitAuthor: '', commitPath: '', commitReqId: 0, commitSearchTimer: null, changesViewMode: savedView, collapsedDirs: new Set(), repoTreeFiles: null, repoTreeRoot: '', pendingPartialRevert: null, ghDetailCache: new Map(), ghDetailReqId: 0, tagRemoteLoaded: false, ruleTreeMode: 'gitignore', ruleTreeEdMode: 'blocks', ruleTreeFilter: 'all', ruleTreeSearch: '', ruleTreeData: null, ruleTreeDirty: true, ruleTreeCollapsed: new Set(), ruleSavedText: '', ruleDraftText: '', ruleHighlightPat: '', ruleSelectedPath: '', rulePreviewTimer: null, ruleUndoStack: [], ruleRedoStack: [], ruleRawSnapTimer: null, ruleRawSnapBase: null, ruleHoverExpandTimer: null, ruleBlockFilter: 'all', ruleCollapsedGroups: new Set(), ruleDragLine: -1, ruleDragType: '', ruleDragGrpStart: -1, ruleDragGrpEnd: -1 };
const GRAPH_COLORS = ['#38bdf8', '#a78bfa', '#34d399', '#fbbf24', '#f472b6', '#fb923c', '#2dd4bf', '#818cf8'];
const ROW_H = 54;
const LANE_W = 16;

const _COMMIT_ACTION_BTN_IDS = ['revertCommitBtn', 'branchFromCommitBtn', 'tagFromCommitBtn', 'cherryPickBtn', 'resetCommitBtn', 'exportCommitPatchBtn', 'gwCopyCommitShaBtn'];
function setCommitActionBtnsEnabled(enabled) {
  _COMMIT_ACTION_BTN_IDS.forEach(id => { if ($(id)) $(id).disabled = !enabled; });
}
function syncSelectedCommitUi(sha) {
  const s = String(sha || '').trim();
  setCommitActionBtnsEnabled(Boolean(s));
  const ghBtn = $('openCommitGhBtn');
  if (ghBtn) {
    if (state.githubUrl && s) {
      ghBtn.href = state.githubUrl + '/commit/' + encodeURIComponent(s);
      ghBtn.style.display = '';
    } else {
      ghBtn.style.display = 'none';
    }
  }
}
function syncJumpBackBtn() {
  const btn = $('gwJumpBackBtn');
  if (!btn) return;
  const ctx = state.jumpBackCtx;
  if (ctx && state.activeTab === 'commits') {
    btn.textContent = `← 返回 ${ctx.label || '跳轉前'}`;
    btn.style.display = '';
  } else {
    btn.style.display = 'none';
  }
}

function syncReturnToGraphBtns() {
  const ctx = state.returnToGraphCtx;
  const brBtn = $('gwBranchReturnGraphBtn');
  if (brBtn) brBtn.style.display = (ctx && ctx.targetTab === 'branches' && state.activeTab === 'branches') ? '' : 'none';
  const tagBtn = $('gwTagReturnGraphBtn');
  if (tagBtn) tagBtn.style.display = (ctx && ctx.targetTab === 'tags' && state.activeTab === 'tags') ? '' : 'none';
}

function switchTab(tab) {
  if (tab !== 'commits' && state.jumpBackCtx) {
    state.jumpBackCtx = null;
  }
  if (state.returnToGraphCtx && state.returnToGraphCtx.targetTab !== tab) {
    state.returnToGraphCtx = null;
  }
  state.activeTab = tab; syncChangesFloatBar();
  syncJumpBackBtn();
  syncReturnToGraphBtns();
  document.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('primary', b.dataset.tab === tab));
  document.querySelectorAll('.gw-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + tab));
  if (tab === 'commits') {
    if (state.graphLayout) requestAnimationFrame(() => drawCommitGraph(state.graphLayout));
    if (!state.ghLoaded && typeof loadGithubOverview === 'function') loadGithubOverview({ silent: true });
  }
  if (tab === 'github') {
    if (!state.ghLoaded) loadGithubOverview();
    if (typeof syncGhLayoutForTerminal === 'function') syncGhLayoutForTerminal($('gwTermDrawer').classList.contains('open'));
  } else if (tab === 'tags') {
    if (typeof loadTagRemoteStatus === 'function') loadTagRemoteStatus();
  } else if (tab === 'rules') {
    if (typeof loadRuleTree === 'function' && (!state.ruleTreeData || state.ruleTreeDirty)) loadRuleTree();
  }
  if (typeof ghCiAutoPoll !== 'undefined') ghCiAutoPoll.sync();
}

function renderDiffViewer(container, resp, emptyMsg, extraOpts) {
  if (!container) return;
  const files = resp && Array.isArray(resp.file_diffs) ? resp.file_diffs : [];
  if (window.AzuDiffUI && typeof window.AzuDiffUI.renderFileDiffs === 'function' && files.length) {
    window.AzuDiffUI.renderFileDiffs(container, files, Object.assign({
      fillHeight: true,
      emptyText: emptyMsg || '無差異內容',
      oldLabel: '變更前（舊）',
      newLabel: '變更後（新）',
    }, extraOpts || {}));
    return;
  }
  if (extraOpts && extraOpts.toolbarTarget) extraOpts.toolbarTarget.innerHTML = '';
  const raw = (resp && resp.diff) ? String(resp.diff) : '';
  container.innerHTML = raw
    ? `<div class="gw-diff-fallback">${esc(raw)}</div>`
    : `<div class="gw-diff-placeholder">${esc(emptyMsg || '無差異內容')}</div>`;
}

function computeCommitGraph(commits) {
  const activeLanes = [];
  const nodes = [];
  const indexByHash = new Map();
  commits.forEach((c, idx) => indexByHash.set(c.hash, idx));

  commits.forEach((c, row) => {
    let lane = activeLanes.indexOf(c.hash);
    if (lane === -1) {
      lane = activeLanes.indexOf(null);
      if (lane === -1) {
        lane = activeLanes.length;
        activeLanes.push(c.hash);
      } else {
        activeLanes[lane] = c.hash;
      }
    }
    const laneSnapshot = activeLanes.slice();
    const parents = Array.isArray(c.parents) ? c.parents : [];
    const edges = [];

    if (!parents.length) {
      activeLanes[lane] = null;
    } else {
      const firstP = parents[0];
      const existingFirst = activeLanes.indexOf(firstP);
      if (existingFirst !== -1 && existingFirst !== lane) {
        activeLanes[lane] = null;
        edges.push({ fromLane: lane, toLane: existingFirst, toHash: firstP, colorLane: lane });
      } else {
        activeLanes[lane] = firstP;
        edges.push({ fromLane: lane, toLane: lane, toHash: firstP, colorLane: lane });
      }
      for (let k = 1; k < parents.length; k++) {
        const pHash = parents[k];
        let pLane = activeLanes.indexOf(pHash);
        if (pLane === -1) {
          pLane = activeLanes.indexOf(null);
          if (pLane === -1) {
            pLane = activeLanes.length;
            activeLanes.push(pHash);
          } else {
            activeLanes[pLane] = pHash;
          }
        }
        edges.push({ fromLane: lane, toLane: pLane, toHash: pHash, colorLane: pLane });
      }
    }
    while (activeLanes.length && activeLanes[activeLanes.length - 1] === null) activeLanes.pop();
    nodes.push({ commit: c, row, lane, edges, activeAfter: activeLanes.slice(), activeBefore: laneSnapshot });
  });

  let maxLane = 0;
  nodes.forEach(n => {
    if (n.lane > maxLane) maxLane = n.lane;
    n.edges.forEach(e => { if (e.toLane > maxLane) maxLane = e.toLane; });
    n.activeAfter.forEach((h, i) => { if (h && i > maxLane) maxLane = i; });
  });
  const graphWidth = Math.max(36, (maxLane + 1) * LANE_W + 18);
  return { nodes, indexByHash, maxLane, graphWidth };
}

let _commitGraphRo = null;
function _ensureCommitGraphResizeObserver() {
  const listEl = $('commitList');
  if (!listEl || _commitGraphRo || typeof ResizeObserver !== 'function') return;
  let rafId = 0;
  _commitGraphRo = new ResizeObserver(() => {
    if (rafId) cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      if (state.graphLayout) drawCommitGraph(state.graphLayout);
    });
  });
  _commitGraphRo.observe(listEl);
}


const _seenCommitAuthorsByRepo = new Map();
function syncCommitAuthorOptions(commits) {
  const dl = $('commitAuthorList');
  if (!dl) return;
  const repoKey = ($('targetDir') && $('targetDir').value.trim()) || '_default';
  let counts = _seenCommitAuthorsByRepo.get(repoKey);
  if (!counts) {
    counts = new Map();
    _seenCommitAuthorsByRepo.set(repoKey, counts);
  }
  (commits || []).forEach(c => {
    const name = String((c && c.author) || '').trim();
    if (name) counts.set(name, (counts.get(name) || 0) + 1);
  });
  const selfName = String((state.status && (state.status.git_user_name || state.status.user_name)) || '').trim();
  const ordered = Array.from(counts.keys()).sort((a, b) => {
    if (selfName && a === selfName) return -1;
    if (selfName && b === selfName) return 1;
    return (counts.get(b) || 0) - (counts.get(a) || 0) || a.localeCompare(b);
  });
  if (selfName && !counts.has(selfName)) ordered.unshift(selfName);
  dl.innerHTML = ordered.map(name => `<option value="${esc(name)}"></option>`).join('');
}

function drawCommitGraph(layout) {
  const canvas = $('commitGraphCanvas');
  if (!canvas || !layout) return;
  const nodes = layout.nodes || [];
  const listEl = $('commitList');
  const rowEls = listEl ? Array.from(listEl.querySelectorAll('.gw-commit-row')) : [];
  const rowCenters = nodes.map((_, idx) => {
    const el = rowEls[idx];
    if (el && el.offsetHeight > 0) return el.offsetTop + el.offsetHeight / 2;
    return idx * ROW_H + ROW_H / 2;
  });
  const measuredH = listEl ? listEl.scrollHeight : 0;
  const totalH = Math.max(ROW_H, measuredH || nodes.length * ROW_H);
  const w = layout.graphWidth;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(totalH * dpr);
  canvas.style.width = w + 'px';
  canvas.style.height = totalH + 'px';

  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, totalH);
  ctx.lineCap = 'round';

  const laneX = (l) => 14 + l * LANE_W;
  const rowY = (r) => (r >= 0 && r < rowCenters.length ? rowCenters[r] : (r * ROW_H + ROW_H / 2));
  const colorOf = (l) => GRAPH_COLORS[l % GRAPH_COLORS.length];

  // Draw pass-through vertical rails & parent curves
  nodes.forEach((n, row) => {
    const y1 = rowY(row);
    const yNext = rowY(row + 1);
    // Pass-through rails continuing down
    n.activeAfter.forEach((h, l) => {
      if (!h || l === n.lane) return;
      const wasActive = n.activeBefore[l] === h;
      if (!wasActive) return;
      ctx.strokeStyle = colorOf(l);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(laneX(l), y1);
      ctx.lineTo(laneX(l), Math.min(totalH, yNext));
      ctx.stroke();
    });
    // Outgoing edges from this commit to its parents
    n.edges.forEach(e => {
      const x1 = laneX(e.fromLane);
      const x2 = laneX(e.toLane);
      const targetRow = layout.indexByHash.has(e.toHash) ? layout.indexByHash.get(e.toHash) : null;
      const y2 = targetRow !== null ? rowY(targetRow) : Math.min(totalH - 4, y1 + ROW_H * 0.72);
      ctx.strokeStyle = colorOf(e.colorLane);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      if (x1 === x2) {
        ctx.lineTo(x2, y2);
      } else {
        const midY = y1 + Math.min(ROW_H * 0.55, (y2 - y1) * 0.5);
        ctx.bezierCurveTo(x1, midY, x2, midY, x2, y2);
      }
      ctx.stroke();
    });
  });

  // Draw commit dots on top
  nodes.forEach((n, row) => {
    const x = laneX(n.lane);
    const y = rowY(row);
    const col = colorOf(n.lane);
    const isSelected = n.commit.hash === state.selectedCommit;
    if (n.commit.is_head || isSelected) {
      ctx.beginPath();
      ctx.arc(x, y, 7.5, 0, Math.PI * 2);
      ctx.fillStyle = n.commit.is_head ? 'rgba(52, 211, 153, 0.28)' : 'rgba(56, 189, 248, 0.28)';
      ctx.fill();
    }
    ctx.beginPath();
    ctx.arc(x, y, n.commit.is_head ? 4.5 : 3.8, 0, Math.PI * 2);
    ctx.fillStyle = n.commit.is_head ? '#34d399' : col;
    ctx.fill();
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = getComputedStyle(document.body).getPropertyValue('--panel').trim() || '#0f172a';
    ctx.stroke();
  });
}

function syncCommitLoadMoreUi() {
  const wrap = $('commitLoadMoreWrap');
  const btn = $('commitLoadMoreBtn');
  const hint = $('commitLoadHint');
  const badge = $('commitCountBadge');
  const cnt = (state.commits || []).length;
  if (badge) badge.textContent = state.commitsHasMore ? `${cnt}+` : String(cnt);
  if (!wrap) return;
  if (state.commitsHasMore) {
    wrap.style.display = '';
    if (btn) {
      btn.style.display = '';
      btn.disabled = !!state.commitsLoading;
      btn.textContent = state.commitsLoading ? '載入中…' : '載入更多紀錄';
    }
    if (hint) hint.textContent = `已載入 ${cnt} 筆`;
  } else if (cnt > 60) {
    wrap.style.display = '';
    if (btn) btn.style.display = 'none';
    if (hint) hint.textContent = `已載入全部 ${cnt} 筆`;
  } else {
    wrap.style.display = 'none';
  }
}

let _commitBranchPicker = null;
function _ensureCommitBranchPicker() {
  if (_commitBranchPicker) return _commitBranchPicker;
  const wrap = $('commitBranchPickerWrap');
  const trigger = $('commitBranchPickerBtn');
  const listEl = $('commitBranchPickerList');
  const sel = $('commitBranchSel');
  if (wrap && trigger && listEl && typeof window.azuBindSearchPicker === 'function') {
    _commitBranchPicker = window.azuBindSearchPicker({
      wrap,
      trigger,
      labelEl: $('commitBranchPickerLbl'),
      searchInput: $('commitBranchPickerSearch'),
      listEl,
      backingSelect: sel,
      onSelect: () => {
        if (sel && typeof sel.onchange === 'function') sel.onchange();
      },
    });
  }
  return _commitBranchPicker;
}

function syncCommitBranchOptions(branches) {
  const sel = $('commitBranchSel');
  if (!sel) return;
  const prev = state.commitBranch || '';
  const brList = Array.isArray(branches) ? branches : [];
  const validVals = new Set(['', 'HEAD', ...brList.map(b => b.name)]);
  const nextVal = validVals.has(prev) ? prev : '';
  if (!nextVal) state.commitBranch = '';
  const picker = _ensureCommitBranchPicker();
  if (picker) {
    const items = [
      { value: '', label: '所有分支', group: '快捷篩選' },
      { value: 'HEAD', label: '目前分支 (HEAD)', group: '快捷篩選' },
      ...brList.map(b => ({
        value: b.name,
        label: b.name,
        group: '本地分支',
        badge: b.current ? '目前' : '',
        optionLabel: b.name + (b.current ? ' *' : ''),
      })),
    ];
    picker.setItems(items, nextVal);
  } else {
    const opts = [
      `<option value="">所有分支</option>`,
      `<option value="HEAD">目前分支 (HEAD)</option>`,
      ...brList.map(b => `<option value="${esc(b.name)}">${esc(b.name)}${b.current ? ' *' : ''}</option>`),
    ];
    sel.innerHTML = opts.join('');
    sel.value = nextVal;
  }
  const clr = $('commitFilterClearBtn');
  if (clr) clr.style.display = (state.commitBranch || state.commitQuery || state.commitAuthor || state.commitPath) ? '' : 'none';
}

async function fetchCommitsPage(append) {
  if (append && (state.commitsLoading || !state.commitsHasMore)) return;
  const reqId = ++state.commitReqId;
  state.commitsLoading = true;
  syncCommitLoadMoreUi();
  const skip = append ? (state.commits || []).length : 0;
  try {
    const res = await api('/api/git-wb/commits', {
      target_dir: $('targetDir').value.trim(),
      skip,
      limit: 60,
      branch: state.commitBranch || '',
      query: state.commitQuery || '',
      author: state.commitAuthor || '',
      path: state.commitPath || '',
    });
    if (reqId !== state.commitReqId) return;
    const incoming = Array.isArray(res.commits) ? res.commits : [];
    if (append) {
      const seen = new Set((state.commits || []).map(c => c.hash));
      state.commits = (state.commits || []).concat(incoming.filter(c => !seen.has(c.hash)));
    } else {
      state.commits = incoming;
    }
    state.commitsHasMore = Boolean(res.has_more);
    renderCommitTree(state.commits);
  } catch (err) {
    if (reqId === state.commitReqId) toast(err.message || '載入 Commit 紀錄失敗', true);
  } finally {
    if (reqId === state.commitReqId) {
      state.commitsLoading = false;
      syncCommitLoadMoreUi();
    }
  }
}

function buildCommitGhAnnotations() {
  const map = new Map();
  const gh = state.ghData;
  if (!gh) return map;
  const ensure = (sha) => {
    const key = String(sha || '').trim().toLowerCase();
    if (!key) return null;
    let slot = map.get(key);
    if (!slot) {
      slot = { releases: [], prs: [], run: null };
      map.set(key, slot);
    }
    return slot;
  };
  (Array.isArray(gh.releases) ? gh.releases : []).forEach(rel => {
    const slot = ensure(rel && rel.target_sha);
    if (slot) slot.releases.push(rel);
  });
  (Array.isArray(gh.prs) ? gh.prs : []).forEach(pr => {
    const slot = ensure(pr && pr.headRefOid);
    if (slot) slot.prs.push(pr);
  });
  (Array.isArray(gh.runs) ? gh.runs : []).forEach(run => {
    const slot = ensure(run && run.headSha);
    if (slot && !slot.run) slot.run = run;
  });
  return map;
}

function buildCommitRowBadges(c, ann) {
  const parts = [];
  const publishedRelTags = new Set();
  if (ann && ann.releases && ann.releases.length) {
    ann.releases.slice(0, 2).forEach(rel => {
      const tag = String(rel.tagName || '').trim();
      if (!tag) return;
      const isDraft = Boolean(rel.isDraft);
      if (!isDraft) publishedRelTags.add(tag);
      const cls = isDraft ? 'release-draft' : 'release';
      const lbl = isDraft ? `Draft ${tag}` : `Rel ${tag}`;
      const tip = isDraft ? `點擊預覽草稿 Release ${tag}` : `點擊預覽 Release ${tag}`;
      parts.push(`<button type="button" class="gw-ref gw-ref-btn ${cls}" data-ref-kind="release" data-ref-val="${esc(tag)}" data-ref-title="Release ${esc(tag)}" data-ref-url="${esc(rel.url || '')}" data-ref-sha="${esc(c.hash)}" title="${esc(tip)}">${esc(lbl)}</button>`);
    });
  }
  if (ann && ann.prs && ann.prs.length) {
    ann.prs.slice(0, 2).forEach(pr => {
      const num = String(pr.number || '').trim();
      if (!num) return;
      const cls = pr.isDraft ? 'pr-draft' : 'pr';
      const title = `#${num} ${pr.title || ''}`.trim();
      parts.push(`<button type="button" class="gw-ref gw-ref-btn ${cls}" data-ref-kind="pr" data-ref-val="${esc(num)}" data-ref-title="${esc(title)}" data-ref-url="${esc(pr.url || '')}" data-ref-sha="${esc(c.hash)}" title="${esc(`點擊預覽 PR ${title}`)}">PR #${esc(num)}</button>`);
    });
  }
  let localCount = 0;
  (c.ref_badges || []).forEach(b => {
    if (localCount >= 3) return;
    const kind = String(b.kind || 'branch');
    const lbl = String(b.label || '').trim();
    if (!lbl) return;
    if (kind === 'tag') {
      const tagName = lbl.replace(/^tag:\s*/i, '').trim();
      if (publishedRelTags.has(tagName)) return;
      localCount += 1;
      parts.push(`<button type="button" class="gw-ref gw-ref-btn tag" data-ref-kind="tag" data-ref-val="${esc(tagName)}" data-ref-sha="${esc(c.hash)}" title="${esc(`前往 Tag 管理檢視 ${tagName}`)}">${esc(lbl)}</button>`);
    } else if (kind === 'head' || kind === 'branch') {
      const brName = lbl.replace(/^HEAD\s*->\s*/i, '').trim();
      localCount += 1;
      parts.push(`<button type="button" class="gw-ref gw-ref-btn ${esc(kind)}" data-ref-kind="branch" data-ref-val="${esc(brName)}" data-ref-sha="${esc(c.hash)}" title="${esc(`前往分支管理檢視 ${brName}`)}">${esc(lbl)}</button>`);
    } else {
      localCount += 1;
      parts.push(`<span class="gw-ref ${esc(kind)}">${esc(lbl)}</span>`);
    }
  });
  if (ann && ann.run && ann.run.databaseId) {
    const run = ann.run;
    const conc = String(run.conclusion || '').toLowerCase();
    const st = String(run.status || '').toLowerCase();
    let ciCls = 'ci-run', ciTxt = '● CI';
    if (conc === 'success') { ciCls = 'ci-ok'; ciTxt = '✓ CI'; }
    else if (conc === 'failure' || conc === 'timed_out' || conc === 'cancelled') { ciCls = 'ci-fail'; ciTxt = '✕ CI'; }
    else if (st === 'completed' && conc) { ciCls = 'ci-ok'; ciTxt = '✓ CI'; }
    const runTitle = String(run.displayTitle || run.workflowName || `Run #${run.databaseId}`);
    parts.push(`<button type="button" class="gw-ref gw-ref-btn ${ciCls}" data-ref-kind="run" data-ref-val="${esc(run.databaseId)}" data-ref-title="${esc(runTitle)}" data-ref-url="${esc(run.url || '')}" data-ref-sha="${esc(c.hash)}" title="${esc(`點擊預覽 Actions Run：${runTitle}`)}">${ciTxt}</button>`);
  }
  return parts.join('');
}

function bindCommitTreeRefBadges() {
  const list = $('commitList');
  if (!list || list.dataset.gwRefBound === '1') return;
  list.dataset.gwRefBound = '1';
  list.addEventListener('click', (e) => {
    const btn = e.target && e.target.closest ? e.target.closest('[data-ref-kind]') : null;
    if (!btn || !list.contains(btn)) return;
    e.preventDefault();
    e.stopPropagation();
    const kind = btn.dataset.refKind || '';
    const val = btn.dataset.refVal || '';
    const sha = btn.dataset.refSha || '';
    if (!kind || !val) return;
    if (kind === 'release' || kind === 'pr' || kind === 'run') {
      if (typeof openGhItemDetail === 'function') {
        openGhItemDetail(kind, val, btn.dataset.refTitle || val, '', btn.dataset.refUrl || '');
      }
      return;
    }
    if (kind === 'tag') {
      state.returnToGraphCtx = { sha, targetTab: 'tags' };
      switchTab('tags');
      const matchedTag = (state.tags || []).find(t => t.name === val);
      const syncState = (matchedTag && matchedTag.sync) || 'local';
      loadTagDetail(val, syncState);
      requestAnimationFrame(() => {
        const tagRow = $('tagList')?.querySelector(`[data-tag-row="${CSS.escape(val)}"]`);
        if (tagRow) {
          if (typeof window.azuScrollCardIntoView === 'function') {
            window.azuScrollCardIntoView(null, tagRow, { align: 'center', padTop: 12, sync: true });
          } else {
            tagRow.scrollIntoView({ block: 'center', behavior: 'smooth' });
          }
        }
      });
      return;
    }
    if (kind === 'branch') {
      state.returnToGraphCtx = { sha, targetTab: 'branches' };
      switchTab('branches');
      requestAnimationFrame(() => {
        const card = $('branchList')?.querySelector(`[data-branch-card="${CSS.escape(val)}"]`);
        if (card) {
          if (typeof window.azuScrollCardIntoView === 'function') {
            window.azuScrollCardIntoView(null, card, { align: 'center', padTop: 12, sync: true });
          } else {
            card.scrollIntoView({ block: 'center', behavior: 'smooth' });
          }
          card.classList.remove('gw-jump-flash');
          void card.offsetWidth;
          card.classList.add('gw-jump-flash');
          setTimeout(() => card.classList.remove('gw-jump-flash'), 1800);
        }
      });
    }
  });
}

window.gwRefreshCommitBadges = () => {
  if (!state.commits || !state.commits.length) return;
  const scroller = $('commitGraphScroll');
  const prevTop = scroller ? scroller.scrollTop : 0;
  renderCommitTree(state.commits);
  if (scroller) scroller.scrollTop = prevTop;
};

function renderCommitTree(commits) {
  state.commits = Array.isArray(commits) ? commits : [];
  syncCommitLoadMoreUi();
  if (state.selectedCommit && !state.commits.some(c => c.hash === state.selectedCommit)) {
    state.selectedCommit = '';
    state.selectedCommitFiles = 0;
    syncSelectedCommitUi('');
  }
  if (!state.commits.length) {
    state.graphLayout = null;
    const canvas = $('commitGraphCanvas');
    if (canvas) { canvas.width = 0; canvas.height = 0; canvas.style.width = '0px'; canvas.style.height = '0px'; }
    const emptyText = (state.commitBranch || state.commitQuery || state.commitAuthor || state.commitPath) ? '沒有符合篩選條件的 Commit 紀錄。' : '尚無 Commit 紀錄。';
    $('commitList').innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);font-size:12px;">${esc(emptyText)}</div>`;
    return;
  }
  const layout = computeCommitGraph(commits);
  state.graphLayout = layout;
  const padL = layout.graphWidth + 4;
  const ghAnnMap = buildCommitGhAnnotations();
  $('commitList').innerHTML = layout.nodes.map(({ commit: c }) => {
    const badges = buildCommitRowBadges(c, ghAnnMap.get(String(c.hash || '').toLowerCase()) || null);
    return `<div class="gw-commit-row${c.hash === state.selectedCommit ? ' active' : ''}" style="padding-left:${padL}px;" data-commit="${esc(c.hash)}">
      <div class="gw-commit-top">
        ${badges}
        <span class="gw-commit-subj" title="${esc(c.subject)}">${esc(c.subject)}</span>
      </div>
      <div class="gw-commit-meta">${esc(c.short)} · ${esc(c.author)} · ${esc(c.date)}</div>
    </div>`;
  }).join('');

  syncCommitAuthorOptions(commits);
  drawCommitGraph(layout);
  _ensureCommitGraphResizeObserver();
  bindCommitTreeRefBadges();

  $('commitList').querySelectorAll('[data-commit]').forEach(row => {
    row.onclick = async (e) => {
      if (e && e.target && e.target.closest && e.target.closest('[data-ref-kind]')) return;
      if (state.selectedCommit === row.dataset.commit) {
        state.selectedCommit = '';
        state.selectedCommitFiles = 0;
        syncSelectedCommitUi('');
        $('commitList').querySelectorAll('[data-commit]').forEach(r => r.classList.remove('active'));
        $('commitDiff').innerHTML = '<div class="gw-diff-placeholder">點選左側 Commit 檢視變更內容。</div>';
        if (state.graphLayout) drawCommitGraph(state.graphLayout);
        return;
      }
      state.selectedCommit = row.dataset.commit;
      syncSelectedCommitUi(state.selectedCommit);
      $('commitList').querySelectorAll('[data-commit]').forEach(r => r.classList.toggle('active', r.dataset.commit === state.selectedCommit));
      if (state.graphLayout) drawCommitGraph(state.graphLayout);
      $('commitDiff').innerHTML = '<div class="gw-diff-placeholder">載入 Commit Diff 中…</div>';
      state.selectedCommitFiles = 0;
      try {

        const r = await api('/api/git-wb/commit-diff', { target_dir: $('targetDir').value.trim(), hash: state.selectedCommit, ignore_ws: localStorage.getItem('azu_gw_diff_ignore_ws') === '1' });
        state.selectedCommitFiles = Array.isArray(r.file_diffs) ? r.file_diffs.length : 0;
        renderDiffViewer($('commitDiff'), r, '此筆 Commit 沒有檔案文字差異。');
      } catch (err) {
        toast(err.message || '載入 Diff 失敗', true);
        $('commitDiff').innerHTML = `<div class="gw-diff-placeholder">${esc(err.message || '載入 Diff 失敗')}</div>`;
      }
    };
  });
}

function _gwBuildTreeNode(paths, opts = {}, fileMap = new Map()) {
  const ignoredFiles = opts.ignoredFiles || new Set();
  const ignoredDirs = opts.ignoredDirs || new Set();
  const trackedSet = opts.trackedSet || new Set();
  const root = { name: '', path: '', dirs: new Map(), files: [], dirtyCount: 0, stagedCount: 0, ignored: false };
  const ensureDir = (dirPath, isIgnored) => {
    const parts = dirPath.split('/').filter(Boolean);
    let cur = root;
    for (let i = 0; i < parts.length; i++) {
      const seg = parts[i];
      const pth = cur.path ? (cur.path + '/' + seg) : seg;
      if (!cur.dirs.has(seg)) {
        cur.dirs.set(seg, { name: seg, path: pth, dirs: new Map(), files: [], dirtyCount: 0, stagedCount: 0, ignored: ignoredDirs.has(pth) });
      }
      cur = cur.dirs.get(seg);
      if (isIgnored && i === parts.length - 1) cur.ignored = true;
    }
  };
  ignoredDirs.forEach(d => ensureDir(d, true));
  paths.forEach(rel => {
    const parts = rel.split('/');
    let cur = root;
    const fInfo = fileMap.get(rel) || null;
    const isDirty = Boolean(fInfo);
    const isStaged = Boolean(fInfo && fInfo.staged);
    if (isDirty) root.dirtyCount++;
    if (isStaged) root.stagedCount++;
    for (let i = 0; i < parts.length - 1; i++) {
      const seg = parts[i];
      const pth = cur.path ? (cur.path + '/' + seg) : seg;
      if (!cur.dirs.has(seg)) cur.dirs.set(seg, { name: seg, path: pth, dirs: new Map(), files: [], dirtyCount: 0, stagedCount: 0, ignored: ignoredDirs.has(pth) });
      cur = cur.dirs.get(seg);
      if (isDirty) cur.dirtyCount++;
      if (isStaged) cur.stagedCount++;
    }
    const isIgn = ignoredFiles.has(rel) || cur.ignored;
    const isTrk = trackedSet.has(rel) || Boolean(fInfo && !fInfo.untracked);
    cur.files.push({ name: parts[parts.length - 1], path: rel, info: fInfo, ignored: isIgn, tracked: isTrk });
  });
  return root;
}

function _gwRenderTreeHtml(node, depth = 0, isExplorer = false) {
  let out = '';
  const dirList = Array.from(node.dirs.values()).sort((a, b) => a.name.localeCompare(b.name));
  dirList.forEach(dir => {
    const collapsed = state.collapsedDirs.has(dir.path);
    const pad = 8 + depth * 14;
    const dotHtml = dir.dirtyCount > 0 ? `<span class="gw-tree-dot" title="${dir.dirtyCount} 個變更"></span><span class="azu-pill warn" style="font-size:10px;padding:0 5px;">${dir.dirtyCount}</span>` : '';
    const ignBadge = dir.ignored ? '<span class="gw-tree-badge is-i" title="已被 .gitignore 忽略">I</span>' : '';
    const dirBtns = [];
    if (dir.dirtyCount > 0) {
      dirBtns.push(`<button type="button" class="azu-btn xs azu-icon-btn" data-stage-dir="${esc(dir.path)}" data-stage-act="stage" title="暫存此資料夾所有變更">+</button>`);
      if (dir.stagedCount > 0) dirBtns.push(`<button type="button" class="azu-btn xs azu-icon-btn" data-stage-dir="${esc(dir.path)}" data-stage-act="unstage" title="取消暫存此資料夾">−</button>`);
      dirBtns.push(`<button type="button" class="azu-btn xs danger azu-icon-btn" data-discard-dir="${esc(dir.path)}" title="備份並捨棄此資料夾所有變更" aria-label="備份並捨棄此資料夾所有變更"><span data-svg="undo"></span></button>`);
    }
    if (!dir.ignored) {
      dirBtns.push(`<button type="button" class="azu-btn xs warn azu-icon-btn" data-ignore-dir="${esc(dir.path)}" title="將此資料夾加入 .gitignore" aria-label="將此資料夾加入 .gitignore"><span data-svg="eyeOff"></span></button>`);
    }
    const dirActs = dirBtns.length ? `<div class="gw-tree-acts">${dirBtns.join('')}</div>` : '';
    out += `<div class="gw-tree-dir${dir.ignored ? ' is-ignored' : ''}" data-dir-toggle="${esc(dir.path)}" style="padding-left:${pad}px;" title="${esc(dir.path)}/${dir.ignored ? '（已被 .gitignore 忽略）' : ''}">
      <div class="gw-tree-left"><span class="gw-tree-chev">${dir.ignored && !dir.dirs.size && !dir.files.length ? '·' : (collapsed ? '▸' : '▾')}</span><span class="gw-tree-name" style="font-weight:600;">${esc(dir.name)}/</span>${dotHtml}${ignBadge}</div>${dirActs}
    </div>`;
    if (!collapsed) out += _gwRenderTreeHtml(dir, depth + 1, isExplorer);
  });
  const fileList = node.files.slice().sort((a, b) => a.name.localeCompare(b.name));
  fileList.forEach(item => {
    const f = item.info;
    const pad = 22 + depth * 14;
    let clsName = '';
    let badge = '';
    let statusTip = item.ignored ? '已被 .gitignore 忽略' : (item.tracked ? '已追蹤（無變更）' : '未追蹤');
    if (item.ignored) {
      clsName = ' is-ignored';
      badge = '<span class="gw-tree-badge is-i" title="已被 .gitignore 忽略">I</span>';
    } else if (f) {
      const codeStr = String(f.code || '');
      if (f.untracked) { clsName = ' is-untracked'; badge = '<span class="gw-tree-badge is-u" title="未追蹤（Untracked）">U</span>'; statusTip = '未追蹤（Untracked）'; }
      else if (codeStr.includes('D')) { clsName = ' is-deleted'; badge = '<span class="gw-tree-badge is-d" title="已刪除（Deleted）">D</span>'; statusTip = '已刪除（Deleted）'; }
      else if (codeStr.includes('A')) { clsName = ' is-untracked'; badge = '<span class="gw-tree-badge is-a" title="已新增（Added）">A</span>'; statusTip = '已新增（Added）'; }
      else { clsName = ' is-modified'; badge = `<span class="gw-tree-badge is-m" title="${f.staged ? '已暫存修改' : '已修改（Modified）'}">M</span>`; statusTip = f.staged ? '已暫存修改' : '已修改（Modified）'; }
    } else if (isExplorer && !item.tracked) {
      clsName = ' is-untracked';
      badge = '<span class="gw-tree-badge is-u" title="未追蹤（Untracked）">U</span>';
    }
    const fBtns = [];
    if (f) {
      fBtns.push(`<button type="button" class="azu-btn xs azu-icon-btn" data-stage-one="${esc(f.path)}" data-stage-act="${f.staged ? 'unstage' : 'stage'}" title="${f.staged ? '取消暫存' : '暫存此檔'}">${f.staged ? '−' : '+'}</button>`);
      if (!f.untracked) fBtns.push(`<button type="button" class="azu-btn xs azu-icon-btn" data-file-history="${esc(f.path)}" title="查看此檔案的 Commit 歷史" aria-label="查看此檔案的 Commit 歷史"><span data-svg="clock"></span></button>`);
      fBtns.push(`<button type="button" class="azu-btn xs danger azu-icon-btn" data-discard="${esc(f.path)}" title="備份並捨棄變更" aria-label="備份並捨棄變更"><span data-svg="undo"></span></button>`);
    }
    if (!item.ignored) {
      fBtns.push(`<button type="button" class="azu-btn xs warn azu-icon-btn" data-ignore="${esc(item.path)}" title="加入 .gitignore" aria-label="加入 .gitignore"><span data-svg="eyeOff"></span></button>`);
    }
    const acts = fBtns.length ? `<div class="gw-tree-acts">${fBtns.join('')}</div>` : '';
    const selChk = f ? `<input type="checkbox" class="gw-chg-sel" data-chg-sel="${esc(item.path)}" ${state.selectedChangePaths.has(item.path) ? 'checked' : ''} style="margin:0 4px 0 0;flex-shrink:0;cursor:pointer;" title="勾選以批次操作" />` : '';
    out += `<div class="gw-tree-file${item.path === state.selectedChangePath ? ' active' : ''}" data-change-path="${esc(item.path)}" style="padding-left:${pad}px;">
      <div class="gw-tree-left">${selChk}${badge}<span class="gw-tree-name${clsName}" title="${esc(item.path)} — ${esc(statusTip)}">${esc(item.name)}</span></div>${acts}
    </div>`;
  });
  return out;
}

function _gwRenderFlatRow(f, isStaged) {
  const rawCode = String(f.code || '');
  const isConflict = /^(UU|AA|DD|AU|UA|DU|UD)$/.test(rawCode.trim());
  let displayCode = rawCode;
  if (!f.untracked && !isConflict && rawCode.length === 2) {
    const ch = isStaged ? rawCode[0] : rawCode[1];
    if (ch && ch !== ' ' && ch !== '?') displayCode = ch;
  }
  const stMeta = (typeof window.azuGitStatusMeta === 'function')
    ? window.azuGitStatusMeta(displayCode, f.untracked)
    : { code: f.untracked ? 'U' : (String(displayCode || '').trim() || '?'), title: String(displayCode || ''), untracked: Boolean(f.untracked) };
  const rowScope = isStaged ? 'staged' : 'unstaged';
  const isActiveRow = f.path === state.selectedChangePath && (!state.selectedChangeScope || state.selectedChangeScope === 'auto' || state.selectedChangeScope === rowScope);
  return `<div class="azu-list-item${isActiveRow ? ' active' : ''}" data-change-path="${esc(f.path)}" data-change-scope="${rowScope}">
  <div style="min-width:0;flex:1;display:flex;align-items:center;">
    <input type="checkbox" class="gw-chg-sel" data-chg-sel="${esc(f.path)}" ${state.selectedChangePaths.has(f.path) ? 'checked' : ''} style="margin:0 6px 0 0;flex-shrink:0;cursor:pointer;" title="勾選以批次操作" />
    <span class="azu-pill ${isStaged ? 'ok' : (stMeta.untracked ? 'warn' : 'local')}" title="${esc(stMeta.title)}"${stMeta.titleKey ? ` data-azu-ui-title="${esc(stMeta.titleKey)}" data-azu-ui-title-fb="${esc(stMeta.titleFb || stMeta.title)}"` : ''} style="font-size:10px;">${esc(stMeta.code)}</span>
    <span class="mono" style="font-size:12px;margin-left:6px;word-break:break-all;">${esc(f.path)}</span>
  </div>
  <div class="azu-row" style="gap:3px;flex-shrink:0;">
    <button type="button" class="azu-btn xs azu-icon-btn" data-stage-one="${esc(f.path)}" data-stage-act="${isStaged ? 'unstage' : 'stage'}" title="${isStaged ? '取消暫存' : '暫存此檔'}">${isStaged ? '−' : '+'}</button>
    ${f.untracked ? '' : `<button type="button" class="azu-btn xs azu-icon-btn" data-file-history="${esc(f.path)}" title="查看此檔案的 Commit 歷史" aria-label="查看此檔案的 Commit 歷史"><span data-svg="clock"></span></button>`}
    <button type="button" class="azu-btn xs danger azu-icon-btn" data-discard="${esc(f.path)}" title="備份並捨棄變更" aria-label="備份並捨棄變更"><span data-svg="undo"></span></button>
    <button type="button" class="azu-btn xs warn azu-icon-btn" data-ignore="${esc(f.path)}" title="加入 .gitignore" aria-label="加入 .gitignore"><span data-svg="eyeOff"></span></button>
  </div>
</div>`;
}

function _gwFileStatusMatches(f, stFilt) {
  if (!stFilt) return true;
  const code = String(f.code || f.status || '').toUpperCase();
  if (stFilt === 'U') return Boolean(f.untracked) || code.includes('?') || code === 'U';
  if (stFilt === 'A') return code.includes('A');
  if (stFilt === 'D') return code.includes('D');
  if (stFilt === 'M') return code.includes('M') || code.includes('R') || code.includes('C');
  return true;
}
function _gwFilterChangesFiles(list) {
  const q = String(state.changesSearch || '').trim().toLowerCase();
  const stFilt = String(state.changesStatusFilter || '').toUpperCase();
  const scFilt = String(state.changesScopeFilter || 'all');
  return (list || []).filter(f => {
    if (q && !String(f.path || '').toLowerCase().includes(q)) return false;
    if (!_gwFileStatusMatches(f, stFilt)) return false;
    if (scFilt === 'staged' && !f.staged) return false;
    if (scFilt === 'unstaged' && !(f.unstaged || f.untracked || !f.staged)) return false;
    return true;
  });
}

function renderAll(d, opts) {
  state.data = d;
  const isRepo = d && d.is_git_repo !== false;
  if ($('openCommitGhBtn') && (!isRepo || !state.selectedCommit)) $('openCommitGhBtn').style.display = 'none';
  $('initRepoCard').style.display = isRepo ? 'none' : '';
  $('statsRow').style.display = isRepo ? '' : 'none';
  $('gwTabs').style.display = isRepo ? '' : 'none';
  document.querySelectorAll('.gw-panel').forEach(p => {
    p.classList.toggle('active', isRepo && p.id === 'panel-' + state.activeTab);
  });
  if (!isRepo) return;

  state.githubUrl = String(d.github_url || '').replace(/\/+$/, '');
  const _brGhLink = (state.githubUrl && d.branch && d.branch !== '-')
    ? ` <a class="azu-btn xs" href="${esc(state.githubUrl + '/tree/' + encodeURIComponent(d.branch))}" target="_blank" rel="noopener noreferrer" title="在 GitHub 開啟目前分支" style="padding:1px 4px;vertical-align:middle;" onclick="event.stopPropagation()"><span data-svg="externalLink"></span></a>`
    : '';
  const s = d.summary || {};
  $('statsRow').innerHTML = `
    <div class="azu-stat gw-stat-branch-trigger" id="gwBranchStatTrigger" role="button" tabindex="0" aria-haspopup="menu" aria-expanded="false" title="點擊快速切換或建立分支"><b>${esc(d.branch || '-')}<span class="gw-stat-branch-caret" aria-hidden="true">▾</span>${_brGhLink}</b><span>目前分支</span></div>
    <div class="azu-stat"><b>${s.dirty_files || 0}</b><span>未提交變更</span></div>
    <div class="azu-stat"><b>${s.stash_count || 0}</b><span>Stash 暫存</span></div>
    <div class="azu-stat"><b>+${s.ahead || 0} / -${s.behind || 0}</b><span>領先 / 落後</span></div>
    <div class="azu-stat"><b>${s.merged_cleanable || 0}</b><span>可清理已合併分支</span></div>
  `;
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs($('statsRow'));
  if (typeof window.gwBindBranchStatTrigger === 'function') window.gwBindBranchStatTrigger();

  const files = d.files || [];
  const fileMap = new Map(files.map(f => [f.path, f]));
  if (typeof window.azuSyncDatalist === 'function') {
    const opts = [];
    files.forEach((f) => {
      const p = String(f.path || '').replace(/\\/g, '/');
      const idx = p.lastIndexOf('/');
      if (idx > 0) opts.push(p.slice(0, idx + 1));
      const dot = p.lastIndexOf('.');
      if (dot > idx && p.length - dot <= 8) opts.push(p.slice(dot));
    });
    window.azuSyncDatalist('gwChangesSearch', 'gwChangesSearchList', opts, { max: 50 });
  }
  const aheadCnt = Number(s.ahead || 0);
  const hasUpstream = Boolean(d.upstream);
  const pushDisabled = hasUpstream ? aheadCnt <= 0 : false;
  const pushLabel = hasUpstream ? (aheadCnt > 0 ? `Push ↑${aheadCnt}` : 'Push') : 'Push (設定上游)';
  const pushBtn = $('pushBtn');
  if (pushBtn) {
    pushBtn.disabled = pushDisabled;
    pushBtn.textContent = pushLabel;
  }
  const qPushBtn = $('gwQuickPushBtn');
  if (qPushBtn) {
    qPushBtn.disabled = pushDisabled;
    qPushBtn.textContent = hasUpstream ? (aheadCnt > 0 ? `Push ↑${aheadCnt}` : 'Push') : 'Push';
  }
  const behindCnt = Number(s.behind || 0);
  const detached = !s.branch || s.branch === '-';
  const pullLabel = behindCnt > 0 ? `↓ Pull ${behindCnt}` : '↓ Pull';
  const pullBtn = $('pullBtn');
  if (pullBtn) {
    pullBtn.disabled = detached;
    pullBtn.classList.toggle('warn', behindCnt > 0);
    pullBtn.textContent = pullLabel;
  }
  const qPullBtn = $('gwQuickPullBtn');
  if (qPullBtn) {
    qPullBtn.disabled = detached;
    qPullBtn.classList.toggle('warn', behindCnt > 0);
    qPullBtn.textContent = pullLabel;
  }
  const fetchDisabled = d.is_git_repo === false;
  if ($('gwFetchBtn')) $('gwFetchBtn').disabled = fetchDisabled;
  if ($('gwQuickFetchBtn')) $('gwQuickFetchBtn').disabled = fetchDisabled;
  if ($('fetchPruneRemoteBtn')) $('fetchPruneRemoteBtn').disabled = fetchDisabled;
  const stagedCount = files.filter(f => f.staged).length;
  if ($('stageAllBtn')) $('stageAllBtn').disabled = !files.length;
  if ($('unstageAllBtn')) $('unstageAllBtn').disabled = stagedCount === 0;
  const amendChk = $('commitAmendChk');
  if (amendChk) {
    const canAmend = !d.upstream || (d.ahead || 0) > 0;
    amendChk.disabled = !canAmend;
    if (!canAmend) amendChk.checked = false;
    amendChk.onchange = () => {
      if ($('commitBtn')) $('commitBtn').disabled = !files.length && !amendChk.checked;
    };
  }
  if ($('commitBtn')) $('commitBtn').disabled = !files.length && !(amendChk && amendChk.checked);
  const opBanner = $('gwOpBanner');
  if (opBanner) {
    const op = (d.op_state && d.op_state.in_progress) ? String(d.op_state.in_progress) : '';
    const cfiles = (d.op_state && Array.isArray(d.op_state.conflict_files)) ? d.op_state.conflict_files : [];
    if (op) {
      const isBisect = op === 'bisect';
      opBanner.style.display = 'flex';
      if ($('gwOpBadge')) $('gwOpBadge').textContent = op.toUpperCase();
      if ($('gwOpText')) {
        $('gwOpText').textContent = isBisect
          ? 'Bisect 二分除錯進行中：測試目前檢出版本後，點選 Good / Bad / Skip 或結束 Bisect。'
          : (cfiles.length
            ? `偵測到進行中的 ${op} 操作，共有 ${cfiles.length} 個衝突檔案（${cfiles.slice(0, 3).join(', ')}）。`
            : `偵測到進行中的 ${op} 操作尚未完成，可繼續處理或中止還原。`);
      }
      ['gwBisectGoodBtn', 'gwBisectBadBtn', 'gwBisectSkipBtn', 'gwBisectResetBtn'].forEach((id) => {
        if ($(id)) $(id).style.display = isBisect ? '' : 'none';
      });
      if ($('gwContinueOpBtn')) $('gwContinueOpBtn').style.display = isBisect ? 'none' : '';
      if ($('gwAbortOpBtn')) $('gwAbortOpBtn').style.display = isBisect ? 'none' : '';
    } else {
      opBanner.style.display = 'none';
    }
  }

  const setPartialRevertBtn = (pending) => {
    state.pendingPartialRevert = pending;
    const btn = $('applyPartialRevertBtn');
    if (!btn) return;
    if (pending && pending.count > 0) {
      btn.style.display = '';
      btn.textContent = `套用部分還原（已還原 ${pending.count} 區塊）`;
    } else {
      btn.style.display = 'none';
    }
  };
  setPartialRevertBtn(null);

  const runDiscardFile = async (relPath) => {
    const ok = await confirmDialog(`確定要備份並捨棄「${relPath}」的所有未提交變更嗎？\n\n原檔案將先備份至 .azu-backups/git_discard/。`, { title: '確認備份並捨棄變更', confirmText: '備份並捨棄', danger: true });
    if (!ok) return false;
    try {
      const r = await api('/api/git-wb/discard-file', { target_dir: $('targetDir').value.trim(), path: relPath });
      toast(r.backup_rel ? `已備份至 ${r.backup_rel} 並捨棄變更` : '已捨棄檔案變更');
      state.repoTreeFiles = null;
      await refreshChangesOnly();
      return true;
    } catch (err) { toast(err.message || '捨棄失敗', true); return false; }
  };

  const runDiscardDir = async (dirPath) => {
    const dirPrefix = dirPath.replace(/\/+$/, '') + '/';
    const targets = files.filter(f => f.path.startsWith(dirPrefix)).map(f => f.path);
    if (!targets.length) return;
    const ok = await confirmDialog(`確定要備份並捨棄資料夾「${dirPrefix}」內共 ${targets.length} 個變更檔案嗎？\n\n所有原檔將先備份至 .azu-backups/git_discard/。`, { title: '確認捨棄資料夾變更', confirmText: `備份並捨棄 (${targets.length})`, danger: true });
    if (!ok) return;
    try {
      const r = await api('/api/git-wb/discard-file', { target_dir: $('targetDir').value.trim(), paths: targets });
      toast(`已備份並捨棄 ${r.count || targets.length} 個檔案變更`);
      state.repoTreeFiles = null;
      await refreshChangesOnly();
    } catch (err) { toast(err.message || '捨棄資料夾失敗', true); }
  };

  const openIgnoreModal = (relPath, isDir) => {
    const dlg = $('ignoreModal');
    if (!dlg) return;
    const clean = String(relPath || '').replace(/\/+$/, '');
    const rule = isDir ? (clean + '/') : clean;
    const trackedSet = state.repoTrackedSet || new Set();
    let isTracked = false;
    if (isDir) {
      const pref = clean + '/';
      isTracked = Array.from(trackedSet).some(p => p.startsWith(pref)) || files.some(f => f.path.startsWith(pref) && !f.untracked);
    } else {
      const info = fileMap.get(clean);
      isTracked = trackedSet.has(clean) || Boolean(info && !info.untracked);
    }
    $('ignoreModalTitle').textContent = isDir ? '將資料夾加入 .gitignore' : '將檔案加入 .gitignore';
    $('ignoreRulePreview').textContent = rule;
    $('ignoreRmCmd').textContent = isDir ? `git rm -r --cached -- ${clean}` : `git rm --cached -- ${clean}`;
    const chk = $('ignoreUntrackChk');
    chk.checked = isTracked;
    $('ignoreUntrackHint').textContent = isTracked
      ? '偵測到此項目目前正受 Git 追蹤；勾選後會自動取消追蹤並完整保留本機檔案。'
      : '此項目目前尚未被 Git 追蹤；若無需解除追蹤可保持不勾選。';
    const closeDlg = () => { if (dlg.open) dlg.close(); };
    $('ignoreModalClose').onclick = closeDlg;
    $('ignoreModalCancel').onclick = closeDlg;
    $('ignoreModalConfirm').onclick = () => withBtnBusy($('ignoreModalConfirm'), '', async () => {
      const untrack = Boolean(chk.checked);
      try {
        const r = await api('/api/git-wb/ignore-untrack', {
          target_dir: $('targetDir').value.trim(),
          path: clean,
          is_dir: Boolean(isDir),
          untrack,
        });
        closeDlg();
        toast(untrack ? `已將 ${r.rule || rule} 加入 .gitignore 並取消追蹤` : `已將 ${r.rule || rule} 加入 .gitignore`);
        state.repoTreeFiles = null;
        await refreshChangesOnly();
      } catch (err) { toast(err.message || '加入忽略失敗', true); }
    });
    dlg.showModal();
  };

  const syncChangeSelectionUi = (relPath, scope) => {
    const normScope = scope === 'untracked' ? 'unstaged' : (scope || 'auto');
    if ($('changeDiffTitle')) $('changeDiffTitle').textContent = normScope === 'staged' ? '已暫存 Diff 預覽' : '變更 Diff 預覽';
    $('changesList').querySelectorAll('[data-change-path]').forEach(rowEl => {
      const samePath = rowEl.dataset.changePath === relPath;
      const sameScope = !rowEl.dataset.changeScope || normScope === 'auto' || rowEl.dataset.changeScope === normScope;
      rowEl.classList.toggle('active', samePath && sameScope);
    });
  };

  const loadChangeFileDiff = async (relPath, scope = 'auto', loadOpts = null) => {
    const reqScope = scope || state.selectedChangeScope || 'auto';
    const silentReload = Boolean(loadOpts && loadOpts.silentReload);
    const prevScroller = silentReload ? $('changeDiff').querySelector('.azu-diff-split-wrap, .azu-diff-uni-wrap') : null;
    const prevScrollTop = prevScroller ? prevScroller.scrollTop : null;
    state.selectedChangePath = relPath;
    state.selectedChangeScope = reqScope === 'untracked' ? 'unstaged' : reqScope;
    setPartialRevertBtn(null);
    syncChangeSelectionUi(relPath, reqScope);
    if (!silentReload) {
      $('changeDiff').innerHTML = '<div class="gw-diff-placeholder">載入檔案 Diff 中…</div>';
    }
    try {
      const r = await api('/api/git-wb/file-diff', {
        target_dir: $('targetDir').value.trim(),
        path: relPath,
        ignore_ws: localStorage.getItem('azu_gw_diff_ignore_ws') === '1',
        scope: reqScope,
      });
      const _fMeta = fileMap.get(relPath);
      const _isConflict = Boolean(_fMeta && /^(UU|AA|DD|AU|UA|DU|UD)$/.test(String(_fMeta.code || '')));
      let _diffHost = $('changeDiff');
      if (_isConflict) {
        $('changeDiff').innerHTML = `<div class="azu-row" style="justify-content:space-between;flex-wrap:wrap;gap:8px;padding:8px 10px;margin-bottom:8px;border:1px solid var(--danger, #e5534b);border-radius:8px;background:color-mix(in srgb, var(--danger, #e5534b) 10%, transparent);">
          <div style="font-size:12px;"><strong>合併衝突：</strong><span class="mono">${esc(relPath)}</span></div>
          <div class="azu-row" style="gap:6px;flex-wrap:wrap;">
            <button type="button" class="azu-btn small primary" id="gwOpenBlockResolverBtn">逐段解決衝突</button>
            <button type="button" class="azu-btn small" data-resolve-strat="ours">採用本地 (Ours)</button>
            <button type="button" class="azu-btn small" data-resolve-strat="theirs">採用遠端 (Theirs)</button>
            <button type="button" class="azu-btn small" data-resolve-strat="mark">標記已解決</button>
          </div>
        </div><div id="gwConflictDiffInner"></div>`;
        _diffHost = $('changeDiff').querySelector('#gwConflictDiffInner');
        const _blkBtn = $('changeDiff').querySelector('#gwOpenBlockResolverBtn');
        if (_blkBtn) _blkBtn.onclick = () => { if (typeof window.gwOpenConflictBlockModal === 'function') window.gwOpenConflictBlockModal(relPath); };
        $('changeDiff').querySelectorAll('[data-resolve-strat]').forEach(btn => {
          btn.onclick = async () => {
            await withBtnBusy(btn, '處理中…', async () => {
              try {
                await api('/api/git-wb/resolve-conflict', {
                  target_dir: $('targetDir').value.trim(),
                  path: relPath,
                  strategy: btn.dataset.resolveStrat,
                });
                toast('已套用衝突解決方案並暫存檔案');
                await refreshChangesOnly();
              } catch (err) { toast(err.message || '衝突解決失敗', true); }
            });
          };
        });
      }
      const resolvedScope = r.scope || (r.untracked ? 'untracked' : 'unstaged');
      const isUntrackedFile = Boolean(r.untracked || (_fMeta && _fMeta.untracked));
      const isStagedDiff = resolvedScope === 'staged';
      state.selectedChangeScope = isUntrackedFile ? 'unstaged' : resolvedScope;
      syncChangeSelectionUi(relPath, state.selectedChangeScope);
      window.gwCurrentChangeDiff = { path: relPath, diff: r.diff || '', staged: isStagedDiff };
      if ($('gwHunkStageBtn')) $('gwHunkStageBtn').style.display = (!isUntrackedFile && r.diff && r.diff.includes('@@ ')) ? '' : 'none';
      if ($('gwChangeFileHistBtn')) $('gwChangeFileHistBtn').style.display = '';
      if ($('gwCopyChangePathBtn')) $('gwCopyChangePathBtn').style.display = '';
      if ($('gwChangeFileBlameBtn')) $('gwChangeFileBlameBtn').style.display = '';
      const _buildChangeExternalNav = () => {
        const rows = Array.from($('changesList').querySelectorAll('[data-change-path]'));
        if (!rows.length) return null;
        const pathCounts = new Map();
        const rawItems = rows.map(rowEl => {
          const p = rowEl.dataset.changePath || '';
          const sc = rowEl.dataset.changeScope || '';
          pathCounts.set(p, (pathCounts.get(p) || 0) + 1);
          const meta = fileMap.get(p);
          const rawCode = String((meta && meta.code) || '').toUpperCase();
          const ch = sc === 'staged' ? rawCode[0] : (sc === 'unstaged' ? rawCode[1] : rawCode.trim()[0]);
          let st = 'modified';
          if ((meta && meta.untracked) || ch === '?' || ch === 'A') st = 'added';
          else if (ch === 'D') st = 'deleted';
          return { rel_path: p, scope: sc || 'auto', status: st };
        }).filter(it => it.rel_path);
        if (!rawItems.length) return null;
        const items = rawItems.map(it => (
          (pathCounts.get(it.rel_path) || 0) > 1 && (it.scope === 'staged' || it.scope === 'unstaged')
            ? Object.assign({}, it, { scopeLabel: it.scope === 'staged' ? '已暫存' : '未暫存' })
            : it
        ));
        const curNormScope = state.selectedChangeScope || 'auto';
        let activeIndex = items.findIndex(it => it.rel_path === relPath && (it.scope === curNormScope || it.scope === 'auto' || curNormScope === 'auto'));
        if (activeIndex < 0) activeIndex = items.findIndex(it => it.rel_path === relPath);
        if (activeIndex < 0) return null;
        return {
          items,
          activeIndex,
          onSelect: (item) => loadChangeFileDiff(item.rel_path, item.scope || 'auto'),
        };
      };
      renderDiffViewer(_diffHost, r, '此檔案無文字差異（可能為二進位檔或空白變更）。', {
        externalFileNav: _buildChangeExternalNav(),
        oldLabel: isStagedDiff ? 'HEAD（上次提交）' : '變更前（舊）',
        newLabel: isStagedDiff ? '暫存區（Staged）' : '變更後（新）',
        allowRevertBlock: !isStagedDiff && !isUntrackedFile,
        allowStageBlock: isStagedDiff ? 'unstage' : (isUntrackedFile ? false : 'stage'),
        allowEdit: !isStagedDiff,
        isUntracked: isUntrackedFile,
        allowDiscard: true,
        onFileChange: (fp, nextText, curObj) => {
          const cnt = Number((curObj && curObj._revertCount) || 0);
          setPartialRevertBtn(cnt > 0 ? { path: fp || relPath, content: nextText, count: cnt } : null);
        },
        onStageBlock: async (_blockIdx, patchText, isUnstage) => {
          try {
            await api('/api/git-wb/apply-hunk', {
              target_dir: $('targetDir').value.trim(),
              patch: patchText,
              reverse: Boolean(isUnstage),
            });
            toast(isUnstage ? '已取消暫存該區塊' : '已暫存該區塊');
            await refreshChangesOnly();
          } catch (err) {
            toast(err.message || (isUnstage ? '取消暫存區塊失敗' : '暫存區塊失敗'), true);
          }
        },
        onSaveEdit: async (fp, nextText) => {
          try {
            const res = await api('/api/git-wb/apply-file-text', {
              target_dir: $('targetDir').value.trim(),
              path: fp || relPath,
              content: nextText,
            });
            toast(res && res.backup_rel ? `已備份至 ${res.backup_rel} 並儲存變更` : '已儲存檔案變更');
            setPartialRevertBtn(null);
            await refreshChangesOnly();
            return 'reloaded';
          } catch (err) {
            toast(err.message || '儲存檔案失敗', true);
            return false;
          }
        },
        onDiscardChange: async (discSet) => {
          if (discSet && discSet.has(relPath)) {
            const done = await runDiscardFile(relPath);
            if (!done) loadChangeFileDiff(relPath, reqScope);
          }
        },
      });
      if (prevScrollTop !== null) {
        const nextScroller = $('changeDiff').querySelector('.azu-diff-split-wrap, .azu-diff-uni-wrap');
        if (nextScroller) nextScroller.scrollTop = prevScrollTop;
      }
    } catch (err) {
      toast(err.message || '載入檔案 Diff 失敗', true);
      $('changeDiff').innerHTML = `<div class="gw-diff-placeholder">${esc(err.message || '載入檔案 Diff 失敗')}</div>`;
    }
  };

  window.gwReloadActiveChangeDiff = () => { if (state.selectedChangePath && fileMap.has(state.selectedChangePath)) loadChangeFileDiff(state.selectedChangePath, state.selectedChangeScope || 'auto'); };

  const loadExplorerFilePreview = async (relPath) => {
    state.selectedChangePath = relPath;
    setPartialRevertBtn(null);
    $('changesList').querySelectorAll('[data-change-path]').forEach(r => r.classList.toggle('active', r.dataset.changePath === relPath));
    if ($('changeDiffTitle')) $('changeDiffTitle').textContent = '檔案唯讀預覽';
    $('changeDiff').innerHTML = '<div class="gw-diff-placeholder">讀取檔案內容中…</div>';
    try {
      const r = await api('/api/git-wb/file-preview', { target_dir: $('targetDir').value.trim(), path: relPath });
      if (r.binary) {
        $('changeDiff').innerHTML = `<div class="gw-diff-placeholder">二進位檔案（${Number(r.size || 0).toLocaleString()} bytes），無法以文字預覽。</div>`;
        return;
      }
      if ($('gwHunkStageBtn')) $('gwHunkStageBtn').style.display = 'none';
      if ($('gwChangeFileHistBtn')) $('gwChangeFileHistBtn').style.display = 'none';
      if ($('gwCopyChangePathBtn')) $('gwCopyChangePathBtn').style.display = 'none';
      if ($('gwChangeFileBlameBtn')) $('gwChangeFileBlameBtn').style.display = 'none';
      const meta = r.truncated ? '（僅顯示前 150 KB）' : '';
      $('changeDiff').innerHTML = `<div class="gw-code-preview"><div class="gw-code-preview-bar"><span class="mono gw-code-preview-path" title="${esc(r.path)}">${esc(r.path)}</span><span class="azu-row" style="gap:6px;align-items:center;"><span>唯讀 ${meta}</span><button type="button" class="azu-btn xs" id="gwPreviewHistBtn" title="檢視此檔案的歷史 Commit">歷史</button><button type="button" class="azu-btn xs" id="gwPreviewBlameBtn" title="檢視此檔案的逐行 Git Blame">Blame</button></span></div><pre>${esc(r.content || '')}</pre></div>`;
      const histBtn = $('gwPreviewHistBtn');
      if (histBtn) histBtn.onclick = () => { if (typeof window.gwOpenFileHistory === 'function') window.gwOpenFileHistory(r.path); };
      const blBtn = $('gwPreviewBlameBtn');
      if (blBtn) blBtn.onclick = () => { if (typeof window.gwOpenAdvanced === 'function') window.gwOpenAdvanced('blame', { path: r.path }); };
    } catch (err) {
      $('changeDiff').innerHTML = `<div class="gw-diff-placeholder">${esc(err.message || '讀取檔案失敗')}</div>`;
    }
  };

  const openFileInRightPane = (relPath, scope = 'auto', loadOpts = null) => {
    if (fileMap.has(relPath)) loadChangeFileDiff(relPath, scope, loadOpts);
    else loadExplorerFilePreview(relPath);
  };

  const buildTreeNode = (paths, opts = {}) => _gwBuildTreeNode(paths, opts, fileMap);
  const renderTreeHtml = _gwRenderTreeHtml;
  const renderFlatRow = _gwRenderFlatRow;

  const bindChangesListEvents = () => {
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs($('changesList'));
    $('changesList').querySelectorAll('[data-dir-toggle]').forEach(el => {
      el.onclick = (e) => {
        if (e.target.closest('button') && !e.target.closest('[data-stash-preview]')) return;
        const dp = el.dataset.dirToggle;
        if (state.collapsedDirs.has(dp)) state.collapsedDirs.delete(dp);
        else state.collapsedDirs.add(dp);
        renderChangesBody();
      };
    });
    $('changesList').querySelectorAll('[data-chg-sel]').forEach(chk => {
      chk.onchange = () => {
        const p = chk.dataset.chgSel;
        if (chk.checked) state.selectedChangePaths.add(p);
        else state.selectedChangePaths.delete(p);
        syncChangesFloatBar();
      };
    });
    syncChangesFloatBar();
    $('changesList').querySelectorAll('[data-change-path]').forEach(row => {
      row.onclick = (e) => {
        if (e.target.closest('button, input')) return;
        const rel = row.dataset.changePath;
        const rowScope = row.dataset.changeScope || 'auto';
        if (state.selectedChangePath === rel && (!state.selectedChangeScope || state.selectedChangeScope === rowScope)) {
          state.selectedChangePath = '';
          state.selectedChangeScope = '';
          setPartialRevertBtn(null);
          $('changesList').querySelectorAll('[data-change-path]').forEach(r => r.classList.remove('active'));
          if ($('changeDiffTitle')) $('changeDiffTitle').textContent = '變更 Diff 預覽';
          $('changeDiff').innerHTML = '<div class="gw-diff-placeholder">點選左側任一檔案檢視 Diff 或預覽。</div>';
          return;
        }
        openFileInRightPane(rel, rowScope);
      };
    });
    $('changesList').querySelectorAll('[data-stage-one]').forEach(b => {
      b.onclick = async (e) => {
        e.stopPropagation();
        try {
          const unstage = b.dataset.stageAct === 'unstage';
          await api('/api/git-wb/stage', { target_dir: $('targetDir').value.trim(), path: b.dataset.stageOne, unstage });
          await refreshChangesOnly();
        } catch (err) { toast(err.message || '暫存操作失敗', true); }
      };
    });
    $('changesList').querySelectorAll('[data-stage-dir]').forEach(b => {
      b.onclick = async (e) => {
        e.stopPropagation();
        const dirPrefix = b.dataset.stageDir + '/';
        const unstage = b.dataset.stageAct === 'unstage';
        const targets = files.filter(f => f.path.startsWith(dirPrefix) && (unstage ? f.staged : true)).map(f => f.path);
        if (!targets.length) return;
        try {
          await api('/api/git-wb/stage', { target_dir: $('targetDir').value.trim(), paths: targets, unstage });
          toast(unstage ? `已取消暫存 ${targets.length} 個檔案` : `已暫存 ${targets.length} 個檔案`);
          await refreshChangesOnly();
        } catch (err) { toast(err.message || '資料夾暫存操作失敗', true); }
      };
    });
    $('changesList').querySelectorAll('[data-discard]').forEach(b => {
      b.onclick = (e) => { e.stopPropagation(); runDiscardFile(b.dataset.discard); };
    });
    $('changesList').querySelectorAll('[data-discard-dir]').forEach(b => {
      b.onclick = (e) => { e.stopPropagation(); runDiscardDir(b.dataset.discardDir); };
    });
    $('changesList').querySelectorAll('[data-ignore]').forEach(b => {
      b.onclick = (e) => { e.stopPropagation(); openIgnoreModal(b.dataset.ignore, false); };
    });
    $('changesList').querySelectorAll('[data-ignore-dir]').forEach(b => {
      b.onclick = (e) => { e.stopPropagation(); openIgnoreModal(b.dataset.ignoreDir, true); };
    });
    $('changesList').querySelectorAll('[data-file-history]').forEach(b => {
      b.onclick = (e) => {
        e.stopPropagation();
        if (b.dataset.fileHistory) window.gwOpenFileHistory(b.dataset.fileHistory);
      };
    });
  };

  const _fileStatusMatches = _gwFileStatusMatches;
  const _filterChangesFiles = _gwFilterChangesFiles;

  const renderChangesBody = async () => {
    const mode = state.changesViewMode;
    document.querySelectorAll('[data-changes-view]').forEach(b => b.classList.toggle('active', b.dataset.changesView === mode));
    const showTreeCtrls = mode === 'tree' || mode === 'explorer';
    if ($('treeExpandAllBtn')) $('treeExpandAllBtn').style.display = showTreeCtrls ? '' : 'none';
    if ($('treeCollapseAllBtn')) $('treeCollapseAllBtn').style.display = showTreeCtrls ? '' : 'none';
    const filteredFiles = _filterChangesFiles(files);
    const hasFilter = Boolean((state.changesSearch || '').trim() || state.changesStatusFilter || (state.changesScopeFilter && state.changesScopeFilter !== 'all'));
    if ($('gwChangesFilterCount')) {
      $('gwChangesFilterCount').style.display = hasFilter ? '' : 'none';
      if (hasFilter) $('gwChangesFilterCount').textContent = `${filteredFiles.length} / ${files.length}`;
    }
    if ($('gwChangesFilterResetBtn')) $('gwChangesFilterResetBtn').style.display = hasFilter ? '' : 'none';

    if (mode === 'flat') {
      if (!files.length) {
        $('changesList').innerHTML = '<div style="padding:16px;text-align:center;color:var(--muted);font-size:12px;">工作區目前乾淨，沒有未提交變更。</div>';
      } else if (!filteredFiles.length) {
        $('changesList').innerHTML = '<div style="padding:16px;text-align:center;color:var(--muted);font-size:12px;">沒有符合篩選條件的變更檔案。</div>';
      } else {
        const scFilt = String(state.changesScopeFilter || 'all');
        const staged = scFilt === 'unstaged' ? [] : filteredFiles.filter(f => f.staged);
        const unstaged = scFilt === 'staged' ? [] : filteredFiles.filter(f => f.unstaged || f.untracked || !f.staged);
        let htmlOut = '';
        if (staged.length) {
          htmlOut += `<div class="azu-list-group"><span>已暫存變更（Staged）</span><span class="azu-pill ok" style="font-size:10px;">${staged.length}</span></div>` + staged.map(f => renderFlatRow(f, true)).join('');
        }
        if (unstaged.length) {
          htmlOut += `<div class="azu-list-group"><span>未暫存變更（Changes）</span><span class="azu-pill warn" style="font-size:10px;">${unstaged.length}</span></div>` + unstaged.map(f => renderFlatRow(f, false)).join('');
        }
        $('changesList').innerHTML = htmlOut;
      }
      bindChangesListEvents();
      return;
    }

    if (mode === 'tree') {
      if (!files.length) {
        $('changesList').innerHTML = '<div style="padding:16px;text-align:center;color:var(--muted);font-size:12px;">工作區目前乾淨，沒有未提交變更。</div>';
      } else if (!filteredFiles.length && hasFilter) {
        $('changesList').innerHTML = '<div style="padding:16px;text-align:center;color:var(--muted);font-size:12px;">沒有符合篩選條件的變更檔案。</div>';
      } else {
        const rootTree = buildTreeNode(filteredFiles.map(f => f.path), { trackedSet: state.repoTrackedSet });
        $('changesList').innerHTML = renderTreeHtml(rootTree, 0, false);
      }
      bindChangesListEvents();
      return;
    }

    // Explorer mode: full project tree with VS Code-style tracked / ignored / modified status overlays
    const curRoot = $('targetDir').value.trim();
    if (!state.repoTreeFiles || state.repoTreeRoot !== curRoot) {
      $('changesList').innerHTML = '<div style="padding:16px;text-align:center;color:var(--muted);font-size:12px;">載入專案檔案樹中…</div>';
      try {
        const tr = await api('/api/git-wb/repo-tree', { target_dir: curRoot });
        state.repoTreeFiles = tr.files || [];
        state.repoTrackedSet = new Set(tr.tracked || []);
        state.repoIgnoredFiles = new Set(tr.ignored_files || []);
        state.repoIgnoredDirs = new Set(tr.ignored_dirs || []);
        state.repoTreeRoot = curRoot;
      } catch (err) {
        $('changesList').innerHTML = `<div style="padding:16px;text-align:center;color:var(--err);font-size:12px;">${esc(err.message || '載入檔案樹失敗')}</div>`;
        return;
      }
    }
    const rawAllPaths = Array.from(new Set([...(state.repoTreeFiles || []), ...(state.repoIgnoredFiles || []), ...files.map(f => f.path)]));
    const qExp = String(state.changesSearch || '').trim().toLowerCase();
    const hasStatusOrScope = Boolean(state.changesStatusFilter || (state.changesScopeFilter && state.changesScopeFilter !== 'all'));
    const allPaths = hasStatusOrScope
      ? filteredFiles.map(f => f.path)
      : (qExp ? rawAllPaths.filter(p => String(p).toLowerCase().includes(qExp)) : rawAllPaths);
    const rootTree = buildTreeNode(allPaths, {
      trackedSet: state.repoTrackedSet,
      ignoredFiles: hasFilter ? new Set() : state.repoIgnoredFiles,
      ignoredDirs: hasFilter ? new Set() : state.repoIgnoredDirs,
    });
    $('changesList').innerHTML = (allPaths.length || (!hasFilter && state.repoIgnoredDirs && state.repoIgnoredDirs.size))
      ? renderTreeHtml(rootTree, 0, true)
      : `<div style="padding:16px;text-align:center;color:var(--muted);font-size:12px;">${hasFilter ? '沒有符合篩選條件的變更檔案。' : '目錄為空。'}</div>`;
    bindChangesListEvents();
  };

  // Wire view mode switcher & tree expand/collapse & partial revert apply button
  document.querySelectorAll('[data-changes-view]').forEach(b => {
    b.onclick = () => {
      state.changesViewMode = b.dataset.changesView;
      try { localStorage.setItem('azu_gw_changes_view', state.changesViewMode); } catch (_) {}
      renderChangesBody();
    };
  });
  if ($('treeExpandAllBtn')) $('treeExpandAllBtn').onclick = () => { state.collapsedDirs.clear(); renderChangesBody(); };
  if ($('gwChangesSearch')) {
    $('gwChangesSearch').value = state.changesSearch || '';
    $('gwChangesSearch').oninput = () => {
      state.changesSearch = $('gwChangesSearch').value || '';
      renderChangesBody();
    };
  }
  document.querySelectorAll('[data-gw-status-filter]').forEach(btn => {
    const val = btn.dataset.gwStatusFilter || '';
    btn.classList.toggle('primary', (state.changesStatusFilter || '') === val);
    btn.onclick = () => {
      state.changesStatusFilter = val;
      document.querySelectorAll('[data-gw-status-filter]').forEach(b => b.classList.toggle('primary', (b.dataset.gwStatusFilter || '') === val));
      renderChangesBody();
    };
  });
  document.querySelectorAll('[data-gw-scope-filter]').forEach(btn => {
    const val = btn.dataset.gwScopeFilter || 'all';
    btn.classList.toggle('primary', (state.changesScopeFilter || 'all') === val);
    btn.onclick = () => {
      state.changesScopeFilter = val;
      document.querySelectorAll('[data-gw-scope-filter]').forEach(b => b.classList.toggle('primary', (b.dataset.gwScopeFilter || 'all') === val));
      renderChangesBody();
    };
  });
  if ($('gwChangesFilterResetBtn')) {
    $('gwChangesFilterResetBtn').onclick = () => {
      state.changesSearch = '';
      state.changesStatusFilter = '';
      state.changesScopeFilter = 'all';
      if ($('gwChangesSearch')) $('gwChangesSearch').value = '';
      document.querySelectorAll('[data-gw-status-filter]').forEach(b => b.classList.toggle('primary', (b.dataset.gwStatusFilter || '') === ''));
      document.querySelectorAll('[data-gw-scope-filter]').forEach(b => b.classList.toggle('primary', (b.dataset.gwScopeFilter || 'all') === 'all'));
      renderChangesBody();
    };
  }
  if ($('treeCollapseAllBtn')) $('treeCollapseAllBtn').onclick = () => {
    const srcPaths = state.changesViewMode === 'explorer' ? (state.repoTreeFiles || []) : files.map(f => f.path);
    srcPaths.forEach(rel => {
      const parts = rel.split('/');
      let acc = '';
      for (let i = 0; i < parts.length - 1; i++) {
        acc = acc ? (acc + '/' + parts[i]) : parts[i];
        state.collapsedDirs.add(acc);
      }
    });
    renderChangesBody();
  };
  if ($('applyPartialRevertBtn')) $('applyPartialRevertBtn').onclick = async () => {
    const pnd = state.pendingPartialRevert;
    if (!pnd) return;
    const ok = await confirmDialog(`確定要將「${pnd.path}」的 ${pnd.count} 個區塊還原結果寫回磁碟嗎？\n\n寫入前將自動備份原檔至 .azu-backups/git_discard/。`, { title: '套用部分還原', confirmText: '套用並備份' });
    if (!ok) return;
    await withBtnBusy($('applyPartialRevertBtn'), '', async () => {
      try {
        const r = await api('/api/git-wb/apply-file-text', { target_dir: $('targetDir').value.trim(), path: pnd.path, content: pnd.content });
        toast(r.backup_rel ? `已備份至 ${r.backup_rel} 並套用部分還原` : '已套用部分還原');
        setPartialRevertBtn(null);
        await refreshChangesOnly();
      } catch (err) { toast(err.message || '套用部分還原失敗', true); }
    });
  };

  if (state.selectedChangePath && state.changesViewMode !== 'explorer' && !fileMap.has(state.selectedChangePath)) {
    state.selectedChangePath = '';
  }
  renderChangesBody();

  if (!files.length && state.changesViewMode !== 'explorer') {
    $('changeDiff').innerHTML = '<div class="gw-diff-placeholder">工作區目前乾淨，沒有未提交變更。</div>';
  } else if (!state.selectedChangePath) {
    $('changeDiff').innerHTML = '<div class="gw-diff-placeholder">點選左側任一變更檔案檢視 Diff（支援逐區塊還原與捨棄變更）。</div>';
  } else {
    const selMeta = fileMap.get(state.selectedChangePath);
    let keepScope = state.selectedChangeScope || 'auto';
    if (selMeta) {
      if (keepScope === 'staged' && !selMeta.staged) keepScope = 'auto';
      else if (keepScope === 'unstaged' && !selMeta.unstaged && !selMeta.untracked) keepScope = 'auto';
    }
    openFileInRightPane(state.selectedChangePath, keepScope, { silentReload: Boolean(opts && opts.partialChangesOnly) });
  }

  if (opts && opts.partialChangesOnly) return;

  const stashes = d.stashes || [];
  $('stashList').innerHTML = stashes.length
    ? stashes.map(st => `<div class="azu-list-item" data-stash-show="${esc(st.ref)}">
        <div style="min-width:0;flex:1;">
          <div class="mono" style="font-size:12px;font-weight:700;">${esc(st.ref)}</div>
          <div style="font-size:11.5px;color:var(--muted);">${esc(st.message)}</div>
        </div>
        <div class="azu-row" style="gap:4px;">
          <button type="button" class="azu-btn small" data-stash-preview="${esc(st.ref)}" title="預覽此 Stash 變更內容">預覽</button>
          <button type="button" class="azu-btn small" data-stash-act="apply" data-ref="${esc(st.ref)}">Apply</button>
          <button type="button" class="azu-btn small" data-stash-act="pop" data-ref="${esc(st.ref)}">Pop</button>
          <button type="button" class="azu-btn small danger" data-stash-act="drop" data-ref="${esc(st.ref)}" title="永久刪除此 Stash">Drop</button>
        </div>
      </div>`).join('')
    : '<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">目前沒有任何 Stash 暫存。</div>';

  $('stashList').querySelectorAll('[data-stash-show]').forEach(row => {
    row.onclick = async (e) => {
      if (e.target.closest('button')) return;
      if (row.classList.contains('active')) {
        row.classList.remove('active');
        $('stashDiff').innerHTML = '<div class="gw-diff-placeholder">點選左側 Stash 檢視 Diff。</div>';
        return;
      }
      $('stashList').querySelectorAll('[data-stash-show]').forEach(r => r.classList.toggle('active', r === row));
      $('stashDiff').innerHTML = '<div class="gw-diff-placeholder">載入 Stash Diff 中…</div>';
      try {
        const r = await api('/api/git-wb/stash-show', { target_dir: $('targetDir').value.trim(), ref: row.dataset.stashShow });
        renderDiffViewer($('stashDiff'), r, '此筆 Stash 沒有文字差異。');
      } catch (err) { toast(err.message || '載入 Stash Diff 失敗', true); }
    };
  });
  $('stashList').querySelectorAll('[data-stash-act]').forEach(b => {
    b.onclick = async () => {
      await withBtnBusy(b, '', async () => {
        try {
          await api('/api/git-wb/stash-action', { target_dir: $('targetDir').value.trim(), ref: b.dataset.ref, action: b.dataset.stashAct });
          toast(`已執行 stash ${b.dataset.stashAct}`);
          await inspectRepo();
        } catch (err) { toast(err.message || 'Stash 操作失敗', true); }
      });
    };
  });

  const branches = d.branches || [];
  if ($('localBranchCountBadge')) $('localBranchCountBadge').textContent = String(branches.length);
  const mergedSet = new Set(d.merged_cleanable || []);
  const protectPillHtml = (isProt) => (isProt ? '<span class="azu-pill local" style="font-size:10.5px;">受保護</span>' : '');
  const protectBtnHtml = (bname, isProt, remote = '') => {
    const remAttr = remote ? ` data-remote-name="${esc(remote)}"` : '';
    const label = isProt ? '取消保護' : '保護';
    const title = isProt ? '取消此分支的防誤刪保護（僅套用於此 Repo）' : '將此分支設為受保護，防止誤刪與自動清理（僅套用於此 Repo）';
    const icon = isProt ? 'lock' : 'unlock';
    return `<button type="button" class="azu-btn xs azu-icon-btn" data-toggle-protect-branch="${esc(bname)}"${remAttr} data-protected="${isProt ? '1' : '0'}" title="${title}" aria-label="${label}"><span data-svg="${icon}"></span></button>`;
  };
  $('branchList').innerHTML = branches.length
    ? branches.map(br => {
        const isCur = !!br.current;
        const upPill = br.upstream ? `<span class="gw-ref remote">${esc(br.upstream)}${br.track ? ' · ' + esc(br.track) : ''}</span>` : '';
        const metaParts = [br.short_hash, br.subject, br.author, br.date].filter(Boolean);
        const metaLine = metaParts.length ? metaParts.join(' · ') : '尚無 Commit 資訊';
        return `<div class="gw-branch-card${isCur ? ' current' : ' clickable'}" data-branch-card="${esc(br.name)}" ${isCur ? '' : `data-sw-branch="${esc(br.name)}" title="點擊切換分支"`}>
          <div style="min-width:0;flex:1;">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <strong class="mono" style="font-size:13px;">${esc(br.name)}</strong>
              ${isCur ? '<span class="azu-pill ok" style="font-size:10.5px;">目前分支</span>' : ''}
              ${protectPillHtml(br.protected)}
              ${mergedSet.has(br.name) ? '<span class="azu-pill warn" style="font-size:10.5px;">已合併可清理</span>' : ''}
              ${upPill}
            </div>
            <div class="gw-branch-meta" title="${esc(metaLine)}">${esc(metaLine)}</div>
          </div>
          <div class="azu-row" style="gap:5px;flex-shrink:0;flex-wrap:wrap;">
            ${br.short_hash ? `<button type="button" class="azu-btn xs" data-jump-commit="${esc(br.short_hash)}" title="在分支樹定位此分支 HEAD">在分支樹定位</button>` : ''}
            ${protectBtnHtml(br.name, br.protected)}
            <button type="button" class="azu-btn xs" data-rename-branch="${esc(br.name)}" title="重新命名分支">改名</button>${isCur ? "" : `<button type="button" class="azu-btn xs" data-rebase-branch="${esc(br.name)}" title="將目前分支 Rebase 至此分支之上">Rebase</button>`}
            ${isCur ? '' : `<button type="button" class="azu-btn small" data-merge-branch="${esc(br.name)}" title="${esc(['將', br.name, '合併進目前分支', d.branch || 'HEAD'].join(' '))}">← 合入目前</button><button type="button" class="azu-btn small" data-merge-into="${esc(br.name)}" title="${esc(['將目前分支', d.branch || 'HEAD', '合併進', br.name].join(' '))}">合進此分支 →</button>${br.protected ? '' : `<button type="button" class="azu-btn xs danger" data-delete-branch="${esc(br.name)}" title="刪除此本地分支">刪除</button>`}<span style="font-size:11px;color:var(--muted);">點擊切換</span>`}
          </div>
        </div>`;
      }).join('')
    : '<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">尚無本地分支（建立第一筆 Commit 後即顯示）。</div>';

  const switchBranchSmart = window.gwSwitchBranchSmart = async (bname) => {
    try {
      await api('/api/git-wb/branch-switch', { target_dir: $('targetDir').value.trim(), name: bname });
      toast(['已切換至分支', bname].join(' '));
      await inspectRepo();
    } catch (err) {
      const msg = (err && err.message) ? String(err.message) : '';
      const isDirty = (err && err.code === 'DIRTY_OVERWRITE') || /would be overwritten by checkout|Please commit your changes or stash them/i.test(msg);
      if (isDirty) {
        const promptLines = [
          '工作區有尚未提交的本機變更，直接切換分支會覆蓋檔案而被 Git 阻擋。',
          '',
          msg,
          '',
          '是否自動將目前變更暫存至 Stash（git stash -u）並立即切換分支？',
        ];
        const ok = await confirmDialog(promptLines.join('\n'), {
          title: '切換分支衝突處理',
          confirmText: '自動 Stash 並切換',
          cancelText: '取消',
        });
        if (!ok) return;
        try {
          const r2 = await api('/api/git-wb/branch-switch', { target_dir: $('targetDir').value.trim(), name: bname, auto_stash: true });
          toast(r2.auto_stashed ? ['已自動暫存至 Stash 並切換至', bname].join(' ') : ['已切換至分支', bname].join(' '));
          await inspectRepo();
        } catch (err2) {
          toast(err2.message || '自動 Stash 並切換失敗', true);
        }
        return;
      }
      toast(msg || '切換分支失敗', true);
    }
  };

  if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips($('branchList'), { returnLabel: '分支管理' });
  $('branchList').querySelectorAll('[data-sw-branch]').forEach(card => {
    card.onclick = (e) => {
      if (e.target.closest('button')) return;
      switchBranchSmart(card.dataset.swBranch);
    };
  });
  const syncPrBranchSelects = () => {
    const names = (d.branches || []).map(b => b.name).filter(Boolean);
    const curBr = d.branch || '';
    const curRepo = ($('targetDir').value || '').trim();
    const headSel = $('ghPrHead');
    const baseSel = $('ghPrBase');
    if (!headSel || !baseSel) return;
    const contextChanged = state.prLastRepo !== curRepo || state.prLastBranch !== curBr;
    const prevHead = contextChanged ? '' : headSel.value;
    const prevBase = contextChanged ? '' : baseSel.value;
    state.prLastRepo = curRepo;
    state.prLastBranch = curBr;
    const opts = names.length
      ? names.map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join('')
      : '<option value="">—</option>';
    headSel.innerHTML = opts;
    baseSel.innerHTML = opts;
    if (names.includes(prevHead)) headSel.value = prevHead;
    else if (names.includes(curBr)) headSel.value = curBr;
    const defBase = names.find(n => (n === 'main' || n === 'master') && n !== headSel.value) || names.find(n => n !== headSel.value) || names[0] || '';
    if (names.includes(prevBase) && prevBase !== headSel.value) baseSel.value = prevBase;
    else if (defBase) baseSel.value = defBase;
  };
  syncPrBranchSelects();

  $('branchList').querySelectorAll('[data-merge-branch]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const src = btn.dataset.mergeBranch;
      const curBr = (state.data && state.data.branch) || 'HEAD';
      const ok = await confirmDialog(
        ['方向：', src, '→', curBr, '\n將把分支', src, '合併至目前分支', curBr, '。若發生衝突會自動中止（git merge --abort）以保持工作區乾淨。'].join(' '),
        { title: '確認合併本地分支', confirmText: '執行合併', cancelText: '取消' }
      );
      if (!ok) return;
      await withBtnBusy(btn, '合併中…', async () => {
        toast(['正在合併分支', src, '→', curBr, '…'].join(' '));
        try {
          await api('/api/git-wb/branch-merge', { target_dir: $('targetDir').value.trim(), name: src, into_target: false });
          toast(['已成功合併', src, '→', curBr].join(' '));
          await inspectRepo();
        } catch (err) { toast(err.message || '合併分支失敗', true); }
      });
    };
  });
  $('branchList').querySelectorAll('[data-merge-into]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const dst = btn.dataset.mergeInto;
      const curBr = (state.data && state.data.branch) || 'HEAD';
      const ok = await confirmDialog(
        ['方向：', curBr, '→', dst, '\n將自動切換至目標分支', dst, '並把目前分支', curBr, '合併進去（需工作區乾淨；若衝突將自動中止並切回原分支）。'].join(' '),
        { title: '確認合併至目標分支', confirmText: '執行合併', cancelText: '取消', danger: true }
      );
      if (!ok) return;
      await withBtnBusy(btn, '合併中…', async () => {
        toast(['正在合併分支', curBr, '→', dst, '…'].join(' '));
        try {
          await api('/api/git-wb/branch-merge', { target_dir: $('targetDir').value.trim(), name: dst, into_target: true });
          toast(['已成功合併', curBr, '→', dst].join(' '));
          await inspectRepo();
        } catch (err) { toast(err.message || '合併分支失敗', true); }
      });
    };
  });

  $('branchList').querySelectorAll('[data-rename-branch]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const oldName = btn.dataset.renameBranch;
      const newName = await promptDialog(`輸入分支「${oldName}」的新名稱：`, oldName, { title: '重新命名分支' });
      if (!newName || newName.trim() === oldName) return;
      await withBtnBusy(btn, '', async () => {
        try {
          await api('/api/git-wb/branch-rename', { target_dir: $('targetDir').value.trim(), old_name: oldName, new_name: newName.trim() });
          toast(`已將分支 ${oldName} 更名為 ${newName.trim()}`);
          await inspectRepo();
        } catch (err) { toast(err.message || '重新命名分支失敗', true); }
      });

  document.querySelectorAll('#branchList [data-rebase-branch]').forEach(btn => {
    btn.onclick = async () => {
      const onto = btn.dataset.rebaseBranch;
      if (!onto) return;
      const ok = await confirmDialog(
        `確定要將目前分支 Rebase 至 ${onto} 之上嗎？若有衝突可於工作區解決後繼續或中止。`,
        { title: '執行 Branch Rebase' }
      );
      if (!ok) return;
      await withBtnBusy(btn, 'Rebase 中…', async () => {
        try {
          const r = await api('/api/git-wb/branch-rebase', { target_dir: $('targetDir').value.trim(), onto });
          toast(r.message || `已 Rebase 至 ${onto}`);
          await inspectRepo();
        } catch (e) {
          toast(e.message || 'Rebase 發生衝突或失敗，請於工作區處理', true);
          await inspectRepo();
        }
      });
    };
  });

    };
  });
  const bindProtectToggle = (container) => {
    if (!container) return;
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(container);
    container.querySelectorAll('[data-toggle-protect-branch]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const bname = btn.dataset.toggleProtectBranch;
        const nextProtected = btn.dataset.protected !== '1';
        const remote = btn.dataset.remoteName || 'origin';
        await withBtnBusy(btn, '', async () => {
          try {
            await api('/api/git-wb/branch-protect', {
              target_dir: $('targetDir').value.trim(),
              name: bname,
              protected: nextProtected,
              remote,
            });
            toast([nextProtected ? '已保護分支' : '已取消保護分支', bname].join(' '));
            await inspectRepo();
          } catch (err) {
            toast((err && err.message) || '更新分支保護狀態失敗', true);
          }
        });
      };
    });
  };
  bindProtectToggle($('branchList'));
  $('branchList').querySelectorAll('[data-delete-branch]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const bname = btn.dataset.deleteBranch;
      let deleteRemote = false;
      const ok = await confirmDialog(`確定要刪除本地分支「${bname}」嗎？`, {
        title: '刪除本地分支',
        confirmText: '刪除分支',
        danger: true,
        checkbox: {
          label: '同時刪除遠端分支（origin）',
          checked: false,
          onChange: (checked) => { deleteRemote = Boolean(checked); },
        },
      });
      if (!ok) return;
      const reportBranchDel = (res, forced) => {
        if (res && res.remote_deleted) {
          toast(forced ? `已強制刪除分支 ${bname}（含遠端 origin）` : `已刪除分支 ${bname}（含遠端 origin）`);
        } else if (res && res.remote_error) {
          toast(forced ? `已強制刪除分支 ${bname}，但遠端刪除失敗：${res.remote_error}` : `已刪除分支 ${bname}，但遠端刪除失敗：${res.remote_error}`, true);
        } else {
          toast(forced ? `已強制刪除分支 ${bname}` : `已刪除分支 ${bname}`);
        }
      };
      await withBtnBusy(btn, '', async () => {
        try {
          const r = await api('/api/git-wb/branch-delete', { target_dir: $('targetDir').value.trim(), name: bname, force: false, delete_remote: deleteRemote });
          reportBranchDel(r, false);
          await inspectRepo();
        } catch (err) {
          const msg = (err && err.message) ? String(err.message) : '';
          if ((err && err.code === 'NOT_MERGED') || /not fully merged/i.test(msg)) {
            const okForce = await confirmDialog(`分支「${bname}」尚有未合併的提交，無法安全刪除。

是否改用強制刪除（git branch -D）？`, { title: '強制刪除未合併分支', confirmText: '強制刪除 (-D)', danger: true });
            if (!okForce) return;
            try {
              const r2 = await api('/api/git-wb/branch-delete', { target_dir: $('targetDir').value.trim(), name: bname, force: true, delete_remote: deleteRemote });
              reportBranchDel(r2, true);
              await inspectRepo();
            } catch (err2) { toast(err2.message || '強制刪除分支失敗', true); }
            return;
          }
          toast(msg || '刪除分支失敗', true);
        }
      });
    };
  });

  const remoteBranches = d.remote_branches || [];
  if ($('remoteBranchCountBadge')) $('remoteBranchCountBadge').textContent = String(remoteBranches.length);
  if ($('remoteBranchList')) {
    $('remoteBranchList').innerHTML = remoteBranches.length
      ? remoteBranches.map(rb => {
          const metaParts = [rb.short_hash, rb.subject, rb.author, rb.date].filter(Boolean);
          const metaLine = metaParts.length ? metaParts.join(' · ') : '尚無 Commit 資訊';
          const statusPill = rb.has_local
            ? '<span class="azu-pill ok" style="font-size:10.5px;">已有本地</span>'
            : '<span class="azu-pill warn" style="font-size:10.5px;">僅遠端</span>';
          const actionBtn = rb.has_local
            ? `<button type="button" class="azu-btn xs" data-sw-local-branch="${esc(rb.branch)}" title="切換至對應本地分支">切換本地</button>`
            : `<button type="button" class="azu-btn xs primary" data-checkout-remote="${esc(rb.full_name)}" title="檢出並建立追蹤此遠端分支的本地分支">檢出追蹤</button>`;
          return `<div class="gw-branch-card">
            <div style="min-width:0;flex:1;">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <span class="gw-ref remote" style="font-size:12px;">${esc(rb.full_name)}</span>
                ${protectPillHtml(rb.protected)}
                ${statusPill}
              </div>
              <div class="gw-branch-meta" title="${esc(metaLine)}">${esc(metaLine)}</div>
            </div>
            <div class="azu-row" style="gap:5px;flex-shrink:0;flex-wrap:wrap;">
              ${rb.short_hash ? `<button type="button" class="azu-btn xs" data-jump-commit="${esc(rb.short_hash)}" title="在分支樹定位此分支 HEAD">在分支樹定位</button>` : ''}
              ${protectBtnHtml(rb.branch, rb.protected, rb.remote)}
              ${actionBtn}
              ${rb.protected ? '' : `<button type="button" class="azu-btn xs danger" data-delete-remote-branch="${esc(rb.full_name)}" data-remote-name="${esc(rb.remote)}" data-remote-branch="${esc(rb.branch)}" title="直接刪除此遠端分支（git push --delete）">刪除遠端</button>`}
            </div>
          </div>`;
        }).join('')
      : '<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">尚無遠端分支（可點擊「Fetch 同步遠端」取得最新遠端分支）。</div>';

    if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips($('remoteBranchList'), { returnLabel: '分支管理' });
    $('remoteBranchList').querySelectorAll('[data-sw-local-branch]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        await switchBranchSmart(btn.dataset.swLocalBranch);
      };
    });
    $('remoteBranchList').querySelectorAll('[data-checkout-remote]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const ref = btn.dataset.checkoutRemote;
        await withBtnBusy(btn, '', async () => {
          try {
            const r = await api('/api/git-wb/remote-branch-checkout', { target_dir: $('targetDir').value.trim(), remote_ref: ref });
            toast(`已檢出並追蹤遠端分支 ${r.branch || ref}`);
            await inspectRepo();
          } catch (err) {
            toast((err && err.message) || '檢出遠端分支失敗', true);
          }
        });
      };
    });
    bindProtectToggle($('remoteBranchList'));
    $('remoteBranchList').querySelectorAll('[data-delete-remote-branch]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const full = btn.dataset.deleteRemoteBranch;
        const remote = btn.dataset.remoteName || 'origin';
        const branch = btn.dataset.remoteBranch || '';
        const ok = await confirmDialog(`確定要從遠端刪除分支「${full}」嗎？此操作會立即移除伺服器上的遠端分支。`, {
          title: '刪除遠端分支',
          confirmText: '刪除遠端分支',
          danger: true,
        });
        if (!ok) return;
        await withBtnBusy(btn, '', async () => {
          try {
            const r = await api('/api/git-wb/remote-branch-delete', { target_dir: $('targetDir').value.trim(), remote, branch });
            toast(r.remote_skipped ? `遠端分支已不存在，已清理過期參照 ${full}` : `已刪除遠端分支 ${full}`);
            await inspectRepo();
          } catch (err) {
            toast((err && err.message) || '刪除遠端分支失敗', true);
          }
        });
      };
    });
  }

  syncCommitBranchOptions(branches);
  if (state.commitBranch || state.commitQuery || state.commitAuthor || state.commitPath) {
    fetchCommitsPage(false);
  } else {
    state.commitsHasMore = Boolean(d.commits_has_more);
    renderCommitTree(d.commits || []);
  }

  state.tags = (d.tags || []).map(t => Object.assign({ sync: 'local' }, t));
  renderTagsList(state.tags);
}

function renderTagsList(tags) {
  const list = tags || [];
  const syncLabel = (s) => s === 'synced' ? ['ok', '已同步'] : (s === 'local_only' ? ['warn', '僅本機'] : (s === 'remote_only' ? ['info', '僅雲端'] : ['', '本機']));
  $('tagList').innerHTML = list.length ? list.map(t => {
    const [cls, lbl] = syncLabel(t.sync);
    const actBtn = t.sync === 'local_only'
      ? `<button type="button" class="azu-btn small primary" data-push-tag="${esc(t.name)}">推送至遠端</button>`
      : (t.sync === 'remote_only'
        ? `<button type="button" class="azu-btn small primary" data-pull-tag="${esc(t.name)}">拉取至本機</button>`
        : '');
    const activeCls = state.selectedTag === t.name ? ' active' : '';
    return `<div class="gw-row clickable${activeCls}" data-tag-row="${esc(t.name)}" data-tag-sync="${esc(t.sync || 'local')}">
      <div style="min-width:0;flex:1;">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <b class="mono" style="font-size:12.5px;">${esc(t.name)}</b>
          <span class="azu-pill ${cls}" style="font-size:10px;">${lbl}</span>
          ${t.short_sha ? `<code class="mono" style="font-size:11px;color:var(--accent);">${esc(t.short_sha)}</code>` : ''}
          <span style="color:var(--muted);font-size:11.5px;">${esc(t.date || '')}</span>
        </div>
        <div style="font-size:11.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px;">${esc(t.subject || '')}</div>
      </div>
      ${(actBtn || t.sha || t.short_sha) ? `<div class="azu-row" style="gap:6px;">${(t.sync !== 'remote_only' && (t.sha || t.short_sha)) ? `<button type="button" class="azu-btn xs" data-jump-commit="${esc(t.sha || t.short_sha)}" title="在分支樹定位此 Tag">在分支樹定位</button>` : ''}${actBtn}</div>` : ''}
    </div>`;
  }).join('') : '<div style="padding:12px;color:var(--muted);font-size:13px;">尚無 Tag。</div>';

  if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips($('tagList'), { returnLabel: 'Tag 管理' });
  $('tagList').querySelectorAll('[data-tag-row]').forEach(row => {
    row.onclick = () => loadTagDetail(row.dataset.tagRow, row.dataset.tagSync);
  });
  $('tagList').querySelectorAll('[data-push-tag]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      await withBtnBusy(btn, '', () => pushTagAndNotify(btn.dataset.pushTag));
    };
  });
  $('tagList').querySelectorAll('[data-pull-tag]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      await withBtnBusy(btn, '', () => syncRemoteTags());
    };
  });
}

async function pushTagAndNotify(name, afterFn) {
  try {
    await api('/api/git-wb/tag-push', { target_dir: $('targetDir').value.trim(), name });
    toast(`已推送 Tag ${name}`);
    if (typeof window.gwNotifyTagPushed === 'function') window.gwNotifyTagPushed(name);
    await loadTagRemoteStatus();
    if (typeof afterFn === 'function') await afterFn();
  } catch (err) { toast(err.message || '推送 Tag 失敗', true); }
}

async function loadTagRemoteStatus() {
  state.tagRemoteLoaded = true;
  const hint = $('tagSyncHint');
  if (hint) { hint.textContent = '比對遠端中...'; hint.className = 'azu-pill'; }
  try {
    const res = await api('/api/git-wb/tag-remote-status', { target_dir: $('targetDir').value.trim() });
    if (res && res.ok) {
      state.tags = res.tags || [];
      renderTagsList(state.tags);
      if (hint) {
        hint.textContent = res.remote_checked ? '已比對遠端' : '離線／無遠端';
        hint.className = 'azu-pill ' + (res.remote_checked ? 'ok' : 'warn');
      }
    }
  } catch (_) {
    if (hint) { hint.textContent = '比對失敗'; hint.className = 'azu-pill warn'; }
  }
}

async function syncRemoteTags() {
  const btn = $('syncTagsBtn');
  if (btn) btn.disabled = true;
  try {
    const res = await api('/api/git-wb/tag-sync', { target_dir: $('targetDir').value.trim() });
    if (res && res.ok) {
      state.tags = res.tags || [];
      renderTagsList(state.tags);
      if ($('tagSyncHint')) { $('tagSyncHint').textContent = '已同步遠端'; $('tagSyncHint').className = 'azu-pill ok'; }
      toast('已同步遠端 Tags');
      inspectRepo();
    }
  } catch (err) {
    toast(err.message || '同步遠端 Tags 失敗', true);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function loadTagDetail(name, syncState) {
  state.selectedTag = name;
  renderTagsList(state.tags || []);
  const pane = $('tagDetailPane');
  const acts = $('tagDetailActions');
  acts.innerHTML = '';
  if (syncState === 'remote_only') {
    acts.innerHTML = `<button type="button" class="azu-btn small primary" id="tdPullBtn">拉取至本機</button><button type="button" class="azu-btn small danger" id="tdDelRemBtn">刪除遠端 Tag</button>`;
    pane.innerHTML = `<div style="padding:12px;font-size:12.5px;color:var(--muted);"><div><code class="mono">${esc(name)}</code></div><div style="margin-top:4px;">此 Tag 目前僅存在於遠端，請先點擊「拉取至本機」以檢視完整 Commit 與異動檔案。</div></div>`;
    $('tdPullBtn').onclick = () => withBtnBusy($('tdPullBtn'), '', () => syncRemoteTags());
    $('tdDelRemBtn').onclick = async () => {
      const ok = await confirmDialog(['確定要刪除遠端 Tag', name].join(' '), { title: '刪除遠端 Tag', danger: true });
      if (!ok) return;
      await withBtnBusy($('tdDelRemBtn'), '', async () => {
        try {
          await api('/api/git-wb/tag-delete-remote', { target_dir: $('targetDir').value.trim(), name });
          toast(['已刪除遠端 Tag', name].join(' '));
          state.selectedTag = '';
          await loadTagRemoteStatus();
        } catch (err) { toast(err.message || '刪除遠端 Tag 失敗', true); }
      });
    };
    return;
  }
  pane.innerHTML = '<div style="padding:12px;color:var(--muted);font-size:12px;">載入 Tag 細項中...</div>';
  try {
    const d = await api('/api/git-wb/tag-detail', { target_dir: $('targetDir').value.trim(), name });
    const actBtns = [];
    if (state.githubUrl && name) {
      actBtns.push(`<a class="azu-btn small" href="${esc(state.githubUrl + '/releases/tag/' + encodeURIComponent(name))}" target="_blank" rel="noopener noreferrer" title="在 GitHub 開啟此 Tag / Release"><span data-svg="externalLink"></span><span>GitHub</span></a>`);
    }
    if (syncState === 'local_only' || syncState === 'local') {
      actBtns.push(`<button type="button" class="azu-btn small primary" id="tdPushBtn">推送至遠端</button>`);
    }
    actBtns.push(`<button type="button" class="azu-btn small danger" id="tdDelLocalBtn">刪除本機 Tag</button>`);
    if (syncState === 'synced') {
      actBtns.push(`<button type="button" class="azu-btn small danger" id="tdDelRemBtn">刪除遠端 Tag</button>`);
    }
    acts.innerHTML = actBtns.join('');
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(acts);
    if ($('tdPushBtn')) $('tdPushBtn').onclick = () => withBtnBusy($('tdPushBtn'), '', () => pushTagAndNotify(name, () => loadTagDetail(name, 'synced')));
    $('tdDelLocalBtn').onclick = async () => {
      const ok = await confirmDialog(['確定要刪除本機 Tag', name].join(' '), { title: '刪除本機 Tag', danger: true, confirmKey: 'git_wb.delete_local_tag', allowDontAsk: true });
      if (!ok) return;
      await withBtnBusy($('tdDelLocalBtn'), '', async () => {
        try {
          await api('/api/git-wb/tag-delete', { target_dir: $('targetDir').value.trim(), name });
          toast(['已刪除本機 Tag', name].join(' '));
          state.selectedTag = '';
          pane.innerHTML = '<div class="gw-diff-placeholder">已刪除本機 Tag。</div>';
          acts.innerHTML = '';
          await loadTagRemoteStatus();
          inspectRepo();
        } catch (err) { toast(err.message || '刪除本機 Tag 失敗', true); }
      });
    };
    if ($('tdDelRemBtn')) $('tdDelRemBtn').onclick = async () => {
      const ok = await confirmDialog(['確定要從遠端移除 Tag', name].join(' '), { title: '刪除遠端 Tag', danger: true });
      if (!ok) return;
      await withBtnBusy($('tdDelRemBtn'), '', async () => {
        try {
          await api('/api/git-wb/tag-delete-remote', { target_dir: $('targetDir').value.trim(), name });
          toast(['已刪除遠端 Tag', name].join(' '));
          await loadTagRemoteStatus();
          await loadTagDetail(name, 'local_only');
        } catch (err) { toast(err.message || '刪除遠端 Tag 失敗', true); }
      });
    };
    const tagCommitChip = (typeof window.gwRenderCommitChip === 'function' && d.sha)
      ? window.gwRenderCommitChip({
          sha: d.sha,
          short: d.short_sha || String(d.sha).slice(0, 7),
          subject: d.subject || '',
          date: d.date || '',
          local_exists: true,
          url: state.githubUrl ? state.githubUrl + '/commit/' + encodeURIComponent(d.sha) : '',
        }, { label: '指向 Commit' })
      : '';
    pane.innerHTML = [
      `<div style="display:flex;flex-direction:column;gap:8px;">`,
      `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;"><strong class="mono" style="font-size:14px;">${esc(d.name)}</strong><span style="font-size:12px;color:var(--muted);">${esc(d.author || '')} · ${esc(d.date || '')}</span></div>`,
      tagCommitChip,
      `<div style="font-size:13px;font-weight:600;">${esc(d.subject || '')}</div>`,
      d.body ? `<pre class="gw-detail-pre" data-resize-h-key="gw-tag-body">${esc(d.body)}</pre>` : '',
      d.tag_header ? `<div style="font-size:11.5px;color:var(--muted);">Tag 標頭</div><pre class="gw-detail-pre" data-resize-h-key="gw-tag-header">${esc(d.tag_header)}</pre>` : '',
      d.stat ? `<div style="font-size:11.5px;color:var(--muted);">異動檔案摘要</div><pre class="gw-detail-pre" data-resize-h-key="gw-tag-stat">${esc(d.stat)}</pre>` : '',
      `</div>`,
    ].join('');
    if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(pane, { returnLabel: `Tag ${d.name || name}` });
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(pane);
    if (typeof window.azuInitResizableBoxes === 'function') window.azuInitResizableBoxes();
  } catch (err) {
    pane.innerHTML = `<div style="padding:12px;color:var(--err);font-size:12px;">${esc(err.message || '讀取 Tag 細項失敗')}</div>`;
  }
}

const _GW_BG_FETCH_TTL_MS = 60 * 1000;
const _gwBgFetchAt = new Map();
let _gwBgFetchInFlight = '';
function _gwScheduleBgFetch(dir, opts) {
  const target = String(dir || '').trim();
  if (!target) return;
  const force = Boolean(opts && opts.force);
  const lastAt = _gwBgFetchAt.get(target) || 0;
  if (!force && (Date.now() - lastAt) < _GW_BG_FETCH_TTL_MS) return;
  if (_gwBgFetchInFlight === target) return;
  _gwBgFetchInFlight = target;
  const req = (typeof window.azuFetch === 'function')
    ? window.azuFetch('/api/git-wb/fetch', { method: 'POST', body: { target_dir: target }, label: false, silent: true, checkOk: false })
    : api('/api/git-wb/fetch', { target_dir: target });
  Promise.resolve(req).then((r) => {
    _gwBgFetchAt.set(target, Date.now());
    if (!r || !r.ok) return;
    if (state.lastRepoDir !== target || !state.data) return;
    const prevAhead = Number(state.data.ahead || 0);
    const prevBehind = Number(state.data.behind || 0);
    const nextAhead = Number(r.ahead || 0);
    const nextBehind = Number(r.behind || 0);
    if (nextAhead !== prevAhead || nextBehind !== prevBehind) {
      refreshChangesOnly();
      if (nextBehind > prevBehind) {
        toast(`遠端有 ${nextBehind} 筆新提交可 Pull`);
      }
    }
  }).catch(() => {}).finally(() => {
    if (_gwBgFetchInFlight === target) _gwBgFetchInFlight = '';
  });
}

async function inspectRepo(opts) {
  const curDir = ($('targetDir').value || '').trim();
  const repoChanged = Boolean(state.lastRepoDir && state.lastRepoDir !== curDir);
  if (repoChanged) {
    state.selectedChangePath = '';
    state.selectedCommit = '';
    state.selectedCommitFiles = 0;
    state.commitBranch = '';
    state.commitQuery = '';
    state.commitAuthor = '';
    state.commitPath = '';
    state.commits = [];
    state.commitsHasMore = false;
    state.commitsLoading = false;
    if ($('commitBranchSel')) $('commitBranchSel').value = '';
    if (_commitBranchPicker) _commitBranchPicker.setValue('', true);
    if ($('commitSearchInp')) $('commitSearchInp').value = '';
    if ($('commitAuthorInp')) $('commitAuthorInp').value = '';
    if ($('commitPathBar')) $('commitPathBar').style.display = 'none';
    if ($('commitFilterClearBtn')) $('commitFilterClearBtn').style.display = 'none';
    if ($('commitAmendChk')) $('commitAmendChk').checked = false;
    $('stashDiff').innerHTML = '<div class="gw-diff-placeholder">點選左側任一筆 Stash 檢視內容。</div>';
    $('commitDiff').innerHTML = '<div class="gw-diff-placeholder">點選左側任一筆 Commit 檢視變更內容。</div>';
    state.ruleTreeData = null;
    state.ruleTreeDirty = true;
    state.ruleSavedText = '';
    state.ruleDraftText = '';
      resetRuleHistory();
    state.ruleHighlightPat = '';
    state.ruleSelectedPath = '';
    if (state.activeTab === 'rules' && typeof loadRuleTree === 'function') loadRuleTree(false);
    if (typeof window.gwClearReleaseHandoff === 'function') window.gwClearReleaseHandoff(curDir);
  }
  state.lastRepoDir = curDir;
  state.ghLoaded = false;
  try {
    const res = await api('/api/git-wb/inspect', { target_dir: $('targetDir').value.trim() });
    state.lastInspectAt = Date.now();
    renderAll(res);
    if (res && res.is_git_repo !== false) {
      if (state.activeTab === 'github') {
        loadGithubOverview();
      } else if (state.activeTab === 'commits' && typeof loadGithubOverview === 'function') {
        loadGithubOverview({ silent: true });
      }
    }
    if (typeof window.gwSyncAdvancedRepo === 'function') {
      window.gwSyncAdvancedRepo(res, repoChanged);
    }
    if (res && res.is_git_repo !== false && !(opts && opts.skipBgFetch)) {
      _gwScheduleBgFetch(curDir, { force: Boolean(opts && opts.forceFetch) });
    }
  } catch (err) { toast(err.message || '掃描失敗', true); }
}

async function refreshChangesOnly() {
  if (!state.data || state.data.is_git_repo === false) {
    return inspectRepo();
  }
  try {
    const res = await api('/api/git-wb/status-only', { target_dir: $('targetDir').value.trim() });
    if (!res || res.is_git_repo === false) {
      return inspectRepo();
    }
    state.data = Object.assign({}, state.data, {
      branch: res.branch != null ? res.branch : state.data.branch,
      ahead: res.ahead != null ? res.ahead : state.data.ahead,
      behind: res.behind != null ? res.behind : state.data.behind,
      files: Array.isArray(res.files) ? res.files : [],
      op_state: res.op_state || state.data.op_state || { in_progress: '', conflict_files: [] },
      summary: Object.assign({}, state.data.summary || {}, res.summary || {}),
    });
    renderAll(state.data, { partialChangesOnly: true });
  } catch (err) {
    return inspectRepo();
  }
}

function bindCommitHistoryControls() {
  const brSel = $('commitBranchSel');
  const srch = $('commitSearchInp');
  const authInp = $('commitAuthorInp');
  const pathClearBtn = $('commitPathClearBtn');
  const clrBtn = $('commitFilterClearBtn');
  const moreBtn = $('commitLoadMoreBtn');
  const moreWrap = $('commitLoadMoreWrap');
  const syncClearVis = () => {
    if (clrBtn) clrBtn.style.display = (state.commitBranch || state.commitQuery || state.commitAuthor || state.commitPath) ? '' : 'none';
  };
  if (brSel) {
    brSel.onchange = () => {
      state.commitBranch = brSel.value || '';
      syncClearVis();
      fetchCommitsPage(false);
    };
  }
  if (srch) {
    srch.oninput = () => {
      state.commitQuery = (srch.value || '').trim();
      syncClearVis();
      if (state.commitSearchTimer) clearTimeout(state.commitSearchTimer);
      state.commitSearchTimer = setTimeout(() => {
        state.commitSearchTimer = null;
        fetchCommitsPage(false);
      }, 260);
    };
    srch.onkeydown = (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (state.commitSearchTimer) { clearTimeout(state.commitSearchTimer); state.commitSearchTimer = null; }
        state.commitQuery = (srch.value || '').trim();
        syncClearVis();
        fetchCommitsPage(false);
      }
    };
  }
  if (authInp) {
    authInp.oninput = () => {
      state.commitAuthor = (authInp.value || '').trim();
      syncClearVis();
      if (state.commitSearchTimer) clearTimeout(state.commitSearchTimer);
      state.commitSearchTimer = setTimeout(() => {
        state.commitSearchTimer = null;
        fetchCommitsPage(false);
      }, 260);
    };
    authInp.onkeydown = (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (state.commitSearchTimer) { clearTimeout(state.commitSearchTimer); state.commitSearchTimer = null; }
        state.commitAuthor = (authInp.value || '').trim();
        syncClearVis();
        fetchCommitsPage(false);
      }
    };
  }
  if (pathClearBtn) {
    pathClearBtn.onclick = () => {
      state.commitPath = '';
      if ($('commitPathBar')) $('commitPathBar').style.display = 'none';
      syncClearVis();
      fetchCommitsPage(false);
    };
  }
  if (clrBtn) {
    clrBtn.onclick = () => {
      if (state.commitSearchTimer) { clearTimeout(state.commitSearchTimer); state.commitSearchTimer = null; }
      state.commitBranch = '';
      state.commitQuery = '';
      state.commitAuthor = '';
      state.commitPath = '';
      if (brSel) brSel.value = '';
      if (srch) srch.value = '';
      if (authInp) authInp.value = '';
      if ($('commitPathBar')) $('commitPathBar').style.display = 'none';
      syncClearVis();
      fetchCommitsPage(false);
    };
  }
  if (moreBtn) {
    moreBtn.onclick = () => fetchCommitsPage(true);
  }
  if (moreWrap && typeof IntersectionObserver === 'function') {
    const scrollRoot = moreWrap.closest('.gw-tree-scroll') || null;
    const obs = new IntersectionObserver((entries) => {
      if (state.activeTab !== 'commits') return;
      if (!state.commitsHasMore || state.commitsLoading) return;
      if (entries.some(en => en.isIntersecting)) {
        fetchCommitsPage(true);
      }
    }, { root: scrollRoot, rootMargin: '120px' });
    obs.observe(moreWrap);
  }
}
bindCommitHistoryControls();

document.querySelectorAll('[data-tab]').forEach(b => { b.onclick = () => switchTab(b.dataset.tab); });
$('refreshBtn').onclick = () => inspectRepo({ forceFetch: true });
$('dlJsonBtn').onclick = () => {
  if (!state.data) { toast('請先執行掃描', true); return; }
  window.azuDownloadFile('git_workbench_report.json', state.data, 'application/json');
  toast('已下載 JSON 報告');
};
$('initRepoBtn').onclick = () => withBtnBusy($('initRepoBtn'), '', async () => {
  const branch = ($('initBranchInput').value || 'main').trim();
  const remote = ($('initRemoteInput').value || '').trim();
  const doCommit = $('initCommitChk').checked;
  const msg = ($('initCommitMsg').value || 'Initial commit').trim();
  try {
    const r = await api('/api/git-wb/init-repo', {
      target_dir: $('targetDir').value.trim(),
      default_branch: branch,
      remote_url: remote,
      initial_commit: doCommit,
      commit_message: msg,
      create_dir: !!($('initCreateDirChk') && $('initCreateDirChk').checked),
    });
    if (r.target_dir) { $('targetDir').value = r.target_dir; $('targetDir').dispatchEvent(new Event('change', { bubbles: true })); }
    toast(r.warning ? '已初始化 Git，但初始 Commit 已略過' : '已初始化 Git 儲存庫');
    await inspectRepo();
  } catch (err) { toast(err.message || '初始化 Git 失敗', true); }
});
$('stashPushBtn').onclick = () => withBtnBusy($('stashPushBtn'), '', async () => {
  try {
    await api('/api/git-wb/stash-push', { target_dir: $('targetDir').value.trim(), message: $('stashMsg').value.trim(), include_untracked: $('stashUntrackedChk').checked });
    $('stashMsg').value = '';
    toast('已建立 Stash 暫存');
    await inspectRepo();
  } catch (err) { toast(err.message || '建立 Stash 失敗', true); }
});
$('createTagBtn').onclick = async () => {
  const name = $('newTagName').value.trim();
  if (!name) { toast('請輸入 Tag 名稱', true); return; }
  await withBtnBusy($('createTagBtn'), '', async () => {
    try {
      await api('/api/git-wb/tag-create', { target_dir: $('targetDir').value.trim(), name, message: $('newTagMsg').value.trim() });
      $('newTagName').value = '';
      $('newTagMsg').value = '';
      toast(`已建立 Tag ${name}`);
      await inspectRepo();
    } catch (err) { toast(err.message || '建立 Tag 失敗', true); }
  });
};
$('createBranchBtn').onclick = async () => {
  const name = $('newBranchName').value.trim();
  if (!name) { toast('請輸入分支名稱', true); return; }
  await withBtnBusy($('createBranchBtn'), '', async () => {
    try {
      await api('/api/git-wb/branch-create', { target_dir: $('targetDir').value.trim(), name, checkout: true });
      $('newBranchName').value = '';
      toast(`已建立並切換至 ${name}`);
      await inspectRepo();
    } catch (err) { toast(err.message || '建立分支失敗', true); }
  });
};
$('cleanMergedBtn').onclick = async () => {
  const cleanable = (state.data && state.data.merged_cleanable) || [];
  if (!cleanable.length) {
    toast('目前沒有可清理的已合併分支');
    return;
  }
  let deleteRemote = false;
  const preview = cleanable.slice(0, 8).join('、') + (cleanable.length > 8 ? ` 等共 ${cleanable.length} 個` : '');
  const ok = await confirmDialog(`確定要清理以下 ${cleanable.length} 個已合併的本地分支嗎？

${preview}`, {
    title: '清理已合併分支',
    confirmText: '清理分支',
    danger: true,
    checkbox: {
      label: '同時刪除遠端分支（origin）',
      checked: false,
      onChange: (checked) => { deleteRemote = Boolean(checked); },
    },
  });
  if (!ok) return;
  await withBtnBusy($('cleanMergedBtn'), '', async () => {
    try {
      const r = await api('/api/git-wb/branch-clean-merged', { target_dir: $('targetDir').value.trim(), delete_remote: deleteRemote });
      const localCnt = (r.deleted || []).length;
      const remCnt = (r.remote_deleted || []).length;
      const remErrs = r.remote_failed || [];
      if (remErrs.length) {
        toast(`已清理 ${localCnt} 個本地分支（遠端刪除 ${remCnt} 個、失敗 ${remErrs.length} 個）`, true);
      } else if (deleteRemote && remCnt > 0) {
        toast(`已清理 ${localCnt} 個本地分支與 ${remCnt} 個遠端分支`);
      } else {
        toast(`已清理 ${localCnt} 個已合併分支`);
      }
      await inspectRepo();
    } catch (err) { toast(err.message || '清理分支失敗', true); }
  });
};
const syncCommitLen = () => {
  const first = ($('commitMsgInp').value || '').split('\n')[0].length;
  const el = $('commitLenHint');
  if (el) {
    el.textContent = `${first} / 72`;
    el.style.color = first > 72 ? 'var(--warn)' : 'var(--muted)';
  }
  syncCommitCmdPreview();
};
$('stageAllBtn').onclick = () => withBtnBusy($('stageAllBtn'), '', async () => {
  try {
    await api('/api/git-wb/stage', { target_dir: $('targetDir').value.trim(), stage_all: true, unstage: false });
    toast('已暫存全部變更');
    await refreshChangesOnly();
  } catch (err) { toast(err.message || '暫存失敗', true); }
});
$('unstageAllBtn').onclick = () => withBtnBusy($('unstageAllBtn'), '', async () => {
  try {
    await api('/api/git-wb/stage', { target_dir: $('targetDir').value.trim(), stage_all: true, unstage: true });
    toast('已取消全部暫存');
    await refreshChangesOnly();
  } catch (err) { toast(err.message || '取消暫存失敗', true); }
});
const runCommitAction = async (forceStageAll = false, pushAfter = false) => {
  const msg = $('commitMsgInp').value.trim();
  if (!msg) return toast('請輸入 Commit 訊息', true);
  const amend = Boolean($('commitAmendChk') && $('commitAmendChk').checked);
  const signoff = Boolean($('commitSignoffChk') && $('commitSignoffChk').checked);
  const noVerify = Boolean($('commitNoVerifyChk') && $('commitNoVerifyChk').checked);
  const curFiles = (state.data && state.data.files) || [];
  const hasStaged = curFiles.some(f => f.staged);
  let stageAll = !!forceStageAll;
  if (stageAll) {
    if (!curFiles.length && !amend) return toast('目前沒有可提交的變更', true);
  } else if (!hasStaged && !amend) {
    if (!curFiles.length) return toast('目前沒有可提交的變更', true);
    const ok = await confirmDialog(`目前尚未暫存任何檔案，要自動暫存全部 ${curFiles.length} 個變更並 Commit 嗎？`, { title: '全部暫存並 Commit', confirmText: '全部暫存並提交' });
    if (!ok) return;
    stageAll = true;
  }
  const btn = $('commitBtn');
  const otherBtn = $('stageCommitBtn');
  if (btn) { btn.disabled = true; btn.classList.add('is-busy'); }
  if (otherBtn) otherBtn.disabled = true;
  if (window.azuLoading) window.azuLoading(true, pushAfter ? '1/2 正在提交變更' : '正在提交變更');
  try {
    await api('/api/git-wb/commit', { target_dir: $('targetDir').value.trim(), message: msg, stage_all: stageAll, amend, signoff, no_verify: noVerify });
    $('commitMsgInp').value = ''; try { localStorage.removeItem('azu_gw_commit_draft'); } catch (_) {}
    if ($('commitAmendChk')) $('commitAmendChk').checked = false;
    if ($('commitSignoffChk')) $('commitSignoffChk').checked = false;
    if ($('commitNoVerifyChk')) $('commitNoVerifyChk').checked = false;
    syncCommitLen();
    state.repoTreeFiles = null;
    if (pushAfter) {
      if (window.azuLoadingUpdate) window.azuLoadingUpdate('2/2 正在推送至遠端');
      try {
        const pr = await api('/api/git-wb/push', { target_dir: $('targetDir').value.trim() });
        toast(`已提交並推送分支 ${pr.branch || ''}`.trim());
      } catch (perr) {
        if (!gwHandleGitActionError(perr && perr.message, { action: 'push', retryFn: _execPushOnce })) {
          toast(`Commit 已成功，但 Push 失敗：${perr.message || '請稍後手動推送'}`, true);
        }
      }
    } else {
      toast(amend ? '已修補上一筆 Commit (--amend)' : (stageAll ? '已暫存全部變更並 Commit 成功' : 'Commit 成功'));
    }
    if (window.azuLoadingUpdate) window.azuLoadingUpdate('正在更新工作區狀態');
    await inspectRepo();
  } catch (err) {
    if (!gwHandleGitActionError(err && err.message, { action: 'commit', retryFn: () => runCommitAction(stageAll, pushAfter) })) {
      toast(err.message || 'Commit 失敗', true);
    }
  }
  finally {
    if (window.azuLoading) window.azuLoading(false);
    if (btn) { btn.classList.remove('is-busy'); btn.disabled = false; }
    if (otherBtn) otherBtn.disabled = false;
  }
};
$('commitBtn').onclick = () => runCommitAction(false, false);
if ($('stageCommitBtn')) $('stageCommitBtn').onclick = () => runCommitAction(true, false);
if ($('commitPushBtn')) $('commitPushBtn').onclick = () => runCommitAction(false, true);
if ($('stageCommitPushBtn')) $('stageCommitPushBtn').onclick = () => runCommitAction(true, true);
$('commitMsgInp').addEventListener('input', syncCommitLen);
$('commitMsgInp').addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); runCommitAction(); }
});
async function _execFetchAction(triggerBtn, busyLabel) {
  const btn = triggerBtn || $('fetchBtn');
  const run = async () => {
    const dir = $('targetDir').value.trim();
    try {
      const r = await api('/api/git-wb/fetch', { target_dir: dir });
      _gwBgFetchAt.set(dir, Date.now());
      toast(`Fetch 完成（ahead ${r.ahead || 0} / behind ${r.behind || 0}）`);
      await inspectRepo({ skipBgFetch: true });
    } catch (err) { toast(err.message || 'Fetch 失敗', true); }
  };
  return btn ? withBtnBusy(btn, busyLabel || '…', run) : run();
}
if ($('fetchBtn')) $('fetchBtn').onclick = () => _execFetchAction($('fetchBtn'), 'Fetch…');
if ($('gwFetchBtn')) $('gwFetchBtn').onclick = () => _execFetchAction($('gwFetchBtn'), '…');
if ($('fetchPruneRemoteBtn')) $('fetchPruneRemoteBtn').onclick = () => _execFetchAction($('fetchPruneRemoteBtn'), '…');
const switchBranchScope = (scope) => {
  const isRemote = scope === 'remote';
  document.querySelectorAll('#branchScopeSeg [data-branch-scope]').forEach(b => {
    const active = b.dataset.branchScope === (isRemote ? 'remote' : 'local');
    b.classList.toggle('active', active);
    b.setAttribute('aria-selected', active ? 'true' : 'false');
  });
  if ($('branchPaneLocal')) $('branchPaneLocal').style.display = isRemote ? 'none' : 'flex';
  if ($('branchPaneRemote')) $('branchPaneRemote').style.display = isRemote ? 'flex' : 'none';
  document.querySelectorAll('#panel-branches [data-branch-pane-ctl]').forEach(el => {
    el.style.display = el.dataset.branchPaneCtl === (isRemote ? 'remote' : 'local') ? '' : 'none';
  });
};
document.querySelectorAll('#branchScopeSeg [data-branch-scope]').forEach(b => {
  b.onclick = () => switchBranchScope(b.dataset.branchScope);
});

let gwChangesFloatBar = null;
function syncChangesFloatBar() {
  const valid = new Set(((state.data && state.data.files) || []).map(f => f.path));
  Array.from(state.selectedChangePaths).forEach(p => { if (!valid.has(p)) state.selectedChangePaths.delete(p); });
  if (typeof window.azuCreateFloatingActionBar !== 'function') return;
  if (!gwChangesFloatBar) {
    gwChangesFloatBar = window.azuCreateFloatingActionBar({
      formatCount: (cnt) => `已選取 ${cnt} 個變更檔`,
      clearLabel: '取消全選',
      onClear: () => {
        state.selectedChangePaths.clear();
        if ($('changesList')) $('changesList').querySelectorAll('[data-chg-sel]').forEach(el => { el.checked = false; });
        syncChangesFloatBar();
      },
      actions: [
        {
          id: 'stage',
          label: '暫存選取',
          variant: 'primary',
          onClick: async () => {
            const paths = Array.from(state.selectedChangePaths);
            if (!paths.length) return;
            try {
              await api('/api/git-wb/stage', { target_dir: $('targetDir').value.trim(), paths, unstage: false });
              state.selectedChangePaths.clear();
              toast(`已暫存 ${paths.length} 個檔案`);
              await refreshChangesOnly();
            } catch (err) { toast(err.message || '批次暫存失敗', true); }
          },
        },
        {
          id: 'unstage',
          label: '取消暫存',
          onClick: async () => {
            const paths = Array.from(state.selectedChangePaths);
            if (!paths.length) return;
            try {
              await api('/api/git-wb/stage', { target_dir: $('targetDir').value.trim(), paths, unstage: true });
              state.selectedChangePaths.clear();
              toast(`已取消暫存 ${paths.length} 個檔案`);
              await refreshChangesOnly();
            } catch (err) { toast(err.message || '取消暫存失敗', true); }
          },
        },
        {
          id: 'discard',
          label: '備份並捨棄',
          variant: 'danger',
          onClick: async () => {
            const paths = Array.from(state.selectedChangePaths);
            if (!paths.length) return;
            const ok = await confirmDialog(`確定要備份並捨棄已勾選的 ${paths.length} 個檔案變更？`, { title: '批次捨棄變更', confirmText: '確認捨棄', danger: true });
            if (!ok) return;
            try {
              await api('/api/git-wb/discard-file', { target_dir: $('targetDir').value.trim(), paths });
              state.selectedChangePaths.clear();
              toast(`已備份並捨棄 ${paths.length} 個檔案`);
              await inspectRepo();
            } catch (err) { toast(err.message || '批次捨棄失敗', true); }
          },
        },
      ],
    });
  }
  const n = state.selectedChangePaths.size;
  gwChangesFloatBar.update(state.activeTab === 'changes' ? n : 0);
}

function syncCommitCmdPreview() {
  const el = $('gwCommitCmdPreview');
  if (!el) return;
  const msg = ($('commitMsgInp') && $('commitMsgInp').value.trim()) || '…';
  const parts = ['git commit'];
  if ($('commitSignoffChk') && $('commitSignoffChk').checked) parts.push('-s');
  if ($('commitNoVerifyChk') && $('commitNoVerifyChk').checked) parts.push('--no-verify');
  if ($('commitAmendChk') && $('commitAmendChk').checked) parts.push('--amend');
  parts.push(`-m "${msg.replace(/"/g, '\"').slice(0, 60)}"`);
  el.textContent = '$ ' + parts.join(' ');
}
['commitAmendChk', 'commitSignoffChk', 'commitNoVerifyChk'].forEach((id) => {
  const el = $(id);
  if (el) el.addEventListener('change', syncCommitCmdPreview);
});
syncCommitCmdPreview();
if ($('pullRebaseBtn')) $('pullRebaseBtn').onclick = () => withBtnBusy($('pullRebaseBtn'), 'Pull --rebase…', async () => {
  try {
    const r = await api('/api/git-wb/pull', { target_dir: $('targetDir').value.trim(), rebase: true });
    toast(`${r.branch || ''} 已完成 git pull --rebase`.trim());
    await inspectRepo();
  } catch (err) { toast(err.message || 'Pull --rebase 失敗', true); }
});
if ($('forcePushLeaseBtn')) $('forcePushLeaseBtn').onclick = async () => {
  const br = (state.data && state.data.branch) || 'HEAD';
  const ok = await confirmDialog(
    `將執行：$ git push --force-with-lease\n\n確定要以 --force-with-lease 安全強推分支「${br}」至遠端？`,
    { title: '安全強推（--force-with-lease）', confirmText: '確認強推', danger: true }
  );
  if (!ok) return;
  await withBtnBusy($('forcePushLeaseBtn'), '強推中…', async () => {
    try {
      const r = await api('/api/git-wb/push', { target_dir: $('targetDir').value.trim(), force_with_lease: true });
      toast(`已完成安全強推 ${r.branch || br}`);
      await inspectRepo();
    } catch (err) {
      const retryForce = async () => {
        const r2 = await api('/api/git-wb/push', { target_dir: $('targetDir').value.trim(), force_with_lease: true });
        toast(`已完成安全強推 ${r2.branch || br}`);
        await inspectRepo();
      };
      if (!gwHandleGitActionError(err && err.message, { action: 'push', retryFn: retryForce })) {
        toast(err.message || '安全強推失敗', true);
      }
    }
  });
};
window.gwRefreshChangesOnly = refreshChangesOnly;
if ($('gwContinueOpBtn')) $('gwContinueOpBtn').onclick = async () => {
  await withBtnBusy($('gwContinueOpBtn'), '繼續中…', async () => {
    try {
      const r = await api('/api/git-wb/continue-op', { target_dir: $('targetDir').value.trim() });
      toast(r.message || '操作已完成');
      await inspectRepo();
    } catch (e) {
      toast(e.message || '尚有未解決衝突或無法繼續', true);
      await refreshChangesOnly();
    }
  });
};
if ($('resetCommitBtn')) $('resetCommitBtn').onclick = async () => {
  if (!selectedCommitSha) return;
  const mode = await promptDialog(
    '輸入 Reset 模式（soft / mixed / hard，預設 mixed）：',
    'mixed',
    { title: 'Reset 至指定 Commit' }
  );
  if (!mode) return;
  const clean = mode.trim().toLowerCase();
  if (!['soft', 'mixed', 'hard'].includes(clean)) { toast('模式僅支援 soft / mixed / hard', true); return; }
  if (typeof window.gwRunResetCommit === 'function') await window.gwRunResetCommit(selectedCommitSha, clean);
};
if ($('exportCommitPatchBtn')) $('exportCommitPatchBtn').onclick = () => {
  if (!selectedCommitSha) return;
  if (typeof window.gwOpenAdvanced === 'function') window.gwOpenAdvanced('patch', { sha: selectedCommitSha });
};
if ($('gwAbortOpBtn')) $('gwAbortOpBtn').onclick = async () => {
  const op = (state.data && state.data.op_state && state.data.op_state.in_progress) || '操作';
  const ok = await confirmDialog(`確定要中止進行中的 ${op} 操作嗎？`, { title: '中止進行中的 Git 操作', confirmText: '確定中止', danger: true });
  if (!ok) return;
  await withBtnBusy($('gwAbortOpBtn'), '', async () => {
    try {
      const r = await api('/api/git-wb/abort-op', { target_dir: $('targetDir').value.trim() });
      toast(`已中止 ${r.aborted || op}`);
      await inspectRepo();
    } catch (err) { toast(err.message || '中止操作失敗', true); }
  });
};
const _GW_ERR_WORKFLOW_SCOPE_RE = /without\s+[`'"]?workflow[`'"]?\s+scope/i;
const _GW_ERR_NON_FF_RE = /non-fast-forward|fetch first|tip of your current branch is behind|remote contains work that you do/i;
const _GW_ERR_AUTH_RE = /authentication failed|could not read username|terminal prompts disabled|invalid username or (?:password|token)|permission to .* denied/i;
const _GW_ERR_AUTHOR_RE = /author identity unknown|please tell me who you are|unable to auto-detect email address/i;

function openRebasePushRecoveryWizard(retryFn) {
  if (typeof window.azuOpenStepperModal !== 'function') return false;
  const tgt = $('targetDir').value.trim();
  const br = (state.data && state.data.summary && state.data.summary.branch) || '';
  let didMutate = false;
  window.azuOpenStepperModal({
    id: 'gwRebasePushBackdrop',
    title: '遠端已有新進度 — Rebase 並重新推送',
    icon: 'gitBranch',
    overallBadge: { text: '待同步', cls: 'warn' },
    splitKey: 'gw_rebase_push_left',
    initialLog: '偵測到遠端分支領先本機（non-fast-forward）。將依序執行 git pull --rebase 與 git push。',
    footHint: '若 Rebase 過程遇到衝突，可關閉此視窗後直接在工作區解決衝突。',
    steps: [
      {
        id: '1',
        label: 'Rebase 拉取',
        title: '拉取遠端最新進度（git pull --rebase）',
        badge: '待執行',
        desc: '先將遠端的新 Commit 拉回本機並把本機 Commit 重播在其上方。',
        bodyHtml: '<div class="azu-row" style="gap:8px;flex-wrap:wrap;"><button type="button" class="azu-btn small primary" id="gwRpRunAllBtn">一鍵執行：Rebase 並推送</button><button type="button" class="azu-btn small" id="gwRpStep1Btn">僅執行步驟 1</button></div>',
      },
      {
        id: '2',
        label: '重新推送',
        title: '重新推送至遠端（git push）',
        badge: '等待步驟 1',
        desc: 'Rebase 完成且無衝突後，將本機分支推送至遠端。',
        bodyHtml: '<button type="button" class="azu-btn small primary" id="gwRpStep2Btn">執行推送</button>',
      },
    ],
    onClose: () => { if (didMutate) inspectRepo(); },
    onMount: (ctl) => {
      const runStep1 = async () => {
        ctl.setStep('1', { state: 'run', badge: '拉取中…', badgeCls: 'info' });
        ctl.setTermState('執行中', 'info');
        ctl.appendLog(`\n$ git pull --rebase${br ? ' origin ' + br : ''}`);
        try {
          const r = await api('/api/git-wb/pull', { target_dir: tgt, rebase: true });
          didMutate = true;
          ctl.appendLog(r.output || 'Rebase 同步完成');
          ctl.setStep('1', { state: 'ok', badge: '已完成', badgeCls: 'ok' });
          ctl.setTermState('完成', 'ok');
          return true;
        } catch (err) {
          didMutate = true;
          ctl.appendLog(`[ERROR] ${err.message || 'Pull --rebase 失敗'}`);
          ctl.setStep('1', { state: 'err', badge: '發生衝突或失敗', badgeCls: 'warn' });
          ctl.setOverall({ text: '需手動處理', cls: 'warn' });
          ctl.setTermState('失敗', 'warn');
          await inspectRepo();
          return false;
        }
      };
      const runStep2 = async () => {
        ctl.setStep('2', { state: 'run', badge: '推送中…', badgeCls: 'info' });
        ctl.setTermState('執行中', 'info');
        ctl.appendLog(`\n$ git push${br ? ' origin ' + br : ''}`);
        try {
          if (typeof retryFn === 'function') {
            await retryFn();
            ctl.appendLog('推送完成');
          } else {
            const r = await api('/api/git-wb/push', { target_dir: tgt });
            ctl.appendLog(r.output || `已推送分支 ${r.branch || br}`);
            await inspectRepo();
          }
          didMutate = true;
          ctl.setStep('2', { state: 'ok', badge: '已推送', badgeCls: 'ok' });
          ctl.setOverall({ text: '全部完成', cls: 'ok' });
          ctl.setTermState('完成', 'ok');
          return true;
        } catch (err) {
          ctl.appendLog(`[ERROR] ${err.message || 'Push 失敗'}`);
          ctl.setStep('2', { state: 'err', badge: '失敗', badgeCls: 'warn' });
          ctl.setOverall({ text: '推送失敗', cls: 'warn' });
          ctl.setTermState('失敗', 'warn');
          gwHandleGitActionError(err && err.message, { action: 'push' });
          return false;
        }
      };
      if (ctl.q('#gwRpStep1Btn')) ctl.q('#gwRpStep1Btn').onclick = () => withBtnBusy(ctl.q('#gwRpStep1Btn'), '執行中…', runStep1);
      if (ctl.q('#gwRpStep2Btn')) ctl.q('#gwRpStep2Btn').onclick = () => withBtnBusy(ctl.q('#gwRpStep2Btn'), '推送中…', runStep2);
      if (ctl.q('#gwRpRunAllBtn')) {
        ctl.q('#gwRpRunAllBtn').onclick = () => withBtnBusy(ctl.q('#gwRpRunAllBtn'), '執行中…', async () => {
          if (await runStep1()) await runStep2();
        });
      }
    },
  });
  return true;
}

function gwHandleGitActionError(errMsg, opts) {
  const msg = String(errMsg || '');
  const cfg = opts || {};
  const action = String(cfg.action || 'push');
  const retryFn = typeof cfg.retryFn === 'function' ? cfg.retryFn : null;
  const runRetry = async () => {
    if (!retryFn) return;
    try {
      await retryFn();
    } catch (rerr) {
      toast(rerr.message || '自動重試失敗，請手動再試一次', true);
    }
  };

  if (_GW_ERR_WORKFLOW_SCOPE_RE.test(msg)) {
    toast('Push 被拒：GitHub Token 缺少 workflow 權限，無法推送 .github/workflows/ 變更。', true);
    if (typeof window.gwOpenGhSetupModal === 'function') {
      confirmDialog(
        'GitHub 拒絕此次推送，因為目前的 OAuth Token 缺少 workflow 權限（無法建立或更新 .github/workflows/）。\n\n要立即開啟 GitHub CLI 補授權進度視窗嗎？',
        { title: '缺少 workflow 推送權限', confirmText: '立即補授權', cancelText: '稍後處理' }
      ).then((okGo) => {
        if (okGo) {
          window.gwOpenGhSetupModal({
            autoAction: 'refresh-scopes',
            onAfterDone: async () => {
              if (typeof loadGhRepoMeta === 'function') await loadGhRepoMeta();
              await runRetry();
            },
          });
        }
      });
    }
    return true;
  }

  if (action === 'push' && _GW_ERR_NON_FF_RE.test(msg)) {
    toast('Push 被拒：遠端分支已有新進度，需先同步再推送。', true);
    return openRebasePushRecoveryWizard(retryFn);
  }

  if ((action === 'push' || action === 'pull') && _GW_ERR_AUTH_RE.test(msg)) {
    toast('Git HTTPS 驗證失敗，請透過 GitHub CLI 啟用憑證同步或重新登入。', true);
    if (typeof window.gwOpenGhSetupModal === 'function') {
      confirmDialog(
        '遠端 HTTPS 驗證失敗。要立即開啟 GitHub CLI 引導視窗（可一鍵啟用 Git HTTPS 憑證同步或重新登入）嗎？',
        { title: '遠端驗證失敗', confirmText: '開啟引導視窗', cancelText: '稍後處理' }
      ).then((okGo) => {
        if (okGo) window.gwOpenGhSetupModal({ onAfterDone: runRetry });
      });
    }
    return true;
  }

  if (action === 'commit' && _GW_ERR_AUTHOR_RE.test(msg)) {
    toast('Commit 失敗：尚未設定 Git 作者姓名與 Email。', true);
    if (typeof window.gwOpenGhSetupModal === 'function') {
      confirmDialog(
        '此儲存庫尚未設定 Commit 作者（user.name / user.email）。要立即開啟設定視窗填寫並自動接續提交嗎？',
        { title: '尚未設定 Commit 作者', confirmText: '立即設定', cancelText: '稍後處理' }
      ).then((okGo) => {
        if (okGo) window.gwOpenGhSetupModal({ onAfterDone: runRetry });
      });
    }
    return true;
  }

  if (action === 'pull') {
    if (/not possible to fast-forward|diverging branches|non-fast-forward|need to specify how to reconcile/i.test(raw)) {
      toast('分支已分叉，無法直接 Fast-Forward Pull', true);
      confirmDialog(
        '本地與遠端分支已分叉，無法使用 fast-forward 直接拉取。是否改用 git pull --rebase 將本地提交變基到遠端最新狀態？',
        { title: '分支已分叉，改用 Rebase 拉取？', confirmText: '改用 Pull --rebase', cancelText: '稍後處理' }
      ).then(async (okRebase) => {
        if (!okRebase) return;
        try {
          const r = await api('/api/git-wb/pull', { target_dir: $('targetDir').value.trim(), rebase: true });
          toast([r.branch || '', '已透過 Rebase 同步完成'].join(' ').trim());
          await inspectRepo({ skipBgFetch: true });
        } catch (rebErr) {
          toast((rebErr && rebErr.message) || 'Pull --rebase 失敗，請改用同步精靈處理衝突', true);
        }
      });
      return true;
    }
    if (/local changes to the following files would be overwritten|untracked working tree files would be overwritten|cannot pull with rebase:.*unstaged|please commit or stash them/i.test(raw)) {
      toast('工作區有未提交變更，阻擋了 Pull', true);
      confirmDialog(
        '工作區尚有未提交或未追蹤的變更會被遠端覆蓋。要開啟「同步精靈」（或切換至 Stash 暫存）協助先暫存再拉取嗎？',
        { title: '工作區變更阻擋 Pull', confirmText: '開啟同步精靈', cancelText: '取消' }
      ).then((okWiz) => {
        if (!okWiz) return;
        if ($('openSyncWizBtn')) $('openSyncWizBtn').click();
        else if (typeof switchTab === 'function') switchTab('stash');
      });
      return true;
    }
  }

  return false;
}
window.gwHandleGitActionError = gwHandleGitActionError;

async function _execPullOnce() {
  const dir = $('targetDir').value.trim();
  const r = await api('/api/git-wb/pull', { target_dir: dir });
  _gwBgFetchAt.set(dir, Date.now());
  toast([r.branch || '', '已同步完成'].join(' ').trim());
  await inspectRepo({ skipBgFetch: true });
}
async function _execPushOnce() {
  const r = await api('/api/git-wb/push', { target_dir: $('targetDir').value.trim() });
  toast(`已推送分支 ${r.branch || ''}`.trim());
  await inspectRepo();
}
$('pullBtn').onclick = () => withBtnBusy($('pullBtn'), 'Pull…', async () => {
  try {
    await _execPullOnce();
  } catch (err) {
    if (!gwHandleGitActionError(err && err.message, { action: 'pull', retryFn: _execPullOnce })) {
      toast(err.message || 'Pull 失敗', true);
    }
  }
});
$('pushBtn').onclick = () => withBtnBusy($('pushBtn'), 'Push…', async () => {
  try {
    await _execPushOnce();
  } catch (err) {
    if (!gwHandleGitActionError(err && err.message, { action: 'push', retryFn: _execPushOnce })) {
      toast(err.message || 'Push 失敗', true);
    }
  }
});

$('undoCommitBtn').onclick = () => withBtnBusy($('undoCommitBtn'), '', async () => {
  try {
    await api('/api/git-wb/undo-last-commit', { target_dir: $('targetDir').value.trim() });
    toast('已撤銷上一筆未 Push Commit（變更保留於暫存區）');
    await inspectRepo();
  } catch (err) { toast(err.message || '撤銷失敗', true); }
});
$('revertCommitBtn').onclick = async () => {
  if (!state.selectedCommit) return;
  const commits = (state.commits && state.commits.length) ? state.commits : ((state.data && Array.isArray(state.data.commits)) ? state.data.commits : []);
  const target = commits.find(c => c.hash === state.selectedCommit) || {};
  const branch = (state.data && state.data.branch) || 'HEAD';
  const dirtyFiles = (state.data && state.data.summary && state.data.summary.dirty_files) || 0;
  const isMerge = Array.isArray(target.parents) && target.parents.length > 1;
  const isHead = !!target.is_head;
  const shortHash = target.short || state.selectedCommit.slice(0, 7);
  const subj = target.subject || '';
  const lines = [
    'Revert 會建立一筆新的「反向 Commit」來抵銷該筆提交的修改（不會刪除歷史，但會直接改動目前分支的檔案）。',
    '',
    ['目標分支', branch].join('：'),
    ['對象 Commit', shortHash + (subj ? ' · ' + subj : '')].join('：'),
  ];
  if (state.selectedCommitFiles > 0) {
    lines.push(['影響檔案數', String(state.selectedCommitFiles)].join('：'));
  }
  const warnings = [];
  if (dirtyFiles > 0) {
    warnings.push('警告：目前工作區有未提交變更，Revert 可能會失敗或產生衝突，建議先 Commit 或 Stash。');
  }
  if (isMerge) {
    warnings.push('警告：此筆為合併（Merge）Commit，一般 Revert 通常會被 Git 拒絕。');
  }
  if (!isHead) {
    warnings.push('注意：此筆並非最新提交（HEAD），還原較早的紀錄容易與後續提交衝突。');
  }
  if (warnings.length) {
    lines.push('', ...warnings);
  }
  const ok = await confirmDialog(lines.join('\n'), {
    title: '確認執行 Git Revert',
    confirmText: '確定執行 Revert',
    cancelText: '取消',
    danger: true,
  });
  if (!ok) return;
  try {
    await api('/api/git-wb/revert-commit', { target_dir: $('targetDir').value.trim(), hash: state.selectedCommit });
    toast('已完成安全 Revert 提交');
    await inspectRepo();
  } catch (err) { toast(err.message || 'Revert 失敗', true); }
};

if ($('branchFromCommitBtn')) $('branchFromCommitBtn').onclick = async () => {
  if (!state.selectedCommit) return;
  const shortH = state.selectedCommit.slice(0, 7);
  const name = await promptDialog(`從 Commit ${shortH} 建立新分支並切換，請輸入分支名稱：`, '', { title: '從指定 Commit 建立分支' });
  if (!name || !name.trim()) return;
  await withBtnBusy($('branchFromCommitBtn'), '', async () => {
    try {
      await api('/api/git-wb/branch-create', { target_dir: $('targetDir').value.trim(), name: name.trim(), checkout: true, start_point: state.selectedCommit });
      toast(`已從 ${shortH} 建立並切換至分支 ${name.trim()}`);
      await inspectRepo();
    } catch (err) { toast(err.message || '建立分支失敗', true); }
  });
};
if ($('tagFromCommitBtn')) $('tagFromCommitBtn').onclick = async () => {
  if (!state.selectedCommit) return;
  const shortH = state.selectedCommit.slice(0, 7);
  const name = await promptDialog(`在 Commit ${shortH} 補打 Annotated Tag，請輸入 Tag 名稱（如 v1.2.0）：`, '', { title: '在指定 Commit 補打 Tag' });
  if (!name || !name.trim()) return;
  await withBtnBusy($('tagFromCommitBtn'), '', async () => {
    try {
      await api('/api/git-wb/tag-create', { target_dir: $('targetDir').value.trim(), name: name.trim(), target_ref: state.selectedCommit });
      toast(`已在 ${shortH} 建立 Tag ${name.trim()}`);
      await inspectRepo();
    } catch (err) { toast(err.message || '建立 Tag 失敗', true); }
  });
};
if ($('cherryPickBtn')) $('cherryPickBtn').onclick = async () => {
  if (!state.selectedCommit) return;
  const shortH = state.selectedCommit.slice(0, 7);
  const ok = await confirmDialog(`確定要將 Commit ${shortH} 套用（Cherry-pick）至目前分支嗎？

若發生衝突會自動中止以保持工作區乾淨。`, { title: '確認 Cherry-pick', confirmText: '執行 Cherry-pick' });
  if (!ok) return;
  await withBtnBusy($('cherryPickBtn'), '', async () => {
    try {
      await api('/api/git-wb/cherry-pick', { target_dir: $('targetDir').value.trim(), hash: state.selectedCommit });
      toast(`已完成 Cherry-pick ${shortH}`);
      await inspectRepo();
    } catch (err) { toast(err.message || 'Cherry-pick 失敗', true); }
  });
};


// Conventional Commits quick prefix bar
document.querySelectorAll('#gwCcChips [data-cc]').forEach((btn) => {
  btn.onclick = () => {
    const inp = $('commitMsgInp');
    if (!inp) return;
    const prefix = `${btn.dataset.cc}: `;
    const cur = inp.value || '';
    const replaced = /^(feat|fix|docs|refactor|chore|test|style|perf|build|ci)(\([^)]*\))?:\s*/i.test(cur)
      ? cur.replace(/^(feat|fix|docs|refactor|chore|test|style|perf|build|ci)(\([^)]*\))?:\s*/i, prefix)
      : (prefix + cur);
    inp.value = replaced;
    inp.focus();
    inp.dispatchEvent(new Event('input'));
  };
});

// Quick File History jump

// Shared Commit Tracking Chip & Jump-to-Commit Graph Navigation
window.gwRenderCommitChip = (info, opts) => {
  if (!info || (!info.sha && !info.ref)) return '';
  const o = opts || {};
  const label = String(o.label || '追蹤 Commit');
  const sha = String(info.sha || '').trim();
  const shortSha = String(info.short || (sha ? sha.slice(0, 7) : '')).trim();
  const ref = String(info.ref || '').trim();
  const subj = String(info.subject || '').trim();
  const dt = String(info.date || '').trim();
  const ghUrl = String(info.url || '').trim();
  const localOk = Boolean(info.local_exists && sha);
  const refBadge = (info.is_branch && ref && ref !== sha)
    ? `<span class="gw-ref branch" style="font-size:10.5px;">${esc(ref)}</span>`
    : '';
  const shaBadge = shortSha
    ? `<code class="azu-pill mono" style="font-size:11px;padding:1px 7px;">${esc(shortSha)}</code>`
    : (ref ? `<code class="azu-pill mono" style="font-size:11px;padding:1px 7px;">${esc(ref)}</code>` : '');
  const metaParts = [];
  if (subj) metaParts.push(esc(subj));
  if (dt) metaParts.push(esc(dt));
  const metaHtml = metaParts.length
    ? `<span class="gw-commit-chip-meta" title="${esc(subj)}">${metaParts.join(' · ')}</span>`
    : '';
  const jumpBtn = localOk
    ? `<button type="button" class="azu-btn small" data-jump-commit="${esc(sha)}" title="在分支樹定位此 Commit">在分支樹定位</button>`
    : `<span class="azu-pill warn" style="font-size:10.5px;">本地尚無此 Commit（請先 Fetch）</span>`;
  const ghLink = ghUrl
    ? `<a class="azu-btn small" href="${esc(ghUrl)}" target="_blank" rel="noopener noreferrer" title="在 GitHub 開啟此 Commit"><span data-svg="externalLink"></span></a>`
    : '';
  return `<div class="gw-commit-chip">
    <div class="gw-commit-chip-left">
      <span class="gw-commit-chip-label">${esc(label)}</span>
      ${refBadge}${shaBadge}${metaHtml}
    </div>
    <div class="gw-commit-chip-actions">${jumpBtn}${ghLink}</div>
  </div>`;
};

const _gwJumpOptsMap = new WeakMap();
const _TAB_LABELS = {
  changes: '工作區變更',
  stash: 'Stash 暫存',
  branches: '分支管理',
  commits: '分支樹',
  tags: 'Tag 管理',
  github: 'GitHub 操作',
  rules: '規則預覽',
  advanced: '進階工具',
};

window.gwBindCommitChips = (container, opts) => {
  if (!container) return;
  _gwJumpOptsMap.set(container, opts || {});
  if (container.dataset.gwJumpBound === '1') return;
  container.dataset.gwJumpBound = '1';
  container.addEventListener('click', (e) => {
    const btn = e.target && e.target.closest ? e.target.closest('[data-jump-commit]') : null;
    if (!btn || !container.contains(btn)) return;
    e.preventDefault();
    e.stopPropagation();
    const targetSha = btn.dataset.jumpCommit || '';
    if (!targetSha) return;
    const o = _gwJumpOptsMap.get(container) || {};
    if (typeof o.onBeforeJump === 'function') o.onBeforeJump(targetSha);
    window.gwJumpToCommit(targetSha, o);
  });
};

window.gwJumpToCommit = async (sha, opts) => {
  const want = String(sha || '').trim().toLowerCase();
  if (!want) return;
  const o = opts || {};
  const prevTab = state.activeTab;
  const shouldSaveBack = o.recordBack !== false && (prevTab !== 'commits' || typeof o.reopen === 'function');
  if (o.closeModal !== false) {
    document.querySelectorAll('.azu-modal-backdrop.open, .gw-modal-backdrop.open').forEach(el => {
      el.classList.remove('open');
    });
  }
  switchTab('commits');
  if (shouldSaveBack) {
    state.jumpBackCtx = {
      fromTab: prevTab,
      label: o.returnLabel || _TAB_LABELS[prevTab] || '跳轉前',
      reopen: typeof o.reopen === 'function' ? o.reopen : null,
    };
    syncJumpBackBtn();
  }
  const findLocalMatch = () => (state.commits || []).find(c => {
    const h = String(c.hash || '').toLowerCase();
    return h === want || h.startsWith(want) || want.startsWith(h);
  });
  let match = findLocalMatch();
  if (!match && (state.commitBranch || state.commitQuery || state.commitAuthor || state.commitPath)) {
    state.commitBranch = '';
    state.commitQuery = '';
    state.commitAuthor = '';
    state.commitPath = '';
    if ($('commitBranchSel')) $('commitBranchSel').value = '';
    if (_commitBranchPicker) _commitBranchPicker.setValue('', true);
    if ($('commitSearchInp')) $('commitSearchInp').value = '';
    if ($('commitAuthorInp')) $('commitAuthorInp').value = '';
    if ($('commitPathBar')) $('commitPathBar').style.display = 'none';
    if ($('commitFilterClearBtn')) $('commitFilterClearBtn').style.display = 'none';
    await fetchCommitsPage(false);
    match = findLocalMatch();
  }
  if (!match && !(state.commits || []).length) {
    await fetchCommitsPage(false);
    match = findLocalMatch();
  }
  let tries = 0;
  while (!match && state.commitsHasMore && tries < 2) {
    tries += 1;
    await fetchCommitsPage(true);
    match = findLocalMatch();
  }
  if (match) {
    const row = $('commitList')?.querySelector(`[data-commit="${match.hash}"]`);
    if (row) {
      if (typeof window.azuScrollCardIntoView === 'function') {
        window.azuScrollCardIntoView(null, row, { align: 'center', padTop: 12, sync: true });
      } else {
        row.scrollIntoView({ block: 'center', behavior: 'smooth' });
      }
      row.classList.remove('gw-jump-flash');
      void row.offsetWidth;
      row.classList.add('gw-jump-flash');
      setTimeout(() => row.classList.remove('gw-jump-flash'), 1800);
      if (state.selectedCommit !== match.hash || !$('commitDiff')?.children.length) {
        if (state.selectedCommit === match.hash) state.selectedCommit = '';
        await row.onclick();
      }
      return;
    }
  }
  // Fallback: load direct commit diff if older than loaded history
  const diffBox = $('commitDiff');
  if (diffBox) diffBox.innerHTML = '<div class="gw-diff-placeholder">載入 Commit Diff 中…</div>';
  try {
    const r = await api('/api/git-wb/commit-diff', {
      target_dir: $('targetDir').value.trim(),
      hash: sha,
      ignore_ws: localStorage.getItem('azu_gw_diff_ignore_ws') === '1',
    });
    state.selectedCommit = sha;
    state.selectedCommitFiles = Array.isArray(r.file_diffs) ? r.file_diffs.length : 0;
    $('commitList')?.querySelectorAll('[data-commit]').forEach(el => el.classList.remove('active'));
    if (state.graphLayout) drawCommitGraph(state.graphLayout);
    syncSelectedCommitUi(sha);
    if (diffBox) renderDiffViewer(diffBox, r, '此筆 Commit 沒有檔案文字差異。');
    toast('此 Commit 位於較早歷史，已直接開啟 Diff。');
  } catch (err) {
    if (diffBox) diffBox.innerHTML = `<div class="gw-diff-placeholder">${esc(err.message || '本地尚無此 Commit，請先執行 Fetch。')}</div>`;
    toast('本地尚無此 Commit，請先執行 Fetch。', true);
  }
};

if ($('gwJumpBackBtn')) {
  $('gwJumpBackBtn').onclick = () => {
    const ctx = state.jumpBackCtx;
    if (!ctx) return;
    state.jumpBackCtx = null;
    syncJumpBackBtn();
    if (ctx.fromTab && ctx.fromTab !== state.activeTab) switchTab(ctx.fromTab);
    if (typeof ctx.reopen === 'function') ctx.reopen();
  };
}
['gwBranchReturnGraphBtn', 'gwTagReturnGraphBtn'].forEach(btnId => {
  const btn = $(btnId);
  if (!btn) return;
  btn.onclick = () => {
    const ctx = state.returnToGraphCtx;
    state.returnToGraphCtx = null;
    syncReturnToGraphBtns();
    if (ctx && ctx.sha) {
      window.gwJumpToCommit(ctx.sha, { recordBack: false });
    } else {
      switchTab('commits');
    }
  };
});

// Quick File History jump
window.gwOpenFileHistory = (relPath) => {
  if (!relPath) return;
  const prevTab = state.activeTab;
  state.commitPath = relPath;
  if ($('commitPathChip')) $('commitPathChip').textContent = `檔案：${relPath}`;
  if ($('commitPathBar')) $('commitPathBar').style.display = 'flex';
  if ($('commitFilterClearBtn')) $('commitFilterClearBtn').style.display = '';
  switchTab('commits');
  if (prevTab !== 'commits') {
    state.jumpBackCtx = { fromTab: prevTab, label: _TAB_LABELS[prevTab] || '跳轉前', reopen: null };
    syncJumpBackBtn();
  }
  fetchCommitsPage(false);
};
function _canAutoRefreshGit() {
  if (localStorage.getItem('azu_gw_auto_refresh') === '0') return false;
  if (document.hidden) return false;
  if (document.querySelector('.azu-modal-backdrop.open, .azu-cmdp-backdrop.open')) return false;
  const ae = document.activeElement;
  if (ae && (ae.id === 'commitMsgInp' || ae.tagName === 'TEXTAREA')) return false;
  return true;
}
async function ensureFreshGitState(opts) {
  const cfg = opts || {};
  const maxAgeMs = typeof cfg.maxAgeMs === 'number' ? cfg.maxAgeMs : 1500;
  const force = Boolean(cfg.force);
  const stale = !state.data || !state.lastInspectAt || (Date.now() - state.lastInspectAt > maxAgeMs);
  if (force || stale) {
    try { await inspectRepo(); } catch (_) {}
  }
}
window.gwInspectRepo = inspectRepo;
window.gwEnsureFreshState = ensureFreshGitState;

if ($('gwChangeFileHistBtn')) $('gwChangeFileHistBtn').onclick = () => {
  if (state.selectedChangePath) window.gwOpenFileHistory(state.selectedChangePath);
};
if ($('gwChangeFileBlameBtn')) $('gwChangeFileBlameBtn').onclick = () => {
  if (state.selectedChangePath && typeof window.gwOpenAdvanced === 'function') {
    window.gwOpenAdvanced('blame', { path: state.selectedChangePath });
  }
};
if ($('gwHunkStageBtn')) $('gwHunkStageBtn').onclick = () => {
  const cur = window.gwCurrentChangeDiff;
  if (cur && typeof window.gwOpenHunkStageModal === 'function') {
    window.gwOpenHunkStageModal(cur.path, cur.diff, cur.staged);
  }
};

// Git Workbench keyboard shortcuts (Alt+1..8 tabs, r refresh, ? shortcut help)
document.addEventListener('keydown', (e) => {
  const tag = (e.target && e.target.tagName || '').toLowerCase();
  const inInput = tag === 'input' || tag === 'textarea' || tag === 'select' || (e.target && e.target.isContentEditable);
  if (e.altKey && !e.ctrlKey && !e.metaKey && e.key >= '1' && e.key <= '8') {
    const tabs = ['changes', 'stash', 'branches', 'commits', 'tags', 'github', 'rules', 'advanced'];
    const t = tabs[Number(e.key) - 1];
    if (t) { e.preventDefault(); switchTab(t); }
    return;
  }
  if (inInput || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === 'r' || e.key === 'R') {
    e.preventDefault();
    inspectRepo();
  } else if (e.key === '?') {
    e.preventDefault();
    const helpText = [
      'Alt + 1 ~ 8：切換工作台分頁（變更／Stash／分支／提交／Tag／GitHub／規則／進階）',
      'Ctrl + Enter：於 Commit 訊息框直接提交',
      'R：重新掃描目前倉庫狀態',
      'Ctrl + K：開啟全域命令面板（快速切換工具與指令）',
      '?：開啟此快捷鍵說明',
    ].join('\n');
    if (typeof window.azuAlert === 'function') window.azuAlert(helpText, { title: 'Git 工作台快捷鍵' });
    else toast(helpText);
  }
});


// --- Commit Box Collapse, Diff Ignore-WS, Recent Messages & Draft, Focus Auto-Refresh, Command Palette ---
(function initGwExtraErgonomics() {
  // 1. Commit Box collapse toggle (keeps a 1-line quick bar visible when collapsed)
  const toggleBtn = $('gwCommitBoxToggleBtn');
  const commitBox = $('gwCommitBox') || document.querySelector('#panel-changes .gw-commit-box');
  const msgInp = $('commitMsgInp');
  const quickExpandBtn = $('gwCommitQuickExpandBtn');
  const syncQuickDraftPreview = () => {
    if (!quickExpandBtn || !msgInp) return;
    const firstLine = (msgInp.value || '').trim().split('\n')[0].trim();
    if (firstLine) {
      quickExpandBtn.textContent = firstLine.length > 32 ? `草稿：${firstLine.slice(0, 32)}…` : `草稿：${firstLine}`;
      quickExpandBtn.classList.add('has-draft');
    } else {
      quickExpandBtn.textContent = '展開輸入 Commit 訊息…';
      quickExpandBtn.classList.remove('has-draft');
    }
  };
  const setCommitBoxCollapsed = (collapsed, focusInput = false) => {
    try { localStorage.setItem('azu_gw_commit_box_collapsed', collapsed ? '1' : '0'); } catch (_) {}
    if (commitBox) commitBox.classList.toggle('is-collapsed', collapsed);
    if (toggleBtn) toggleBtn.textContent = collapsed ? '展開提交區' : '折疊提交區';
    syncQuickDraftPreview();
    if (!collapsed && focusInput && msgInp) setTimeout(() => msgInp.focus(), 20);
  };
  if (toggleBtn && commitBox) {
    toggleBtn.addEventListener('click', () => {
      const next = localStorage.getItem('azu_gw_commit_box_collapsed') !== '1';
      setCommitBoxCollapsed(next, !next);
    });
    setCommitBoxCollapsed(localStorage.getItem('azu_gw_commit_box_collapsed') === '1', false);
  }
  if (quickExpandBtn) {
    quickExpandBtn.addEventListener('click', () => setCommitBoxCollapsed(false, true));
  }
  if ($('gwQuickCommitBtn')) {
    $('gwQuickCommitBtn').addEventListener('click', () => {
      if (msgInp && msgInp.value.trim()) {
        runCommitAction(false, false);
      } else {
        setCommitBoxCollapsed(false, true);
      }
    });
  }
  if ($('gwQuickFetchBtn')) $('gwQuickFetchBtn').addEventListener('click', () => _execFetchAction($('gwQuickFetchBtn'), '…'));
  if ($('gwQuickPullBtn')) $('gwQuickPullBtn').addEventListener('click', () => { if ($('pullBtn')) $('pullBtn').click(); });
  if ($('gwQuickPushBtn')) $('gwQuickPushBtn').addEventListener('click', () => { if ($('pushBtn')) $('pushBtn').click(); });

  // 1b. Split Commit dropdown menu (uses template .azu-menu-wrap + azuBindDropdownMenu)
  const splitWrap = $('gwCommitSplitWrap');
  const splitBtn = $('gwCommitSplitMenuBtn');
  if (splitWrap && splitBtn && typeof window.azuBindDropdownMenu === 'function') {
    window.azuBindDropdownMenu(splitWrap, splitBtn, { align: 'right' });
  }

  // 1c. Conventional Commit prefix chips toggle
  const ccToggleBtn = $('gwCcToggleBtn');
  const ccChips = $('gwCcChips');
  if (ccToggleBtn && ccChips) {
    const applyCcState = (open) => {
      ccChips.classList.toggle('is-hidden', !open);
      ccToggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      ccToggleBtn.textContent = open ? '前綴 ▴' : '前綴 ▾';
    };
    applyCcState(localStorage.getItem('azu_gw_cc_chips_open') === '1');
    ccToggleBtn.addEventListener('click', () => {
      const next = ccChips.classList.contains('is-hidden');
      try { localStorage.setItem('azu_gw_cc_chips_open', next ? '1' : '0'); } catch (_) {}
      applyCcState(next);
    });
  }

  // 2. Diff Ignore Whitespace (-w) toggle
  const syncIgnoreWsBtns = () => {
    const on = localStorage.getItem('azu_gw_diff_ignore_ws') === '1';
    ['gwDiffIgnoreWsBtn', 'gwCommitIgnoreWsBtn'].forEach((id) => {
      const b = $(id);
      if (b) b.classList.toggle('primary', on);
    });
  };
  const toggleIgnoreWs = () => {
    const next = localStorage.getItem('azu_gw_diff_ignore_ws') !== '1';
    try { localStorage.setItem('azu_gw_diff_ignore_ws', next ? '1' : '0'); } catch (_) {}
    syncIgnoreWsBtns();
    if (typeof window.gwReloadActiveChangeDiff === 'function') {
      window.gwReloadActiveChangeDiff();
    }
    if (state.selectedCommit) {
      const activeRow = document.querySelector('#commitsList .gw-commit-row.active');
      if (activeRow) activeRow.click();
    }
  };
  ['gwDiffIgnoreWsBtn', 'gwCommitIgnoreWsBtn'].forEach((id) => {
    const b = $(id);
    if (b) b.addEventListener('click', toggleIgnoreWs);
  });
  syncIgnoreWsBtns();

  // 3. Auto-save commit draft
  if (msgInp) {
    try {
      const savedDraft = localStorage.getItem('azu_gw_commit_draft') || '';
      if (savedDraft && !msgInp.value) {
        msgInp.value = savedDraft;
        msgInp.dispatchEvent(new Event('input'));
      }
    } catch (_) {}
    msgInp.addEventListener('input', () => {
      try { localStorage.setItem('azu_gw_commit_draft', msgInp.value || ''); } catch (_) {}
      syncQuickDraftPreview();
    });
    syncQuickDraftPreview();
  }

  // 3b. Clickable "目前分支" KPI card -> Branch Switcher Popover (uses template .azu-picker-pop)
  let branchPop = document.getElementById('gwBranchSwitcherPop');
  if (!branchPop) {
    branchPop = document.createElement('div');
    branchPop.id = 'gwBranchSwitcherPop';
    branchPop.className = 'azu-picker-pop gw-branch-pop-fixed';
    branchPop.setAttribute('role', 'listbox');
    document.body.appendChild(branchPop);
  }
  const closeBranchPop = () => {
    branchPop.classList.remove('open');
    const trig = $('gwBranchStatTrigger');
    if (trig) {
      trig.classList.remove('is-open');
      trig.setAttribute('aria-expanded', 'false');
    }
  };
  if (typeof window.azuRegisterPopover === 'function') {
    window.azuRegisterPopover(branchPop, closeBranchPop);
  }
  document.addEventListener('click', (e) => {
    if (!branchPop.classList.contains('open')) return;
    const trig = $('gwBranchStatTrigger');
    if (!branchPop.contains(e.target) && (!trig || !trig.contains(e.target))) closeBranchPop();
  });
  const renderBranchPopList = (filterText = '') => {
    const listEl = branchPop.querySelector('#gwBranchPopList');
    if (!listEl) return;
    const q = String(filterText || '').trim().toLowerCase();
    const branches = (state.data && Array.isArray(state.data.branches)) ? state.data.branches : [];
    const curName = (state.data && state.data.branch) || '';
    const filtered = branches.filter((b) => !q || String(b.name || '').toLowerCase().includes(q));
    if (!filtered.length) {
      listEl.innerHTML = '<div class="azu-picker-empty">找不到符合的本地分支</div>';
      return;
    }
    listEl.innerHTML = filtered.map((b) => {
      const isCur = Boolean(b.current || b.name === curName);
      return `<button type="button" class="azu-picker-opt${isCur ? ' active' : ''}" role="option" aria-selected="${isCur ? 'true' : 'false'}" data-pop-sw-branch="${esc(b.name)}"${isCur ? ' disabled' : ''}>
        <span class="azu-picker-lbl mono">${esc(b.name)}</span>
        ${isCur ? '<span class="azu-picker-badge">✓</span>' : ''}
      </button>`;
    }).join('');
    listEl.querySelectorAll('[data-pop-sw-branch]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const bname = btn.dataset.popSwBranch;
        if (!bname) return;
        closeBranchPop();
        if (typeof window.gwSwitchBranchSmart === 'function') {
          await window.gwSwitchBranchSmart(bname);
        }
      });
    });
  };
  const openBranchPop = () => {
    const trig = $('gwBranchStatTrigger');
    if (!trig) return;
    if (branchPop.classList.contains('open')) {
      closeBranchPop();
      return;
    }
    if (typeof window.azuCloseAllPopovers === 'function') window.azuCloseAllPopovers(branchPop);
    const branches = (state.data && Array.isArray(state.data.branches)) ? state.data.branches : [];
    branchPop.innerHTML = `
      <div class="azu-picker-grp" style="display:flex;align-items:center;justify-content:space-between;"><span>快速切換本地分支</span><span class="mono">${branches.length}</span></div>
      <input type="text" id="gwBranchPopFilter" class="azu-picker-search" placeholder="篩選分支名稱…" autocomplete="off" />
      <div class="azu-picker-list" id="gwBranchPopList"></div>
      <div class="gw-branch-pop-foot">
        <button type="button" id="gwBranchPopCreateBtn" class="azu-btn xs primary">+ 建立新分支…</button>
        <button type="button" id="gwBranchPopManageBtn" class="azu-btn xs">前往分支管理</button>
      </div>
    `;
    renderBranchPopList('');
    const filterInp = branchPop.querySelector('#gwBranchPopFilter');
    if (filterInp) {
      filterInp.addEventListener('input', () => renderBranchPopList(filterInp.value));
    }
    const createBtn = branchPop.querySelector('#gwBranchPopCreateBtn');
    if (createBtn) {
      createBtn.addEventListener('click', async () => {
        closeBranchPop();
        const name = await promptDialog('輸入新分支名稱（將自動建立並切換）：', '', { title: '建立並切換新分支' });
        if (!name || !name.trim()) return;
        try {
          await api('/api/git-wb/branch-create', { target_dir: $('targetDir').value.trim(), name: name.trim(), checkout: true });
          toast(`已建立並切換至 ${name.trim()}`);
          await inspectRepo();
        } catch (err) { toast(err.message || '建立分支失敗', true); }
      });
    }
    const manageBtn = branchPop.querySelector('#gwBranchPopManageBtn');
    if (manageBtn) {
      manageBtn.addEventListener('click', () => {
        closeBranchPop();
        switchTab('branches');
      });
    }
    const rect = trig.getBoundingClientRect();
    branchPop.style.left = Math.max(8, Math.min(rect.left, window.innerWidth - 290)) + 'px';
    branchPop.style.top = Math.min(rect.bottom + 6, window.innerHeight - 160) + 'px';
    branchPop.classList.add('open');
    trig.classList.add('is-open');
    trig.setAttribute('aria-expanded', 'true');
    if (filterInp) setTimeout(() => filterInp.focus(), 20);
  };
  window.gwBindBranchStatTrigger = () => {
    const trig = $('gwBranchStatTrigger');
    if (!trig) return;
    trig.onclick = (e) => {
      if (e.target.closest('a')) return;
      e.stopPropagation();
      openBranchPop();
    };
    trig.onkeydown = (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        openBranchPop();
      }
    };
  };

  // 4. Focus Auto-Refresh (throttled 4s, skips active modal or typing)
  let lastFocusRefresh = 0;
  const maybeFocusRefresh = () => {
    if (!_canAutoRefreshGit()) return;
    const now = Date.now();
    if (now - lastFocusRefresh < 4000) return;
    lastFocusRefresh = now;
    if (typeof refreshChangesOnly === 'function' && state && state.isGit) {
      refreshChangesOnly().catch(() => {});
    }
  };
  window.addEventListener('focus', maybeFocusRefresh);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) maybeFocusRefresh(); });

  // 5. Register Git Workbench commands in Global Command Palette (Ctrl+K)
  if (typeof window.azuRegisterCommands === 'function') {
    window.azuRegisterCommands([
      { id: 'gw-refresh', label: '重新掃描 Git 倉庫狀態', cat: 'Git 工作台', keywords: 'refresh status', run: () => inspectRepo() },
      { id: 'gw-term', label: '切換底部 Git / gh 終端機', cat: 'Git 工作台', keywords: 'terminal console', run: () => { if ($('toggleTermBtn')) $('toggleTermBtn').click(); } },
      { id: 'gw-hunk', label: '開啟分段暫存（Hunk Staging）', cat: 'Git 工作台', keywords: 'hunk stage partial', run: () => { if (typeof window.gwOpenHunkStageModal === 'function') window.gwOpenHunkStageModal(); } },
      { id: 'gw-bisect', label: '前往 Bisect 二分除錯', cat: 'Git 工作台', keywords: 'bisect debug', run: () => { if (typeof window.gwOpenAdvanced === 'function') window.gwOpenAdvanced('bisect'); } },
      { id: 'gw-ignore-ws', label: '切換 Diff 略過空白差異（-w）', cat: 'Git 工作台', keywords: 'whitespace diff', run: () => toggleIgnoreWs() },
      { id: 'gw-toggle-commit', label: '折疊／展開 Commit 提交區', cat: 'Git 工作台', keywords: 'collapse commit box', run: () => { if (toggleBtn) toggleBtn.click(); } },
    ]);
  }
})();

(function gwWave50CopyAndTabInit() {
  if ($('gwCopyChangePathBtn')) {
    $('gwCopyChangePathBtn').onclick = () => {
      if (state.selectedChangePath && typeof window.azuCopyTextWithToast === 'function') {
        window.azuCopyTextWithToast(state.selectedChangePath, '已複製檔案路徑');
      }
    };
  }
  if ($('gwCopyCommitShaBtn')) {
    $('gwCopyCommitShaBtn').onclick = () => {
      if (state.selectedCommit && typeof window.azuCopyTextWithToast === 'function') {
        window.azuCopyTextWithToast(state.selectedCommit, '已複製 Commit SHA');
      }
    };
  }
  const applyGwQueryNav = (rawQuery) => {
    try {
      const q = new URLSearchParams(rawQuery || '');
      const tabParam = q.get('tab');
      if (tabParam && ['changes', 'stash', 'branches', 'commits', 'tags', 'github', 'rules', 'advanced'].includes(tabParam)) {
        if (typeof switchTab === 'function') switchTab(tabParam);
      }
      const rtParam = q.get('rt');
      if (rtParam) {
        const rtBtn = document.querySelector(`[data-rt-mode="${rtParam}"]`);
        if (rtBtn) rtBtn.click();
      }
    } catch (_) {}
  };
  applyGwQueryNav(window.location.search);
  window.addEventListener('message', (ev) => {
    if (ev && ev.data && ev.data.type === 'azu-tool-activated' && ev.data.query) {
      applyGwQueryNav(ev.data.query);
    }
  });

  let _lastPushedTag = '';
  let _actionsFollowupTimer = null;
  window.gwClearReleaseHandoff = (nextDir) => {
    _lastPushedTag = '';
    if (_actionsFollowupTimer) { clearTimeout(_actionsFollowupTimer); _actionsFollowupTimer = null; }
    if ($('gwTagActionsBanner')) $('gwTagActionsBanner').style.display = 'none';
    const cur = String(nextDir || '').trim().replace(/[\\/]+$/, '').toLowerCase();
    const hDir = String((state.releaseHandoff && state.releaseHandoff.targetDir) || '').trim().replace(/[\\/]+$/, '').toLowerCase();
    if (!state.releaseHandoff || !hDir || hDir !== cur) {
      state.releaseHandoff = null;
      if ($('gwHandoffBanner')) $('gwHandoffBanner').style.display = 'none';
    }
  };
  window.gwJumpToActionsTracking = (tagName) => {
    const tag = String(tagName || _lastPushedTag || '').trim();
    const banner = $('gwTagActionsBanner');
    if (banner) banner.style.display = 'none';
    const wasLoaded = Boolean(state.ghLoaded);
    if (typeof switchTab === 'function') switchTab('github');
    if (typeof applyGhPanelView === 'function') applyGhPanelView('runs');
    if (typeof loadGithubOverview === 'function') {
      if (wasLoaded) loadGithubOverview();
      if (_actionsFollowupTimer) clearTimeout(_actionsFollowupTimer);
      _actionsFollowupTimer = setTimeout(() => {
        _actionsFollowupTimer = null;
        loadGithubOverview({ silent: true });
      }, 2500);
    }
    toast(tag ? `已切換至 GitHub Actions，追蹤 ${tag} 發版流程` : '已切換至 GitHub Actions 追蹤發版流程');
  };

  window.gwNotifyTagPushed = (tagName) => {
    const tag = String(tagName || '').trim();
    _lastPushedTag = tag;
    const banner = $('gwTagActionsBanner');
    const txt = $('gwTagActionsBannerText');
    if (txt) txt.textContent = `已推送 Tag ${tag} — 可立即前往 GitHub Actions 追蹤發版工作流程`;
    if (banner) banner.style.display = '';
  };

  if ($('gwTagJumpActionsBtn')) {
    $('gwTagJumpActionsBtn').onclick = () => window.gwJumpToActionsTracking(_lastPushedTag);
  }
  if ($('gwTagActionsDismissBtn')) {
    $('gwTagActionsDismissBtn').onclick = () => { if ($('gwTagActionsBanner')) $('gwTagActionsBanner').style.display = 'none'; };
  }
  if ($('gwHandoffDismissBtn')) {
    $('gwHandoffDismissBtn').onclick = () => { if ($('gwHandoffBanner')) $('gwHandoffBanner').style.display = 'none'; };
  }
  if ($('gwHandoffOpenTagWizBtn')) {
    $('gwHandoffOpenTagWizBtn').onclick = () => {
      if (typeof openTagReleaseWizard === 'function') openTagReleaseWizard();
      else if (typeof switchTab === 'function') switchTab('tags');
    };
  }

  if (typeof window.azuUpgradeSelectToPicker === 'function') {
    window.azuUpgradeSelectToPicker('ghPrHead', { compact: true, mono: true, minWidth: '96px', maxWidth: '150px' });
    window.azuUpgradeSelectToPicker('ghPrBase', { compact: true, mono: true, minWidth: '96px', maxWidth: '150px' });
    window.azuUpgradeSelectToPicker('ghWfDispSel', { compact: true, flex: '1', minWidth: '150px', maxWidth: '280px' });
    window.azuUpgradeSelectToPicker('ghWfDispRef', { compact: true, mono: true, minWidth: '96px', maxWidth: '150px', align: 'right' });
  }

  window.addEventListener('message', async (e) => {
    if (!e.data) return;
    if (e.data.type === 'azu-tool-activated') {
      if (state && state.isGit && _canAutoRefreshGit()) {
        await ensureFreshGitState({ maxAgeMs: 2500 });
      }
      return;
    }
    if (e.data.type !== 'azu-release-handoff') return;
    const p = e.data.payload || {};
    state.releaseHandoff = p;
    const tgtEl = $('targetDir');
    if (p.targetDir && tgtEl && tgtEl.value.trim() !== p.targetDir) {
      tgtEl.value = p.targetDir;
      tgtEl.dispatchEvent(new Event('change', { bubbles: true }));
    }
    await ensureFreshGitState({ force: true });
    if (p.commitMsg && $('commitMsgInp')) {
      $('commitMsgInp').value = p.commitMsg;
      $('commitMsgInp').dispatchEvent(new Event('input', { bubbles: true }));
    }
    const tag = String(p.tagName || p.version || '').trim();
    if (tag && $('newTagName')) $('newTagName').value = tag;
    if (p.tagMsg && $('newTagMsg')) $('newTagMsg').value = p.tagMsg;
    if (tag && $('ghRelTag')) $('ghRelTag').value = tag;
    if (p.releaseTitle && $('ghRelTitle')) $('ghRelTitle').value = p.releaseTitle;
    if (p.prTitle && $('ghPrTitle')) $('ghPrTitle').value = p.prTitle;
    if (p.headBranch && $('ghPrHead')) $('ghPrHead').value = p.headBranch;
    if (p.action === 'quick-pr') {
      if (typeof switchTab === 'function') switchTab('github');
      if (typeof loadGithubOverview === 'function') {
        try { await loadGithubOverview({ silent: true }); } catch (_) {}
      }
      if (p.prTitle && $('ghPrTitle')) $('ghPrTitle').value = p.prTitle;
      if (p.headBranch && $('ghPrHead')) $('ghPrHead').value = p.headBranch;
      if (typeof openQuickPrWizard === 'function') await openQuickPrWizard();
      toast(`已銜接至快速 PR 流程${tag ? '（' + tag + '）' : ''}`);
      return;
    }
    if ($('gwCommitBox') && $('gwCommitBox').classList.contains('is-collapsed') && $('gwCommitQuickExpandBtn')) {
      $('gwCommitQuickExpandBtn').click();
    }
    if ($('gwHandoffBanner') && $('gwHandoffBannerText')) {
      $('gwHandoffBannerText').textContent = `發版接力：已帶入 ${tag || '新版本'}（Commit 訊息與 Tag 欄位已預填）`;
      $('gwHandoffBanner').style.display = '';
    }
    if (typeof switchTab === 'function') switchTab('changes');
    if ($('commitMsgInp')) $('commitMsgInp').focus();
    toast(`已帶入 ${tag || '新版本'} 發版資訊`);
  });
})();
