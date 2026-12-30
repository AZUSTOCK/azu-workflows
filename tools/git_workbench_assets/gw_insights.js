/* Git Workbench Insights, File History, Signing, Large Objects, PR Review, Auto-Scope & Custom Terminal Snippets */
(() => {
  const _dir = () => (($('targetDir') && $('targetDir').value) || '').trim();
  const _fmtBytes = (b) => {
    const n = Number(b || 0);
    if (n >= 1048576) return `${(n / 1048576).toFixed(2)} MiB`;
    if (n >= 1024) return `${(n / 1024).toFixed(1)} KiB`;
    return `${n} B`;
  };
  const _post = async (url, payload) => {
    try {
      return await api(url, Object.assign({ target_dir: _dir() }, payload || {}));
    } catch (e) {
      return { ok: false, error: (e && e.message) ? e.message : String(e || 'Request failed') };
    }
  };

  // ── 1. Conventional Commit Auto-Scope Helper ───────────────────────────────
  function inferCommitScope() {
    const files = (typeof state !== 'undefined' && state.data && Array.isArray(state.data.files)) ? state.data.files : [];
    const staged = files.filter((f) => f && f.staged);
    const pool = staged.length ? staged : files;
    const dirs = pool.map((f) => {
      const p = String(f.path || '').replace(/\\/g, '/');
      const idx = p.indexOf('/');
      return idx > 0 ? p.slice(0, idx) : 'root';
    });
    if (!dirs.length) return 'core';
    const counts = {};
    dirs.forEach((d) => { counts[d] = (counts[d] || 0) + 1; });
    return Object.entries(counts).sort((a, b) => b[1] - a[1])[0][0];
  }

  function applyCcFormat(text, prefixOverride, scope) {
    const cur = String(text || '');
    const m = cur.match(/^([a-z]+)(\([^)]*\))?(!)?:\s*(.*)$/s);
    const pref = prefixOverride || (m ? m[1] : 'feat');
    const bang = m ? (m[3] || '') : '';
    const rest = m ? m[4] : cur;
    return `${pref}(${scope})${bang}: ${rest}`;
  }

  const scopeBtn = $('gwCcScopeBtn');
  if (scopeBtn) {
    scopeBtn.addEventListener('click', () => {
      const msgEl = $('commitMsgInp');
      if (!msgEl) return;
      msgEl.value = applyCcFormat(msgEl.value, '', inferCommitScope());
      msgEl.focus();
      msgEl.dispatchEvent(new Event('input'));
    });
  }

  // ── 2. File History & Single-File Restore ──────────────────────────────────
  const histBtn = $('advHistLoadBtn');
  const histInp = $('advHistPathInp');
  const histList = $('advHistList');
  if (histBtn && histInp && histList) {
    const loadHist = async () => {
      const rel = (histInp.value || '').trim();
      if (!rel) { toast(azuT('gw.insights.hist_need_path', '請輸入檔案相對路徑'), true); return; }
      histList.textContent = azuT('gw.insights.hist_loading', '正在載入檔案歷史…');
      const r = await _post('/api/git-wb/file-history', { rel_path: rel, limit: 30 });
      if (!r || !r.ok) {
        histList.innerHTML = `<span style="color:var(--err);">${esc((r && r.error) || azuT('common.shared.failed_to_load', '讀取失敗'))}</span>`;
        return;
      }
      if (!r.commits || !r.commits.length) {
        histList.textContent = azuT('gw.insights.hist_empty', '查無此檔案的歷史提交紀錄。');
        return;
      }
      histList.innerHTML = r.commits.map((c) => `
        <div class="azu-row" style="justify-content:space-between;gap:8px;padding:5px 8px;border-bottom:1px solid var(--border);align-items:center;">
          <div style="min-width:0;flex:1;">
            <span class="azu-pill" style="font-size:10.5px;margin-right:6px;">${esc(c.short)}</span>
            <strong>${esc(c.subject)}</strong>
            <span style="color:var(--muted);font-size:11px;margin-left:6px;">${esc(c.author)} · ${esc(c.date)}</span>
          </div>
          <div class="azu-row" style="gap:4px;flex-shrink:0;">
            <button type="button" class="azu-btn xs gw-hist-preview" data-sha="${esc(c.sha)}" data-short="${esc(c.short)}" data-sub="${esc(c.subject)}">${esc(azuT('gw.insights.hist_preview_btn', '檢視變更'))}</button>
            <button type="button" class="azu-btn xs gw-hist-restore" data-sha="${esc(c.sha)}" data-path="${esc(r.rel_path)}">${esc(azuT('gw.insights.hist_restore_btn', '還原至此版'))}</button>
          </div>
        </div>
      `).join('');
      histList.querySelectorAll('.gw-hist-preview').forEach((b) => {
        b.onclick = () => {
          if (typeof window.gwPreviewCommitDiff === 'function') {
            window.gwPreviewCommitDiff(b.getAttribute('data-sha') || '', b.getAttribute('data-short') || '', b.getAttribute('data-sub') || '');
          }
        };
      });
      histList.querySelectorAll('.gw-hist-restore').forEach((b) => {
        b.onclick = async () => {
          const sha = b.getAttribute('data-sha') || '';
          const rp = b.getAttribute('data-path') || '';
          const ok = await confirmDialog(azuT('gw.insights.hist_restore_confirm', { path: rp, sha: sha.slice(0, 7) }, '確定將工作區的 {path} 還原至 {sha}？'));
          if (!ok) return;
          const res = await _post('/api/git-wb/file-restore', { rel_path: rp, sha });
          if (res && res.ok) {
            toast(res.message || azuT('gw.insights.hist_restored', '已還原檔案版本'));
            if (typeof refreshChangesOnly === 'function') refreshChangesOnly();
          } else {
            toast((res && res.error) || azuT('common.shared.restore_failed', '還原失敗'), true);
          }
        };
      });
    };
    histBtn.addEventListener('click', loadHist);
    histInp.addEventListener('keydown', (e) => { if (e.key === 'Enter') loadHist(); });
    if (typeof window.gwAttachFilePicker === 'function') window.gwAttachFilePicker(histInp, { onPick: () => loadHist() });
    const histBrowseBtn = $('advHistBrowseBtn');
    if (histBrowseBtn) {
      histBrowseBtn.addEventListener('click', () => {
        if (typeof window.gwOpenFilePickerModal === 'function') window.gwOpenFilePickerModal(histInp, { onPick: () => loadHist() });
      });
    }
  }

  // ── 3. SSH / GPG Commit Signing Config ─────────────────────────────────────
  async function loadSigningStatus() {
    const pill = $('advSignPill');
    const chk = $('advSignEnabledChk');
    const fmt = $('advSignFmtSel');
    const keyInp = $('advSignKeyInp');
    const dl = $('advSignKeyList');
    if (!pill || !chk) return;
    const r = await _post('/api/git-wb/signing-status', {});
    if (!r || !r.ok) return;
    chk.checked = Boolean(r.enabled);
    if (fmt) fmt.value = r.format === 'ssh' ? 'ssh' : 'openpgp';
    if (keyInp) keyInp.value = r.signing_key || (r.ssh_pub_keys && r.ssh_pub_keys[0]) || '';
    if (dl) dl.innerHTML = (r.ssh_pub_keys || []).map((k) => `<option value="${esc(k)}"></option>`).join('');
    pill.className = `azu-pill ${r.enabled ? 'ok' : ''}`;
    pill.textContent = r.enabled ? azuT('gw.insights.sign_enabled_fmt', { format: r.format }, '已啟用 ({format})') : azuT('gw.insights.sign_disabled', '未啟用');
  }
  window.gwLoadSigningStatus = loadSigningStatus;

  const signSaveBtn = $('advSignSaveBtn');
  if (signSaveBtn) {
    signSaveBtn.addEventListener('click', async () => {
      const r = await _post('/api/git-wb/signing-set', {
        enabled: Boolean($('advSignEnabledChk')?.checked),
        format: $('advSignFmtSel')?.value || 'ssh',
        signing_key: $('advSignKeyInp')?.value || '',
      });
      if (r && r.ok) {
        toast(azuT('gw.insights.sign_updated', '已更新 Commit 簽章設定'));
        loadSigningStatus();
      } else {
        toast((r && r.error) || azuT('gw.insights.sign_update_failed', '更新簽章設定失敗'), true);
      }
    });
  }

  // ── 4. Large Objects Scanner & Maintenance ─────────────────────────────────
  const largeOut = $('advLargeOut');
  const scanBtn = $('advLargeScanBtn');
  if (scanBtn && largeOut) {
    scanBtn.addEventListener('click', async () => {
      largeOut.textContent = azuT('gw.insights.large_scanning', '正在串流掃描物件庫…');
      const r = await _post('/api/git-wb/large-objects', { top_n: 20 });
      if (!r || !r.ok) {
        largeOut.innerHTML = `<span style="color:var(--err);">${esc((r && r.error) || azuT('common.shared.scan_failed', '掃描失敗'))}</span>`;
        return;
      }
      const rows = (r.items || []).map((it) => `<tr><td class="mono">${esc(_fmtBytes(it.size))}</td><td class="mono">${esc(it.sha)}</td><td class="mono">${esc(it.path)}</td></tr>`).join('');
      largeOut.innerHTML = `
        <div style="margin-bottom:6px;">${esc(azuT('gw.insights.large_total_blobs', '物件總數'))}：<strong>${r.total_blobs}</strong> · ${esc(azuT('gw.insights.large_total_size', '估算總體積'))}：<strong>${esc(_fmtBytes(r.total_bytes))}</strong></div>
        <div class="azu-table-wrap" style="max-height:210px;overflow:auto;"><table class="azu-table"><thead><tr><th>${esc(azuT('common.shared.size', '大小'))}</th><th>SHA</th><th>${esc(azuT('gw.insights.large_col_path', '路徑'))}</th></tr></thead><tbody>${rows || `<tr><td colspan="3">${esc(azuT('gw.insights.large_empty', '無物件資料'))}</td></tr>`}</tbody></table></div>
      `;
    });
  }
  const runMaint = async (action) => {
    if (!largeOut) return;
    largeOut.textContent = azuT('gw.insights.maint_running', { action }, '執行中：git {action}…');
    const r = await _post('/api/git-wb/maintain', { action });
    if (r && r.ok) {
      toast(azuT('gw.insights.maint_done', { action }, 'git {action} 完成'));
      largeOut.innerHTML = `<pre style="margin:0;white-space:pre-wrap;font-size:11.5px;">${esc(r.output || 'OK')}</pre>`;
    } else {
      toast((r && r.error) || azuT('gw.insights.maint_failed', { action }, 'git {action} 失敗'), true);
      largeOut.innerHTML = `<span style="color:var(--err);">${esc((r && r.error) || '')}</span>`;
    }
  };
  $('advMaintGcBtn')?.addEventListener('click', () => runMaint('gc'));
  $('advMaintFsckBtn')?.addEventListener('click', () => runMaint('fsck'));

  // ── 5. Repo Insights (90-Day Cadence, Authors, Hotspots) ───────────────────
  const insBtn = $('advInsightsLoadBtn');
  const insOut = $('advInsightsOut');
  if (insBtn && insOut) {
    insBtn.addEventListener('click', async () => {
      insOut.textContent = azuT('gw.insights.stats_loading', '正在分析近 90 天提交紀錄…');
      const r = await _post('/api/git-wb/insights', { days: 90 });
      if (!r || !r.ok) {
        insOut.innerHTML = `<span style="color:var(--err);">${esc((r && r.error) || azuT('gw.insights.stats_failed', '分析失敗'))}</span>`;
        return;
      }
      const maxA = Math.max(1, ...(r.authors || []).map((a) => a.commits));
      const aHtml = (r.authors || []).map((a) => `<div class="azu-row" style="gap:8px;align-items:center;margin-bottom:4px;"><span style="width:130px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(a.name)}</span><div style="flex:1;height:8px;background:var(--panel-2);border-radius:4px;overflow:hidden;"><div style="width:${Math.round((a.commits / maxA) * 100)}%;height:100%;background:var(--accent);"></div></div><span class="mono" style="width:36px;text-align:right;">${a.commits}</span></div>`).join('');
      const hHtml = (r.hotspots || []).map((h) => `<div class="azu-row" style="justify-content:space-between;gap:8px;padding:2px 0;border-bottom:1px dashed var(--border);"><code style="font-size:11.5px;">${esc(h.path)}</code><span class="azu-pill" style="font-size:10.5px;">${esc(azuT('gw.insights.stats_touches', { count: h.touches }, '{count} 次'))}</span></div>`).join('');
      insOut.innerHTML = `
        <div style="margin-bottom:8px;">${esc(azuT('gw.insights.stats_total_90d', '近 90 天總提交數'))}：<strong>${r.total_commits}</strong></div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;">
          <div><div style="font-weight:600;margin-bottom:6px;">${esc(azuT('gw.insights.stats_authors_title', '作者貢獻排行'))}</div>${aHtml || esc(azuT('gw.insights.stats_no_data', '無資料'))}</div>
          <div><div style="font-weight:600;margin-bottom:6px;">${esc(azuT('gw.insights.stats_hotspots_title', '熱點變動檔案 Top 15'))}</div><div style="max-height:190px;overflow:auto;">${hHtml || esc(azuT('gw.insights.stats_no_data', '無資料'))}</div></div>
        </div>
      `;
    });
  }

  // ── 6. PR Diff / Checks / Review Modal & Branch Protection ─────────────────
  const prBtn = $('gwPrInspectBtn');
  if (prBtn) {
    prBtn.addEventListener('click', async () => {
      const num = ($('gwPrReviewNumInp')?.value || '').trim();
      if (!/^\d+$/.test(num)) { toast(azuT('gw.insights.pr_need_num', '請先輸入有效的 PR 編號'), true); return; }
      const { close, q } = window.gwCreateModal({
        id: 'gw-pr-review-bd',
        title: `PR #${num} Diff & Review`,
        width: 'min(920px,95vw)',
        minWidth: 'min(500px,94vw)',
        minHeight: '360px',
        maxHeight: '90vh',
        resizable: true,
        bodyStyle: 'overflow:auto;flex:1 1 auto;min-height:0;padding:12px 18px;display:flex;flex-direction:column;gap:10px;',
        bodyHtml: esc(azuT('gw.insights.pr_loading', '正在載入 PR Diff 與 Checks…')),
      });
      const bodyEl = q('.azu-modal-body');
      const r = await _post('/api/git-wb/gh/pr-inspect', { number: num });
      if (!r || !r.ok) {
        bodyEl.innerHTML = `<span style="color:var(--err);">${esc((r && r.error) || azuT('gw.insights.pr_load_failed', '讀取 PR 失敗'))}</span>`;
        return;
      }
      bodyEl.innerHTML = `
        <div style="border:1px solid var(--border);border-radius:8px;padding:8px 10px;background:var(--panel-2);flex:0 0 auto;">
          <div style="font-weight:600;font-size:12px;margin-bottom:4px;">Checks</div>
          <pre style="margin:0;font-size:11.5px;white-space:pre-wrap;overflow-x:auto;overflow-y:hidden;">${esc(r.checks_text || azuT('gw.insights.pr_no_checks', '無 Checks 紀錄'))}</pre>
        </div>
        <pre style="margin:0;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--code-bg,var(--panel-2));font-size:11.5px;overflow-x:auto;overflow-y:hidden;flex:0 0 auto;">${esc(r.diff || '')}</pre>
        <div class="azu-row" style="gap:8px;flex-wrap:wrap;align-items:center;flex:0 0 auto;">
          <select id="gwPrRevEvent" class="azu-select" style="width:160px;font-size:12px;">
            <option value="comment">Comment</option>
            <option value="approve">Approve</option>
            <option value="request-changes">Request Changes</option>
          </select>
          <input type="text" id="gwPrRevBody" class="azu-input" style="flex:1 1 240px;font-size:12px;" placeholder="${esc(azuT('gw.insights.pr_review_ph', '輸入 Review 留言內容…'))}" />
          <button type="button" id="gwPrRevSubmit" class="azu-btn small primary">${esc(azuT('gw.insights.pr_review_submit', '送出 Review'))}</button>
        </div>
      `;
      bodyEl.querySelector('#gwPrRevSubmit').onclick = async () => {
        const res = await _post('/api/git-wb/gh/pr-review', {
          number: num,
          event: bodyEl.querySelector('#gwPrRevEvent').value,
          body: bodyEl.querySelector('#gwPrRevBody').value,
        });
        if (res && res.ok) {
          toast(azuT('gw.insights.pr_review_sent', { num }, 'PR #{num} Review 已送出'));
          close();
        } else {
          toast((res && res.error) || azuT('gw.insights.pr_review_failed', '送出 Review 失敗'), true);
        }
      };
    });
  }

  const bpBtn = $('gwBranchProtBtn');
  const bpOut = $('gwBranchProtOut');
  if (bpBtn && bpOut) {
    bpBtn.addEventListener('click', async () => {
      const br = (typeof state !== 'undefined' && state.data && state.data.branch) || 'main';
      bpOut.style.display = 'block';
      bpOut.textContent = azuT('gw.insights.bp_loading', { branch: br }, '查詢分支保護中 ({branch})…');
      const r = await _post('/api/git-wb/gh/branch-protection', { branch: br });
      if (!r || !r.ok) {
        bpOut.innerHTML = `<span style="color:var(--err);">${esc((r && r.error) || azuT('common.shared.query_failed', '查詢失敗'))}</span>`;
        return;
      }
      if (!r.protected) {
        bpOut.innerHTML = `<span class="azu-pill warn">${esc(r.branch)}</span> ${esc(azuT('gw.insights.bp_not_protected', '目前未啟用分支保護規則。'))}`;
        return;
      }
      const rl = r.rules || {};
      bpOut.innerHTML = `<span class="azu-pill ok">${esc(r.branch)} ${esc(azuT('gw.insights.bp_protected_badge', '受保護'))}</span> · PR: ${esc(rl.require_pr ? azuT('gw.insights.bp_pr_required', { count: rl.approvals }, '必須 ({count} approvals)') : azuT('common.status.no', '否'))} · Force Push: ${esc(rl.allow_force_pushes ? azuT('gw.insights.bp_allowed', '允許') : azuT('gw.insights.bp_forbidden', '禁止'))} · Checks: ${esc((rl.status_checks || []).join(', ') || '—')}`;
    });
  }

  // ── 7. Multi-Terminal Custom Saved Snippets ────────────────────────────────
  const SNIP_KEY = 'azu_gw_term_snippets_v1';
  const snipWrap = $('gwTermCustomChips');
  const addSnipBtn = $('gwTermAddSnippetBtn');
  function loadSnips() {
    try { const arr = JSON.parse(localStorage.getItem(SNIP_KEY) || '[]'); return Array.isArray(arr) ? arr : []; } catch { return []; }
  }
  function saveSnips(arr) {
    try { localStorage.setItem(SNIP_KEY, JSON.stringify(arr.slice(0, 20))); } catch {}
  }
  function renderSnips() {
    if (!snipWrap) return;
    const arr = loadSnips();
    snipWrap.innerHTML = arr.map((cmd, idx) => `<span class="gw-snip-pill"><button type="button" class="gw-snip-run" data-idx="${idx}" title="${esc(cmd)}">${esc(cmd.length > 24 ? cmd.slice(0, 23) + '…' : cmd)}</button><button type="button" class="gw-snip-del" data-idx="${idx}" title="${esc(azuT('gw.insights.snip_remove_title', '移除收藏'))}" aria-label="${esc(azuT('gw.insights.snip_remove_title', '移除收藏'))}">${azuSvg("x", "11px", "×")}</button></span>`).join('');
    snipWrap.querySelectorAll('.gw-snip-run').forEach((b) => {
      b.onclick = () => {
        const cmd = loadSnips()[Number(b.getAttribute('data-idx'))];
        if (cmd && typeof runTermCommand === 'function') runTermCommand(cmd);
      };
    });
    snipWrap.querySelectorAll('.gw-snip-del').forEach((b) => {
      b.onclick = () => {
        const cur = loadSnips();
        cur.splice(Number(b.getAttribute('data-idx')), 1);
        saveSnips(cur);
        renderSnips();
      };
    });
  }
  if (addSnipBtn) {
    addSnipBtn.addEventListener('click', async () => {
      const cmd = await promptDialog(azuT('gw.insights.snip_add_prompt', '輸入要收藏的常用 Git / gh 指令（例如 git fetch --all --prune）：'), '');
      if (!cmd || !cmd.trim()) return;
      const cur = loadSnips();
      if (!cur.includes(cmd.trim())) cur.push(cmd.trim());
      saveSnips(cur);
      renderSnips();
      toast(azuT('gw.insights.snip_added', '已新增自訂常用指令'));
    });
    renderSnips();
  }

  // ── 8. Stepper Wizards: Safe Commit & Push, Signing Setup, Repo Cleanup ───
  async function openSafeCommitWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') { toast(azuT('gw.insights.wiz_not_loaded', '流程精靈元件尚未載入'), true); return; }
    if (window.gwEnsureFreshState) await window.gwEnsureFreshState();
    const files = (typeof state !== 'undefined' && state.data && Array.isArray(state.data.files)) ? state.data.files : [];
    const staged = files.filter((f) => f && f.staged);
    const risky = files.filter((f) => /(^|\/)(\.env(\..+)?|.*\.(pem|key|p12)|.*_ori\.[^/]+)$/i.test(String(f.path || '').replace(/\\/g, '/')));
    const curMsg = ($('commitMsgInp')?.value || '').trim();
    const defaultMsg = curMsg || `feat(${inferCommitScope()}): `;
    window.azuOpenStepperModal({
      id: 'gwSafeCommitWizBd',
      title: azuT('gw.insights.sc_title', '安全提交與推送精靈'),
      icon: 'sparkle',
      overallBadge: { text: risky.length ? azuT('gw.insights.sc_badge_risky', '發現提醒項目') : azuT('common.status.ready', '就緒'), cls: risky.length ? 'warn' : 'ok' },
      initialFocusStep: 'check',
      initialLog: azuT('gw.insights.sc_init_log', { total: files.length, staged: staged.length }, '[Safe Commit] 待變更檔案: {total} (已暫存: {staged})'),
      doneText: azuT('common.action.close', '關閉'),
      steps: [
        {
          id: 'check',
          label: azuT('gw.insights.sc_step_check_label', '變更與安全檢查'),
          title: azuT('gw.insights.sc_step_check_title', '變更與敏感檔檢查'),
          badge: azuT('gw.insights.sc_files_badge', { count: files.length }, '{count} 檔'),
          badgeCls: risky.length ? 'warn' : (staged.length ? 'ok' : ''),
          desc: azuT('gw.insights.sc_step_check_desc', '確認工作區變更並檢查是否誤含 .env、私鑰或 *_ori.* 原圖。'),
          bodyHtml: `
            <div id="gwScRiskBox" style="font-size:12px;margin-bottom:8px;">
              ${risky.length
                ? `<div style="color:var(--warn);">⚠ ${azuT('gw.insights.sc_risky_warn', '偵測到疑似敏感或原圖檔案')}：<code>${esc(risky.map((f) => f.path).join(', '))}</code></div>`
                : `<div style="color:var(--ok);">✓ ${azuT('gw.insights.sc_risky_ok', '未偵測到 .env、私鑰或 *_ori.* 原圖檔案。')}</div>`}
            </div>
            <div class="azu-row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" id="gwScStageAllBtn" class="azu-btn small">${esc(azuT('gw.insights.sc_stage_all_btn', '暫存全部 (git add -A)'))}</button>
              <button type="button" id="gwScNextMsgBtn" class="azu-btn small primary">${esc(azuT('gw.insights.sc_next_msg_btn', '下一步：撰寫訊息'))}</button>
            </div>
          `,
        },
        {
          id: 'msg',
          label: azuT('gw.insights.sc_step_msg_label', '提交訊息'),
          title: azuT('gw.insights.sc_step_msg_title', '撰寫 Conventional Commit 訊息'),
          badge: azuT('gw.insights.sc_badge_pending_confirm', '待確認'),
          bodyHtml: `
            <div class="azu-row" style="gap:4px;flex-wrap:wrap;margin-bottom:6px;">
              ${['feat', 'fix', 'refactor', 'docs', 'chore'].map((p) => `<button type="button" class="azu-btn xs mono" data-sc-cc="${p}">${p}:</button>`).join('')}
            </div>
            <textarea id="gwScMsgInp" class="azu-textarea mono" rows="3" style="width:100%;font-size:12px;">${esc(defaultMsg)}</textarea>
            <div class="azu-row" style="gap:6px;margin-top:8px;justify-content:flex-end;">
              <button type="button" id="gwScNextRunBtn" class="azu-btn small primary">${esc(azuT('gw.insights.sc_next_run_btn', '確認訊息並前往執行'))}</button>
            </div>
          `,
        },
        {
          id: 'exec',
          label: azuT('gw.insights.sc_step_exec_label', '提交與推送'),
          title: azuT('gw.insights.sc_step_exec_title', '執行 Commit → Pull → Push'),
          badge: azuT('common.shared.pending', '待執行'),
          bodyHtml: `
            <div class="azu-row" style="gap:12px;flex-wrap:wrap;font-size:12px;margin-bottom:8px;">
              <label class="azu-row" style="gap:5px;cursor:pointer;"><input type="checkbox" id="gwScAutoStageChk" ${staged.length ? '' : 'checked'} /><span>${esc(azuT('gw.insights.sc_opt_autostage', '若無暫存則自動 git add -A'))}</span></label>
              <label class="azu-row" style="gap:5px;cursor:pointer;"><input type="checkbox" id="gwScPullChk" checked /><span>${esc(azuT('gw.insights.sc_opt_pull', '推送前執行 git pull --ff-only'))}</span></label>
              <label class="azu-row" style="gap:5px;cursor:pointer;"><input type="checkbox" id="gwScPushChk" checked /><span>${esc(azuT('gw.insights.sc_opt_push', '提交後自動 Push'))}</span></label>
            </div>
            <button type="button" id="gwScExecBtn" class="azu-btn small primary">${esc(azuT('gw.insights.sc_exec_btn', '開始執行提交流程'))}</button>
          `,
        },
      ],
      onMount: (ctrl) => {
        const msgInp = ctrl.q('#gwScMsgInp');
        ctrl.q('#gwScStageAllBtn').onclick = async () => {
          ctrl.setTermState(azuT('gw.insights.sc_staging', '暫存中…'), 'warn');
          ctrl.appendLog('$ git add -A');
          try {
            const sr = await _post('/api/git-wb/stage', { stage_all: true });
            if (!sr || !sr.ok) throw new Error((sr && sr.error) || 'stage failed');
            ctrl.appendLog('OK: staged all changes');
            ctrl.setStepState('check', 'ok', azuT('common.shared.staged', '已暫存'), 'ok');
            ctrl.setTermState(azuT('common.shared.done', '完成'), 'ok');
            if (typeof refreshChangesOnly === 'function') refreshChangesOnly();
          } catch (e) {
            ctrl.appendLog('ERROR: ' + (e.message || 'stage failed'));
            ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'danger');
          }
        };
        ctrl.q('#gwScNextMsgBtn').onclick = () => {
          ctrl.setStepState('check', 'ok', azuT('gw.insights.sc_checked', '已檢查'), 'ok');
          ctrl.focusStep('msg', { scroll: true, expand: true });
          if (msgInp) msgInp.focus();
        };
        ctrl.backdrop.querySelectorAll('[data-sc-cc]').forEach((b) => {
          b.onclick = () => {
            if (!msgInp) return;
            msgInp.value = applyCcFormat(msgInp.value, b.getAttribute('data-sc-cc'), inferCommitScope());
            msgInp.focus();
          };
        });
        ctrl.q('#gwScNextRunBtn').onclick = () => {
          const v = (msgInp && msgInp.value || '').trim();
          if (!v) { toast(azuT('common.shared.please_enter_a_commit_message', '請輸入 Commit 訊息'), true); return; }
          if ($('commitMsgInp')) $('commitMsgInp').value = v;
          ctrl.setStepState('msg', 'ok', azuT('gw.insights.sc_confirmed', '已確認'), 'ok');
          ctrl.focusStep('exec', { scroll: true, expand: true });
        };
        ctrl.q('#gwScExecBtn').onclick = async () => {
          const btn = ctrl.q('#gwScExecBtn');
          const msg = (msgInp && msgInp.value || '').trim();
          if (!msg) { toast(azuT('common.shared.please_enter_a_commit_message', '請輸入 Commit 訊息'), true); ctrl.focusStep('msg', { scroll: true, expand: true }); return; }
          btn.disabled = true;
          ctrl.setTermState(azuT('common.shared.running', '執行中…'), 'warn');
          try {
            if (ctrl.q('#gwScAutoStageChk')?.checked) {
              ctrl.appendLog('$ git add -A');
              const sr = await _post('/api/git-wb/stage', { stage_all: true });
              if (!sr || !sr.ok) throw new Error((sr && sr.error) || 'stage failed');
            }
            ctrl.appendLog(`$ git commit -m ${JSON.stringify(msg)}`);
            const cr = await _post('/api/git-wb/commit', { message: msg });
            if (!cr || !cr.ok) throw new Error((cr && cr.error) || 'git commit failed');
            ctrl.appendLog(cr.output || cr.message || 'Commit OK');
            if (ctrl.q('#gwScPullChk')?.checked) {
              ctrl.appendLog('$ git pull --ff-only');
              const pr = await _post('/api/git-wb/pull', {});
              if (!pr || !pr.ok) throw new Error((pr && pr.error) || 'git pull failed');
              ctrl.appendLog(pr.output || pr.message || 'Pull OK');
            }
            if (ctrl.q('#gwScPushChk')?.checked) {
              ctrl.appendLog('$ git push');
              const psr = await _post('/api/git-wb/push', {});
              if (!psr || !psr.ok) throw new Error((psr && psr.error) || 'git push failed');
              ctrl.appendLog(psr.output || psr.message || 'Push OK');
            }
            ctrl.setStepState('exec', 'ok', azuT('common.shared.completed', '已完成'), 'ok');
            ctrl.setOverallBadge(azuT('common.shared.all_done', '全部完成'), 'ok');
            ctrl.setTermState(azuT('gw.insights.sc_success', '成功'), 'ok');
            toast(azuT('gw.insights.sc_toast_done', '安全提交流程已完成'));
            if ($('commitMsgInp')) $('commitMsgInp').value = '';
            if ($('refreshBtn')) $('refreshBtn').click();
          } catch (e) {
            ctrl.appendLog('ERROR: ' + (e.message || 'failed'));
            ctrl.setStepState('exec', 'err', azuT('common.shared.failed', '失敗'), 'danger');
            if (typeof window.gwHandleGitActionError === 'function') window.gwHandleGitActionError(e && e.message, { action: 'push' });
            ctrl.setOverallBadge(azuT('gw.insights.sc_aborted', '執行中斷'), 'danger');
            ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'danger');
            toast(e.message || azuT('gw.insights.sc_toast_failed', '提交流程失敗'), true);
            btn.disabled = false;
          }
        };
      },
    });
  }

  function openSigningSetupWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') { toast(azuT('gw.insights.wiz_not_loaded', '流程精靈元件尚未載入'), true); return; }
    window.azuOpenStepperModal({
      id: 'gwSignWizBd',
      title: azuT('gw.insights.sw_title', 'Commit 簽章設定精靈（SSH / GPG）'),
      icon: 'sparkle',
      overallBadge: { text: azuT('common.shared.checking', '檢查中'), cls: '' },
      initialFocusStep: 'detect',
      initialLog: '[Signing] Probing ~/.ssh/*.pub and local git config...',
      doneText: azuT('common.action.close', '關閉'),
      steps: [
        {
          id: 'detect',
          label: azuT('gw.insights.sw_step_detect_label', '偵測金鑰'),
          title: azuT('gw.insights.sw_step_detect_title', '偵測本機 SSH 公鑰'),
          badge: azuT('gw.insights.sw_scanning', '掃描中'),
          bodyHtml: `<div id="gwSwKeyList" style="font-size:12px;color:var(--muted);">${esc(azuT('gw.insights.sw_detecting_keys', '正在偵測本機金鑰…'))}</div>`,
        },
        {
          id: 'config',
          label: azuT('gw.insights.sw_step_config_label', '寫入設定'),
          title: azuT('gw.insights.sw_step_config_title', '寫入本機 Git 簽章設定'),
          badge: azuT('gw.insights.sw_pending_write', '待寫入'),
          bodyHtml: `
            <div class="azu-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px;">
              <select id="gwSwFmtSel" class="azu-select" style="width:130px;font-size:12px;">
                <option value="ssh">${esc(azuT('gw.insights.sw_opt_ssh', 'SSH 簽章'))}</option>
                <option value="openpgp">GPG (OpenPGP)</option>
              </select>
              <input id="gwSwKeyInp" class="azu-input mono" style="flex:1;min-width:180px;font-size:12px;" placeholder="~/.ssh/id_ed25519.pub" />
            </div>
            <button type="button" id="gwSwSaveBtn" class="azu-btn small primary">${esc(azuT('gw.insights.sw_save_btn', '啟用並寫入本機設定'))}</button>
          `,
        },
        {
          id: 'github',
          label: azuT('gw.insights.sw_step_gh_label', 'GitHub 驗證'),
          title: azuT('gw.insights.sw_step_gh_title', '上傳 Signing Key 至 GitHub'),
          badge: azuT('gw.insights.sw_guide_badge', '指引'),
          bodyHtml: `
            <div style="font-size:12px;color:var(--muted);margin-bottom:6px;">${esc(azuT('gw.insights.sw_gh_hint', '若尚未將此公鑰加入 GitHub「Signing Keys」，請執行以下指令或前往 GitHub 設定頁新增：'))}</div>
            <pre id="gwSwGhCmd" class="mono" style="margin:0 0 8px;padding:8px;background:var(--bg);border:1px solid var(--border);border-radius:6px;font-size:11px;white-space:pre-wrap;"></pre>
            <div class="azu-row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" id="gwSwCopyCmdBtn" class="azu-btn xs">${esc(azuT('gw.insights.sw_copy_gh_btn', '複製 gh 指令'))}</button>
              <a class="azu-btn xs" href="https://github.com/settings/ssh/new" target="_blank" rel="noopener noreferrer">${esc(azuT('gw.insights.sw_open_gh_btn', '開啟 GitHub SSH 設定'))}</a>
              <button type="button" id="gwSwVerifyBtn" class="azu-btn xs primary">${esc(azuT('gw.insights.sw_verify_btn', '重新驗證狀態'))}</button>
            </div>
          `,
        },
      ],
      onMount: async (ctrl) => {
        const keyListEl = ctrl.q('#gwSwKeyList');
        const fmtSel = ctrl.q('#gwSwFmtSel');
        const keyInp = ctrl.q('#gwSwKeyInp');
        const cmdEl = ctrl.q('#gwSwGhCmd');
        const updateCmd = () => {
          const k = (keyInp && keyInp.value || '~/.ssh/id_ed25519.pub').trim();
          if (cmdEl) cmdEl.textContent = `gh ssh-key add "${k}" --type signing --title "AzuWorkflows Signing"`;
        };
        const probe = async () => {
          try {
            const r = await _post('/api/git-wb/signing-status', {});
            const keys = (r && Array.isArray(r.ssh_pub_keys)) ? r.ssh_pub_keys : [];
            ctrl.appendLog(`enabled=${r.enabled} format=${r.format || 'unset'} ssh_pub_keys=${keys.length}`);
            if (fmtSel) fmtSel.value = r.format === 'openpgp' ? 'openpgp' : 'ssh';
            if (keyInp) keyInp.value = r.signing_key || keys[0] || '';
            updateCmd();
            if (keys.length) {
              keyListEl.innerHTML = keys.map((k) => `<button type="button" class="azu-btn xs mono" style="margin:2px 4px 2px 0;" data-sw-pick="${esc(k)}">${esc(k)}</button>`).join('');
              keyListEl.querySelectorAll('[data-sw-pick]').forEach((b) => {
                b.onclick = () => {
                  if (keyInp) keyInp.value = b.getAttribute('data-sw-pick') || '';
                  if (fmtSel) fmtSel.value = 'ssh';
                  updateCmd();
                  ctrl.focusStep('config', { scroll: true, expand: true });
                };
              });
              ctrl.setStepState('detect', 'ok', azuT('gw.insights.sw_keys_count', { count: keys.length }, '{count} 把金鑰'), 'ok');
            } else {
              keyListEl.innerHTML = `<div style="color:var(--warn);margin-bottom:6px;">${esc(azuT('gw.insights.sw_no_ssh_keys', '未在 ~/.ssh/ 找到 .pub 公鑰，可先於終端機執行：'))}</div><code class="mono">ssh-keygen -t ed25519 -C "your_email@example.com"</code>`;
              ctrl.setStepState('detect', '', azuT('gw.insights.sw_not_detected', '未偵測到'), 'warn');
            }
            ctrl.setOverallBadge(r.enabled ? azuT('gw.insights.sw_enabled', '已啟用') : azuT('common.shared.not_configured', '待設定'), r.enabled ? 'ok' : '');
          } catch (e) {
            ctrl.appendLog('ERROR: ' + (e.message || 'probe failed'));
          }
        };
        if (keyInp) keyInp.addEventListener('input', updateCmd);
        ctrl.q('#gwSwSaveBtn').onclick = async () => {
          const fmt = fmtSel ? fmtSel.value : 'ssh';
          const key = (keyInp && keyInp.value || '').trim();
          ctrl.appendLog(`$ git config commit.gpgsign true && gpg.format=${fmt}`);
          const r = await _post('/api/git-wb/signing-set', { enabled: true, format: fmt, signing_key: key });
          if (r && r.ok) {
            ctrl.appendLog('OK: local signing config updated');
            ctrl.setStepState('config', 'ok', azuT('gw.insights.sw_written', '已寫入'), 'ok');
            ctrl.focusStep('github', { scroll: true, expand: true });
            loadSigningStatus();
          } else {
            ctrl.appendLog('ERROR: ' + ((r && r.error) || 'failed'));
            ctrl.setStepState('config', 'err', azuT('common.shared.failed', '失敗'), 'danger');
          }
        };
        ctrl.q('#gwSwCopyCmdBtn').onclick = () => {
          const txt = cmdEl ? cmdEl.textContent : '';
          if (window.azuCopyTextWithToast) window.azuCopyTextWithToast(txt, azuT('gw.insights.sw_copied_gh', '已複製 gh 指令'));
        };
        ctrl.q('#gwSwVerifyBtn').onclick = async () => {
          await probe();
          await loadSigningStatus();
          ctrl.setStepState('github', 'ok', azuT('gw.insights.sw_verified', '已驗證'), 'ok');
          toast(azuT('gw.insights.sw_verified_toast', '已更新簽章驗證狀態'));
        };
        await probe();
      },
    });
  }

  function openRepoCleanupWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') { toast(azuT('gw.insights.wiz_not_loaded', '流程精靈元件尚未載入'), true); return; }
    let beforeBytes = 0;
    let beforeBlobs = 0;
    window.azuOpenStepperModal({
      id: 'gwCleanupWizBd',
      title: azuT('gw.insights.cw_title', '.git 倉庫健檢與瘦身精靈'),
      icon: 'sparkle',
      overallBadge: { text: azuT('common.status.ready', '就緒'), cls: '' },
      initialFocusStep: 'scan',
      initialLog: '[Cleanup] Ready to inspect .git object store.',
      doneText: azuT('common.action.close', '關閉'),
      steps: [
        {
          id: 'scan',
          label: azuT('gw.insights.cw_step_scan_label', '掃描大檔'),
          title: azuT('gw.insights.cw_step_scan_title', '掃描 .git 歷史大檔 Top 20'),
          badge: azuT('common.shared.to_scan', '待掃描'),
          bodyHtml: `
            <div id="gwCwScanRes" style="font-size:12px;color:var(--muted);margin-bottom:8px;">${esc(azuT('gw.insights.cw_scan_desc', '先取得物件總數與前 20 大歷史檔案作為清理前基準。'))}</div>
            <button type="button" id="gwCwScanBtn" class="azu-btn small primary">${esc(azuT('gw.insights.cw_scan_btn', '開始串流掃描'))}</button>
          `,
        },
        {
          id: 'fsck',
          label: azuT('gw.insights.cw_step_fsck_label', '完整性檢查'),
          title: azuT('gw.insights.cw_step_fsck_title', '執行 git fsck --no-dangling'),
          badge: azuT('common.shared.to_check', '待檢查'),
          bodyHtml: `
            <div id="gwCwFsckRes" style="font-size:12px;color:var(--muted);margin-bottom:8px;">${esc(azuT('gw.insights.cw_fsck_desc', '驗證物件庫完整性，確認沒有損壞的 Git 物件。'))}</div>
            <button type="button" id="gwCwFsckBtn" class="azu-btn small primary">${esc(azuT('gw.insights.cw_fsck_btn', '執行 git fsck'))}</button>
          `,
        },
        {
          id: 'gc',
          label: azuT('gw.insights.cw_step_gc_label', '壓縮回收'),
          title: azuT('gw.insights.cw_step_gc_title', '執行 git gc --prune=now 並比較體積'),
          badge: azuT('common.shared.pending', '待執行'),
          bodyHtml: `
            <div id="gwCwGcRes" style="font-size:12px;color:var(--muted);margin-bottom:8px;">${esc(azuT('gw.insights.cw_gc_desc', '打包鬆散物件、清理不可達殘留並比對清理前後統計。'))}</div>
            <button type="button" id="gwCwGcBtn" class="azu-btn small primary">${esc(azuT('gw.insights.cw_gc_btn', '執行 git gc 並比對'))}</button>
          `,
        },
      ],
      onMount: (ctrl) => {
        ctrl.q('#gwCwScanBtn').onclick = async () => {
          ctrl.setTermState(azuT('common.shared.scanning', '掃描中…'), 'warn');
          ctrl.appendLog('$ git rev-list --objects --all | git cat-file --batch-check');
          const r = await _post('/api/git-wb/large-objects', { top_n: 20 });
          if (r && r.ok) {
            beforeBytes = Number(r.total_bytes || 0);
            beforeBlobs = Number(r.total_blobs || 0);
            const top5 = (r.items || []).slice(0, 5).map((it) => `${_fmtBytes(it.size)}  ${it.path}`).join('\n');
            ctrl.appendLog(`Total blobs: ${beforeBlobs}, size: ${_fmtBytes(beforeBytes)}`);
            if (top5) ctrl.appendLog(top5);
            ctrl.q('#gwCwScanRes').innerHTML = `${esc(azuT('gw.insights.large_total_blobs', '物件總數'))}：<strong>${beforeBlobs}</strong> · ${esc(azuT('gw.insights.large_total_size', '估算總體積'))}：<strong>${esc(_fmtBytes(beforeBytes))}</strong>`;
            ctrl.setStepState('scan', 'ok', _fmtBytes(beforeBytes), 'ok');
            ctrl.setTermState(azuT('common.shared.done', '完成'), 'ok');
            ctrl.focusStep('fsck', { scroll: true, expand: true });
          } else {
            ctrl.appendLog('ERROR: ' + ((r && r.error) || 'scan failed'));
            ctrl.setStepState('scan', 'err', azuT('common.shared.failed', '失敗'), 'danger');
            ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'danger');
          }
        };
        ctrl.q('#gwCwFsckBtn').onclick = async () => {
          ctrl.setTermState(azuT('common.shared.checking_2', '檢查中…'), 'warn');
          ctrl.appendLog('$ git fsck --no-dangling');
          const r = await _post('/api/git-wb/maintain', { action: 'fsck' });
          if (r && r.ok) {
            ctrl.appendLog(r.output || 'fsck OK');
            ctrl.q('#gwCwFsckRes').innerHTML = `<span style="color:var(--ok);">✓ ${esc(azuT('gw.insights.cw_fsck_passed', 'git fsck 檢查通過'))}</span>`;
            ctrl.setStepState('fsck', 'ok', azuT('common.shared.passed', '通過'), 'ok');
            ctrl.setTermState(azuT('common.shared.done', '完成'), 'ok');
            ctrl.focusStep('gc', { scroll: true, expand: true });
          } else {
            ctrl.appendLog('ERROR: ' + ((r && r.error) || 'fsck failed'));
            ctrl.setStepState('fsck', 'err', azuT('gw.insights.cw_abnormal', '異常'), 'danger');
            ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'danger');
          }
        };
        ctrl.q('#gwCwGcBtn').onclick = async () => {
          ctrl.setTermState(azuT('gw.insights.cw_pruning', '回收中…'), 'warn');
          ctrl.appendLog('$ git gc --prune=now');
          const r = await _post('/api/git-wb/maintain', { action: 'gc' });
          if (r && r.ok) {
            ctrl.appendLog(r.output || 'gc OK');
            const after = await _post('/api/git-wb/large-objects', { top_n: 20 });
            const afterBytes = after && after.ok ? Number(after.total_bytes || 0) : beforeBytes;
            const afterBlobs = after && after.ok ? Number(after.total_blobs || 0) : beforeBlobs;
            const saved = Math.max(0, beforeBytes - afterBytes);
            ctrl.appendLog(`After gc: blobs=${afterBlobs}, size=${_fmtBytes(afterBytes)}, saved=${_fmtBytes(saved)}`);
            ctrl.q('#gwCwGcRes').innerHTML = `<span style="color:var(--ok);">✓ ${esc(azuT('gw.insights.cw_gc_done', '壓縮回收完成'))}</span> · ${esc(azuT('gw.insights.cw_current_blobs', '目前物件數'))}：<strong>${afterBlobs}</strong>（${esc(_fmtBytes(afterBytes))}）`;
            ctrl.setStepState('gc', 'ok', azuT('common.shared.completed', '已完成'), 'ok');
            ctrl.setOverallBadge(azuT('gw.insights.cw_maint_done', '維護完成'), 'ok');
            ctrl.setTermState(azuT('common.shared.done', '完成'), 'ok');
            toast(azuT('gw.insights.cw_toast_done', '倉庫健檢與瘦身完成'));
          } else {
            ctrl.appendLog('ERROR: ' + ((r && r.error) || 'gc failed'));
            ctrl.setStepState('gc', 'err', azuT('common.shared.failed', '失敗'), 'danger');
            ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'danger');
          }
        };
      },
    });
  }

  $('gwSafeCommitWizBtn')?.addEventListener('click', openSafeCommitWizard);
  $('advSignWizBtn')?.addEventListener('click', openSigningSetupWizard);
  $('advMaintWizBtn')?.addEventListener('click', openRepoCleanupWizard);
})();
