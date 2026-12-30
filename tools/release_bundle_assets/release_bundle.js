(() => {
  const $ = (id) => document.getElementById(id);
  const esc = window.azuEsc || ((s) => String(s ?? ''));
  let lastPreview = null;
  let lastBuild = null;
  let lastRepoDir = '';
  let tagTouched = false;

  const fmtBytes = (n) => (window.azuFmtSize ? window.azuFmtSize(Number(n || 0)) : String(n || 0) + ' B');

  function withBtnBusy(btn, busyText, fn) {
    return window.azuWithBtnBusy(btn, busyText, fn);
  }

  function parseLines(text) {
    return String(text || '').split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  }

  function readFormConfig() {
    return {
      zip_name: ($('zipNameInput').value || '{repo}-{tag}.zip').trim(),
      wrap_root_dir: $('chkWrapRoot').checked,
      sha256: $('chkSha256').checked,
      version_json: $('chkVerJson').checked,
      include_paths: parseLines($('includeInput').value),
      exclude_globs: parseLines($('excludeInput').value),
    };
  }

  let _diskConfigJson = '';
  function applyConfigToForm(cfg) {
    try { _diskConfigJson = JSON.stringify(cfg || {}, null, 2) + '\n'; } catch { _diskConfigJson = ''; }
    if (!cfg) return;
    $('zipNameInput').value = cfg.zip_name || '{repo}-{tag}.zip';
    $('chkWrapRoot').checked = cfg.wrap_root_dir !== false;
    $('chkSha256').checked = cfg.sha256 !== false;
    $('chkVerJson').checked = !!cfg.version_json;
    $('includeInput').value = (cfg.include_paths || []).join('\n');
    $('excludeInput').value = (cfg.exclude_globs || []).join('\n');
    syncPresetChips();
  }

  function syncPresetChips() {
    const ex = new Set(parseLines($('excludeInput').value));
    document.querySelectorAll('#presetBar .rb-preset').forEach(btn => {
      btn.classList.toggle('active', ex.has(btn.dataset.pat));
    });
  }

  function renderFileList(elId, files, filterVal, totalCount, hintElId) {
    const sample = files || [];
    const hintEl = hintElId ? $(hintElId) : null;
    if (hintEl) {
      const tot = Number(totalCount || sample.length);
      if (tot > sample.length) {
        hintEl.style.display = '';
        hintEl.textContent = azuT('bundle.showing_first_of_items_filtering_app', { p1: sample.length, p2: tot }, '僅顯示前 {p1} 筆樣本（共 {p2} 筆），篩選範圍限於目前樣本。');
      } else {
        hintEl.style.display = 'none';
      }
    }
    const q = String(filterVal || '').trim().toLowerCase();
    const list = sample.filter(p => !q || p.toLowerCase().includes(q));
    $(elId).innerHTML = list.length
      ? list.map(p => `<div>${esc(p)}</div>`).join('')
      : '<div class="rb-muted">' + azuT('bundle.no_matching_files', '沒有符合條件的檔案。') + '</div>';
  }

  function renderPreview(data) {
    lastPreview = data;
    $('stInc').textContent = String(data.included_count ?? 0);
    $('stExc').textContent = String(data.excluded_count ?? 0);
    const rawBytes = Number(data.total_bytes || 0);
    const stSizeEl = $('stSize');
    stSizeEl.textContent = fmtBytes(rawBytes);
    if (rawBytes >= 100 * 1024 * 1024) {
      stSizeEl.style.color = 'var(--err)';
      stSizeEl.title = azuT('bundle.raw_size_exceeds_100_mb_consider_exc', '原始大小超過 100 MB，建議排除大型素材再打包');
    } else if (rawBytes >= 25 * 1024 * 1024) {
      stSizeEl.style.color = 'var(--warn)';
      stSizeEl.title = azuT('bundle.raw_size_exceeds_25_mb_check_for_une', '原始大小超過 25 MB，請確認是否有未排除的暫存或媒體檔');
    } else {
      stSizeEl.style.color = 'var(--ok)';
      stSizeEl.title = azuT('bundle.bundle_size_is_healthy', '大小適中');
    }
    $('stZip').textContent = data.zip_name || '-';

    const total = Math.max(1, Number(data.total_bytes || 0));
    const fRows = (data.folder_breakdown || []).map(row => {
      const pct = ((row.bytes / total) * 100).toFixed(1) + '%';
      return `<tr><td class="rb-mono">${esc(row.folder)}</td><td>${row.files}</td><td>${fmtBytes(row.bytes)}</td><td>${pct}</td></tr>`;
    }).join('');
    $('tabFolders').innerHTML = fRows
      ? `<table class="azu-table rb-table"><thead><tr><th>${azuT('bundle.folder', '資料夾')}</th><th>${azuT('bundle.files', '檔案數')}</th><th>${azuT('common.shared.size', '大小')}</th><th>${azuT('bundle.share', '佔比')}</th></tr></thead><tbody>${fRows}</tbody></table>`
      : '<p class="rb-muted">' + azuT('bundle.no_included_files_to_analyze', '尚無可分析的收錄檔案。') + '</p>';

    const lRows = (data.largest_files || []).map(row =>
      `<tr><td class="rb-mono">${esc(row.path)}</td><td>${fmtBytes(row.bytes)}</td></tr>`
    ).join('');
    $('tabLargest').innerHTML = lRows
      ? `<table class="azu-table rb-table"><thead><tr><th>${azuT('common.shared.file_path', '檔案路徑')}</th><th>${azuT('common.shared.size', '大小')}</th></tr></thead><tbody>${lRows}</tbody></table>`
      : '<p class="rb-muted">' + azuT('bundle.no_data', '尚無資料。') + '</p>';
    if (window.azuBindDomTableSort) {
      $('tabFolders').querySelectorAll('table').forEach(window.azuBindDomTableSort);
      $('tabLargest').querySelectorAll('table').forEach(window.azuBindDomTableSort);
    }

    renderFileList('listInc', data.included_sample, $('filterInc').value, data.included_count, 'incSampleHint');
    renderFileList('listExc', data.excluded_sample, $('filterExc').value, data.excluded_count, 'excSampleHint');
  }

  async function runPreview(useFormConfig) {
    const target_dir = $('targetInput').value.trim();
    if (!target_dir) return;
    const repoChanged = lastRepoDir !== target_dir;
    if (repoChanged) {
      lastRepoDir = target_dir;
      tagTouched = false;
      lastBuild = null;
      if ($('buildResultBox')) $('buildResultBox').style.display = 'none';
    }
    const payload = { target_dir, version_tag: tagTouched ? $('versionTagInput').value.trim() : '' };
    if (useFormConfig) payload.config = readFormConfig();
    try {
      const res = await window.azuApiJson('/api/release-bundle/preview', payload);
      if (!useFormConfig) applyConfigToForm(res.config);
      if ((repoChanged || !tagTouched) && res.suggested_tag) {
        $('versionTagInput').value = res.suggested_tag;
      }
      const _ctx = res.context || {};
      const _tags = Array.isArray(_ctx.local_tags) ? _ctx.local_tags : [];
      const _branches = Array.isArray(_ctx.local_branches) ? _ctx.local_branches : [];
      if (typeof window.azuSyncDatalist === 'function') {
        window.azuSyncDatalist('versionTagInput', 'rbVersionTagList', [res.suggested_tag, ..._tags], { max: 60 });
        window.azuSyncDatalist('archRefInput', 'rbArchRefList', ['HEAD', _ctx.branch, ..._branches, ..._tags], { max: 80 });
      }
      renderPreview(res);
    } catch (err) {
      window.azuToast(err.message || azuT('bundle.preview_failed', '預覽失敗'), true);
    }
  }

  async function saveConfig() {
    const target_dir = $('targetInput').value.trim();
    if (!target_dir) return;
    const cfg = readFormConfig();
    const nextJson = JSON.stringify(cfg, null, 2) + '\n';
    const doWrite = async () => {
      await withBtnBusy($('btnSaveCfg'), '', async () => {
        try {
          await window.azuApiJson('/api/release-bundle/save-config', { target_dir, config: cfg });
          _diskConfigJson = nextJson;
          window.azuToast(azuT('bundle.saved_release_bundle_json', '已儲存 .release_bundle.json'));
        } catch (err) {
          window.azuToast(err.message || azuT('common.shared.save_failed', '儲存失敗'), true);
        }
      });
    };
    if (window.AzuSaveGuard && typeof window.AzuSaveGuard.confirmAndSave === 'function') {
      await window.AzuSaveGuard.confirmAndSave({
        title: azuT('bundle.diff_preview_before_saving_release_b', '儲存 .release_bundle.json 前差異比對'),
        files: [{ rel_path: '.release_bundle.json', old_text: _diskConfigJson, new_text: nextJson }],
        confirmLabel: azuT('bundle.confirm_save', '確認儲存設定'),
        emptyMessage: azuT('bundle.settings_match_the_file_on_disk_no_c', '設定與磁碟內容完全一致，無須儲存'),
        onEmpty: (m) => window.azuToast(m),
        onConfirm: doWrite,
      });
    } else {
      await doWrite();
    }
  }

  function renderBuildResultBox(res, target_dir) {
    const box = $('buildResultBox');
    if (!box) return;
    const ratioTxt = res.raw_bytes > 0
      ? azuT('bundle.original_compressed_saved_file_s', { p1: fmtBytes(res.raw_bytes), p2: fmtBytes(res.size_bytes), p3: res.compression_saved_pct ?? 0, p4: (res.files || []).length }, '（原始 {p1} → 壓縮後 {p2}，節省 {p3}%，共 {p4} 檔）')
      : azuT('bundle.file_s', { p1: fmtBytes(res.size_bytes), p2: (res.files || []).length }, '（{p1}，{p2} 個檔案）');
    const dlUrl = `/api/release-bundle/download?target_dir=${encodeURIComponent(target_dir)}&file=${encodeURIComponent(res.zip_path || '')}`;
    const shaPreview = (res.sha256_text || '').trim();
    box.style.display = 'block';
    box.innerHTML = `
      <div class="azu-zone is-ok"><div class="azu-zone-body">
        <div style="font-weight:600;margin-bottom:6px;">${azuT('bundle.release_bundle_built', '壓縮包建立完成')}</div>
        <div class="rb-mono">ZIP：${esc(res.zip_path)}${esc(ratioTxt)}</div>
        ${res.sha256_path ? `<div class="rb-mono" style="margin-top:4px;">SHA256：${esc(res.sha256_path)}</div>` : ''}
        ${shaPreview ? `<pre class="rb-mono" style="margin:6px 0 0;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:var(--bg);overflow:auto;max-height:72px;">${esc(shaPreview)}</pre>` : ''}
        <div class="rb-row" style="margin-top:10px;">
          <a class="azu-btn small" href="${esc(dlUrl)}" download style="text-decoration:none;"><span data-svg="download"></span><span>${azuT('bundle.download_zip', '下載 ZIP')}</span></a>
          <button type="button" class="azu-btn small" id="btnOpenOutDir"><span data-svg="folder"></span><span>${azuT('bundle.open_output_folder', '開啟輸出資料夾')}</span></button>
          ${shaPreview ? `<button type="button" class="azu-btn small" id="btnCopySha"><span data-svg="copy"></span><span>${azuT('bundle.copy_hash', '複製雜湊')}</span></button>` : ''}
          <button type="button" class="azu-btn small" id="btnResHandoff"><span data-svg="externalLink"></span><span>${azuT('bundle.cross_tool_handoff', '跨工具接續')}</span></button>
          <button type="button" class="azu-btn small primary" id="btnResWizard"><span data-svg="sparkle"></span><span>${azuT('bundle.open_release_wizard', '前往發版精靈')}</span></button>
        </div>
      </div></div>
    `;
    if (window.azuHydrateSvgs) window.azuHydrateSvgs(box);
    if ($('btnOpenOutDir')) $('btnOpenOutDir').onclick = () => withBtnBusy($('btnOpenOutDir'), '', async () => {
      try {
        await window.azuApiJson('/api/release-bundle/open-dir', { target_dir, out_dir: $('outDirInput').value.trim() || 'dist' });
      } catch (err) { window.azuToast(err.message || azuT('bundle.failed_to_open_folder', '無法開啟資料夾'), true); }
    });
    if ($('btnCopySha')) $('btnCopySha').onclick = () => {
      if (typeof window.azuCopyTextWithToast === 'function') {
        window.azuCopyTextWithToast(shaPreview, azuT('bundle.copied_sha_256_hash', '已複製 SHA-256 雜湊'), azuT('common.shared.copy_failed', '複製失敗'));
      }
    };
    if ($('btnResWizard')) $('btnResWizard').onclick = () => openReleaseBundleWizard();
    if ($('btnResHandoff')) $('btnResHandoff').onclick = () => openReleaseHandoff(target_dir, res.zip_path || '');
  }

  async function buildBundle() {
    const target_dir = $('targetInput').value.trim();
    if (!target_dir) return;
    await withBtnBusy($('btnBuild'), azuT('bundle.bundling', '打包中…'), async () => {
      try {
        const res = await window.azuApiJson('/api/release-bundle/build', {
          target_dir,
          config: readFormConfig(),
          version_tag: $('versionTagInput').value.trim(),
          out_dir: $('outDirInput').value.trim() || 'dist',
          merge_sha256: $('chkMergeSha').checked,
        });
        lastBuild = res;
        renderBuildResultBox(res, target_dir);
        window.azuToast(azuT('bundle.release_bundle_created', '已建立發版壓縮包'));
        if (typeof window.azuNotifyDone === 'function') window.azuNotifyDone(azuT('bundle.release_bundle_build_completed', 'Release Bundle 建置完成'), (res && res.zip_name) || azuT('bundle.release_bundle_created', '已建立發版壓縮包'));
      } catch (err) {
        window.azuToast(err.message || azuT('bundle.build_failed', '建立失敗'), true);
      }
    });
  }

  function openReleaseBundleWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      window.azuToast(azuT('bundle.wizard_component_not_loaded_yet', '精靈元件尚未載入'), true);
      return;
    }
    const target_dir = $('targetInput').value.trim();
    if (!target_dir) { window.azuToast(azuT('bundle.please_specify_a_target_repository_p', '請先指定目標專案路徑'), true); return; }
    const initTag = ($('versionTagInput').value || 'v1.0.0').trim();
    const initOutDir = ($('outDirInput').value || 'dist').trim() || 'dist';
    let wizBuild = lastBuild;
    let wizCtx = (lastPreview && lastPreview.context) || {};

    window.azuOpenStepperModal({
      id: 'rbReleaseWizardBackdrop',
      title: azuT('bundle.one_click_bundle_release_wizard', '一鍵打包並發佈 Release 精靈'),
      icon: 'download',
      overallBadge: { text: initTag, cls: '' },
      headerActionsHtml: '<button type="button" id="rbWizOneClickBtn" class="azu-btn small primary">' + azuT('bundle.run_steps_1_4', '一鍵執行 1→4') + '</button>',
      splitKey: 'rb_release_wiz_left',
      rightExtraTab: { id: 'preflight', label: azuT('bundle.preflight_size_preview', '檢查與體積預覽'), badge: '0', position: 'first', defaultActive: true },
      initialFocusStep: '1',
      initialLog: azuT('bundle.target_project_nversion_tag_nclick_s', { p1: target_dir, p2: initTag }, '目標專案：{p1}\n版本標籤：{p2}\n點擊步驟 1 執行發版前檢查，或點擊右上角「一鍵執行 1→4」。'),
      footHint: azuT('bundle.switch_between_preflight_size_previe', '執行過程可於右側切換「檢查與體積預覽」與「即時終端輸出」。'),
      steps: [
        {
          id: '1',
          label: azuT('bundle.preflight', '發版前檢查'),
          title: azuT('bundle.security_repo_guard_working_tree_che', '安全性（Repo Guard）與工作區檢查'),
          state: '',
          badge: azuT('common.shared.to_check', '待檢查'),
          desc: azuT('bundle.scan_for_secrets_env_or_temp_files_a', '掃描是否誤含私鑰／.env／暫存檔，並檢查 Git 工作區是否有未提交變更。'),
          bodyHtml: `<button type="button" id="rbWizStep1Btn" class="azu-btn small primary">${azuT('bundle.run_preflight_check', '執行發版前檢查')}</button>`,
        },
        {
          id: '2',
          label: azuT('bundle.build_bundle', '建立壓縮包'),
          title: azuT('bundle.build_release_zip_sha256sums_txt', '建立發版 ZIP 與 SHA256SUMS.txt'),
          state: wizBuild ? 'ok' : '',
          badge: wizBuild ? wizBuild.zip_name : azuT('bundle.pending', '待打包'),
          badgeCls: wizBuild ? 'ok' : '',
          desc: azuT('bundle.outputs_to_with_automatic_compressio', { p1: initOutDir }, '輸出至 {p1}/，自動計算壓縮率與 SHA-256 雜湊。'),
          bodyHtml: `<button type="button" id="rbWizStep2Btn" class="azu-btn small primary">${azuT('bundle.build_zip_now', '立即打包 ZIP')}</button>`,
        },
        {
          id: '3',
          label: azuT('bundle.confirm_tag', '確認 Tag'),
          title: azuT('bundle.create_and_push_git_tag_to_remote', '建立並推送 Git Tag 至遠端'),
          state: '',
          badge: azuT('bundle.to_confirm', '待確認'),
          desc: azuT('bundle.creates_an_annotated_tag_locally_if', '若本機尚無此版本 Tag 會自動建立 Annotated Tag 並推送至 origin。'),
          bodyHtml: [
            `<input id="rbWizTagInp" class="azu-input mono" value="${esc(initTag)}" placeholder="${azuT('bundle.version_tag_e_g_v1_0_0', '版本標籤（如 v1.0.0）')}" />`,
            `<button type="button" id="rbWizStep3Btn" class="azu-btn small primary">${azuT('bundle.confirm_push_tag', '確認並推送 Tag')}</button>`,
          ].join(''),
        },
        {
          id: '4',
          label: azuT('bundle.upload_release', '上傳 Release'),
          title: azuT('bundle.create_github_draft_release_with_ass', '建立 GitHub Draft Release 並附帶資產'),
          state: '',
          badge: azuT('bundle.pending_2', '待上傳'),
          desc: azuT('bundle.auto_loads_matching_logs_changelog_e', '自動帶入對應版本 logs/ 更新日誌，可編輯標題、說明與 Pre-release。'),
          bodyHtml: [
            `<input id="rbWizTitleInp" class="azu-input" value="${esc(initTag)}" placeholder="${azuT('bundle.release_title', 'Release 標題')}" />`,
            `<textarea id="rbWizNotesInp" class="azu-textarea" rows="4" placeholder="${azuT('bundle.release_notes_leave_blank_to_auto_ge', 'Release Notes（留空將由 GitHub 自動產生）')}">${esc(wizCtx.suggested_notes || '')}</textarea>`,
            `<label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;"><input id="rbWizPreChk" type="checkbox" /><span>${azuT('bundle.mark_as_pre_release', '標記為 Pre-release')}</span></label>`,
            `<button type="button" id="rbWizStep4Btn" class="azu-btn small primary">${azuT('bundle.upload_create_draft_release', '上傳並建立 Draft Release')}</button>`,
          ].join(''),
        },
      ],
      onMount: (ctl) => {
        const q = (id) => ctl.backdrop.querySelector('#' + id);
        const renderPreflightPane = (pf) => {
          const extraPane = typeof ctl.getExtraPane === 'function' ? ctl.getExtraPane() : ctl.extraBody;
          if (!extraPane) return;
          const g = pf.guard || { errors: 0, warnings: 0, findings: [] };
          const ta = pf.text_audit || { errors: 0, warnings: 0, scanned: 0 };
          const sa = pf.svg_audit || { available: false, missing: 0, inline: 0, unused: 0 };
          const ctx = pf.context || {};
          const prev = pf.preview || {};
          const warnTotal = Number(g.errors || 0) + Number(g.warnings || 0) + Number(ta.errors || 0) + Number(sa.missing || 0) + Number(sa.inline || 0) + (ctx.dirty_files > 0 ? 1 : 0);
          ctl.setExtraBadge(String(warnTotal));
          const findingsHtml = (g.findings || []).length
            ? g.findings.map(f => `<div style="padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px;">
                <span class="azu-pill ${f.severity === 'error' ? 'warn' : ''}" style="font-size:10px;">${esc(f.severity || 'info')}</span>
                <code class="mono" style="margin-left:4px;">${esc(f.path || '')}</code>
                <div style="color:var(--muted);margin-top:2px;">${esc(f.message || f.rule || '')}</div>
              </div>`).join('')
            : '<div class="rb-muted">' + azuT('bundle.repo_guard_found_no_secrets_or_polic', 'Repo Guard 未發現敏感檔或違規項目。') + '</div>';
          const foldersHtml = (prev.folder_breakdown || []).slice(0, 8).map(r =>
            `<tr><td class="rb-mono">${esc(r.folder)}</td><td>${r.files}</td><td>${fmtBytes(r.bytes)}</td></tr>`
          ).join('');
          extraPane.innerHTML = `<div style="padding:10px;display:flex;flex-direction:column;gap:10px;">
            <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:12px;">
              <span class="azu-pill ${g.errors ? 'warn' : 'ok'}">${esc(azuT('bundle.rg_summary_pill', { p1: g.errors, p2: g.warnings }, 'Repo Guard：{p1} 錯誤 / {p2} 警告'))}</span>
              <span class="azu-pill ${ta.errors ? 'warn' : 'ok'}"><span>${azuT('bundle.text_audit', '文字編碼：')}</span>${ta.errors} <span>${azuT('common.shared.error', '錯誤')}</span> / ${ta.warnings} <span>${azuT('common.shared.warn', '警告')}</span></span>
              ${sa.available ? `<span class="azu-pill ${(sa.missing || sa.inline) ? 'warn' : 'ok'}"><span>${azuT('bundle.svg_audit', 'SVG 稽核：')}</span>${sa.missing} <span>${azuT('bundle.missing', '缺漏')}</span> / ${sa.inline} <span>${azuT('bundle.inline', '內嵌')}</span></span>` : ''}
              <span class="azu-pill ${ctx.dirty_files ? 'warn' : 'ok'}">${esc(azuT('bundle.workspace_lbl', '工作區：'))}${ctx.dirty_files ? azuT('bundle.uncommitted_change_s', { p1: ctx.dirty_files }, '{p1} 個未提交變更') : azuT('common.shared.clean', '乾淨')}</span>
              <span class="azu-pill">${esc(azuT('bundle.est_included_pill', { p1: prev.included_count || 0, p2: fmtBytes(prev.total_bytes || 0) }, '預估收錄：{p1} 檔（{p2}）'))}</span>
            </div>
            <div><strong style="font-size:12px;">${azuT('bundle.security_check_details', '安全檢查明細')}</strong><div style="margin-top:6px;display:flex;flex-direction:column;gap:5px;">${findingsHtml}</div></div>
            ${foldersHtml ? `<div><strong style="font-size:12px;">${azuT('bundle.top_folder_sizes', '主要資料夾體積')}</strong><table class="azu-table rb-table" style="margin-top:6px;"><thead><tr><th>${azuT('bundle.folder', '資料夾')}</th><th>${azuT('bundle.files', '檔案數')}</th><th>${azuT('common.shared.size', '大小')}</th></tr></thead><tbody>${foldersHtml}</tbody></table></div>` : ''}
          </div>`;
        };

        const runStep1 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          ctl.setTermState(azuT('common.shared.checking', '檢查中'), 'info');
          ctl.appendLog(azuT('bundle.log_running_preflight', '\n執行發版前檢查（Repo Guard + Git 狀態 + 壓縮包預覽）…'));
          try {
            const pf = await window.azuApiJson('/api/release-bundle/preflight', {
              target_dir,
              config: readFormConfig(),
              version_tag: tag,
            });
            wizCtx = pf.context || {};
            if (wizCtx.suggested_notes && !q('rbWizNotesInp').value.trim()) {
              q('rbWizNotesInp').value = wizCtx.suggested_notes;
              ctl.appendLog(azuT('bundle.auto_loaded_changelog', { p1: wizCtx.notes_source || 'logs/' }, '已自動載入更新日誌：{p1}'));
            }
            renderPreflightPane(pf);
            const gErr = (pf.guard && pf.guard.errors) || 0;
            const dirty = wizCtx.dirty_files || 0;
            ctl.setStep('1', {
              state: gErr > 0 ? 'err' : (dirty > 0 ? 'warn' : 'ok'),
              badge: gErr > 0 ? azuT('bundle.error_s', { p1: gErr }, '{p1} 錯誤') : (dirty > 0 ? azuT('bundle.uncommitted', { p1: dirty }, '{p1} 未提交') : azuT('common.shared.passed', '通過')),
              badgeCls: gErr > 0 || dirty > 0 ? 'warn' : 'ok',
            });
            ctl.appendLog(azuT('bundle.repo_guard_error_s_warning_s_uncommi', { p1: gErr, p2: (pf.guard && pf.guard.warnings) || 0, p3: dirty }, 'Repo Guard：{p1} 錯誤 / {p2} 警告；未提交檔案：{p3}'));
            ctl.setTermState(gErr > 0 ? azuT('bundle.term_blockers', '有阻擋項') : azuT('bundle.checked', '檢查完成'), gErr > 0 ? 'warn' : 'ok');
            return gErr === 0;
          } catch (err) {
            ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
            ctl.appendLog(azuT('bundle.error_2', { p1: err.message || azuT('bundle.preflight_check_failed', '發版前檢查失敗') }, '錯誤：{p1}'));
            ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
            return false;
          }
        };

        const runStep2 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          ctl.setRightTab('term');
          ctl.setTermState(azuT('bundle.bundling_2', '打包中'), 'info');
          ctl.appendLog(azuT('bundle.nbuilding_release_bundle', { p1: tag || 'dev' }, '\n開始建立發版壓縮包（{p1}）…'));
          try {
            const res = await window.azuApiJson('/api/release-bundle/build', {
              target_dir,
              config: readFormConfig(),
              version_tag: tag,
              out_dir: initOutDir,
              merge_sha256: $('chkMergeSha').checked,
            });
            wizBuild = res;
            lastBuild = res;
            renderBuildResultBox(res, target_dir);
            ctl.setStep('2', { state: 'ok', badge: res.zip_name, badgeCls: 'ok' });
            ctl.appendLog(azuT('bundle.zip_nsize_saved', { p1: res.zip_path, p2: fmtBytes(res.raw_bytes || 0), p3: fmtBytes(res.size_bytes), p4: res.compression_saved_pct ?? 0 }, 'ZIP：{p1}\n大小：{p2} → {p3}（節省 {p4}%）'));
            if (res.sha256_text) ctl.appendLog(`SHA256SUMS:\n${res.sha256_text.trim()}`);
            ctl.setTermState(azuT('bundle.bundled', '打包完成'), 'ok');
            return true;
          } catch (err) {
            ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
            ctl.appendLog(azuT('bundle.error_2', { p1: err.message || azuT('bundle.bundle_build_failed', '打包失敗') }, '錯誤：{p1}'));
            ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
            return false;
          }
        };

        const runStep3 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          if (!tag) { window.azuToast(azuT('bundle.please_enter_a_version_tag', '請填寫版本標籤'), true); return false; }
          if (typeof window.azuConfirm === 'function') {
            const ok = await window.azuConfirm(azuT('bundle.create_and_push_remote_tag_to_origin', { p1: tag }, '確定要建立並推送遠端標籤「{p1}」至 origin 嗎？推送遠端標籤屬不可逆操作，並可能自動觸發 GitHub Actions 發版流程。'));
            if (!ok) return false;
          }
          ctl.setRightTab('term');
          ctl.setTermState(azuT('bundle.push_tag', '推送 Tag'), 'info');
          try {
            if (!wizCtx.tag_local_exists) {
              ctl.appendLog(`\n$ git tag -a ${tag}`);
              await window.azuApiJson('/api/git-wb/tag-create', { target_dir, name: tag, message: `Release ${tag}` });
              wizCtx.tag_local_exists = true;
              ctl.appendLog(azuT('bundle.created_local_tag', { p1: tag }, '已建立本機 Tag {p1}'));
            } else {
              ctl.appendLog(azuT('bundle.nlocal_tag_already_exists_pushing_to', { p1: tag }, '\n本機已存在 Tag {p1}，直接推送至遠端…'));
            }
            ctl.appendLog(`$ git push origin ${tag}`);
            await window.azuApiJson('/api/git-wb/tag-push', { target_dir, name: tag });
            ctl.setStep('3', { state: 'ok', badge: azuT('common.shared.pushed', '已推送'), badgeCls: 'ok' });
            ctl.appendLog(azuT('bundle.pushed_tag_to_remote_origin', { p1: tag }, '已推送 Tag {p1} 至遠端 origin'));
            ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
            return true;
          } catch (err) {
            ctl.setStep('3', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
            ctl.appendLog(azuT('bundle.error_2', { p1: err.message || azuT('bundle.failed_to_create_or_push_tag', 'Tag 建立或推送失敗') }, '錯誤：{p1}'));
            ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
            return false;
          }
        };

        const runStep4 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          if (!tag) { window.azuToast(azuT('bundle.please_enter_a_version_tag', '請填寫版本標籤'), true); return false; }
          if (!wizBuild) { window.azuToast(azuT('bundle.please_run_step_2_to_build_the_zip_b', '請先執行步驟 2 建立壓縮包'), true); return false; }
          const files = [wizBuild.zip_path];
          if (wizBuild.sha256_path) files.push(wizBuild.sha256_path);
          ctl.setRightTab('term');
          ctl.setTermState(azuT('bundle.uploading', '上傳中'), 'info');
          ctl.appendLog(azuT('bundle.n_gh_release_create_draft_asset_s', { p1: tag, p2: files.length }, '\n$ gh release create {p1} --draft ({p2} 資產)'));
          try {
            const res = await window.azuApiJson('/api/release-bundle/draft-release', {
              target_dir,
              tag,
              title: (q('rbWizTitleInp').value || '').trim() || tag,
              notes: (q('rbWizNotesInp').value || '').trim(),
              prerelease: Boolean(q('rbWizPreChk') && q('rbWizPreChk').checked),
              files,
            });
            ctl.setStep('4', { state: 'ok', badge: azuT('bundle.draft_created', '已發佈草稿'), badgeCls: 'ok' });
            ctl.setOverall({ text: azuT('bundle.draft_created_2', { p1: tag }, 'Draft {p1} 已完成'), cls: 'ok' });
            ctl.appendLog(res.url ? azuT('bundle.draft_release_url', { p1: res.url }, 'Draft Release 網址：{p1}') : azuT('bundle.created_github_draft_release', '已建立 GitHub Draft Release'));
            ctl.setTermState(azuT('common.shared.all_done', '全部完成'), 'ok');
            window.azuToast(azuT('bundle.created_github_draft_release', '已建立 GitHub Draft Release'));
            return true;
          } catch (err) {
            ctl.setStep('4', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
            ctl.appendLog(azuT('bundle.error_2', { p1: err.message || azuT('bundle.failed_to_create_draft_release', '建立 Draft Release 失敗') }, '錯誤：{p1}'));
            ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
            return false;
          }
        };

        q('rbWizStep1Btn').onclick = () => withBtnBusy(q('rbWizStep1Btn'), '', runStep1);
        q('rbWizStep2Btn').onclick = () => withBtnBusy(q('rbWizStep2Btn'), '', runStep2);
        q('rbWizStep3Btn').onclick = () => withBtnBusy(q('rbWizStep3Btn'), '', runStep3);
        q('rbWizStep4Btn').onclick = () => withBtnBusy(q('rbWizStep4Btn'), '', runStep4);
        q('rbWizOneClickBtn').onclick = () => withBtnBusy(q('rbWizOneClickBtn'), azuT('common.shared.running', '執行中…'), async () => {
          if (!await runStep1()) return;
          if (!await runStep2()) return;
          if (!await runStep3()) return;
          await runStep4();
        });
        runStep1();
      },
    });
  }

  document.querySelectorAll('#profileBar .rb-preset').forEach(btn => {
    btn.onclick = () => {
      if (btn.dataset.profile === 'slim') {
        $('zipNameInput').value = '{repo}-{tag}-slim.zip';
        $('excludeInput').value = ['tests/', '.github/', 'docs/', 'tools/guides/', 'dist/'].join('\n');
      } else {
        $('zipNameInput').value = '{repo}-{tag}.zip';
        $('excludeInput').value = ['dist/'].join('\n');
      }
      syncPresetChips();
      runPreview(true);
    };
  });

  document.querySelectorAll('#presetBar .rb-preset').forEach(btn => {
    btn.onclick = () => {
      const pat = btn.dataset.pat;
      const list = parseLines($('excludeInput').value);
      const idx = list.indexOf(pat);
      if (idx >= 0) list.splice(idx, 1);
      else list.push(pat);
      $('excludeInput').value = list.join('\n');
      syncPresetChips();
      runPreview(true);
    };
  });

  $('versionTagInput').addEventListener('input', () => { tagTouched = true; });
  $('excludeInput').addEventListener('input', syncPresetChips);
  $('filterInc').addEventListener('input', () => lastPreview && renderFileList('listInc', lastPreview.included_sample, $('filterInc').value, lastPreview.included_count, 'incSampleHint'));
  $('filterExc').addEventListener('input', () => lastPreview && renderFileList('listExc', lastPreview.excluded_sample, $('filterExc').value, lastPreview.excluded_count, 'excSampleHint'));

  document.querySelectorAll('.rb-tab').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('.rb-tab').forEach(b => b.classList.toggle('active', b === btn));
      const t = btn.dataset.tab;
      $('tabFolders').style.display = t === 'folders' ? '' : 'none';
      $('tabLargest').style.display = t === 'largest' ? '' : 'none';
      $('tabIncluded').style.display = t === 'included' ? '' : 'none';
      $('tabExcluded').style.display = t === 'excluded' ? '' : 'none';
      if ($('tabDiff')) $('tabDiff').style.display = t === 'diff' ? '' : 'none';
      if ($('tabArchive')) $('tabArchive').style.display = t === 'archive' ? '' : 'none';
      if (t === 'diff') runBundleDiff();
      if (t === 'archive' && !lastArchivePreview) runGitArchivePreview(false);
    };
  });

  async function runBundleDiff(compareZip) {
    const target_dir = $('targetInput').value.trim();
    if (!target_dir || !$('bundleDiffBody')) return;
    $('bundleDiffBody').innerHTML = '<div class="rb-muted">' + azuT('bundle.comparing_release_bundles', '比對壓縮包清單中…') + '</div>';
    try {
      const selEl = $('diffBaselineSel');
      const chosen = compareZip !== undefined ? compareZip : (selEl ? selEl.value : '');
      const data = await window.azuApiJson('/api/release-bundle/diff', {
        target_dir,
        version_tag: $('versionTagInput').value.trim(),
        config: readFormConfig(),
        compare_zip: chosen || '',
      });
      if (selEl) {
        const avail = data.available_zips || [];
        selEl.innerHTML = avail.length
          ? avail.map(z => `<option value="${esc(z)}"${z === data.baseline_zip ? ' selected' : ''}>${esc(z)}</option>`).join('')
          : '<option value="">' + azuT('bundle.no_previous_zip_found', '（尚無歷史壓縮包）') + '</option>';
      }
      if (!data.has_baseline) {
        $('bundleDiffBody').innerHTML = '<div class="rb-muted">' + azuT('bundle.no_baseline_zip_in_output_directory', '輸出資料夾內尚無可比對的歷史 ZIP，建置一版後即可在此檢視跨版本檔案增減與體積變化。') + '</div>';
        return;
      }
      const delta = Number(data.total_delta_bytes || 0);
      const sign = delta > 0 ? '+' : (delta < 0 ? '-' : '');
      const deltaCls = delta > 512 * 1024 ? 'warn' : 'ok';
      const head = `<div class="azu-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px;">
        <span class="azu-pill ok">${esc(azuT('bundle.diff_added_pill', { p1: data.added_count || 0 }, '新增 {p1}'))}</span>
        <span class="azu-pill warn">${esc(azuT('bundle.diff_removed_pill', { p1: data.removed_count || 0 }, '移除 {p1}'))}</span>
        <span class="azu-pill">${esc(azuT('bundle.diff_changed_pill', { p1: data.changed_count || 0 }, '體積變動 {p1}'))}</span>
        <span class="azu-pill ${deltaCls}">${esc(azuT('bundle.diff_delta_pill', { p1: sign, p2: fmtBytes(Math.abs(delta)) }, '總差 {p1}{p2}'))}</span>
      </div>`;
      const parts = [head];
      if ((data.added || []).length) {
        parts.push('<div style="font-size:12px;font-weight:700;margin:6px 0 4px;">' + azuT('bundle.added_files', '新增檔案') + '</div>');
        parts.push('<table class="azu-table rb-table"><thead><tr><th>' + azuT('bundle.path', '路徑') + '</th><th>' + azuT('common.shared.size', '大小') + '</th></tr></thead><tbody>'
          + data.added.slice(0, 40).map(x => `<tr><td class="rb-mono">+ ${esc(x.path)}</td><td>${fmtBytes(x.bytes)}</td></tr>`).join('')
          + '</tbody></table>');
      }
      if ((data.removed || []).length) {
        parts.push('<div style="font-size:12px;font-weight:700;margin:8px 0 4px;">' + azuT('bundle.removed_files', '移除檔案') + '</div>');
        parts.push('<table class="azu-table rb-table"><thead><tr><th>' + azuT('bundle.path', '路徑') + '</th><th>' + azuT('bundle.previous_size', '原大小') + '</th></tr></thead><tbody>'
          + data.removed.slice(0, 40).map(x => `<tr><td class="rb-mono">- ${esc(x.path)}</td><td>${fmtBytes(x.bytes)}</td></tr>`).join('')
          + '</tbody></table>');
      }
      if ((data.changed || []).length) {
        parts.push('<div style="font-size:12px;font-weight:700;margin:8px 0 4px;">' + azuT('bundle.size_changed_files', '體積變動檔案') + '</div>');
        parts.push('<table class="azu-table rb-table"><thead><tr><th>' + azuT('bundle.path', '路徑') + '</th><th>' + azuT('bundle.delta', '變化') + '</th><th>' + azuT('bundle.current_size', '目前大小') + '</th></tr></thead><tbody>'
          + data.changed.slice(0, 40).map(x => {
              const ds = x.delta > 0 ? '+' : (x.delta < 0 ? '-' : '');
              return `<tr><td class="rb-mono">${esc(x.path)}</td><td>${ds}${fmtBytes(Math.abs(x.delta))}</td><td>${fmtBytes(x.cur_bytes)}</td></tr>`;
            }).join('')
          + '</tbody></table>');
      }
      if (!(data.added || []).length && !(data.removed || []).length && !(data.changed || []).length) {
        parts.push('<div class="rb-muted">' + azuT('bundle.file_list_and_sizes_match_the_baseli', '與基準壓縮包的檔案清單與大小完全一致。') + '</div>');
      }
      $('bundleDiffBody').innerHTML = parts.join('');
    } catch (err) {
      $('bundleDiffBody').innerHTML = `<div class="rb-muted">${esc(err.message || azuT('common.shared.comparison_failed', '比對失敗'))}</div>`;
    }
  }
  if ($('btnRunBundleDiff')) $('btnRunBundleDiff').onclick = () => withBtnBusy($('btnRunBundleDiff'), '', () => runBundleDiff());
  if ($('diffBaselineSel')) $('diffBaselineSel').onchange = () => runBundleDiff($('diffBaselineSel').value);

  let lastArchivePreview = null;
  async function runGitArchivePreview(writeOutput) {
    const target_dir = $('targetInput').value.trim();
    const box = $('archivePreviewBody');
    if (!target_dir || !box) return;
    const ref = ($('archRefInput') ? $('archRefInput').value.trim() : '') || 'HEAD';
    const format = ($('archFmtSel') ? $('archFmtSel').value : 'zip') || 'zip';
    const out_dir = ($('outDirInput') ? $('outDirInput').value.trim() : '') || 'dist';
    box.innerHTML = '<div class="rb-muted">' + azuT('bundle.running_git_archive_to_scan_package', '正在執行 git archive 掃描打包內容…') + '</div>';
    try {
      const data = await window.azuApiJson('/api/release-bundle/git-archive-preview', {
        target_dir, ref, format, write_output: Boolean(writeOutput), out_dir,
      });
      lastArchivePreview = data;
      const parts = [];
      parts.push(`<div class="azu-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px;">`
        + `<span class="azu-pill ok">${esc(azuT('bundle.included_files_pill', { p1: data.total_files || 0 }, '收錄 {p1} 檔'))}</span>`
        + `<span class="azu-pill">${esc(azuT('bundle.compressed_size_pill', { p1: fmtBytes(data.archive_bytes || 0) }, '壓縮大小 {p1}'))}</span>`
        + `<span class="azu-pill">${esc(azuT('bundle.raw_size_pill', { p1: fmtBytes(data.uncompressed_bytes || 0) }, '原始大小 {p1}'))}</span>`
        + `<span class="azu-pill warn">${esc(azuT('bundle.export_ignore_excl_pill', { p1: data.excluded_count || 0 }, 'export-ignore 排除 {p1} 檔'))}</span>`
        + `</div>`);
      parts.push(`<div class="azu-row" style="gap:6px;align-items:center;margin-bottom:8px;flex-wrap:wrap;">`
        + `<code class="rb-mono" style="flex:1;min-width:200px;">${esc(data.command || '')}</code>`
        + `<button type="button" class="azu-btn small" id="btnCopyArchCmd">${azuT('bundle.copy_command', '複製指令')}</button>`
        + `</div>`);
      if (data.output_rel_path) {
        const dlUrl = `/api/release-bundle/download?target_dir=${encodeURIComponent(target_dir)}&file=${encodeURIComponent(data.output_rel_path)}`;
        parts.push(`<div class="rb-result" style="margin:0 0 8px;padding:8px 10px;">${azuT('bundle.exported_test_file', '已輸出測試檔：')}<span class="rb-mono">${esc(data.output_rel_path)}</span> `
          + `<a class="azu-btn small" href="${esc(dlUrl)}" style="margin-left:6px;text-decoration:none;">${azuT('bundle.download_test_archive', '下載測試檔')}</a></div>`);
      }
      parts.push(`<input id="filterArchInc" class="azu-input mono" type="text" placeholder="${azuT('bundle.filter_git_archive_included_paths', '篩選 git archive 收錄路徑...')}" style="width:100%;margin-bottom:6px;">`);
      parts.push(`<div id="listArchInc" class="rb-list azu-resizable-box" data-resize-h-key="rb-listArchInc"></div>`);
      if ((data.excluded_sample || []).length) {
        parts.push(`<details style="margin-top:8px;"><summary class="rb-muted" style="cursor:pointer;">${esc(azuT('bundle.view_export_ignored_summary', { p1: data.excluded_count || 0 }, '檢視被 .gitattributes export-ignore 排除的追蹤檔案 ({p1})'))}</summary>`
          + `<div class="rb-list" style="margin-top:6px;height:160px;">${(data.excluded_sample || []).map(p => esc(p)).join('<br>')}</div></details>`);
      }
      box.innerHTML = parts.join('');
      const renderArchList = (q) => {
        const ql = String(q || '').trim().toLowerCase();
        const rows = (data.files_sample || []).filter(f => !ql || f.path.toLowerCase().includes(ql));
        const el = $('listArchInc');
        if (el) el.innerHTML = rows.length ? rows.map(f => `${esc(f.path)} <span class="rb-muted">(${fmtBytes(f.bytes)})</span>`).join('<br>') : '<span class="rb-muted">' + azuT('bundle.no_matching_items', '無符合項目') + '</span>';
      };
      renderArchList('');
      if ($('filterArchInc')) $('filterArchInc').oninput = (e) => renderArchList(e.target.value);
      if ($('btnCopyArchCmd')) $('btnCopyArchCmd').onclick = () => {
        navigator.clipboard?.writeText(data.command || '');
        if (window.azuToast) window.azuToast(azuT('bundle.copied_git_archive_command', '已複製 git archive 指令'), 'ok');
      };
      if (typeof window.azuInitResizableBoxes === 'function') window.azuInitResizableBoxes();
    } catch (err) {
      box.innerHTML = `<div class="rb-muted" style="color:var(--danger);">${esc(err.message || azuT('bundle.git_archive_preview_failed', 'git archive 預覽失敗'))}</div>`;
    }
  }
  if ($('btnRunArchivePreview')) $('btnRunArchivePreview').onclick = () => withBtnBusy($('btnRunArchivePreview'), '', () => runGitArchivePreview(false));
  if ($('btnWriteArchiveTest')) $('btnWriteArchiveTest').onclick = () => withBtnBusy($('btnWriteArchiveTest'), '', () => runGitArchivePreview(true));

  $('btnLoadDisk').onclick = () => withBtnBusy($('btnLoadDisk'), '', () => runPreview(false));
  $('btnPreview').onclick = () => withBtnBusy($('btnPreview'), '', () => runPreview(true));
  $('btnSaveCfg').onclick = saveConfig;
  $('btnBuild').onclick = buildBundle;
  if ($('btnReleaseWizard')) $('btnReleaseWizard').onclick = openReleaseBundleWizard;
if (typeof window.azuRegisterCommands === 'function') {
  window.azuRegisterCommands([
    { id: 'rb-open-wiz', get label() { return azuT('bundle.open_release_preflight_bundle_wizard', '開啟發版前檢查與打包精靈'); }, cat: 'Release Bundle', keywords: 'release wizard bundle', run: () => openReleaseBundleWizard() },
    { id: 'rb-preview', get label() { return azuT('bundle.refresh_release_bundle_preview', '重新預覽發佈打包清單'); }, cat: 'Release Bundle', keywords: 'preview bundle', run: () => { if ($('btnPreview')) $('btnPreview').click(); } },
  ]);
}

  if (window.azuBindTemplateTokens) {
    const today = () => new Date().toISOString().slice(0, 10);
    window.azuBindTemplateTokens('zipNameInput', [
      { tok: '{repo}', get desc() { return azuT('bundle.project_folder_name', '專案資料夾名稱'); }, sample: () => { const p = ($('targetInput').value || '').replace(/[\\/]+$/, ''); return (p.split(/[\\/]/).pop() || 'my-repo'); } },
      { tok: '{tag}', get desc() { return azuT('bundle.version_tag', '版本標籤'); }, sample: () => ($('versionTagInput').value || 'v1.0.0').trim() },
      { tok: '{date}', get desc() { return azuT('bundle.today_s_date_yyyy_mm_dd', '今日日期 (YYYY-MM-DD)'); }, sample: today },
      { tok: '{date_compact}', get desc() { return azuT('bundle.compact_date_yyyymmdd', '精簡日期 (YYYYMMDD)'); }, sample: () => today().replace(/-/g, '') },
      { tok: '{year}', get desc() { return azuT('bundle.year_yyyy', '西元年份 (YYYY)'); }, sample: () => String(new Date().getFullYear()) },
    ]);
  }
  if (window.azuAttachFolderBrowse) {
    window.azuAttachFolderBrowse('outDirInput', { rootInput: 'targetInput', get title() { return azuT('bundle.browse_output_folder', '瀏覽輸出資料夾'); } });
  }
  if (window.azuBindRuleBlocks) {
    window.azuBindRuleBlocks('includeInput', { get emptyText() { return azuT('bundle.not_restricted_all_files_will_be_inc', '尚未限定（將收錄全部檔案）'); } });
    window.azuBindRuleBlocks('excludeInput', { get emptyText() { return azuT('bundle.no_exclude_rules', '尚無排除規則'); } });
  }

  const repoSelEl = $('repoSel');

  let _rbHandoffDock = null;
  if (typeof window.azuCreateHandoffDock === 'function') {
    _rbHandoffDock = window.azuCreateHandoffDock({ get title() { return azuT('bundle.release_cross_tool_handoff', '發版跨工具傳遞'); } });
  }
  function openReleaseHandoff(targetDir, zipPath) {
    if (!_rbHandoffDock) return;
    const root = targetDir || ($('targetInput').value || '').trim();
    const tag = ($('versionTagInput').value || '').trim();
    const repoFolder = root.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || '';
    _rbHandoffDock.setContext({
      title: azuT('bundle.release_artifacts_cross_tool_handoff', '發版產物跨工具接續'),
      summary: azuT('bundle.hand_off_current_project_and_version', '將目前專案與版本標籤交接至啟動器、Discord Embed 預覽或文件工作室：'),
      items: [zipPath || root, tag ? `Tag: ${tag}` : ''].filter(Boolean),
      actions: [
        {
          label: azuT('bundle.send_to_launcher_builder', '送往啟動器建置'),
          target: 'azu_launcher_builder',
          variant: 'primary',
          payload: { target_dir: root, tag },
          onClick: () => window.azuToast && window.azuToast(azuT('bundle.project_handed_off_to_launcher_build', '已交接專案至啟動器建置工具')),
        },
        {
          label: azuT('bundle.send_to_embed_studio', '送往 Embed 預覽'),
          target: 'azu_embed_studio',
          payload: { target_dir: root, repo: repoFolder, tag },
          onClick: () => window.azuToast && window.azuToast(azuT('bundle.release_info_handed_off_to_discord_e', '已交接版本資訊至 Embed 樣式編輯器')),
        },
        {
          label: azuT('common.shared.send_to_repo_docs_studio', '送往文件工作室'),
          target: 'azu_repo_docs',
          payload: { target_dir: root, tag },
          onClick: () => window.azuToast && window.azuToast(azuT('bundle.project_handed_off_to_repo_docs_stud', '已交接專案至文件工作室')),
        },
      ],
    });
  }

  window.azuInitRepoTool({
    defaultRootUrl: '/api/release-bundle/default-root',
    repoSel: repoSelEl,
    targetInput: $('targetInput'),
    handoffTool: 'azu_release_bundle',
    onHandoff: (h) => {
      if (h && h.tag && $('versionTagInput')) $('versionTagInput').value = String(h.tag);
      if (window.azuToast) window.azuToast(azuT('bundle.received_release_handoff_from_anothe', '已接收來自其他工具的發版交接'));
    },
    onScan: () => {
      lastArchivePreview = null;
      if ($('tabArchive') && $('tabArchive').style.display !== 'none') runGitArchivePreview(false);
      return runPreview(false);
    },
  });
  window.addEventListener('azu:langchange', () => { try { syncPresetChips(); if (lastPreview) renderPreview(lastPreview); if (lastBuild) renderBuildResultBox(lastBuild); } catch (_) {} });
})();
