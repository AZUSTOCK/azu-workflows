/* Hub Workspace Operations: Quick-Open (Explorer/VS Code), Cross-Repo Search, .env Editor & Port Monitor */
(() => {
  function getActiveRepoDir() {
    const sel = document.getElementById('hub-global-repo-sel');
    if (sel && sel.value) return sel.value;
    try { return localStorage.getItem('azu_hub_active_repo') || ''; } catch { return ''; }
  }

  function ensureModal(id, title, bodyHtml, width = 'min(860px,95vw)') {
    let bd = document.getElementById(id);
    if (!bd) {
      bd = document.createElement('div');
      bd.id = id;
      bd.className = 'azu-modal-backdrop';
      bd.setAttribute('role', 'dialog');
      bd.setAttribute('aria-modal', 'true');
      bd.setAttribute('aria-labelledby', `${id}-title`);
      bd.innerHTML = `<div class="azu-modal" style="width:${width};min-width:min(480px,94vw);min-height:320px;max-width:96vw;max-height:90vh;resize:both;display:flex;flex-direction:column;overflow:hidden;">
        <div class="azu-modal-head">
          <h3 id="${id}-title" class="hub-ops-title" style="margin:0;"></h3>
          <button type="button" class="azu-btn small hub-ops-close"></button>
        </div>
        <div class="azu-modal-body hub-ops-body" style="overflow:auto;flex:1 1 auto;padding:14px 20px 18px;"></div>
      </div>`;
      bd.addEventListener('click', (e) => { if (e.target === bd) bd.classList.remove('open'); });
      bd.querySelector('.hub-ops-close').addEventListener('click', () => bd.classList.remove('open'));
      document.body.appendChild(bd);
    }
    bd.querySelector('.hub-ops-title').textContent = hubTr(title);
    bd.querySelector('.hub-ops-close').textContent = hubTr('關閉');
    if (bodyHtml !== null) bd.querySelector('.hub-ops-body').innerHTML = bodyHtml;
    bd.classList.add('open');
    return bd;
  }

  async function quickOpen(action) {
    if (typeof closeNavMenu === 'function') closeNavMenu();
    const res = await api('/api/hub/quick-open', 'POST', { target_dir: getActiveRepoDir(), action });
    if (!res || !res.ok) {
      hubToast((res && res.error) || hubTr('無法執行專案快捷開啟'), true);
      return res;
    }
    if (action === 'explorer') hubToast(hubTr('已在檔案總管開啟專案資料夾'));
    else if (action === 'vscode') hubToast(hubTr('已啟動 VS Code 開啟專案'));
    return res;
  }

  function openCrossSearchModal() {
    if (typeof closeNavMenu === 'function') closeNavMenu();
    const bd = ensureModal('hub-ops-search-bd', '跨專案關鍵字／TODO 搜尋', `
      <div class="azu-row" style="gap:8px;flex-wrap:wrap;margin-bottom:10px;">
        <input type="text" id="hub-cs-q" class="azu-input" style="flex:1 1 240px;" placeholder="${esc(hubTr('輸入關鍵字或正規表達式…'))}" />
        <label class="azu-chk-row"><input type="checkbox" id="hub-cs-regex" /><span>Regex</span></label>
        <label class="azu-chk-row"><input type="checkbox" id="hub-cs-case" /><span>${esc(hubTr('區分大小寫'))}</span></label>
        <button type="button" class="azu-btn small" id="hub-cs-todo-btn">${esc(hubTr('掃描 TODO / FIXME'))}</button>
        <button type="button" class="azu-btn primary" id="hub-cs-run-btn">${esc(hubTr('開始搜尋'))}</button>
      </div>
      <div id="hub-cs-meta" style="font-size:12px;color:var(--muted);margin-bottom:8px;">${esc(hubTr('搜尋範圍涵蓋所有已追蹤專案的文字原始碼檔案。'))}</div>
      <div id="hub-cs-results" style="display:flex;flex-direction:column;gap:6px;"></div>
    `, 'min(920px,95vw)');
    const qEl = bd.querySelector('#hub-cs-q');
    const rxEl = bd.querySelector('#hub-cs-regex');
    const csEl = bd.querySelector('#hub-cs-case');
    const metaEl = bd.querySelector('#hub-cs-meta');
    const resEl = bd.querySelector('#hub-cs-results');

    const runSearch = async () => {
      const q = (qEl.value || '').trim();
      if (!q) { hubToast(hubTr('請先輸入搜尋關鍵字'), true); return; }
      metaEl.textContent = hubTr('正在跨專案搜尋中…');
      resEl.innerHTML = '';
      const r = await api('/api/hub/cross-search', 'POST', {
        query: q,
        is_regex: rxEl.checked,
        case_sensitive: csEl.checked,
        max_matches: 150,
      });
      if (!r || !r.ok) {
        metaEl.textContent = (r && r.error) || hubTr('搜尋失敗');
        return;
      }
      metaEl.textContent = `${hubTr('已掃描專案數')}：${r.scanned_repos} · ${hubTr('命中筆數')}：${r.count}${r.truncated ? ' (' + hubTr('已達顯示上限') + ')' : ''}`;
      if (!r.matches || !r.matches.length) {
        resEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);">${esc(hubTr('找不到符合條件的結果。'))}</div>`;
        return;
      }
      resEl.innerHTML = r.matches.map((m) => `
        <div style="border:1px solid var(--border);border-radius:8px;padding:8px 10px;background:var(--panel-2);">
          <div class="azu-row" style="justify-content:space-between;gap:8px;margin-bottom:4px;font-size:12px;">
            <div><span class="azu-pill" style="margin-right:6px;">${esc(m.repo)}</span><code>${esc(m.rel_path)}:${m.line}</code></div>
            <button type="button" class="azu-btn xs hub-cs-copy" data-path="${esc(m.rel_path + ':' + m.line)}">${esc(hubTr('複製位置'))}</button>
          </div>
          <pre style="margin:0;font-size:11.5px;white-space:pre-wrap;word-break:break-all;color:var(--text);">${esc(m.snippet)}</pre>
        </div>
      `).join('');
      resEl.querySelectorAll('.hub-cs-copy').forEach((btn) => {
        btn.onclick = () => {
          navigator.clipboard?.writeText(btn.getAttribute('data-path') || '');
          hubToast(hubTr('已複製檔案位置'));
        };
      });
    };
    bd.querySelector('#hub-cs-run-btn').onclick = runSearch;
    bd.querySelector('#hub-cs-todo-btn').onclick = () => {
      qEl.value = 'TODO|FIXME|HACK';
      rxEl.checked = true;
      runSearch();
    };
    qEl.onkeydown = (e) => { if (e.key === 'Enter') runSearch(); };
    setTimeout(() => qEl.focus(), 40);
  }

  async function openEnvEditorModal() {
    if (typeof closeNavMenu === 'function') closeNavMenu();
    const bd = ensureModal('hub-ops-env-bd', '.env 環境檔對照編輯器', `
      <div id="hub-env-banner" style="margin-bottom:10px;"></div>
      <div class="azu-row" style="justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
        <div style="font-size:12px;color:var(--muted);">${esc(hubTr('數值預設以密碼遮罩顯示，點擊各列「顯示」可單獨檢視或編輯。'))}</div>
        <div class="azu-row" style="gap:6px;">
          <button type="button" class="azu-btn small" id="hub-env-add-btn">+ ${esc(hubTr('新增變數'))}</button>
          <button type="button" class="azu-btn small" id="hub-env-reload-btn">${esc(hubTr('重新讀取'))}</button>
          <button type="button" class="azu-btn small primary" id="hub-env-save-btn">${esc(hubTr('儲存至 .env'))}</button>
        </div>
      </div>
      <div class="azu-table-wrap">
        <table class="azu-table">
          <thead><tr><th>Key</th><th>${esc(hubTr('狀態'))}</th><th>${esc(hubTr('目前值 (.env)'))}</th><th>${esc(hubTr('範本預設值'))}</th><th style="text-align:right;">${esc(hubTr('操作'))}</th></tr></thead>
          <tbody id="hub-env-tbody"></tbody>
        </table>
      </div>
    `, 'min(940px,95vw)');
    const bannerEl = bd.querySelector('#hub-env-banner');
    const tbody = bd.querySelector('#hub-env-tbody');

    const statusBadge = (st) => {
      if (st === 'missing') return `<span class="azu-pill warn">${esc(hubTr('缺少'))}</span>`;
      if (st === 'extra') return `<span class="azu-pill">${esc(hubTr('僅在 .env'))}</span>`;
      if (st === 'empty') return `<span class="azu-pill warn">${esc(hubTr('空白'))}</span>`;
      return `<span class="azu-pill ok">${esc(hubTr('正常'))}</span>`;
    };

    const appendRow = (item) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><input type="text" class="azu-input hub-env-k" style="width:180px;font-family:monospace;font-size:12px;" value="${esc(item.key || '')}" placeholder="API_KEY" /></td>
        <td>${statusBadge(item.status || 'extra')}</td>
        <td><input type="password" class="azu-input hub-env-v" style="width:100%;min-width:180px;font-family:monospace;font-size:12px;" value="${esc(item.value || '')}" autocomplete="off" /></td>
        <td style="font-size:11.5px;color:var(--muted);font-family:monospace;">${esc(item.example || '—')}</td>
        <td style="text-align:right;white-space:nowrap;">
          <button type="button" class="azu-btn xs hub-env-eye">${esc(hubTr('顯示'))}</button>
          <button type="button" class="azu-btn xs danger hub-env-del">${esc(hubTr('刪除'))}</button>
        </td>`;
      const valIn = tr.querySelector('.hub-env-v');
      const eyeBtn = tr.querySelector('.hub-env-eye');
      eyeBtn.onclick = () => {
        const show = valIn.type === 'password';
        valIn.type = show ? 'text' : 'password';
        eyeBtn.textContent = hubTr(show ? '隱藏' : '顯示');
      };
      tr.querySelector('.hub-env-del').onclick = () => tr.remove();
      tbody.appendChild(tr);
    };

    const loadEnv = async () => {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;padding:14px;color:var(--muted);">${esc(hubTr('讀取環境檔中…'))}</td></tr>`;
      const r = await api('/api/hub/env-inspect', 'POST', { target_dir: getActiveRepoDir() });
      if (!r || !r.ok) {
        tbody.innerHTML = `<tr><td colspan="5" style="color:var(--err);padding:12px;">${esc((r && r.error) || hubTr('讀取失敗'))}</td></tr>`;
        return;
      }
      const igCls = r.git_ignored ? 'ok' : 'err';
      const igTxt = r.git_ignored
        ? hubTr('.env 已受 .gitignore 保護（不會被 Git 提交）')
        : hubTr('警告：.env 目前未被 .gitignore 忽略，請小心避免提交機密！');
      bannerEl.innerHTML = `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 12px;border-radius:8px;border:1px solid var(--border);background:var(--panel-2);font-size:12px;">
        <span class="azu-pill ${igCls}">${esc(igTxt)}</span>
        <span style="color:var(--muted);">${esc(hubTr('對照範本'))}：<code>${esc(r.example_name || '.env.example')}</code> (${r.has_example ? hubTr('已偵測') : hubTr('無範本')})</span>
      </div>`;
      tbody.innerHTML = '';
      if (!r.items || !r.items.length) {
        appendRow({ key: '', value: '', example: '', status: 'extra' });
      } else {
        r.items.forEach(appendRow);
      }
    };

    bd.querySelector('#hub-env-add-btn').onclick = () => appendRow({ key: '', value: '', example: '', status: 'extra' });
    bd.querySelector('#hub-env-reload-btn').onclick = loadEnv;
    bd.querySelector('#hub-env-save-btn').onclick = async () => {
      const entries = [];
      tbody.querySelectorAll('tr').forEach((tr) => {
        const k = (tr.querySelector('.hub-env-k')?.value || '').trim();
        const v = tr.querySelector('.hub-env-v')?.value ?? '';
        if (k) entries.push({ key: k, value: v });
      });
      const r = await api('/api/hub/env-save', 'POST', { target_dir: getActiveRepoDir(), entries });
      if (!r || !r.ok) {
        hubToast((r && r.error) || hubTr('儲存 .env 失敗'), true);
        return;
      }
      hubToast(`${hubTr('已儲存 .env')}（${r.saved_count || entries.length} ${hubTr('項')}）`);
      loadEnv();
    };
    loadEnv();
  }

  async function openPortsMonitorModal() {
    if (typeof closeNavMenu === 'function') closeNavMenu();
    const bd = ensureModal('hub-ops-ports-bd', '背景工具與 Port 監控', `
      <div class="azu-row" style="justify-content:space-between;gap:8px;margin-bottom:10px;">
        <div style="font-size:12px;color:var(--muted);">${esc(hubTr('檢視目前由 Hub 啟動的子工具與本機預覽伺服器，並可一鍵釋放 Port。'))}</div>
        <button type="button" class="azu-btn small" id="hub-ports-refresh-btn">${esc(hubTr('重新整理'))}</button>
      </div>
      <div class="azu-table-wrap">
        <table class="azu-table">
          <thead><tr><th>${esc(hubTr('類型'))}</th><th>${esc(hubTr('名稱'))}</th><th>PID</th><th>Port</th><th>URL</th><th style="text-align:right;">${esc(hubTr('操作'))}</th></tr></thead>
          <tbody id="hub-ports-tbody"></tbody>
        </table>
      </div>
    `, 'min(820px,95vw)');
    const tbody = bd.querySelector('#hub-ports-tbody');
    const loadPorts = async () => {
      const r = await api('/api/hub/runtime-ports', 'POST', {});
      const items = (r && r.items) || [];
      if (!items.length) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:16px;color:var(--muted);">${esc(hubTr('目前沒有執行中的背景子工具或預覽伺服器。'))}</td></tr>`;
        return;
      }
      tbody.innerHTML = items.map((it) => `
        <tr>
          <td><span class="azu-pill ${it.alive ? 'ok' : ''}">${esc(it.kind === 'preview' ? hubTr('靜態預覽') : hubTr('Hub 子工具'))}</span></td>
          <td><code>${esc(it.label || it.id)}</code></td>
          <td>${it.pid || '—'}</td>
          <td>${it.port || '—'}</td>
          <td>${it.url ? `<a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.url)}</a>` : '—'}</td>
          <td style="text-align:right;">
            <button type="button" class="azu-btn xs danger hub-port-stop" data-kind="${esc(it.kind)}" data-id="${esc(it.id)}">${esc(hubTr('停止'))}</button>
          </td>
        </tr>`).join('');
      tbody.querySelectorAll('.hub-port-stop').forEach((btn) => {
        btn.onclick = async () => {
          await api('/api/hub/runtime-stop', 'POST', { kind: btn.getAttribute('data-kind'), id: btn.getAttribute('data-id') });
          hubToast(hubTr('已停止背景程序並釋放 Port'));
          loadPorts();
        };
      });
    };
    bd.querySelector('#hub-ports-refresh-btn').onclick = loadPorts;
    loadPorts();
  }

  function bindBtn(id, fn) {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', fn);
  }

  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    const openOps = Array.from(document.querySelectorAll('.azu-modal-backdrop.open')).filter((el) => el.id && el.id.startsWith('hub-ops-'));
    if (openOps.length) {
      openOps[openOps.length - 1].classList.remove('open');
      e.stopPropagation();
    }
  }, true);

  bindBtn('hub-quick-explorer-btn', () => quickOpen('explorer'));
  bindBtn('hub-quick-vscode-btn', () => quickOpen('vscode'));
  bindBtn('hub-cross-search-btn', openCrossSearchModal);
  bindBtn('hub-env-editor-btn', openEnvEditorModal);
  bindBtn('hub-ports-monitor-btn', openPortsMonitorModal);
})();
