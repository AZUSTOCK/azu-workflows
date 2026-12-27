// Shared heavy interactive modals (GitHub CLI setup wizard, Stepper modal, Settings modal)
// Loaded on demand by tool_runtime.inject_shared_ui() for pages that use these dialogs.
(function (global) {
  'use strict';
  const escHtml = (s) => (typeof global.azuEsc === 'function' ? global.azuEsc(s) : String(s == null ? '' : s));
  const azuPersistModalSize = (...args) => (typeof global.azuPersistModalSize === 'function' ? global.azuPersistModalSize(...args) : () => {});
  const azuGetConfirmPrefs = () => (typeof global.azuGetConfirmPrefs === 'function' ? global.azuGetConfirmPrefs() : {});
  const azuSetConfirmSuppressed = (k, v) => { if (typeof global.azuSetConfirmSuppressed === 'function') global.azuSetConfirmSuppressed(k, v); };
  const azuResetConfirmPrefs = () => { if (typeof global.azuResetConfirmPrefs === 'function') global.azuResetConfirmPrefs(); };
  const getConfirmRegistry = () => (Array.isArray(global.AZU_CONFIRM_REGISTRY) ? global.AZU_CONFIRM_REGISTRY : []);

  function _ghTr(s) {
    return typeof global.azuTranslateText === 'function' ? global.azuTranslateText(s) : s;
  }

  async function _postModalJson(url, body) {
    if (typeof global.azuFetch === 'function') {
      return await global.azuFetch(url, {
        method: 'POST',
        body: body || {},
        checkOk: false,
        silent: true,
        label: false,
      });
    }
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    return await r.json().catch(() => ({ ok: false, error: 'Invalid JSON response' }));
  }

  function _ensureGhWizardCss() {
    if (document.getElementById('azuGhWizStyle')) return;
    const st = document.createElement('style');
    st.id = 'azuGhWizStyle';
    st.textContent = [
      '#azuGhWizBackdrop .azu-modal,.azu-stepper-backdrop .azu-modal{width:min(1520px,calc(100vw - 20px));height:min(93vh,960px);max-height:96vh;min-width:min(700px,94vw);min-height:460px;resize:both;overflow:hidden;}',
      '.azu-gh-stepper{display:grid;grid-template-columns:repeat(var(--azu-step-cols,3),minmax(0,1fr));gap:6px;padding:7px 12px;border-bottom:1px solid var(--border);background:var(--panel-2,rgba(15,23,42,.55));flex:0 0 auto;}',
      '.azu-gh-step-pill{display:flex;align-items:center;gap:6px;padding:5px 8px;border-radius:8px;border:1px solid var(--border);background:rgba(148,163,184,.05);font-size:11.5px;font-weight:600;color:var(--muted);transition:border-color .15s,background .15s,color .15s;}',
      '.azu-gh-step-pill .num{width:18px;height:18px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:10.5px;border:1px solid currentColor;flex:0 0 auto;}',
      '.azu-gh-step-pill.ok{border-color:rgba(16,185,129,.45);background:rgba(16,185,129,.12);color:var(--ok,#10b981);}',
      '.azu-gh-step-pill.warn{border-color:rgba(245,158,11,.5);background:rgba(245,158,11,.12);color:var(--warn,#f59e0b);}',
      '.azu-gh-step-pill.err{border-color:rgba(239,68,68,.5);background:rgba(239,68,68,.12);color:var(--err,#f87171);}',
      '.azu-gh-split{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:var(--gh-wiz-left,440px) 8px minmax(0,1fr);gap:0;padding:10px 14px;overflow:hidden;}',
      '.azu-gh-left{display:flex;flex-direction:column;gap:10px;min-height:0;overflow-y:auto;overflow-x:hidden;padding:2px 6px 28px 2px;scrollbar-gutter:stable;scroll-behavior:smooth;position:relative;}',
      '.azu-stepper-backdrop .azu-gh-step-pill{cursor:pointer;user-select:none;}',
      '.azu-stepper-backdrop .azu-gh-step-pill:hover{border-color:rgba(148,163,184,.5);color:var(--text);}',
      '.azu-gh-step-pill.active{border-color:rgba(56,189,248,.65);background:rgba(56,189,248,.12);color:var(--accent,#7dd3fc);}',
      '.azu-gh-card{padding:11px 13px;border-radius:10px;border:1px solid var(--border);background:rgba(148,163,184,.04);display:flex;flex-direction:column;gap:7px;flex:0 0 auto;transition:border-color .18s,background .18s,box-shadow .18s;}',
      '.azu-gh-card.is-focus{border-color:rgba(56,189,248,.65);background:rgba(56,189,248,.06);box-shadow:0 0 0 1px rgba(56,189,248,.22) inset;}',
      '.azu-gh-card.is-done{border-color:rgba(16,185,129,.35);background:rgba(16,185,129,.04);}',
      '.azu-gh-card-hd.is-toggle{cursor:pointer;user-select:none;}',
      '.azu-gh-card-chev{display:inline-block;margin-right:4px;font-size:11px;color:var(--muted);transition:transform .15s;}',
      '.azu-gh-card-body{display:flex;flex-direction:column;gap:7px;}',
      '.azu-gh-card.is-collapsed .azu-gh-card-body{display:none;}',
      '.azu-gh-card.is-collapsed .azu-gh-card-chev{transform:rotate(-90deg);}',
      '.azu-gh-card-hd{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:13px;font-weight:700;}',
      '.azu-gh-card-desc{font-size:12px;color:var(--muted);line-height:1.45;}',
      '.azu-gh-privacy{font-size:11px;color:var(--muted);line-height:1.4;padding:6px 8px;border-radius:7px;background:rgba(56,189,248,.07);border:1px solid rgba(56,189,248,.22);}',
      '.azu-gh-cmd{padding:5px 8px;border-radius:7px;background:rgba(2,6,23,.6);border:1px solid var(--border);font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;overflow-x:auto;white-space:nowrap;color:var(--text);}',
      '.azu-gh-right{display:flex;flex-direction:column;min-height:0;border:1px solid var(--border);border-radius:10px;background:#020617;overflow:hidden;}',
      '.azu-gh-term-hd{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;border-bottom:1px solid var(--border);background:rgba(15,23,42,.9);font-size:12px;font-weight:600;}',
      '.azu-gh-device-bar{display:none;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:9px 12px;background:rgba(245,158,11,.14);border-bottom:1px solid rgba(245,158,11,.4);}',
      '.azu-gh-device-code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:16px;font-weight:800;letter-spacing:1.5px;color:var(--warn,#fbbf24);}',
      '.azu-gh-term-pre{flex:1 1 auto;min-height:0;margin:0;padding:12px;overflow:auto;color:#cbd5e1;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11.5px;line-height:1.5;white-space:pre-wrap;word-break:break-word;}',
      '.azu-stepper-rtabs{display:flex;align-items:center;gap:4px;min-width:0;}',
      '.azu-stepper-rtab{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:7px;border:1px solid transparent;background:transparent;color:var(--muted);font-size:12px;font-weight:600;cursor:pointer;transition:background .12s,color .12s,border-color .12s;}',
      '.azu-stepper-rtab:hover{color:var(--text);background:rgba(148,163,184,.1);}',
      '.azu-stepper-rtab.active{color:var(--text);background:rgba(56,189,248,.14);border-color:rgba(56,189,248,.38);}',
      '.azu-stepper-rpane{display:none;flex:1 1 auto;min-height:0;flex-direction:column;overflow:hidden;}',
      '.azu-stepper-rpane.active{display:flex;}',
      '@media (max-width:780px){.azu-gh-stepper{grid-template-columns:1fr;}.azu-gh-split{grid-template-columns:1fr;gap:10px;overflow-y:auto;overflow-x:hidden;}.azu-gh-left{overflow:visible;padding-bottom:8px;}.azu-gh-split>.azu-splitter{display:none;}#azuGhWizBackdrop .azu-modal,.azu-stepper-backdrop .azu-modal{height:auto;max-height:95vh;}.azu-gh-right{min-height:240px;}}',
    ].join('');
    document.head.appendChild(st);
  }

  function _ensureGhSetupDialog() {
    _ensureGhWizardCss();
    let bd = document.getElementById('azuGhWizBackdrop');
    if (bd) return bd;
    bd = document.createElement('div');
    bd.id = 'azuGhWizBackdrop';
    bd.className = 'azu-modal-backdrop';
    bd.setAttribute('role', 'dialog');
    bd.setAttribute('aria-modal', 'true');
    bd.innerHTML = [
      '<div class="azu-modal">',
        '<div class="azu-modal-head">',
          '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">',
            '<span data-svg="help"></span>',
            '<strong style="font-size:14.5px;">GitHub CLI (gh) Install &amp; Login Wizard</strong>',
            '<span id="azuGhOverallBadge" class="azu-pill warn">Checking</span>',
          '</div>',
          '<div class="azu-row" style="gap:6px;">',
            '<button type="button" id="azuGhOneClickBtn" class="azu-btn small primary">Install &amp; Sign In</button>',
            '<button type="button" id="azuGhRecheckBtn" class="azu-btn small"><span data-svg="refresh"></span><span>Re-check Status</span></button>',
            '<button type="button" id="azuGhCloseBtn" class="azu-btn small" aria-label="Close"><span data-svg="x"></span></button>',
          '</div>',
        '</div>',
        '<div class="azu-gh-stepper">',
          '<div id="azuGhStepper1" class="azu-gh-step-pill warn"><span class="num">1</span><span>Install gh CLI</span></div>',
          '<div id="azuGhStepper2" class="azu-gh-step-pill"><span class="num">2</span><span>Sign in to GitHub</span></div>',
          '<div id="azuGhStepper3" class="azu-gh-step-pill"><span class="num">3</span><span>Apply &amp; Verify</span></div>',
        '</div>',
        '<div class="azu-gh-split">',
          '<div class="azu-gh-left">',
            '<div class="azu-gh-card">',
              '<div class="azu-gh-card-hd">',
                '<span>1. Install GitHub CLI (gh)</span>',
                '<span id="azuGhStep1Badge" class="azu-pill warn">Not installed</span>',
              '</div>',
              '<div id="azuGhStep1Desc" class="azu-gh-card-desc">Runs the OS install command directly and streams progress in the terminal panel.</div>',
              '<div id="azuGhInstallCmdText" class="azu-gh-cmd">winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements</div>',
              '<div class="azu-row" style="gap:6px;flex-wrap:wrap;">',
                '<button type="button" id="azuGhAutoInstallBtn" class="azu-btn small primary">Install gh via winget</button>',
                '<button type="button" id="azuGhCopyInstallBtn" class="azu-btn small"><span data-svg="copy"></span><span>Copy Install Command</span></button>',
                '<a href="https://cli.github.com/" target="_blank" rel="noopener noreferrer" class="azu-btn small" style="text-decoration:none;"><span data-svg="externalLink"></span><span>Official Download Page</span></a>',
              '</div>',
            '</div>',
            '<div class="azu-gh-card">',
              '<div class="azu-gh-card-hd">',
                '<span>2. Sign in to GitHub</span>',
                '<span id="azuGhStep2Badge" class="azu-pill warn">Not signed in</span>',
              '</div>',
              '<div class="azu-gh-card-desc">Starts official browser OAuth device login directly in this wizard and extracts your one-time code.</div>',
              '<div id="azuGhAccountsList" style="display:none;flex-direction:column;gap:5px;margin:2px 0;"></div>',
              '<div id="azuGhScopesBox" style="display:none;flex-direction:column;gap:5px;padding:7px 9px;border-radius:7px;border:1px solid var(--border);background:rgba(148,163,184,.05);">',
                '<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">',
                  '<span style="font-size:11.5px;font-weight:700;color:var(--text);">Token Scopes</span>',
                  '<span id="azuGhProtoPill" class="azu-pill" style="display:none;font-size:10px;padding:1px 6px;"></span>',
                '</div>',
                '<div id="azuGhScopesPills" style="display:flex;flex-wrap:wrap;gap:4px;"></div>',
                '<div id="azuGhScopesWarn" style="display:none;font-size:11px;color:var(--warn,#f59e0b);"></div>',
                '<div class="azu-row" style="gap:6px;flex-wrap:wrap;margin-top:2px;">',
                  '<button type="button" id="azuGhRefreshScopesBtn" class="azu-btn small">Grant Common Scopes (repo / workflow)</button>',
                  '<a href="https://github.com/settings/tokens" target="_blank" rel="noopener noreferrer" class="azu-btn small" style="text-decoration:none;">GitHub Token Settings ↗</a>',
                '</div>',
              '</div>',
              '<div class="azu-row" style="gap:6px;flex-wrap:wrap;">',
                '<button type="button" id="azuGhRunLoginBtn" class="azu-btn small primary">Start Browser Sign-In</button>',
                '<button type="button" id="azuGhCopyLoginBtn" class="azu-btn small"><span data-svg="copy"></span><span>Copy Login Command</span></button>',
                '<button type="button" id="azuGhLogoutBtn" class="azu-btn small danger" style="display:none;">Sign Out</button>',
              '</div>',
              '<div class="azu-gh-privacy">Privacy: Uses official GitHub CLI OAuth stored in your OS credential store. AzuWorkflows never reads or stores passwords or tokens; revoke anytime with <code>gh auth logout</code>.</div>',
            '</div>',
            '<div class="azu-gh-card">',
              '<div class="azu-gh-card-hd">',
                '<span>3. Git Credentials, Author & Apply</span>',
                '<span id="azuGhStep3Badge" class="azu-pill">Pending</span>',
              '</div>',
              '<div id="azuGhHttpsBox" style="display:none;flex-direction:column;gap:5px;padding:7px 9px;border-radius:7px;border:1px solid var(--border);background:rgba(148,163,184,.05);">',
                '<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">',
                  '<span style="font-size:11.5px;font-weight:700;color:var(--text);">Git Push Credential Sync (HTTPS)</span>',
                  '<span id="azuGhHttpsBadge" class="azu-pill warn" style="font-size:10px;padding:1px 6px;">Not enabled</span>',
                '</div>',
                '<div class="azu-gh-card-desc" style="font-size:11px;">When enabled, HTTPS <code>git push / pull</code> automatically follows the active gh account without extra password prompts.</div>',
                '<div class="azu-row" style="gap:6px;flex-wrap:wrap;">',
                  '<button type="button" id="azuGhSetupGitBtn" class="azu-btn small">Enable Git Push Sync (HTTPS)</button>',
                '</div>',
              '</div>',
              '<div id="azuGhAuthorBox" style="display:none;flex-direction:column;gap:5px;padding:7px 9px;border-radius:7px;border:1px solid var(--border);background:rgba(148,163,184,.05);">',
                '<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">',
                  '<span style="font-size:11.5px;font-weight:700;color:var(--text);">Local Repo Commit Author <span id="azuGhAuthorRepo" style="font-weight:500;color:var(--muted);"></span></span>',
                  '<span id="azuGhAuthorBadge" class="azu-pill" style="font-size:10px;padding:1px 6px;"></span>',
                '</div>',
                '<div class="azu-gh-card-desc" style="font-size:11px;">Switching gh accounts does not change this repo&#39;s <code>git user.name / email</code>; apply it here when needed.</div>',
                '<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">',
                  '<input type="text" id="azuGhAuthorName" class="azu-input" placeholder="git user.name" style="font-size:11.5px;padding:4px 7px;" />',
                  '<input type="text" id="azuGhAuthorEmail" class="azu-input" placeholder="git user.email" style="font-size:11.5px;padding:4px 7px;" />',
                '</div>',
                '<div class="azu-row" style="gap:6px;flex-wrap:wrap;">',
                  '<button type="button" id="azuGhAuthorFillBtn" class="azu-btn small">Fill Active Account</button>',
                  '<button type="button" id="azuGhAuthorSaveBtn" class="azu-btn small primary">Apply to Local Repo</button>',
                '</div>',
              '</div>',
              '<div class="azu-gh-card-desc">Detected gh paths are added to the current Hub process PATH automatically (no Hub restart required).</div>',
              '<div class="azu-row" style="gap:6px;flex-wrap:wrap;">',
                '<button type="button" id="azuGhApplyNowBtn" class="azu-btn small">Apply &amp; Re-check Now</button>',
              '</div>',
            '</div>',
          '</div>',
          '<div class="azu-splitter" data-split-key="gh_wiz_left" data-split-var="--gh-wiz-left" data-split-min="300" data-split-other-min="320" data-tooltip="Drag to resize panels (double-click to reset)"></div>',
          '<div class="azu-gh-right">',
            '<div class="azu-gh-term-hd">',
              '<div style="display:flex;align-items:center;gap:8px;">',
                '<span>Live Terminal Output</span>',
                '<span id="azuGhTermState" class="azu-pill">Idle</span>',
              '</div>',
              '<div style="display:flex;align-items:center;gap:6px;">',
                '<button type="button" id="azuGhTermCopyBtn" class="azu-btn small" title="Copy terminal output">Copy</button>',
                '<button type="button" id="azuGhTermClearBtn" class="azu-btn small">Clear</button>',
              '</div>',
            '</div>',
            '<div id="azuGhDeviceBar" class="azu-gh-device-bar">',
              '<div><div style="font-size:11px;color:var(--muted);">One-time verification code</div><div id="azuGhDeviceCode" class="azu-gh-device-code">----</div></div>',
              '<button type="button" id="azuGhDeviceOpenBtn" class="azu-btn small primary"><span data-svg="externalLink"></span><span>Copy Code &amp; Open GitHub</span></button>',
            '</div>',
            '<pre id="azuGhTermOut" class="azu-gh-term-pre"></pre>',
          '</div>',
        '</div>',
        '<div class="azu-modal-foot" style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 16px;border-top:1px solid var(--border);">',
          '<span id="azuGhFootHint" style="font-size:12px;color:var(--muted);">Follow steps 1-2, then apply to refresh the panel.</span>',
          '<button type="button" id="azuGhDoneBtn" class="azu-btn small primary">Apply &amp; Close</button>',
        '</div>',
      '</div>',
    ].join('');
    document.body.appendChild(bd);
    if (typeof global.azuHydrateSvgs === 'function') global.azuHydrateSvgs(bd);
    if (typeof global.azuApplyI18n === 'function') global.azuApplyI18n(bd);
    if (typeof global.azuInitSplitters === 'function') global.azuInitSplitters();
    const modalEl = bd.querySelector('.azu-modal');
    azuPersistModalSize(modalEl, 'azu_modal_size_gh_setup', () => bd.classList.contains('open'));
    return bd;
  }


  function _azuCopyTerminalOutput(text, btnEl, onNotify) {
    if (typeof global.azuCopyTerminalOutput === 'function') {
      return global.azuCopyTerminalOutput(text, btnEl, { onNotify });
    }
    return typeof global.azuCopyText === 'function' ? global.azuCopyText(String(text == null ? '' : text)) : Promise.resolve(false);
  }

  const AZU_DEFAULT_STICKY_SEL = [
    '.azu-topbar',
    '.azu-block-toolbar',
    '.azu-sticky-bar',
    '.azu-preview-tabs',
    '.azu-precheck-bar',
    '.azu-inline-bar',
    '.azu-sticky-group-head',
    'thead',
  ].join(', ');

  function _azuIsDocScroller(el) {
    if (!el || typeof document === 'undefined') return false;
    return el === document.scrollingElement || el === document.documentElement || el === document.body;
  }

  function azuFindScrollParent(target) {
    if (!target) return null;
    let cur = target.parentElement;
    while (cur && !_azuIsDocScroller(cur)) {
      if (typeof global.getComputedStyle === 'function') {
        const ovY = global.getComputedStyle(cur).overflowY;
        if ((ovY === 'auto' || ovY === 'scroll' || ovY === 'overlay') && cur.scrollHeight > cur.clientHeight + 2) {
          return cur;
        }
      } else if (cur.scrollHeight > cur.clientHeight + 2) {
        return cur;
      }
      cur = cur.parentElement;
    }
    return (typeof document !== 'undefined' && (document.scrollingElement || document.documentElement || document.body)) || null;
  }
  global.azuFindScrollParent = azuFindScrollParent;

  function azuMeasureStickyTop(container, stickySelector, target) {
    if (!container) return 0;
    const isDoc = _azuIsDocScroller(container);
    const cTop = isDoc ? 0 : (typeof container.getBoundingClientRect === 'function' ? container.getBoundingClientRect().top : 0);
    const queryRoot = isDoc ? document : container;
    const candidates = new Set();
    if (typeof stickySelector === 'string' && stickySelector.trim()) {
      try {
        queryRoot.querySelectorAll(stickySelector).forEach((el) => candidates.add(el));
      } catch (_) {}
    } else {
      if (!isDoc && container.children) {
        Array.from(container.children).forEach((el) => candidates.add(el));
      }
      if (queryRoot && typeof queryRoot.querySelectorAll === 'function') {
        try {
          queryRoot.querySelectorAll(AZU_DEFAULT_STICKY_SEL).forEach((el) => candidates.add(el));
        } catch (_) {}
      }
    }
    const explicitSel = typeof stickySelector === 'string' && Boolean(stickySelector.trim());
    const measured = [];
    for (const el of candidates) {
      if (!el || el === target) continue;
      if (target && typeof el.contains === 'function' && el.contains(target)) continue;
      if (el.hidden || el.offsetParent === null) continue;
      const rect = typeof el.getBoundingClientRect === 'function' ? el.getBoundingClientRect() : null;
      if (!rect || rect.height <= 0) continue;
      if (!explicitSel && typeof global.getComputedStyle === 'function') {
        const pos = global.getComputedStyle(el).position;
        const isStickyThead = el.tagName === 'THEAD' && Boolean(el.querySelector && el.querySelector('th')) && global.getComputedStyle(el.querySelector('th')).position === 'sticky';
        if (pos !== 'sticky' && pos !== 'fixed' && !isStickyThead) continue;
      }
      if (rect.bottom > cTop) measured.push(rect);
    }
    measured.sort((a, b) => a.top - b.top);
    let maxOffset = 0;
    for (const rect of measured) {
      // Accumulate contiguous top-pinned sticky bars (including stacked topbar + sticky-bar).
      if (rect.top <= cTop + maxOffset + 16) {
        const occ = Math.ceil(rect.bottom - cTop);
        if (occ > maxOffset) maxOffset = occ;
      }
    }
    return maxOffset;
  }
  global.azuMeasureStickyTop = azuMeasureStickyTop;

  function azuScrollCardIntoView(container, target, opts) {
    if (!target) return;
    const scroller = (!container || container === 'auto') ? azuFindScrollParent(target) : container;
    if (!scroller) return;
    const cfg = opts || {};
    const behavior = cfg.instant ? 'auto' : 'smooth';
    const align = cfg.align || 'nearest'; // 'nearest' | 'start' | 'center'
    const padTop = typeof cfg.padTop === 'number' ? cfg.padTop : 6;
    const padBottom = typeof cfg.padBottom === 'number' ? cfg.padBottom : 18;
    const run = () => {
      if (typeof cfg.shouldAbort === 'function' && cfg.shouldAbort()) return;
      const isDoc = _azuIsDocScroller(scroller);
      const paneH = isDoc ? (global.innerHeight || scroller.clientHeight || 0) : (scroller.clientHeight || 0);
      if (!paneH) return;
      let stickyTop = 0;
      if (typeof cfg.stickyOffset === 'number') {
        stickyTop = Math.max(0, cfg.stickyOffset);
      } else if (cfg.stickyOffset !== false) {
        stickyTop = azuMeasureStickyTop(scroller, cfg.stickySelector, target);
      }
      const effTop = stickyTop + padTop;
      const viewTop = isDoc
        ? (typeof global.scrollY === 'number' ? global.scrollY : (scroller.scrollTop || 0))
        : (scroller.scrollTop || 0);
      let cardTop, cardH;
      if (typeof target.getBoundingClientRect === 'function' && (isDoc || typeof scroller.getBoundingClientRect === 'function')) {
        const cTop = isDoc ? 0 : scroller.getBoundingClientRect().top;
        const tRect = target.getBoundingClientRect();
        cardTop = (tRect.top - cTop) + viewTop;
        cardH = tRect.height;
      } else {
        cardTop = target.offsetTop || 0;
        cardH = target.offsetHeight || 0;
      }
      const cardBottom = cardTop + cardH;
      const viewBottom = viewTop + paneH;
      let destTop = null;
      if (align === 'start') {
        destTop = Math.max(0, cardTop - effTop);
      } else if (align === 'center') {
        const availH = Math.max(0, paneH - effTop - padBottom);
        const centerPad = availH > cardH ? Math.floor((availH - cardH) / 2) : 0;
        destTop = Math.max(0, cardTop - effTop - centerPad);
      } else if (cardH <= paneH - effTop - padBottom) {
        if (cardBottom > viewBottom - 8) {
          destTop = Math.min(Math.max(0, cardTop - effTop), Math.max(0, cardBottom - paneH + padBottom));
        } else if (cardTop < viewTop + effTop) {
          destTop = Math.max(0, cardTop - effTop);
        }
      } else {
        destTop = Math.max(0, cardTop - effTop);
      }
      if (destTop !== null && Math.abs(destTop - viewTop) > 2) {
        if (isDoc && typeof global.scrollTo === 'function') {
          global.scrollTo({ top: destTop, behavior });
        } else if (typeof scroller.scrollTo === 'function') {
          scroller.scrollTo({ top: destTop, behavior });
        } else {
          scroller.scrollTop = destTop;
        }
      }
    };
    if (cfg.sync || typeof global.requestAnimationFrame !== 'function') {
      run();
    } else {
      global.requestAnimationFrame(() => global.requestAnimationFrame(run));
    }
  }
  global.azuScrollCardIntoView = azuScrollCardIntoView;

  function azuOpenGhSetupModal(opts) {
    const cfg = Object.assign({
      statusUrl: '/api/gh-status',
      logoutUrl: '/api/gh-logout',
      switchUrl: '',
      setupGitUrl: '',
      setAuthorUrl: '',
      jobStartUrl: '/api/gh-job-start',
      jobPollUrl: '/api/gh-job-poll',
      targetDir: '',
      initialStatus: null,
      autoStartLogin: false,
      autoAction: '',
      onDone: null,
      onUserChanged: null,
      onToast: null,
    }, opts || {});
    const bd = _ensureGhSetupDialog();
    const q = (id) => bd.querySelector('#' + id);
    const notify = (msg, isErr) => {
      if (typeof cfg.onToast === 'function') cfg.onToast(msg, !!isErr);
      else if (typeof global.azuToast === 'function') global.azuToast(msg, !!isErr);
    };
    const getTargetDir = () => (typeof cfg.targetDir === 'function' ? cfg.targetDir() : String(cfg.targetDir || ''));
    const postJson = _postModalJson;

    let pollTimer = null;
    let isRunning = false;
    let runningAction = '';
    let currentDeviceCode = '';
    let currentDeviceUrl = 'https://github.com/login/device';
    let latestStatus = Object.assign({
      gh_available: false,
      authenticated: false,
      active_user: '',
      platform: '',
      install_cmd: 'winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements',
      can_auto_install: true,
      login_cmd: 'gh auth login --web -h github.com -p https',
    }, cfg.initialStatus || {});

    const termOut = q('azuGhTermOut');
    const termState = q('azuGhTermState');
    const deviceBar = q('azuGhDeviceBar');
    const deviceCodeEl = q('azuGhDeviceCode');

    const stopPolling = () => {
      if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
      isRunning = false;
      runningAction = '';
    };

    const closeModal = () => {
      stopPolling();
      bd.classList.remove('open');
      document.removeEventListener('keydown', onEscKey);
    };

    const onEscKey = (e) => {
      if (e.key === 'Escape' && bd.classList.contains('open')) closeModal();
    };

    const setTermState = (label, cls) => {
      termState.textContent = label;
      termState.className = 'azu-pill' + (cls ? ' ' + cls : '');
    };

    const appendLines = (lines) => {
      if (!lines || !lines.length) return;
      const prefix = termOut.textContent ? '\n' : '';
      termOut.textContent += prefix + lines.join('\n');
      termOut.scrollTop = termOut.scrollHeight;
    };

    const showDeviceBanner = (code, url) => {
      if (!code) return;
      currentDeviceCode = code;
      currentDeviceUrl = url || 'https://github.com/login/device';
      deviceCodeEl.textContent = code;
      deviceBar.style.display = 'flex';
    };

    const renderStatus = (st) => {
      latestStatus = Object.assign({}, latestStatus, st || {});
      const installed = !!latestStatus.gh_available;
      const ghVer = String(latestStatus.gh_version || '').trim();
      const verOk = latestStatus.gh_version_ok !== false;
      const needsUpgrade = installed && !verOk;
      const authed = !!(latestStatus.authenticated || latestStatus.gh_authenticated);
      const accCount = Array.isArray(latestStatus.accounts) && latestStatus.accounts.length
        ? latestStatus.accounts.length
        : (authed ? 1 : 0);
      const ready = installed && verOk && authed;

      const overall = q('azuGhOverallBadge');
      overall.textContent = ready ? _ghTr('Ready') : (needsUpgrade ? _ghTr('Upgrade recommended') : (installed ? _ghTr('Not signed in') : _ghTr('Not installed')));
      overall.className = 'azu-pill ' + (ready ? 'ok' : 'warn');

      q('azuGhStep1Badge').textContent = !installed
        ? _ghTr('Not installed')
        : (needsUpgrade ? (_ghTr('Outdated') + (ghVer ? ' · v' + ghVer : '')) : (_ghTr('Installed') + (ghVer ? ' · v' + ghVer : '')));
      q('azuGhStep1Badge').className = 'azu-pill ' + (installed && verOk ? 'ok' : 'warn');
      const s2Badge = q('azuGhStep2Badge');
      const rawAccs = Array.isArray(latestStatus.accounts) ? latestStatus.accounts : [];
      const activeName = latestStatus.active_user || latestStatus.gh_user || '';
      const accNames = rawAccs.length ? rawAccs.map(a => '@' + a.user) : (activeName ? ['@' + activeName] : []);
      s2Badge.textContent = authed ? (_ghTr('Signed in') + '(' + accCount + ')') : _ghTr('Not signed in');
      s2Badge.className = 'azu-pill ' + (authed ? 'ok' : 'warn');
      s2Badge.title = (authed && accNames.length) ? accNames.join(', ') : '';
      q('azuGhStep3Badge').textContent = ready ? _ghTr('Ready') : _ghTr('Pending');
      q('azuGhStep3Badge').className = 'azu-pill ' + (ready ? 'ok' : '');

      q('azuGhStepper1').className = 'azu-gh-step-pill ' + (installed && verOk ? 'ok' : 'warn');
      q('azuGhStepper2').className = 'azu-gh-step-pill ' + (authed ? 'ok' : (installed ? 'warn' : ''));
      q('azuGhStepper3').className = 'azu-gh-step-pill ' + (ready ? 'ok' : '');

      if (latestStatus.install_cmd) q('azuGhInstallCmdText').textContent = latestStatus.install_cmd;

      const autoBtn = q('azuGhAutoInstallBtn');
      const isWinOrUnknown = !latestStatus.platform || String(latestStatus.platform).toLowerCase().indexOf('win') === 0;
      autoBtn.style.display = (latestStatus.can_auto_install || isWinOrUnknown) ? '' : 'none';
      autoBtn.className = (!installed || needsUpgrade) ? 'azu-btn small primary' : 'azu-btn small';
      autoBtn.textContent = (isRunning && runningAction === 'install')
        ? _ghTr('Installing / Upgrading…')
        : (!installed
          ? _ghTr('Install gh via winget')
          : (needsUpgrade ? _ghTr('Upgrade gh via winget (v2.40+)') : _ghTr('Upgrade / Reinstall gh via winget')));
      autoBtn.disabled = isRunning;

      const runLoginBtn = q('azuGhRunLoginBtn');
      runLoginBtn.className = 'azu-btn small primary';
      runLoginBtn.disabled = isRunning || !installed;
      runLoginBtn.textContent = (isRunning && runningAction === 'login')
        ? _ghTr('Waiting for browser sign-in…')
        : (authed ? _ghTr('Sign in another account (Browser)') : _ghTr('Start Browser Sign-In'));
      const accListEl = q('azuGhAccountsList');
      const accRowsData = rawAccs.length ? rawAccs : (activeName ? [{ user: activeName, active: true }] : []);
      if (accListEl) {
        if (authed && accRowsData.length) {
          accListEl.style.display = 'flex';
          accListEl.innerHTML = accRowsData.map((a) => {
            const uname = String(a.user || '').trim();
            const isAct = Boolean(a.active);
            const av = typeof global.azuRenderGhAvatar === 'function' ? global.azuRenderGhAvatar(uname, 18) : '';
            const switchBtn = (!isAct && cfg.switchUrl)
              ? '<button type="button" class="azu-btn small" data-gh-mgr-switch="' + escHtml(uname) + '" style="padding:2px 7px;font-size:11px;">' + escHtml(_ghTr('Switch')) + '</button>'
              : '';
            return '<div style="display:flex;align-items:center;gap:7px;padding:5px 8px;border:1px solid ' + (isAct ? 'var(--border-accent, var(--accent))' : 'var(--border)') + ';border-radius:7px;background:' + (isAct ? 'var(--accent-soft, rgba(56,189,248,.1))' : 'var(--bg)') + ';">'
              + av
              + '<span style="font-size:12px;font-weight:600;color:var(--text);min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">@' + escHtml(uname) + '</span>'
              + (isAct ? '<span class="azu-pill ok" style="font-size:10px;padding:1px 6px;">' + escHtml(_ghTr('Active')) + '</span>' : '')
              + '<span style="margin-left:auto;display:inline-flex;align-items:center;gap:4px;flex:0 0 auto;">'
                + switchBtn
                + '<a href="https://github.com/' + encodeURIComponent(uname) + '" target="_blank" rel="noopener noreferrer" class="azu-btn small" style="padding:2px 7px;font-size:11px;text-decoration:none;" title="' + escHtml(_ghTr('Open GitHub Profile')) + '">' + escHtml(_ghTr('Profile ↗')) + '</a>'
                + '<button type="button" class="azu-btn small danger" data-gh-mgr-logout="' + escHtml(uname) + '" style="padding:2px 7px;font-size:11px;">' + escHtml(_ghTr('Sign Out')) + '</button>'
              + '</span>'
            + '</div>';
          }).join('');
          accListEl.querySelectorAll('[data-gh-mgr-switch]').forEach((b) => {
            b.disabled = isRunning;
            b.onclick = async () => {
              const targetUser = b.dataset.ghMgrSwitch || '';
              if (!targetUser || !cfg.switchUrl || isRunning) return;
              setTermState(_ghTr('Running...'), 'warn');
              appendLines(['$ gh auth switch -h github.com -u ' + targetUser]);
              try {
                const res = await postJson(cfg.switchUrl, { user: targetUser, target_dir: getTargetDir() });
                if (!res || !res.ok) throw new Error((res && res.error) || _ghTr('Failed to switch account'));
                await refreshStatus();
                setTermState(_ghTr('Completed'), 'ok');
                appendLines(['[OK] Switched active account to @' + (res.active_user || targetUser)]);
                notify(_ghTr('Switched GitHub account: @') + (res.active_user || targetUser), false);
                if (typeof cfg.onUserChanged === 'function') cfg.onUserChanged(res.active_user || targetUser);
              } catch (err) {
                setTermState(_ghTr('Failed'), 'err');
                appendLines(['[ERROR] ' + (err && err.message ? err.message : String(err))]);
                notify(err && err.message ? err.message : String(err), true);
              }
            };
          });
          accListEl.querySelectorAll('[data-gh-mgr-logout]').forEach((b) => {
            b.disabled = isRunning;
            b.onclick = () => runLogoutUser(b.dataset.ghMgrLogout || '');
          });
        } else {
          accListEl.style.display = 'none';
          accListEl.innerHTML = '';
        }
      }
      const scopesBox = q('azuGhScopesBox');
      if (scopesBox) {
        if (authed) {
          scopesBox.style.display = 'flex';
          const scopes = Array.isArray(latestStatus.token_scopes) ? latestStatus.token_scopes : [];
          const proto = String(latestStatus.git_protocol || '').trim().toUpperCase();
          const protoPill = q('azuGhProtoPill');
          if (protoPill) {
            if (proto) {
              protoPill.style.display = '';
              protoPill.textContent = _ghTr('Protocol:') + ' ' + proto;
              protoPill.className = 'azu-pill ' + (proto === 'HTTPS' ? 'ok' : '');
            } else {
              protoPill.style.display = 'none';
            }
          }
          const pillsEl = q('azuGhScopesPills');
          if (pillsEl) {
            pillsEl.innerHTML = scopes.length
              ? scopes.map((sc) => '<span class="azu-pill" style="font-size:10.5px;padding:1px 6px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;">' + escHtml(sc) + '</span>').join('')
              : '<span style="font-size:11px;color:var(--muted);">' + escHtml(_ghTr('No scopes info yet (click to re-check)')) + '</span>';
          }
          const requiredScopes = ['repo', 'workflow'];
          const missingScopes = scopes.length ? requiredScopes.filter((s) => scopes.indexOf(s) === -1) : [];
          const warnEl = q('azuGhScopesWarn');
          if (warnEl) {
            if (missingScopes.length) {
              warnEl.style.display = '';
              warnEl.textContent = _ghTr('Missing common scopes:') + ' ' + missingScopes.join(', ') + ' ' + _ghTr('(may be needed for releases or Actions)');
            } else {
              warnEl.style.display = 'none';
            }
          }
          const refBtn = q('azuGhRefreshScopesBtn');
          if (refBtn) {
            refBtn.disabled = isRunning || !installed;
            refBtn.className = missingScopes.length ? 'azu-btn small primary' : 'azu-btn small';
            refBtn.textContent = (isRunning && runningAction === 'refresh-scopes')
              ? _ghTr('Waiting for browser scope authorization...')
              : (missingScopes.length ? _ghTr('Grant Missing Scopes (repo / workflow)') : _ghTr('Re-authorize Token Scopes'));
          }
        } else {
          scopesBox.style.display = 'none';
        }
      }
      const httpsBox = q('azuGhHttpsBox');
      const httpsBadge = q('azuGhHttpsBadge');
      const setupGitBtn = q('azuGhSetupGitBtn');
      const httpsBound = Boolean(latestStatus.git_https_bound);
      if (httpsBox) {
        httpsBox.style.display = (cfg.setupGitUrl && installed) ? 'flex' : 'none';
      }
      if (httpsBadge) {
        httpsBadge.textContent = httpsBound ? _ghTr('Enabled') : _ghTr('Not enabled');
        httpsBadge.className = 'azu-pill ' + (httpsBound ? 'ok' : 'warn');
      }
      if (setupGitBtn) {
        setupGitBtn.disabled = isRunning || !authed;
        setupGitBtn.className = (!httpsBound && authed) ? 'azu-btn small primary' : 'azu-btn small';
        setupGitBtn.textContent = httpsBound ? _ghTr('Re-bind Git Push Sync') : _ghTr('Enable Git Push Sync (HTTPS)');
      }
      const authorBox = q('azuGhAuthorBox');
      const curTargetDir = getTargetDir();
      if (authorBox) {
        if (cfg.setAuthorUrl && curTargetDir) {
          authorBox.style.display = 'flex';
          const au = (latestStatus.git_author && typeof latestStatus.git_author === 'object') ? latestStatus.git_author : {};
          const auName = String(au.name || '').trim();
          const auEmail = String(au.email || '').trim();
          const repoEl = q('azuGhAuthorRepo');
          if (repoEl) {
            const rName = String(latestStatus.repo_name || '').trim();
            repoEl.textContent = rName ? ('(' + rName + ')') : '';
          }
          const nameIn = q('azuGhAuthorName');
          const emailIn = q('azuGhAuthorEmail');
          if (nameIn && document.activeElement !== nameIn) nameIn.value = auName;
          if (emailIn && document.activeElement !== emailIn) emailIn.value = auEmail;
          const auBadge = q('azuGhAuthorBadge');
          if (auBadge) {
            if (!auName && !auEmail) {
              auBadge.textContent = _ghTr('Not configured');
              auBadge.className = 'azu-pill warn';
            } else if (activeName && (function () {
              const lowAct = activeName.toLowerCase();
              const lowEmail = auEmail.toLowerCase();
              return auName.toLowerCase() === lowAct
                || lowEmail === (lowAct + '@users.noreply.github.com')
                || (lowEmail.endsWith('+' + lowAct + '@users.noreply.github.com') && /^\d+\+/.test(lowEmail));
            })()) {
              auBadge.textContent = _ghTr('Matches active account');
              auBadge.className = 'azu-pill ok';
            } else {
              auBadge.textContent = _ghTr('Custom local author');
              auBadge.className = 'azu-pill';
            }
          }
          const fillBtn = q('azuGhAuthorFillBtn');
          if (fillBtn) fillBtn.disabled = isRunning || !activeName;
          const saveBtn = q('azuGhAuthorSaveBtn');
          if (saveBtn) saveBtn.disabled = isRunning;
        } else {
          authorBox.style.display = 'none';
        }
      }
      const logoutBtn = q('azuGhLogoutBtn');
      if (logoutBtn) {
        logoutBtn.style.display = (authed && !accRowsData.length) ? '' : 'none';
        logoutBtn.disabled = isRunning || !authed;
      }
      q('azuGhOneClickBtn').disabled = isRunning;
      q('azuGhOneClickBtn').textContent = ready
        ? _ghTr('Apply & Close')
        : (installed ? _ghTr('Start Browser Sign-In') : _ghTr('Install & Sign In'));

      q('azuGhFootHint').textContent = ready
        ? _ghTr('gh CLI is ready. Click Apply & Close to refresh the current tool.')
        : (installed ? _ghTr('Step 1 complete. Start browser sign-in in Step 2.') : _ghTr('Run Step 1 to install gh CLI directly inside this wizard.'));
    };

    const refreshStatus = async () => {
      try {
        const res = await postJson(cfg.statusUrl, { target_dir: getTargetDir() });
        if (res && typeof res === 'object' && res.ok !== false) renderStatus(res);
      } catch (_) {}
    };

    const copyText = async (txt, okMsg) => {
      const ok = typeof global.azuCopyText === 'function' ? await global.azuCopyText(txt) : false;
      notify(ok ? okMsg : txt, false);
    };

    const runStreamingJob = async (action, chainLogin) => {
      if (isRunning) return;
      isRunning = true;
      runningAction = action;
      deviceBar.style.display = 'none';
      setTermState(_ghTr('Running...'), 'warn');
      renderStatus(latestStatus);

      let startRes = null;
      try {
        startRes = await postJson(cfg.jobStartUrl, { action: action, target_dir: getTargetDir() });
      } catch (err) {
        startRes = { ok: false, error: err && err.message ? err.message : String(err) };
      }

      if (!startRes || !startRes.ok || !startRes.job_id) {
        isRunning = false;
        runningAction = '';
        const rawErr = String((startRes && startRes.error) || '');
        const msg = /not found|404/i.test(rawErr)
          ? _ghTr('API route not found (404). Please restart this Hub server so the updated backend routes load.')
          : (rawErr || _ghTr('Failed to start command. Restart Hub if you just updated files.'));
        appendLines(['[ERROR] ' + msg]);
        setTermState(_ghTr('Failed'), 'err');
        notify(msg, true);
        renderStatus(latestStatus);
        return;
      }

      const jobId = startRes.job_id;
      let offset = 0;

      const pollOnce = async () => {
        if (!bd.classList.contains('open')) { stopPolling(); return; }
        try {
          const p = await postJson(cfg.jobPollUrl, { job_id: jobId, offset: offset });
          if (p && p.ok) {
            if (Array.isArray(p.lines) && p.lines.length) appendLines(p.lines);
            offset = Number(p.next_offset || offset);
            if (p.device_code) showDeviceBanner(p.device_code, p.device_url);
            if (p.status === 'running') {
              pollTimer = setTimeout(pollOnce, 300);
              return;
            }
            stopPolling();
            if (p.gh_status) renderStatus(p.gh_status);
            else await refreshStatus();
            if (p.status === 'done') {
              setTermState(_ghTr('Completed'), 'ok');
              if (action === 'install') {
                notify(_ghTr('GitHub CLI (gh) installed. Proceed to Step 2 to sign in.'), false);
                if (chainLogin && latestStatus.gh_available && !latestStatus.authenticated) {
                  setTimeout(() => runStreamingJob('login', false), 350);
                }
              } else if (action === 'refresh-scopes') {
                deviceBar.style.display = 'none';
                notify(_ghTr('GitHub Token scopes updated.'), false);
              } else {
                deviceBar.style.display = 'none';
                notify(_ghTr('gh CLI is installed and signed in.'), false);
              }
            } else {
              setTermState(_ghTr('Failed'), 'err');
              notify(p.error || _ghTr('Command failed. Check terminal output.'), true);
            }
            renderStatus(latestStatus);
            return;
          }
        } catch (err) {
          stopPolling();
          appendLines(['[ERROR] ' + (err && err.message ? err.message : String(err))]);
          setTermState(_ghTr('Failed'), 'err');
          renderStatus(latestStatus);
          return;
        }
        pollTimer = setTimeout(pollOnce, 400);
      };
      pollOnce();
    };

    bd.onclick = (e) => {
      if (e.target === bd) closeModal();
    };
    q('azuGhCloseBtn').onclick = closeModal;
    if (q('azuGhTermCopyBtn')) q('azuGhTermCopyBtn').onclick = () => { _azuCopyTerminalOutput(termOut.textContent, q('azuGhTermCopyBtn'), notify); };
    q('azuGhTermClearBtn').onclick = () => {
      termOut.textContent = '';
      deviceBar.style.display = 'none';
      if (!isRunning) setTermState(_ghTr('Idle'), '');
    };
    q('azuGhRecheckBtn').onclick = async () => {
      await refreshStatus();
      notify(
        latestStatus.gh_available
          ? (latestStatus.authenticated ? _ghTr('gh CLI is installed and signed in.') : _ghTr('gh CLI detected. Proceed to Step 2 to sign in.'))
          : _ghTr('gh CLI not detected yet.'),
        !latestStatus.gh_available
      );
    };
    const applyAndClose = async () => {
      await refreshStatus();
      closeModal();
      if (typeof cfg.onDone === 'function') await cfg.onDone(latestStatus);
    };
    q('azuGhDoneBtn').onclick = applyAndClose;
    q('azuGhApplyNowBtn').onclick = applyAndClose;
    if (q('azuGhRefreshScopesBtn')) {
      q('azuGhRefreshScopesBtn').onclick = () => runStreamingJob('refresh-scopes', false);
    }
    if (q('azuGhSetupGitBtn')) {
      q('azuGhSetupGitBtn').onclick = async () => {
        if (!cfg.setupGitUrl || isRunning) return;
        setTermState(_ghTr('Running...'), 'warn');
        appendLines(['$ gh auth setup-git']);
        try {
          const res = await postJson(cfg.setupGitUrl, { target_dir: getTargetDir() });
          if (res && res.ok) {
            await refreshStatus();
            setTermState(_ghTr('Completed'), 'ok');
            appendLines(['[OK] Git HTTPS credential helper configured.']);
            notify(_ghTr('Git push credential sync (HTTPS) enabled.'), false);
            if (typeof cfg.onUserChanged === 'function') cfg.onUserChanged(latestStatus.active_user || '');
          } else {
            setTermState(_ghTr('Failed'), 'err');
            appendLines(['[ERROR] ' + ((res && res.error) || _ghTr('Binding failed'))]);
            notify((res && res.error) || _ghTr('Failed to enable Git push credential sync'), true);
          }
        } catch (err) {
          setTermState(_ghTr('Failed'), 'err');
          notify(err && err.message ? err.message : String(err), true);
        }
      };
    }
    if (q('azuGhAuthorFillBtn')) {
      q('azuGhAuthorFillBtn').onclick = () => {
        const u = String(latestStatus.active_user || latestStatus.gh_user || '').trim();
        if (!u) return;
        const nameIn = q('azuGhAuthorName');
        const emailIn = q('azuGhAuthorEmail');
        if (nameIn) nameIn.value = u;
        if (emailIn) emailIn.value = u + '@users.noreply.github.com';
      };
    }
    if (q('azuGhAuthorSaveBtn')) {
      q('azuGhAuthorSaveBtn').onclick = async () => {
        if (!cfg.setAuthorUrl || isRunning) return;
        const nameIn = q('azuGhAuthorName');
        const emailIn = q('azuGhAuthorEmail');
        const name = nameIn ? String(nameIn.value || '').trim() : '';
        const email = emailIn ? String(emailIn.value || '').trim() : '';
        if (!name || !email) {
          notify(_ghTr('Please enter both Commit author name and email.'), true);
          return;
        }
        setTermState(_ghTr('Running...'), 'warn');
        appendLines(['$ git config --local user.name "' + name + '" && git config --local user.email "' + email + '"']);
        try {
          const res = await postJson(cfg.setAuthorUrl, { target_dir: getTargetDir(), name: name, email: email });
          if (res && res.ok) {
            if (nameIn) nameIn.blur();
            if (emailIn) emailIn.blur();
            await refreshStatus();
            setTermState(_ghTr('Completed'), 'ok');
            appendLines(['[OK] Local git author updated: ' + name + ' <' + email + '>']);
            notify(_ghTr('Updated local repo Commit author:') + ' ' + name, false);
          } else {
            setTermState(_ghTr('Failed'), 'err');
            appendLines(['[ERROR] ' + ((res && res.error) || _ghTr('Apply failed'))]);
            notify((res && res.error) || _ghTr('Failed to update Commit author'), true);
          }
        } catch (err) {
          setTermState(_ghTr('Failed'), 'err');
          notify(err && err.message ? err.message : String(err), true);
        }
      };
    }
    ['azuGhAuthorName', 'azuGhAuthorEmail'].forEach((id) => {
      const el = q(id);
      if (el) {
        el.onkeydown = (ev) => {
          if (ev.key === 'Enter') {
            ev.preventDefault();
            const sb = q('azuGhAuthorSaveBtn');
            if (sb && !sb.disabled) sb.click();
          }
        };
      }
    });
    q('azuGhCopyInstallBtn').onclick = () => copyText(latestStatus.install_cmd || q('azuGhInstallCmdText').textContent, _ghTr('Install command copied'));
    q('azuGhCopyLoginBtn').onclick = () => copyText(latestStatus.login_cmd || 'gh auth login --web -h github.com -p https', _ghTr('Login command copied'));
    q('azuGhAutoInstallBtn').onclick = () => runStreamingJob('install', false);
    q('azuGhRunLoginBtn').onclick = () => runStreamingJob('login', false);
    const runLogoutUser = async (targetUser) => {
      if (isRunning) return;
      const u = String(targetUser || latestStatus.active_user || '').trim();
      const promptMsg = u
        ? (_ghTr('Sign out GitHub CLI account @') + u + ' (github.com)?')
        : _ghTr('Sign out from GitHub CLI (github.com)?');
      const okGo = typeof global.azuConfirm === 'function'
        ? await global.azuConfirm(promptMsg, { title: _ghTr('Sign Out'), danger: true, confirmKey: 'git_wb.gh_logout', allowDontAsk: true })
        : true;
      if (!okGo) return;
      setTermState(_ghTr('Running...'), 'warn');
      appendLines([u ? ('$ gh auth logout -h github.com -u ' + u) : '$ gh auth logout -h github.com']);
      try {
        const res = await postJson(cfg.logoutUrl, { target_dir: getTargetDir(), user: u });
        if (res && res.output) appendLines([res.output]);
        if (res && res.gh_status) renderStatus(res.gh_status);
        else await refreshStatus();
        if (res && res.ok) {
          setTermState(_ghTr('Completed'), 'ok');
          notify(u ? (_ghTr('Signed out GitHub account: @') + u) : _ghTr('Signed out from GitHub CLI.'), false);
          if (typeof cfg.onUserChanged === 'function') cfg.onUserChanged(latestStatus.active_user || '');
        } else {
          setTermState(_ghTr('Failed'), 'err');
          notify((res && res.error) || _ghTr('Sign out failed.'), true);
        }
      } catch (err) {
        setTermState(_ghTr('Failed'), 'err');
        notify(err && err.message ? err.message : String(err), true);
      }
    };
    if (q('azuGhLogoutBtn')) {
      q('azuGhLogoutBtn').onclick = () => runLogoutUser(latestStatus.active_user || '');
    }
    q('azuGhOneClickBtn').onclick = () => {
      if (latestStatus.gh_available && latestStatus.authenticated) { applyAndClose(); return; }
      if (!latestStatus.gh_available) runStreamingJob('install', true);
      else runStreamingJob('login', false);
    };
    q('azuGhDeviceOpenBtn').onclick = async () => {
      if (currentDeviceCode) await copyText(currentDeviceCode, _ghTr('Verification code copied. Paste it on GitHub to authorize.'));
      global.open(currentDeviceUrl || 'https://github.com/login/device', '_blank', 'noopener,noreferrer');
    };

    termOut.textContent = _ghTr('Ready. Click Install gh via winget or Start Browser Sign-In to run commands with live output.');
    deviceBar.style.display = 'none';
    setTermState(_ghTr('Idle'), '');
    renderStatus(latestStatus);
    bd.classList.add('open');
    document.addEventListener('keydown', onEscKey);
    refreshStatus().then(() => {
      if (!bd.classList.contains('open') || !latestStatus.gh_available || isRunning) return;
      const autoAct = String(cfg.autoAction || (cfg.autoStartLogin ? 'login' : '')).trim();
      if (autoAct === 'login' || autoAct === 'refresh-scopes') {
        runStreamingJob(autoAct, false);
      }
    });
  }
  global.azuOpenGhSetupModal = azuOpenGhSetupModal;

  function azuOpenStepperModal(opts) {
    _ensureGhWizardCss();
    const cfg = Object.assign({
      id: 'azuStepperBackdrop',
      title: 'Workflow Wizard',
      icon: 'gitBranch',
      overallBadge: { text: _ghTr('Ready'), cls: '' },
      headerActionsHtml: '',
      steps: [],
      splitKey: 'azu_stepper_left',
      termTitle: _ghTr('Live Terminal Output'),
      rightExtraTab: null,
      initialLog: '',
      footHint: '',
      doneText: _ghTr('Apply & Close'),
      doneBtnCls: 'primary',
      closeOnBackdrop: true,
      beforeClose: null,
      collapsibleDone: true,
      autoAdvance: true,
      initialFocusStep: '',
      onMount: null,
      onClose: null,
    }, opts || {});

    const oldBd = document.getElementById(cfg.id);
    if (oldBd && oldBd.parentNode) oldBd.parentNode.removeChild(oldBd);

    const steps = Array.isArray(cfg.steps) ? cfg.steps : [];

    const bd = document.createElement('div');
    bd.id = cfg.id;
    bd.className = 'azu-modal-backdrop azu-stepper-backdrop';
    bd.setAttribute('role', 'dialog');
    bd.setAttribute('aria-modal', 'true');

    const stepperHtml = steps.map((st, idx) => {
      const cls = st.state ? (' ' + escHtml(st.state)) : '';
      return '<div class="azu-gh-step-pill' + cls + '" data-stepper-pill="' + escHtml(st.id || (idx + 1)) + '">'
        + '<span class="num">' + (idx + 1) + '</span><span>' + escHtml(st.label || '') + '</span></div>';
    }).join('');

    const cardsHtml = steps.map((st, idx) => {
      const sid = escHtml(st.id || (idx + 1));
      const bCls = st.badgeCls ? (' ' + escHtml(st.badgeCls)) : '';
      const doneCls = st.state === 'ok' ? ' is-done' : '';
      return '<div class="azu-gh-card' + doneCls + '" data-stepper-card="' + sid + '">'
        + '<div class="azu-gh-card-hd is-toggle" data-stepper-toggle="' + sid + '">'
          + '<span><span class="azu-gh-card-chev">▾</span>' + (idx + 1) + '. ' + escHtml(st.title || st.label || '') + '</span>'
          + '<span class="azu-pill' + bCls + '" data-stepper-badge="' + sid + '">' + escHtml(st.badge || '') + '</span>'
        + '</div>'
        + '<div class="azu-gh-card-body">'
          + (st.desc ? '<div class="azu-gh-card-desc">' + escHtml(st.desc) + '</div>' : '')
          + (st.bodyHtml || '')
        + '</div>'
      + '</div>';
    }).join('');

    const ob = cfg.overallBadge || {};
    bd.innerHTML = [
      '<div class="azu-modal">',
        '<div class="azu-modal-head">',
          '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">',
            '<span data-svg="' + escHtml(cfg.icon || 'gitBranch') + '"></span>',
            '<strong style="font-size:14.5px;">' + escHtml(cfg.title) + '</strong>',
            '<span data-stepper-overall class="azu-pill' + (ob.cls ? (' ' + escHtml(ob.cls)) : '') + '">' + escHtml(ob.text || '') + '</span>',
          '</div>',
          '<div class="azu-row" style="gap:6px;">',
            cfg.headerActionsHtml || '',
            '<button type="button" data-stepper-close class="azu-btn small" aria-label="Close"><span data-svg="x"></span></button>',
          '</div>',
        '</div>',
        '<div class="azu-gh-stepper" style="--azu-step-cols:' + Math.max(1, steps.length) + ';">',
          stepperHtml,
        '</div>',
        '<div class="azu-gh-split">',
          '<div class="azu-gh-left">',
            cardsHtml,
          '</div>',
          '<div class="azu-splitter" data-split-key="' + escHtml(cfg.splitKey) + '" data-split-var="--gh-wiz-left" data-split-min="320" data-split-max="660" data-split-other-min="420" data-tooltip="Drag to resize panels (double-click to reset)"></div>',
          '<div class="azu-gh-right">',
            '<div class="azu-gh-term-hd">',
              (cfg.rightExtraTab
                ? (function () {
                    const extFirst = cfg.rightExtraTab.position === 'first';
                    const extDef = !!cfg.rightExtraTab.defaultActive;
                    const termBtn = '<button type="button" class="azu-stepper-rtab' + (extDef ? '' : ' active') + '" role="tab" aria-selected="' + (extDef ? 'false' : 'true') + '" data-stepper-rtab="term">'
                      + '<span>' + escHtml(cfg.termTitle) + '</span>'
                      + '<span data-stepper-term-state class="azu-pill">' + escHtml(_ghTr('Idle')) + '</span>'
                    + '</button>';
                    const extBtn = '<button type="button" class="azu-stepper-rtab' + (extDef ? ' active' : '') + '" role="tab" aria-selected="' + (extDef ? 'true' : 'false') + '" data-stepper-rtab="extra">'
                      + '<span>' + escHtml(cfg.rightExtraTab.label || 'Diff') + '</span>'
                      + '<span data-stepper-extra-badge class="azu-pill"' + (cfg.rightExtraTab.badge ? '' : ' style="display:none;"') + '>' + escHtml(cfg.rightExtraTab.badge || '') + '</span>'
                    + '</button>';
                    return '<div class="azu-stepper-rtabs" role="tablist">' + (extFirst ? (extBtn + termBtn) : (termBtn + extBtn)) + '</div>';
                  })()
                : ('<div style="display:flex;align-items:center;gap:8px;">'
                    + '<span>' + escHtml(cfg.termTitle) + '</span>'
                    + '<span data-stepper-term-state class="azu-pill">' + escHtml(_ghTr('Idle')) + '</span>'
                  + '</div>')),
              '<div data-stepper-term-actions style="display:' + (cfg.rightExtraTab && cfg.rightExtraTab.defaultActive ? 'none' : 'flex') + ';align-items:center;gap:6px;">'
                + '<button type="button" data-stepper-term-copy class="azu-btn small" title="' + escHtml(_ghTr('Copy terminal output')) + '">' + escHtml(_ghTr('Copy')) + '</button>'
                + '<button type="button" data-stepper-term-clear class="azu-btn small">' + escHtml(_ghTr('Clear')) + '</button>'
              + '</div>',
            '</div>',
            (cfg.rightExtraTab
              ? ('<div class="azu-stepper-rpane' + (cfg.rightExtraTab.defaultActive ? '' : ' active') + '" data-stepper-rpane="term"><pre data-stepper-term-out class="azu-gh-term-pre"></pre></div>'
                + '<div class="azu-stepper-rpane' + (cfg.rightExtraTab.defaultActive ? ' active' : '') + '" data-stepper-rpane="extra" data-stepper-extra-body></div>')
              : '<pre data-stepper-term-out class="azu-gh-term-pre"></pre>'),
          '</div>',
        '</div>',
        '<div class="azu-modal-foot" style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 16px;border-top:1px solid var(--border);">',
          '<span data-stepper-foot-hint style="font-size:12px;color:var(--muted);">' + escHtml(cfg.footHint || '') + '</span>',
          '<button type="button" data-stepper-done class="azu-btn small' + (cfg.doneBtnCls ? (' ' + escHtml(cfg.doneBtnCls)) : '') + '">' + escHtml(cfg.doneText) + '</button>',
        '</div>',
      '</div>',
    ].join('');

    document.body.appendChild(bd);
    if (typeof global.azuHydrateSvgs === 'function') global.azuHydrateSvgs(bd);
    if (typeof global.azuApplyI18n === 'function') global.azuApplyI18n(bd);
    if (typeof global.azuInitSplitters === 'function') global.azuInitSplitters();

    const termOut = bd.querySelector('[data-stepper-term-out]');
    const extraBodyEl = bd.querySelector('[data-stepper-extra-body]');
    const extraBadgeEl = bd.querySelector('[data-stepper-extra-badge]');
    const termActionsEl = bd.querySelector('[data-stepper-term-actions]');
    const termCopyBtn = bd.querySelector('[data-stepper-term-copy]');
    const termClearBtn = bd.querySelector('[data-stepper-term-clear]');
    const setRightTab = (tabName) => {
      if (!cfg.rightExtraTab) return;
      const target = (tabName === 'extra' || tabName === (cfg.rightExtraTab.id || 'extra')) ? 'extra' : 'term';
      bd.querySelectorAll('[data-stepper-rtab]').forEach((btn) => {
        const active = btn.getAttribute('data-stepper-rtab') === target;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      bd.querySelectorAll('[data-stepper-rpane]').forEach((pane) => {
        pane.classList.toggle('active', pane.getAttribute('data-stepper-rpane') === target);
      });
      if (termActionsEl) termActionsEl.style.display = target === 'term' ? 'flex' : 'none';
      else if (termClearBtn) termClearBtn.style.display = target === 'term' ? '' : 'none';
    };
    bd.querySelectorAll('[data-stepper-rtab]').forEach((btn) => {
      btn.onclick = () => setRightTab(btn.getAttribute('data-stepper-rtab'));
    });
    const termStateEl = bd.querySelector('[data-stepper-term-state]');
    const overallEl = bd.querySelector('[data-stepper-overall]');
    const footHintEl = bd.querySelector('[data-stepper-foot-hint]');
    if (cfg.initialLog) termOut.textContent = String(cfg.initialLog);

    let closed = false;
    const stopResizePersist = azuPersistModalSize(
      bd.querySelector('.azu-modal'),
      'azu_modal_size_' + String(cfg.splitKey || cfg.id || 'stepper'),
      () => !closed
    );
    let closingGuard = false;
    const close = () => {
      if (closed) return;
      closed = true;
      stopResizePersist();
      bd.classList.remove('open');
      document.removeEventListener('keydown', onEscKey);
      if (typeof cfg.onClose === 'function') {
        try { cfg.onClose(); } catch (_) {}
      }
      if (bd.parentNode) bd.parentNode.removeChild(bd);
    };
    const requestClose = async () => {
      if (closed || closingGuard) return;
      if (typeof cfg.beforeClose === 'function') {
        closingGuard = true;
        try {
          const allow = await cfg.beforeClose();
          if (allow === false) return;
        } finally {
          closingGuard = false;
        }
      }
      close();
    };
    const onEscKey = (e) => {
      if (e.key !== 'Escape' || closed) return;
      const openModals = document.querySelectorAll('.azu-modal-backdrop.open');
      if (openModals.length && openModals[openModals.length - 1] !== bd) return;
      requestClose();
    };

    const doneBtnEl = bd.querySelector('[data-stepper-done]');
    bd.querySelector('[data-stepper-close]').onclick = requestClose;
    if (doneBtnEl) doneBtnEl.onclick = requestClose;
    if (termCopyBtn) termCopyBtn.onclick = () => {
      const notifyStepper = (msg, isErr) => { if (typeof global.azuToast === 'function') global.azuToast(msg, !!isErr); };
      _azuCopyTerminalOutput(termOut.textContent, termCopyBtn, notifyStepper);
    };
    bd.querySelector('[data-stepper-term-clear]').onclick = () => { termOut.textContent = ''; };
    bd.addEventListener('click', (e) => { if (e.target === bd && cfg.closeOnBackdrop !== false) requestClose(); });

    const leftPane = bd.querySelector('.azu-gh-left');
    let focusedStepId = '';

    const focusStep = (stepId, fOpts) => {
      const sid = String(stepId == null ? '' : stepId);
      if (!sid) return;
      const fo = Object.assign({ scroll: true, expand: true, collapseDone: !!cfg.collapsibleDone }, fOpts || {});
      focusedStepId = sid;
      bd.querySelectorAll('[data-stepper-card]').forEach((card) => {
        const cid = card.getAttribute('data-stepper-card');
        const isTarget = cid === sid;
        card.classList.toggle('is-focus', isTarget);
        if (isTarget && fo.expand) card.classList.remove('is-collapsed');
        else if (!isTarget && fo.collapseDone && card.classList.contains('is-done')) card.classList.add('is-collapsed');
      });
      bd.querySelectorAll('[data-stepper-pill]').forEach((pill) => {
        const pid = pill.getAttribute('data-stepper-pill');
        const isTarget = pid === sid;
        const hasStatus = pill.classList.contains('ok') || pill.classList.contains('warn') || pill.classList.contains('err');
        pill.classList.toggle('active', isTarget && !hasStatus);
      });
      if (fo.scroll && leftPane) {
        const targetCard = bd.querySelector('[data-stepper-card="' + sid + '"]');
        if (targetCard) {
          azuScrollCardIntoView(leftPane, targetCard, { padTop: 6, padBottom: 22, shouldAbort: () => closed });
        }
      }
    };

    bd.querySelectorAll('[data-stepper-toggle]').forEach((hd) => {
      hd.onclick = () => {
        const card = hd.closest('[data-stepper-card]');
        if (card) card.classList.toggle('is-collapsed');
      };
    });
    bd.querySelectorAll('[data-stepper-pill]').forEach((pill) => {
      pill.onclick = () => {
        const pid = pill.getAttribute('data-stepper-pill');
        focusStep(pid, { scroll: true, expand: true, collapseDone: false });
      };
    });

    const stepIds = steps.map((st, idx) => String(st.id || (idx + 1)));
    const stepStates = {};
    steps.forEach((st, idx) => { stepStates[String(st.id || (idx + 1))] = String(st.state || ''); });

    const setStepState = (stepId, state, badgeText, badgeCls, sOpts) => {
      const sid = String(stepId == null ? '' : stepId);
      const stStr = String(state || '');
      stepStates[sid] = stStr;
      const pill = bd.querySelector('[data-stepper-pill="' + sid + '"]');
      if (pill) {
        const isAct = (sid === focusedStepId) && !stStr;
        pill.className = 'azu-gh-step-pill' + (stStr ? (' ' + stStr) : (isAct ? ' active' : ''));
      }
      const card = bd.querySelector('[data-stepper-card="' + sid + '"]');
      if (card) card.classList.toggle('is-done', stStr === 'ok');
      const badge = bd.querySelector('[data-stepper-badge="' + sid + '"]');
      if (badge) {
        if (badgeText != null) badge.textContent = String(badgeText);
        if (badgeCls != null) badge.className = 'azu-pill' + (badgeCls ? (' ' + badgeCls) : '');
      }
      const allowAuto = cfg.autoAdvance !== false && !(sOpts && sOpts.autoAdvance === false);
      if (allowAuto && stStr === 'ok') {
        const curIdx = stepIds.indexOf(sid);
        if (curIdx >= 0) {
          let nextId = '';
          for (let i = curIdx + 1; i < stepIds.length; i += 1) {
            if (stepStates[stepIds[i]] !== 'ok') { nextId = stepIds[i]; break; }
          }
          if (nextId) focusStep(nextId, { scroll: true, expand: true, collapseDone: !!cfg.collapsibleDone });
        }
      }
    };
    const setOverallBadge = (text, cls) => {
      if (!overallEl) return;
      overallEl.textContent = String(text || '');
      overallEl.className = 'azu-pill' + (cls ? (' ' + cls) : '');
    };

    const ctrl = {
      backdrop: bd,
      el: bd,
      extraBody: extraBodyEl,
      isClosed: () => closed,
      q: (sel) => bd.querySelector(sel),
      focusStep,
      setStepState,
      setStep: (stepId, opt) => {
        const o = opt && typeof opt === 'object' ? opt : {};
        setStepState(stepId, o.state, o.badge, o.badgeCls, o);
      },
      setOverallBadge,
      setOverall: (opt) => {
        if (typeof opt === 'string') setOverallBadge(opt, '');
        else if (opt && typeof opt === 'object') setOverallBadge(opt.text, opt.cls);
      },
      setTermState: (text, cls) => {
        if (!termStateEl) return;
        termStateEl.textContent = String(text || '');
        termStateEl.className = 'azu-pill' + (cls ? (' ' + cls) : '');
      },
      appendLog: (lines) => {
        if (!termOut) return;
        const arr = Array.isArray(lines) ? lines : [String(lines == null ? '' : lines)];
        const cleaned = arr.filter((x) => x !== '');
        if (!cleaned.length) return;
        termOut.textContent += (termOut.textContent ? '\n' : '') + cleaned.join('\n');
        termOut.scrollTop = termOut.scrollHeight;
      },
      clearLog: () => { if (termOut) termOut.textContent = ''; },
      setStepLabel: (stepId, text) => {
        const pill = bd.querySelector('[data-stepper-pill="' + String(stepId == null ? '' : stepId) + '"]');
        if (!pill) return;
        const spans = pill.querySelectorAll('span');
        if (spans.length >= 2) spans[1].textContent = String(text || '');
      },
      setDoneBtn: (text, cls) => {
        if (!doneBtnEl) return;
        if (text != null) doneBtnEl.textContent = String(text);
        doneBtnEl.className = 'azu-btn small' + (cls ? (' ' + String(cls)) : '');
      },
      setFootHint: (text) => { if (footHintEl) footHintEl.textContent = String(text || ''); },
      setRightTab,
      getExtraPane: () => extraBodyEl,
      setExtraBadge: (text, cls) => {
        if (!extraBadgeEl) return;
        const s = String(text || '');
        extraBadgeEl.textContent = s;
        extraBadgeEl.style.display = s ? '' : 'none';
        extraBadgeEl.className = 'azu-pill' + (cls ? (' ' + cls) : '');
      },
      close,
    };

    bd.classList.add('open');
    document.addEventListener('keydown', onEscKey);
    if (cfg.initialFocusStep) focusStep(cfg.initialFocusStep, { scroll: true, expand: true, collapseDone: !!cfg.collapsibleDone });
    if (typeof cfg.onMount === 'function') cfg.onMount(ctrl);
    return ctrl;
  }
  global.azuOpenStepperModal = azuOpenStepperModal;

  function _ensureSettingsModalCss() {
    if (document.getElementById('azu-settings-modal-css')) return;
    const st = document.createElement('style');
    st.id = 'azu-settings-modal-css';
    st.textContent = [
      '.azu-set-modal{width:min(820px,94vw);height:min(560px,86vh);display:flex;flex-direction:column;overflow:hidden;resize:both;}',
      '.azu-set-body{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:190px minmax(0,1fr);overflow:hidden;}',
      '@media(max-width:700px){.azu-set-body{grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr);}}',
      '.azu-set-nav{border-right:1px solid var(--border);padding:10px;display:flex;flex-direction:column;gap:4px;background:rgba(15,23,42,.28);}',
      '.azu-set-nav-btn{display:flex;align-items:center;gap:7px;width:100%;text-align:left;padding:7px 10px;border-radius:8px;border:1px solid transparent;background:transparent;color:var(--muted);font-size:12.5px;font-weight:600;cursor:pointer;transition:all .14s ease;}',
      '.azu-set-nav-btn:hover{background:rgba(148,163,184,.1);color:var(--text);}',
      '.azu-set-nav-btn.active{background:var(--accent-soft,rgba(56,189,248,.16));border-color:rgba(56,189,248,.4);color:var(--accent);}',
      '.azu-set-main{min-height:0;overflow-y:auto;padding:14px 18px;display:flex;flex-direction:column;gap:10px;}',
      '.azu-set-item{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:9px 11px;border-radius:9px;border:1px solid var(--border);background:rgba(15,23,42,.3);}',
      ':root[data-theme="light"] .azu-set-nav{background:rgba(241,245,249,.8);}',
      ':root[data-theme="light"] .azu-set-item{background:rgba(248,250,252,.9);}',
    ].join('');
    document.head.appendChild(st);
  }

  function azuOpenSettingsModal(opts) {
    _ensureSettingsModalCss();
    const cfg = (opts && typeof opts === 'object') ? opts : {};
    const tr = (str) => (typeof global.azuTranslateText === 'function' && str ? global.azuTranslateText(str) : str);
    const esc = escHtml;
    let bd = document.getElementById('azuSettingsBackdrop');
    if (!bd) {
      bd = document.createElement('div');
      bd.id = 'azuSettingsBackdrop';
      bd.className = 'azu-modal-backdrop';
      bd.setAttribute('role', 'dialog');
      bd.setAttribute('aria-modal', 'true');
      bd.innerHTML = [
        '<div class="azu-modal azu-set-modal">',
          '<div class="azu-modal-head" style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 16px;border-bottom:1px solid var(--border);">',
            '<div style="display:flex;align-items:center;gap:8px;"><span data-svg="sparkle"></span><strong style="font-size:14.5px;">AzuWorkflows Settings</strong></div>',
            '<button type="button" id="azuSetCloseBtn" class="azu-btn small" aria-label="Close"><span data-svg="x"></span></button>',
          '</div>',
          '<div class="azu-set-body">',
            '<div class="azu-set-nav">',
              '<button type="button" class="azu-set-nav-btn active" data-set-sec="confirmations"><span data-svg="warn"></span><span>Confirmations</span></button>',
              '<button type="button" class="azu-set-nav-btn" data-set-sec="layout"><span data-svg="sparkle"></span><span>Layout &amp; Sizing</span></button>',
            '</div>',
            '<div id="azuSetMain" class="azu-set-main"></div>',
          '</div>',
        '</div>',
      ].join('');
      document.body.appendChild(bd);
      if (typeof global.azuHydrateSvgs === 'function') global.azuHydrateSvgs(bd);
      if (typeof global.azuApplyI18n === 'function') global.azuApplyI18n(bd);
    }

    const renderConfirmSection = () => {
      const main = document.getElementById('azuSetMain');
      if (!main) return;
      const prefs = azuGetConfirmPrefs();
      const rows = getConfirmRegistry().map(item => {
        const ask = prefs[item.key] !== true;
        return [
          '<div class="azu-set-item">',
            '<div style="min-width:0;">',
              '<div style="font-size:12.5px;font-weight:600;">' + esc(tr(item.label)) + ' <span class="azu-pill" style="font-size:10px;margin-left:4px;">' + esc(tr(item.group)) + '</span></div>',
              '<div style="font-size:11.5px;color:var(--muted);margin-top:2px;">' + esc(tr(item.desc)) + '</div>',
            '</div>',
            '<label style="display:inline-flex;align-items:center;gap:6px;flex-shrink:0;font-size:12px;cursor:pointer;white-space:nowrap;">',
              '<input type="checkbox" data-set-confirm-key="' + esc(item.key) + '"' + (ask ? ' checked' : '') + ' />',
              '<span>' + esc(tr(ask ? 'Ask before running' : 'Skipped')) + '</span>',
            '</label>',
          '</div>',
        ].join('');
      }).join('');
      main.innerHTML = [
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">',
          '<div>',
            '<div style="font-size:13.5px;font-weight:700;">' + esc(tr('Confirmation Prompts')) + '</div>',
            '<div style="font-size:11.5px;color:var(--muted);margin-top:2px;">' + esc(tr('High-risk irreversible actions (e.g. deleting remote tags or discarding working tree changes) always require confirmation.')) + '</div>',
          '</div>',
          '<button type="button" id="azuSetResetConfirmsBtn" class="azu-btn small">' + esc(tr('Reset All to Ask')) + '</button>',
        '</div>',
        '<div style="display:flex;flex-direction:column;gap:7px;">' + rows + '</div>',
      ].join('');
      main.querySelectorAll('[data-set-confirm-key]').forEach(chk => {
        chk.onchange = () => {
          azuSetConfirmSuppressed(chk.dataset.setConfirmKey, !chk.checked);
          renderConfirmSection();
        };
      });
      const resetBtn = document.getElementById('azuSetResetConfirmsBtn');
      if (resetBtn) {
        resetBtn.onclick = () => {
          azuResetConfirmPrefs();
          renderConfirmSection();
          if (typeof global.azuToast === 'function') global.azuToast(tr('All confirmation prompts restored'));
        };
      }
    };

    const close = () => {
      bd.classList.remove('open');
      document.removeEventListener('keydown', onEsc);
      if (typeof cfg.onClose === 'function') cfg.onClose();
    };
    const onEsc = (e) => { if (e.key === 'Escape' && bd.classList.contains('open')) close(); };
    const closeBtn = document.getElementById('azuSetCloseBtn');
    if (closeBtn) closeBtn.onclick = close;
    bd.onclick = (e) => { if (e.target === bd) close(); };
    const countSavedLayoutKeys = () => (
      typeof global.azuGetLayoutStorageStats === 'function'
        ? global.azuGetLayoutStorageStats()
        : { splits: 0, boxes: 0, modals: 0, total: 0 }
    );

    const renderLayoutSection = () => {
      const main = document.getElementById('azuSetMain');
      if (!main) return;
      const cnt = countSavedLayoutKeys();
      main.innerHTML = [
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">',
          '<div>',
            '<div style="font-size:13.5px;font-weight:700;">' + esc(tr('Layout & Sizing Memory')) + '</div>',
            '<div style="font-size:11.5px;color:var(--muted);margin-top:2px;">' + esc(tr('Drag any column splitter, vertical resize handle, or modal corner to customize sizes. Double-click a splitter to reset it individually.')) + '</div>',
          '</div>',
          '<div style="display:flex;gap:6px;flex-wrap:wrap;">' +
            '<button type="button" id="azuSetExportPrefsBtn" class="azu-btn small">' + esc(tr('Export Preferences')) + '</button>' +
            '<button type="button" id="azuSetImportPrefsBtn" class="azu-btn small">' + esc(tr('Import Preferences')) + '</button>' +
            '<button type="button" id="azuSetResetLayoutBtn" class="azu-btn small">' + esc(tr('Reset All Layout Sizes')) + '</button>' +
          '</div>',
        '</div>',
        '<div style="display:flex;flex-direction:column;gap:7px;">',
          '<div class="azu-set-item"><div><div style="font-size:12.5px;font-weight:600;">' + esc(tr('Saved Column Splitters')) + '</div><div style="font-size:11.5px;color:var(--muted);">azu_split_*</div></div><span class="azu-pill">' + cnt.splits + '</span></div>',
          '<div class="azu-set-item"><div><div style="font-size:12.5px;font-weight:600;">' + esc(tr('Saved Panel & Box Heights')) + '</div><div style="font-size:11.5px;color:var(--muted);">azu_hsplit_* / azu_box_h_*</div></div><span class="azu-pill">' + cnt.boxes + '</span></div>',
          '<div class="azu-set-item"><div><div style="font-size:12.5px;font-weight:600;">' + esc(tr('Saved Modal Dimensions')) + '</div><div style="font-size:11.5px;color:var(--muted);">azu_modal_size_*</div></div><span class="azu-pill">' + cnt.modals + '</span></div>',
          '<div class="azu-set-item"><div><div style="font-size:12.5px;font-weight:600;">' + esc(tr('Focus Auto-Refresh (Git Workbench)')) + '</div><div style="font-size:11.5px;color:var(--muted);">' + esc(tr('Automatically refresh Git status when returning to the browser tab')) + '</div></div><label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;"><input type="checkbox" id="azuSetAutoRefreshChk" ' + (localStorage.getItem('azu_gw_auto_refresh') !== '0' ? 'checked' : '') + ' /><span>' + esc(tr('Enabled')) + '</span></label></div>',
          '<div class="azu-set-item"><div><div style="font-size:12.5px;font-weight:600;">' + esc(tr('Desktop Notification on Long Tasks')) + '</div><div style="font-size:11.5px;color:var(--muted);">' + esc(tr('Notify when batch audits, tests, or builds finish in background')) + '</div></div><label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;"><input type="checkbox" id="azuSetDesktopNotifyChk" ' + (localStorage.getItem('azu_desktop_notify') === '1' ? 'checked' : '') + ' /><span>' + esc(tr('Enabled')) + '</span></label></div>',
        '</div>',
      ].join('');
      const autoRefChk = document.getElementById('azuSetAutoRefreshChk');
      if (autoRefChk) {
        autoRefChk.onchange = () => {
          try { localStorage.setItem('azu_gw_auto_refresh', autoRefChk.checked ? '1' : '0'); } catch (_) {}
        };
      }
      const notifyChk = document.getElementById('azuSetDesktopNotifyChk');
      if (notifyChk) {
        notifyChk.onchange = async () => {
          if (notifyChk.checked && typeof global.Notification !== 'undefined' && global.Notification.permission === 'default') {
            try {
              const perm = await global.Notification.requestPermission();
              if (perm !== 'granted') {
                notifyChk.checked = false;
                if (typeof global.azuToast === 'function') global.azuToast(tr('Browser blocked notifications'), true);
              }
            } catch (_) {}
          }
          try { localStorage.setItem('azu_desktop_notify', notifyChk.checked ? '1' : '0'); } catch (_) {}
        };
      }
      const resetLayoutBtn = document.getElementById('azuSetResetLayoutBtn');
      if (resetLayoutBtn) {
        resetLayoutBtn.onclick = () => _runResetLayoutSizes(renderLayoutSection);
      }
      const expPrefsBtn = document.getElementById('azuSetExportPrefsBtn');
      if (expPrefsBtn) {
        expPrefsBtn.onclick = () => _runExportPreferences();
      }
      const impPrefsBtn = document.getElementById('azuSetImportPrefsBtn');
      if (impPrefsBtn) {
        impPrefsBtn.onclick = () => {
          const inp = document.createElement('input');
          inp.type = 'file';
          inp.accept = '.json,application/json';
          inp.onchange = () => {
            const f = inp.files && inp.files[0];
            if (!f) return;
            const reader = new FileReader();
            reader.onload = () => {
              try {
                const n = typeof global.azuImportPreferences === 'function' ? global.azuImportPreferences(String(reader.result || '')) : 0;
                renderLayoutSection();
                if (typeof global.azuToast === 'function') global.azuToast(tr('Preferences imported') + ' (' + n + ')');
              } catch (err) {
                if (typeof global.azuToast === 'function') global.azuToast(String(err && err.message || err), true);
              }
            };
            reader.readAsText(f, 'utf-8');
          };
          inp.click();
        };
      }
    };

    const navBtns = bd.querySelectorAll('[data-set-sec]');
    navBtns.forEach((btn) => {
      btn.onclick = () => {
        navBtns.forEach((b) => b.classList.toggle('active', b === btn));
        if (btn.dataset.setSec === 'layout') renderLayoutSection();
        else renderConfirmSection();
      };
    });
    const setModalEl = bd.querySelector('.azu-set-modal');
    if (setModalEl && !setModalEl.dataset.azuSetSizeBound) {
      setModalEl.dataset.azuSetSizeBound = '1';
      azuPersistModalSize(setModalEl, 'azu_modal_size_settings', () => bd.classList.contains('open'));
    }
    const activeSec = (bd.querySelector('.azu-set-nav-btn.active') || {}).dataset?.setSec || 'confirmations';
    if (activeSec === 'layout') renderLayoutSection();
    else renderConfirmSection();
    bd.classList.add('open');
    document.addEventListener('keydown', onEsc);
  }
  global.azuOpenSettingsModal = azuOpenSettingsModal;

  function _runResetLayoutSizes(afterReset) {
    const n = typeof global.azuResetLayoutSizes === 'function' ? global.azuResetLayoutSizes() : 0;
    if (typeof afterReset === 'function') afterReset();
    if (typeof global.azuToast === 'function') global.azuToast(tr('All layout sizes reset') + (n ? ' (' + n + ')' : ''));
  }

  function _runExportPreferences() {
    if (typeof global.azuExportPreferences !== 'function') return;
    const json = global.azuExportPreferences();
    if (typeof global.azuDownloadFile === 'function') global.azuDownloadFile('azu-preferences.json', json, 'application/json;charset=utf-8');
    if (typeof global.azuToast === 'function') global.azuToast(tr('Preferences exported'));
  }

  function azuOpenCommandPalette() {
    let bd = document.getElementById('azuCmdpBackdrop');
    if (!bd) {
      bd = document.createElement('div');
      bd.id = 'azuCmdpBackdrop';
      bd.className = 'azu-cmdp-backdrop';
      bd.innerHTML = [
        '<div class="azu-cmdp-modal" role="dialog" aria-modal="true" aria-label="Command Palette">',
        '  <div class="azu-cmdp-head">',
        '    <input type="text" id="azuCmdpInp" class="azu-cmdp-inp" placeholder="' + esc(tr('Type a command or tool name…')) + '" autocomplete="off" />',
        '    <span class="azu-cmdp-kbd">Esc</span>',
        '  </div>',
        '  <div id="azuCmdpList" class="azu-cmdp-list"></div>',
        '</div>'
      ].join('');
      document.body.appendChild(bd);
    }
    const inp = bd.querySelector('#azuCmdpInp');
    const listEl = bd.querySelector('#azuCmdpList');
    const navTools = [];
    try {
      const hubWin = (global.hub && Array.isArray(global.hub.tools))
        ? global
        : (global.parent && global.parent !== global && global.parent.hub && Array.isArray(global.parent.hub.tools) ? global.parent : null);
      if (hubWin) {
        if (typeof hubWin.showHome === 'function') {
          navTools.push({ id: 'nav-hub-home', label: tr('Azu Hub Control Center'), cat: tr('Tools'), keywords: 'hub home', run: () => hubWin.showHome() });
        }
        if (typeof hubWin.openTool === 'function') {
          hubWin.hub.tools.forEach((t) => {
            if (t && t.id && t.name) {
              navTools.push({ id: 'nav-tool-' + t.id, label: String(t.name), cat: tr('Tools'), keywords: String(t.id + ' ' + (t.desc || '')), run: () => hubWin.openTool(t.id) });
            }
          });
        }
      }
    } catch (_) {}
    const sysCmds = [
      { id: 'sys-settings', label: tr('Open Settings Modal'), cat: tr('System'), keywords: 'settings prefs', run: () => { if (typeof global.azuOpenSettingsModal === 'function') global.azuOpenSettingsModal(); } },
      { id: 'sys-theme', label: tr('Toggle Dark / Light Theme'), cat: tr('System'), keywords: 'theme dark light', run: () => { if (typeof global.azuToggleTheme === 'function') global.azuToggleTheme(); } },
      { id: 'sys-reset-layout', label: tr('Reset All Layout Sizes'), cat: tr('System'), keywords: 'layout reset', run: () => _runResetLayoutSizes() },
      { id: 'sys-export-prefs', label: tr('Export Preferences'), cat: tr('System'), keywords: 'export json', run: () => _runExportPreferences() },
    ];
    const pinnedCmds = [];
    try {
      const pinned = typeof global.azuGetPinnedRepos === 'function' ? global.azuGetPinnedRepos() : [];
      const hubWin = (global.hub && typeof global.openTool === 'function')
        ? global
        : (global.parent && global.parent !== global && global.parent.hub && typeof global.parent.openTool === 'function' ? global.parent : null);
      pinned.forEach((p) => {
        pinnedCmds.push({
          id: 'pin-repo-' + p.dir,
          label: p.name,
          cat: tr('Pinned Repos'),
          keywords: 'pin repo ' + p.name + ' ' + p.dir,
          run: () => {
            if (hubWin) {
              hubWin.openTool('git-workbench', 'target_dir=' + encodeURIComponent(p.dir));
            } else {
              const inp = document.getElementById('targetDir');
              if (inp) {
                inp.value = p.dir;
                const ref = document.getElementById('refreshBtn');
                if (ref) ref.click();
              }
            }
          }
        });
      });
    } catch (_) {}
    const allCmds = [...pinnedCmds, ...(global.__azuCustomCommands || []), ...sysCmds, ...navTools];
    let filtered = allCmds.slice();
    let activeIdx = 0;

    const close = () => {
      bd.classList.remove('open');
      document.removeEventListener('keydown', onKey);
    };
    const exec = (cmd) => {
      close();
      if (cmd && typeof cmd.run === 'function') cmd.run();
    };
    const render = () => {
      const q = (inp.value || '').trim().toLowerCase();
      filtered = q ? allCmds.filter((c) => (c.label + ' ' + (c.cat || '') + ' ' + (c.keywords || '')).toLowerCase().includes(q)) : allCmds.slice();
      if (activeIdx >= filtered.length) activeIdx = Math.max(0, filtered.length - 1);
      if (!filtered.length) {
        listEl.innerHTML = '<div class="azu-empty" style="padding:18px;">' + esc(tr('No matching commands')) + '</div>';
        return;
      }
      listEl.innerHTML = filtered.map((c, idx) => (
        '<button type="button" class="azu-cmdp-item' + (idx === activeIdx ? ' active' : '') + '" data-cmdp-idx="' + idx + '">' +
        '<span>' + esc(c.label) + '</span>' +
        '<span class="azu-cmdp-cat">' + esc(c.cat || tr('Command')) + '</span>' +
        '</button>'
      )).join('');
      listEl.querySelectorAll('[data-cmdp-idx]').forEach((btn) => {
        btn.onclick = () => exec(filtered[Number(btn.dataset.cmdpIdx)]);
      });
    };
    const onKey = (e) => {
      if (!bd.classList.contains('open')) return;
      if (e.key === 'Escape') { e.preventDefault(); close(); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); activeIdx = Math.min(filtered.length - 1, activeIdx + 1); render(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); activeIdx = Math.max(0, activeIdx - 1); render(); }
      else if (e.key === 'Enter') { e.preventDefault(); if (filtered[activeIdx]) exec(filtered[activeIdx]); }
    };
    bd.onclick = (e) => { if (e.target === bd) close(); };
    inp.oninput = () => { activeIdx = 0; render(); };
    inp.value = '';
    activeIdx = 0;
    render();
    bd.classList.add('open');
    document.addEventListener('keydown', onKey);
    setTimeout(() => inp.focus(), 20);
  }
  global.azuOpenCommandPalette = azuOpenCommandPalette;

  // ── Shared 3-Step GitHub Wiki Setup & Sync Check Modal ────────────────────
  function _ensureWikiSetupDialog() {
    _ensureGhWizardCss();
    let bd = document.getElementById('azuWikiSetupBackdrop');
    if (bd) return bd;
    bd = document.createElement('div');
    bd.id = 'azuWikiSetupBackdrop';
    bd.className = 'azu-modal-backdrop';
    bd.setAttribute('role', 'dialog');
    bd.setAttribute('aria-modal', 'true');
    bd.innerHTML = [
      '<div class="azu-modal" style="width:min(820px,calc(100vw - 24px));height:min(78vh,720px);min-width:min(500px,94vw);min-height:380px;max-width:96vw;max-height:min(92vh,920px);resize:both;display:flex;flex-direction:column;overflow:hidden;">',
      '  <div class="azu-modal-hd" style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px;border-bottom:1px solid var(--border);flex:0 0 auto;">',
      '    <div style="min-width:0;">',
      '      <div id="azuWikiTitle" style="font-size:15px;font-weight:700;"></div>',
      '      <div id="azuWikiSub" class="azu-muted" style="font-size:11.5px;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"></div>',
      '    </div>',
      '    <div style="display:flex;align-items:center;gap:6px;flex:0 0 auto;">',
      '      <button type="button" class="azu-btn small" id="azuWikiRecheckTopBtn"></button>',
      '      <button type="button" class="azu-btn small" id="azuWikiCloseTopBtn" aria-label="Close">×</button>',
      '    </div>',
      '  </div>',
      '  <div class="azu-gh-stepper" style="--azu-step-cols:3;">',
      '    <div class="azu-gh-step-pill" id="azuWikiPill1"><span class="num">1</span><span id="azuWikiPill1Txt"></span></div>',
      '    <div class="azu-gh-step-pill" id="azuWikiPill2"><span class="num">2</span><span id="azuWikiPill2Txt"></span></div>',
      '    <div class="azu-gh-step-pill" id="azuWikiPill3"><span class="num">3</span><span id="azuWikiPill3Txt"></span></div>',
      '  </div>',
      '  <div id="azuWikiBody" style="flex:1 1 auto;min-height:0;overflow:auto;scrollbar-gutter:stable;padding:12px 16px;display:flex;flex-direction:column;gap:10px;">',
      '    <div class="azu-gh-card" id="azuWikiCard1">',
      '      <div class="azu-gh-card-hd"><span id="azuWikiCard1Title"></span><span id="azuWikiCard1Badge" class="azu-pill"></span></div>',
      '      <div class="azu-gh-card-desc" id="azuWikiCard1Desc"></div>',
      '      <div id="azuWikiCard1Actions" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;"></div>',
      '    </div>',
      '    <div class="azu-gh-card" id="azuWikiCard2">',
      '      <div class="azu-gh-card-hd"><span id="azuWikiCard2Title"></span><span id="azuWikiCard2Badge" class="azu-pill"></span></div>',
      '      <div class="azu-gh-card-desc" id="azuWikiCard2Desc"></div>',
      '      <div id="azuWikiCard2Actions" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;"></div>',
      '    </div>',
      '    <div class="azu-gh-card" id="azuWikiCard3">',
      '      <div class="azu-gh-card-hd"><span id="azuWikiCard3Title"></span><span id="azuWikiCard3Badge" class="azu-pill"></span></div>',
      '      <div class="azu-gh-card-desc" id="azuWikiCard3Desc"></div>',
      '      <div id="azuWikiPreviewList" style="display:flex;flex-direction:column;gap:4px;"></div>',
      '      <details id="azuWikiSidebarBox" style="display:none;margin-top:4px;">',
      '        <summary id="azuWikiSidebarSummary" style="cursor:pointer;font-size:12px;font-weight:600;color:var(--accent,#7dd3fc);"></summary>',
      '        <pre id="azuWikiSidebarPre" class="azu-gh-cmd" style="white-space:pre-wrap;margin-top:6px;overflow-x:auto;overflow-y:hidden;"></pre>',
      '      </details>',
      '    </div>',
      '  </div>',
      '  <div class="azu-modal-ft" style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:10px 16px;border-top:1px solid var(--border);flex:0 0 auto;">',
      '    <div id="azuWikiFootNote" class="azu-muted" style="font-size:11.5px;"></div>',
      '    <div style="display:flex;gap:8px;">',
      '      <button type="button" class="azu-btn small" id="azuWikiRecheckFootBtn"></button>',
      '      <button type="button" class="azu-btn small primary" id="azuWikiCloseFootBtn"></button>',
      '    </div>',
      '  </div>',
      '</div>',
    ].join('');
    document.body.appendChild(bd);
    if (typeof global.azuHydrateSvgs === 'function') global.azuHydrateSvgs(bd);
    if (typeof global.azuApplyI18n === 'function') global.azuApplyI18n(bd);
    return bd;
  }

  function azuOpenWikiSetupModal(opts) {
    const cfg = opts || {};
    const bd = _ensureWikiSetupDialog();
    const tr = _ghTr;
    const esc = escHtml;
    const apiBase = String(cfg.apiBase || '').replace(/\/$/, '');
    const getTargetDir = () => (typeof cfg.getTargetDir === 'function' ? cfg.getTargetDir() : String(cfg.targetDir || ''));
    const getPreviewOpts = () => {
      const base = typeof cfg.getOptions === 'function' ? (cfg.getOptions() || {}) : cfg;
      return {
        docs_dir: String(base.docsDir || base.docs_dir || 'docs').trim() || 'docs',
        sync_readme: base.syncReadme !== undefined ? Boolean(base.syncReadme) : (base.sync_readme !== undefined ? Boolean(base.sync_readme) : true),
        generate_sidebar: base.generateSidebar !== undefined ? Boolean(base.generateSidebar) : (base.generate_sidebar !== undefined ? Boolean(base.generate_sidebar) : true),
        exclude_patterns: String(base.excludePatterns || base.exclude_patterns || '').trim(),
        rewrite_images: base.rewriteImages !== undefined ? Boolean(base.rewriteImages) : (base.rewrite_images !== undefined ? Boolean(base.rewrite_images) : true),
      };
    };

    const $id = (id) => document.getElementById(id);
    $id('azuWikiTitle').textContent = tr('GitHub Wiki Setup & Sync Check');
    $id('azuWikiRecheckTopBtn').textContent = tr('Re-check');
    $id('azuWikiRecheckFootBtn').textContent = tr('Re-check All');
    $id('azuWikiCloseFootBtn').textContent = tr('Done');
    $id('azuWikiPill1Txt').textContent = tr('Enable GitHub Wiki');
    $id('azuWikiPill2Txt').textContent = tr('Initialize Wiki Repo');
    $id('azuWikiPill3Txt').textContent = tr('Local Docs Preview');
    $id('azuWikiCard1Title').textContent = '1. ' + tr('Enable GitHub Wiki');
    $id('azuWikiCard2Title').textContent = '2. ' + tr('Initialize Wiki Repo');
    $id('azuWikiCard3Title').textContent = '3. ' + tr('Local Docs Preview');
    $id('azuWikiSidebarSummary').textContent = tr('Preview generated _Sidebar.md');
    $id('azuWikiFootNote').textContent = tr('Workflow pushes to *.wiki.git using GITHUB_TOKEN (no extra secret required).');

    const postJson = (path, payload) => _postModalJson(apiBase + path, payload);

    const setPill = (idx, state) => {
      const el = $id('azuWikiPill' + idx);
      const card = $id('azuWikiCard' + idx);
      if (el) el.className = 'azu-gh-step-pill' + (state ? (' ' + state) : '');
      if (card) {
        card.classList.remove('is-focus', 'is-done');
        if (state === 'ok') card.classList.add('is-done');
        else if (state === 'warn' || state === 'active') card.classList.add('is-focus');
      }
    };

    const setBadge = (id, text, cls) => {
      const el = $id(id);
      if (!el) return;
      el.textContent = text;
      el.className = 'azu-pill' + (cls ? (' ' + cls) : '');
    };

    let lastStatus = null;

    const renderStatus = (st) => {
      lastStatus = st;
      const targetDir = getTargetDir();
      $id('azuWikiSub').textContent = (st && st.repo ? (st.repo + ' · ') : '') + (targetDir || '.');

      const c1Desc = $id('azuWikiCard1Desc');
      const c1Act = $id('azuWikiCard1Actions');
      const c2Desc = $id('azuWikiCard2Desc');
      const c2Act = $id('azuWikiCard2Actions');
      c1Act.innerHTML = '';
      c2Act.innerHTML = '';

      if (!st || !st.ok) {
        setPill(1, 'warn');
        setBadge('azuWikiCard1Badge', tr('Unavailable'), 'warn');
        c1Desc.textContent = (st && st.error) ? st.error : tr('Unable to query GitHub repository status. Step 3 local preview still works offline.');
        setPill(2, '');
        setBadge('azuWikiCard2Badge', tr('Pending'), '');
        c2Desc.textContent = tr('Connect a GitHub remote and sign in with gh CLI to check .wiki.git initialization.');
        return;
      }

      if (!st.gh_available || !st.authenticated) {
        setPill(1, 'warn');
        setBadge('azuWikiCard1Badge', !st.gh_available ? tr('gh CLI not installed') : tr('Not signed in'), 'warn');
        c1Desc.textContent = !st.gh_available
          ? tr('Install and sign in to GitHub CLI (gh) to enable Wiki in one click, or enable it manually in GitHub Repository Settings.')
          : tr('Sign in to GitHub CLI (gh) to check and enable Wiki automatically.');
        if (typeof global.azuOpenGhSetupModal === 'function') {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'azu-btn small primary';
          btn.textContent = tr('Open GitHub CLI Setup');
          btn.onclick = () => {
            const pfx = apiBase || '/api';
            global.azuOpenGhSetupModal({
              statusUrl: pfx + '/gh-status',
              logoutUrl: pfx + '/gh-logout',
              jobStartUrl: pfx + '/gh-job-start',
              jobPollUrl: pfx + '/gh-job-poll',
              targetDir,
              onDone: () => runChecks(),
            });
          };
          c1Act.appendChild(btn);
        }
        setPill(2, '');
        setBadge('azuWikiCard2Badge', tr('Pending'), '');
        c2Desc.textContent = tr('Complete Step 1 first to verify whether the Wiki repository is initialized.');
        return;
      }

      if (st.has_wiki) {
        setPill(1, 'ok');
        setBadge('azuWikiCard1Badge', tr('Active'), 'ok');
        c1Desc.textContent = tr('GitHub Wiki is enabled on this repository.');
        if (st.wiki_url) {
          const a = document.createElement('a');
          a.href = st.wiki_url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.className = 'azu-btn small';
          a.textContent = tr('Open GitHub Wiki');
          c1Act.appendChild(a);
        }
      } else {
        setPill(1, 'warn');
        setBadge('azuWikiCard1Badge', tr('Disabled'), 'warn');
        c1Desc.textContent = tr('GitHub Wiki is currently disabled for this repository. Click below to enable it via gh CLI.');
        const enBtn = document.createElement('button');
        enBtn.type = 'button';
        enBtn.className = 'azu-btn small primary';
        enBtn.textContent = tr('Enable GitHub Wiki Now');
        enBtn.onclick = async () => {
          enBtn.disabled = true;
          enBtn.textContent = tr('Enabling...');
          const res = await postJson('/api/git-wb/wiki-enable', { target_dir: targetDir });
          if (res && res.ok) {
            renderStatus(res);
            if (typeof cfg.onStatus === 'function') cfg.onStatus(res);
          } else {
            enBtn.disabled = false;
            enBtn.textContent = tr('Enable GitHub Wiki Now');
            c1Desc.textContent = (res && res.error) ? res.error : tr('Failed to enable GitHub Wiki.');
          }
        };
        c1Act.appendChild(enBtn);
      }

      // Step 2: Wiki git repo initialization
      if (!st.has_wiki) {
        setPill(2, '');
        setBadge('azuWikiCard2Badge', tr('Waiting for Step 1'), '');
        c2Desc.textContent = tr('Enable GitHub Wiki in Step 1 first, then initialize the first Wiki page.');
      } else if (st.wiki_initialized) {
        setPill(2, 'ok');
        setBadge('azuWikiCard2Badge', tr('Initialized'), 'ok');
        c2Desc.textContent = tr('The .wiki.git repository is initialized and ready for automatic GitHub Actions sync.');
      } else {
        setPill(2, 'warn');
        setBadge('azuWikiCard2Badge', tr('Needs First Page'), 'warn');
        c2Desc.textContent = tr('GitHub requires creating at least one page in the browser to initialize *.wiki.git before Actions can push to it.');
        if (st.wiki_new_url) {
          const a = document.createElement('a');
          a.href = st.wiki_new_url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.className = 'azu-btn small primary';
          a.textContent = tr('Create First Wiki Page on GitHub');
          c2Act.appendChild(a);
        }
        const reBtn = document.createElement('button');
        reBtn.type = 'button';
        reBtn.className = 'azu-btn small';
        reBtn.textContent = tr('I Created It - Re-check');
        reBtn.onclick = () => runChecks();
        c2Act.appendChild(reBtn);
      }
    };

    const renderPreview = (pv) => {
      const listEl = $id('azuWikiPreviewList');
      const sbBox = $id('azuWikiSidebarBox');
      const sbPre = $id('azuWikiSidebarPre');
      const descEl = $id('azuWikiCard3Desc');
      listEl.innerHTML = '';
      sbBox.style.display = 'none';

      if (!pv || !pv.ok) {
        setPill(3, 'err');
        setBadge('azuWikiCard3Badge', tr('Error'), 'err');
        descEl.textContent = (pv && pv.error) ? pv.error : tr('Failed to build local Wiki preview.');
        return;
      }
      const pages = Array.isArray(pv.pages) ? pv.pages : [];
      if (!pages.length) {
        setPill(3, 'warn');
        setBadge('azuWikiCard3Badge', '0 ' + tr('pages'), 'warn');
        descEl.textContent = tr('No Markdown files found in the configured docs directory or README.md.');
        return;
      }
      setPill(3, 'ok');
      setBadge('azuWikiCard3Badge', pages.length + ' ' + tr('pages'), 'ok');
      descEl.textContent = tr('Dry-run succeeded. These Wiki pages will be generated on push:');
      const canExclude = typeof cfg.onExcludePattern === 'function';
      listEl.innerHTML = pages.map((p) => {
        const fname = String(p.filename || '');
        const showEx = canExclude && fname && fname !== 'Home.md' && fname !== '_Sidebar.md';
        return (
          '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:5px 8px;border-radius:6px;border:1px solid var(--border);background:rgba(148,163,184,.05);font-size:12px;">' +
          '  <span class="mono" style="font-weight:600;color:var(--text);">' + esc(fname) + '</span>' +
          '  <span class="azu-muted" style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:48%;">' + esc(p.headline || '') + '</span>' +
          '  <span style="display:inline-flex;align-items:center;gap:6px;flex:0 0 auto;">' +
          '    <span class="azu-muted mono" style="font-size:11px;">' + esc(String(p.lines || 0)) + 'L</span>' +
          (showEx ? '    <button type="button" class="azu-btn xs" data-azu-wiki-ex="' + esc(fname) + '" title="' + esc(tr('Add to Exclude Glob')) + '">' + esc(tr('Exclude')) + '</button>' : '') +
          '  </span>' +
          '</div>'
        );
      }).join('');
      if (canExclude) {
        listEl.querySelectorAll('[data-azu-wiki-ex]').forEach((btn) => {
          btn.onclick = () => {
            const pat = btn.getAttribute('data-azu-wiki-ex') || '';
            if (!pat) return;
            cfg.onExcludePattern(pat);
            runChecks();
          };
        });
      }
      if (pv.sidebar) {
        sbPre.textContent = pv.sidebar;
        sbBox.style.display = '';
      }
    };

    const runChecks = async () => {
      const targetDir = getTargetDir();
      const pvOpts = getPreviewOpts();
      $id('azuWikiSub').textContent = targetDir || '.';
      setPill(1, 'active');
      setPill(2, '');
      setPill(3, 'active');
      setBadge('azuWikiCard1Badge', tr('Checking...'), '');
      setBadge('azuWikiCard2Badge', tr('Checking...'), '');
      setBadge('azuWikiCard3Badge', tr('Scanning...'), '');
      $id('azuWikiCard1Desc').textContent = tr('Checking GitHub Wiki setting via gh CLI...');
      $id('azuWikiCard2Desc').textContent = tr('Checking .wiki.git repository initialization...');
      $id('azuWikiCard3Desc').textContent = tr('Running local Markdown dry-run preview...');
      $id('azuWikiCard1Actions').innerHTML = '';
      $id('azuWikiCard2Actions').innerHTML = '';
      $id('azuWikiPreviewList').innerHTML = '';
      $id('azuWikiSidebarBox').style.display = 'none';

      const statusPromise = postJson('/api/git-wb/wiki-status', { target_dir: targetDir });
      const st = await statusPromise;
      renderStatus(st);
      if (typeof cfg.onStatus === 'function') cfg.onStatus(st);

      const pv = await postJson('/api/git-wb/wiki-preview', Object.assign({
        target_dir: targetDir,
        repo: (st && st.repo) ? st.repo : '',
        branch: (st && st.default_branch) ? st.default_branch : 'main',
      }, pvOpts));
      renderPreview(pv);
    };

    const close = () => {
      bd.classList.remove('open');
      document.removeEventListener('keydown', onKey);
    };
    const onKey = (e) => {
      if (e.key === 'Escape' && bd.classList.contains('open')) {
        e.preventDefault();
        close();
      }
    };

    $id('azuWikiCloseTopBtn').onclick = close;
    $id('azuWikiCloseFootBtn').onclick = close;
    $id('azuWikiRecheckTopBtn').onclick = runChecks;
    $id('azuWikiRecheckFootBtn').onclick = runChecks;
    bd.onclick = (e) => { if (e.target === bd) close(); };

    const wikiModalEl = bd.querySelector('.azu-modal');
    if (wikiModalEl && !wikiModalEl.dataset.azuSizeBound) {
      wikiModalEl.dataset.azuSizeBound = '1';
      azuPersistModalSize(wikiModalEl, 'azu_modal_size_wiki_setup', () => bd.classList.contains('open'));
    }
    bd.classList.add('open');
    document.addEventListener('keydown', onKey);
    runChecks();
    return { close, refresh: runChecks, getLastStatus: () => lastStatus };
  }
  global.azuOpenWikiSetupModal = azuOpenWikiSetupModal;


})(window);
