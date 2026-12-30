  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc ? window.azuEsc(s) : String(s == null ? '' : s);
  const toast = (msg, err) => { if (window.azuToast) window.azuToast(msg, !!err); };
  const api = (url, body) => window.azuApiJson(url, body);
  const state = { report: null, filter: 'all' };

  function pillClass(st) {
    if (st === 'ok') return 'ok';
    if (st === 'warn') return 'warn';
    if (st === 'broken') return 'err';
    return '';
  }

  function renderStats(rep) {
    const s = (rep && rep.summary) || {};
    $('statsRow').innerHTML = `
      <div class="azu-stat"><b>${rep ? rep.scanned_files || 0 : 0}</b><span>${azuT('link.scanned_files', '掃描檔案數')}</span></div>
      <div class="azu-stat"><b>${s.total_urls || 0}</b><span>${azuT('link.unique_urls', '唯一連結數')}</span></div>
      <div class="azu-stat"><b>${s.ok || 0}</b><span>${azuT('link.ok', '正常 OK')}</span></div>
      <div class="azu-stat"><b>${s.warn || 0}</b><span>${azuT('link.warn_403_429', '警告 403/429')}</span></div>
      <div class="azu-stat"><b>${s.broken || 0}</b><span>${azuT('link.broken', '失效 Broken')}</span></div>
    `;
  }

  function renderTable() {
    const body = $('resultBody');
    const items = (state.report && state.report.results) || [];
    const q = ($('searchBox').value || '').trim().toLowerCase();
    const rows = items.filter(it => {
      if (state.filter !== 'all' && it.state !== state.filter) return false;
      if (!q) return true;
      const locs = (it.locations || []).map(l => l.rel_path || '').join(' ');
      return (it.url || '').toLowerCase().includes(q) || locs.toLowerCase().includes(q) || (it.error || '').toLowerCase().includes(q);
    });
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:18px;">' + azuT('link.no_links_match_the_current_filter', '目前篩選條件下無連結資料。') + '</td></tr>';
      return;
    }
    body.innerHTML = rows.map(it => {
      const badgeText = it.state === 'skipped' ? 'DRY-RUN' : `${it.state.toUpperCase()}${it.status ? ' ' + it.status : ''}`;
      const locs = (it.locations || []).slice(0, 3).map(l => `${esc(l.rel_path)}${l.line ? ':' + l.line : ''}`).join('<br>');
      const more = (it.locations || []).length > 3 ? `<div class="lc-loc">${esc(azuT('link.more_locations', { p1: it.locations.length - 3 }, '…另有 {p1} 處'))}</div>` : '';
      return `<tr>
        <td><span class="azu-pill ${pillClass(it.state)}" style="font-size:11px;">${esc(badgeText)}</span></td>
        <td>
          <a class="lc-url" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">${esc(it.url)}</a>
          ${it.error ? `<div style="font-size:11px;color:var(--warn);margin-top:2px;">${esc(it.error)}</div>` : ''}
        </td>
        <td class="lc-loc">${locs}${more}</td>
        <td><button type="button" class="azu-btn small" data-recheck="${esc(it.url)}"><span data-svg="refresh"></span><span>${azuT('link.retry', '重試')}</span></button></td>
      </tr>`;
    }).join('');
    body.querySelectorAll('[data-recheck]').forEach(btn => {
      btn.onclick = () => recheckSingle(btn.dataset.recheck, btn);
    });
  }

  async function recheckSingle(url, btn) {
    btn.disabled = true;
    try {
      const res = await api('/api/link-checker/recheck', { url, timeout: 10 });
      const items = (state.report && state.report.results) || [];
      const found = items.find(x => x.url === url);
      if (found) {
        found.state = res.state;
        found.status = res.status;
        found.error = res.error;
        const s = state.report.summary;
        s.ok = items.filter(x => x.state === 'ok').length;
        s.warn = items.filter(x => x.state === 'warn').length;
        s.broken = items.filter(x => x.state === 'broken').length;
        state.report.dry_run = false;
        renderStats(state.report);
        renderTable();
      }
      toast(azuT('link.retry_complete', { p1: res.state.toUpperCase(), p2: res.status ? ' (' + res.status + ')' : '' }, '重試完成：{p1}{p2}'));
    } catch (err) {
      toast(err.message || azuT('link.retry_failed', '重試失敗'), true);
    } finally {
      btn.disabled = false;
    }
  }

  async function runScan() {
    $('scanBtn').disabled = true;
    try {
      const rep = await api('/api/link-checker/scan', {
        target_dir: $('targetDir').value.trim(),
        include_html: $('includeHtmlChk').checked,
        include_tests: $('includeTestsChk').checked,
        dry_run: $('dryRunChk').checked,
        ignore_domains: $('ignoreDomains').value.trim(),
      });
      state.report = rep;
      renderStats(rep);
      renderTable();
      toast(rep.dry_run ? azuT('link.dry_run_complete_found_link_s', { p1: (rep.summary || {}).total_urls || 0 }, 'Dry-run 完成，找到 {p1} 條連結') : azuT('link.external_link_check_completed', '外部連結巡檢完成'));
    } catch (err) {
      toast(err.message || azuT('link.link_check_failed', '巡檢失敗'), true);
    } finally {
      $('scanBtn').disabled = false;
    }
  }

  document.querySelectorAll('[data-state]').forEach(btn => {
    btn.onclick = () => {
      state.filter = btn.dataset.state;
      document.querySelectorAll('[data-state]').forEach(b => b.classList.toggle('primary', b === btn));
      renderTable();
    };
  });
  $('scanBtn').onclick = runScan;
  $('searchBox').oninput = renderTable;
  $('copyMdBtn').onclick = async () => {
    if (!state.report) { toast(azuT('link.please_run_a_check_first', '請先執行巡檢'), true); return; }
    const s = state.report.summary || {};
    const broken = (state.report.results || []).filter(r => r.state === 'broken')
      .map(r => `- **[BROKEN]** \`${r.url}\` (${r.error || r.status || ''})`);
    const md = [
      azuT('link.external_link_check_report', '## 外連與死鏈巡檢報告'),
      azuT('link.scanned_files_unique_links_ok_warnin', { p1: state.report.scanned_files || 0, p2: s.total_urls || 0, p3: s.ok || 0, p4: s.warn || 0, p5: s.broken || 0 }, '- 掃描檔案：{p1}｜唯一連結：{p2}｜OK：{p3}｜警告：{p4}｜失效：{p5}'),
      ...(broken.length ? ['', azuT('link.broken_links', '### 失效連結'), ...broken] : []),
    ].join('\n');
    const ok = await window.azuCopyText(md);
    toast(ok ? azuT('common.msg.copied_markdown_report', '已複製 Markdown 報告') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
  };
  $('dlJsonBtn').onclick = () => {
    if (!state.report) { toast(azuT('link.please_run_a_check_first', '請先執行巡檢'), true); return; }
    window.azuDownloadFile('link_checker_report.json', state.report, 'application/json');
    toast(azuT('common.shared.downloaded_json_report', '已下載 JSON 報告'));
  };

  if (window.azuBindDomTableSort) window.azuBindDomTableSort($('lcTable'));
  window.azuInitRepoTool({ defaultRootUrl: '/api/link-checker/default-root', repoSel: 'repoSel', targetInput: 'targetDir', onScan: runScan });
  
  if (window.azuBindRuleBlocks) {
    window.azuBindRuleBlocks('ignoreDomains', { kind: 'domain', initialMode: 'text', inlineToggle: true });
  }

window.addEventListener('azu:langchange', () => { try { if (state && state.report) { renderStats(); renderTable(); } } catch (_) {} });
