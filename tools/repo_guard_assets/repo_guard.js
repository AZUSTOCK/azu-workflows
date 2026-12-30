'use strict';

const STORAGE_KEY = 'azu_repo_guard_prefs_v1';
let DEFAULT_PATTERNS = ['*_ori.*'];
let DEFAULT_MAX_FILE_MB = 10;
let PRESET_PATTERNS = ['*_ori.*', '*_raw.*', '*_orig.*', '*_full.*', '*.psd', '*.clip', '*.ai', '*.xcf', '*.tif', 'draft_*.*'];

const state = {
  targetDir: '',
  lastReport: null,
  patterns: [...DEFAULT_PATTERNS],
  editingIdx: -1,
  filteredPaths: [],
  sort: { key: '', dir: 'asc' },
};

const $ = id => document.getElementById(id);

function tr(msg) {
  return window.azuTranslateText ? window.azuTranslateText(msg) : msg;
}

function esc(s) { return window.azuEsc(s); }
function fmtSize(b) { return window.azuFmtSize(b); }
function toast(msg, isErr = false) { if (window.azuToast) window.azuToast(msg, Boolean(isErr)); }

function splitPatterns(raw) {
  return String(raw || '')
    .split(/[\r\n,;]+/)
    .map(s => s.replace(/\\/g, '/').trim())
    .filter(Boolean);
}

function dedupePatterns(list) {
  const seen = new Set();
  const out = [];
  for (const item of list) {
    const clean = String(item || '').replace(/\\/g, '/').trim();
    if (!clean) continue;
    const key = clean.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(clean);
  }
  return out;
}

function savePrefs() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      mode: $('scanMode').value,
      maxFileMb: $('maxFileMb').value,
      checkSecrets: $('chkSecrets').checked,
      forbidOri: $('chkForbidOri').checked,
      customForbidEnabled: $('chkCustomForbid').checked,
      ignore: $('ignoreInput').value,
      patterns: state.patterns,
    }));
  } catch {}
}

function loadPrefs() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const p = JSON.parse(raw);
    if (p && typeof p === 'object') {
      if (['auto', 'git', 'fs'].includes(p.mode)) $('scanMode').value = p.mode;
      if (typeof p.maxFileMb === 'string' || typeof p.maxFileMb === 'number') $('maxFileMb').value = String(p.maxFileMb);
      if (typeof p.checkSecrets === 'boolean') $('chkSecrets').checked = p.checkSecrets;
      if (typeof p.forbidOri === 'boolean') $('chkForbidOri').checked = p.forbidOri;
      if (typeof p.customForbidEnabled === 'boolean') $('chkCustomForbid').checked = p.customForbidEnabled;
      if (typeof p.ignore === 'string') { $('ignoreInput').value = p.ignore; if (window._rgIgnoreWidget) window._rgIgnoreWidget.syncFromInput(); }
      if (Array.isArray(p.patterns)) state.patterns = dedupePatterns(p.patterns);
    }
  } catch {}
}

function getActivePatterns() {
  return $('chkCustomForbid').checked ? state.patterns : [];
}

function getMaxFileMb() {
  const raw = ($('maxFileMb').value || '').trim();
  if (raw === '') return 0;
  const n = Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : 0;
}

function buildCliCommand() {
  const target = ($('targetDir').value || '.').trim() || '.';
  const parts = ['python -m tools.repo_guard', /\s/.test(target) ? `"${target}"` : target];
  const mode = $('scanMode').value;
  if (mode !== 'auto') parts.push(`--mode ${mode}`);
  const mb = getMaxFileMb();
  if (mb !== DEFAULT_MAX_FILE_MB) parts.push(`--max-file-mb ${mb}`);
  if (!$('chkSecrets').checked) parts.push('--no-secrets');
  if ($('chkForbidOri').checked) parts.push('--forbid-ori');
  for (const pat of getActivePatterns()) {
    parts.push(`--forbid-pattern "${pat.replace(/"/g, '\\"')}"`);
  }
  for (const ig of splitPatterns($('ignoreInput').value)) {
    parts.push(`--ignore "${ig.replace(/"/g, '\\"')}"`);
  }
  return parts.join(' ');
}

function updateCliPreview() {
  const customOn = $('chkCustomForbid').checked;
  $('forbidPanel').classList.toggle('dimmed', !customOn);
  $('cliPreview').textContent = 'CLI: ' + buildCliCommand();
  const sEl = $('scanOptsSummary');
  if (sEl) {
    const mb = getMaxFileMb();
    const parts = [$('scanMode').value, mb > 0 ? `${mb} MiB` : tr(azuT('guard.no_size_limit', '不限大小'))];
    if ($('chkSecrets').checked) parts.push('secrets');
    if ($('chkForbidOri').checked) parts.push('*_ori.*');
    const igCnt = splitPatterns($('ignoreInput').value).length;
    if (igCnt) parts.push(`ignore:${igCnt}`);
    sEl.textContent = parts.join(' · ');
  }
  const fEl = $('forbidSummary');
  if (fEl) {
    fEl.textContent = customOn ? tr(azuT('guard.rule_s', { p1: state.patterns.length }, '{p1} 條規則')) : tr(azuT('guard.paused', '已暫停'));
  }
}

function renderPresets() {
  const row = $('presetRow');
  const activeSet = new Set(state.patterns.map(p => p.toLowerCase()));
  row.innerHTML = `<span class="hint">${esc(tr(azuT('guard.presets', '常用快捷：')))}</span>` + PRESET_PATTERNS.map(pat => {
    const isOn = activeSet.has(pat.toLowerCase());
    return `<button type="button" class="preset-btn${isOn ? ' active' : ''}" data-preset="${esc(pat)}">${isOn ? '− ' : '+ '}${esc(pat)}</button>`;
  }).join('');
  row.querySelectorAll('[data-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const pat = btn.dataset.preset;
      const idx = state.patterns.findIndex(p => p.toLowerCase() === pat.toLowerCase());
      if (idx >= 0) {
        state.patterns.splice(idx, 1);
      } else {
        state.patterns.push(pat);
      }
      state.editingIdx = -1;
      savePrefs();
      renderPatterns();
    });
  });
}

function renderPatterns() {
  const box = $('patternChips');
  if (!state.patterns.length) {
    box.innerHTML = `<span class="hint">${esc(tr(azuT('guard.no_custom_forbidden_patterns_yet_cli', '尚未加入任何自訂禁用規則（點下方快捷或於上方輸入新增）。')))}</span>`;
  } else {
    box.innerHTML = state.patterns.map((pat, idx) => {
      if (idx === state.editingIdx) {
        return `<span class="pat-chip"><input type="text" class="pat-edit" data-edit-idx="${idx}" value="${esc(pat)}" aria-label="${azuT('guard.edit_forbidden_pattern', '修改禁用規則')}" /></span>`;
      }
      return `<span class="pat-chip">
        <span class="pat-text" data-idx="${idx}" title="${esc(tr(azuT('guard.click_to_edit_rule', '點擊修改此規則')))}">${esc(pat)}</span>
        <button type="button" class="pat-del" data-del="${idx}" title="${esc(tr(azuT('guard.remove_rule', '移除此規則')))}" aria-label="${esc(azuT('guard.aria_remove_pat', { p1: pat }, '移除 {p1}'))}"><span data-svg="x"></span></button>
      </span>`;
    }).join('');

    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(box);
    box.querySelectorAll('.pat-text').forEach(el => {
      el.addEventListener('click', () => {
        state.editingIdx = Number(el.dataset.idx);
        renderPatterns();
        const inp = box.querySelector('.pat-edit');
        if (inp) { inp.focus(); inp.select(); }
      });
    });

    box.querySelectorAll('.pat-edit').forEach(inp => {
      let done = false;
      const cancel = () => {
        if (done) return;
        done = true;
        state.editingIdx = -1;
        renderPatterns();
      };
      const commit = () => {
        if (done) return;
        done = true;
        const idx = Number(inp.dataset.editIdx);
        const vals = splitPatterns(inp.value);
        state.editingIdx = -1;
        if (!vals.length) {
          state.patterns.splice(idx, 1);
        } else {
          state.patterns.splice(idx, 1, ...vals);
          state.patterns = dedupePatterns(state.patterns);
        }
        savePrefs();
        renderPatterns();
      };
      inp.addEventListener('keydown', e => {
        if (window.azuIsPlainEnter(e)) { e.preventDefault(); commit(); }
        if (e.key === 'Escape') { e.preventDefault(); cancel(); }
      });
      inp.addEventListener('blur', commit);
    });

    box.querySelectorAll('.pat-del').forEach(btn => {
      btn.addEventListener('click', () => {
        state.patterns.splice(Number(btn.dataset.del), 1);
        state.editingIdx = -1;
        savePrefs();
        renderPatterns();
      });
    });
  }
  renderPresets();
  updateCliPreview();
}

function addPatternsFromInput() {
  const inp = $('patternInput');
  const items = splitPatterns(inp.value);
  if (!items.length) return;
  const before = state.patterns.length;
  state.patterns = dedupePatterns([...state.patterns, ...items]);
  inp.value = '';
  if (!$('chkCustomForbid').checked) $('chkCustomForbid').checked = true;
  savePrefs();
  renderPatterns();
  const added = state.patterns.length - before;
  toast(added > 0 ? azuT('guard.added_forbid_rule_s', { p1: added }, '已新增 {p1} 條禁用規則') : azuT('guard.pattern_already_exists_skipped_dupli', '規則已存在，未重複加入'));
}

function renderStats(report) {
  const el = $('statsRow');
  if (!report || !report.summary) { el.innerHTML = ''; return; }
  const s = report.summary;
  const patCount = (report.forbid_patterns || []).length;
  el.innerHTML = [
    `<span class="azu-pill">${esc(azuT('guard.pill_mode', { p1: report.mode }, '模式：{p1}'))}</span>`,
    `<span class="azu-pill">${esc(azuT('guard.pill_scanned', { p1: s.scanned }, '已掃描：{p1}'))}</span>`,
    `<span class="azu-pill">${esc(azuT('guard.pill_ignored', { p1: s.ignored }, '已忽略：{p1}'))}</span>`,
    `<span class="azu-pill" style="color:var(--ok);">${esc(azuT('guard.pill_clean', { p1: s.clean != null ? s.clean : s.scanned }, '正常：{p1}'))}</span>`,
    `<span class="azu-pill" style="color:var(--err);">${esc(azuT('guard.pill_error', { p1: s.error }, '錯誤：{p1}'))}</span>`,
    `<span class="azu-pill" style="color:var(--warn);">${esc(azuT('guard.pill_warn', { p1: s.warn }, '警告：{p1}'))}</span>`,
    `<span class="azu-pill">${esc(azuT('guard.pill_custom_rules', { p1: patCount }, '自訂禁用規則：{p1}'))}</span>`,
  ].join('');
}

function renderTable() {
  const tbody = $('guardBody');
  const report = state.lastReport;
  if (!report) return;
  const q = ($('pathSearchInput').value || '').trim().toLowerCase();
  const fMode = $('filterMode').value;
  const rows = (report.findings || []).filter(item => {
    if (fMode === 'error' && item.severity !== 'error') return false;
    if (fMode === 'warn' && item.severity !== 'warn') return false;
    if (fMode === 'forbid' && item.code !== 'FORBIDDEN_PATTERN' && item.code !== 'ORIGINAL_MEDIA') return false;
    if (fMode === 'secret' && !String(item.code || '').startsWith('SECRET_') && item.code !== 'FORBIDDEN_ENV' && item.code !== 'FORBIDDEN_KEY') return false;
    if (q) {
      const hay = `${item.rel_path} ${item.code} ${item.detail}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (state.sort.key) {
    const k = state.sort.key;
    const mul = state.sort.dir === 'asc' ? 1 : -1;
    const sRank = { error: 2, warn: 1, info: 0 };
    rows.sort((a, b) => {
      if (k === 'size') return ((a.size || 0) - (b.size || 0)) * mul;
      if (k === 'severity') return ((sRank[a.severity] || 0) - (sRank[b.severity] || 0)) * mul;
      if (k === 'code') return String(a.code || '').localeCompare(String(b.code || '')) * mul;
      return String(a.rel_path || '').localeCompare(String(b.rel_path || '')) * mul;
    });
  }
  state.filteredPaths = Array.from(new Set(rows.map(item => item.rel_path).filter(Boolean)));
  const rmBtn = $('copyGitRmBtn');
  if (rmBtn) rmBtn.disabled = !state.filteredPaths.length;

  const tblWrap = $('resultTblWrap');
  const expBtn = $('tblExpandBtn');
  if (tblWrap) tblWrap.classList.toggle('is-empty', !rows.length);
  if (expBtn) expBtn.disabled = !rows.length;

  if (!rows.length) {
    const emptyMsg = (report.findings || []).length
      ? azuT('guard.no_matching_items', '沒有符合篩選條件的項目。')
      : azuT('guard.all_clean_no_forbidden_files_origina', '全部通過：未發現禁用檔案、原圖、備份或疑似密鑰。');
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:${(report.findings || []).length ? 'var(--muted)' : 'var(--ok)'};padding:20px;">${esc(tr(emptyMsg))}</td></tr>`;
    return;
  }

  tbody.innerHTML = rows.map((item, idx) => `<tr>
    <td><div class="path-cell">
      <span>${esc(item.rel_path)}</span>
      <span class="row-acts">
        <button type="button" class="row-rm-btn" data-preview-idx="${idx}" title="${esc(tr(azuT('guard.safe_content_preview_secrets_auto_ma', '安全內容預覽（密鑰自動打碼）')))}" aria-label="${esc(tr(azuT('guard.safe_content_preview', '安全內容預覽')))}"><span data-svg="doc"></span></button>
        <button type="button" class="row-rm-btn" data-reveal="${esc(item.rel_path)}" title="${esc(tr(azuT('guard.reveal_file_in_os_file_explorer', '在檔案總管中開啟位置')))}" aria-label="${esc(tr(azuT('guard.reveal_in_explorer', '開啟檔案位置')))}"><span data-svg="folder"></span></button>
        <button type="button" class="row-rm-btn warn-act" data-ignore="${esc(item.rel_path)}" title="${esc(tr(azuT('guard.add_this_file_to_ignore_paths_and_re', '將此檔案加入忽略路徑並重掃')))}" aria-label="${esc(tr(azuT('guard.add_to_ignore_paths', '加入忽略路徑')))}"><span data-svg="x"></span></button>
        <button type="button" class="row-rm-btn" data-copy-rm="${esc(item.rel_path)}" title="${esc(tr(azuT('guard.copy_git_rm_cached_for_this_file', '複製此檔 git rm --cached 指令')))}" aria-label="${esc(tr(azuT('guard.copy_git_rm_cached_for_this_file', '複製此檔 git rm --cached 指令')))}"><span data-svg="copy"></span></button>
      </span>
    </div></td>
    <td>${fmtSize(item.size)}</td>
    <td><span class="azu-badge ${esc(item.severity)}">${item.severity === 'error' ? azuT('common.shared.error', '錯誤') : azuT('common.shared.warn', '警告')}</span></td>
    <td><span class="azu-badge ${item.severity === 'error' ? 'error' : 'warn'}">${esc(item.code)}</span></td>
    <td>${esc(item.detail)}</td>
  </tr>`).join('');
  if (window.azuHydrateSvgs) window.azuHydrateSvgs(tbody);
  tbody.querySelectorAll('[data-preview-idx]').forEach(btn => {
    btn.addEventListener('click', () => {
      const item = rows[Number(btn.dataset.previewIdx)];
      if (item) openFindingPreview(item);
    });
  });
  tbody.querySelectorAll('[data-reveal]').forEach(btn => {
    btn.addEventListener('click', () => revealFindingFile(btn.dataset.reveal));
  });
  tbody.querySelectorAll('[data-ignore]').forEach(btn => {
    btn.addEventListener('click', () => addPathToIgnore(btn.dataset.ignore));
  });
  tbody.querySelectorAll('[data-copy-rm]').forEach(btn => {
    btn.addEventListener('click', () => {
      const rp = btn.dataset.copyRm;
      if (!rp) return;
      copyText(buildGitRmCommand([rp]), azuT('guard.copied_git_rm_cached_for_1_file_untr', '已複製 1 個檔案的 git rm --cached 指令（僅取消追蹤，不刪除本機檔案）'));
    });
  });
}

let _pvCurrentItem = null;

async function revealFindingFile(relPath) {
  const dir = state.targetDir || $('targetDir').value.trim();
  if (!dir || !relPath) return;
  try {
    const d = await window.azuFetch('/api/repo-guard/reveal', {
      method: 'POST', body: { target_dir: dir, rel_path: relPath }, label: false, silent: true, checkOk: false,
    });
    if (!d.ok) toast(d.error || azuT('guard.failed_to_reveal_file_location', '無法開啟檔案位置'), true);
  } catch (e) {
    toast(e.message || azuT('guard.failed_to_reveal_file_location', '無法開啟檔案位置'), true);
  }
}

async function addPathToIgnore(relPath) {
  const clean = String(relPath || '').replace(/\\/g, '/').trim();
  if (!clean) return;
  const cur = splitPatterns($('ignoreInput').value);
  if (cur.some(p => p.toLowerCase() === clean.toLowerCase())) {
    toast(azuT('guard.already_in_ignore_paths', { p1: clean }, '已在忽略路徑中：{p1}'));
    return;
  }
  cur.push(clean);
  $('ignoreInput').value = cur.join(', ');
  if (window._rgIgnoreWidget) window._rgIgnoreWidget.syncFromInput();
  savePrefs();
  updateCliPreview();
  closeFindingPreview();
  toast(azuT('guard.added_to_ignore_paths_click_save_to', { p1: clean }, '已將 {p1} 加入忽略路徑（點「儲存至專案」可寫入 .repo_guard.json）'));
  await runScan();
}

function closeFindingPreview() {
  const modal = $('rgPreviewModal');
  if (modal) modal.classList.remove('open');
  _pvCurrentItem = null;
}

async function openFindingPreview(item) {
  const dir = state.targetDir || $('targetDir').value.trim();
  if (!dir || !item || !item.rel_path) return;
  _pvCurrentItem = item;
  const modal = $('rgPreviewModal');
  const title = $('rgPvTitle');
  const badge = $('rgPvBadge');
  const body = $('rgPvBody');
  const hint = $('rgPvHint');
  title.textContent = item.line ? `${item.rel_path}:${item.line}` : item.rel_path;
  badge.style.display = 'none';
  hint.textContent = '';
  body.innerHTML = `<div class="hint" style="padding:18px;text-align:center;">${esc(tr(azuT('common.shared.loading_preview', '載入預覽中…')))}</div>`;
  modal.classList.add('open');
  try {
    const d = await window.azuFetch('/api/repo-guard/preview', {
      method: 'POST',
      body: { target_dir: dir, rel_path: item.rel_path, line: Number(item.line || 0), context: 5 },
      label: false, silent: true, checkOk: false,
    });
    if (!d.ok) {
      body.innerHTML = `<div class="hint" style="color:var(--err);padding:14px;">${esc(d.error || azuT('guard.failed_to_load_preview', '無法載入預覽'))}</div>`;
      return;
    }
    if (d.kind === 'image') {
      badge.textContent = `${fmtSize(d.size)}`;
      badge.style.display = '';
      if (d.too_large || !d.data_uri) {
        body.innerHTML = `<div class="hint" style="padding:14px;">${esc(tr(azuT('guard.image_exceeds_2_mib_inline_thumbnail', '圖片檔案超過 2 MiB，略過內嵌縮圖預覽；請點擊下方「開啟檔案位置」檢視。')))}</div>`;
      } else {
        body.innerHTML = `<img class="rg-img-preview" src="${esc(d.data_uri)}" alt="${esc(d.rel_path)}" />`;
      }
      hint.textContent = tr(azuT('guard.read_only_image_preview', '圖片檔唯讀預覽'));
      return;
    }
    if (d.kind === 'binary') {
      badge.textContent = `${d.ext} · ${fmtSize(d.size)}`;
      badge.style.display = '';
      body.innerHTML = `<div class="hint" style="padding:14px;">${esc(tr(azuT('guard.binary_file_text_preview_unavailable', '此為二進位檔案，不顯示純文字內容；可點下方「開啟檔案位置」確認。')))}</div>`;
      hint.textContent = tr(azuT('guard.binary_file_summary', '二進位檔摘要'));
      return;
    }
    if (d.masked) {
      badge.textContent = tr(azuT('guard.secrets_masked', '已自動打碼遮罩'));
      badge.style.display = '';
    }
    const rowsHtml = (d.lines || []).map(ln =>
      `<div class="rg-code-line${ln.is_focus ? ' focus' : ''}"><span class="rg-code-no">${ln.no}</span><span>${esc(ln.text)}</span></div>`
    ).join('');
    body.innerHTML = `<div class="rg-code-box">${rowsHtml || '<div class="hint" style="padding:10px;">' + azuT('guard.empty_file', '（空檔案）') + '</div>'}</div>`;
    hint.textContent = d.focus_line
      ? tr(azuT('guard.showing_context_around_line_add_at_l', { p1: d.focus_line, p2: d.inline_ignore_marker || 'repo-guard: ignore' }, '顯示第 {p1} 行前後脈絡（單行誤報可在該行尾端加上 # {p2}）'))
      : tr(azuT('guard.total_line_s_showing_first', { p1: d.total_lines, p2: (d.lines || []).length }, '共 {p1} 行，顯示前 {p2} 行'));
  } catch (e) {
    body.innerHTML = `<div class="hint" style="color:var(--err);padding:14px;">${esc(e.message || azuT('common.shared.failed_to_load_2', '載入失敗'))}</div>`;
  }
}

async function runScan() {
  const dir = $('targetDir').value.trim();
  if (!dir) { toast(azuT('guard.please_enter_or_choose_a_folder_path', '請先輸入或選擇資料夾路徑'), true); return; }
  savePrefs();
  const btn = $('scanBtn');
  const tbody = $('guardBody');
  btn.disabled = true;
  tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--accent);padding:18px;">${esc(tr(azuT('guard.scanning_repository_please_wait', '正在掃描儲存庫，請稍候…')))}</td></tr>`;
  try {
    const payload = {
      target_dir: dir,
      mode: $('scanMode').value,
      max_file_mb: getMaxFileMb(),
      forbid_ori: $('chkForbidOri').checked,
      forbid_patterns: getActivePatterns(),
      check_secrets: $('chkSecrets').checked,
      ignore_globs: splitPatterns($('ignoreInput').value),
      use_config: false,
    };
    const d = await window.azuFetch('/api/repo-guard/scan', {
      method: 'POST', body: payload, label: false, silent: true, checkOk: false,
    });
    if (!d.ok) {
      toast(d.error || azuT('common.shared.scan_failed', '掃描失敗'), true);
      tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--err);padding:18px;">${esc(d.error || azuT('common.shared.scan_failed', '掃描失敗'))}</td></tr>`;
      return;
    }
    state.targetDir = d.target_dir;
    state.lastReport = d;
    $('targetDir').value = d.target_dir;
    $('exportJsonBtn').disabled = false;
    renderStats(d);
    renderTable();
    updateCliPreview();
    toast(azuT('guard.scan_complete_file_s_error_s_warning', { p1: d.summary.scanned, p2: d.summary.error, p3: d.summary.warn }, '掃描完成：{p1} 檔，錯誤 {p2}、警告 {p3}'), d.summary.error > 0);
  } catch (e) {
    toast(e.message || azuT('common.shared.scan_failed', '掃描失敗'), true);
  } finally {
    btn.disabled = false;
  }
}

const copyText = (text, okMsg) => window.azuCopyTextWithToast(text, okMsg, azuT('common.shared.copy_failed', '複製失敗'));

function applyRepoConfigObj(cfg) {
  if (!cfg || typeof cfg !== 'object') return;
  if (['auto', 'git', 'fs'].includes(cfg.mode)) $('scanMode').value = cfg.mode;
  if (cfg.max_file_mb !== undefined && cfg.max_file_mb !== null) $('maxFileMb').value = String(cfg.max_file_mb);
  if (typeof cfg.check_secrets === 'boolean') $('chkSecrets').checked = cfg.check_secrets;
  if (typeof cfg.forbid_ori === 'boolean') $('chkForbidOri').checked = cfg.forbid_ori;
  if (Array.isArray(cfg.forbid_patterns)) {
    state.patterns = dedupePatterns(cfg.forbid_patterns);
    $('chkCustomForbid').checked = state.patterns.length > 0;
  }
  if (Array.isArray(cfg.ignore_globs)) { $('ignoreInput').value = cfg.ignore_globs.join(', '); if (window._rgIgnoreWidget) window._rgIgnoreWidget.syncFromInput(); }
  state.editingIdx = -1;
  renderPatterns();
}

async function loadRepoConfig(silentIfMissing = false) {
  const dir = $('targetDir').value.trim();
  const badge = $('repoCfgBadge');
  if (!dir) { if (!silentIfMissing) toast(azuT('guard.please_enter_or_choose_a_folder_path', '請先輸入或選擇資料夾路徑'), true); return false; }
  try {
    const d = await window.azuFetch('/api/repo-guard/load-config', {
      method: 'POST', body: { target_dir: dir }, label: false, silent: true, checkOk: false,
    });
    if (!d.ok) {
      badge.style.display = 'none';
      toast(d.error || azuT('guard.failed_to_read_repo_guard_json', '讀取 .repo_guard.json 失敗'), true);
      return false;
    }
    if (!d.exists) {
      badge.style.display = 'none';
      if (!silentIfMissing) toast(azuT('guard.no_repo_guard_json_found_in_target_r', '目標專案尚未建立 .repo_guard.json'));
      return false;
    }
    applyRepoConfigObj(d.config);
    badge.style.display = '';
    badge.textContent = tr(azuT('guard.using_repo_guard_json', '已套用 .repo_guard.json'));
    toast(azuT('guard.loaded_repo_guard_json_from_target_r', '已從目標專案載入 .repo_guard.json'));
    return true;
  } catch (e) {
    if (!silentIfMissing) toast(e.message || azuT('guard.failed_to_load_settings', '讀取設定失敗'), true);
    return false;
  }
}

async function saveRepoConfig() {
  const dir = $('targetDir').value.trim();
  if (!dir) { toast(azuT('guard.please_enter_or_choose_a_folder_path', '請先輸入或選擇資料夾路徑'), true); return; }
  const cfg = {
    mode: $('scanMode').value,
    max_file_mb: getMaxFileMb(),
    forbid_ori: $('chkForbidOri').checked,
    forbid_patterns: getActivePatterns(),
    check_secrets: $('chkSecrets').checked,
    ignore_globs: splitPatterns($('ignoreInput').value),
  };
  if (!(await window.azuConfirm(tr(azuT('guard.save_current_rules_to_repo_guard_jso', '確定要將目前規則寫入目標專案的 .repo_guard.json 嗎？（本機 GUI、CLI 與 CI 會共用此設定）'))))) return;
  try {
    const d = await window.azuFetch('/api/repo-guard/save-config', {
      method: 'POST', body: { target_dir: dir, config: cfg }, label: false, silent: true, checkOk: false,
    });
    if (!d.ok) { toast(d.error || azuT('common.shared.save_failed', '儲存失敗'), true); return; }
    const badge = $('repoCfgBadge');
    badge.style.display = '';
    badge.textContent = tr(azuT('guard.using_repo_guard_json', '已套用 .repo_guard.json'));
    toast(d.changed ? azuT('guard.saved_config', '已儲存 .repo_guard.json') : azuT('guard.repo_guard_json_already_up_to_date', '.repo_guard.json 內容無變更'));
  } catch (e) {
    toast(e.message || azuT('common.shared.save_failed', '儲存失敗'), true);
  }
}

$('loadRepoCfgBtn').addEventListener('click', () => loadRepoConfig(false));
$('saveRepoCfgBtn').addEventListener('click', saveRepoConfig);
$('scanBtn').addEventListener('click', runScan);
if (typeof window.azuRegisterCommands === 'function') {
  window.azuRegisterCommands([
    { id: 'rg-run-scan', get label() { return azuT('guard.run_repo_guard_scan', '執行 Repo Guard 掃描'); }, cat: 'Repo Guard', keywords: 'scan audit guard', run: () => runScan() },
    { id: 'rg-open-wiz', get label() { return azuT('guard.open_fix_guard_wizard', '開啟修復與防護精靈'); }, cat: 'Repo Guard', keywords: 'wizard fix', run: () => { if ($('openRgWizBtn')) $('openRgWizBtn').click(); } },
  ]);
}
$('addPatternBtn').addEventListener('click', addPatternsFromInput);
$('patternInput').addEventListener('keydown', e => {
  if (window.azuIsPlainEnter(e)) { e.preventDefault(); addPatternsFromInput(); }
});
$('resetPatternsBtn').addEventListener('click', () => {
  state.patterns = [...DEFAULT_PATTERNS];
  state.editingIdx = -1;
  savePrefs();
  renderPatterns();
  toast(azuT('guard.reset_to_default_forbidden_pattern_o', '已重設為預設禁用規則 (*_ori.*)'));
});
$('clearPatternsBtn').addEventListener('click', () => {
  state.patterns = [];
  state.editingIdx = -1;
  savePrefs();
  renderPatterns();
  toast(azuT('guard.cleared_custom_forbidden_patterns', '已清空自訂禁用規則'));
});

if (window.azuCreateTagInput && !window._rgIgnoreWidget) {
  window._rgIgnoreWidget = window.azuCreateTagInput('ignoreInput', { uppercase: false, prefix: '', splitRe: /[,，\r\n]+/, suggestions: ['dist/**', 'assets/**', 'tests/**'] });
}
const onPrefChange = () => { savePrefs(); updateCliPreview(); };
for (const id of ['maxFileMb', 'ignoreInput', 'targetDir']) $(id).addEventListener('input', onPrefChange);
for (const id of ['scanMode', 'chkSecrets', 'chkForbidOri', 'chkCustomForbid']) $(id).addEventListener('change', onPrefChange);

$('pathSearchInput').addEventListener('input', window.azuDebounce ? window.azuDebounce(renderTable, 120) : renderTable);
$('filterMode').addEventListener('change', renderTable);

$('copyCliBtn').addEventListener('click', () => copyText(buildCliCommand(), azuT('guard.copied_cli_command', '已複製 CLI 指令')));
function buildGitRmCommand(paths) {
  const unique = Array.from(new Set((paths || []).map(p => String(p || '').trim()).filter(Boolean)));
  const quoted = unique.map(p => `"${p.replace(/"/g, '\\"')}"`);
  return `git rm --cached -- ${quoted.join(' ')}`;
}

function getEffectiveGitignorePatterns() {
  const active = [...getActivePatterns()];
  if ($('chkForbidOri').checked && !active.some(p => p.toLowerCase() === '*_ori.*')) {
    active.push('*_ori.*');
  }
  return active;
}

$('copyGitignoreBtn').addEventListener('click', () => {
  const active = getEffectiveGitignorePatterns();
  if (!active.length) {
    toast(azuT('guard.no_active_forbidden_rules_to_copy', '目前沒有啟用的禁用規則可複製'), true);
    return;
  }
  const lines = ['# Custom forbidden patterns (repo_guard)', ...active];
  copyText(lines.join('\n') + '\n', azuT('guard.copied_gitignore_rule_s', { p1: active.length }, '已複製 {p1} 條 .gitignore 規則'));
});

let _hookInstalled = false;
async function refreshHookStatus() {
  const btn = $('toggleHookBtn');
  const lbl = $('toggleHookLabel');
  if (!btn || !lbl) return;
  const dir = ($('targetDir')?.value || '').trim();
  if (!dir) { btn.disabled = true; return; }
  try {
    const res = await window.azuFetch('/api/repo-guard/hook-status', {
      method: 'POST', body: { target_dir: dir }, label: false, silent: true, checkOk: false,
    });
    if (!res || !res.ok || !res.in_git) {
      _hookInstalled = false;
      btn.disabled = true;
      lbl.textContent = azuT('guard.install_pre_commit_hook', '安裝 Pre-Commit Hook');
      return;
    }
    btn.disabled = false;
    _hookInstalled = !!res.installed;
    lbl.textContent = _hookInstalled ? azuT('guard.remove_pre_commit_hook', '移除 Pre-Commit Hook') : azuT('guard.install_pre_commit_hook', '安裝 Pre-Commit Hook');
    btn.classList.toggle('primary', _hookInstalled);
  } catch (_) {
    btn.disabled = true;
  }
}
$('toggleHookBtn')?.addEventListener('click', async () => {
  const dir = ($('targetDir')?.value || '').trim();
  if (!dir) return;
  const endpoint = _hookInstalled ? '/api/repo-guard/uninstall-hook' : '/api/repo-guard/install-hook';
  try {
    const res = await window.azuFetch(endpoint, {
      method: 'POST', body: { target_dir: dir }, label: false, silent: true, checkOk: false,
    });
    if (!res || !res.ok) { toast((res && res.error) || azuT('guard.pre_commit_hook_operation_failed', 'Pre-Commit Hook 操作失敗'), true); return; }
    toast(_hookInstalled ? azuT('guard.removed_pre_commit_hook', '已移除 Pre-Commit Hook') : azuT('guard.installed_githooks_pre_commit', '已安裝 .githooks/pre-commit'));
    await refreshHookStatus();
  } catch (err) {
    toast(err.message || azuT('guard.pre_commit_hook_operation_failed', 'Pre-Commit Hook 操作失敗'), true);
  }
});
$('targetDir')?.addEventListener('change', () => { refreshHookStatus(); });
setTimeout(refreshHookStatus, 250);

$('writeGitignoreBtn').addEventListener('click', async () => {
  const dir = $('targetDir').value.trim();
  if (!dir) { toast(azuT('guard.please_enter_or_choose_a_folder_path', '請先輸入或選擇資料夾路徑'), true); return; }
  const active = getEffectiveGitignorePatterns();
  if (!active.length) { toast(azuT('guard.no_enabled_forbidden_patterns_to_wri', '目前沒有啟用的禁用規則可寫入'), true); return; }
  const reqBody = {
    target_dir: dir,
    forbid_patterns: getActivePatterns(),
    forbid_ori: $('chkForbidOri').checked,
  };
  try {
    const plan = await window.azuFetch('/api/repo-guard/preview-gitignore', {
      method: 'POST', body: reqBody, label: false, silent: true, checkOk: false,
    });
    if (!plan.ok) { toast(plan.error || azuT('guard.failed_to_preview_gitignore', '預覽 .gitignore 失敗'), true); return; }
    if (!plan.changed) { toast(azuT('guard.target_gitignore_already_contains_al', '目標專案的 .gitignore 已包含所有啟用的規則')); return; }
    const doApply = async () => {
      const res = await window.azuFetch('/api/repo-guard/apply-gitignore', {
        method: 'POST', body: { ...reqBody, backup: true }, label: false, silent: true, checkOk: false,
      });
      if (!res.ok) { toast(res.error || azuT('guard.failed_to_write_gitignore', '寫入 .gitignore 失敗'), true); return; }
      const addedCnt = (res.added || []).length;
      toast(res.backup_path
        ? azuT('guard.wrote_rule_s_to_gitignore_auto_backe', { p1: addedCnt }, '已寫入 {p1} 條規則至 .gitignore（已自動備份）')
        : azuT('guard.wrote_rule_s_to_gitignore', { p1: addedCnt }, '已寫入 {p1} 條規則至 .gitignore'));
    };
    if (window.AzuSaveGuard && typeof window.AzuSaveGuard.confirmAndSave === 'function') {
      const fileEntry = (plan.diff && typeof plan.diff.diff_text === 'string')
        ? plan.diff
        : { rel_path: '.gitignore', old_text: plan.exists ? (plan.old_text || '') : '', new_text: plan.new_text || '' };
      await window.AzuSaveGuard.confirmAndSave({
        title: azuT('guard.diff_preview_before_writing_gitignor', '寫入 .gitignore 前差異比對'),
        files: [fileEntry],
        confirmLabel: plan.exists ? azuT('guard.confirm_write_backup', '確認寫入並備份') : azuT('guard.confirm_create_gitignore', '確認建立 .gitignore'),
        emptyMessage: azuT('guard.target_gitignore_already_contains_al', '目標專案的 .gitignore 已包含所有啟用的規則'),
        onEmpty: m => toast(m),
        onConfirm: doApply,
      });
      return;
    }
    if (await window.azuConfirm(tr(azuT('guard.add_rule_s_to_gitignore', { p1: (plan.added || []).length }, '確定要新增 {p1} 條規則至 .gitignore 嗎？')))) {
      await doApply();
    }
  } catch (e) {
    toast(e.message || azuT('guard.failed_to_write_gitignore', '寫入 .gitignore 失敗'), true);
  }
});

$('copyGitRmBtn').addEventListener('click', () => {
  if (!state.filteredPaths.length) {
    toast(azuT('guard.no_flagged_files_available_to_untrac', '目前沒有可取消追蹤的異常檔案'), true);
    return;
  }
  copyText(
    buildGitRmCommand(state.filteredPaths),
    azuT('guard.copied_git_rm_cached_command_for_fil', { p1: state.filteredPaths.length }, '已複製 {p1} 個檔案的 git rm --cached 指令（僅取消追蹤，不刪除本機檔案）')
  );
});

$('exportJsonBtn').addEventListener('click', () => {
  if (!state.lastReport) return;
  window.azuDownloadFile('repo_guard_report.json', state.lastReport, 'application/json');
  toast(azuT('guard.exported_repo_guard_report_json', '已匯出 repo_guard_report.json'));
});

if (window.azuBindBrowseFolder) {
  window.azuBindBrowseFolder($('browseDirBtn'), $('targetDir'), async () => {
    await loadRepoConfig(true);
    updateCliPreview();
    await runScan();
  });
}

$('targetDir').addEventListener('keydown', e => { if (window.azuIsPlainEnter(e)) runScan(); });

$('rgPvCloseBtn').addEventListener('click', closeFindingPreview);
$('rgPreviewModal').addEventListener('click', e => { if (e.target === $('rgPreviewModal')) closeFindingPreview(); });
$('rgPvRevealBtn').addEventListener('click', () => { if (_pvCurrentItem) revealFindingFile(_pvCurrentItem.rel_path); });
$('rgPvIgnoreBtn').addEventListener('click', () => { if (_pvCurrentItem) addPathToIgnore(_pvCurrentItem.rel_path); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && $('rgPreviewModal').classList.contains('open')) closeFindingPreview(); });

(async () => {
  let hasSavedPrefs = false;
  try { hasSavedPrefs = Boolean(localStorage.getItem(STORAGE_KEY)); } catch {}
  loadPrefs();
  try {
    const d = await window.azuFetch('/api/repo-guard/default-root', { label: false, silent: true, checkOk: false });
    if (d.ok) {
      if (d.target_dir) $('targetDir').value = d.target_dir;
      if (Array.isArray(d.defaults) && d.defaults.length) {
        DEFAULT_PATTERNS = d.defaults;
        if (!hasSavedPrefs) state.patterns = [...DEFAULT_PATTERNS];
      }
      if (typeof d.default_max_file_mb === 'number' && Number.isFinite(d.default_max_file_mb)) {
        DEFAULT_MAX_FILE_MB = d.default_max_file_mb;
        if (!hasSavedPrefs) $('maxFileMb').value = String(DEFAULT_MAX_FILE_MB);
      }
      if (Array.isArray(d.presets) && d.presets.length) PRESET_PATTERNS = d.presets;
    }
  } catch {}
  if (window.azuPopulateRepoSelect) {
    await window.azuPopulateRepoSelect($('repoSelect'), $('targetDir'), async () => {
      await loadRepoConfig(true);
      updateCliPreview();
      await runScan();
    });
  }
  if (window.azuBindDropdownMenu) window.azuBindDropdownMenu($('rgExportWrap'), $('rgExportBtn'));
  if (window.azuBindTableSort) window.azuBindTableSort(document.querySelector('.azu-table-wrap table'), state.sort, renderTable);
  if (window.azuBindExpandToggle) window.azuBindExpandToggle({ btn: 'tblExpandBtn', target: 'resultTblWrap' });
  renderPatterns();
  await loadRepoConfig(true);
})();

  function openRepoGuardWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    if (window.azuToast) window.azuToast(azuT('guard.stepper_modal_component_is_not_loade', '流程彈窗元件尚未載入，請重新整理頁面。'), true);
    return;
  }
  const getTarget = () => ($('targetDir').value || '').trim();
  const getPatterns = () => Array.isArray(state.patterns) ? [...state.patterns] : [];
  const getForbidOri = () => Boolean($('chkForbidOri') && $('chkForbidOri').checked);

  window.azuOpenStepperModal({
    title: azuT('guard.repo_guard_fix_hook_wizard', 'Repo Guard 違規修復與防護精靈'),
    subtitle: azuT('guard.review_findings_preview_apply_gitign', '依序檢視違規項、預覽並套用 .gitignore 補丁，再安裝 Git pre-commit Hook'),
    steps: [
      {
        id: '1', num: '1', title: azuT('guard.scan_audit_findings', '掃描與違規盤點'),
        badge: azuT('common.shared.to_scan', '待掃描'),
        bodyHtml: `<div id="rgWizScanSummary" style="font-size:12px;color:var(--muted);">${azuT('guard.running_repository_security_scan', '正在執行儲存庫安全掃描…')}</div>`,
        actionsHtml: `<button type="button" class="azu-btn small" id="rgWizRescanBtn">${azuT('common.shared.rescan', '重新掃描')}</button>`,
      },
      {
        id: '2', num: '2', title: azuT('guard.preview_apply_gitignore_patch', '預覽與套用 .gitignore 補丁'),
        badge: azuT('guard.pending_preview', '待預覽'),
        bodyHtml: `<div id="rgWizGiInfo" style="font-size:12px;color:var(--muted);">${azuT('guard.generate_a_gitignore_patch_preview_f', '先產生 .gitignore 補丁預覽，確認無誤後自動備份並寫入。')}</div>`,
        actionsHtml: `<button type="button" class="azu-btn small" id="rgWizPreviewGiBtn">${azuT('guard.preview_patch', '預覽補丁')}</button><button type="button" class="azu-btn small primary" id="rgWizApplyGiBtn">${azuT('guard.apply_gitignore', '套用 .gitignore')}</button>`,
      },
      {
        id: '3', num: '3', title: azuT('guard.install_git_pre_commit_hook', '安裝 Git pre-commit Hook'),
        badge: azuT('common.shared.to_check', '待檢查'),
        bodyHtml: `<div id="rgWizHookInfo" style="font-size:12px;color:var(--muted);">${azuT('guard.check_githooks_pre_commit_status_for', '檢查目標專案的 .githooks/pre-commit 狀態。')}</div>`,
        actionsHtml: `<button type="button" class="azu-btn small primary" id="rgWizInstallHookBtn">${azuT('guard.install_enable_hook', '安裝 / 啟用 Hook')}</button>`,
      },
    ],
    rightTabs: [
      { id: 'diff', label: azuT('guard.gitignore_patch_preview', '.gitignore 補丁預覽'), html: '<div id="rgWizDiffBox" style="padding:12px;font-size:12px;color:var(--muted);">' + azuT('guard.click_preview_patch_to_inspect_rules', '點擊「預覽補丁」查看即將加入 .gitignore 的規則。') + '</div>' },
    ],
    onMount: (ctl) => {
      const q = (id) => ctl.el.querySelector('#' + id);
      const doScan = async () => {
        ctl.setStep('1', { state: 'run', badge: azuT('common.shared.scanning', '掃描中…') });
        ctl.setTermState(azuT('common.shared.scanning', '掃描中…'), 'run');
        try {
          const d = await window.azuApiJson('/api/repo-guard/scan', {
            target_dir: getTarget(),
            forbid_patterns: getPatterns(),
            forbid_ori: getForbidOri(),
            check_secrets: true,
          });
          const sum = d.summary || {};
          const errs = Number(sum.error || 0);
          const warns = Number(sum.warn || 0);
          q('rgWizScanSummary').innerHTML = `${esc(azuT('guard.wiz_scan_done_prefix', '掃描完成：'))}<strong>${errs}</strong> ${azuT('guard.error_s', '個錯誤、')}<strong>${warns}</strong> ${esc(azuT('guard.wiz_scan_done_tail', { p1: (d.findings || []).length }, '個警告（共 {p1} 筆）。'))}`;
          ctl.setStep('1', {
            state: errs > 0 ? 'warn' : 'ok',
            badge: errs > 0 ? azuT('guard.error_s_2', { p1: errs }, '{p1} 錯誤') : (warns > 0 ? azuT('guard.warning_s', { p1: warns }, '{p1} 警告') : azuT('common.shared.passed', '通過')),
            badgeCls: errs > 0 ? 'warn' : 'ok',
          });
          ctl.appendLog(azuT('guard.scan_complete_error_warn', { p1: errs, p2: warns }, '掃描完成：error={p1}, warn={p2}'));
          ctl.setTermState(errs > 0 ? azuT('guard.violations_found', '發現違規') : azuT('guard.scan_passed', '掃描通過'), errs > 0 ? 'warn' : 'ok');
          return true;
        } catch (err) {
          ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('guard.scan_failed_2', { p1: err.message || err }, '掃描失敗：{p1}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const doPreviewGi = async () => {
        ctl.setStep('2', { state: 'run', badge: azuT('guard.computing', '計算中…') });
        try {
          const d = await window.azuApiJson('/api/repo-guard/preview-gitignore', {
            target_dir: getTarget(),
            forbid_patterns: getPatterns(),
            forbid_ori: getForbidOri(),
          });
          const added = d.added || d.to_add || [];
          q('rgWizGiInfo').textContent = added.length
            ? azuT('guard.will_add_rule_s_to_gitignore', { p1: added.length }, '預計新增 {p1} 條規則至 .gitignore。')
            : azuT('guard.gitignore_already_covers_all_guard_r', '.gitignore 已涵蓋所有防護規則，無須修改。');
          q('rgWizDiffBox').innerHTML = added.length
            ? `<pre class="mono" style="margin:0;padding:8px;border-radius:6px;background:var(--surface-2, rgba(0,0,0,.15));font-size:11.5px;white-space:pre-wrap;">${added.map(x => '+ ' + x).join('\n')}</pre>`
            : '<div style="color:var(--ok);">' + azuT('guard.no_new_rules_needed', '無需新增規則。') + '</div>';
          ctl.setStep('2', { state: 'ok', badge: added.length ? azuT('guard.rule_s_2', { p1: added.length }, '+{p1} 條') : azuT('common.shared.synced', '已同步'), badgeCls: 'ok' });
          ctl.appendLog(azuT('guard.gitignore_patch_preview_rule_s_to_ad', { p1: added.length }, '.gitignore 補丁預覽：預計新增 {p1} 條規則'));
          return true;
        } catch (err) {
          ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('guard.preview_failed', { p1: err.message || err }, '預覽失敗：{p1}'));
          return false;
        }
      };
      const doApplyGi = async () => {
        ctl.setStep('2', { state: 'run', badge: azuT('guard.writing', '寫入中…') });
        try {
          const d = await window.azuApiJson('/api/repo-guard/apply-gitignore', {
            target_dir: getTarget(),
            forbid_patterns: getPatterns(),
            forbid_ori: getForbidOri(),
            backup: true,
          });
          const cnt = (d.added || d.added_rules || []).length;
          ctl.setStep('2', { state: 'ok', badge: cnt ? azuT('guard.wrote_rule_s', { p1: cnt }, '已寫入 {p1} 條') : azuT('guard.unchanged', '無變更'), badgeCls: 'ok' });
          ctl.appendLog(cnt ? azuT('guard.wrote_rule_s_to_gitignore_backup_cre', { p1: cnt }, '已寫入 {p1} 條規則至 .gitignore（已建立備份）') : azuT('guard.gitignore_is_already_up_to_date', '.gitignore 已經是最新狀態'));
          if (window.azuToast) window.azuToast(azuT('guard.updated_gitignore', '已更新 .gitignore'));
          await runScan();
          return true;
        } catch (err) {
          ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('guard.failed_to_write_gitignore_2', { p1: err.message || err }, '寫入 .gitignore 失敗：{p1}'));
          return false;
        }
      };
      const checkHook = async () => {
        try {
          const st = await window.azuApiJson('/api/repo-guard/hook-status', { target_dir: getTarget() });
          const installed = Boolean(st.installed || st.active);
          q('rgWizHookInfo').textContent = installed
            ? azuT('guard.the_pre_commit_security_guard_hook_i', '目前已安裝並啟用 pre-commit 安全攔截 Hook。')
            : azuT('guard.pre_commit_hook_is_not_installed_yet', '尚未安裝 pre-commit Hook，點擊下方按鈕即可自動安裝並設定 core.hooksPath。');
          ctl.setStep('3', { state: installed ? 'ok' : '', badge: installed ? azuT('guard.hook_enabled', '已啟用') : azuT('guard.not_installed', '未安裝'), badgeCls: installed ? 'ok' : '' });
        } catch (err) {
          q('rgWizHookInfo').textContent = azuT('guard.unable_to_read_hook_status', '無法讀取 Hook 狀態：') + (err.message || err);
        }
      };
      const doInstallHook = async () => {
        ctl.setStep('3', { state: 'run', badge: azuT('guard.installing', '安裝中…') });
        try {
          await window.azuApiJson('/api/repo-guard/install-hook', { target_dir: getTarget() });
          ctl.setStep('3', { state: 'ok', badge: azuT('guard.installed', '已安裝'), badgeCls: 'ok' });
          ctl.appendLog(azuT('guard.installed_and_enabled_git_pre_commit', '已安裝並啟用 Git pre-commit Hook'));
          ctl.setTermState(azuT('guard.guard_ready', '防護就緒'), 'ok');
          if (window.azuToast) window.azuToast(azuT('guard.installed_pre_commit_hook', '已安裝 pre-commit Hook'));
          await checkHook();
        } catch (err) {
          ctl.setStep('3', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('guard.failed_to_install_hook', { p1: err.message || err }, '安裝 Hook 失敗：{p1}'));
        }
      };
      q('rgWizRescanBtn').onclick = doScan;
      q('rgWizPreviewGiBtn').onclick = doPreviewGi;
      q('rgWizApplyGiBtn').onclick = doApplyGi;
      q('rgWizInstallHookBtn').onclick = doInstallHook;
      doScan();
      doPreviewGi();
      checkHook();
    },
  });
}
if ($('openRgWizBtn')) $('openRgWizBtn').addEventListener('click', openRepoGuardWizard);

if (window.azuBindRuleBlocks) {
    window.azuBindRuleBlocks('ignoreInput', { initialMode: 'blocks' });
  }

window.addEventListener('azu:langchange', () => { try { renderPresets(); renderPatterns(); renderStats(); renderTable(); } catch (_) {} });
