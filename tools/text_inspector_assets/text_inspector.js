const state = { targetDir: '', items: [], filter: 'issues', sort: { key: '', dir: 'asc' }, floatBar: null };

function esc(s) { return window.azuEsc(s); }
function fmtSize(n) { return window.azuFmtSize ? window.azuFmtSize(n) : String(n ?? 0); }
function toast(msg, isErr) { if (window.azuToast) window.azuToast(msg, Boolean(isErr)); }
function updateFixBtn() {
  const checked = document.querySelectorAll('.row-chk:checked').length;
  const btn = document.getElementById('fixSelBtn');
  btn.disabled = checked === 0;
  const rawLbl = checked > 0 ? azuT('txti.safe_fix_selected', { p1: checked }, '一鍵安全修復已勾選 ({p1})') : azuT('txti.safe_auto_fix_selected', '一鍵安全修復已勾選');
  btn.querySelector('span:last-child').textContent = window.azuTranslateText ? window.azuTranslateText(rawLbl) : rawLbl;
  if (state.floatBar) {
    state.floatBar.update(checked);
    state.floatBar.setActionDisabled('fix', checked === 0);
  }
}
function renderStats(summary) {
  const el = document.getElementById('statsRow');
  if (!summary) { el.innerHTML = ''; return; }
  el.innerHTML = [
    `<span class="azu-pill">${esc(azuT('txti.pill_total_files', { p1: summary.total }, '總檔案：{p1}'))}</span>`,
    `<span class="azu-pill" style="color:var(--err);">${esc(azuT('txti.pill_errors', { p1: summary.error }, '錯誤：{p1}'))}</span>`,
    `<span class="azu-pill" style="color:var(--warn);">${esc(azuT('txti.pill_warnings', { p1: summary.warn }, '警告：{p1}'))}</span>`,
    `<span class="azu-pill" style="color:var(--info);">${esc(azuT('txti.pill_info', { p1: summary.info }, '提示：{p1}'))}</span>`,
    `<span class="azu-pill" style="color:var(--ok);">${esc(azuT('txti.pill_clean', { p1: summary.clean }, '正常：{p1}'))}</span>`,
    `<span class="azu-pill">${esc(azuT('txti.pill_fixable', { p1: summary.fixable }, '可自動修復：{p1}'))}</span>`,
  ].join('');
}
function renderTable() {
  const tbody = document.getElementById('textBody');
  const q = (document.getElementById('pathSearchInput').value || '').trim().toLowerCase();
  const mode = state.filter;
  const rows = state.items.filter(it => {
    if (q && !it.rel_path.toLowerCase().includes(q)) return false;
    if (mode === 'issues') return it.status !== 'clean';
    if (mode === 'error') return it.status === 'error';
    if (mode === 'fixable') return it.auto_fixable;
    return true;
  });
  if (state.sort.key) {
    const k = state.sort.key;
    const mul = state.sort.dir === 'asc' ? 1 : -1;
    const rank = { error: 3, warn: 2, info: 1, clean: 0 };
    rows.sort((a, b) => {
      if (k === 'size') return ((a.size || 0) - (b.size || 0)) * mul;
      if (k === 'status') return ((rank[a.status] || 0) - (rank[b.status] || 0)) * mul;
      return String(a.rel_path || '').localeCompare(String(b.rel_path || '')) * mul;
    });
  }
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:18px;">${state.items.length ? azuT('txti.no_matching_anomalies', '沒有符合篩選條件的異常檔案。') : azuT('txti.not_scanned_yet_or_no_text_files_fou', '尚未掃描或資料夾內無文字檔案。')}</td></tr>`;
    document.getElementById('chkAll').checked = false;
    updateFixBtn();
    return;
  }
  const statusLabel = { error: azuT('common.shared.error', '錯誤'), warn: azuT('common.shared.warn', '警告'), info: azuT('txti.notice', '提示'), clean: azuT('txti.ok', '正常') };
  tbody.innerHTML = rows.map(it => {
    const issueHtml = it.issues.length
      ? '<div class="issue-list">' + it.issues.map(x => `<div class="issue-line"><span class="azu-badge ${esc(x.severity)}">${esc(x.code)}</span><span>${esc(x.detail)}</span>${x.fixable ? `<span class="azu-badge info">${esc(azuT('txti.badge_fixable', '可修'))}</span>` : ''}</div>`).join('') + '</div>'
      : '<span style="color:var(--muted);">' + azuT('txti.no_issues', '無異常') + '</span>';
    return `<tr>
      <td><input type="checkbox" class="row-chk" data-rel="${esc(it.rel_path)}" ${it.auto_fixable ? '' : 'disabled'} /></td>
      <td style="font-family:var(--mono,monospace);word-break:break-all;">${esc(it.rel_path)}</td>
      <td>${fmtSize(it.size)}</td>
      <td><span class="azu-badge ${esc(it.status)}">${statusLabel[it.status] || esc(it.status)}</span></td>
      <td>${issueHtml}</td>
    </tr>`;
  }).join('');
  tbody.querySelectorAll('.row-chk').forEach(c => c.addEventListener('change', updateFixBtn));
  document.getElementById('chkAll').checked = false;
  updateFixBtn();
}

async function runScan() {
  const dir = document.getElementById('targetDir').value.trim();
  if (!dir) { toast(azuT('txti.please_enter_or_choose_a_folder_path', '請先輸入或選擇資料夾路徑'), true); return; }
  const btn = document.getElementById('scanBtn');
  const tbody = document.getElementById('textBody');
  btn.disabled = true;
  const _loadMsg = azuT('txti.scanning_files_please_wait', '正在掃描檔案，請稍候…');
  if (tbody) tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--accent);padding:18px;">${esc(_loadMsg)}</td></tr>`;
  try {
    const d = await window.azuFetch('/api/text-inspector/scan', {
      method: 'POST', body: { target_dir: dir }, label: false, silent: true,
    });
    state.targetDir = d.target_dir;
    state.items = d.items || [];
    document.getElementById('targetDir').value = d.target_dir;
    renderStats(d.summary);
    renderTable();
    toast(azuT('txti.scan_complete_file_s_error_s_warning', { p1: d.summary.total, p2: d.summary.error, p3: d.summary.warn }, '掃描完成：共 {p1} 檔，錯誤 {p2}、警告 {p3}'));
  } catch (e) {
    const msg = e.message || azuT('common.shared.scan_failed', '掃描失敗');
    toast(msg, true);
    if (tbody) tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--err);padding:18px;">${esc(msg)}</td></tr>`;
  } finally {
    btn.disabled = false;
  }
}

async function runFix() {
  const rels = Array.from(document.querySelectorAll('.row-chk:checked')).map(c => c.dataset.rel);
  if (!rels.length) return;
  const _cfm = azuT('txti.fix_selected_file_s_automatic_backup', { p1: rels.length }, '確定要修復已勾選的 {p1} 個檔案嗎？（會自動備份至 .azu-backups/）');
  if (!(await window.azuConfirm(_cfm))) return;
  const btn = document.getElementById('fixSelBtn');
  const tbody = document.getElementById('textBody');
  btn.disabled = true;
  const _fixMsg = azuT('txti.backing_up_and_safely_fixing_files', '正在備份並安全修復檔案…');
  if (tbody) tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--accent);padding:18px;">${esc(_fixMsg)}</td></tr>`;
  try {
    const d = await window.azuFetch('/api/text-inspector/fix', {
      method: 'POST', body: { target_dir: state.targetDir, rel_paths: rels }, label: false, silent: true,
    });
    toast(d.count ? azuT('txti.fixed_file_s_backed_up_to', { p1: d.count, p2: d.backup_dir }, '已修復 {p1} 個檔案（備份於 {p2}）') : azuT('txti.no_changes_to_apply', '沒有可套用的變更'));
    await runScan();
  } catch (e) {
    toast(e.message || azuT('txti.fix_failed', '修復失敗'), true);
    renderTable();
  } finally {
    btn.disabled = false;
  }
}

document.getElementById('scanBtn').addEventListener('click', runScan);
document.getElementById('fixSelBtn').addEventListener('click', runFix);
document.getElementById('filterMode').addEventListener('change', e => { state.filter = e.target.value; renderTable(); });
document.getElementById('pathSearchInput').addEventListener('input', window.azuDebounce ? window.azuDebounce(renderTable, 120) : renderTable);
document.getElementById('chkAll').addEventListener('change', e => {
  document.querySelectorAll('.row-chk:not(:disabled)').forEach(c => { c.checked = e.target.checked; });
  updateFixBtn();
});
if (window.azuBindBrowseFolder) {
  window.azuBindBrowseFolder(
    document.getElementById('browseDirBtn'),
    document.getElementById('targetDir'),
    () => runScan()
  );
}

(async () => {
  if (typeof window.azuCreateFloatingActionBar === 'function') {
    state.floatBar = window.azuCreateFloatingActionBar({
      formatCount: (n) => azuT('txti.file_s_selected', { p1: n }, '已選 {p1} 個檔案'),
      clearLabel: azuT('common.shared.clear_selection', '清除選取'),
      actions: [
        { id: 'fix', label: azuT('txti.one_click_safe_fix', '一鍵安全修復'), variant: 'primary', onClick: () => runFix() },
      ],
      onClear: () => {
        document.querySelectorAll('.row-chk:checked').forEach(c => { c.checked = false; });
        const chkAll = document.getElementById('chkAll');
        if (chkAll) chkAll.checked = false;
        updateFixBtn();
      },
    });
  }
  try {
    const d = await window.azuFetch('/api/text-inspector/default-root', { label: false, silent: true });
    if (d.target_dir) document.getElementById('targetDir').value = d.target_dir;
  } catch {}
  document.getElementById('targetDir').addEventListener('keydown', (e) => { if (window.azuIsPlainEnter(e)) runScan(); });
  if (window.azuPopulateRepoSelect) {
    await window.azuPopulateRepoSelect(document.getElementById('repoSelect'), document.getElementById('targetDir'), () => runScan());
  }
  if (window.azuBindTableSort) {
    window.azuBindTableSort(document.querySelector('.azu-table-wrap table'), state.sort, () => renderTable());
  }
  if (window.azuBindExpandToggle) {
    window.azuBindExpandToggle({ btn: 'tblExpandBtn', target: 'resultTblWrap' });
  }
  window.addEventListener('azu:langchange', () => { try { updateFixBtn(); renderStats(); renderTable(); } catch (_) {} });
})();
