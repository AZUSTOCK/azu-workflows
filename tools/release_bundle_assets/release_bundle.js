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
        hintEl.textContent = `僅顯示前 ${sample.length} 筆樣本（共 ${tot} 筆），篩選範圍限於目前樣本。`;
      } else {
        hintEl.style.display = 'none';
      }
    }
    const q = String(filterVal || '').trim().toLowerCase();
    const list = sample.filter(p => !q || p.toLowerCase().includes(q));
    $(elId).innerHTML = list.length
      ? list.map(p => `<div>${esc(p)}</div>`).join('')
      : '<div class="rb-muted">沒有符合條件的檔案。</div>';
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
      stSizeEl.title = '原始大小超過 100 MB，建議排除大型素材再打包';
    } else if (rawBytes >= 25 * 1024 * 1024) {
      stSizeEl.style.color = 'var(--warn)';
      stSizeEl.title = '原始大小超過 25 MB，請確認是否有未排除的暫存或媒體檔';
    } else {
      stSizeEl.style.color = 'var(--ok)';
      stSizeEl.title = '大小適中';
    }
    $('stZip').textContent = data.zip_name || '-';

    const total = Math.max(1, Number(data.total_bytes || 0));
    const fRows = (data.folder_breakdown || []).map(row => {
      const pct = ((row.bytes / total) * 100).toFixed(1) + '%';
      return `<tr><td class="rb-mono">${esc(row.folder)}</td><td>${row.files}</td><td>${fmtBytes(row.bytes)}</td><td>${pct}</td></tr>`;
    }).join('');
    $('tabFolders').innerHTML = fRows
      ? `<table class="azu-table rb-table"><thead><tr><th>資料夾</th><th>檔案數</th><th>大小</th><th>佔比</th></tr></thead><tbody>${fRows}</tbody></table>`
      : '<p class="rb-muted">尚無可分析的收錄檔案。</p>';

    const lRows = (data.largest_files || []).map(row =>
      `<tr><td class="rb-mono">${esc(row.path)}</td><td>${fmtBytes(row.bytes)}</td></tr>`
    ).join('');
    $('tabLargest').innerHTML = lRows
      ? `<table class="azu-table rb-table"><thead><tr><th>檔案路徑</th><th>大小</th></tr></thead><tbody>${lRows}</tbody></table>`
      : '<p class="rb-muted">尚無資料。</p>';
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
      window.azuToast(err.message || '預覽失敗', true);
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
          window.azuToast('已儲存 .release_bundle.json');
        } catch (err) {
          window.azuToast(err.message || '儲存失敗', true);
        }
      });
    };
    if (window.AzuSaveGuard && typeof window.AzuSaveGuard.confirmAndSave === 'function') {
      await window.AzuSaveGuard.confirmAndSave({
        title: '儲存 .release_bundle.json 前差異比對',
        files: [{ rel_path: '.release_bundle.json', old_text: _diskConfigJson, new_text: nextJson }],
        confirmLabel: '確認儲存設定',
        emptyMessage: '設定與磁碟內容完全一致，無須儲存',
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
      ? `（原始 ${fmtBytes(res.raw_bytes)} → 壓縮後 ${fmtBytes(res.size_bytes)}，節省 ${res.compression_saved_pct ?? 0}%，共 ${(res.files || []).length} 檔）`
      : `（${fmtBytes(res.size_bytes)}，${(res.files || []).length} 個檔案）`;
    const dlUrl = `/api/release-bundle/download?target_dir=${encodeURIComponent(target_dir)}&file=${encodeURIComponent(res.zip_path || '')}`;
    const shaPreview = (res.sha256_text || '').trim();
    box.style.display = 'block';
    box.innerHTML = `
      <div class="azu-zone is-ok"><div class="azu-zone-body">
        <div style="font-weight:600;margin-bottom:6px;">壓縮包建立完成</div>
        <div class="rb-mono">ZIP：${esc(res.zip_path)}${esc(ratioTxt)}</div>
        ${res.sha256_path ? `<div class="rb-mono" style="margin-top:4px;">SHA256：${esc(res.sha256_path)}</div>` : ''}
        ${shaPreview ? `<pre class="rb-mono" style="margin:6px 0 0;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:var(--bg);overflow:auto;max-height:72px;">${esc(shaPreview)}</pre>` : ''}
        <div class="rb-row" style="margin-top:10px;">
          <a class="azu-btn small" href="${esc(dlUrl)}" download style="text-decoration:none;"><span data-svg="download"></span><span>下載 ZIP</span></a>
          <button type="button" class="azu-btn small" id="btnOpenOutDir"><span data-svg="folder"></span><span>開啟輸出資料夾</span></button>
          ${shaPreview ? `<button type="button" class="azu-btn small" id="btnCopySha"><span data-svg="copy"></span><span>複製雜湊</span></button>` : ''}
          <button type="button" class="azu-btn small" id="btnResHandoff"><span data-svg="externalLink"></span><span>跨工具接續</span></button>
          <button type="button" class="azu-btn small primary" id="btnResWizard"><span data-svg="sparkle"></span><span>前往發版精靈</span></button>
        </div>
      </div></div>
    `;
    if (window.azuHydrateSvgs) window.azuHydrateSvgs(box);
    if ($('btnOpenOutDir')) $('btnOpenOutDir').onclick = () => withBtnBusy($('btnOpenOutDir'), '', async () => {
      try {
        await window.azuApiJson('/api/release-bundle/open-dir', { target_dir, out_dir: $('outDirInput').value.trim() || 'dist' });
      } catch (err) { window.azuToast(err.message || '無法開啟資料夾', true); }
    });
    if ($('btnCopySha')) $('btnCopySha').onclick = () => {
      if (typeof window.azuCopyTextWithToast === 'function') {
        window.azuCopyTextWithToast(shaPreview, '已複製 SHA-256 雜湊', '複製失敗');
      }
    };
    if ($('btnResWizard')) $('btnResWizard').onclick = () => openReleaseBundleWizard();
    if ($('btnResHandoff')) $('btnResHandoff').onclick = () => openReleaseHandoff(target_dir, res.zip_path || '');
  }

  async function buildBundle() {
    const target_dir = $('targetInput').value.trim();
    if (!target_dir) return;
    await withBtnBusy($('btnBuild'), '打包中…', async () => {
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
        window.azuToast('已建立發版壓縮包');
        if (typeof window.azuNotifyDone === 'function') window.azuNotifyDone('Release Bundle 建置完成', (res && res.zip_name) || '已建立發版壓縮包');
      } catch (err) {
        window.azuToast(err.message || '建立失敗', true);
      }
    });
  }

  function openReleaseBundleWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      window.azuToast('精靈元件尚未載入', true);
      return;
    }
    const target_dir = $('targetInput').value.trim();
    if (!target_dir) { window.azuToast('請先指定目標專案路徑', true); return; }
    const initTag = ($('versionTagInput').value || 'v1.0.0').trim();
    const initOutDir = ($('outDirInput').value || 'dist').trim() || 'dist';
    let wizBuild = lastBuild;
    let wizCtx = (lastPreview && lastPreview.context) || {};

    window.azuOpenStepperModal({
      id: 'rbReleaseWizardBackdrop',
      title: '一鍵打包並發佈 Release 精靈',
      icon: 'download',
      overallBadge: { text: initTag, cls: '' },
      headerActionsHtml: '<button type="button" id="rbWizOneClickBtn" class="azu-btn small primary">一鍵執行 1→4</button>',
      splitKey: 'rb_release_wiz_left',
      rightExtraTab: { id: 'preflight', label: '檢查與體積預覽', badge: '0', position: 'first', defaultActive: true },
      initialFocusStep: '1',
      initialLog: `目標專案：${target_dir}\n版本標籤：${initTag}\n點擊步驟 1 執行發版前檢查，或點擊右上角「一鍵執行 1→4」。`,
      footHint: '執行過程可於右側切換「檢查與體積預覽」與「即時終端輸出」。',
      steps: [
        {
          id: '1',
          label: '發版前檢查',
          title: '安全性（Repo Guard）與工作區檢查',
          state: '',
          badge: '待檢查',
          desc: '掃描是否誤含私鑰／.env／暫存檔，並檢查 Git 工作區是否有未提交變更。',
          bodyHtml: `<button type="button" id="rbWizStep1Btn" class="azu-btn small primary">執行發版前檢查</button>`,
        },
        {
          id: '2',
          label: '建立壓縮包',
          title: '建立發版 ZIP 與 SHA256SUMS.txt',
          state: wizBuild ? 'ok' : '',
          badge: wizBuild ? wizBuild.zip_name : '待打包',
          badgeCls: wizBuild ? 'ok' : '',
          desc: `輸出至 ${initOutDir}/，自動計算壓縮率與 SHA-256 雜湊。`,
          bodyHtml: `<button type="button" id="rbWizStep2Btn" class="azu-btn small primary">立即打包 ZIP</button>`,
        },
        {
          id: '3',
          label: '確認 Tag',
          title: '建立並推送 Git Tag 至遠端',
          state: '',
          badge: '待確認',
          desc: '若本機尚無此版本 Tag 會自動建立 Annotated Tag 並推送至 origin。',
          bodyHtml: [
            `<input id="rbWizTagInp" class="azu-input mono" value="${esc(initTag)}" placeholder="版本標籤（如 v1.0.0）" />`,
            `<button type="button" id="rbWizStep3Btn" class="azu-btn small primary">確認並推送 Tag</button>`,
          ].join(''),
        },
        {
          id: '4',
          label: '上傳 Release',
          title: '建立 GitHub Draft Release 並附帶資產',
          state: '',
          badge: '待上傳',
          desc: '自動帶入對應版本 logs/ 更新日誌，可編輯標題、說明與 Pre-release。',
          bodyHtml: [
            `<input id="rbWizTitleInp" class="azu-input" value="${esc(initTag)}" placeholder="Release 標題" />`,
            `<textarea id="rbWizNotesInp" class="azu-textarea" rows="4" placeholder="Release Notes（留空將由 GitHub 自動產生）">${esc(wizCtx.suggested_notes || '')}</textarea>`,
            `<label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;"><input id="rbWizPreChk" type="checkbox" /><span>標記為 Pre-release</span></label>`,
            `<button type="button" id="rbWizStep4Btn" class="azu-btn small primary">上傳並建立 Draft Release</button>`,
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
            : '<div class="rb-muted">Repo Guard 未發現敏感檔或違規項目。</div>';
          const foldersHtml = (prev.folder_breakdown || []).slice(0, 8).map(r =>
            `<tr><td class="rb-mono">${esc(r.folder)}</td><td>${r.files}</td><td>${fmtBytes(r.bytes)}</td></tr>`
          ).join('');
          extraPane.innerHTML = `<div style="padding:10px;display:flex;flex-direction:column;gap:10px;">
            <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:12px;">
              <span class="azu-pill ${g.errors ? 'warn' : 'ok'}">Repo Guard：${g.errors} 錯誤 / ${g.warnings} 警告</span>
              <span class="azu-pill ${ta.errors ? 'warn' : 'ok'}"><span>文字編碼：</span>${ta.errors} <span>錯誤</span> / ${ta.warnings} <span>警告</span></span>
              ${sa.available ? `<span class="azu-pill ${(sa.missing || sa.inline) ? 'warn' : 'ok'}"><span>SVG 稽核：</span>${sa.missing} <span>缺漏</span> / ${sa.inline} <span>內嵌</span></span>` : ''}
              <span class="azu-pill ${ctx.dirty_files ? 'warn' : 'ok'}">工作區：${ctx.dirty_files ? `${ctx.dirty_files} 個未提交變更` : '乾淨'}</span>
              <span class="azu-pill">預估收錄：${prev.included_count || 0} 檔（${fmtBytes(prev.total_bytes || 0)}）</span>
            </div>
            <div><strong style="font-size:12px;">安全檢查明細</strong><div style="margin-top:6px;display:flex;flex-direction:column;gap:5px;">${findingsHtml}</div></div>
            ${foldersHtml ? `<div><strong style="font-size:12px;">主要資料夾體積</strong><table class="azu-table rb-table" style="margin-top:6px;"><thead><tr><th>資料夾</th><th>檔案數</th><th>大小</th></tr></thead><tbody>${foldersHtml}</tbody></table></div>` : ''}
          </div>`;
        };

        const runStep1 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          ctl.setTermState('檢查中', 'info');
          ctl.appendLog('\n執行發版前檢查（Repo Guard + Git 狀態 + 壓縮包預覽）…');
          try {
            const pf = await window.azuApiJson('/api/release-bundle/preflight', {
              target_dir,
              config: readFormConfig(),
              version_tag: tag,
            });
            wizCtx = pf.context || {};
            if (wizCtx.suggested_notes && !q('rbWizNotesInp').value.trim()) {
              q('rbWizNotesInp').value = wizCtx.suggested_notes;
              ctl.appendLog(`已自動載入更新日誌：${wizCtx.notes_source || 'logs/'}`);
            }
            renderPreflightPane(pf);
            const gErr = (pf.guard && pf.guard.errors) || 0;
            const dirty = wizCtx.dirty_files || 0;
            ctl.setStep('1', {
              state: gErr > 0 ? 'err' : (dirty > 0 ? 'warn' : 'ok'),
              badge: gErr > 0 ? `${gErr} 錯誤` : (dirty > 0 ? `${dirty} 未提交` : '通過'),
              badgeCls: gErr > 0 || dirty > 0 ? 'warn' : 'ok',
            });
            ctl.appendLog(`Repo Guard：${gErr} 錯誤 / ${(pf.guard && pf.guard.warnings) || 0} 警告；未提交檔案：${dirty}`);
            ctl.setTermState(gErr > 0 ? '有阻擋項' : '檢查完成', gErr > 0 ? 'warn' : 'ok');
            return gErr === 0;
          } catch (err) {
            ctl.setStep('1', { state: 'err', badge: '失敗', badgeCls: 'warn' });
            ctl.appendLog(`錯誤：${err.message || '發版前檢查失敗'}`);
            ctl.setTermState('失敗', 'warn');
            return false;
          }
        };

        const runStep2 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          ctl.setRightTab('term');
          ctl.setTermState('打包中', 'info');
          ctl.appendLog(`\n開始建立發版壓縮包（${tag || 'dev'}）…`);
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
            ctl.appendLog(`ZIP：${res.zip_path}\n大小：${fmtBytes(res.raw_bytes || 0)} → ${fmtBytes(res.size_bytes)}（節省 ${res.compression_saved_pct ?? 0}%）`);
            if (res.sha256_text) ctl.appendLog(`SHA256SUMS:\n${res.sha256_text.trim()}`);
            ctl.setTermState('打包完成', 'ok');
            return true;
          } catch (err) {
            ctl.setStep('2', { state: 'err', badge: '失敗', badgeCls: 'warn' });
            ctl.appendLog(`錯誤：${err.message || '打包失敗'}`);
            ctl.setTermState('失敗', 'warn');
            return false;
          }
        };

        const runStep3 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          if (!tag) { window.azuToast('請填寫版本標籤', true); return false; }
          if (typeof window.azuConfirm === 'function') {
            const ok = await window.azuConfirm(`確定要建立並推送遠端標籤「${tag}」至 origin 嗎？推送遠端標籤屬不可逆操作，並可能自動觸發 GitHub Actions 發版流程。`);
            if (!ok) return false;
          }
          ctl.setRightTab('term');
          ctl.setTermState('推送 Tag', 'info');
          try {
            if (!wizCtx.tag_local_exists) {
              ctl.appendLog(`\n$ git tag -a ${tag}`);
              await window.azuApiJson('/api/git-wb/tag-create', { target_dir, name: tag, message: `Release ${tag}` });
              wizCtx.tag_local_exists = true;
              ctl.appendLog(`已建立本機 Tag ${tag}`);
            } else {
              ctl.appendLog(`\n本機已存在 Tag ${tag}，直接推送至遠端…`);
            }
            ctl.appendLog(`$ git push origin ${tag}`);
            await window.azuApiJson('/api/git-wb/tag-push', { target_dir, name: tag });
            ctl.setStep('3', { state: 'ok', badge: '已推送', badgeCls: 'ok' });
            ctl.appendLog(`已推送 Tag ${tag} 至遠端 origin`);
            ctl.setTermState('完成', 'ok');
            return true;
          } catch (err) {
            ctl.setStep('3', { state: 'err', badge: '失敗', badgeCls: 'warn' });
            ctl.appendLog(`錯誤：${err.message || 'Tag 建立或推送失敗'}`);
            ctl.setTermState('失敗', 'warn');
            return false;
          }
        };

        const runStep4 = async () => {
          const tag = (q('rbWizTagInp').value || '').trim();
          if (!tag) { window.azuToast('請填寫版本標籤', true); return false; }
          if (!wizBuild) { window.azuToast('請先執行步驟 2 建立壓縮包', true); return false; }
          const files = [wizBuild.zip_path];
          if (wizBuild.sha256_path) files.push(wizBuild.sha256_path);
          ctl.setRightTab('term');
          ctl.setTermState('上傳中', 'info');
          ctl.appendLog(`\n$ gh release create ${tag} --draft (${files.length} 資產)`);
          try {
            const res = await window.azuApiJson('/api/release-bundle/draft-release', {
              target_dir,
              tag,
              title: (q('rbWizTitleInp').value || '').trim() || tag,
              notes: (q('rbWizNotesInp').value || '').trim(),
              prerelease: Boolean(q('rbWizPreChk') && q('rbWizPreChk').checked),
              files,
            });
            ctl.setStep('4', { state: 'ok', badge: '已發佈草稿', badgeCls: 'ok' });
            ctl.setOverall({ text: `Draft ${tag} 已完成`, cls: 'ok' });
            ctl.appendLog(res.url ? `Draft Release 網址：${res.url}` : '已建立 GitHub Draft Release');
            ctl.setTermState('全部完成', 'ok');
            window.azuToast('已建立 GitHub Draft Release');
            return true;
          } catch (err) {
            ctl.setStep('4', { state: 'err', badge: '失敗', badgeCls: 'warn' });
            ctl.appendLog(`錯誤：${err.message || '建立 Draft Release 失敗'}`);
            ctl.setTermState('失敗', 'warn');
            return false;
          }
        };

        q('rbWizStep1Btn').onclick = () => withBtnBusy(q('rbWizStep1Btn'), '', runStep1);
        q('rbWizStep2Btn').onclick = () => withBtnBusy(q('rbWizStep2Btn'), '', runStep2);
        q('rbWizStep3Btn').onclick = () => withBtnBusy(q('rbWizStep3Btn'), '', runStep3);
        q('rbWizStep4Btn').onclick = () => withBtnBusy(q('rbWizStep4Btn'), '', runStep4);
        q('rbWizOneClickBtn').onclick = () => withBtnBusy(q('rbWizOneClickBtn'), '執行中…', async () => {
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
    $('bundleDiffBody').innerHTML = '<div class="rb-muted">比對壓縮包清單中…</div>';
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
          : '<option value="">（尚無歷史壓縮包）</option>';
      }
      if (!data.has_baseline) {
        $('bundleDiffBody').innerHTML = '<div class="rb-muted">輸出資料夾內尚無可比對的歷史 ZIP，建置一版後即可在此檢視跨版本檔案增減與體積變化。</div>';
        return;
      }
      const delta = Number(data.total_delta_bytes || 0);
      const sign = delta > 0 ? '+' : (delta < 0 ? '-' : '');
      const deltaCls = delta > 512 * 1024 ? 'warn' : 'ok';
      const head = `<div class="azu-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px;">
        <span class="azu-pill ok">新增 ${data.added_count || 0}</span>
        <span class="azu-pill warn">移除 ${data.removed_count || 0}</span>
        <span class="azu-pill">體積變動 ${data.changed_count || 0}</span>
        <span class="azu-pill ${deltaCls}">總差 ${sign}${fmtBytes(Math.abs(delta))}</span>
      </div>`;
      const parts = [head];
      if ((data.added || []).length) {
        parts.push('<div style="font-size:12px;font-weight:700;margin:6px 0 4px;">新增檔案</div>');
        parts.push('<table class="azu-table rb-table"><thead><tr><th>路徑</th><th>大小</th></tr></thead><tbody>'
          + data.added.slice(0, 40).map(x => `<tr><td class="rb-mono">+ ${esc(x.path)}</td><td>${fmtBytes(x.bytes)}</td></tr>`).join('')
          + '</tbody></table>');
      }
      if ((data.removed || []).length) {
        parts.push('<div style="font-size:12px;font-weight:700;margin:8px 0 4px;">移除檔案</div>');
        parts.push('<table class="azu-table rb-table"><thead><tr><th>路徑</th><th>原大小</th></tr></thead><tbody>'
          + data.removed.slice(0, 40).map(x => `<tr><td class="rb-mono">- ${esc(x.path)}</td><td>${fmtBytes(x.bytes)}</td></tr>`).join('')
          + '</tbody></table>');
      }
      if ((data.changed || []).length) {
        parts.push('<div style="font-size:12px;font-weight:700;margin:8px 0 4px;">體積變動檔案</div>');
        parts.push('<table class="azu-table rb-table"><thead><tr><th>路徑</th><th>變化</th><th>目前大小</th></tr></thead><tbody>'
          + data.changed.slice(0, 40).map(x => {
              const ds = x.delta > 0 ? '+' : (x.delta < 0 ? '-' : '');
              return `<tr><td class="rb-mono">${esc(x.path)}</td><td>${ds}${fmtBytes(Math.abs(x.delta))}</td><td>${fmtBytes(x.cur_bytes)}</td></tr>`;
            }).join('')
          + '</tbody></table>');
      }
      if (!(data.added || []).length && !(data.removed || []).length && !(data.changed || []).length) {
        parts.push('<div class="rb-muted">與基準壓縮包的檔案清單與大小完全一致。</div>');
      }
      $('bundleDiffBody').innerHTML = parts.join('');
    } catch (err) {
      $('bundleDiffBody').innerHTML = `<div class="rb-muted">${esc(err.message || '比對失敗')}</div>`;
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
    box.innerHTML = '<div class="rb-muted">正在執行 git archive 掃描打包內容…</div>';
    try {
      const data = await window.azuApiJson('/api/release-bundle/git-archive-preview', {
        target_dir, ref, format, write_output: Boolean(writeOutput), out_dir,
      });
      lastArchivePreview = data;
      const parts = [];
      parts.push(`<div class="azu-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px;">`
        + `<span class="azu-pill ok">收錄 ${data.total_files || 0} 檔</span>`
        + `<span class="azu-pill">壓縮大小 ${fmtBytes(data.archive_bytes || 0)}</span>`
        + `<span class="azu-pill">原始大小 ${fmtBytes(data.uncompressed_bytes || 0)}</span>`
        + `<span class="azu-pill warn">export-ignore 排除 ${data.excluded_count || 0} 檔</span>`
        + `</div>`);
      parts.push(`<div class="azu-row" style="gap:6px;align-items:center;margin-bottom:8px;flex-wrap:wrap;">`
        + `<code class="rb-mono" style="flex:1;min-width:200px;">${esc(data.command || '')}</code>`
        + `<button type="button" class="azu-btn small" id="btnCopyArchCmd">複製指令</button>`
        + `</div>`);
      if (data.output_rel_path) {
        const dlUrl = `/api/release-bundle/download?target_dir=${encodeURIComponent(target_dir)}&file=${encodeURIComponent(data.output_rel_path)}`;
        parts.push(`<div class="rb-result" style="margin:0 0 8px;padding:8px 10px;">已輸出測試檔：<span class="rb-mono">${esc(data.output_rel_path)}</span> `
          + `<a class="azu-btn small" href="${esc(dlUrl)}" style="margin-left:6px;text-decoration:none;">下載測試檔</a></div>`);
      }
      parts.push(`<input id="filterArchInc" class="azu-input mono" type="text" placeholder="篩選 git archive 收錄路徑..." style="width:100%;margin-bottom:6px;">`);
      parts.push(`<div id="listArchInc" class="rb-list azu-resizable-box" data-resize-h-key="rb-listArchInc"></div>`);
      if ((data.excluded_sample || []).length) {
        parts.push(`<details style="margin-top:8px;"><summary class="rb-muted" style="cursor:pointer;">檢視被 .gitattributes export-ignore 排除的追蹤檔案 (${data.excluded_count || 0})</summary>`
          + `<div class="rb-list" style="margin-top:6px;height:160px;">${(data.excluded_sample || []).map(p => esc(p)).join('<br>')}</div></details>`);
      }
      box.innerHTML = parts.join('');
      const renderArchList = (q) => {
        const ql = String(q || '').trim().toLowerCase();
        const rows = (data.files_sample || []).filter(f => !ql || f.path.toLowerCase().includes(ql));
        const el = $('listArchInc');
        if (el) el.innerHTML = rows.length ? rows.map(f => `${esc(f.path)} <span class="rb-muted">(${fmtBytes(f.bytes)})</span>`).join('<br>') : '<span class="rb-muted">無符合項目</span>';
      };
      renderArchList('');
      if ($('filterArchInc')) $('filterArchInc').oninput = (e) => renderArchList(e.target.value);
      if ($('btnCopyArchCmd')) $('btnCopyArchCmd').onclick = () => {
        navigator.clipboard?.writeText(data.command || '');
        if (window.azuToast) window.azuToast('已複製 git archive 指令', 'ok');
      };
      if (typeof window.azuInitResizableBoxes === 'function') window.azuInitResizableBoxes();
    } catch (err) {
      box.innerHTML = `<div class="rb-muted" style="color:var(--danger);">${esc(err.message || 'git archive 預覽失敗')}</div>`;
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
    { id: 'rb-open-wiz', label: '開啟發版前檢查與打包精靈', cat: 'Release Bundle', keywords: 'release wizard bundle', run: () => openReleaseBundleWizard() },
    { id: 'rb-preview', label: '重新預覽發佈打包清單', cat: 'Release Bundle', keywords: 'preview bundle', run: () => { if ($('btnPreview')) $('btnPreview').click(); } },
  ]);
}

  if (window.azuBindTemplateTokens) {
    const today = () => new Date().toISOString().slice(0, 10);
    window.azuBindTemplateTokens('zipNameInput', [
      { tok: '{repo}', desc: '專案資料夾名稱', sample: () => { const p = ($('targetInput').value || '').replace(/[\\/]+$/, ''); return (p.split(/[\\/]/).pop() || 'my-repo'); } },
      { tok: '{tag}', desc: '版本標籤', sample: () => ($('versionTagInput').value || 'v1.0.0').trim() },
      { tok: '{date}', desc: '今日日期 (YYYY-MM-DD)', sample: today },
      { tok: '{date_compact}', desc: '精簡日期 (YYYYMMDD)', sample: () => today().replace(/-/g, '') },
      { tok: '{year}', desc: '西元年份 (YYYY)', sample: () => String(new Date().getFullYear()) },
    ]);
  }
  if (window.azuAttachFolderBrowse) {
    window.azuAttachFolderBrowse('outDirInput', { rootInput: 'targetInput', title: '瀏覽輸出資料夾' });
  }
  if (window.azuBindRuleBlocks) {
    window.azuBindRuleBlocks('includeInput', { emptyText: '尚未限定（將收錄全部檔案）' });
    window.azuBindRuleBlocks('excludeInput', { emptyText: '尚無排除規則' });
  }

  const repoSelEl = $('repoSel');
  const repoPickerWrap = $('repoPickerWrap');
  let repoPicker = null;
  if (repoPickerWrap && $('repoPickerBtn') && $('repoPickerList') && typeof window.azuBindSearchPicker === 'function') {
    repoPicker = window.azuBindSearchPicker({
      wrap: repoPickerWrap,
      trigger: $('repoPickerBtn'),
      labelEl: $('repoPickerLbl'),
      searchInput: $('repoPickerSearch'),
      listEl: $('repoPickerList'),
      backingSelect: repoSelEl,
      onSelect: (item) => {
        if (!repoSelEl || !item) return;
        repoSelEl.value = item.value;
        repoSelEl.dispatchEvent(new Event('change', { bubbles: true }));
      },
    });
  }
  let lastRepoOptsSig = '';
  function syncRepoPickerFromSelect() {
    if (!repoSelEl || !repoPickerWrap || !repoPicker) return;
    if (repoSelEl.style.display !== 'none') repoSelEl.style.display = 'none';
    const opts = Array.from(repoSelEl.options || []);
    const hasRepos = !repoSelEl.disabled && opts.length > 1;
    repoPickerWrap.style.display = hasRepos ? '' : 'none';
    if (!hasRepos) return;
    const sig = opts.map((o) => o.value + '\0' + (o.textContent || '')).join('\n');
    if (sig === lastRepoOptsSig) {
      if (typeof repoPicker.setValue === 'function') repoPicker.setValue(repoSelEl.value);
      return;
    }
    lastRepoOptsSig = sig;
    const items = opts.map((o) => ({
      value: o.value,
      label: o.textContent || o.value,
      searchText: (o.textContent || '') + ' ' + (o.value || ''),
    }));
    repoPicker.setItems(items, repoSelEl.value);
  }
  if (repoSelEl && repoPicker) {
    const repoSelObserver = new MutationObserver(() => syncRepoPickerFromSelect());
    repoSelObserver.observe(repoSelEl, { childList: true, attributes: true, attributeFilter: ['style', 'disabled'] });
    repoSelEl.addEventListener('change', () => {
      if (repoPicker && typeof repoPicker.setValue === 'function') repoPicker.setValue(repoSelEl.value);
    });
  }

  let _rbHandoffDock = null;
  if (typeof window.azuCreateHandoffDock === 'function') {
    _rbHandoffDock = window.azuCreateHandoffDock({ title: '發版跨工具傳遞' });
  }
  function openReleaseHandoff(targetDir, zipPath) {
    if (!_rbHandoffDock) return;
    const root = targetDir || ($('targetInput').value || '').trim();
    const tag = ($('versionTagInput').value || '').trim();
    const repoFolder = root.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || '';
    _rbHandoffDock.setContext({
      title: '發版產物跨工具接續',
      summary: '將目前專案與版本標籤交接至啟動器、Discord Embed 預覽或文件工作室：',
      items: [zipPath || root, tag ? `Tag: ${tag}` : ''].filter(Boolean),
      actions: [
        {
          label: '送往啟動器建置',
          target: 'azu_launcher_builder',
          variant: 'primary',
          payload: { target_dir: root, tag },
          onClick: () => window.azuToast && window.azuToast('已交接專案至啟動器建置工具'),
        },
        {
          label: '送往 Embed 預覽',
          target: 'azu_embed_studio',
          payload: { target_dir: root, repo: repoFolder, tag },
          onClick: () => window.azuToast && window.azuToast('已交接版本資訊至 Embed 樣式編輯器'),
        },
        {
          label: '送往文件工作室',
          target: 'azu_repo_docs',
          payload: { target_dir: root, tag },
          onClick: () => window.azuToast && window.azuToast('已交接專案至文件工作室'),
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
      if (window.azuToast) window.azuToast('已接收來自其他工具的發版交接');
    },
    onScan: () => {
      syncRepoPickerFromSelect();
      lastArchivePreview = null;
      if ($('tabArchive') && $('tabArchive').style.display !== 'none') runGitArchivePreview(false);
      return runPreview(false);
    },
  });
})();
