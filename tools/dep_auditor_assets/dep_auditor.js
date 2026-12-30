  const $ = (id) => document.getElementById(id);
  let _lastDepReport = null;
  function esc(s) { return window.azuEsc(s); }
  function toast(msg, err) { if (window.azuToast) window.azuToast(msg, !!err); }
  const api = (url, body) => window.azuApiJson(url, body);

  async function runScan() {
    const target_dir = ($('targetDir').value || '').trim();
    try {
      const r = await api('/api/dep-auditor/scan', { target_dir });
      _lastDepReport = r;
      const s = r.summary || {};
      $('statsRow').innerHTML = `
        <div class="azu-stat"><b>${s.workflow_uses || 0}</b><span>${azuT('dep.action_refs', 'Action 引用數')}</span></div>
        <div class="azu-stat"><b>${s.outdated_or_warn || 0}</b><span>${azuT('dep.outdated_warnings', '可升級／警示')}</span></div>
        <div class="azu-stat"><b>${s.reusable_workflows || 0}</b><span>Reusable Workflow</span></div>
        <div class="azu-stat"><b>${s.packages || 0}</b><span>${azuT('dep.declared_packages', '宣告依賴數')}</span></div>
      `;
      const wfs = r.workflows || [];
      $('wfTbody').innerHTML = wfs.length ? wfs.map(w => {
        const cls = w.status === 'ok' ? 'ok' : (w.status === 'info' ? '' : 'warn');
        const kindLabel = w.kind === 'reusable_workflow' ? 'Reusable' : 'Action';
        return `<tr>
          <td class="mono">${esc(w.file)}:${w.line}</td>
          <td><span class="azu-pill">${kindLabel}</span></td>
          <td class="mono">${esc(w.raw_ref)}</td>
          <td><span class="azu-pill ${cls}" style="margin-right:6px;">${esc(w.status)}</span><span>${esc(typeof window.azuTranslateText === 'function' ? window.azuTranslateText(w.note) : w.note)}</span></td>
          <td style="text-align:right;">
            ${w.upgrade_to ? `<button type="button" class="azu-btn primary small upg-btn" data-file="${esc(w.file)}" data-old="${esc(w.raw_ref)}" data-new="${esc(w.upgrade_to)}">${esc(azuT('dep.upgrade_to_ver', { p1: w.upgrade_to.split('@')[1] }, '升至 {p1}'))}</button>` : '<span style="color:var(--muted);font-size:11.5px;">-</span>'}
          </td>
        </tr>`;
      }).join('') : '<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:14px;">' + azuT('dep.no_github_workflows_yml_references_f', '查無 .github/workflows/*.yml 引用。') + '</td></tr>';

      $('wfTbody').querySelectorAll('.upg-btn').forEach(btn => {
        btn.onclick = async () => {
          const msg = azuT('dep.upgrade_in_to', { p1: btn.dataset.file, p2: btn.dataset.old, p3: btn.dataset.new }, '確定將 {p1} 中的 {p2} 升級為 {p3} 嗎？');
          if (!(await window.azuConfirm(msg))) return;
          try {
            const ur = await api('/api/dep-auditor/upgrade', {
              target_dir: $('targetDir').value,
              file: btn.dataset.file,
              old_ref: btn.dataset.old,
              new_ref: btn.dataset.new,
            });
            toast(azuT('dep.updated_change_s', { p1: ur.file, p2: ur.replaced }, '已更新 {p1}（{p2} 處）'));
            await runScan();
          } catch (err) { toast(err.message, true); }
        };
      });

      const pkgs = r.packages || [];
      $('pkgTbody').innerHTML = pkgs.length ? pkgs.map(p => `<tr>
        <td class="mono">${esc(p.source)}</td>
        <td><span class="azu-pill">${esc(p.ecosystem)}</span></td>
        <td class="mono"><b>${esc(p.name)}</b></td>
        <td class="mono">${esc(p.spec)}</td>
        <td>${esc(p.group)}</td>
      </tr>`).join('') : '<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:14px;">' + azuT('dep.no_declared_dependencies_in_pyprojec', '查無 pyproject.toml / requirements.txt / package.json 宣告依賴（純標準函式庫或靜態專案）。') + '</td></tr>';
    } catch (err) { toast(err.message || azuT('common.shared.scan_failed', '掃描失敗'), true); }
  }

  $('copyMdBtn').onclick = async () => {
    const r = _lastDepReport;
    if (!r) { toast(azuT('common.shared.please_run_a_scan_first', '請先執行掃描'), true); return; }
    const s = r.summary || {};
    const rows = (r.workflows || []).map(w => `| \`${w.file}:${w.line}\` | \`${w.raw_ref}\` | ${w.status} | ${w.note} |`);
    const md = [
      azuT('dep.workflow_action_dependency_audit_rep', '## Workflow Action 與依賴稽核報告'),
      azuT('dep.action_refs_upgradable_warn_reusable', { p1: s.workflow_uses || 0, p2: s.outdated_or_warn || 0, p3: s.reusable_workflows || 0, p4: s.packages || 0 }, '- Action 引用：{p1}｜可升級／警示：{p2}｜Reusable：{p3}｜依賴套件：{p4}'),
      ...(rows.length ? ['', azuT('dep.workflow_reference_status_note', '| Workflow | 引用 | 狀態 | 說明 |'), '| :--- | :--- | :--- | :--- |', ...rows] : []),
    ].join('\n');
    const ok = await window.azuCopyText(md);
    toast(ok ? azuT('common.msg.copied_markdown_report', '已複製 Markdown 報告') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
  };
  $('dlJsonBtn').onclick = () => {
    if (!_lastDepReport) { toast(azuT('common.shared.please_run_a_scan_first', '請先執行掃描'), true); return; }
    window.azuDownloadFile('dep_auditor_report.json', _lastDepReport, 'application/json');
    toast(azuT('common.shared.downloaded_json_report', '已下載 JSON 報告'));
  };
  function applyDepFilter() {
    const q = ($('depSearch').value || '').trim().toLowerCase();
    ['wfTbody', 'pkgTbody'].forEach(id => {
      const tb = $(id);
      if (!tb) return;
      Array.from(tb.querySelectorAll('tr')).forEach(tr => {
        if (tr.cells.length <= 1) return;
        tr.style.display = !q || tr.textContent.toLowerCase().includes(q) ? '' : 'none';
      });
    });
  }
  $('depSearch').oninput = applyDepFilter;
  if (window.azuBindDomTableSort) {
    window.azuBindDomTableSort($('wfTable'));
    window.azuBindDomTableSort($('pkgTable'));
  }
  function openDepUpgradeWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      toast(azuT('dep.stepper_modal_component_is_not_loade', '流程彈窗元件尚未載入，請重新整理頁面。'), true);
      return;
    }
    const target_dir = ($('targetDir').value || '').trim();
    let upgradable = [];
    window.azuOpenStepperModal({
      title: azuT('dep.workflow_upgrade_preview_wizard', 'Workflow 升級預覽精靈'),
      subtitle: azuT('dep.scan_outdated_actions_preview_yaml_d', '掃描過期 Actions、預覽 YAML 變更差異後再批次原子升級'),
      steps: [
        {
          id: '1', num: '1', title: azuT('dep.scan_upgradable_actions', '掃描可升級項目'),
          badge: azuT('common.shared.to_scan', '待掃描'),
          bodyHtml: `<div id="depWizList" style="font-size:12px;color:var(--muted);">${azuT('dep.scanning_github_workflows_yml', '正在掃描 .github/workflows/*.yml…')}</div>`,
          actionsHtml: `<button type="button" class="azu-btn small" id="depWizRescanBtn">${azuT('common.shared.rescan', '重新掃描')}</button>`,
        },
        {
          id: '2', num: '2', title: azuT('dep.preview_yaml_diff', '預覽 YAML Diff'),
          badge: azuT('dep.pending_preview', '待預覽'),
          bodyHtml: `<div style="font-size:12px;color:var(--muted);">${azuT('dep.confirm_checked_items_and_click_gene', '確認已勾選的項目，點擊「產生差異預覽」檢視即將寫入的 YAML 變動。')}</div>`,
          actionsHtml: `<button type="button" class="azu-btn small primary" id="depWizPreviewBtn">${azuT('dep.generate_diff_preview', '產生差異預覽')}</button>`,
        },
        {
          id: '3', num: '3', title: azuT('dep.batch_atomic_upgrade', '批次原子升級'),
          badge: azuT('common.shared.pending', '待執行'),
          bodyHtml: `<div style="font-size:12px;color:var(--muted);">${azuT('dep.atomically_update_selected_workflow', '將依序以原子寫入更新已勾選的 Workflow 檔案並重新驗證。')}</div>`,
          actionsHtml: `<button type="button" class="azu-btn small primary" id="depWizApplyBtn">${azuT('dep.run_batch_upgrade', '執行批次升級')}</button>`,
        },
      ],
      rightTabs: [
        { id: 'diff', label: azuT('dep.yaml_diff_preview', 'YAML Diff 預覽'), html: '<div id="depWizDiffBox" style="padding:12px;font-size:12px;color:var(--muted);">' + azuT('dep.no_preview_generated_yet', '尚未產生預覽。') + '</div>' },
      ],
      onMount: (ctl) => {
        const q = (id) => ctl.el.querySelector('#' + id);
        const getSelected = () => {
          const out = [];
          ctl.el.querySelectorAll('.dep-wiz-chk:checked').forEach(chk => {
            const idx = Number(chk.dataset.idx);
            if (upgradable[idx]) out.push(upgradable[idx]);
          });
          return out;
        };
        const doScan = async () => {
          ctl.setStep('1', { state: 'run', badge: azuT('common.shared.scanning', '掃描中…') });
          ctl.setTermState(azuT('common.shared.scanning', '掃描中…'), 'run');
          try {
            const rep = await api('/api/dep-auditor/scan', { target_dir });
            upgradable = (rep.workflows || []).filter(w => w.upgrade_to).map(w => ({
              file: w.file, old_ref: w.raw_ref, new_ref: w.upgrade_to, line: w.line,
            }));
            const box = q('depWizList');
            if (!upgradable.length) {
              box.innerHTML = '<div style="color:var(--ok);">' + azuT('dep.all_workflow_action_references_are_u', '所有 Workflow Action 引用皆為最新狀態，無須升級。') + '</div>';
              ctl.setStep('1', { state: 'ok', badge: azuT('dep.up_to_date', '無須升級'), badgeCls: 'ok' });
              ctl.setTermState(azuT('dep.all_current', '全部最新'), 'ok');
              ctl.appendLog(azuT('dep.scan_complete_0_upgradable', '掃描完成：0 項可升級'));
              return false;
            }
            box.innerHTML = upgradable.map((u, i) => `<label style="display:flex;align-items:center;gap:6px;padding:4px 0;cursor:pointer;">
              <input type="checkbox" class="dep-wiz-chk" data-idx="${i}" checked />
              <span class="mono">${esc(u.file)}:${u.line}</span>
              <span class="mono" style="color:var(--muted);">${esc(u.old_ref)} → ${esc(u.new_ref)}</span>
            </label>`).join('');
            ctl.setStep('1', { state: 'ok', badge: azuT('dep.upgradable', { p1: upgradable.length }, '{p1} 項可升'), badgeCls: 'warn' });
            ctl.appendLog(azuT('dep.scan_complete_found_upgradable_actio', { p1: upgradable.length }, '掃描完成：發現 {p1} 項可升級 Action'));
            ctl.setTermState(azuT('dep.pending_preview', '待預覽'), '');
            return true;
          } catch (err) {
            ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
            ctl.appendLog(azuT('dep.scan_failed_2', { p1: err.message || err }, '掃描失敗：{p1}'));
            ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
            return false;
          }
        };
        const doPreview = async () => {
          const sel = getSelected();
          if (!sel.length) { toast(azuT('dep.please_select_at_least_one_upgrade_t', '請至少勾選一項升級目標'), true); return false; }
          ctl.setStep('2', { state: 'run', badge: azuT('dep.generating', '產生中…') });
          try {
            const pr = await api('/api/dep-auditor/preview-upgrade', { target_dir, items: sel });
            const diffs = pr.diffs || [];
            const box = q('depWizDiffBox');
            box.innerHTML = diffs.length
              ? diffs.map(d => `<div style="margin-bottom:10px;">
                  <div class="mono" style="font-weight:700;font-size:12px;margin-bottom:4px;">${esc(azuT('dep.file_replacements', { p1: d.file, p2: d.replacements }, '{p1}（替換 {p2} 處）'))}</div>
                  <pre class="mono" style="margin:0;padding:8px;border-radius:6px;background:var(--surface-2, rgba(0,0,0,.15));overflow:auto;font-size:11.5px;white-space:pre-wrap;">${esc(d.diff)}</pre>
                </div>`).join('')
              : '<div style="color:var(--muted);">' + azuT('dep.no_text_changes_generated', '沒有產生任何文字變更。') + '</div>';
            ctl.setStep('2', { state: 'ok', badge: azuT('dep.file_s', { p1: pr.total_files }, '{p1} 檔'), badgeCls: 'ok' });
            ctl.appendLog(azuT('dep.diff_preview_ready_file_s_change_s', { p1: pr.total_files, p2: pr.total_replacements }, 'Diff 預覽完成：預計修改 {p1} 個檔案（{p2} 處）'));
            return true;
          } catch (err) {
            ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
            ctl.appendLog(azuT('dep.preview_failed', { p1: err.message || err }, '預覽失敗：{p1}'));
            return false;
          }
        };
        const doApply = async () => {
          const sel = getSelected();
          if (!sel.length) { toast(azuT('dep.please_select_at_least_one_upgrade_t', '請至少勾選一項升級目標'), true); return false; }
          ctl.setStep('3', { state: 'run', badge: azuT('dep.upgrading', '升級中…') });
          ctl.setTermState(azuT('dep.upgrading', '升級中…'), 'run');
          let okCnt = 0;
          try {
            for (const it of sel) {
              const ur = await api('/api/dep-auditor/upgrade', {
                target_dir, file: it.file, old_ref: it.old_ref, new_ref: it.new_ref,
              });
              okCnt += Number(ur.replaced || 1);
              ctl.appendLog(azuT('dep.upgraded', { p1: ur.file, p2: it.old_ref, p3: it.new_ref }, '已升級 {p1}：{p2} → {p3}'));
            }
            ctl.setStep('3', { state: 'ok', badge: azuT('dep.completed_change_s', { p1: okCnt }, '已完成 {p1} 處'), badgeCls: 'ok' });
            ctl.setTermState(azuT('common.shared.all_done', '全部完成'), 'ok');
            toast(azuT('dep.batch_upgraded_workflow_action_s', { p1: okCnt }, '已批次升級 {p1} 處 Workflow Action'));
            await runScan();
            return true;
          } catch (err) {
            ctl.setStep('3', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
            ctl.appendLog(azuT('dep.upgrade_aborted', { p1: err.message || err }, '升級中斷：{p1}'));
            ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
            return false;
          }
        };
        q('depWizRescanBtn').onclick = doScan;
        q('depWizPreviewBtn').onclick = doPreview;
        q('depWizApplyBtn').onclick = doApply;
        doScan();
      },
    });
  }
  if ($('openDepWizBtn')) $('openDepWizBtn').onclick = openDepUpgradeWizard;
  $('scanBtn').onclick = async () => { await runScan(); applyDepFilter(); };
  window.azuInitRepoTool({ defaultRootUrl: '/api/dep-auditor/default-root', repoSel: 'repoSel', targetInput: 'targetDir', onScan: runScan });

window.addEventListener('azu:langchange', () => { try { if (typeof applyDepFilter === 'function') applyDepFilter(); } catch (_) {} });
