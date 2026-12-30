    const $ = (id) => document.getElementById(id);
    const esc = (s) => window.azuEsc ? window.azuEsc(s) : String(s ?? '');
    const toast = (msg, isErr) => { if (window.azuToast) window.azuToast(msg, !!isErr); };
    const setLoad = (on, label) => { if (window.azuLoading) window.azuLoading(on, label); };

    let scannedTools = [];
    let selectedToolId = '';
    let usedPorts = [];
    let suggestedPort = 8780;
    let trackFilter = 'all';
    let origTrackedMap = {};
    let stagedTrackedMap = {};
    let trackingTracker = null;

    function _serializeTrackedMap(mapObj) {
      const keys = Object.keys(mapObj || {}).sort();
      return JSON.stringify(keys.map(k => [k, !!mapObj[k]]));
    }
    function _stagedDiffList() {
      const diffs = [];
      for (const t of scannedTools) {
        const orig = !!origTrackedMap[t.id];
        const cur = !!stagedTrackedMap[t.id];
        if (orig !== cur) diffs.push({ id: t.id, name: t.name, tracked: cur });
      }
      return diffs;
    }
    function _updateTrackingDirtyUI(isDirty) {
      const bar = $('trackingStagedBar');
      const txt = $('trackingStagedText');
      if (!bar) return;
      const diffs = _stagedDiffList();
      const show = Boolean(isDirty && diffs.length);
      bar.classList.toggle('show', show);
      if (show && txt) {
        const addN = diffs.filter(d => d.tracked).length;
        const delN = diffs.filter(d => !d.tracked).length;
        const parts = [];
        if (addN) parts.push(azuT('scaf.added', { p1: addN }, '+{p1} 加入'));
        if (delN) parts.push(azuT('scaf.removed', { p1: delN }, '-{p1} 取消'));
        txt.textContent = azuT('scaf.unsaved_tracked_press_ctrl_s_for_dif', { p1: parts.map(window.azuTranslateText).join(' / ') }, '尚未儲存（{p1}追蹤，按 Ctrl+S 預覽差異）');
      }
    }
    function resetTrackingStage(tools) {
      origTrackedMap = {};
      stagedTrackedMap = {};
      for (const t of (tools || [])) {
        origTrackedMap[t.id] = !!t.is_tracked;
        stagedTrackedMap[t.id] = !!t.is_tracked;
      }
      if (!trackingTracker && window.AzuSaveGuard) {
        trackingTracker = window.AzuSaveGuard.createTracker({
          getSnapshot: () => _serializeTrackedMap(stagedTrackedMap),
          onDirtyChange: _updateTrackingDirtyUI,
        });
      }
      if (trackingTracker) trackingTracker.markClean(_serializeTrackedMap(origTrackedMap));
      else _updateTrackingDirtyUI(false);
    }
    function toggleToolTrackingStage(toolId) {
      stagedTrackedMap[toolId] = !stagedTrackedMap[toolId];
      if (trackingTracker) trackingTracker.sync();
      else _updateTrackingDirtyUI(_stagedDiffList().length > 0);
      renderToolList();
    }

    async function apiPost(url, body = {}) {
      return window.azuFetch(url, { method: 'POST', body, label: false, silent: true });
    }

    async function withLoad(label, fn) {
      setLoad(true, label);
      try {
        return await fn();
      } catch (err) {
        toast(err.message || azuT('common.shared.action_failed', '操作失敗'), true);
        return null;
      } finally {
        setLoad(false);
      }
    }

    function showResult(summary, lines) {
      $('resultCard').style.display = 'block';
      $('resultSummary').textContent = summary;
      $('resultFiles').textContent = (lines || []).join('\n');
    }

    function updateToolIdHint() {
      const hint = $('toolIdHint');
      if (!hint) return;
      const curId = $('toolId').value.trim().toLowerCase();
      const exists = curId && scannedTools.some(t => t.id === curId);
      const overwrite = $('overwriteTool') && $('overwriteTool').checked;
      if (exists && !overwrite) {
        hint.className = 'scaff-port-hint warn';
        hint.textContent = azuT('scaf.tool_already_exists_syncs_base_only', { p1: curId }, '工具 {p1} 已存在（未勾選覆寫時僅同步底座、略過工具檔）');
      } else if (exists && overwrite) {
        hint.className = 'scaff-port-hint warn';
        hint.textContent = azuT('scaf.will_overwrite_existing_tool_diff_pr', { p1: curId }, '將覆寫既有工具 {p1}（寫入前會顯示差異並自動備份）');
      } else {
        hint.className = 'scaff-port-hint';
        hint.textContent = azuT('scaf.starts_with_lowercase_letter_e_g_ass', '小寫英文開頭，例：asset_manager');
      }
    }

    function updatePortHint() {
      const hint = $('portHint');
      const curPort = Number($('toolPort').value || 0);
      const curId = $('toolId').value.trim().toLowerCase();
      const conflict = scannedTools.find(t => Number(t.port) === curPort && t.id !== curId);
      if (conflict) {
        hint.className = 'scaff-port-hint warn';
        hint.textContent = azuT('scaf.port_is_in_use_by_suggested', { p1: curPort, p2: conflict.id, p3: suggestedPort }, 'Port {p1} 已被 {p2} 使用，建議改用 {p3}');
      } else if (usedPorts.length) {
        hint.className = 'scaff-port-hint';
        hint.textContent = azuT('scaf.in_use_suggested_port', { p1: usedPorts.join(', '), p2: suggestedPort }, '已使用：{p1}｜建議 Port：{p2}');
      } else {
        hint.className = 'scaff-port-hint';
        hint.textContent = azuT('scaf.suggested_port', { p1: suggestedPort }, '建議 Port：{p1}');
      }
    }

    async function loadTrackedChoices() {
      try {
        if (typeof window.azuPopulateRepoSelect === 'function') {
          await window.azuPopulateRepoSelect($('trackedSelect'), $('targetDir'), () => scanProjectTools());
        }
      } catch {}
    }

    function renderBackupControls(backups) {
      const sel = $('backupSelect');
      const btn = $('restoreBackupBtn');
      const list = backups || [];
      sel.style.display = list.length ? 'inline-block' : 'none';
      btn.style.display = list.length ? 'inline-flex' : 'none';
      sel.innerHTML = list.length
        ? `<option value="">${esc(azuT('scaf.restore_backup_opt_hdr', { p1: list.length }, '還原備份（{p1} 份）…'))}</option>` + list.map(b =>
            `<option value="${esc(b.id)}">${esc(azuT('scaf.backup_file_count', { p1: b.id, p2: b.file_count }, '{p1} ({p2} 檔)'))}</option>`
          ).join('')
        : '<option value="">' + azuT('scaf.restore_backup', '選擇備份還原…') + '</option>';
    }

    function renderToolList() {
      const box = $('existingToolsList');
      const kw = ($('filterToolsInput').value || '').trim().toLowerCase();
      const filtered = scannedTools.filter(t => {
        const effTracked = !!stagedTrackedMap[t.id];
        if (trackFilter === 'tracked' && !effTracked) return false;
        if (trackFilter === 'untracked' && effTracked) return false;
        return !kw || [t.id, t.name, t.rel_dir, t.tag, t.version].join(' ').toLowerCase().includes(kw);
      });
      $('toolCountPill').textContent = String(filtered.length);

      if (!scannedTools.length) {
        box.innerHTML = '<div class="scaff-empty">' + azuT('scaf.this_repo', '此專案') + ' <code>tools/</code> ' + azuT('scaf.no_tool_subdirectories_detected_yet', '目錄下尚未偵測到工具子資料夾。') + '</div>';
        return;
      }
      if (!filtered.length) {
        box.innerHTML = '<div class="scaff-empty">' + azuT('scaf.no_tools_match_the_current_filter', '沒有符合篩選條件的工具。') + '</div>';
        return;
      }

      box.innerHTML = filtered.map((t) => {
        const origTracked = !!origTrackedMap[t.id];
        const effTracked = !!stagedTrackedMap[t.id];
        const isPendingAdd = !origTracked && effTracked;
        const isPendingDel = origTracked && !effTracked;
        let verPill = '<span class="azu-pill" title="' + azuT('scaf.not_tracked_yet', '尚未加入版本追蹤') + '">' + azuT('common.status.untracked', '未追蹤') + '</span>';
        if (isPendingAdd) {
          verPill = '<span class="azu-pill ok" title="' + azuT('scaf.staged_will_track_after_saving', '暫存中：儲存後將加入追蹤') + '"><span data-svg="tag"></span><span>' + azuT('scaf.pending_track', '待加入追蹤') + '</span></span>';
        } else if (isPendingDel) {
          verPill = '<span class="azu-pill warn" title="' + azuT('scaf.staged_will_untrack_after_saving', '暫存中：儲存後將取消追蹤') + '"><span data-svg="tag"></span><span>' + azuT('scaf.pending_untrack', '待取消追蹤') + '</span></span>';
        } else if (effTracked) {
          verPill = `<span class="azu-pill ${t.version_status === 'dev' ? 'warn' : 'ok'}" title="${esc(azuT('scaf.ver_track_status_tip', { p1: t.version_status }, '版本追蹤狀態：{p1}'))}"><span data-svg="tag"></span><span>${esc(t.version || azuT('common.shared.tracked', '已追蹤'))}</span></span>`;
        }
        const basePill = t.uses_azu_base ? `<span class="azu-pill ok">${esc(azuT('scaf.shared_base_pill', '共用底座'))}</span>` : '<span class="azu-pill warn">' + azuT('scaf.standalone', '獨立實作') + '</span>';
        const hasBat = t.bat_files && t.bat_files.length > 0;
        const batPill = hasBat ? '<span class="azu-pill">.bat</span>' : '<span class="azu-pill warn">' + azuT('scaf.no_bat', '無 .bat') + '</span>';
        const hasPy = t.py_files && t.py_files.length > 0;
        const itemCls = 'scaff-tool-item' + (selectedToolId === t.id ? ' selected' : '') + (isPendingAdd ? ' staged-add' : (isPendingDel ? ' staged-del' : ''));

        return `
          <div class="${itemCls}" data-tool-card="${esc(t.id)}">
            <div class="scaff-tool-head">
              <div class="azu-row" style="gap:6px;">
                <strong>${esc(t.name)}</strong>
                <span class="azu-pill">${esc(t.id)}</span>
              </div>
              <div class="azu-row" style="gap:5px;">${verPill}${basePill}${batPill}</div>
            </div>
            <div class="scaff-tool-meta">
              <span>${esc(t.rel_dir)}</span>
              <span>Port ${t.port ? Number(t.port) : '<span>' + azuT('scaf.auto', '自動') + '</span>'}</span>
              ${t.in_hub_config ? `<span>${esc(azuT('scaf.registered_in_hub', '已註冊於 hub_config.json'))}</span>` : ''}
            </div>
            <div class="scaff-tool-actions">
              <button type="button" class="azu-btn small" data-load-tool="${esc(t.id)}">${azuT('scaf.fill_form', '帶入表單')}</button>
              ${hasPy ? `<button type="button" class="azu-btn small" data-launch-tool="${esc(t.id)}"><span data-svg="externalLink"></span><span>${azuT('scaf.test_run', '試跑')}</span></button>` : ''}
              <button type="button" class="azu-btn small" data-open-tool="${esc(t.abs_dir)}"><span data-svg="folder"></span><span>${azuT('scaf.folder', '開資料夾')}</span></button>
              <button type="button" class="azu-btn small${effTracked ? ' danger' : ''}" data-toggle-track="${esc(t.id)}"><span data-svg="tag"></span><span>${effTracked ? azuT('common.shared.untrack', '取消追蹤') : azuT('scaf.track', '加入追蹤')}</span></button>
              ${!hasBat ? `<button type="button" class="azu-btn small" data-create-bat="${esc(t.id)}"><span data-svg="plus"></span><span>${azuT('scaf.add_bat', '補建 .bat')}</span></button>` : ''}
            </div>
          </div>
        `;
      }).join('');

      if (window.azuHydrateSvgs) window.azuHydrateSvgs(box);

      const toggleSelectTool = (tid) => {
        if (selectedToolId === tid) {
          selectedToolId = '';
          resetToolForm(true);
          renderToolList();
          return;
        }
        const t = scannedTools.find(x => x.id === tid);
        if (!t) return;
        selectedToolId = t.id;
        $('toolId').value = t.id;
        $('toolName').value = t.name;
        $('toolTag').value = t.tag || 'Tool';
        $('toolPort').value = t.port || suggestedPort;
        $('toolDesc').value = t.desc || '';
        updatePortHint();
        renderToolList();
        toast(azuT('scaf.loaded_settings_for', { p1: t.id }, '已帶入 {p1} 設定'));
      };
      box.querySelectorAll('[data-tool-card]').forEach(card => {
        card.onclick = (e) => {
          if (e.target.closest('button, a, input, select')) return;
          toggleSelectTool(card.dataset.toolCard);
        };
      });
      box.querySelectorAll('[data-load-tool]').forEach(btn => {
        btn.onclick = (e) => {
          e.stopPropagation();
          toggleSelectTool(btn.dataset.loadTool);
        };
      });

      box.querySelectorAll('[data-launch-tool]').forEach(btn => {
        btn.onclick = () => withLoad(azuT('scaf.starting', { p1: btn.dataset.launchTool }, '正在啟動 {p1}…'), async () => {
          const d = await apiPost('/api/scaffold-tool/launch', {
            target_dir: $('targetDir').value.trim(),
            tool_id: btn.dataset.launchTool,
          });
          toast(azuT('scaf.started_in_background_pid', { p1: d.module, p2: d.pid }, '已在背景啟動 {p1}（PID {p2}）'));
        });
      });

      box.querySelectorAll('[data-open-tool]').forEach(btn => {
        btn.onclick = () => apiPost('/api/open-folder', { target_dir: btn.dataset.openTool }).catch(() => {});
      });

      box.querySelectorAll('[data-toggle-track]').forEach(btn => {
        btn.onclick = () => toggleToolTrackingStage(btn.dataset.toggleTrack);
      });

      box.querySelectorAll('[data-create-bat]').forEach(btn => {
        btn.onclick = () => {
          const tool_id = btn.dataset.createBat;
          const target_dir = $('targetDir').value.trim();
          return withLoad(azuT('scaf.generating_launcher_preview_for', { p1: tool_id }, '正在產生 {p1} 啟動檔預覽…'), async () => {
            const diff = await apiPost('/api/scaffold-bat/preview', { target_dir, tool_id });
            window.AzuDiffUI.openDiffModal({
              title: azuT('scaf.launcher_scaffold_diff_preview', { p1: diff.bat_rel }, '補建啟動檔差異預覽：{p1}'),
              subtitle: azuT('scaf.added_file_s', { p1: diff.changed_count, p2: diff.added_total }, '新增 {p1} 檔 (+{p2})'),
              files: diff.files || [],
              confirmLabel: azuT('scaf.confirm_create_bat', '確認建立 .bat'),
              onConfirm: () => withLoad(azuT('scaf.writing_launcher', '正在寫入啟動檔…'), async () => {
                const d = await apiPost('/api/scaffold-bat/create', { target_dir, tool_id });
                toast(azuT('scaf.created', { p1: d.bat_written }, '已建立 {p1}'));
                await scanProjectTools();
              }),
            });
          });
        };
      });
    }

    async function scanProjectTools() {
      const target_dir = $('targetDir').value.trim();
      try { if (target_dir) localStorage.setItem('azu_scaffolder_last_dir', target_dir); } catch {}
      const box = $('existingToolsList');
      const pill = $('baseStatusPill');
      const banner = $('baseUpdateBanner');
      if (!target_dir) {
        scannedTools = []; selectedToolId = ''; usedPorts = []; suggestedPort = 8780; resetTrackingStage([]);
        $('toolCountPill').textContent = '0';
        pill.className = 'azu-pill'; pill.textContent = azuT('scaf.no_repo_selected', '尚未選擇專案');
        banner.classList.remove('show', 'ok');
        renderBackupControls([]); updatePortHint();
        box.innerHTML = '<div class="scaff-empty">' + azuT('scaf.select_or_enter_a_target_repository', '請先選擇或輸入目標專案資料夾。') + '</div>';
        return;
      }
      await withLoad(azuT('scaf.scanning_target_repo_tools_versions', '正在掃描目標專案工具與版本…'), async () => {
        let data;
        try {
          data = await window.azuFetch('/api/scaffold-tools?target_dir=' + encodeURIComponent(target_dir), { label: false, silent: true });
        } catch (err) {
          scannedTools = []; selectedToolId = ''; usedPorts = [];
          $('toolCountPill').textContent = '0';
          pill.className = 'azu-pill err'; pill.textContent = azuT('common.shared.failed_to_load', '讀取失敗');
          banner.classList.remove('show', 'ok');
          renderBackupControls([]);
          box.innerHTML = `<div class="scaff-empty">${esc(err.message || azuT('scaf.unable_to_read_target_directory', '無法讀取目標目錄'))}</div>`;
          return;
        }
        const curVer = data.current_base_version || azuT('scaf.not_recorded', '未記錄');
        const latVer = data.latest_base_version || azuT('common.shared.up_to_date', '最新');
        $('syncBaseBtn').style.display = '';
        if (data.uses_dynamic_bridge) {
          pill.className = 'azu-pill ok'; pill.textContent = azuT('scaf.dynamic_bridge_azu_workflows', '動態橋接 (../azu-workflows)');
          banner.className = 'scaff-update-banner show ok';
          $('baseBannerText').textContent = azuT('scaf.this_project_auto_bridges_azu_workfl', { p1: latVer }, '此專案已自動橋接 ../azu-workflows（最新來源版號：{p1}），免安裝 _azu_base/，更新 AzuWorkflows 即自動生效。');
          $('syncBaseBtn').style.display = 'none';
        } else if (!data.has_azu_base) {
          pill.className = 'azu-pill warn'; pill.textContent = azuT('scaf.no_azu_base', '尚未導入 _azu_base');
          banner.className = 'scaff-update-banner show';
          $('baseBannerText').textContent = azuT('scaf.target_project_has_not_installed_sha', { p1: latVer }, '目標專案尚未導入共用底座 tools/_azu_base/（最新來源版號：{p1}）。');
          $('syncBaseBtn').innerHTML = '<span data-svg="doc"></span><span>' + azuT('scaf.preview_install_base', '預覽並導入底座') + '</span>';
        } else if (data.base_outdated) {
          pill.className = 'azu-pill warn'; pill.textContent = azuT('scaf.azu_base_updatable_file_s', { p1: data.base_changed_count || 0 }, '_azu_base 可更新 ({p1} 檔)');
          banner.className = 'scaff-update-banner show';
          $('baseBannerText').textContent = azuT('scaf.shared_base_update_available_changed', { p1: curVer, p2: latVer, p3: data.base_changed_count || 0 }, '共用底座有可用更新：{p1} -> {p2}（共 {p3} 個檔案有差異）。');
          $('syncBaseBtn').innerHTML = '<span data-svg="doc"></span><span>' + azuT('scaf.preview_diff_sync_base', '預覽差異並更新底座') + '</span>';
        } else {
          pill.className = 'azu-pill ok'; pill.textContent = azuT('scaf.azu_base_up_to_date', { p1: curVer }, '_azu_base 已最新 ({p1})');
          banner.className = 'scaff-update-banner show ok';
          $('baseBannerText').textContent = azuT('scaf.shared_base_tools_azu_base_is_up_to', { p1: curVer }, '共用底座 tools/_azu_base/ 已為最新版本（{p1}）。');
          $('syncBaseBtn').innerHTML = '<span data-svg="check"></span><span>' + azuT('scaf.inspect_base', '檢視底座狀態') + '</span>';
        }
        renderBackupControls(data.backups || []);
        if (window.azuHydrateSvgs) window.azuHydrateSvgs(banner);

        scannedTools = data.tools || [];
        if (selectedToolId && !scannedTools.some(x => x.id === selectedToolId)) selectedToolId = '';
        resetTrackingStage(scannedTools);
        usedPorts = data.used_ports || [];
        suggestedPort = Number(data.next_suggested_port || 8780);
        if (!$('toolId').value.trim()) $('toolPort').value = String(suggestedPort);
        updatePortHint();
        updateToolIdHint();
        renderToolList();
      });
    }

    async function checkAllTrackedBases() {
      await withLoad(azuT('scaf.checking_shared_base_across_all_repo', '正在檢查全部已追蹤專案的共用底座…'), async () => {
        const data = await apiPost('/api/scaffold-base/check-all');
        const repos = data.repos || [];
        const panel = $('allBasesPanel');
        const body = $('allBasesBody');
        panel.classList.add('show');
        if (!repos.length) {
          body.innerHTML = '<div class="scaff-empty">' + azuT('scaf.no_tracked_repositories_yet', '尚未有任何已追蹤專案。') + '</div>';
          return;
        }
        body.innerHTML = repos.map(r => {
          let badge = '<span class="azu-pill err">' + azuT('scaf.path_missing', '路徑不存在') + '</span>';
          let verText = '';
          let actionBtn = `<button type="button" class="azu-btn small" data-relocate-repo="${esc(r.target_dir)}">${azuT('scaf.relocate_folder', '重新定位資料夾')}</button>`;
          if (r.exists) {
            if (r.uses_dynamic_bridge) {
              badge = '<span class="azu-pill ok">' + azuT('scaf.dynamic_bridge', '動態橋接') + '</span>';
              verText = azuT('scaf.direct_bridge_to_azu_workflows_no_im', '直連 ../azu-workflows（免導入）');
              actionBtn = '';
            } else if (!r.has_azu_base) {
              badge = '<span class="azu-pill">' + azuT('scaf.not_installed', '尚未導入') + '</span>';
              verText = azuT('scaf.available', { p1: data.latest_base_version || '' }, '可導入 {p1}');
              actionBtn = `<button type="button" class="azu-btn primary small" data-sync-repo="${esc(r.target_dir)}">${azuT('scaf.preview_install', '預覽並導入')}</button>`;
            } else if (r.base_outdated) {
              badge = `<span class="azu-pill warn">${esc(azuT('scaf.updatable_files_pill', { p1: r.base_changed_count }, '可更新 ({p1} 檔)'))}</span>`;
              verText = `${r.current_base_version || ''} -> ${data.latest_base_version || ''}`;
              actionBtn = `<button type="button" class="azu-btn primary small" data-sync-repo="${esc(r.target_dir)}">${azuT('scaf.preview_update', '預覽並更新')}</button>`;
            } else {
              badge = '<span class="azu-pill ok">' + azuT('scaf.up_to_date_2', '已最新') + '</span>';
              verText = r.current_base_version || '';
            }
          }
          const isCur = $('targetDir').value.trim().toLowerCase() === String(r.target_dir || '').toLowerCase();
          return `
            <div class="scaff-all-row${isCur ? ' active' : ''}">
              <div class="azu-row" style="gap:8px;">
                <strong>${esc(r.repo_name)}</strong>${badge}
                ${verText ? `<span style="color:var(--muted);font-size:11.5px;">${esc(verText)}</span>` : ''}
              </div>
              <div class="azu-row" style="gap:6px;">
                ${actionBtn}
                <button type="button" class="azu-btn small" data-pick-repo="${esc(r.target_dir)}" ${r.exists ? '' : 'disabled'}>${azuT('scaf.switch_view', '切換檢視')}</button>
              </div>
            </div>
          `;
        }).join('');
        body.querySelectorAll('[data-pick-repo]').forEach(btn => {
          btn.onclick = () => {
            $('targetDir').value = btn.dataset.pickRepo;
            $('trackedSelect').value = btn.dataset.pickRepo;
            $('allBasesPanel').classList.remove('show');
            scanProjectTools();
          };
        });
        body.querySelectorAll('[data-sync-repo]').forEach(btn => {
          btn.onclick = () => previewAndSyncBase(btn.dataset.syncRepo);
        });
        body.querySelectorAll('[data-relocate-repo]').forEach(btn => {
          btn.onclick = async () => {
            const old_dir = btn.dataset.relocateRepo;
            try {
              const picked = await apiPost('/api/browse-folder', { initial_dir: old_dir, lang: window.azuGetLang ? window.azuGetLang() : 'zh-TW' });
              const new_dir = (picked && picked.path) ? String(picked.path).trim() : '';
              if (!new_dir) return;
              const res = await apiPost('/api/registry/relocate', { old_dir, new_dir });
              toast(azuT('scaf.relocated_to', { p1: res.repo_name || new_dir }, '已重新定位至 {p1}'));
              await loadTrackedChoices();
              await checkAllTrackedBases();
            } catch (err) {
              toast(azuT('scaf.relocate_failed', { p1: err.message }, '重新定位失敗：{p1}'), true);
            }
          };
        });
        toast(data.outdated_count ? azuT('scaf.shared_base_updatable_in_project_s', { p1: data.outdated_count }, '共 {p1} 個專案的共用底座可更新') : azuT('scaf.all_installed_repos_are_up_to_date', '所有已導入底座的專案均為最新'));
      });
    }

    async function previewAndRestoreBackup() {
      const target_dir = $('targetDir').value.trim();
      const backup_id = $('backupSelect').value;
      if (!target_dir || !backup_id) return toast(azuT('scaf.select_a_backup_from_the_dropdown_fi', '請先從下拉選單選擇要還原的備份'), true);
      await withLoad(azuT('scaf.generating_restore_diff', '正在產生備份還原差異…'), async () => {
        const diff = await apiPost('/api/scaffold-backups/preview', { target_dir, backup_id });
        window.AzuDiffUI.openDiffModal({
          title: azuT('scaf.restore_backup_diff_preview', { p1: backup_id }, '還原備份差異預覽：{p1}'),
          subtitle: azuT('scaf.file_s_changed', { p1: diff.changed_count, p2: diff.added_total, p3: diff.removed_total }, '將異動 {p1} 檔 (+{p2} / -{p3})'),
          files: diff.files || [],
          emptyText: azuT('scaf.disk_files_already_match_this_backup', '目前磁碟檔案已與此備份完全一致。'),
          confirmLabel: azuT('scaf.confirm_restore_backup', '確認還原此備份'),
          onConfirm: () => withLoad(azuT('scaf.restoring_backup', '正在還原備份…'), async () => {
            const d2 = await apiPost('/api/scaffold-backups/restore', { target_dir, backup_id });
            showResult(azuT('scaf.restored_file_s_from', { p1: backup_id, p2: (d2.restored || []).length }, '已從 {p1} 還原 {p2} 個檔案'), (d2.restored || []).map(f => `[RESTORED] ${f}`));
            toast(azuT('scaf.restored_backup', { p1: backup_id }, '已還原備份：{p1}'));
            await scanProjectTools();
          }),
        });
      });
    }

    async function previewAndSyncAllBases() {
      await withLoad(azuT('scaf.collecting_base_diffs_across_repos', '正在彙整所有專案的底座差異…'), async () => {
        const diff = await apiPost('/api/scaffold-base/preview-all');
        if (!diff.has_changes) {
          toast(azuT('scaf.all_tracked_repos_have_the_latest_sh', '所有已追蹤專案的共用底座均已是最新版本'));
          return;
        }
        const backupNote = diff.will_backup_count ? azuT('scaf.will_auto_backup_existing_file_s', { p1: diff.will_backup_count }, '將自動備份 {p1} 個既有檔案') : '';
        window.AzuDiffUI.openDiffModal({
          title: azuT('scaf.install_update_shared_base_across_al', { p1: diff.target_count }, '一鍵導入／更新全部專案共用底座（共 {p1} 個專案）'),
          subtitle: [azuT('scaf.target_version', { p1: diff.latest_base_version }, '目標版本：{p1}'), azuT('scaf.file_s_changed_2', { p1: diff.changed_count, p2: diff.added_total, p3: diff.removed_total }, '異動 {p1} 檔 (+{p2} / -{p3})'), backupNote].filter(Boolean).map(window.azuTranslateText).join(' | '),
          files: diff.files || [],
          confirmLabel: azuT('scaf.confirm_sync_for_all_project_s', { p1: diff.target_count }, '確認同步全部 {p1} 個專案'),
          onConfirm: () => withLoad(azuT('scaf.batch_syncing_shared_base', '正在批次導入／更新共用底座…'), async () => {
            const d2 = await apiPost('/api/scaffold-base/sync-all');
            const lines = (d2.results || []).map(r => azuT('scaf.synced_file_s', { p1: r.repo_name, p2: r.written_count }, '[SYNCED] {p1}: {p2} 檔') + (r.backup_dir ? azuT('scaf.backup', { p1: r.backup_dir }, '（備份：{p1}）') : ''));
            showResult(azuT('scaf.batch_updated_shared_base_in_project', { p1: d2.updated_count, p2: d2.base_version }, '已批次導入／更新 {p1} 個專案的共用底座至 {p2}'), lines);
            toast(azuT('scaf.synced_shared_base_for_project_s', { p1: d2.updated_count }, '已完成 {p1} 個專案底座同步'));
            await checkAllTrackedBases();
            if ($('targetDir').value.trim()) await scanProjectTools();
          }),
        });
      });
    }

    async function previewAndSyncBase(overrideDir) {
      const target_dir = (typeof overrideDir === 'string' && overrideDir.trim()) ? overrideDir.trim() : $('targetDir').value.trim();
      if (!target_dir) return toast(azuT('scaf.please_select_a_target_repository_fo', '請先選擇目標專案資料夾'), true);
      const packs = typeof getSelectedPacks === 'function' ? getSelectedPacks() : undefined;
      await withLoad(azuT('scaf.diffing_shared_base', '正在比對共用底座差異…'), async () => {
        const diff = await apiPost('/api/scaffold-base/preview', { target_dir, packs });
        const changedFiles = (diff.files || []).filter(f => f.status !== 'unchanged');
        if (!changedFiles.length) {
          toast(azuT('scaf.shared_base_is_up_to_date', { p1: diff.latest_base_version }, '共用底座已是最新版本（{p1}）'));
          return;
        }
        if (window.AzuDiffUI && typeof window.AzuDiffUI.openReviewModal === 'function') {
          const items = window.AzuDiffUI.buildFileReviewItems(changedFiles, { stripPrefix: 'tools/_azu_base/', localModifiedTag: azuT('scaf.locally_modified', '[本地已修改]') + ' ' });
          const review = await window.AzuDiffUI.openReviewModal({
            title: azuT('scaf.sync_shared_base_tools_azu_base', { p1: diff.current_base_version, p2: diff.latest_base_version }, '同步更新共用底座 tools/_azu_base/（{p1} -> {p2}）'),
            items,
            confirmText: azuT('common.shared.apply_selected_updates_auto_back', '確認套用勾選更新（自動備份）'),
            cancelText: azuT('common.action.cancel', '取消'),
          });
          if (!review || !review.accepted.length) return;
          const selected_files = review.accepted.map(x => x.id);
          await withLoad(azuT('scaf.applying_base_update_backup', '正在套用底座更新並建立備份…'), async () => {
            const d2 = await apiPost('/api/scaffold-base/sync', { target_dir, packs, selected_files });
            const lines = [...(d2.backup_dir ? [`[BACKUP]  ${d2.backup_dir}`] : []), ...(d2.written || []).map(f => `[WRITTEN] ${f}`)];
            showResult(azuT('scaf.updated_shared_base_tools_azu_base_t', { p1: d2.base_version, p2: selected_files.length }, '已更新共用底座 tools/_azu_base/ 至 {p1}（套用 {p2} 檔）'), lines);
            toast(azuT('scaf.shared_base_updated_to', { p1: d2.base_version }, '共用底座已更新至 {p1}'));
            if ($('targetDir').value.trim() === target_dir) await scanProjectTools();
            if ($('allBasesPanel').classList.contains('show')) await checkAllTrackedBases();
          });
          return;
        }

      });
    }

    async function previewAndCreateTool() {
      const payload = {
        target_dir: $('targetDir').value.trim(),
        tool_id: $('toolId').value.trim(),
        name: $('toolName').value.trim() || $('toolId').value.trim(),
        tag: $('toolTag').value.trim() || azuT('scaf.tool', '工具'),
        port: Number($('toolPort').value || suggestedPort),
        desc: $('toolDesc').value.trim(),
        include_bat: $('includeBat').checked,
        overwrite_base: $('overwriteBase').checked,
        overwrite_tool: $('overwriteTool').checked,
      };
      if (!payload.target_dir || !payload.tool_id) return toast(azuT('scaf.enter_target_repository_folder_and_t', '請先填寫目標專案資料夾與工具 ID'), true);
      await withLoad(azuT('scaf.generating_diff_preview', '正在產生差異預覽…'), async () => {
        const diff = await apiPost('/api/scaffold-tool/preview', payload);
        const skippedCount = (diff.skipped || []).length;
        const backupCount = (diff.will_backup || []).length;
        const parts = [azuT('scaf.file_s_changed_2', { p1: diff.changed_count, p2: diff.added_total, p3: diff.removed_total }, '異動 {p1} 檔 (+{p2} / -{p3})')];
        if (skippedCount) parts.push(azuT('scaf.skipped_existing_file_s', { p1: skippedCount }, '略過既有 {p1} 檔'));
        if (backupCount) parts.push(azuT('scaf.auto_backup_file_s', { p1: backupCount }, '將自動備份 {p1} 檔'));

        window.AzuDiffUI.openDiffModal({
          title: azuT('scaf.tool_template_preview_tools', { p1: diff.tool_id }, '套用工具模板預覽：tools/{p1}/'),
          subtitle: parts.map(window.azuTranslateText).join(' | '),
          files: diff.files || [],
          emptyText: skippedCount
            ? azuT('scaf.all_files_already_exist_and_overwrit', { p1: skippedCount }, '所有檔案均已存在且未勾選覆寫（略過 {p1} 檔），無內容變更。')
            : azuT('scaf.all_expected_files_match_disk_no_cha', '所有預期檔案與磁碟完全一致，無內容變更。'),
          confirmLabel: diff.has_changes ? azuT('scaf.confirm_write_and_track', '確認寫入並註冊追蹤') : azuT('scaf.keep_version_tracking', '仍註冊版本追蹤'),
          onConfirm: () => withLoad(azuT('scaf.writing_tool_template_tracking', '正在寫入工具模板並註冊版本追蹤…'), async () => {
            const d2 = await apiPost('/api/scaffold-tool', payload);
            const lines = [
              ...(d2.backup_dir ? [`[BACKUP]  ${d2.backup_dir}`] : []),
              ...(d2.written || []).map(f => `[WRITTEN] ${f}`),
              ...(d2.skipped || []).map(f => `[SKIPPED] ${f}`),
            ];
            showResult(azuT('scaf.applied_tools_in_base_version_tracki', { p1: d2.target_dir, p2: d2.tool_id, p3: d2.base_version || '' }, '已於 {p1} 套用 tools/{p2}/（底座 {p3}，版本追蹤已註冊）'), lines);
            toast(azuT('scaf.applied_tool_template', { p1: d2.tool_id }, '已套用工具模板：{p1}'));
            await scanProjectTools();
          }),
        });
      });
    }

    $('themeBtn').onclick = () => { if (window.azuToggleTheme) window.azuToggleTheme(); };
    $('browseDirBtn').onclick = () => withLoad('', async () => {
      const data = await apiPost('/api/browse-folder', { initial_dir: $('targetDir').value.trim(), lang: window.azuGetLang() });
      if (data.path) { $('targetDir').value = data.path; await scanProjectTools(); }
    });
    $('targetDir').addEventListener('change', scanProjectTools);
  $('targetDir').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); scanProjectTools(); } });
    $('scanToolsBtn').onclick = scanProjectTools;
    $('filterToolsInput').addEventListener('input', renderToolList);
    $('toolPort').addEventListener('input', updatePortHint);
    $('toolId').addEventListener('input', () => { updatePortHint(); updateToolIdHint(); });
    $('overwriteTool').addEventListener('change', updateToolIdHint);
    $('syncBaseBtn').onclick = () => previewAndSyncBase();
    $('syncAllBasesBtn').onclick = previewAndSyncAllBases;
    $('restoreBackupBtn').onclick = previewAndRestoreBackup;
    $('checkAllBasesBtn').onclick = checkAllTrackedBases;
    $('closeAllBasesBtn').onclick = () => $('allBasesPanel').classList.remove('show');
    $('createToolBtn').onclick = previewAndCreateTool;
    async function previewAndSaveTrackingChanges() {
      const target_dir = $('targetDir').value.trim();
      const diffs = _stagedDiffList();
      if (!target_dir || !diffs.length) return toast(azuT('scaf.no_unsaved_tracking_changes', '目前沒有尚未儲存的追蹤變更'));
      await withLoad(azuT('scaf.generating_tracking_diff_preview', '正在產生追蹤設定差異預覽…'), async () => {
        const diff = await apiPost('/api/scaffold-tracking/preview', { target_dir, changes: diffs });
        if (!diff.has_changes) {
          resetTrackingStage(scannedTools);
          toast(azuT('scaf.tracking_config_matches_disk_nothing', '追蹤設定與磁碟完全一致，無須儲存'));
          return;
        }
        const addTxt = (diff.added_ids || []).length ? azuT('scaf.added_2', { p1: diff.added_ids.join(', ') }, '加入：{p1}') : '';
        const delTxt = (diff.removed_ids || []).length ? azuT('scaf.removed_2', { p1: diff.removed_ids.join(', ') }, '取消：{p1}') : '';
        const summaryHtml = [addTxt, delTxt].filter(Boolean).map(window.azuTranslateText).join(' | ');
        window.AzuDiffUI.openDiffModal({
          title: azuT('scaf.diff_preview_before_saving_version_t', { p1: diff.config_rel }, '儲存版本追蹤變更前差異比對（{p1}）'),
          subtitle: azuT('scaf.file_s_changed_2', { p1: diff.changed_count, p2: diff.added_total, p3: diff.removed_total }, '異動 {p1} 檔 (+{p2} / -{p3})'),
          previewHtml: `<strong>${azuT('scaf.changes', '本次變更：')}</strong>${esc(summaryHtml)}`,
          files: diff.files || [],
          confirmLabel: azuT('scaf.confirm_save_tracking', '確認儲存追蹤設定'),
          onConfirm: () => withLoad(azuT('scaf.saving_version_tracking_config', '正在寫入版本追蹤設定…'), async () => {
            const res = await apiPost('/api/scaffold-tracking/apply', { target_dir, changes: diffs });
            showResult(azuT('scaf.updated', { p1: res.config_rel }, '已更新 {p1}'), [
              ...(res.added_ids || []).map(x => `[TRACKED]   ${x}`),
              ...(res.removed_ids || []).map(x => `[UNTRACKED] ${x}`),
            ]);
            toast(azuT('scaf.saved_version_tracking_changes', '已儲存版本追蹤變更'));
            await scanProjectTools();
          }),
        });
      });
    }

    $('saveTrackingBtn').onclick = previewAndSaveTrackingChanges;
    $('discardTrackingBtn').onclick = () => {
      resetTrackingStage(scannedTools);
      renderToolList();
      toast(azuT('scaf.discarded_staged_tracking_changes', '已還原暫存中的追蹤變更'));
    };
    document.querySelectorAll('#trackingFilterBar [data-track-filter]').forEach(btn => {
      btn.onclick = () => {
        trackFilter = btn.dataset.trackFilter || 'all';
        document.querySelectorAll('#trackingFilterBar [data-track-filter]').forEach(b => b.classList.toggle('active', b === btn));
        renderToolList();
      };
    });
    if (window.AzuSaveGuard) {
      window.AzuSaveGuard.bindCtrlS(() => {
        if (trackingTracker && trackingTracker.isDirty()) previewAndSaveTrackingChanges();
        else previewAndCreateTool();
      });
    }
    if (typeof window.azuBindBeforeUnload === 'function') window.azuBindBeforeUnload(() => Boolean(trackingTracker && trackingTracker.isDirty()));

    function resetToolForm(silent) {
      selectedToolId = '';
      $('toolId').value = '';
      $('toolName').value = '';
      $('toolTag').value = 'Tool';
      $('toolPort').value = String(suggestedPort || 8780);
      $('toolDesc').value = '';
      $('includeBat').checked = true;
      $('overwriteBase').checked = true;
      $('overwriteTool').checked = false;
      updatePortHint();
      if (!silent) {
        renderToolList();
        toast(azuT('scaf.form_reset_with_suggested_port', '已清空表單並帶入建議 Port'));
      }
    }
    $('resetFormBtn').onclick = () => resetToolForm(false);

    loadTrackedChoices().then(() => {
      try {
        if ($('targetDir').value.trim()) {
          scanProjectTools();
          return;
        }
        const lastDir = localStorage.getItem('azu_scaffolder_last_dir') || '';
        if (lastDir) {
          $('targetDir').value = lastDir;
          if (typeof window.azuSyncSelectByPath === 'function') window.azuSyncSelectByPath($('trackedSelect'), lastDir);
          scanProjectTools();
        }
      } catch {}
    });
  
  
  function getSelectedPacks() {
    return Array.from(document.querySelectorAll('.opt-pack-cb:checked')).map((el) => el.value);
  }
  if (window.azuBindExpandToggle) {
    window.azuBindExpandToggle({ btn: 'resultExpandBtn', target: 'resultFiles' });
  }

window.addEventListener('azu:langchange', () => { try { updateToolIdHint(); updatePortHint(); renderBackupControls(); renderToolList(); } catch (_) {} });
