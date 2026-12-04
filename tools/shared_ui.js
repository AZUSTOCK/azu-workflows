(function (global) {
  'use strict';

  function hydrateSvgs(root) {
    const map = global.AZU_WF_SVGS || {};
    (root || document).querySelectorAll('[data-svg]').forEach(function (el) {
      const k = el.getAttribute('data-svg');
      if (k && map[k]) {
        el.innerHTML = map[k];
        const svg = el.querySelector('svg');
        if (svg) {
          svg.style.width = el.dataset.size || '14px';
          svg.style.height = el.dataset.size || '14px';
          svg.style.display = 'inline-block';
          svg.style.verticalAlign = '-2px';
        }
      }
    });
  }

  global.azuSvg = function (key, size) {
    const map = global.AZU_WF_SVGS || {};
    const raw = map[key] || '';
    if (!raw) return '';
    const sz = size || '14px';
    return '<span class="azu-ico" style="display:inline-flex;align-items:center;width:' + sz + ';height:' + sz + ';">' + raw + '</span>';
  };
  global.azuHydrateSvgs = hydrateSvgs;

  function escHtml(s) {
    return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }
  global.azuEsc = escHtml;

  function renderGuideMd(md) {
    const inline = function (s) {
      return escHtml(s)
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    };
    const parseTableRow = function (line) {
      const s = line.trim().replace(/^\|/, '').replace(/\|$/, '');
      return s.split('|').map(function (c) { return c.trim(); });
    };
    const isTableSep = function (line) {
      return /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$/.test(line.trim());
    };
    const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
    const out = [];
    let inCode = false, codeBuf = [], inUl = false;
    const closeUl = function () { if (inUl) { out.push('</ul>'); inUl = false; } };
    for (let i = 0; i < lines.length; i++) {
      const raw = lines[i], t = raw.trim();
      if (t.startsWith('```')) {
        closeUl();
        if (!inCode) { inCode = true; codeBuf = []; }
        else { out.push('<pre><code>' + escHtml(codeBuf.join('\n')) + '</code></pre>'); inCode = false; }
        continue;
      }
      if (inCode) { codeBuf.push(raw); continue; }
      if (t.includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        closeUl();
        const headers = parseTableRow(t);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim().includes('|') && lines[i].trim() !== '') {
          rows.push(parseTableRow(lines[i]));
          i++;
        }
        i--;
        const ths = headers.map(function (h) {
          return '<th style="text-align:left;padding:7px 10px;border-bottom:1px solid rgba(148,163,184,0.28);color:#e2e8f0;font-weight:600;">' + inline(h) + '</th>';
        }).join('');
        const trs = rows.map(function (r) {
          return '<tr>' + headers.map(function (_, idx) {
            return '<td style="padding:7px 10px;border-bottom:1px solid rgba(148,163,184,0.14);vertical-align:top;">' + inline(r[idx] || '') + '</td>';
          }).join('') + '</tr>';
        }).join('');
        out.push('<table style="width:100%;border-collapse:collapse;margin:10px 0 14px;font-size:13px;"><thead><tr>' + ths + '</tr></thead><tbody>' + trs + '</tbody></table>');
        continue;
      }
      const hm = raw.match(/^(#{1,3})\s+(.+)$/);
      if (hm) { closeUl(); out.push('<h' + hm[1].length + '>' + inline(hm[2]) + '</h' + hm[1].length + '>'); continue; }
      if (t.startsWith('> ')) { closeUl(); out.push('<blockquote>' + inline(t.slice(2)) + '</blockquote>'); continue; }
      const lm = raw.match(/^\s*[-*]\s+(.+)$/);
      if (lm) { if (!inUl) { out.push('<ul>'); inUl = true; } out.push('<li>' + inline(lm[1]) + '</li>'); continue; }
      closeUl();
      if (t) out.push('<p>' + inline(t) + '</p>');
    }
    closeUl();
    return out.join('\n');
  }
  global.azuRenderMd = renderGuideMd;

  function setLoadingLabel(el, raw, fallbackKey, fallbackEn) {
    // The animated dots are separate nodes. Translate the full phrase first.
    global.azuSetText(el, raw || uiStr(fallbackKey, fallbackEn), true);
  }

  const sharedKeys = new Map();
  function uiStr(key, fallback) {
    const packs = global.AZU_I18N_PACKS || {};
    for (const label of [fallback, packs.shared_ui_zh?.[key], packs.shared_ui_ja?.[key]]) {
      if (typeof label === 'string') sharedKeys.set(label, {key, fallback});
    }
    const choice = packs.display_defaults?.shared?.[key];
    if (choice === 'en') return fallback;
    if (choice === 'zh' && typeof packs.shared_ui_zh?.[key] === 'string') return packs.shared_ui_zh[key];
    const lang = global.azuGetLang();
    const dict = lang === 'zh-Hant' ? packs.shared_ui_zh : lang === 'ja' ? packs.shared_ui_ja : null;
    return (dict && typeof dict[key] === 'string') ? dict[key] : fallback;
  }

  global.azuUiString = uiStr;

  function bindGuideModal() {
    const openBtn = document.getElementById('openGuideBtn');
    const modal = document.getElementById('guideModal');
    const closeBtn = document.getElementById('closeGuideBtn');
    const bodyEl = document.getElementById('guideBody');
    const verPill = document.getElementById('guideVersionPill');
    const toolVerPill = document.getElementById('toolVersionPill');
    if (toolVerPill || verPill) {
      fetch('/api/versions').then(function (r) { return r.ok ? r.json() : null; }).then(function (v) {
        if (!v) return;
        const targets = (v && v.targets) ? v.targets : v;
        function renderVersions() {
          if (toolVerPill && targets.tool) toolVerPill.textContent = uiStr('toolPrefix', 'Tool ') + (targets.tool.version || targets.tool);
          if (verPill && targets.guide) verPill.textContent = uiStr('guidePrefix', 'Guide ') + (targets.guide.version || targets.guide);
        }
        renderVersions();
        global.addEventListener('azu:langchange', renderVersions);
      }).catch(function () {});
    }
    if (!openBtn || !modal) return;

    const loadGuide = function () {
      if (!bodyEl) return;
      const curLang = (typeof global.azuGetLang === 'function') ? global.azuGetLang() : 'en';
      if (bodyEl.dataset.loadedLang === curLang) return;
      bodyEl.textContent = uiStr('guideLoading', 'Loading guide...');
      fetch('/api/guide?lang=' + encodeURIComponent(curLang)).then(function (r) { return r.json(); }).then(function (d) {
        bodyEl.innerHTML = renderGuideMd(d.content || d.markdown || uiStr('guideEmpty', '# No guide content available'));
        bodyEl.dataset.loadedLang = curLang;
      }).catch(function (err) {
        bodyEl.textContent = uiStr('guideFailed', 'Failed to load guide: ') + err.message;
      });
    };
    const open = function () {
      modal.classList.add('open');
      modal.style.display = 'flex';
      loadGuide();
    };
    global.addEventListener('azu:langchange', function () {
      if (bodyEl) delete bodyEl.dataset.loadedLang;
      if (modal.classList.contains('open') || modal.style.display === 'flex') loadGuide();
    });
    const close = function () {
      modal.classList.remove('open');
      modal.style.display = 'none';
    };
    openBtn.addEventListener('click', open);
    if (closeBtn) closeBtn.addEventListener('click', close);
    modal.addEventListener('click', function (e) { if (e.target === modal) close(); });
    global.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && (modal.classList.contains('open') || modal.style.display === 'flex')) close();
    });
  }

  function bindAutoCloseHeartbeat() {
    // When embedded inside the Hub iframe, outer Hub owns the single tab heartbeat
    try { if (global.self !== global.top) return; } catch (e) {}
    if (global.__azuWfHeartbeatBound) return;
    global.__azuWfHeartbeatBound = true;
    const clientId = 'tab_' + Math.random().toString(36).slice(2, 10) + '_' + Date.now();
    let closing = false;
    let timer = null;
    let failCount = 0;
    let disconnected = false;

    const showDisconnectBanner = function () {
      disconnected = true;
      if (timer) { clearInterval(timer); timer = null; }
      let bar = document.getElementById('azu-disconnect-banner');
      if (!bar) {
        bar = document.createElement('div');
        bar.id = 'azu-disconnect-banner';
        bar.setAttribute('role', 'alert');
        bar.style.cssText = 'position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:99999;display:flex;align-items:center;gap:10px;padding:10px 14px;border-radius:10px;background:#1e1b2e;border:1px solid rgba(245,158,11,0.65);color:#fef3c7;font:500 13px/1.4 system-ui,-apple-system,sans-serif;box-shadow:0 12px 32px rgba(0,0,0,0.45);max-width:92vw;';
        const msg = document.createElement('span');
        msg.id = 'azu-disconnect-msg';
        msg.textContent = 'Disconnected from local server (polling paused).';
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.id = 'azu-disconnect-retry';
        btn.textContent = 'Retry Connection';
        btn.style.cssText = 'padding:5px 11px;border-radius:7px;border:1px solid rgba(245,158,11,0.7);background:#f59e0b;color:#0b1120;font-weight:700;font-size:12px;cursor:pointer;white-space:nowrap;';
        btn.onclick = function () { retryConnection(); };
        bar.appendChild(msg);
        bar.appendChild(btn);
        document.body.appendChild(bar);
        if (typeof global.azuApplyI18n === 'function') global.azuApplyI18n(bar);
      } else {
        bar.style.display = 'flex';
      }
    };

    const hideDisconnectBanner = function () {
      disconnected = false;
      failCount = 0;
      const bar = document.getElementById('azu-disconnect-banner');
      if (bar) bar.style.display = 'none';
    };

    const retryConnection = function () {
      const btn = document.getElementById('azu-disconnect-retry');
      const msg = document.getElementById('azu-disconnect-msg');
      if (btn) btn.disabled = true;
      fetch('/api/heartbeat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ visible: document.visibilityState !== 'hidden', client_id: clientId }),
      }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        hideDisconnectBanner();
        if (!timer && !closing) timer = setInterval(ping, 2500);
        try { global.dispatchEvent(new CustomEvent('azu-reconnected')); } catch (e) {}
      }).catch(function () {
        if (msg) msg.textContent = 'Still unable to reach local server. Click Retry when ready.';
      }).finally(function () {
        if (btn) btn.disabled = false;
      });
    };

    global.azuReportDisconnect = showDisconnectBanner;
    global.azuReconnect = retryConnection;
    global.azuIsDisconnected = function () { return disconnected; };

    const ping = function () {
      if (closing || disconnected) return;
      try {
        fetch('/api/heartbeat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ visible: document.visibilityState !== 'hidden', client_id: clientId }),
          keepalive: true,
        }).then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          failCount = 0;
        }).catch(function () {
          failCount += 1;
          if (failCount >= 2) showDisconnectBanner();
        });
      } catch (e) {
        failCount += 1;
        if (failCount >= 2) showDisconnectBanner();
      }
    };

    const sendBye = function () {
      if (closing) return;
      closing = true;
      if (timer) { clearInterval(timer); timer = null; }
      const bodyStr = JSON.stringify({ client_id: clientId });
      try {
        if (navigator.sendBeacon) {
          navigator.sendBeacon('/api/client-bye', new Blob([bodyStr], { type: 'application/json' }));
        } else {
          fetch('/api/client-bye', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: bodyStr,
            keepalive: true,
          }).catch(function () {});
        }
      } catch (e) {}
    };

    ping();
    timer = setInterval(ping, 2500);
    document.addEventListener('visibilitychange', ping);
    global.addEventListener('pageshow', function (e) {
      if (e && e.persisted) {
        closing = false;
        if (!timer) timer = setInterval(ping, 2500);
        ping();
      }
    });
    global.addEventListener('pagehide', sendBye);
  }

  function bindHubIframeBridge() {
    let inFrame = false;
    try { inFrame = global.self !== global.top; } catch (e) { inFrame = false; }
    if (!inFrame) return;
    global.addEventListener('message', function (e) {
      if (e.data && (e.data.type === 'azu-theme' || e.data.type === 'azu-tool-theme') && e.data.theme) {
        document.documentElement.setAttribute('data-theme', e.data.theme);
      }
    });
    // Intercept cross-tool links so Hub switches tabs without reloading
    document.addEventListener('click', function (e) {
      const a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      if (!a) return;
      const href = a.getAttribute('href') || '';
      if (href === '/' || href === '/wizard') {
        e.preventDefault();
        global.top.postMessage({ type: 'azu-hub-open', tool: 'wizard', query: '' }, '*');
      } else if (href.startsWith('/embed-studio')) {
        e.preventDefault();
        global.top.postMessage({ type: 'azu-hub-open', tool: 'embed-studio', query: '' }, '*');
      } else if (href.startsWith('/version-log')) {
        e.preventDefault();
        const qIdx = href.indexOf('?');
        global.top.postMessage({ type: 'azu-hub-open', tool: 'version-log', query: qIdx >= 0 ? href.slice(qIdx + 1) : '' }, '*');
      }
    });
  }

  let _azuToastTimer = null;
  // Universal floating toast notification (reusable across all tools)
  global.azuToast = function (msg, isErr) {
    if (!msg) return;
    var el = document.getElementById("azu-global-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "azu-global-toast";
      el.setAttribute("role", "status");
      el.style.cssText =
        "position:fixed;right:20px;bottom:20px;z-index:2147483000;max-width:440px;" +
        "padding:11px 16px;border-radius:10px;font-size:13px;font-weight:600;" +
        "font-family:system-ui,-apple-system,sans-serif;line-height:1.45;" +
        "box-shadow:0 12px 32px rgba(0,0,0,.55);pointer-events:none;" +
        "opacity:0;transform:translateY(10px);transition:opacity .18s ease,transform .18s ease;";
      document.body.appendChild(el);
    }
    el.textContent = String(msg);
    if (isErr) {
      el.style.background = "rgba(127, 29, 29, 0.97)";
      el.style.border = "1px solid rgba(248, 113, 113, 0.85)";
      el.style.color = "#fee2e2";
    } else {
      el.style.background = "rgba(6, 78, 59, 0.97)";
      el.style.border = "1px solid rgba(52, 211, 153, 0.85)";
      el.style.color = "#ecfdf5";
    }
    el.style.opacity = "1";
    el.style.transform = "translateY(0)";
    clearTimeout(el._azuToastTimer);
    el._azuToastTimer = setTimeout(function () {
      el.style.opacity = "0";
      el.style.transform = "translateY(10px)";
    }, isErr ? 4200 : 3000);
  };

  function _ensureLoadingStyles() {
    if (document.getElementById('azu-shared-loading-style')) return;
    const st = document.createElement('style');
    st.id = 'azu-shared-loading-style';
    st.textContent = `
      .azu-page-mask {
        position: fixed; inset: 0; z-index: 9970;
        background: rgba(2, 6, 23, 0.82); backdrop-filter: blur(5px);
        display: none; align-items: center; justify-content: center; flex-direction: column; gap: 10px;
        color: #38bdf8; font: 600 14px/1.4 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", sans-serif;
      }
      .azu-page-mask.show { display: flex; }
      :root[data-theme="light"] .azu-page-mask { background: rgba(241, 245, 249, 0.84); color: #0284c7; }
      .azu-page-mask-card {
        display: inline-flex; align-items: center; gap: 10px; padding: 12px 20px; border-radius: 12px;
        background: rgba(15, 23, 42, 0.92); border: 1px solid rgba(56, 189, 248, 0.35);
        box-shadow: 0 18px 46px rgba(0, 0, 0, 0.45);
      }
      :root[data-theme="light"] .azu-page-mask-card { background: rgba(255, 255, 255, 0.96); border-color: rgba(2, 132, 199, 0.3); box-shadow: 0 14px 36px rgba(15, 23, 42, 0.14); }
      .azu-fetch-pill {
        position: fixed; top: 12px; left: 50%; transform: translateX(-50%) translateY(-8px); z-index: 9980;
        display: inline-flex; align-items: center; gap: 6px; padding: 6px 14px; border-radius: 999px;
        background: rgba(15, 23, 42, 0.92); border: 1px solid rgba(56, 189, 248, 0.45); color: #7dd3fc;
        font: 600 12px/1.2 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", sans-serif;
        box-shadow: 0 10px 28px rgba(0, 0, 0, 0.38); opacity: 0; pointer-events: none; transition: opacity .16s ease, transform .16s ease;
      }
      .azu-fetch-pill.show { opacity: 1; transform: translateX(-50%) translateY(0); }
      :root[data-theme="light"] .azu-fetch-pill { background: rgba(255, 255, 255, 0.96); color: #0284c7; border-color: rgba(2, 132, 199, 0.4); box-shadow: 0 8px 24px rgba(15, 23, 42, 0.14); }
      .azu-loading-dots { display: inline-flex; width: 1.4em; text-align: left; }
      .azu-loading-dots span { opacity: 0.2; animation: azuDotWave 1.2s infinite; }
      .azu-loading-dots span:nth-child(2) { animation-delay: 0.2s; }
      .azu-loading-dots span:nth-child(3) { animation-delay: 0.4s; }
      .azu-inline-loading {
        display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 8px;
        background: rgba(56, 189, 248, 0.08); border: 1px dashed rgba(56, 189, 248, 0.35);
        color: #7dd3fc; font: 600 12px/1.3 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", sans-serif;
      }
      :root[data-theme="light"] .azu-inline-loading { background: rgba(2, 132, 199, 0.08); border-color: rgba(2, 132, 199, 0.35); color: #0284c7; }
      @keyframes azuDotWave { 0%, 20% { opacity: 0.2; } 50% { opacity: 1; } 100% { opacity: 0.2; } }
    `;
    document.head.appendChild(st);
  }

  let _azuPageMaskCount = 0;
  global.azuPageLoading = function (on, label) {
    _ensureLoadingStyles();
    let mask = document.getElementById('azu-shared-page-mask');
    if (!mask) {
      mask = document.createElement('div');
      mask.id = 'azu-shared-page-mask';
      mask.className = 'azu-page-mask';
      mask.innerHTML = '<div class="azu-page-mask-card"><span id="azu-shared-page-mask-text">' + escHtml(uiStr('loading', 'Loading')) + '</span><span class="azu-loading-dots"><span>.</span><span>.</span><span>.</span></span></div>';
      document.body.appendChild(mask);
    }
    _azuPageMaskCount = Math.max(0, _azuPageMaskCount + (on ? 1 : -1));
    if (on) {
      const txt = mask.querySelector('#azu-shared-page-mask-text');
      if (txt) setLoadingLabel(txt, label, 'loadingTool', 'Loading tool');
    }
    const active = _azuPageMaskCount > 0;
    mask.classList.toggle('show', active);
    try { if (global.self !== global.top) global.parent.postMessage({ type: 'azu-tool-loading', loading: active }, '*'); } catch (e) {}
  };

  let _azuLoadCount = 0;
  global.azuLoading = function (on, label) {
    _ensureLoadingStyles();
    let pill = document.getElementById('azu-shared-loading');
    if (!pill) {
      pill = document.createElement('div');
      pill.id = 'azu-shared-loading';
      pill.className = 'azu-fetch-pill';
      pill.innerHTML = '<span id="azu-shared-loading-text">' + escHtml(uiStr('loading', 'Loading')) + '</span><span class="azu-loading-dots"><span>.</span><span>.</span><span>.</span></span>';
      document.body.appendChild(pill);
    }
    _azuLoadCount = Math.max(0, _azuLoadCount + (on ? 1 : -1));
    if (on) {
      const txt = pill.querySelector('#azu-shared-loading-text');
      if (txt) setLoadingLabel(txt, label, 'processing', 'Processing');
    }
    pill.classList.toggle('show', _azuLoadCount > 0);
  };


  global.azuInlineLoading = function (target, on, label) {
    _ensureLoadingStyles();
    const el = typeof target === 'string' ? document.querySelector(target) : target;
    if (!el) return;
    const existing = el.querySelector(':scope > .azu-inline-loading');
    if (!on) {
      if (existing) existing.remove();
      return;
    }
    
    if (existing) {
      const t = existing.querySelector('.azu-inline-loading-text');
      if (t) setLoadingLabel(t, label, 'loading', 'Loading');
      return;
    }
    const badge = document.createElement('div');
    badge.className = 'azu-inline-loading';
    badge.innerHTML = `<span class="azu-inline-loading-text"></span><span class="azu-loading-dots"><span>.</span><span>.</span><span>.</span></span>`;
    setLoadingLabel(badge.firstElementChild, label, 'loading', 'Loading');
    el.prepend(badge);
  };

  global.azuFetch = async function (url, opts) {
    const o = opts || {};
    const useMask = !!o.mask;
    const showHint = o.label !== false;
    const label = typeof o.label === 'string' && o.label ? o.label : (useMask ? uiStr('loading', 'Loading') : uiStr('loadingData', 'Loading data'));
    const fetchOpts = { method: o.method || 'GET', headers: Object.assign({}, o.headers || {}) };
    if (o.body !== undefined) {
      if (typeof o.body === 'string' || o.body instanceof FormData) {
        fetchOpts.body = o.body;
      } else {
        if (!fetchOpts.headers['Content-Type']) fetchOpts.headers['Content-Type'] = 'application/json';
        fetchOpts.body = JSON.stringify(o.body);
      }
    }
    if (showHint) {
      if (useMask) global.azuPageLoading(true, label);
      else global.azuLoading(true, label);
    }
    try {
      const res = await fetch(url, fetchOpts);
      if (o.raw) return res;
      const data = await res.json();
      if (!res.ok || (data && data.ok === false)) {
        throw new Error((data && data.error) || ('HTTP ' + res.status));
      }
      return data;
    } catch (err) {
      if (!o.silent && global.azuToast) global.azuToast(err.message || uiStr('requestFailed', 'Request failed'), true);
      throw err;
    } finally {
      if (showHint) {
        if (useMask) global.azuPageLoading(false);
        else global.azuLoading(false);
      }
    }
  };

  global.azuToggleTheme = function (explicitTheme) {
    const cur = document.documentElement.getAttribute('data-theme') || 'dark';
    const next = (explicitTheme === 'light' || explicitTheme === 'dark') ? explicitTheme : (cur === 'dark' ? 'light' : 'dark');
    document.documentElement.setAttribute('data-theme', next);
    try {
      localStorage.setItem('azu-theme', next);
      localStorage.setItem('azu-tool-theme', next);
    } catch {}
    return next;
  };


  function _normLang(raw) {
    const s = String(raw || '').trim().toLowerCase();
    if (s === 'zh' || s === 'zh-tw' || s === 'zh-hant' || s.startsWith('zh-')) return 'zh-Hant';
    if (s === 'ja' && global.self === global.top && document.querySelector('option[value="ja"]')) return 'ja';
    return 'en';
  }

  global.azuGetLang = function () {
    const policyMode = global.AZU_I18N_PACKS && global.AZU_I18N_PACKS.policy && global.AZU_I18N_PACKS.policy.default_display;
    if (policyMode === 'en' || policyMode === 'zh') return _normLang(policyMode);
    try {
      const saved = localStorage.getItem('azu_ui_lang') || localStorage.getItem('azu_wizard_lang');
      if (saved) return _normLang(saved);
    } catch (_) {}
    return 'en';
  };

  function _syncUiStrings(lang) {
    const packs = global.AZU_I18N_PACKS || {};
    if (lang === 'zh-Hant' && packs.shared_ui_zh) {
      global.AZU_UI_STRINGS = packs.shared_ui_zh;
    } else {
      global.AZU_UI_STRINGS = lang === 'ja' ? packs.shared_ui_ja : null;
    }
  }

  let patternSource;
  let patterns;
  function getPatterns(raw) {
    if (raw !== patternSource || !patterns) {
      patternSource = raw;
      patterns = [];
      for (const [source, replacement, choice] of raw || []) {
        if (!replacement && choice !== 'zh') continue;
        try { patterns.push([new RegExp(source), replacement, choice]); } catch (_) {}
      }
    }
    return patterns;
  }

  function resolvePhrase(text, packs) {
    const map = packs.zh_to_en || {};
    const choices = packs.display_defaults?.phrases || {};
    const choiceOf = key => Object.hasOwn(choices, key) ? choices[key] : null;
    const has = key => Object.hasOwn(map, key) && (map[key] || choiceOf(key) === 'zh');
    const exact = key => choiceOf(key) === 'zh' || !has(key) ? key : map[key];
    if (has(text)) return {kind: 'exact', text: exact(text), choice: choiceOf(text)};
    const numbered = text.match(/^(\[\d+\]\s+)(.+)$/);
    if (numbered && has(numbered[2])) {
      return {kind: 'prefix', text: numbered[1] + exact(numbered[2]), choice: choiceOf(numbered[2])};
    }
    for (const [pattern, replacement, choice] of getPatterns(packs.zh_to_en_patterns)) {
      if (!pattern.test(text)) continue;
      let output = text;
      if (choice !== 'zh') {
        // $n preserves data. $(n) translates a captured UI label.
        output = !/\$\(\d+\)/.test(replacement) ? text.replace(pattern, replacement)
          : text.replace(pattern, (...match) =>
            replacement.replace(/\$\((\d+)\)|\$(\d+)/g, (_, label, raw) =>
              label ? exact(match[Number(label)] || '') : (match[Number(raw)] || '')));
      }
      return {kind: 'regex', text: output, choice};
    }
    return {kind: 'unmatched', text};
  }
  global.azuResolvePhrase = resolvePhrase;
  global.azuTranslatePhrase = (text, packs) => resolvePhrase(text, packs).text;

  // Wizard and Embed Studio also offer Japanese. Look up complete messages,
  // including their named fields, before putting repository data back in.
  global.azuRegisterPageMessages = function (rows) {
    const exact = new Map();
    const templates = [];
    for (const row of rows) {
      for (const source of new Set(row.slice(0, 2))) {
        if (!/\{\d+\}/.test(source)) { exact.set(source, row); continue; }
        const fields = [];
        const parts = source.split(/(\{\d+\})/).map(part => {
          if (/^\{\d+\}$/.test(part)) { fields.push(part); return '(.*?)'; }
          return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        });
        templates.push({pattern: new RegExp('^' + parts.join('') + '$'), fields, row});
      }
    }
    global.azuPagePhrase = function (phrase, lang) {
      const index = lang === 'zh-Hant' ? 0 : lang === 'ja' ? 2 : 1;
      if (exact.has(phrase)) return exact.get(phrase)[index];
      for (const {pattern, fields, row} of templates) {
        const match = pattern.exec(phrase);
        if (match) return row[index].replace(/\{\d+\}/g, field => match[1 + fields.indexOf(field)]);
      }
    };
  };

  global.azuTranslateText = function (raw) {
    const text = String(raw == null ? '' : raw);
    const phrase = text.trim();
    if (!phrase) return text;
    const lang = global.azuGetLang();
    const packs = global.AZU_I18N_PACKS || {};
    const match = resolvePhrase(phrase, packs);
    if (match.choice) return text.replace(phrase, () => match.text);
    const shared = sharedKeys.get(phrase);
    if (shared) return text.replace(phrase, () => uiStr(shared.key, shared.fallback));
    const local = global.azuPagePhrase && global.azuPagePhrase(phrase, lang);
    const result = local ?? (lang === 'zh-Hant' ? phrase : match.text);
    return text.replace(phrase, () => result);
  };

  const textState = new WeakMap();
  const attrState = new WeakMap();
  const attributes = ['placeholder', 'title', 'aria-label', 'alt', 'label'];
  const selector = attributes.map(attr => '[' + attr + ']').join(',');
  const skip = 'script,style,textarea,code,[translate="no"]';
  function updateText(node) {
    const parent = node.parentElement;
    if (!parent || parent.closest(skip) || parent.closest('[data-i18n]')) return;
    const current = node.nodeValue;
    if (!current.trim()) return;
    const last = textState.get(node);
    const source = last && last.output === current ? last.source : current;
    let output = global.azuTranslateText(source);
    if (last && last.dots) output = output.replace(/[….]+$/, '').trimEnd();
    if (current !== output) node.nodeValue = output;
    textState.set(node, {source, output, dots: last && last.dots});
  }

  global.azuSetText = function (el, raw, dots = false) {
    const source = String(raw ?? '');
    let output = global.azuTranslateText(source);
    if (dots) output = output.replace(/[….]+$/, '').trimEnd();
    el.textContent = output;
    if (el.firstChild) textState.set(el.firstChild, {source, output, dots});
  };

  function updateAttrs(el) {
    if (el.closest('script,style,code,[translate="no"]')) return;
    const state = attrState.get(el) || {};
    for (const key of attributes) {
      if (!el.hasAttribute(key)) { delete state[key]; continue; }
      const current = el.getAttribute(key);
      const last = state[key];
      const source = last && last.output === current ? last.source : current;
      const output = global.azuTranslateText(source);
      if (current !== output) el.setAttribute(key, output);
      state[key] = {source, output};
    }
    attrState.set(el, state);
  }

  function translateTree(root) {
    if (root.nodeType === Node.TEXT_NODE) { updateText(root); return; }
    if (!root.querySelectorAll) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) updateText(walker.currentNode);
    if (root.matches && root.matches(selector)) updateAttrs(root);
    root.querySelectorAll(selector).forEach(updateAttrs);
  }

  global.azuApplyI18n = function (root) {
    const lang = global.azuGetLang();
    document.documentElement.lang = lang;
    _syncUiStrings(lang);
    if (root || document.body) translateTree(root || document.body);
    if (!root && document.querySelector('title')) translateTree(document.querySelector('title'));
    return lang;
  };

  global.azuSetLang = function (lang, fromParent) {
    const norm = _normLang(lang);
    try {
      localStorage.setItem('azu_ui_lang', norm);
      localStorage.setItem('azu_wizard_lang', norm === 'zh-Hant' ? 'zh-TW' : norm);
    } catch (_) {}
    document.documentElement.lang = norm;
    _syncUiStrings(norm);
    global.azuApplyI18n();
    document.querySelectorAll('[data-lang-opt]').forEach((btn) => {
      const active = btn.getAttribute('data-lang-opt') === norm;
      btn.classList.toggle('active-lang', active);
    });
    const standaloneLbl = document.getElementById('azu-standalone-lang-lbl');
    if (standaloneLbl) standaloneLbl.textContent = norm === 'zh-Hant' ? '\u7e41' : 'EN';
    try {
      global.dispatchEvent(new CustomEvent('azu:langchange', { detail: { lang: norm } }));
    } catch (_) {}
    if (!fromParent) {
      document.querySelectorAll('iframe').forEach((f) => {
        try { f.contentWindow.postMessage({ type: 'azu-lang', lang: norm }, '*'); } catch (_) {}
      });
      if (global.self !== global.top) {
        try { global.parent.postMessage({ type: 'azu-lang', lang: norm }, '*'); } catch (_) {}
      }
    }
    return norm;
  };

  function _mountStandaloneLangMenu() {
    if (global.self !== global.top) return;
    if (document.getElementById('nav-menu-dropdown')) return; // Hub has language inside Menu dropdown
    if (document.getElementById('langSelect') || document.getElementById('esLangSelect')) return;
    if (document.getElementById('azu-standalone-lang-wrap')) return;
    const style = document.createElement('style');
    style.textContent =
      '.azu-lang-float{position:fixed;right:14px;bottom:14px;z-index:9990;font-family:system-ui,sans-serif;}' +
      '.azu-lang-btn{display:inline-flex;align-items:center;gap:5px;height:30px;padding:0 10px;border-radius:999px;border:1px solid var(--border,#334155);background:var(--panel,#111827);color:var(--text,#e2e8f0);font-size:12px;font-weight:600;cursor:pointer;box-shadow:0 4px 14px rgba(0,0,0,.32);}' +
      '.azu-lang-btn:hover{border-color:var(--accent,#38bdf8);color:var(--accent,#38bdf8);}' +
      '.azu-lang-btn svg{width:14px;height:14px;}' +
      '.azu-lang-pop{position:absolute;right:0;bottom:36px;min-width:130px;display:none;flex-direction:column;gap:2px;padding:5px;border-radius:9px;border:1px solid var(--border,#334155);background:var(--panel,#111827);box-shadow:0 10px 26px rgba(0,0,0,.45);}' +
      '.azu-lang-float.open .azu-lang-pop{display:flex;}' +
      '.azu-lang-opt{display:flex;align-items:center;justify-content:space-between;padding:6px 9px;border:0;border-radius:6px;background:transparent;color:var(--text,#e2e8f0);font-size:12px;cursor:pointer;text-align:left;}' +
      '.azu-lang-opt:hover{background:rgba(56,189,248,.14);color:var(--accent,#38bdf8);}' +
      '.azu-lang-opt .chk{opacity:0;font-weight:700;}' +
      '.azu-lang-opt.active-lang .chk{opacity:1;color:var(--accent,#38bdf8);}';
    document.head.appendChild(style);
    const wrap = document.createElement('div');
    wrap.id = 'azu-standalone-lang-wrap';
    wrap.className = 'azu-lang-float';
    const cur = global.azuGetLang();
    wrap.innerHTML =
      '<div class="azu-lang-pop" role="menu">' +
      '<button type="button" class="azu-lang-opt' + (cur === 'en' ? ' active-lang' : '') + '" data-lang-opt="en"><span>English (EN)</span><span class="chk" data-svg="check"></span></button>' +
      '<button type="button" class="azu-lang-opt' + (cur === 'zh-Hant' ? ' active-lang' : '') + '" data-lang-opt="zh-Hant"><span>\u7e41\u9ad4\u4e2d\u6587</span><span class="chk" data-svg="check"></span></button>' +
      '</div>' +
      '<button type="button" class="azu-lang-btn" id="azu-standalone-lang-btn" title="Language"><span data-svg="globe"></span><span id="azu-standalone-lang-lbl">' + (cur === 'zh-Hant' ? '\u7e41' : 'EN') + '</span></button>';
    document.body.appendChild(wrap);
    hydrateSvgs(wrap);
    wrap.querySelector('#azu-standalone-lang-btn').addEventListener('click', (e) => {
      e.stopPropagation();
      wrap.classList.toggle('open');
    });
    wrap.querySelectorAll('[data-lang-opt]').forEach((b) => {
      b.addEventListener('click', () => {
        global.azuSetLang(b.getAttribute('data-lang-opt'));
        wrap.classList.remove('open');
      });
    });
    document.addEventListener('click', (e) => {
      if (!wrap.contains(e.target)) wrap.classList.remove('open');
    });
  }

  function _bindLangBridge() {
    global.addEventListener('message', function (e) {
      if (e && e.data && e.data.type === 'azu-lang' && e.data.lang) {
        global.azuSetLang(e.data.lang, true);
      }
    });
    _syncUiStrings(global.azuGetLang());
    global.azuApplyI18n();
    _mountStandaloneLangMenu();
    if (typeof MutationObserver === 'function' && document.body) {
      const obs = new MutationObserver(records => {
        for (const record of records) {
          if (record.type === 'attributes') updateAttrs(record.target);
          else if (record.type === 'characterData') updateText(record.target);
          else record.addedNodes.forEach(translateTree);
        }
      });
      obs.observe(document.body, { childList: true, subtree: true, characterData: true,
        attributes: true, attributeFilter: attributes });
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    hydrateSvgs(document);
    _bindLangBridge();
    bindGuideModal();
    bindAutoCloseHeartbeat();
    bindHubIframeBridge();
  });

  // Universal drag-to-resize splitter helper with localStorage persistence
  global.azuBindSplitter = function (opts) {
    if (!opts || !opts.handle || !opts.target || !opts.cssVar) return;
    var handle = opts.handle;
    var target = opts.target;
    var cssVar = opts.cssVar;
    var side = opts.side || "left"; // "left" = width grows right; "right" = width grows left
    var minW = Number(opts.min || 220);
    var maxW = Number(opts.max || 900);
    var defaultVal = opts.defaultValue || "";
    var storageKey = opts.storageKey || "";

    function clamp(v) { return Math.max(minW, Math.min(maxW, Math.round(v))); }
    function applyPx(px) {
      target.style.setProperty(cssVar, clamp(px) + "px");
      if (storageKey) { try { localStorage.setItem(storageKey, String(clamp(px))); } catch (e) {} }
    }
    if (storageKey) {
      try {
        var saved = Number(localStorage.getItem(storageKey));
        if (saved >= minW && saved <= maxW) target.style.setProperty(cssVar, saved + "px");
      } catch (e) {}
    }

    handle.addEventListener("dblclick", function () {
      if (defaultVal) target.style.setProperty(cssVar, defaultVal);
      else target.style.removeProperty(cssVar);
      if (storageKey) { try { localStorage.removeItem(storageKey); } catch (e) {} }
    });

    handle.addEventListener("mousedown", function (e) {
      if (e.button !== 0) return;
      e.preventDefault();
      var startX = e.clientX;
      var rect = opts.measureEl ? opts.measureEl.getBoundingClientRect() : null;
      var startW = rect ? rect.width : (minW + 120);
      handle.classList.add("dragging");
      document.body.style.cursor = "col-resize";
      document.body.style.userSelect = "none";
      var iframes = document.querySelectorAll("iframe");
      iframes.forEach(function (f) { f.style.pointerEvents = "none"; });

      function onMove(ev) {
        var dx = ev.clientX - startX;
        var next = side === "right" ? (startW - dx) : (startW + dx);
        applyPx(next);
      }
      function onUp() {
        handle.classList.remove("dragging");
        document.body.style.cursor = "";
        document.body.style.userSelect = "";
        iframes.forEach(function (f) { f.style.pointerEvents = ""; });
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
      }
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  };


  // Universal Discord Release Embed card renderer (shared by Studio & Embed Studio)
  function _dcEsc(s) {
    return String(s || "").replace(/[&<>"]/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c] || c;
    });
  }
  function _dcInlineMd(line) {
    var html = _dcEsc(line);
    html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, function (_, lbl, url) {
      return '<a href="' + url + '" target="_blank" rel="noopener" style="color:#00a8fc;text-decoration:none;">' + lbl + '</a>';
    });
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/`([^`]+)`/g, '<code style="background:rgba(0,0,0,.35);padding:1px 4px;border-radius:3px;font-size:12px;">$1</code>');
    return html;
  }
  function _dcDescHtml(desc) {
    return String(desc || "").split(/\r?\n/).map(function (raw) {
      if (raw.indexOf("## ") === 0) {
        return '<div style="font-size:16px;font-weight:700;color:#f2f3f5;margin:0 0 2px;line-height:1.3;">' + _dcInlineMd(raw.slice(3)) + '</div>';
      }
      if (raw.indexOf("### ") === 0) {
        return '<div style="font-size:14px;font-weight:700;color:#f2f3f5;margin:6px 0 3px;line-height:1.35;">' + _dcInlineMd(raw.slice(4)) + '</div>';
      }
      if (raw.indexOf("-# ") === 0) {
        return '<div style="font-size:11.5px;color:#949ba4;margin:0 0 4px;">' + _dcInlineMd(raw.slice(3)) + '</div>';
      }
      if (!raw.trim()) return '<div style="height:4px;"></div>';
      return '<div style="font-size:13px;color:#dbdee1;line-height:1.45;">' + _dcInlineMd(raw) + '</div>';
    }).join("");
  }
  global.azuRenderDiscordEmbed = function (containerEl, payload) {
    if (!containerEl || !payload || !payload.embeds || !payload.embeds[0]) return;
    var emb = payload.embeds[0];
    var hex = "#" + (Number(emb.color || 0x44D4BE) & 0xFFFFFF).toString(16).padStart(6, "0").toUpperCase();
    var authorHtml = "";
    if (emb.author && emb.author.name) {
      var initChar = _dcEsc(emb.author.name.slice(0, 1).toUpperCase());
      var fallbackBadge = '<span class="azu-dc-av-fb" style="width:18px;height:18px;border-radius:50%;background:#3f4147;color:#f2f3f5;font-size:10px;font-weight:700;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;">' + initChar + '</span>';
      var av = emb.author.icon_url
        ? '<img class="azu-dc-av-img" src="' + _dcEsc(emb.author.icon_url) + '" alt="" referrerpolicy="no-referrer" style="width:18px;height:18px;border-radius:50%;object-fit:cover;flex:0 0 auto;" /><span class="azu-dc-av-fb" style="display:none;width:18px;height:18px;border-radius:50%;background:#3f4147;color:#f2f3f5;font-size:10px;font-weight:700;align-items:center;justify-content:center;flex:0 0 auto;">' + initChar + '</span>'
        : fallbackBadge;
      authorHtml = '<div style="display:flex;align-items:center;gap:6px;margin-bottom:5px;font-size:12px;font-weight:600;color:#f2f3f5;">' + av + '<span>' + _dcEsc(emb.author.name) + '</span></div>';
    }
    var thumbHtml = (emb.thumbnail && emb.thumbnail.url)
      ? '<img class="azu-dc-media" src="' + _dcEsc(emb.thumbnail.url) + '" alt="" referrerpolicy="no-referrer" style="width:56px;height:56px;border-radius:6px;object-fit:cover;flex:0 0 auto;margin-left:12px;" />'
      : "";
    var bannerHtml = (emb.image && emb.image.url)
      ? '<img class="azu-dc-media" src="' + _dcEsc(emb.image.url) + '" alt="" referrerpolicy="no-referrer" style="width:100%;max-height:160px;object-fit:cover;border-radius:6px;margin-top:8px;display:block;" />'
      : "";
    var footerParts = [];
    if (emb.footer && emb.footer.text) footerParts.push(_dcEsc(emb.footer.text));
    if (emb.timestamp) footerParts.push("Today");
    var footerHtml = footerParts.length
      ? '<div style="margin-top:8px;font-size:11px;color:#949ba4;">' + footerParts.join(" · ") + '</div>'
      : "";
    var mentionHtml = payload.content
      ? '<div style="margin-bottom:4px;"><span style="background:rgba(88,101,242,.3);color:#c9cdfb;padding:1px 5px;border-radius:4px;font-size:12px;font-weight:600;">@Release</span></div>'
      : "";
    containerEl.innerHTML =
      '<div style="background:#313338;border-radius:10px;padding:10px 12px;font-family:system-ui,-apple-system,sans-serif;color:#dbdee1;">' +
        '<div style="display:flex;gap:10px;align-items:flex-start;">' +
          '<div style="width:32px;height:32px;border-radius:50%;background:#38bdf8;color:#0b1220;font-weight:800;font-size:14px;display:flex;align-items:center;justify-content:center;flex:0 0 auto;">A</div>' +
          '<div style="flex:1;min-width:0;">' +
            '<div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">' +
              '<span style="font-size:13.5px;font-weight:600;color:#f2f3f5;">Release Bot</span>' +
              '<span style="background:#5865f2;color:#fff;font-size:9.5px;font-weight:700;padding:1px 5px;border-radius:3px;">APP</span>' +
            '</div>' +
            mentionHtml +
            '<div style="background:#2b2d31;border-left:4px solid ' + hex + ';border-radius:4px;padding:10px 12px;max-width:520px;">' +
              '<div style="display:flex;align-items:flex-start;justify-content:space-between;">' +
                '<div style="flex:1;min-width:0;">' + authorHtml + _dcDescHtml(emb.description) + '</div>' +
                thumbHtml +
              '</div>' +
              bannerHtml +
              footerHtml +
            '</div>' +
          '</div>' +
        '</div>' +
      '</div>';
    containerEl.querySelectorAll('img.azu-dc-av-img').forEach(function (img) {
      img.addEventListener('error', function () {
        img.style.display = 'none';
        var fb = img.nextElementSibling;
        if (fb && fb.classList.contains('azu-dc-av-fb')) fb.style.display = 'inline-flex';
      });
    });
    containerEl.querySelectorAll('img.azu-dc-media').forEach(function (img) {
      img.addEventListener('error', function () { img.style.display = 'none'; });
    });
  };

})(window);
