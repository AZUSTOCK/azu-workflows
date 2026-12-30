(() => {
  'use strict';
  window.__SEO_PREVIEW__ = function createSeoPreview(ctx) {
    const { state, $, esc, mediaLabel, REASON_LABELS, renderGlobalInputs, updateDirtyUI, renderRuleWidgets } = ctx;

  function matchesFilter(node, query, filterMode) {
    if (state.activeLockRuleFilter !== null) {
      const matched = Array.isArray(node.matched_lock_rules) && node.matched_lock_rules.includes(state.activeLockRuleFilter);
      if (!matched) return false;
    }
    if (query) {
      const hay = `${node.id} ${node.key} ${node.title} ${node.category || ''} ${node.category_label || ''}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    if (filterMode === 'included') return Boolean(node.included);
    if (filterMode === 'excluded') return !node.included;
    if (filterMode === 'override') return Boolean(node.override && ('include' in node.override || node.override.lastmod));
    if (filterMode === 'wip') return Boolean(node.is_wip);
    if (filterMode === 'locked') return Boolean(node.locked_excluded);
    return true;
  }

  function getFilteredTreeNodes() {
    const q = $('inp-tree-search').value.trim().toLowerCase();
    const mode = $('sel-tree-filter').value;
    const catFilter = ($('sel-tree-cat') && !$('sel-tree-cat').hidden) ? $('sel-tree-cat').value : 'all';
    const out = [];
    for (const proj of state.tree) {
      if (catFilter !== 'all' && String(proj.category || '').toLowerCase() !== catFilter.toLowerCase()) continue;
      const projMatch = matchesFilter(proj, q, mode);
      const artMatches = (proj.articles || []).filter((a) => matchesFilter(a, q, mode));
      if (!projMatch && !artMatches.length) continue;
      out.push({ proj, projMatch, artMatches });
    }
    return out;
  }

  function renderNodeRow(node, isProject) {
    const statusTag = node.locked_excluded
      ? `<span class="tag is-lock">${esc(azuT('seo.tag_sys_lock', '系統鎖定'))}</span>`
      : node.included
        ? `<span class="tag is-ok">${esc(azuT('seo.tag_indexed', '收錄'))}</span>`
        : '<span class="tag is-warn">' + azuT('seo.exclude', '排除') + '</span>';

    const reasonTags = (node.reasons || [])
      .map((r) => `<span class="tag">${esc(REASON_LABELS[r] || r)}</span>`)
      .join('');

    const overrideVal = node.override && typeof node.override.include === 'boolean'
      ? (node.override.include ? 'include' : 'exclude')
      : 'auto';

    const selectHtml = node.locked_excluded
      ? `<select class="azu-select" disabled title="${esc(azuT('seo.lock_exclude_tip', '安全底線鎖定，不可開啟'))}"><option>${esc(azuT('seo.lock_exclude_opt', '鎖定排除'))}</option></select>`
      : `<select class="azu-select" data-ov-key="${esc(node.key)}" data-ov-state="${overrideVal}">
           <option value="auto"${overrideVal === 'auto' ? ' selected' : ''}>${azuT('seo.follow_rule', '跟隨規則')}</option>
           <option value="include"${overrideVal === 'include' ? ' selected' : ''}>${azuT('seo.force_include', '強制收錄')}</option>
           <option value="exclude"${overrideVal === 'exclude' ? ' selected' : ''}>${azuT('seo.manually_excluded', '手動排除')}</option>
         </select>`;

    const dateVal = (node.override && node.override.lastmod) ? node.override.lastmod : '';
    const datePlaceholder = node.default_lastmod || node.date || 'YYYY-MM-DD';
    const dateHtml = node.locked_excluded
      ? ''
      : `<input class="azu-input date-input" type="text" data-lm-key="${esc(node.key)}" value="${esc(dateVal)}" placeholder="${esc(datePlaceholder)}" title="${azuT('seo.optional_manually_set_lastmod_yyyy_m', '選填：手動指定 lastmod (YYYY-MM-DD)，留空則沿用內容日期')}" />`;

    const toggleHtml = isProject
      ? `<button type="button" class="toggle-btn" data-toggle-proj="${esc(node.id)}" aria-label="${azuT('seo.expand_or_collapse_articles', '展開或收合文章')}">${state.openProjects.has(node.id) ? '▾' : '▸'}</button>`
      : '';

    const catTag = isProject && node.category_label
      ? `<span class="tag">${esc(node.category_label)}</span>`
      : '';

    const decisionNote = node.decision_reason && (!node.included || node.locked_excluded || (node.override && typeof node.override.include === 'boolean'))
      ? `<div class="item-decision-note">${esc(node.decision_reason)}</div>`
      : '';

    return `
      <div class="${isProject ? 'proj-row' : 'art-row'}" title="${esc(node.decision_reason || '')}">
        ${toggleHtml}
        <div class="item-main">
          <div class="item-title-line">
            <span class="item-title">${esc(node.title)}</span>
            <span class="item-id">${esc(node.id)}</span>
            ${catTag}
            ${statusTag}
            ${reasonTags}
          </div>
          ${decisionNote}
        </div>
        <div class="item-controls">
          ${dateHtml}
          ${selectHtml}
        </div>
      </div>
    `;
  }

  function renderTree() {
    const q = $('inp-tree-search').value.trim().toLowerCase();
    const mode = $('sel-tree-filter').value;
    const container = $('content-tree');
    const filtered = getFilteredTreeNodes();
    const htmlParts = [];
    let visibleCount = 0;

    for (const { proj, projMatch, artMatches } of filtered) {
      visibleCount += 1 + artMatches.length;
      const isOpen = state.openProjects.has(proj.id) || Boolean(q || mode !== 'all' || state.activeLockRuleFilter !== null);
      const artsToShow = (q || mode !== 'all' || state.activeLockRuleFilter !== null) && !projMatch ? artMatches : (proj.articles || []);
      const artHtml = isOpen && artsToShow.length
        ? `<div class="art-list">${artsToShow.map((a) => renderNodeRow(a, false)).join('')}</div>`
        : '';

      htmlParts.push(`
        <div class="proj-node${isOpen ? ' is-open' : ''}">
          ${renderNodeRow(proj, true)}
          ${artHtml}
        </div>
      `);
    }

    container.innerHTML = htmlParts.length
      ? htmlParts.join('')
      : '<div class="empty-state">' + azuT('seo.no_projects_or_articles_match_the_cu', '沒有符合篩選條件的專案或文章。') + '</div>';

    const ovCount = Object.keys(state.seo.sitemap.overrides || {}).length;
    $('tree-summary').textContent = azuT('seo.showing_item_s_manual_override_s', { p1: visibleCount, p2: ovCount }, '顯示 {p1} 項｜手動覆寫 {p2} 項');
  }

  function renderPreview() {
    const st = state.preview.stats || {};
    const tr = (s) => (typeof window.azuTranslateText === 'function' ? window.azuTranslateText(s) : s);
    const pairLabel = tr(state.mode === 'generic_static'
      ? azuT('seo.folders_pages', { p1: st.project_urls ?? 0, p2: st.article_urls ?? 0 }, '目錄 {p1} / 頁面 {p2}')
      : azuT('seo.projects_articles', { p1: st.project_urls ?? 0, p2: st.article_urls ?? 0 }, '專案 {p1} / 文章 {p2}'));
    $('stats-pill').textContent =
      tr(azuT('seo.indexed_url_s_media_blocked', { p1: st.total_urls ?? 0, p2: pairLabel, p3: st.media_blocked ?? 0, p4: st.media_total ?? 0 }, '收錄 {p1} 網址（{p2}）｜媒體封鎖 {p3}/{p4}'));

    $('code-sitemap').textContent = state.preview.sitemap_xml || '';
    $('code-robots').textContent = state.preview.robots_txt || '';

    renderMediaAudit();
    renderSeoAudit();
    renderDiffTab();
  }

  function getFilteredMediaFiles() {
    const typeFilter = $('sel-media-type').value;
    const statusFilter = $('sel-media-status').value;
    const q = $('inp-media-search').value.trim().toLowerCase();
    return state.mediaFiles.filter((m) => {
      if (typeFilter !== 'all' && m.type !== typeFilter) return false;
      if (statusFilter === 'blocked' && !m.blocked) return false;
      if (statusFilter === 'allowed' && m.blocked) return false;
      const mpath = String(m.path || m.url_path || m.rel_path || '');
      if (q && !mpath.toLowerCase().includes(q) && !String(m.ext || '').toLowerCase().includes(q)) return false;
      return true;
    });
  }

  function renderMediaAudit() {
    const filtered = getFilteredMediaFiles();
    $('tab-media-badge').textContent = String(state.mediaFiles.length);
    const list = $('media-audit-list');
    if (!filtered.length) {
      list.innerHTML = '<div class="empty-state">' + azuT('seo.no_media_files_match_the_current_fil', '沒有符合篩選條件的媒體檔案。') + '</div>';
      return;
    }
    list.innerHTML = filtered.map((m) => `
      <div class="pdf-row">
        <div class="media-row-main">
          <span class="tag">${esc(mediaLabel(m.type))}</span>
          <code class="media-row-path">${esc(m.path || m.url_path || m.rel_path || "")}</code>
        </div>
        <div>
          ${m.blocked
            ? `<span class="tag is-ok">${esc(azuT('seo.blocked', { p1: m.matched_rule }, '已封鎖 ({p1})'))}</span>`
            : m.matched_type === 'allow'
              ? `<span class="tag is-warn">${esc(azuT('seo.allowlist', { p1: m.matched_rule }, '白名單允許 ({p1})'))}</span>`
              : '<span class="tag is-danger">' + azuT('seo.indexable', '允許索引') + '</span>'}
        </div>
      </div>
    `).join('');
  }

  function renderSeoAudit() {
    const audit = state.seoAudit || { issues: [], total: 0, warn_count: 0 };
    $('tab-audit-badge').textContent = String(audit.total || 0);
    const list = $('seo-audit-list');
    if (!audit.issues || !audit.issues.length) {
      list.innerHTML = '<div class="empty-state">' + azuT('seo.no_seo_audit_issues_detected', '目前沒有偵測到 SEO 健檢問題。') + '</div>';
      return;
    }
    list.innerHTML = audit.issues.map((item) => `
      <div class="audit-row">
        <div class="audit-row-head">
          <span class="tag ${item.severity === 'warn' ? 'is-warn' : 'is-lock'}">${item.severity === 'warn' ? azuT('seo.severity_warn', '建議處理') : azuT('seo.notice', '提示')}</span>
          <span class="item-title">${esc(item.title)}</span>
          <code class="item-id">${esc(item.key)}</code>
        </div>
        <div class="audit-row-msg">${esc(item.message)}</div>
      </div>
    `).join('');
  }

  function countDiffStats(diffText) {
    let added = 0;
    let removed = 0;
    for (const line of String(diffText || '').split('\n')) {
      if (line.startsWith('+') && !line.startsWith('+++')) added += 1;
      else if (line.startsWith('-') && !line.startsWith('---')) removed += 1;
    }
    return { added, removed };
  }

  function buildPreviewFileDiffs(includeOutputs = true) {
    const fe = state.fileExists || { config: true, sitemap: true, robots: true };
    const prefix = state.outputRel ? `${state.outputRel}/` : '';
    const list = [];
    if (state.mode === 'generic_static' && state.preview && state.preview.config_diff) {
      list.push({
        title: state.configRel || '.azu-seo.json',
        status: fe.config ? 'modified' : 'added',
        text: state.preview.config_diff,
      });
    }
    if (includeOutputs) {
      if (state.preview && state.preview.sitemap_diff) {
        list.push({
          title: `${prefix}sitemap.xml`,
          status: fe.sitemap ? 'modified' : 'added',
          text: state.preview.sitemap_diff,
        });
      }
      if (state.preview && state.preview.robots_diff) {
        list.push({
          title: `${prefix}robots.txt`,
          status: fe.robots ? 'modified' : 'added',
          text: state.preview.robots_diff,
        });
      }
    }
    return list;
  }

  function renderDiffTab() {
    const diffs = buildPreviewFileDiffs(true);
    $('tab-diff-badge').textContent = String(diffs.length);

    const diffView = $('diff-view');
    if (!diffs.length) {
      diffView.innerHTML = '<div class="empty-state">' + azuT('seo.preview_matches_the_current_config_a', '目前預覽結果與磁碟上的設定與 SEO 檔案完全一致。') + '</div>';
      return;
    }

    if (window.AzuDiffUI && typeof window.AzuDiffUI.renderFileDiffs === 'function') {
      const fileDiffs = diffs.map((d) => ({
        path: d.title,
        status: d.status,
        has_changes: true,
        diff_text: d.text,
        ...countDiffStats(d.text),
      }));
      window.AzuDiffUI.renderFileDiffs(diffView, fileDiffs, { noInnerScroll: true });
      return;
    }

    diffView.innerHTML = diffs.map((d) => {
      const colored = d.text.split('\n').map((line) => {
        if (line.startsWith('+') && !line.startsWith('+++')) return `<span class="diff-add">${esc(line)}</span>`;
        if (line.startsWith('-') && !line.startsWith('---')) return `<span class="diff-del">${esc(line)}</span>`;
        return esc(line);
      }).join('\n');
      return `<div class="diff-block"><div class="diff-head">${esc(d.title)}</div><pre class="diff-pre">${colored}</pre></div>`;
    }).join('');
  }

  function renderAll({ skipFormSync = false } = {}) {
    if (!skipFormSync) {
      renderGlobalInputs();
    }
    renderRuleWidgets();
    renderTree();
    renderPreview();
    updateDirtyUI();
  }


    return {
      matchesFilter,
      getFilteredTreeNodes,
      renderNodeRow,
      renderTree,
      renderPreview,
      getFilteredMediaFiles,
      renderMediaAudit,
      renderSeoAudit,
      countDiffStats,
      buildPreviewFileDiffs,
      renderDiffTab,
      renderAll,
    };
  };
})();
