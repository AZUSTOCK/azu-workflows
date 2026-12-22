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

  function updateRunBtn() {
    const sel = document.querySelectorAll('.mp-chk:checked').length;
    $('runBtn').disabled = !_hasPil || sel === 0;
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
  $('pathSearchInput')?.addEventListener('input', renderTable);
  $('filterMode')?.addEventListener('change', renderTable);
  $('chkAll').addEventListener('change', (e) => {
    document.querySelectorAll('.mp-chk:not(:disabled)').forEach(c => { c.checked = e.target.checked; });
    updateRunBtn();
  });

  window.addEventListener('DOMContentLoaded', async () => {
    refreshOptsMeta();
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
    try {
      const r = await window.azuFetch('/api/media-pipeline/default-root', { checkOk: false });
      if (r && r.default_root && !$('targetDir').value) $('targetDir').value = r.default_root;
    } catch {}
    if (window.azuPopulateRepoSelect) {
      await window.azuPopulateRepoSelect($('repoSelect'), $('targetDir'), () => doScan());
    }
  });
})();

  if (window.azuAttachFolderBrowse) {
    window.azuAttachFolderBrowse('optSubdir', { rootInput: 'targetDir' });
  }
