(function () {
  'use strict';

  const esc = (s) => window.azuEsc(s);
  const apiPost = (url, payload) => window.azuApiJson(url, payload || {});
  const apiGet = (url) => window.azuApiJson(url);

  const EXTRA_PRESETS = [
    { id: 'usage', get label() { return azuT('docs.usage_examples', '使用範例'); }, get desc() { return azuT('docs.code_or_cli_usage_example', '程式碼或 CLI 呼叫示範'); }, fieldId: 'usageInp', payloadKey: 'usage_text', rows: 3, mono: true, get placeholder() { return azuT('docs.leave_blank_to_generate_a_basic_usag', '留空將依專案類型提供基本使用範例…'); }, get emptyHint() { return azuT('docs.default_example', '預設範例'); }},
    { id: 'config', get label() { return azuT('docs.configuration', '設定與環境變數'); }, get desc() { return azuT('docs.config_environment_variables_table', '設定檔與環境變數表格'); }, fieldId: 'configInp', payloadKey: 'config_text', rows: 3, mono: true, get placeholder() { return azuT('docs.leave_blank_to_generate_a_default_en', '留空將生成預設環境變數表格…'); }, get emptyHint() { return azuT('docs.default_config_table', '預設設定表'); }},
    { id: 'contributing', get label() { return azuT('docs.contributing', '貢獻指南'); }, get desc() { return azuT('docs.pr_issue_contribution_guidelines', 'PR / Issue 協作規範'); }, fieldId: 'contributingInp', payloadKey: 'contributing_text', rows: 2, mono: false, get placeholder() { return azuT('docs.leave_blank_to_link_contributing_md', '留空將自動連結 CONTRIBUTING.md 或提供標準協作說明…'); }, get emptyHint() { return azuT('docs.auto_template', '自動範本'); }},
    { id: 'changelog', get label() { return azuT('docs.changelog', '版本紀錄'); }, get desc() { return azuT('docs.releases_changelog', 'Releases 與更新歷程'); }, fieldId: 'changelogInp', payloadKey: 'changelog_text', rows: 2, mono: false, get placeholder() { return azuT('docs.leave_blank_to_link_github_releases', '留空將自動連結 GitHub Releases 或 CHANGELOG.md…'); }, get emptyHint() { return azuT('docs.releases_link', 'Releases 連結'); }},
    { id: 'roadmap', get label() { return azuT('docs.roadmap', '路線圖'); }, get desc() { return azuT('docs.todo_roadmap_checklist', '待辦與後續規劃清單'); }, fieldId: 'roadmapInp', payloadKey: 'roadmap_text', rows: 3, mono: false, get placeholder() { return azuT('docs.one_roadmap_item_per_line_auto_conve', '每行一項規劃項目（自動轉為待辦核取清單）…'); }, get emptyHint() { return azuT('docs.default_roadmap', '預設路線圖'); }},
    { id: 'faq', get label() { return azuT('docs.faq', '常見問題'); }, get desc() { return azuT('docs.q_a_section', 'Q&A 問答段落'); }, fieldId: 'faqInp', payloadKey: 'faq_text', rows: 3, mono: false, get placeholder() { return azuT('docs.leave_blank_for_a_starter_faq_templa', '留空將提供基本 FAQ 範例…'); }, get emptyHint() { return azuT('docs.default_faq', '預設 FAQ'); }},
  ];


  const FREEFORM_MD_BLOCKS = [
    { kind: 'text', get label() { return azuT('docs.plain_text_section', '純文字段落'); }, get desc() { return azuT('docs.general_prose_and_narrative_section', '一般說明與敘述段落'); }, get defaultTitle() { return azuT('docs.overview', '說明段落'); }, get body() { return azuT('docs.enter_description_text_here', '在此輸入說明文字…'); }},
    { kind: 'callout', get label() { return azuT('docs.github_callout', 'GitHub 提示框'); }, get desc() { return azuT('docs.note_important_callout', '[!NOTE] / [!IMPORTANT] 提醒'); }, get defaultTitle() { return azuT('docs.notes', '注意事項'); }, body: '> [!IMPORTANT]\n> 在此填寫重點提醒或使用前置條件。' },
    { kind: 'code', get label() { return azuT('docs.code_block', '程式碼區塊'); }, get desc() { return azuT('docs.command_or_code_snippet_fenced', '指令或程式範例（Fenced）'); }, get defaultTitle() { return azuT('docs.code_example', '程式範例'); }, body: '```bash\n# 在此輸入指令或範例程式碼\n```' },
    { kind: 'table', get label() { return azuT('docs.markdown_table', 'Markdown 表格'); }, get desc() { return azuT('docs.parameters_features_or_specs_table', '參數、功能或規格對照表'); }, get defaultTitle() { return azuT('docs.specifications', '規格對照'); }, body: '| 項目 | 說明 | 預設值 |\n| --- | --- | --- |\n| `option` | 參數說明 | `auto` |' },
    { kind: 'details', get label() { return azuT('docs.collapsible_block', '折疊區塊'); }, desc: '<details> 可收合進階說明', get defaultTitle() { return azuT('docs.advanced_details', '進階細節'); }, get body() { return '<details>\n<summary>' + azuT('docs.click_to_expand_details', '點擊展開詳細內容') + '</summary>' + azuT('docs.n_nadd_advanced_details_or_full_outp', '\n\n在此填寫進階說明或完整輸出範例。\n\n') + '</details>'; }},
    { kind: 'image', get label() { return azuT('docs.image_screenshot', '圖片／截圖'); }, get desc() { return azuT('docs.showcase_screenshots_or_diagrams', '展示畫面或架構圖'); }, get defaultTitle() { return azuT('docs.preview', '畫面預覽'); }, get body() { return azuT('docs.screenshot_assets_preview_png', '![畫面截圖](./assets/preview.png)'); }},
  ];

  const CORE_BLOCK_META = {
    header: { get pill() { return azuT('docs.core', '核心'); }, isCore: true },
    badges: { get pill() { return azuT('docs.smart', '智能'); }, isCore: true },
    features: { get pill() { return azuT('docs.core', '核心'); }, isCore: true },
    install: { get pill() { return azuT('docs.smart', '智能'); }, isCore: true },
    tree: { get pill() { return azuT('docs.smart', '智能'); }, isCore: true },
    dev: { get pill() { return azuT('docs.smart', '智能'); }, isCore: true },
    license: { get pill() { return azuT('docs.core', '核心'); }, isCore: true },
  };

  const MD_DRAWERS = [
    {
      get label() { return azuT('docs.text_style', '文字樣式 ▾'); },
      items: [
        { get label() { return azuT('docs.bold', '粗體'); }, wrap: ['**', '**'], get placeholder() { return azuT('docs.bold_text', '粗體文字'); }},
        { get label() { return azuT('docs.italic', '斜體'); }, wrap: ['*', '*'], get placeholder() { return azuT('docs.italic_text', '斜體文字'); }},
        { get label() { return azuT('docs.strikethrough', '刪除線'); }, wrap: ['~~', '~~'], get placeholder() { return azuT('docs.strikethrough_text', '刪除文字'); }},
        { get label() { return azuT('docs.inline_code', '行內碼'); }, wrap: ['`', '`'], placeholder: 'code' },
        { get label() { return azuT('docs.link', '連結'); }, wrap: ['[', '](https://)'], get placeholder() { return azuT('docs.link_text', '連結文字'); }},
      ],
    },
    {
      get label() { return azuT('docs.layout', '排版結構 ▾'); },
      items: [
        { get label() { return azuT('docs.subheading', '次標題'); }, prefix: '### ', get placeholder() { return azuT('docs.section_title', '小節標題'); }},
        { get label() { return azuT('common.shared.list', '清單'); }, prefix: '- ', get placeholder() { return azuT('docs.list_item', '清單項目'); }},
        { get label() { return azuT('docs.todo', '待辦'); }, prefix: '- [ ] ', get placeholder() { return azuT('docs.todo_item', '待辦事項'); }},
        { get label() { return azuT('docs.quote', '引言'); }, prefix: '> ', get placeholder() { return azuT('docs.quote_text', '引言內容'); }},
        { get label() { return azuT('docs.divider', '分隔線'); }, insert: '\n---\n' },
        { get label() { return azuT('docs.code_block_2', '程式碼塊'); }, wrap: ['```bash\n', '\n```'], placeholder: 'command' },
      ],
    },
    {
      get label() { return azuT('docs.github_syntax', 'GitHub 語法 ▾'); },
      items: [
        { label: '[!NOTE]', insert: '> [!NOTE]\n> 補充說明內容。\n' },
        { label: '[!TIP]', insert: '> [!TIP]\n> 實用技巧或建議。\n' },
        { label: '[!IMPORTANT]', insert: '> [!IMPORTANT]\n> 重要前置條件。\n' },
        { label: '[!WARNING]', insert: '> [!WARNING]\n> 潛在風險提醒。\n' },
        { get label() { return azuT('docs.details', '折疊塊'); }, get insert() { return '<details>\n<summary>' + azuT('docs.show_details', '展開細節') + '</summary>' + azuT('docs.n_ncontent_n_n', '\n\n內容…\n\n') + '</details>\n'; }},
        { get label() { return azuT('docs.table', '表格'); }, insert: '| 欄位 A | 欄位 B |\n| --- | --- |\n| 內容 | 內容 |\n' },
      ],
    },
  ];

  const PRESET_LANGS = [
    { code: 'en', get label() { return azuT('docs.english_primary_readme_md', 'English（主檔 README.md）'); }, primary: true },
    { code: 'zh-Hant', get label() { return azuT('docs.traditional_chinese_zh_hant', '繁體中文（zh-Hant）'); }},
    { code: 'zh-Hans', get label() { return azuT('docs.simplified_chinese_zh_hans', '简体中文（zh-Hans）'); }},
    { code: 'ja', get label() { return azuT('docs.japanese_ja', '日本語（ja）'); }},
    { code: 'ko', label: '한국어（ko）' },
  ];
  const LANG_CODE_RE = /^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$/;

  const README_FIELD_IDS = [
    'projectNameInp', 'repoSlugInp', 'descInp', 'featuresInp',
    'installCmdInp', 'devCmdInp',
  ];
  const LANG_TEXT_FIELDS = [
    { id: 'descInp', key: 'description' },
    { id: 'featuresInp', key: 'features' },
    { id: 'installCmdInp', key: 'install_cmd' },
    { id: 'devCmdInp', key: 'dev_cmd' },
  ];
  const LICENSE_FIELD_IDS = ['copyrightYearInp', 'copyrightAuthorInp'];

  const state = {
    mode: 'readme',
    pview: 'render',
    activeFile: 'README.md',
    editingLang: 'en',
    langContent: {},
    stack: 'generic',
    ciWorkflow: '',
    hasContributing: false,
    customSeq: 0,
    selectedBlockId: 'header',
    languages: ['en'],
    treeText: '',
    licenses: [],
    selectedLicenseKey: 'mit',
    selectedLicenseDetail: null,
    previewFiles: {},
    rawOverrides: {},
    previewTimer: null,
    historyTimer: null,
    restoringHistory: false,
    undoStack: [],
    redoStack: [],
    licPicker: null,
    sections: [
      { id: 'header', enabled: true },
      { id: 'badges', enabled: true },
      { id: 'features', enabled: true },
      { id: 'install', enabled: true },
      { id: 'tree', enabled: true },
      { id: 'dev', enabled: true },
      { id: 'license', enabled: true },
    ],
  };

  const $ = (id) => document.getElementById(id);

  function svgHtml(name, size) {
    const sz = typeof size === 'number' ? `${size}px` : (size || '14px');
    return `<span data-svg="${esc(name)}" data-size="${esc(sz)}"></span>`;
  }

  function hydrateIcons(root) {
    if (typeof window.azuHydrateSvgs === 'function') {
      window.azuHydrateSvgs(root || document);
    }
  }

  function toast(msg, kind) {
    if (typeof window.azuToast === 'function') {
      window.azuToast(msg, kind === 'error' || kind === true);
    } else {
      console.log('[RepoDocsStudio]', kind || 'info', msg);
    }
  }

  function withBusy(btn, busyText, fn) {
    if (btn && typeof window.azuWithBtnBusy === 'function') {
      return window.azuWithBtnBusy(btn, busyText, fn);
    }
    return fn();
  }

  function safeHref(url) {
    const u = String(url || '').trim();
    if (/^(https?:\/\/|\/|\.\/|\.\.\/|[A-Za-z0-9._-]+$)/i.test(u)) return u;
    return '#';
  }

  /**
   * GitHub-faithful Markdown preview:
   * - Strips HTML comments (<!-- azu:xxx:start/end -->) outside fenced code blocks.
   * - Renders Shields.io clickable badge images [![alt](img)](href) and ![alt](img)
   *   as real <img> elements inside the preview without modifying raw Markdown or written files.
   */
  function renderMarkdownForPreview(mdText) {
    const raw = String(mdText || '');
    const lines = raw.split(/\r?\n/);
    let inFence = false;
    let fenceChar = '';
    const tokens = [];
    const cleaned = [];

    for (let i = 0; i < lines.length; i += 1) {
      let line = lines[i];
      const fm = line.match(/^\s*(`{3,}|~{3,})/);
      if (fm) {
        if (!inFence) {
          inFence = true;
          fenceChar = fm[1][0];
        } else if (fm[1][0] === fenceChar) {
          inFence = false;
          fenceChar = '';
        }
        cleaned.push(line);
        continue;
      }
      if (inFence) {
        cleaned.push(line);
        continue;
      }
      const startMarker = line.match(/^\s*<!--\s*azu:([a-z0-9_-]+):start\s*-->\s*$/i);
      if (startMarker) {
        const secId = startMarker[1].toLowerCase();
        const key = `AZUBADGETOKEN${tokens.length}END`;
        tokens.push({ key, html: `<span class="rds-sec-anchor" data-rds-sec="${esc(secId)}"></span>` });
        cleaned.push(key);
        continue;
      }
      if (/^\s*<!--[\s\S]*?-->\s*$/.test(line)) continue;
      line = line.replace(/<!--[\s\S]*?-->/g, '');
      line = line.replace(/\[!\[([^\]]*)\]\(([^)\s]+)\)\]\(([^)\s]+)\)/g, (_, alt, img, href) => {
        const key = `AZUBADGETOKEN${tokens.length}END`;
        tokens.push({ key, html: `<a class="rds-badge-link" href="${esc(safeHref(href))}" target="_blank" rel="noopener"><img src="${esc(safeHref(img))}" alt="${esc(alt)}" /></a>` });
        return key;
      });
      line = line.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, img) => {
        const key = `AZUBADGETOKEN${tokens.length}END`;
        tokens.push({ key, html: `<span class="rds-badge-link"><img src="${esc(safeHref(img))}" alt="${esc(alt)}" /></span>` });
        return key;
      });
      cleaned.push(line);
    }

    const mdForRender = cleaned.join('\n').replace(/\n{3,}/g, '\n\n');
    let html = '';
    if (typeof window.azuRenderMarkdown === 'function') {
      const rendered = window.azuRenderMarkdown(mdForRender);
      html = typeof rendered === 'string' ? rendered : (rendered && rendered.html) || '';
    } else {
      html = `<pre class="rds-code-pre">${esc(mdForRender)}</pre>`;
    }
    for (let i = 0; i < tokens.length; i += 1) {
      html = html.split(tokens[i].key).join(tokens[i].html);
    }
    return html;
  }

  /* ---- Preview Sync Scroll & Template Presets ---- */
  function scrollPreviewToBlock(blockId) {
    if (state.mode !== 'readme' || state.pview !== 'render' || !blockId) return;
    const renderEl = $('previewRenderEl');
    if (!renderEl) return;
    const targetKey = blockId === 'header' ? 'description' : String(blockId).toLowerCase();
    let anchor = renderEl.querySelector(`[data-rds-sec="${targetKey}"]`);
    let highlightEl = anchor ? (anchor.parentElement && anchor.parentElement !== renderEl ? anchor.parentElement : anchor.nextElementSibling || anchor) : null;
    if (!anchor && blockId === 'header') {
      highlightEl = renderEl.querySelector('h1');
      anchor = highlightEl;
    }
    if (!anchor) return;
    // If the anchor sits right below an <h2>, scroll to the heading so context is visible
    const prev = (anchor.parentElement && anchor.parentElement !== renderEl ? anchor.parentElement : anchor).previousElementSibling;
    const scrollTarget = (prev && /^H[1-3]$/.test(prev.tagName)) ? prev : anchor;
    if (typeof window.azuScrollCardIntoView === 'function') {
      window.azuScrollCardIntoView(null, scrollTarget, { align: 'nearest', padTop: 12, sync: true });
    } else {
      scrollTarget.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    if (highlightEl) {
      renderEl.querySelectorAll('.rds-sec-flash').forEach((el) => el.classList.remove('rds-sec-flash'));
      highlightEl.classList.add('rds-sec-flash');
      clearTimeout(highlightEl._rdsFlashTimer);
      highlightEl._rdsFlashTimer = setTimeout(() => highlightEl.classList.remove('rds-sec-flash'), 950);
    }
  }

  const TEMPLATE_PRESETS = {
    minimal: {
      get label() { return azuT('docs.minimal', '簡潔版'); },
      enabled: ['header', 'badges', 'install', 'license'],
      extras: [],
    },
    standard: {
      get label() { return azuT('docs.standard_open_source', '標準開源版'); },
      enabled: ['header', 'badges', 'features', 'install', 'tree', 'dev', 'license'],
      extras: [],
    },
    full: {
      get label() { return azuT('docs.full_docs', '完整文件版'); },
      enabled: ['header', 'badges', 'features', 'install', 'usage', 'config', 'tree', 'dev', 'contributing', 'changelog', 'faq', 'license'],
      extras: ['usage', 'config', 'contributing', 'changelog', 'faq'],
    },
  };

  function applyTemplatePreset(presetKey) {
    const tpl = TEMPLATE_PRESETS[presetKey];
    const host = $('sectionList');
    if (!tpl || !host) return;
    saveCurrentLangToState();
    // Ensure required extra preset blocks exist
    tpl.extras.forEach((pid) => {
      const preset = EXTRA_PRESETS.find((p) => p.id === pid);
      if (preset && !host.querySelector(`.rds-vblock[data-block-id="${preset.id}"]`)) {
        const card = buildPresetBlockCard(preset);
        card.classList.remove('open');
        insertCardAt(card);
      }
    });
    const enabledSet = new Set(tpl.enabled);
    host.querySelectorAll('.rds-vblock[data-block-id]').forEach((card) => {
      const id = card.dataset.blockId;
      if (card.dataset.customBlock === '1') return;
      const cb = card.querySelector(`[data-block-en="${id}"]`);
      if (cb) cb.checked = enabledSet.has(id);
    });
    loadLangIntoDom(state.editingLang);
    syncBlockOrderFromDom();
    renderPaletteGrid();
    recordHistory(true);
    schedulePreview();
    toast(azuT('docs.applied_block_preset', { p1: tpl.label }, '已套用「{p1}」積木組合'), 'ok');
  }

  /* ---- Per-Language Content Sync ---- */
  function langFromFilename(fname) {
    const m = String(fname || '').match(/^README\.(.+)\.md$/);
    return m ? canonicalizeLang(m[1]) : 'en';
  }

  function ensureLangBucket(lang) {
    const code = canonicalizeLang(lang || 'en') || 'en';
    if (!state.langContent[code] || typeof state.langContent[code] !== 'object') {
      state.langContent[code] = { custom_blocks: {} };
    }
    if (!state.langContent[code].custom_blocks || typeof state.langContent[code].custom_blocks !== 'object') {
      state.langContent[code].custom_blocks = {};
    }
    return state.langContent[code];
  }

  function saveCurrentLangToState() {
    const bucket = ensureLangBucket(state.editingLang);
    LANG_TEXT_FIELDS.forEach((f) => {
      const el = $(f.id);
      if (el) bucket[f.key] = el.value || '';
    });
    EXTRA_PRESETS.forEach((p) => {
      const el = $(p.fieldId);
      if (el) bucket[p.payloadKey] = el.value || '';
    });
    document.querySelectorAll('#sectionList .rds-vblock[data-custom-block="1"]').forEach((card) => {
      const cid = card.dataset.blockId;
      if (!cid) return;
      bucket.custom_blocks[cid] = {
        title: card.querySelector('[data-custom-title]')?.value || '',
        body: card.querySelector('[data-custom-body]')?.value || '',
      };
    });
  }

  function updateEditingLangPill() {
    const pill = $('editingLangPill');
    if (!pill) return;
    const isPrimary = state.editingLang.toLowerCase() === 'en';
    pill.textContent = isPrimary
      ? azuT('docs.editing', { p1: state.editingLang, p2: state.languages.length }, '編輯：{p1}（{p2} 語系）')
      : azuT('docs.editing_blank_inherits_primary', { p1: state.editingLang }, '編輯：{p1}（留空沿用主檔）');
    pill.className = isPrimary ? 'azu-pill' : 'azu-pill ok';
  }

  function loadLangIntoDom(lang) {
    state.editingLang = canonicalizeLang(lang || 'en') || 'en';
    const bucket = ensureLangBucket(state.editingLang);
    const primary = ensureLangBucket('en');
    const isPrimary = state.editingLang.toLowerCase() === 'en';
    LANG_TEXT_FIELDS.forEach((f) => {
      const el = $(f.id);
      if (el) el.value = bucket[f.key] || '';
    });
    EXTRA_PRESETS.forEach((p) => {
      const el = $(p.fieldId);
      if (el) el.value = bucket[p.payloadKey] || '';
    });
    document.querySelectorAll('#sectionList .rds-vblock[data-custom-block="1"]').forEach((card) => {
      const cid = card.dataset.blockId;
      const curCb = (bucket.custom_blocks && bucket.custom_blocks[cid]) || {};
      const priCb = (primary.custom_blocks && primary.custom_blocks[cid]) || {};
      const tEl = card.querySelector('[data-custom-title]');
      const bEl = card.querySelector('[data-custom-body]');
      if (tEl) {
        tEl.value = curCb.title || '';
        tEl.placeholder = (!isPrimary && priCb.title) ? azuT('docs.blank_inherits_primary', { p1: priCb.title }, '留空沿用主檔：{p1}') : azuT('docs.e_g_architecture', '例如 Architecture');
      }
      if (bEl) bEl.value = curCb.body || '';
    });
    document.querySelectorAll('#sectionList textarea[data-azu-ta-expanded="1"]').forEach((ta) => {
      if (typeof ta._azuFitExpanded === 'function') ta._azuFitExpanded();
    });
    updateEditingLangPill();
    updateBlockSummaries();
  }

  /* ---- Undo / Redo History Engine ---- */
  function captureSnapshot() {
    saveCurrentLangToState();
    const cards = Array.from(document.querySelectorAll('#sectionList .rds-vblock[data-block-id]'));
    const blocks = cards.map((card) => {
      const id = card.dataset.blockId;
      const cb = card.querySelector(`[data-block-en="${id}"]`);
      return {
        id,
        enabled: cb ? cb.checked : true,
        open: card.classList.contains('open'),
        isCustom: card.dataset.customBlock === '1',
      };
    });
    const badges = Array.from(document.querySelectorAll('#badgesBox input:checked')).map((i) => i.value);
    return JSON.stringify({
      blocks,
      projectName: $('projectNameInp')?.value || '',
      repoSlug: $('repoSlugInp')?.value || '',
      langContent: state.langContent,
      editingLang: state.editingLang,
      badges,
      languages: state.languages.slice(),
      partial: Boolean($('partialUpdateCb')?.checked),
      customSeq: state.customSeq,
    });
  }

  function updateUndoRedoButtons() {
    if ($('undoBtn')) $('undoBtn').disabled = state.undoStack.length <= 1;
    if ($('redoBtn')) $('redoBtn').disabled = state.redoStack.length === 0;
  }

  function recordHistory(immediate) {
    if (state.restoringHistory) return;
    const commit = () => {
      const snap = captureSnapshot();
      if (state.undoStack.length && state.undoStack[state.undoStack.length - 1] === snap) return;
      state.undoStack.push(snap);
      if (state.undoStack.length > 40) state.undoStack.shift();
      state.redoStack = [];
      updateUndoRedoButtons();
    };
    if (immediate) {
      clearTimeout(state.historyTimer);
      commit();
    } else {
      clearTimeout(state.historyTimer);
      state.historyTimer = setTimeout(commit, 350);
    }
  }

  function applySnapshot(snapJson) {
    if (!snapJson) return;
    let snap;
    try { snap = JSON.parse(snapJson); } catch (_) { return; }
    state.restoringHistory = true;
    try {
      const list = $('sectionList');
      if (list && Array.isArray(snap.blocks)) {
        const keepIds = new Set(snap.blocks.map((b) => b.id));
        Array.from(list.querySelectorAll('.rds-vblock[data-block-id]')).forEach((card) => {
          const id = card.dataset.blockId;
          const isDynamic = card.dataset.customBlock === '1' || EXTRA_PRESETS.some((p) => p.id === id);
          if (isDynamic && !keepIds.has(id)) card.remove();
        });
        snap.blocks.forEach((b) => {
          let card = list.querySelector(`.rds-vblock[data-block-id="${b.id}"]`);
          if (!card) {
            if (b.isCustom) {
              card = buildCustomBlockCard(b.id, '', '');
            } else {
              const preset = EXTRA_PRESETS.find((p) => p.id === b.id);
              if (preset) card = buildPresetBlockCard(preset);
            }
          }
          if (!card) return;
          list.appendChild(card);
          const cb = card.querySelector(`[data-block-en="${b.id}"]`);
          if (cb) cb.checked = b.enabled !== false;
          card.classList.toggle('open', Boolean(b.open));
          card.classList.toggle('disabled', b.enabled === false);
        });
      }
      if ($('projectNameInp')) $('projectNameInp').value = snap.projectName || '';
      if ($('repoSlugInp')) $('repoSlugInp').value = snap.repoSlug || '';
      if (snap.langContent && typeof snap.langContent === 'object') {
        state.langContent = JSON.parse(JSON.stringify(snap.langContent));
      }
      if (Array.isArray(snap.badges)) {
        const set = new Set(snap.badges);
        document.querySelectorAll('#badgesBox input[type="checkbox"]').forEach((cb) => {
          cb.checked = set.has(cb.value);
        });
      }
      if (Array.isArray(snap.languages) && snap.languages.length) {
        state.languages = snap.languages.slice();
      }
      if ($('partialUpdateCb')) $('partialUpdateCb').checked = Boolean(snap.partial);
      if (Number.isFinite(snap.customSeq)) state.customSeq = snap.customSeq;
      loadLangIntoDom(snap.editingLang || 'en');
      syncBlockOrderFromDom();
      renderPaletteGrid();
      renderLangPicker();
      updateUndoRedoButtons();
      schedulePreview();
    } finally {
      state.restoringHistory = false;
    }
  }

  function doUndo() {
    if (state.undoStack.length <= 1) return;
    const cur = state.undoStack.pop();
    state.redoStack.push(cur);
    applySnapshot(state.undoStack[state.undoStack.length - 1]);
  }

  function doRedo() {
    if (!state.redoStack.length) return;
    const next = state.redoStack.pop();
    state.undoStack.push(next);
    applySnapshot(next);
  }

  function getCurrentLicenseSpdx() {
    return (state.selectedLicenseDetail && state.selectedLicenseDetail.spdx_id)
      || (state.licenses.find((x) => x.key === state.selectedLicenseKey) || {}).spdx_id
      || 'MIT';
  }

  /* ---- Non-overlapping Pre-Write Check & Content Studio Block Helpers ---- */
  function updatePrecheckBar() {
    const bar = $('rdsPrecheckBar');
    if (!bar) return;
    const missing = [];
    if (state.mode === 'license') {
      if (!($('copyrightYearInp')?.value || '').trim()) missing.push(azuT('docs.copyright_year', '版權年份'));
      if (!($('copyrightAuthorInp')?.value || '').trim()) missing.push(azuT('docs.author_organization', '作者／組織名稱'));
    } else {
      if (!($('projectNameInp')?.value || '').trim()) missing.push(azuT('docs.project_name', '專案名稱'));
      if (!($('repoSlugInp')?.value || '').trim()) missing.push('GitHub Repo Slug');
    }
    if (missing.length) {
      bar.textContent = azuT('docs.pre_write_check_is_not_filled_in', { p1: missing.join('、') }, '寫入前檢查：尚未填寫 {p1}。');
      bar.hidden = false;
    } else {
      bar.textContent = '';
      bar.hidden = true;
    }
  }

  function _rdsPortalPop(anchorBtn, popEl, alignRight) {
    if (typeof window.azuPortalPopover === 'function') {
      window.azuPortalPopover(anchorBtn, popEl, { align: alignRight ? 'right' : 'left', offset: 4, fallbackWidth: 220, fallbackHeight: 160 });
    }
  }
  function _rdsRestorePop(ownerWrap, popEl) {
    if (typeof window.azuRestorePopover === 'function') window.azuRestorePopover(ownerWrap, popEl);
  }

  function closeAllMdDrawers(exceptDrawer) {
    document.querySelectorAll('.rds-md-drawer.open').forEach((d) => {
      if (d !== exceptDrawer) {
        d.classList.remove('open');
        if (d._rdsPop) {
          d._rdsPop.classList.remove('rds-pop-portal-open');
          _rdsRestorePop(d, d._rdsPop);
        }
      }
    });
  }

  function applyMdAction(ta, act) {
    if (!ta) return;
    const start = ta.selectionStart ?? ta.value.length;
    const end = ta.selectionEnd ?? ta.value.length;
    const sel = ta.value.slice(start, end);
    let inserted = '';
    let caretStart = start;
    let caretEnd = start;
    if (act.wrap) {
      const inner = sel || act.placeholder || '';
      inserted = act.wrap[0] + inner + act.wrap[1];
      caretStart = start + act.wrap[0].length;
      caretEnd = caretStart + inner.length;
    } else if (act.prefix) {
      const inner = sel || act.placeholder || '';
      const lines = inner.split('\n').map((l) => (l ? act.prefix + l : act.prefix)).join('\n');
      inserted = lines;
      caretStart = start + act.prefix.length;
      caretEnd = start + inserted.length;
    } else if (act.insert) {
      inserted = act.insert;
      caretStart = caretEnd = start + inserted.length;
    }
    ta.focus();
    ta.setRangeText(inserted, start, end, 'end');
    ta.setSelectionRange(caretStart, caretEnd);
    ta.dispatchEvent(new Event('input', { bubbles: true }));
  }

  function attachMdToolbar(ta) {
    if (!ta || ta.dataset.rdsMdBarBound === '1') return;
    ta.dataset.rdsMdBarBound = '1';
    const bar = document.createElement('div');
    bar.className = 'rds-md-bar';
    MD_DRAWERS.forEach((drw) => {
      const wrap = document.createElement('div');
      wrap.className = 'rds-md-drawer';
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'rds-md-drawer-btn';
      btn.textContent = drw.label;
      const pop = document.createElement('div');
      pop.className = 'rds-md-drawer-pop';
      drw.items.forEach((item) => {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'rds-md-chip';
        chip.textContent = item.label;
        chip.addEventListener('click', (ev) => {
          ev.stopPropagation();
          applyMdAction(ta, item);
          wrap.classList.remove('open');
          pop.classList.remove('rds-pop-portal-open');
          _rdsRestorePop(wrap, pop);
        });
        pop.appendChild(chip);
      });
      wrap._rdsPop = pop;
      pop.addEventListener('click', (ev) => ev.stopPropagation());
      btn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        const willOpen = !wrap.classList.contains('open');
        closeAllMdDrawers(wrap);
        wrap.classList.toggle('open', willOpen);
        if (willOpen) {
          pop.classList.add('rds-pop-portal-open');
          _rdsPortalPop(btn, pop, false);
        } else {
          pop.classList.remove('rds-pop-portal-open');
          _rdsRestorePop(wrap, pop);
        }
      });
      wrap.appendChild(btn);
      wrap.appendChild(pop);
      bar.appendChild(wrap);
    });
    ta.parentNode.insertBefore(bar, ta);
  }

  function setSelectedBlock(blockId) {
    state.selectedBlockId = blockId || '';
    document.querySelectorAll('#sectionList .rds-vblock[data-block-id]').forEach((c) => {
      c.classList.toggle('is-selected', c.dataset.blockId === state.selectedBlockId);
    });
  }

  function enhanceBlockHeader(card) {
    if (!card || card.dataset.rdsEnhanced === '1') return;
    card.dataset.rdsEnhanced = '1';
    const id = card.dataset.blockId || '';
    const head = card.querySelector('.rds-vblock-head');
    if (!head) return;

    // 1. Insert type pill right before title
    if (!head.querySelector('.rds-type-pill')) {
      const meta = CORE_BLOCK_META[id];
      const isCustom = card.dataset.customBlock === '1';
      const pill = document.createElement('span');
      pill.className = 'rds-type-pill' + (meta ? ' is-core' : (isCustom ? ' is-custom' : ''));
      pill.textContent = meta ? meta.pill : (isCustom ? azuT('docs.custom_pill', '自訂') : azuT('docs.extra', '擴充'));
      const titleEl = head.querySelector('.rds-vblock-title');
      if (titleEl) head.insertBefore(pill, titleEl);
    }

    // 2. Insert compact move up / down buttons before delete or chevron
    if (!head.querySelector('.rds-vblock-acts')) {
      const acts = document.createElement('span');
      acts.className = 'rds-vblock-acts';
      acts.innerHTML = `<button type="button" class="rds-vblock-act" data-block-move="up" title="${azuT('docs.move_block_up', '上移此積木')}">${azuSvg("arrowUp", "12px", "↑")}</button>`
        + `<button type="button" class="rds-vblock-act" data-block-move="down" title="${azuT('docs.move_block_down', '下移此積木')}">${azuSvg("arrowDown", "12px", "↓")}</button>`;
      const anchor = head.querySelector('.rds-vblock-del') || head.querySelector('.rds-vblock-chev');
      if (anchor) head.insertBefore(acts, anchor);
      else head.appendChild(acts);
    }
  }

  function syncBlockMoveButtons() {
    const cards = Array.from(document.querySelectorAll('#sectionList .rds-vblock[data-block-id]'));
    cards.forEach((card, idx) => {
      enhanceBlockHeader(card);
      const up = card.querySelector('[data-block-move="up"]');
      const down = card.querySelector('[data-block-move="down"]');
      if (up) up.disabled = idx === 0;
      if (down) down.disabled = idx === cards.length - 1;
    });
  }

  function moveBlockCard(card, dir) {
    if (!card || !card.parentNode) return;
    if (dir === 'up' && card.previousElementSibling) {
      card.previousElementSibling.before(card);
    } else if (dir === 'down' && card.nextElementSibling) {
      card.nextElementSibling.after(card);
    } else {
      return;
    }
    syncBlockOrderFromDom();
    recordHistory(true);
    schedulePreview();
    if (typeof window.azuScrollCardIntoView === 'function') {
      window.azuScrollCardIntoView(null, card, { align: 'nearest', padTop: 12, sync: true });
    } else {
      card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }

  /* ---- Block Summaries, Palette & Pointer Drag ---- */
  function updateBlockSummaries() {
    const setSum = (id, text) => {
      const el = document.querySelector(`[data-block-sum="${id}"]`);
      if (el) el.textContent = text;
    };
    const name = ($('projectNameInp')?.value || '').trim() || azuT('docs.untitled', '未命名');
    const slug = ($('repoSlugInp')?.value || '').trim();
    setSum('header', slug ? `${name} · ${slug}` : name);

    const bCount = document.querySelectorAll('#badgesBox input:checked').length;
    setSum('badges', bCount ? azuT('docs.selected', { p1: bCount }, '已選 {p1} 項') : azuT('docs.none_selected', '未選取'));

    const feats = ($('featuresInp')?.value || '').split('\n').map((x) => x.trim()).filter(Boolean);
    setSum('features', feats.length ? azuT('docs.highlight_s', { p1: feats.length }, '{p1} 項亮點') : azuT('docs.default_highlights', '預設亮點'));

    const inst = ($('installCmdInp')?.value || '').trim();
    setSum('install', inst ? azuT('docs.custom_cmd', '自訂指令') : azuT('docs.auto_inferred', { p1: state.stack }, '自動推斷（{p1}）'));

    const treeLines = (state.treeText || '').split('\n').filter((x) => x.trim()).length;
    setSum('tree', treeLines ? azuT('docs.tree_line_s', { p1: treeLines }, '{p1} 行結構') : azuT('common.shared.to_scan', '待掃描'));

    const dev = ($('devCmdInp')?.value || '').trim();
    setSum('dev', dev ? azuT('docs.custom_cmd', '自訂指令') : azuT('docs.auto_inferred', { p1: state.stack }, '自動推斷（{p1}）'));

    setSum('license', getCurrentLicenseSpdx());

    EXTRA_PRESETS.forEach((p) => {
      const inp = $(p.fieldId);
      if (!inp) return;
      const v = (inp.value || '').trim();
      setSum(p.id, v ? azuT('docs.custom_line_s', { p1: v.split(/\r?\n/).filter(Boolean).length }, '自訂（{p1} 行）') : p.emptyHint);
    });

    document.querySelectorAll('#sectionList .rds-vblock[data-custom-block="1"]').forEach((card) => {
      const id = card.dataset.blockId;
      const t = (card.querySelector('[data-custom-title]')?.value || '').trim();
      const b = (card.querySelector('[data-custom-body]')?.value || '').trim();
      const titleEl = card.querySelector('.rds-vblock-title');
      if (titleEl) titleEl.textContent = t || azuT('docs.custom_block', '自訂區塊');
      setSum(id, b ? azuT('docs.line_s', { p1: b.split(/\r?\n/).filter(Boolean).length }, '{p1} 行內容') : azuT('docs.no_content_yet', '尚未填寫內容'));
    });
    updatePrecheckBar();
  }

  function syncBlockOrderFromDom() {
    const host = $('sectionList');
    if (!host) return;
    const cards = Array.from(host.querySelectorAll('.rds-vblock[data-block-id]'));
    state.sections = cards.map((card) => {
      const id = card.dataset.blockId;
      const cb = card.querySelector(`[data-block-en="${id}"]`);
      const enabled = cb ? cb.checked : true;
      card.classList.toggle('disabled', !enabled);
      return { id, enabled };
    });
    if ($('cntBlocks')) $('cntBlocks').textContent = String(state.sections.length);
    syncBlockMoveButtons();
    updateBlockSummaries();
  }

  function clearDropIndicators() {
    document.querySelectorAll('#sectionList .rds-vblock').forEach((c) => {
      c.classList.remove('drop-before', 'drop-after', 'dragging-card');
    });
  }

  function createBlockCard({ id, title, bodyHtml, isCustom = false }) {
    const card = document.createElement('div');
    card.className = 'rds-vblock open';
    card.dataset.blockId = id;
    if (isCustom) card.dataset.customBlock = '1';
    card.innerHTML = `
      <div class="rds-vblock-head" data-block-toggle="${esc(id)}" title="${azuT('docs.drag_header_to_reorder_click_to_expa', '拖曳標題列調整順序，點擊展開或收合')}">
        <span class="rds-drag-grip" title="${azuT('docs.drag_header_to_reorder_block', '拖曳標題列調整積木順序')}">⠿</span>
        <input type="checkbox" checked data-block-en="${esc(id)}" title="${azuT('docs.enable_disable_this_block', '啟用／停用此積木')}" />
        <span class="rds-vblock-title">${esc(title)}</span>
        <span class="rds-vblock-summary" data-block-sum="${esc(id)}"></span>
        <button type="button" class="rds-vblock-del" data-block-remove="1" title="${azuT('docs.remove_block', '移除此區塊')}">${svgHtml('trash', 13)}</button>
        <span class="rds-vblock-chev">${svgHtml('chevronRight', 13)}</span>
      </div>
      <div class="rds-vblock-body">${bodyHtml}</div>`;
    hydrateIcons(card);
    enhanceBlockHeader(card);
    card.querySelectorAll('.rds-vblock-body textarea').forEach((ta) => attachMdToolbar(ta));
    card.querySelectorAll('.rds-vblock-body input, .rds-vblock-body textarea').forEach((el) => {
      el.addEventListener('input', () => {
        updateBlockSummaries();
        recordHistory(false);
        schedulePreview();
      });
    });
    return card;
  }

  function buildPresetBlockCard(preset) {
    return createBlockCard({
      id: preset.id,
      title: preset.label,
      bodyHtml: `
        <div class="rds-field">
          <label for="${esc(preset.fieldId)}">${esc(azuT('docs.block_content_md_lbl', { p1: preset.label }, '{p1}內容（Markdown）'))}</label>
          <textarea id="${esc(preset.fieldId)}" class="azu-input${preset.mono ? ' mono' : ''}" rows="${preset.rows}" placeholder="${esc(preset.placeholder)}"></textarea>
        </div>`,
    });
  }

  function buildCustomBlockCard(cid, title, body) {
    return createBlockCard({
      id: cid,
      title: title || azuT('docs.custom_block', '自訂區塊'),
      isCustom: true,
      bodyHtml: `
        <div class="rds-field">
          <label>${azuT('docs.block_title', '區塊標題')}</label>
          <input class="azu-input" data-custom-title="1" value="${esc(title || '')}" placeholder="${azuT('docs.e_g_architecture', '例如 Architecture')}" />
        </div>
        <div class="rds-field">
          <label>${azuT('docs.block_content_markdown', '區塊內容（Markdown）')}</label>
          <textarea class="azu-input mono" data-custom-body="1" rows="3" placeholder="${azuT('docs.enter_custom_markdown_tables_or_code', '輸入自由 Markdown 內容、表格或程式碼區塊…')}">${esc(body || '')}</textarea>
        </div>`,
    });
  }

  function insertCardAt(card, targetCard, insertAfter) {
    const list = $('sectionList');
    if (!list || !card) return;
    if (targetCard && targetCard.parentNode === list) {
      if (insertAfter) targetCard.after(card);
      else targetCard.before(card);
    } else {
      const selCard = state.selectedBlockId
        ? list.querySelector(`.rds-vblock[data-block-id="${state.selectedBlockId}"]`)
        : null;
      if (selCard && selCard.parentNode === list) {
        selCard.after(card);
      } else {
        const licCard = list.querySelector('.rds-vblock[data-block-id="license"]');
        if (licCard) list.insertBefore(card, licCard);
        else list.appendChild(card);
      }
    }
  }

  function addPresetBlock(presetId, targetCard, insertAfter) {
    const preset = EXTRA_PRESETS.find((p) => p.id === presetId);
    const list = $('sectionList');
    if (!preset || !list) return;
    if (list.querySelector(`.rds-vblock[data-block-id="${preset.id}"]`)) return;
    const card = buildPresetBlockCard(preset);
    insertCardAt(card, targetCard, insertAfter);
    syncBlockOrderFromDom();
    renderPaletteGrid();
    recordHistory(true);
    if (typeof window.azuScrollCardIntoView === 'function') {
      window.azuScrollCardIntoView(null, card, { align: 'nearest', padTop: 12, sync: true });
    } else {
      card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    schedulePreview();
  }

  function addCustomBlock(targetCard, insertAfter, presetSpec) {
    const list = $('sectionList');
    if (!list) return;
    state.customSeq += 1;
    const cid = `custom_${state.customSeq}`;
    const title = (presetSpec && presetSpec.defaultTitle) || azuT('docs.custom_block_2', { p1: state.customSeq }, '自訂區塊 {p1}');
    const body = (presetSpec && presetSpec.body) || '';
    const card = buildCustomBlockCard(cid, title, body);
    insertCardAt(card, targetCard, insertAfter);
    setSelectedBlock(cid);
    syncBlockOrderFromDom();
    recordHistory(true);
    const customTa = card.querySelector('textarea[data-custom-body]');
    if (typeof window.azuScrollCardIntoView === 'function') {
      if (customTa) { try { customTa.focus({ preventScroll: true }); } catch { customTa.focus(); } }
      window.azuScrollCardIntoView(null, card, { align: 'nearest', padTop: 12, sync: true });
    } else {
      card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      customTa?.focus();
    }
    schedulePreview();
  }

  function renderPaletteGrid() {
    const grid = $('rdsPaletteGrid');
    if (!grid) return;
    const existing = new Set(Array.from(document.querySelectorAll('#sectionList .rds-vblock[data-block-id]')).map((c) => c.dataset.blockId));
    const itemsHtml = EXTRA_PRESETS.map((p) => {
      const added = existing.has(p.id);
      return `<button type="button" class="rds-palette-item" data-pal-preset="${esc(p.id)}" ${added ? 'disabled' : ''} title="${esc(added ? azuT('docs.block_already_in_list', '此積木已在清單中') : azuT('docs.click_to_add_or_drag_into_block_list', '點擊加入，或拖曳至下方積木清單'))}">
        <span class="rds-palette-title">${svgHtml('plus', 11)}<span>${esc(p.label)}</span></span>
        <span class="rds-palette-desc">${added ? esc(azuT('docs.added_badge', '已加入')) : esc(p.desc)}</span>
      </button>`;
    }).join('');
    const customHtml = `<button type="button" class="rds-palette-item custom-item" data-pal-custom="1" title="${azuT('docs.click_to_add_custom_markdown_block_o', '點擊新增自訂 Markdown 積木，或拖曳至下方清單')}">
      <span class="rds-palette-title">${svgHtml('plus', 12)}<span>${azuT('docs.custom_markdown_block', '自訂 Markdown 積木')}</span></span>
      <span class="rds-palette-desc">${azuT('docs.custom_title_content_multiple_allowe', '自由標題與內容（可新增多個）')}</span>
    </button>`;
    grid.innerHTML = itemsHtml + customHtml;
    hydrateIcons(grid);
    const mdGrid = $('rdsMdBlockGrid');
    if (mdGrid) {
      mdGrid.innerHTML = FREEFORM_MD_BLOCKS.map((b) => `
        <button type="button" class="rds-palette-item" data-pal-md="${esc(b.kind)}" title="${esc(azuT('docs.insert_block_below_tip', { p1: b.label }, '插入「{p1}」積木至目前選取積木下方'))}">
          <span class="rds-palette-title">${svgHtml('plus', 11)}<span>${esc(b.label)}</span></span>
          <span class="rds-palette-desc">${esc(b.desc)}</span>
        </button>`).join('');
      hydrateIcons(mdGrid);
    }
  }


  function syncLangHint() {
    updateEditingLangPill();
  }

  function canonicalizeLang(rawCode) {
    const code = String(rawCode || '').trim();
    const matched = PRESET_LANGS.find((l) => l.code.toLowerCase() === code.toLowerCase());
    return matched ? matched.code : code;
  }

  function hasLang(code) {
    const low = String(code || '').toLowerCase();
    return state.languages.some((c) => c.toLowerCase() === low);
  }

  function renderLangPicker() {
    syncLangHint();
    const list = $('langPresetList');
    if (!list) return;
    const presetLow = new Set(PRESET_LANGS.map((l) => l.code.toLowerCase()));
    const customCodes = state.languages.filter((c) => !presetLow.has(c.toLowerCase()));
    const rows = PRESET_LANGS.map((l) => {
      const checked = hasLang(l.code);
      return `<label class="azu-chk-row">
        <input type="checkbox" data-lang-toggle="${esc(l.code)}" ${checked ? 'checked' : ''} ${l.primary ? 'disabled' : ''} />
        <span>${esc(l.label)}</span>
      </label>`;
    });
    customCodes.forEach((code) => {
      rows.push(`<label class="azu-chk-row">
        <input type="checkbox" data-lang-toggle="${esc(code)}" checked />
        <span>${esc(code)}（README.${esc(code)}.md）</span>
      </label>`);
    });
    list.innerHTML = rows.join('');
  }

  function toggleLanguage(rawCode, enabled) {
    const code = canonicalizeLang(rawCode);
    if (!code || code.toLowerCase() === 'en') return;
    saveCurrentLangToState();
    if (enabled) {
      if (!hasLang(code)) state.languages.push(code);
    } else {
      state.languages = state.languages.filter((c) => c.toLowerCase() !== code.toLowerCase());
      if (!state.languages.length) state.languages = ['en'];
      if (state.editingLang.toLowerCase() === code.toLowerCase()) {
        state.activeFile = 'README.md';
        loadLangIntoDom('en');
      }
    }
    renderLangPicker();
    recordHistory(true);
    schedulePreview();
  }

  function addCustomLanguage(rawCode) {
    const code = canonicalizeLang(rawCode);
    if (!code) return;
    if (!LANG_CODE_RE.test(code)) {
      toast(azuT('docs.invalid_language_code_e_g_ja_fr_de_p', '語系代碼格式不正確（範例：ja、fr、de、pt-BR）'), 'error');
      return;
    }
    if (hasLang(code)) {
      toast(azuT('docs.language_already_exists', { p1: code }, '語系 {p1} 已存在'), 'info');
      return;
    }
    saveCurrentLangToState();
    state.languages.push(code);
    if ($('customLangInp')) $('customLangInp').value = '';
    state.activeFile = `README.${code}.md`;
    loadLangIntoDom(code);
    renderLangPicker();
    recordHistory(true);
    runPreview();
  }

  function bindBlockInteractions() {
    const host = $('sectionList');
    const palGrid = $('rdsPaletteGrid');
    if (!host) return;

    host.addEventListener('change', (e) => {
      const cb = e.target && e.target.closest('[data-block-en]');
      if (!cb) return;
      syncBlockOrderFromDom();
      recordHistory(true);
      schedulePreview();
    });

    host.addEventListener('click', (e) => {
      const moveBtn = e.target && e.target.closest('[data-block-move]');
      if (moveBtn) {
        e.stopPropagation();
        const card = moveBtn.closest('.rds-vblock');
        if (card) {
          setSelectedBlock(card.dataset.blockId);
          moveBlockCard(card, moveBtn.dataset.blockMove);
        }
        return;
      }
      const delBtn = e.target && e.target.closest('[data-block-remove]');
      if (delBtn) {
        e.stopPropagation();
        const card = delBtn.closest('.rds-vblock');
        if (card) {
          if (state.selectedBlockId === card.dataset.blockId) setSelectedBlock('');
          card.remove();
        }
        syncBlockOrderFromDom();
        renderPaletteGrid();
        recordHistory(true);
        schedulePreview();
        return;
      }
      const clickedCard = e.target && e.target.closest('.rds-vblock[data-block-id]');
      if (clickedCard) setSelectedBlock(clickedCard.dataset.blockId);
      if (e.target && e.target.closest('input, button, textarea, select, label')) return;
      const hd = e.target && e.target.closest('[data-block-toggle]');
      if (!hd) return;
      const card = hd.closest('.rds-vblock');
      if (card) {
        const nowOpen = card.classList.toggle('open');
        if (nowOpen && card.dataset.blockId) scrollPreviewToBlock(card.dataset.blockId);
      }
    });

    host.addEventListener('focusin', (e) => {
      const card = e.target && e.target.closest('.rds-vblock[data-block-id]');
      if (card && card.dataset.blockId) {
        setSelectedBlock(card.dataset.blockId);
        scrollPreviewToBlock(card.dataset.blockId);
      }
    });

    const mdGrid = $('rdsMdBlockGrid');
    if (mdGrid) {
      mdGrid.addEventListener('click', (e) => {
        const btn = e.target && e.target.closest('[data-pal-md]');
        if (!btn) return;
        const spec = FREEFORM_MD_BLOCKS.find((b) => b.kind === btn.dataset.palMd);
        addCustomBlock(null, true, spec);
      });
    }

    document.addEventListener('click', () => closeAllMdDrawers(null));

    if (palGrid) {
      palGrid.addEventListener('click', (e) => {
        const presetBtn = e.target && e.target.closest('[data-pal-preset]');
        if (presetBtn && !presetBtn.disabled) {
          addPresetBlock(presetBtn.dataset.palPreset);
          return;
        }
        if (e.target && e.target.closest('[data-pal-custom]')) {
          addCustomBlock();
        }
      });
    }

    const resolveDropTarget = (hitEl, y) => {
      const card = hitEl && hitEl.closest ? hitEl.closest('#sectionList .rds-vblock[data-block-id]') : null;
      if (!card) return null;
      const rect = card.getBoundingClientRect();
      return { card, isAfter: y >= rect.top + rect.height / 2 };
    };

    if (typeof window.azuBindPointerDrag === 'function') {
      // Content Studio style pointer-drag reorder on #sectionList
      window.azuBindPointerDrag(host, {
        ignoreSelector: 'input, textarea, select, option, button, a, label',
        onStart: (ev) => {
          const hd = ev.target && ev.target.closest('.rds-vblock-head');
          const card = hd && hd.closest('.rds-vblock[data-block-id]');
          if (!card) return null;
          card.classList.add('dragging-card');
          const title = card.querySelector('.rds-vblock-title')?.textContent || azuT('docs.blocks', '積木');
          return { card, label: title };
        },
        onMove: (session, _x, y, hitEl) => {
          host.querySelectorAll('.rds-vblock').forEach((c) => c.classList.remove('drop-before', 'drop-after'));
          const t = resolveDropTarget(hitEl, y);
          if (!t || t.card === session.card) return;
          t.card.classList.add(t.isAfter ? 'drop-after' : 'drop-before');
        },
        onDrop: (session, _x, y, hitEl) => {
          const t = resolveDropTarget(hitEl, y);
          clearDropIndicators();
          if (!t || t.card === session.card) return;
          if (t.isAfter) t.card.after(session.card);
          else t.card.before(session.card);
          syncBlockOrderFromDom();
          recordHistory(true);
          schedulePreview();
        },
        onCancel: () => clearDropIndicators(),
      });

      // Content Studio style pointer-drag from Palette directly into #sectionList
      if (palGrid) {
        window.azuBindPointerDrag(palGrid, {
          ignoreSelector: 'input, textarea, select',
          onStart: (ev) => {
            const pBtn = ev.target && ev.target.closest('[data-pal-preset]');
            if (pBtn && !pBtn.disabled) {
              const preset = EXTRA_PRESETS.find((x) => x.id === pBtn.dataset.palPreset);
              return preset ? { kind: 'preset', presetId: preset.id, label: `+ ${preset.label}` } : null;
            }
            const cBtn = ev.target && ev.target.closest('[data-pal-custom]');
            if (cBtn) return { kind: 'custom', label: azuT('docs.custom_markdown_block_2', '+ 自訂 Markdown 積木') };
            return null;
          },
          onMove: (_session, _x, y, hitEl) => {
            host.querySelectorAll('.rds-vblock').forEach((c) => c.classList.remove('drop-before', 'drop-after'));
            const t = resolveDropTarget(hitEl, y);
            if (t) t.card.classList.add(t.isAfter ? 'drop-after' : 'drop-before');
          },
          onDrop: (session, _x, y, hitEl) => {
            const t = resolveDropTarget(hitEl, y);
            clearDropIndicators();
            if (!t && !(hitEl && hitEl.closest && hitEl.closest('#sectionList'))) return;
            if (session.kind === 'preset') addPresetBlock(session.presetId, t && t.card, t && t.isAfter);
            else if (session.kind === 'custom') addCustomBlock(t && t.card, t && t.isAfter);
          },
          onCancel: () => clearDropIndicators(),
        });
      }
    }

    syncBlockOrderFromDom();
    renderPaletteGrid();
  }

  /* ---- License Picker ---- */
  function renderLicenseOptions() {
    const sel = $('licenseSelect');
    if (!sel) return;
    sel.innerHTML = state.licenses.map((lic) => {
      const tag = lic.bundled ? azuT('docs.lic_bundled_tag', ' [常用]') : (lic.cached ? azuT('docs.lic_cached_tag', ' [已快取]') : '');
      return `<option value="${esc(lic.key)}" ${lic.key === state.selectedLicenseKey ? 'selected' : ''}>${esc(lic.name)} (${esc(lic.spdx_id)})${tag}</option>`;
    }).join('');
    if (typeof window.azuCreateSearchablePicker === 'function' && !state.licPicker) {
      state.licPicker = window.azuCreateSearchablePicker(sel, {
        searchPlaceholder: azuT('docs.search_spdx_licenses_e_g_mit_apache', '搜尋 SPDX 授權條款（如 MIT、Apache、GPL）…'),
      });
    } else if (state.licPicker && typeof state.licPicker.sync === 'function') {
      state.licPicker.sync();
    }
  }

  function renderLicenseMeta(detail) {
    if (!detail) return;
    if ($('licDescTxt')) {
      const rawDesc = detail.summary || detail.description || azuT('docs.license', { p1: detail.name || detail.spdx_id }, '{p1} 授權條款');
      $('licDescTxt').textContent = typeof window.azuTranslateText === 'function' ? window.azuTranslateText(rawDesc) : rawDesc;
    }
    const pg = $('licPermGroup');
    if (!pg) return;
    const mkRow = (label, arr, cls) => {
      if (!arr || !arr.length) return '';
      return `<div class="rds-perm-row"><span class="rds-perm-lbl">${label}</span><div class="rds-chips">${
        arr.map((x) => `<span class="azu-pill ${cls}">${esc(x)}</span>`).join('')
      }</div></div>`;
    };
    pg.innerHTML = [
      mkRow(azuT('docs.allowed', '允許'), detail.permissions, 'ok'),
      mkRow(azuT('docs.conditions', '條件'), detail.conditions, 'warn'),
      mkRow(azuT('docs.limitations', '限制'), detail.limitations, 'err'),
    ].filter(Boolean).join('') || '<span style="color:var(--muted);">' + azuT('docs.license_details_will_appear_once_ful', '條款詳情將於載入完整內容後顯示。') + '</span>';
    if (typeof window.azuApplyI18n === 'function') window.azuApplyI18n(pg);
  }

  async function selectLicense(key) {
    state.selectedLicenseKey = key || 'mit';
    try {
      const res = await apiPost('/api/docs/licenses', { key: state.selectedLicenseKey, allow_remote: true });
      state.selectedLicenseDetail = res.license || null;
      renderLicenseMeta(state.selectedLicenseDetail);
      if (state.selectedLicenseDetail && state.selectedLicenseDetail.fetch_error) {
        toast(azuT('docs.unable_to_fetch_remote_full_text', { p1: state.selectedLicenseDetail.fetch_error }, '無法連線取得遠端全文：{p1}'), 'warn');
      }
    } catch (err) {
      toast(err.message || String(err), 'error');
    }
    updateBlockSummaries();
    schedulePreview();
  }

  /* ---- Payload & Preview ---- */
  function collectPayload() {
    saveCurrentLangToState();
    const primary = ensureLangBucket('en');
    const badges = Array.from(document.querySelectorAll('#badgesBox input:checked')).map((i) => i.value);
    const licSpdx = getCurrentLicenseSpdx();
    const customBlocks = {};
    document.querySelectorAll('#sectionList .rds-vblock[data-custom-block="1"]').forEach((card) => {
      const cid = card.dataset.blockId;
      if (!cid) return;
      const priCb = (primary.custom_blocks && primary.custom_blocks[cid]) || {};
      customBlocks[cid] = {
        title: (priCb.title || '').trim(),
        body: priCb.body || '',
      };
    });
    const payload = {
      target_dir: ($('targetDir')?.value || '').trim(),
      targets: state.mode === 'license' ? ['license'] : ['readme'],
      project_name: ($('projectNameInp')?.value || '').trim(),
      repo_slug: ($('repoSlugInp')?.value || '').trim(),
      description: (primary.description || '').trim(),
      features: primary.features || '',
      install_cmd: primary.install_cmd || '',
      dev_cmd: primary.dev_cmd || '',
      lang_content: state.langContent,
      badges,
      ci_workflow: state.ciWorkflow,
      stack: state.stack,
      has_contributing: state.hasContributing,
      sections: state.sections.filter((s) => s.enabled).map((s) => s.id),
      custom_blocks: customBlocks,
      tree_text: state.treeText,
      languages: state.languages.slice(),
      bilingual: state.languages.length > 1,
      partial_update: Boolean($('partialUpdateCb')?.checked),
      license_key: state.selectedLicenseKey,
      license_spdx: licSpdx,
      year: ($('copyrightYearInp')?.value || '').trim(),
      author: ($('copyrightAuthorInp')?.value || '').trim(),
      allow_remote: true,
      raw_overrides: Object.assign({}, state.rawOverrides),
    };
    EXTRA_PRESETS.forEach((p) => {
      payload[p.payloadKey] = primary[p.payloadKey] || '';
    });
    return payload;
  }

  function renderPreviewPane() {
    const fileTabs = $('previewFileTabs');
    const names = Object.keys(state.previewFiles || {});
    if (!names.includes(state.activeFile)) {
      state.activeFile = state.mode === 'license' && names.includes('LICENSE') ? 'LICENSE' : (names[0] || '');
    }
    if (fileTabs) {
      fileTabs.innerHTML = names.map((n) => {
        const m = state.mode === 'readme' && n.match(/^README\.(.+)\.md$/);
        const rmHtml = m ? `<span class="rds-tab-x" data-rm-lang="${esc(m[1])}" title="${esc(azuT('docs.remove_lang_tip', { p1: m[1] }, '移除語系 {p1}'))}">×</span>` : '';
        return `<button type="button" class="azu-seg-btn ${n === state.activeFile ? 'active' : ''}" data-pfile="${esc(n)}" role="tab" aria-selected="${n === state.activeFile}"><span>${esc(n)}</span>${rmHtml}</button>`;
      }).join('');
      fileTabs.querySelectorAll('[data-rm-lang]').forEach((x) => {
        x.addEventListener('click', (e) => {
          e.stopPropagation();
          toggleLanguage(x.dataset.rmLang, false);
        });
      });
      fileTabs.querySelectorAll('[data-pfile]').forEach((b) => {
        b.addEventListener('click', () => {
          const nextFile = b.dataset.pfile;
          if (state.mode === 'readme' && nextFile !== state.activeFile) {
            saveCurrentLangToState();
            state.activeFile = nextFile;
            loadLangIntoDom(langFromFilename(nextFile));
          } else {
            state.activeFile = nextFile;
          }
          renderPreviewPane();
        });
      });
    }

    const info = state.previewFiles[state.activeFile] || {};
    const changedBadge = $('previewChangedBadge');
    if (changedBadge) {
      changedBadge.style.display = info.changed ? 'inline-flex' : 'none';
      changedBadge.className = `azu-pill ${info.partial_fallback ? 'warn' : 'ok'}`;
      changedBadge.textContent = info.partial_applied
        ? azuT('docs.partial_update', '局部更新')
        : (info.partial_fallback ? azuT('docs.no_marker_full_overwrite', '無標記（整份覆寫）') : (info.exists ? azuT('docs.has_changes', '有變更') : azuT('docs.new_file', '新檔案')));
    }

    const renderEl = $('previewRenderEl');
    const rawEl = $('previewRawEl');
    const resetOvBtn = $('resetRawOverrideBtn');
    const hasOv = Boolean(state.activeFile && Object.prototype.hasOwnProperty.call(state.rawOverrides, state.activeFile));
    if (resetOvBtn) resetOvBtn.style.display = hasOv ? 'inline-flex' : 'none';
    if (renderEl) renderEl.style.display = state.pview === 'render' ? 'block' : 'none';
    if (rawEl) rawEl.style.display = state.pview === 'raw' ? 'block' : 'none';

    const content = hasOv ? state.rawOverrides[state.activeFile] : (info.content || '');
    if (state.pview === 'render' && renderEl) {
      if (state.activeFile === 'LICENSE') {
        renderEl.innerHTML = `<pre class="rds-code-pre">${esc(content)}</pre>`;
      } else {
        renderEl.innerHTML = renderMarkdownForPreview(content);
      }
    } else if (state.pview === 'raw' && rawEl) {
      if (rawEl.value !== content) rawEl.value = content;
    }
  }

  async function runPreview() {
    updateBlockSummaries();
    try {
      const res = await apiPost('/api/docs/preview', collectPayload());
      state.previewFiles = res.files || {};
      renderPreviewPane();
    } catch (err) {
      toast(err.message || String(err), 'error');
    }
  }

  function schedulePreview() {
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(runPreview, 240);
  }

  async function fetchTreeText() {
    const res = await apiPost('/api/docs/tree', {
      target_dir: ($('targetDir')?.value || '').trim(),
      max_depth: 2,
    });
    state.treeText = res.tree || '';
    return state.treeText;
  }

  async function runDetect() {
    const dir = ($('targetDir')?.value || '').trim();
    const bar = $('detectSummaryBar');
    if (bar) bar.textContent = azuT('common.shared.detecting', '偵測中…');
    try {
      const d = await apiPost('/api/docs/detect', { target_dir: dir });
      if ($('targetDir') && d.target_dir) $('targetDir').value = d.target_dir;
      if ($('projectNameInp')) $('projectNameInp').value = d.project_name || '';
      if ($('repoSlugInp')) $('repoSlugInp').value = d.repo_slug || '';
      if ($('copyrightYearInp')) $('copyrightYearInp').value = String(d.year || new Date().getFullYear());
      if ($('copyrightAuthorInp')) $('copyrightAuthorInp').value = d.author || 'AZUSTOCK';
      updatePrecheckBar();
      state.stack = d.stack || 'generic';
      state.ciWorkflow = (Array.isArray(d.workflows) && d.workflows[0]) || '';
      state.hasContributing = Boolean(d.has_contributing);

      const exReadme = d.existing_readme || {};
      const exLic = d.existing_license || {};
      if ($('partialUpdateCb')) $('partialUpdateCb').checked = Boolean(exReadme.has_azu_markers);
      const detLangs = Array.isArray(exReadme.detected_langs)
        ? exReadme.detected_langs.map(canonicalizeLang).filter((c) => c && c.toLowerCase() !== 'en')
        : [];
      if (detLangs.length) {
        const seen = new Set(['en']);
        state.languages = ['en'];
        detLangs.forEach((c) => {
          const low = c.toLowerCase();
          if (!seen.has(low)) { seen.add(low); state.languages.push(c); }
        });
      } else if (exReadme.has_zh_readme) {
        state.languages = ['en', 'zh-Hant'];
      } else {
        state.languages = ['en'];
      }

      // Reverse-import existing README content across all detected languages
      state.langContent = {};
      const imported = (d.imported_readme && typeof d.imported_readme === 'object') ? d.imported_readme : {};
      const host = $('sectionList');
      if (host) {
        Array.from(host.querySelectorAll('.rds-vblock[data-block-id]')).forEach((card) => {
          const id = card.dataset.blockId;
          if (card.dataset.customBlock === '1' || EXTRA_PRESETS.some((p) => p.id === id)) card.remove();
        });
      }
      const importedExtras = new Set();
      const importedCustomIds = new Map();
      Object.entries(imported).forEach(([rawLang, data]) => {
        if (!data || typeof data !== 'object') return;
        const lcode = canonicalizeLang(rawLang) || 'en';
        const bucket = ensureLangBucket(lcode);
        LANG_TEXT_FIELDS.forEach((f) => {
          if (typeof data[f.key] === 'string' && data[f.key].trim()) bucket[f.key] = data[f.key];
        });
        EXTRA_PRESETS.forEach((p) => {
          if (typeof data[p.payloadKey] === 'string' && data[p.payloadKey].trim()) {
            bucket[p.payloadKey] = data[p.payloadKey];
            importedExtras.add(p.id);
          }
        });
        if (Array.isArray(data.extra_sections)) {
          data.extra_sections.forEach((s) => importedExtras.add(s));
        }
        if (data.custom_blocks && typeof data.custom_blocks === 'object') {
          Object.entries(data.custom_blocks).forEach(([cid, cb]) => {
            if (!cb || typeof cb !== 'object') return;
            bucket.custom_blocks[cid] = { title: cb.title || '', body: cb.body || '' };
            if (!importedCustomIds.has(cid)) importedCustomIds.set(cid, cb.title || cid);
            const m = String(cid).match(/^custom_(\d+)$/);
            if (m) state.customSeq = Math.max(state.customSeq, Number(m[1]));
          });
        }
      });
      const priBucket = ensureLangBucket('en');
      if (!priBucket.description && d.description) priBucket.description = d.description;

      importedExtras.forEach((pid) => {
        const preset = EXTRA_PRESETS.find((p) => p.id === pid);
        if (preset && host && !host.querySelector(`.rds-vblock[data-block-id="${preset.id}"]`)) {
          const card = buildPresetBlockCard(preset);
          card.classList.remove('open');
          insertCardAt(card);
        }
      });
      importedCustomIds.forEach((title, cid) => {
        if (host && !host.querySelector(`.rds-vblock[data-block-id="${cid}"]`)) {
          const card = buildCustomBlockCard(cid, title, '');
          card.classList.remove('open');
          insertCardAt(card);
        }
      });
      loadLangIntoDom(hasLang(state.editingLang) ? state.editingLang : 'en');
      syncBlockOrderFromDom();
      renderPaletteGrid();
      renderLangPicker();

      if (exLic.spdx_id) {
        const matched = state.licenses.find((x) => x.spdx_id.toLowerCase() === String(exLic.spdx_id).toLowerCase());
        if (matched) {
          state.selectedLicenseKey = matched.key;
          if ($('licenseSelect')) $('licenseSelect').value = matched.key;
          if (state.licPicker && typeof state.licPicker.sync === 'function') state.licPicker.sync();
        }
      }
      if ($('existingLicHint')) {
        const yrTxt = exLic.year_range ? ` (${exLic.year_range})` : '';
        $('existingLicHint').textContent = exLic.exists
          ? azuT('docs.existing_license', { p1: exLic.spdx_id || azuT('docs.unknown', '未知'), p2: yrTxt }, '現有 LICENSE：{p1}{p2}')
          : azuT('docs.no_license_file_exists_in_the_target', '目標專案尚未建立 LICENSE 檔案。');
      }

      if (bar) {
        const pills = [];
        pills.push(exReadme.exists
          ? `<span class="azu-pill ok">README</span>`
          : `<span class="azu-pill err">${azuT('docs.missing_readme', '缺 README')}</span>`);
        pills.push(exLic.exists
          ? `<span class="azu-pill ok">${esc(exLic.spdx_id || 'LICENSE')}</span>`
          : `<span class="azu-pill err">${azuT('docs.missing_license', '缺 LICENSE')}</span>`);
        pills.push(`<span class="azu-pill">${esc(state.stack)}${d.latest_tag ? ` · ${esc(d.latest_tag)}` : ''}</span>`);
        bar.innerHTML = pills.join('');
      }

      await fetchTreeText();
      await selectLicense(state.selectedLicenseKey);
      state.undoStack = [captureSnapshot()];
      state.redoStack = [];
      updateUndoRedoButtons();
    } catch (err) {
      if (bar) bar.textContent = azuT('docs.detection_failed', { p1: err.message || err }, '偵測失敗：{p1}');
      toast(err.message || String(err), 'error');
    }
  }

  function setSidebarCollapsed(collapsed) {
    const ws = $('rdsSplit');
    if (ws) ws.classList.toggle('side-collapsed', collapsed);
    if ($('sideExpandBtn')) $('sideExpandBtn').style.display = collapsed ? 'inline-flex' : 'none';
    try { localStorage.setItem('rds_side_collapsed', collapsed ? '1' : '0'); } catch (_) {}
  }

  function switchMode(mode) {
    state.mode = mode;
    $('tabReadmeBtn')?.classList.toggle('active', mode === 'readme');
    $('tabReadmeBtn')?.setAttribute('aria-selected', mode === 'readme' ? 'true' : 'false');
    $('tabLicenseBtn')?.classList.toggle('active', mode === 'license');
    $('tabLicenseBtn')?.setAttribute('aria-selected', mode === 'license' ? 'true' : 'false');
    const isReadme = mode === 'readme';
    if ($('rdsReadmeToolbar')) $('rdsReadmeToolbar').style.display = isReadme ? 'flex' : 'none';
    if ($('rdsPaletteTray') && !isReadme) {
      $('rdsPaletteTray').classList.remove('open');
      $('togglePaletteBtn')?.setAttribute('aria-expanded', 'false');
    }
    if ($('langPickerWrap')) $('langPickerWrap').style.display = isReadme ? 'inline-flex' : 'none';
    $('langPickerPop')?.classList.remove('open');
    _rdsRestorePop($('langPickerWrap'), $('langPickerPop'));
    if ($('paneReadmeForm')) $('paneReadmeForm').style.display = isReadme ? 'block' : 'none';
    if ($('paneLicenseForm')) $('paneLicenseForm').style.display = isReadme ? 'none' : 'block';
    if ($('writeBtnLabel')) $('writeBtnLabel').textContent = mode === 'readme' ? azuT('docs.write_readme', '寫入 README') : azuT('docs.write_license', '寫入 LICENSE');
    state.activeFile = mode === 'license' ? 'LICENSE' : 'README.md';
    runPreview();
  }

  async function init() {
    ['descInp', 'featuresInp', 'installCmdInp', 'devCmdInp'].forEach((id) => attachMdToolbar($(id)));
    syncBlockMoveButtons();
    setSelectedBlock(state.selectedBlockId);
    bindBlockInteractions();

    try {
      if (localStorage.getItem('rds_side_collapsed') === '1') setSidebarCollapsed(true);
    } catch (_) {}

    $('sideCollapseBtn')?.addEventListener('click', () => setSidebarCollapsed(true));
    $('sideExpandBtn')?.addEventListener('click', () => setSidebarCollapsed(false));

    $('undoBtn')?.addEventListener('click', doUndo);
    $('redoBtn')?.addEventListener('click', doRedo);

    $('rdsTemplatePresets')?.addEventListener('click', (e) => {
      const btn = e.target && e.target.closest('[data-tpl-preset]');
      if (btn) applyTemplatePreset(btn.dataset.tplPreset);
    });

    $('togglePaletteBtn')?.addEventListener('click', () => {
      const tray = $('rdsPaletteTray');
      if (!tray) return;
      const open = tray.classList.toggle('open');
      $('togglePaletteBtn')?.setAttribute('aria-expanded', open ? 'true' : 'false');
    });

    $('expandAllBlocksBtn')?.addEventListener('click', () => {
      document.querySelectorAll('#sectionList .rds-vblock').forEach((c) => c.classList.add('open'));
    });
    $('collapseAllBlocksBtn')?.addEventListener('click', () => {
      document.querySelectorAll('#sectionList .rds-vblock').forEach((c) => c.classList.remove('open'));
    });
    $('jumpLicenseTabBtn')?.addEventListener('click', () => switchMode('license'));

    if (typeof window.azuBindSplitter === 'function') {
      window.azuBindSplitter({
        handle: $('rdsSplitter'),
        target: $('rdsSplit'),
        cssVar: '--rds-side-w',
        side: 'left',
        min: 280,
        max: 600,
        defaultValue: '370px',
        storageKey: 'rds_split_left',
      });
    }

    $('tabReadmeBtn')?.addEventListener('click', () => switchMode('readme'));
    $('tabLicenseBtn')?.addEventListener('click', () => switchMode('license'));

    const triggerDetect = () => withBusy($('detectBtn'), azuT('common.shared.detecting', '偵測中…'), runDetect);
    $('detectBtn')?.addEventListener('click', triggerDetect);
    $('targetDir')?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        triggerDetect();
      }
    });

    document.addEventListener('keydown', (e) => {
      const mod = e.ctrlKey || e.metaKey;
      if (!mod || e.altKey) return;
      const key = e.key.toLowerCase();
      if (key === 's') {
        e.preventDefault();
        $('writeBtn')?.click();
        return;
      }
      if (state.mode !== 'readme') return;
      const inEditable = Boolean(e.target && e.target.closest('input, textarea, [contenteditable="true"]'));
      if (inEditable) return;
      if (key === 'z' && !e.shiftKey) {
        e.preventDefault();
        doUndo();
      } else if (key === 'y' || (key === 'z' && e.shiftKey)) {
        e.preventDefault();
        doRedo();
      }
    });

    if (typeof window.azuBindBrowseFolder === 'function' && $('browseDirBtn')) {
      window.azuBindBrowseFolder($('browseDirBtn'), $('targetDir'), () => runDetect());
    } else {
      $('browseDirBtn')?.addEventListener('click', () => withBusy($('browseDirBtn'), azuT('docs.selecting', '選擇中…'), async () => {
        try {
          const res = await apiPost('/api/browse-folder', { initial_dir: ($('targetDir')?.value || '').trim() });
          if (res && res.path && $('targetDir')) {
            $('targetDir').value = res.path;
            await runDetect();
          }
        } catch (err) {
          toast(err.message || String(err), 'error');
        }
      }));
    }

    document.querySelectorAll('[data-pview]').forEach((b) => {
      b.addEventListener('click', () => {
        state.pview = b.dataset.pview;
        document.querySelectorAll('[data-pview]').forEach((x) => {
          const on = x === b;
          x.classList.toggle('active', on);
          x.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        renderPreviewPane();
      });
    });

    README_FIELD_IDS.forEach((id) => {
      $(id)?.addEventListener('input', () => {
        updatePrecheckBar();
        recordHistory(false);
        schedulePreview();
      });
    });
    LICENSE_FIELD_IDS.forEach((id) => {
      $(id)?.addEventListener('input', () => {
        updatePrecheckBar();
        schedulePreview();
      });
    });
    $('badgesBox')?.addEventListener('change', () => { recordHistory(true); schedulePreview(); });
    renderLangPicker();
    $('addLangBtn')?.addEventListener('click', (e) => {
      e.stopPropagation();
      const pop = $('langPickerPop');
      const wrap = $('langPickerWrap');
      if (!pop) return;
      const open = pop.classList.toggle('open');
      $('addLangBtn')?.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open) _rdsPortalPop($('addLangBtn'), pop, true);
      else _rdsRestorePop(wrap, pop);
    });
    $('langPickerPop')?.addEventListener('click', (e) => e.stopPropagation());
    document.addEventListener('click', (e) => {
      const wrap = $('langPickerWrap');
      const pop = $('langPickerPop');
      if (wrap && !wrap.contains(e.target) && !(pop && pop.contains(e.target))) {
        pop?.classList.remove('open');
        _rdsRestorePop(wrap, pop);
        $('addLangBtn')?.setAttribute('aria-expanded', 'false');
      }
    });
    $('langPresetList')?.addEventListener('change', (e) => {
      const cb = e.target && e.target.closest('[data-lang-toggle]');
      if (!cb) return;
      toggleLanguage(cb.dataset.langToggle, cb.checked);
    });
    $('addCustomLangBtn')?.addEventListener('click', () => addCustomLanguage($('customLangInp')?.value));
    $('customLangInp')?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        addCustomLanguage($('customLangInp')?.value);
      }
    });
    $('partialUpdateCb')?.addEventListener('change', () => { recordHistory(true); schedulePreview(); });

    $('licenseSelect')?.addEventListener('change', (e) => selectLicense(e.target.value));
    if (typeof window.azuUpgradeSelectToPicker === 'function') {
      window.azuUpgradeSelectToPicker('licenseSelect', { width: '100%', maxWidth: '100%' });
    }
    $('loadRemoteLicBtn')?.addEventListener('click', () => withBusy($('loadRemoteLicBtn'), azuT('common.status.loading', '載入中…'), async () => {
      try {
        const res = await apiPost('/api/docs/licenses', { remote: true });
        state.licenses = res.licenses || state.licenses;
        renderLicenseOptions();
        toast(res.remote_error ? azuT('docs.loaded_offline_list_remote_failed', { p1: res.remote_error }, '已載入離線清單（遠端失敗：{p1}）') : azuT('docs.loaded_spdx_license_s', { p1: state.licenses.length }, '已載入 {p1} 份 SPDX 條款'), res.remote_error ? 'warn' : 'ok');
      } catch (err) {
        toast(err.message || String(err), 'error');
      }
    }));

    const triggerScanTree = (btn) => withBusy(btn, azuT('common.shared.scanning', '掃描中…'), async () => {
      try {
        await fetchTreeText();
        await runPreview();
        toast(azuT('docs.directory_tree_updated', '目錄樹已更新'), 'ok');
      } catch (err) {
        toast(err.message || String(err), 'error');
      }
    });
    $('scanTreeBtn')?.addEventListener('click', () => triggerScanTree($('scanTreeBtn')));
    $('scanTreeInlineBtn')?.addEventListener('click', () => triggerScanTree($('scanTreeInlineBtn')));

    $('copyPreviewBtn')?.addEventListener('click', async () => {
      const info = state.previewFiles[state.activeFile];
      if (!info || !info.content) return;
      await window.azuCopyTextWithToast(info.content, azuT('docs.copied_content', { p1: state.activeFile }, '已複製 {p1} 內容'));
    });

    $('downloadPreviewBtn')?.addEventListener('click', () => {
      const info = state.previewFiles[state.activeFile];
      if (!info || !info.content) return;
      const fname = state.activeFile || 'README.md';
      if (typeof window.azuDownloadFile === 'function') {
        window.azuDownloadFile(fname, info.content, 'text/plain;charset=utf-8');
        return;
      }
      const blob = new Blob([info.content], { type: 'text/plain;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = fname;
      a.click();
      URL.revokeObjectURL(a.href);
    });

    $('previewRawEl')?.addEventListener('input', () => {
      const fname = state.activeFile;
      if (!fname) return;
      const val = $('previewRawEl').value;
      state.rawOverrides[fname] = val;
      if (!state.previewFiles[fname]) state.previewFiles[fname] = { rel_path: fname };
      state.previewFiles[fname].content = val;
      state.previewFiles[fname].new_text = val;
      const oldTxt = state.previewFiles[fname].old_text ?? '';
      state.previewFiles[fname].changed = (val !== oldTxt);
      if ($('resetRawOverrideBtn')) $('resetRawOverrideBtn').style.display = 'inline-flex';
      const changedBadge = $('previewChangedBadge');
      if (changedBadge) {
        changedBadge.style.display = state.previewFiles[fname].changed ? 'inline-flex' : 'none';
      }
    });

    $('resetRawOverrideBtn')?.addEventListener('click', () => {
      if (state.activeFile) delete state.rawOverrides[state.activeFile];
      runPreview();
    });

    const executeWrite = async (diffOverrides) => {
      const payload = collectPayload();
      if (diffOverrides && typeof diffOverrides === 'object' && Object.keys(diffOverrides).length) {
        payload.raw_overrides = Object.assign({}, payload.raw_overrides || {}, diffOverrides);
      }
      const res = await apiPost('/api/docs/write', payload);
      const w = res.written || [];
      if (w.length) {
        state.rawOverrides = {};
        toast(azuT('docs.wrote', { p1: w.join('、'), p2: res.backed_up && res.backed_up.length ? '（已自動備份至 .azu-backups）' : '' }, '已寫入 {p1}{p2}'), 'ok');
        await runDetect();
      } else {
        toast(azuT('docs.content_matches_disk_no_changes_writ', '內容與磁碟檔案一致，未寫入變更'), 'info');
      }
    };

    $('writeBtn')?.addEventListener('click', () => withBusy($('writeBtn'), azuT('docs.checking_diff', '檢查差異…'), async () => {
      try {
        const res = await apiPost('/api/docs/preview', collectPayload());
        const fileList = Array.isArray(res.files) ? res.files : Object.values(res.files || {});
        const changedFiles = fileList.filter((f) => f && f.changed);
        if (!changedFiles.length) {
          toast(azuT('docs.content_matches_files_on_disk_nothin', '內容與磁碟檔案一致，無需寫入變更'), 'info');
          return;
        }
        if (window.AzuDiffUI && typeof window.AzuDiffUI.openDiffModal === 'function') {
          window.AzuDiffUI.openDiffModal({
            title: state.mode === 'license' ? azuT('docs.confirm_write_diff_license', '寫入前 Diff 確認 — LICENSE') : azuT('docs.confirm_write_diff_readme', '寫入前 Diff 確認 — README'),
            files: changedFiles.map((f) => ({
              rel_path: f.rel_path,
              status: f.status || (f.exists ? 'modified' : 'added'),
              has_changes: true,
              added: Number(f.added || 0),
              removed: Number(f.removed || 0),
              diff_text: f.diff_text || f.diff || '',
              old_text: f.old_text ?? null,
              new_text: f.new_text ?? f.content ?? '',
            })),
            confirmLabel: azuT('docs.confirm_write_files', '確認寫入檔案'),
            allowRevertBlock: true,
            onConfirm: async (_modalFiles, meta) => {
              await executeWrite(meta && meta.overrides);
            },
          });
        } else {
          await executeWrite();
        }
      } catch (err) {
        toast(err.message || String(err), 'error');
      }
    }));

    const applyRepoDir = (dir) => {
      const inp = $('targetDir');
      if (!dir || !inp || inp.readOnly) return;
      const norm = typeof window.azuNormPath === 'function' ? window.azuNormPath : (s) => String(s || '').trim();
      if (norm(inp.value) !== norm(dir)) {
        inp.value = dir;
        runDetect();
      }
    };
    if (typeof window.azuOnActiveRepo === 'function') {
      window.azuOnActiveRepo(applyRepoDir);
    }

    try {
      const licRes = await apiPost('/api/docs/licenses', {});
      state.licenses = licRes.licenses || [];
      renderLicenseOptions();
    } catch (_) {}

    const applyTabFromQuery = (rawQuery) => {
      try {
        const q = new URLSearchParams(rawQuery || '');
        const tab = (q.get('tab') || '').toLowerCase();
        if (tab === 'readme' || tab === 'license') switchMode(tab);
      } catch (_) {}
    };
    window.addEventListener('message', (ev) => {
      if (ev && ev.data && ev.data.type === 'azu-tool-activated' && ev.data.query) {
        applyTabFromQuery(ev.data.query);
      }
    });

    const params = new URLSearchParams(window.location.search);
    const qsDir = params.get('target_dir') || params.get('dir') || params.get('root') || '';
    if (qsDir && $('targetDir')) {
      $('targetDir').value = qsDir;
    } else {
      try {
        const def = await apiGet('/api/docs/default-root');
        const isLocked = Boolean(def && def.locked);
        const hubActive = (!isLocked && typeof window.azuGetActiveRepo === 'function' ? window.azuGetActiveRepo() : '') || '';
        if ($('targetDir')) {
          $('targetDir').value = hubActive || (def && def.root) || '';
          if (isLocked) $('targetDir').readOnly = true;
        }
        if (isLocked && $('browseDirBtn')) $('browseDirBtn').style.display = 'none';
      } catch (_) {}
    }

    await runDetect();
    applyTabFromQuery(window.location.search);
  }

  document.addEventListener('DOMContentLoaded', init);
  window.addEventListener('azu:langchange', () => { try { updateEditingLangPill(); updatePrecheckBar(); updateBlockSummaries(); renderPaletteGrid(); syncLangHint(); } catch (_) {} });
})();
