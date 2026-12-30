// Git Workbench — rule tree editor (.gitignore / .gitattributes / .release_bundle.json) & boot
function fmtRtSize(bytes) {
  if (!bytes) return '';
  return typeof window.azuFmtSize === 'function' ? window.azuFmtSize(bytes) : (bytes + ' B');
}

function isRuleDraftDirty() {
  return state.ruleDraftText !== state.ruleSavedText;
}

function resetRuleHistory() {
  state.ruleUndoStack = [];
  state.ruleRedoStack = [];
  state.ruleRawSnapBase = null;
  if (state.ruleRawSnapTimer) { clearTimeout(state.ruleRawSnapTimer); state.ruleRawSnapTimer = null; }
  updateRuleDirtyUi();
}

function pushRuleHistory(prevText) {
  if (typeof prevText !== 'string') return;
  if (state.ruleUndoStack.length && state.ruleUndoStack[state.ruleUndoStack.length - 1] === prevText) return;
  state.ruleUndoStack.push(prevText);
  if (state.ruleUndoStack.length > 60) state.ruleUndoStack.shift();
  state.ruleRedoStack = [];
}

function flushRuleRawSnap() {
  if (state.ruleRawSnapBase !== null && state.ruleRawSnapBase !== state.ruleDraftText) {
    pushRuleHistory(state.ruleRawSnapBase);
  }
  state.ruleRawSnapBase = null;
  if (state.ruleRawSnapTimer) { clearTimeout(state.ruleRawSnapTimer); state.ruleRawSnapTimer = null; }
}

function canRuleUndo() {
  return state.ruleUndoStack.length > 0 || (state.ruleRawSnapBase !== null && state.ruleRawSnapBase !== state.ruleDraftText);
}

function ruleUndo() {
  flushRuleRawSnap();
  if (!state.ruleUndoStack.length) return;
  const prev = state.ruleUndoStack.pop();
  state.ruleRedoStack.push(state.ruleDraftText);
  if (state.ruleRedoStack.length > 60) state.ruleRedoStack.shift();
  applyDraftChange(prev, false, true);
}

function ruleRedo() {
  if (!state.ruleRedoStack.length) return;
  const next = state.ruleRedoStack.pop();
  state.ruleUndoStack.push(state.ruleDraftText);
  if (state.ruleUndoStack.length > 60) state.ruleUndoStack.shift();
  applyDraftChange(next, false, true);
}

function updateRuleDirtyUi() {
  const dirty = isRuleDraftDirty();
  if ($('gwRtDirtyBadge')) $('gwRtDirtyBadge').style.display = dirty ? '' : 'none';
  if ($('gwRtUndoBtn')) $('gwRtUndoBtn').disabled = !canRuleUndo();
  if ($('gwRtRedoBtn')) $('gwRtRedoBtn').disabled = !state.ruleRedoStack.length;
  if ($('gwRtRevertBtn')) $('gwRtRevertBtn').disabled = !dirty;
  if ($('gwRtSaveBtn')) $('gwRtSaveBtn').disabled = !dirty;
  const diffBtn = $('gwRtDiffTabBtn');
  if (diffBtn) {
    const dt = (state.ruleTreeData && state.ruleTreeData.diff_text) || '';
    let adds = 0, dels = 0;
    if (dirty && dt) {
      for (const ln of dt.split('\n')) {
        if (ln.startsWith('+') && !ln.startsWith('+++')) adds++;
        else if (ln.startsWith('-') && !ln.startsWith('---')) dels++;
      }
    }
    diffBtn.textContent = (dirty && (adds || dels)) ? azuT('gw.rules.diff_btn_counts', { adds, dels }, '差異 (+{adds} / -{dels})') : azuT('gw.rules.diff_btn_label', '差異 (Diff)');
  }
}

function setRuleEdMode(mode) {
  flushRuleRawSnap();
  state.ruleTreeEdMode = mode;
  document.querySelectorAll('[data-gw-rt-ed]').forEach(b => b.classList.toggle('primary', b.dataset.gwRtEd === mode));
  if ($('gwRtBlocksView')) $('gwRtBlocksView').style.display = mode === 'blocks' ? '' : 'none';
  if ($('gwRtRawView')) $('gwRtRawView').style.display = mode === 'raw' ? '' : 'none';
  if ($('gwRtDiffView')) $('gwRtDiffView').style.display = mode === 'diff' ? '' : 'none';
  if (mode === 'raw' && $('gwRtRawView')) $('gwRtRawView').value = state.ruleDraftText;
  if (mode === 'blocks') renderRuleBlocks();
  if (mode === 'diff') renderRuleDiff();
}

function scheduleDraftPreview() {
  updateRuleDirtyUi();
  if (state.rulePreviewTimer) clearTimeout(state.rulePreviewTimer);
  state.rulePreviewTimer = setTimeout(() => loadRuleTree(true), 280);
}

function applyDraftChange(nextText, immediate, skipHistory) {
  if (!skipHistory && nextText !== state.ruleDraftText) {
    flushRuleRawSnap();
    pushRuleHistory(state.ruleDraftText);
  }
  state.ruleDraftText = nextText;
  if ($('gwRtRawView') && $('gwRtRawView').value !== nextText) $('gwRtRawView').value = nextText;
  updateRuleDirtyUi();
  if (state.ruleTreeEdMode === 'blocks') renderRuleBlocks();
  if (state.ruleTreeEdMode === 'diff') renderRuleDiff();
  if (immediate) loadRuleTree(true);
  else scheduleDraftPreview();
}

function parseRuleGroups(text, isExportIgnore) {
  const lines = String(text || '').replace(/\r\n/g, '\n').split('\n');
  const groups = [];
  let cur = { id: 'g_default', title: azuT('gw.rules.ungrouped', '未分群規則'), headerLineIdx: -1, startLine: 0, endLine: -1, managed: false, items: [] };
  let inManaged = false;
  const pushCur = (endIdx) => {
    if (cur.items.length || cur.headerLineIdx >= 0) {
      let e = typeof endIdx === 'number' ? endIdx : (cur.items.length ? cur.items[cur.items.length - 1].lineIdx : cur.headerLineIdx);
      while (e > cur.startLine && lines[e] !== undefined && lines[e].trim() === '') e--;
      cur.endLine = Math.max(cur.startLine, e);
      groups.push(cur);
    }
  };
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    const st = raw.trim();
    if (/^#\s*>>>\s*azu-workflows/i.test(st)) {
      pushCur(i - 1);
      inManaged = true;
      cur = { id: 'g_managed_' + i, title: azuT('gw.rules.managed_block', 'AzuWorkflows 託管區塊'), headerLineIdx: i, startLine: i, endLine: i, managed: true, items: [] };
      continue;
    }
    if (/^#\s*<<<\s*azu-workflows/i.test(st)) {
      cur.endLine = i;
      pushCur(i);
      inManaged = false;
      cur = { id: 'g_after_' + i, title: azuT('gw.rules.ungrouped', '未分群規則'), headerLineIdx: -1, startLine: i + 1, endLine: -1, managed: false, items: [] };
      continue;
    }
    if (!st) continue;
    if (!inManaged) {
      const mSec = st.match(/^#+\s*(?:={2,}|-{2,})\s*(.+?)\s*(?:={2,}|-{2,})?\s*$/);
      if (mSec && mSec[1]) {
        pushCur(i - 1);
        cur = { id: 'g_' + i, title: mSec[1].trim(), headerLineIdx: i, startLine: i, endLine: i, managed: false, items: [] };
        continue;
      }
    }
    if (isExportIgnore) {
      const mAct = raw.match(/^\s*(?!#)(.+?)\s+export-ignore\s*$/);
      const mDis = raw.match(/^\s*#\s*(.+?)\s+export-ignore\s*$/);
      if (mAct) cur.items.push({ lineIdx: i, pat: mAct[1].trim(), disabled: false, managed: inManaged });
      else if (mDis) cur.items.push({ lineIdx: i, pat: mDis[1].trim(), disabled: true, managed: inManaged });
    } else {
      if (st.startsWith('#')) {
        const inner = st.replace(/^#+\s*/, '').trim();
        const looksLikeRule = inner && !/\s{2,}/.test(inner) && !/^[-=]{3,}/.test(inner) && (/[/*.!]/.test(inner) || /^[A-Za-z0-9_.-]+\/?$/.test(inner));
        if (looksLikeRule) {
          cur.items.push({ lineIdx: i, pat: inner, disabled: true, managed: inManaged });
        } else if (!inManaged && inner) {
          pushCur(i - 1);
          cur = { id: 'g_' + i, title: inner, headerLineIdx: i, startLine: i, endLine: i, managed: false, items: [] };
        }
      } else {
        cur.items.push({ lineIdx: i, pat: st, disabled: false, managed: inManaged });
      }
    }
  }
  pushCur(lines.length - 1);
  if (!groups.length) groups.push({ id: 'g_default', title: azuT('gw.rules.ungrouped', '未分群規則'), headerLineIdx: -1, startLine: 0, endLine: 0, managed: false, items: [] });
  return groups;
}

function mutateLineRule(action, lineIdx, newPat, extraIdx) {
  const isExp = state.ruleTreeMode === 'gitattributes';
  const lines = String(state.ruleDraftText || '').replace(/\r\n/g, '\n').split('\n');
  if (action === 'add') {
    const clean = String(newPat || '').trim();
    if (!clean) { toast(azuT('gw.rules.err_enter_rule', '請輸入要加入的規則'), true); return; }
    const entry = isExp ? `${clean} export-ignore` : clean;
    if (lines.some(l => l.trim() === entry)) { toast(azuT('gw.rules.toast_rule_exists', '規則已存在於草稿中')); return; }
    if (typeof extraIdx === 'number' && extraIdx >= 0 && extraIdx <= lines.length) {
      lines.splice(extraIdx, 0, entry);
    } else if (lines.length === 1 && lines[0] === '') {
      lines[0] = entry;
    } else {
      while (lines.length && lines[lines.length - 1] === '') lines.pop();
      lines.push(entry);
    }
    applyDraftChange(lines.join('\n').replace(/\n*$/, '\n'), true);
    return;
  }
  if (action === 'addGroup') {
    const gname = String(newPat || '').trim();
    if (!gname) return;
    while (lines.length && lines[lines.length - 1] === '') lines.pop();
    if (lines.length) lines.push('');
    lines.push(`# === ${gname} ===`);
    applyDraftChange(lines.join('\n') + '\n', true);
    return;
  }
  if (action === 'renameGroup') {
    if (lineIdx < 0 || lineIdx >= lines.length) return;
    const gname = String(newPat || '').trim();
    if (!gname) return;
    lines[lineIdx] = `# === ${gname} ===`;
    applyDraftChange(lines.join('\n'), true);
    return;
  }
  if (action === 'move') {
    const fromIdx = lineIdx;
    const rawTo = Number(extraIdx);
    const toIdx = rawTo < 0 ? lines.length : rawTo;
    if (fromIdx < 0 || fromIdx >= lines.length || isNaN(toIdx) || fromIdx === toIdx) return;
    const moved = lines.splice(fromIdx, 1)[0];
    const adj = fromIdx < toIdx ? toIdx - 1 : toIdx;
    lines.splice(Math.max(0, Math.min(lines.length, adj)), 0, moved);
    applyDraftChange(lines.join('\n'), true);
    return;
  }
  if (action === 'moveGroup' && extraIdx && typeof extraIdx === 'object') {
    const fStart = Number(extraIdx.fromStart);
    const fEnd = Number(extraIdx.fromEnd);
    const toLine = Number(extraIdx.toLine);
    if (fStart < 0 || fEnd < fStart || fEnd >= lines.length || isNaN(toLine)) return;
    if (toLine >= fStart && toLine <= fEnd + 1) return;
    const count = fEnd - fStart + 1;
    const chunk = lines.splice(fStart, count);
    // Clean duplicate blank line left behind
    if (fStart < lines.length && lines[fStart] === '' && (fStart === 0 || lines[fStart - 1] === '')) {
      lines.splice(fStart, 1);
    }
    let ins = toLine > fEnd ? toLine - count : toLine;
    ins = Math.max(0, Math.min(lines.length, ins));
    const toInsert = [];
    if (ins > 0 && lines[ins - 1] !== '') toInsert.push('');
    toInsert.push(...chunk);
    if (ins < lines.length && lines[ins] !== '') toInsert.push('');
    lines.splice(ins, 0, ...toInsert);
    applyDraftChange(lines.join('\n').replace(/\n{3,}/g, '\n\n').replace(/^\n+/, '').replace(/\n*$/, '\n'), true);
    return;
  }
  if (lineIdx < 0 || lineIdx >= lines.length) return;
  if (action === 'delete') {
    lines.splice(lineIdx, 1);
  } else if (action === 'toggle') {
    const raw = lines[lineIdx];
    if (/^\s*#/.test(raw)) lines[lineIdx] = raw.replace(/^(\s*)#\s*/, '$1');
    else lines[lineIdx] = '# ' + raw;
  } else if (action === 'negate' && !isExp) {
    const raw = lines[lineIdx];
    const isCom = /^\s*#/.test(raw);
    const body = raw.replace(/^\s*#\s*/, '').trim();
    const toggled = body.startsWith('!') ? body.slice(1) : ('!' + body);
    lines[lineIdx] = isCom ? ('# ' + toggled) : toggled;
  } else if (action === 'edit') {
    const clean = String(newPat || '').trim();
    if (!clean) return;
    const isCom = /^\s*#/.test(lines[lineIdx]);
    const entry = isExp ? `${clean} export-ignore` : clean;
    lines[lineIdx] = isCom ? ('# ' + entry) : entry;
  }
  applyDraftChange(lines.join('\n'), true);
}

function mutateBundleRule(field, action, val) {
  let obj = {};
  try {
    obj = state.ruleDraftText.trim() ? JSON.parse(state.ruleDraftText) : {};
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) obj = {};
  } catch (_) {
    toast(azuT('gw.rules.err_invalid_json', 'JSON 格式有誤，請先切到純文字模式修正'), true);
    return;
  }
  if (field === 'prefix' || field === 'format') {
    const v = String(val || '').trim();
    if (v) obj[field] = v;
    else delete obj[field];
  } else {
    const arr = Array.isArray(obj[field]) ? obj[field].slice() : [];
    const clean = String(val || '').trim();
    if (action === 'add') {
      if (!clean) { toast(azuT('gw.rules.err_enter_path', '請輸入路徑或樣式'), true); return; }
      if (!arr.includes(clean)) arr.push(clean);
    } else if (action === 'delete') {
      const idx = arr.indexOf(clean);
      if (idx >= 0) arr.splice(idx, 1);
    }
    obj[field] = arr;
  }
  applyDraftChange(JSON.stringify(obj, null, 2) + '\n', true);
}

function renderRuleDiff() {
  const el = $('gwRtDiffView');
  if (!el) return;
  if (!isRuleDraftDirty()) {
    el.innerHTML = `<div style="padding:14px;color:var(--muted);font-family:system-ui,sans-serif;font-size:12px;" data-i18n="gw.rules.diff_no_changes">${esc(azuT('gw.rules.diff_no_changes', '目前草稿與磁碟檔案一致，尚無未儲存差異。'))}</div>`;
    return;
  }
  const dt = (state.ruleTreeData && state.ruleTreeData.diff_text) || '';
  if (!dt.trim()) {
    el.innerHTML = `<div style="padding:14px;color:var(--muted);font-family:system-ui,sans-serif;font-size:12px;" data-i18n="gw.rules.diff_calculating">${esc(azuT('gw.rules.diff_calculating', '正在計算差異中…'))}</div>`;
    return;
  }
  el.innerHTML = dt.split('\n').map(ln => {
    const cls = ln.startsWith('@@') ? 'hunk' : ((ln.startsWith('+') && !ln.startsWith('+++')) ? 'add' : ((ln.startsWith('-') && !ln.startsWith('---')) ? 'del' : ''));
    return `<div class="gw-rt-diff-line ${cls}">${esc(ln)}</div>`;
  }).join('');
}

function renderBundleBlocks(box, hits, hl) {
  box.innerHTML = '<div class="gw-rt-blocks-scroll" id="gwRtBndScroll"></div>';
  const sc = $('gwRtBndScroll') || box;
  box = sc;
  if (!state.ruleDraftText.trim()) {
    box.innerHTML = [
      `<div style="padding:18px;border:1px dashed var(--border);border-radius:10px;text-align:center;display:flex;flex-direction:column;align-items:center;gap:8px;">`,
      `  <div style="font-size:12.5px;font-weight:600;" data-i18n="gw.rules.bundle_not_created">${esc(azuT('gw.rules.bundle_not_created', '尚未建立 .release_bundle.json'))}</div>`,
      `  <div style="font-size:11.5px;color:var(--muted);" data-i18n="gw.rules.bundle_desc">${esc(azuT('gw.rules.bundle_desc', '可用於自訂 GitHub Release 發版 ZIP 要包含與排除的檔案清單。'))}</div>`,
      `  <button type="button" class="azu-btn small primary" id="bndInitTplBtn" data-i18n="gw.rules.bundle_apply_tpl">${esc(azuT('gw.rules.bundle_apply_tpl', '套用預設範本'))}</button>`,
      `</div>`,
    ].join('');
    if ($('bndInitTplBtn')) {
      $('bndInitTplBtn').onclick = () => {
        const tpl = { prefix: 'release-bundle', format: 'zip', include_paths: ['src/', 'README.md'], exclude_globs: ['*.log', '__pycache__/**', '.git/**'] };
        applyDraftChange(JSON.stringify(tpl, null, 2) + '\n', true);
      };
    }
    return;
  }
  let obj = {};
  let badJson = false;
  try {
    obj = JSON.parse(state.ruleDraftText);
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) { obj = {}; badJson = true; }
  } catch (_) { badJson = true; }
  if (badJson) {
    box.innerHTML = `<div style="padding:14px;color:var(--warn);font-size:12px;" data-i18n="gw.rules.bundle_invalid_json">${esc(azuT('gw.rules.bundle_invalid_json', '目前 .release_bundle.json 語法無效，請切換至「純文字」模式修正後再使用積木編輯。'))}</div>`;
    return;
  }
  const incs = Array.isArray(obj.include_paths) ? obj.include_paths : [];
  const excls = Array.isArray(obj.exclude_globs) ? obj.exclude_globs : [];
  const mkList = (arr, field, showHits) => arr.length
    ? arr.map(v => {
        const hc = showHits ? Number(hits[v] || 0) : null;
        return `<div class="gw-rt-block-item ${hl === v ? 'highlighted' : ''}">` +
          `<span class="gw-rt-block-pat" title="${esc(v)}">${esc(v)}</span>` +
          (hc !== null ? `<span class="gw-rt-badge ${hc > 0 ? 'managed' : 'manual'}">${esc(hc > 0 ? azuT('gw.rules.hits_count', { count: hc }, '命中 {count}') : azuT('gw.rules.hits_zero', '0 命中'))}</span>` : '') +
          `<button type="button" class="azu-btn small" style="padding:1px 5px;" data-bnd-del="${esc(field)}" data-bnd-val="${esc(v)}" data-i18n-aria="common.shared.remove" aria-label="${esc(azuT('common.shared.remove', '移除'))}"><span data-svg="x"></span></button>` +
        `</div>`;
      }).join('')
    : `<div style="font-size:11.5px;color:var(--muted);padding:4px 2px;" data-i18n="gw.rules.no_items">${esc(azuT('gw.rules.no_items', '尚未設定項目。'))}</div>`;

  box.innerHTML = [
    `<div class="azu-row" style="gap:8px;flex-wrap:wrap;">`,
    `  <label style="font-size:11.5px;color:var(--muted);display:flex;align-items:center;gap:5px;"><span data-i18n="gw.rules.bundle_prefix_lbl">${esc(azuT('gw.rules.bundle_prefix_lbl', '檔名前綴 (prefix)'))}</span><input id="bndPrefixIn" class="azu-input mono" style="width:150px;padding:3px 7px;font-size:12px;" value="${esc(obj.prefix || '')}" placeholder="my-app" /></label>`,
    `  <label style="font-size:11.5px;color:var(--muted);display:flex;align-items:center;gap:5px;"><span data-i18n="gw.rules.bundle_format_lbl">${esc(azuT('gw.rules.bundle_format_lbl', '格式 (format)'))}</span><input id="bndFormatIn" class="azu-input mono" style="width:90px;padding:3px 7px;font-size:12px;" value="${esc(obj.format || '')}" placeholder="zip" /></label>`,
    `</div>`,
    `<div>`,
    `  <div class="gw-rt-sec-title"><span data-i18n="gw.rules.bundle_include_lbl">${esc(azuT('gw.rules.bundle_include_lbl', '包含路徑 (include_paths)'))}</span><span style="font-weight:400;">${incs.length}</span></div>`,
    `  <div class="azu-row" style="gap:5px;margin-bottom:6px;"><input id="bndIncIn" class="azu-input mono" style="flex:1;padding:3px 8px;font-size:12px;" data-i18n-placeholder="gw.rules.bundle_include_ph" placeholder="${esc(azuT('gw.rules.bundle_include_ph', '例：src/、README.md'))}" /><button type="button" class="azu-btn small primary" id="bndIncAddBtn" data-i18n="common.shared.add">${esc(azuT('common.shared.add', '加入'))}</button></div>`,
    `  <div class="gw-rt-block-list">${mkList(incs, 'include_paths', false)}</div>`,
    `</div>`,
    `<div>`,
    `  <div class="gw-rt-sec-title"><span data-i18n="gw.rules.bundle_exclude_lbl">${esc(azuT('gw.rules.bundle_exclude_lbl', '排除規則 (exclude_globs)'))}</span><span style="font-weight:400;">${excls.length}</span></div>`,
    `  <div class="azu-row" style="gap:5px;margin-bottom:6px;"><input id="bndExclIn" class="azu-input mono" style="flex:1;padding:3px 8px;font-size:12px;" data-i18n-placeholder="gw.rules.bundle_exclude_ph" placeholder="${esc(azuT('gw.rules.bundle_exclude_ph', '例：*.log、tests/**'))}" /><button type="button" class="azu-btn small primary" id="bndExclAddBtn" data-i18n="common.shared.add">${esc(azuT('common.shared.add', '加入'))}</button></div>`,
    `  <div class="gw-rt-block-list">${mkList(excls, 'exclude_globs', true)}</div>`,
    `</div>`,
  ].join('');
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(box);
  if ($('bndPrefixIn')) $('bndPrefixIn').onchange = () => mutateBundleRule('prefix', 'set', $('bndPrefixIn').value);
  if ($('bndFormatIn')) $('bndFormatIn').onchange = () => mutateBundleRule('format', 'set', $('bndFormatIn').value);
  if ($('bndIncAddBtn')) $('bndIncAddBtn').onclick = () => mutateBundleRule('include_paths', 'add', $('bndIncIn').value);
  if ($('bndExclAddBtn')) $('bndExclAddBtn').onclick = () => mutateBundleRule('exclude_globs', 'add', $('bndExclIn').value);
  if ($('bndIncIn')) $('bndIncIn').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); mutateBundleRule('include_paths', 'add', $('bndIncIn').value); } });
  if ($('bndExclIn')) $('bndExclIn').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); mutateBundleRule('exclude_globs', 'add', $('bndExclIn').value); } });
  box.querySelectorAll('[data-bnd-del]').forEach(btn => {
    btn.onclick = async () => {
      const ok = await confirmDialog(azuT('gw.rules.confirm_remove_rule_msg', { rule: btn.dataset.bndVal || '' }, '確定要移除規則 {rule}'), { title: azuT('gw.rules.confirm_remove_rule_title', '移除規則積木'), confirmText: azuT('common.shared.remove', '移除'), cancelText: azuT('common.action.cancel', '取消'), danger: true, confirmKey: 'git_wb.rule_delete_block', allowDontAsk: true });
      if (ok) mutateBundleRule(btn.dataset.bndDel, 'delete', btn.dataset.bndVal);
    };
  });
}

function bindRuleBlockEvents(box) {
  box.querySelectorAll('[data-blk-quick]').forEach(b => { b.onclick = () => mutateLineRule('add', -1, b.dataset.blkQuick); });
  box.querySelectorAll('[data-blk-flt]').forEach(b => { b.onclick = () => { state.ruleBlockFilter = b.dataset.blkFlt; renderRuleBlocks(); }; });
  if ($('gwRtBlkAddBtn')) $('gwRtBlkAddBtn').onclick = () => mutateLineRule('add', -1, $('gwRtBlkInput').value);
  if ($('gwRtBlkInput')) $('gwRtBlkInput').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); mutateLineRule('add', -1, $('gwRtBlkInput').value); } });
  if ($('gwRtAddGroupBtn')) {
    $('gwRtAddGroupBtn').onclick = async () => {
      const nm = await promptDialog(azuT('gw.rules.prompt_new_group_msg', '請輸入新群組名稱（將寫入 # === 名稱 ===）：'), '', { title: azuT('gw.rules.prompt_new_group_title', '新增規則群組') });
      if (nm && nm.trim()) mutateLineRule('addGroup', -1, nm.trim());
    };
  }
  box.querySelectorAll('[data-grp-toggle]').forEach(hd => {
    hd.onclick = (e) => {
      if (e.target.closest('button') || e.target.closest('[data-grp-rename]')) return;
      const gid = hd.dataset.grpToggle;
      if (state.ruleCollapsedGroups.has(gid)) state.ruleCollapsedGroups.delete(gid);
      else state.ruleCollapsedGroups.add(gid);
      renderRuleBlocks();
    };
  });
  box.querySelectorAll('[data-grp-rename]').forEach(el => {
    el.ondblclick = async (e) => {
      e.stopPropagation();
      const cur = el.textContent || '';
      const nm = await promptDialog(azuT('gw.rules.prompt_rename_group_msg', '修改群組名稱：'), cur, { title: azuT('gw.rules.prompt_rename_group_title', '重新命名群組') });
      if (nm && nm.trim() && nm.trim() !== cur) mutateLineRule('renameGroup', Number(el.dataset.grpRename), nm.trim());
    };
  });
  box.querySelectorAll('[data-grp-add-at]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const pat = await promptDialog(azuT('gw.rules.prompt_add_to_group_msg', '輸入要加入此群組的規則：'), '', { title: azuT('gw.rules.prompt_add_to_group_title', '加入規則到群組') });
      if (pat && pat.trim()) mutateLineRule('add', -1, pat.trim(), Number(btn.dataset.grpAddAt));
    };
  });
  box.querySelectorAll('[data-blk-toggle]').forEach(chk => { chk.onchange = () => mutateLineRule('toggle', Number(chk.dataset.blkToggle)); });
  box.querySelectorAll('[data-blk-neg]').forEach(btn => { btn.onclick = () => mutateLineRule('negate', Number(btn.dataset.blkNeg)); });
  box.querySelectorAll('[data-blk-del]').forEach(btn => {
    btn.onclick = async () => {
      const ok = await confirmDialog(azuT('gw.rules.confirm_remove_rule_msg', { rule: btn.dataset.blkDelPat || '' }, '確定要移除規則 {rule}'), { title: azuT('gw.rules.confirm_remove_rule_title', '移除規則積木'), confirmText: azuT('common.shared.remove', '移除'), cancelText: azuT('common.action.cancel', '取消'), danger: true, confirmKey: 'git_wb.rule_delete_block', allowDontAsk: true });
      if (ok) mutateLineRule('delete', Number(btn.dataset.blkDel));
    };
  });
  box.querySelectorAll('[data-blk-edit]').forEach(sp => {
    sp.ondblclick = () => {
      const idx = Number(sp.dataset.blkEdit);
      const cur = sp.dataset.blkPat || '';
      const inp = document.createElement('input');
      inp.type = 'text';
      inp.className = 'gw-rt-inline-in';
      inp.value = cur;
      sp.replaceWith(inp);
      inp.focus();
      inp.select();
      let done = false;
      const commit = () => {
        if (done) return;
        done = true;
        const nv = inp.value.trim();
        if (nv && nv !== cur) mutateLineRule('edit', idx, nv);
        else renderRuleBlocks();
      };
      inp.onblur = commit;
      inp.onkeydown = (ev) => {
        if (ev.key === 'Enter') { ev.preventDefault(); commit(); }
        else if (ev.key === 'Escape') { done = true; renderRuleBlocks(); }
      };
    };
  });
  const clearHoverExpand = () => {
    if (state.ruleHoverExpandTimer) { clearTimeout(state.ruleHoverExpandTimer); state.ruleHoverExpandTimer = null; }
  };
  const clearDragCls = () => {
    clearHoverExpand();
    box.classList.remove('gw-rt-grp-dragging');
    box.querySelectorAll('.drag-over-top,.drag-over,.drag-over-grp,.drag-over-grp-bot,.dragging,.dragging-grp').forEach(x => x.classList.remove('drag-over-top', 'drag-over', 'drag-over-grp', 'drag-over-grp-bot', 'dragging', 'dragging-grp'));
    state.ruleDragType = '';
    state.ruleDragLine = -1;
    state.ruleDragGrpStart = -1;
    state.ruleDragGrpEnd = -1;
  };
  box.querySelectorAll('[data-blk-line]').forEach(row => {
    row.ondragstart = (e) => {
      e.stopPropagation();
      state.ruleDragType = 'rule';
      state.ruleDragLine = Number(row.dataset.blkLine);
      row.classList.add('dragging');
      if (e.dataTransfer) { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', 'rule:' + state.ruleDragLine); }
    };
    row.ondragend = clearDragCls;
    row.ondragover = (e) => { if (state.ruleDragType !== 'rule') return; e.preventDefault(); row.classList.add('drag-over-top'); };
    row.ondragleave = () => row.classList.remove('drag-over-top');
    row.ondrop = (e) => {
      if (state.ruleDragType !== 'rule') return;
      e.preventDefault();
      e.stopPropagation();
      const fromIdx = state.ruleDragLine;
      const toIdx = Number(row.dataset.blkLine);
      clearDragCls();
      if (fromIdx >= 0 && toIdx >= 0 && fromIdx !== toIdx) mutateLineRule('move', fromIdx, '', toIdx);
    };
  });
  box.querySelectorAll('[data-grp-drop-at]').forEach(gb => {
    gb.ondragover = (e) => { if (state.ruleDragType !== 'rule') return; e.preventDefault(); gb.classList.add('drag-over'); };
    gb.ondragleave = () => gb.classList.remove('drag-over');
    gb.ondrop = (e) => {
      if (state.ruleDragType !== 'rule') return;
      e.preventDefault();
      e.stopPropagation();
      const fromIdx = state.ruleDragLine;
      const toIdx = Number(gb.dataset.grpDropAt);
      clearDragCls();
      if (fromIdx >= 0 && !isNaN(toIdx)) mutateLineRule('move', fromIdx, '', toIdx);
    };
  });
  box.querySelectorAll('[data-grp-drag-start]').forEach(hd => {
    hd.ondragstart = (e) => {
      state.ruleDragType = 'group';
      state.ruleDragGrpStart = Number(hd.dataset.grpDragStart);
      state.ruleDragGrpEnd = Number(hd.dataset.grpDragEnd);
      const card = hd.closest('.gw-rt-group');
      if (card) card.classList.add('dragging-grp');
      if (e.dataTransfer) { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', 'grp:' + state.ruleDragGrpStart); }
      requestAnimationFrame(() => { if (state.ruleDragType === 'group') box.classList.add('gw-rt-grp-dragging'); });
    };
    hd.ondragend = clearDragCls;
  });
  box.querySelectorAll('[data-grp-hd-drop-at]').forEach(hd => {
    hd.ondragover = (e) => {
      if (state.ruleDragType !== 'rule') return;
      e.preventDefault();
      hd.classList.add('drag-over');
      const gid = hd.dataset.grpToggle;
      if (gid && state.ruleCollapsedGroups.has(gid) && !state.ruleHoverExpandTimer) {
        state.ruleHoverExpandTimer = setTimeout(() => {
          state.ruleHoverExpandTimer = null;
          if (state.ruleDragType === 'rule' && state.ruleCollapsedGroups.has(gid)) {
            state.ruleCollapsedGroups.delete(gid);
            const card = hd.closest('.gw-rt-group');
            if (card) card.classList.remove('collapsed');
          }
        }, 420);
      }
    };
    hd.ondragleave = () => { hd.classList.remove('drag-over'); clearHoverExpand(); };
    hd.ondrop = (e) => {
      if (state.ruleDragType !== 'rule') return;
      e.preventDefault();
      e.stopPropagation();
      const fromIdx = state.ruleDragLine;
      const toIdx = Number(hd.dataset.grpHdDropAt);
      clearDragCls();
      if (fromIdx >= 0 && !isNaN(toIdx)) mutateLineRule('move', fromIdx, '', toIdx);
    };
  });
  box.querySelectorAll('.gw-rt-group[data-grp-start]').forEach(card => {
    card.ondragover = (e) => {
      if (state.ruleDragType !== 'group') return;
      e.preventDefault();
      const rect = card.getBoundingClientRect();
      const after = e.clientY > (rect.top + rect.height / 2);
      card.classList.toggle('drag-over-grp', !after);
      card.classList.toggle('drag-over-grp-bot', after);
    };
    card.ondragleave = () => { card.classList.remove('drag-over-grp', 'drag-over-grp-bot'); };
    card.ondrop = (e) => {
      if (state.ruleDragType !== 'group') return;
      e.preventDefault();
      e.stopPropagation();
      const rect = card.getBoundingClientRect();
      const after = e.clientY > (rect.top + rect.height / 2);
      const fStart = state.ruleDragGrpStart;
      const fEnd = state.ruleDragGrpEnd;
      const toLine = after ? (Number(card.dataset.grpEnd) + 1) : Number(card.dataset.grpStart);
      clearDragCls();
      if (fStart >= 0 && fEnd >= fStart && !isNaN(toLine)) {
        mutateLineRule('moveGroup', fStart, '', { fromStart: fStart, fromEnd: fEnd, toLine });
      }
    };
  });
}

function renderRuleBlocks() {
  const box = $('gwRtBlocksView');
  if (!box) return;
  const hits = (state.ruleTreeData && state.ruleTreeData.rule_hits) || {};
  const hl = state.ruleHighlightPat || '';
  if (state.ruleTreeMode === 'bundle') {
    renderBundleBlocks(box, hits, hl);
    return;
  }
  const isExp = state.ruleTreeMode === 'gitattributes';
  const groups = parseRuleGroups(state.ruleDraftText, isExp);
  const bFlt = state.ruleBlockFilter || 'all';
  const mkRow = (it) => {
    const hc = Number(hits[it.pat] || 0);
    const isNeg = !isExp && it.pat.startsWith('!');
    return `<div class="gw-rt-block-item ${it.disabled ? 'is-disabled' : ''} ${hl === it.pat ? 'highlighted' : ''}" draggable="true" data-blk-line="${it.lineIdx}">` +
      `<span class="gw-rt-drag" data-i18n-title="gw.rules.drag_rule_title" title="${esc(azuT('gw.rules.drag_rule_title', '拖曳調整順序或跨群組移動'))}">::</span>` +
      `<input type="checkbox" ${it.disabled ? '' : 'checked'} data-blk-toggle="${it.lineIdx}" data-i18n-title="gw.rules.toggle_rule_title" title="${esc(azuT('gw.rules.toggle_rule_title', '啟用或註解此規則'))}" />` +
      (isNeg ? `<span class="gw-rt-badge neg" data-i18n="gw.rules.neg_badge">${esc(azuT('gw.rules.neg_badge', '例外保留 (!)'))}</span>` : '') +
      `<span class="gw-rt-block-pat" data-blk-edit="${it.lineIdx}" data-blk-pat="${esc(it.pat)}" data-i18n-title="gw.rules.dblclick_edit_title" title="${esc(azuT('gw.rules.dblclick_edit_title', '雙擊編輯規則'))}">${esc(it.pat)}</span>` +
      `<span class="gw-rt-badge ${hc > 0 ? 'managed' : 'manual'}">${esc(hc > 0 ? azuT('gw.rules.hits_count', { count: hc }, '命中 {count}') : azuT('gw.rules.hits_zero', '0 命中'))}</span>` +
      (!isExp ? `<button type="button" class="azu-btn small" style="padding:1px 5px;font-family:var(--font-mono);font-weight:700;" data-blk-neg="${it.lineIdx}" data-i18n-title="gw.rules.toggle_neg_title" title="${esc(azuT('gw.rules.toggle_neg_title', '切換例外保留 (!)'))}">!</button>` : '') +
      `<button type="button" class="azu-btn small" style="padding:1px 5px;" data-blk-del="${it.lineIdx}" data-blk-del-pat="${esc(it.pat)}" data-i18n-aria="common.shared.remove" aria-label="${esc(azuT('common.shared.remove', '移除'))}"><span data-svg="x"></span></button>` +
    `</div>`;
  };
  const groupsHtml = groups.map(g => {
    const filteredItems = g.items.filter(it => {
      const hc = Number(hits[it.pat] || 0);
      return bFlt === 'hit' ? hc > 0 : (bFlt === 'zero' ? hc === 0 : true);
    });
    const gHits = g.items.reduce((acc, it) => acc + Number(hits[it.pat] || 0), 0);
    const collapsed = state.ruleCollapsedGroups.has(g.id);
    const insertAt = g.items.length ? (g.items[g.items.length - 1].lineIdx + 1) : (g.headerLineIdx >= 0 ? g.headerLineIdx + 1 : -1);
    const canDragGrp = g.headerLineIdx >= 0;
    return `<div class="gw-rt-group ${collapsed ? 'collapsed' : ''}" data-grp-id="${esc(g.id)}" data-grp-start="${g.startLine}" data-grp-end="${g.endLine}">` +
      `<div class="gw-rt-group-hd" data-grp-toggle="${esc(g.id)}" data-grp-hd-drop-at="${insertAt}" ${canDragGrp ? `draggable="true" data-grp-drag-start="${g.startLine}" data-grp-drag-end="${g.endLine}"` : ''}>` +
        `<div class="azu-row" style="gap:6px;align-items:center;min-width:0;">` +
          (canDragGrp ? `<span class="gw-rt-drag" data-i18n-title="gw.rules.drag_group_title" title="${esc(azuT('gw.rules.drag_group_title', '拖曳調整整個群組順序'))}">::</span>` : '') +
          `<span style="font-size:10px;opacity:.75;">${collapsed ? '▸' : '▾'}</span>` +
          `<strong style="font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" ${(!g.managed && g.headerLineIdx >= 0) ? `data-grp-rename="${g.headerLineIdx}" data-i18n-title="gw.rules.dblclick_rename_group_title" title="${esc(azuT('gw.rules.dblclick_rename_group_title', '雙擊重新命名群組'))}"` : ''}>${esc(g.title)}</strong>` +
          `<span class="gw-rt-badge manual">${g.items.length}</span>` +
          (gHits > 0 ? `<span class="gw-rt-badge managed">${esc(azuT('gw.rules.hits_count', { count: gHits }, '命中 {count}'))}</span>` : '') +
        `</div>` +
        `<div class="azu-row" style="gap:4px;">` +
          (!g.managed ? `<button type="button" class="azu-btn small" style="padding:1px 6px;font-size:10.5px;" data-grp-add-at="${insertAt}" data-i18n-title="gw.rules.add_to_group_title" title="${esc(azuT('gw.rules.add_to_group_title', '加入規則到此群組'))}">+</button>` : '') +
        `</div>` +
      `</div>` +
      `<div class="gw-rt-group-body" data-grp-drop-at="${insertAt}">` +
        (filteredItems.length ? filteredItems.map(mkRow).join('') : `<div style="font-size:11px;color:var(--muted);padding:3px 2px;" data-i18n="gw.rules.group_no_matching">${esc(azuT('gw.rules.group_no_matching', '此群組目前無符合篩選的規則。'))}</div>`) +
      `</div>` +
    `</div>`;
  }).join('');
  box.innerHTML = [
    `<div class="gw-rt-blocks-top">`,
    `  <div class="azu-row" style="gap:5px;flex-wrap:wrap;align-items:center;justify-content:space-between;">`,
    `    <div class="azu-row" style="gap:4px;flex-wrap:wrap;align-items:center;">`,
    `      <span style="font-size:11px;color:var(--muted);" data-i18n="gw.rules.quick_presets">${esc(azuT('gw.rules.quick_presets', '格式快選：'))}</span>`,
    `      <button type="button" class="azu-btn small" data-blk-quick="*.bat">*.bat</button>`,
    `      <button type="button" class="azu-btn small" data-blk-quick="*.zip">*.zip</button>`,
    `      <button type="button" class="azu-btn small" data-blk-quick="*.py[cod]">*.py[cod]</button>`,
    `      <button type="button" class="azu-btn small" data-blk-quick="*_ori.*">*_ori.*</button>`,
    `      <button type="button" class="azu-btn small" data-blk-quick="*.log">*.log</button>`,
    `    </div>`,
    `    <div class="azu-row" style="gap:3px;">`,
    `      <button type="button" class="gw-rt-flt-btn ${bFlt === 'all' ? 'active' : ''}" data-blk-flt="all" data-i18n="common.shared.all">${esc(azuT('common.shared.all', '全部'))}</button>`,
    `      <button type="button" class="gw-rt-flt-btn ${bFlt === 'hit' ? 'active' : ''}" data-blk-flt="hit" data-i18n="gw.rules.filter_hit">${esc(azuT('gw.rules.filter_hit', '有命中'))}</button>`,
    `      <button type="button" class="gw-rt-flt-btn ${bFlt === 'zero' ? 'active' : ''}" data-blk-flt="zero" data-i18n="gw.rules.hits_zero">${esc(azuT('gw.rules.hits_zero', '0 命中'))}</button>`,
    `    </div>`,
    `  </div>`,
    `  <div class="azu-row" style="gap:5px;">`,
    `    <input id="gwRtBlkInput" class="azu-input mono" style="flex:1;padding:4px 8px;font-size:12px;" data-i18n-placeholder="${isExp ? 'gw.rules.input_export_ph' : 'gw.rules.input_ignore_ph'}" placeholder="${esc(isExp ? azuT('gw.rules.input_export_ph', '輸入路徑或檔名（自動附加 export-ignore）') : azuT('gw.rules.input_ignore_ph', '*.tmp / dir/*.ext（雙擊積木可修改、拖曳可排序）'))}" />`,
    `    <button type="button" class="azu-btn small primary" id="gwRtBlkAddBtn" data-i18n="gw.rules.add_block_btn">${esc(azuT('gw.rules.add_block_btn', '加入積木'))}</button>`,
    `    <button type="button" class="azu-btn small" id="gwRtAddGroupBtn" data-i18n="gw.rules.add_group_btn">${esc(azuT('gw.rules.add_group_btn', '+ 新增群組'))}</button>`,
    `  </div>`,
    `</div>`,
    `<div class="gw-rt-blocks-scroll">${groupsHtml}</div>`,
  ].join('');
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(box);
  bindRuleBlockEvents(box);
}

function filterRuleNodes(nodes, flt, q) {
  const out = [];
  for (const n of (nodes || [])) {
    const nameLow = String(n.path || n.name || '').toLowerCase();
    const selfSearchOk = !q || nameLow.includes(q);
    const isWarn = Boolean(n.ignored && n.tracked);
    const selfFltOk = flt === 'all' || (flt === 'kept' && !n.ignored) || (flt === 'ignored' && n.ignored) || (flt === 'warn' && isWarn);
    if (n.dir) {
      const kids = filterRuleNodes(n.children || [], flt, q);
      if (kids.length || (selfSearchOk && selfFltOk && flt !== 'warn')) {
        out.push(Object.assign({}, n, { _filteredChildren: kids }));
      }
    } else if (selfSearchOk && selfFltOk) {
      out.push(n);
    }
  }
  return out;
}

function renderRuleTree() {
  const listEl = $('gwRtTreeList');
  const data = state.ruleTreeData;
  if (!listEl) return;
  if (!data || !data.ok) {
    listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);font-size:12px;" data-i18n="gw.rules.no_tree_data">${esc(azuT('gw.rules.no_tree_data', '尚無檔案樹資料。'))}</div>`;
    return;
  }
  const modeLabel = data.file_name || '.gitignore';
  const kept = Number(data.kept_count || 0);
  const ign = Number(data.ignored_count || 0);
  const total = kept + ign;
  const pct = total ? Math.round((kept / total) * 100) : 100;
  const keptSize = fmtRtSize(Number(data.kept_bytes || 0)) || '0 B';
  $('gwRtStatsText').textContent = azuT('gw.rules.stats_line', { mode: modeLabel, kept, total, pct, keptSize, ignored: ign, trunc: data.truncated ? azuT('gw.rules.stats_truncated', '（已截斷顯示前 3000 項）') : '' }, '{mode} · 保留 {kept} / {total} ({pct}%, {keptSize}) · 忽略 {ignored}{trunc}');
  $('gwRtBarFill').style.width = pct + '%';
  const warnCnt = Number(data.tracked_ignored_count || 0);
  if ($('gwRtTrackedWarn')) {
    $('gwRtTrackedWarn').textContent = azuT('gw.rules.tracked_warn', { count: warnCnt }, '{count} 個已追蹤檔案命中忽略規則');
    $('gwRtTrackedWarn').style.display = warnCnt > 0 ? '' : 'none';
  }
  const lgCnt = Number(data.large_kept_count || 0);
  if ($('gwRtLargeWarn')) {
    $('gwRtLargeWarn').textContent = azuT('gw.rules.large_warn', { count: lgCnt }, '{count} 個保留大檔 (>5MB)');
    $('gwRtLargeWarn').style.display = lgCnt > 0 ? '' : 'none';
  }
  if ($('gwRtParseErr')) {
    $('gwRtParseErr').textContent = data.parse_error || '';
    $('gwRtParseErr').style.display = data.parse_error ? '' : 'none';
  }

  const flt = state.ruleTreeFilter || 'all';
  const q = String(state.ruleTreeSearch || '').trim().toLowerCase();
  const filtered = filterRuleNodes(data.tree || [], flt, q);
  if (!filtered.length) {
    listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);font-size:12px;" data-i18n="gw.rules.no_matching_files">${esc(azuT('gw.rules.no_matching_files', '沒有符合篩選條件的檔案。'))}</div>`;
    return;
  }
  const rows = [];
  const walk = (nodes, depth) => {
    for (const n of nodes) {
      const pad = 10 + depth * 15;
      const isCollapsed = n.dir && state.ruleTreeCollapsed.has(n.path);
      const chev = n.dir ? (isCollapsed ? '▸' : '▾') : '';
      const badgeCls = (n.ignored && n.tracked) ? 'warn' : (n.kind === 'managed' ? 'managed' : 'manual');
      const badgeText = (n.ignored && n.tracked)
        ? [azuT('common.shared.tracked', '已追蹤'), n.rule ? ' · ' + n.rule : ''].join('')
        : (n.ignored ? [(n.kind === 'managed' ? azuT('gw.rules.badge_managed', '託管') : azuT('gw.rules.badge_manual', '手動')), n.rule ? ' · ' + n.rule : ''].join('') : '');
      const isLarge = !n.dir && !n.ignored && Number(n.size || 0) >= 5 * 1024 * 1024;
      const actBtn = (state.ruleTreeMode === 'gitignore' && n.ignored && n.tracked)
        ? `<button type="button" class="azu-btn small" style="padding:1px 6px;font-size:10.5px;" data-rt-untrack="${esc(n.path)}" data-rt-dir="${n.dir ? '1' : '0'}" data-i18n="common.shared.untrack">${esc(azuT('common.shared.untrack', '取消追蹤'))}</button>`
        : (!n.ignored
          ? `<button type="button" class="azu-btn small" style="padding:1px 6px;font-size:10.5px;" data-rt-add-draft="${esc(n.path)}" data-rt-dir="${n.dir ? '1' : '0'}" data-i18n="gw.rules.add_draft_btn">${esc(azuT('gw.rules.add_draft_btn', '加入草稿'))}</button>`
          : '');
      rows.push(
        `<div class="gw-rt-row ${n.ignored ? 'is-muted' : ''} ${state.ruleSelectedPath === n.path ? 'selected' : ''}" style="padding-left:${pad}px;" data-rt-path="${esc(n.path)}" data-rt-dir="${n.dir ? '1' : '0'}" data-rt-rule="${esc(n.rule || '')}">` +
          `<span class="gw-rt-chev">${chev}</span>` +
          `<span data-svg="${n.dir ? 'folder' : 'doc'}" style="flex-shrink:0;opacity:.8;"></span>` +
          `<span class="gw-rt-name" title="${esc(n.path)}">${esc(n.name)}</span>` +
          (n.size && !n.dir ? `<span class="gw-rt-size ${isLarge ? 'is-large' : ''}">${esc(fmtRtSize(n.size))}</span>` : '') +
          (badgeText ? `<span class="gw-rt-badge ${badgeCls}">${esc(badgeText)}</span>` : '') +
          (actBtn ? `<span class="gw-rt-acts">${actBtn}</span>` : '') +
        `</div>`
      );
      if (n.dir && !isCollapsed) walk(n._filteredChildren || n.children || [], depth + 1);
    }
  };
  walk(filtered, 0);
  listEl.innerHTML = rows.join('');
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(listEl);

  listEl.querySelectorAll('[data-rt-path]').forEach(el => {
    el.onclick = async (e) => {
      if (e.target.closest('button')) return;
      const rp = el.dataset.rtPath;
      const isDir = el.dataset.rtDir === '1';
      const hitRule = el.dataset.rtRule || '';
      state.ruleSelectedPath = rp;
      if (hitRule) {
        state.ruleHighlightPat = hitRule;
        if (state.ruleTreeEdMode === 'blocks') renderRuleBlocks();
      }
      if (isDir) {
        if (state.ruleTreeCollapsed.has(rp)) state.ruleTreeCollapsed.delete(rp);
        else state.ruleTreeCollapsed.add(rp);
        renderRuleTree();
        return;
      }
      renderRuleTree();
      if (state.ruleTreeMode === 'gitignore' && $('gwRtCheckBar')) {
        $('gwRtCheckBar').textContent = azuT('gw.rules.checking_ignore', '檢查 git check-ignore 中…');
        try {
          const cr = await api('/api/git-wb/check-ignore', { target_dir: $('targetDir').value.trim(), path: rp });
          $('gwRtCheckBar').textContent = cr.ignored
            ? azuT('gw.rules.check_ignore_hit', { pattern: cr.pattern || '', source: cr.source || '.gitignore', line: cr.line ? ':' + cr.line : '' }, 'git check-ignore 命中：{pattern}（{source}{line}）')
            : azuT('gw.rules.check_ignore_miss', { path: rp }, 'git check-ignore：{path} 未被忽略');
        } catch (_) {}
      } else if ($('gwRtCheckBar')) {
        $('gwRtCheckBar').textContent = hitRule ? azuT('gw.rules.current_hit_rule', { rule: hitRule }, '目前命中規則：{rule}') : azuT('gw.rules.currently_kept', { path: rp }, '{path}（目前為保留狀態）');
      }
    };
  });
  listEl.querySelectorAll('[data-rt-add-draft]').forEach(btn => {
    btn.onclick = (e) => {
      e.stopPropagation();
      const rp = btn.dataset.rtAddDraft;
      const isDir = btn.dataset.rtDir === '1';
      const pat = isDir ? (rp.replace(/\/+$/, '') + '/') : rp;
      if (state.ruleTreeMode === 'bundle') mutateBundleRule('exclude_globs', 'add', isDir ? (pat + '**') : pat);
      else mutateLineRule('add', -1, pat);
    };
  });
  listEl.querySelectorAll('[data-rt-untrack]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const rp = btn.dataset.rtUntrack;
      const isDir = btn.dataset.rtDir === '1';
      const ok = await confirmDialog(azuT('gw.rules.confirm_untrack_msg', { path: rp }, '確定要取消追蹤（git rm --cached）{path}？本機檔案將完整保留。'), { title: azuT('gw.rules.confirm_untrack_title', '確認取消追蹤'), confirmText: azuT('common.shared.untrack', '取消追蹤'), cancelText: azuT('common.action.cancel', '取消'), danger: true, confirmKey: 'git_wb.untrack_file', allowDontAsk: true });
      if (!ok) return;
      try {
        await api('/api/git-wb/ignore-untrack', { target_dir: $('targetDir').value.trim(), path: rp, is_dir: isDir, untrack: true });
        toast(azuT('gw.rules.toast_untracked', '已取消 Git 追蹤（保留本機檔案）'));
        await inspectRepo();
        await loadRuleTree(false);
      } catch (err) { toast(err.message || azuT('gw.rules.err_untrack_failed', '取消追蹤失敗'), true); }
    };
  });
}

async function loadRuleTree(useDraft) {
  const listEl = $('gwRtTreeList');
  if (!useDraft && listEl) listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);font-size:12px;" data-i18n="gw.rules.scanning_tree">${esc(azuT('gw.rules.scanning_tree', '掃描專案規則檔案樹中…'))}</div>`;
  try {
    const payload = { target_dir: $('targetDir').value.trim(), mode: state.ruleTreeMode };
    if (useDraft) payload.draft_text = state.ruleDraftText;
    const res = await api('/api/git-wb/rule-tree', payload);
    state.ruleTreeData = res;
    state.ruleTreeDirty = false;
    state.ruleSavedText = String(res.saved_text || '');
    if (!useDraft) {
      state.ruleDraftText = state.ruleSavedText;
      state.ruleHighlightPat = '';
      resetRuleHistory();
      if ($('gwRtRawView')) $('gwRtRawView').value = state.ruleDraftText;
    }
    renderRuleTree();
    updateRuleDirtyUi();
    if (state.ruleTreeEdMode === 'blocks') renderRuleBlocks();
    if (state.ruleTreeEdMode === 'diff') renderRuleDiff();
  } catch (err) {
    if (listEl) listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--err);font-size:12px;">${esc(err.message || azuT('gw.rules.err_load_tree', '載入規則檔案樹失敗'))}</div>`;
  }
}

if ($('gwRtTabs')) {
  $('gwRtTabs').querySelectorAll('[data-rt-mode]').forEach(btn => {
    btn.onclick = async () => {
      const nextMode = btn.dataset.rtMode;
      if (nextMode === state.ruleTreeMode) return;
      if (isRuleDraftDirty()) {
        const ok = await confirmDialog(azuT('gw.rules.confirm_switch_msg', '目前規則草稿尚未儲存，切換檔案將捨棄未儲存變更，確定切換？'), { title: azuT('gw.rules.confirm_switch_title', '尚有未儲存變更'), confirmText: azuT('gw.rules.confirm_discard_switch', '捨棄並切換'), cancelText: azuT('common.action.cancel', '取消'), danger: true, confirmKey: 'git_wb.rule_discard_draft', allowDontAsk: true });
        if (!ok) return;
      }
      state.ruleTreeMode = nextMode;
      $('gwRtTabs').querySelectorAll('[data-rt-mode]').forEach(b => b.classList.toggle('active', b === btn));
      loadRuleTree(false);
    };
  });
}
document.querySelectorAll('[data-gw-rt-ed]').forEach(btn => {
  btn.onclick = () => setRuleEdMode(btn.dataset.gwRtEd);
});
if ($('gwRtRawView')) {
  $('gwRtRawView').addEventListener('input', () => {
    if (state.ruleRawSnapBase === null) state.ruleRawSnapBase = state.ruleDraftText;
    state.ruleDraftText = $('gwRtRawView').value;
    if (state.ruleRawSnapTimer) clearTimeout(state.ruleRawSnapTimer);
    state.ruleRawSnapTimer = setTimeout(() => {
      if (state.ruleRawSnapBase !== null && state.ruleRawSnapBase !== state.ruleDraftText) {
        pushRuleHistory(state.ruleRawSnapBase);
      }
      state.ruleRawSnapBase = null;
      state.ruleRawSnapTimer = null;
      updateRuleDirtyUi();
    }, 500);
    scheduleDraftPreview();
  });
}
if ($('gwRtUndoBtn')) $('gwRtUndoBtn').onclick = () => ruleUndo();
if ($('gwRtRedoBtn')) $('gwRtRedoBtn').onclick = () => ruleRedo();
if ($('gwRtRevertBtn')) {
  $('gwRtRevertBtn').onclick = async () => {
    const ok = await confirmDialog(azuT('gw.rules.confirm_revert_msg', '確定要捨棄目前的未儲存草稿並還原為磁碟內容嗎？'), { title: azuT('gw.rules.confirm_revert_title', '還原規則草稿'), confirmText: azuT('common.shared.restore', '還原'), cancelText: azuT('common.action.cancel', '取消'), danger: true, confirmKey: 'git_wb.rule_discard_draft', allowDontAsk: true });
    if (!ok) return;
    state.ruleDraftText = state.ruleSavedText;
    if ($('gwRtRawView')) $('gwRtRawView').value = state.ruleSavedText;
    loadRuleTree(false);
    toast(azuT('gw.rules.toast_reverted', '已還原為磁碟內容'));
  };
}
document.addEventListener('keydown', (e) => {
  if (state.activeTab !== 'rules' || !(e.ctrlKey || e.metaKey)) return;
  const k = e.key.toLowerCase();
  if (k === 's' && isRuleDraftDirty()) {
    e.preventDefault();
    if ($('gwRtSaveBtn') && !$('gwRtSaveBtn').disabled) $('gwRtSaveBtn').click();
    return;
  }
  const ae = document.activeElement;
  const inEditable = ae && (ae.tagName === 'INPUT' || ae.tagName === 'TEXTAREA' || ae.isContentEditable);
  if (inEditable) return;
  if (k === 'z' && !e.shiftKey) {
    if (canRuleUndo()) { e.preventDefault(); ruleUndo(); }
  } else if (k === 'y' || (k === 'z' && e.shiftKey)) {
    if (state.ruleRedoStack.length) { e.preventDefault(); ruleRedo(); }
  }
});
if ($('gwRtSaveBtn')) {
  $('gwRtSaveBtn').onclick = () => withBtnBusy($('gwRtSaveBtn'), '', async () => {
    try {
      await api('/api/git-wb/rule-save', { target_dir: $('targetDir').value.trim(), mode: state.ruleTreeMode, content: state.ruleDraftText });
      toast(azuT('gw.rules.toast_saved', '已儲存規則檔案'));
      await inspectRepo();
      await loadRuleTree(false);
    } catch (err) { toast(err.message || azuT('gw.rules.err_save_failed', '儲存規則檔案失敗'), true); }
  });
}
if ($('gwRtRefreshBtn')) $('gwRtRefreshBtn').onclick = () => loadRuleTree(isRuleDraftDirty());
document.querySelectorAll('[data-gw-rt-flt]').forEach(btn => {
  btn.onclick = () => {
    state.ruleTreeFilter = btn.dataset.gwRtFlt;
    document.querySelectorAll('[data-gw-rt-flt]').forEach(b => b.classList.toggle('active', b === btn));
    renderRuleTree();
  };
});
if ($('gwRtSearch')) {
  $('gwRtSearch').addEventListener('input', () => {
    state.ruleTreeSearch = $('gwRtSearch').value;
    renderRuleTree();
  });
}
if ($('gwRtExpandBtn')) {
  $('gwRtExpandBtn').onclick = () => { state.ruleTreeCollapsed.clear(); renderRuleTree(); };
}
if ($('gwRtCollapseBtn')) {
  $('gwRtCollapseBtn').onclick = () => {
    const collectDirs = (nodes) => {
      for (const n of (nodes || [])) {
        if (n.dir) { state.ruleTreeCollapsed.add(n.path); collectDirs(n.children || []); }
      }
    };
    collectDirs(state.ruleTreeData ? state.ruleTreeData.tree : []);
    renderRuleTree();
  };
}

async function refreshAfterTermCmd(cmd) {
  const syncPill = $('termSyncPill');
  if (syncPill) syncPill.style.display = '';
  try {
    if (typeof window.gwClearGhCaches === 'function') window.gwClearGhCaches(); else { if (state.ghDetailCache) state.ghDetailCache.clear(); if (state.ghJobLogCache) state.ghJobLogCache.clear(); }
    state.ruleTreeDirty = true;
    await inspectRepo();
    const tasks = [];
    if (/\b(tag|fetch|push|pull|remote)\b/i.test(cmd) && (state.activeTab === 'tags' || state.tagRemoteLoaded)) {
      tasks.push(loadTagRemoteStatus());
    }
    if (/^gh\b/i.test(cmd) || (/\b(push|pull|fetch)\b/i.test(cmd) && state.ghLoaded)) {
      tasks.push(loadGithubOverview());
    }
    if (state.activeTab === 'rules') {
      tasks.push(loadRuleTree());
    }
    if (tasks.length) await Promise.allSettled(tasks);
  } finally {
    if (syncPill) syncPill.style.display = 'none';
  }
}

if ($('syncTagsBtn')) $('syncTagsBtn').onclick = () => withBtnBusy($('syncTagsBtn'), '', () => syncRemoteTags());

window.azuInitRepoTool({ defaultRootUrl: '/api/git-wb/default-root', repoSel: 'repoSel', targetInput: 'targetDir', onScan: inspectRepo });

if ($('termCheatBtn')) $('termCheatBtn').onclick = openCheatSheet;
if ($('gwCheatCloseBtn')) $('gwCheatCloseBtn').onclick = closeCheatSheet;
if ($('gwCheatBackdrop')) {
  $('gwCheatBackdrop').addEventListener('click', (e) => {
    if (e.target === $('gwCheatBackdrop')) closeCheatSheet();
  });
}
if ($('gwCheatSearch')) {
  $('gwCheatSearch').addEventListener('input', renderCheatSheet);
}
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && $('gwCheatBackdrop') && $('gwCheatBackdrop').classList.contains('open')) {
    closeCheatSheet();
  }
});
