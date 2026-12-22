  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc ? window.azuEsc(s) : String(s == null ? '' : s);
  const toast = (msg, err) => { if (window.azuToast) window.azuToast(msg, !!err); };
  const api = (url, body) => window.azuApiJson(url, body);
  const state = { pages: [], selectedRel: '', platform: 'x', view: 'seo', targetDir: '', lastReport: null };

  function switchView(v) {
    state.view = v;
    document.querySelectorAll('[data-view]').forEach(b => b.classList.toggle('primary', b.dataset.view === v));
    $('view-seo').style.display = v === 'seo' ? '' : 'none';
    $('view-pwa').style.display = v === 'pwa' ? '' : 'none';
  }

  function renderPwa(pwa) {
    const mp = $('pwaManifestPanel');
    const sp = $('pwaSwPanel');
    if (!pwa) {
      mp.innerHTML = '<div style="color:var(--muted);">尚未掃描。</div>';
      sp.innerHTML = '';
      return;
    }
    const m = pwa.manifest || {};
    const sw = pwa.service_worker || {};
    $('pwaTabScore').textContent = `(${pwa.score || 0} 分)`;

    const fieldsHtml = Object.entries(m.fields || {}).map(([k, v]) =>
      `<div><code>${esc(k)}</code>：${v ? `<span class="azu-pill ok">${esc(v)}</span>` : '<span class="azu-pill warn">缺少</span>'}</div>`
    ).join('');
    const iconsHtml = (m.icons || []).length
      ? `<div class="pwa-icon-grid">${m.icons.map(ic => {
          const img = ic.local_rel
            ? `<img class="pwa-icon-img" src="/api/seo/asset?target_dir=${encodeURIComponent(state.targetDir)}&rel=${encodeURIComponent(ic.local_rel)}" alt="icon" />`
            : `<div class="pwa-icon-img" style="display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:10px;">N/A</div>`;
          return `<div class="pwa-icon-card">
            ${img}
            <div class="mono" style="word-break:break-all;">${esc(ic.src)}</div>
            <div style="margin-top:4px;display:flex;gap:4px;flex-wrap:wrap;">
              <span class="azu-pill">${esc(ic.sizes || '-')}</span>
              <span class="azu-pill ${ic.exists_on_disk ? 'ok' : 'err'}">${ic.exists_on_disk ? '本機存在' : '缺檔'}</span>
              ${String(ic.purpose || '').includes('maskable') ? '<span class="azu-pill ok">maskable</span>' : ''}
            </div>
          </div>`;
        }).join('')}</div>`
      : '<div style="color:var(--muted);margin-top:6px;">Manifest 未宣告圖示。</div>';

    mp.innerHTML = `
      <div class="site-badges" style="margin-top:0;margin-bottom:8px;">
        <span class="azu-pill ${m.exists ? 'ok' : 'err'}">Manifest：${m.exists ? esc(m.rel_path) : '缺少'}</span>
        <span class="azu-pill ${m.linked_in_html ? 'ok' : 'warn'}">HTML link 參照：${m.linked_in_html ? '有' : '未偵測'}</span>
        <span class="azu-pill ${m.has_192 ? 'ok' : 'warn'}">192x192：${m.has_192 ? '有' : '缺'}</span>
        <span class="azu-pill ${m.has_512 ? 'ok' : 'warn'}">512x512：${m.has_512 ? '有' : '缺'}</span>
        <span class="azu-pill ${m.has_maskable ? 'ok' : 'warn'}">maskable：${m.has_maskable ? '有' : '無'}</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;">${fieldsHtml || '<span style="color:var(--muted);">無可解析欄位</span>'}</div>
      <div style="margin-top:10px;font-weight:700;">宣告圖示（${(m.icons || []).length} 個）</div>
      ${iconsHtml}
    `;

    const precacheHtml = (sw.precache_assets || []).length
      ? `<ul style="margin:6px 0 0;padding-left:18px;max-height:240px;overflow:auto;">${sw.precache_assets.map(a =>
          `<li class="mono">${esc(a.path)} <span class="azu-pill ${a.exists_on_disk ? 'ok' : 'err'}" style="font-size:10px;">${a.exists_on_disk ? 'OK' : '缺檔'}</span></li>`
        ).join('')}</ul>`
      : '<div style="color:var(--muted);margin-top:4px;">未偵測到靜態預快取資源陣列。</div>';
    const warnsHtml = (pwa.warnings || []).length
      ? `<ul style="margin:8px 0 0;padding-left:18px;color:var(--warn);">${pwa.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>`
      : '<div style="color:var(--ok);margin-top:8px;">PWA Manifest 與 Service Worker 檢查項目皆通過。</div>';

    sp.innerHTML = `
      <div class="site-badges" style="margin-top:0;margin-bottom:8px;">
        <span class="azu-pill ${sw.exists ? 'ok' : 'warn'}">SW 檔案：${sw.exists ? esc(sw.rel_path) : '缺少'}</span>
        <span class="azu-pill ${(sw.registered_in || []).length ? 'ok' : 'warn'}">註冊呼叫：${(sw.registered_in || []).length ? esc(sw.registered_in.join(', ')) : '未偵測'}</span>
      </div>
      ${(sw.cache_names || []).length ? `<div><b>快取名稱：</b><code>${esc(sw.cache_names.join(', '))}</code></div>` : ''}
      <div style="margin-top:8px;font-weight:700;"><span>SW 內引用之本機資源</span> <span style="color:var(--muted);font-weight:400;">(${sw.precache_assets ? sw.precache_assets.length : 0})</span></div>
      ${precacheHtml}
      <div style="margin-top:10px;font-weight:700;">PWA 提醒項目</div>
      ${warnsHtml}
    `;
  }

  function renderPreview(page) {
    const box = $('cardPreview');
    const det = $('pageDetail');
    if (!page) {
      box.innerHTML = '<div style="padding:18px;color:var(--muted);text-align:center;">請從左側選擇一個 HTML 頁面。</div>';
      det.innerHTML = '';
      if ($('seoDraftTitle') && $('seoDraftDesc')) {
        $('seoDraftTitle').value = '';
        $('seoDraftDesc').value = '';
        if (typeof syncSeoDraftCounters === 'function') syncSeoDraftCounters();
      }
      return;
    }
    const title = page.og.title || page.twitter.title || page.title || '(未設定標題)';
    if ($('seoDraftTitle') && $('seoDraftDesc')) {
      $('seoDraftTitle').value = (page.og.title || page.twitter.title || page.title || '');
      $('seoDraftDesc').value = (page.og.description || page.twitter.description || page.description || '');
      if (typeof syncSeoDraftCounters === 'function') syncSeoDraftCounters();
    }
    const desc = page.og.description || page.twitter.description || page.description || '(未設定描述)';
    const site = page.og.site_name || page.og.url || page.canonical || page.rel_path;
    const imgSrc = page.local_og_image
      ? `/api/seo/asset?target_dir=${encodeURIComponent(state.targetDir)}&rel=${encodeURIComponent(page.local_og_image)}`
      : '';
    const imgHtml = imgSrc
      ? `<img class="social-card-img" src="${imgSrc}" alt="OG preview" />`
      : `<div class="social-card-empty">${page.og.image ? '外部圖片（未於本機找到對應檔）' : '尚未設定 og:image'}</div>`;

    if (state.platform === 'discord') {
      box.innerHTML = `<div class="discord-embed-mock">
        <div class="social-domain">${esc(site)}</div>
        <div class="social-title" style="color:var(--accent);">${esc(title)}</div>
        <div class="social-desc" style="margin-bottom:8px;">${esc(desc)}</div>
        ${imgHtml}
      </div>`;
    } else {
      box.innerHTML = `<div class="social-card">
        ${imgHtml}
        <div class="social-card-body">
          <div class="social-domain">${esc(site)}</div>
          <div class="social-title">${esc(title)}</div>
          <div class="social-desc">${esc(desc)}</div>
        </div>
      </div>`;
    }

    const warns = (page.warnings || []).length
      ? `<ul style="margin:6px 0 0;padding-left:18px;color:var(--warn);">${page.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>`
      : '<div style="color:var(--ok);margin-top:6px;">此頁面的主要 Meta / OG / Favicon 標籤皆完整。</div>';
    det.innerHTML = `
      <div style="font-family:var(--font-mono);font-size:11.5px;color:var(--muted);">${esc(page.rel_path)}</div>
      <div style="margin-top:6px;"><b>Canonical：</b><code>${esc(page.canonical || '-')}</code></div>
      <div><b>Twitter Card：</b><code>${esc(page.twitter.card || '-')}</code> · <b>Theme：</b><code>${esc(page.theme_color || '-')}</code></div>
      <div><b>OG Image：</b><code>${esc(page.og.image || '-')}</code></div>
      ${warns}
    `;
  }

  function renderList() {
    const q = ($('pageFilter').value || '').trim().toLowerCase();
    const onlyWarn = $('onlyWarnChk').checked;
    const rows = state.pages.filter(p => {
      if (onlyWarn && !(p.warnings || []).length) return false;
      if (!q) return true;
      return p.rel_path.toLowerCase().includes(q) || (p.title || '').toLowerCase().includes(q);
    });
    $('pageCount').textContent = `（${rows.length} / ${state.pages.length} 頁）`;
    const list = $('pageList');
    if (!rows.length) {
      list.innerHTML = '<div style="padding:18px;color:var(--muted);text-align:center;">找不到符合條件的 HTML 頁面。</div>';
      return;
    }
    list.innerHTML = rows.map(p => {
      const cls = p.score >= 85 ? 'ok' : (p.score >= 60 ? 'warn' : 'err');
      return `<div class="azu-list-item${p.rel_path === state.selectedRel ? ' active' : ''}" data-rel="${esc(p.rel_path)}">
        <div style="min-width:0;flex:1;">
          <div style="font-family:var(--font-mono);font-size:12px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(p.rel_path)}</div>
          <div style="font-size:11.5px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(p.title || '(無標題)')}</div>
        </div>
        <span class="azu-pill ${cls}" style="flex:0 0 auto;font-size:11px;">${p.score} 分</span>
      </div>`;
    }).join('');
    list.querySelectorAll('.azu-list-item').forEach(el => {
      el.onclick = () => {
        if (state.selectedRel === el.dataset.rel) {
          state.selectedRel = '';
          renderPreview(null);
          list.querySelectorAll('.azu-list-item').forEach(r => r.classList.remove('active'));
          return;
        }
        state.selectedRel = el.dataset.rel;
        const found = state.pages.find(x => x.rel_path === state.selectedRel);
        renderPreview(found);
        list.querySelectorAll('.azu-list-item').forEach(r => r.classList.toggle('active', r.dataset.rel === state.selectedRel));
      };
    });
  }

  async function runScan() {
    const target_dir = ($('targetDir').value || '').trim();
    try {
      const r = await api('/api/seo/scan', { target_dir });
      state.targetDir = r.target_dir || target_dir;
      state.lastReport = r;
      state.pages = r.pages || [];
      const s = r.summary || {};
      const sf = r.site_files || {};
      $('statsRow').innerHTML = `
        <div class="azu-stat"><b>${s.page_count || 0}</b><span>掃描頁面數</span></div>
        <div class="azu-stat"><b>${s.avg_score || 0}</b><span>平均 SEO 分數</span></div>
        <div class="azu-stat"><b>${s.pwa_score || 0}</b><span>PWA 分數</span></div>
        <div class="azu-stat"><b>${s.ai_bots_blocked || 0}</b><span>已擋 AI 爬蟲</span></div>
        <div class="azu-stat"><b>${s.sitemap_urls || 0}</b><span>Sitemap 網址</span></div>
      `;
      const rb = sf.robots || {};
      const sm = sf.sitemap || {};
      $('siteBadges').innerHTML = [
        `<span class="azu-pill ${rb.exists ? 'ok' : 'warn'}">robots.txt：${rb.exists ? `已設（擋 ${(rb.ai_bots_blocked || []).length} 隻 AI 爬蟲）` : '缺少'}</span>`,
        `<span class="azu-pill ${sm.exists ? ((sm.missing_on_disk || []).length ? 'warn' : 'ok') : 'warn'}">sitemap.xml：${sm.exists ? `${sm.url_count} 筆${(sm.missing_on_disk || []).length ? `（${sm.missing_on_disk.length} 筆本機無檔）` : ''}` : '缺少'}</span>`,
        `<span class="azu-pill ${sf.feed_exists ? 'ok' : ''}">RSS / Atom Feed：${sf.feed_exists ? '有' : '無'}</span>`,
        `<span class="azu-pill ${sf.not_found_exists ? 'ok' : 'warn'}">404.html：${sf.not_found_exists ? '有' : '缺少'}</span>`,
        sf.cname ? `<span class="azu-pill ok">CNAME：${esc(sf.cname)}</span>` : '',
      ].join('');
      renderPwa(r.pwa);
      renderList();
      if (state.pages.length) {
        state.selectedRel = state.pages[0].rel_path;
        renderList();
        renderPreview(state.pages[0]);
      } else {
        renderPreview(null);
      }
    } catch (err) { toast(err.message || '掃描失敗', true); }
  }

  document.querySelectorAll('[data-view]').forEach(btn => {
    btn.onclick = () => switchView(btn.dataset.view);
  });
  $('copyMdBtn').onclick = async () => {
    const r = state.lastReport;
    if (!r) { toast('請先執行掃描', true); return; }
    const s = r.summary || {};
    const pwa = r.pwa || {};
    const warns = (r.pages || []).filter(p => (p.warnings || []).length).slice(0, 20)
      .map(p => `- \`${p.rel_path}\` (${p.score} 分): ${p.warnings.join('、')}`);
    const pwaWarns = (pwa.warnings || []).map(w => `- ${w}`);
    const md = [
      '## Meta / OG、PWA 與 SEO 檢查報告',
      `- 掃描頁面：${s.page_count || 0}｜平均 SEO 分數：${s.avg_score || 0}｜PWA 分數：${s.pwa_score || 0}｜已擋 AI 爬蟲：${s.ai_bots_blocked || 0}｜Sitemap 網址：${s.sitemap_urls || 0}`,
      ...(pwaWarns.length ? ['', '### PWA / Manifest 提醒', ...pwaWarns] : []),
      ...(warns.length ? ['', '### 待補強頁面（前 20 筆）', ...warns] : []),
    ].join('\n');
    const ok = await window.azuCopyText(md);
    toast(ok ? '已複製 Markdown 報告' : '無法存取剪貼簿', !ok);
  };
  $('dlJsonBtn').onclick = () => {
    if (!state.lastReport) { toast('請先執行掃描', true); return; }
    window.azuDownloadFile('seo_inspector_report.json', state.lastReport, 'application/json');
    toast('已下載 JSON 報告');
  };
  $('scanBtn').onclick = runScan;
  $('pageFilter').oninput = renderList;
  $('onlyWarnChk').onchange = renderList;
  document.querySelectorAll('[data-plat]').forEach(btn => {
    btn.onclick = () => {
      state.platform = btn.dataset.plat;
      document.querySelectorAll('[data-plat]').forEach(b => b.classList.toggle('primary', b === btn));
      const cur = state.pages.find(x => x.rel_path === state.selectedRel);
      renderPreview(cur);
    };
  });

  window.azuInitRepoTool({ defaultRootUrl: '/api/seo/default-root', repoSel: 'repoSel', targetInput: 'targetDir', onScan: runScan });
  function syncSeoDraftCounters() {
    const tEl = $('seoDraftTitle'), dEl = $('seoDraftDesc');
    const tc = $('seoTitleCnt'), dc = $('seoDescCnt');
    if (tEl && tc) {
      const n = tEl.value.trim().length;
      tc.textContent = `${n} / 60`;
      tc.style.color = n === 0 ? 'var(--muted)' : (n > 60 ? 'var(--err)' : (n < 30 ? 'var(--warn)' : 'var(--ok)'));
    }
    if (dEl && dc) {
      const n = dEl.value.trim().length;
      dc.textContent = `${n} / 160`;
      dc.style.color = n === 0 ? 'var(--muted)' : (n > 160 ? 'var(--err)' : (n < 70 ? 'var(--warn)' : 'var(--ok)'));
    }
  }
  if ($('seoDraftTitle')) $('seoDraftTitle').addEventListener('input', syncSeoDraftCounters);
  if ($('seoDraftDesc')) $('seoDraftDesc').addEventListener('input', syncSeoDraftCounters);
  
