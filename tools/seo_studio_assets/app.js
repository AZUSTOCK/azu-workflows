(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);

  const REASON_LABELS = {
    hidden: '已隱藏',
    lock_hidden: '隱藏鎖',
    required_key: '需解鎖金鑰',
    sensitive: '敏感內容',
    wip: 'WIP 施工中',
    projects_disabled: '停用專案頁',
    articles_disabled: '停用文章頁',
    category_excluded: '分類排除',
    manual_include: '手動收錄',
    manual_exclude: '手動排除',
    noindex: '頁面宣告 noindex',
    special_html: '系統驗證／404 頁',
  };

  const state = {
    targetDir: '',
    mode: 'azustock_site',
    configRel: 'tools/config/site_config.json',
    digest: '',
    siteUrl: '',
    savedSiteUrl: '',
    seo: null,
    savedSeoJson: '',
    tree: [],
    categories: [],
    mediaTypes: [],
    mediaFiles: [],
    mediaFolders: [],
    publishRoots: [],
    outputRel: '',
    fileExists: { config: true, sitemap: true, robots: true },
    effectiveLockRules: [],
    lockRuleHits: [],
    lockRulesSource: 'default',
    availableFields: [],
    availableFieldMeta: [],
    activeLockRuleFilter: null,
    seoAudit: { issues: [], total: 0, warn_count: 0, info_count: 0 },
    backups: [],
    preview: { sitemap_xml: '', robots_txt: '', config_diff: '', sitemap_diff: '', robots_diff: '', stats: {} },
    openProjects: new Set(),
    activeTab: 'sitemap',
    previewTimer: null,
    previewSeq: 0,
    saving: false,
  };

  const esc = (str) => window.azuEsc(str);
  const toast = (msg, isErr = false) => window.azuToast(msg, Boolean(isErr));
  const confirmDialog = (title, message, extraOpts) =>
    window.azuConfirm(message, Object.assign({ title }, extraOpts || {}));

  function mediaLabel(type) {
    const found = state.mediaTypes.find((t) => t.id === type);
    return found ? found.label : type;
  }

  function apiPost(endpoint, payload = {}) {
    const body = state.targetDir ? Object.assign({}, payload, { target_dir: state.targetDir }) : payload;
    return window.azuFetch(`/api/seo-studio/${endpoint}`, { method: 'POST', body, label: false, silent: true });
  }

  function canonicalSeoJson(seoObj) {
    return JSON.stringify(seoObj || {});
  }

  function isDirty() {
    if (canonicalSeoJson(state.seo) !== state.savedSeoJson) return true;
    if (state.mode === 'generic_static' && (state.siteUrl || '') !== (state.savedSiteUrl || '')) return true;
    return false;
  }

  let _applyingSeoHistory = false;
  const seoHistory = (window.AzuHistory && typeof window.AzuHistory.create === 'function')
    ? window.AzuHistory.create({
        limit: 50,
        debounceMs: 250,
        onApply(snap) {
          if (!snap) return;
          _applyingSeoHistory = true;
          state.seo = JSON.parse(JSON.stringify(snap));
          renderAll();
          if (state.previewTimer) clearTimeout(state.previewTimer);
          state.previewTimer = setTimeout(runPreview, 120);
          _applyingSeoHistory = false;
        },
        onChange(info) {
          syncHistoryButtons(info);
        },
      })
    : null;

  function syncHistoryButtons(info) {
    const undoBtn = $('btn-undo');
    const redoBtn = $('btn-redo');
    const canUndo = Boolean(info ? info.canUndo : (seoHistory && seoHistory.canUndo && seoHistory.canUndo()));
    const canRedo = Boolean(info ? info.canRedo : (seoHistory && seoHistory.canRedo && seoHistory.canRedo()));
    if (undoBtn) undoBtn.disabled = !canUndo || state.saving;
    if (redoBtn) redoBtn.disabled = !canRedo || state.saving;
  }

  function getMissingOutputFiles() {
    const fe = state.fileExists || { config: true, sitemap: true, robots: true };
    const prefix = state.outputRel ? `${state.outputRel}/` : '';
    const missing = [];
    if (!fe.sitemap) missing.push(`${prefix}sitemap.xml`);
    if (!fe.robots) missing.push(`${prefix}robots.txt`);
    if (!fe.config) missing.push(state.configRel || '.azu-seo.json');
    return missing;
  }

  function updateDirtyUI() {
    const dirty = isDirty();
    const missing = getMissingOutputFiles();
    const needsCreate = missing.length > 0;
    const hasDiskDrift = Boolean(
      state.preview && (state.preview.sitemap_diff || state.preview.robots_diff || state.preview.config_diff)
    );
    const badge = $('dirty-badge');
    if (badge) {
      let badgeText = '已同步';
      let cls = 'is-synced';
      if (dirty) {
        badgeText = '未儲存';
        cls = 'is-dirty';
      } else if (needsCreate) {
        badgeText = '尚未建立';
        cls = 'is-dirty';
      } else if (hasDiskDrift) {
        badgeText = '待重產';
        cls = 'is-pending';
      }
      badge.textContent = badgeText;
      badge.classList.toggle('is-dirty', cls === 'is-dirty');
      badge.classList.toggle('is-pending', cls === 'is-pending');
      badge.classList.toggle('is-synced', cls === 'is-synced');
    }
    const banner = $('init-banner');
    const bannerText = $('init-banner-text');
    if (banner && bannerText) {
      if (needsCreate) {
        bannerText.textContent = `尚未建立 ${missing.join('、')} — 請確認上方網站設定與範本，按右上角「建立並儲存」即可預覽 Diff 並一鍵建立。`;
        banner.hidden = false;
      } else {
        banner.hidden = true;
      }
    }
    const inpUrl = $('inp-site-url');
    const urlWarn = $('site-url-warn');
    const isExampleUrl = state.mode === 'generic_static' && (!state.siteUrl || /^https?:\/\/example\.com\b/i.test(state.siteUrl));
    if (inpUrl) inpUrl.classList.toggle('input-warn', isExampleUrl);
    if (urlWarn) urlWarn.hidden = !isExampleUrl;

    const discardBtn = $('btn-discard');
    if (discardBtn) discardBtn.disabled = !dirty || state.saving;
    const saveOnly = $('btn-save-only');
    if (saveOnly) saveOnly.disabled = (!dirty && state.fileExists.config) || state.saving;
    const saveGen = $('btn-save-gen');
    if (saveGen) {
      saveGen.disabled = state.saving;
      saveGen.textContent = needsCreate ? '✓ 建立並儲存' : '✓ 儲存';
    }
    syncHistoryButtons();
  }

  function applyEvaluationPayload(data) {
    state.seo = data.seo;
    state.tree = data.tree || [];
    state.categories = data.categories || [];
    state.mediaTypes = data.media_types || [];
    state.mediaFiles = data.media_files || [];
    state.mediaFolders = data.media_folders || [];
    if (Array.isArray(data.publish_roots)) state.publishRoots = data.publish_roots;
    if (typeof data.output_rel === 'string') state.outputRel = data.output_rel;
    if (data.file_exists && typeof data.file_exists === 'object') state.fileExists = Object.assign({ config: true, sitemap: true, robots: true }, data.file_exists);
    if (Array.isArray(data.effective_lock_rules)) state.effectiveLockRules = data.effective_lock_rules;
    state.lockRuleHits = Array.isArray(data.lock_rule_hits) ? data.lock_rule_hits : [];
    state.lockRulesSource = data.lock_rules_source || 'default';
    state.availableFields = Array.isArray(data.available_fields) ? data.available_fields : [];
    state.availableFieldMeta = Array.isArray(data.available_field_meta) && data.available_field_meta.length
      ? data.available_field_meta
      : state.availableFields.map((name) => ({ name, type: 'str', count: 1, category: 'custom' }));
    if (state.activeLockRuleFilter !== null && state.activeLockRuleFilter >= state.effectiveLockRules.length) {
      state.activeLockRuleFilter = null;
    }
    state.seoAudit = data.seo_audit || { issues: [], total: 0, warn_count: 0, info_count: 0 };
    state.preview = data.preview || state.preview;
  }

  function schedulePreview() {
    updateDirtyUI();
    if (!_applyingSeoHistory && seoHistory) {
      seoHistory.schedulePush(() => state.seo, '編輯 SEO 設定');
    }
    if (state.previewTimer) clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(runPreview, 180);
  }

  async function runPreview() {
    state.previewTimer = null;
    const seq = ++state.previewSeq;
    try {
      const data = await apiPost('preview', {
        seo: state.seo,
        site_url: state.mode === 'generic_static' ? state.siteUrl : '',
      });
      if (seq !== state.previewSeq) return;
      applyEvaluationPayload(data);
      renderAll({ skipFormSync: true });
      if ($('inp-test-path').value.trim()) {
        runPathTest();
      }
    } catch (err) {
      if (seq !== state.previewSeq) return;
      toast(`即時預覽失敗：${err.message}`, true);
    }
  }

  function syncModeUI() {
    const isGeneric = state.mode === 'generic_static';
    const modePill = $('mode-pill');
    if (modePill) {
      modePill.textContent = isGeneric ? '通用靜態網站模式' : 'Azustock 站台模式';
      modePill.classList.toggle('is-generic', isGeneric);
      modePill.classList.toggle('is-azustock', !isGeneric);
    }
    const rowUrl = $('row-site-url');
    if (rowUrl) rowUrl.hidden = !isGeneric;
    const inpUrl = $('inp-site-url');
    if (inpUrl && document.activeElement !== inpUrl) {
      inpUrl.value = state.siteUrl || '';
    }
    document.querySelectorAll('[data-azu-only="1"]').forEach((el) => {
      el.hidden = isGeneric;
    });
    document.querySelectorAll('[data-generic-only="1"]').forEach((el) => {
      el.hidden = !isGeneric;
    });
    const treeTitle = $('tree-card-title');
    if (treeTitle) {
      treeTitle.textContent = isGeneric ? '④ 靜態 HTML 頁面索引清單' : '④ 專案與文章索引清單';
    }
    const inspectorLink = $('link-seo-inspector');
    if (inspectorLink) {
      inspectorLink.href = state.targetDir
        ? `/seo-inspector?target_dir=${encodeURIComponent(state.targetDir)}`
        : '/seo-inspector';
    }
    const targetInput = $('targetDir');
    if (targetInput && state.targetDir && document.activeElement !== targetInput) {
      targetInput.value = state.targetDir;
    }
    syncLockRuleAddUI();
  }

  function applyStatePayload(data, { preserveOpen = false } = {}) {
    if (data.mode) state.mode = data.mode;
    if (data.target_dir) state.targetDir = data.target_dir;
    if (data.config_rel) state.configRel = data.config_rel;
    if (data.digest) state.digest = data.digest;
    state.siteUrl = data.site_url || '';
    state.savedSiteUrl = state.siteUrl;
    applyEvaluationPayload(data);
    state.savedSeoJson = canonicalSeoJson(data.seo);
    if (seoHistory) seoHistory.reset(state.seo, '已同步');
    state.backups = data.backups || [];
    if (!preserveOpen) {
      state.openProjects.clear();
      state.tree.slice(0, 2).forEach((p) => state.openProjects.add(p.id));
    }
    syncModeUI();
    renderAll();
  }

  function renderPublishRootSelect() {
    const sel = $('sel-publish-root');
    if (!sel) return;
    const cur = (state.seo && state.seo.sitemap && state.seo.sitemap.publish_root) || '';
    const roots = state.publishRoots && state.publishRoots.length
      ? state.publishRoots
      : [{ path: '', label: '專案根目錄 (.)', html_count: 0 }];
    const opts = roots.map((r) => {
      const cnt = typeof r.html_count === 'number' ? ` (${r.html_count} 頁)` : '';
      return `<option value="${esc(r.path)}">${esc(r.label)}${esc(cnt)}</option>`;
    });
    if (cur && !roots.some((r) => r.path === cur)) {
      opts.push(`<option value="${esc(cur)}">${esc(cur)}/</option>`);
    }
    sel.innerHTML = opts.join('');
    sel.value = cur;
  }

  function renderGlobalInputs() {
    const sm = state.seo.sitemap;
    const rb = state.seo.robots;
    $('sel-url-mode').value = sm.url_mode || 'spa';
    $('chk-include-wip').checked = Boolean(sm.include_wip);
    $('chk-include-projects').checked = Boolean(sm.include_projects);
    if ($('chk-include-articles')) $('chk-include-articles').checked = sm.include_articles !== false;
    renderPublishRootSelect();
    if ($('sel-generic-url-style')) $('sel-generic-url-style').value = sm.generic_url_style || 'html';
    if ($('sel-lastmod-source')) $('sel-lastmod-source').value = sm.lastmod_source || 'auto';
    if ($('chk-exclude-special')) $('chk-exclude-special').checked = sm.exclude_special_html !== false;
    $('chk-block-ai').checked = Boolean(rb.block_ai_crawlers);
    $('chk-block-api').checked = Boolean(rb.block_api_share_pages);
    if ($('chk-block-source')) $('chk-block-source').checked = Boolean(rb.block_source_files);
  }

  const LOCK_RULE_UI = {
    path_glob: {
      showKey: true,
      showVal: false,
      keyPh: '例如 /private/* 或 *.draft.html',
      hint: '支援 * 萬用字元，例如 /private/* 會強制排除該資料夾下所有頁面。',
    },
    meta_noindex: {
      showKey: false,
      showVal: false,
      keyPh: '',
      hint: '自動偵測網頁內建的 noindex 標籤，無需輸入條件，直接點「加入」即可。',
    },
    meta_match: {
      showKey: true,
      showVal: true,
      keyPh: 'Meta 名稱（如 visibility）',
      valPh: '內容包含（留空＝有此標籤即排除）',
      hint: '比對網頁中的 <meta name="名稱" content="值">；右側留空表示只要有該標籤就排除。',
    },
    field_truthy: {
      showKey: true,
      showVal: false,
      keyPh: '輸入欄位名稱（可從專案欄位清單選取）',
      hint: '當資料中的指定欄位為勾選（true）或非空值時，強制排除該項目。',
    },
    field_equals: {
      showKey: true,
      showVal: true,
      keyPh: '輸入欄位名稱（可從專案欄位清單選取）',
      valPh: '符合的文字（如 private 或 hidden）',
      hint: '當資料中的指定欄位內容完全等於右側文字時，強制排除該項目。',
    },
  };

  const Rules = window.__SEO_RULES__({
    state, $, esc, mediaLabel, REASON_LABELS, LOCK_RULE_UI, schedulePreview,
    renderTree: () => Preview.renderTree(),
  });
  const Preview = window.__SEO_PREVIEW__({
    state, $, esc, mediaLabel, REASON_LABELS,
    renderGlobalInputs, updateDirtyUI,
    renderRuleWidgets: () => Rules.renderRuleWidgets(),
  });
  const {
    syncLockRuleAddUI, closeFieldCascade, openFieldCascade, describeLockRule,
    getEditableLockRules, renderLockRules, renderRuleWidgets,
    renderCategoryExcludeChips, renderMediaPolicyMatrix, renderMediaFolderChips,
    ROBOTS_CHIP_LISTS, renderRobotsChipList,
  } = Rules;
  const {
    matchesFilter, getFilteredTreeNodes, renderTree, renderPreview,
    renderMediaAudit, renderSeoAudit, countDiffStats, buildPreviewFileDiffs,
    renderDiffTab, renderAll,
  } = Preview;

  function mutateOverride(key, patch) {
    const ovs = state.seo.sitemap.overrides;
    const cur = Object.assign({}, ovs[key] || {});
    if ('include' in patch) {
      if (patch.include === null) delete cur.include;
      else cur.include = Boolean(patch.include);
    }
    if ('lastmod' in patch) {
      if (!patch.lastmod) delete cur.lastmod;
      else cur.lastmod = patch.lastmod;
    }
    if (Object.keys(cur).length) ovs[key] = cur;
    else delete ovs[key];
  }

  function normalizePathInput(raw, trailingSlash) {
    let val = String(raw || '').trim().replace(/\\/g, '/');
    if (!val) return '';
    if (!val.startsWith('/')) val = '/' + val;
    val = val.replace(/\/{2,}/g, '/');
    if (trailingSlash && !val.endsWith('/')) val += '/';
    return val;
  }

  async function runPathTest() {
    const raw = $('inp-test-path').value.trim();
    const out = $('test-path-result');
    if (!raw) {
      out.textContent = '';
      out.className = 'test-result muted';
      return;
    }
    try {
      const res = await apiPost('test-path', { path: raw, seo: state.seo });
      if (res.allowed) {
        out.textContent = res.matched_rule ? `允許（命中 Allow: ${res.matched_rule}）` : '允許抓取';
        out.className = 'test-result is-ok';
      } else {
        out.textContent = `已封鎖（命中 Disallow: ${res.matched_rule}）`;
        out.className = 'test-result is-danger';
      }
    } catch (err) {
      out.textContent = `測試失敗：${err.message}`;
      out.className = 'test-result is-danger';
    }
  }

  function bindRuleListEditor({ inputId, addBtnId, listId, delAttr, parse, getList, setList, render }) {
    const inputEl = $(inputId);
    const addItem = () => {
      const parsed = parse(inputEl.value);
      if (!parsed) return;
      const set = new Set([...(getList() || []), parsed]);
      setList(Array.from(set));
      inputEl.value = '';
      render();
      schedulePreview();
    };
    $(addBtnId).addEventListener('click', addItem);
    inputEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        addItem();
      }
    });
    $(listId).addEventListener('click', (e) => {
      const idx = e.target.getAttribute(delAttr);
      if (idx === null) return;
      const list = [...(getList() || [])];
      list.splice(Number(idx), 1);
      setList(list);
      render();
      schedulePreview();
    });
  }

  function buildCopyTextForActiveTab() {
    if (state.activeTab === 'robots') return state.preview.robots_txt || '';
    if (state.activeTab === 'diff') {
      return [state.preview.config_diff, state.preview.sitemap_diff, state.preview.robots_diff].filter(Boolean).join('\n\n');
    }
    if (state.activeTab === 'media') {
      return getFilteredMediaFiles().map((m) => {
        const status = m.blocked
          ? `已封鎖 (${m.matched_rule})`
          : (m.matched_type === 'allow' ? `白名單允許 (${m.matched_rule})` : '允許索引');
        return `[${mediaLabel(m.type)}] ${m.path || m.url_path || m.rel_path || ""}\t${status}`;
      }).join('\n');
    }
    if (state.activeTab === 'audit') {
      const issues = (state.seoAudit && state.seoAudit.issues) || [];
      return issues.map((it) => {
        const lvl = it.severity === 'warn' ? '建議處理' : '提示';
        return `[${lvl}] ${it.key} | ${it.title} — ${it.message}`;
      }).join('\n');
    }
    return state.preview.sitemap_xml || '';
  }

  function applySeoPreset(presetKey) {
    if (!state.seo) return;
    const sm = state.seo.sitemap;
    const rb = state.seo.robots;
    if (presetKey === 'portfolio_whitelist') {
      sm.url_mode = 'spa';
      sm.include_wip = false;
      sm.include_projects = true;
      sm.include_articles = false;
      sm.exclude_special_html = true;
      sm.lastmod_source = 'auto';
      rb.block_ai_crawlers = true;
      rb.block_api_share_pages = false;
      rb.block_source_files = true;
      rb.pdf_policy = 'block_all';
      rb.media_policies = { pdf: 'block_all', video: 'block_all', audio: 'block_all', archive: 'block_all', image: 'allow' };
    } else if (presetKey === 'docs_open') {
      sm.url_mode = 'spa';
      sm.include_wip = false;
      sm.include_projects = true;
      sm.include_articles = true;
      sm.exclude_special_html = true;
      sm.lastmod_source = 'auto';
      rb.block_ai_crawlers = true;
      rb.block_api_share_pages = false;
      rb.block_source_files = true;
      rb.pdf_policy = 'allow';
      rb.media_policies = { pdf: 'allow', video: 'allow', audio: 'allow', archive: 'block_all', image: 'allow' };
    } else if (presetKey === 'minimal_home') {
      sm.url_mode = 'spa';
      sm.include_wip = false;
      sm.include_projects = false;
      sm.include_articles = false;
      sm.exclude_special_html = true;
      sm.lastmod_source = 'none';
      rb.block_ai_crawlers = true;
      rb.block_api_share_pages = false;
      rb.block_source_files = true;
      rb.pdf_policy = 'block_all';
      rb.media_policies = { pdf: 'block_all', video: 'block_all', audio: 'block_all', archive: 'block_all', image: 'block_all' };
      if (state.mode === 'generic_static') {
        const nextOv = Object.assign({}, sm.overrides || {});
        for (const folder of state.tree || []) {
          for (const pg of folder.articles || []) {
            if (pg.locked_excluded) continue;
            if (String(pg.key || '').toLowerCase() === 'index.html') {
              delete nextOv[pg.key];
            } else {
              nextOv[pg.key] = Object.assign({}, nextOv[pg.key] || {}, { include: false });
            }
          }
        }
        sm.overrides = nextOv;
      }
    } else {
      return;
    }
    const labels = {
      portfolio_whitelist: '作品集白名單（個人站）',
      docs_open: '開源文件站（全收錄）',
      minimal_home: '低調展示（僅首頁）',
    };
    renderAll();
    schedulePreview();
    toast(`已套用範本：${labels[presetKey] || presetKey}（尚未寫入磁碟，按「儲存」後生效）`);
  }

  function batchApplyFiltered(includeFlag) {
    const filtered = getFilteredTreeNodes();
    let count = 0;
    for (const { proj, projMatch, artMatches } of filtered) {
      if (projMatch && !proj.locked_excluded) {
        mutateOverride(proj.key, { include: includeFlag });
        count += 1;
      }
      for (const a of artMatches) {
        if (!a.locked_excluded) {
          mutateOverride(a.key, { include: includeFlag });
          count += 1;
        }
      }
    }
    if (!count) {
      toast('目前篩選範圍沒有可變更的非鎖定項目');
      return;
    }
    schedulePreview();
    toast(`已將 ${count} 個項目批次設為「${includeFlag ? '強制收錄' : '手動排除'}」`);
  }

  function bindEvents() {
    if ($('btn-apply-preset')) {
      $('btn-apply-preset').addEventListener('click', () => {
        const sel = $('sel-seo-preset');
        if (sel) applySeoPreset(sel.value);
      });
    }
    if ($('sel-publish-root')) {
      $('sel-publish-root').addEventListener('change', (e) => {
        state.seo.sitemap.publish_root = e.target.value;
        schedulePreview();
      });
    }
    if ($('sel-generic-url-style')) {
      $('sel-generic-url-style').addEventListener('change', (e) => {
        state.seo.sitemap.generic_url_style = e.target.value;
        schedulePreview();
      });
    }
    if ($('sel-lastmod-source')) {
      $('sel-lastmod-source').addEventListener('change', (e) => {
        state.seo.sitemap.lastmod_source = e.target.value;
        schedulePreview();
      });
    }
    if ($('chk-exclude-special')) {
      $('chk-exclude-special').addEventListener('change', (e) => {
        state.seo.sitemap.exclude_special_html = e.target.checked;
        schedulePreview();
      });
    }
    $('sel-url-mode').addEventListener('change', (e) => {
      state.seo.sitemap.url_mode = e.target.value;
      schedulePreview();
    });
    $('chk-include-wip').addEventListener('change', (e) => {
      state.seo.sitemap.include_wip = e.target.checked;
      schedulePreview();
    });
    $('chk-include-projects').addEventListener('change', (e) => {
      state.seo.sitemap.include_projects = e.target.checked;
      schedulePreview();
    });
    if ($('chk-include-articles')) $('chk-include-articles').addEventListener('change', (e) => {
      state.seo.sitemap.include_articles = e.target.checked;
      schedulePreview();
    });
    if ($('btn-cat-exclude-all')) $('btn-cat-exclude-all').addEventListener('click', () => {
      state.seo.sitemap.exclude_categories = state.categories.map((c) => c.id);
      renderCategoryExcludeChips();
      schedulePreview();
    });
    if ($('lock-rules-list')) {
      $('lock-rules-list').addEventListener('change', (e) => {
        const idx = e.target.getAttribute('data-lock-toggle');
        if (idx === null) return;
        const next = getEditableLockRules().map((r) => Object.assign({}, r));
        if (next[Number(idx)]) next[Number(idx)].enabled = e.target.checked;
        state.seo.sitemap.lock_rules = next;
        renderLockRules();
        schedulePreview();
      });
      $('lock-rules-list').addEventListener('click', (e) => {
        const fIdx = e.target.getAttribute('data-lock-filter');
        if (fIdx !== null) {
          const n = Number(fIdx);
          state.activeLockRuleFilter = state.activeLockRuleFilter === n ? null : n;
          renderLockRules();
          renderTree();
          return;
        }
        const idx = e.target.getAttribute('data-lock-del');
        if (idx === null) return;
        const next = getEditableLockRules().map((r) => Object.assign({}, r));
        next.splice(Number(idx), 1);
        state.seo.sitemap.lock_rules = next;
        renderLockRules();
        schedulePreview();
      });
    }
    if ($('sel-lock-rule-type')) {
      $('sel-lock-rule-type').addEventListener('change', syncLockRuleAddUI);
      syncLockRuleAddUI();
    }
    if ($('btn-lock-field-picker')) {
      $('btn-lock-field-picker').addEventListener('click', (e) => {
        e.stopPropagation();
        if (_fcPop && _fcPop.classList.contains('open')) closeFieldCascade();
        else openFieldCascade($('inp-lock-rule-key') ? $('inp-lock-rule-key').value : '');
      });
    }
    if ($('inp-lock-rule-key')) {
      $('inp-lock-rule-key').addEventListener('focus', () => {
        openFieldCascade($('inp-lock-rule-key').value);
      });
      $('inp-lock-rule-key').addEventListener('input', () => {
        openFieldCascade($('inp-lock-rule-key').value);
      });
      $('inp-lock-rule-key').addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeFieldCascade();
      });
    }
    document.addEventListener('click', (e) => {
      if (!_fcPop || !_fcPop.classList.contains('open')) return;
      const wrap = $('lock-field-wrap');
      if ((wrap && wrap.contains(e.target)) || _fcPop.contains(e.target) || (_fcSub && _fcSub.contains(e.target))) return;
      closeFieldCascade();
    });
    window.addEventListener('resize', closeFieldCascade);
    const submitLockRule = () => {
      const rtype = $('sel-lock-rule-type').value;
      const rawKey = ($('inp-lock-rule-key') ? $('inp-lock-rule-key').value : '').trim();
      const rawVal = ($('inp-lock-rule-val') ? $('inp-lock-rule-val').value : '').trim();
      const label = ($('inp-lock-rule-label') ? $('inp-lock-rule-label').value : '').trim();
      let rule = null;
      if (rtype === 'meta_noindex') {
        rule = { type: 'meta_noindex', label: label || 'noindex', enabled: true };
      } else if (rtype === 'path_glob') {
        if (!rawKey) { toast('請輸入要排除的路徑，例如 /private/* 或 *.draft.html', true); return; }
        rule = { type: 'path_glob', pattern: rawKey, label: label || `路徑 ${rawKey}`, enabled: true };
      } else if (rtype === 'meta_match') {
        let mname = rawKey;
        let mval = rawVal;
        if (!mval && mname.includes('=')) {
          const [k, ...rest] = mname.split('=');
          mname = (k || '').trim();
          mval = rest.join('=').trim();
        }
        mname = mname.toLowerCase();
        if (!mname) { toast('請輸入 Meta 名稱，例如 visibility', true); return; }
        rule = { type: 'meta_match', name: mname, value: mval, label: label || `meta:${mname}`, enabled: true };
      } else if (rtype === 'field_truthy') {
        if (!rawKey) { toast('請輸入資料欄位名稱', true); return; }
        rule = { type: 'field_truthy', field: rawKey, label: label || rawKey, enabled: true };
      } else if (rtype === 'field_equals') {
        let f = rawKey;
        let v = rawVal;
        if (!v && f.includes('=')) {
          const [k, ...rest] = f.split('=');
          f = (k || '').trim();
          v = rest.join('=').trim();
        }
        if (!f) { toast('請輸入資料欄位名稱', true); return; }
        if (!v) { toast('請輸入要符合的文字，例如 hidden', true); return; }
        rule = { type: 'field_equals', field: f, value: v, label: label || `${f}=${v}`, enabled: true };
      }
      if (!rule) return;
      const next = getEditableLockRules().map((r) => Object.assign({}, r));
      next.push(rule);
      state.seo.sitemap.lock_rules = next;
      if ($('inp-lock-rule-key')) $('inp-lock-rule-key').value = '';
      if ($('inp-lock-rule-val')) $('inp-lock-rule-val').value = '';
      if ($('inp-lock-rule-label')) $('inp-lock-rule-label').value = '';
      renderLockRules();
      schedulePreview();
    };
    if ($('btn-add-lock-rule')) {
      $('btn-add-lock-rule').addEventListener('click', submitLockRule);
    }
    ['inp-lock-rule-key', 'inp-lock-rule-val', 'inp-lock-rule-label'].forEach((id) => {
      const el = $(id);
      if (el) el.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); submitLockRule(); }
      });
    });
    if ($('btn-reset-lock-rules')) {
      $('btn-reset-lock-rules').addEventListener('click', () => {
        state.seo.sitemap.lock_rules = null;
        schedulePreview();
        toast('已重設為此模式的預設安全鎖定條件');
      });
    }
    if ($('btn-cat-include-all')) $('btn-cat-include-all').addEventListener('click', () => {
      state.seo.sitemap.exclude_categories = [];
      renderCategoryExcludeChips();
      schedulePreview();
    });
    $('chk-block-ai').addEventListener('change', (e) => {
      state.seo.robots.block_ai_crawlers = e.target.checked;
      schedulePreview();
    });
    $('chk-block-api').addEventListener('change', (e) => {
      state.seo.robots.block_api_share_pages = e.target.checked;
      schedulePreview();
    });
    if ($('chk-block-source')) $('chk-block-source').addEventListener('change', (e) => {
      state.seo.robots.block_source_files = e.target.checked;
      schedulePreview();
    });

    $('category-chip-grid').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-cat-toggle]');
      if (!btn) return;
      const catId = btn.getAttribute('data-cat-toggle');
      const cur = new Set(state.seo.sitemap.exclude_categories || []);
      if (cur.has(catId)) cur.delete(catId);
      else cur.add(catId);
      state.seo.sitemap.exclude_categories = Array.from(cur);
      renderCategoryExcludeChips();
      schedulePreview();
    });

    $('media-policy-matrix').addEventListener('change', (e) => {
      const mtype = e.target.getAttribute('data-media-policy');
      if (!mtype) return;
      if (!state.seo.robots.media_policies) state.seo.robots.media_policies = {};
      state.seo.robots.media_policies[mtype] = e.target.value;
      if (mtype === 'pdf') state.seo.robots.pdf_policy = e.target.value;
      renderMediaFolderChips();
      schedulePreview();
    });

    $('media-folder-chips').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-media-folder]');
      if (!btn) return;
      const folder = btn.getAttribute('data-media-folder');
      const set = new Set([...(state.seo.robots.blocked_media_paths || []), ...(state.seo.robots.blocked_pdf_paths || [])]);
      if (set.has(folder)) set.delete(folder);
      else set.add(folder);
      const arr = Array.from(set).sort();
      state.seo.robots.blocked_media_paths = arr;
      state.seo.robots.blocked_pdf_paths = arr;
      renderMediaFolderChips();
      schedulePreview();
    });

    const addMediaPath = () => {
      const val = normalizePathInput($('inp-media-path').value, true);
      if (!val) return;
      const set = new Set([...(state.seo.robots.blocked_media_paths || []), ...(state.seo.robots.blocked_pdf_paths || []), val]);
      const arr = Array.from(set).sort();
      state.seo.robots.blocked_media_paths = arr;
      state.seo.robots.blocked_pdf_paths = arr;
      $('inp-media-path').value = '';
      renderMediaFolderChips();
      schedulePreview();
    };
    $('btn-add-media-path').addEventListener('click', addMediaPath);
    $('inp-media-path').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); addMediaPath(); }
    });

    bindRuleListEditor({
      inputId: 'inp-blocked-ext',
      addBtnId: 'btn-add-ext',
      listId: 'blocked-ext-list',
      delAttr: 'data-del-ext',
      parse: (rawVal) => {
        let raw = String(rawVal || '').trim().toLowerCase();
        if (!raw) return '';
        if (!raw.startsWith('.')) raw = '.' + raw;
        if (!/^\.[a-z0-9]{1,12}$/.test(raw)) {
          toast('副檔名格式需為英數字，例如 .psd 或 .json', true);
          return '';
        }
        return raw;
      },
      getList: () => state.seo.robots.blocked_extensions,
      setList: (arr) => { state.seo.robots.blocked_extensions = arr; },
      render: () => renderRobotsChipList('blocked_extensions'),
    });

    bindRuleListEditor({
      inputId: 'inp-custom-allow',
      addBtnId: 'btn-add-allow',
      listId: 'custom-allow-list',
      delAttr: 'data-del-allow',
      parse: (rawVal) => normalizePathInput(rawVal, false),
      getList: () => state.seo.robots.custom_allow,
      setList: (arr) => { state.seo.robots.custom_allow = arr; },
      render: () => renderRobotsChipList('custom_allow'),
    });

    bindRuleListEditor({
      inputId: 'inp-custom-disallow',
      addBtnId: 'btn-add-disallow',
      listId: 'custom-disallow-list',
      delAttr: 'data-del-disallow',
      parse: (rawVal) => normalizePathInput(rawVal, false),
      getList: () => state.seo.robots.custom_disallow,
      setList: (arr) => { state.seo.robots.custom_disallow = arr; },
      render: () => renderRobotsChipList('custom_disallow'),
    });

    if ($('inp-extra-sitemap') && $('btn-add-sitemap') && $('extra-sitemaps-list')) {
      bindRuleListEditor({
        inputId: 'inp-extra-sitemap',
        addBtnId: 'btn-add-sitemap',
        listId: 'extra-sitemaps-list',
        delAttr: 'data-del-sitemap',
        parse: (rawVal) => {
          const val = String(rawVal || '').trim();
          if (!val) return '';
          if (!/^https?:\/\/[^\s/]+\/.+/i.test(val)) {
            toast('Sitemap 網址須為完整 http:// 或 https:// 網址', true);
            return '';
          }
          return val;
        },
        getList: () => state.seo.robots.extra_sitemaps,
        setList: (arr) => { state.seo.robots.extra_sitemaps = arr; },
        render: () => renderRobotsChipList('extra_sitemaps'),
      });
    }

    $('inp-tree-search').addEventListener('input', renderTree);
    $('sel-tree-filter').addEventListener('change', renderTree);
    if ($('sel-tree-cat')) $('sel-tree-cat').addEventListener('change', renderTree);
    $('btn-expand-all').addEventListener('click', () => {
      state.tree.forEach((p) => state.openProjects.add(p.id));
      renderTree();
    });
    $('btn-collapse-all').addEventListener('click', () => {
      state.openProjects.clear();
      renderTree();
    });


    $('btn-batch-include').addEventListener('click', () => batchApplyFiltered(true));
    $('btn-batch-exclude').addEventListener('click', () => batchApplyFiltered(false));

    $('btn-clear-overrides').addEventListener('click', async () => {
      if (!Object.keys(state.seo.sitemap.overrides || {}).length) return;
      if (!(await confirmDialog('清除手動覆寫', '確定要清除所有單篇收錄與日期覆寫，全部回復全站規則嗎？'))) return;
      state.seo.sitemap.overrides = {};
      schedulePreview();
    });

    $('content-tree').addEventListener('click', (e) => {
      const projId = e.target.getAttribute('data-toggle-proj');
      if (!projId) return;
      if (state.openProjects.has(projId)) state.openProjects.delete(projId);
      else state.openProjects.add(projId);
      renderTree();
    });

    $('content-tree').addEventListener('change', (e) => {
      const ovKey = e.target.getAttribute('data-ov-key');
      if (ovKey) {
        const val = e.target.value;
        mutateOverride(ovKey, { include: val === 'auto' ? null : val === 'include' });
        schedulePreview();
        return;
      }
      const lmKey = e.target.getAttribute('data-lm-key');
      if (lmKey) {
        const val = e.target.value.trim();
        if (val && !/^\d{4}-\d{2}-\d{2}$/.test(val)) {
          toast('lastmod 日期格式必須為 YYYY-MM-DD', true);
          return;
        }
        mutateOverride(lmKey, { lastmod: val });
        schedulePreview();
      }
    });

    $('btn-test-path').addEventListener('click', runPathTest);
    $('inp-test-path').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); runPathTest(); }
    });

    $('sel-media-type').addEventListener('change', renderMediaAudit);
    $('sel-media-status').addEventListener('change', renderMediaAudit);
    $('inp-media-search').addEventListener('input', renderMediaAudit);

    document.querySelectorAll('.tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const tab = btn.getAttribute('data-tab');
        state.activeTab = tab;
        document.querySelectorAll('.tab-btn').forEach((b) => {
          const active = b.getAttribute('data-tab') === tab;
          b.classList.toggle('active', active);
          b.setAttribute('aria-selected', String(active));
        });
        document.querySelectorAll('.tab-panel').forEach((panel) => {
          panel.classList.toggle('active', panel.id === `panel-${tab}`);
        });
      });
    });

    $('btn-copy-preview').addEventListener('click', () => {
      const text = buildCopyTextForActiveTab();
      if (!text) {
        toast('目前分頁沒有可複製的內容');
        return;
      }
      if (typeof window.azuCopyText === 'function') {
        window.azuCopyText(text);
        toast('已複製到剪貼簿');
      }
    });

    async function doSave(generate) {
      if (state.saving) return;
      if (state.previewTimer) {
        clearTimeout(state.previewTimer);
        state.previewTimer = null;
        await runPreview();
      }
      if (generate && state.mode === 'generic_static') {
        if (!state.siteUrl || /^https?:\/\/example\.com\b/i.test(state.siteUrl)) {
          const ok = await confirmDialog(
            '使用預設範例網址？',
            '目前的網站主網址仍為 https://example.com，直接寫入會使 sitemap.xml 與 robots.txt 指向範例網域。確定仍要繼續？',
            { confirmText: '仍要繼續', cancelText: '先回去修改' }
          );
          if (!ok) return;
        }
        const totalUrls = (state.preview && state.preview.stats && state.preview.stats.total_urls) || 0;
        if (totalUrls === 0) {
          const ok = await confirmDialog(
            '尚未掃描到 HTML 頁面',
            '目前的發布根目錄下沒有可收錄的 .html 頁面（將產生空的 sitemap.xml）。建議先確認「網站發布根目錄」設定，確定仍要繼續？',
            { confirmText: '仍要建立', cancelText: '返回檢查' }
          );
          if (!ok) return;
        }
      }
      const fileDiffs = [];
      if (state.mode === 'azustock_site') {
        const beforeSeoStr = state.savedSeoJson
          ? JSON.stringify(JSON.parse(state.savedSeoJson), null, 2)
          : '{}';
        const afterSeoStr = JSON.stringify(state.seo || {}, null, 2);
        if (beforeSeoStr !== afterSeoStr && window.AzuDiffUI && typeof window.AzuDiffUI.buildLocalDiff === 'function') {
          const cfgDiff = window.AzuDiffUI.buildLocalDiff(beforeSeoStr, afterSeoStr, `${state.configRel} (seo)`);
          if (cfgDiff && cfgDiff.has_changes) fileDiffs.push(cfgDiff);
        }
      }
      buildPreviewFileDiffs(generate).forEach((d) => {
        fileDiffs.push({
          rel_path: d.title,
          path: d.title,
          status: d.status,
          has_changes: true,
          diff_text: d.text,
          ...countDiffStats(d.text),
        });
      });
      if (!fileDiffs.length && !generate) {
        toast('目前沒有設定變更可儲存');
        return;
      }

      const executeWrite = async () => {
        state.previewSeq += 1;
        state.saving = true;
        updateDirtyUI();
        try {
          const res = await apiPost('save', {
            seo: state.seo,
            digest: state.digest,
            generate_files: generate,
            site_url: state.mode === 'generic_static' ? state.siteUrl : '',
          });
          applyStatePayload(res.state, { preserveOpen: true });
          if (generate) {
            const urlCount = (state.preview && state.preview.stats && (state.preview.stats.total_urls ?? state.preview.stats.url_count)) || 0;
            toast(`已儲存並更新 SEO 檔案（sitemap ${urlCount} 網址）`);
          } else {
            toast(`已儲存 SEO 設定至 ${state.configRel}`);
          }
        } catch (err) {
          toast(`儲存失敗：${err.message}`, true);
          throw err;
        } finally {
          state.saving = false;
          updateDirtyUI();
        }
      };

      if (!fileDiffs.length) {
        const ok = await confirmDialog(
          '強制重新產生 SEO 檔案',
          '目前設定與磁碟上的 sitemap.xml / robots.txt 完全一致，確定要強制重新寫入？',
          { confirmText: '重新寫入', cancelText: '取消' }
        );
        if (!ok) return;
        await executeWrite();
        return;
      }

      if (window.AzuDiffUI && typeof window.AzuDiffUI.openDiffModal === 'function') {
        const addedCount = fileDiffs.filter((f) => f.status === 'added').length;
        const modCount = fileDiffs.length - addedCount;
        const summaryParts = [];
        if (addedCount) summaryParts.push(`新建 ${addedCount} 個`);
        if (modCount) summaryParts.push(`更新 ${modCount} 個`);
        window.AzuDiffUI.openDiffModal({
          title: generate ? (addedCount ? '確認建立／更新 SEO 檔案' : '確認儲存 SEO 設定並重產檔案') : '確認僅儲存 SEO 設定',
          subtitle: `共將${summaryParts.join('、')}檔案（儲存前會自動建立還原備份）`,
          fixedSubtitle: true,
          files: fileDiffs,
          allowRevertBlock: false,
          confirmLabel: generate ? (addedCount ? '確認建立並儲存' : '確認儲存並重產') : '確認僅存設定',
          onConfirm: executeWrite,
        });
        return;
      }
      await executeWrite();
    }

    $('btn-save-only').addEventListener('click', async () => {
      try { await doSave(false); } catch (err) { toast(`儲存失敗：${err.message}`, true); }
    });
    $('btn-save-gen').addEventListener('click', async () => {
      try { await doSave(true); } catch (err) { toast(`儲存與產檔失敗：${err.message}`, true); }
    });
    if (seoHistory) {
      if ($('btn-undo')) $('btn-undo').addEventListener('click', () => { seoHistory.undo(); });
      if ($('btn-redo')) $('btn-redo').addEventListener('click', () => { seoHistory.redo(); });
      syncHistoryButtons();
    }
    if ($('btn-discard')) $('btn-discard').addEventListener('click', async () => {
      if (!isDirty()) return;
      if (!(await confirmDialog('捨棄未儲存變更', '確定要捨棄目前所有未儲存的 SEO 設定並還原至磁碟狀態？', { confirmText: '捨棄變更', cancelText: '取消', danger: true }))) return;
      state.seo = JSON.parse(state.savedSeoJson || '{}');
      state.siteUrl = state.savedSiteUrl || '';
      if (seoHistory) seoHistory.reset(state.seo, '捨棄變更');
      syncModeUI();
      renderAll();
      runPreview();
      toast('已捨棄未儲存變更');
    });

    const goBackHub = async () => {
      if (isDirty()) {
        const ok = await confirmDialog('離開頁面', '目前有未儲存的 SEO 變更，確定要返回 Hub？', { confirmText: '放棄並返回', cancelText: '留在此頁', danger: true });
        if (!ok) return;
      }
      if (window.self !== window.top) {
        window.top.postMessage({ type: 'azu-hub-close-tool' }, '*');
      } else {
        window.location.href = '/hub';
      }
    };
    if ($('btn-back-hub')) $('btn-back-hub').addEventListener('click', goBackHub);
    const inspectorLink = $('link-seo-inspector');
    if (inspectorLink) {
      inspectorLink.addEventListener('click', (e) => {
        if (window.self !== window.top) {
          e.preventDefault();
          window.top.postMessage({
            type: 'azu-hub-open',
            tool: 'seo-inspector',
            query: state.targetDir ? ('target_dir=' + encodeURIComponent(state.targetDir)) : '',
          }, '*');
        }
      });
    }

    document.addEventListener('keydown', (e) => {
      const blocked = Boolean(document.querySelector('.azu-diff-backdrop, dialog[open], #backup-modal:not([hidden])'));
      if (blocked) return;
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === 's') {
        e.preventDefault();
        doSave(true).catch((err) => toast(`儲存失敗：${err.message}`, true));
        return;
      }
      if (e.shiftKey && e.key === 'Escape') {
        e.preventDefault();
        goBackHub();
        return;
      }
      const tag = (document.activeElement && document.activeElement.tagName) || '';
      if (mod && seoHistory && tag !== 'INPUT' && tag !== 'TEXTAREA') {
        if (e.key.toLowerCase() === 'z' && !e.shiftKey) {
          e.preventDefault();
          seoHistory.undo();
        } else if ((e.key.toLowerCase() === 'z' && e.shiftKey) || e.key.toLowerCase() === 'y') {
          e.preventDefault();
          seoHistory.redo();
        }
      }
    });
    window.addEventListener('beforeunload', (e) => {
      if (!isDirty()) return;
      e.preventDefault();
      e.returnValue = '';
    });

    const btnTheme = $('btn-theme');
    if (btnTheme) {
      const syncThemeBtn = () => {
        const cur = (window.azuTheme && typeof window.azuTheme.get === 'function')
          ? window.azuTheme.get()
          : (document.documentElement.getAttribute('data-theme') || 'dark');
        btnTheme.textContent = cur === 'dark' ? '淺色模式' : '深色模式';
      };
      syncThemeBtn();
      btnTheme.addEventListener('click', () => {
        if (window.azuTheme && typeof window.azuTheme.toggle === 'function') {
          window.azuTheme.toggle();
          syncThemeBtn();
        }
      });
      new MutationObserver(syncThemeBtn).observe(document.documentElement, {
        attributes: true,
        attributeFilter: ['data-theme'],
      });
    }

    $('btn-reload').addEventListener('click', async () => {
      if (isDirty() && !(await confirmDialog('放棄未儲存變更', '目前有未儲存的修改，確定要重新載入？'))) return;
      await loadInitial({ preserveOpen: true });
      toast('已重新載入最新狀態');
    });

    $('btn-backups').addEventListener('click', () => {
      const list = $('backup-list');
      if (!state.backups.length) {
        list.innerHTML = '<div class="empty-state">尚無備份紀錄</div>';
      } else {
        list.innerHTML = state.backups.map((b) => `
          <div class="backup-item">
            <code>${esc(b.name || b)}</code>
            <button type="button" class="azu-btn xs primary" data-restore-name="${esc(b.name || b)}">還原並重產</button>
          </div>
        `).join('');
      }
      $('backup-modal').hidden = false;
    });
    $('btn-close-backup').addEventListener('click', () => { $('backup-modal').hidden = true; });
    $('backup-modal').addEventListener('click', (e) => { if (e.target === $('backup-modal')) $('backup-modal').hidden = true; });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('backup-modal').hidden) $('backup-modal').hidden = true; });
    $('backup-list').addEventListener('click', async (e) => {
      const name = e.target.getAttribute('data-restore-name');
      if (!name) return;
      if (!(await confirmDialog('還原備份', `確定要還原備份 ${name} 並重新產生 SEO 檔案？`))) return;
      try {
        const res = await apiPost('restore', { name, generate_files: true });
        applyStatePayload(res.state, { preserveOpen: true });
        $('backup-modal').hidden = true;
        toast(`已還原備份 ${name}`);
      } catch (err) {
        toast(`還原失敗：${err.message}`, true);
      }
    });

    if (typeof window.azuBindSplitter === 'function') {
      window.azuBindSplitter({
        handle: $('seo-splitter'),
        target: document.documentElement,
        measureEl: $('pane-left'),
        cssVar: '--left-width',
        side: 'left',
        min: 320,
        max: 980,
        storageKey: 'azu_seo_studio_left_w',
      });
    }


  }

  async function switchTarget(newDir) {
    const cleaned = String(newDir || '').trim();
    if (isDirty()) {
      const ok = await confirmDialog('切換專案', '目前有未儲存的 SEO 修改，確定要放棄並切換專案？');
      if (!ok) return;
    }
    const prevDir = state.targetDir;
    state.targetDir = cleaned;
    try {
      const data = await apiPost('state', {});
      applyStatePayload(data, { preserveOpen: false });
      const _trMode = (s) => (typeof window.azuTranslateText === 'function' ? window.azuTranslateText(s) : s);
        toast(`已載入：${data.project_name || cleaned || _trMode('目前專案')}（${_trMode(data.mode === 'generic_static' ? '通用靜態模式' : 'Azustock 模式')}）`);
    } catch (err) {
      state.targetDir = prevDir;
      syncModeUI();
      toast(`載入目標失敗：${err.message}`, true);
    }
  }

  function bindTargetControls() {
    const inpSiteUrl = $('inp-site-url');
    if (inpSiteUrl) {
      inpSiteUrl.addEventListener('input', () => {
        state.siteUrl = inpSiteUrl.value.trim();
        schedulePreview();
      });
    }
    const targetInput = $('targetDir');
    const loadBtn = $('loadTargetBtn');
    const browseBtn = $('browseDirBtn');
    const repoSel = $('repoSelect');
    if (loadBtn && targetInput) {
      loadBtn.addEventListener('click', () => switchTarget(targetInput.value));
      targetInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          switchTarget(targetInput.value);
        }
      });
    }
    if (browseBtn && targetInput && typeof window.azuBindBrowseFolder === 'function') {
      window.azuBindBrowseFolder(browseBtn, targetInput, {
        onPicked(picked) {
          switchTarget(picked);
        },
      });
    }
    if (repoSel && targetInput && typeof window.azuPopulateRepoSelect === 'function') {
      window.azuPopulateRepoSelect(repoSel, targetInput, (picked) => {
        switchTarget(picked);
      });
    }
  }

  async function loadInitial(opts = {}) {
    try {
      const params = new URLSearchParams(window.location.search);
      const qTarget = params.get('target_dir') || params.get('target') || '';
      const hubActive = typeof window.azuGetActiveRepo === 'function' ? window.azuGetActiveRepo() : '';
      if (!state.targetDir && (qTarget || hubActive)) {
        state.targetDir = qTarget || hubActive;
      }
      const data = await apiPost('state', {});
      applyStatePayload(data, opts);
    } catch (err) {
      toast(`載入失敗：${err.message}`, true);
    }
  }



  bindEvents();
  bindTargetControls();
  loadInitial();
})();
