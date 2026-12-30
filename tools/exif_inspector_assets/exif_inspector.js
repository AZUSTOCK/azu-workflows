const AUTHOR_STORAGE_KEY = 'azu_exif_author_profile_v1';
const state = { targetDir: '', items: [], scanStats: null, hasPil: false, backupCount: 0, backups: [], compareRel: '', filter: 'all', authorSig: '', query: '', busy: false, sort: { key: '', dir: 'asc' }, profile: { author: '', copyright: '', aliases: '' } };

function loadAuthorProfile() {
  try {
    const raw = localStorage.getItem(AUTHOR_STORAGE_KEY);
    if (raw) {
      const obj = JSON.parse(raw);
      if (obj && typeof obj === 'object') {
        state.profile = {
          author: String(obj.author || '').trim(),
          copyright: String(obj.copyright || '').trim(),
          aliases: String(obj.aliases || '').trim(),
        };
      }
    }
  } catch (_) {}
  const aEl = document.getElementById('authorNameInput');
  const cEl = document.getElementById('copyrightTplInput');
  const alEl = document.getElementById('authorAliasesInput');
  if (aEl) aEl.value = state.profile.author;
  if (cEl) cEl.value = state.profile.copyright;
  if (alEl) {
    alEl.value = state.profile.aliases;
    if (window.azuCreateTagInput && !window._exifAliasWidget) {
      window._exifAliasWidget = window.azuCreateTagInput(alEl, { uppercase: false, prefix: '', splitRe: /[,，\r\n]+/ });
    }
    if (window._exifAliasWidget) window._exifAliasWidget.syncFromInput();
  }
  ['authorNameInput', 'copyrightTplInput', 'authorAliasesInput'].forEach(id => { if (window.azuResetInputUndo) window.azuResetInputUndo(document.getElementById(id)); });
  syncAuthorStatusPill();
}

function saveAuthorProfile() {
  state.profile = {
    author: (document.getElementById('authorNameInput')?.value || '').trim(),
    copyright: (document.getElementById('copyrightTplInput')?.value || '').trim(),
    aliases: (document.getElementById('authorAliasesInput')?.value || '').trim(),
  };
  try { localStorage.setItem(AUTHOR_STORAGE_KEY, JSON.stringify(state.profile)); } catch (_) {}
  syncAuthorStatusPill();
  renderList();
}

function getProfileCheck() {
  const author = String(state.profile.author || '').trim();
  const tpl = String(state.profile.copyright || '').trim();
  const hasAny = Boolean(author || tpl);
  const unresolvedAuthor = tpl.includes('{author}') && !author;
  const year = String(new Date().getFullYear());
  const renderedCopy = tpl ? tpl.replace(/\{year\}/g, year).replace(/\{author\}/g, author).trim() : '';
  return { author, tpl, hasAny, unresolvedAuthor, renderedCopy, ready: hasAny && !unresolvedAuthor };
}

function syncAuthorStatusPill() {
  const pill = document.getElementById('authorStatusPill');
  const chk = getProfileCheck();
  if (pill) {
    if (chk.unresolvedAuthor) {
      pill.textContent = azuT('exif.author_name_missing', '缺少作者名稱');
      pill.className = 'azu-pill warn';
    } else if (chk.hasAny) {
      pill.textContent = chk.author || azuT('exif.copyright_configured', '已設定版權宣告');
      pill.className = 'azu-pill ok';
    } else {
      pill.textContent = azuT('common.shared.not_set', '尚未設定');
      pill.className = 'azu-pill';
    }
  }
  const pvEl = document.getElementById('signPreviewText');
  const copyBtn = document.getElementById('copyPreviewBtn');
  if (pvEl) {
    if (chk.unresolvedAuthor) {
      pvEl.className = 'sign-preview-text warn';
      pvEl.textContent = azuT('exif.copyright_template_uses_fill_in_auth', '版權模板包含 {author}，請先填寫「作者名稱」才能寫入。');
      if (copyBtn) copyBtn.disabled = true;
    } else if (!chk.hasAny) {
      pvEl.className = 'sign-preview-text muted';
      pvEl.textContent = azuT('exif.preview_not_configured_enter_author', '實際寫入預覽：尚未設定（請填寫作者名稱或點上方快速模板）。');
      if (copyBtn) copyBtn.disabled = true;
    } else {
      pvEl.className = 'sign-preview-text';
      const parts = [];
      if (chk.author) parts.push(`${azuT('exif.author', '作者：')}${chk.author}`);
      if (chk.renderedCopy) parts.push(`${azuT('exif.copyright', '版權：')}${chk.renderedCopy}`);
      const sep = (typeof window.azuGetLang === 'function' && window.azuGetLang() !== 'zh') ? '  |  ' : ' ｜ ';
      pvEl.textContent = parts.join(sep);
      if (copyBtn) copyBtn.disabled = false;
    }
  }
}

function getOwnerTokens() {
  const raw = [];
  if (state.profile.author) raw.push(state.profile.author);
  if (state.profile.aliases) {
    state.profile.aliases.split(/[,;\n]+/).forEach(s => { const t = s.trim(); if (t) raw.push(t); });
  }
  const seen = new Set();
  const out = [];
  raw.forEach(tok => {
    const n = tok.replace(/\s+/g, ' ').toLowerCase();
    if (n && !seen.has(n)) { seen.add(n); out.push(n); }
  });
  return out;
}

function classifyOwnership(it) {
  const exA = String(it.author || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const exC = String(it.copyright || '').replace(/\s+/g, ' ').trim().toLowerCase();
  if (!exA && !exC) return 'unclaimed';
  const tokens = getOwnerTokens();
  if (!tokens.length) return 'third_party';
  const hay = (exA + ' ' + exC).trim();
  const isWord = (ch) => /^[0-9a-z_]$/i.test(ch);
  return tokens.some(tok => {
    if (tok === exA || tok === exC) return true;
    const escTok = tok.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const pre = isWord(tok[0]) ? '(?:^|[^0-9a-z_])' : '';
    const suf = isWord(tok[tok.length - 1]) ? '(?:$|[^0-9a-z_])' : '';
    return new RegExp(pre + escTok + suf).test(hay);
  }) ? 'mine' : 'third_party';
}

function canSignItem(it) {
  const own = classifyOwnership(it);
  if (own === 'third_party') return false;
  return it.ext === '.svg' || state.hasPil;
}
function syncPilWarn() { const el = document.getElementById('pilWarn'); if (el) el.style.display = state.hasPil ? 'none' : 'block'; }
const _tr = (s) => (window.azuTranslateText ? window.azuTranslateText(s) : s);
function esc(s) { return window.azuEsc(s); }
function toast(msg, isErr) {
  if (window.azuToast) window.azuToast(msg, Boolean(isErr));
}

function setBtnTip(el, msg) {
  if (!el) return;
  if (msg) { el.setAttribute('data-tooltip', _tr(msg)); el.title = _tr(msg); }
  else { el.removeAttribute('data-tooltip'); el.removeAttribute('title'); }
}

function updateStripBtn() {
  const checkedEls = Array.from(document.querySelectorAll('.row-chk:checked'));
  const byRel = new Map(state.items.map(it => [it.rel_path, it]));
  const stripCount = checkedEls.filter(cb => {
    const it = byRel.get(cb.value);
    return it && it.strippable && it.has_metadata && classifyOwnership(it) !== 'third_party';
  }).length;
  const signCount = checkedEls.filter(cb => {
    const it = byRel.get(cb.value);
    return it && canSignItem(it);
  }).length;
  const chk = getProfileCheck();
  const stripBtn = document.getElementById('stripSelBtn');
  if (stripBtn) {
    stripBtn.disabled = !state.hasPil || stripCount === 0;
    const sp = stripBtn.querySelector('span:last-child');
    if (sp) sp.textContent = stripCount ? azuT('exif.clean_selected_exif', { p1: stripCount }, '清理已勾選 EXIF ({p1})') : azuT('exif.strip_selected_exif', '清理已勾選 EXIF');
    if (!state.hasPil) setBtnTip(stripBtn, azuT('exif.pillow_is_not_installed_cannot_strip', '缺少 Pillow 套件，無法清理點陣圖 EXIF'));
    else if (stripCount === 0) setBtnTip(stripBtn, azuT('exif.selected_images_have_no_strippable_r', '目前勾選的圖片沒有可清理的點陣 EXIF（SVG 不需清理 EXIF）'));
    else setBtnTip(stripBtn, azuT('exif.strip_exif_gps_metadata_from_selecte', '清理已勾選點陣圖的 EXIF／GPS／中繼資料（清理前自動備份）'));
  }
  const signBtn = document.getElementById('signSelBtn');
  if (signBtn) {
    signBtn.disabled = signCount === 0;
    const sp = signBtn.querySelector('span:last-child');
    if (sp) sp.textContent = signCount ? azuT('exif.write_author_metadata', { p1: signCount }, '寫入作者資訊 ({p1})') : azuT('exif.write_author_info', '寫入作者資訊');
    if (signCount === 0) {
      setBtnTip(signBtn, checkedEls.length ? azuT('exif.selected_locked_or_no_pil', '已勾選的圖片為他人版權（已鎖定）或缺少 Pillow 無法寫入') : azuT('exif.select_at_least_one_image_to_sign', '請先勾選至少一張要寫入的圖片'));
    } else if (!chk.hasAny) {
      setBtnTip(signBtn, azuT('exif.author_or_copyright_not_configured_y', '尚未設定作者名稱或版權宣告，點擊展開設定面板'));
    } else if (chk.unresolvedAuthor) {
      setBtnTip(signBtn, azuT('exif.copyright_template_uses_click_to_fil', '版權模板包含 {author}，請先填寫作者名稱（點擊展開設定）'));
    } else {
      setBtnTip(signBtn, azuT('exif.write_author_copyright_metadata_to_s', '為已勾選圖片寫入作者／版權簽章（寫入前自動備份）'));
    }
  }
  const unclaimedSignable = state.items.filter(it => classifyOwnership(it) === 'unclaimed' && canSignItem(it)).length;
  const selU = document.getElementById('selUnsignedBtn');
  if (selU) selU.disabled = unclaimedSignable === 0;
  const signAll = document.getElementById('signAllUnsignedBtn');
  if (signAll) {
    signAll.disabled = unclaimedSignable === 0;
    if (unclaimedSignable === 0) setBtnTip(signAll, azuT('exif.no_signable_unsigned_images_found', '目前沒有可寫入的未簽章圖片'));
    else if (!chk.hasAny) setBtnTip(signAll, azuT('exif.author_or_copyright_not_configured_y', '尚未設定作者名稱或版權宣告，點擊展開設定面板'));
    else if (chk.unresolvedAuthor) setBtnTip(signAll, azuT('exif.copyright_template_uses_fill_in_auth_2', '版權模板包含 {author}，請先填寫作者名稱'));
    else setBtnTip(signAll, azuT('exif.write_author_copyright_metadata_to_a', '一鍵為所有未簽章圖片補齊作者／版權資訊（寫入前自動備份）'));
  }
  if (state.floatBar) {
    state.floatBar.update(checkedEls.length);
    state.floatBar.setActionDisabled('strip', !state.hasPil || stripCount === 0);
    state.floatBar.setActionDisabled('sign', signCount === 0);
  }
}

function getCheckedExifRels() {
  return Array.from(document.querySelectorAll('.row-chk:checked')).map(cb => cb.value);
}

function openExifHandoff() {
  if (!state.handoffDock) return;
  const rels = getCheckedExifRels();
  const targetDir = (document.getElementById('targetDir')?.value || '').trim();
  state.handoffDock.setContext({
    title: rels.length ? azuT('exif.exif_cross_tool_handoff_image_s', { p1: rels.length }, 'EXIF 跨工具傳遞（{p1} 張）') : azuT('exif.exif_cross_tool_handoff', 'EXIF 跨工具傳遞'),
    summary: azuT('exif.send_current_folder_or_selected_imag', '將目前目錄或已勾選圖片直接送往其他媒體工具繼續處理：'),
    items: rels.length ? rels.slice(0, 6).concat(rels.length > 6 ? [azuT('exif.more', { p1: rels.length - 6 }, '+{p1} 張')] : []) : (targetDir ? [targetDir] : []),
    actions: window.azuBuildHandoffActions('azu_exif_inspector', { target_dir: targetDir, items: rels }, [
      { label: azuT('common.shared.send_to_webp_converter', '送往 WebP 轉換'), target: 'azu_webp_converter', onClick: () => toast(azuT('exif.folder_handed_off_to_webp_converter', '已將目錄傳遞至 WebP 轉換器')) },
      { label: azuT('common.shared.send_to_media_pipeline', '送往媒體管線'), target: 'azu_media_pipeline', onClick: () => toast(azuT('exif.folder_handed_off_to_media_publish_p', '已將目錄傳遞至媒體發布管線')) },
      { label: azuT('exif.send_to_image_crop', '送往圖片裁切'), target: 'azu_image_tool', onClick: () => toast(azuT('exif.folder_handed_off_to_image_tool', '已將目錄傳遞至圖片工具')) },
    ]),
  });
}

function openExifWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    runScan();
    return;
  }
  const rels = getCheckedExifRels();
  const byRel = new Map(state.items.map(it => [it.rel_path, it]));
  const stripCount = rels.filter(r => {
    const it = byRel.get(r);
    return it && it.strippable && it.has_metadata && classifyOwnership(it) !== 'third_party';
  }).length;
  const signCount = rels.filter(r => {
    const it = byRel.get(r);
    return it && canSignItem(it);
  }).length;
  const targetDir = (document.getElementById('targetDir')?.value || '').trim() || azuT('common.shared.no_folder_selected', '（尚未指定目錄）');
  const chk = getProfileCheck();
  const preserveCopy = Boolean(document.getElementById('preserveCopyCb')?.checked);
  window.azuOpenStepperModal({
    id: 'exifWizardBackdrop',
    title: azuT('exif.exif_inspection_copyright_signing_wi', 'EXIF 檢查與版權簽章流程精靈'),
    icon: 'sparkle',
    doneText: azuT('common.action.close', '關閉'),
    initialLog: `[EXIF Inspector] Target: ${targetDir}\nScanned: ${state.items.length} | Selected: ${rels.length} (strip=${stripCount}, sign=${signCount})\n`,
    steps: [
      {
        id: 'scan',
        label: azuT('exif.folder_author', '目錄與作者'),
        title: azuT('exif.scan_folder_author_signing_settings', '掃描目錄與作者簽章設定'),
        badge: chk.hasAny ? azuT('exif.author_set', '已設定作者') : azuT('exif.author_not_set', '未設定作者'),
        state: state.items.length > 0 ? 'ok' : '',
        bodyHtml: `<div class="azu-zone is-info"><div class="azu-zone-body">`
          + `<div>${azuT('common.shared.target_folder', '目標資料夾：')}<code>${esc(targetDir)}</code></div>`
          + `<div>${azuT('exif.pillow_status', 'Pillow 狀態：')}<strong>${state.hasPil ? azuT('exif.pil_available_rw', '可用（支援讀寫）') : azuT('exif.not_installed_read_only', '未安裝（僅唯讀）')}</strong> · ${esc(azuT('exif.preserve_copy_lbl', '清理時保留版權：'))}${preserveCopy ? azuT('common.status.yes', '是') : azuT('common.status.no', '否')}</div>`
          + `<div>${esc(azuT('exif.author_sig_lbl', '作者簽章設定：'))}${chk.hasAny ? azuT('common.shared.ready', '已就緒') : azuT('exif.not_set_fill_in_before_writing_autho', '尚未設定（寫入作者前請先填寫）')}</div>`
          + `<div class="azu-row" style="margin-top:6px;"><button type="button" id="exWizScanBtn" class="azu-btn small">${azuT('exif.rescan_images', '重新掃描圖片')}</button></div>`
          + `</div></div>`,
      },
      {
        id: 'review',
        label: azuT('exif.selection_check', '選取檢核'),
        title: azuT('exif.selected_images_risk_count_check', '已勾選圖片風險與數量檢核'),
        badge: azuT('exif.selected', { p1: rels.length }, '{p1} 張已選'),
        state: rels.length > 0 ? 'ok' : '',
        bodyHtml: `<div class="azu-zone ${stripCount > 0 ? 'is-warn' : 'is-ok'}"><div class="azu-zone-body">`
          + `<div>${azuT('exif.total_scanned', '已掃描總計：')}<strong>${state.items.length}</strong> ${azuT('exif.image_s_selected', '張 · 已勾選：')}<strong>${rels.length}</strong> ${azuT('common.shared.image_s', '張')}</div>`
          + `<div>${azuT('exif.privacy_exif_cleanable', '可清理隱私 EXIF：')}<strong>${stripCount}</strong> ${azuT('exif.image_s_author_signable', '張 · 可寫入作者簽章：')}<strong>${signCount}</strong> ${azuT('common.shared.image_s', '張')}</div>`
          + `<div style="color:var(--muted);">${azuT('exif.all_cleanup_and_signing_operations_a', '所有清理與簽章作業都會先自動備份至中繼資料備份區，可隨時比對或還原。')}</div>`
          + `</div></div>`,
      },
      {
        id: 'exec',
        label: azuT('exif.run_handoff', '執行與接續'),
        title: azuT('exif.batch_processing_cross_tool_handoff', '批次處理與跨工具接續'),
        badge: (stripCount > 0 || signCount > 0) ? azuT('common.status.ready', '就緒') : azuT('exif.waiting_for_selection', '等待勾選'),
        bodyHtml: `<div class="azu-zone is-accent"><div class="azu-zone-body">`
          + `<div>${azuT('exif.run_exif_cleanup_or_write_author_met', '可於此直接執行 EXIF 清理或寫入作者資訊，完成後可將圖片交接至 WebP 轉換器或媒體發布管線。')}</div>`
          + `<div class="azu-row" style="margin-top:6px;">`
          + `<button type="button" id="exWizStripBtn" class="azu-btn small danger" ${(!state.hasPil || stripCount === 0) ? 'disabled' : ''}>${esc(azuT('exif.btn_clean_exif_cnt', { p1: stripCount }, '清理 EXIF ({p1})'))}</button>`
          + `<button type="button" id="exWizSignBtn" class="azu-btn small primary" ${signCount === 0 ? 'disabled' : ''}>${esc(azuT('exif.btn_write_author_cnt', { p1: signCount }, '寫入作者 ({p1})'))}</button>`
          + `<button type="button" id="exWizHandoffBtn" class="azu-btn small">${azuT('exif.open_cross_tool_handoff', '開啟跨工具傳遞')}</button>`
          + `</div></div></div>`,
      },
    ],
    onMount: (ctrl) => {
      document.getElementById('exWizScanBtn')?.addEventListener('click', async () => {
        ctrl.appendLog('[Scan] Scanning images...\n');
        await runScan();
        ctrl.setStepState('scan', 'ok', azuT('exif.image_s_2', { p1: state.items.length }, '{p1} 張'));
        ctrl.appendLog(`[Scan] Done. Total=${state.items.length}\n`);
      });
      document.getElementById('exWizStripBtn')?.addEventListener('click', async () => {
        ctrl.appendLog('[Strip] Launching EXIF strip...\n');
        ctrl.close();
        await runStrip();
      });
      document.getElementById('exWizSignBtn')?.addEventListener('click', async () => {
        ctrl.appendLog('[Sign] Launching author signing...\n');
        ctrl.close();
        await runSign(false);
      });
      document.getElementById('exWizHandoffBtn')?.addEventListener('click', () => {
        ctrl.close();
        openExifHandoff();
      });
    },
  });
}

function openDetail(item) {
  const modal = document.getElementById('exifDetailModal');
  document.getElementById('detTitle').textContent = item.rel_path;
  const img = document.getElementById('detPreview');
  img.classList.remove('loaded');
  img.removeAttribute('src');
  if (state.targetDir) {
    img.onload = () => img.classList.add('loaded');
    img.onerror = () => img.classList.remove('loaded');
    img.src = `/api/exif/preview?root=${encodeURIComponent(state.targetDir)}&rel=${encodeURIComponent(item.rel_path)}`;
  }
  const dim = (item.width && item.height) ? `${item.width}×${item.height}` : '—';
  document.getElementById('detKv').innerHTML = `
    <div class="k">${esc(azuT('exif.format_size', '格式／尺寸'))}</div><div>${esc(item.format || item.ext)} · ${esc(dim)} · ${item.size_kb} KB</div>
    <div class="k">${esc(azuT('exif.author_2', '作者'))}</div><div>${item.author ? esc(item.author) : `<span style="color:var(--muted);">${esc(azuT('exif.no_author_metadata_found', '未找到作者資訊'))}</span>`}${item.author_source ? ` <span class="copy-src">[${esc(item.author_source)}]</span>` : ''}</div>
    <div class="k">${esc(azuT('exif.copyright_2', '版權'))}</div><div>${item.copyright ? esc(item.copyright) : `<span style="color:var(--muted);">${esc(azuT('exif.no_copyright_metadata_found', '未找到版權資訊'))}</span>`}${item.copyright_source ? ` <span class="copy-src">[${esc(item.copyright_source)}]</span>` : ''}</div>
    <div class="k">${esc(azuT('exif.chunks', '資料區塊'))}</div><div>${(item.chunks && item.chunks.length) ? item.chunks.map(c => `<span class="azu-pill">${esc(c)}</span>`).join(' ') : '—'}</div>
    ${item.error ? `<div class="k">${esc(azuT('common.shared.error', '錯誤'))}</div><div style="color:var(--err);">${esc(item.error)}</div>` : ''}
  `;
  const ex = item.exif_entries || [];
  document.getElementById('detExifWrap').innerHTML = ex.length
    ? `<div style="font-size:12px;font-weight:600;margin-bottom:5px;color:var(--text-soft);">${esc(azuT('exif.exif_tags', 'EXIF 欄位'))} (${ex.length})</div>
       <table class="azu-table" style="border:1px solid var(--border);"><thead><tr><th style="width:70px;">Tag</th><th style="width:180px;">Name</th><th>Value</th></tr></thead>
       <tbody>${ex.map(e => `<tr><td><code>${esc(e.tag)}</code></td><td>${esc(e.name)}</td><td style="word-break:break-all;">${esc(e.value)}</td></tr>`).join('')}</tbody></table>`
    : '';
  const tf = item.text_fields || [];
  document.getElementById('detTextWrap').innerHTML = tf.length
    ? `<div style="font-size:12px;font-weight:600;margin-bottom:5px;color:var(--text-soft);">${esc(azuT('exif.text_metadata_fields', '文字中繼欄位'))} (${tf.length})</div>
       <table class="azu-table" style="border:1px solid var(--border);"><thead><tr><th style="width:180px;">Field</th><th>Value</th></tr></thead>
       <tbody>${tf.map(f => `<tr><td><code>${esc(f.name)}</code></td><td style="word-break:break-all;">${esc(f.value)}</td></tr>`).join('')}</tbody></table>`
    : '';
  modal.classList.add('show');
}

function renderList() {
  const body = document.getElementById('exifBody');
  const q = state.query;
  const filtered = state.items
    .map((it, idx) => ({ it, idx }))
    .filter(({ it }) => {
      if (state.filter === 'signed' && !it.has_copyright) return false;
      if (state.filter === 'unsigned' && it.has_copyright) return false;
      if (state.filter === 'mine' && classifyOwnership(it) !== 'mine') return false;
      if (state.filter === 'third_party' && classifyOwnership(it) !== 'third_party') return false;
      if (state.filter === 'meta' && !it.has_metadata) return false;
      if (state.filter === 'gps' && !it.has_gps) return false;
      if (state.filter === 'clean' && it.has_metadata) return false;
      if (state.authorSig && getItemSigKey(it) !== state.authorSig) return false;
      if (q) {
        const hay = `${it.rel_path} ${it.author || ''} ${it.copyright || ''} ${(it.chunks || []).join(' ')}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  if (state.sort.key) {
    const k = state.sort.key;
    const mul = state.sort.dir === 'asc' ? 1 : -1;
    const rank = (it) => (it.has_gps ? 3 : (it.has_metadata && !it.has_copyright ? 2 : (it.has_copyright ? 1 : 0)));
    filtered.sort((a, b) => {
      if (k === 'size') return ((a.it.size_kb || 0) - (b.it.size_kb || 0)) * mul;
      if (k === 'status') return (rank(a.it) - rank(b.it)) * mul;
      if (k === 'author') return String(a.it.author || '').localeCompare(String(b.it.author || '')) * mul;
      return String(a.it.rel_path || '').localeCompare(String(b.it.rel_path || '')) * mul;
    });
  }
  if (!filtered.length) {
    body.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:18px;">${esc(azuT('exif.no_matching_image_files_found', '沒有符合條件的圖片檔案。'))}</td></tr>`;
    document.getElementById('chkAll').checked = false;
    updateStripBtn();
    return;
  }
  body.innerHTML = filtered.map(({ it, idx }) => {
    const dim = (it.width && it.height) ? `${it.width}×${it.height}` : '—';
    const badges = [];
    const ownership = classifyOwnership(it);
    if (it.has_gps) badges.push('<span class="azu-pill err">GPS</span>');
    if (ownership === 'mine') badges.push(`<span class="azu-pill ok">${esc(azuT('exif.mine', '本人作品'))}</span>`);
    else if (ownership === 'third_party') badges.push(`<span class="azu-pill warn" title="${esc(azuT('exif.detected_non_owner_author_copyright', '偵測到非本人的作者／版權資訊，已自動鎖定防止誤改'))}">${esc(azuT('exif.third_party_locked', '他人版權（已鎖定）'))}</span>`);
    else if (it.has_metadata) badges.push('<span class="azu-pill warn">EXIF</span>');
    else badges.push(`<span class="azu-pill">${esc(azuT('common.shared.clean', '乾淨'))}</span>`);
    if (it.ext === '.svg') badges.push('<span class="azu-pill">SVG</span>');
    if (it.has_backup) badges.push(`<button type="button" class="azu-pill ok backup-pill-btn" data-open-backup="${esc(it.rel_path)}" title="${esc(azuT('exif.click_to_view_and_compare_exif_backu', '點此檢視並比對 EXIF 備份'))}">${esc(azuT('exif.backed_up', '有備份'))}</button>`);

    const copyHtml = it.has_copyright
      ? `<div class="copy-meta">${it.author ? `<div><strong>${esc(it.author)}</strong></div>` : ''}${it.copyright ? `<div>${esc(it.copyright)}</div>` : ''}</div>`
      : `<span style="color:var(--muted);font-size:11.5px;">—</span>`;

    const chunks = (it.chunks || []).map(c => `<span class="azu-pill">${esc(c)}</span>`).join('');
    const tagSummary = Object.entries(it.tags || {}).slice(0, 3).map(([k, v]) => `<code>${esc(k)}=${esc(v.slice(0, 42))}</code>`).join(' ');
    const canSelect = ownership !== 'third_party' && (canSignItem(it) || (it.has_metadata && it.strippable));
    return `<tr>
      <td><input type="checkbox" class="row-chk" value="${esc(it.rel_path)}" ${canSelect ? '' : 'disabled'} /></td>
      <td style="word-break:break-all;"><code>${esc(it.rel_path)}</code></td>
      <td>${it.size_kb} KB<br><span style="color:var(--muted);font-size:11px;">${esc(dim)}</span></td>
      <td><div class="tag-list">${badges.join('')}</div></td>
      <td>${copyHtml}</td>
      <td><div class="tag-list">${chunks}</div><div style="font-size:11px;color:var(--muted);margin-top:3px;word-break:break-all;">${tagSummary}</div></td>
      <td><button type="button" class="azu-btn small det-btn" data-idx="${idx}">${esc(azuT('exif.details', '詳情'))}</button></td>
    </tr>`;
  }).join('');
  body.querySelectorAll('.row-chk').forEach(cb => cb.addEventListener('change', updateStripBtn));
  body.querySelectorAll('.det-btn').forEach(btn => btn.addEventListener('click', () => {
    const it = state.items[Number(btn.dataset.idx)];
    if (it) openDetail(it);
  }));
  body.querySelectorAll('.backup-pill-btn').forEach(btn => btn.addEventListener('click', () => {
    const rel = btn.getAttribute('data-open-backup') || '';
    if (rel) openBackupManager(rel);
  }));
  document.getElementById('chkAll').checked = false;
  updateStripBtn();
}

function getItemSigKey(it) {
  const a = String(it && it.author || '').trim();
  const c = String(it && it.copyright || '').trim();
  if (!a && !c) return '';
  return JSON.stringify([a, c]);
}

function syncAuthorFilterSelect() {
  if (typeof window.azuSyncDatalist === 'function') {
    const vals = [];
    (state.items || []).forEach((it) => {
      if (it.author) vals.push(it.author);
      if (it.copyright) vals.push(it.copyright);
      const rel = String(it.rel_path || '').replace(/\\/g, '/');
      const slash = rel.lastIndexOf('/');
      if (slash > 0) vals.push(rel.slice(0, slash + 1));
    });
    window.azuSyncDatalist('pathSearchInput', 'exifPathSearchList', vals, { max: 60 });
  }
  const sel = document.getElementById('authorFilterSelect');
  if (!sel) return;
  const counts = new Map();
  const labels = new Map();
  state.items.forEach(it => {
    const key = getItemSigKey(it);
    if (!key) return;
    counts.set(key, (counts.get(key) || 0) + 1);
    if (!labels.has(key)) {
      const a = String(it.author || '').trim();
      const c = String(it.copyright || '').trim();
      labels.set(key, a && c ? `${a} — ${c}` : (a || c));
    }
  });
  const entries = Array.from(counts.entries()).sort((a, b) => b[1] - a[1] || String(labels.get(a[0])).localeCompare(String(labels.get(b[0]))));
  if (!entries.length) {
    state.authorSig = '';
    sel.style.display = 'none';
    sel.innerHTML = '';
    return;
  }
  if (state.authorSig && !counts.has(state.authorSig)) {
    state.authorSig = '';
  }
  const totalSigned = entries.reduce((sum, [, n]) => sum + n, 0);
  sel.innerHTML = `<option value="">${esc(azuT('exif.all_author_signatures', '全部作者簽章'))} (${totalSigned})</option>` +
    entries.map(([key, cnt]) => {
      const full = labels.get(key) || '';
      const shortTxt = full.length > 42 ? `${full.slice(0, 40)}…` : full;
      return `<option value="${esc(key)}" title="${esc(full)}">${esc(shortTxt)} (${cnt})</option>`;
    }).join('');
  sel.value = state.authorSig;
  sel.style.display = '';
}

function renderStatsRow() {
  const res = state.scanStats;
  const row = document.getElementById('statsRow');
  if (!res || !row) return;
  const tipFilter = esc(azuT('exif.click_to_filter_matching_images', '點擊篩選對應圖片'));
  row.innerHTML =
    `<button type="button" class="azu-pill stat-pill" data-stat-filter="all" data-tooltip="${tipFilter}">${esc(azuT('exif.total', '總計'))}: ${res.total}</button>` +
    `<button type="button" class="azu-pill ok stat-pill" data-stat-filter="signed" data-tooltip="${tipFilter}">${esc(azuT('exif.signed', '有簽章'))}: ${res.with_copyright}</button>` +
    `<button type="button" class="azu-pill stat-pill" data-stat-filter="unsigned" data-tooltip="${tipFilter}">${esc(azuT('exif.unsigned', '無簽章'))}: ${res.without_copyright}</button>` +
    `<button type="button" class="azu-pill warn stat-pill" data-stat-filter="meta" data-tooltip="${tipFilter}">${esc(azuT('exif.metadata', '中繼資料'))}: ${res.with_metadata}</button>` +
    `<button type="button" class="azu-pill err stat-pill" data-stat-filter="gps" data-tooltip="${tipFilter}">GPS: ${res.with_gps}</button>` +
    `<span class="azu-pill">${esc(res.has_pil ? azuT('exif.pillow_ready', 'Pillow 就緒') : azuT('exif.stdlib_scan_only', '僅標準庫掃描'))}</span>` +
    (res.truncated ? `<span class="azu-pill warn">${esc(azuT('exif.scan_limit_reached_truncated', '已達掃描上限（部分圖片未顯示）'))}</span>` : '');
  row.querySelectorAll('.stat-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      const next = btn.getAttribute('data-stat-filter') || 'all';
      state.filter = (state.filter === next && next !== 'all') ? 'all' : next;
      const sel = document.getElementById('filterMode');
      if (sel) sel.value = state.filter;
      syncStatPillActive();
      renderList();
    });
  });
  syncStatPillActive();
}

function syncStatPillActive() {
  document.querySelectorAll('#statsRow .stat-pill').forEach(btn => {
    btn.classList.toggle('is-active', btn.getAttribute('data-stat-filter') === state.filter);
  });
}

async function runScan() {
  const target_dir = (document.getElementById('targetDir').value || '').trim();
  if (!target_dir) { toast(azuT('exif.please_enter_a_target_folder_path_fi', '請先輸入目標資料夾路徑'), true); return; }
  const res = await window.azuFetch('/api/exif/scan', { method: 'POST', body: { target_dir }, label: azuT('exif.scanning_image_exif', '正在掃描圖片 EXIF') });
  state.targetDir = res.target_dir;
  state.items = res.items || [];
  state.hasPil = !!res.has_pil;
  state.backupCount = Number(res.backup_count || 0);
  syncPilWarn();
  syncBackupBtn();
  syncAuthorFilterSelect();
  state.scanStats = {
    total: res.total || 0,
    with_copyright: res.with_copyright || 0,
    without_copyright: res.without_copyright || 0,
    with_metadata: res.with_metadata || 0,
    with_gps: res.with_gps || 0,
    has_pil: !!res.has_pil,
    truncated: !!res.truncated,
  };
  renderStatsRow();
  renderList();
}

function getLegalDisclaimer() { return azuT('exif.disclaimer_before_writing_or_modifyi', '【免責聲明】使用本工具寫入或變更中繼資料前，請確認您為該圖片之合法權利人或已取得適當授權；因擅自篡改、移除或冒用他人著作權標示所衍生之一切法律責任，概由使用者自行承擔，與本工具提供者無涉。另請留意，EXIF／XMP／SVG 權屬欄位均屬明文中繼資料，僅供標示與聲明之用，寫入後不具防止第三方修改、覆寫或移除之技術效力。'); }

async function runBatchedExifOp({ url, paths, baseLabel, errorFallback, buildBody, onBatchResult }) {
  if (state.busy || !paths.length) return { cancelled: false, aborted: true };
  state.busy = true;
  try {
    return await window.azuRunBatched({
      url,
      items: paths,
      chunkSize: 6,
      baseLabel,
      errorFallback,
      buildBody,
      onBatchResult,
    });
  } finally {
    state.busy = false;
  }
}

async function runStrip() {
  if (state.busy) return;
  const byRel = new Map(state.items.map(it => [it.rel_path, it]));
  const rel_paths = Array.from(document.querySelectorAll('.row-chk:checked'))
    .map(cb => cb.value)
    .filter(rel => {
      const it = byRel.get(rel);
      return it && it.strippable && it.has_metadata && classifyOwnership(it) !== 'third_party';
    });
  if (!rel_paths.length) return;
  const preserve = document.getElementById('preserveCopyCb').checked;
  const note = preserve ? azuT('exif.author_copyright_signature_will_be_p', '（保留作者與版權簽章）') : azuT('exif.author_copyright_signature_will_also', '（會一併清除作者與版權簽章）');
  if (!(await window.azuConfirm(azuT('exif.clean_metadata_on_image_s_automatica', { p1: rel_paths.length, p2: note }, '確定要清理 {p1} 張圖片的中繼資料嗎？{p2}清理前會自動備份至 .azu-backups/。') + '\n\n' + getLegalDisclaimer()))) return;
  let totalCount = 0;
  let skipRo = 0;
  let backupDir = '';
  const { cancelled } = await runBatchedExifOp({
    url: '/api/exif/strip',
    paths: rel_paths,
    baseLabel: azuT('exif.backing_up_stripping_exif', '正在備份並清理 EXIF'),
    errorFallback: azuT('exif.error_while_stripping_exif', '清理 EXIF 時發生錯誤'),
    buildBody: (batch) => ({
      target_dir: state.targetDir,
      rel_paths: batch,
      preserve_copyright: preserve,
      owner_author: state.profile.author,
      owner_aliases: state.profile.aliases,
      protect_third_party: true,
    }),
    onBatchResult: (res) => {
      totalCount += Number(res.count || 0);
      skipRo += (res.skipped_readonly || []).length;
      if (!backupDir && res.backup_dir) backupDir = res.backup_dir;
    },
  });
  if (cancelled) {
    toast(azuT('exif.cleanup_cancelled_image_s_completed', { p1: totalCount }, '已取消清理（已完成 {p1} 張）'));
  } else if (totalCount === 0 && skipRo > 0) {
    toast(azuT('exif.skipped_read_only_animated_image_s_n', { p1: skipRo }, '略過 {p1} 張唯讀／動態圖片，未修改任何檔案'));
  } else if (skipRo > 0) {
    toast(azuT('exif.cleaned_image_s_skipped_read_only_an', { p1: totalCount, p2: skipRo, p3: backupDir }, '已清理 {p1} 張（略過 {p2} 張唯讀／動態圖，已備份至 {p3}）'));
  } else {
    toast(azuT('exif.cleaned_metadata_on_image_s_backed_u', { p1: totalCount, p2: backupDir }, '已清理 {p1} 張圖片中繼資料（已備份至 {p2}）'));
  }
  await runScan();
}

async function runSign(relPaths) {
  if (state.busy) return;
  const chk = getProfileCheck();
  if (!chk.hasAny || chk.unresolvedAuthor) {
    toast(chk.unresolvedAuthor
      ? azuT('exif.template_needs_author', '版權模板包含 {author}，請先在「作者簽章設定」填寫作者名稱')
      : azuT('exif.please_enter_an_author_name_or_copyr', '請先在「作者簽章設定」填寫作者名稱或版權宣告'), true);
    const panel = document.getElementById('authorPanel');
    if (panel) panel.open = true;
    const inp = document.getElementById('authorNameInput');
    if (inp) {
      if (typeof window.azuScrollCardIntoView === 'function') {
        try { inp.focus({ preventScroll: true }); } catch { inp.focus(); }
        window.azuScrollCardIntoView(null, inp, { align: 'center', padTop: 12, sync: true });
      } else {
        inp.focus();
        inp.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }
    return;
  }
  const byRel = new Map(state.items.map(it => [it.rel_path, it]));
  const paths = relPaths || Array.from(document.querySelectorAll('.row-chk:checked'))
    .map(cb => cb.value)
    .filter(rel => {
      const it = byRel.get(rel);
      return it && canSignItem(it);
    });
  if (!paths.length) return;
  if (!(await window.azuConfirm(azuT('exif.write_author_copyright_metadata_to_i', { p1: paths.length }, '確定要為 {p1} 張圖片寫入作者／版權資訊嗎？寫入前會自動備份至 .azu-backups/，他人版權檔案將自動跳過。') + '\n\n' + getLegalDisclaimer()))) return;
  let totalCount = 0;
  let skipTp = 0;
  let skipRo = 0;
  let backupDir = '';
  const { cancelled } = await runBatchedExifOp({
    url: '/api/exif/sign',
    paths,
    baseLabel: azuT('exif.backing_up_writing_author_metadata', '正在備份並寫入作者資訊'),
    errorFallback: azuT('exif.error_while_writing_author_metadata', '寫入作者資訊時發生錯誤'),
    buildBody: (batch) => ({
      target_dir: state.targetDir,
      rel_paths: batch,
      author: state.profile.author,
      copyright_text: state.profile.copyright,
      aliases: state.profile.aliases,
      allow_update_mine: true,
    }),
    onBatchResult: (res) => {
      totalCount += Number(res.count || 0);
      skipTp += (res.skipped_third_party || []).length;
      skipRo += (res.skipped_readonly || []).length;
      if (!backupDir && res.backup_dir) backupDir = res.backup_dir;
    },
  });
  if (cancelled) {
    toast(azuT('exif.write_cancelled_image_s_completed', { p1: totalCount }, '已取消寫入（已完成 {p1} 張）'));
  } else if (totalCount === 0) {
    toast(skipTp ? azuT('exif.skipped_third_party_copyrighted_imag', { p1: skipTp }, '略過 {p1} 張他人版權圖片，未修改任何檔案') : azuT('exif.no_image_files_were_modified', '未修改任何圖片檔案'), true);
  } else if (skipTp > 0 || skipRo > 0) {
    toast(azuT('exif.wrote_image_s_skipped_protected_read', { p1: totalCount, p2: skipTp + skipRo, p3: backupDir }, '已寫入 {p1} 張（略過 {p2} 張受保護或唯讀圖片，已備份至 {p3}）'));
  } else {
    toast(azuT('exif.wrote_author_metadata_to_image_s_bac', { p1: totalCount, p2: backupDir }, '已寫入 {p1} 張圖片作者資訊（已備份至 {p2}）'));
  }
  await runScan();
}

document.getElementById('scanBtn').onclick = runScan;
document.getElementById('stripSelBtn').onclick = runStrip;
document.getElementById('signSelBtn').onclick = () => runSign();
document.getElementById('selUnsignedBtn').onclick = () => {
  const byRel = new Map(state.items.map(it => [it.rel_path, it]));
  document.querySelectorAll('.row-chk:not(:disabled)').forEach(cb => {
    const it = byRel.get(cb.value);
    cb.checked = Boolean(it && classifyOwnership(it) === 'unclaimed');
  });
  updateStripBtn();
};
document.getElementById('signAllUnsignedBtn').onclick = () => {
  const targets = state.items.filter(it => classifyOwnership(it) === 'unclaimed' && canSignItem(it)).map(it => it.rel_path);
  runSign(targets);
};


document.querySelectorAll('#authorPanel .tpl-chip[data-tpl]').forEach(btn => {
  btn.addEventListener('click', () => {
    const cEl = document.getElementById('copyrightTplInput');
    if (!cEl) return;
    window.azuSetInputValWithUndo(cEl, btn.getAttribute('data-tpl') || '');
    saveAuthorProfile();
  });
});
document.querySelectorAll('#authorPanel .tpl-chip[data-suffix]').forEach(btn => {
  btn.addEventListener('click', () => {
    const cEl = document.getElementById('copyrightTplInput');
    if (!cEl) return;
    const suf = (btn.getAttribute('data-suffix') || '').trim();
    if (!suf) return;
    let cur = cEl.value.trim();
    if (!cur) cur = '© {year} {author}';
    const escSuf = suf.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const reEnd = new RegExp('(?:\\.\\s*|\\s+)' + escSuf + '$', 'i');
    let nextVal = cur;
    if (reEnd.test(cur)) {
      nextVal = cur.replace(reEnd, '').trim();
    } else {
      const isAscii = /^[A-Za-z0-9]/.test(suf);
      const sep = isAscii ? (cur.endsWith('.') ? ' ' : '. ') : ' ';
      nextVal = cur + sep + suf;
    }
    window.azuSetInputValWithUndo(cEl, nextVal);
    saveAuthorProfile();
  });
});
document.getElementById('copyCopyrightSymBtn').onclick = async () => {
  const ok = window.azuCopyText ? await window.azuCopyText('©') : false;
  toast(ok ? azuT('exif.copied_copyright', '已複製 ©') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
};
document.getElementById('copyPreviewBtn').onclick = async () => {
  const chk = getProfileCheck();
  const txt = chk.renderedCopy || chk.author;
  if (!txt) return;
  const ok = window.azuCopyText ? await window.azuCopyText(txt) : false;
  toast(ok ? azuT('exif.copied_preview_text', '已複製預覽文字') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
};
document.getElementById('clearAuthorBtn').onclick = () => {
  ['authorNameInput', 'copyrightTplInput', 'authorAliasesInput'].forEach(id => {
    const el = document.getElementById(id);
    if (el) window.azuSetInputValWithUndo(el, '');
  });
  saveAuthorProfile();
};
const _debouncedSaveAuthor = window.azuDebounce ? window.azuDebounce(saveAuthorProfile, 180) : saveAuthorProfile;
['authorNameInput', 'copyrightTplInput', 'authorAliasesInput'].forEach(id => {
  window.azuBindInputUndo(document.getElementById(id), _debouncedSaveAuthor);
});
document.getElementById('filterMode').addEventListener('change', (e) => { state.filter = e.target.value; syncStatPillActive(); renderList(); });
document.getElementById('authorFilterSelect').addEventListener('change', (e) => { state.authorSig = e.target.value; renderList(); });
const _debouncedRenderList = window.azuDebounce ? window.azuDebounce(renderList, 120) : renderList;
document.getElementById('pathSearchInput').addEventListener('input', (e) => {
  state.query = (e.target.value || '').trim().toLowerCase();
  _debouncedRenderList();
});
document.getElementById('chkAll').addEventListener('change', (e) => {
  document.querySelectorAll('.row-chk:not(:disabled)').forEach(cb => { cb.checked = e.target.checked; });
  updateStripBtn();
});
document.getElementById('detCloseBtn').addEventListener('click', () => {
  document.getElementById('exifDetailModal').classList.remove('show');
});
document.getElementById('exifDetailModal').addEventListener('click', (e) => {
  if (e.target === e.currentTarget) e.currentTarget.classList.remove('show');
});
function syncBackupBtn() {
  const btn = document.getElementById('openBackupsBtn');
  if (!btn) return;
  const sp = btn.querySelector('span:last-child');
  const base = azuT('exif.backups', '備份管理');
  if (sp) sp.textContent = state.backupCount > 0 ? `${base} (${state.backupCount})` : base;
}

function updateBackupSelBtns() {
  const checked = Array.from(document.querySelectorAll('.bk-row-chk:checked')).map(cb => cb.value);
  const rBtn = document.getElementById('backupRestoreSelBtn');
  const dBtn = document.getElementById('backupDeleteSelBtn');
  const cBtn = document.getElementById('backupClearAllBtn');
  if (rBtn) rBtn.disabled = checked.length === 0;
  if (dBtn) dBtn.disabled = checked.length === 0;
  if (cBtn) cBtn.disabled = state.backups.length === 0;
}

function renderBackupList() {
  const tbody = document.getElementById('backupListBody');
  const q = (document.getElementById('backupSearchInput')?.value || '').trim().toLowerCase();
  const rows = state.backups.filter(it => {
    if (!q) return true;
    const hay = `${it.rel_path} ${it.author || ''} ${it.copyright || ''} ${it.op || ''}`.toLowerCase();
    return hay.includes(q);
  });
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:16px;">${esc(azuT('exif.no_metadata_backups_stored_yet', '目前尚無中繼資料備份。'))}</td></tr>`;
    const allCb = document.getElementById('backupChkAll');
    if (allCb) allCb.checked = false;
    updateBackupSelBtns();
    return;
  }
  tbody.innerHTML = rows.map(it => {
    const opLabel = it.op === 'strip' ? azuT('exif.before_strip', '清理前') : (it.op === 'sign' ? azuT('exif.before_sign', '寫入前') : (it.op || '—'));
    const sig = it.author || it.copyright || azuT('exif.unsigned', '無簽章');
    const missBadge = it.exists ? '' : `<span class="azu-pill err" style="margin-left:4px;">${esc(azuT('exif.file_missing', '原檔不存在'))}</span>`;
    return `<tr>
      <td><input type="checkbox" class="bk-row-chk" value="${esc(it.rel_path)}" /></td>
      <td style="word-break:break-all;"><code>${esc(it.rel_path)}</code>${missBadge}</td>
      <td style="font-size:11.5px;color:var(--muted);white-space:nowrap;">${esc(it.saved_at || '—')}</td>
      <td><span class="azu-pill">${esc(opLabel)}</span></td>
      <td style="font-size:11.5px;word-break:break-word;">${esc(sig)}</td>
      <td style="white-space:nowrap;">
        <button type="button" class="azu-btn small bk-cmp-btn" data-rel="${esc(it.rel_path)}">${esc(azuT('exif.compare', '比對'))}</button>
        <button type="button" class="azu-btn small primary bk-rst-btn" data-rel="${esc(it.rel_path)}" ${it.exists ? '' : 'disabled'}>${esc(azuT('exif.adopt', '採用'))}</button>
        <button type="button" class="azu-btn small danger bk-del-btn" data-rel="${esc(it.rel_path)}">${esc(azuT('common.action.delete', '刪除'))}</button>
      </td>
    </tr>`;
  }).join('');
  tbody.querySelectorAll('.bk-row-chk').forEach(cb => cb.addEventListener('change', updateBackupSelBtns));
  tbody.querySelectorAll('.bk-cmp-btn').forEach(btn => btn.addEventListener('click', () => compareBackupItem(btn.dataset.rel)));
  tbody.querySelectorAll('.bk-rst-btn').forEach(btn => btn.addEventListener('click', () => restoreBackupPaths([btn.dataset.rel])));
  tbody.querySelectorAll('.bk-del-btn').forEach(btn => btn.addEventListener('click', () => deleteBackupPaths([btn.dataset.rel], false)));
  const allCb = document.getElementById('backupChkAll');
  if (allCb) allCb.checked = false;
  updateBackupSelBtns();
}

async function openBackupManager(focusRel = '') {
  const target_dir = state.targetDir || (document.getElementById('targetDir')?.value || '').trim();
  if (!target_dir) { toast(azuT('exif.please_enter_a_target_folder_path_fi', '請先輸入目標資料夾路徑'), true); return; }
  state.targetDir = target_dir;
  const res = await window.azuFetch('/api/exif/backups/list', {
    method: 'POST',
    body: { target_dir },
    label: azuT('exif.loading_exif_backup_list', '正在讀取 EXIF 備份清單'),
  });
  state.backups = res.items || [];
  state.backupCount = Number(res.count || state.backups.length);
  syncBackupBtn();
  renderBackupList();
  const pane = document.getElementById('backupComparePane');
  if (pane) { pane.style.display = 'none'; pane.innerHTML = ''; }
  document.getElementById('exifBackupModal').classList.add('show');
  if (focusRel) {
    await compareBackupItem(focusRel);
  }
}

async function compareBackupItem(relPath) {
  if (!relPath) return;
  const res = await window.azuFetch('/api/exif/backups/compare', {
    method: 'POST',
    body: { target_dir: state.targetDir, rel_path: relPath },
    label: azuT('exif.comparing_backup_with_current_file', '正在比對備份與目前檔案'),
  });
  state.compareRel = relPath;
  const pane = document.getElementById('backupComparePane');
  if (!pane) return;
  const statusPill = !res.exists
    ? `<span class="azu-pill err">${esc(azuT('exif.file_missing', '原檔不存在'))}</span>`
    : (res.has_diff
      ? `<span class="azu-pill warn">${esc(azuT('exif.differs_from_current_file', '與目前檔案有差異'))}</span>`
      : `<span class="azu-pill ok">${esc(azuT('exif.matches_current_file', '與目前檔案一致'))}</span>`);
  const diffs = res.diffs || [];
  const rowsHtml = diffs.length
    ? diffs.map(d => {
        const cls = d.status === 'changed' ? 'diff-row-changed' : (d.status === 'removed' ? 'diff-row-removed' : (d.status === 'added' ? 'diff-row-added' : ''));
        const badge = d.status === 'changed'
          ? `<span class="azu-pill warn">${esc(azuT('exif.changed', '已變更'))}</span>`
          : (d.status === 'removed'
            ? `<span class="azu-pill err">${esc(azuT('exif.backup_only', '備份獨有'))}</span>`
            : (d.status === 'added'
              ? `<span class="azu-pill ok">${esc(azuT('exif.current_only', '目前新增'))}</span>`
              : `<span class="azu-pill">${esc(azuT('exif.same', '相同'))}</span>`));
        return `<tr class="${cls}">
          <td style="white-space:nowrap;"><code>${esc(d.label)}</code></td>
          <td style="word-break:break-word;">${esc(d.backup || '—')}</td>
          <td style="word-break:break-word;">${esc(d.current || '—')}</td>
          <td>${badge}</td>
        </tr>`;
      }).join('')
    : `<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:10px;">${esc(azuT('exif.neither_the_backup_nor_the_current_f', '備份與目前檔案皆無中繼資料欄位。'))}</td></tr>`;

  pane.innerHTML = `
    <div class="backup-compare-head">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
        <code style="font-size:12.5px;word-break:break-all;">${esc(relPath)}</code>
        ${statusPill}
        <span style="font-size:11.5px;color:var(--muted);">${esc(azuT('exif.backup_time', '備份時間'))}：${esc(res.backup?.saved_at || '—')}</span>
      </div>
      <div class="azu-row" style="gap:6px;">
        <button type="button" class="azu-btn small primary" id="cmpRestoreBtn" ${res.exists ? '' : 'disabled'}>${esc(azuT('exif.adopt_backup_restore_exif', '採用此備份（還原 EXIF）'))}</button>
        <button type="button" class="azu-btn small danger" id="cmpDeleteBtn">${esc(azuT('exif.delete_backup', '刪除此備份'))}</button>
      </div>
    </div>
    <table class="azu-table" style="border:1px solid var(--border);background:var(--panel);">
      <thead>
        <tr>
          <th style="width:22%;">${esc(azuT('exif.field', '欄位'))}</th>
          <th style="width:33%;">${esc(azuT('exif.backup_value', '備份內容'))}</th>
          <th style="width:33%;">${esc(azuT('exif.current_file', '目前檔案'))}</th>
          <th style="width:12%;">${esc(azuT('common.shared.status', '狀態'))}</th>
        </tr>
      </thead>
      <tbody>${rowsHtml}</tbody>
    </table>`;
  pane.style.display = 'flex';
  const rBtn = document.getElementById('cmpRestoreBtn');
  if (rBtn) rBtn.onclick = () => restoreBackupPaths([relPath]);
  const dBtn = document.getElementById('cmpDeleteBtn');
  if (dBtn) dBtn.onclick = () => deleteBackupPaths([relPath], false);
}

async function restoreBackupPaths(relPaths) {
  if (state.busy || !relPaths || !relPaths.length) return;
  if (!(await window.azuConfirm(azuT('exif.restore_exif_backups_for_image_s_and', { p1: relPaths.length }, '確定要採用 {p1} 張圖片的 EXIF 備份並覆寫目前中繼資料嗎？')))) return;
  let totalCount = 0;
  let failCnt = 0;
  const { cancelled } = await runBatchedExifOp({
    url: '/api/exif/backups/restore',
    paths: relPaths,
    baseLabel: azuT('exif.restoring_exif_metadata', '正在還原 EXIF 中繼資料'),
    errorFallback: azuT('exif.error_while_restoring_exif_metadata', '還原 EXIF 中繼資料時發生錯誤'),
    buildBody: (batch) => ({ target_dir: state.targetDir, rel_paths: batch }),
    onBatchResult: (res) => {
      totalCount += Number(res.count || 0);
      failCnt += (res.failed || []).length + (res.missing || []).length;
    },
  });
  if (cancelled) {
    toast(azuT('exif.restore_cancelled_image_s_completed', { p1: totalCount }, '已取消還原（已完成 {p1} 張）'));
  } else if (totalCount > 0 && failCnt > 0) {
    toast(azuT('exif.restored_metadata_for_image_s_skippe', { p1: totalCount, p2: failCnt }, '已還原 {p1} 張圖片中繼資料（{p2} 張略過或失敗）'));
  } else if (totalCount > 0) {
    toast(azuT('exif.restored_metadata_for_image_s', { p1: totalCount }, '已還原 {p1} 張圖片中繼資料'));
  } else {
    toast(azuT('exif.no_image_metadata_was_restored', '未還原任何圖片中繼資料'), true);
  }
  await runScan();
  if (document.getElementById('exifBackupModal').classList.contains('show')) {
    await openBackupManager(state.compareRel && relPaths.includes(state.compareRel) ? state.compareRel : '');
  }
}

async function deleteBackupPaths(relPaths, deleteAll) {
  if (state.busy) return;
  const msg = deleteAll
    ? azuT('exif.clear_all_exif_backups_for_this_fold', '確定要清空此資料夾的全部 EXIF 備份嗎？此動作無法復原。')
    : azuT('exif.delete_exif_backup_s', { p1: relPaths.length }, '確定要刪除 {p1} 筆 EXIF 備份嗎？');
  if (!(await window.azuConfirm(msg, { danger: true }))) return;
  state.busy = true;
  let res;
  try {
    res = await window.azuFetch('/api/exif/backups/delete', {
      method: 'POST',
      body: { target_dir: state.targetDir, rel_paths: relPaths || [], delete_all: !!deleteAll },
      label: azuT('exif.deleting_exif_backups', '正在刪除 EXIF 備份'),
    });
  } finally {
    state.busy = false;
  }
  toast(azuT('exif.deleted_exif_backup_s', { p1: res.deleted || 0 }, '已刪除 {p1} 筆 EXIF 備份'));
  if (deleteAll || (state.compareRel && (relPaths || []).includes(state.compareRel))) {
    state.compareRel = '';
  }
  await runScan();
  await openBackupManager(state.compareRel);
}

document.getElementById('openBackupsBtn').addEventListener('click', () => openBackupManager());
document.getElementById('backupCloseBtn').addEventListener('click', () => {
  document.getElementById('exifBackupModal').classList.remove('show');
});
document.getElementById('exifBackupModal').addEventListener('click', (e) => {
  if (e.target === e.currentTarget) e.currentTarget.classList.remove('show');
});
document.getElementById('backupSearchInput').addEventListener('input', renderBackupList);
document.getElementById('backupChkAll').addEventListener('change', (e) => {
  document.querySelectorAll('.bk-row-chk').forEach(cb => { cb.checked = e.target.checked; });
  updateBackupSelBtns();
});
document.getElementById('backupRestoreSelBtn').addEventListener('click', () => {
  const paths = Array.from(document.querySelectorAll('.bk-row-chk:checked')).map(cb => cb.value);
  restoreBackupPaths(paths);
});
document.getElementById('backupDeleteSelBtn').addEventListener('click', () => {
  const paths = Array.from(document.querySelectorAll('.bk-row-chk:checked')).map(cb => cb.value);
  deleteBackupPaths(paths, false);
});
document.getElementById('backupClearAllBtn').addEventListener('click', () => deleteBackupPaths([], true));

window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    document.getElementById('exifDetailModal').classList.remove('show');
    document.getElementById('exifBackupModal').classList.remove('show');
  }
});
document.getElementById('targetDir').addEventListener('keydown', (e) => { if (window.azuIsPlainEnter(e)) runScan(); });
window.addEventListener('azu:langchange', () => {
  syncAuthorStatusPill();
  syncBackupBtn();
  syncAuthorFilterSelect();
  renderStatsRow();
  renderList();
  if (document.getElementById('exifBackupModal').classList.contains('show')) {
    renderBackupList();
  }
});

document.getElementById('btnExifWizard')?.addEventListener('click', openExifWizard);

document.addEventListener('DOMContentLoaded', async () => {
  loadAuthorProfile();
  if (typeof window.azuCreateHandoffDock === 'function') {
    state.handoffDock = window.azuCreateHandoffDock({ get title() { return azuT('exif.exif_cross_tool_handoff', 'EXIF 跨工具傳遞'); } });
  }
  if (typeof window.azuCreateFloatingActionBar === 'function') {
    state.floatBar = window.azuCreateFloatingActionBar({
      formatCount: (n) => azuT('exif.selected_2', { p1: n }, '已選 {p1} 張'),
      clearLabel: azuT('common.shared.clear_selection', '清除選取'),
      actions: [
        { id: 'strip', label: azuT('exif.strip_exif', '清理 EXIF'), variant: 'danger', onClick: () => runStrip() },
        { id: 'sign', label: azuT('exif.write_author_info', '寫入作者資訊'), variant: 'primary', onClick: () => runSign(false) },
        { id: 'wizard', label: azuT('common.shared.workflow_wizard', '流程精靈'), onClick: () => openExifWizard() },
        { id: 'handoff', label: azuT('common.shared.send_to_another_tool', '送往其他工具'), onClick: () => openExifHandoff() },
      ],
      onClear: () => {
        document.querySelectorAll('.row-chk:checked').forEach(c => { c.checked = false; });
        const chkAll = document.getElementById('chkAll');
        if (chkAll) chkAll.checked = false;
        updateStripBtn();
      },
    });
  }
  const handoff = typeof window.azuConsumeHandoff === 'function' ? window.azuConsumeHandoff('azu_exif_inspector') : null;
  try {
    const d = await window.azuFetch('/api/exif/default-root', { label: false, silent: true });
    if (d.target_dir && !(handoff && handoff.target_dir)) document.getElementById('targetDir').value = d.target_dir;
    state.hasPil = !!d.has_pil;
    syncPilWarn();
  } catch (_) {}
  if (window.azuPopulateRepoSelect) {
    await window.azuPopulateRepoSelect(document.getElementById('repoSelect'), document.getElementById('targetDir'), () => runScan());
  }
  if (handoff && handoff.target_dir) {
    const inp = document.getElementById('targetDir');
    if (inp) inp.value = String(handoff.target_dir);
    toast(azuT('common.shared.received_folder_handoff_from_ano', '已接收來自其他工具的目錄交接'));
    await runScan();
  }
  if (window.azuBindTableSort) {
    window.azuBindTableSort(document.querySelector('.azu-table-wrap table'), state.sort, () => renderList());
  }
});

if (window.azuBindExpandToggle) {
  window.azuBindExpandToggle({ btn: 'tblExpandBtn', target: 'resultTblWrap' });
}
if (window.azuBindBrowseFolder) {
  window.azuBindBrowseFolder(
    document.getElementById('browseDirBtn'),
    document.getElementById('targetDir'),
    () => runScan(),
    { errorMessage: azuT('exif.unable_to_open_folder_picker_dialog', '無法開啟資料夾選擇視窗') }
  );
}

if (window.azuBindTemplateTokens) {
  window.azuBindTemplateTokens('copyrightTplInput', [
    { tok: '{year}', desc: 'Current year (YYYY)', sample: () => String(new Date().getFullYear()) },
    { tok: '{author}', desc: 'Author name', sample: () => (document.getElementById('authorNameInput') && document.getElementById('authorNameInput').value.trim()) || 'Author' },
  ]);
}

(function _azuUpgradeSelectsAuto() {
  const apply = () => {
    if (typeof window.azuUpgradeSelectToPicker !== 'function') return;
    window.azuUpgradeSelectToPicker('filterMode', { compact: true, minWidth: '170px', maxWidth: '240px' });
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', apply, { once: true });
  } else {
    apply();
  }
})();
