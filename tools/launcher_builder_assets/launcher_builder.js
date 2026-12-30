  const $ = (id) => document.getElementById(id);
  const esc = (s) => window.azuEsc ? window.azuEsc(s) : String(s == null ? '' : s);
  const toast = (msg, err) => { if (window.azuToast) window.azuToast(msg, !!err); };
  const api = (url, body) => window.azuApiJson(url, body);
  const state = { env: null, lastCs: '', selectedPresetVal: '', selectedScPresetId: '', handoffDock: null };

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
      <div class="azu-stat"><b>${esc(env.platform)}</b><span>${azuT('launch.platform', '執行平台')}</span></div>
      <div class="azu-stat"><b>${s.csc_available ? azuT('launch.available', '可用') : azuT('launch.export_mode', '匯出模式')}</b><span>${azuT('launch.built_in_csc_exe', '內建 csc.exe')}</span></div>
      <div class="azu-stat"><b>${s.protocol_registered ? azuT('launch.registered', '已註冊') : azuT('launch.not_registered', '未註冊')}</b><span>${azuT('launch.azu_protocol', 'azu:// 協定')}</span></div>
      <div class="azu-stat"><b>${s.bat_count || 0}</b><span>${azuT('launch.detected_bat_files', '偵測 .bat 數')}</span></div>
      <div class="azu-stat"><b>${s.blocked_count || 0}</b><span>${azuT('launch.blocked_files', '帶驗證標記檔')}</span></div>
    `;

    const presets = env.presets || [];
    const batFiles = env.bat_files || [];
    if (!state.selectedPresetVal && presets.length) {
      state.selectedPresetVal = 'preset:' + (presets.find(x => x.id === 'hub') ? 'hub' : presets[0].id);
    }
    const presetOpts = ['<option value="">' + azuT('launch.custom_path', '自訂路徑…') + '</option>'];
    if (presets.length) {
      presetOpts.push(`<optgroup label="${esc(azuT('launch.optgroup_builtin', '內建工具'))}">` + presets.map(p => `<option value="preset:${esc(p.id)}">${esc(p.title || p.name)}</option>`).join('') + '</optgroup>');
    }
    if (batFiles.length) {
      presetOpts.push(`<optgroup label="${esc(azuT('launch.optgroup_bat', '偵測到的 .bat'))}">` + batFiles.map(b => `<option value="bat:${esc(b)}">${esc(b)}</option>`).join('') + '</optgroup>');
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
      ? `<div class="azu-zone is-ok"><div class="azu-zone-body"><span class="azu-pill ok">${azuT('launch.azu_registered', '已註冊 azu://')}</span> <code style="margin-left:6px;">${esc(pr.command || '')}</code></div></div>`
      : `<div class="azu-zone is-warn"><div class="azu-zone-body"><span class="azu-pill warn">${azuT('launch.azu_not_registered', '尚未註冊 azu://')}</span> ${env.is_windows ? azuT('launch.hkcu_no_admin_hint', '點擊下方按鈕即可免管理員權限寫入 HKCU。') : azuT('launch.non_windows_os_detected_download_the', '目前非 Windows 環境，可先下載 .reg 檔到 Windows 匯入。')}</div></div>`;

    $('presetLinks').innerHTML = (env.presets || []).map(p => `
      <div class="lb-preset-row">
        <div>
          <div style="font-weight:700;font-size:12.5px;">${esc(p.title)}</div>
          <div class="mono" style="font-size:11.5px;color:var(--muted);">${esc(p.protocol_url)}</div>
        </div>
        <button type="button" class="azu-btn small" data-copy-url="${esc(p.protocol_url)}"><span data-svg="copy"></span><span>${azuT('common.action.copy', '複製')}</span></button>
      </div>
    `).join('');
    $('presetLinks').querySelectorAll('[data-copy-url]').forEach(btn => {
      btn.onclick = async () => {
        const ok = await window.azuCopyText(btn.dataset.copyUrl);
        toast(ok ? (azuT('launch.copied', '已複製') + ' ' + btn.dataset.copyUrl) : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
      };
    });
    $('pwaSnippet').textContent = pr.pwa_snippet || '';

    const blocked = env.blocked_files || [];
    $('blockedList').innerHTML = blocked.length
      ? `<div class="azu-zone is-warn"><div class="azu-zone-body"><div style="font-weight:600;margin-bottom:4px;">${esc(azuT('launch.motw_detected_hdr', { p1: blocked.length }, '偵測到 {p1} 個檔案帶有下載驗證標記：'))}</div><ul style="margin:0;padding-left:18px;">${blocked.map(f => `<li class="mono">${esc(f)}</li>`).join('')}</ul></div></div>`
      : `<div class="azu-zone is-ok"><div class="azu-zone-body">${azuT('launch.no_scripts_with_zone_identifier_secu', '目前未偵測到帶有 Zone.Identifier 下載驗證標記的腳本檔。')}</div></div>`;
  }

  async function inspectEnv() {
    try {
      const res = await api('/api/launcher/inspect', { target_dir: ($('targetDir').value || '').trim() });
      renderEnv(res);
    } catch (err) { toast(err.message || azuT('launch.detection_failed', '偵測失敗'), true); }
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
      toast(azuT('launch.generated_c_source_preview', '已產生 C# 原始碼預覽'));
    } catch (err) { toast(err.message || azuT('launch.preview_failed', '預覽失敗'), true); }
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
        $('buildResult').innerHTML = `<div class="azu-zone is-ok"><div class="azu-zone-body"><span class="azu-pill ok">${azuT('launch.compiled', '編譯成功')}</span> <code class="mono">${esc(res.exe_path)}</code>（${res.size_bytes} bytes）</div></div>`;
        toast(azuT('launch.compiled_native_exe_launcher', '已編譯原生 .exe 啟動器'));
        openLauncherHandoff(res.exe_path || $('outputDir').value.trim());
      } else {
        $('buildResult').innerHTML = `<div class="azu-zone is-warn"><div class="azu-zone-body"><span class="azu-pill warn">${azuT('launch.build_kit_exported', '已匯出建置套件')}</span> <code>${esc(res.cs_path)}</code><div style="margin-top:4px;color:var(--muted);">${esc(res.note || '')}</div></div></div>`;
        toast(azuT('launch.exported_cs_source_and_compile_scrip', '已匯出 .cs 與編譯腳本'));
      }
      await previewCs();
    } catch (err) { toast(err.message || azuT('launch.compilation_failed', '編譯失敗'), true); }
  }

  document.querySelectorAll('[data-tab]').forEach(btn => { btn.onclick = () => switchTab(btn.dataset.tab); });
  $('refreshBtn').onclick = inspectEnv;
  $('previewCsBtn').onclick = previewCs;
  $('buildExeBtn').onclick = buildExe;
  $('copyCsBtn').onclick = async () => {
    if (!state.lastCs) { toast(azuT('launch.no_source_generated_yet', '尚未產生原始碼'), true); return; }
    const ok = await window.azuCopyText(state.lastCs);
    toast(ok ? azuT('launch.copied_cs', '已複製 C# 原始碼') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
  };
  $('copyPwaBtn').onclick = async () => {
    const txt = $('pwaSnippet').textContent || '';
    if (!txt) return;
    const ok = await window.azuCopyText(txt);
    toast(ok ? azuT('launch.copied_pwa_bridge', '已複製 PWA 橋接程式碼') : azuT('common.shared.unable_to_access_clipboard', '無法存取剪貼簿'), !ok);
  };
  $('regProtoBtn').onclick = async () => {
    try { await api('/api/launcher/register-protocol', { scheme: 'azu' }); toast(azuT('launch.registered_azu_protocol', '已註冊 azu:// 協定')); await inspectEnv(); }
    catch (err) { toast(err.message || azuT('launch.registration_failed', '註冊失敗'), true); }
  };
  $('unregProtoBtn').onclick = async () => {
    if (window.azuConfirm && !(await window.azuConfirm(azuT('launch.unregister_the_azu_custom_protocol_f', '確定要從本機登錄檔解除 azu:// 自訂協定嗎？解除後網頁將無法直接喚起本機工具。')))) return;
    try { await api('/api/launcher/unregister-protocol', { scheme: 'azu' }); toast(azuT('launch.unregistered_azu_protocol', '已解除 azu:// 協定')); await inspectEnv(); }
    catch (err) { toast(err.message || azuT('launch.unregister_failed', '解除失敗'), true); }
  };
  $('dlRegBtn').onclick = async () => {
    try {
      const r = await api('/api/launcher/export-reg', { scheme: 'azu' });
      window.azuDownloadFile('register_azu_protocol.reg', r.reg_content, 'text/plain;charset=utf-8');
      toast(azuT('launch.downloaded_register_azu_protocol_reg', '已下載 register_azu_protocol.reg'));
    } catch (err) { toast(err.message || azuT('launch.export_failed', '匯出失敗'), true); }
  };
  $('unblockBtn').onclick = async () => {
    const dir = $('targetDir').value.trim();
    if (window.azuConfirm && !(await window.azuConfirm(azuT('launch.batch_remove_zone_identifier_from_al', { p1: dir || azuT('launch.current_folder', '目前目錄') }, '確定要批次解除「{p1}」下所有檔案的下載驗證標記 (Zone.Identifier) 嗎？')))) return;
    try {
      const r = await api('/api/launcher/unblock', { target_dir: dir });
      toast(r.note || azuT('launch.unblocked_zone_identifier_on_file_s', { p1: r.unblocked_count || 0 }, '已解除 {p1} 個檔案的下載驗證標記'));
      await inspectEnv();
    } catch (err) { toast(err.message || azuT('launch.unregister_failed', '解除失敗'), true); }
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
      $('scResult').innerHTML = `<span class="azu-pill ok">${azuT('launch.created', '已建立')}</span> <code>${esc(r.shortcut_path)}</code>`;
      toast(azuT('launch.shortcut_created', '已建立桌面捷徑'));
    } catch (err) { toast(err.message || azuT('launch.failed_to_create_shortcut', '建立捷徑失敗'), true); }
  };


  $('targetPath').addEventListener('input', () => {
    $('presetSel').value = '';
    state.selectedPresetVal = '';
  });

  function openLauncherHandoff(builtPath) {
    if (!state.handoffDock) return;
    const root = ($('targetDir').value || '').trim();
    state.handoffDock.setContext({
      title: azuT('launch.launcher_build_cross_tool_handoff', '啟動器建置跨工具接續'),
      summary: azuT('launch.launcher_generated_hand_off_directly', '已產生啟動器檔案，可直接交接至發版壓縮包或文件工作室：'),
      items: [builtPath || ($('outputDir').value || '').trim() || root].filter(Boolean),
      actions: [
        {
          label: azuT('launch.send_to_release_bundle', '送往發版壓縮包'),
          target: 'azu_release_bundle',
          variant: 'primary',
          payload: { target_dir: root },
          onClick: () => toast(azuT('launch.project_handed_off_to_release_bundle', '已交接專案至發版壓縮包工作室')),
        },
        {
          label: azuT('common.shared.send_to_repo_docs_studio', '送往文件工作室'),
          target: 'azu_repo_docs',
          payload: { target_dir: root },
          onClick: () => toast(azuT('launch.project_handed_off_to_repo_docs_stud', '已交接專案至文件工作室')),
        },
      ],
    });
  }

  function openLauncherWizard() {
    if (typeof window.azuOpenStepperModal !== 'function') {
      inspectEnv();
      return;
    }
    const env = state.env || {};
    const s = env.summary || {};
    const root = ($('targetDir').value || '').trim() || azuT('launch.no_project_selected', '（尚未指定專案）');
    const appName = ($('appName').value || 'AzuHub').trim();
    const targetPath = ($('targetPath').value || '').trim() || azuT('launch.no_target_script_selected', '（尚未指定目標腳本）');
    window.azuOpenStepperModal({
      id: 'lbWizardBackdrop',
      title: azuT('launch.launcher_build_deploy_wizard', '啟動器建置與部署流程精靈'),
      icon: 'sparkle',
      doneText: azuT('common.action.close', '關閉'),
      initialLog: `[Launcher Builder] Root: ${root}\nApp: ${appName} | csc=${Boolean(s.csc_available)} | azu://=${Boolean(s.protocol_registered)}\n`,
      steps: [
        {
          id: 'env',
          label: azuT('launch.environment_check', '環境檢核'),
          title: azuT('launch.platform_environment_zone_identifier', '平台環境與驗證標記檢核'),
          badge: s.csc_available ? azuT('launch.csc_available_badge', 'csc 可用') : azuT('launch.export_mode', '匯出模式'),
          state: state.env ? 'ok' : '',
          bodyHtml: `<div class="azu-zone ${s.blocked_count > 0 ? 'is-warn' : 'is-info'}"><div class="azu-zone-body">`
            + `<div>${azuT('launch.project_root', '專案根目錄：')}<code>${esc(root)}</code>${esc(azuT('launch.platform_paren', { p1: env.platform || '-' }, '（平台：{p1}）'))}</div>`
            + `<div>${azuT('launch.build_environment', '編譯環境：')}<strong>${s.csc_available ? azuT('launch.csc_direct_compile', '內建 csc.exe 可直接編譯') : azuT('launch.export_cross_platform_cs_bundle', '跨平台匯出 .cs 套件')}</strong> · <code>azu://</code>: ${s.protocol_registered ? azuT('launch.registered', '已註冊') : azuT('launch.not_registered', '未註冊')}</div>`
            + `<div>${azuT('launch.files_with_zone_identifier', '帶下載驗證標記檔案：')}<strong>${s.blocked_count || 0}</strong> ${azuT('launch.item_s', '個')}</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="lbWizInspectBtn" class="azu-btn small">${azuT('launch.re_detect_environment', '重新偵測環境')}</button>`
            + (s.blocked_count > 0 ? `<button type="button" id="lbWizUnblockBtn" class="azu-btn small">${azuT('launch.unblock_zone_identifier', '解除驗證標記')}</button>` : '')
            + `</div></div></div>`,
        },
        {
          id: 'build',
          label: azuT('launch.build_launcher', '編譯啟動器'),
          title: azuT('launch.compile_native_exe_launcher', '編譯原生 .exe 啟動器'),
          badge: esc(appName),
          bodyHtml: `<div class="azu-zone is-accent"><div class="azu-zone-body">`
            + `<div>${azuT('launch.target_script', '目標腳本：')}<code>${esc(targetPath)}</code></div>`
            + `<div>${azuT('launch.output_name', '輸出名稱：')}<strong>${esc(appName)}.exe</strong> · ${esc(azuT('launch.silent_window_lbl', '靜默視窗：'))}${$('hideConsoleChk').checked ? azuT('common.status.yes', '是') : azuT('common.status.no', '否')}</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="lbWizPreviewBtn" class="azu-btn small">${azuT('launch.preview_c_source', '預覽 C# 原始碼')}</button>`
            + `<button type="button" id="lbWizBuildBtn" class="azu-btn small primary">${azuT('launch.compile_exe_now', '立即編譯 .exe')}</button>`
            + `</div></div></div>`,
        },
        {
          id: 'deploy',
          label: azuT('launch.protocol_release', '協定與發版'),
          title: azuT('launch.protocol_bridge_shortcuts_release_ha', '協定橋接、捷徑與發版接續'),
          badge: s.protocol_registered ? azuT('launch.registered', '已註冊') : azuT('launch.optional', '選用'),
          bodyHtml: `<div class="azu-zone is-ok"><div class="azu-zone-body">`
            + `<div>${azuT('launch.optionally_register', '可選擇註冊')} <code>azu://</code> ${azuT('launch.protocol_create_desktop_shortcuts_or', '協定、建立桌面捷徑，或將專案直接交接至發版壓縮包工作室。')}</div>`
            + `<div class="azu-row" style="margin-top:6px;">`
            + `<button type="button" id="lbWizProtoBtn" class="azu-btn small">${azuT('launch.register_azu', '一鍵註冊 azu://')}</button>`
            + `<button type="button" id="lbWizHandoffBtn" class="azu-btn small primary">${azuT('launch.handoff_to_release_bundle', '交接至發版壓縮包')}</button>`
            + `</div></div></div>`,
        },
      ],
      onMount: (ctrl) => {
        document.getElementById('lbWizInspectBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Inspect] Refreshing environment...\n');
          await inspectEnv();
          ctrl.setStepState('env', 'ok', azuT('launch.updated', '已更新'));
          ctrl.appendLog('[Inspect] Done.\n');
        });
        document.getElementById('lbWizUnblockBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Unblock] Removing Zone.Identifier...\n');
          $('unblockBtn')?.click();
          ctrl.setStepState('env', 'ok', azuT('launch.unblocked', '已解除'));
        });
        document.getElementById('lbWizPreviewBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Preview] Generating C# source...\n');
          await previewCs();
          ctrl.appendLog('[Preview] C# source updated.\n');
        });
        document.getElementById('lbWizBuildBtn')?.addEventListener('click', async () => {
          ctrl.appendLog('[Build] Compiling native launcher...\n');
          await buildExe();
          ctrl.setStepState('build', 'ok', azuT('common.shared.completed', '已完成'));
          ctrl.appendLog('[Build] Finished.\n');
        });
        document.getElementById('lbWizProtoBtn')?.addEventListener('click', () => {
          ctrl.appendLog('[Protocol] Registering azu://...\n');
          $('regProtoBtn')?.click();
        });
        document.getElementById('lbWizHandoffBtn')?.addEventListener('click', () => {
          ctrl.close();
          openLauncherHandoff($('outputDir').value.trim());
        });
      },
    });
  }

  $('btnLauncherWizard')?.addEventListener('click', openLauncherWizard);
  if (typeof window.azuCreateHandoffDock === 'function') {
    state.handoffDock = window.azuCreateHandoffDock({ get title() { return azuT('launch.launcher_cross_tool_handoff', '啟動器跨工具傳遞'); } });
  }
  window.azuInitRepoTool({
    defaultRootUrl: '/api/launcher/default-root',
    repoSel: 'repoSel',
    targetInput: 'targetDir',
    handoffTool: 'azu_launcher_builder',
    onHandoff: () => toast(azuT('launch.received_project_handoff_from_anothe', '已接收來自其他工具的專案交接')),
    onScan: inspectEnv,
  });
  if (window.azuAttachFolderBrowse) {
    window.azuAttachFolderBrowse('outputDir', { rootInput: 'targetDir' });
  }

window.addEventListener('azu:langchange', () => { try { if (state && state.env) renderEnv(); } catch (_) {} });
