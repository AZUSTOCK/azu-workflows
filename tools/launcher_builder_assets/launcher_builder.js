  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc ? window.azuEsc(s) : String(s == null ? '' : s);
  const toast = (msg, err) => { if (window.azuToast) window.azuToast(msg, !!err); };
  const api = (url, body) => window.azuApiJson(url, body);
  const state = { env: null, lastCs: '', selectedPresetVal: '', selectedScPresetId: '' };

  function switchTab(tab) {
    document.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('primary', b.dataset.tab === tab));
    document.querySelectorAll('.lb-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + tab));
  }

  function applyPreset(val) {
    if (!state.env) return;
    const root = state.env.target_dir || '';
    const sep = root.includes('\\') ? '\\' : '/';
    if (val.startsWith('preset:')) {
      const id = val.slice(7);
      const p = (state.env.presets || []).find(x => x.id === id);
      if (!p) return;
      $('appName').value = p.name;
      $('targetPath').value = root + sep + p.script.replace(/\//g, sep);
      $('modeSel').value = 'python';
      $('extraArgs').value = (p.args || []).join(' ');
      $('hideConsoleChk').checked = p.hide_console !== false;
    } else if (val.startsWith('bat:')) {
      const rel = val.slice(4);
      const stem = rel.split('/').pop().replace(/\.(bat|cmd)$/i, '');
      $('appName').value = stem;
      $('targetPath').value = root + sep + rel.replace(/\//g, sep);
      $('modeSel').value = 'bat';
      $('extraArgs').value = '';
    }
    if (!$('outputDir').value.trim()) {
      $('outputDir').value = root + sep + 'dist' + sep + 'launchers';
    }
  }

  function renderEnv(env) {
    state.env = env;
    const s = env.summary || {};
    const pr = env.protocol || {};
    $('statsRow').innerHTML = `
      <div class="azu-stat"><b>${esc(env.platform)}</b><span>執行平台</span></div>
      <div class="azu-stat"><b>${s.csc_available ? '可用' : '匯出模式'}</b><span>內建 csc.exe</span></div>
      <div class="azu-stat"><b>${s.protocol_registered ? '已註冊' : '未註冊'}</b><span>azu:// 協定</span></div>
      <div class="azu-stat"><b>${s.bat_count || 0}</b><span>偵測 .bat 數</span></div>
      <div class="azu-stat"><b>${s.blocked_count || 0}</b><span>帶驗證標記檔</span></div>
    `;

    const presets = env.presets || [];
    const batFiles = env.bat_files || [];
    if (!state.selectedPresetVal && presets.length) {
      state.selectedPresetVal = 'preset:' + (presets.find(x => x.id === 'hub') ? 'hub' : presets[0].id);
    }
    const presetOpts = ['<option value="">自訂路徑…</option>'];
    if (presets.length) {
      presetOpts.push('<optgroup label="內建工具">' + presets.map(p => `<option value="preset:${esc(p.id)}">${esc(p.title || p.name)}</option>`).join('') + '</optgroup>');
    }
    if (batFiles.length) {
      presetOpts.push('<optgroup label="偵測到的 .bat">' + batFiles.map(b => `<option value="bat:${esc(b)}">${esc(b)}</option>`).join('') + '</optgroup>');
    }
    $('presetSel').innerHTML = presetOpts.join('');
    $('presetSel').value = state.selectedPresetVal || '';
    $('presetSel').onchange = () => {
      const val = $('presetSel').value;
      state.selectedPresetVal = val;
      if (val) applyPreset(val);
    };

    if (!state.selectedScPresetId && presets.length) {
      state.selectedScPresetId = presets[0].id;
    }
    $('scPresetSel').innerHTML = presets.map(p => `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join('');
    $('scPresetSel').value = state.selectedScPresetId || '';
    $('scPresetSel').onchange = () => {
      state.selectedScPresetId = $('scPresetSel').value;
      const hit = presets.find(x => x.id === state.selectedScPresetId);
      if (hit) $('scName').value = hit.title;
    };

    if (!$('targetPath').value.trim() && state.selectedPresetVal) {
      applyPreset(state.selectedPresetVal);
    }

    $('protoStatus').innerHTML = pr.registered
      ? `<span class="azu-pill ok">已註冊 azu://</span> <code style="margin-left:6px;">${esc(pr.command || '')}</code>`
      : `<span class="azu-pill warn">尚未註冊 azu://</span> ${env.is_windows ? '點擊下方按鈕即可免管理員權限寫入 HKCU。' : '目前非 Windows 環境，可先下載 .reg 檔到 Windows 匯入。'}`;

    $('presetLinks').innerHTML = (env.presets || []).map(p => `
      <div class="lb-preset-row">
        <div>
          <div style="font-weight:700;font-size:12.5px;">${esc(p.title)}</div>
          <div class="mono" style="font-size:11.5px;color:var(--muted);">${esc(p.protocol_url)}</div>
        </div>
        <button type="button" class="azu-btn small" data-copy-url="${esc(p.protocol_url)}"><span data-svg="copy"></span><span>複製</span></button>
      </div>
    `).join('');
    $('presetLinks').querySelectorAll('[data-copy-url]').forEach(btn => {
      btn.onclick = async () => {
        const ok = await window.azuCopyText(btn.dataset.copyUrl);
        toast(ok ? ('已複製 ' + btn.dataset.copyUrl) : '無法存取剪貼簿', !ok);
      };
    });
    $('pwaSnippet').textContent = pr.pwa_snippet || '';

    const blocked = env.blocked_files || [];
    $('blockedList').innerHTML = blocked.length
      ? `<div style="color:var(--warn);margin-bottom:6px;">偵測到 ${blocked.length} 個檔案帶有下載驗證標記：</div><ul style="margin:0;padding-left:18px;">${blocked.map(f => `<li class="mono">${esc(f)}</li>`).join('')}</ul>`
      : `<div style="color:var(--ok);">目前未偵測到帶有 Zone.Identifier 下載驗證標記的腳本檔。</div>`;
  }

  async function inspectEnv() {
    try {
      const res = await api('/api/launcher/inspect', { target_dir: ($('targetDir').value || '').trim() });
      renderEnv(res);
    } catch (err) { toast(err.message || '偵測失敗', true); }
  }

  async function previewCs() {
    try {
      const res = await api('/api/launcher/preview-cs', {
        target_path: $('targetPath').value.trim(),
        mode: $('modeSel').value,
        extra_args: $('extraArgs').value.trim(),
        working_dir: $('targetDir').value.trim(),
        hide_console: $('hideConsoleChk').checked,
      });
      state.lastCs = res.cs_source || '';
      $('csPreview').textContent = state.lastCs;
      toast('已產生 C# 原始碼預覽');
    } catch (err) { toast(err.message || '預覽失敗', true); }
  }

  async function buildExe() {
    try {
      const res = await api('/api/launcher/build-exe', {
        target_dir: $('targetDir').value.trim(),
        output_dir: $('outputDir').value.trim(),
        app_name: $('appName').value.trim(),
        target_path: $('targetPath').value.trim(),
        mode: $('modeSel').value,
        extra_args: $('extraArgs').value.trim(),
        working_dir: $('targetDir').value.trim(),
        icon_path: $('iconPath').value.trim(),
        hide_console: $('hideConsoleChk').checked,
        keep_source: $('keepSourceChk').checked,
      });
      if (res.compiled) {
        $('buildResult').innerHTML = `<span class="azu-pill ok">編譯成功</span> <code class="mono">${esc(res.exe_path)}</code>（${res.size_bytes} bytes）`;
        toast('已編譯原生 .exe 啟動器');
      } else {
        $('buildResult').innerHTML = `<span class="azu-pill warn">已匯出建置套件</span> <code>${esc(res.cs_path)}</code><div style="margin-top:4px;color:var(--muted);">${esc(res.note || '')}</div>`;
        toast('已匯出 .cs 與編譯腳本');
      }
      await previewCs();
    } catch (err) { toast(err.message || '編譯失敗', true); }
  }

  document.querySelectorAll('[data-tab]').forEach(btn => { btn.onclick = () => switchTab(btn.dataset.tab); });
  $('refreshBtn').onclick = inspectEnv;
  $('previewCsBtn').onclick = previewCs;
  $('buildExeBtn').onclick = buildExe;
  $('copyCsBtn').onclick = async () => {
    if (!state.lastCs) { toast('尚未產生原始碼', true); return; }
    const ok = await window.azuCopyText(state.lastCs);
    toast(ok ? '已複製 C# 原始碼' : '無法存取剪貼簿', !ok);
  };
  $('copyPwaBtn').onclick = async () => {
    const txt = $('pwaSnippet').textContent || '';
    if (!txt) return;
    const ok = await window.azuCopyText(txt);
    toast(ok ? '已複製 PWA 橋接程式碼' : '無法存取剪貼簿', !ok);
  };
  $('regProtoBtn').onclick = async () => {
    try { await api('/api/launcher/register-protocol', { scheme: 'azu' }); toast('已註冊 azu:// 協定'); await inspectEnv(); }
    catch (err) { toast(err.message || '註冊失敗', true); }
  };
  $('unregProtoBtn').onclick = async () => {
    try { await api('/api/launcher/unregister-protocol', { scheme: 'azu' }); toast('已解除 azu:// 協定'); await inspectEnv(); }
    catch (err) { toast(err.message || '解除失敗', true); }
  };
  $('dlRegBtn').onclick = async () => {
    try {
      const r = await api('/api/launcher/export-reg', { scheme: 'azu' });
      window.azuDownloadFile('register_azu_protocol.reg', r.reg_content, 'text/plain;charset=utf-8');
      toast('已下載 register_azu_protocol.reg');
    } catch (err) { toast(err.message || '匯出失敗', true); }
  };
  $('unblockBtn').onclick = async () => {
    try {
      const r = await api('/api/launcher/unblock', { target_dir: $('targetDir').value.trim() });
      toast(r.note || `已解除 ${r.unblocked_count || 0} 個檔案的下載驗證標記`);
      await inspectEnv();
    } catch (err) { toast(err.message || '解除失敗', true); }
  };
  $('createScBtn').onclick = async () => {
    const id = state.selectedScPresetId;
    const p = (state.env && state.env.presets || []).find(x => x.id === id);
    if (!p) return;
    const root = state.env.target_dir || '';
    const sep = root.includes('\\') ? '\\' : '/';
    const scriptPath = root + sep + p.script.replace(/\//g, sep);
    const args = `"${scriptPath}"` + ((p.args || []).length ? ' ' + p.args.join(' ') : '');
    try {
      const r = await api('/api/launcher/create-shortcut', {
        shortcut_name: $('scName').value.trim() || p.title,
        target_path: state.env.pythonw_exe || state.env.python_exe,
        arguments: args,
        working_dir: root,
        icon_path: $('iconPath').value.trim(),
        location: $('scLocation').value,
      });
      $('scResult').innerHTML = `<span class="azu-pill ok">已建立</span> <code>${esc(r.shortcut_path)}</code>`;
      toast('已建立桌面捷徑');
    } catch (err) { toast(err.message || '建立捷徑失敗', true); }
  };


  $('targetPath').addEventListener('input', () => {
    $('presetSel').value = '';
    state.selectedPresetVal = '';
  });

  window.azuInitRepoTool({ defaultRootUrl: '/api/launcher/default-root', repoSel: 'repoSel', targetInput: 'targetDir', onScan: inspectEnv });
  
  if (window.azuAttachFolderBrowse) {
    window.azuAttachFolderBrowse('outputDir', { rootInput: 'targetDir' });
  }
