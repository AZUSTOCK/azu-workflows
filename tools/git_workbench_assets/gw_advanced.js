// Git Workbench Extended Tools: Compare Refs, File Blame, Restore-at-Commit,
// Reset/Reflog Time-Machine, Remotes & Local Config, Patch & Submodule/Worktree.
(() => {
  const targetDir = () => ($('targetDir') ? $('targetDir').value.trim() : '');

  function positionPopover(pop, input, minW, maxW, padW) {
    if (!pop || !input) return;
    const r = input.getBoundingClientRect();
    const w = Math.max(minW, Math.min(maxW, Math.max(r.width + (padW || 0), minW)));
    pop.style.width = w + 'px';
    const left = Math.max(8, Math.min(r.left, window.innerWidth - w - 8));
    const spaceBelow = window.innerHeight - r.bottom;
    pop.style.left = left + 'px';
    if (spaceBelow < 230 && r.top > 250) {
      pop.style.top = 'auto';
      pop.style.bottom = (window.innerHeight - r.top + 4) + 'px';
    } else {
      pop.style.bottom = 'auto';
      pop.style.top = (r.bottom + 4) + 'px';
    }
  }

  function createGwModal(opts) {
    const cfg = opts || {};
    if (cfg.id) {
      const old = $(cfg.id);
      if (old) old.remove();
    }
    const titleId = (cfg.id || 'gw-modal') + '-title';
    const bd = document.createElement('div');
    if (cfg.id) bd.id = cfg.id;
    bd.className = 'azu-modal-backdrop open';
    bd.setAttribute('role', 'dialog');
    bd.setAttribute('aria-modal', 'true');
    bd.setAttribute('aria-labelledby', titleId);
    const sizeStyle = `width:${cfg.width || 'min(760px,94vw)'};max-width:96vw;max-height:${cfg.maxHeight || '86vh'};${cfg.resizable ? `min-width:${cfg.minWidth || 'min(360px,92vw)'};min-height:${cfg.minHeight || '360px'};resize:both;` : ''}display:flex;flex-direction:column;overflow:hidden;`;
    bd.innerHTML = `<div class="azu-modal" style="${sizeStyle}">
      <div class="azu-modal-head">
        <div style="min-width:0;flex:1;">
          <div class="azu-row" style="gap:8px;align-items:center;flex-wrap:wrap;">
            <strong id="${esc(titleId)}" style="font-size:13.5px;">${esc(cfg.title || '')}</strong>
            ${cfg.titleBadgeHtml || ''}
          </div>
          ${cfg.subtitle ? `<div style="font-size:11.5px;color:var(--muted);margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(cfg.subtitle)}</div>` : ''}
        </div>
        <div class="azu-row" style="gap:6px;flex-shrink:0;">
          ${cfg.headerActionsHtml || ''}
          <button type="button" class="azu-btn small" data-gw-modal-close="1" aria-label="關閉" title="關閉"><span data-svg="x"></span></button>
        </div>
      </div>
      ${cfg.subbarHtml || ''}
      <div class="azu-modal-body ${cfg.bodyClass || ''}" style="${cfg.bodyStyle || 'padding:12px 16px;flex:1 1 auto;min-height:0;overflow:auto;'}">${cfg.bodyHtml || ''}</div>
      ${cfg.footHtml ? `<div class="azu-modal-foot" style="display:flex;justify-content:flex-end;gap:8px;padding:10px 16px;border-top:1px solid var(--border);">${cfg.footHtml}</div>` : ''}
    </div>`;
    document.body.appendChild(bd);
    const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
    const close = () => { document.removeEventListener('keydown', onKey); bd.remove(); };
    document.addEventListener('keydown', onKey);
    bd.addEventListener('click', (e) => { if (e.target === bd) close(); });
    bd.querySelectorAll('[data-gw-modal-close]').forEach((b) => { b.onclick = close; });
    return { bd, close, q: (sel) => bd.querySelector(sel) };
  }
  window.gwCreateModal = createGwModal;

  let advSubTab = 'compare';
  let knownRemoteNames = new Set();
  let refCatalog = { common: ['HEAD', 'HEAD~1', 'HEAD~5'], branches: [], tags: [] };
  let reflogEntriesCache = [];
  let blameFilesLoadedFor = '';
  let blameFilesCache = [];

  const ADV_GUIDE_HINTS = {
    compare: '兩點比較',
    blame: '單檔 Blame',
    reflog: 'Reflog 時光機',
    remotes: '遠端與設定',
    patch: 'Patch・子模組・Worktree',
    bisect: 'Bisect 二分除錯',
    deep: '衝突・Rebase',
  insights: '檔案歷史・洞察・維護',
    lfs: 'Git LFS 大檔',
  };

  function setAdvSubTab(name) {
    advSubTab = name || 'compare';
    document.querySelectorAll('#gwAdvSeg [data-adv-sub]').forEach((b) => {
      b.classList.toggle('active', b.dataset.advSub === advSubTab);
    });
    document.querySelectorAll('.gw-adv-pane').forEach((p) => {
      p.style.display = p.dataset.advPane === advSubTab ? 'flex' : 'none';
    });
    if (advSubTab === 'blame') loadBlameFileList();
    else if (advSubTab === 'reflog') loadReflog();
    else if (advSubTab === 'remotes') { loadRemotes(); loadLocalConfig(); loadHooksStatus(); }
    else if (advSubTab === 'patch') loadSubmodulesWorktrees();
    else if (advSubTab === 'bisect') loadBisectStatus();
    else if (advSubTab === 'lfs') loadLfsStatus();
    else if (advSubTab === 'deep') loadDeepGitPane();
  else if (advSubTab === 'insights') { loadBlameFileList(); if (typeof window.gwLoadSigningStatus === 'function') window.gwLoadSigningStatus(); }
  }

  // Shared autocomplete popover factory used by both Ref Picker and File Picker
  function createAutocompletePopover(cfg) {
    let pop = null;
    let activeInput = null;
    let activeOnPick = null;
    let kbIdx = -1;
    const optAttr = cfg.optAttr;
    const optSel = `[${optAttr}]`;

    function position() {
      const [minW, maxW, padW] = cfg.positionArgs;
      positionPopover(pop, activeInput, minW, maxW, padW);
    }

    function ensurePop() {
      if (pop) return pop;
      pop = document.createElement('div');
      pop.className = cfg.className;
      pop.setAttribute('role', 'listbox');
      document.body.appendChild(pop);
      pop.addEventListener('mousedown', (e) => e.preventDefault());
      document.addEventListener('mousedown', (e) => {
        if (!pop || !pop.classList.contains('open')) return;
        if (pop.contains(e.target) || e.target === activeInput) return;
        close();
      });
      window.addEventListener('resize', () => { if (activeInput && pop.classList.contains('open')) position(); });
      return pop;
    }

    function render() {
      if (!pop || !activeInput) return;
      kbIdx = -1;
      cfg.renderContent(pop, activeInput, { render, selectValue });
      pop.querySelectorAll(optSel).forEach((b) => {
        b.onclick = () => selectValue(b.getAttribute(optAttr));
      });
    }

    function selectValue(val) {
      const inp = activeInput;
      const cb = activeOnPick;
      if (!inp) return;
      inp.value = val;
      inp.dispatchEvent(new Event('input', { bubbles: true }));
      close();
      if (typeof cb === 'function') cb(val);
    }

    async function open(input, onPick) {
      ensurePop();
      activeInput = input;
      activeOnPick = onPick || null;
      position();
      pop.classList.add('open');
      render();
      if (typeof cfg.onOpen === 'function') {
        await cfg.onOpen(input);
        if (activeInput === input) render();
      }
    }

    function close() {
      if (pop) pop.classList.remove('open');
      activeInput = null;
      activeOnPick = null;
      kbIdx = -1;
    }

    function onKeyDown(e) {
      if (!pop || !pop.classList.contains('open')) return;
      const opts = Array.from(pop.querySelectorAll(optSel));
      if (e.key === 'Escape') {
        close();
        if (cfg.stopPropagation) e.stopPropagation();
        return;
      }
      if (!opts.length) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        kbIdx = e.key === 'ArrowDown' ? (kbIdx + 1) % opts.length : (kbIdx - 1 + opts.length) % opts.length;
        opts.forEach((o, i) => o.classList.toggle('kb-active', i === kbIdx));
        if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, opts[kbIdx], { align: 'nearest', padTop: 6, padBottom: 6, instant: true, sync: true });
        else if (opts[kbIdx].scrollIntoView) opts[kbIdx].scrollIntoView({ block: 'nearest' });
      } else if (e.key === 'Enter' && kbIdx >= 0 && opts[kbIdx]) {
        e.preventDefault();
        if (cfg.stopPropagation) e.stopPropagation();
        selectValue(opts[kbIdx].getAttribute(optAttr));
      }
    }

    function attach(input, opts) {
      if (!input || input.dataset[cfg.boundKey]) return;
      input.dataset[cfg.boundKey] = '1';
      const onPick = opts && opts.onPick ? opts.onPick : null;
      input.addEventListener('focus', () => open(input, onPick));
      input.addEventListener('click', () => open(input, onPick));
      input.addEventListener('input', () => { if (activeInput === input) render(); });
      input.addEventListener('keydown', onKeyDown);
      input.addEventListener('blur', () => { setTimeout(() => { if (activeInput === input) close(); }, cfg.blurDelayMs || 120); });
    }

    return { attach, refresh: () => { if (pop && pop.classList.contains('open')) render(); }, close };
  }

  // ── 0. Two-Layer Grouped Ref Picker (Common / Branches / Tags) ─────────────
  const refPicker = (() => {
    let activeCat = 'all';

    function buildGroups(q) {
      const ql = String(q || '').trim().toLowerCase();
      const match = (v) => !ql || v.toLowerCase().includes(ql);
      const groups = [];
      if (activeCat === 'all' || activeCat === 'common') {
        const items = refCatalog.common.filter(match);
        if (items.length) groups.push({ key: 'common', label: '常用', tag: 'Ref', items });
      }
      if (activeCat === 'all' || activeCat === 'branch') {
        const items = refCatalog.branches.filter(match);
        if (items.length) groups.push({ key: 'branch', label: '分支 (Branches)', tag: 'Branch', items });
      }
      if (activeCat === 'all' || activeCat === 'tag') {
        const items = refCatalog.tags.filter(match);
        if (items.length) groups.push({ key: 'tag', label: '標籤 / 版本 (Tags / Releases)', tag: 'Tag', items });
      }
      return groups;
    }

    return createAutocompletePopover({
      className: 'gw-ref-pop',
      boundKey: 'refPickerBound',
      optAttr: 'data-ref-val',
      positionArgs: [250, 340, 60],
      blurDelayMs: 120,
      renderContent(pop, activeInput, { render }) {
        const q = activeInput.value || '';
        const tabs = [
          { id: 'all', label: '全部' },
          { id: 'common', label: `常用 (${refCatalog.common.length})` },
          { id: 'branch', label: `分支 (${refCatalog.branches.length})` },
          { id: 'tag', label: `標籤 (${refCatalog.tags.length})` },
        ];
        const groups = buildGroups(q);
        const tabsHtml = `<div class="gw-ref-tabs">${tabs.map((t) => `<button type="button" class="gw-ref-tab${activeCat === t.id ? ' active' : ''}" data-ref-cat="${t.id}">${esc(t.label)}</button>`).join('')}</div>`;
        let listHtml = '';
        if (!groups.length) {
          listHtml = '<div class="gw-ref-empty">無符合項目，可直接輸入 Commit SHA。</div>';
        } else {
          listHtml = groups.map((g) => {
            const head = activeCat === 'all' ? `<div class="gw-ref-grp">${esc(g.label)}</div>` : '';
            const opts = g.items.map((v) => `<button type="button" class="gw-ref-opt" role="option" data-ref-val="${esc(v)}"><span>${esc(v)}</span><span class="gw-ref-tag">${esc(g.tag)}</span></button>`).join('');
            return head + opts;
          }).join('');
        }
        pop.innerHTML = `${tabsHtml}<div class="gw-ref-list">${listHtml}</div>`;
        pop.querySelectorAll('[data-ref-cat]').forEach((b) => {
          b.onclick = () => { activeCat = b.dataset.refCat; render(); };
        });
      },
    });
  })();

  async function loadBlameFileList(force) {
    const td = targetDir();
    if (!td) return [];
    if (!force && blameFilesLoadedFor === td && blameFilesCache.length) return blameFilesCache;
    try {
      const r = await api('/api/git-wb/ls-files', { target_dir: td, limit: 2000 });
      const files = Array.isArray(r && r.files) ? r.files : [];
      blameFilesLoadedFor = td;
      blameFilesCache = files;
      filePicker.refresh();
      return files;
    } catch (_) {
      return blameFilesCache;
    }
  }

  // ── 0b. Instant Searchable File Picker & Folder Tree Modal ─────────────────
  function highlightTokens(text, tokens) {
    if (!tokens.length) return esc(text);
    const re = new RegExp('(' + tokens.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'gi');
    return String(text || '').split(re).map((part, idx) => (idx % 2 === 1 ? `<span class="gw-fp-mark">${esc(part)}</span>` : esc(part))).join('');
  }

  function matchRepoFiles(query, limit) {
    const tokens = String(query || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
    const scored = [];
    for (let i = 0; i < blameFilesCache.length; i++) {
      const fp = blameFilesCache[i];
      const low = fp.toLowerCase();
      if (tokens.length && !tokens.every((t) => low.includes(t))) continue;
      const base = low.slice(low.lastIndexOf('/') + 1);
      let score = 0;
      if (tokens.length) {
        if (tokens.every((t) => base.includes(t))) score += 20;
        if (base.startsWith(tokens[0])) score += 30;
      }
      scored.push({ fp, score });
    }
    if (tokens.length) scored.sort((a, b) => b.score - a.score || a.fp.length - b.fp.length || a.fp.localeCompare(b.fp));
    return { total: scored.length, tokens, items: scored.slice(0, limit || 40).map((x) => x.fp) };
  }

  const filePicker = createAutocompletePopover({
    className: 'gw-ref-pop gw-file-pop',
    boundKey: 'filePickerBound',
    optAttr: 'data-fp-val',
    positionArgs: [360, 520, 0],
    blurDelayMs: 130,
    stopPropagation: true,
    async onOpen() {
      if (!blameFilesCache.length) await loadBlameFileList();
    },
    renderContent(pop, activeInput) {
      if (!blameFilesCache.length) {
        pop.innerHTML = '<div class="gw-ref-empty">載入專案檔案清單中…</div>';
        return;
      }
      const { total, tokens, items } = matchRepoFiles(activeInput.value || '', 40);
      const head = `<div class="gw-ref-grp" style="display:flex;justify-content:space-between;align-items:center;"><span>符合 ${total} 個檔案${total > items.length ? `（顯示前 ${items.length} 筆）` : ''}</span><span style="font-weight:400;">↑↓ 選擇 · Enter 套用</span></div>`;
      const listHtml = items.length
        ? items.map((fp) => {
            const slash = fp.lastIndexOf('/');
            const dirPart = slash > 0 ? fp.slice(0, slash) : '';
            return `<button type="button" class="gw-ref-opt" role="option" data-fp-val="${esc(fp)}"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${highlightTokens(fp, tokens)}</span>${dirPart ? `<span class="gw-ref-tag">${esc(dirPart.split('/')[0])}</span>` : ''}</button>`;
          }).join('')
        : '<div class="gw-ref-empty">無符合的專案檔案，可點擊「瀏覽檔案」從資料夾挑選。</div>';
      pop.innerHTML = `${head}<div class="gw-ref-list" style="max-height:260px;">${listHtml}</div>`;
    },
  });

  function buildFolderTreeHtml(paths, tokens, autoOpen) {
    const root = { dirs: new Map(), files: [] };
    for (let i = 0; i < paths.length; i++) {
      const fp = paths[i];
      const parts = fp.split('/');
      let node = root;
      for (let j = 0; j < parts.length - 1; j++) {
        const d = parts[j];
        if (!node.dirs.has(d)) node.dirs.set(d, { dirs: new Map(), files: [] });
        node = node.dirs.get(d);
      }
      node.files.push({ name: parts[parts.length - 1], path: fp });
    }
    const renderNode = (node, depth) => {
      const dirKeys = Array.from(node.dirs.keys()).sort((a, b) => a.localeCompare(b));
      const dirsHtml = dirKeys.map((d) => {
        const child = node.dirs.get(d);
        const isOpen = autoOpen || depth === 0 ? ' open' : '';
        return `<details class="gw-fp-dir"${isOpen}><summary><span>${esc(d)}/</span></summary><div class="gw-fp-children">${renderNode(child, depth + 1)}</div></details>`;
      }).join('');
      const filesHtml = node.files.sort((a, b) => a.name.localeCompare(b.name)).map((f) =>
        `<button type="button" class="gw-fp-file" data-tree-pick="${esc(f.path)}"><span>${highlightTokens(f.name, tokens)}</span><span style="font-size:10.5px;color:var(--muted);">${esc(f.path)}</span></button>`
      ).join('');
      return dirsHtml + filesHtml;
    };
    return renderNode(root, 0);
  }

  async function openFilePickerModal(inputEl, opts) {
    filePicker.close();
    await loadBlameFileList();
    const { close, q } = createGwModal({
      id: 'gw-file-picker-bd',
      title: '從專案資料夾挑選檔案',
      width: 'min(680px,94vw)',
      maxHeight: '84vh',
      resizable: true,
      subbarHtml: `<div style="padding:10px 16px;border-bottom:1px solid var(--border);display:flex;gap:8px;align-items:center;"><input type="text" id="gwFpFilterInp" class="azu-input mono" style="flex:1;font-size:12px;" placeholder="輸入檔名或資料夾關鍵字即時過濾…" value="${esc(inputEl ? inputEl.value : '')}" /><span id="gwFpCount" class="azu-pill" style="font-size:11px;">${blameFilesCache.length} 檔案</span></div>`,
      bodyClass: 'gw-fp-tree',
      bodyStyle: 'padding:10px 16px;flex:1 1 auto;min-height:0;overflow:auto;',
    });
    const filterInp = q('#gwFpFilterInp');
    const treeBody = q('.azu-modal-body');
    const countEl = q('#gwFpCount');
    const renderTree = () => {
      const q = (filterInp.value || '').trim();
      const { total, tokens, items } = matchRepoFiles(q, q ? 200 : 800);
      countEl.textContent = `${total} 檔案`;
      if (!items.length) {
        treeBody.innerHTML = '<div class="azu-empty">找不到符合的專案檔案。</div>';
        return;
      }
      treeBody.innerHTML = buildFolderTreeHtml(items, tokens, Boolean(q));
      treeBody.querySelectorAll('[data-tree-pick]').forEach((btn) => {
        btn.onclick = () => {
          const picked = btn.dataset.treePick || '';
          if (inputEl) {
            inputEl.value = picked;
            inputEl.dispatchEvent(new Event('input', { bubbles: true }));
          }
          close();
          if (opts && typeof opts.onPick === 'function') opts.onPick(picked);
        };
      });
    };
    filterInp.addEventListener('input', renderTree);
    renderTree();
    filterInp.focus();
  }

  window.gwAttachFilePicker = (input, opts) => filePicker.attach(input, opts);
  window.gwOpenFilePickerModal = openFilePickerModal;

  // ── 1. Two-Point Compare (Base..Head) ──────────────────────────────────────
  async function runCompareRefs() {
    const base_ref = ($('advCmpBase')?.value || '').trim();
    const head_ref = ($('advCmpHead')?.value || '').trim() || 'HEAD';
    if (!base_ref) { toast('請輸入基準參照（如 main 或 v1.0.0）', true); return; }
    const box = $('advCmpList');
    if (box) box.innerHTML = '<div class="azu-empty">比對中…</div>';
    try {
      const r = await api('/api/git-wb/compare-refs', { target_dir: targetDir(), base_ref, head_ref });
      if ($('advCmpSummary')) {
        $('advCmpSummary').innerHTML = `<span class="azu-pill">${r.commit_count} Commits</span> <span class="azu-pill">${r.file_count} 檔案</span> <span class="azu-pill ok">+${r.total_insertions}</span> <span class="azu-pill warn">-${r.total_deletions}</span>` + (typeof state !== 'undefined' && state.githubUrl ? ` <a class="azu-btn xs" href="${esc(state.githubUrl + '/compare/' + encodeURIComponent(base_ref) + '...' + encodeURIComponent(head_ref))}" target="_blank" rel="noopener noreferrer"><span data-svg="externalLink"></span><span>GitHub Compare</span></a>` : '');
        if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs($('advCmpSummary'));
      }
      const filesHtml = (r.files || []).length
        ? r.files.map((f) => `<div class="azu-list-item gw-adv-cmp-file" data-cmp-file="${esc(f.path)}" style="cursor:pointer;display:flex;justify-content:space-between;gap:8px;">
            <span class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"><strong>${esc(f.status)}</strong> ${esc(f.path)}</span>
            <span class="mono" style="flex-shrink:0;font-size:11px;"><span style="color:var(--ok);">+${f.insertions}</span> <span style="color:var(--err);">-${f.deletions}</span></span>
          </div>`).join('')
        : '<div class="azu-empty">兩個參照之間沒有檔案差異</div>';
      const commitsHtml = (r.commits || []).length
        ? `<div style="margin-top:10px;font-size:11.5px;font-weight:700;color:var(--muted);">Commit 清單（${r.commits.length}）</div>`
          + r.commits.slice(0, 50).map((c) => `<div class="azu-list-item" style="font-size:11.5px;"><code class="mono">${esc(c.short_sha)}</code> ${esc(c.subject)} <span style="color:var(--muted);">— ${esc(c.author)} (${esc(c.rel_time)})</span></div>`).join('')
        : '';
      if (box) {
        box.innerHTML = `<div style="font-size:11.5px;font-weight:700;color:var(--muted);margin-bottom:4px;">變更檔案（點擊檢視 Diff）</div>${filesHtml}${commitsHtml}`;
        box.querySelectorAll('[data-cmp-file]').forEach((el) => {
          el.onclick = () => loadCompareFileDiff(base_ref, head_ref, el.dataset.cmpFile);
        });
      }
      if ($('advCmpDiff')) $('advCmpDiff').innerHTML = '<div class="gw-diff-placeholder">點擊左側變更檔案以檢視兩點差異 Diff。</div>';
    } catch (e) {
      toast(e.message || '比對失敗', true);
      if (box) box.innerHTML = `<div class="azu-empty">${esc(e.message || '比對失敗')}</div>`;
    }
  }

  async function loadCompareFileDiff(base_ref, head_ref, file_path) {
    const out = $('advCmpDiff');
    if (out) out.innerHTML = '<div class="gw-diff-placeholder">載入差異中…</div>';
    try {
      const r = await api('/api/git-wb/compare-refs', { target_dir: targetDir(), base_ref, head_ref, file_path });
      if (out) {
        const diffText = r.diff || '';
        if (window.AzuDiffUI && typeof window.AzuDiffUI.renderFileDiffs === 'function') {
          out.innerHTML = '';
          window.AzuDiffUI.renderFileDiffs(out, [{
            rel_path: file_path,
            status: 'modified',
            diff: diffText,
            has_changes: Boolean(diffText.trim()),
          }], { fillHeight: true, emptyText: '（無文字差異）' });
        } else {
          out.innerHTML = `<div class="gw-diff-fallback">${esc(diffText || '（無文字差異）')}</div>`;
        }
      }
    } catch (e) {
      if (out) out.innerHTML = `<div class="gw-diff-placeholder">${esc(e.message || '載入 Diff 失敗')}</div>`;
    }
  }

  // ── 2. File Blame & Restore File at Commit ─────────────────────────────────
  async function runFileBlame(pathOverride, revOverride) {
    const rel = (pathOverride !== undefined ? pathOverride : ($('advBlamePath')?.value || '')).trim();
    const rev = (revOverride !== undefined ? revOverride : ($('advBlameRev')?.value || '')).trim() || 'HEAD';
    if (pathOverride !== undefined && $('advBlamePath')) $('advBlamePath').value = rel;
    if (revOverride !== undefined && $('advBlameRev')) $('advBlameRev').value = rev;
    if (!rel) { toast('請輸入專案內檔案相對路徑', true); return; }
    const box = $('advBlameOut');
    if (box) box.innerHTML = '<div class="azu-empty">載入 Blame 中…</div>';
    try {
      const r = await api('/api/git-wb/file-blame', { target_dir: targetDir(), path: rel, rev });
      const rows = (r.lines || []).map((ln) => {
        const dt = ln.author_time ? new Date(Number(ln.author_time) * 1000).toISOString().slice(0, 10) : '';
        return `<tr>
          <td class="mono" style="width:46px;color:var(--muted);text-align:right;">${ln.line}</td>
          <td class="mono" style="width:76px;white-space:nowrap;">${ln.sha ? `<button type="button" class="azu-btn xs mono" data-jump-commit="${esc(ln.sha)}" title="${esc((ln.summary ? ln.summary + ' · ' : '') + '在分支樹定位')}">${esc(ln.short_sha)}</button>` : esc(ln.short_sha)}</td>
          <td style="width:110px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:110px;" title="${esc(ln.author)}">${esc(ln.author)}</td>
          <td class="mono" style="width:84px;white-space:nowrap;color:var(--muted);">${esc(dt)}</td>
          <td style="width:66px;white-space:nowrap;"><button type="button" class="azu-btn xs" data-restore-sha="${esc(ln.sha)}" data-restore-path="${esc(rel)}" title="將此檔案還原至此 Commit 版本">還原</button></td>
          <td class="mono" style="white-space:pre;font-size:11.5px;">${esc(ln.text)}</td>
        </tr>`;
      }).join('');
      if (box) {
        const truncBar = r.truncated
          ? `<div style="padding:6px 10px;border-bottom:1px solid var(--border);font-size:11.5px;color:var(--warn);">僅顯示前 ${r.line_count} 行（檔案超過預設上限，已截斷）</div>`
          : '';
        box.innerHTML = rows
          ? `${truncBar}<table class="azu-table"><thead><tr><th>行</th><th>Commit</th><th>作者</th><th>日期</th><th>操作</th><th>內容</th></tr></thead><tbody>${rows}</tbody></table>`
          : '<div class="azu-empty">無 Blame 資料</div>';
        if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(box, { returnLabel: 'File Blame' });
        box.querySelectorAll('[data-restore-sha]').forEach((btn) => {
          btn.onclick = () => restoreFileAtCommit(btn.dataset.restoreSha, btn.dataset.restorePath);
        });
      }
    } catch (e) {
      toast(e.message || 'Blame 載入失敗', true);
      if (box) box.innerHTML = `<div class="azu-empty">${esc(e.message || '載入失敗')}</div>`;
    }
  }

  async function restoreFileAtCommit(sha, relPath) {
    if (!sha || !relPath) return;
    const ok = await confirmDialog(
      `確定要將 ${relPath} 覆蓋還原為 ${sha.slice(0, 8)} 當時的內容嗎？未提交的修改將會被覆蓋。`,
      { title: '還原單一檔案至歷史版本', danger: true }
    );
    if (!ok) return;
    try {
      const r = await api('/api/git-wb/restore-file-at-commit', { target_dir: targetDir(), sha, path: relPath });
      toast(r.message || '已還原檔案');
      if (typeof window.gwRefreshChangesOnly === 'function') window.gwRefreshChangesOnly();
    } catch (e) {
      toast(e.message || '還原失敗', true);
    }
  }

  // ── 3. Reflog Time-Machine & Reset ─────────────────────────────────────────
  function renderReflogList() {
    const box = $('advReflogList');
    if (!box) return;
    const kw = String($('advReflogFilter')?.value || '').trim().toLowerCase();
    const entries = kw
      ? reflogEntriesCache.filter((it) => `${it.selector} ${it.short_sha} ${it.action} ${it.subject}`.toLowerCase().includes(kw))
      : reflogEntriesCache;
    box.innerHTML = entries.length
      ? entries.map((it) => `<div class="azu-list-item" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <div style="min-width:0;flex:1 1 260px;">
            <span class="azu-pill" style="font-size:10.5px;">${esc(it.selector)}</span>
            <code class="mono" style="margin:0 6px;">${esc(it.short_sha)}</code>
            <strong style="font-size:12px;">${esc(it.action)}</strong>
            <div style="font-size:11.5px;color:var(--muted);margin-top:2px;">${esc(it.subject)} · ${esc(it.rel_time)}</div>
          </div>
          <div class="azu-row" style="gap:4px;flex-shrink:0;flex-wrap:wrap;">
            <button type="button" class="azu-btn xs primary" data-rf-preview-sha="${esc(it.sha)}" data-rf-preview-label="${esc(it.selector)} · ${esc(it.short_sha)}" data-rf-preview-sub="${esc(it.action + (it.subject ? ' — ' + it.subject : ''))}" title="檢視此筆 Commit 修改的檔案清單與 Diff 內容">檢視變更</button>
            ${it.sha ? `<button type="button" class="azu-btn xs" data-jump-commit="${esc(it.sha)}" title="在分支樹定位此 Commit">在分支樹定位</button>` : ''}
            <button type="button" class="azu-btn xs ok" data-rf-branch-sha="${esc(it.sha)}" data-rf-short="${esc(it.short_sha)}" title="最安全：從此紀錄建立新分支並切換，不覆蓋目前進度">從此建分支</button>
            <button type="button" class="azu-btn xs" data-rf-reset="soft" data-rf-sha="${esc(it.sha)}" title="Soft Reset：只移動 HEAD，保留暫存區與工作區所有變更">Soft Reset</button>
            <button type="button" class="azu-btn xs" data-rf-reset="mixed" data-rf-sha="${esc(it.sha)}" title="Mixed Reset：移動 HEAD 並取消暫存，保留工作區檔案修改">Mixed Reset</button>
            <button type="button" class="azu-btn xs danger" data-rf-reset="hard" data-rf-sha="${esc(it.sha)}" title="Hard Reset：強制重置暫存區與工作區，未提交修改將遺失">Hard Reset</button>
          </div>
        </div>`).join('')
      : `<div class="azu-empty">${kw ? '沒有符合篩選關鍵字的 Reflog 紀錄' : '尚無 Reflog 紀錄'}</div>`;
    if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(box, { returnLabel: 'Reflog' });
    box.querySelectorAll('[data-rf-reset]').forEach((btn) => {
      btn.onclick = () => runResetCommit(btn.dataset.rfSha, btn.dataset.rfReset);
    });
    box.querySelectorAll('[data-rf-preview-sha]').forEach((btn) => {
      btn.onclick = () => openReflogCommitPreview(btn.dataset.rfPreviewSha, btn.dataset.rfPreviewLabel, btn.dataset.rfPreviewSub);
    });
    box.querySelectorAll('[data-rf-branch-sha]').forEach((btn) => {
      btn.onclick = () => createBranchFromReflog(btn.dataset.rfBranchSha, btn.dataset.rfShort);
    });
  }

  async function openReflogCommitPreview(sha, label, subject) {
    if (!sha) return;
    const { q } = createGwModal({
      id: 'gw-reflog-preview-bd',
      title: label || sha.slice(0, 7),
      subtitle: subject || '',
      width: 'min(960px,95vw)',
      minWidth: 'min(480px,94vw)',
      minHeight: '380px',
      maxHeight: '88vh',
      resizable: true,
      subbarHtml: '<div id="gwRfPvFiles" style="padding:8px 16px;border-bottom:1px solid var(--border);display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:11.5px;color:var(--muted);">載入 Commit 變更內容中…</div>',
      bodyStyle: 'padding:10px 14px;flex:1 1 auto;min-height:0;overflow:auto;',
    });
    const filesBar = q('#gwRfPvFiles');
    const bodyEl = q('.azu-modal-body');
    try {
      const r = await api('/api/git-wb/commit-diff', { target_dir: targetDir(), hash: sha, ignore_ws: localStorage.getItem('azu_gw_diff_ignore_ws') === '1' });
      const fdiffs = Array.isArray(r && r.file_diffs) ? r.file_diffs : [];
      if (!fdiffs.length) {
        filesBar.textContent = '此 Commit 沒有文字檔案差異（可能為合併提交或空提交）。';
        bodyEl.innerHTML = `<pre class="mono" style="margin:0;white-space:pre-wrap;font-size:11.5px;">${esc((r && r.diff) || '（無內容）')}</pre>`;
        return;
      }
      const renderDiffs = (selectedPath) => {
        const subset = selectedPath ? fdiffs.filter((f) => f.rel_path === selectedPath) : fdiffs;
        if (window.AzuDiffUI && typeof window.AzuDiffUI.renderFileDiffs === 'function') {
          bodyEl.innerHTML = '';
          window.AzuDiffUI.renderFileDiffs(bodyEl, subset, { fillHeight: false, emptyText: '（無文字差異）' });
        } else {
          bodyEl.innerHTML = `<pre class="mono" style="margin:0;white-space:pre-wrap;font-size:11.5px;">${esc(subset.map((f) => f.diff || '').join('\n'))}</pre>`;
        }
      };
      filesBar.innerHTML = `<button type="button" class="azu-btn xs" data-jump-commit="${esc(sha)}" title="在分支樹定位此 Commit">在分支樹定位</button>`
        + `<span class="azu-pill" style="font-size:10.5px;">${fdiffs.length} 個變更檔案</span>`
        + `<button type="button" class="azu-btn xs primary" data-rf-fp="">全部檔案</button>`
        + fdiffs.map((f) => `<button type="button" class="azu-btn xs mono" data-rf-fp="${esc(f.rel_path)}" title="${esc(f.rel_path)}">${esc(f.rel_path.split('/').pop())} <span style="color:var(--ok);">+${f.added || 0}</span>/<span style="color:var(--err);">-${f.removed || 0}</span></button>`).join('');
      if (typeof window.gwBindCommitChips === 'function') {
        window.gwBindCommitChips(filesBar, { returnLabel: 'Reflog 預覽', reopen: () => { const bd = $('gw-reflog-preview-bd'); if (bd) bd.classList.add('open'); } });
      }
      filesBar.querySelectorAll('[data-rf-fp]').forEach((b) => {
        b.onclick = () => {
          filesBar.querySelectorAll('[data-rf-fp]').forEach((x) => x.classList.toggle('primary', x === b));
          renderDiffs(b.dataset.rfFp || '');
        };
      });
      renderDiffs('');
    } catch (e) {
      filesBar.innerHTML = `<span style="color:var(--err);">${esc(e.message || '載入 Commit 變更失敗')}</span>`;
      bodyEl.innerHTML = '';
    }
  }
  window.gwPreviewCommitDiff = openReflogCommitPreview;

  async function createBranchFromReflog(sha, shortSha) {
    if (!sha) return;
    const defName = `rescue-${shortSha || sha.slice(0, 7)}`;
    const name = await window.azuPrompt(`從 ${shortSha || sha.slice(0, 7)} 建立新分支名稱：`, { title: '從 Reflog 建立新分支', defaultValue: defName });
    if (!name || !String(name).trim()) return;
    try {
      await api('/api/git-wb/branch-create', { target_dir: targetDir(), name: String(name).trim(), checkout: true, start_point: sha });
      toast(`已建立並切換至新分支：${String(name).trim()}`);
      if ($('refreshBtn')) $('refreshBtn').click();
    } catch (e) {
      toast(e.message || '建立分支失敗', true);
    }
  }

  async function loadReflog() {
    const box = $('advReflogList');
    if (!box) return;
    box.innerHTML = '<div class="azu-empty">載入 Reflog 中…</div>';
    try {
      const r = await api('/api/git-wb/reflog', { target_dir: targetDir(), limit: 80 });
      reflogEntriesCache = r.entries || [];
      renderReflogList();
    } catch (e) {
      reflogEntriesCache = [];
      box.innerHTML = `<div class="azu-empty">${esc(e.message || '載入 Reflog 失敗')}</div>`;
    }
  }

  async function runResetCommit(sha, mode) {
    if (!sha) return;
    const ok = await confirmDialog(
      mode === 'hard'
        ? `警告：Hard Reset 至 ${sha.slice(0, 8)} 將會丟棄所有未提交變更！確定繼續？`
        : `確定要將 HEAD 透過 --${mode} 重置至 ${sha.slice(0, 8)}？`,
      { title: `確認執行 git reset --${mode}`, danger: mode === 'hard' }
    );
    if (!ok) return;
    try {
      const r = await api('/api/git-wb/reset-commit', { target_dir: targetDir(), sha, mode });
      toast(r.message || `已執行 reset --${mode}`);
      if ($('refreshBtn')) $('refreshBtn').click();
      loadReflog();
    } catch (e) {
      toast(e.message || 'Reset 失敗', true);
    }
  }

  // ── 4. Remotes & Local Git Config ──────────────────────────────────────────
  async function loadRemotes() {
    const box = $('advRemoteList');
    if (!box) return;
    try {
      const r = await api('/api/git-wb/remote-list', { target_dir: targetDir() });
      const list = r.remotes || [];
      knownRemoteNames = new Set(list.map((rm) => rm.name));
      box.innerHTML = list.length
        ? list.map((rm) => `<div class="azu-list-item" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
            <div style="min-width:0;flex:1;">
              <strong class="mono">${esc(rm.name)}</strong>
              <div class="mono" style="font-size:11.5px;color:var(--muted);word-break:break-all;">${esc(rm.fetch || rm.push)}</div>
            </div>
            <div class="azu-row" style="gap:4px;">
              <button type="button" class="azu-btn xs" data-rm-toggle="${esc(rm.name)}" title="切換 HTTPS ↔ SSH 協定">HTTPS↔SSH</button>
              <button type="button" class="azu-btn xs danger" data-rm-del="${esc(rm.name)}">刪除</button>
            </div>
          </div>`).join('')
        : '<div class="azu-empty">尚未設定遠端 Remote</div>';
      box.querySelectorAll('[data-rm-toggle]').forEach((b) => {
        b.onclick = async () => {
          try {
            const res = await api('/api/git-wb/remote-action', { target_dir: targetDir(), action: 'toggle-protocol', name: b.dataset.rmToggle });
            toast(`已切換為 ${res.updated_url || ''}`);
            loadRemotes();
          } catch (e) { toast(e.message || '切換協定失敗', true); }
        };
      });
      box.querySelectorAll('[data-rm-del]').forEach((b) => {
        b.onclick = async () => {
          const ok = await confirmDialog(`確定要刪除遠端 ${b.dataset.rmDel} 嗎？`, { title: '刪除遠端 Remote', danger: true });
          if (!ok) return;
          try {
            await api('/api/git-wb/remote-action', { target_dir: targetDir(), action: 'remove', name: b.dataset.rmDel });
            toast(`已刪除遠端 ${b.dataset.rmDel}`);
            loadRemotes();
          } catch (e) { toast(e.message || '刪除遠端失敗', true); }
        };
      });
    } catch (e) {
      box.innerHTML = `<div class="azu-empty">${esc(e.message || '無法讀取遠端列表')}</div>`;
    }
  }

  async function loadLocalConfig() {
    try {
      const r = await api('/api/git-wb/config-get', { target_dir: targetDir() });
      const loc = r.local || {};
      const eff = r.effective || {};
      const bind = (id, key) => {
        const el = $(id);
        if (!el) return;
        el.value = loc[key] || '';
        if (el.tagName === 'INPUT') el.placeholder = eff[key] ? `目前生效：${eff[key]}` : '（沿用全域設定）';
      };
      bind('advCfgName', 'user.name');
      bind('advCfgEmail', 'user.email');
      bind('advCfgAutocrlf', 'core.autocrlf');
      bind('advCfgGpg', 'commit.gpgsign');
      bind('advCfgGpgFormat', 'gpg.format');
      bind('advCfgPullRebase', 'pull.rebase');
      bind('advCfgFetchPrune', 'fetch.prune');
      const hint = $('advCfgEnvHint');
      if (hint) {
        const ga = r.global_author || {};
        const authorTxt = (ga.name || ga.email) ? `${ga.name || '(未設名稱)'} ${ga.email ? '<' + ga.email + '>' : ''}`.trim() : '尚未設定';
        const helper = String(r.credential_helper || '').trim();
        const helperLabel = !helper
          ? '未偵測到（依系統預設）'
          : (/gh(\.exe)?\b/i.test(helper) ? `${helper}（已綁定 gh CLI）` : helper);
        hint.innerHTML = `<span>全域預設作者：<strong>${esc(authorTxt)}</strong></span><span>Git 憑證助手：<strong>${esc(helperLabel)}</strong></span>`;
        hint.style.display = 'flex';
      }
    } catch (_) {}
  }

  async function saveLocalConfig() {
    const entries = {
      'user.name': $('advCfgName')?.value || '',
      'user.email': $('advCfgEmail')?.value || '',
      'core.autocrlf': $('advCfgAutocrlf')?.value || '',
      'commit.gpgsign': $('advCfgGpg')?.value || '',
      'gpg.format': $('advCfgGpgFormat')?.value || '',
      'pull.rebase': $('advCfgPullRebase')?.value || '',
      'fetch.prune': $('advCfgFetchPrune')?.value || '',
    };
    try {
      await api('/api/git-wb/config-set', { target_dir: targetDir(), entries });
      toast('已儲存本機 Git 設定（.git/config）');
      loadLocalConfig();
    } catch (e) {
      toast(e.message || '儲存設定失敗', true);
    }
  }

  // ── 5. Patch Export/Apply + Submodule & Worktree ───────────────────────────
  async function exportPatch(opts) {
    try {
      const r = await api('/api/git-wb/patch-export', Object.assign({ target_dir: targetDir() }, opts || {}));
      if ($('advPatchText')) $('advPatchText').value = r.patch || '';
      if (!r.patch) { toast('目前沒有可匯出的差異內容', true); return; }
      toast(`已產生 ${r.filename}（${r.bytes} bytes）`);
      if (opts && opts.download && window.azuDownloadFile) {
        window.azuDownloadFile(r.filename || 'changes.patch', r.patch, 'text/plain;charset=utf-8');
      }
    } catch (e) {
      toast(e.message || '匯出 Patch 失敗', true);
    }
  }

  async function applyPatch(checkOnly) {
    const patch = $('advPatchText')?.value || '';
    if (!patch.trim()) { toast('請先貼上或匯出 Patch 內容', true); return; }
    try {
      const r = await api('/api/git-wb/patch-apply', { target_dir: targetDir(), patch, check_only: !!checkOnly });
      toast(r.message || (checkOnly ? 'Patch 檢查通過' : 'Patch 已套用'));
      if (!checkOnly && typeof window.gwRefreshChangesOnly === 'function') window.gwRefreshChangesOnly();
    } catch (e) {
      toast(e.message || 'Patch 套用失敗', true);
    }
  }

  async function loadSubmodulesWorktrees(action, extra) {
    try {
      const r = await api('/api/git-wb/submodule-worktree', Object.assign({ target_dir: targetDir(), action: action || 'list' }, extra || {}));
      if (action && action !== 'list' && typeof window.gwInspectRepo === 'function') window.gwInspectRepo();
      const smBox = $('advSubmoduleList');
      if (smBox) {
        const sms = r.submodules || [];
        smBox.innerHTML = sms.length
          ? sms.map((s) => `<div class="azu-list-item mono" style="font-size:11.5px;"><strong>${esc(s.path)}</strong> · ${esc(s.sha)} <span class="azu-pill">${esc(s.state)}</span></div>`).join('')
          : '<div class="azu-empty">此倉庫沒有 .gitmodules 子模組</div>';
      }
      const wtBox = $('advWorktreeList');
      if (wtBox) {
        const wts = r.worktrees || [];
        wtBox.innerHTML = wts.length
          ? wts.map((w) => `<div class="azu-list-item" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
              <div class="mono" style="font-size:11.5px;min-width:0;flex:1;word-break:break-all;">
                <strong>${esc(w.branch || '(detached)')}</strong> · ${esc(w.head || '')}
                <div style="color:var(--muted);">${esc(w.path)}</div>
              </div>
              ${w.is_main ? '<span class="azu-pill ok">主工作樹</span>' : `<button type="button" class="azu-btn xs danger" data-wt-del="${esc(w.path)}">移除</button>`}
            </div>`).join('')
          : '<div class="azu-empty">無 Worktree 資料</div>';
        wtBox.querySelectorAll('[data-wt-del]').forEach((b) => {
          b.onclick = async () => {
            const ok = await confirmDialog(`確定要移除 Worktree「${b.dataset.wtDel}」嗎？`, { title: '移除 Worktree', danger: true });
            if (!ok) return;
            if (await loadSubmodulesWorktrees('worktree_remove', { path: b.dataset.wtDel })) {
              toast('已移除 Worktree');
            }
          };
        });
      }
      return true;
    } catch (e) {
      toast(e.message || '讀取子模組 / Worktree 失敗', true);
      return false;
    }
  }


  // ── 6. Git Bisect Binary Search ────────────────────────────────────────────
  function renderBisectStatus(r) {
    const isActive = Boolean(r && r.active);
    if ($('advBisectStartBtn')) $('advBisectStartBtn').disabled = isActive;
    ['advBisectGoodBtn', 'advBisectBadBtn', 'advBisectSkipBtn', 'advBisectResetBtn'].forEach((id) => {
      if ($(id)) $(id).disabled = !isActive;
    });
    const box = $('advBisectStatus');
    if (!box) return;
    const stepMatch = String(r.message || '').match(/roughly\s+(\d+)\s+step/i);
    const stepPill = isActive && stepMatch ? ` <span class="azu-pill">約剩 ${esc(stepMatch[1])} 步</span>` : '';
    const msg = r.message ? `<div class="mono" style="margin-bottom:6px;white-space:pre-wrap;color:var(--accent);">${esc(r.message)}</div>` : '';
    const cur = r.current_sha ? `<div class="mono" style="font-size:11.5px;color:var(--muted);display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:4px;"><span>目前檢出：<strong>${esc(r.current_sha)}</strong> ${esc(r.current_subject || '')}</span><button type="button" class="azu-btn xs" data-jump-commit="${esc(r.current_sha)}" title="在分支樹定位目前檢出 Commit">在分支樹定位</button></div>` : '';
    const log = r.log ? `<pre class="mono" style="margin:8px 0 0;padding:8px;background:var(--bg);border:1px solid var(--border);border-radius:6px;font-size:11px;max-height:200px;overflow:auto;">${esc(r.log)}</pre>` : '';
    box.innerHTML = isActive
      ? `${msg}<span class="azu-pill warn">Bisect 進行中</span>${stepPill} ${cur}${log}`
      : `${msg}<span class="azu-pill ok">未進行 Bisect</span> ${cur}`;
    if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(box, { returnLabel: 'Bisect' });
  }

  async function loadBisectStatus() {
    try {
      const r = await api('/api/git-wb/bisect', { target_dir: targetDir(), action: 'status' });
      renderBisectStatus(r);
    } catch (e) {
      if ($('advBisectStatus')) $('advBisectStatus').textContent = e.message || '無法讀取 Bisect 狀態';
    }
  }

  async function runBisectAction(action) {
    const body = { target_dir: targetDir(), action };
    if (action === 'start') {
      body.bad_ref = ($('advBisectBad')?.value || '').trim() || 'HEAD';
      body.good_ref = ($('advBisectGood')?.value || '').trim();
      if (!body.good_ref) { toast('請輸入已知正常的 Commit 或 Tag（Good Ref）', true); return; }
    }
    try {
      const r = await api('/api/git-wb/bisect', body);
      renderBisectStatus(r);
      toast(r.message || `Bisect ${action} 完成`);
      if (typeof window.gwInspectRepo === 'function') window.gwInspectRepo();
    } catch (e) {
      toast(e.message || `Bisect ${action} 失敗`, true);
    }
  }

  // ── 7. Hunk-Level Partial Staging Modal ────────────────────────────────────
  function splitDiffIntoHunks(diffText) {
    const lines = String(diffText || '').split('\n');
    const header = [];
    const hunks = [];
    let cur = null;
    for (const ln of lines) {
      if (ln.startsWith('@@ ')) {
        if (cur) hunks.push(cur);
        cur = { header: ln, lines: [ln] };
      } else if (!cur) {
        header.push(ln);
      } else {
        cur.lines.push(ln);
      }
    }
    if (cur) hunks.push(cur);
    return { header: header.join('\n'), hunks };
  }

  function openHunkStageModal(filePath, diffText, isStaged) {
    const parsed = splitDiffIntoHunks(diffText);
    if (!parsed.hunks.length) { toast('此檔案沒有可拆分的差異區塊（Hunk）', true); return; }
    const { bd, close } = createGwModal({
      id: 'gw-hunk-stage-bd',
      title: `分段${isStaged ? '取消暫存' : '暫存'}：${filePath}`,
      width: 'min(760px,94vw)',
      maxHeight: '84vh',
      bodyStyle: 'padding:12px 16px;flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;gap:10px;',
      bodyHtml: parsed.hunks.map((h, i) => `<div class="azu-card" style="margin:0;padding:8px;">
        <div class="azu-row" style="justify-content:space-between;align-items:center;margin-bottom:6px;">
          <code class="mono" style="font-size:11.5px;color:var(--accent);">${esc(h.header)}</code>
          <button type="button" class="azu-btn xs primary" data-apply-hunk="${i}">${isStaged ? '取消暫存此段' : '暫存此段'}</button>
        </div>
        <pre class="mono" style="margin:0;padding:8px;background:var(--bg);border:1px solid var(--border);border-radius:6px;font-size:11px;overflow-x:auto;overflow-y:hidden;">${esc(h.lines.join('\n'))}</pre>
      </div>`).join(''),
    });
    bd.querySelectorAll('[data-apply-hunk]').forEach((btn) => {
      btn.onclick = async () => {
        const idx = Number(btn.dataset.applyHunk);
        const h = parsed.hunks[idx];
        const patch = parsed.header + '\n' + h.lines.join('\n') + '\n';
        btn.disabled = true;
        try {
          await api('/api/git-wb/apply-hunk', { target_dir: targetDir(), patch, reverse: Boolean(isStaged) });
          toast(isStaged ? '已取消暫存該區塊' : '已暫存該區塊');
          close();
          if (typeof window.gwRefreshChangesOnly === 'function') window.gwRefreshChangesOnly();
        } catch (e) {
          toast(e.message || '分段暫存失敗', true);
          btn.disabled = false;
        }
      };
    });
  }

  window.gwOpenHunkStageModal = openHunkStageModal;

  // ── 8. Phase 2: Block Conflict Resolver, Interactive Rebase & Hooks ────────
  let rebasePlanState = { base_sha: '', items: [] };

  async function openConflictBlockModal(relPath) {
    if (!relPath) return;
    try {
      const r = await api('/api/git-wb/conflict-blocks', { target_dir: targetDir(), path: relPath });
      if (!r || !r.ok) throw new Error((r && r.error) || '無法讀取衝突區塊');
      if (!r.conflict_count) { toast('此檔案目前沒有 <<<<<<< 衝突標記', true); return; }
      const choices = Array(r.conflict_count).fill('ours');
      const conflictSegs = (r.segments || []).filter((s) => s.type === 'conflict');
      const { bd, close } = createGwModal({
        id: 'gw-conflict-block-bd',
        title: `逐段解決衝突：${r.path}`,
        titleBadgeHtml: `<span class="azu-pill warn">${r.conflict_count} 處衝突</span>`,
        headerActionsHtml: '<button type="button" class="azu-btn xs" id="gwCbAllOurs">全部保留目前</button><button type="button" class="azu-btn xs" id="gwCbAllTheirs">全部採用傳入</button>',
        width: 'min(860px,95vw)',
        maxHeight: '86vh',
        bodyStyle: 'padding:12px 16px;flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;gap:12px;',
        bodyHtml: conflictSegs.map((seg) => `<div class="azu-card" style="margin:0;padding:10px;" data-cb-idx="${seg.index}">
          <div class="azu-row" style="justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
            <strong style="font-size:12px;">衝突區塊 #${seg.index + 1}</strong>
            <div class="azu-row" style="gap:4px;flex-wrap:wrap;">
              <button type="button" class="azu-btn xs primary" data-cb-pick="ours" data-cb-i="${seg.index}">保留目前 (${esc(seg.ours_label)})</button>
              <button type="button" class="azu-btn xs" data-cb-pick="theirs" data-cb-i="${seg.index}">採用傳入 (${esc(seg.theirs_label)})</button>
              <button type="button" class="azu-btn xs" data-cb-pick="both_ours_first" data-cb-i="${seg.index}">兩者保留</button>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <div>
              <div style="font-size:11px;color:var(--ok);margin-bottom:3px;">目前 (${esc(seg.ours_label)})</div>
              <pre class="mono" style="margin:0;padding:8px;background:var(--bg);border:1px solid var(--border);border-radius:6px;font-size:11px;overflow-x:auto;overflow-y:hidden;">${esc(seg.ours || '(空)')}</pre>
            </div>
            <div>
              <div style="font-size:11px;color:var(--accent);margin-bottom:3px;">傳入 (${esc(seg.theirs_label)})</div>
              <pre class="mono" style="margin:0;padding:8px;background:var(--bg);border:1px solid var(--border);border-radius:6px;font-size:11px;overflow-x:auto;overflow-y:hidden;">${esc(seg.theirs || '(空)')}</pre>
            </div>
          </div>
        </div>`).join(''),
        footHtml: '<button type="button" class="azu-btn small" data-gw-modal-close="1">取消</button><button type="button" class="azu-btn small primary" id="gwCbApply">套用並標記已解決 (git add)</button>',
      });
      const syncBtns = () => {
        bd.querySelectorAll('[data-cb-pick]').forEach((b) => {
          const i = Number(b.dataset.cbI);
          b.classList.toggle('primary', choices[i] === b.dataset.cbPick);
        });
      };
      bd.querySelectorAll('[data-cb-pick]').forEach((b) => {
        b.onclick = () => { choices[Number(b.dataset.cbI)] = b.dataset.cbPick; syncBtns(); };
      });
      bd.querySelector('#gwCbAllOurs').onclick = () => { choices.fill('ours'); syncBtns(); };
      bd.querySelector('#gwCbAllTheirs').onclick = () => { choices.fill('theirs'); syncBtns(); };
      bd.querySelector('#gwCbApply').onclick = async () => {
        const btn = bd.querySelector('#gwCbApply');
        btn.disabled = true;
        try {
          await api('/api/git-wb/conflict-blocks-apply', { target_dir: targetDir(), path: r.path, choices, stage: true });
          toast(`已解決 ${r.path} 的 ${r.conflict_count} 處衝突並暫存`);
          close();
          if (typeof window.gwRefreshChangesOnly === 'function') window.gwRefreshChangesOnly();
          renderConflictList();
        } catch (err) {
          toast(err.message || '套用衝突解決失敗', true);
          btn.disabled = false;
        }
      };
    } catch (err) {
      toast(err.message || '讀取衝突區塊失敗', true);
    }
  }
  window.gwOpenConflictBlockModal = openConflictBlockModal;

  function updateDeepTabBadge() {
    const badge = $('advDeepBadge');
    if (!badge) return;
    const cfiles = (typeof state !== 'undefined' && state.data && state.data.op_state && Array.isArray(state.data.op_state.conflict_files))
      ? state.data.op_state.conflict_files.length : 0;
    const unpushed = (rebasePlanState && Array.isArray(rebasePlanState.items)) ? rebasePlanState.items.length : 0;
    const total = cfiles + unpushed;
    if (total > 0) {
      badge.textContent = String(total);
      badge.className = `azu-pill ${cfiles > 0 ? 'danger' : 'warn'}`;
      badge.style.display = 'inline-block';
    } else {
      badge.style.display = 'none';
    }
  }

  function renderConflictList() {
    const box = $('advConflictList');
    if (!box) return;
    const cfiles = (typeof state !== 'undefined' && state.data && state.data.op_state && Array.isArray(state.data.op_state.conflict_files))
      ? state.data.op_state.conflict_files : [];
    const pill = $('advConflictPill');
    if (pill) {
      pill.textContent = `${cfiles.length} 個衝突`;
      pill.className = `azu-pill ${cfiles.length ? 'danger' : ''}`;
    }
    const fold = $('advConflictFold');
    if (fold) fold.open = cfiles.length > 0;
    box.innerHTML = cfiles.length
      ? cfiles.map((fp) => `<div class="azu-list-item" style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <span class="mono" style="font-size:12px;">${esc(fp)}</span>
          <button type="button" class="azu-btn xs primary" data-deep-cb="${esc(fp)}">逐段解決衝突</button>
        </div>`).join('')
      : '<div style="color:var(--muted);font-size:12px;">目前沒有合併衝突檔案。</div>';
    box.querySelectorAll('[data-deep-cb]').forEach((b) => {
      b.onclick = () => openConflictBlockModal(b.dataset.deepCb);
    });
    updateDeepTabBadge();
  }

  function renderRebasePlan() {
    const box = $('advRebaseList');
    if (!box) return;
    const items = rebasePlanState.items || [];
    if (!items.length) {
      box.innerHTML = '<div class="azu-empty">目前沒有待整理的未推送 Commit。</div>';
      return;
    }
    box.innerHTML = items.map((it, idx) => `<div class="azu-list-item" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
      <button type="button" class="azu-btn xs" data-rb-mv="up" data-rb-i="${idx}" ${idx === 0 ? 'disabled' : ''} title="上移">${azuSvg("arrowUp", "12px", "↑")}</button>
      <button type="button" class="azu-btn xs" data-rb-mv="dn" data-rb-i="${idx}" ${idx === items.length - 1 ? 'disabled' : ''} title="下移">${azuSvg("arrowDown", "12px", "↓")}</button>
      <select class="azu-select" style="width:92px;padding:2px 6px;font-size:11.5px;" data-rb-act="${idx}">
        <option value="pick"${it.action === 'pick' ? ' selected' : ''}>pick</option>
        <option value="squash"${it.action === 'squash' ? ' selected' : ''}>squash</option>
        <option value="reword"${it.action === 'reword' ? ' selected' : ''}>reword</option>
        <option value="drop"${it.action === 'drop' ? ' selected' : ''}>drop</option>
      </select>
      ${(it.sha || it.short_sha) ? `<button type="button" class="azu-btn xs mono" data-jump-commit="${esc(it.sha || it.short_sha)}" title="在分支樹定位此 Commit">${esc(it.short_sha)}</button>` : ''}
      <span style="flex:1;min-width:140px;font-size:12px;">${esc(it.subject)}</span>
      ${it.action === 'reword' ? `<input type="text" class="azu-input" style="width:220px;padding:2px 7px;font-size:11.5px;" data-rb-msg="${idx}" value="${esc(it.message || it.subject)}" placeholder="新 Commit 訊息" />` : ''}
    </div>`).join('');
    if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(box, { returnLabel: '未推送 Commit' });
    box.querySelectorAll('[data-rb-mv]').forEach((b) => {
      b.onclick = () => {
        const i = Number(b.dataset.rbI);
        const j = b.dataset.rbMv === 'up' ? i - 1 : i + 1;
        if (j < 0 || j >= items.length) return;
        const tmp = items[i]; items[i] = items[j]; items[j] = tmp;
        renderRebasePlan();
      };
    });
    box.querySelectorAll('[data-rb-act]').forEach((sel) => {
      sel.onchange = () => {
        const i = Number(sel.dataset.rbAct);
        items[i].action = sel.value;
        if (sel.value === 'reword' && !items[i].message) items[i].message = items[i].subject;
        renderRebasePlan();
      };
    });
    box.querySelectorAll('[data-rb-msg]').forEach((inp) => {
      inp.oninput = () => { items[Number(inp.dataset.rbMsg)].message = inp.value; };
    });
  }

  async function loadUnpushedCommits() {
    const meta = $('advRebaseMeta');
    try {
      const r = await api('/api/git-wb/unpushed-commits', { target_dir: targetDir(), limit: 15 });
      rebasePlanState = {
        base_sha: r.base_sha || '',
        items: (r.commits || []).map((c) => Object.assign({}, c, { action: 'pick', message: c.subject })),
      };
      if (meta) {
        meta.textContent = r.has_upstream ? `未推送 ${rebasePlanState.items.length} 筆 (vs ${r.upstream})` : `最近 ${rebasePlanState.items.length} 筆（尚無上游分支）`;
      }
      const rbFold = $('advRebaseFold');
      if (rbFold) rbFold.open = rebasePlanState.items.length > 0;
      renderRebasePlan();
      updateDeepTabBadge();
    } catch (err) {
      if ($('advRebaseList')) $('advRebaseList').innerHTML = `<div class="azu-empty">${esc(err.message || '載入未推送 Commit 失敗')}</div>`;
    }
  }

  async function loadHooksStatus() {
    try {
      const r = await api('/api/git-wb/hooks-status', { target_dir: targetDir() });
      const pill = $('advHookStatusPill');
      const note = $('advHookNote');
      const checks = new Set(r.checks || []);
      if ($('advHookChkGuard')) $('advHookChkGuard').checked = checks.has('repo_guard');
      if ($('advHookChkText')) $('advHookChkText').checked = checks.has('text_inspector');
      if ($('advHookChkTest')) $('advHookChkTest').checked = checks.has('unittest');
      if (pill) {
        if (r.managed) { pill.textContent = `已啟用 (${(r.checks || []).length} 項)`; pill.className = 'azu-pill ok'; }
        else if (r.custom_conflict) { pill.textContent = '已有自訂 Hook'; pill.className = 'azu-pill warn'; }
        else { pill.textContent = '未啟用'; pill.className = 'azu-pill'; }
      }
      if (note && r.custom_conflict) {
        note.textContent = '偵測到非 AzuWorkflows 管理的自訂 .git/hooks/pre-commit，啟用時會先詢問是否覆蓋。';
      }
    } catch (_) {}
  }

  function loadDeepGitPane() {
    renderConflictList();
    loadUnpushedCommits();
  }


  // Wire UI events
  function initAdvUi() {
    bindLfsUi();
    document.querySelectorAll('#gwAdvSeg [data-adv-sub]').forEach((b) => {
      b.onclick = () => setAdvSubTab(b.dataset.advSub);
    });
    document.querySelectorAll('[data-ref-picker="1"]').forEach((el) => refPicker.attach(el));
    if ($('advGuideJumpBtn')) {
      $('advGuideJumpBtn').onclick = () => {
        if (typeof window.azuOpenGuide === 'function') window.azuOpenGuide(ADV_GUIDE_HINTS[advSubTab] || '進階工具');
      };
    }
    if ($('advCmpRunBtn')) $('advCmpRunBtn').onclick = runCompareRefs;
    if ($('advBlamePath')) filePicker.attach($('advBlamePath'), { onPick: () => runFileBlame() });
    if ($('advBlameBrowseBtn')) $('advBlameBrowseBtn').onclick = () => openFilePickerModal($('advBlamePath'), { onPick: () => runFileBlame() });
    if ($('advBlameRunBtn')) $('advBlameRunBtn').onclick = () => runFileBlame();
    if ($('advReflogRefreshBtn')) $('advReflogRefreshBtn').onclick = loadReflog;
    if ($('advReflogFilter')) $('advReflogFilter').addEventListener('input', renderReflogList);
    if ($('advBisectSwapBtn')) {
      $('advBisectSwapBtn').onclick = () => {
        const b = $('advBisectBad');
        const g = $('advBisectGood');
        if (!b || !g) return;
        const tmp = b.value;
        b.value = g.value;
        g.value = tmp;
      };
    }
    if ($('advRemoteAddBtn')) {
      $('advRemoteAddBtn').onclick = async () => {
        const name = ($('advRemoteName')?.value || '').trim();
        const url = ($('advRemoteUrl')?.value || '').trim();
        if (!name || !url) { toast('請填寫遠端名稱與網址', true); return; }
        const act = knownRemoteNames.has(name) ? 'set-url' : 'add';
        try {
          await api('/api/git-wb/remote-action', { target_dir: targetDir(), action: act, name, url });
          toast(act === 'set-url' ? `已更新遠端 ${name} 網址` : `已新增遠端 ${name}`);
          if ($('advRemoteName')) $('advRemoteName').value = '';
          if ($('advRemoteUrl')) $('advRemoteUrl').value = '';
          loadRemotes();
        } catch (e) {
          toast(e.message || '設定遠端失敗', true);
        }
      };
    }
    if ($('advCfgSaveBtn')) $('advCfgSaveBtn').onclick = saveLocalConfig;
    if ($('advPatchWorkBtn')) $('advPatchWorkBtn').onclick = () => exportPatch({ staged: false });
    if ($('advPatchStagedBtn')) $('advPatchStagedBtn').onclick = () => exportPatch({ staged: true });
    if ($('advPatchDlBtn')) $('advPatchDlBtn').onclick = () => {
      const txt = $('advPatchText')?.value || '';
      if (!txt.trim()) { toast('目前沒有 Patch 內容可下載', true); return; }
      if (window.azuDownloadFile) window.azuDownloadFile('changes.patch', txt, 'text/plain;charset=utf-8');
    };
    if ($('advPatchCheckBtn')) $('advPatchCheckBtn').onclick = () => applyPatch(true);
    if ($('advPatchApplyBtn')) $('advPatchApplyBtn').onclick = () => applyPatch(false);
    if ($('advSubmoduleUpdateBtn')) {
      $('advSubmoduleUpdateBtn').onclick = async () => {
        if (await loadSubmodulesWorktrees('submodule_update')) toast('已同步子模組');
      };
    }
    if ($('advWtAddBtn')) {
      $('advWtAddBtn').onclick = async () => {
        const p = ($('advWtPath')?.value || '').trim();
        const br = ($('advWtBranch')?.value || '').trim();
        if (!p) { toast('請填寫 Worktree 路徑', true); return; }
        if (await loadSubmodulesWorktrees('worktree_add', { path: p, branch: br })) {
          toast('已新增 Worktree');
          if ($('advWtPath')) $('advWtPath').value = '';
          if ($('advWtBranch')) $('advWtBranch').value = '';
        }
      };
    }
    if ($('advBisectStartBtn')) $('advBisectStartBtn').onclick = () => runBisectAction('start');
    if ($('advBisectGoodBtn')) $('advBisectGoodBtn').onclick = () => runBisectAction('good');
    if ($('advBisectBadBtn')) $('advBisectBadBtn').onclick = () => runBisectAction('bad');
    if ($('advBisectSkipBtn')) $('advBisectSkipBtn').onclick = () => runBisectAction('skip');
    if ($('advBisectResetBtn')) $('advBisectResetBtn').onclick = () => runBisectAction('reset');
    if ($('gwBisectGoodBtn')) $('gwBisectGoodBtn').onclick = () => runBisectAction('good');
    if ($('gwBisectBadBtn')) $('gwBisectBadBtn').onclick = () => runBisectAction('bad');
    if ($('gwBisectSkipBtn')) $('gwBisectSkipBtn').onclick = () => runBisectAction('skip');
    if ($('gwBisectResetBtn')) $('gwBisectResetBtn').onclick = () => runBisectAction('reset');
    if ($('advConflictRefreshBtn')) $('advConflictRefreshBtn').onclick = (e) => { e.preventDefault(); e.stopPropagation(); if ($('refreshBtn')) $('refreshBtn').click(); setTimeout(renderConflictList, 300); };
    if ($('advRebaseReloadBtn')) $('advRebaseReloadBtn').onclick = (e) => { e.preventDefault(); e.stopPropagation(); loadUnpushedCommits(); };
    if ($('advRebaseApplyBtn')) {
      $('advRebaseApplyBtn').onclick = async (e) => { e.preventDefault(); e.stopPropagation();
        if (!rebasePlanState.base_sha || !rebasePlanState.items.length) { toast('沒有可執行的 Rebase 計畫', true); return; }
        const ok = await confirmDialog(`確定要對 ${rebasePlanState.items.length} 筆 Commit 執行視覺化 Rebase 嗎？發生衝突時會自動中止還原。`, { title: '確認執行 Interactive Rebase', danger: true });
        if (!ok) return;
        try {
          await api('/api/git-wb/interactive-rebase', {
            target_dir: targetDir(),
            base_sha: rebasePlanState.base_sha,
            plan: rebasePlanState.items.map((it) => ({ sha: it.sha, action: it.action, message: it.message || '' })),
          });
          toast('Interactive Rebase 已完成');
          if ($('refreshBtn')) $('refreshBtn').click();
          loadUnpushedCommits();
        } catch (err) { toast(err.message || 'Interactive Rebase 失敗', true); }
      };
    }
    if ($('advHookSaveBtn')) {
      $('advHookSaveBtn').onclick = async () => {
        const checks = ['advHookChkGuard', 'advHookChkText', 'advHookChkTest']
          .map((id) => $(id)).filter((el) => el && el.checked).map((el) => el.value);
        if (!checks.length) { toast('請至少勾選一項提交前檢查', true); return; }
        let force = false;
        if ($('advHookStatusPill') && $('advHookStatusPill').textContent.includes('自訂')) {
          force = await confirmDialog('偵測到既有自訂 pre-commit Hook，確定要覆蓋為 AzuWorkflows 管理的 Hook 嗎？', { title: '覆蓋既有 Hook', danger: true });
          if (!force) return;
        }
        try {
          await api('/api/git-wb/hooks-set', { target_dir: targetDir(), enabled: true, checks, force });
          toast('已啟用／更新 pre-commit Hook');
          loadHooksStatus();
        } catch (err) { toast(err.message || '更新 Hook 失敗', true); }
      };
    }
    if ($('advHookDisableBtn')) {
      $('advHookDisableBtn').onclick = async () => {
        const ok = await confirmDialog('確定要停用本機 pre-commit Hook 嗎？', { title: '停用 pre-commit Hook', danger: true });
        if (!ok) return;
        try {
          await api('/api/git-wb/hooks-set', { target_dir: targetDir(), enabled: false, force: false });
          toast('已停用 pre-commit Hook');
          loadHooksStatus();
        } catch (err) { toast(err.message || '停用 Hook 失敗', true); }
      };
    }
  }

  function syncAdvancedRepo(res, repoChanged) {
    const branches = Array.isArray(res?.branches) ? res.branches.map((b) => (typeof b === 'string' ? b : (b.name || ''))).filter(Boolean) : [];
    const tags = Array.isArray(res?.tags) ? res.tags.map((t) => (typeof t === 'string' ? t : (t.name || ''))).filter(Boolean) : [];
    refCatalog = {
      common: ['HEAD', 'HEAD~1', 'HEAD~5'],
      branches: Array.from(new Set(branches)),
      tags: Array.from(new Set(tags)),
    };
    refPicker.refresh();
    const brDl = $('gwAdvBranchDatalist');
    if (brDl) {
      brDl.innerHTML = Array.from(new Set(branches)).map((b) => `<option value="${esc(b)}"></option>`).join('');
    }
    if (repoChanged) {
      blameFilesLoadedFor = '';
      blameFilesCache = [];
      rebasePlanState = { base_sha: '', items: [] };
      if ($('advReflogFilter')) $('advReflogFilter').value = '';
      if ($('advCmpSummary')) $('advCmpSummary').innerHTML = '';
      if ($('advCmpList')) $('advCmpList').innerHTML = '<div class="azu-empty">輸入兩個分支、Tag 或 Commit SHA 後點擊「開始比較」。</div>';
      if ($('advCmpDiff')) $('advCmpDiff').innerHTML = '<div class="gw-diff-placeholder">點擊左側變更檔案檢視兩點差異。</div>';
      if ($('advBlameOut')) $('advBlameOut').innerHTML = '<div class="azu-empty">輸入檔案路徑以逐行檢視最後修改 Commit，並可一鍵還原單檔至該歷史版本。</div>';
      if ($('advPatchText')) $('advPatchText').value = '';
    }
    updateDeepTabBadge();
    const panel = $('panel-advanced');
    if (panel && panel.classList.contains('active') && res && res.is_git_repo !== false) {
      if (advSubTab === 'reflog') loadReflog();
      else if (advSubTab === 'remotes') { loadRemotes(); loadLocalConfig(); loadHooksStatus(); }
      else if (advSubTab === 'patch') loadSubmodulesWorktrees();
      else if (advSubTab === 'bisect') loadBisectStatus();
    else if (advSubTab === 'lfs') loadLfsStatus();
    else if (advSubTab === 'deep') loadDeepGitPane();
  else if (advSubTab === 'insights') { loadBlameFileList(); if (typeof window.gwLoadSigningStatus === 'function') window.gwLoadSigningStatus(); }
    }
  }


  // ── Git LFS 大型檔案管理 ───────────────────────────────────────────────
  function syncLfsCmdPreview() {
    const pv = $('advLfsCmdPreview');
    if (!pv) return;
    const pat = ($('advLfsPattern') && $('advLfsPattern').value.trim()) || '<pattern>';
    pv.textContent = `$ git lfs track "${pat}"`;
  }

  function renderLfsStatus(r) {
    const badge = $('advLfsBadge');
    const patsEl = $('advLfsPatterns');
    const filesEl = $('advLfsFiles');
    if (!badge || !patsEl || !filesEl) return;
    if (!r || !r.installed) {
      badge.textContent = '未安裝 git-lfs';
      badge.className = 'azu-pill warn';
      patsEl.innerHTML = '<span style="font-size:12px;color:var(--muted);">系統尚未安裝 git-lfs，請先安裝後重新掃描。</span>';
      filesEl.innerHTML = '<div class="azu-empty">未偵測到 git-lfs。</div>';
      return;
    }
    badge.textContent = r.version || '已安裝';
    badge.className = 'azu-pill ok';
    const pats = r.patterns || [];
    patsEl.innerHTML = pats.length
      ? pats.map((p) => `<span class="azu-pill mono">${esc(p)}</span>`).join('')
      : '<span style="font-size:12px;color:var(--muted);">尚無追蹤規則</span>';
    const files = r.files || [];
    filesEl.innerHTML = files.length
      ? files.map((f) => `<div class="azu-row" style="justify-content:space-between;padding:4px 6px;border-bottom:1px solid var(--border);font-size:12px;"><span class="mono">${esc(f.path)}</span><span class="azu-pill ${f.downloaded ? 'ok' : 'warn'}">${f.downloaded ? '已下載' : '指標檔'}</span></div>`).join('')
      : '<div class="azu-empty">尚未偵測到 LFS 託管檔案。</div>';
  }

  async function loadLfsStatus() {
    try {
      const r = await api('/api/git-wb/lfs-status', { target_dir: $('targetDir').value.trim() });
      renderLfsStatus(r);
    } catch (err) {
      toast(err.message || '載入 Git LFS 狀態失敗', true);
    }
  }

  async function runLfsAction(action, btn) {
    const pattern = ($('advLfsPattern') && $('advLfsPattern').value.trim()) || '';
    if ((action === 'track' || action === 'untrack') && !pattern) {
      toast('請先輸入要追蹤或取消追蹤的規則（如 *.psd）', true);
      return;
    }
    await withBtnBusy(btn, '執行中…', async () => {
      try {
        const r = await api('/api/git-wb/lfs-action', { target_dir: $('targetDir').value.trim(), action, pattern });
        if (r.status) renderLfsStatus(r.status);
        else await loadLfsStatus();
        toast(`已完成 git lfs ${action}${pattern ? ' ' + pattern : ''}`);
        if (action !== 'install' && typeof window.gwRefreshChangesOnly === 'function') window.gwRefreshChangesOnly();
      } catch (err) {
        toast(err.message || `git lfs ${action} 失敗`, true);
      }
    });
  }

  function bindLfsUi() {
    if ($('advLfsPattern')) $('advLfsPattern').addEventListener('input', syncLfsCmdPreview);
    if ($('advLfsRefreshBtn')) $('advLfsRefreshBtn').onclick = () => withBtnBusy($('advLfsRefreshBtn'), '', loadLfsStatus);
    if ($('advLfsInstallBtn')) $('advLfsInstallBtn').onclick = () => runLfsAction('install', $('advLfsInstallBtn'));
    if ($('advLfsPullBtn')) $('advLfsPullBtn').onclick = () => runLfsAction('pull', $('advLfsPullBtn'));
    if ($('advLfsTrackBtn')) $('advLfsTrackBtn').onclick = () => runLfsAction('track', $('advLfsTrackBtn'));
    if ($('advLfsUntrackBtn')) $('advLfsUntrackBtn').onclick = () => runLfsAction('untrack', $('advLfsUntrackBtn'));
    syncLfsCmdPreview();
  }

  bindLfsUi();

    window.gwSyncAdvancedRepo = syncAdvancedRepo;
  window.gwOpenAdvanced = (subTab, opts) => {
    const tabBtn = document.querySelector('#gwTabs [data-tab="advanced"]');
    if (tabBtn) tabBtn.click();
    setAdvSubTab(subTab || 'compare');
    if (subTab === 'blame' && opts && opts.path) runFileBlame(opts.path, opts.rev || 'HEAD');
    if (subTab === 'patch' && opts && opts.sha) exportPatch({ sha: opts.sha });
  };
  window.gwRunResetCommit = runResetCommit;

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initAdvUi);
  else initAdvUi();
})();
