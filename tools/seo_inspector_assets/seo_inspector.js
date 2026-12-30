  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc ? window.azuEsc(s) : String(s == null ? '' : s);
  const toast = (msg, err) => { if (window.azuToast) window.azuToast(msg, !!err); };
  const api = (url, body) => window.azuApiJson(url, body);
  const state = {
    pages: [],
    selectedRel: '',
    platform: 'x',
    view: 'seo',
    targetDir: '',
    lastReport: null,
    statusFilter: 'all',
    groupFilter: 'all',
    sortBy: 'path',
    listMode: 'grouped',
    collapsedGroups: new Set(),
    allGroupKeys: [],
  };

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
      mp.innerHTML = '<div style="color:var(--muted);">' + azuT('seoi.not_scanned_yet', '尚未掃描。') + '</div>';
      sp.innerHTML = '';
      return;
    }
    const m = pwa.manifest || {};
    const sw = pwa.service_worker || {};
    $('pwaTabScore').textContent = azuT('seoi.pts', { p1: pwa.score || 0 }, '({p1} 分)');

    const fieldsHtml = Object.entries(m.fields || {}).map(([k, v]) =>
      `<div><code>${esc(k)}</code>：${v ? `<span class="azu-pill ok">${esc(v)}</span>` : '<span class="azu-pill warn">' + azuT('common.shared.missing', '缺少') + '</span>'}</div>`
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
              <span class="azu-pill ${ic.exists_on_disk ? 'ok' : 'err'}">${ic.exists_on_disk ? azuT('seoi.exists_on_disk', '本機存在') : azuT('seoi.missing_2', '缺檔')}</span>
              ${String(ic.purpose || '').includes('maskable') ? '<span class="azu-pill ok">maskable</span>' : ''}
            </div>
          </div>`;
        }).join('')}</div>`
      : '<div style="color:var(--muted);margin-top:6px;">' + azuT('seoi.no_icons_declared_in_manifest', 'Manifest 未宣告圖示。') + '</div>';

    mp.innerHTML = `
      <div class="site-badges" style="margin-top:0;margin-bottom:8px;">
        <span class="azu-pill ${m.exists ? 'ok' : 'err'}">Manifest：${m.exists ? esc(m.rel_path) : azuT('common.shared.missing', '缺少')}</span>
        <span class="azu-pill ${m.linked_in_html ? 'ok' : 'warn'}">${esc(azuT('seoi.html_link_ref_lbl', 'HTML link 參照：'))}${m.linked_in_html ? azuT('seoi.yes_short', '有') : azuT('seoi.not_detected', '未偵測')}</span>
        <span class="azu-pill ${m.has_192 ? 'ok' : 'warn'}">192x192: ${m.has_192 ? azuT('seoi.yes_short', '有') : azuT('seoi.missing_3', '缺')}</span>
        <span class="azu-pill ${m.has_512 ? 'ok' : 'warn'}">512x512: ${m.has_512 ? azuT('seoi.yes_short', '有') : azuT('seoi.missing_3', '缺')}</span>
        <span class="azu-pill ${m.has_maskable ? 'ok' : 'warn'}">maskable: ${m.has_maskable ? azuT('seoi.yes_short', '有') : azuT('seoi.no', '無')}</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;">${fieldsHtml || '<span style="color:var(--muted);">' + azuT('seoi.no_parseable_fields', '無可解析欄位') + '</span>'}</div>
      <div style="margin-top:10px;font-weight:700;">${esc(azuT('seoi.declared_icons_hdr', { p1: (m.icons || []).length }, '宣告圖示（{p1} 個）'))}</div>
      ${iconsHtml}
    `;

    const precacheHtml = (sw.precache_assets || []).length
      ? `<ul style="margin:6px 0 0;padding-left:18px;max-height:240px;overflow:auto;">${sw.precache_assets.map(a =>
          `<li class="mono">${esc(a.path)} <span class="azu-pill ${a.exists_on_disk ? 'ok' : 'err'}" style="font-size:10px;">${a.exists_on_disk ? 'OK' : azuT('seoi.missing_2', '缺檔')}</span></li>`
        ).join('')}</ul>`
      : '<div style="color:var(--muted);margin-top:4px;">' + azuT('seoi.no_static_precache_asset_array_detec', '未偵測到靜態預快取資源陣列。') + '</div>';
    const warnsHtml = (pwa.warnings || []).length
      ? `<ul style="margin:8px 0 0;padding-left:18px;color:var(--warn);">${pwa.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>`
      : '<div style="color:var(--ok);margin-top:8px;">' + azuT('seoi.all_pwa_manifest_and_service_worker', 'PWA Manifest 與 Service Worker 檢查項目皆通過。') + '</div>';

    sp.innerHTML = `
      <div class="site-badges" style="margin-top:0;margin-bottom:8px;">
        <span class="azu-pill ${sw.exists ? 'ok' : 'warn'}">${esc(azuT('seoi.sw_file_lbl', 'SW 檔案：'))}${sw.exists ? esc(sw.rel_path) : azuT('common.shared.missing', '缺少')}</span>
        <span class="azu-pill ${(sw.registered_in || []).length ? 'ok' : 'warn'}">${esc(azuT('seoi.sw_reg_lbl', '註冊呼叫：'))}${(sw.registered_in || []).length ? esc(sw.registered_in.join(', ')) : azuT('seoi.not_detected', '未偵測')}</span>
      </div>
      ${(sw.cache_names || []).length ? `<div><b>${azuT('seoi.cache_name', '快取名稱：')}</b><code>${esc(sw.cache_names.join(', '))}</code></div>` : ''}
      <div style="margin-top:8px;font-weight:700;"><span>${azuT('seoi.local_assets_referenced_in_sw', 'SW 內引用之本機資源')}</span> <span style="color:var(--muted);font-weight:400;">(${sw.precache_assets ? sw.precache_assets.length : 0})</span></div>
      ${precacheHtml}
      <div style="margin-top:10px;font-weight:700;">${azuT('seoi.pwa_advisories', 'PWA 提醒項目')}</div>
      ${warnsHtml}
    `;
  }

  function renderPreview(page) {
    const box = $('cardPreview');
    const det = $('pageDetail');
    if (!page) {
      box.innerHTML = '<div style="padding:18px;color:var(--muted);text-align:center;">' + azuT('seoi.select_an_html_page_from_the_left', '請從左側選擇一個 HTML 頁面。') + '</div>';
      det.innerHTML = '';
      if ($('seoDraftTitle') && $('seoDraftDesc')) {
        $('seoDraftTitle').value = '';
        $('seoDraftDesc').value = '';
        if (typeof syncSeoDraftCounters === 'function') syncSeoDraftCounters();
      }
      return;
    }
    const title = page.og.title || page.twitter.title || page.title || azuT('seoi.no_title', '(未設定標題)');
    if ($('seoDraftTitle') && $('seoDraftDesc')) {
      $('seoDraftTitle').value = (page.og.title || page.twitter.title || page.title || '');
      $('seoDraftDesc').value = (page.og.description || page.twitter.description || page.description || '');
      if (typeof syncSeoDraftCounters === 'function') syncSeoDraftCounters();
    }
    const desc = page.og.description || page.twitter.description || page.description || azuT('seoi.no_description', '(未設定描述)');
    const site = page.og.site_name || page.og.url || page.canonical || page.rel_path;
    const imgSrc = page.local_og_image
      ? `/api/seo/asset?target_dir=${encodeURIComponent(state.targetDir)}&rel=${encodeURIComponent(page.local_og_image)}`
      : '';
    const imgHtml = imgSrc
      ? `<img class="social-card-img" src="${imgSrc}" alt="OG preview" />`
      : `<div class="social-card-empty">${page.og.image ? azuT('seoi.external_img_not_local', '外部圖片（未於本機找到對應檔）') : azuT('seoi.og_image_not_set', '尚未設定 og:image')}</div>`;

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

    const exemptHtml = page.excluded
      ? `<div class="exempt-banner">${esc(azuT('seoi.exempt_banner_text', { p1: page.exclude_reason || azuT('common.shared.skip', '略過') }, '此頁面歸類為非公開／略過評分（{p1}），不計入全站平均 SEO 分數。'))}</div>`
      : (page.is_share_page
        ? `<div class="exempt-banner">${azuT('seoi.share_page_banner_html', '此頁面為公開 OG 分享頁（帶 <code>noindex, follow</code> 以避免重複收錄轉址殼），仍納入社群卡片與 Meta 品質評分。')}</div>`
        : '');
    const errs = Array.isArray(page.errors) ? page.errors : [];
    const advs = Array.isArray(page.advice) ? page.advice : (errs.length ? [] : (page.warnings || []));
    const issuesHtml = (errs.length || advs.length)
      ? [
          errs.length ? `<div style="margin-top:8px;font-weight:700;color:var(--err);">${esc(azuT('seoi.required_fixes_hdr', { p1: errs.length }, '必要修正 ({p1})'))}</div><ul style="margin:3px 0 0;padding-left:18px;color:var(--err);">${errs.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '',
          advs.length ? `<div style="margin-top:8px;font-weight:700;color:var(--warn);">${esc(azuT('seoi.recommended_opt_hdr', { p1: advs.length }, '建議優化 ({p1})'))}</div><ul style="margin:3px 0 0;padding-left:18px;color:var(--warn);">${advs.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '',
        ].join('')
      : '<div style="color:var(--ok);margin-top:8px;">' + azuT('seoi.primary_meta_og_favicon_tags_are_com', '此頁面的主要 Meta / OG / Favicon 標籤皆完整。') + '</div>';

    det.innerHTML = `
      <div style="font-family:var(--font-mono);font-size:11.5px;color:var(--muted);">${esc(page.rel_path)}</div>
      <div style="margin-top:6px;"><b>Canonical：</b><code>${esc(page.canonical || '-')}</code></div>
      <div><b>Twitter Card：</b><code>${esc(page.twitter.card || '-')}</code> · <b>Theme：</b><code>${esc(page.theme_color || '-')}</code></div>
      <div><b>OG Image：</b><code>${esc(page.og.image || '-')}</code></div>
      ${exemptHtml}
      ${issuesHtml}
    `;
  }

  function isFixCandidate(p) {
    return !p.excluded && ((p.warnings || []).length > 0 || p.score < 90);
  }

  function updateFilterCounters() {
    const all = state.pages || [];
    const counts = {
      all: all.length,
      fix: all.filter(isFixCandidate).length,
      good: all.filter(p => !p.excluded && p.score >= 90 && !(p.warnings || []).length).length,
      exempt: all.filter(p => p.excluded).length,
    };
    Object.entries(counts).forEach(([k, v]) => {
      const el = document.querySelector(`[data-cnt="${k}"]`);
      if (el) el.textContent = String(v);
    });
    const grpSel = $('groupFilter');
    if (grpSel) {
      const prev = state.groupFilter;
      const gMap = new Map();
      all.forEach(p => {
        const g = p.group || azuT('seoi.root_directory', '根目錄');
        gMap.set(g, (gMap.get(g) || 0) + 1);
      });
      const groups = Array.from(gMap.entries()).sort((a, b) => {
        if (a[0] === azuT('seoi.root_directory', '根目錄')) return -1;
        if (b[0] === azuT('seoi.root_directory', '根目錄')) return 1;
        return a[0].localeCompare(b[0]);
      });
      grpSel.innerHTML = `<option value="all">${esc(azuT('seoi.all_dir_groups', { p1: all.length }, '全部目錄分類 ({p1})'))}</option>` +
        groups.map(([g, n]) => `<option value="${esc(g)}">${esc(g)} (${n})</option>`).join('');
      grpSel.value = gMap.has(prev) ? prev : 'all';
      state.groupFilter = grpSel.value;
    }
  }

  function renderPageRowHtml(p, displayPath) {
    let badgeHtml;
    if (p.excluded) {
      badgeHtml = `<span class="azu-pill" style="flex:0 0 auto;font-size:11px;opacity:.8;" title="${esc(p.exclude_reason || azuT('common.shared.skip', '略過'))}">${esc(azuT('seoi.skip_reason_pill', { p1: p.exclude_reason || azuT('seoi.private', '非公開') }, '略過 · {p1}'))}</span>`;
    } else {
      const cls = p.score >= 90 ? 'ok' : (p.score >= 70 ? 'warn' : 'err');
      const shareTag = p.is_share_page
        ? `<span class="azu-pill" style="flex:0 0 auto;font-size:10px;opacity:.85;" title="${esc(azuT('seoi.share_page_tip', '公開 OG 分享頁 (noindex, follow)'))}">${esc(azuT('seoi.share_page_pill', '分享頁'))}</span>`
        : '';
      badgeHtml = `<span style="display:inline-flex;align-items:center;gap:4px;flex:0 0 auto;">${shareTag}<span class="azu-pill ${cls}" style="font-size:11px;">${esc(azuT('seoi.score_pts', { p1: p.score }, '{p1} 分'))}</span></span>`;
    }
    return `<div class="azu-list-item${p.rel_path === state.selectedRel ? ' active' : ''}" data-rel="${esc(p.rel_path)}">
      <div style="min-width:0;flex:1;">
        <div style="font-family:var(--font-mono);font-size:12px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${esc(p.rel_path)}">${esc(displayPath || p.rel_path)}</div>
        <div style="font-size:11.5px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(p.title || azuT('seoi.untitled', '(無標題)'))}</div>
      </div>
      ${badgeHtml}
    </div>`;
  }

  function buildFolderTree(rows) {
    const makeNode = (name, key) => ({ name, key, children: new Map(), files: [] });
    const rootFiles = [];
    const topFolders = new Map();

    rows.forEach((p) => {
      const parts = String(p.rel_path || '').split('/').filter(Boolean);
      if (parts.length <= 1) {
        rootFiles.push({ page: p, label: p.rel_path });
        return;
      }
      let curMap = topFolders;
      let curKey = '';
      for (let i = 0; i < parts.length - 1; i += 1) {
        const seg = parts[i];
        curKey = curKey ? `${curKey}/${seg}` : seg;
        if (!curMap.has(seg)) curMap.set(seg, makeNode(`${seg}/`, curKey));
        const node = curMap.get(seg);
        if (i === parts.length - 2) {
          node.files.push({ page: p, label: parts[parts.length - 1] });
        } else {
          curMap = node.children;
        }
      }
    });

    // Fold single-file leaf folders (e.g. api/proj/post/index.html -> post/index.html inside api/proj/)
    const compactNode = (node) => {
      const folded = [];
      for (const [seg, child] of Array.from(node.children.entries())) {
        compactNode(child);
        if (child.children.size === 0 && child.files.length === 1) {
          const only = child.files[0];
          folded.push({ page: only.page, label: `${seg}/${only.label}` });
          node.children.delete(seg);
        }
      }
      if (folded.length) node.files.push(...folded);
    };
    for (const top of topFolders.values()) compactNode(top);

    const nodes = [];
    if (rootFiles.length) {
      nodes.push({ name: azuT('seoi.root_directory', '根目錄'), key: '__root__', children: new Map(), files: rootFiles });
    }
    Array.from(topFolders.values())
      .sort((a, b) => a.name.localeCompare(b.name))
      .forEach((n) => nodes.push(n));
    return nodes;
  }

  function collectNodePages(node) {
    const out = node.files.map((f) => f.page);
    for (const ch of node.children.values()) out.push(...collectNodePages(ch));
    return out;
  }

  function renderFolderNode(node, depth, forceOpen, keyCollector) {
    keyCollector.push(node.key);
    const allPages = collectNodePages(node);
    const audited = allPages.filter((x) => !x.excluded);
    const fixCnt = allPages.filter(isFixCandidate).length;
    const avg = audited.length ? Math.round(audited.reduce((acc, x) => acc + x.score, 0) / audited.length) : null;
    const isOpen = forceOpen || !state.collapsedGroups.has(node.key);
    const metaBadges = [
      `<span>${esc(azuT('seoi.page_count_unit', { p1: allPages.length }, '{p1} 頁'))}</span>`,
      avg != null ? `<span class="azu-pill ${avg >= 90 ? 'ok' : (avg >= 70 ? 'warn' : 'err')}" style="font-size:10px;">${esc(azuT('seoi.avg_score_pill', { p1: avg }, '均 {p1} 分'))}</span>` : '<span class="azu-pill" style="font-size:10px;">' + azuT('common.shared.skip', '略過') + '</span>',
      fixCnt ? `<span class="azu-pill warn" style="font-size:10px;">${esc(azuT('seoi.to_fix_pill', { p1: fixCnt }, '待修 {p1}'))}</span>` : '',
    ].join('');
    const childHtml = Array.from(node.children.values())
      .sort((a, b) => a.name.localeCompare(b.name))
      .map((ch) => renderFolderNode(ch, depth + 1, forceOpen, keyCollector))
      .join('');
    const filesHtml = node.files.map((f) => renderPageRowHtml(f.page, f.label)).join('');
    const bodyHtml = depth === 0
      ? `${filesHtml}${childHtml ? `<div class="seo-tree-children">${childHtml}</div>` : ''}`
      : `<div class="seo-tree-children">${filesHtml}${childHtml}</div>`;
    return `<details class="seo-group-box${depth > 0 ? ' is-nested' : ''}" data-group-name="${esc(node.key)}"${isOpen ? ' open' : ''}>
      <summary class="seo-group-head">
        <span class="seo-group-chev">▶</span>
        <span class="mono">${esc(node.name)}</span>
        <span class="seo-group-meta">${metaBadges}</span>
      </summary>
      <div>${bodyHtml}</div>
    </details>`;
  }

  function bindListItemClicks(list) {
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

  function renderList() {
    const q = ($('pageFilter').value || '').trim().toLowerCase();
    const rows = state.pages.filter(p => {
      if (state.statusFilter === 'fix' && !isFixCandidate(p)) return false;
      if (state.statusFilter === 'good' && (p.excluded || p.score < 90 || (p.warnings || []).length > 0)) return false;
      if (state.statusFilter === 'exempt' && !p.excluded) return false;
      if (state.groupFilter !== 'all' && (p.group || azuT('seoi.root_directory', '根目錄')) !== state.groupFilter) return false;
      if (!q) return true;
      const hay = `${p.rel_path} ${p.title || ''} ${p.group || ''} ${p.exclude_reason || ''} ${(p.warnings || []).join(' ')}`.toLowerCase();
      return hay.includes(q);
    });

    if (state.sortBy === 'score_asc') {
      rows.sort((a, b) => (a.excluded ? 1 : 0) - (b.excluded ? 1 : 0) || a.score - b.score || a.rel_path.localeCompare(b.rel_path));
    } else if (state.sortBy === 'score_desc') {
      rows.sort((a, b) => (a.excluded ? 1 : 0) - (b.excluded ? 1 : 0) || b.score - a.score || a.rel_path.localeCompare(b.rel_path));
    }

    $('pageCount').textContent = azuT('seoi.pages', { p1: rows.length, p2: state.pages.length }, '（{p1} / {p2} 頁）');
    const list = $('pageList');
    const expBtn = $('btnExpandGroups');
    const colBtn = $('btnCollapseGroups');
    if (expBtn) expBtn.hidden = state.listMode !== 'grouped';
    if (colBtn) colBtn.hidden = state.listMode !== 'grouped';

    if (!rows.length) {
      list.innerHTML = '<div style="padding:18px;color:var(--muted);text-align:center;">' + azuT('seoi.no_matching_html_pages_found', '找不到符合條件的 HTML 頁面。') + '</div>';
      return;
    }

    if (state.listMode === 'flat') {
      list.innerHTML = rows.map(p => renderPageRowHtml(p)).join('');
      bindListItemClicks(list);
      return;
    }

    const treeNodes = buildFolderTree(rows);
    const keys = [];
    list.innerHTML = treeNodes.map((n) => renderFolderNode(n, 0, Boolean(q), keys)).join('');
    state.allGroupKeys = keys;

    list.querySelectorAll('details.seo-group-box').forEach(det => {
      det.addEventListener('toggle', () => {
        const g = det.dataset.groupName;
        if (!g) return;
        if (det.open) state.collapsedGroups.delete(g);
        else state.collapsedGroups.add(g);
      });
    });
    bindListItemClicks(list);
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
      const exSub = s.excluded_count ? azuT('seoi.scored_skipped', { p1: s.audited_count || 0, p2: s.excluded_count }, '（計分 {p1} / 略過 {p2}）') : '';
      $('statsRow').innerHTML = `
        <div class="azu-stat" title="${esc(exSub)}"><b>${s.page_count || 0}</b><span>${azuT('seoi.pages_scanned', '掃描頁面數')}</span></div>
        <div class="azu-stat" title="${azuT('seoi.public_audited_pages_only', '僅計算公開計分頁面')}"><b>${s.avg_score || 0}</b><span>${azuT('seoi.avg_seo_score', '平均 SEO 分數')}</span></div>
        <div class="azu-stat"><b>${s.pwa_score || 0}</b><span>${azuT('seoi.pwa_score', 'PWA 分數')}</span></div>
        <div class="azu-stat"><b>${s.ai_bots_blocked || 0}</b><span>${azuT('seoi.ai_bots_blocked', '已擋 AI 爬蟲')}</span></div>
        <div class="azu-stat"><b>${s.sitemap_urls || 0}</b><span>${azuT('seoi.sitemap_urls', 'Sitemap 網址')}</span></div>
      `;
      const rb = sf.robots || {};
      const sm = sf.sitemap || {};
      $('siteBadges').innerHTML = [
        `<span class="azu-pill ${rb.exists ? 'ok' : 'warn'}">robots.txt：${rb.exists ? azuT('seoi.configured_ai_crawler_s_blocked', { p1: (rb.ai_bots_blocked || []).length }, '已設（擋 {p1} 隻 AI 爬蟲）') : azuT('common.shared.missing', '缺少')}</span>`,
        `<span class="azu-pill ${sm.exists ? ((sm.missing_on_disk || []).length ? 'warn' : 'ok') : 'warn'}">sitemap.xml：${sm.exists ? azuT('seoi.item_s', { p1: sm.url_count, p2: (sm.missing_on_disk || []).length ? azuT('seoi.missing_locally', { p1: sm.missing_on_disk.length }, '（{p1} 筆本機無檔）') : '' }, '{p1} 筆{p2}') : azuT('common.shared.missing', '缺少')}</span>`,
        `<span class="azu-pill ${sf.feed_exists ? 'ok' : ''}">RSS / Atom Feed: ${sf.feed_exists ? azuT('seoi.yes_short', '有') : azuT('seoi.no', '無')}</span>`,
        `<span class="azu-pill ${sf.not_found_exists ? 'ok' : 'warn'}">404.html: ${sf.not_found_exists ? azuT('seoi.yes_short', '有') : azuT('common.shared.missing', '缺少')}</span>`,
        sf.cname ? `<span class="azu-pill ok">CNAME：${esc(sf.cname)}</span>` : '',
      ].join('');
      if (typeof window.azuApplyI18n === 'function') {
        window.azuApplyI18n($('statsRow'));
        window.azuApplyI18n($('siteBadges'));
      }
      renderPwa(r.pwa);
      updateFilterCounters();
      renderList();
      if (state.pages.length) {
        const firstAudited = state.pages.find(p => !p.excluded) || state.pages[0];
        state.selectedRel = firstAudited.rel_path;
        renderList();
        renderPreview(firstAudited);
      } else {
        renderPreview(null);
      }
    } catch (err) { toast(err.message || azuT('common.shared.scan_failed', '掃描失敗'), true); }
  }

  document.querySelectorAll('[data-view]').forEach(btn => {
    btn.onclick = () => switchView(btn.dataset.view);
  });
  document.querySelectorAll('[data-status]').forEach(btn => {
    btn.onclick = () => {
      state.statusFilter = btn.dataset.status || 'all';
      document.querySelectorAll('[data-status]').forEach(b => b.classList.toggle('active', b === btn));
      renderList();
    };
  });
  document.querySelectorAll('[data-list-mode]').forEach(btn => {
    btn.onclick = () => {
      state.listMode = btn.dataset.listMode || 'grouped';
      document.querySelectorAll('[data-list-mode]').forEach(b => b.classList.toggle('primary', b === btn));
      renderList();
    };
  });
  if ($('btnExpandGroups')) {
    $('btnExpandGroups').onclick = () => {
      state.collapsedGroups.clear();
      renderList();
    };
  }
  if ($('btnCollapseGroups')) {
    $('btnCollapseGroups').onclick = () => {
      (state.allGroupKeys || []).forEach(k => state.collapsedGroups.add(k));
      renderList();
    };
  }
  if ($('groupFilter')) {
    $('groupFilter').onchange = () => {
      state.groupFilter = $('groupFilter').value || 'all';
      renderList();
    };
  }
  if ($('pageSort')) {
    $('pageSort').onchange = () => {
      state.sortBy = $('pageSort').value || 'path';
      renderList();
    };
  }
  $('copyMdBtn').onclick = async () => {
    const r = state.lastReport;
    if (!r) { toast(azuT('common.shared.please_run_a_scan_first', '請先執行掃描'), true); return; }
    const s = r.summary || {};
    const pwa = r.pwa || {};
    const warns = (r.pages || []).filter(p => !p.excluded && (p.warnings || []).length).slice(0, 20)
      .map(p => azuT('seoi.pts_2', { p1: p.rel_path, p2: p.score, p3: p.warnings.join('、') }, '- \\`{p1}\\` ({p2} 分): {p3}'));
    const pwaWarns = (pwa.warnings || []).map(w => `- ${w}`);
    const md = [
      azuT('seoi.meta_og_pwa_seo_inspection_report', '## Meta / OG、PWA 與 SEO 檢查報告'),
      azuT('seoi.scanned_pages_scored_skipped_avg_seo', { p1: s.page_count || 0, p2: s.audited_count || 0, p3: s.excluded_count || 0, p4: s.avg_score || 0, p5: s.pwa_score || 0, p6: s.ai_bots_blocked || 0, p7: s.sitemap_urls || 0 }, '- 掃描頁面：{p1}（計分 {p2} / 略過 {p3}）｜平均 SEO 分數：{p4}｜PWA 分數：{p5}｜已擋 AI 爬蟲：{p6}｜Sitemap 網址：{p7}'),
      ...(pwaWarns.length ? ['', azuT('seoi.pwa_manifest_advisories', '### PWA / Manifest 提醒'), ...pwaWarns] : []),
      ...(warns.length ? ['', azuT('seoi.pages_needing_attention_top_20', '### 待補強頁面（前 20 筆）'), ...warns] : []),
    ].join('\n');
    const ok = await window.azuCopyText(md);
    toast(ok ? azuT('common.msg.copied_markdown_report', '已複製 Markdown 報告') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
  };
  $('dlJsonBtn').onclick = () => {
    if (!state.lastReport) { toast(azuT('common.shared.please_run_a_scan_first', '請先執行掃描'), true); return; }
    window.azuDownloadFile('seo_inspector_report.json', state.lastReport, 'application/json');
    toast(azuT('common.shared.downloaded_json_report', '已下載 JSON 報告'));
  };
  $('scanBtn').onclick = runScan;
  $('pageFilter').oninput = renderList;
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

window.addEventListener('azu:langchange', () => { try { updateFilterCounters(); renderList(); renderPwa(); renderPreview(); } catch (_) {} });
