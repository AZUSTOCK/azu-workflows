// === Central Local Backup Manager Modal ===
(function () {
  let _bkItems = [];
  let _canTrash = false;
  const _tr = (s) => (window.azuTranslateText ? window.azuTranslateText(s) : s);
  const _fmtBytes = (n) => (window.azuFmtSize ? window.azuFmtSize(n) : String(n || 0) + ' B');
  const modal = document.getElementById('backup-modal');
  const tbody = document.getElementById('bk-tbody');
  const sumEl = document.getElementById('bk-summary');
  const warnEl = document.getElementById('bk-warn-banner');
  const trashCb = document.getElementById('bk-trash-cb');
  const trashWrap = document.getElementById('bk-trash-wrap');
  const delSelBtn = document.getElementById('bk-del-sel-btn');
  const delAllBtn = document.getElementById('bk-del-all-btn');
  const pruneBtn = document.getElementById('bk-prune-btn');
  const chkAll = document.getElementById('bk-chk-all');

  function useTrashNow() { return Boolean(_canTrash && trashCb && trashCb.checked); }

  function updateWarnBanner() {
    if (trashWrap) trashWrap.style.display = _canTrash ? 'inline-flex' : 'none';
    if (useTrashNow()) {
      warnEl.style.background = 'var(--warn-soft)';
      warnEl.style.borderColor = 'var(--warn-border)';
      warnEl.style.color = 'var(--warn)';
      warnEl.textContent = _tr('提示：目前已啟用「移至資源回收筒」，刪除的備份可從 Windows 資源回收筒還原；若取消勾選將直接永久刪除。');
    } else {
      warnEl.style.background = 'var(--err-soft)';
      warnEl.style.borderColor = 'var(--err-border)';
      warnEl.style.color = 'var(--err)';
      warnEl.textContent = _tr('警告：移除備份會直接從硬碟永久刪除（不會進入資源回收筒），且無法復原！請確認後再操作。');
    }
  }

  function updateBkBtns() {
    const cnt = tbody.querySelectorAll('.bk-chk:checked').length;
    delSelBtn.disabled = cnt === 0;
    const base = useTrashNow() ? '移至回收筒' : '永久刪除已勾選';
    delSelBtn.textContent = _tr(cnt > 0 ? `${base} (${cnt})` : base);
    delAllBtn.disabled = _bkItems.length === 0;
    if (pruneBtn) pruneBtn.disabled = _bkItems.length === 0;
    updateWarnBanner();
  }

  function renderBkList(items, totalSize, canTrash) {
    _bkItems = items || [];
    if (typeof canTrash === 'boolean') _canTrash = canTrash;
    sumEl.textContent = _tr(`共 ${_bkItems.length} 筆備份（合計 ${_fmtBytes(totalSize || 0)}）`);
    if (!_bkItems.length) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:18px;">${esc(_tr('目前沒有可清理的本機備份。'))}</td></tr>`;
      chkAll.checked = false;
      updateBkBtns();
      return;
    }
    tbody.innerHTML = _bkItems.map(it => `
      <tr style="border-top:1px solid var(--border);">
        <td style="padding:6px 8px;text-align:center;"><input type="checkbox" class="bk-chk" data-rel="${esc(it.rel_path)}" data-size="${it.size}" /></td>
        <td style="padding:6px 8px;font-family:var(--font-mono,monospace);word-break:break-all;">${esc(it.rel_path)}</td>
        <td style="padding:6px 8px;text-align:right;white-space:nowrap;">${_fmtBytes(it.size)}</td>
        <td style="padding:6px 8px;color:var(--muted);white-space:nowrap;">${esc(it.modified)}</td>
      </tr>`).join('');
    tbody.querySelectorAll('.bk-chk').forEach(c => c.addEventListener('change', updateBkBtns));
    chkAll.checked = false;
    updateBkBtns();
  }

  async function loadBkList() {
    sumEl.textContent = _tr('正在讀取備份清單…');
    tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--accent);padding:16px;">${esc(_tr('正在掃描備份目錄…'))}</td></tr>`;
    try {
      const d = await api('/api/hub/backups');
      renderBkList(d.items || [], d.total_size || 0, Boolean(d.can_trash));
    } catch (e) {
      sumEl.textContent = _tr('讀取備份失敗');
      hubToast(e.message || _tr('讀取備份失敗'), true);
    }
  }

  async function doDeleteBackups(rels, totalBytes) {
    if (!rels.length) return;
    const toTrash = useTrashNow();
    const msg = toTrash
      ? _tr(`警告：確定要將 ${rels.length} 筆備份（共 ${_fmtBytes(totalBytes)}）移至 Windows 資源回收筒嗎？`)
      : _tr(`警告：即將永久刪除 ${rels.length} 筆備份（共 ${_fmtBytes(totalBytes)}），不會進入資源回收筒且無法復原！確定要繼續嗎？`);
    if (!(await window.azuConfirm(msg, { danger: true }))) return;
    delSelBtn.disabled = true;
    delAllBtn.disabled = true;
    try {
      const d = await api('/api/hub/delete-backups', 'POST', { rel_paths: rels, use_trash: toTrash });
      renderBkList(d.remaining || [], d.total_size || 0, typeof d.can_trash === 'boolean' ? d.can_trash : _canTrash);
      if (!d.ok && d.error) {
        hubToast(d.error, true);
      } else if (d.trashed) {
        hubToast(_tr(`已將 ${d.count} 筆備份移至資源回收筒（${_fmtBytes(d.freed_bytes || 0)}）`));
      } else {
        hubToast(_tr(`已永久刪除 ${d.count} 筆備份（釋放 ${_fmtBytes(d.freed_bytes || 0)}）`));
      }
    } catch (e) {
      hubToast(e.message || _tr('刪除備份失敗'), true);
      updateBkBtns();
    }
  }

  const openBtn = document.getElementById('hub-backups-btn');
  if (openBtn) openBtn.addEventListener('click', () => { modal.style.display = 'flex'; loadBkList(); });
  document.getElementById('bk-close-btn').addEventListener('click', () => { modal.style.display = 'none'; });
  modal.addEventListener('click', (e) => { if (e.target === modal) modal.style.display = 'none'; });
  document.getElementById('bk-refresh-btn').addEventListener('click', loadBkList);
  if (trashCb) trashCb.addEventListener('change', updateBkBtns);
  chkAll.addEventListener('change', (e) => {
    tbody.querySelectorAll('.bk-chk').forEach(c => { c.checked = e.target.checked; });
    updateBkBtns();
  });
  delSelBtn.addEventListener('click', () => {
    const chks = Array.from(tbody.querySelectorAll('.bk-chk:checked'));
    doDeleteBackups(chks.map(c => c.dataset.rel), chks.reduce((a, c) => a + Number(c.dataset.size || 0), 0));
  });
  if (pruneBtn) pruneBtn.addEventListener('click', async () => {
    const toTrash = useTrashNow();
    if (!(await window.azuConfirm(_tr('確定要清理 30 天前的舊備份嗎？'), { danger: true }))) return;
    pruneBtn.disabled = true;
    try {
      const d = await api('/api/hub/prune-backups', 'POST', { older_than_days: 30, use_trash: toTrash });
      renderBkList(d.remaining || [], d.total_size || 0, typeof d.can_trash === 'boolean' ? d.can_trash : _canTrash);
      hubToast(d.count ? _tr(`已清理 ${d.count} 筆 30 天前舊備份（${_fmtBytes(d.freed_bytes || 0)}）`) : _tr('沒有超過 30 天的舊備份'));
    } catch (e) {
      hubToast(e.message || _tr('清理舊備份失敗'), true);
      updateBkBtns();
    }
  });
  delAllBtn.addEventListener('click', () => {
    doDeleteBackups(_bkItems.map(i => i.rel_path), _bkItems.reduce((a, i) => a + Number(i.size || 0), 0));
  });
})();

// === Global Theme Palette Modal ===
(function () {
  const modal = document.getElementById('palette-modal');
  if (!modal) return;
  const presetsWrap = document.getElementById('pal-presets');
  const grid = document.getElementById('pal-grid');
  const jsonTa = document.getElementById('pal-json');
  const _tr = (s) => (window.azuTranslateText ? window.azuTranslateText(s) : s);

  const TOKENS = [
    { key: '--accent', label: '主要強調色' },
    { key: '--bg', label: '頁面底色' },
    { key: '--panel', label: '面板底色' },
    { key: '--syn-h1', label: '語法 H1 標題' },
    { key: '--syn-h2', label: '語法 H2 小節' },
    { key: '--syn-code', label: '語法程式碼' },
    { key: '--syn-tag', label: '語法狀態標籤' },
  ];

  const PRESETS = [
    { id: 'default', name: '預設天藍', dot: '#38bdf8', dark: null, light: null },
    {
      id: 'indigo', name: '靛紫霓虹', dot: '#818cf8',
      dark: { '--accent': '#818cf8', '--bg': '#07071a', '--panel': '#10102b', '--syn-h1': '#818cf8', '--syn-h2': '#f472b6', '--syn-code': '#34d399', '--syn-tag': '#fbbf24' },
      light: { '--accent': '#4f46e5', '--bg': '#eef0fb', '--panel': '#ffffff', '--syn-h1': '#4338ca', '--syn-h2': '#be185d', '--syn-code': '#047857', '--syn-tag': '#b45309' },
    },
    {
      id: 'emerald', name: '翡翠薄荷', dot: '#34d399',
      dark: { '--accent': '#34d399', '--bg': '#03120e', '--panel': '#0a1f1a', '--syn-h1': '#34d399', '--syn-h2': '#38bdf8', '--syn-code': '#a3e635', '--syn-tag': '#facc15' },
      light: { '--accent': '#059669', '--bg': '#ecf7f2', '--panel': '#ffffff', '--syn-h1': '#047857', '--syn-h2': '#0284c7', '--syn-code': '#4d7c0f', '--syn-tag': '#b45309' },
    },
    {
      id: 'rose', name: '玫瑰石英', dot: '#fb7185',
      dark: { '--accent': '#fb7185', '--bg': '#16070d', '--panel': '#240f18', '--syn-h1': '#fb7185', '--syn-h2': '#c084fc', '--syn-code': '#38bdf8', '--syn-tag': '#fbbf24' },
      light: { '--accent': '#e11d48', '--bg': '#fdf0f3', '--panel': '#ffffff', '--syn-h1': '#be123c', '--syn-h2': '#7e22ce', '--syn-code': '#0369a1', '--syn-tag': '#b45309' },
    },
    {
      id: 'amber', name: '琥珀暖金', dot: '#f59e0b',
      dark: { '--accent': '#f59e0b', '--bg': '#120d04', '--panel': '#1f1709', '--syn-h1': '#fbbf24', '--syn-h2': '#fb923c', '--syn-code': '#4ade80', '--syn-tag': '#38bdf8' },
      light: { '--accent': '#d97706', '--bg': '#fbf5ea', '--panel': '#ffffff', '--syn-h1': '#b45309', '--syn-h2': '#c2410c', '--syn-code': '#15803d', '--syn-tag': '#0369a1' },
    },
  ];

  function toHex6(val) {
    const s = String(val || '').trim();
    if (/^#[0-9a-fA-F]{6}$/.test(s)) return s.toLowerCase();
    if (/^#[0-9a-fA-F]{3}$/.test(s)) {
      return ('#' + s[1] + s[1] + s[2] + s[2] + s[3] + s[3]).toLowerCase();
    }
    const m = s.match(/^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i);
    if (m) {
      return '#' + [m[1], m[2], m[3]].map(n => Math.max(0, Math.min(255, Number(n))).toString(16).padStart(2, '0')).join('');
    }
    return '#38bdf8';
  }

  function syncUiFromTheme() {
    if (!window.azuTheme) return;
    const ov = window.azuTheme.getOverrides() || {};
    grid.querySelectorAll('[data-pal-key]').forEach((row) => {
      const k = row.dataset.palKey;
      const resolved = toHex6(ov[k] || window.azuTheme.getToken(k));
      const picker = row.querySelector('input[type="color"]');
      const txt = row.querySelector('input[type="text"]');
      if (picker && picker.value !== resolved) picker.value = resolved;
      if (txt && document.activeElement !== txt) txt.value = resolved;
    });
    jsonTa.value = Object.keys(ov).length ? JSON.stringify(ov, null, 2) : '{}';
  }

  function buildRows() {
    presetsWrap.innerHTML = '';
    PRESETS.forEach((p) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn';
      btn.style.cssText = 'display:inline-flex;align-items:center;gap:6px;padding:5px 10px;font-size:12px;';
      btn.innerHTML = `<span style="width:11px;height:11px;border-radius:50%;background:${p.dot};border:1px solid var(--border-strong);display:inline-block;"></span><span>${p.name}</span>`;
      btn.addEventListener('click', () => {
        if (!window.azuTheme) return;
        if (!p.dark && !p.light) {
          window.azuTheme.resetOverrides();
          syncUiFromTheme();
          hubToast('已重設為預設主題色盤');
          return;
        }
        const mode = window.azuTheme.get() === 'light' ? 'light' : 'dark';
        window.azuTheme.resetOverrides(mode);
        window.azuTheme.setOverrides(p[mode], mode);
        syncUiFromTheme();
        hubToast(`已套用預設色盤：${_tr(p.name)}`);
      });
      presetsWrap.appendChild(btn);
    });

    grid.innerHTML = '';
    TOKENS.forEach((tk) => {
      const row = document.createElement('div');
      row.dataset.palKey = tk.key;
      row.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel-2);';
      row.innerHTML = `
        <div style="min-width:0;">
          <div style="font-size:12px;font-weight:600;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${tk.label}</div>
          <div style="font-size:10.5px;color:var(--muted);font-family:var(--font-mono);">${tk.key}</div>
        </div>
        <div style="display:inline-flex;align-items:center;gap:5px;flex-shrink:0;">
          <input type="color" aria-label="${tk.key}" style="width:28px;height:26px;padding:0;border:1px solid var(--border-strong);border-radius:5px;background:transparent;cursor:pointer;" />
          <input type="text" maxlength="7" spellcheck="false" style="width:68px;padding:3px 6px;font-size:11px;font-family:var(--font-mono);background:var(--code-bg);color:var(--text);border:1px solid var(--border);border-radius:5px;" />
        </div>`;
      const picker = row.querySelector('input[type="color"]');
      const txt = row.querySelector('input[type="text"]');
      picker.addEventListener('input', () => {
        if (!window.azuTheme) return;
        txt.value = picker.value.toLowerCase();
        const patch = {};
        patch[tk.key] = picker.value.toLowerCase();
        window.azuTheme.setOverrides(patch);
        const ov = window.azuTheme.getOverrides() || {};
        jsonTa.value = JSON.stringify(ov, null, 2);
      });
      txt.addEventListener('change', () => {
        const v = txt.value.trim();
        if (!/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(v)) {
          syncUiFromTheme();
          hubToast('請輸入有效色碼（例如 #38bdf8）', true);
          return;
        }
        const hex = toHex6(v);
        picker.value = hex;
        txt.value = hex;
        const patch = {};
        patch[tk.key] = hex;
        window.azuTheme.setOverrides(patch);
        const ov = window.azuTheme.getOverrides() || {};
        jsonTa.value = JSON.stringify(ov, null, 2);
      });
      grid.appendChild(row);
    });
  }

  let _palBuilt = false;
  const openBtn = document.getElementById('hub-palette-btn');
  if (openBtn) {
    openBtn.addEventListener('click', () => {
      if (!_palBuilt) {
        buildRows();
        _palBuilt = true;
      }
      if (window.azuApplyI18n) window.azuApplyI18n(modal);
      syncUiFromTheme();
      modal.style.display = 'flex';
    });
  }
  document.getElementById('pal-close-btn').addEventListener('click', () => { modal.style.display = 'none'; });
  modal.addEventListener('click', (e) => { if (e.target === modal) modal.style.display = 'none'; });

  document.getElementById('pal-copy-btn').addEventListener('click', async () => {
    const txt = jsonTa.value.trim() || '{}';
    if (await window.azuCopyText(txt)) {
      hubToast('已複製主題調色盤 JSON');
    } else {
      jsonTa.focus();
      jsonTa.select();
      hubToast('無法自動複製，已全選請按 Ctrl+C 複製', true);
    }
  });

  document.getElementById('pal-import-btn').addEventListener('click', () => {
    if (!window.azuTheme) return;
    let parsed;
    try {
      parsed = JSON.parse(jsonTa.value.trim() || '{}');
    } catch (e) {
      hubToast('JSON 格式錯誤：' + e.message, true);
      return;
    }
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      hubToast('調色盤 JSON 必須為物件', true);
      return;
    }
    const clean = {};
    for (const [k, v] of Object.entries(parsed)) {
      if (!/^--[a-z0-9-]+$/i.test(k)) continue;
      if (typeof v !== 'string') continue;
      const val = v.trim();
      if (!val || /[;{}<>]/.test(val)) continue;
      clean[k] = val;
    }
    window.azuTheme.resetOverrides();
    if (Object.keys(clean).length) window.azuTheme.setOverrides(clean);
    syncUiFromTheme();
    hubToast(`已套用 ${Object.keys(clean).length} 個主題變數`);
  });

  document.getElementById('pal-reset-btn').addEventListener('click', () => {
    if (!window.azuTheme) return;
    window.azuTheme.resetOverrides();
    syncUiFromTheme();
    hubToast('已重設為預設主題色盤');
  });
})();

document.getElementById('hub-settings-btn')?.addEventListener('click', () => { document.getElementById('nav-menu-wrap')?.classList.remove('open'); if (typeof window.azuOpenSettingsModal === 'function') window.azuOpenSettingsModal(); });
document.getElementById('hub-guide-btn')?.addEventListener('click', () => { document.getElementById('nav-menu-wrap')?.classList.remove('open'); openGuideModal('__hub_global__'); });
document.getElementById('hub-uikit-btn')?.addEventListener('click', () => { document.getElementById('nav-menu-wrap')?.classList.remove('open'); window.open('/ui-kit', '_blank'); });
/* ── Customize Tools Order & Visibility Modal ── */
(function initToolLayoutModal() {
  const modal = document.getElementById('tool-layout-modal');
  const listEl = document.getElementById('tl-list');
  const openBtn = document.getElementById('hub-customize-tools-btn');
  const closeBtn = document.getElementById('tl-close-btn');
  const cancelBtn = document.getElementById('tl-cancel-btn');
  const saveBtn = document.getElementById('tl-save-btn');
  const resetBtn = document.getElementById('tl-reset-btn');
  if (!modal || !listEl || !openBtn) return;

  let draft = [];

  function renderDraft() {
    listEl.innerHTML = draft.map((it, i) => `
      <div class="tl-row${it.hidden ? ' is-hidden' : ''}" data-tl-idx="${i}" tabindex="0">
        <span class="tl-grip" aria-hidden="true"></span>
        <input type="checkbox" data-tl-chk="${i}" ${it.hidden ? '' : 'checked'} aria-label="${esc(it.name)}" />
        <div class="tl-info">
          <div class="tl-name">${esc(it.name)}</div>
          <div class="tl-meta">
            <span class="tl-pill${it.is_shared ? '' : ' local'}">${it.is_shared ? '共用工具' : '本地工具'}</span>
            <span>${esc(it.tag || it.category || '')}</span>
          </div>
        </div>
        <div class="tl-acts">
          <button type="button" class="btn" data-tl-up="${i}" ${i === 0 ? 'disabled' : ''} title="上移">↑</button>
          <button type="button" class="btn" data-tl-dn="${i}" ${i === draft.length - 1 ? 'disabled' : ''} title="下移">↓</button>
        </div>
      </div>`).join('');
    listEl.querySelectorAll('[data-tl-chk]').forEach((chk) => {
      chk.onchange = () => { draft[Number(chk.dataset.tlChk)].hidden = !chk.checked; renderDraft(); };
    });
    listEl.querySelectorAll('[data-tl-up]').forEach((b) => {
      b.onclick = () => {
        const i = Number(b.dataset.tlUp);
        if (i > 0) { [draft[i - 1], draft[i]] = [draft[i], draft[i - 1]]; renderDraft(); }
      };
    });
    listEl.querySelectorAll('[data-tl-dn]').forEach((b) => {
      b.onclick = () => {
        const i = Number(b.dataset.tlDn);
        if (i < draft.length - 1) { [draft[i], draft[i + 1]] = [draft[i + 1], draft[i]]; renderDraft(); }
      };
    });
    if (!listEl.dataset.azuTlSortBound && typeof window.azuBindBlockSort === 'function') {
      listEl.dataset.azuTlSortBound = '1';
      window.azuBindBlockSort(listEl, {
        itemSelector: '.tl-row',
        headSelector: '.tl-row',
        ignoreSelector: 'button, input, a',
        collapseOnDrag: false,
        scrollTarget: listEl.closest('.modal-body') || listEl,
        getIndex: (row) => Number(row.dataset.tlIdx),
        getLabel: (row) => (row.querySelector('.tl-name')?.textContent || '').trim(),
        onReorder: (fromIdx, destIdx) => {
          const [moved] = draft.splice(fromIdx, 1);
          draft.splice(destIdx, 0, moved);
          renderDraft();
        },
      });
    }
  }

  function closeModal() { modal.classList.remove('open'); }

  async function applyAndReload(payload, toastMsg) {
    try {
      const res = await api('/api/hub/tool-layout', { method: 'POST', body: JSON.stringify(payload) });
      if (!res || !res.ok) throw new Error((res && res.error) || 'Failed to save tool layout');
      const st = await api('/api/hub/status');
      hub.toolLayout = st.tool_layout || { tool_order: [], hidden_tools: [], category_order: [], all_tools: [] };
      hub.tools = normalizeGroupedToolOrder(st.tools || []);
      hub.tasks = (st.tasks || []).map((tk, idx) => ({ ...tk, num: String(hub.tools.length + idx + 1) }));
      renderQuickBar();
      renderHomeGrids();
      updateHubTabBadges();
      closeModal();
      hubToast(toastMsg);
    } catch (err) {
      hubToast((err && err.message) || '儲存工具設定失敗', true);
    }
  }

  openBtn.onclick = () => {
    const navWrap = document.getElementById('nav-menu-wrap');
    if (navWrap) navWrap.classList.remove('open');
    const src = (hub.toolLayout && Array.isArray(hub.toolLayout.all_tools) && hub.toolLayout.all_tools.length)
      ? hub.toolLayout.all_tools
      : hub.tools.map((t) => ({ id: t.id, name: t.name, tag: t.tag, category: classifyToolCategory(t), is_shared: Boolean(t.is_shared), hidden: false }));
    draft = src.map((x) => ({ ...x }));
    renderDraft();
    modal.classList.add('open');
  };
  closeBtn.onclick = closeModal;
  cancelBtn.onclick = closeModal;
  modal.onclick = (e) => { if (e.target === modal) closeModal(); };
  saveBtn.onclick = () => {
    const tool_order = draft.map((x) => x.id);
    const hidden_tools = draft.filter((x) => x.hidden).map((x) => x.id);
    applyAndReload({ tool_order, hidden_tools }, '已儲存工具順序與顯示設定至 hub_config.json');
  };
  resetBtn.onclick = () => {
    applyAndReload({ reset: true }, '已恢復預設工具順序（本地優先）');
  };
})();

