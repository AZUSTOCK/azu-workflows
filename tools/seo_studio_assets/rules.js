(() => {
  'use strict';
  window.__SEO_RULES__ = function createSeoRules(ctx) {
    const { state, $, esc, mediaLabel, REASON_LABELS, LOCK_RULE_UI, schedulePreview, renderTree } = ctx;

  function syncLockRuleAddUI() {
    const sel = $('sel-lock-rule-type');
    const keyInp = $('inp-lock-rule-key');
    const eqEl = $('lock-rule-eq');
    const valInp = $('inp-lock-rule-val');
    const hintEl = $('lock-rule-hint');
    if (!sel || !keyInp) return;
    const isGeneric = state.mode === 'generic_static';
    const curOpt = sel.options[sel.selectedIndex];
    if (isGeneric && curOpt && curOpt.getAttribute('data-azu-only') === '1') {
      sel.value = 'path_glob';
    }
    const spec = LOCK_RULE_UI[sel.value] || LOCK_RULE_UI.path_glob;
    const fieldWrap = $('lock-field-wrap');
    const pickerBtn = $('btn-lock-field-picker');
    if (fieldWrap) fieldWrap.hidden = !spec.showKey;
    keyInp.hidden = !spec.showKey;
    if (spec.keyPh) keyInp.placeholder = spec.keyPh;
    if (eqEl) eqEl.hidden = !spec.showVal;
    if (valInp) {
      valInp.hidden = !spec.showVal;
      if (spec.valPh) valInp.placeholder = spec.valPh;
    }
    if (hintEl) hintEl.textContent = spec.hint || '';
    const useFields = (sel.value === 'field_truthy' || sel.value === 'field_equals') && (state.availableFieldMeta || []).length > 0;
    if (pickerBtn) pickerBtn.hidden = !useFields;
    if (fieldWrap) fieldWrap.classList.toggle('has-picker', useFields);
    if (!useFields) closeFieldCascade();
  }

  const FIELD_CAT_ORDER = [
    { id: 'visibility', get label() { return azuT('seo.visibility_access', '可見性與權限'); }},
    { id: 'status', get label() { return azuT('seo.status_flags', '狀態與旗標'); }},
    { id: 'taxonomy', get label() { return azuT('seo.taxonomy_ordering', '分類與排序'); }},
    { id: 'meta', get label() { return azuT('seo.paths_metadata', '路徑與中繼資訊'); }},
    { id: 'custom', get label() { return azuT('seo.other_custom_fields', '其他自訂欄位'); }},
  ];
  const FIELD_CAT_LABELS = Object.fromEntries(FIELD_CAT_ORDER.map((c) => [c.id, c.label]));
  let _fcPop = null;
  let _fcSub = null;
  let _fcActiveCat = '';

  function ensureFieldCascadeEls() {
    if (!_fcPop) {
      _fcPop = document.createElement('div');
      _fcPop.className = 'field-cascade-pop';
      _fcPop.setAttribute('role', 'menu');
      document.body.appendChild(_fcPop);
    }
    if (!_fcSub) {
      _fcSub = document.createElement('div');
      _fcSub.className = 'field-cascade-sub';
      _fcSub.setAttribute('role', 'menu');
      document.body.appendChild(_fcSub);
    }
  }

  function closeFieldCascade() {
    if (_fcPop) _fcPop.classList.remove('open');
    if (_fcSub) _fcSub.classList.remove('open');
    _fcActiveCat = '';
    const btn = $('btn-lock-field-picker');
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }

  function pickFieldValue(fieldName) {
    const keyInp = $('inp-lock-rule-key');
    if (keyInp) keyInp.value = fieldName;
    closeFieldCascade();
    const sel = $('sel-lock-rule-type');
    const nextEl = sel && sel.value === 'field_equals' ? $('inp-lock-rule-val') : $('inp-lock-rule-label');
    if (nextEl && !nextEl.hidden) nextEl.focus();
  }

  function positionPopBelowAnchor(pop, anchor) {
    const rect = anchor.getBoundingClientRect();
    pop.style.left = '0px';
    pop.style.top = '0px';
    pop.classList.add('open');
    const pw = pop.offsetWidth || 220;
    const ph = pop.offsetHeight || 220;
    let left = Math.max(8, Math.min(rect.left, window.innerWidth - pw - 8));
    let top = rect.bottom + 6;
    if (top + ph > window.innerHeight - 10 && rect.top - ph - 6 >= 8) {
      top = rect.top - ph - 6;
    }
    pop.style.left = `${Math.round(left)}px`;
    pop.style.top = `${Math.round(top)}px`;
  }

  function openFieldSubmenu(catId, catBtn, groups) {
    ensureFieldCascadeEls();
    const items = groups[catId] || [];
    _fcActiveCat = catId;
    _fcPop.querySelectorAll('[data-fc-cat]').forEach((b) => {
      b.classList.toggle('is-active', b.dataset.fcCat === catId);
    });
    _fcSub.innerHTML = `<div class="field-cascade-head"><span>${esc(FIELD_CAT_LABELS[catId] || catId)}</span><span>${items.length}</span></div>` +
      items.map((f) => `<button type="button" class="field-cascade-item" data-fc-val="${esc(f.name)}"><span class="fc-name">${esc(f.name)}</span><span class="fc-meta"><span class="fc-type">${esc(f.type || 'str')}</span><span>×${Number(f.count || 1)}</span></span></button>`).join('');
    _fcSub.querySelectorAll('[data-fc-val]').forEach((b) => {
      b.addEventListener('click', () => pickFieldValue(b.dataset.fcVal));
    });
    _fcSub.style.left = '0px';
    _fcSub.style.top = '0px';
    _fcSub.classList.add('open');
    const pRect = _fcPop.getBoundingClientRect();
    const cRect = catBtn.getBoundingClientRect();
    const sw = _fcSub.offsetWidth || 220;
    const sh = _fcSub.offsetHeight || 200;
    let left = pRect.right + 6;
    if (left + sw > window.innerWidth - 8) left = Math.max(8, pRect.left - sw - 6);
    let top = Math.max(8, Math.min(cRect.top - 6, window.innerHeight - sh - 8));
    _fcSub.style.left = `${Math.round(left)}px`;
    _fcSub.style.top = `${Math.round(top)}px`;
  }

  function openFieldCascade(filterQuery) {
    const sel = $('sel-lock-rule-type');
    const wrap = $('lock-field-wrap');
    if (!sel || !wrap) return;
    const isFieldMode = sel.value === 'field_truthy' || sel.value === 'field_equals';
    const meta = state.availableFieldMeta || [];
    if (!isFieldMode || !meta.length) { closeFieldCascade(); return; }
    ensureFieldCascadeEls();
    const q = String(filterQuery || '').trim().toLowerCase();
    const btn = $('btn-lock-field-picker');
    if (btn) btn.setAttribute('aria-expanded', 'true');

    if (q) {
      _fcSub.classList.remove('open');
      const matched = meta.filter((f) => f.name.toLowerCase().includes(q) || (FIELD_CAT_LABELS[f.category] || '').toLowerCase().includes(q));
      _fcPop.innerHTML = `<div class="field-cascade-head"><span>${azuT('seo.search_fields', '搜尋欄位')}</span><span>${matched.length}</span></div>` + (
        matched.length
          ? matched.map((f) => `<button type="button" class="field-cascade-item" data-fc-val="${esc(f.name)}"><span class="fc-name">${esc(f.name)}</span><span class="fc-meta"><span class="fc-type">${esc(FIELD_CAT_LABELS[f.category] || f.category)}</span><span>${esc(f.type || 'str')}</span></span></button>`).join('')
          : '<div class="field-cascade-empty">' + azuT('seo.no_matching_fields_you_can_type_one', '找不到符合的欄位（可直接手動輸入）') + '</div>'
      );
      _fcPop.querySelectorAll('[data-fc-val]').forEach((b) => {
        b.addEventListener('click', () => pickFieldValue(b.dataset.fcVal));
      });
      positionPopBelowAnchor(_fcPop, wrap);
      return;
    }

    const groups = {};
    meta.forEach((f) => {
      const cid = FIELD_CAT_LABELS[f.category] ? f.category : 'custom';
      (groups[cid] = groups[cid] || []).push(f);
    });
    const activeCats = FIELD_CAT_ORDER.filter((c) => (groups[c.id] || []).length > 0);
    _fcPop.innerHTML = `<div class="field-cascade-head"><span>${azuT('seo.project_field_categories', '專案欄位分類')}</span><span>${meta.length}</span></div>` +
      activeCats.map((c) => `<button type="button" class="field-cascade-item" data-fc-cat="${esc(c.id)}"><span>${esc(c.label)}</span><span class="fc-meta"><span class="fc-type">${groups[c.id].length}</span><span class="fc-arrow">›</span></span></button>`).join('');
    positionPopBelowAnchor(_fcPop, wrap);
    const catBtns = Array.from(_fcPop.querySelectorAll('[data-fc-cat]'));
    catBtns.forEach((cb) => {
      cb.addEventListener('mouseenter', () => openFieldSubmenu(cb.dataset.fcCat, cb, groups));
      cb.addEventListener('click', (e) => { e.stopPropagation(); openFieldSubmenu(cb.dataset.fcCat, cb, groups); });
    });
    if (catBtns.length) {
      openFieldSubmenu(catBtns[0].dataset.fcCat, catBtns[0], groups);
    }
  }

  function describeLockRule(r) {
    if (r.type === 'meta_noindex') return azuT('seo.page_has_noindex_meta_tag', '網頁含 noindex 標籤');
    if (r.type === 'path_glob') return azuT('seo.path_matches', { p1: r.pattern || '' }, '路徑符合「{p1}」');
    if (r.type === 'meta_match') return r.value ? azuT('seo.meta_contains', { p1: r.name, p2: r.value }, 'Meta「{p1}」包含「{p2}」') : azuT('seo.has_meta', { p1: r.name }, '含有 Meta「{p1}」');
    if (r.type === 'field_truthy') return azuT('seo.field_is_truthy', { p1: r.field }, '欄位「{p1}」已啟用');
    if (r.type === 'field_equals') return azuT('seo.field_equals', { p1: r.field, p2: r.value || '' }, '欄位「{p1}」為「{p2}」');
    return r.type || '';
  }

  function getEditableLockRules() {
    if (Array.isArray(state.seo && state.seo.sitemap && state.seo.sitemap.lock_rules)) {
      return state.seo.sitemap.lock_rules;
    }
    return state.effectiveLockRules || [];
  }

  function renderLockRules() {
    const list = $('lock-rules-list');
    const cntEl = $('lock-rules-count');
    const srcEl = $('lock-rules-source');
    if (!list) return;
    const rules = getEditableLockRules();
    const activeCount = rules.filter((r) => r.enabled !== false).length;
    const hits = state.lockRuleHits || [];
    const totalHits = hits.reduce((a, b) => a + (Number(b) || 0), 0);
    if (srcEl) {
      if (state.lockRulesSource === 'config') {
        srcEl.textContent = azuT('seo.from', { p1: state.configRel || azuT('seo.config_file', '設定檔') }, '來自 {p1}');
      } else {
        srcEl.textContent = rules.length ? azuT('seo.generic_default', '通用預設') : azuT('common.shared.not_set', '尚未設定');
      }
    }
    if (cntEl) {
      cntEl.textContent = rules.length
        ? azuT('seo.enabled_matched', { p1: activeCount, p2: rules.length, p3: totalHits }, '啟用 {p1}/{p2} 條・命中 {p3} 筆')
        : azuT('seo.k_0_rules', '0 條規則');
    }
    if (!rules.length) {
      list.innerHTML = '<div class="muted">' + azuT('seo.no_mandatory_lock_rules_configured_a', '目前未設定任何強制鎖定條件（所有項目皆可由下方清單手動覆寫）。可於下方新增此專案專屬的排除規則。') + '</div>';
      return;
    }
    list.innerHTML = rules.map((r, idx) => {
      const h = Number(hits[idx] || 0);
      const isFiltering = state.activeLockRuleFilter === idx;
      const hitCls = `lock-hit-btn${h > 0 ? ' has-hits' : ''}${isFiltering ? ' is-active' : ''}`;
      const hitTitle = h > 0
        ? (isFiltering ? azuT('seo.click_clear_filter', '點擊取消篩選') : azuT('seo.click_to_show_only_the_item_s_locked', { p1: h }, '點擊在下方清單只顯示被此規則鎖定的 {p1} 筆項目'))
        : azuT('seo.no_items_currently_match_this_rule', '目前沒有項目命中此規則');
      return `
      <div class="lock-rule-row">
        <label class="lock-rule-main">
          <input type="checkbox" data-lock-toggle="${idx}"${r.enabled !== false ? ' checked' : ''} />
          <span class="tag">${esc(REASON_LABELS[r.label] || r.label || r.type)}</span>
          <span class="muted mono">${esc(describeLockRule(r))}</span>
        </label>
        <div class="lock-rule-acts">
          <button type="button" class="${hitCls}" data-lock-filter="${idx}"${h === 0 && !isFiltering ? ' disabled' : ''} title="${esc(hitTitle)}">${isFiltering ? azuT('seo.filtered', { p1: h }, '篩選中 ({p1})') : azuT('seo.matched', { p1: h }, '命中 {p1} 筆')}</button>
          <button type="button" class="azu-btn xs" data-lock-del="${idx}" title="${azuT('seo.remove_this_lock_rule', '移除此鎖定條件')}">${azuSvg("x", "12px", "×")}</button>
        </div>
      </div>
    `;
    }).join('');
  }

  function renderRuleWidgets() {
    renderCategoryExcludeChips();
    renderLockRules();
    renderMediaPolicyMatrix();
    renderMediaFolderChips();
    Object.keys(ROBOTS_CHIP_LISTS).forEach(renderRobotsChipList);
    const advCountEl = $('adv-rules-count');
    if (advCountEl) {
      const rb = state.seo.robots || {};
      const totalAdv = (rb.blocked_extensions || []).length
        + (rb.custom_allow || []).length
        + (rb.custom_disallow || []).length
        + (rb.extra_sitemaps || []).length;
      advCountEl.textContent = totalAdv ? azuT('seo.custom_rule_s_configured', { p1: totalAdv }, '已設 {p1} 條自訂規則') : azuT('seo.k_0_custom_rules', '0 條自訂規則');
    }
    const catSel = $('sel-tree-cat');
    if (catSel) {
      const prev = catSel.value || 'all';
      const opts = ['<option value="all">' + azuT('seo.all_categories', '全部分類') + '</option>'].concat(
        state.categories.map((c) => `<option value="${esc(c.id)}">${esc(c.label)} (${c.projects}/${c.articles})</option>`)
      );
      catSel.innerHTML = opts.join('');
      if (Array.from(catSel.options).some((o) => o.value === prev)) catSel.value = prev;
    }
  }

  function renderCategoryExcludeChips() {
    const excluded = new Set((state.seo.sitemap.exclude_categories || []).map((c) => c.toLowerCase()));
    const box = $('cat-exclude-box');
    const grid = $('category-chip-grid');
    if (!state.categories.length) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    $('cat-exclude-count').textContent = excluded.size ? azuT('seo.excluded_category_ies', { p1: excluded.size }, '已排除 {p1} 個分類') : azuT('seo.all_categories_enabled_by_default', '全部分類預設啟用');
    grid.innerHTML = state.categories.map((c) => {
      const active = excluded.has(c.id.toLowerCase());
      return `
        <button type="button" class="toggle-chip${active ? ' is-active' : ''}" data-cat-toggle="${esc(c.id)}" title="${esc(active ? azuT('seo.click_restore_index', '點擊恢復收錄') : azuT('seo.click_to_bulk_exclude', '點擊整批排除'))}">
          <span>${esc(c.label)}</span>
          <span class="muted">(${c.projects}/${c.articles})</span>
        </button>
      `;
    }).join('');
  }

  function renderMediaPolicyMatrix() {
    const mp = state.seo.robots.media_policies || {};
    const matrix = $('media-policy-matrix');
    const types = state.mediaTypes;

    const totalMedia = types.reduce((acc, t) => acc + (t.total || 0), 0);
    const totalBlocked = types.reduce((acc, t) => acc + (t.blocked || 0), 0);
    $('media-matrix-summary').textContent = azuT('seo.detected_media_file_s_site_wide_bloc', { p1: totalMedia, p2: totalBlocked, p3: totalMedia - totalBlocked }, '全站偵測 {p1} 媒體檔（封鎖 {p2} / 允許 {p3}）');

    matrix.innerHTML = types.map((t) => {
      const pol = mp[t.id] || (t.id === 'pdf' ? state.seo.robots.pdf_policy : 'allow') || 'allow';
      const extsStr = (t.extensions || []).join(' ');
      const countBadge = t.total
        ? `<span class="tag ${t.blocked === t.total ? 'is-ok' : (t.blocked > 0 ? 'is-warn' : 'is-lock')}">${esc(azuT('seo.blocked_ratio_tag', { p1: t.blocked, p2: t.total }, '{p1}/{p2} 封鎖'))}</span>`
        : '<span class="tag">' + azuT('seo.k_0_files', '0 檔') + '</span>';
      return `
        <div class="media-policy-row">
          <div class="media-policy-meta">
            <span class="media-policy-label">${esc(t.label)}</span>
            ${countBadge}
            <span class="media-exts">${esc(extsStr)}</span>
          </div>
          <select class="azu-select" data-media-policy="${esc(t.id)}">
            <option value="block_all"${pol === 'block_all' ? ' selected' : ''}>${azuT('seo.block_site_wide', '全站封鎖')}</option>
            <option value="block_paths"${pol === 'block_paths' ? ' selected' : ''}>${azuT('seo.block_selected_folders_only', '僅封鎖指定資料夾')}</option>
            <option value="allow"${pol === 'allow' ? ' selected' : ''}>${azuT('seo.allow_all', '全部允許')}</option>
          </select>
        </div>
      `;
    }).join('');
  }

  function renderMediaFolderChips() {
    const rb = state.seo.robots;
    const mp = rb.media_policies || {};
    const needsPaths = Object.values(mp).some((v) => v === 'block_paths') || rb.pdf_policy === 'block_paths';
    const box = $('media-paths-box');
    box.hidden = !needsPaths;
    if (!needsPaths) return;

    const selected = new Set([...(rb.blocked_media_paths || []), ...(rb.blocked_pdf_paths || [])]);
    const allFolders = Array.from(new Set([...state.mediaFolders, ...selected])).sort();
    $('media-folder-count').textContent = azuT('seo.detected_folder_s_selected', { p1: state.mediaFolders.length, p2: selected.size }, '偵測到 {p1} 個目錄，已選 {p2} 個');

    const grid = $('media-folder-chips');
    if (!allFolders.length) {
      grid.innerHTML = '<div class="muted">' + azuT('seo.no_media_folders_scanned_yet_you_can', '目前尚未掃描到媒體資料夾，可在下方手動輸入。') + '</div>';
      return;
    }
    grid.innerHTML = allFolders.map((folder) => {
      const active = selected.has(folder);
      return `<button type="button" class="toggle-chip is-mono${active ? ' is-active' : ''}" data-media-folder="${esc(folder)}">${esc(folder)}</button>`;
    }).join('');
  }

  function renderRuleChips(containerId, items, { emptyText, delAttr, chipClass = '', formatItem = (v) => v, title = azuT('seo.remove_rule', '移除規則') }) {
    const list = $(containerId);
    if (!items.length) {
      list.innerHTML = `<span class="muted">${esc(emptyText)}</span>`;
      return;
    }
    const cls = chipClass ? `rule-chip ${chipClass}` : 'rule-chip';
    list.innerHTML = items.map((item, idx) => `
      <span class="${cls}">
        <span>${esc(formatItem(item))}</span>
        <button type="button" ${delAttr}="${idx}" title="${esc(title)}">${azuSvg("x", "12px", "×")}</button>
      </span>
    `).join('');
  }

  const ROBOTS_CHIP_LISTS = {
    blocked_extensions: {
      containerId: 'blocked-ext-list',
      get emptyText() { return azuT('seo.no_extra_extensions_added_yet', '尚未新增額外副檔名'); },
      delAttr: 'data-del-ext',
      formatItem: (ext) => `*${ext}$`,
      get title() { return azuT('seo.remove_extension', '移除副檔名'); },
    },
    custom_allow: {
      containerId: 'custom-allow-list',
      get emptyText() { return azuT('seo.no_allowlist_rules_yet', '尚無白名單規則'); },
      delAttr: 'data-del-allow',
      chipClass: 'is-allow',
      get title() { return azuT('seo.remove_allowlist_rule', '移除白名單'); },
    },
    custom_disallow: {
      containerId: 'custom-disallow-list',
      get emptyText() { return azuT('seo.no_custom_rules_yet', '尚無自訂規則'); },
      delAttr: 'data-del-disallow',
      get title() { return azuT('seo.remove_rule', '移除規則'); },
    },
    extra_sitemaps: {
      containerId: 'extra-sitemaps-list',
      get emptyText() { return azuT('seo.no_extra_sitemap_urls_yet', '尚無額外 Sitemap 網址'); },
      delAttr: 'data-del-sitemap',
      chipClass: 'is-allow',
      get title() { return azuT('seo.remove_sitemap', '移除 Sitemap'); },
    },
  };

  function renderRobotsChipList(key) {
    const cfg = ROBOTS_CHIP_LISTS[key];
    if (!cfg || !$(cfg.containerId)) return;
    renderRuleChips(cfg.containerId, state.seo.robots[key] || [], cfg);
  }


    return {
      syncLockRuleAddUI,
      closeFieldCascade,
      openFieldCascade,
      describeLockRule,
      getEditableLockRules,
      renderLockRules,
      renderRuleWidgets,
      renderCategoryExcludeChips,
      renderMediaPolicyMatrix,
      renderMediaFolderChips,
      renderRuleChips,
      ROBOTS_CHIP_LISTS,
      renderRobotsChipList,
    };
  };
})();
