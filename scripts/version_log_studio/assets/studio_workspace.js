const _VLS_PEP440_RE = /^(?:(\d+)!)?(\d+(?:\.\d+)*)(?:[-_.]?(alpha|beta|preview|pre|a|b|c|rc)[-_.]?(\d+)?)?(?:-(\d+)|[-_.]?(post|rev|r)[-_.]?(\d+)?)?(?:[-_.]?(dev)[-_.]?(\d+)?)?(?:\+([a-z0-9]+(?:[-_.][a-z0-9]+)*))?$/i;
const _VLS_LEAD_PFX_RE = /^[A-Za-z]+[-_/]?(?=\d)/;
const _VLS_PRE_CANON = { a: 'a', alpha: 'a', b: 'b', beta: 'b', c: 'rc', pre: 'rc', preview: 'rc', rc: 'rc' };
const _VLS_VER_CORE_RE = /^((?:[A-Za-z][A-Za-z0-9_-]*[-_][A-Za-z]*|[A-Za-z]+)?)(\d+\.\d+\.\d+(?:\.\d+)?)/;

function _vlsIsPrereleaseVersion(ver) {
  const s = String(ver || '').trim().split('+')[0];
  if (!s) return false;
  if (/(?:^|[-._])(post|rev|r)[-_.]?\d*$/i.test(s)) return false;
  return /(?:^|[-._])(alpha|beta|preview|pre|rc|dev)(?:[-._0-9]*)$|\d(?:a|b|c|rc)\d+$/i.test(s);
}

function _vlsCanonicalizePep440(cand) {
  const m = _VLS_PEP440_RE.exec(cand);
  if (!m) return null;
  const [, epoch, rel, preL, preN, postN1, postL, postN2, devL, devN, local] = m;
  if (local) return { ok: false, isLocal: true, local, pep440: '' };
  const parts = [];
  if (epoch && Number(epoch) !== 0) parts.push(`${Number(epoch)}!`);
  parts.push(rel.split('.').map(x => String(Number(x))).join('.'));
  if (preL) parts.push(`${_VLS_PRE_CANON[preL.toLowerCase()]}${preN ? Number(preN) : 0}`);
  if (postN1) parts.push(`.post${Number(postN1)}`);
  else if (postL) parts.push(`.post${postN2 ? Number(postN2) : 0}`);
  if (devL) parts.push(`.dev${devN ? Number(devN) : 0}`);
  return { ok: true, isLocal: false, pep440: parts.join('') };
}

function _vlsNormalizePep440Preview(raw, tagPrefix) {
  const text = String(raw || '').trim();
  const isPre = _vlsIsPrereleaseVersion(text);
  if (!text) return { raw: '', ok: false, pep440: '', isPre: false, isLocal: false, note: '' };
  const pfx = String(tagPrefix || '');
  let res = null;
  if (pfx) {
    const cand = text.startsWith(pfx) ? text.slice(pfx.length) : text;
    res = _vlsCanonicalizePep440(cand);
  } else {
    res = _vlsCanonicalizePep440(text);
    if (!res) {
      const stripped = text.replace(_VLS_LEAD_PFX_RE, '');
      if (stripped !== text) res = _vlsCanonicalizePep440(stripped);
    }
  }
  if (res && res.ok) {
    return { raw: text, ok: true, pep440: res.pep440, isPre, isLocal: false, note: '' };
  }
  if (res && res.isLocal) {
    return { raw: text, ok: false, pep440: '', isPre, isLocal: true, note: azuT('vls.pypi_does_not_allow_local_identifier', 'PyPI 不允許 +local 識別碼，建議改用標準版本或 .post1') };
  }
  return { raw: text, ok: false, pep440: '', isPre, isLocal: false, note: azuT('vls.non_standard_pep_440_suffix_pypi_rec', '非標準 PEP 440 後綴（PyPI 建議使用 a/b/rc/.dev/.post）') };
}

function _vlsEffectiveScheme() {
  if (state.data && state.data.effective_version_scheme) return state.data.effective_version_scheme;
  const cfg = (state.data && state.data.config) || {};
  if (cfg.version_scheme === 'pep440' || cfg.version_scheme === 'general') return cfg.version_scheme;
  return (state.data && state.data.is_python_project) ? 'pep440' : 'general';
}

function _vlsRenderVerPreview(el, rawVal) {
  if (!el) return;
  const raw = String(rawVal || '').trim();
  if (!raw) { el.style.display = 'none'; el.innerHTML = ''; return; }
  const cfg = (state.data && state.data.config) || {};
  const pfx = typeof cfg.version_prefix === 'string' ? cfg.version_prefix : '';
  const scheme = _vlsEffectiveScheme();
  const info = _vlsNormalizePep440Preview(raw, pfx);
  const pills = [`<span class="ver-preview-pill">Tag: ${esc(raw)}</span>`];
  if (info.ok) {
    pills.push(`<span class="ver-preview-pill ok">PyPI: ${esc(info.pep440)}</span>`);
  } else if (scheme === 'pep440') {
    pills.push(`<span class="ver-preview-pill warn">${azuT('vls.pypi_incompatible', 'PyPI: 不相容')}</span>`);
  }
  if (info.isPre) {
    pills.push(`<span class="ver-preview-pill pre">Pre-release</span>`);
  }
  let noteHtml = '';
  if (!info.ok && scheme === 'pep440' && info.note) {
    noteHtml = `<span class="ver-preview-note">${esc(info.note)}</span>`;
  }
  el.innerHTML = pills.join('') + noteHtml;
  el.style.display = 'flex';
}

const _VLS_PREFIX_PRESETS = [
  { value: 'V', get label() { return azuT('vls.uppercase_v', '大寫 V'); }},
  { value: 'v', get label() { return azuT('vls.lowercase_v_pep_440', '小寫 v (PEP 440)'); }},
  { value: 'U', get label() { return azuT('vls.update_u', '更新版 U'); }},
  { value: '', get label() { return azuT('vls.no_prefix', '無前綴'); }},
  { value: 'release-', label: 'release-' },
];
const _VLS_SUFFIX_PRESETS = [
  { value: '', get label() { return azuT('vls.stable_none', 'stable (無後綴)'); }},
  { value: '-a.1', label: 'Alpha' },
  { value: '-b.1', label: 'Beta' },
  { value: '-rc.1', label: 'RC' },
  { value: '.dev0', label: 'Dev' },
  { value: '.post1', label: 'Post' },
];

function _vlsSplitVersion(raw) {
  const s = String(raw || '').trim();
  if (!s) return { prefix: '', core: '', suffix: '' };
  const m = _VLS_VER_CORE_RE.exec(s);
  if (m) return { prefix: m[1] || '', core: m[2] || '', suffix: s.slice(m[0].length) || '' };
  const m2 = /^([^0-9]*?)(\d+(?:\.\d+)*)(.*)$/.exec(s);
  if (m2) return { prefix: m2[1] || '', core: m2[2] || '', suffix: m2[3] || '' };
  return { prefix: '', core: s, suffix: '' };
}

function _vlsJoinVersion(prefix, core, suffix) {
  const c = String(core || '').trim();
  if (!c) return '';
  const p = String(prefix || '').trim();
  const sf = String(suffix || '').trim();
  if (/^[A-Za-z]/.test(c)) {
    const sp = _vlsSplitVersion(c);
    if (sp.prefix && sp.core) return c + (sf && !sp.suffix ? sf : '');
  }
  return p + c + sf;
}

function _vlsDefaultPrefixSuffix() {
  const logs = (state.data && Array.isArray(state.data.logs)) ? state.data.logs : [];
  const activeLogs = logs.filter(l => !l.archived);
  const src = activeLogs.length ? activeLogs[0] : (logs.length ? logs[0] : null);
  if (src && src.version) {
    const sp = _vlsSplitVersion(src.version);
    return { prefix: sp.prefix, suffix: sp.suffix };
  }
  return { prefix: 'V', suffix: '' };
}

let _vlsOpenComboPop = null;
function _vlsCloseAllCombos() {
  const pop = _vlsOpenComboPop;
  if (!pop) return;
  _vlsOpenComboPop = null;
  pop.hidden = true;
  if (typeof window.azuRestorePopover === 'function' && pop._ownerWrap) {
    window.azuRestorePopover(pop._ownerWrap, pop);
  }
}

function _vlsBindCombo(inputId, items) {
  const inp = document.getElementById(inputId);
  if (!inp || inp._vlsComboBound) return;
  const wrap = inp.closest('.vls-combo');
  const btn = wrap && wrap.querySelector('.vls-combo-btn');
  if (!wrap || !btn) return;
  inp._vlsComboBound = true;

  const pop = document.createElement('div');
  pop.className = 'vls-combo-pop';
  pop.hidden = true;
  pop._ownerWrap = wrap;
  const renderComboItems = () => {
    const trTxt = (s) => (typeof window.azuTranslateText === 'function' ? window.azuTranslateText(s) : s);
    pop.innerHTML = items.map((it) =>
      `<button type="button" class="vls-combo-opt" data-val="${esc(it.value)}"><code>${esc(it.value || azuT('vls.none', '(無)'))}</code><span>${esc(trTxt(it.label))}</span></button>`
    ).join('');
  };
  renderComboItems();
  wrap.appendChild(pop);

  const openMenu = () => {
    const wasSame = _vlsOpenComboPop === pop;
    _vlsCloseAllCombos();
    if (wasSame) return;
    renderComboItems();
    const cur = inp.value;
    pop.querySelectorAll('.vls-combo-opt').forEach((opt) => {
      opt.classList.toggle('active', opt.dataset.val === cur);
    });
    pop.hidden = false;
    _vlsOpenComboPop = pop;
    if (typeof window.azuPortalPopover === 'function') {
      window.azuPortalPopover(wrap, pop, { align: 'left', offset: 4, fallbackWidth: 150, fallbackHeight: 170 });
    }
  };

  btn.addEventListener('click', (e) => { e.stopPropagation(); openMenu(); });
  inp.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' && !e.altKey && !e.ctrlKey && !e.metaKey) { e.preventDefault(); openMenu(); }
    else if (e.key === 'Escape' && _vlsOpenComboPop === pop) { e.stopPropagation(); _vlsCloseAllCombos(); }
  });
  pop.addEventListener('click', (e) => {
    e.stopPropagation();
    const opt = e.target.closest('.vls-combo-opt');
    if (!opt) return;
    inp.value = opt.dataset.val || '';
    _vlsCloseAllCombos();
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    inp.dispatchEvent(new Event('change', { bubbles: true }));
    inp.focus();
  });
  if (!document._vlsComboGlobalBound) {
    document._vlsComboGlobalBound = true;
    document.addEventListener('click', _vlsCloseAllCombos);
    window.addEventListener('resize', _vlsCloseAllCombos, { passive: true });
    window.addEventListener('scroll', (e) => {
      if (!_vlsOpenComboPop) return;
      if (e.target && _vlsOpenComboPop.contains(e.target)) return;
      _vlsCloseAllCombos();
    }, { capture: true, passive: true });
  }
}

function _vlsGetNewLogFullVer() {
  const pfx = document.getElementById('new-log-prefix')?.value || '';
  const core = document.getElementById('new-log-ver')?.value || '';
  const suf = document.getElementById('new-log-suffix')?.value || '';
  return _vlsJoinVersion(pfx, core, suf);
}

function _vlsSyncNewLogPreview() {
  _vlsRenderVerPreview(document.getElementById('new-log-ver-preview'), _vlsGetNewLogFullVer());
}

function _vlsSetDetVersionParts(fullVer) {
  const sp = _vlsSplitVersion(fullVer);
  const pEl = document.getElementById('det-ver-prefix');
  const cEl = document.getElementById('det-ver-core');
  const sEl = document.getElementById('det-ver-suffix');
  const hEl = document.getElementById('det-version');
  if (pEl) pEl.value = sp.prefix;
  if (cEl) cEl.value = sp.core;
  if (sEl) sEl.value = sp.suffix;
  if (hEl) hEl.value = fullVer || '';
  const pv = document.getElementById('rename-ver-preview');
  if (pv) { pv.style.display = 'none'; pv.innerHTML = ''; }
}
window._vlsSetDetVersionParts = _vlsSetDetVersionParts;

function _vlsReadDetVersionParts() {
  const pfx = document.getElementById('det-ver-prefix')?.value || '';
  const core = document.getElementById('det-ver-core')?.value || '';
  const suf = document.getElementById('det-ver-suffix')?.value || '';
  return _vlsJoinVersion(pfx, core, suf);
}

function _vlsSyncDetVersionEdit() {
  const full = _vlsReadDetVersionParts();
  const hEl = document.getElementById('det-version');
  const renameChk = document.getElementById('det-rename-dir-chk');
  const syncDir = !renameChk || renameChk.checked;
  const pv = document.getElementById('rename-ver-preview');
  if (full && full !== state.activeVer) {
    _vlsRenderVerPreview(pv, full);
  } else if (pv) {
    pv.style.display = 'none';
    pv.innerHTML = '';
  }
  if (!syncDir) {
    if (hEl) hEl.value = full;
    syncLogDirty(true);
    updateLivePreview(false);
  }
}

let _vlsLastProjectSlug = '';
let _vlsUserTouchedNewPfx = false;
let _vlsUserTouchedNewSuf = false;

function syncMetaStripSummary(tag, color, dispVer, isHiddenDraft, extraMap) {
  const stEl = document.getElementById('meta-sum-status');
  if (stEl) {
    const stTxt = tag || (document.getElementById('det-status')?.value || '-');
    stEl.textContent = stTxt;
    if (color) {
      stEl.style.color = color;
      stEl.style.borderColor = color + '66';
      stEl.style.background = color + '1f';
    }
  }
  const dtEl = document.getElementById('meta-sum-date');
  if (dtEl) dtEl.textContent = document.getElementById('det-date')?.value || '';
  const vdEl = document.getElementById('meta-sum-ver-diff');
  if (vdEl) {
    const dv = dispVer || (document.getElementById('det-version')?.value || '').trim();
    const showDiff = Boolean(state.activeVer && dv && dv !== state.activeVer);
    vdEl.style.display = showDiff ? 'inline-block' : 'none';
    if (showDiff) vdEl.textContent = dv;
  }
  const hdEl = document.getElementById('meta-sum-hidden');
  if (hdEl) hdEl.style.display = isHiddenDraft ? 'inline-block' : 'none';
  const exEl = document.getElementById('meta-sum-extra');
  if (exEl) {
    const cnt = extraMap ? Object.keys(extraMap).length : document.querySelectorAll('#det-extra-rows .det-kv-row').length;
    exEl.style.display = cnt > 0 ? 'inline-block' : 'none';
    if (cnt > 0) exEl.textContent = `+${cnt}`;
  }
  const dsEl = document.getElementById('meta-sum-desc');
  if (dsEl) {
    const d1 = (document.getElementById('det-desc')?.value || '').trim();
    const d2 = (document.getElementById('det-discord-desc')?.value || '').trim();
    dsEl.textContent = d1 || d2 || '';
  }
}

function syncMetaFieldVisuals() {
  const descEl = document.getElementById('det-desc');
  const dcEl = document.getElementById('det-discord-desc');
  const hasDiscordDesc = Boolean(dcEl && dcEl.value.trim().length > 0);
  const pairs = [
    ['det-desc', 'det-desc-wrap', 'det-desc-cnt', !hasDiscordDesc],
    ['det-discord-desc', 'det-discord-desc-wrap', 'det-discord-desc-cnt', hasDiscordDesc],
  ];
  for (const [id, wrapId, cntId, isDiscordActive] of pairs) {
    const el = document.getElementById(id);
    const wrap = document.getElementById(wrapId);
    const cnt = document.getElementById(cntId);
    if (!el || !wrap) continue;
    const val = el.value.trim();
    wrap.classList.toggle('has-value', val.length > 0);
    if (window.azuAutoResizeTextarea) window.azuAutoResizeTextarea(el, { minPx: 20, maxPx: 76, pad: 0 });
    else { el.style.height = 'auto'; el.style.height = Math.min(el.scrollHeight || 20, 76) + 'px'; }
    if (cnt) {
      const len = val.length;
      if (isDiscordActive) {
        cnt.textContent = len > 0 ? `${len}/240` : '';
        cnt.classList.toggle('show', len > 0);
        cnt.classList.toggle('warn', len >= 180 && len <= 240);
        cnt.classList.toggle('over', len > 240);
        cnt.title = id === 'det-desc'
          ? (len > 240
              ? azuT('vls.used_by_discord_release_exceeds_reco', '目前由 Discord／Release 沿用，已超過建議長度（標題上限約 255 字元）')
              : azuT('vls.used_by_discord_release_recommended', '目前由 Discord／Release 沿用（建議 ≤ 240 字，標題上限約 255 字元）'))
          : (len > 240
              ? azuT('vls.exceeds_recommended_length_github_re', '已超過建議長度（GitHub Release 標題上限約 255 字元）')
              : azuT('vls.discord_release_summary_length_recom', 'Discord／Release 專用摘要字數（建議 ≤ 240 字）'));
      } else if (id === 'det-desc') {
        cnt.textContent = len > 0 ? azuT('vls.chars', { p1: len }, '{p1} 字') : '';
        cnt.classList.toggle('show', len > 0);
        cnt.classList.remove('warn', 'over');
        cnt.title = azuT('vls.main_site_summary_length_discord_rel', '主站摘要字數（Discord／Release 已改用下方專用摘要）');
      } else {
        cnt.textContent = (descEl && descEl.value.trim().length > 0) ? azuT('vls.inherit_main_summary', '沿用主摘要') : '';
        cnt.classList.toggle('show', Boolean(descEl && descEl.value.trim().length > 0));
        cnt.classList.remove('warn', 'over');
        cnt.title = azuT('vls.falls_back_to_description_above_for', '留空時由上方 description 沿用至 Discord／Release');
      }
    }
  }
}

let _lastRenderedMd = null;
let _previewMdDirty = false;
let _livePreviewTimer = null;
function scheduleLivePreview(scrollSync = false, delayMs = 80) {
  clearTimeout(_livePreviewTimer);
  _livePreviewTimer = setTimeout(() => {
    _livePreviewTimer = null;
    updateLivePreview(scrollSync);
  }, delayMs);
}

function updateLivePreview(scrollSync = false) {
  clearTimeout(_livePreviewTimer);
  _livePreviewTimer = null;
  syncMetaFieldVisuals();
  const md = document.getElementById('log-editor').value;
  const pvEl = document.getElementById('md-preview');
  const pvCollapsed = Boolean(document.querySelector('.split.pv-collapsed'));
  if (pvCollapsed) {
    if (md !== _lastRenderedMd) _previewMdDirty = true;
  } else if (md !== _lastRenderedMd || _previewMdDirty) {
    pvEl.innerHTML = renderMd(md);
    enhancePreviewScopeTabs(pvEl);
    _refreshPreviewLineCache(pvEl);
    const sortBtnEl = document.getElementById('sort-h2-btn');
    if (sortBtnEl) {
      const isPvScoped = Boolean(pvEl.querySelector('.azu-preview-tabs'));
      const lblText = isPvScoped ? azuT('vls.sort_h3', '整理 H3') : azuT('vls.sort_h2', '整理 H2');
      const tipText = isPvScoped ? azuT('vls.sort_h3_tip', '將各分組的 ### H3 小節依標準順序自動重排') : azuT('vls.auto_sort_all_h2_sections_by_preset', '將所有 ## H2 小節依預設順序自動重排');
      const sp = sortBtnEl.querySelector('span');
      if (sp) sp.textContent = window.azuTranslateText ? window.azuTranslateText(lblText) : lblText;
      sortBtnEl.title = window.azuTranslateText ? window.azuTranslateText(tipText) : tipText;
    }
    renderPreviewToc();
    _lastRenderedMd = md;
    _previewMdDirty = false;
  }
  let tag = (document.getElementById('det-status').value || '').trim().toUpperCase() || 'RELEASE';
  let summary = (document.getElementById('det-discord-desc') && document.getElementById('det-discord-desc').value.trim()) || document.getElementById('det-desc').value.trim();
  let fenceMark = '';
  for (const raw of md.replace(/\r\n/g, '\n').split('\n')) {
    const fm = _matchFenceLine(raw);
    if (fm && !fenceMark) { fenceMark = fm.marker; continue; }
    if (fenceMark && _isFenceClose(fm, fenceMark)) { fenceMark = ''; continue; }
    const s = raw.trim();
    if (fenceMark || !s) continue;
    const m = s.match(/^#{1,3}\s+\[([A-Za-z0-9_/-]+)\]\s*(.+)$/);
    if (m) { tag = m[1].toUpperCase(); summary = m[2].trim(); break; }
  }
  const dispVer = (document.getElementById('det-version') && document.getElementById('det-version').value.trim()) || state.activeVer || '';
  const _detExtraPre = Array.isArray(state.extraPairs) && state.extraPairs.some(([k, v]) => String(k).trim() === 'prerelease' && String(v).trim().toLowerCase() === 'true');
  const isPre = _detExtraPre || _vlsIsPrereleaseVersion(dispVer);
  let color = (state.palette && state.palette[tag]) || (_embedCfg && _embedCfg.default_color) || '#44D4BE';
  if (isPre && _embedCfg && _embedCfg.layout && _embedCfg.layout.prerelease_color) {
    color = _embedCfg.layout.prerelease_color;
  }
  const dpDot = document.getElementById('dp-dot');
  if (dpDot) dpDot.style.background = color;
  const dpTag = document.getElementById('dp-tag');
  if (dpTag) {
    dpTag.textContent = tag;
    dpTag.style.color = color;
    dpTag.style.borderColor = color + '66';
    dpTag.style.background = color + '1f';
  }
  const proj = (state.data && state.data.config && state.data.config.project_name) || 'Project';
  const suf = (_embedCfg && _embedCfg.layout)
    ? (isPre ? (_embedCfg.layout.prerelease_title_suffix || 'PRE-RELEASE') : (_embedCfg.layout.title_suffix || 'RELEASE'))
    : (isPre ? 'PRE-RELEASE' : 'RELEASE');
  const titleText = `${dispVer || proj}${suf ? ' ' + suf : ''}`.trim();
  const baseText = summary || azuT('vls.release', { p1: dispVer || state.activeVer || azuT('common.shared.new_version', '新版本') }, '{p1} 更新發佈');
  const formattedSummary = /^\[[A-Za-z0-9_/-]+\]/.test(baseText) ? baseText : `[${tag}] ${baseText}`;
  document.getElementById('dp-title').textContent = titleText;
  document.getElementById('dp-summary').textContent = formattedSummary;

  const syncVerBtn = document.getElementById('det-sync-ver-btn');
  if (syncVerBtn) {
    const diff = Boolean(state.activeVer && dispVer && dispVer !== state.activeVer);
    syncVerBtn.style.display = diff ? 'inline-block' : 'none';
    if (diff) syncVerBtn.textContent = azuT('vls.change_to', { p1: state.activeVer }, '改為 {p1}');
  }
  const extraMap = (typeof collectExtraDetailMap === 'function') ? collectExtraDetailMap() : {};
  const isHiddenDraft = Boolean((document.getElementById('det-hidden') && document.getElementById('det-hidden').checked) || extraMap.no_track === true);
  const hidLbl = document.getElementById('det-hidden-label');
  if (hidLbl) hidLbl.classList.toggle('is-hidden', isHiddenDraft);
  const hidNotice = document.getElementById('dc-hidden-notice');
  if (hidNotice) hidNotice.style.display = isHiddenDraft ? 'block' : 'none';
  const hidPill = document.getElementById('dp-hidden-pill');
  if (hidPill) hidPill.style.display = isHiddenDraft ? 'inline-block' : 'none';
  if (typeof syncMetaStripSummary === 'function') syncMetaStripSummary(tag, color, dispVer, isHiddenDraft, extraMap);
  const _setDcLimPill = (pillId, valId, count, limit) => {
    const pill = document.getElementById(pillId);
    const val = document.getElementById(valId);
    if (!pill || !val) return;
    val.textContent = `${count} / ${limit}`;
    pill.classList.remove('ok', 'warn', 'err');
    if (count > limit) pill.classList.add('err');
    else if (count >= Math.floor(limit * 0.85)) pill.classList.add('warn');
    else pill.classList.add('ok');
  };
  const _syncDcMeters = (meta) => {
    const descLim = (meta && meta.description_limit) || 4000;
    const totalLim = (meta && meta.total_limit) || 6000;
    const fieldsLim = (meta && meta.max_fields) || 25;
    const summaryLen = (formattedSummary || '').length;
    const descCnt = (meta && typeof meta.description_units === 'number') ? meta.description_units : summaryLen;
    const totalCnt = (meta && typeof meta.total_units === 'number') ? meta.total_units : summaryLen;
    const fieldCnt = (meta && typeof meta.field_count === 'number') ? meta.field_count : 0;
    _setDcLimPill('dcLimTotalPill', 'dcLimTotal', totalCnt, totalLim);
    _setDcLimPill('dcLimDescPill', 'dcLimDesc', descCnt, descLim);
    _setDcLimPill('dcLimFieldsPill', 'dcLimFields', fieldCnt, fieldsLim);
    const edVal = document.getElementById('ed-char-meter-val');
    if (edVal) {
      const lineCnt = md ? md.split('\n').length : 0;
      const _rawMeter = azuT('vls.chars_lines', { p1: md.length.toLocaleString(), p2: lineCnt }, '{p1} 字 · {p2} 行');
      const _curLang = typeof window.azuGetLang === 'function' ? window.azuGetLang() : '';
      edVal.textContent = _curLang === 'ja'
        ? azuT('vls.chars_lines_2', { p1: md.length.toLocaleString(), p2: lineCnt }, '{p1} 文字 · {p2} 行')
        : (window.azuTranslateText ? window.azuTranslateText(_rawMeter) : _rawMeter);
      edVal.classList.remove('ok', 'warn', 'err');
    }
  };
  _syncDcMeters(null);
  const dcEl = document.getElementById('discord-preview');
  if (dcEl) dcEl.style.opacity = isHiddenDraft ? '0.68' : '1';
  const renderLocalFallback = () => {
    if (!dcEl) return;
    const bodyMd = `## [${dispVer || proj}](https://github.com/${(_repoCtx && _repoCtx.repo) || proj}) ${suf}\n-# ${(_repoCtx && _repoCtx.repo) || proj}\n### ${formattedSummary}`;
    if (window.azuRenderDiscordEmbed) {
      window.azuRenderDiscordEmbed(dcEl, {
        embeds: [{
          color: parseInt(color.replace('#', ''), 16) || 0x44D4BE,
          description: bodyMd,
          footer: { text: (isPre ? 'Pre-release · ' : '') + 'Version ' + (dispVer || proj) },
          author: (_repoCtx && _repoCtx.author) ? { name: _repoCtx.author } : undefined,
        }],
      });
    }
  };
  if (pvCollapsed) {
    _previewMdDirty = true;
    clearTimeout(_dcPreviewTimer);
    return;
  }
  renderLocalFallback();
  clearTimeout(_dcPreviewTimer);
  _dcPreviewTimer = setTimeout(async () => {
    if (!_embedRawCfg || !dcEl || !window.azuRenderDiscordEmbed) return;
    if (_repoCtx && _repoCtx.has_discord_workflow === false) return;
    try {
      const hasHeading = /^#{1,3}\s+\[/.test(md.trim());
      const bodyForPreview = hasHeading ? md : (`# ${formattedSummary}\n\n` + md);
      const _tokHdr = (typeof TOKEN === 'string' && TOKEN && TOKEN !== ('__STUDIO_' + 'TOKEN__')) ? { 'X-Studio-Token': TOKEN } : {};
      const data = await window.azuFetch('/api/preview', {
        method: 'POST',
        headers: _tokHdr,
        body: {
          config: _embedRawCfg,
          sample: {
            repo: (_repoCtx && _repoCtx.repo) || proj,
            tag: dispVer || state.activeVer || 'v0.0.1',
            title: formattedSummary,
            body: bodyForPreview,
            prerelease: isPre,
            author: (_repoCtx && _repoCtx.author) || '',
            site_url: (_repoCtx && _repoCtx.site_url) || '',
            pypi_package: (_repoCtx && _repoCtx.pypi_package) || '',
            docs_url: (_repoCtx && _repoCtx.docs_url) || '',
            changelog_url: (_repoCtx && _repoCtx.changelog_url) || '',
            banner_url: (_repoCtx && _repoCtx.banner_url) || '',
            thumbnail_url: (_repoCtx && _repoCtx.thumbnail_url) || '',
            mention_role_id: (_repoCtx && _repoCtx.mention_role_id) || '',
            author_mode: (_repoCtx && _repoCtx.author_mode) || '',
            author_name: (_repoCtx && _repoCtx.author_name) || '',
            author_url: (_repoCtx && _repoCtx.author_url) || '',
            author_icon_url: (_repoCtx && _repoCtx.author_icon_url) || '',
          },
        },
        label: false,
        silent: true,
      });
      if (data && data.meta) {
        _syncDcMeters(data.meta);
      }
      if (data && data.payload) {
        window.azuRenderDiscordEmbed(dcEl, data.payload);
      }
    } catch {}
  }, 140);
  if (scrollSync) syncPreviewScrollToCursor();
}

function _currentDetailObj() {
  const isHidden = Boolean(document.getElementById('det-hidden') && document.getElementById('det-hidden').checked);
  const out = {
    version: (document.getElementById('det-version') && document.getElementById('det-version').value.trim()) || state.activeVer || '',
    status: (document.getElementById('det-status') && document.getElementById('det-status').value) || '',
    date: (document.getElementById('det-date') && document.getElementById('det-date').value) || '',
    description: (document.getElementById('det-desc') && document.getElementById('det-desc').value.trim()) || '',
    discord_description: (document.getElementById('det-discord-desc') && document.getElementById('det-discord-desc').value.trim()) || '',
    __replace_extra__: true,
    ...collectExtraDetailMap(),
  };
  if (isHidden) out.hidden = true;
  return out;
}
let _cachedDetailJson = '';
let _detailJsonDirty = true;
function invalidateDetailJsonCache() { _detailJsonDirty = true; }
function _currentDetailJson() {
  if (_detailJsonDirty) {
    _cachedDetailJson = JSON.stringify(_currentDetailObj(), null, 2) + '\n';
    _detailJsonDirty = false;
  }
  return _cachedDetailJson;
}
function _currentLogSnapshot() {
  const md = (document.getElementById('log-editor') && document.getElementById('log-editor').value) || '';
  return md + '\n__AZU_DETAIL__\n' + _currentDetailJson();
}
let logSaveTracker = null;
function _ensureLogTracker() {
  if (typeof window.azuBindBeforeUnload === 'function' && !window._vlsUnloadBound) { window._vlsUnloadBound = true; window.azuBindBeforeUnload(() => Boolean(state.dirty || (logSaveTracker && logSaveTracker.isDirty()))); }
    if (!logSaveTracker && window.AzuSaveGuard) {
    logSaveTracker = window.AzuSaveGuard.createTracker({
      getSnapshot: _currentLogSnapshot,
      onDirtyChange: setDirty,
    });
  }
  return logSaveTracker;
}
function markLogClean() {
  invalidateDetailJsonCache();
  state.origMd = (document.getElementById('log-editor') && document.getElementById('log-editor').value) || '';
  state.origDetailJson = _currentDetailJson();
  const tr = _ensureLogTracker();
  if (tr) tr.markClean(state.origMd + '\n__AZU_DETAIL__\n' + state.origDetailJson);
  else setDirty(false);
}
function syncLogDirty(detailChanged = false) {
  if (detailChanged) invalidateDetailJsonCache();
  _ensureLogTracker();
  const md = (document.getElementById('log-editor') && document.getElementById('log-editor').value) || '';
  const dirty = md !== state.origMd || _currentDetailJson() !== state.origDetailJson;
  setDirty(dirty);
  return dirty;
}
function setDirty(flag) {
  state.dirty = flag;
  document.getElementById('dirty-pill').style.display = flag ? 'inline-block' : 'none';
}

async function openLog(ver) {
  if (state.dirty && !(await window.azuConfirm(azuT('vls.current_log_has_unsaved_changes_swit', '目前日誌尚未儲存，確定要切換嗎？')))) return;
  setLoading(true, azuT('vls.loading_log', { p1: ver }, '正在載入 {p1} 日誌'));
  try {
    const d = await api('/log?version=' + encodeURIComponent(ver));
    if (state.activeVer !== d.version) {
      _pvActiveScopeTab = 'all';
      _lbCollapsedMap = {};
    }
    state.activeVer = d.version;
    state.origMd = d.markdown;
    document.getElementById('active-log-label').textContent = azuT('vls.version_log', { p1: d.version }, '版本日誌：{p1}');
    document.getElementById('active-log-path').textContent = d.rel_path;
    const _ed = document.getElementById('log-editor'); _ed.value = d.markdown; if (_ed._azuMdHl) _ed._azuMdHl.sync();
    resetEditorHistory(d.markdown);
    const det = d.detail || {};
    if (det.status) document.getElementById('det-status').value = String(det.status).toUpperCase();
    { const _stSel = document.getElementById('det-status'); if (_stSel && _stSel._azuColorSelect) _stSel._azuColorSelect.sync(); }
    document.getElementById('det-date').value = det.date || new Date().toISOString().slice(0, 10);
    _vlsSetDetVersionParts(det.version || state.activeVer || '');
    if (document.getElementById('det-hidden')) document.getElementById('det-hidden').checked = Boolean(det.hidden);
    document.getElementById('det-desc').value = det.description || '';
  if (document.getElementById('det-discord-desc')) document.getElementById('det-discord-desc').value = det.discord_description || '';
    renderExtraDetailRows(det);
    markLogClean();
    if (state.edMode === 'blocks') renderLogBlocks();
    updateLivePreview(false);
    renderLists();
    syncEmbedTabTarget(false);
  } catch (e) { toast(e.message, true); }
  finally { setLoading(false); }
}

function renderLists() {
  const d = state.data;
  if (!d) return;
  document.getElementById('git-tag-pill').textContent = `Tag ${d.latest_tag || '-'}`;
  document.getElementById('cnt-logs').textContent = String((d.logs || []).length);
  document.getElementById('cnt-items').textContent = String((d.items || []).length);

  const tagSet = new Set(d.all_tags || (d.latest_tag ? [d.latest_tag] : []));
  const lBox = document.getElementById('logs-list');
  const allLogs = d.logs || [];
  if (!allLogs.length) {
    lBox.innerHTML = '<p style="color:var(--muted);font-size:12px;">' + azuT('vls.no_release_logs_yet_enter_a_version', '尚無日誌，請於上方輸入版號建立。') + '</p>';
  } else {
    const renderCard = (l) => {
      let badgeCls = 'dev', badgeTxt = azuT('vls.pending', '待發佈');
      if (tagSet.has(l.version)) { badgeCls = 'ok'; badgeTxt = azuT('vls.released', '已發布'); }
      else if (d.latest_tag && cmpSemver(l.version, d.latest_tag) < 0) { badgeCls = 'muted'; badgeTxt = azuT('vls.no_tag', '未打 Tag'); }
      return `
      <div class="card clickable ${state.activeVer === l.version ? 'selected' : ''}" data-open-log="${esc(l.version)}">
        <div class="row">
          <strong>${esc(l.version)}</strong>
          <span class="pill ${badgeCls}">${badgeTxt}</span>
        </div>
        <div style="font-size:11px;color:var(--muted);margin-top:3px;font-family:ui-monospace,monospace;">${esc(l.rel_path)}</div>
      </div>`;
    };
    const groupBySeries = (list) => {
      const map = new Map();
      for (const l of list) {
        const s = l.series || l.version;
        if (!map.has(s)) map.set(s, []);
        map.get(s).push(l);
      }
      return Array.from(map.entries());
    };
    const activeLogs = allLogs.filter(l => !l.archived);
    const archivedLogs = allLogs.filter(l => l.archived);
    const activeGroups = groupBySeries(activeLogs);
    const archivedGroups = groupBySeries(archivedLogs);
    const archName = (d.config && d.config.archive_dir) || d.archive_dir || '_archive';
    const archInput = document.getElementById('archive-dir-input');
    if (archInput && document.activeElement !== archInput) {
      archInput.value = archName;
    }
    const curProjSlug = String(d.project_root || (d.config && d.config.project_name) || '');
    if (curProjSlug !== _vlsLastProjectSlug) {
      _vlsLastProjectSlug = curProjSlug;
      _vlsUserTouchedNewPfx = false;
      _vlsUserTouchedNewSuf = false;
    }
    const defPS = _vlsDefaultPrefixSuffix();
    const newPfxEl = document.getElementById('new-log-prefix');
    const newSufEl = document.getElementById('new-log-suffix');
    if (newPfxEl && !_vlsUserTouchedNewPfx && document.activeElement !== newPfxEl) newPfxEl.value = defPS.prefix;
    if (newSufEl && !_vlsUserTouchedNewSuf && document.activeElement !== newSufEl) newSufEl.value = defPS.suffix;

    const pfxPreset = document.getElementById('ver-prefix-preset');
    const schemeSel = document.getElementById('ver-scheme-select');
    if (pfxPreset && document.activeElement !== pfxPreset) {
      const cfgPfx = (d.config && typeof d.config.version_prefix === 'string') ? d.config.version_prefix : 'V';
      pfxPreset.value = cfgPfx;
    }
    if (schemeSel && document.activeElement !== schemeSel) {
      schemeSel.value = (d.config && d.config.version_scheme) || 'auto';
    }
    if (typeof _syncProjCfgDirty === 'function') _syncProjCfgDirty();
    _vlsSyncNewLogPreview();
    const activeIsArchived = archivedLogs.some(l => l.version === state.activeVer);

    const _savedSeriesOpen = (() => { try { return JSON.parse(sessionStorage.getItem('azu_vls_series_open') || '{}'); } catch { return {}; } })();
    const renderGroup = ([series, items], isArch, idx) => {
      const hasActive = items.some(l => l.version === state.activeVer);
      const skey = (isArch ? 'arch:' : 'act:') + series;
      const isOpen = Object.prototype.hasOwnProperty.call(_savedSeriesOpen, skey)
        ? Boolean(_savedSeriesOpen[skey])
        : ((!isArch && (idx === 0 || hasActive)) || (isArch && hasActive));
      const openAttr = isOpen ? ' open' : '';
      const canMove = items.length > 0;
      const actBtn = canMove
        ? `<button type="button" class="series-act" data-archive-series="${esc(series)}" data-to-archived="${isArch ? '0' : '1'}">${isArch ? azuT('vls.unarchive', '移出封存') : azuT('vls.archive', '移入封存')}</button>`
        : '';
      return `
      <details class="series-group" data-series-key="${esc(skey)}"${openAttr}>
        <summary>
          <span style="display:inline-flex;align-items:center;gap:7px;">
            <span class="series-chev" aria-hidden="true"></span>
            <strong style="font-size:12.5px;">${esc(series)}</strong>
            <span class="pill muted">${items.length}</span>
          </span>
          ${actBtn}
        </summary>
        <div class="series-body">${items.map(renderCard).join('')}</div>
      </details>`;
    };

    const nv = d.next_versions || {};
    document.querySelectorAll('#next-ver-btns [data-bump]').forEach(btn => {
      const k = btn.dataset.bump;
      if (nv[k]) {
        const sp = _vlsSplitVersion(nv[k]);
        btn.textContent = '+' + k[0].toUpperCase() + k.slice(1) + ' (' + (sp.core || nv[k]) + ')';
        btn.dataset.ver = nv[k];
      }
    });
    let bannerHtml = '';
    if (d.archive_suggestion && d.archive_suggestion.suggested_series) {
      const sg = d.archive_suggestion;
      bannerHtml = `<div class="help-box" style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:8px;">
        <span>${esc(azuT('vls.active_series_suggest', { p1: sg.active_count }, '目前有 {p1} 個活躍次版本，建議封存'))} <b>${esc(sg.suggested_series)}</b></span>
        <button type="button" class="series-act" data-archive-series="${esc(sg.suggested_series)}" data-to-archived="1">${azuT('vls.archive_now', '立即封存')}</button>
      </div>`;
    }
    let html = bannerHtml + activeGroups.map((g, idx) => renderGroup(g, false, idx)).join('');
    if (archivedGroups.length) {
      html += `
      <details class="archive-section"${activeIsArchived ? ' open' : ''}>
        <summary>
          <span style="display:inline-flex;align-items:center;gap:6px;"><span class="series-chev" aria-hidden="true"></span><span>${esc(azuT('vls.archive_area_hdr', { p1: archName }, '封存區 ({p1})'))}</span></span>
          <span class="pill muted">${archivedLogs.length}</span>
        </summary>
        ${archivedGroups.map((g, idx) => renderGroup(g, true, idx)).join('')}
      </details>`;
    }
    lBox.innerHTML = html;
  }

  const iBox = document.getElementById('items-list');
  iBox.innerHTML = (d.items || []).map(it => {
    const vi = it.version_info || {};
    const cls = vi.status === 'released' ? 'ok' : 'dev';
    return `<div class="card">
      <div class="row">
        <strong>${esc(it.name)}</strong>
        <span class="pill ${cls}" title="${esc(azuT('vls.status_tip', { p1: vi.status }, '狀態：{p1}'))}">${esc(vi.version || '-')}</span>
      </div>
      <div style="font-size:11px;color:var(--muted);margin:4px 0;font-family:ui-monospace,monospace;">${esc((it.paths || []).join(', '))}</div>
      <div class="row" style="justify-content:flex-end;">
        <button class="btn" data-edit-item="${esc(it.id)}" type="button" style="padding:2px 7px;font-size:11px;">${azuT('vls.edit', '編輯')}</button>
        <button class="btn danger" data-del-item="${esc(it.id)}" type="button" style="padding:2px 7px;font-size:11px;">${azuT('common.shared.remove', '移除')}</button>
      </div>
    </div>`;
  }).join('') || '<p style="color:var(--muted);font-size:12px;">' + azuT('vls.no_tracked_items_yet_click_auto_disc', '尚無追蹤項目，可點上方「自動掃描推薦項目」一鍵匯入。') + '</p>';
}

async function loadManagedProjects() {
  const sel = document.getElementById('project-select');
  const browseBtn = document.getElementById('browse-proj-btn');
  const lockedPill = document.getElementById('locked-project-pill');
  const qRoot = new URLSearchParams(location.search).get('root') || '';
  if (qRoot) state.root = qRoot;
  else if (!state.root && IS_HOSTED && typeof window.azuGetActiveRepo === 'function') {
    const hubActive = window.azuGetActiveRepo();
    if (hubActive) state.root = hubActive;
  }
  if (IS_HOSTED) {
    try {
      const mp = await api('/managed-projects');
      if (mp && Array.isArray(mp.projects) && mp.projects.length === 1 && mp.projects[0].locked) {
        state.root = '';
        if (sel) {
          if (sel._azuPickerApi) sel._azuPickerApi.setVisible(false);
          else sel.style.display = 'none';
        }
        if (browseBtn) browseBtn.style.display = 'none';
        if (_bkLink) _bkLink.style.display = 'none';
        if (lockedPill) {
          lockedPill.textContent = mp.projects[0].name || azuT('common.shared.current_project', '目前專案');
          lockedPill.style.display = '';
        }
        return;
      }
    } catch {}
  }
  if (sel) {
    if (sel._azuPickerApi) sel._azuPickerApi.setVisible(true);
    else sel.style.display = '';
  }
  if (browseBtn) browseBtn.style.display = '';
  if (_bkLink && IS_HOSTED) _bkLink.style.display = '';
  if (lockedPill) lockedPill.style.display = 'none';
  let repos = [];
  if (IS_HOSTED) {
    try {
      const reg = await window.azuFetch('/api/registry', { label: false, silent: true });
      repos = (reg && reg.repos) || [];
    } catch {}
  }
  const normPath = window.azuNormPath;
  const opts = [];
  if (IS_HOSTED) {
    // Always put the host azu-workflows repo first as the default Hub selection
    opts.push({ label: 'azu-workflows', path: '' });
  }
  if (state.root && !repos.some(r => normPath(r.target_dir) === normPath(state.root))) {
    opts.push({ label: state.root.split(/[\\/]/).pop() || state.root, path: state.root });
  }
  for (const r of repos) {
    const lbl = r.repo_name || r.target_dir;
    if (IS_HOSTED && String(lbl).toLowerCase() === 'azu-workflows') continue;
    opts.push({ label: lbl, path: r.target_dir });
  }
  if (!opts.length) opts.push({ label: azuT('common.shared.current_project', '目前專案'), path: '' });
  const targetNorm = normPath(state.root);
  const fmtTail = typeof window.azuFormatPathTail === 'function' ? window.azuFormatPathTail : (p) => p;
  sel.innerHTML = opts.map(o => {
    const isSel = state.root ? (normPath(o.path) === targetNorm) : (o.path === '');
    const sub = o.path ? fmtTail(o.path, 2) : '';
    return `<option value="${esc(o.path)}" data-icon="folder" data-sub="${esc(sub)}" title="${esc(o.path || o.label)}" ${isSel ? 'selected' : ''}>${esc(o.label)}</option>`;
  }).join('');
  if (sel._azuPickerApi) sel._azuPickerApi.sync();
}

async function refreshState(reloadActive = false) {
  setLoading(true, azuT('vls.loading_versions_logs', '正在讀取專案版本與日誌'));
  try {
    const prevSig = JSON.stringify(((state.data && state.data.logs) || []).map(l => [l.version, Boolean(l.archived)]));
    state.data = await api('/state');
    const nextSig = JSON.stringify(((state.data && state.data.logs) || []).map(l => [l.version, Boolean(l.archived)]));
    if (prevSig !== nextSig) bumpEmbedSyncSeq();
    state.palette = state.data.palette || {};
    renderTagPaletteControls();
    renderBuildActions();
    if (state.data.latest_log_version) {
      document.getElementById('snap-tag-input').value = state.data.latest_log_version;
    }
    renderLists();
    if (state.data.logs && state.data.logs.length) {
      const stillExists = state.data.logs.some(l => l.version === state.activeVer);
      if (!stillExists) await openLog(state.data.logs[0].version);
      else if (reloadActive && state.activeVer) await openLog(state.activeVer);
    } else {
      state.activeVer = '';
      document.getElementById('active-log-label').textContent = azuT('vls.no_logs_yet', '尚未建立日誌');
      document.getElementById('active-log-path').textContent = '';
      document.getElementById('log-editor').value = '';
      resetEditorHistory('');
      updateLivePreview(false);
    }
  } catch (e) { toast(e.message, true); }
  finally { setLoading(false); }
}

async function refreshPathPicker(q = '') {
  try {
    const res = await api('/paths?q=' + encodeURIComponent(q));
    const sel = document.getElementById('path-picker');
    sel.innerHTML = (res.paths || []).map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join('');
  } catch {}
}

document.getElementById('discover-btn').onclick = async () => {
  setLoading(true, azuT('vls.scanning_trackable_items', '正在掃描專案內可追蹤項目'));
  try {
    const res = await api('/discover');
    state.discoverList = res.candidates || [];
    const box = document.getElementById('discover-box');
    const list = document.getElementById('discover-list');
    list.innerHTML = state.discoverList.map((c, idx) => `
      <label class="discover-row">
        <input type="checkbox" data-disc-idx="${idx}" ${c.already_tracked ? '' : 'checked'} />
        <span style="flex:1;"><strong>${esc(c.name)}</strong> <code style="font-size:11px;color:var(--muted);">${esc(c.paths.join(', '))}</code></span>
        ${c.already_tracked ? `<span class="pill muted">${esc(azuT('common.shared.tracked', '已追蹤'))}</span>` : ''}
      </label>`).join('') || '<div style="font-size:12px;color:var(--muted);">' + azuT('vls.no_candidate_items_detected_add_one', '未偵測到候選項目，請於下方手動新增。') + '</div>';
    box.classList.add('show');
  } catch (e) { toast(e.message, true); }
  finally { setLoading(false); }
};
document.getElementById('discover-close-btn').onclick = () => document.getElementById('discover-box').classList.remove('show');
document.getElementById('discover-import-btn').onclick = async () => {
  const checked = Array.from(document.querySelectorAll('#discover-list input[type="checkbox"]:checked'))
    .map(cb => state.discoverList[Number(cb.dataset.discIdx)])
    .filter(Boolean);
  if (!checked.length) return toast(azuT('vls.select_at_least_one_item', '請至少勾選一項'), true);
  setLoading(true, azuT('vls.importing_tracked_items', '正在匯入追蹤項目'));
  try {
    await api('/items/batch-upsert', 'POST', { items: checked });
    document.getElementById('discover-box').classList.remove('show');
    toast(azuT('vls.added_tracked_version_item_s', { p1: checked.length }, '已加入 {p1} 個版本追蹤項目'));
    await refreshState();
  } catch (e) { toast(e.message, true); }
  finally { setLoading(false); }
};

async function _vlsSwitchProject(targetDir, opts = {}) {
  const dir = String(targetDir || '').trim();
  const sel = document.getElementById('project-select');
  if (!dir) return false;
  const norm = window.azuNormPath;
  if (norm(state.root) === norm(dir)) {
    if (sel && typeof window.azuSyncSelectByPath === 'function') window.azuSyncSelectByPath(sel, dir);
    return true;
  }
  if (state.dirty && !(await window.azuConfirm(azuT('vls.current_log_has_unsaved_changes_swit_2', '目前日誌尚未儲存，確定要切換專案？')))) {
    if (sel) sel.value = state.root;
    return false;
  }
  state.root = dir;
  state.activeVer = '';
  setDirty(false);
  bumpEmbedSyncSeq();
  if (opts.reloadManaged) await loadManagedProjects();
  if (sel) {
    const hit = typeof window.azuSyncSelectByPath === 'function' ? window.azuSyncSelectByPath(sel, dir) : null;
    if (!hit) {
      const opt = document.createElement('option');
      opt.value = dir;
      opt.textContent = dir.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || dir;
      sel.appendChild(opt);
      sel.value = opt.value;
    }
  }
  if (opts.notifyHub !== false && typeof window.azuNotifyActiveRepo === 'function') {
    window.azuNotifyActiveRepo(state.root);
  }
  await refreshState();
  if (typeof window._vlsScheduleBgGitFetch === 'function') window._vlsScheduleBgGitFetch({ force: false });
  await refreshPathPicker('');
  if (typeof window._reloadRealEmbedConfig === 'function') await window._reloadRealEmbedConfig();
  syncEmbedTabTarget(true);
  syncWorkflowTabTarget();
  return true;
}
window._vlsSwitchProject = _vlsSwitchProject;

document.getElementById('project-select').onchange = async (e) => {
  await _vlsSwitchProject(e.target.value, { notifyHub: true });
};

document.getElementById('browse-proj-btn').onclick = async () => {
  if (!IS_HOSTED) return toast(azuT('vls.launch_via_init_workflow_bat_or_azu', '請透過 init_workflow.bat 或 azu_version_log.bat 開啟以使用資料夾瀏覽'), true);
  try {
    const res = await window.azuFetch('/api/browse-folder', { method: 'POST', body: { initial_dir: state.root, lang: window.azuGetLang() }, label: false, silent: true });
    if (res && res.path) {
      await _vlsSwitchProject(res.path, { notifyHub: true, reloadManaged: true });
    }
  } catch { toast(azuT('vls.unable_to_open_folder_picker_dialog', '無法開啟資料夾選擇視窗'), true); }
};

document.getElementById('install-bat-btn').onclick = async () => {
  setLoading(true, azuT('vls.installing_bat_launcher_templates', '正在導入標準化 .bat 與範本'));
  try {
    await api('/install-bat', 'POST', {});
    toast(azuT('vls.installed_azu_log_manager_bat_logs_t', '已導入 azu_log_manager.bat 與 logs/_template/（.gitignore 已更新）'));
    await refreshState();
  } catch (err) { toast(err.message, true); }
  finally { setLoading(false); }
};

const _pfxPresetEl = document.getElementById('ver-prefix-preset');
const _schemeSelEl = document.getElementById('ver-scheme-select');
const _archDirEl = document.getElementById('archive-dir-input');
const _saveVerCfgBtn = document.getElementById('save-ver-cfg-btn');
const _cfgStatusEl = document.getElementById('vls-cfg-status');

function _syncProjCfgDirty() {
  const cfg = (state.data && state.data.config) || {};
  const savedPfx = typeof cfg.version_prefix === 'string' ? cfg.version_prefix : 'V';
  const savedScheme = cfg.version_scheme || 'auto';
  const savedArch = cfg.archive_dir || (state.data && state.data.archive_dir) || '_archive';
  const curPfx = (_pfxPresetEl ? _pfxPresetEl.value : savedPfx).trim();
  const curScheme = (_schemeSelEl ? _schemeSelEl.value : savedScheme).trim();
  const curArch = (_archDirEl ? _archDirEl.value : savedArch).trim();
  const dirty = curPfx !== savedPfx || curScheme !== savedScheme || curArch !== savedArch;
  if (_saveVerCfgBtn) {
    _saveVerCfgBtn.disabled = !dirty;
    _saveVerCfgBtn.classList.toggle('is-dirty', dirty);
  }
  if (_cfgStatusEl) {
    const raw = dirty ? azuT('common.status.unsaved_changes', '有未儲存變更') : azuT('common.shared.synced', '已同步');
    _cfgStatusEl.textContent = typeof window.azuTranslateText === 'function' ? window.azuTranslateText(raw) : raw;
    _cfgStatusEl.classList.toggle('dirty', dirty);
  }
}

if (_pfxPresetEl) _pfxPresetEl.addEventListener('input', _syncProjCfgDirty);
if (_schemeSelEl) _schemeSelEl.addEventListener('change', _syncProjCfgDirty);
if (_archDirEl) _archDirEl.addEventListener('input', _syncProjCfgDirty);

if (_saveVerCfgBtn) _saveVerCfgBtn.onclick = async () => {
  const pfx = (_pfxPresetEl ? _pfxPresetEl.value : 'V').trim();
  if (/[\/\\]|\.\./.test(pfx) || !/^[A-Za-z0-9._-]{0,32}$/.test(pfx)) {
    toast(azuT('vls.version_prefix_may_only_contain_lett', '版號前綴僅允許英數字與 . _ -（最長 32 字元）'), true);
    return;
  }
  const archVal = (_archDirEl ? _archDirEl.value : '').trim();
  if (/[\/\\]|\.\./.test(archVal) || archVal.startsWith('.') || archVal === '_template') {
    toast(azuT('vls.invalid_archive_folder_name', '封存資料夾名稱無效'), true);
    return;
  }
  const scheme = (_schemeSelEl ? _schemeSelEl.value : 'auto').trim();
  setLoading(true, azuT('vls.saving_project_settings', '正在儲存專案設定'));
  try {
    const curCfg = Object.assign({}, (state.data && state.data.config) || {}, {
      version_prefix: pfx,
      version_scheme: scheme,
      archive_dir: archVal,
    });
    await api('/config', 'POST', curCfg);
    await refreshState();
    toast(azuT('vls.saved_project_settings', '已儲存專案設定'));
  } catch (err) {
    toast(err.message || azuT('vls.save_failed', '設定失敗'), true);
  } finally {
    setLoading(false);
  }
};
_vlsBindCombo('new-log-prefix', _VLS_PREFIX_PRESETS);
_vlsBindCombo('new-log-suffix', _VLS_SUFFIX_PRESETS);
_vlsBindCombo('det-ver-prefix', _VLS_PREFIX_PRESETS);
_vlsBindCombo('det-ver-suffix', _VLS_SUFFIX_PRESETS);
_vlsBindCombo('ver-prefix-preset', _VLS_PREFIX_PRESETS);

const _projCfgBtn = document.getElementById('vls-proj-cfg-btn');
const _projCfgPanel = document.getElementById('vls-proj-cfg-panel');
if (_projCfgBtn && _projCfgPanel) {
  _projCfgBtn.onclick = () => {
    const willOpen = _projCfgPanel.hidden;
    _projCfgPanel.hidden = !willOpen;
    _projCfgBtn.setAttribute('aria-expanded', String(willOpen));
    _projCfgBtn.classList.toggle('is-open', willOpen);
  };
}
const _newLogPfxEl = document.getElementById('new-log-prefix');
const _newLogVerEl = document.getElementById('new-log-ver');
const _newLogSufEl = document.getElementById('new-log-suffix');
if (_newLogPfxEl) _newLogPfxEl.addEventListener('input', () => { _vlsUserTouchedNewPfx = true; _vlsSyncNewLogPreview(); });
if (_newLogVerEl) _newLogVerEl.addEventListener('input', _vlsSyncNewLogPreview);
if (_newLogSufEl) _newLogSufEl.addEventListener('input', () => { _vlsUserTouchedNewSuf = true; _vlsSyncNewLogPreview(); });

['det-ver-prefix', 'det-ver-core', 'det-ver-suffix'].forEach((id) => {
  const el = document.getElementById(id);
  if (el) el.addEventListener('input', _vlsSyncDetVersionEdit);
});



document.getElementById('logs-list').onclick = async (e) => {
  const archBtn = e.target.closest('[data-archive-series]');
  if (archBtn) {
    e.preventDefault();
    e.stopPropagation();
    const series = archBtn.getAttribute('data-archive-series');
    const toArch = archBtn.getAttribute('data-to-archived') === '1';
    const verb = toArch ? azuT('vls.move_to_archive_dir', '移入封存資料夾') : azuT('vls.active_logs', '移出封存資料夾');
    const question = toArch ? azuT('vls.archive_minor_series', { p1: series }, '確定要將次版本「{p1}」移入封存資料夾嗎？') : azuT('vls.unarchive_minor_series', { p1: series }, '確定要將次版本「{p1}」移出封存資料夾嗎？');
    if (!(await window.azuConfirm(window.azuTranslateText(question)))) return;
    setLoading(true, azuT('vls.k_', { p1: series, p2: verb }, '正在將 {p1} {p2}'));
    try {
      const archDirVal = (document.getElementById('archive-dir-input')?.value || '').trim();
      const payload = toArch && archDirVal ? { series, archived: true, archive_dir: archDirVal } : { series, archived: toArch };
      const res = await api('/logs/archive-series', 'POST', payload);
      state.data = res.state;
      bumpEmbedSyncSeq();
      renderLists();
      if (state.activeVer) await openLog(state.activeVer);
      syncEmbedTabTarget(true);
      toast(azuT('vls.k__2', { p1: series, p2: verb }, '已將 {p1} {p2}'));
    } catch (err) {
      toast(err.message || azuT('vls.move_failed', '移動失敗'), true);
    } finally {
      setLoading(false);
    }
    return;
  }
  const c = e.target.closest('[data-open-log]');
  if (c) openLog(c.dataset.openLog);
};

document.getElementById('items-list').onclick = async (e) => {
  const editBtn = e.target.closest('[data-edit-item]');
  if (editBtn) {
    const it = (state.data.items || []).find(x => x.id === editBtn.dataset.editItem);
    if (it) {
      document.getElementById('item-id').value = it.id;
      document.getElementById('item-name').value = it.name;
      document.getElementById('item-paths').value = (it.paths || []).join('\n');
      const exEl = document.getElementById('item-excludes');
      if (exEl) {
        exEl.value = (it.exclude_paths || []).join(', ');
        if (window._vlsExcludesWidget) window._vlsExcludesWidget.syncFromInput();
      }
    }
    return;
  }
  const delBtn = e.target.closest('[data-del-item]');
  if (delBtn && await window.azuConfirm(azuT('vls.remove_tracked_item', { p1: delBtn.dataset.delItem }, '確定移除追蹤項目 {p1}？'), { danger: true })) {
    try {
      await api('/items/delete', 'POST', { id: delBtn.dataset.delItem });
      toast(azuT('vls.removed_tracked_item', '已移除追蹤項目'));
      await refreshState();
    } catch (err) { toast(err.message, true); }
  }
};

document.getElementById('create-log-btn').onclick = async () => {
  const ver = _vlsGetNewLogFullVer();
  if (!ver) return toast(azuT('vls.enter_a_version_number_e_g_0_2_1', '請輸入版本號數字（如 0.2.1）'), true);
  setLoading(true, azuT('vls.creating', { p1: ver }, '正在建立 {p1}'));
  try {
    const logMode = (document.getElementById('new-log-mode') && document.getElementById('new-log-mode').value) || 'flat';
    let tpl = '';
    if (logMode === 'scoped') {
      const subCats = ['refactor', 'add', 'change / update', 'fix'];
      const subTpl = subCats.map((c) => `### ${c}\n1. `).join('\n\n');
      tpl = `## Frontend (Site & UX)\n\n${subTpl}\n\n## Tooling & Build Pipeline\n\n${subTpl}\n`;
    } else {
      tpl = getLogSectionPresets().map((s) => `## ${s.name}\n1. `).join('\n\n') + '\n';
    }
    await api('/logs/save', 'POST', {
      version: ver,
      markdown: tpl,
      detail: Object.assign(
        { version: ver, date: new Date().toISOString().slice(0, 10), status: 'FEATURE', description: '' },
        _vlsIsPrereleaseVersion(ver) ? { prerelease: true } : {}
      ),
    });
    document.getElementById('new-log-ver').value = '';
    _vlsUserTouchedNewPfx = false;
    _vlsUserTouchedNewSuf = false;
    _vlsSyncNewLogPreview();
    await refreshState();
    await openLog(ver);
    toast(azuT('vls.created_log', { p1: ver }, '已建立 {p1} 日誌'));
  } catch (err) { toast(err.message, true); }
  finally { setLoading(false); }
};

if (typeof window.azuEnhanceDateInput === 'function') {
  window.azuEnhanceDateInput('det-date');
}
['det-version', 'det-hidden', 'det-status', 'det-date', 'det-desc', 'det-discord-desc'].forEach((id) => {
  const el = document.getElementById(id);
  if (!el) return;
  if (id === 'det-desc' || id === 'det-discord-desc') {
    el.addEventListener('keydown', (e) => {
      if (_isPlainEnter(e)) { e.preventDefault(); }
    });
    el.addEventListener('input', () => {
      if (/[\r\n]/.test(el.value)) el.value = el.value.replace(/[\r\n]+/g, ' ');
      syncLogDirty(true);
      updateLivePreview(false);
    });
  } else {
    el.addEventListener('input', () => { syncLogDirty(true); updateLivePreview(false); });
  }
  el.addEventListener('change', () => { syncLogDirty(true); updateLivePreview(false); });
});

async function saveActiveLogWithDiff(opts) {
  if (!state.activeVer) return toast(azuT('vls.select_or_create_a_release_log_first', '請先選擇或建立版本日誌'), true);
  const onSaved = (opts && typeof opts.onSaved === 'function') ? opts.onSaved : null;
  let curMd = document.getElementById('log-editor').value;
  let curDetObj = _currentDetailObj();
  const detJson = _currentDetailJson();
  const mdRel = document.getElementById('active-log-path').textContent.trim() || `logs/${state.activeVer}/update.md`;
  const detRel = mdRel.endsWith('.md') ? mdRel.replace(/[^/\\]+\.md$/, 'detail.json') : `logs/${state.activeVer}/detail.json`;

  const doWrite = async () => {
    setLoading(true, azuT('vls.saving', { p1: state.activeVer }, '正在儲存 {p1}'));
    let savedOk = false;
    try {
      await api('/logs/save', 'POST', { version: state.activeVer, markdown: curMd, detail: curDetObj });
      markLogClean();
      bumpEmbedSyncSeq();
      toast(azuT('vls.saved', { p1: state.activeVer }, '已儲存 {p1}'));
      await refreshState();
      syncEmbedTabTarget(true);
      savedOk = true;
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
    if (savedOk && onSaved) setTimeout(() => { onSaved(); }, 0);
  };

  if (window.AzuSaveGuard) {
    const titlePreview = document.getElementById('dp-title').textContent;
    const tagPreview = document.getElementById('dp-tag').textContent;
    const sumPreview = document.getElementById('dp-summary').textContent;
    await window.AzuSaveGuard.confirmAndSave({
      title: azuT('vls.diff_preview_before_saving_log', { p1: state.activeVer }, '儲存版本日誌前差異比對：{p1}'),
      previewHtml: `<strong>${azuT('vls.discord_preview', 'Discord 推播預覽：')}</strong>[${esc(tagPreview)}] ${esc(titlePreview)} — ${esc(sumPreview)}`,
      files: [
        { rel_path: mdRel, old_text: state.origMd, new_text: curMd },
        { rel_path: detRel, old_text: state.origDetailJson, new_text: detJson },
      ],
      confirmLabel: azuT('vls.confirm_save', { p1: state.activeVer }, '確認儲存 {p1}'),
      emptyMessage: azuT('vls.matches_disk_content_identically_no', { p1: state.activeVer }, '{p1} 目前內容與磁碟完全一致，無須儲存'),
      onEmpty: (m) => { markLogClean(); toast(m); if (onSaved) setTimeout(() => { onSaved(); }, 0); },
      onFileChange: (relPath, nextText) => {
        if (relPath === mdRel) {
          curMd = nextText;
          const ed = document.getElementById('log-editor');
          if (ed) {
            ed.value = nextText;
            if (ed._azuMdHl) ed._azuMdHl.sync();
          }
          if (typeof renderLogBlocks === 'function' && typeof parseLogMdToDoc === 'function') {
            renderLogBlocks(parseLogMdToDoc(nextText));
          }
          syncLogDirty();
          updateLivePreview(false);
        } else if (relPath === detRel) {
          try {
            const parsed = JSON.parse(nextText);
            if (parsed && typeof parsed === 'object') {
              curDetObj = { ...parsed, __replace_extra__: true };
              const setVal = (id, v) => { const el = document.getElementById(id); if (el) el.value = v ?? ''; };
              _vlsSetDetVersionParts(parsed.version || '');
              setVal('det-status', parsed.status || '');
              { const _stSel = document.getElementById('det-status'); if (_stSel && _stSel._azuColorSelect) _stSel._azuColorSelect.sync(); }
              setVal('det-date', parsed.date || '');
              setVal('det-desc', parsed.description || '');
              setVal('det-discord-desc', parsed.discord_description || '');
              const hEl = document.getElementById('det-hidden');
              if (hEl) hEl.checked = Boolean(parsed.hidden);
              syncLogDirty(true);
              updateLivePreview(false);
            }
          } catch (_) {}
        }
      },
      onConfirm: doWrite,
    });
    return;
  }
  await doWrite();
}

document.getElementById('save-log-btn').onclick = saveActiveLogWithDiff;
if (window.AzuSaveGuard) {
  window.AzuSaveGuard.bindCtrlS(() => {
    const bodyEl = document.getElementById('studio-body');
    if (!bodyEl || bodyEl.classList.contains('full-pane-mode')) return;
    if (document.querySelector('.azu-diff-backdrop, dialog[open]')) return;
    flushEditorSnapshot();
    saveActiveLogWithDiff();
  });
}

document.getElementById('rename-log-btn').onclick = async () => {
  if (!state.activeVer) return;
  const nextVer = _vlsReadDetVersionParts();
  if (!nextVer) { toast(azuT('vls.enter_a_version_number', '請輸入版號數字'), true); return; }
  const syncDir = Boolean(document.getElementById('det-rename-dir-chk')?.checked);
  if (!syncDir) {
    const hEl = document.getElementById('det-version');
    if (hEl) hEl.value = nextVer;
    syncLogDirty(true);
    updateLivePreview(false);
    toast(azuT('vls.updated_display_version_to_folder_un', { p1: nextVer }, '已更新對外顯示版號為 {p1}（未搬移資料夾，請儲存）'));
    return;
  }
  if (nextVer === state.activeVer) {
    const hEl = document.getElementById('det-version');
    if (hEl && hEl.value !== nextVer) {
      hEl.value = nextVer;
      syncLogDirty(true);
      updateLivePreview(false);
      toast(azuT('vls.display_version_aligned_to_folder', { p1: nextVer }, '對外版號已對齊目錄 {p1}'));
    }
    return;
  }
  setLoading(true, azuT('vls.renaming_to', { p1: nextVer }, '正在同步重命名為 {p1}'));
  try {
    if (state.dirty) {
      await api('/logs/save', 'POST', {
        version: state.activeVer,
        markdown: document.getElementById('log-editor').value,
        detail: _currentDetailObj(),
      });
    }
    const res = await api('/logs/rename', 'POST', { old_version: state.activeVer, new_version: nextVer });
    state.activeVer = res.log.version;
    setDirty(false);
    bumpEmbedSyncSeq();
    await refreshState();
    await openLog(state.activeVer);
    syncEmbedTabTarget(true);
    toast(azuT('vls.renamed_and_synced_to', { p1: state.activeVer }, '已同步重命名為 {p1}'));
  } catch (err) { toast(err.message, true); }
  finally { setLoading(false); }
};

document.getElementById('save-item-btn').onclick = async () => {
  try {
    await api('/items/upsert', 'POST', {
      id: document.getElementById('item-id').value.trim(),
      name: document.getElementById('item-name').value.trim(),
      paths: document.getElementById('item-paths').value,
      exclude_paths: (document.getElementById('item-excludes')?.value || '').trim(),
    });
    toast(azuT('vls.saved_tracked_items_to_azu_workflows', '已儲存版本追蹤項目至 azu-workflows/config/projects/'));
    await refreshState();
  } catch (err) { toast(err.message, true); }
};

document.getElementById('add-path-btn').onclick = () => {
  const val = document.getElementById('path-picker').value;
  if (!val) return;
  const ta = document.getElementById('item-paths');
  ta.value = ta.value.trim() ? (ta.value.trim() + '\n' + val) : val;
};

document.getElementById('write-snap-btn').onclick = async () => {
  setLoading(true, azuT('vls.writing_version_snapshot', '正在產出版本快照'));
  try {
    const tag = document.getElementById('snap-tag-input').value.trim();
    const res = await api('/snapshot', 'POST', { release_tag: tag });
    toast(azuT('vls.generated_snapshot_item_s', { p1: res.path, p2: res.count }, '已產出快照 {p1}（{p2} 項）'));
  } catch (err) { toast(err.message, true); }
  finally { setLoading(false); }
};

function assembleReleaseBodyForCopy(md, status, summary) {
  const body = String(md || '').replace(/^\uFEFF/, '').replace(/\r\n/g, '\n').trim();
  const st = String(status || '').trim().toUpperCase();
  const sm = String(summary || '').trim();
  const hasTaggedHeading = /^#{1,6}\s+(?:\*\*)?\[[A-Za-z][A-Za-z0-9_-]*\]/m.test(body);
  if (body && hasTaggedHeading) return body;
  if (st && sm) {
    const header = /^\[[A-Za-z][A-Za-z0-9_-]*\]/.test(sm) ? `# ${sm}` : `# [${st}] ${sm}`;
    return body ? `${header}\n\n${body}` : header;
  }
  return body || sm;
}

document.getElementById('copy-md-btn').onclick = async () => {
  if (await window.azuCopyText(document.getElementById('log-editor').value)) toast(azuT('vls.copied_release_log_content', '已複製日誌內容'));
  else toast(azuT('common.shared.copy_failed', '複製失敗'), true);
};

document.getElementById('copy-release-body-btn').onclick = async () => {
  const md = document.getElementById('log-editor').value;
  const status = (document.getElementById('det-status')?.value || '').trim();
  const summary = (document.getElementById('det-discord-desc')?.value || '').trim() || (document.getElementById('det-desc')?.value || '').trim();
  const assembled = assembleReleaseBodyForCopy(md, status, summary);
  if (await window.azuCopyText(assembled)) toast(azuT('vls.copied_release_body_with_heading_sum', '已複製 Release 內文（含標題摘要）'));
  else toast(azuT('common.shared.copy_failed', '複製失敗'), true);
};

const _handoffGitBtn = document.getElementById('handoff-git-btn');
if (_handoffGitBtn) _handoffGitBtn.onclick = async () => {
  const version = String(state.activeVer || '').trim();
  if (!version) { toast(azuT('vls.select_a_version_log_to_release_firs', '請先選擇要發版的版本日誌'), true); return; }
  const md = document.getElementById('log-editor').value;
  const status = (document.getElementById('det-status')?.value || '').trim();
  const summary = (document.getElementById('det-desc')?.value || '').trim() || (document.getElementById('det-discord-desc')?.value || '').trim();
  const firstLine = summary.split(/\r?\n/)[0].trim();
  const commitMsg = firstLine ? `release: ${version} ${firstLine.slice(0, 72)}` : `release: ${version}`;
  const tagMsg = firstLine ? `Release ${version}: ${firstLine.slice(0, 120)}` : `Release ${version}`;
  const releaseTitle = firstLine ? `${version} — ${firstLine.slice(0, 80)}` : version;
  const releaseNotes = assembleReleaseBodyForCopy(md, status, summary);
  const detExtraPre = Array.isArray(state.extraPairs) && state.extraPairs.some(([k, v]) => String(k).trim() === 'prerelease' && String(v).trim().toLowerCase() === 'true');
  const prerelease = Boolean(detExtraPre || _vlsIsPrereleaseVersion(version));
  const payload = { version, tagName: version, tagMsg, commitMsg, releaseTitle, releaseNotes, prerelease, targetDir: state.root || '' };
  if (window.parent && window.parent !== window) {
    window.parent.postMessage({ type: 'azu-release-handoff', tool: 'git-workbench', payload }, '*');
    toast(azuT('vls.sent_release_info_for_to_git_workben', { p1: version }, '已將 {p1} 發版資訊送至 Git 工作台'));
  } else {
    if (await window.azuCopyText(commitMsg)) toast(azuT('vls.standalone_mode_copied_commit_messag', { p1: version }, '獨立模式：已複製 Commit 訊息（{p1}）'));
    else toast(azuT('common.shared.copy_failed', '複製失敗'), true);
  }
};

const logEditorEl = document.getElementById('log-editor');
function _applyLogEditorEdit(ta, nextVal, selStart, selEnd) {
  if (typeof pushEditorSnapshot === 'function') pushEditorSnapshot(true);
  ta.value = nextVal;
  ta.selectionStart = selStart;
  ta.selectionEnd = selEnd;
  if (ta._azuMdHl) ta._azuMdHl.sync();
  syncLogDirty(true);
  scheduleLivePreview();
}
function _indentColsStr(s) {
  let n = 0;
  for (let i = 0; i < s.length; i++) n += (s[i] === '\t' ? 2 : 1);
  return n;
}
function _findPrevListLine(lines, idx) {
  for (let i = idx - 1; i >= 0; i--) {
    const l = lines[i];
    if (!l.trim()) continue;
    const m = l.match(/^([ \t]*)(\d+\.|[-*+])(\s+)/);
    if (m) return { line: l, indent: m[1], cols: _indentColsStr(m[1]), marker: m[2], step: m[2].endsWith('.') ? (m[2].length + 1) : 2 };
    if (/^#{1,6}\s/.test(l)) return null;
  }
  return null;
}
function _renumberOrderedSiblings(lines, startIdx, indentCols, nextNum) {
  let num = nextNum;
  for (let i = startIdx; i < lines.length; i++) {
    const l = lines[i];
    if (!l.trim()) break;
    if (/^#{1,6}\s/.test(l)) break;
    const m = l.match(/^([ \t]*)(\d+)\.(\s+)(.*)$/);
    if (m) {
      const c = _indentColsStr(m[1]);
      if (c < indentCols) break;
      if (c === indentCols) {
        lines[i] = `${m[1]}${num++}.${m[3]}${m[4]}`;
      }
      continue;
    }
    const bm = l.match(/^([ \t]*)[-*+]\s+/);
    if (bm && _indentColsStr(bm[1]) <= indentCols) break;
  }
}
logEditorEl.addEventListener('keydown', (e) => {
  if (e.isComposing || e.ctrlKey || e.altKey || e.metaKey) return;
  const ta = logEditorEl;
  const val = ta.value;
  const start = ta.selectionStart;
  const end = ta.selectionEnd;

  // Smart Tab / Shift+Tab indentation
  if (e.key === 'Tab') {
    e.preventDefault();
    const lineStart = val.lastIndexOf('\n', start - 1) + 1;
    const endPos = val.indexOf('\n', end);
    const lineEnd = endPos < 0 ? val.length : endPos;
    const selectedBlock = val.slice(lineStart, lineEnd);

    // Multi-line selection: batch indent / outdent by 2 spaces
    if (start !== end && val.slice(start, end).includes('\n')) {
      const blockLines = selectedBlock.split('\n');
      let firstDelta = 0, totalDelta = 0;
      const updated = blockLines.map((ln, idx) => {
        if (e.shiftKey) {
          const rm = ln.match(/^(?: {1,2}|\t)/);
          const d = rm ? rm[0].length : 0;
          if (idx === 0) firstDelta = -d;
          totalDelta -= d;
          return ln.slice(d);
        }
        if (!ln.length) return ln;
        if (idx === 0) firstDelta = 2;
        totalDelta += 2;
        return '  ' + ln;
      }).join('\n');
      const nextVal = val.slice(0, lineStart) + updated + val.slice(lineEnd);
      _applyLogEditorEdit(ta, nextVal, Math.max(lineStart, start + firstDelta), Math.max(lineStart, end + totalDelta));
      return;
    }

    // Single-line smart list indent / outdent
    const curLine = val.slice(lineStart, lineEnd);
    const lm = curLine.match(/^([ \t]*)(\d+\.|[-*+])(\s+)(.*)$/);
    if (lm) {
      const allLines = val.split('\n');
      const curLineIdx = val.slice(0, lineStart).split('\n').length - 1;
      const curCols = _indentColsStr(lm[1]);
      if (e.shiftKey) {
        if (curCols === 0) return;
        let targetCols = Math.max(0, curCols - 2);
        for (let i = curLineIdx - 1; i >= 0; i--) {
          const pm = allLines[i].match(/^([ \t]*)(\d+\.|[-*+])(\s+)/);
          if (pm && _indentColsStr(pm[1]) < curCols) {
            targetCols = _indentColsStr(pm[1]);
            break;
          }
          if (/^#{1,6}\s/.test(allLines[i])) break;
        }
        const newIndent = ' '.repeat(targetCols);
        const newLine = `${newIndent}${lm[2]}${lm[3]}${lm[4]}`;
        const delta = newLine.length - curLine.length;
        const nextVal = val.slice(0, lineStart) + newLine + val.slice(lineEnd);
        _applyLogEditorEdit(ta, nextVal, Math.max(lineStart, start + delta), Math.max(lineStart, end + delta));
      } else {
        const prev = _findPrevListLine(allLines, curLineIdx);
        const step = (prev && prev.cols === curCols) ? prev.step : 2;
        const newIndent = ' '.repeat(curCols + step);
        const switchToBullet = lm[2].endsWith('.') && !lm[4].trim() && prev && prev.cols <= curCols;
        const nextMarker = switchToBullet ? '-' : lm[2];
        const newLine = `${newIndent}${nextMarker} ${lm[4]}`;
        const delta = newLine.length - curLine.length;
        const nextVal = val.slice(0, lineStart) + newLine + val.slice(lineEnd);
        _applyLogEditorEdit(ta, nextVal, Math.max(lineStart, start + delta), Math.max(lineStart, end + delta));
      }
      return;
    }

    // Non-list single line
    if (e.shiftKey) {
      const rm = curLine.match(/^(?: {1,2}|\t)/);
      if (!rm) return;
      const d = rm[0].length;
      const nextVal = val.slice(0, lineStart) + curLine.slice(d) + val.slice(lineEnd);
      _applyLogEditorEdit(ta, nextVal, Math.max(lineStart, start - d), Math.max(lineStart, end - d));
    } else {
      const nextVal = val.slice(0, start) + '  ' + val.slice(end);
      _applyLogEditorEdit(ta, nextVal, start + 2, start + 2);
    }
    return;
  }

  // Smart Enter: continue list item or outdent/clear empty list item
  if (e.key === 'Enter' && !e.shiftKey && start === end) {
    const lineStart = val.lastIndexOf('\n', start - 1) + 1;
    const endPos = val.indexOf('\n', start);
    const lineEnd = endPos < 0 ? val.length : endPos;
    const beforeCursor = val.slice(lineStart, start);
    const afterCursor = val.slice(start, lineEnd);
    const lm = beforeCursor.match(/^([ \t]*)(\d+\.|[-*+])(\s+)(.*)$/);
    if (!lm) return;

    e.preventDefault();
    const indent = lm[1];
    const marker = lm[2];
    const contentBefore = lm[4];
    const isEmptyItem = !contentBefore.trim() && !afterCursor.trim();

    if (isEmptyItem) {
      const curCols = _indentColsStr(indent);
      if (curCols > 0) {
        const allLines = val.split('\n');
        const curLineIdx = val.slice(0, lineStart).split('\n').length - 1;
        let targetCols = Math.max(0, curCols - 2);
        let parentMarker = '-';
        for (let i = curLineIdx - 1; i >= 0; i--) {
          const pm = allLines[i].match(/^([ \t]*)(\d+\.|[-*+])(\s+)/);
          if (pm && _indentColsStr(pm[1]) < curCols) {
            targetCols = _indentColsStr(pm[1]);
            parentMarker = pm[2].endsWith('.') ? `${parseInt(pm[2], 10) + 1}.` : pm[2];
            break;
          }
          if (/^#{1,6}\s/.test(allLines[i])) break;
        }
        const replacement = `${' '.repeat(targetCols)}${parentMarker} `;
        const nextVal = val.slice(0, lineStart) + replacement + val.slice(lineEnd);
        const nextPos = lineStart + replacement.length;
        _applyLogEditorEdit(ta, nextVal, nextPos, nextPos);
      } else {
        const nextVal = val.slice(0, lineStart) + val.slice(lineEnd);
        _applyLogEditorEdit(ta, nextVal, lineStart, lineStart);
      }
      return;
    }

    const isOrdered = marker.endsWith('.');
    const nextNum = isOrdered ? (parseInt(marker, 10) + 1) : 0;
    const nextPrefix = isOrdered ? `${indent}${nextNum}. ` : `${indent}${marker} `;
    const curCols = _indentColsStr(indent);
    const allLines = val.split('\n');
    const curLineIdx = val.slice(0, lineStart).split('\n').length - 1;
    allLines[curLineIdx] = beforeCursor;
    allLines.splice(curLineIdx + 1, 0, nextPrefix + afterCursor);
    if (isOrdered) {
      _renumberOrderedSiblings(allLines, curLineIdx + 2, curCols, nextNum + 1);
    }
    const nextVal = allLines.join('\n');
    const nextPos = start + 1 + nextPrefix.length;
    _applyLogEditorEdit(ta, nextVal, nextPos, nextPos);
    return;
  }

  // Smart Backspace: outdent one level when cursor sits right after an indented empty list marker
  if (e.key === 'Backspace' && start === end) {
    const lineStart = val.lastIndexOf('\n', start - 1) + 1;
    const beforeCursor = val.slice(lineStart, start);
    const bm = beforeCursor.match(/^([ \t]+)(\d+\.|[-*+]) $/);
    if (bm) {
      e.preventDefault();
      const curCols = _indentColsStr(bm[1]);
      const nextCols = Math.max(0, curCols - 2);
      const replacement = `${' '.repeat(nextCols)}${bm[2]} `;
      const nextVal = val.slice(0, lineStart) + replacement + val.slice(start);
      const nextPos = lineStart + replacement.length;
      _applyLogEditorEdit(ta, nextVal, nextPos, nextPos);
    }
  }
});
logEditorEl.addEventListener('input', () => {
  pushEditorSnapshot(false);
  syncLogDirty();
  scheduleLivePreview(true);
});
logEditorEl.addEventListener('click', () => syncPreviewScrollToCursor());
const tocWrapEl = document.getElementById('toc-wrap');
const tocTriggerEl = document.getElementById('toc-trigger-btn');
if (tocTriggerEl && tocWrapEl) {
  tocTriggerEl.addEventListener('click', (e) => {
    e.stopPropagation();
    tocWrapEl.classList.toggle('open');
  });
  document.addEventListener('click', (e) => {
    if (!tocWrapEl.contains(e.target)) tocWrapEl.classList.remove('open');
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') tocWrapEl.classList.remove('open');
  });
}
document.getElementById('md-preview').addEventListener('click', (e) => {
  const node = e.target && e.target.closest ? e.target.closest('[data-src-line]') : null;
  if (!node) return;
  const ln = Number(node.getAttribute('data-src-line') || 1);
  _flashPreviewNode(node);
  _highlightTocForLine(ln);
  jumpEditorToLine(ln);
});
logEditorEl.addEventListener('keyup', (e) => {
  if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'PageUp', 'PageDown', 'Home', 'End'].includes(e.key)) {
    syncPreviewScrollToCursor();
  }
});
document.getElementById('undo-btn').onclick = () => applyEditorStep(-1);
document.getElementById('redo-btn').onclick = () => applyEditorStep(1);


document.getElementById('theme-toggle-btn').onclick = () => {
  if (window.azuTheme && typeof window.azuTheme.toggle === 'function') {
    window.azuTheme.toggle();
    return;
  }
  const cur = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', cur);
  try { localStorage.setItem('azu_log_studio_theme', cur); } catch {}
};
if (!window.azuTheme) {
  try {
    const savedT = localStorage.getItem('azu_log_studio_theme');
    if (savedT === 'light' || savedT === 'dark') document.documentElement.setAttribute('data-theme', savedT);
  } catch {}
}

document.getElementById('next-ver-btns').onclick = (e) => {
  const b = e.target.closest('[data-ver]');
  if (b && b.dataset.ver) {
    const sp = _vlsSplitVersion(b.dataset.ver);
    document.getElementById('new-log-ver').value = sp.core || b.dataset.ver;
    const sufEl = document.getElementById('new-log-suffix');
    if (sufEl) sufEl.value = '';
    _vlsSyncNewLogPreview();
    document.getElementById('new-log-ver').focus();
  }
};

document.getElementById('open-folder-btn').onclick = async () => {
  try {
    const res = await api('/open-folder', 'POST', {});
    if (!res.ok) toast(azuT('vls.unable_to_open_file_explorer', '無法開啟檔案總管'), true);
  } catch (err) { toast(err.message, true); }
};

let _lastPreflight = null;
let _pfBuildState = { status: 'idle', label: '', detail: '' };
let _pfPrevStepOk = null;
let _pfFocusedStep = 0;
const _pfManualExpanded = new Set();
const _pfManualCollapsed = new Set();

function resetPreflightWizardUiState() {
  _pfPrevStepOk = null;
  _pfFocusedStep = 0;
  _pfManualExpanded.clear();
  _pfManualCollapsed.clear();
}

function scrollPfCardIntoView(stepNum, opts = {}) {
  const container = document.getElementById('pf-cards');
  const card = document.getElementById('pf-card-step-' + stepNum);
  if (!container || !card) return;
  if (typeof window.azuScrollCardIntoView === 'function') {
    window.azuScrollCardIntoView(container, card, opts);
  } else {
    card.scrollIntoView({ behavior: opts.instant ? 'auto' : 'smooth', block: 'nearest' });
  }
}

function setPfStepCollapsed(stepNum, collapsed, opts = {}) {
  const n = Number(stepNum);
  const card = document.getElementById('pf-card-step-' + n);
  if (!card) return;
  const next = Boolean(collapsed);
  card.classList.toggle('is-collapsed', next);
  const head = card.querySelector(':scope > .pf-card-head');
  if (head && card.classList.contains('is-collapsible')) {
    head.setAttribute('aria-expanded', String(!next));
  }
  if (opts.manual) {
    if (next) {
      _pfManualExpanded.delete(n);
      _pfManualCollapsed.add(n);
    } else {
      _pfManualCollapsed.delete(n);
      _pfManualExpanded.add(n);
    }
  }
}

function focusPreflightStep(stepNum, opts = {}) {
  const n = Number(stepNum);
  if (!n) return;
  _pfFocusedStep = n;
  const card = document.getElementById('pf-card-step-' + n);
  if (card && card.classList.contains('is-collapsed')) {
    setPfStepCollapsed(n, false, { manual: Boolean(opts.manual) });
  }
  document.querySelectorAll('#pf-cards .pf-card[data-step]').forEach(c => {
    c.classList.toggle('is-focus', Number(c.dataset.step) === n);
  });
  document.querySelectorAll('#pf-stepper .pf-step-pill[data-step]').forEach(p => {
    p.classList.toggle('is-current', Number(p.dataset.step) === n);
  });
  if (opts.scroll !== false) {
    scrollPfCardIntoView(n, opts);
  }
}
let _pfGitOp = '';
let _pfDiffMode = 'unified';
let _pfActivePath = '';

function syncPfGitControls() {
  const busy = Boolean(_pfGitOp);
  const s = (_lastPreflight && _lastPreflight.summary) || {};
  const commitBtn = document.getElementById('pf-commit-btn');
  const commitMsg = document.getElementById('pf-commit-msg');
  const pushBtn = document.getElementById('pf-push-btn');
  const prepBtn = document.getElementById('pf-prepare-btn');
  const recheckBtn = document.getElementById('pf-recheck-btn');
  if (commitBtn) {
    commitBtn.disabled = busy || !s.dirty_count;
    const lbl = _pfGitOp === 'commit' ? azuT('vls.committing', 'Commit 中') : azuT('vls.stage_all_commit', '暫存全部並 Commit');
    setUiText(commitBtn, lbl);
  }
  if (commitMsg) commitMsg.disabled = busy || !s.dirty_count;
  if (pushBtn) {
    pushBtn.disabled = busy;
    const lbl = _pfGitOp === 'push' ? azuT('vls.pushing', 'Push 中') : azuT('vls.push_to_remote', 'Push 到遠端');
    setUiText(pushBtn, lbl);
  }
  if (prepBtn) prepBtn.disabled = busy;
  if (recheckBtn) recheckBtn.disabled = busy;
}

function renderPreflightSidebar(res) {
  const box = document.getElementById('preflight-box');
  if (!box || !res) return;
  const colorMap = { ok: 'var(--ok)', warn: 'var(--warn)', error: 'var(--err)' };
  const checks = res.checks || [];
  const warnN = checks.filter(c => c.level === 'warn' || c.level === 'error').length;
  const okN = checks.filter(c => c.level === 'ok').length;
  const rowsHtml = checks.map(c =>
    `<div style="margin:4px 0;"><b style="color:${colorMap[c.level] || 'var(--muted)'};">[${esc(c.level.toUpperCase())}]</b> ${esc(c.title)}${c.detail ? ' — ' + esc(c.detail) : ''}</div>`
  ).join('') || azuT('vls.no_checks', '無檢查項目');
  box.innerHTML = `<details class="preflight-details" open><summary><span>${esc(azuT('vls.preflight_summary_hdr', { p1: warnN, p2: okN }, '發版前檢查（{p1} 提醒 · {p2} 通過）'))}</span></summary><div style="margin-top:6px;">${rowsHtml}</div></details>`;
  box.style.display = 'block';
}

function getEditorStagedPreflightInfo(s) {
  const hasDirty = Boolean(state.dirty);
  const activeVer = state.activeVer || '';
  const latestVer = (s && s.latest_log) || '';
  const isSameVer = Boolean(activeVer && latestVer && activeVer === latestVer);
  const hEl = document.getElementById('det-hidden');
  const editorHidden = Boolean(hEl && hEl.checked);
  const diskHidden = Boolean(s && s.latest_hidden);
  const hiddenMismatch = Boolean(hasDirty && isSameVer && editorHidden !== diskHidden);
  return { hasDirty, activeVer, isSameVer, editorHidden, diskHidden, hiddenMismatch };
}

function _studioRenderPfDiffHtml(raw, mode) {
  const txt = String(raw || '').trim();
  if (!txt) return '<div class="pf-dl pf-dl-ctx">' + azuT('vls.no_diff_output', '(無差異內容)') + '</div>';
  const lines = txt.split(/\r?\n/);
  if (mode === 'sbs') {
    const leftRows = [];
    const rightRows = [];
    let i = 0;
    while (i < lines.length) {
      const ln = lines[i];
      if (ln.startsWith('diff --git') || ln.startsWith('index ') || ln.startsWith('--- ') || ln.startsWith('+++ ')) {
        i++;
        continue;
      }
      if (ln.startsWith('@@')) {
        leftRows.push(`<div class="pf-dl pf-dl-hunk">${esc(ln)}</div>`);
        rightRows.push(`<div class="pf-dl pf-dl-hunk">${esc(ln)}</div>`);
        i++;
        continue;
      }
      if (ln.startsWith('-') || ln.startsWith('+')) {
        const dels = [];
        const adds = [];
        while (i < lines.length && lines[i].startsWith('-') && !lines[i].startsWith('--- ')) { dels.push(lines[i]); i++; }
        while (i < lines.length && lines[i].startsWith('+') && !lines[i].startsWith('+++ ')) { adds.push(lines[i]); i++; }
        const n = Math.max(dels.length, adds.length);
        for (let k = 0; k < n; k++) {
          leftRows.push(k < dels.length ? `<div class="pf-dl pf-dl-del">${esc(dels[k])}</div>` : '<div class="pf-dl pf-dl-ctx">&nbsp;</div>');
          rightRows.push(k < adds.length ? `<div class="pf-dl pf-dl-add">${esc(adds[k])}</div>` : '<div class="pf-dl pf-dl-ctx">&nbsp;</div>');
        }
        continue;
      }
      leftRows.push(`<div class="pf-dl pf-dl-ctx">${esc(ln)}</div>`);
      rightRows.push(`<div class="pf-dl pf-dl-ctx">${esc(ln)}</div>`);
      i++;
    }
    return `<div class="pf-sbs-grid"><div class="pf-sbs-col"><div class="pf-sbs-hdr">${azuT('vls.before', '變更前')}</div>${leftRows.join('')}</div><div class="pf-sbs-col"><div class="pf-sbs-hdr">${azuT('vls.after', '變更後')}</div>${rightRows.join('')}</div></div>`;
  }
  return lines.map(ln => {
    if (ln.startsWith('@@')) return `<div class="pf-dl pf-dl-hunk">${esc(ln)}</div>`;
    if (ln.startsWith('+++') || ln.startsWith('---') || ln.startsWith('diff --git') || ln.startsWith('index ')) return `<div class="pf-dl pf-dl-meta">${esc(ln)}</div>`;
    if (ln.startsWith('+')) return `<div class="pf-dl pf-dl-add">${esc(ln)}</div>`;
    if (ln.startsWith('-')) return `<div class="pf-dl pf-dl-del">${esc(ln)}</div>`;
    return `<div class="pf-dl pf-dl-ctx">${esc(ln)}</div>`;
  }).join('');
}

function renderPreflightWizard(res, opts = {}) {
  _lastPreflight = res;
  renderPreflightSidebar(res);
  const s = (res && res.summary) || {};
  const staged = getEditorStagedPreflightInfo(s);
  const errChecks = ((res && res.checks) || []).filter(c => c.level === 'error');
  const step2HasErr = errChecks.some(c => /Tracked item path missing|Version snapshot/i.test(c.title || ''));
  const pill = document.getElementById('pf-overall-pill');
  const st = res ? res.status : 'warn';
  if (pill) {
    if (st === 'error' || _pfBuildState.status === 'error') {
      pill.className = 'pill err';
      pill.textContent = azuT('vls.has_errors', '有錯誤項目');
    } else if (staged.hasDirty) {
      pill.className = 'pill warn';
      pill.textContent = azuT('vls.unsaved_editor_changes', '編輯器有未儲存變更');
    } else if (st === 'ok') {
      pill.className = 'pill ok';
      pill.textContent = azuT('common.shared.ready', '已就緒');
    } else {
      pill.className = 'pill warn';
      pill.textContent = azuT('vls.action_needed', '尚有待處理項目');
    }
  }
  const effectiveHidden = staged.isSameVer ? staged.editorHidden : Boolean(s.latest_hidden);
  const step1Ok = !effectiveHidden && !staged.hiddenMismatch && (s.version_synced !== false) && !s.duplicate_release;
  const step2Ok = !step2HasErr && (!s.has_items || Boolean(s.snapshot_synced));
  const step2Cls = step2HasErr ? 'err' : (step2Ok ? 'ok' : 'warn');
  const hasBuilds = Array.isArray(s.build_actions) && s.build_actions.length > 0;
  const step3Ok = !hasBuilds || _pfBuildState.status === 'ok';
  const step3Cls = !hasBuilds ? 'ok' : (_pfBuildState.status === 'ok' ? 'ok' : (_pfBuildState.status === 'error' ? 'err' : 'warn'));
  const step4Ok = !s.in_git || (s.dirty_count === 0);
  const step5Ok = !s.in_git || (s.dirty_count === 0 && (s.ahead_count || 0) === 0);

  const curStepOk = { 1: step1Ok, 2: step2Ok, 3: step3Ok, 4: step4Ok, 5: step5Ok };
  let newlyCompletedStep = 0;
  for (const n of [1, 2, 3, 4, 5]) {
    if (_pfPrevStepOk && !_pfPrevStepOk[n] && curStepOk[n]) {
      _pfManualExpanded.delete(n);
      _pfManualCollapsed.delete(n);
      newlyCompletedStep = n;
    }
    if (!curStepOk[n]) {
      _pfManualCollapsed.delete(n);
    }
  }
  const firstPendingFrom = (start) => {
    for (let n = start; n <= 5; n++) {
      if (!curStepOk[n]) return n;
    }
    for (let n = 1; n < start; n++) {
      if (!curStepOk[n]) return n;
    }
    return 0;
  };
  let targetFocusStep = _pfFocusedStep || firstPendingFrom(1) || 5;
  let shouldScroll = false;
  if (opts && opts.focusStep) {
    const reqStep = Number(opts.focusStep);
    if (opts.autoCollapseBefore) {
      for (let n = 1; n < reqStep; n++) {
        if (curStepOk[n]) {
          _pfManualExpanded.delete(n);
          _pfManualCollapsed.delete(n);
        }
      }
    }
    targetFocusStep = (reqStep === 4 && curStepOk[4] && !curStepOk[5]) ? 5 : reqStep;
    shouldScroll = opts.scroll !== false;
  } else if (opts && opts.initialOpen) {
    targetFocusStep = firstPendingFrom(1) || 5;
    shouldScroll = targetFocusStep > 1;
  } else if (newlyCompletedStep > 0) {
    targetFocusStep = firstPendingFrom(Math.min(5, newlyCompletedStep + 1)) || Math.min(5, newlyCompletedStep + 1);
    shouldScroll = true;
  }
  _pfPrevStepOk = curStepOk;
  _pfFocusedStep = targetFocusStep;

  const isStepCollapsed = (n) => {
    if (!curStepOk[n]) return false;
    if (_pfManualExpanded.has(n)) return false;
    if (_pfManualCollapsed.has(n)) return true;
    return n !== targetFocusStep;
  };
  const cardCls = (n) => {
    const cls = ['pf-card'];
    if (curStepOk[n]) cls.push('is-collapsible');
    if (isStepCollapsed(n)) cls.push('is-collapsed');
    if (n === targetFocusStep) cls.push('is-focus');
    return cls.join(' ');
  };
  const headAria = (n) => curStepOk[n]
    ? azuT('vls.role_button_tabindex_0_aria_expanded', { p1: String(!isStepCollapsed(n)) }, 'role="button" tabindex="0" aria-expanded="{p1}" title="點擊展開或收合此已完成步驟"')
    : '';

  const steps = [
    { num: 1, label: azuT('vls.status_version', '狀態與版號'), cls: step1Ok ? 'ok' : 'warn' },
    { num: 2, label: azuT('vls.version_snapshot', '版本快照'), cls: step2Cls },
    { num: 3, label: azuT('vls.build_check', '建置驗證'), cls: step3Cls },
    { num: 4, label: azuT('vls.review_commit', '檢視並 Commit'), cls: step4Ok ? 'ok' : 'warn' },
    { num: 5, label: azuT('vls.push_remote', 'Push 遠端'), cls: step5Ok ? 'ok' : 'warn' },
  ];
  const stepper = document.getElementById('pf-stepper');
  if (stepper) {
    stepper.innerHTML = steps.map(x =>
      `<div class="pf-step-pill ${x.cls}${x.num === targetFocusStep ? ' is-current' : ''}" data-step="${x.num}"><span class="pf-step-num">${x.num}</span><span>${esc(x.label)}</span></div>`
    ).join('');
    stepper.querySelectorAll('.pf-step-pill[data-step]').forEach(el => {
      el.onclick = () => {
        const stepNum = Number(el.dataset.step);
        focusPreflightStep(stepNum, { manual: true, scroll: true });
        if (stepNum === 4 && !step4Ok) {
          if (window.pfShowStepLog) window.pfShowStepLog(4, { switchTabIfPresent: false });
          if (window.setPfRightTab) window.setPfRightTab('diff');
        } else if (window.pfShowStepLog) {
          window.pfShowStepLog(stepNum, { switchTabIfPresent: true });
        }
      };
    });
  }

  const cardsEl = document.getElementById('pf-cards');
  if (!cardsEl) return;
  const prevScrollTop = cardsEl.scrollTop;
  const verInfo = s.latest_log ? `<span>${azuT('vls.latest_log', '最新日誌')}</span> <code>${esc(s.latest_log)}</code>` : '<span>' + azuT('vls.no_release_log_created_yet', '尚未建立發版日誌') + '</span>';
  const verSyncTxt = (s.has_version_json && s.site_version)
    ? (s.version_synced ? `<code>version.json</code> <span>${azuT('common.shared.synced', '已同步')}</span> (${esc(s.site_version)})` : `<code>version.json</code> (${esc(s.site_version)}) <span>${azuT('vls.out_of_sync_with_latest_log', '與最新日誌不同步')}</span> (${esc(s.latest_log)})`)
    : '<span>' + azuT('vls.no_version_json_skipped', '無 version.json（略過）') + '</span>';
  const dupTag = s.duplicate_release_tag || s.latest_log || '';
  const dupWarnHtml = s.duplicate_release
    ? `<div style="margin-top:4px;color:var(--warn);font-weight:600;"><span>${azuT('vls.duplicate_release_warning_git_tag', '注意重複發版：Git Tag')}</span> <code>${esc(dupTag)}</code> <span>${azuT('vls.already_exists_create_a_new_version', '已存在，請先建立新版本日誌再發佈')}</span></div>`
    : '';
  const hiddenTxt = (s.latest_hidden
    ? `<span>${esc(azuT('vls.hidden_draft_notice', '目前標記為「隱藏草稿（hidden: true）」，正式發版會略過 Release 與 Discord 推播'))}</span>`
    : '<span>' + azuT('vls.ready_for_public_release_not_hidden', '目前為「正式待發佈」狀態') + '</span>') + dupWarnHtml;

  const snapDesc = !s.has_items
    ? `<span>${esc(azuT('vls.no_tracked_items_skipped', '未設定版本追蹤項目（已略過）'))}</span>`
    : (s.snapshot_synced
      ? `<code>${esc(s.snapshot_file)}</code> <span>${azuT('vls.synced_to', '已同步至')}</span> <code>${esc(s.snapshot_tag || s.latest_log)}</code>`
      : `<code>${esc(s.snapshot_file)}</code> <span>${azuT('vls.currently_at', '目前為')}</span> <code>${esc(s.snapshot_tag || '-')}</code><span>${azuT('vls.behind_latest_log', '，落後於最新日誌')}</span> <code>${esc(s.latest_log || '-')}</code>`);

  const buildBtnsHtml = hasBuilds
    ? s.build_actions.map(a => `<button class="btn pf-run-build-btn" type="button" data-action-id="${esc(a.id)}">${esc(a.label || a.id)}</button>`).join('')
    : '';
  const buildStatusTxt = !hasBuilds
    ? `<span>${esc(azuT('vls.no_build_hooks_skipped', '此專案未設定建置掛鉤（已略過）'))}</span>`
    : (_pfBuildState.status === 'ok'
      ? `<span>${azuT('vls.passed', '已通過：')}</span><span>${esc(_pfBuildState.label)}</span>`
      : (_pfBuildState.status === 'error' ? `<span>${azuT('vls.failed_2', '失敗：')}</span><span>${esc(_pfBuildState.detail || _pfBuildState.label)}</span>` : '<span>' + azuT('vls.build_verification_has_not_been_run', '尚未於本次精靈中執行建置／驗證') + '</span>'));

  const dirtyList = Array.isArray(s.dirty_files) ? s.dirty_files : [];
  const topDirs = Array.from(new Set(dirtyList.map(f => {
    const p = String(f.path || '');
    const idx = p.indexOf('/');
    return idx > 0 ? p.slice(0, idx + 1) : azuT('vls.root', '(根目錄)');
  }))).sort();
  const dirChipsHtml = topDirs.length > 1
    ? topDirs.slice(0, 8).map(d => `<button type="button" class="btn pf-dir-chip" data-dir="${esc(d)}" style="padding:1px 6px;font-size:10.5px;">${esc(azuT('vls.only_dir_chip', { p1: d }, '僅勾 {p1}'))}</button>`).join('')
    : '';
  const diffCntEl = document.getElementById('pf-tab-diff-cnt');
  if (diffCntEl) {
    diffCntEl.textContent = String(dirtyList.length || 0);
    diffCntEl.className = 'pill ' + (dirtyList.length ? 'warn' : 'ok');
  }
  const diffPaneWrap = document.getElementById('pf-pane-diff');
  if (diffPaneWrap) {
    let filesCollapsed = false;
    try { filesCollapsed = localStorage.getItem('azu_vls_pf_files_collapsed') === '1'; } catch {}
    diffPaneWrap.innerHTML = dirtyList.length
      ? `<div class="pf-diff-toolbar">
          <button type="button" class="btn" id="pf-files-toggle-btn" style="padding:2px 7px;font-size:10.5px;">${filesCollapsed ? azuT('common.shared.expand_list', '展開清單') : azuT('common.shared.collapse_list', '收合清單')}</button>
          <span class="muted" style="font-size:11px;white-space:nowrap;">${azuT('vls.selected', '已勾選')} <b id="pf-file-sel-count">${dirtyList.length}</b> / ${s.dirty_count}</span>
          <button type="button" class="btn" id="pf-sel-all-btn" style="padding:2px 7px;font-size:10.5px;">${azuT('common.shared.all_2', '全選')}</button>
          <button type="button" class="btn" id="pf-sel-none-btn" style="padding:2px 7px;font-size:10.5px;">${azuT('vls.none_2', '全不選')}</button>
          <button type="button" class="btn" id="pf-sel-inv-btn" style="padding:2px 7px;font-size:10.5px;">${azuT('vls.invert', '反選')}</button>
          <button type="button" class="btn danger" id="pf-discard-sel-btn" style="padding:2px 7px;font-size:10.5px;" title="${azuT('vls.backup_and_discard_uncommitted_chang', '備份並捨棄已勾選檔案的未提交變更')}">${azuT('vls.discard_selected', '捨棄已勾選')}</button>
          ${dirChipsHtml}
          <input id="pf-file-filter" type="text" placeholder="${azuT('vls.filter_filename_or_path', '篩選檔名或路徑…')}" style="flex:1;min-width:130px;padding:3px 7px;font-size:11px;" />
        </div>
        <div id="pf-files-split" class="pf-files-split${filesCollapsed ? ' files-collapsed' : ''}">
          <div id="pf-files-pane" class="pf-files-pane">
            <ul class="pf-files-list">${dirtyList.map((f, idx) => {
              const fp = String(f.path || '');
              const slashIdx = fp.lastIndexOf('/');
              const baseName = slashIdx >= 0 ? fp.slice(slashIdx + 1) : fp;
              const dirName = slashIdx >= 0 ? fp.slice(0, slashIdx) : '';
              const grp = fp.includes('/') ? fp.slice(0, fp.indexOf('/') + 1) : azuT('vls.root', '(根目錄)');
              const isStaged = Boolean(f.staged);
              const stMeta = (typeof window.azuGitStatusMeta === 'function')
                ? window.azuGitStatusMeta(f.status, f.untracked)
                : { code: f.untracked ? 'U' : (String(f.status || '').trim() || '?'), title: String(f.status || ''), untracked: Boolean(f.untracked) };
              const badgeCode = stMeta.code;
              const badgeTitle = stMeta.title;
              const stCls = stMeta.untracked ? 'warn' : (isStaged ? 'ok' : '');
              const stgTitle = isStaged ? azuT('vls.unstage_file', '取消暫存此檔案') : azuT('vls.stage_this_file', '暫存此檔案');
              const stgSym = isStaged ? '−' : '+';
              return `<li class="pf-file-row${idx === 0 ? ' active' : ''}" data-path="${esc(fp)}" data-file-path="${esc(fp.toLowerCase())}" data-file-dir="${esc(grp)}" title="${esc(fp)}">` +
                `<input type="checkbox" class="pf-file-chk" value="${esc(fp)}" checked onclick="event.stopPropagation()" />` +
                `<span class="pill ${stCls}" title="${esc(badgeTitle)}"${stMeta.titleKey ? ` data-azu-ui-title="${esc(stMeta.titleKey)}" data-azu-ui-title-fb="${esc(stMeta.titleFb || badgeTitle)}"` : ''} style="font-size:9.5px;padding:0 4px;flex:0 0 auto;">${esc(badgeCode)}</span>` +
                `<span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">` +
                  `<span style="color:var(--text);">${esc(baseName)}</span>` +
                  (dirName ? ` <span class="muted" style="font-size:10px;">${esc(dirName)}</span>` : '') +
                `</span>` +
                `<span style="display:inline-flex;align-items:center;gap:2px;flex:0 0 auto;" onclick="event.stopPropagation()">` +
                  `<button type="button" class="btn danger pf-row-act" data-pf-discard="${esc(fp)}" title="${azuT('vls.discard_changes_in_this_file_auto_ba', '捨棄此檔案變更（會先備份）')}" style="padding:0 4px;font-size:10.5px;line-height:1.4;">↶</button>` +
                  `<button type="button" class="btn pf-row-act" data-pf-stage="${esc(fp)}" data-pf-unstage="${isStaged ? '1' : '0'}" title="${stgTitle}" style="padding:0 5px;font-size:10.5px;line-height:1.4;font-weight:700;">${stgSym}</button>` +
                `</span>` +
              `</li>`;
            }).join('')}</ul>
          </div>
          <div id="pf-files-splitter" class="azu-splitter pf-files-splitter" data-split-key="vls_pf_files_w" data-split-var="--pf-files-w" data-split-min="160" data-split-max="460" data-split-other-min="240" title="${azuT('vls.drag_to_resize_file_list_double_clic', '拖曳調整檔案清單寬度（雙擊重設）')}"></div>
          <div class="pf-diff-pane" id="pf-diff-pane">
            <div class="pf-diff-head">
              <span class="pf-diff-title" id="pf-diff-title">${azuT('vls.select_a_file_on_the_left_to_view_di', '請選擇左側檔案檢視 Diff')}</span><span id="pf-diff-stat" style="display:inline-flex;gap:4px;font:600 11px/1.2 var(--font-mono);flex-shrink:0;"></span>
              <div style="display:inline-flex;align-items:center;gap:4px;flex-shrink:0;">
                <span id="pf-diff-toolbar" style="display:inline-flex;align-items:center;gap:4px;flex-shrink:0;"></span>
                <button type="button" class="btn primary" id="pf-diff-mode-uni" style="padding:2px 7px;font-size:10.5px;">Unified</button>
                <button type="button" class="btn" id="pf-diff-mode-sbs" style="padding:2px 7px;font-size:10.5px;">${azuT('vls.side_by_side', '左右對照')}</button>
                <button type="button" class="btn" id="pf-diff-prev-btn" style="padding:2px 6px;font-size:10.5px;" title="${azuT('common.shared.previous_file', '上一個檔案')}">${azuT('vls.prev', '上一檔')}</button>
                <button type="button" class="btn" id="pf-diff-next-btn" style="padding:2px 6px;font-size:10.5px;" title="${azuT('common.shared.next_file', '下一個檔案')}">${azuT('vls.next', '下一檔')}</button>
                <button type="button" class="btn" id="pf-diff-expand-btn" style="padding:2px 6px;height:24px;display:inline-flex;align-items:center;justify-content:center;" title="${azuT('common.shared.expand_view', '放大檢視')}" aria-label="${azuT('common.shared.expand_view', '放大檢視')}"><span data-svg="textareaExpand"></span></button>
                <button type="button" class="btn primary" id="pf-diff-apply-partial-btn" style="display:none;padding:2px 7px;font-size:10.5px;">${azuT('vls.apply_partial_restore', '套用局部還原')}</button>
                <button type="button" class="btn danger" id="pf-diff-discard-btn" style="padding:2px 7px;font-size:10.5px;" title="${azuT('vls.back_up_and_discard_uncommitted_chan', '備份並捨棄目前檢視檔案的未提交變更')}">${azuT('vls.discard_file_changes', '捨棄此檔變更')}</button>
              </div>
            </div>
            <div class="pf-diff-body" id="pf-diff-view">${azuT('vls.click_any_file_on_the_left_to_load_i', '點選左側任一檔案即可即時載入差異內容。')}</div>
          </div>
        </div>`
      : '<div class="pf-diff-empty">' + azuT('vls.working_tree_is_clean_no_uncommitted', '工作區乾淨，目前無未提交變更。') + '</div>';
  }
  const dirtyListHtml = dirtyList.length
    ? `<div class="pf-card-desc" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <span>${azuT('vls.selected', '已勾選')} <b id="pf-left-sel-count">${dirtyList.length}</b> ${esc(azuT('vls.selected_count_tail', { p1: s.dirty_count }, '/ {p1} 筆（於右側檢視與篩選）'))}</span>
        <button type="button" class="btn" id="pf-focus-diff-btn" style="padding:2px 8px;font-size:11px;">${azuT('vls.view_diff', '檢視 Diff')}</button>
      </div>`
    : '';

  const draftHintHtml = s.draft_release_hint === true
    ? `<div class="pf-hint-banner">${azuT('vls.draft_true_hint_html', '偵測到 Workflow 啟用 <code>draft: true</code>：Push 後會先建立 GitHub 草稿 Release，待手動改為正式發布才會推播 Discord。')}</div>`
    : '';

  const branchTxt = s.in_git
    ? `<span>${azuT('vls.branch', '目前分支：')}</span><code>${esc(s.branch || '-')}</code> · <span>${azuT('vls.remote', '遠端：')}</span><code>${esc(s.upstream || 'origin/' + (s.branch || 'main'))}</code> · <span>${azuT('vls.ahead_by', '領先')}</span> <b>${s.ahead_count || 0}</b> <span>${azuT('vls.commit_s', '個 commit')}</span>`
    : '<span>' + azuT('vls.current_directory_is_not_a_git_repos', '目前目錄非 Git 儲存庫') + '</span>';

  const unsavedBannerHtml = staged.hasDirty
    ? `<div class="pf-unsaved-banner">
        <div><strong>${azuT('vls.unsaved_editor_changes_2', '編輯器尚有未儲存變更')}</strong>${staged.activeVer ? ` (<code>${esc(staged.activeVer)}</code>)` : ''}<span>${azuT('vls.preflight_checks_build_verification', '：發版前檢查、建置驗證與 Git 操作皆以磁碟檔案為準，建議先儲存再繼續。')}</span></div>
        <button id="pf-save-recheck-btn" class="btn primary" type="button">${azuT('vls.save_recheck', '儲存並重新檢查')}</button>
      </div>`
    : '';
  const hiddenMismatchHtml = staged.hiddenMismatch
    ? `<div class="pf-unsaved-inline">${staged.editorHidden ? azuT('vls.editor_staged_hidden_diff', '編輯器暫存為「隱藏草稿」，與磁碟狀態不一致（尚未儲存）') : azuT('vls.editor_staged_as_ready_to_publish_di', '編輯器暫存為「正式待發佈」，與磁碟狀態不一致（尚未儲存）')}</div>`
    : '';

  const missingErrCheck = errChecks.find(c => c.title === 'Tracked item path missing');
  const errBannerHtml = errChecks.length
    ? `<div class="pf-error-banner">
        <strong><span>${azuT('vls.preflight', '發版前檢查')}</span> · <span>${azuT('vls.has_errors', '有錯誤項目')}</span> (${errChecks.length})</strong>
        <ul>${errChecks.map(c => `<li><b>${esc(c.title || 'Error')}</b>${c.detail ? ' — ' + esc(c.detail) : ''}</li>`).join('')}</ul>
        ${missingErrCheck ? `<div style="margin-top:8px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;"><button id="pf-prune-missing-btn" class="btn danger" type="button">${azuT('vls.remove_missing_tracked_items', '移除缺失追蹤項目')}</button><span style="font-size:11.5px;color:var(--muted);">${azuT('vls.if_these_files_were_intentionally_de', '若已刻意刪除上述檔案，可一鍵從追蹤設定移除並重新檢查。')}</span></div>` : ''}
      </div>`
    : '';

  cardsEl.innerHTML = `
    ${errBannerHtml}
    ${unsavedBannerHtml}
    <div class="${cardCls(1)}" id="pf-card-step-1" data-step="1">
      <div class="pf-card-head"${headAria(1)}>
        <div class="pf-card-title"><span>${azuT('vls.k_1_release_status_version_sync', '1. 發佈狀態與版號同步')}</span><span class="pill ${step1Ok ? 'ok' : 'warn'}">${step1Ok ? 'OK' : azuT('common.shared.pending_2', '待處理')}</span><span class="pf-card-chev" aria-hidden="true">▾</span></div>
        <div class="pf-card-actions">
          ${s.latest_hidden ? `<button id="pf-unhide-btn" class="btn" type="button">${esc(azuT('vls.unhide_to_publish', '取消隱藏、轉為正式待發佈'))}</button>` : ''}
          ${(s.has_version_json && s.version_synced === false) ? `<button id="pf-syncver-btn" class="btn" type="button">${esc(azuT('vls.sync_version_json_to', { p1: s.latest_log }, '同步 version.json 至 {p1}'))}</button>` : ''}
        </div>
      </div>
      <div class="pf-card-body">
        <div class="pf-card-desc">${verInfo} · ${verSyncTxt}<br>${hiddenTxt}${hiddenMismatchHtml}</div>
      </div>
    </div>

    <div class="${cardCls(2)}" id="pf-card-step-2" data-step="2">
      <div class="pf-card-head"${headAria(2)}>
        <div class="pf-card-title"><span>${azuT('vls.k_2_update_version_snapshot', '2. 更新版本快照')}</span><span class="pill ${step2Cls}">${step2HasErr ? azuT('vls.has_error_items', '有錯誤項目') : (step2Ok ? 'OK' : azuT('vls.outdated', '待更新'))}</span><span class="pf-card-chev" aria-hidden="true">▾</span></div>
        <div class="pf-card-actions">
          <button id="pf-changelog-btn" class="btn" type="button">${s.changelog_exists ? azuT('vls.update_changelog_md', '更新 CHANGELOG.md') : azuT('vls.generate_changelog_md', '產生 CHANGELOG.md')}</button>
          ${s.has_items ? `<button id="pf-snap-btn" class="btn ${step2Ok ? '' : 'primary'}" type="button">${step2Ok ? azuT('vls.rewrite_snapshot', '重新寫入快照') : azuT('vls.update_snapshot_now_to', '立即更新快照至') + ' ' + esc(s.latest_log || '')}</button>` : ''}
        </div>
      </div>
      <div class="pf-card-body">
        <div class="pf-card-desc">${snapDesc}</div>
      </div>
    </div>

    <div class="${cardCls(3)}" id="pf-card-step-3" data-step="3">
      <div class="pf-card-head"${headAria(3)}>
        <div class="pf-card-title"><span>${azuT('vls.k_3_build_verification_gate_optional', '3. 建置／驗證門檻（選用）')}</span><span class="pill ${step3Cls}">${!hasBuilds ? azuT('common.shared.skip', '略過') : (_pfBuildState.status === 'ok' ? azuT('vls.passed_pill', '已通過') : (_pfBuildState.status === 'error' ? azuT('common.shared.failed', '失敗') : azuT('common.shared.pending', '待執行')))}</span><span class="pf-card-chev" aria-hidden="true">▾</span></div>
        <div class="pf-card-actions">${buildBtnsHtml}</div>
      </div>
      <div class="pf-card-body">
        <div class="pf-card-desc">${buildStatusTxt}</div>
      </div>
    </div>

    <div class="${cardCls(4)}" id="pf-card-step-4" data-step="4">
      <div class="pf-card-head"${headAria(4)}>
        <div class="pf-card-title"><span>${azuT('vls.k_4_review_changes_commit', '4. 檢視變更並 Commit')}</span><span class="pill ${step4Ok ? 'ok' : 'warn'}">${step4Ok ? azuT('common.shared.clean_2', '工作區乾淨') : esc(String(s.dirty_count || 0)) + ' ' + azuT('vls.uncommitted', '筆未提交')}</span><span class="pf-card-chev" aria-hidden="true">▾</span></div>
      </div>
      <div class="pf-card-body">
        ${dirtyListHtml}
        ${s.in_git ? `
          <div style="display:flex;align-items:center;gap:8px;margin-top:6px;font-size:11.5px;color:var(--muted);">
            <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;"><input type="checkbox" id="pf-guard-chk" checked /><span>${azuT('vls.run_repo_guard_safety_check_before_c', 'Commit 前執行 Repo Guard 安全檢查')}</span></label>
          </div>
          ${s.dirty_count ? `<div style="display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-top:6px;">` + ['feat:', 'fix:', 'docs:', 'refactor:'].map(px => `<button type="button" class="btn pf-commit-prefix" data-pf-prefix="${px}" style="padding:1px 6px;font-size:10.5px;font-family:var(--font-mono);">${px}</button>`).join('') + `</div>` : ''}
          <div class="pf-commit-row">
            <input id="pf-commit-msg" type="text" value="${esc(s.suggested_commit_msg || '')}" placeholder="${azuT('vls.enter_commit_message', '輸入 Commit 訊息…')}" ${s.dirty_count ? '' : 'disabled'}>
            <button id="pf-commit-btn" class="btn primary" type="button" ${s.dirty_count ? '' : 'disabled'}>${azuT('common.shared.stage_all_commit', '全部暫存並提交')}</button>
            <button id="pf-commit-staged-btn" class="btn" type="button" style="display:${dirtyList.some(f => f.staged) ? '' : 'none'};">${esc(azuT('vls.commit_staged_only_cnt', { p1: dirtyList.filter(f => f.staged).length }, '僅提交已暫存 ({p1})'))}</button>
          </div>
        ` : '<div class="pf-card-desc">' + azuT('vls.not_a_git_repository_commit_skipped', '非 Git 儲存庫，略過 Commit') + '</div>'}
      </div>
    </div>

    <div class="${cardCls(5)}" id="pf-card-step-5" data-step="5">
      <div class="pf-card-head"${headAria(5)}>
        <div class="pf-card-title"><span>${azuT('vls.k_5_push_to_remote_branch', '5. 推送至遠端分支')}</span><span class="pill ${step5Ok ? 'ok' : 'warn'}">${s.ahead_count ? azuT('vls.to_push', { p1: s.ahead_count }, '待推送 {p1} 筆') : (s.dirty_count ? azuT('vls.commit_first_pill', '請先 Commit') : azuT('common.shared.synced', '已同步'))}</span><span class="pf-card-chev" aria-hidden="true">▾</span></div>
        <div class="pf-card-actions">
          ${s.in_git ? `<button id="pf-push-btn" class="btn primary" type="button" ${s.dirty_count ? `title="${esc(azuT('vls.uncommitted_warn_tip', '尚有未提交變更，建議先完成第 4 步'))}"` : ''}>${azuT('vls.push_to_remote', 'Push 到遠端')}</button>` : ''}
        </div>
      </div>
      <div class="pf-card-body">
        <div class="pf-card-desc">${branchTxt}${s.in_git ? ` · <span>${azuT('vls.latest_local_tag', '本機最新 Tag：')}</span><code>${esc(s.latest_local_tag || '-')}</code>` : ''}</div>
        ${draftHintHtml}
        ${s.in_git ? `
          <details class="pf-files-details" style="margin-top:6px;">
            <summary>${esc(azuT('vls.local_git_tag_mgmt', { p1: (s.local_tags || []).length }, '本機 Git Tag 管理（{p1} 筆）'))}</summary>
            <div class="pf-commit-row" style="margin-top:6px;">
              <input id="pf-tag-name" type="text" value="${esc(s.latest_log || '')}" placeholder="${azuT('vls.tag_name_e_g_v1_0_0', 'Tag 名稱（例如 v1.0.0）')}" style="max-width:160px;">
              <input id="pf-tag-msg" type="text" value="${esc(s.latest_description || ('Release ' + (s.latest_log || '')))}" placeholder="${azuT('vls.tag_annotation_message', 'Tag 註解訊息')}">
              <button id="pf-tag-create-btn" class="btn" type="button">${azuT('common.shared.create_tag', '建立 Tag')}</button>
              <button id="pf-tag-push-btn" class="btn primary" type="button">${azuT('vls.create_push', '建立並推送')}</button>
              <button id="pf-tag-del-btn" class="btn" type="button">${azuT('common.shared.delete_local_tag', '刪除本機 Tag')}</button>
            </div>
          </details>
          <details class="pf-files-details" style="margin-top:6px;" id="pf-gh-runs-details">
            <summary style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <span>${azuT('vls.recent_github_actions_runs', 'GitHub Actions 最近執行紀錄')}</span>
              <button type="button" class="btn" id="pf-gh-runs-refresh" style="padding:1px 7px;font-size:10.5px;" onclick="event.stopPropagation()">${azuT('vls.load_latest_5', '讀取最新 5 筆')}</button>
            </summary>
            <div id="pf-gh-runs-body" style="margin-top:6px;font-size:11.5px;color:var(--muted);">${azuT('vls.click_load_latest_5_to_query_remote', '點擊「讀取最新 5 筆」以透過本機')} <code>gh</code> ${azuT('vls.cli', 'CLI 查詢遠端 CI 狀態。')}</div>
            <pre id="pf-gh-run-log" class="pf-git-out" style="max-height:180px;"></pre>
          </details>
        ` : ''}
      </div>
    </div>
  `;

  const _syncStepLogOnSelect = (stepNum) => {
    if (!window.pfShowStepLog) return;
    const isStep4Pending = (stepNum === 4 && !step4Ok);
    window.pfShowStepLog(stepNum, { switchTabIfPresent: !isStep4Pending });
  };
  cardsEl.querySelectorAll('.pf-card[data-step]').forEach(card => {
    const stepNum = Number(card.dataset.step);
    const head = card.querySelector(':scope > .pf-card-head');
    if (card.classList.contains('is-collapsible') && head) {
      const toggleCard = (ev) => {
        if (ev && ev.target && ev.target.closest('button, a, input, label, select, summary')) return;
        const willCollapse = !card.classList.contains('is-collapsed');
        setPfStepCollapsed(stepNum, willCollapse, { manual: true });
        if (!willCollapse) {
          focusPreflightStep(stepNum, { scroll: true });
          _syncStepLogOnSelect(stepNum);
        }
      };
      head.onclick = toggleCard;
      head.onkeydown = (ev) => {
        if (ev.key === 'Enter' || ev.key === ' ') {
          ev.preventDefault();
          toggleCard(ev);
        }
      };
    }
    card.addEventListener('click', (ev) => {
      if (ev.target && ev.target.closest('button, a, input, label, select, summary, .pf-card-head')) return;
      focusPreflightStep(stepNum, { scroll: false });
      _syncStepLogOnSelect(stepNum);
    });
    if (head && !card.classList.contains('is-collapsible')) {
      head.addEventListener('click', (ev) => {
        if (ev.target && ev.target.closest('button, a, input, label, select, summary')) return;
        focusPreflightStep(stepNum, { scroll: false });
        _syncStepLogOnSelect(stepNum);
      });
    }
  });

  const saveRecheckBtn = document.getElementById('pf-save-recheck-btn');
  if (saveRecheckBtn) saveRecheckBtn.onclick = async () => {
    const dlg = document.getElementById('preflightModal');
    if (dlg && dlg.open) dlg.close();
    flushEditorSnapshot();
    await saveActiveLogWithDiff({
      onSaved: () => openPreflightWizard(),
    });
  };

  const unhideBtn = document.getElementById('pf-unhide-btn');
  if (unhideBtn) unhideBtn.onclick = async () => {
    setLoading(true, azuT('vls.unhiding_draft_log', '正在取消隱藏草稿'));
    try {
      const r = await api('/preflight/unhide', 'POST', { version: s.latest_log || '' });
      if (state.activeVer && s.latest_log && state.activeVer === s.latest_log) {
        const hEl = document.getElementById('det-hidden');
        if (hEl) hEl.checked = false;
        try {
          const origObj = JSON.parse(state.origDetailJson || '{}');
          if (origObj && typeof origObj === 'object') {
            delete origObj.hidden;
            state.origDetailJson = JSON.stringify(origObj, null, 2) + '\n';
          }
        } catch (_) {}
        syncLogDirty(true);
        updateLivePreview(false);
      }
      await refreshState();
      pfTermReset('OK', 'ok', 1, { switchTab: false });
      pfTermAppend(azuT('vls.ok_unhidden_and_promoted_to_pending', '[OK] 已取消隱藏，轉為正式待發佈 (') + (s.latest_log || '') + ')', 'OK', 'ok', 1);
      renderPreflightWizard(r.preflight);
      toast(azuT('vls.unhidden_ready_for_release', '已取消隱藏，轉為正式待發佈'));
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
  };

  const pruneMissingBtn = document.getElementById('pf-prune-missing-btn');
  if (pruneMissingBtn && missingErrCheck) pruneMissingBtn.onclick = async () => {
    const detailTxt = String(missingErrCheck.detail || '');
    const ok = await window.azuConfirm([azuT('vls.confirm_removing_missing_items_from', '確定從版本追蹤設定移除缺失項目'), detailTxt ? ('(' + detailTxt + ')') : '', '？'].filter(Boolean).join(' '), { danger: true });
    if (!ok) return;
    setLoading(true, azuT('vls.removing_missing_tracked_items', '正在移除缺失追蹤項目'));
    try {
      const r = await api('/preflight/prune-missing', 'POST', {});
      await refreshState();
      renderPreflightWizard(r.preflight);
      toast([azuT('vls.removed_missing_tracked_items', '已移除缺失追蹤項目'), (r.removed || []).join(', ')].filter(Boolean).join('：'));
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
  };

  const syncVerBtn = document.getElementById('pf-syncver-btn');
  if (syncVerBtn) syncVerBtn.onclick = async () => {
    setLoading(true, azuT('vls.syncing_version_json', '正在同步 version.json'));
    try {
      const r = await api('/preflight/sync-version', 'POST', { version: s.latest_log || '' });
      pfTermReset('OK', 'ok', 1, { switchTab: false });
      pfTermAppend(azuT('vls.ok_synced_version_json_to', '[OK] 已同步 version.json 至') + ' ' + (s.latest_log || ''), 'OK', 'ok', 1);
      renderPreflightWizard(r.preflight);
      toast(azuT('vls.synced_version_json_to', '已同步 version.json 至') + ' ' + (s.latest_log || ''));
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
  };

  const snapBtn = document.getElementById('pf-snap-btn');
  if (snapBtn) snapBtn.onclick = async () => {
    setLoading(true, azuT('vls.updating_version_snapshot', '正在更新版本快照'));
    try {
      const r = await api('/snapshot', 'POST', { release_tag: s.latest_log || '' });
      pfTermReset('OK', 'ok', 2, { switchTab: false });
      pfTermAppend(azuT('vls.ok_updated_version_snapshot', '[OK] 已更新版本快照') + ' ' + (s.snapshot_file || '') + ' ' + azuT('vls.to', '至') + ' ' + (s.latest_log || ''), 'OK', 'ok', 2);
      renderPreflightWizard(r.preflight || await api('/preflight'));
      toast(azuT('vls.updated_version_snapshot_to', '已更新版本快照至') + ' ' + (s.latest_log || ''));
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
  };

  const changelogBtn = document.getElementById('pf-changelog-btn');
  if (changelogBtn) changelogBtn.onclick = async () => {
    setLoading(true, azuT('vls.generating_changelog_md', '正在產生 CHANGELOG.md'));
    try {
      const r = await api('/preflight/changelog', 'POST', {});
      if (r.preflight) renderPreflightWizard(r.preflight);
      toast(r.written ? azuT('vls.updated_changelog_md_version_s', { p1: r.entries || 0 }, '已更新 CHANGELOG.md（{p1} 筆版本）') : azuT('vls.changelog_md_is_up_to_date_version_s', { p1: r.entries || 0 }, 'CHANGELOG.md 已是最新（{p1} 筆版本）'));
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
  };

  const diffScope = diffPaneWrap || cardsEl;
  const focusDiffBtn = document.getElementById('pf-focus-diff-btn');
  if (focusDiffBtn) focusDiffBtn.onclick = () => {
    if (window.setPfRightTab) window.setPfRightTab('diff');
  };
  const filesToggleBtn = document.getElementById('pf-files-toggle-btn');
  const filesSplitEl = document.getElementById('pf-files-split');
  if (filesToggleBtn && filesSplitEl) {
    filesToggleBtn.setAttribute('aria-expanded', String(!filesSplitEl.classList.contains('files-collapsed')));
    filesToggleBtn.onclick = () => {
      const collapsed = filesSplitEl.classList.toggle('files-collapsed');
      try { localStorage.setItem('azu_vls_pf_files_collapsed', collapsed ? '1' : '0'); } catch {}
      filesToggleBtn.setAttribute('aria-expanded', String(!collapsed));
      setUiText(filesToggleBtn, collapsed ? azuT('common.shared.expand_list', '展開清單') : azuT('common.shared.collapse_list', '收合清單'));
    };
  }
  const updatePfSelCount = () => {
    const checkedN = diffScope.querySelectorAll('.pf-file-chk:checked').length;
    const n = String(checkedN);
    const cntEl = document.getElementById('pf-file-sel-count');
    if (cntEl) cntEl.textContent = n;
    const leftCntEl = document.getElementById('pf-left-sel-count');
    if (leftCntEl) leftCntEl.textContent = n;
    const cBtn = document.getElementById('pf-commit-btn');
    if (cBtn && dirtyList.length > 0) {
      cBtn.textContent = checkedN === dirtyList.length
        ? azuT('common.shared.stage_all_commit', '全部暫存並提交')
        : [azuT('vls.commit_selected_only', '僅提交已勾選'), '(' + checkedN + ')'].join(' ');
    }
  };
  const setVisiblePfChecks = (nextCheckedFn) => {
    diffScope.querySelectorAll('.pf-files-list li').forEach(li => {
      if (li.style.display !== 'none') {
        const c = li.querySelector('.pf-file-chk');
        if (c) c.checked = Boolean(nextCheckedFn(c.checked));
      }
    });
    updatePfSelCount();
  };
  diffScope.querySelectorAll('.pf-file-chk').forEach(chk => { chk.onchange = updatePfSelCount; });
  const selAllBtn = document.getElementById('pf-sel-all-btn');
  if (selAllBtn) selAllBtn.onclick = () => setVisiblePfChecks(() => true);
  const selNoneBtn = document.getElementById('pf-sel-none-btn');
  if (selNoneBtn) selNoneBtn.onclick = () => setVisiblePfChecks(() => false);
  const selInvBtn = document.getElementById('pf-sel-inv-btn');
  if (selInvBtn) selInvBtn.onclick = () => setVisiblePfChecks(cur => !cur);
  diffScope.querySelectorAll('.pf-dir-chip').forEach(btn => {
    btn.onclick = () => {
      const dir = btn.dataset.dir || '';
      diffScope.querySelectorAll('.pf-files-list li').forEach(li => {
        const c = li.querySelector('.pf-file-chk');
        if (c) c.checked = (li.dataset.fileDir === dir);
      });
      updatePfSelCount();
    };
  });
  const pfFilter = document.getElementById('pf-file-filter');
  if (pfFilter) pfFilter.oninput = () => {
    const q = (pfFilter.value || '').trim().toLowerCase();
    diffScope.querySelectorAll('.pf-files-list li').forEach(li => {
      li.style.display = (!q || (li.dataset.filePath || '').includes(q)) ? 'flex' : 'none';
    });
  };
  const ghRefreshBtn = document.getElementById('pf-gh-runs-refresh');
  if (ghRefreshBtn) ghRefreshBtn.onclick = async (e) => {
    e.stopPropagation();
    const det = document.getElementById('pf-gh-runs-details');
    if (det) det.open = true;
    const bodyEl = document.getElementById('pf-gh-runs-body');
    const logEl = document.getElementById('pf-gh-run-log');
    if (logEl) { logEl.textContent = ''; logEl.style.display = 'none'; }
    if (bodyEl) bodyEl.innerHTML = '<span>' + azuT('vls.querying_github_actions', '查詢 GitHub Actions 中…') + '</span>';
    try {
      const r = await api('/preflight/gh-runs?limit=5');
      if (!r.gh_available) {
        if (bodyEl) bodyEl.textContent = r.error || azuT('vls.gh_cli_is_not_installed_locally', '本機未安裝 gh CLI。');
        return;
      }
      const runs = Array.isArray(r.runs) ? r.runs : [];
      if (!runs.length) {
        if (bodyEl) bodyEl.textContent = r.error || azuT('vls.no_recent_github_actions_runs_found', '查無近期的 GitHub Actions 執行紀錄。');
        return;
      }
      if (bodyEl) {
        bodyEl.innerHTML = `<ul class="pf-files-list">${runs.map(run => {
          const stCls = run.conclusion === 'success' ? 'ok' : (run.status !== 'completed' ? 'warn' : 'err');
          const stTxt = run.conclusion || run.status || '-';
          const isFail = run.conclusion && run.conclusion !== 'success' && run.conclusion !== 'skipped';
          return `<li style="display:flex;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid var(--border);">
            <span class="pill ${stCls}" style="flex:0 0 auto;font-size:10px;padding:1px 6px;">${esc(stTxt)}</span>
            <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${esc(run.displayTitle || '')}"><b>${esc(run.workflowName || 'Workflow')}</b> · ${esc(run.displayTitle || '')}</span>
            <span style="flex:0 0 auto;font-size:10.5px;color:var(--muted);">${esc(run.headBranch || '')}</span>
            ${isFail ? `<button type="button" class="btn pf-gh-log-btn" data-run-id="${esc(String(run.databaseId || ''))}" style="flex:0 0 auto;padding:1px 6px;font-size:10.5px;">${azuT('vls.failed_log', '失敗 Log')}</button>` : ''}
            ${run.url ? `<a class="btn" href="${esc(run.url)}" target="_blank" rel="noopener" style="flex:0 0 auto;padding:1px 6px;font-size:10.5px;text-decoration:none;">${azuT('vls.open', '開啟')}</a>` : ''}
          </li>`;
        }).join('')}</ul>`;
        bodyEl.querySelectorAll('.pf-gh-log-btn').forEach(lbtn => {
          lbtn.onclick = async () => {
            if (!logEl) return;
            logEl.style.display = 'block';
            logEl.textContent = azuT('vls.loading_failed_step_log', '載入失敗步驟 Log 中…');
            try {
              const lr = await api('/preflight/gh-run-log?run_id=' + encodeURIComponent(lbtn.dataset.runId || ''));
              logEl.textContent = lr.log || lr.error || azuT('vls.no_output', '(無輸出)');
            } catch (err) { logEl.textContent = err.message || azuT('common.shared.failed_to_load', '讀取失敗'); }
          };
        });
      }
    } catch (err) {
      if (bodyEl) bodyEl.textContent = err.message || azuT('common.shared.query_failed', '查詢失敗');
    }
  };

  let _pfActiveRawDiff = '';
  const _pfDiffCache = Object.create(null);

  const renderPfDiffHtml = _studioRenderPfDiffHtml;

  let _pfPendingPartial = null;
  const setPfPartialBtn = (info) => {
    _pfPendingPartial = info || null;
    const b = document.getElementById('pf-diff-apply-partial-btn');
    if (!b) return;
    if (_pfPendingPartial && _pfPendingPartial.count > 0) {
      b.style.display = '';
      b.textContent = [azuT('vls.apply_partial_restore', '套用局部還原'), '(' + _pfPendingPartial.count + ')'].join(' ');
    } else {
      b.style.display = 'none';
    }
  };
  const renderPfActiveDiff = (rel, payload) => {
    const box = document.getElementById('pf-diff-view');
    if (!box) return;
    const raw = (payload && payload.diff) ? String(payload.diff) : '';
    const fdiffs = (payload && Array.isArray(payload.file_diffs)) ? payload.file_diffs : [];
    const uniB = document.getElementById('pf-diff-mode-uni');
    const sbsB = document.getElementById('pf-diff-mode-sbs');
    const discB = document.getElementById('pf-diff-discard-btn');
    if (window.AzuDiffUI && typeof window.AzuDiffUI.renderFileDiffs === 'function' && fdiffs.length) {
      if (uniB) uniB.style.display = 'none';
      if (sbsB) sbsB.style.display = 'none';
      if (discB) discB.style.display = 'none';
      box.style.display = 'flex';
      box.style.flexDirection = 'column';
      box.style.padding = '0';
      box.style.overflow = 'hidden';
      window.AzuDiffUI.renderFileDiffs(box, fdiffs, {
        fillHeight: true,
        toolbarTarget: document.getElementById('pf-diff-toolbar'),
        allowRevertBlock: true,
        allowDiscard: true,
        oldLabel: azuT('common.shared.before_old', '變更前（舊）'),
        newLabel: azuT('common.shared.after_new', '變更後（新）'),
        emptyText: azuT('common.shared.no_text_diff_may_be_a_binary_fil', '此檔案無文字差異（可能為二進位檔或空白變更）。'),
        onFileChange: (pathKey, nextText, curObj) => {
          const cnt = Number((curObj && curObj._revertCount) || 0);
          setPfPartialBtn(cnt > 0 ? { path: pathKey || rel, content: nextText, count: cnt } : null);
        },
        onDiscardClick: async () => {
          await runPfDiscardFiles([rel]);
        },
      });
      return;
    }
    const pfTb = document.getElementById('pf-diff-toolbar');
    if (pfTb) pfTb.innerHTML = '';
    if (uniB) uniB.style.display = '';
    if (sbsB) sbsB.style.display = '';
    if (discB) discB.style.display = '';
    box.style.display = '';
    box.style.flexDirection = '';
    box.style.padding = '';
    box.style.overflow = '';
    box.innerHTML = renderPfDiffHtml(raw, _pfDiffMode);
    box.scrollTop = 0;
  };
  async function showPfFileDiff(rel) {
    const box = document.getElementById('pf-diff-view');
    const ttl = document.getElementById('pf-diff-title');
    if (!rel || !box) return;
    _pfActivePath = rel;
    setPfPartialBtn(null);
    if (ttl) { ttl.textContent = rel; ttl.title = rel; }
    diffScope.querySelectorAll('.pf-file-row').forEach(li => li.classList.toggle('active', li.dataset.path === rel));
    const updatePfDiffStat = (raw) => {
      const stEl = document.getElementById('pf-diff-stat');
      if (!stEl) return;
      let adds = 0, dels = 0;
      for (const ln of String(raw || '').split(/\r?\n/)) {
        if (ln.startsWith('+') && !ln.startsWith('+++ ')) adds++;
        else if (ln.startsWith('-') && !ln.startsWith('--- ')) dels++;
      }
      stEl.innerHTML = (adds || dels)
        ? `<span class="pill ok" style="padding:1px 6px;font-size:10.5px;">+${adds}</span><span class="pill err" style="padding:1px 6px;font-size:10.5px;">-${dels}</span>`
        : '';
    };
    if (Object.prototype.hasOwnProperty.call(_pfDiffCache, rel)) {
      const cached = _pfDiffCache[rel];
      _pfActiveRawDiff = (cached && cached.diff) ? cached.diff : '';
      updatePfDiffStat(_pfActiveRawDiff);
      renderPfActiveDiff(rel, cached);
      return;
    }
    const pfTbLoad = document.getElementById('pf-diff-toolbar');
    if (pfTbLoad) pfTbLoad.innerHTML = '';
    const pfStLoad = document.getElementById('pf-diff-stat');
    if (pfStLoad) pfStLoad.innerHTML = '';
    box.innerHTML = '<div class="pf-dl pf-dl-ctx">' + azuT('vls.loading_diff', '載入 Diff 中…') + '</div>';
    try {
      const r = await api('/preflight/diff?path=' + encodeURIComponent(rel));
      const payload = { diff: (r && r.diff) ? r.diff : '', file_diffs: (r && Array.isArray(r.file_diffs)) ? r.file_diffs : [] };
      _pfDiffCache[rel] = payload;
      if (_pfActivePath === rel) {
        _pfActiveRawDiff = payload.diff;
        updatePfDiffStat(_pfActiveRawDiff);
        renderPfActiveDiff(rel, payload);
      }
    } catch (err) {
      if (_pfActivePath !== rel) return;
      const pfTbErr = document.getElementById('pf-diff-toolbar');
      if (pfTbErr) pfTbErr.innerHTML = '';
      box.innerHTML = `<div class="pf-dl pf-dl-del">${esc(err.message || azuT('vls.failed_to_load_diff', '讀取 Diff 失敗'))}</div>`;
    }
  }

  diffScope.querySelectorAll('.pf-file-row').forEach(li => {
    li.onclick = () => showPfFileDiff(li.dataset.path || '');
  });
  diffScope.querySelectorAll('[data-pf-discard]').forEach(btn => {
    btn.onclick = (ev) => {
      ev.stopPropagation();
      runPfDiscardFiles([btn.dataset.pfDiscard]);
    };
  });
  diffScope.querySelectorAll('[data-pf-stage]').forEach(btn => {
    btn.onclick = async (ev) => {
      ev.stopPropagation();
      const fp = btn.dataset.pfStage || '';
      const unstage = btn.dataset.pfUnstage === '1';
      if (!fp || _pfGitOp) return;
      _pfGitOp = 'stage';
      syncPfGitControls();
      pfTermAppend(`$ git ${unstage ? 'restore --staged' : 'add'} -- ${fp}`, null, null, 4);
      try {
        const r = await api('/preflight/stage', 'POST', { path: fp, unstage });
        if (r.preflight) renderPreflightWizard(r.preflight);
      } catch (err) {
        pfTermAppend('[ERR] ' + (err.message || azuT('common.shared.stage_operation_failed', '暫存操作失敗')), azuT('common.shared.failed', '失敗'), 'err', 4);
        toast(err.message || azuT('common.shared.stage_operation_failed', '暫存操作失敗'), true);
      } finally {
        _pfGitOp = '';
        syncPfGitControls();
      }
    };
  });
  cardsEl.querySelectorAll('[data-pf-prefix]').forEach(btn => {
    btn.onclick = () => {
      const inp = document.getElementById('pf-commit-msg');
      if (!inp || inp.disabled) return;
      const px = btn.dataset.pfPrefix || '';
      const cur = inp.value.replace(/^(?:feat|fix|docs|refactor|chore|style|test):\s*/i, '');
      inp.value = px + ' ' + cur;
      inp.focus();
    };
  });
  const commitStagedBtn = document.getElementById('pf-commit-staged-btn');
  if (commitStagedBtn) commitStagedBtn.onclick = async () => {
    if (_pfGitOp) return;
    if (state.dirty && !(await window.azuConfirm(azuT('vls.the_editor_has_unsaved_changes_that', '編輯器尚有未儲存變更，這些修改不會包含在本次操作中。確定仍要繼續嗎？')))) return;
    const msg = (document.getElementById('pf-commit-msg')?.value || '').trim();
    if (!msg) { toast(azuT('common.shared.please_enter_a_commit_message', '請輸入 Commit 訊息'), true); return; }
    _pfGitOp = 'commit';
    syncPfGitControls();
    pfTermReset(azuT('vls.committing', 'Commit 中'), 'warn', 4);
    const guardEnabled = !!(document.getElementById('pf-guard-chk')?.checked);
    pfTermAppend('$ git commit -m ' + JSON.stringify(msg) + ' (staged only)', null, null, 4);
    setLoading(true, azuT('vls.committing_staged_files', '正在提交已暫存檔案'));
    try {
      const r = await api('/preflight/commit', 'POST', { message: msg, staged_only: true, run_guard: guardEnabled });
      if (r.preflight) renderPreflightWizard(r.preflight);
      pfTermAppend([r.stdout, r.stderr].filter(Boolean).join('\n') || (r.ok ? azuT('vls.commit_done', 'Commit 完成') : azuT('common.shared.commit_failed', 'Commit 失敗')), r.ok ? 'OK' : azuT('common.shared.failed', '失敗'), r.ok ? 'ok' : 'err', 4);
      toast(r.ok ? azuT('vls.committed', { p1: r.commit_hash || '' }, '已完成 Commit {p1}') : azuT('common.shared.commit_failed', 'Commit 失敗'), !r.ok);
    } catch (err) { toast(err.message, true); }
    finally {
      _pfGitOp = '';
      syncPfGitControls();
      setLoading(false);
    }
  };

  const uniBtn = document.getElementById('pf-diff-mode-uni');
  const sbsBtn = document.getElementById('pf-diff-mode-sbs');
  const syncDiffModeBtns = () => {
    if (uniBtn) uniBtn.classList.toggle('primary', _pfDiffMode === 'unified');
    if (sbsBtn) sbsBtn.classList.toggle('primary', _pfDiffMode === 'sbs');
    const box = document.getElementById('pf-diff-view');
    if (box && _pfActivePath) box.innerHTML = renderPfDiffHtml(_pfActiveRawDiff, _pfDiffMode);
  };
  if (uniBtn) uniBtn.onclick = () => { _pfDiffMode = 'unified'; syncDiffModeBtns(); };
  if (sbsBtn) sbsBtn.onclick = () => { _pfDiffMode = 'sbs'; syncDiffModeBtns(); };

  const stepVisibleFile = (delta) => {
    const visible = Array.from(diffScope.querySelectorAll('.pf-file-row')).filter(li => li.style.display !== 'none');
    if (!visible.length) return;
    const curIdx = Math.max(0, visible.findIndex(li => li.dataset.path === _pfActivePath));
    const next = visible[(curIdx + delta + visible.length) % visible.length];
    if (next) {
      if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(null, next, { align: 'nearest', padTop: 6, padBottom: 6, instant: true, sync: true });
      else if (next.scrollIntoView) next.scrollIntoView({ block: 'nearest' });
      showPfFileDiff(next.dataset.path || '');
    }
  };
  const prevBtn = document.getElementById('pf-diff-prev-btn');
  const nextBtn = document.getElementById('pf-diff-next-btn');
  if (prevBtn) prevBtn.onclick = () => stepVisibleFile(-1);
  if (nextBtn) nextBtn.onclick = () => stepVisibleFile(1);

  const runPfDiscardFiles = async (paths) => {
    const clean = (paths || []).filter(Boolean);
    if (!clean.length) { toast(azuT('vls.select_at_least_one_file_to_discard', '請先選擇要捨棄變更的檔案'), true); return; }
    if (_pfGitOp) return;
    const msg = clean.length === 1
      ? [azuT('vls.discard_uncommitted_changes_in_this', '確定捨棄此檔案的未提交變更嗎？（系統會先自動備份至 .azu-backups/vls_discard/）'), clean[0]].join('\n')
      : [azuT('vls.batch_discard_selected', '確定批次捨棄已勾選的') + ' ' + clean.length + ' ' + azuT('vls.file_s_with_uncommitted_changes_auto', '個檔案未提交變更嗎？（系統會先自動備份至 .azu-backups/vls_discard/）'), ...clean.slice(0, 8), clean.length > 8 ? '…' : ''].filter(Boolean).join('\n');
    if (!(await window.azuConfirm(msg))) return;
    _pfGitOp = 'discard';
    syncPfGitControls();
    pfTermAppend('$ git checkout HEAD -- (' + clean.length + ' file(s))', null, null, 4);
    setLoading(true, azuT('vls.backing_up_and_discarding_changes', '正在備份並捨棄變更'));
    try {
      const r = await api('/preflight/discard', 'POST', { paths: clean });
      clean.forEach(p => { delete _pfDiffCache[p]; });
      if (clean.includes(_pfActivePath)) _pfActivePath = '';
      if (r.backups && r.backups.length) {
        pfTermAppend(azuT('vls.backed_up_to', '已備份至:') + ' ' + r.backups.slice(0, 5).join(', ') + (r.backups.length > 5 ? ' …' : ''), 'OK', 'ok', 4);
      } else {
        pfTermAppend(azuT('vls.discarded', '已捨棄') + ' ' + (r.count || clean.length) + ' ' + azuT('vls.changed_file_s', '個檔案變更'), 'OK', 'ok', 4);
      }
      toast(azuT('vls.backed_up_discarded', '已備份並捨棄') + ' ' + (r.count || clean.length) + ' ' + azuT('vls.changed_file_s', '個檔案變更'));
      if (r.preflight) renderPreflightWizard(r.preflight);
    } catch (err) {
      pfTermAppend('[ERR] ' + (err.message || azuT('vls.failed_to_discard_changes', '捨棄變更失敗')), azuT('common.shared.failed', '失敗'), 'err', 4);
      toast(err.message || azuT('vls.failed_to_discard_changes', '捨棄變更失敗'), true);
    } finally {
      _pfGitOp = '';
      syncPfGitControls();
      setLoading(false);
    }
  };
  const applyPartialBtn = document.getElementById('pf-diff-apply-partial-btn');
  if (applyPartialBtn) applyPartialBtn.onclick = async () => {
    if (!_pfPendingPartial || _pfGitOp) return;
    const target = _pfPendingPartial;
    _pfGitOp = 'partial_revert';
    syncPfGitControls();
    pfTermAppend('$ partial revert (' + target.count + ' block(s)) -- ' + target.path, null, null, 4);
    setLoading(true, azuT('vls.applying_partial_block_revert', '正在套用局部區塊還原'));
    try {
      const r = await api('/preflight/apply-file-text', 'POST', { path: target.path, content: target.content });
      setPfPartialBtn(null);
      delete _pfDiffCache[target.path];
      if (r.backup_rel) pfTermAppend(azuT('vls.backed_up_to', '已備份至:') + ' ' + r.backup_rel, 'OK', 'ok', 4);
      toast(azuT('vls.backed_up_and_applied_partial_hunk_r', '已備份並套用局部區塊還原'));
      if (r.preflight) renderPreflightWizard(r.preflight);
    } catch (err) {
      pfTermAppend('[ERR] ' + (err.message || azuT('vls.failed_to_apply_partial_restore', '套用局部還原失敗')), azuT('common.shared.failed', '失敗'), 'err', 4);
      toast(err.message || azuT('vls.failed_to_apply_partial_restore', '套用局部還原失敗'), true);
    } finally {
      _pfGitOp = '';
      syncPfGitControls();
      setLoading(false);
    }
  };
  const discActiveBtn = document.getElementById('pf-diff-discard-btn');
  if (discActiveBtn) discActiveBtn.onclick = () => runPfDiscardFiles(_pfActivePath ? [_pfActivePath] : []);
  const discSelBtn = document.getElementById('pf-discard-sel-btn');
  if (discSelBtn) discSelBtn.onclick = () => {
    const sel = Array.from(diffScope.querySelectorAll('.pf-file-chk:checked')).map(el => el.value).filter(Boolean);
    runPfDiscardFiles(sel);
  };
  const expBtn = document.getElementById('pf-diff-expand-btn');
  const diffPane = document.getElementById('pf-diff-pane');
  const syncPfExpBtn = (expanded) => {
    if (!expBtn) return;
    const lbl = expanded ? azuT('vls.restore_split_view', '還原分欄') : azuT('common.shared.expand_view', '放大檢視');
    expBtn.title = lbl;
    expBtn.setAttribute('aria-label', lbl);
    expBtn.innerHTML = `<span data-svg="${expanded ? 'textareaCollapse' : 'textareaExpand'}"></span>`;
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(expBtn);
  };
  if (expBtn && diffPane) {
    syncPfExpBtn(diffPane.classList.contains('is-expanded'));
    expBtn.onclick = () => {
      const expanded = diffPane.classList.toggle('is-expanded');
      syncPfExpBtn(expanded);
    };
  }
  const pfDlg = document.getElementById('preflightModal');
  if (pfDlg && !pfDlg.dataset.azuResizeBound && typeof window.azuPersistModalSize === 'function') {
    pfDlg.dataset.azuResizeBound = '1';
    window.azuPersistModalSize(pfDlg, 'azu_modal_size_vls_pf_dialog', () => pfDlg.open);
  }
  if (pfDlg && diffPane && expBtn) {
    pfDlg.oncancel = (ev) => {
      if (diffPane.classList.contains('is-expanded')) {
        ev.preventDefault();
        diffPane.classList.remove('is-expanded');
        syncPfExpBtn(false);
      }
    };
    pfDlg.onkeydown = (ev) => {
      const tag = (ev.target && ev.target.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
      if (ev.key === 'ArrowDown') { ev.preventDefault(); stepVisibleFile(1); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); stepVisibleFile(-1); }
    };
  }
  if (uniBtn) uniBtn.classList.toggle('primary', _pfDiffMode === 'unified');
  if (sbsBtn) sbsBtn.classList.toggle('primary', _pfDiffMode === 'sbs');
  if (dirtyList.length) {
    const preserved = _pfActivePath && dirtyList.some(f => String(f.path || '') === _pfActivePath);
    const initPath = preserved ? _pfActivePath : String(dirtyList[0].path || '');
    if (initPath) showPfFileDiff(initPath);
  } else {
    _pfActivePath = '';
  }

  cardsEl.querySelectorAll('.pf-run-build-btn').forEach(btn => {
    btn.onclick = async () => {
      const aid = btn.dataset.actionId || '';
      await runPreflightBuildLive(aid, btn.textContent);
    };
  });

  const commitBtn = document.getElementById('pf-commit-btn');
  if (commitBtn) commitBtn.onclick = async () => {
    if (_pfGitOp) return;
    if (state.dirty && !(await window.azuConfirm(azuT('vls.the_editor_has_unsaved_changes_that', '編輯器尚有未儲存變更，這些修改不會包含在本次操作中。確定仍要繼續嗎？')))) return;
    const msg = (document.getElementById('pf-commit-msg')?.value || '').trim();
    if (!msg) { toast(azuT('common.shared.please_enter_a_commit_message', '請輸入 Commit 訊息'), true); return; }
    _pfGitOp = 'commit';
    syncPfGitControls();
    pfTermReset(azuT('vls.committing', 'Commit 中'), 'warn', 4);
    const selectedPaths = Array.from(diffScope.querySelectorAll('.pf-file-chk:checked')).map(el => el.value).filter(Boolean);
    const guardEnabled = !!(document.getElementById('pf-guard-chk')?.checked);
    if (dirtyList.length > 0 && !selectedPaths.length) {
      _pfGitOp = '';
      syncPfGitControls();
      toast(azuT('vls.select_at_least_one_file_to_commit', '請至少勾選一個要提交的檔案'), true);
      return;
    }
    pfTermAppend('$ git add (' + (selectedPaths.length || 'all') + ' file(s)) && git commit -m ' + JSON.stringify(msg), null, null, 4);
    setLoading(true, azuT('vls.staging_and_committing', '正在暫存並 Commit'));
    try {
      const allChecked = dirtyList.length > 0 && selectedPaths.length === dirtyList.length;
      const r = await api('/preflight/commit', 'POST', { message: msg, paths: (selectedPaths.length && !allChecked) ? selectedPaths : null, run_guard: guardEnabled });
      pfTermAppend([r.stdout, r.stderr].filter(Boolean).join('\n') || (r.ok ? azuT('vls.commit_done', 'Commit 完成') : azuT('common.shared.commit_failed', 'Commit 失敗')), r.ok ? 'OK' : azuT('common.shared.failed', '失敗'), r.ok ? 'ok' : 'err', 4);
      if (r.preflight) renderPreflightWizard(r.preflight);
      toast(r.ok ? azuT('vls.committed', { p1: r.commit_hash || '' }, '已完成 Commit {p1}') : azuT('common.shared.commit_failed', 'Commit 失敗'), !r.ok);
    } catch (err) { toast(err.message, true); }
    finally {
      _pfGitOp = '';
      syncPfGitControls();
      setLoading(false);
    }
  };

  const pushBtn = document.getElementById('pf-push-btn');
  if (pushBtn) pushBtn.onclick = async () => {
    if (_pfGitOp) return;
    if (state.dirty && !(await window.azuConfirm(azuT('vls.the_editor_has_unsaved_changes_that', '編輯器尚有未儲存變更，這些修改不會包含在本次操作中。確定仍要繼續嗎？')))) return;
    const targetBranch = s.branch || 'main';
    const targetRemote = s.upstream || ('origin/' + targetBranch);
    if (s.dirty_count > 0 && !(await window.azuConfirm(azuT('vls.there_are_still_uncommitted_files_pu', '目前仍有未提交檔案，確定仍要直接推送目前分支到遠端嗎？')))) return;
    if (s.dirty_count === 0 && !(await window.azuConfirm(azuT('vls.push_the_current_branch_to_remote', '確定要將目前分支推送至遠端？')))) return;
    _pfGitOp = 'push';
    syncPfGitControls();
    pfTermReset(azuT('vls.pushing', 'Push 中'), 'warn', 5);
    pfTermAppend(`$ git push (${targetBranch} -> ${targetRemote})`, null, null, 5);
    setLoading(true, azuT('vls.pushing_to_remote_branch', '正在推送至遠端分支'));
    try {
      const r = await api('/preflight/push', 'POST', {});
      pfTermAppend([r.stdout, r.stderr].filter(Boolean).join('\n') || (r.ok ? azuT('vls.push_done', 'Push 完成') : azuT('common.shared.push_failed', 'Push 失敗')), r.ok ? 'OK' : azuT('common.shared.failed', '失敗'), r.ok ? 'ok' : 'err', 5);
      if (r.preflight) renderPreflightWizard(r.preflight);
      await refreshState();
      toast(r.ok ? azuT('vls.pushed_to', { p1: r.upstream || targetRemote }, '已推送至 {p1}') : azuT('common.shared.push_failed', 'Push 失敗'), !r.ok);
    } catch (err) { toast(err.message, true); }
    finally {
      _pfGitOp = '';
      syncPfGitControls();
      setLoading(false);
    }
  };
  const _runTagCreate = async (pushTag) => {
    const tag = (document.getElementById('pf-tag-name')?.value || '').trim();
    const msg = (document.getElementById('pf-tag-msg')?.value || '').trim();
    if (!tag) { toast(azuT('common.shared.please_enter_a_tag_name', '請輸入 Tag 名稱'), true); return; }
    if (pushTag && !(await window.azuConfirm(azuT('vls.create_and_push_git_tag_to_remote', { p1: tag }, '確定建立並推送 Git Tag {p1} 至遠端？')))) return;
    setLoading(true, pushTag ? azuT('vls.creating_and_pushing_tag', '正在建立並推送 Tag') : azuT('vls.creating_local_tag', '正在建立本機 Tag'));
    try {
      const r = await api('/preflight/tag/create', 'POST', { tag, message: msg, push: !!pushTag });
      if (r.preflight) renderPreflightWizard(r.preflight);
      toast(r.ok ? (pushTag ? azuT('vls.created_pushed_tag', { p1: tag }, '已建立並推送 Tag {p1}') : azuT('vls.created_local_tag', { p1: tag }, '已建立本機 Tag {p1}')) : (r.stderr || azuT('common.shared.failed_to_create_tag', '建立 Tag 失敗')), !r.ok);
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
  };
  const tagCreateBtn = document.getElementById('pf-tag-create-btn');
  if (tagCreateBtn) tagCreateBtn.onclick = () => _runTagCreate(false);
  const tagPushBtn = document.getElementById('pf-tag-push-btn');
  if (tagPushBtn) tagPushBtn.onclick = () => _runTagCreate(true);
  const tagDelBtn = document.getElementById('pf-tag-del-btn');
  if (tagDelBtn) tagDelBtn.onclick = async () => {
    const tag = (document.getElementById('pf-tag-name')?.value || '').trim();
    if (!tag) { toast(azuT('vls.please_enter_the_tag_name_to_delete', '請輸入要刪除的 Tag 名稱'), true); return; }
    if (!(await window.azuConfirm(azuT('vls.delete_local_git_tag', { p1: tag }, '確定刪除本機 Git Tag {p1}？')))) return;
    setLoading(true, azuT('vls.deleting_local_tag', '正在刪除本機 Tag'));
    try {
      const r = await api('/preflight/tag/delete', 'POST', { tag, remote: false });
      if (r.preflight) renderPreflightWizard(r.preflight);
      toast(r.ok ? azuT('vls.deleted_local_tag', { p1: tag }, '已刪除本機 Tag {p1}') : (r.stderr || azuT('vls.failed_to_delete_tag', '刪除 Tag 失敗')), !r.ok);
    } catch (err) { toast(err.message, true); }
    finally { setLoading(false); }
  };

  const quickPrBtn = document.getElementById('pf-quick-pr-btn');
  if (quickPrBtn) {
    const curBr = String(s.branch || '').trim();
    const isNonMain = Boolean(s.in_git && curBr && !/^(main|master)$/i.test(curBr));
    const inHub = (() => { try { return Boolean(window.parent && window.parent !== window); } catch { return false; } })();
    quickPrBtn.style.display = (isNonMain && inHub) ? '' : 'none';
    if (isNonMain && inHub) {
      quickPrBtn.classList.toggle('primary', Boolean(step5Ok));
      quickPrBtn.title = step5Ok
        ? azuT('vls.open_branch_in_git_workbench_with_qu', { p1: curBr }, '將目前分支 {p1} 切換至 Git 工作台並開啟快速 PR 與合併精靈')
        : azuT('vls.commit_and_push_first_before_creatin', '建議先完成 Commit 與 Push 後再建立 PR（點擊仍可前往快速 PR 精靈）');
      quickPrBtn.onclick = () => {
        const dlg = document.getElementById('preflightModal');
        if (dlg && dlg.open) dlg.close();
        const verTag = String(s.latest_log || state.activeVer || '').trim();
        const desc = String(s.latest_description || '').trim();
        const prTitle = verTag ? (desc ? `${verTag}: ${desc}` : `Release ${verTag}`) : '';
        try {
          window.parent.postMessage({
            type: 'azu-release-handoff',
            tool: 'git-workbench',
            payload: {
              targetDir: state.root || '',
              action: 'quick-pr',
              version: verTag,
              tagName: verTag,
              headBranch: curBr,
              prTitle,
              commitMsg: s.suggested_commit_msg || '',
            },
          }, '*');
        } catch (_) {}
      };
    }
  }

  syncPfGitControls();
  if (window.azuInitSplitters) window.azuInitSplitters();
  const pfDlgEl = document.getElementById('preflightModal');
  if (pfDlgEl && window.azuApplyI18n) window.azuApplyI18n(pfDlgEl);
  if (!(opts && opts.initialOpen)) {
    cardsEl.scrollTop = prevScrollTop;
  }
  if (shouldScroll && targetFocusStep) {
    scrollPfCardIntoView(targetFocusStep, { instant: Boolean(opts && opts.initialOpen) });
  }
}
window.addEventListener('message', (ev) => {
  const d = ev && ev.data;
  if (d && d.type === 'azu-registry-changed') loadManagedProjects().catch(() => {});
});
window.addEventListener('azu:langchange', () => {
  const pfDlgEl = document.getElementById('preflightModal');
  if (pfDlgEl && pfDlgEl.open && _lastPreflight) renderPreflightWizard(_lastPreflight);
});

(function _azuUpgradeVlsSelects() {
  const apply = () => {
    if (typeof window.azuUpgradeSelectToPicker !== 'function') return;
    window.azuUpgradeSelectToPicker('project-select', { minWidth: '170px', maxWidth: '260px', triggerIcon: 'folder', popClass: 'is-repo-picker' });
    window.azuUpgradeSelectToPicker('path-picker', { compact: true, minWidth: '110px', maxWidth: '170px', align: 'right' });
    window.azuUpgradeSelectToPicker('det-preset-sel', { compact: true, minWidth: '150px', maxWidth: '240px' });
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', apply, { once: true });
  } else {
    apply();
  }
})();
