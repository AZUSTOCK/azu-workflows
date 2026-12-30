(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc(s);
  const _tr = (s) => (window.azuTranslateText ? window.azuTranslateText(s) : s);
  const toast = (msg, err) => { if (window.azuToast) window.azuToast(msg, Boolean(err)); };

  let _items = [];
  let _hasPil = true;
  let _lastRoot = '';
  let _floatBar = null;
  let _handoffDock = null;

  const _sort = { key: '', dir: 'asc' };
  function fmtBytes(n) { return window.azuFmtSize ? window.azuFmtSize(n) : String(n ?? 0); }
  function updateOptsSummary() {
    const el = $('webpOptsSummary');
    if (!el) return;
    const q = $('optQuality').value || '90';
    const md = $('optMaxDim').value || '1920';
    const rt = $('optRatio').value || '0.8';
    const sk = ($('optSkipToken').value || '').trim();
    const parts = [`Q${q}`, `${md}px`, `×${rt}`];
    if (sk) parts.push(`skip ${sk}`);
    if ($('optOverwrite').checked) parts.push('overwrite');
    el.textContent = parts.join(' · ');
  }

  function updateConvBtn() {
    const chks = Array.from($('tbody').querySelectorAll('.row-chk:checked'));
    const btn = $('convSelBtn');
    const scanBtn = $('scanBtn');
    const ready = _hasPil && chks.length > 0;
    btn.disabled = !ready;
    btn.classList.toggle('primary', ready);
    if (scanBtn) scanBtn.classList.toggle('primary', !ready);
    const sp = btn.querySelector('span:last-child');
    if (sp) sp.textContent = chks.length ? azuT('webp.convert_selected', { p1: chks.length }, '轉換已勾選 ({p1})') : azuT('webp.convert_selected_2', '轉換已勾選');
    if (_floatBar) {
      _floatBar.update(chks.length);
      _floatBar.setActionDisabled('convert', !ready);
    }
  }

  function getSelectedRels() {
    return Array.from($('tbody').querySelectorAll('.row-chk:checked')).map((c) => c.dataset.rel);
  }

  function openHandoffForSelection() {
    if (!_handoffDock) return;
    const rels = getSelectedRels();
    const targetDir = _lastRoot || ($('targetDir').value || '').trim();
    _handoffDock.setContext({
      title: rels.length ? azuT('webp.cross_tool_image_handoff_image_s', { p1: rels.length }, '圖片跨工具傳遞（{p1} 張）') : azuT('webp.image_cross_tool_handoff', '圖片跨工具傳遞'),
      summary: azuT('webp.send_current_folder_or_selected_imag', '將目前目錄或已勾選圖片直接送往其他媒體工具繼續處理：'),
      items: rels.length ? rels.slice(0, 6).concat(rels.length > 6 ? [azuT('webp.more', { p1: rels.length - 6 }, '+{p1} 張')] : []) : (targetDir ? [targetDir] : []),
      actions: window.azuBuildHandoffActions('azu_webp_converter', { target_dir: targetDir, items: rels }, [
        { label: azuT('common.shared.send_to_exif_inspector', '送往 EXIF 檢視'), target: 'azu_exif_inspector', onClick: () => toast(azuT('webp.folder_handed_off_to_exif_inspector', '已將目錄傳遞至 EXIF 檢視器')) },
        { label: azuT('common.shared.send_to_media_pipeline', '送往媒體管線'), target: 'azu_media_pipeline', onClick: () => toast(azuT('webp.folder_handed_off_to_media_publish_p', '已將目錄傳遞至媒體發布管線')) },
        { label: azuT('webp.send_to_image_crop', '送往圖片裁切'), target: 'azu_image_tool', onClick: () => toast(azuT('webp.folder_handed_off_to_image_tool', '已將目錄傳遞至圖片工具')) },
      ]),
    });
  }

  function openWebpWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      doScan();
      return;
    }
    const rels = getSelectedRels();
    const targetDir = _lastRoot || ($('targetDir').value || '').trim() || azuT('common.shared.no_folder_selected', '（尚未指定目錄）');
    const q = $('optQuality').value || '90';
    const md = $('optMaxDim').value || '1920';
    const rt = $('optRatio').value || '0.8';
    const sk = ($('optSkipToken').value || '').trim() || azuT('webp.no', '無');
    const overwrite = $('optOverwrite').checked;
    const backup = $('optBackup').checked;
    const pendingN = _items.filter((it) => it.status === 'pending').length;
    const existsN = _items.filter((it) => it.status === 'exists').length;
    window.azuOpenStepperModal({
      id: 'webpWizardBackdrop',
      title: azuT('webp.webp_batch_conversion_wizard', 'WebP 批次轉檔流程精靈'),
      icon: 'sparkle',
      doneText: azuT('common.action.close', '關閉'),
      initialLog: `[WebP Converter] Target: ${targetDir}\nOptions: Q${q} · ${md}px · x${rt} · skip=${sk} | Selected=${rels.length}\n`,
      steps: [
        {
          id: 'cfg',
          label: azuT('webp.options_protection', '參數與保護'),
          title: azuT('webp.conversion_options_original_protecti', '轉檔參數與原圖保護檢核'),
          badge: `Q${q} · ${md}px`,
          state: 'ok',
          bodyHtml: `<div class="azu-zone is-info"><div class="azu-zone-body">`
            + `<div>${azuT('common.shared.target_folder', '目標資料夾：')}<code>${esc(targetDir)}</code></div>`
            + `<div>${azuT('webp.quality_size', '品質與尺寸：')}<strong>Q${esc(q)} · ${esc(azuT('webp.max_dim_scale_spec', { p1: md, p2: rt }, '最大邊 {p1}px · 縮放 ×{p2}'))}</strong></div>`
            + `<div>${azuT('webp.original_protection_keywords', '原圖保護關鍵字：')}<code>${esc(sk)}</code> · ${esc(azuT('webp.force_overwrite_lbl', '強制複寫：'))}${overwrite ? azuT('common.status.yes', '是') : azuT('common.status.no', '否')} · ${esc(azuT('webp.auto_backup_lbl', '自動備份：'))}${backup ? azuT('common.status.yes', '是') : azuT('common.status.no', '否')}</div>`
            + `</div></div>`,
        },
        {
          id: 'list',
          label: azuT('webp.queue_check', '清單檢核'),
          title: azuT('webp.conversion_queue_check', '待轉檔清單檢核'),
          badge: azuT('webp.selected', { p1: rels.length }, '{p1} 張已選'),
          state: _items.length > 0 ? 'ok' : '',
          bodyHtml: `<div class="azu-zone ${overwrite && !backup ? 'is-warn' : 'is-ok'}"><div class="azu-zone-body">`
            + `<div>${azuT('webp.scanned_images', '已掃描圖片：')}<strong>${_items.length}</strong> ${esc(azuT('webp.scanned_summary_tail', { p1: pendingN, p2: existsN }, '張（待轉檔 {p1}、已有 WebP {p2}）'))}</div>`
            + `<div>${azuT('webp.currently_selected', '目前已勾選：')}<strong>${rels.length}</strong> ${azuT('common.shared.image_s', '張')}</div>`
            + (overwrite && !backup ? `<div style="color:var(--warn);">${azuT('webp.warning_force_overwrite_is_enabled_w', '提醒：已啟用強制複寫且未勾選備份，舊 WebP 檔將直接覆蓋。')}</div>` : '')
            + `<div class="azu-row" style="margin-top:6px;"><button type="button" id="wcWizScanBtn" class="azu-btn small">${azuT('webp.rescan_folder', '重新掃描目錄')}</button></div>`
            + `</div></div>`,
        },
        {
          id: 'run',
          label: azuT('webp.run_handoff', '執行與接續'),
          title: azuT('webp.run_conversion_cross_tool_handoff', '執行轉檔與跨工具接續'),
          badge: _hasPil ? azuT('common.status.ready', '就緒') : azuT('webp.pillow_missing', '缺少 Pillow'),
          bodyHtml: `<div class="azu-zone is-accent"><div class="azu-zone-body">`
            + `<div>${azuT('webp.confirm_the_queue_to_batch_convert_t', '確認清單無誤後即可批次轉換為 WebP，完成後可將目錄交接至 EXIF 檢視器或媒體發布管線。')}</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="wcWizRunBtn" class="azu-btn small primary" ${(!_hasPil || rels.length === 0) ? 'disabled' : ''}>${esc(azuT('webp.convert_now', { p1: rels.length }, '立即轉換 ({p1})'))}</button>`
            + `<button type="button" id="wcWizHandoffBtn" class="azu-btn small">${azuT('webp.open_cross_tool_handoff', '開啟跨工具傳遞')}</button>`
            + `</div></div></div>`,
        },
      ],
      onMount: (ctrl) => {
        document.getElementById('wcWizScanBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Scan] Scanning target directory...\n');
          await doScan();
          const n = getSelectedRels().length;
          ctrl.setStepState('list', 'ok', azuT('webp.selected', { p1: n }, '{p1} 張已選'));
          const rb = document.getElementById('wcWizRunBtn');
          if (rb) { rb.disabled = !_hasPil || n === 0; rb.textContent = azuT('webp.convert_now', { p1: n }, '立即轉換 ({p1})'); }
          ctrl.appendLog(`[Scan] Done. Total=${_items.length}, Selected=${n}\n`);
        });
        document.getElementById('wcWizRunBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Convert] Launching batch conversion...\n');
          ctrl.close();
          await doConvert();
        });
        document.getElementById('wcWizHandoffBtn')?.addEventListener('click', () => {
          ctrl.close();
          openHandoffForSelection();
        });
      },
    });
  }

  function renderStats(summary) {
    const s = summary || {};
    $('statsRow').innerHTML = [
      `<span class="azu-pill">${azuT('webp.total_image_s', { p1: s.total || 0 }, '共 {p1} 張')}</span>`,
      `<span class="azu-pill" style="color:var(--info);">${azuT('webp.pending', { p1: s.pending || 0 }, '待轉檔 {p1}')}</span>`,
      `<span class="azu-pill" style="color:var(--ok);">${azuT('webp.existing_webp', { p1: s.exists || 0 }, '已有 WebP {p1}')}</span>`,
      `<span class="azu-pill">${azuT('webp.excluded', { p1: s.ignored || 0 }, '已排除 {p1}')}</span>`,
      `<span class="azu-pill">${azuT('webp.originals_total', { p1: fmtBytes(s.source_bytes || 0) }, '原圖總計 {p1}')}</span>`,
    ].join('');
  }

  function renderTable() {
    const mode = $('filterMode').value;
    const kw = ($('pathSearchInput').value || '').trim().toLowerCase();
    const overwrite = $('optOverwrite').checked;
    const rows = _items.filter((it) => {
      if (mode !== 'all' && it.status !== mode) return false;
      if (kw && !it.rel_path.toLowerCase().includes(kw)) return false;
      return true;
    });
    if (_sort.key) {
      const k = _sort.key;
      const mul = _sort.dir === 'asc' ? 1 : -1;
      const sRank = { pending: 0, exists: 1, ignored: 2 };
      const ratioOf = (it) => (it.webp_exists && it.size > 0) ? (1 - it.webp_size / it.size) : null;
      rows.sort((a, b) => {
        if (k === 'size') return ((a.size || 0) - (b.size || 0)) * mul;
        if (k === 'webp') return ((a.webp_size || 0) - (b.webp_size || 0)) * mul;
        if (k === 'ratio') {
          const ra = ratioOf(a), rb = ratioOf(b);
          if (ra === null && rb === null) return 0;
          if (ra === null) return 1;
          if (rb === null) return -1;
          return (ra - rb) * mul;
        }
        if (k === 'status') return ((sRank[a.status] ?? 9) - (sRank[b.status] ?? 9)) * mul;
        return String(a.rel_path || '').localeCompare(String(b.rel_path || '')) * mul;
      });
    }
    const tb = $('tbody');
    if (!rows.length) {
      tb.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">${esc(azuT('webp.no_matching_images_found', '沒有符合條件的圖片'))}</td></tr>`;
      $('chkAll').checked = false;
      updateConvBtn();
      return;
    }
    const lblMap = { pending: azuT('webp.pending_2', '待轉檔'), exists: azuT('webp.exists', '已有 WebP'), ignored: azuT('webp.ignored', '已排除') };
    tb.innerHTML = rows.map((it) => {
      const canCheck = it.status === 'pending' || (it.status === 'exists' && overwrite);
      const checked = it.status === 'pending' ? 'checked' : '';
      const ratioTxt = (it.webp_exists && it.size > 0)
        ? `${Math.round((1 - it.webp_size / it.size) * 100)}%`
        : '—';
      return `<tr>
        <td><input type="checkbox" class="row-chk" data-rel="${esc(it.rel_path)}" ${canCheck ? checked : 'disabled'} /></td>
        <td style="font-family:var(--font-mono);font-size:12px;word-break:break-all;">${esc(it.rel_path)}</td>
        <td><span class="azu-badge ${esc(it.status)}">${esc(_tr(lblMap[it.status] || it.status))}</span></td>
        <td style="text-align:right;font-family:var(--font-mono);">${fmtBytes(it.size)}</td>
        <td style="text-align:right;font-family:var(--font-mono);">${fmtBytes(it.webp_size)}</td>
        <td style="text-align:right;font-family:var(--font-mono);">${ratioTxt}</td>
      </tr>`;
    }).join('');
    tb.querySelectorAll('.row-chk').forEach((c) => c.addEventListener('change', updateConvBtn));
    $('chkAll').checked = rows.some((r) => r.status === 'pending') && tb.querySelectorAll('.row-chk:not(:disabled):not(:checked)').length === 0;
    updateConvBtn();
  }

  async function doScan() {
    const target_dir = ($('targetDir').value || '').trim();
    const skip_token = ($('optSkipToken').value || '').trim();
    if (window.azuLoading) window.azuLoading(true, azuT('webp.scanning_images', '正在掃描圖片…'));
    $('scanBtn').disabled = true;
    try {
      const d = await window.azuFetch('/api/webp/scan', {
        method: 'POST', body: { target_dir, skip_token }, label: false, silent: true, checkOk: false,
      });
      _hasPil = d.has_pil !== false;
      $('pilWarn').style.display = _hasPil ? 'none' : 'block';
      if (!d.ok) {
        toast(d.error || azuT('common.shared.scan_failed', '掃描失敗'), true);
        return;
      }
      _lastRoot = d.target_dir || target_dir;
      $('targetDir').value = _lastRoot;
      _items = d.items || [];
      renderStats(d.summary);
      renderTable();
    } catch (e) {
      toast(e.message || azuT('common.shared.scan_failed', '掃描失敗'), true);
    } finally {
      $('scanBtn').disabled = false;
      if (window.azuLoading) window.azuLoading(false);
    }
  }

  async function doConvert() {
    const rels = Array.from($('tbody').querySelectorAll('.row-chk:checked')).map((c) => c.dataset.rel);
    if (!rels.length) return;
    const overwrite = $('optOverwrite').checked;
    const backup = $('optBackup').checked;
    const warnNote = overwrite
      ? (backup ? azuT('webp.overwrite_with_backup_note', '（已啟用強制複寫，舊檔會先備份至 .azu-backups/）') : azuT('webp.warning_overwrite_enabled_without_ba', '（警告：已啟用強制複寫且未備份！）'))
      : '';
    if (!(await window.azuConfirm(azuT('webp.convert_image_s_to_webp', { p1: rels.length, p2: warnNote ? _tr(warnNote) : '' }, '確定要轉換 {p1} 張圖片為 WebP 嗎？{p2}')))) return;

    $('convSelBtn').disabled = true;
    $('scanBtn').disabled = true;
    const baseOpts = {
      target_dir: _lastRoot || $('targetDir').value.trim(),
      quality: Number($('optQuality').value || 90),
      max_dim: Number($('optMaxDim').value || 1920),
      ratio: Number($('optRatio').value || 0.8),
      skip_token: ($('optSkipToken').value || '').trim(),
      author: ($('optAuthor').value || '').trim(),
      artist: ($('optArtist').value || '').trim(),
      overwrite,
      backup,
    };
    const totals = { converted: 0, overwritten: 0, skipped: 0, error: 0 };
    const t0 = performance.now();
    let hadError = '';
    try {
      const runRes = await window.azuRunBatched({
        items: rels,
        chunkSize: 6,
        url: '/api/webp/convert',
        baseLabel: azuT('webp.converting_to_webp', '正在轉換 WebP'),
        buildBody: (batch) => ({ ...baseOpts, rel_paths: batch }),
        onBatchResult: (d) => {
          if (d && d.counts) {
            totals.converted += Number(d.counts.converted || 0);
            totals.overwritten += Number(d.counts.overwritten || 0);
            totals.skipped += Number(d.counts.skipped || 0);
            totals.error += Number(d.counts.error || 0);
          } else if (d && d.error) {
            hadError = d.error;
          }
        },
        onError: (err) => { hadError = (err && err.message) || azuT('webp.conversion_failed', '轉檔失敗'); },
      });
      const elapsed = ((performance.now() - t0) / 1000).toFixed(1);
      const doneN = totals.converted + totals.overwritten;
      if (runRes && runRes.cancelled) {
        toast(azuT('webp.conversion_cancelled_image_s_complet', { p1: doneN }, '已取消轉檔（已完成 {p1} 張）'), true);
      } else if (hadError && doneN === 0) {
        toast(hadError, true);
      } else if (totals.error > 0) {
        toast(azuT('webp.conversion_complete_succeeded_failed', { p1: doneN, p2: totals.error }, '轉檔完成：成功 {p1} 張，失敗 {p2} 張'), true);
      } else {
        toast(azuT('webp.conversion_complete_new_overwritten', { p1: totals.converted, p2: totals.overwritten, p3: totals.skipped, p4: elapsed }, '轉檔完成：新增 {p1}、複寫 {p2}、略過 {p3}（{p4}s）'));
      }
      await doScan();
    } catch (e) {
      toast(e.message || azuT('webp.conversion_failed', '轉檔失敗'), true);
    } finally {
      $('scanBtn').disabled = false;
      updateConvBtn();
    }
  }

  $('scanBtn').addEventListener('click', doScan);
  $('convSelBtn').addEventListener('click', doConvert);
  $('btnWebpWizard')?.addEventListener('click', openWebpWizard);
  $('filterMode').addEventListener('change', renderTable);
  $('pathSearchInput').addEventListener('input', window.azuDebounce ? window.azuDebounce(renderTable, 120) : renderTable);
  $('optOverwrite').addEventListener('change', renderTable);
  $('chkAll').addEventListener('change', (e) => {
    $('tbody').querySelectorAll('.row-chk:not(:disabled)').forEach((c) => { c.checked = e.target.checked; });
    updateConvBtn();
  });
  if (window.azuBindBrowseFolder) {
    window.azuBindBrowseFolder($('browseDirBtn'), $('targetDir'), () => doScan());
  }
  $('targetDir').addEventListener('keydown', (e) => { if (window.azuIsPlainEnter(e)) doScan(); });

  (async function init() {
    if (typeof window.azuCreateHandoffDock === 'function') {
      _handoffDock = window.azuCreateHandoffDock({ get title() { return azuT('webp.image_cross_tool_handoff', '圖片跨工具傳遞'); } });
    }
    if (typeof window.azuCreateFloatingActionBar === 'function') {
      _floatBar = window.azuCreateFloatingActionBar({
        formatCount: (n) => azuT('webp.selected_2', { p1: n }, '已選 {p1} 張'),
        clearLabel: azuT('common.shared.clear_selection', '清除選取'),
        actions: [
          { id: 'convert', label: azuT('webp.convert_selected_2', '轉換已勾選'), variant: 'primary', onClick: () => doConvert() },
          { id: 'wizard', label: azuT('common.shared.workflow_wizard', '流程精靈'), onClick: () => openWebpWizard() },
          { id: 'handoff', label: azuT('common.shared.send_to_another_tool', '送往其他工具'), onClick: () => openHandoffForSelection() },
        ],
        onClear: () => {
          $('tbody').querySelectorAll('.row-chk:checked').forEach((c) => { c.checked = false; });
          if ($('chkAll')) $('chkAll').checked = false;
          updateConvBtn();
        },
      });
    }
    const handoff = typeof window.azuConsumeHandoff === 'function' ? window.azuConsumeHandoff('azu_webp_converter') : null;
    try {
      const d = await window.azuFetch('/api/webp/default-root', { label: false, silent: true });
      if (d.target_dir && !(handoff && handoff.target_dir)) $('targetDir').value = d.target_dir;
      _hasPil = d.has_pil !== false;
      $('pilWarn').style.display = _hasPil ? 'none' : 'block';
    } catch {}
    ['optQuality', 'optMaxDim', 'optRatio', 'optSkipToken'].forEach((id) => $(id).addEventListener('input', updateOptsSummary));
    $('optOverwrite').addEventListener('change', updateOptsSummary);
    updateOptsSummary();
    if (window.azuPopulateRepoSelect) {
      await window.azuPopulateRepoSelect($('repoSelect'), $('targetDir'), () => doScan());
    }
    if (handoff && handoff.target_dir) {
      $('targetDir').value = String(handoff.target_dir);
      toast(azuT('common.shared.received_folder_handoff_from_ano', '已接收來自其他工具的目錄交接'));
      await doScan();
    }
    if (window.azuBindTableSort) {
      window.azuBindTableSort(document.querySelector('.azu-table-wrap table'), _sort, () => renderTable());
    }
    if (window.azuBindExpandToggle) {
      window.azuBindExpandToggle({ btn: 'tblExpandBtn', target: 'resultTblWrap' });
    }
    if (window.azuHydrateSvgs) window.azuHydrateSvgs();
    if (window.azuApplyI18n) window.azuApplyI18n();
  })();
  window.addEventListener('azu:langchange', () => { try { updateOptsSummary(); updateConvBtn(); renderStats(); renderTable(); } catch (_) {} });
})();
