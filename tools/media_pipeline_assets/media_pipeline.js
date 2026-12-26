(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc(s);
  const fmtB = (b) => b >= 1048576 ? (b / 1048576).toFixed(2) + ' MB' : (b >= 1024 ? (b / 1024).toFixed(1) + ' KB' : b + ' B');

  const PRESET_MAP = {
    sns_art: { max_dim: 2048, crop_aspect: 'none', output_format: 'webp', quality: 88, lossless: false, strip_exif: true, output_subdir: '_publish' },
    web_opt: { max_dim: 1600, crop_aspect: 'none', output_format: 'webp', quality: 82, lossless: false, strip_exif: true, output_subdir: '_web' },
    thumb_sq: { max_dim: 640, crop_aspect: '1:1', output_format: 'webp', quality: 80, lossless: false, strip_exif: true, output_subdir: '_thumbs' },
  };

  let _items = [];
  let _hasPil = true;
  const _sort = { key: 'rel_path', dir: 1 };

  function collectOptions() {
    return {
      max_dim: Number($('optMaxDim').value || 2048),
      crop_aspect: $('optAspect').value,
      output_format: $('optFmt').value,
      quality: Number($('optQuality').value || 88),
      output_subdir: $('optSubdir').value.trim(),
      skip_token: $('optSkipToken').value.trim(),
      copyright: $('optCopyright').value.trim(),
      artist: $('optArtist').value.trim(),
      strip_exif: $('optStripExif').checked,
      lossless: $('optLossless').checked,
      overwrite: $('optOverwrite').checked,
    };
  }

  function refreshOptsMeta() {
    const o = collectOptions();
    const el = $('mpOptsSummary');
    if (el) el.textContent = `${o.max_dim}px · ${o.output_format.toUpperCase()} Q${o.quality}${o.crop_aspect !== 'none' ? ' · ' + o.crop_aspect : ''}`;
  }

  function applyPreset(name) {
    document.querySelectorAll('.preset-btn').forEach(b => b.classList.toggle('active', b.dataset.preset === name));
    const p = PRESET_MAP[name];
    if (!p) return;
    $('optMaxDim').value = p.max_dim;
    $('optAspect').value = p.crop_aspect;
    $('optFmt').value = p.output_format;
    $('optQuality').value = p.quality;
    $('optLossless').checked = p.lossless;
    $('optStripExif').checked = p.strip_exif;
    $('optSubdir').value = p.output_subdir;
    refreshOptsMeta();
  }

  document.querySelectorAll('.preset-btn').forEach(b => b.addEventListener('click', () => applyPreset(b.dataset.preset)));
  ['optMaxDim', 'optAspect', 'optFmt', 'optQuality'].forEach(id => $(id)?.addEventListener('change', refreshOptsMeta));

  let _floatBar = null;
  let _handoffDock = null;

  function getSelectedRels() {
    return Array.from(document.querySelectorAll('.mp-chk:checked')).map(c => c.dataset.rel);
  }

  function openHandoffForSelection() {
    const rels = getSelectedRels();
    if (!rels.length || !_handoffDock) return;
    const targetDir = $('targetDir').value.trim();
    _handoffDock.setContext({
      title: `跨工具傳遞（${rels.length} 張圖片）`,
      summary: '將已勾選圖片清單直接送往其他媒體工具繼續處理：',
      items: rels.slice(0, 6).concat(rels.length > 6 ? [`+${rels.length - 6} 張`] : []),
      actions: window.azuBuildHandoffActions('azu_media_pipeline', { target_dir: targetDir, items: rels }, [
        { label: '送往 WebP 轉換', target: 'azu_webp_converter', onClick: () => window.azuToast && window.azuToast(`已傳遞 ${rels.length} 張圖片至 WebP 轉換器`) },
        { label: '送往圖片裁切工具', target: 'azu_image_tool', onClick: () => window.azuToast && window.azuToast(`已傳遞 ${rels.length} 張圖片至圖片工具`) },
        { label: '送往 EXIF 檢視', target: 'azu_exif_inspector', onClick: () => window.azuToast && window.azuToast(`已傳遞 ${rels.length} 張圖片至 EXIF 檢視器`) },
      ]),
    });
  }

  function openPipelineWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      doScan();
      return;
    }
    const o = collectOptions();
    const rels = getSelectedRels();
    const targetDir = $('targetDir').value.trim() || '（尚未指定目錄）';
    const readyCount = _items.filter(it => it.status === 'ready').length;
    const existsCount = _items.filter(it => it.status === 'exists').length;
    window.azuOpenStepperModal({
      id: 'mpWizardBackdrop',
      title: '媒體發布管線流程精靈',
      icon: 'sparkle',
      doneText: '關閉',
      initialLog: `[Media Pipeline] Target: ${targetDir}\nPreset: ${o.max_dim}px ${o.output_format.toUpperCase()} Q${o.quality} | Selected: ${rels.length}\n`,
      steps: [
        {
          id: 'config',
          label: '來源與參數',
          title: '來源與參數確認',
          badge: `${o.max_dim}px · ${o.output_format.toUpperCase()}`,
          state: 'ok',
          bodyHtml: `<div class="azu-zone is-info"><div class="azu-zone-body">`
            + `<div>目標資料夾：<code>${esc(targetDir)}</code></div>`
            + `<div>尺寸與格式：<strong>${o.max_dim}px · ${esc(o.output_format.toUpperCase())} Q${o.quality}</strong>（裁切：${esc(o.crop_aspect)}）</div>`
            + `<div>輸出子目錄：<code>${esc(o.output_subdir || '原目錄')}</code> · 清除 EXIF：${o.strip_exif ? '是' : '否'} · 覆寫備份：${o.overwrite ? '是' : '否'}</div>`
            + `</div></div>`,
        },
        {
          id: 'plan',
          label: 'Dry-Run 檢核',
          title: 'Dry-Run 計畫檢核',
          badge: `${rels.length} 張待執行`,
          state: _items.length > 0 ? 'ok' : '',
          bodyHtml: `<div class="azu-zone ${existsCount > 0 && !o.overwrite ? 'is-warn' : 'is-ok'}"><div class="azu-zone-body">`
            + `<div>已掃描總計：<strong>${_items.length}</strong> 張（待處理 ${readyCount}、已存在 ${existsCount}）</div>`
            + `<div>目前已勾選：<strong>${rels.length}</strong> 張</div>`
            + (existsCount > 0 && !o.overwrite ? `<div style="color:var(--warn);">提醒：有 ${existsCount} 張輸出檔已存在且未啟用覆寫，執行時將略過。</div>` : '')
            + `<div class="azu-row" style="margin-top:6px;"><button type="button" id="mpWizScanBtn" class="azu-btn small">重新掃描計畫</button></div>`
            + `</div></div>`,
        },
        {
          id: 'exec',
          label: '執行管線',
          title: '批次執行管線',
          badge: _hasPil ? '就緒' : '缺少 Pillow',
          bodyHtml: `<div class="azu-zone is-accent"><div class="azu-zone-body">`
            + `<div>確認無誤後點擊下方按鈕，將對 <strong>${rels.length}</strong> 張已勾選圖片執行批次轉換。</div>`
            + `<div class="azu-row" style="margin-top:6px;"><button type="button" id="mpWizRunBtn" class="azu-btn small primary" ${(!_hasPil || rels.length === 0) ? 'disabled' : ''}>立即執行管線</button></div>`
            + `</div></div>`,
        },
      ],
      onMount: (ctrl) => {
        document.getElementById('mpWizScanBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Scan] Scanning target directory...\n');
          await doScan();
          ctrl.setStepState('plan', 'ok', `${getSelectedRels().length} 張`);
          ctrl.appendLog(`[Scan] Done. Total=${_items.length}, Selected=${getSelectedRels().length}\n`);
        });
        document.getElementById('mpWizRunBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Run] Executing media pipeline...\n');
          ctrl.close();
          await doRun();
        });
      },
    });
  }

  function updateRunBtn() {
    const rels = getSelectedRels();
    const sel = rels.length;
    $('runBtn').disabled = !_hasPil || sel === 0;
    if (_floatBar) _floatBar.update(sel, rels);
    const bar = $('mpPrecheckBar');
    const msg = $('mpPrecheckMsg');
    if (bar && msg) {
      const existsCnt = _items.filter(it => it.status === 'exists').length;
      if (sel > 0) {
        bar.hidden = false;
        bar.className = 'azu-precheck-bar ' + (existsCnt > 0 && !$('optOverwrite')?.checked ? 'is-warn' : 'is-info');
        msg.textContent = `已選取 ${sel} 張圖片` + (existsCnt > 0 ? `（另有 ${existsCnt} 張輸出已存在）` : '，可直接執行管線或透過浮動工具傳遞。');
      } else {
        bar.hidden = true;
      }
    }
  }

  function renderTable() {
    const tbody = $('itemsBody');
    const q = ($('pathSearchInput')?.value || '').trim().toLowerCase();
    const mode = $('filterMode')?.value || 'all';
    let rows = _items.filter(it => {
      if (mode !== 'all' && it.status !== mode) return false;
      if (q && !String(it.rel_path || '').toLowerCase().includes(q) && !String(it.out_rel_path || '').toLowerCase().includes(q)) return false;
      return true;
    });
    rows = rows.slice().sort((a, b) => {
      const av = a[_sort.key] ?? '';
      const bv = b[_sort.key] ?? '';
      if (typeof av === 'number' && typeof bv === 'number') return (av - bv) * _sort.dir;
      return String(av).localeCompare(String(bv)) * _sort.dir;
    });
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="padding:18px;text-align:center;color:var(--muted);">資料夾內沒有找到支援的圖片檔。</td></tr>';
      updateRunBtn();
      return;
    }
    tbody.innerHTML = rows.map(it => {
      const checked = it.status === 'ready' ? 'checked' : '';
      const disabled = it.status === 'ignored' ? 'disabled' : '';
      const dimTxt = (it.width && it.height) ? `${it.width}×${it.height} → ${it.target_width}×${it.target_height}` : '-';
      const pillCls = it.status === 'ready' ? 'ok' : (it.status === 'exists' ? 'warn' : '');
      const pillTxt = it.status === 'ready' ? '待處理' : (it.status === 'exists' ? '已存在' : '已排除');
      return `<tr>
        <td style="text-align:center;"><input type="checkbox" class="mp-chk" data-rel="${esc(it.rel_path)}" ${checked} ${disabled} /></td>
        <td style="font-family:var(--font-mono);word-break:break-all;">${esc(it.rel_path)}</td>
        <td style="font-family:var(--font-mono);color:var(--muted);word-break:break-all;">${esc(it.out_rel_path)}</td>
        <td style="font-family:var(--font-mono);white-space:nowrap;">${esc(dimTxt)}</td>
        <td style="text-align:right;white-space:nowrap;">${fmtB(it.size || 0)}</td>
        <td><span class="pill ${pillCls}">${pillTxt}</span></td>
      </tr>`;
    }).join('');
    tbody.querySelectorAll('.mp-chk').forEach(c => c.addEventListener('change', updateRunBtn));
    $('chkAll').checked = rows.some(it => it.status === 'ready');
    updateRunBtn();
  }

  async function doScan() {
    $('resultBanner').style.display = 'none';
    $('itemsBody').innerHTML = '<tr><td colspan="6" style="padding:18px;text-align:center;color:var(--accent);">正在掃描圖片並計算管線計畫…</td></tr>';
    try {
      const d = await window.azuFetch('/api/media-pipeline/scan', {
        method: 'POST',
        body: { target_dir: $('targetDir').value.trim(), options: collectOptions() },
      });
      _hasPil = Boolean(d.pillow_available);
      $('pilWarn').style.display = _hasPil ? 'none' : 'block';
      const s = d.summary || {};
      const statsEl = $('mpStats');
      if (statsEl) {
        statsEl.style.display = 'grid';
        statsEl.innerHTML = `<div class="azu-stat"><b>${s.total || 0}</b><span>總圖片數</span></div>`
          + `<div class="azu-stat"><b style="color:var(--ok);">${s.ready || 0}</b><span>待處理</span></div>`
          + `<div class="azu-stat"><b style="color:var(--warn);">${s.exists || 0}</b><span>已存在</span></div>`
          + `<div class="azu-stat"><b>${s.ignored || 0}</b><span>已排除</span></div>`
          + `<div class="azu-stat"><b>${fmtB(s.total_bytes || 0)}</b><span>原始總大小</span></div>`;
      }
      _items = d.items || [];
      renderTable();
    } catch (err) {
      $('itemsBody').innerHTML = `<tr><td colspan="6" style="padding:16px;text-align:center;color:var(--err);">掃描失敗：${esc(err.message || String(err))}</td></tr>`;
      if (window.azuToast) window.azuToast(err.message || '掃描失敗', true);
    }
  }

  async function doRun() {
    const rels = Array.from(document.querySelectorAll('.mp-chk:checked')).map(c => c.dataset.rel);
    if (!rels.length) return;
    if (window.azuConfirm && !(await window.azuConfirm(`確定要對已勾選的 ${rels.length} 張圖片執行發布管線嗎？`))) return;
    $('runBtn').disabled = true;
    $('resultBanner').style.display = 'block';
    $('resultBanner').textContent = '執行中…';
    const targetDir = $('targetDir').value.trim();
    const opts = collectOptions();
    const acc = { processed: 0, skipped: 0, errors: 0, saved_bytes: 0, raw_bytes: 0 };
    try {
      const runRes = await window.azuRunBatched({
        items: rels,
        chunkSize: 6,
        url: '/api/media-pipeline/run',
        baseLabel: '正在執行媒體管線',
        buildBody: (batch) => ({ target_dir: targetDir, rel_paths: batch, options: opts }),
        onBatchResult: (d) => {
          if (!d) return;
          acc.processed += Number(d.processed || 0);
          acc.skipped += Number(d.skipped || 0);
          acc.errors += Number(d.errors || 0);
          acc.saved_bytes += Number(d.saved_bytes || 0);
          acc.raw_bytes += Number(d.raw_bytes || d.before_bytes || 0);
          $('resultBanner').textContent = `執行中… 已處理 ${acc.processed} 張（略過 ${acc.skipped}、錯誤 ${acc.errors}）`;
        },
      });
      const pct = acc.raw_bytes > 0 ? Math.round((Math.max(0, acc.saved_bytes) / acc.raw_bytes) * 100) : 0;
      const prefix = (runRes && runRes.cancelled) ? '已取消：' : '';
      const msg = `${prefix}完成 ${acc.processed} 張（略過 ${acc.skipped}、錯誤 ${acc.errors}），節省 ${fmtB(Math.max(0, acc.saved_bytes))}${pct ? `（${pct}%）` : ''}`;
      $('resultBanner').textContent = msg;
      if (window.azuToast) window.azuToast(msg, acc.errors > 0 || Boolean(runRes && runRes.cancelled));
      await doScan();
    } catch (err) {
      $('resultBanner').style.display = 'none';
      if (window.azuToast) window.azuToast(err.message || '執行管線失敗', true);
      updateRunBtn();
    }
  }

  $('scanBtn').addEventListener('click', doScan);
  $('runBtn').addEventListener('click', doRun);
  $('wizardBtn')?.addEventListener('click', openPipelineWizard);
  $('mpOpenHandoffBtn')?.addEventListener('click', openHandoffForSelection);
  $('pathSearchInput')?.addEventListener('input', renderTable);
  $('filterMode')?.addEventListener('change', renderTable);
  $('chkAll').addEventListener('change', (e) => {
    document.querySelectorAll('.mp-chk:not(:disabled)').forEach(c => { c.checked = e.target.checked; });
    updateRunBtn();
  });

  window.addEventListener('DOMContentLoaded', async () => {
    refreshOptsMeta();
    if (typeof window.azuCreateHandoffDock === 'function') {
      _handoffDock = window.azuCreateHandoffDock({ title: '媒體跨工具傳遞' });
    }
    if (typeof window.azuCreateFloatingActionBar === 'function') {
      _floatBar = window.azuCreateFloatingActionBar({
        formatCount: (n) => `已選 ${n} 張`,
        clearLabel: '清除選取',
        actions: [
          { id: 'run', label: '執行管線', variant: 'primary', onClick: () => doRun() },
          { id: 'wizard', label: '流程精靈', onClick: () => openPipelineWizard() },
          { id: 'handoff', label: '送往其他工具', onClick: () => openHandoffForSelection() },
        ],
        onClear: () => {
          document.querySelectorAll('.mp-chk:checked').forEach(c => { c.checked = false; });
          if ($('chkAll')) $('chkAll').checked = false;
          updateRunBtn();
        },
      });
    }
    if (window.azuInitSplitters) window.azuInitSplitters();
    if (window.azuBindBrowseFolder) {
      window.azuBindBrowseFolder($('browseDirBtn'), $('targetDir'), () => doScan());
    }
    if (window.azuBindTableSort) {
      window.azuBindTableSort($('mpTable'), _sort, () => renderTable());
    }
    if (window.azuBindExpandToggle) {
      window.azuBindExpandToggle({ btn: 'tblExpandBtn', target: 'resultTblWrap' });
    }
    const handoff = typeof window.azuConsumeHandoff === 'function' ? window.azuConsumeHandoff('azu_media_pipeline') : null;
    try {
      const r = await window.azuFetch('/api/media-pipeline/default-root', { checkOk: false });
      if (r && r.default_root && !$('targetDir').value && !(handoff && handoff.target_dir)) $('targetDir').value = r.default_root;
    } catch {}
    if (window.azuPopulateRepoSelect) {
      await window.azuPopulateRepoSelect($('repoSelect'), $('targetDir'), () => doScan());
    }
    if (handoff && handoff.target_dir) {
      $('targetDir').value = String(handoff.target_dir);
      if (window.azuToast) window.azuToast('已接收來自其他工具的目錄交接');
      await doScan();
    }
  });
})();

  if (window.azuAttachFolderBrowse) {
    window.azuAttachFolderBrowse('optSubdir', { rootInput: 'targetDir' });
  }
