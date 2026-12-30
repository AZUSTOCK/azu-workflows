  const $ = (id) => document.getElementById(id);
  const state = {
    items: [],
    registryRel: '',
    selectedKey: '',
    isArray: false,
    variants: [''],
    lastReport: null,
    dirty: false,
  };
  const setDirty = (flag) => {
    state.dirty = Boolean(flag);
    const pill = $('svgDirtyPill');
    if (pill) pill.style.display = state.dirty ? '' : 'none';
  };
  window.addEventListener('beforeunload', (e) => { if (state.dirty) { e.preventDefault(); e.returnValue = ''; } });

  function esc(s) { return window.azuEsc(s); }
  function toast(msg, err) {
    if (window.azuToast) window.azuToast(msg, !!err);
  }
  const api = (url, body) => window.azuApiJson(url, body);

  function safeSvgHtml(raw) {
    const s = String(raw || '').trim();
    const low = s.toLowerCase();
    if (!low.startsWith('<svg') || !low.includes('</svg>') || /<\s*script\b/i.test(s)) return '';
    return s;
  }

  function updateRenameHint() {
    const hint = $('renameHint');
    const lbl = $('saveSvgLabel');
    const cur = ($('editKey').value || '').trim();
    if (state.selectedKey && cur && cur !== state.selectedKey) {
      hint.textContent = azuT('svg.rename', { p1: state.selectedKey, p2: cur }, '改名：{p1} → {p2}');
      hint.style.display = '';
      lbl.textContent = azuT('svg.rename_save', '改名並寫入');
    } else {
      hint.style.display = 'none';
      lbl.textContent = azuT('svg.save_to_svgs_json', '寫入 svgs.json');
    }
  }

  function highlightVariantPair(idx) {
    document.querySelectorAll('#livePreview .arr-card').forEach((c) => {
      c.classList.toggle('active', Number(c.dataset.vidx) === idx);
    });
    document.querySelectorAll('#variantList .variant-row').forEach((r) => {
      r.classList.toggle('is-focus', Number(r.dataset.vidx) === idx);
    });
  }

  function updateLivePreview() {
    const box = $('livePreview');
    const title = $('previewTitle');
    if (state.isArray) {
      title.textContent = azuT('svg.multi_icon_variant_preview_variants', { p1: state.variants.length }, '多圖示組獨立預覽（共 {p1} 款 · 點擊定位）');
      box.classList.add('is-multi');
      box.innerHTML = state.variants.map((v, i) => {
        const s = safeSvgHtml(v);
        const stage = s
          ? `<span class="sz-sm">${s}</span><span class="sz-md">${s}</span><span class="sz-lg">${s}</span>`
          : '<span style="font-size:11px;color:var(--muted);">' + azuT('svg.empty', '空白') + '</span>';
        return `<div class="arr-card" data-vidx="${i}" title="${esc(azuT('svg.click_focus_variant', { p1: i + 1 }, '點擊聚焦左側變體 #{p1}'))}">`
          + `<div class="arr-card-head"><span class="arr-idx">#${i + 1}</span><span class="arr-size-hint">16 / 28 / 48px</span></div>`
          + `<div class="arr-stage">${stage}</div>`
          + `</div>`;
      }).join('');
      box.querySelectorAll('.arr-card').forEach((card) => {
        card.onclick = () => {
          const idx = Number(card.dataset.vidx);
          highlightVariantPair(idx);
          const row = document.querySelector(`#variantList .variant-row[data-vidx="${idx}"]`);
          if (row) {
            if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, row, { align: 'nearest', padTop: 12, sync: true });
            else row.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            const ta = row.querySelector('.v-input');
            if (ta) ta.focus({ preventScroll: true });
          }
        };
      });
      return;
    }
    box.classList.remove('is-multi');
    title.textContent = azuT('svg.live_size_preview_16px_28px_48px', '即時尺寸預覽（16px / 28px / 48px）');
    const safe = safeSvgHtml($('editSvg').value);
    box.innerHTML = `<span class="sz-sm">${safe}</span><span class="sz-md">${safe}</span><span class="sz-lg">${safe}</span>`;
  }

  function renderVariantEditor() {
    const isArr = state.isArray;
    $('editSvg').style.display = isArr ? 'none' : '';
    $('variantEditorWrap').style.display = isArr ? '' : 'none';
    $('arrayModePill').style.display = isArr ? '' : 'none';
    if (!isArr) {
      updateLivePreview();
      return;
    }
    $('toSingleBtn').style.display = state.variants.length === 1 ? '' : 'none';
    const wrap = $('variantList');
    wrap.innerHTML = state.variants.map((v, i) => `
      <div class="variant-row" data-vidx="${i}">
        <div class="variant-head">
          <div class="variant-head-left">
            <span class="azu-pill" style="font-family:var(--font-mono);font-size:11px;">#${i + 1}</span>
            <span class="variant-thumb">${safeSvgHtml(v)}</span>
          </div>
          <div class="variant-actions">
            <button type="button" class="azu-btn small v-up" ${i === 0 ? 'disabled' : ''} title="${azuT('common.shared.move_up', '上移')}">${azuSvg("arrowUp", "12px", "↑")}</button>
            <button type="button" class="azu-btn small v-down" ${i === state.variants.length - 1 ? 'disabled' : ''} title="${azuT('common.shared.move_down', '下移')}">${azuSvg("arrowDown", "12px", "↓")}</button>
            <button type="button" class="azu-btn small danger v-del" ${state.variants.length <= 1 ? 'disabled' : ''} title="${azuT('svg.remove_variant', '移除此變體')}">${azuSvg("x", "12px", "×")}</button>
          </div>
        </div>
        <textarea class="azu-textarea mono v-input" rows="2" placeholder="${esc(azuT('svg.paste_variant_svg_ph', { p1: i + 1 }, '貼上變體 #{p1} 的純 SVG 原始碼…'))}">${esc(v)}</textarea>
      </div>
    `).join('');

    wrap.querySelectorAll('.variant-row').forEach((row) => {
      const idx = Number(row.dataset.vidx);
      const ta = row.querySelector('.v-input');
      const thumb = row.querySelector('.variant-thumb');
      ta.onfocus = () => { highlightVariantPair(idx); };
      ta.oninput = () => {
        state.variants[idx] = ta.value;
        thumb.innerHTML = safeSvgHtml(ta.value);
        setDirty(true);
        updateLivePreview();
        highlightVariantPair(idx);
      };
      row.querySelector('.v-up').onclick = () => {
        if (idx <= 0) return;
        [state.variants[idx - 1], state.variants[idx]] = [state.variants[idx], state.variants[idx - 1]];
        setDirty(true);
        renderVariantEditor();
      };
      row.querySelector('.v-down').onclick = () => {
        if (idx >= state.variants.length - 1) return;
        [state.variants[idx], state.variants[idx + 1]] = [state.variants[idx + 1], state.variants[idx]];
        setDirty(true);
        renderVariantEditor();
      };
      row.querySelector('.v-del').onclick = () => {
        if (state.variants.length <= 1) return;
        state.variants.splice(idx, 1);
        setDirty(true);
        renderVariantEditor();
      };
    });
    updateLivePreview();
  }

  function selectItem(it) {
    state.selectedKey = it ? it.key : '';
    setDirty(false);
    $('editKey').value = it ? it.key : '';
    if (it && it.is_array) {
      state.isArray = true;
      state.variants = (it.variants && it.variants.length) ? [...it.variants] : [''];
      $('editSvg').value = '';
    } else {
      state.isArray = false;
      state.variants = [''];
      $('editSvg').value = it ? (it.svg || '') : '';
    }
    $('delKeyBtn').style.display = it ? '' : 'none';
    $('newKeyBtn').style.display = it ? '' : 'none';
    updateRenameHint();
    renderVariantEditor();
    const refBox = $('refBox');
    if (it) {
      if (it.refs && it.refs.length) {
        refBox.innerHTML = `<div>${esc(azuT('svg.ref_locations_hdr', { p1: it.ref_count }, '引用位置（{p1} 檔）：'))}</div><ul class="ref-list">${it.refs.map(r => `<li>${esc(r)}</li>`).join('')}</ul>`;
      } else {
        refBox.innerHTML = '<span style="color:var(--muted);">' + azuT('svg.not_currently_referenced_in_code_or', '目前尚未被程式碼或文章引用（可保留作為備用圖示）。') + '</span>';
      }
    } else {
      refBox.textContent = '';
    }
    document.querySelectorAll('.svg-card').forEach(c => c.classList.toggle('active', c.dataset.key === state.selectedKey));
  }

  function renderCardPreview(it) {
    if (it.is_array && Array.isArray(it.variants) && it.variants.length) {
      return it.variants.slice(0, 4).map(v => safeSvgHtml(v)).join('');
    }
    return safeSvgHtml(it.svg);
  }

  function renderGrid() {
    const q = ($('searchInput').value || '').trim().toLowerCase();
    const flt = $('filterSel').value || 'all';
    const list = state.items.filter(it => {
      if (flt === 'used' && !it.used) return false;
      if (flt === 'unused' && it.used) return false;
      if (!q) return true;
      return it.key.toLowerCase().includes(q) || (it.refs || []).some(r => r.toLowerCase().includes(q));
    });
    $('gridCount').textContent = azuT('svg.showing', { p1: list.length, p2: state.items.length }, '（顯示 {p1} / {p2}）');
    const grid = $('svgGrid');
    if (!list.length) {
      grid.innerHTML = '<div style="grid-column:1/-1;padding:18px;text-align:center;color:var(--muted);">' + azuT('svg.no_matching_icons', '沒有符合條件的圖示。') + '</div>';
      return;
    }
    grid.innerHTML = list.map(it => {
      const refBadge = it.used
        ? `<span class="azu-pill ok" style="font-size:10px;padding:1px 6px;">${esc(azuT('svg.ref_count_pill', { p1: it.ref_count }, '{p1} 檔引用'))}</span>`
        : `<span class="azu-pill" style="font-size:10px;padding:1px 6px;">${azuT('svg.unreferenced', '未引用')}</span>`;
      const arrBadge = it.is_array
        ? `<span class="azu-pill" style="font-size:10px;padding:1px 5px;">${esc(azuT('svg.variant_count_pill', { p1: (it.variants || []).length }, '{p1} 款'))}</span>`
        : '';
      return `
      <div class="svg-card${it.key === state.selectedKey ? ' active' : ''}" data-key="${esc(it.key)}">
        <div class="svg-preview-box${it.is_array ? ' is-array' : ''}">${renderCardPreview(it)}</div>
        <div class="svg-key" title="${esc(it.key)}">${esc(it.key)}</div>
        <div class="svg-meta">
          <span class="svg-meta-left">${refBadge}${arrBadge}</span>
          <span>${it.bytes} B</span>
        </div>
      </div>`;
    }).join('');
    grid.querySelectorAll('.svg-card').forEach(card => {
      card.onclick = async () => {
        if (state.dirty) {
          const ok = await window.azuConfirm(azuT('svg.you_have_unsaved_edits_discard_unsav', '目前編輯內容尚未儲存，確定要放棄未儲存變更並切換嗎？'));
          if (!ok) return;
        }
        if (state.selectedKey === card.dataset.key) {
          selectItem(null);
          return;
        }
        const found = state.items.find(x => x.key === card.dataset.key);
        if (found) selectItem(found);
      };
    });
  }

  function updateUnusedModalCount() {
    const checks = Array.from(document.querySelectorAll('#unusedList input[type="checkbox"]:checked'));
    const n = checks.length;
    $('unusedSelCount').textContent = azuT('svg.selected', { p1: n }, '已選 {p1} 項');
    const btn = $('unusedConfirmDelBtn');
    btn.textContent = azuT('svg.delete_selected', { p1: n }, '刪除已選項目 ({p1})');
    btn.disabled = n === 0;
  }

  function openUnusedModal() {
    const unused = state.items.filter(x => !x.used);
    if (!unused.length) return;
    $('unusedList').innerHTML = unused.map(it => `
      <label class="unused-item">
        <input type="checkbox" value="${esc(it.key)}" />
        <span class="unused-thumb">${renderCardPreview(it)}</span>
        <span style="flex:1;min-width:0;">
          <div class="svg-key">${esc(it.key)}</div>
          <div style="font-size:11px;color:var(--muted);">${it.is_array ? azuT('svg.multi_icon_group', { p1: (it.variants || []).length }, '多圖示組（{p1} 款） ·') : ''}${it.bytes} B</div>
        </span>
      </label>
    `).join('');
    $('unusedList').querySelectorAll('input[type="checkbox"]').forEach(cb => {
      cb.onchange = updateUnusedModalCount;
    });
    updateUnusedModalCount();
    $('unusedModal').classList.add('open');
  }

  function closeUnusedModal() {
    $('unusedModal').classList.remove('open');
  }

  async function scanWorkspace() {
    const target_dir = ($('targetDir').value || '').trim();
    try {
      const r = await api('/api/svg-studio/scan', { target_dir });
      state.lastReport = r;
      state.items = r.items || [];
      state.registryRel = r.registry_rel || '';
      const b = $('regBadge');
      if (r.found) { b.textContent = r.registry_rel; b.style.display = ''; }
      else { b.style.display = 'none'; }
      const s = r.summary || {};
      $('statsRow').innerHTML = `
        <div class="azu-stat"><b>${s.total || 0}</b><span>${azuT('svg.total_icons', '總圖示數')}</span></div>
        <div class="azu-stat"><b>${s.used || 0}</b><span>${azuT('svg.referenced', '已引用')}</span></div>
        <div class="azu-stat"><b>${s.unused || 0}</b><span>${azuT('svg.unreferenced', '未引用')}</span></div>
        <div class="azu-stat"><b>${s.missing_refs || 0}</b><span>${azuT('svg.missing_refs', '缺漏引用')}</span></div>
        <div class="azu-stat"><b>${s.inline_svgs || 0}</b><span>Inline SVG</span></div>
      `;
      $('cleanUnusedBtn').style.display = (s.unused || 0) > 0 ? '' : 'none';
      const alertParts = [];
      if (s.missing_refs) alertParts.push(azuT('svg.missing_keys', { p1: s.missing_refs }, '缺漏 Key：{p1} 處'));
      if (s.inline_svgs) alertParts.push(azuT('svg.inline_svg', { p1: s.inline_svgs }, 'Inline SVG：{p1} 處'));
      $('auditAlerts').textContent = alertParts.join(' · ');
      renderGrid();
      if (state.selectedKey) {
        const cur = state.items.find(x => x.key === state.selectedKey);
        if (cur) selectItem(cur);
      }
    } catch (err) {
      toast(err.message || azuT('common.shared.scan_failed', '掃描失敗'), true);
    }
  }

  $('copyMdBtn').onclick = async () => {
    const r = state.lastReport;
    if (!r) { toast(azuT('common.shared.please_run_a_scan_first', '請先執行掃描'), true); return; }
    const s = r.summary || {};
    const unused = (r.items || []).filter(x => !x.used).map(x => '`' + x.key + '`');
    const md = [
      azuT('svg.svg_icon_audit_report', { p1: r.registry_rel || 'svgs.json' }, '## SVG 圖示稽核報告 ({p1})'),
      azuT('svg.total_used_unused_missing_inline_svg', { p1: s.total || 0, p2: s.used || 0, p3: s.unused || 0, p4: s.missing_refs || 0, p5: s.inline_svgs || 0 }, '- 總計：{p1}｜已引用：{p2}｜未引用：{p3}｜缺漏引用：{p4}｜Inline SVG：{p5}'),
      unused.length ? azuT('svg.unused_keys', { p1: unused.join(', ') }, '- 未引用 Key：{p1}') : azuT('svg.unreferenced_keys_none', '- 未引用 Key：無'),
    ].join('\n');
    const ok = await window.azuCopyText(md);
    toast(ok ? azuT('common.msg.copied_markdown_report', '已複製 Markdown 報告') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
  };
  $('dlJsonBtn').onclick = () => {
    if (!state.lastReport) { toast(azuT('common.shared.please_run_a_scan_first', '請先執行掃描'), true); return; }
    window.azuDownloadFile('svg_studio_report.json', state.lastReport, 'application/json');
    toast(azuT('common.shared.downloaded_json_report', '已下載 JSON 報告'));
  };
  $('scanBtn').onclick = scanWorkspace;
  $('searchInput').oninput = renderGrid;
  $('filterSel').onchange = renderGrid;
  $('editSvg').oninput = () => { setDirty(true); updateLivePreview(); };
  $('editKey').oninput = () => { setDirty(true); updateRenameHint(); };
  $('newKeyBtn').onclick = async () => {
    if (state.dirty && !(await window.azuConfirm(azuT('svg.current_edits_are_unsaved_clear_the', '目前編輯內容尚未儲存，確定要清空並新增 Key 嗎？')))) return;
    selectItem(null);
    $('editKey').focus();
  };
  $('addVariantBtn').onclick = () => {
    if (!state.isArray) {
      const cur = ($('editSvg').value || '').trim();
      state.isArray = true;
      state.variants = cur ? [cur, ''] : ['', ''];
    } else {
      state.variants.push('');
    }
    setDirty(true);
    renderVariantEditor();
  };
  $('toSingleBtn').onclick = () => {
    if (!state.isArray || state.variants.length !== 1) return;
    const only = state.variants[0] || '';
    state.isArray = false;
    state.variants = [''];
    $('editSvg').value = only;
    setDirty(true);
    renderVariantEditor();
  };
  $('optBtn').onclick = async () => {
    try {
      const cc = $('optCurrentColor').checked;
      if (state.isArray) {
        const prev = JSON.stringify(state.variants);
        const r = await api('/api/svg-studio/optimize', { variants: state.variants, to_current_color: cc });
        state.variants = Array.isArray(r.variants) ? r.variants : state.variants;
        if (JSON.stringify(state.variants) !== prev) setDirty(true);
        renderVariantEditor();
        toast(azuT('svg.optimized_variant_s_b', { p1: state.variants.length, p2: r.bytes }, '已最佳化 {p1} 款變體（{p2} B）'));
        return;
      }
      const prevSvg = $('editSvg').value;
      const r = await api('/api/svg-studio/optimize', { svg: prevSvg, to_current_color: cc });
      $('editSvg').value = r.svg || '';
      if ($('editSvg').value !== prevSvg) setDirty(true);
      updateLivePreview();
      toast(azuT('svg.optimized_b', { p1: r.bytes }, '已最佳化（{p1} B）'));
    } catch (err) { toast(err.message, true); }
  };
  $('saveSvgBtn').onclick = async () => {
    const key = ($('editKey').value || '').trim();
    if (!key) { toast(azuT('svg.please_enter_a_key_name', '請填寫 Key 名稱'), true); return; }
    if (!state.isArray && !($('editSvg').value || '').trim()) {
      toast(azuT('svg.please_enter_svg_markup', '請填寫 SVG 內容'), true); return;
    }
    const isRename = Boolean(state.selectedKey && state.selectedKey !== key);
    if (isRename) {
      const curItem = state.items.find(x => x.key === state.selectedKey);
      if (curItem && curItem.ref_count > 0) {
        const ok = await window.azuConfirm(azuT('svg.is_referenced_in_file_s_renaming_to', { p1: state.selectedKey, p2: curItem.ref_count, p3: key }, '「{p1}」目前有 {p2} 個檔案引用，改名為「{p3}」不會自動改寫這些檔案。確定要改名嗎？'));
        if (!ok) return;
      }
    }
    try {
      const payload = {
        target_dir: $('targetDir').value,
        registry_rel: state.registryRel,
        key,
        old_key: isRename ? state.selectedKey : '',
        is_array: state.isArray,
        optimize: true,
        to_current_color: $('optCurrentColor').checked,
      };
      if (state.isArray) payload.variants = state.variants;
      else payload.svg = ($('editSvg').value || '').trim();
      const r = await api('/api/svg-studio/save', payload);
      state.selectedKey = r.key;
      setDirty(false);
      if (r.renamed_from) toast(azuT('svg.renamed', { p1: r.renamed_from, p2: r.key }, '已改名：{p1} → {p2}'));
      else toast(r.updated ? azuT('svg.updated', { p1: r.key }, '已更新 {p1}') : azuT('svg.added', { p1: r.key }, '已新增 {p1}'));
      await scanWorkspace();
    } catch (err) { toast(err.message, true); }
  };
  $('delKeyBtn').onclick = async () => {
    if (!state.selectedKey) return;
    if (!(await window.azuConfirm(azuT('svg.delete_from', { p1: state.registryRel || 'svgs.json', p2: state.selectedKey }, '確定要從 {p1} 刪除「{p2}」嗎？')))) return;
    try {
      await api('/api/svg-studio/delete', { target_dir: $('targetDir').value, registry_rel: state.registryRel, keys: [state.selectedKey] });
      setDirty(false);
      toast(azuT('svg.deleted', { p1: state.selectedKey }, '已刪除 {p1}'));
      selectItem(null);
      await scanWorkspace();
    } catch (err) { toast(err.message, true); }
  };
  $('cleanUnusedBtn').onclick = openUnusedModal;
  $('unusedCloseBtn').onclick = closeUnusedModal;
  $('unusedCancelBtn').onclick = closeUnusedModal;
  $('unusedModal').onclick = (e) => { if (e.target === $('unusedModal')) closeUnusedModal(); };
  $('unusedSelAllBtn').onclick = () => {
    $('unusedList').querySelectorAll('input[type="checkbox"]').forEach(cb => { cb.checked = true; });
    updateUnusedModalCount();
  };
  $('unusedClearSelBtn').onclick = () => {
    $('unusedList').querySelectorAll('input[type="checkbox"]').forEach(cb => { cb.checked = false; });
    updateUnusedModalCount();
  };
  $('unusedConfirmDelBtn').onclick = async () => {
    const keys = Array.from($('unusedList').querySelectorAll('input[type="checkbox"]:checked')).map(cb => cb.value);
    if (!keys.length) return;
    try {
      const r = await api('/api/svg-studio/delete', { target_dir: $('targetDir').value, registry_rel: state.registryRel, keys });
      closeUnusedModal();
      if (keys.includes(state.selectedKey)) selectItem(null);
      toast(azuT('svg.removed_unused_key_s', { p1: r.count }, '已移除 {p1} 個未引用 Key'));
      await scanWorkspace();
    } catch (err) { toast(err.message, true); }
  };
  $('copyRefBtn').onclick = async () => {
    const k = ($('editKey').value || '').trim();
    if (!k) { toast(azuT('svg.please_select_or_enter_a_key_first', '請先選擇或輸入 Key'), true); return; }
    const ok = await window.azuCopyText(`<span data-svg="${k}"></span>`);
    toast(ok ? azuT('svg.copied_data_svg', { p1: k }, '已複製 data-svg="{p1}"') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
  };

  window.azuInitRepoTool({ defaultRootUrl: '/api/svg-studio/default-root', repoSel: 'repoSel', targetInput: 'targetDir', onScan: scanWorkspace });

window.addEventListener('azu:langchange', () => { try { renderGrid(); updateRenameHint(); updateUnusedModalCount(); } catch (_) {} });
