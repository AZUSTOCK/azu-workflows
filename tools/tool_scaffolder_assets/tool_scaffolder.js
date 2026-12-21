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
        if (addN) parts.push(`+${addN} 加入`);
        if (delN) parts.push(`-${delN} 取消`);
        txt.textContent = `尚未儲存（${parts.map(window.azuTranslateText).join(' / ')}追蹤，按 Ctrl+S 預覽差異）`;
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
        toast(err.message || '操作失敗', true);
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
        hint.textContent = `工具 ${curId} 已存在（未勾選覆寫時僅同步底座、略過工具檔）`;
      } else if (exists && overwrite) {
        hint.className = 'scaff-port-hint warn';
        hint.textContent = `將覆寫既有工具 ${curId}（寫入前會顯示差異並自動備份）`;
      } else {
        hint.className = 'scaff-port-hint';
        hint.textContent = '小寫英文開頭，例：asset_manager';
      }
    }

    function updatePortHint() {
      const hint = $('portHint');
      const curPort = Number($('toolPort').value || 0);
      const curId = $('toolId').value.trim().toLowerCase();
      const conflict = scannedTools.find(t => Number(t.port) === curPort && t.id !== curId);
      if (conflict) {
        hint.className = 'scaff-port-hint warn';
        hint.textContent = `Port ${curPort} 已被 ${conflict.id} 使用，建議改用 ${suggestedPort}`;
      } else if (usedPorts.length) {
        hint.className = 'scaff-port-hint';
        hint.textContent = `已使用：${usedPorts.join(', ')}｜建議 Port：${suggestedPort}`;
      } else {
        hint.className = 'scaff-port-hint';
        hint.textContent = `建議 Port：${suggestedPort}`;
      }
    }

    async function loadTrackedChoices() {
      try {
        const data = await window.azuFetch('/api/registry', { label: false, silent: true });
        const repos = (data && data.repos) || [];
        $('trackedSelect').innerHTML = '<option value="">從已追蹤專案快速選擇…</option>' + repos.map(r =>
          `<option value="${esc(r.target_dir || '')}">${esc(r.repo_name || r.target_dir || '')}</option>`
        ).join('');
      } catch {}
    }

    function renderBackupControls(backups) {
      const sel = $('backupSelect');
      const btn = $('restoreBackupBtn');
      const list = backups || [];
      sel.style.display = list.length ? 'inline-block' : 'none';
      btn.style.display = list.length ? 'inline-flex' : 'none';
      sel.innerHTML = list.length
        ? `<option value="">還原備份（${list.length} 份）…</option>` + list.map(b =>
            `<option value="${esc(b.id)}">${esc(b.id)} (${b.file_count} 檔)</option>`
          ).join('')
        : '<option value="">選擇備份還原…</option>';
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
        box.innerHTML = '<div class="scaff-empty">此專案 <code>tools/</code> 目錄下尚未偵測到工具子資料夾。</div>';
        return;
      }
      if (!filtered.length) {
        box.innerHTML = '<div class="scaff-empty">沒有符合篩選條件的工具。</div>';
        return;
      }

      box.innerHTML = filtered.map((t) => {
        const origTracked = !!origTrackedMap[t.id];
        const effTracked = !!stagedTrackedMap[t.id];
        const isPendingAdd = !origTracked && effTracked;
        const isPendingDel = origTracked && !effTracked;
        let verPill = '<span class="azu-pill" title="尚未加入版本追蹤">未追蹤</span>';
        if (isPendingAdd) {
          verPill = '<span class="azu-pill ok" title="暫存中：儲存後將加入追蹤"><span data-svg="tag"></span><span>待加入追蹤</span></span>';
        } else if (isPendingDel) {
          verPill = '<span class="azu-pill warn" title="暫存中：儲存後將取消追蹤"><span data-svg="tag"></span><span>待取消追蹤</span></span>';
        } else if (effTracked) {
          verPill = `<span class="azu-pill ${t.version_status === 'dev' ? 'warn' : 'ok'}" title="版本追蹤狀態：${esc(t.version_status)}"><span data-svg="tag"></span><span>${esc(t.version || '已追蹤')}</span></span>`;
        }
        const basePill = t.uses_azu_base ? '<span class="azu-pill ok">共用底座</span>' : '<span class="azu-pill warn">獨立實作</span>';
        const hasBat = t.bat_files && t.bat_files.length > 0;
        const batPill = hasBat ? '<span class="azu-pill">.bat</span>' : '<span class="azu-pill warn">無 .bat</span>';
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
              <span>Port ${t.port ? Number(t.port) : '<span>自動</span>'}</span>
              ${t.in_hub_config ? '<span>已註冊於 hub_config.json</span>' : ''}
            </div>
            <div class="scaff-tool-actions">
              <button type="button" class="azu-btn small" data-load-tool="${esc(t.id)}">帶入表單</button>
              ${hasPy ? `<button type="button" class="azu-btn small" data-launch-tool="${esc(t.id)}"><span data-svg="externalLink"></span><span>試跑</span></button>` : ''}
              <button type="button" class="azu-btn small" data-open-tool="${esc(t.abs_dir)}"><span data-svg="folder"></span><span>開資料夾</span></button>
              <button type="button" class="azu-btn small${effTracked ? ' danger' : ''}" data-toggle-track="${esc(t.id)}"><span data-svg="tag"></span><span>${effTracked ? '取消追蹤' : '加入追蹤'}</span></button>
              ${!hasBat ? `<button type="button" class="azu-btn small" data-create-bat="${esc(t.id)}"><span data-svg="plus"></span><span>補建 .bat</span></button>` : ''}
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
        toast(`已帶入 ${t.id} 設定`);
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
        btn.onclick = () => withLoad(`正在啟動 ${btn.dataset.launchTool}…`, async () => {
          const d = await apiPost('/api/scaffold-tool/launch', {
            target_dir: $('targetDir').value.trim(),
            tool_id: btn.dataset.launchTool,
          });
          toast(`已在背景啟動 ${d.module}（PID ${d.pid}）`);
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
          return withLoad(`正在產生 ${tool_id} 啟動檔預覽…`, async () => {
            const diff = await apiPost('/api/scaffold-bat/preview', { target_dir, tool_id });
            window.AzuDiffUI.openDiffModal({
              title: `補建啟動檔差異預覽：${diff.bat_rel}`,
              subtitle: `新增 ${diff.changed_count} 檔 (+${diff.added_total})`,
              files: diff.files || [],
              confirmLabel: '確認建立 .bat',
              onConfirm: () => withLoad('正在寫入啟動檔…', async () => {
                const d = await apiPost('/api/scaffold-bat/create', { target_dir, tool_id });
                toast(`已建立 ${d.bat_written}`);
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
        pill.className = 'azu-pill'; pill.textContent = '尚未選擇專案';
        banner.classList.remove('show', 'ok');
        renderBackupControls([]); updatePortHint();
        box.innerHTML = '<div class="scaff-empty">請先選擇或輸入目標專案資料夾。</div>';
        return;
      }
      await withLoad('正在掃描目標專案工具與版本…', async () => {
        let data;
        try {
          data = await window.azuFetch('/api/scaffold-tools?target_dir=' + encodeURIComponent(target_dir), { label: false, silent: true });
        } catch (err) {
          scannedTools = []; selectedToolId = ''; usedPorts = [];
          $('toolCountPill').textContent = '0';
          pill.className = 'azu-pill err'; pill.textContent = '讀取失敗';
          banner.classList.remove('show', 'ok');
          renderBackupControls([]);
          box.innerHTML = `<div class="scaff-empty">${esc(err.message || '無法讀取目標目錄')}</div>`;
          return;
        }
        const curVer = data.current_base_version || '未記錄';
        const latVer = data.latest_base_version || '最新';
        $('syncBaseBtn').style.display = '';
        if (data.uses_dynamic_bridge) {
          pill.className = 'azu-pill ok'; pill.textContent = '動態橋接 (../azu-workflows)';
          banner.className = 'scaff-update-banner show ok';
          $('baseBannerText').textContent = `此專案已自動橋接 ../azu-workflows（最新來源版號：${latVer}），免安裝 _azu_base/，更新 AzuWorkflows 即自動生效。`;
          $('syncBaseBtn').style.display = 'none';
        } else if (!data.has_azu_base) {
          pill.className = 'azu-pill warn'; pill.textContent = '尚未導入 _azu_base';
          banner.className = 'scaff-update-banner show';
          $('baseBannerText').textContent = `目標專案尚未導入共用底座 tools/_azu_base/（最新來源版號：${latVer}）。`;
          $('syncBaseBtn').innerHTML = '<span data-svg="doc"></span><span>預覽並導入底座</span>';
        } else if (data.base_outdated) {
          pill.className = 'azu-pill warn'; pill.textContent = `_azu_base 可更新 (${data.base_changed_count || 0} 檔)`;
          banner.className = 'scaff-update-banner show';
          $('baseBannerText').textContent = `共用底座有可用更新：${curVer} -> ${latVer}（共 ${data.base_changed_count || 0} 個檔案有差異）。`;
          $('syncBaseBtn').innerHTML = '<span data-svg="doc"></span><span>預覽差異並更新底座</span>';
        } else {
          pill.className = 'azu-pill ok'; pill.textContent = `_azu_base 已最新 (${curVer})`;
          banner.className = 'scaff-update-banner show ok';
          $('baseBannerText').textContent = `共用底座 tools/_azu_base/ 已為最新版本（${curVer}）。`;
          $('syncBaseBtn').innerHTML = '<span data-svg="check"></span><span>檢視底座狀態</span>';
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
      await withLoad('正在檢查全部已追蹤專案的共用底座…', async () => {
        const data = await apiPost('/api/scaffold-base/check-all');
        const repos = data.repos || [];
        const panel = $('allBasesPanel');
        const body = $('allBasesBody');
        panel.classList.add('show');
        if (!repos.length) {
          body.innerHTML = '<div class="scaff-empty">尚未有任何已追蹤專案。</div>';
          return;
        }
        body.innerHTML = repos.map(r => {
          let badge = '<span class="azu-pill err">路徑不存在</span>';
          let verText = '';
          let actionBtn = `<button type="button" class="azu-btn small" data-relocate-repo="${esc(r.target_dir)}">重新定位資料夾</button>`;
          if (r.exists) {
            if (r.uses_dynamic_bridge) {
              badge = '<span class="azu-pill ok">動態橋接</span>';
              verText = '直連 ../azu-workflows（免導入）';
              actionBtn = '';
            } else if (!r.has_azu_base) {
              badge = '<span class="azu-pill">尚未導入</span>';
              verText = `可導入 ${data.latest_base_version || ''}`;
              actionBtn = `<button type="button" class="azu-btn primary small" data-sync-repo="${esc(r.target_dir)}">預覽並導入</button>`;
            } else if (r.base_outdated) {
              badge = `<span class="azu-pill warn">可更新 (${r.base_changed_count} 檔)</span>`;
              verText = `${r.current_base_version || ''} -> ${data.latest_base_version || ''}`;
              actionBtn = `<button type="button" class="azu-btn primary small" data-sync-repo="${esc(r.target_dir)}">預覽並更新</button>`;
            } else {
              badge = '<span class="azu-pill ok">已最新</span>';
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
                <button type="button" class="azu-btn small" data-pick-repo="${esc(r.target_dir)}" ${r.exists ? '' : 'disabled'}>切換檢視</button>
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
              toast(`已重新定位至 ${res.repo_name || new_dir}`);
              await loadTrackedChoices();
              await checkAllTrackedBases();
            } catch (err) {
              toast(`重新定位失敗：${err.message}`, true);
            }
          };
        });
        toast(data.outdated_count ? `共 ${data.outdated_count} 個專案的共用底座可更新` : '所有已導入底座的專案均為最新');
      });
    }

    async function previewAndRestoreBackup() {
      const target_dir = $('targetDir').value.trim();
      const backup_id = $('backupSelect').value;
      if (!target_dir || !backup_id) return toast('請先從下拉選單選擇要還原的備份', true);
      await withLoad('正在產生備份還原差異…', async () => {
        const diff = await apiPost('/api/scaffold-backups/preview', { target_dir, backup_id });
        window.AzuDiffUI.openDiffModal({
          title: `還原備份差異預覽：${backup_id}`,
          subtitle: `將異動 ${diff.changed_count} 檔 (+${diff.added_total} / -${diff.removed_total})`,
          files: diff.files || [],
          emptyText: '目前磁碟檔案已與此備份完全一致。',
          confirmLabel: '確認還原此備份',
          onConfirm: () => withLoad('正在還原備份…', async () => {
            const d2 = await apiPost('/api/scaffold-backups/restore', { target_dir, backup_id });
            showResult(`已從 ${backup_id} 還原 ${(d2.restored || []).length} 個檔案`, (d2.restored || []).map(f => `[RESTORED] ${f}`));
            toast(`已還原備份：${backup_id}`);
            await scanProjectTools();
          }),
        });
      });
    }

    async function previewAndSyncAllBases() {
      await withLoad('正在彙整所有專案的底座差異…', async () => {
        const diff = await apiPost('/api/scaffold-base/preview-all');
        if (!diff.has_changes) {
          toast('所有已追蹤專案的共用底座均已是最新版本');
          return;
        }
        const backupNote = diff.will_backup_count ? window.azuTranslateText(`將自動備份 ${diff.will_backup_count} 個既有檔案`) : '';
        window.AzuDiffUI.openDiffModal({
          title: `一鍵導入／更新全部專案共用底座（共 ${diff.target_count} 個專案）`,
          subtitle: [`目標版本：${diff.latest_base_version}`, `異動 ${diff.changed_count} 檔 (+${diff.added_total} / -${diff.removed_total})`, backupNote].filter(Boolean).map(window.azuTranslateText).join(' | '),
          files: diff.files || [],
          confirmLabel: `確認同步全部 ${diff.target_count} 個專案`,
          onConfirm: () => withLoad('正在批次導入／更新共用底座…', async () => {
            const d2 = await apiPost('/api/scaffold-base/sync-all');
            const lines = (d2.results || []).map(r => window.azuTranslateText(`[SYNCED] ${r.repo_name}: ${r.written_count} 檔`) + (r.backup_dir ? window.azuTranslateText(`（備份：${r.backup_dir}）`) : ''));
            showResult(`已批次導入／更新 ${d2.updated_count} 個專案的共用底座至 ${d2.base_version}`, lines);
            toast(`已完成 ${d2.updated_count} 個專案底座同步`);
            await checkAllTrackedBases();
            if ($('targetDir').value.trim()) await scanProjectTools();
          }),
        });
      });
    }

    async function previewAndSyncBase(overrideDir) {
      const target_dir = (typeof overrideDir === 'string' && overrideDir.trim()) ? overrideDir.trim() : $('targetDir').value.trim();
      if (!target_dir) return toast('請先選擇目標專案資料夾', true);
      const packs = typeof getSelectedPacks === 'function' ? getSelectedPacks() : undefined;
      await withLoad('正在比對共用底座差異…', async () => {
        const diff = await apiPost('/api/scaffold-base/preview', { target_dir, packs });
        const changedFiles = (diff.files || []).filter(f => f.status !== 'unchanged');
        if (!changedFiles.length) {
          toast(`共用底座已是最新版本（${diff.latest_base_version}）`);
          return;
        }
        if (window.AzuDiffUI && typeof window.AzuDiffUI.openReviewModal === 'function') {
          const items = window.AzuDiffUI.buildFileReviewItems(changedFiles, { stripPrefix: 'tools/_azu_base/', localModifiedTag: '[本地已修改] ' });
          const review = await window.AzuDiffUI.openReviewModal({
            title: `同步更新共用底座 tools/_azu_base/（${diff.current_base_version} -> ${diff.latest_base_version}）`,
            items,
            confirmText: '確認套用勾選更新（自動備份）',
            cancelText: '取消',
          });
          if (!review || !review.accepted.length) return;
          const selected_files = review.accepted.map(x => x.id);
          await withLoad('正在套用底座更新並建立備份…', async () => {
            const d2 = await apiPost('/api/scaffold-base/sync', { target_dir, packs, selected_files });
            const lines = [...(d2.backup_dir ? [`[BACKUP]  ${d2.backup_dir}`] : []), ...(d2.written || []).map(f => `[WRITTEN] ${f}`)];
            showResult(`已更新共用底座 tools/_azu_base/ 至 ${d2.base_version}（套用 ${selected_files.length} 檔）`, lines);
            toast(`共用底座已更新至 ${d2.base_version}`);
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
        tag: $('toolTag').value.trim() || '工具',
        port: Number($('toolPort').value || suggestedPort),
        desc: $('toolDesc').value.trim(),
        include_bat: $('includeBat').checked,
        overwrite_base: $('overwriteBase').checked,
        overwrite_tool: $('overwriteTool').checked,
      };
      if (!payload.target_dir || !payload.tool_id) return toast('請先填寫目標專案資料夾與工具 ID', true);
      await withLoad('正在產生差異預覽…', async () => {
        const diff = await apiPost('/api/scaffold-tool/preview', payload);
        const skippedCount = (diff.skipped || []).length;
        const backupCount = (diff.will_backup || []).length;
        const parts = [`異動 ${diff.changed_count} 檔 (+${diff.added_total} / -${diff.removed_total})`];
        if (skippedCount) parts.push(`略過既有 ${skippedCount} 檔`);
        if (backupCount) parts.push(`將自動備份 ${backupCount} 檔`);

        window.AzuDiffUI.openDiffModal({
          title: `套用工具模板預覽：tools/${diff.tool_id}/`,
          subtitle: parts.map(window.azuTranslateText).join(' | '),
          files: diff.files || [],
          emptyText: skippedCount
            ? `所有檔案均已存在且未勾選覆寫（略過 ${skippedCount} 檔），無內容變更。`
            : '所有預期檔案與磁碟完全一致，無內容變更。',
          confirmLabel: diff.has_changes ? '確認寫入並註冊追蹤' : '仍註冊版本追蹤',
          onConfirm: () => withLoad('正在寫入工具模板並註冊版本追蹤…', async () => {
            const d2 = await apiPost('/api/scaffold-tool', payload);
            const lines = [
              ...(d2.backup_dir ? [`[BACKUP]  ${d2.backup_dir}`] : []),
              ...(d2.written || []).map(f => `[WRITTEN] ${f}`),
              ...(d2.skipped || []).map(f => `[SKIPPED] ${f}`),
            ];
            showResult(`已於 ${d2.target_dir} 套用 tools/${d2.tool_id}/（底座 ${d2.base_version || ''}，版本追蹤已註冊）`, lines);
            toast(`已套用工具模板：${d2.tool_id}`);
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
    $('trackedSelect').addEventListener('change', () => {
      if ($('trackedSelect').value) { $('targetDir').value = $('trackedSelect').value; scanProjectTools(); }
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
      if (!target_dir || !diffs.length) return toast('目前沒有尚未儲存的追蹤變更');
      await withLoad('正在產生追蹤設定差異預覽…', async () => {
        const diff = await apiPost('/api/scaffold-tracking/preview', { target_dir, changes: diffs });
        if (!diff.has_changes) {
          resetTrackingStage(scannedTools);
          toast('追蹤設定與磁碟完全一致，無須儲存');
          return;
        }
        const addTxt = (diff.added_ids || []).length ? `加入：${diff.added_ids.join(', ')}` : '';
        const delTxt = (diff.removed_ids || []).length ? `取消：${diff.removed_ids.join(', ')}` : '';
        const summaryHtml = [addTxt, delTxt].filter(Boolean).map(window.azuTranslateText).join(' | ');
        window.AzuDiffUI.openDiffModal({
          title: `儲存版本追蹤變更前差異比對（${diff.config_rel}）`,
          subtitle: `異動 ${diff.changed_count} 檔 (+${diff.added_total} / -${diff.removed_total})`,
          previewHtml: `<strong>本次變更：</strong>${esc(summaryHtml)}`,
          files: diff.files || [],
          confirmLabel: '確認儲存追蹤設定',
          onConfirm: () => withLoad('正在寫入版本追蹤設定…', async () => {
            const res = await apiPost('/api/scaffold-tracking/apply', { target_dir, changes: diffs });
            showResult(`已更新 ${res.config_rel}`, [
              ...(res.added_ids || []).map(x => `[TRACKED]   ${x}`),
              ...(res.removed_ids || []).map(x => `[UNTRACKED] ${x}`),
            ]);
            toast('已儲存版本追蹤變更');
            await scanProjectTools();
          }),
        });
      });
    }

    $('saveTrackingBtn').onclick = previewAndSaveTrackingChanges;
    $('discardTrackingBtn').onclick = () => {
      resetTrackingStage(scannedTools);
      renderToolList();
      toast('已還原暫存中的追蹤變更');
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
        toast('已清空表單並帶入建議 Port');
      }
    }
    $('resetFormBtn').onclick = () => resetToolForm(false);

    loadTrackedChoices().then(() => {
      try {
        const lastDir = localStorage.getItem('azu_scaffolder_last_dir') || '';
        if (lastDir && !$('targetDir').value.trim()) {
          $('targetDir').value = lastDir;
          if ($('trackedSelect')) $('trackedSelect').value = lastDir;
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
  if (typeof window.azuOnActiveRepo === 'function') {
    window.azuOnActiveRepo((dir) => {
      const inp = document.getElementById('targetDir');
      if (!inp || inp.value.trim() === dir) return;
      inp.value = dir;
      if (typeof scanProjectTools === 'function') scanProjectTools();
    });
  }
