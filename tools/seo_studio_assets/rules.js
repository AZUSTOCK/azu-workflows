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
    { id: 'visibility', label: '可見性與權限' },
    { id: 'status', label: '狀態與旗標' },
    { id: 'taxonomy', label: '分類與排序' },
    { id: 'meta', label: '路徑與中繼資訊' },
    { id: 'custom', label: '其他自訂欄位' },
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
      _fcPop.innerHTML = `<div class="field-cascade-head"><span>搜尋欄位</span><span>${matched.length}</span></div>` + (
        matched.length
          ? matched.map((f) => `<button type="button" class="field-cascade-item" data-fc-val="${esc(f.name)}"><span class="fc-name">${esc(f.name)}</span><span class="fc-meta"><span class="fc-type">${esc(FIELD_CAT_LABELS[f.category] || f.category)}</span><span>${esc(f.type || 'str')}</span></span></button>`).join('')
          : '<div class="field-cascade-empty">找不到符合的欄位（可直接手動輸入）</div>'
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
    _fcPop.innerHTML = `<div class="field-cascade-head"><span>專案欄位分類</span><span>${meta.length}</span></div>` +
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
    if (r.type === 'meta_noindex') return '網頁含 noindex 標籤';
    if (r.type === 'path_glob') return `路徑符合「${r.pattern || ''}」`;
    if (r.type === 'meta_match') return r.value ? `Meta「${r.name}」包含「${r.value}」` : `含有 Meta「${r.name}」`;
    if (r.type === 'field_truthy') return `欄位「${r.field}」已啟用`;
    if (r.type === 'field_equals') return `欄位「${r.field}」為「${r.value || ''}」`;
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
        srcEl.textContent = `來自 ${state.configRel || '設定檔'}`;
      } else {
        srcEl.textContent = rules.length ? '通用預設' : '尚未設定';
      }
    }
    if (cntEl) {
      cntEl.textContent = rules.length
        ? `啟用 ${activeCount}/${rules.length} 條・命中 ${totalHits} 筆`
        : '0 條規則';
    }
    if (!rules.length) {
      list.innerHTML = '<div class="muted">目前未設定任何強制鎖定條件（所有項目皆可由下方清單手動覆寫）。可於下方新增此專案專屬的排除規則。</div>';
      return;
    }
    list.innerHTML = rules.map((r, idx) => {
      const h = Number(hits[idx] || 0);
      const isFiltering = state.activeLockRuleFilter === idx;
      const hitCls = `lock-hit-btn${h > 0 ? ' has-hits' : ''}${isFiltering ? ' is-active' : ''}`;
      const hitTitle = h > 0
        ? (isFiltering ? '點擊取消篩選' : `點擊在下方清單只顯示被此規則鎖定的 ${h} 筆項目`)
        : '目前沒有項目命中此規則';
      return `
      <div class="lock-rule-row">
        <label class="lock-rule-main">
          <input type="checkbox" data-lock-toggle="${idx}"${r.enabled !== false ? ' checked' : ''} />
          <span class="tag">${esc(REASON_LABELS[r.label] || r.label || r.type)}</span>
          <span class="muted mono">${esc(describeLockRule(r))}</span>
        </label>
        <div class="lock-rule-acts">
          <button type="button" class="${hitCls}" data-lock-filter="${idx}"${h === 0 && !isFiltering ? ' disabled' : ''} title="${esc(hitTitle)}">${isFiltering ? `篩選中 (${h})` : `命中 ${h} 筆`}</button>
          <button type="button" class="azu-btn xs" data-lock-del="${idx}" title="移除此鎖定條件">${azuSvg("x", "12px", "×")}</button>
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
      advCountEl.textContent = totalAdv ? `已設 ${totalAdv} 條自訂規則` : '0 條自訂規則';
    }
    const catSel = $('sel-tree-cat');
    if (catSel) {
      const prev = catSel.value || 'all';
      const opts = ['<option value="all">全部分類</option>'].concat(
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
    $('cat-exclude-count').textContent = excluded.size ? `已排除 ${excluded.size} 個分類` : '全部分類預設啟用';
    grid.innerHTML = state.categories.map((c) => {
      const active = excluded.has(c.id.toLowerCase());
      return `
        <button type="button" class="toggle-chip${active ? ' is-active' : ''}" data-cat-toggle="${esc(c.id)}" title="${active ? '點擊恢復收錄' : '點擊整批排除'}">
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
    $('media-matrix-summary').textContent = `全站偵測 ${totalMedia} 媒體檔（封鎖 ${totalBlocked} / 允許 ${totalMedia - totalBlocked}）`;

    matrix.innerHTML = types.map((t) => {
      const pol = mp[t.id] || (t.id === 'pdf' ? state.seo.robots.pdf_policy : 'allow') || 'allow';
      const extsStr = (t.extensions || []).join(' ');
      const countBadge = t.total
        ? `<span class="tag ${t.blocked === t.total ? 'is-ok' : (t.blocked > 0 ? 'is-warn' : 'is-lock')}">${t.blocked}/${t.total} 封鎖</span>`
        : '<span class="tag">0 檔</span>';
      return `
        <div class="media-policy-row">
          <div class="media-policy-meta">
            <span class="media-policy-label">${esc(t.label)}</span>
            ${countBadge}
            <span class="media-exts">${esc(extsStr)}</span>
          </div>
          <select class="azu-select" data-media-policy="${esc(t.id)}">
            <option value="block_all"${pol === 'block_all' ? ' selected' : ''}>全站封鎖</option>
            <option value="block_paths"${pol === 'block_paths' ? ' selected' : ''}>僅封鎖指定資料夾</option>
            <option value="allow"${pol === 'allow' ? ' selected' : ''}>全部允許</option>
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
    $('media-folder-count').textContent = `偵測到 ${state.mediaFolders.length} 個目錄，已選 ${selected.size} 個`;

    const grid = $('media-folder-chips');
    if (!allFolders.length) {
      grid.innerHTML = '<div class="muted">目前尚未掃描到媒體資料夾，可在下方手動輸入。</div>';
      return;
    }
    grid.innerHTML = allFolders.map((folder) => {
      const active = selected.has(folder);
      return `<button type="button" class="toggle-chip is-mono${active ? ' is-active' : ''}" data-media-folder="${esc(folder)}">${esc(folder)}</button>`;
    }).join('');
  }

  function renderRuleChips(containerId, items, { emptyText, delAttr, chipClass = '', formatItem = (v) => v, title = '移除規則' }) {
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
      emptyText: '尚未新增額外副檔名',
      delAttr: 'data-del-ext',
      formatItem: (ext) => `*${ext}$`,
      title: '移除副檔名',
    },
    custom_allow: {
      containerId: 'custom-allow-list',
      emptyText: '尚無白名單規則',
      delAttr: 'data-del-allow',
      chipClass: 'is-allow',
      title: '移除白名單',
    },
    custom_disallow: {
      containerId: 'custom-disallow-list',
      emptyText: '尚無自訂規則',
      delAttr: 'data-del-disallow',
      title: '移除規則',
    },
    extra_sitemaps: {
      containerId: 'extra-sitemaps-list',
      emptyText: '尚無額外 Sitemap 網址',
      delAttr: 'data-del-sitemap',
      chipClass: 'is-allow',
      title: '移除 Sitemap',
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
