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
    if (sp) sp.textContent = chks.length ? _tr(`轉換已勾選 (${chks.length})`) : _tr('轉換已勾選');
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
      title: rels.length ? `圖片跨工具傳遞（${rels.length} 張）` : '圖片跨工具傳遞',
      summary: '將目前目錄或已勾選圖片直接送往其他媒體工具繼續處理：',
      items: rels.length ? rels.slice(0, 6).concat(rels.length > 6 ? [`+${rels.length - 6} 張`] : []) : (targetDir ? [targetDir] : []),
      actions: window.azuBuildHandoffActions('azu_webp_converter', { target_dir: targetDir, items: rels }, [
        { label: '送往 EXIF 檢視', target: 'azu_exif_inspector', onClick: () => toast('已將目錄傳遞至 EXIF 檢視器') },
        { label: '送往媒體管線', target: 'azu_media_pipeline', onClick: () => toast('已將目錄傳遞至媒體發布管線') },
        { label: '送往圖片裁切', target: 'azu_image_tool', onClick: () => toast('已將目錄傳遞至圖片工具') },
      ]),
    });
  }

  function openWebpWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      doScan();
      return;
    }
    const rels = getSelectedRels();
    const targetDir = _lastRoot || ($('targetDir').value || '').trim() || '（尚未指定目錄）';
    const q = $('optQuality').value || '90';
    const md = $('optMaxDim').value || '1920';
    const rt = $('optRatio').value || '0.8';
    const sk = ($('optSkipToken').value || '').trim() || '無';
    const overwrite = $('optOverwrite').checked;
    const backup = $('optBackup').checked;
    const pendingN = _items.filter((it) => it.status === 'pending').length;
    const existsN = _items.filter((it) => it.status === 'exists').length;
    window.azuOpenStepperModal({
      id: 'webpWizardBackdrop',
      title: 'WebP 批次轉檔流程精靈',
      icon: 'sparkle',
      doneText: '關閉',
      initialLog: `[WebP Converter] Target: ${targetDir}\nOptions: Q${q} · ${md}px · x${rt} · skip=${sk} | Selected=${rels.length}\n`,
      steps: [
        {
          id: 'cfg',
          label: '參數與保護',
          title: '轉檔參數與原圖保護檢核',
          badge: `Q${q} · ${md}px`,
          state: 'ok',
          bodyHtml: `<div class="azu-zone is-info"><div class="azu-zone-body">`
            + `<div>目標資料夾：<code>${esc(targetDir)}</code></div>`
            + `<div>品質與尺寸：<strong>Q${esc(q)} · 最大邊 ${esc(md)}px · 縮放 ×${esc(rt)}</strong></div>`
            + `<div>原圖保護關鍵字：<code>${esc(sk)}</code> · 強制複寫：${overwrite ? '是' : '否'} · 自動備份：${backup ? '是' : '否'}</div>`
            + `</div></div>`,
        },
        {
          id: 'list',
          label: '清單檢核',
          title: '待轉檔清單檢核',
          badge: `${rels.length} 張已選`,
          state: _items.length > 0 ? 'ok' : '',
          bodyHtml: `<div class="azu-zone ${overwrite && !backup ? 'is-warn' : 'is-ok'}"><div class="azu-zone-body">`
            + `<div>已掃描圖片：<strong>${_items.length}</strong> 張（待轉檔 ${pendingN}、已有 WebP ${existsN}）</div>`
            + `<div>目前已勾選：<strong>${rels.length}</strong> 張</div>`
            + (overwrite && !backup ? `<div style="color:var(--warn);">提醒：已啟用強制複寫且未勾選備份，舊 WebP 檔將直接覆蓋。</div>` : '')
            + `<div class="azu-row" style="margin-top:6px;"><button type="button" id="wcWizScanBtn" class="azu-btn small">重新掃描目錄</button></div>`
            + `</div></div>`,
        },
        {
          id: 'run',
          label: '執行與接續',
          title: '執行轉檔與跨工具接續',
          badge: _hasPil ? '就緒' : '缺少 Pillow',
          bodyHtml: `<div class="azu-zone is-accent"><div class="azu-zone-body">`
            + `<div>確認清單無誤後即可批次轉換為 WebP，完成後可將目錄交接至 EXIF 檢視器或媒體發布管線。</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="wcWizRunBtn" class="azu-btn small primary" ${(!_hasPil || rels.length === 0) ? 'disabled' : ''}>立即轉換 (${rels.length})</button>`
            + `<button type="button" id="wcWizHandoffBtn" class="azu-btn small">開啟跨工具傳遞</button>`
            + `</div></div></div>`,
        },
      ],
      onMount: (ctrl) => {
        document.getElementById('wcWizScanBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Scan] Scanning target directory...\n');
          await doScan();
          const n = getSelectedRels().length;
          ctrl.setStepState('list', 'ok', `${n} 張已選`);
          const rb = document.getElementById('wcWizRunBtn');
          if (rb) { rb.disabled = !_hasPil || n === 0; rb.textContent = `立即轉換 (${n})`; }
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
      `<span class="azu-pill">${_tr(`共 ${s.total || 0} 張`)}</span>`,
      `<span class="azu-pill" style="color:var(--info);">${_tr(`待轉檔 ${s.pending || 0}`)}</span>`,
      `<span class="azu-pill" style="color:var(--ok);">${_tr(`已有 WebP ${s.exists || 0}`)}</span>`,
      `<span class="azu-pill">${_tr(`已排除 ${s.ignored || 0}`)}</span>`,
      `<span class="azu-pill">${_tr(`原圖總計 ${fmtBytes(s.source_bytes || 0)}`)}</span>`,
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
      tb.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">${esc(_tr('沒有符合條件的圖片'))}</td></tr>`;
      $('chkAll').checked = false;
      updateConvBtn();
      return;
    }
    const lblMap = { pending: '待轉檔', exists: '已有 WebP', ignored: '已排除' };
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
    if (window.azuLoading) window.azuLoading(true, '正在掃描圖片…');
    $('scanBtn').disabled = true;
    try {
      const d = await window.azuFetch('/api/webp/scan', {
        method: 'POST', body: { target_dir, skip_token }, label: false, silent: true, checkOk: false,
      });
      _hasPil = d.has_pil !== false;
      $('pilWarn').style.display = _hasPil ? 'none' : 'block';
      if (!d.ok) {
        toast(d.error || '掃描失敗', true);
        return;
      }
      _lastRoot = d.target_dir || target_dir;
      $('targetDir').value = _lastRoot;
      _items = d.items || [];
      renderStats(d.summary);
      renderTable();
    } catch (e) {
      toast(e.message || '掃描失敗', true);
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
      ? (backup ? '（已啟用強制複寫，舊檔會先備份至 .azu-backups/）' : '（警告：已啟用強制複寫且未備份！）')
      : '';
    if (!(await window.azuConfirm(_tr(`確定要轉換 ${rels.length} 張圖片為 WebP 嗎？${warnNote ? _tr(warnNote) : ''}`)))) return;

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
        baseLabel: _tr('正在轉換 WebP'),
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
        onError: (err) => { hadError = (err && err.message) || '轉檔失敗'; },
      });
      const elapsed = ((performance.now() - t0) / 1000).toFixed(1);
      const doneN = totals.converted + totals.overwritten;
      if (runRes && runRes.cancelled) {
        toast(`已取消轉檔（已完成 ${doneN} 張）`, true);
      } else if (hadError && doneN === 0) {
        toast(hadError, true);
      } else if (totals.error > 0) {
        toast(`轉檔完成：成功 ${doneN} 張，失敗 ${totals.error} 張`, true);
      } else {
        toast(`轉檔完成：新增 ${totals.converted}、複寫 ${totals.overwritten}、略過 ${totals.skipped}（${elapsed}s）`);
      }
      await doScan();
    } catch (e) {
      toast(e.message || '轉檔失敗', true);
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
      _handoffDock = window.azuCreateHandoffDock({ title: '圖片跨工具傳遞' });
    }
    if (typeof window.azuCreateFloatingActionBar === 'function') {
      _floatBar = window.azuCreateFloatingActionBar({
        formatCount: (n) => `已選 ${n} 張`,
        clearLabel: '清除選取',
        actions: [
          { id: 'convert', label: '轉換已勾選', variant: 'primary', onClick: () => doConvert() },
          { id: 'wizard', label: '流程精靈', onClick: () => openWebpWizard() },
          { id: 'handoff', label: '送往其他工具', onClick: () => openHandoffForSelection() },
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
      toast('已接收來自其他工具的目錄交接');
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
})();
