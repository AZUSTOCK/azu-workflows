const state = { targetDir: '', items: [], filter: 'issues', sort: { key: '', dir: 'asc' }, floatBar: null };

function esc(s) { return window.azuEsc(s); }
function fmtSize(n) { return window.azuFmtSize ? window.azuFmtSize(n) : String(n ?? 0); }
function toast(msg, isErr) { if (window.azuToast) window.azuToast(msg, Boolean(isErr)); }
function updateFixBtn() {
  const checked = document.querySelectorAll('.row-chk:checked').length;
  const btn = document.getElementById('fixSelBtn');
  btn.disabled = checked === 0;
  const rawLbl = checked > 0 ? `一鍵安全修復已勾選 (${checked})` : '一鍵安全修復已勾選';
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
    `<span class="azu-pill">總檔案：${summary.total}</span>`,
    `<span class="azu-pill" style="color:var(--err);">錯誤：${summary.error}</span>`,
    `<span class="azu-pill" style="color:var(--warn);">警告：${summary.warn}</span>`,
    `<span class="azu-pill" style="color:var(--info);">提示：${summary.info}</span>`,
    `<span class="azu-pill" style="color:var(--ok);">正常：${summary.clean}</span>`,
    `<span class="azu-pill">可自動修復：${summary.fixable}</span>`,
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
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:18px;">${state.items.length ? '沒有符合篩選條件的異常檔案。' : '尚未掃描或資料夾內無文字檔案。'}</td></tr>`;
    document.getElementById('chkAll').checked = false;
    updateFixBtn();
    return;
  }
  const statusLabel = { error: '錯誤', warn: '警告', info: '提示', clean: '正常' };
  tbody.innerHTML = rows.map(it => {
    const issueHtml = it.issues.length
      ? '<div class="issue-list">' + it.issues.map(x => `<div class="issue-line"><span class="azu-badge ${esc(x.severity)}">${esc(x.code)}</span><span>${esc(x.detail)}</span>${x.fixable ? '<span class="azu-badge info">可修</span>' : ''}</div>`).join('') + '</div>'
      : '<span style="color:var(--muted);">無異常</span>';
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
  if (!dir) { toast('請先輸入或選擇資料夾路徑', true); return; }
  const btn = document.getElementById('scanBtn');
  const tbody = document.getElementById('textBody');
  btn.disabled = true;
  const _loadMsg = window.azuTranslateText ? window.azuTranslateText('正在掃描檔案，請稍候…') : '正在掃描檔案，請稍候…';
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
    toast(`掃描完成：共 ${d.summary.total} 檔，錯誤 ${d.summary.error}、警告 ${d.summary.warn}`);
  } catch (e) {
    const msg = e.message || '掃描失敗';
    toast(msg, true);
    if (tbody) tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--err);padding:18px;">${esc(msg)}</td></tr>`;
  } finally {
    btn.disabled = false;
  }
}

async function runFix() {
  const rels = Array.from(document.querySelectorAll('.row-chk:checked')).map(c => c.dataset.rel);
  if (!rels.length) return;
  const _cfm = window.azuTranslateText
    ? window.azuTranslateText(`確定要修復已勾選的 ${rels.length} 個檔案嗎？（會自動備份至 .azu-backups/）`)
    : `確定要修復已勾選的 ${rels.length} 個檔案嗎？（會自動備份至 .azu-backups/）`;
  if (!(await window.azuConfirm(_cfm))) return;
  const btn = document.getElementById('fixSelBtn');
  const tbody = document.getElementById('textBody');
  btn.disabled = true;
  const _fixMsg = window.azuTranslateText ? window.azuTranslateText('正在備份並安全修復檔案…') : '正在備份並安全修復檔案…';
  if (tbody) tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--accent);padding:18px;">${esc(_fixMsg)}</td></tr>`;
  try {
    const d = await window.azuFetch('/api/text-inspector/fix', {
      method: 'POST', body: { target_dir: state.targetDir, rel_paths: rels }, label: false, silent: true,
    });
    toast(d.count ? `已修復 ${d.count} 個檔案（備份於 ${d.backup_dir}）` : '沒有可套用的變更');
    await runScan();
  } catch (e) {
    toast(e.message || '修復失敗', true);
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
      formatCount: (n) => `已選 ${n} 個檔案`,
      clearLabel: '清除選取',
      actions: [
        { id: 'fix', label: '一鍵安全修復', variant: 'primary', onClick: () => runFix() },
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
})();
