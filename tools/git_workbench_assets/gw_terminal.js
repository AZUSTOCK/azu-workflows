// Git Workbench — multi-session interactive terminal drawer, autocomplete, cheat sheet & detail modals
const termSessions = [{ id: 'term-1', _customName: '', get name() { return this._customName || azuT('gw.terminal.main_session', 'git (主)'); }, set name(v) { this._customName = v; }, entries: [], history: [], histIdx: 0, hasError: false }];
let activeTermSessionId = 'term-1';
let nextTermSessionNum = 2;

function getActiveTermSession() {
  return termSessions.find((s) => s.id === activeTermSessionId) || termSessions[0];
}

function formatTermEntryHtml(e) {
  const srcCls = e.source === 'term' ? 'is-term' : '';
  const srcLbl = e.source === 'term' ? 'CMD' : 'UI';
  const rcTag = e.rc !== 0 ? ` <span style="color:#f87171;">[exit ${esc(e.rc)}]</span>` : '';
  return `<div class="gw-term-entry">
    <div><span class="gw-term-ts">[${esc(e.ts)}]</span><span class="gw-term-src ${srcCls}">${srcLbl}</span><span class="gw-term-cmd">$ ${esc(e.cmd)}</span>${rcTag}</div>
    ${e.stdout ? `<div class="gw-term-stdout">${esc(e.stdout)}</div>` : ''}
    ${e.stderr ? `<div class="gw-term-stderr">${esc(e.stderr)}</div>` : ''}
  </div>`;
}

function renderTermSidebar() {
  const list = $('gwTermSessionList');
  if (!list) return;
  const canClose = termSessions.length > 1;
  list.innerHTML = termSessions.map((s) => `
    <div class="gw-term-sb-item${s.id === activeTermSessionId ? ' active' : ''}" data-term-sid="${esc(s.id)}" title="${esc(azuT('gw.terminal.session_rename_title', { name: s.name }, '{name}（雙擊重新命名）'))}">
      <span style="opacity:.75;">&gt;_</span>
      <span class="gw-term-sb-name">${esc(s.name)}</span>
      ${s.hasError ? `<span class="gw-term-sb-err" title="${esc(azuT('gw.terminal.session_has_error', '此工作階段有未檢視的錯誤'))}"></span>` : ''}
      ${canClose ? `<button type="button" class="gw-term-sb-close" data-term-close="${esc(s.id)}" title="${esc(azuT('gw.terminal.session_close', '關閉此終端機'))}">${azuSvg("x", "12px", "×")}</button>` : ''}
    </div>`).join('');
  list.querySelectorAll('[data-term-sid]').forEach((row) => {
    row.onclick = () => switchTermSession(row.dataset.termSid);
    row.ondblclick = (ev) => {
      ev.stopPropagation();
      renameTermSession(row.dataset.termSid);
    };
  });
  list.querySelectorAll('[data-term-close]').forEach((btn) => {
    btn.onclick = (ev) => {
      ev.stopPropagation();
      closeTermSession(btn.dataset.termClose);
    };
  });
}

function renderActiveTermOut() {
  const out = $('gwTermOut');
  const s = getActiveTermSession();
  if (!out || !s) return;
  if (!s.entries.length) {
    out.innerHTML = `<div style="color:#64748b;">${esc(azuT('gw.terminal.session_ready_hint', { name: s.name }, '終端機「{name}」已就緒。支援 git / gh / cls / clear / help 指令；Tab 補全、↑↓ 瀏覽歷史。'))}</div>`;
  } else {
    out.innerHTML = s.entries.map(formatTermEntryHtml).join('');
    out.scrollTop = out.scrollHeight;
  }
  termState.count = s.entries.length;
  termState.history = s.history;
  termState.histIdx = s.histIdx;
}

function switchTermSession(id) {
  const cur = getActiveTermSession();
  if (cur) cur.histIdx = termState.histIdx;
  const next = termSessions.find((s) => s.id === id);
  if (!next) return;
  activeTermSessionId = next.id;
  next.hasError = false;
  renderActiveTermOut();
  renderTermSidebar();
  try { $('gwTermInput').focus(); } catch (_) {}
}

function createTermSession(customName) {
  const cur = getActiveTermSession();
  if (cur) cur.histIdx = termState.histIdx;
  const id = 'term-' + nextTermSessionNum;
  const name = String(customName || '').trim() || ('git #' + nextTermSessionNum);
  nextTermSessionNum += 1;
  termSessions.push({ id, name, entries: [], history: [], histIdx: 0, hasError: false });
  activeTermSessionId = id;
  openTermDrawer();
  renderActiveTermOut();
  renderTermSidebar();
}

async function renameTermSession(id) {
  const s = termSessions.find((x) => x.id === id);
  if (!s) return;
  const nextName = await promptDialog(azuT('gw.terminal.rename_body'), s.name, { title: azuT('gw.terminal.rename_title') });
  if (nextName && nextName.trim()) {
    s.name = nextName.trim().slice(0, 24);
    renderTermSidebar();
  }
}

function closeTermSession(id) {
  if (termSessions.length <= 1) return;
  const idx = termSessions.findIndex((x) => x.id === id);
  if (idx < 0) return;
  termSessions.splice(idx, 1);
  if (activeTermSessionId === id) {
    const fallback = termSessions[Math.max(0, idx - 1)] || termSessions[0];
    activeTermSessionId = fallback.id;
    fallback.hasError = false;
    renderActiveTermOut();
  }
  renderTermSidebar();
}

function appendTermEntries(entries, opts) {
  if (!entries || !entries.length) return;
  const target = (opts && opts.session) || (entries.every((e) => e.source !== 'term') ? termSessions[0] : getActiveTermSession());
  const isActive = target && target.id === activeTermSessionId;
  const out = $('gwTermOut');
  if (isActive && target.entries.length === 0 && out) out.innerHTML = '';
  for (const e of entries) target.entries.push(e);
  if (target.entries.length > 250) target.entries.splice(0, target.entries.length - 250);
  const hasErr = entries.some((e) => Number(e.rc || 0) !== 0);
  if (isActive && out) {
    out.insertAdjacentHTML('beforeend', entries.map(formatTermEntryHtml).join(''));
    while (out.children.length > 250) out.firstElementChild.remove();
    out.scrollTop = out.scrollHeight;
    termState.count = target.entries.length;
  } else if (hasErr) {
    target.hasError = true;
    renderTermSidebar();
  }
  const _tb = $('termBadge');
  const _drawerOpen = $('gwTermDrawer') && $('gwTermDrawer').classList.contains('open');
  if (_tb && !_drawerOpen && hasErr) {
    _tb.style.display = 'inline-block';
  }
}

async function syncTermLog() {
  if (termState.syncing) return;
  termState.syncing = true;
  try {
    const r = await window.azuApiJson('/api/git-wb/term-log', { since_seq: termState.lastSeq });
    if (r && Array.isArray(r.entries) && r.entries.length) {
      appendTermEntries(r.entries);
    }
    if (r && typeof r.last_seq === 'number') termState.lastSeq = r.last_seq;
  } catch (_) {
  } finally {
    termState.syncing = false;
  }
}

function openTermDrawer() {
  $('gwTermDrawer').classList.add('open');
  $('toggleTermBtn').classList.add('primary');
  if ($('termBadge')) $('termBadge').style.display = 'none';
  syncTermLog();
  setTimeout(() => { try { $('gwTermInput').focus(); } catch (_) {} }, 20);
}

const TERM_CMD_CATALOG = [
  // 基礎與暫存
  { cmd: 'git status', args: '', get desc() { return azuT('gw.terminal.cmd_git_status', '檢視目前工作區與暫存狀態'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  { cmd: 'git status -s', args: '', get desc() { return azuT('gw.terminal.cmd_git_status_s', '簡短格式檢視檔案變更'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  { cmd: 'git add -A', args: '', get desc() { return azuT('gw.terminal.cmd_git_add_all', '將所有變更加入暫存區'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  { cmd: 'git add ', args: '{file-path}', get desc() { return azuT('gw.terminal.cmd_git_add_file', '加入指定檔案至暫存區'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  { cmd: 'git add -p', args: '', get desc() { return azuT('gw.terminal.cmd_git_add_p', '互動式逐區塊（Hunk）加入暫存區'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  { cmd: 'git commit -m ""', args: '{commit-message}', get desc() { return azuT('gw.terminal.cmd_git_commit_m', '提交暫存區變更並填寫訊息'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  { cmd: 'git commit --amend --no-edit', args: '', get desc() { return azuT('gw.terminal.cmd_git_commit_amend_no_edit', '將暫存變更併入上一筆 Commit'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  { cmd: 'git commit --amend -m ""', args: '{new-commit-message}', get desc() { return azuT('gw.terminal.cmd_git_commit_amend_m', '修改上一筆 Commit 訊息'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_basic', '基礎與暫存'); }},
  // 分支與合併
  { cmd: 'git branch -vv', args: '', get desc() { return azuT('gw.terminal.cmd_git_branch_vv', '列出所有本地分支與遠端追蹤'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git branch -a', args: '', get desc() { return azuT('gw.terminal.cmd_git_branch_a', '列出所有本地與遠端分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git branch -m ', args: '{new-branch-name}', get desc() { return azuT('gw.terminal.cmd_git_branch_m', '重新命名目前所在分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git branch -d ', args: '{branch-name}', get desc() { return azuT('gw.terminal.cmd_git_branch_d', '安全刪除已合併的本地分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git branch -D ', args: '{branch-name}', get desc() { return azuT('gw.terminal.cmd_git_branch_D', '強制刪除本地分支（含未合併）'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git checkout ', args: '{branch-or-tag}', get desc() { return azuT('gw.terminal.cmd_git_checkout', '切換至指定分支或標籤'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git checkout -b ', args: '{new-branch-name}', get desc() { return azuT('gw.terminal.cmd_git_checkout_b', '建立並切換至新分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git switch ', args: '{branch-name}', get desc() { return azuT('gw.terminal.cmd_git_switch', '切換至指定本地分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git switch -c ', args: '{new-branch-name}', get desc() { return azuT('gw.terminal.cmd_git_switch_c', '建立並切換至新分支（新版語法）'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git merge ', args: '{branch-name}', get desc() { return azuT('gw.terminal.cmd_git_merge', '合併指定分支至目前分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git merge --abort', args: '', get desc() { return azuT('gw.terminal.cmd_git_merge_abort', '中止發生衝突中的合併'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git rebase ', args: '{base-branch}', get desc() { return azuT('gw.terminal.cmd_git_rebase', '將目前分支變基至目標分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git rebase --abort', args: '', get desc() { return azuT('gw.terminal.cmd_git_rebase_abort', '中止進行中的 Rebase'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  { cmd: 'git cherry-pick ', args: '{commit-sha}', get desc() { return azuT('gw.terminal.cmd_git_cherry_pick', '擷取指定單筆 Commit 套用到目前分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_branch', '分支與合併'); }},
  // 遠端與同步
  { cmd: 'git remote -v', args: '', get desc() { return azuT('gw.terminal.cmd_git_remote_v', '列出所有遠端伺服器名稱與網址'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  { cmd: 'git fetch --prune', args: '', get desc() { return azuT('gw.terminal.cmd_git_fetch_prune', '同步遠端並清除過期追蹤分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  { cmd: 'git pull', args: '', get desc() { return azuT('gw.terminal.cmd_git_pull', '拉取遠端最新提交並合併'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  { cmd: 'git pull --rebase', args: '', get desc() { return azuT('gw.terminal.cmd_git_pull_rebase', '以 Rebase 方式拉取遠端更新'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  { cmd: 'git push', args: '', get desc() { return azuT('gw.terminal.cmd_git_push', '推送目前分支至遠端'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  { cmd: 'git push -u origin ', args: '{branch-name}', get desc() { return azuT('gw.terminal.cmd_git_push_u', '推送新分支並綁定遠端追蹤'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  { cmd: 'git push --tags', args: '', get desc() { return azuT('gw.terminal.cmd_git_push_tags', '推送所有本地標籤至遠端'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  { cmd: 'git push origin --delete ', args: '{remote-branch}', get desc() { return azuT('gw.terminal.cmd_git_push_delete', '刪除遠端分支'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_remote', '遠端與同步'); }},
  // 檢視與還原
  { cmd: 'git log --oneline -10', args: '', get desc() { return azuT('gw.terminal.cmd_git_log_10', '檢視最近 10 筆簡短紀錄'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git log --oneline --graph -20', args: '', get desc() { return azuT('gw.terminal.cmd_git_log_graph', '文字圖形檢視分支紀錄'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git log --stat -5', args: '', get desc() { return azuT('gw.terminal.cmd_git_log_stat', '檢視最近 5 筆提交的檔案增減統計'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git show ', args: '{commit-sha}', get desc() { return azuT('gw.terminal.cmd_git_show', '檢視指定 Commit 的詳細差異'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git diff', args: '', get desc() { return azuT('gw.terminal.cmd_git_diff', '檢視未暫存的文字差異'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git diff --staged', args: '', get desc() { return azuT('gw.terminal.cmd_git_diff_staged', '檢視已暫存的文字差異'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git restore ', args: '{file-path}', get desc() { return azuT('gw.terminal.cmd_git_restore', '還原工作區檔案變更'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git restore --staged ', args: '{file-path}', get desc() { return azuT('gw.terminal.cmd_git_restore_staged', '將檔案移出暫存區（保留修改）'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git reset --soft ', args: '{HEAD~1}', get desc() { return azuT('gw.terminal.cmd_git_reset_soft', '退回指定提交但保留變更在暫存區'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git revert ', args: '{commit-sha}', get desc() { return azuT('gw.terminal.cmd_git_revert', '建立新 Commit 安全反轉指定提交'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  { cmd: 'git reflog -15', args: '', get desc() { return azuT('gw.terminal.cmd_git_reflog', '檢視 HEAD 操作歷程（救援誤刪用）'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_inspect', '檢視與還原'); }},
  // 暫存與標籤
  { cmd: 'git stash push -u -m ""', args: '{stash-message}', get desc() { return azuT('gw.terminal.cmd_git_stash_push', '暫存變更（含未追蹤檔）'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_stash_tag', '暫存與標籤'); }},
  { cmd: 'git stash list', args: '', get desc() { return azuT('gw.terminal.cmd_git_stash_list', '列出所有 Stash 暫存'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_stash_tag', '暫存與標籤'); }},
  { cmd: 'git stash pop', args: '', get desc() { return azuT('gw.terminal.cmd_git_stash_pop', '套用並移除最新 Stash'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_stash_tag', '暫存與標籤'); }},
  { cmd: 'git stash drop ', args: '{stash@{0}}', get desc() { return azuT('gw.terminal.cmd_git_stash_drop', '刪除指定 Stash 項目'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_stash_tag', '暫存與標籤'); }},
  { cmd: 'git tag -l', args: '', get desc() { return azuT('gw.terminal.cmd_git_tag_l', '列出所有本機標籤'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_stash_tag', '暫存與標籤'); }},
  { cmd: 'git tag -a ', args: '{tag-name} -m "{note}"', get desc() { return azuT('gw.terminal.cmd_git_tag_a', '建立附註標籤（Annotated Tag）'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_stash_tag', '暫存與標籤'); }},
  { cmd: 'git tag -d ', args: '{tag-name}', get desc() { return azuT('gw.terminal.cmd_git_tag_d', '刪除指定本機標籤'); }, kind: 'cmd', get cat() { return azuT('gw.terminal.cat_stash_tag', '暫存與標籤'); }},
  // GitHub CLI
  { cmd: 'gh auth status', args: '', get desc() { return azuT('gw.terminal.cmd_gh_auth_status', '檢查 GitHub CLI 登入狀態'); }, kind: 'cmd', cat: 'GitHub CLI' },
  { cmd: 'gh pr list', args: '', get desc() { return azuT('gw.terminal.cmd_gh_pr_list', '列出目前開啟中的 Pull Request'); }, kind: 'cmd', cat: 'GitHub CLI' },
  { cmd: 'gh pr view ', args: '{pr-number}', get desc() { return azuT('gw.terminal.cmd_gh_pr_view', '檢視指定編號的 PR 詳情'); }, kind: 'cmd', cat: 'GitHub CLI' },
  { cmd: 'gh pr checkout ', args: '{pr-number}', get desc() { return azuT('gw.terminal.cmd_gh_pr_checkout', '切換本地工作區至指定 PR 分支'); }, kind: 'cmd', cat: 'GitHub CLI' },
  { cmd: 'gh run list', args: '', get desc() { return azuT('gw.terminal.cmd_gh_run_list', '列出最近 Actions Workflow 執行'); }, kind: 'cmd', cat: 'GitHub CLI' },
  { cmd: 'gh run view ', args: '{run-id}', get desc() { return azuT('gw.terminal.cmd_gh_run_view', '檢視指定 Workflow 執行結果'); }, kind: 'cmd', cat: 'GitHub CLI' },
  { cmd: 'gh release list', args: '', get desc() { return azuT('gw.terminal.cmd_gh_release_list', '列出 GitHub Releases'); }, kind: 'cmd', cat: 'GitHub CLI' },
  { cmd: 'gh secret list', args: '', get desc() { return azuT('gw.terminal.cmd_gh_secret_list', '列出 Repository Secrets'); }, kind: 'cmd', cat: 'GitHub CLI' },
  // 內建指令
  { cmd: 'cheatsheet', args: '', get desc() { return azuT('gw.terminal.cmd_builtin_cheatsheet', '開啟 Git / gh 指令總表與速查視窗'); }, kind: 'builtin', get cat() { return azuT('gw.terminal.cat_builtin', '內建指令'); }},
  { cmd: 'cls', args: '', get desc() { return azuT('gw.terminal.cmd_builtin_cls', '清除終端機輸出畫面'); }, kind: 'builtin', get cat() { return azuT('gw.terminal.cat_builtin', '內建指令'); }},
  { cmd: 'clear', args: '', get desc() { return azuT('gw.terminal.cmd_builtin_cls', '清除終端機輸出畫面'); }, kind: 'builtin', get cat() { return azuT('gw.terminal.cat_builtin', '內建指令'); }},
  { cmd: 'help', args: '', get desc() { return azuT('gw.terminal.cmd_builtin_help', '顯示終端機支援指令與快捷鍵'); }, kind: 'builtin', get cat() { return azuT('gw.terminal.cat_builtin', '內建指令'); }},
];

function formatCmdWithArgsHtml(cmd, args) {
  const c = String(cmd || '');
  const a = String(args || '');
  if (!a) return esc(c);
  const qi = c.indexOf('""');
  if (qi !== -1) {
    return esc(c.slice(0, qi + 1)) + `<span class="gw-sug-arg">${esc(a)}</span>` + esc(c.slice(qi + 1));
  }
  return esc(c) + `<span class="gw-sug-arg">${esc(a)}</span>`;
}

function formatCmdPlainDisplay(cmd, args) {
  const c = String(cmd || '');
  const a = String(args || '');
  if (!a) return c;
  const qi = c.indexOf('""');
  if (qi !== -1) return c.slice(0, qi + 1) + a + c.slice(qi + 1);
  return c + a;
}

const acState = { items: [], idx: 0, open: false, navigated: false, ghost: '' };

function buildTermSuggestions(rawVal) {
  const val = String(rawVal || '');
  const trimmedL = val.trimStart();
  if (!trimmedL) return [];
  const low = trimmedL.toLowerCase();
  const out = [];
  const seen = new Set();
  const pushItem = (cmd, desc, kind, args = '') => {
    if (!cmd || seen.has(cmd)) return;
    seen.add(cmd);
    out.push({ cmd, desc, kind, args });
  };

  const branchMatch = trimmedL.match(/^(git\s+(?:checkout|switch|merge|rebase|branch\s+-[dD])\s+)(.*)$/i);
  if (branchMatch && state.data && Array.isArray(state.data.branches)) {
    const prefix = branchMatch[1];
    const q = branchMatch[2].toLowerCase();
    state.data.branches.forEach(br => {
      if (!q || br.name.toLowerCase().includes(q)) {
        pushItem(prefix + br.name, br.current ? azuT('gw.terminal.sug_current_branch', '目前分支') : azuT('common.shared.local_branch', '本地分支'), 'branch');
      }
    });
    if (Array.isArray(state.data.tags)) {
      state.data.tags.forEach(t => {
        if (!q || t.name.toLowerCase().includes(q)) {
          pushItem(prefix + t.name, 'Git Tag', 'branch');
        }
      });
    }
  }

  const fileMatch = trimmedL.match(/^(git\s+(?:add|restore|restore\s+--staged|diff|checkout\s+--)\s+)(.*)$/i);
  if (fileMatch && state.data && Array.isArray(state.data.files)) {
    const prefix = fileMatch[1];
    const q = fileMatch[2].toLowerCase();
    state.data.files.forEach(f => {
      if (!q || f.path.toLowerCase().includes(q)) {
        const safePath = /\s/.test(f.path) ? `"${f.path}"` : f.path;
        pushItem(prefix + safePath, [azuT('gw.terminal.sug_uncommitted_file', '未提交檔案'), f.code].join(' · '), 'file');
      }
    });
  }

  for (let i = termState.history.length - 1; i >= 0; i--) {
    const h = termState.history[i];
    if (h.toLowerCase().startsWith(low) && h !== trimmedL) {
      pushItem(h, azuT('gw.terminal.sug_history', '歷史指令'), 'hist');
    }
  }

  TERM_CMD_CATALOG.forEach(item => {
    if (item.cmd.toLowerCase().startsWith(low)) {
      pushItem(item.cmd, item.desc, item.kind, item.args || '');
    }
  });
  if (out.length < 10) {
    TERM_CMD_CATALOG.forEach(item => {
      const hitCmd = !item.cmd.toLowerCase().startsWith(low) && item.cmd.toLowerCase().includes(low);
      const hitDesc = (item.desc || '').toLowerCase().includes(low) || (item.args || '').toLowerCase().includes(low);
      if (hitCmd || hitDesc) {
        pushItem(item.cmd, item.desc, item.kind, item.args || '');
      }
    });
  }
  return out.slice(0, 10);
}

function renderTermAutocomplete() {
  const inp = $('gwTermInput');
  const ghostEl = $('gwTermGhost');
  const popEl = $('gwTermSuggest');
  if (!inp || !ghostEl || !popEl) return;
  const val = inp.value;
  if (!val.trim()) {
    closeTermAutocomplete();
    return;
  }
  const items = buildTermSuggestions(val);
  acState.items = items;
  if (!items.length) {
    closeTermAutocomplete();
    return;
  }
  if (acState.idx >= items.length) acState.idx = 0;
  acState.open = true;

  const activeItem = items[acState.idx] || items[0];
  if (activeItem && activeItem.cmd.toLowerCase().startsWith(val.toLowerCase())) {
    const suffix = activeItem.cmd.slice(val.length);
    acState.ghost = suffix ? activeItem.cmd : '';
    const argHint = activeItem.args && !activeItem.cmd.includes('""')
      ? `<span class="gw-ghost-arg">${esc(activeItem.args)}</span>`
      : '';
    if (suffix || argHint) {
      ghostEl.innerHTML = `<span class="gw-ghost-typed">${esc(val)}</span><span class="gw-ghost-hint">${esc(suffix)}</span>${argHint}`;
    } else {
      ghostEl.innerHTML = '';
    }
  } else {
    acState.ghost = '';
    ghostEl.innerHTML = '';
  }

  const kindMap = { cmd: 'CMD', branch: 'BRANCH', file: 'FILE', hist: 'HIST', builtin: 'BUILTIN' };
  popEl.innerHTML = items.map((it, i) => `
    <div class="gw-sug-item${i === acState.idx ? ' active' : ''}" data-sug-idx="${i}" role="option">
      <span class="gw-sug-cmd">${formatCmdWithArgsHtml(it.cmd, it.args)}</span>
      <span class="gw-sug-meta">
        <span class="gw-sug-desc">${esc(it.desc)}</span>
        <span class="gw-sug-kind k-${esc(it.kind)}">${esc(kindMap[it.kind] || 'CMD')}</span>
      </span>
    </div>
  `).join('');
  popEl.classList.add('open');
  const activeRow = popEl.querySelector('.gw-sug-item.active');
  if (activeRow) {
    if (typeof window.azuScrollCardIntoView === 'function') window.azuScrollCardIntoView(popEl, activeRow, { align: 'nearest', padTop: 6, padBottom: 6, instant: true, sync: true });
    else if (activeRow.scrollIntoView) activeRow.scrollIntoView({ block: 'nearest' });
  }

  popEl.querySelectorAll('[data-sug-idx]').forEach(row => {
    row.onmousedown = (e) => {
      e.preventDefault();
      applyTermSuggestion(Number(row.dataset.sugIdx));
    };
  });
}

let _cheatCat = 'all';
function renderCheatSheet() {
  const q = ($('gwCheatSearch') ? $('gwCheatSearch').value : '').trim().toLowerCase();
  const cats = ['all', ...Array.from(new Set(TERM_CMD_CATALOG.map(x => x.cat).filter(Boolean)))];
  const catsEl = $('gwCheatCats');
  if (catsEl) {
    catsEl.innerHTML = cats.map(c => `<button type="button" class="azu-btn small${_cheatCat === c ? ' primary' : ''}" data-cheat-cat="${esc(c)}">${c === 'all' ? esc(azuT('common.shared.all', '全部')) : esc(c)}</button>`).join('');
    catsEl.querySelectorAll('[data-cheat-cat]').forEach(b => {
      b.onclick = () => { _cheatCat = b.dataset.cheatCat; renderCheatSheet(); };
    });
  }
  const rows = TERM_CMD_CATALOG.filter(it => {
    if (_cheatCat !== 'all' && it.cat !== _cheatCat) return false;
    if (!q) return true;
    return `${it.cmd} ${it.args || ''} ${it.desc || ''} ${it.cat || ''}`.toLowerCase().includes(q);
  });
  if ($('gwCheatCount')) $('gwCheatCount').textContent = `${rows.length} / ${TERM_CMD_CATALOG.length}`;
  const tb = $('gwCheatTbody');
  if (!tb) return;
  if (!rows.length) {
    tb.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:18px;">${esc(azuT('gw.terminal.cheat_empty', '查無符合條件的指令。'))}</td></tr>`;
    return;
  }
  tb.innerHTML = rows.map((it, idx) => `<tr>
    <td class="mono" style="font-size:12px;">${formatCmdWithArgsHtml(it.cmd, it.args)}</td>
    <td><span class="azu-pill">${esc(it.cat || '')}</span></td>
    <td>${esc(it.desc || '')}</td>
    <td style="text-align:right;white-space:nowrap;">
      <button type="button" class="azu-btn small primary" data-cheat-fill="${idx}">${esc(azuT('gw.terminal.cheat_fill', '帶入'))}</button>
      <button type="button" class="azu-btn small" data-cheat-copy="${idx}" title="${esc(azuT('gw.terminal.cheat_copy_title', '複製指令'))}"><span data-svg="copy"></span></button>
    </td>
  </tr>`).join('');
  if (window.azuHydrateSvgs) window.azuHydrateSvgs(tb);
  tb.querySelectorAll('[data-cheat-fill]').forEach(btn => {
    btn.onclick = () => {
      const it = rows[Number(btn.dataset.cheatFill)];
      if (!it) return;
      closeCheatSheet();
      fillTermInput(it.cmd);
    };
  });
  tb.querySelectorAll('[data-cheat-copy]').forEach(btn => {
    btn.onclick = async () => {
      const it = rows[Number(btn.dataset.cheatCopy)];
      if (!it) return;
      const ok = await window.azuCopyText(formatCmdPlainDisplay(it.cmd, it.args));
      toast(ok ? azuT('gw.terminal.copied_template_toast') : azuT('common.shared.unable_to_access_clipboard'), !ok);
    };
  });
  if (window.azuBindDomTableSort) window.azuBindDomTableSort($('gwCheatTable'));
}

function openCheatSheet() {
  const bd = $('gwCheatBackdrop');
  if (!bd) return;
  bd.classList.add('open');
  renderCheatSheet();
  setTimeout(() => { try { $('gwCheatSearch').focus(); } catch (_) {} }, 30);
}

function closeCheatSheet() {
  const bd = $('gwCheatBackdrop');
  if (bd) bd.classList.remove('open');
}

function closeTermAutocomplete() {
  acState.items = [];
  acState.idx = 0;
  acState.open = false;
  acState.navigated = false;
  acState.ghost = '';
  if ($('gwTermGhost')) $('gwTermGhost').innerHTML = '';
  if ($('gwTermSuggest')) $('gwTermSuggest').classList.remove('open');
}

function fillTermInput(cmd) {
  openTermDrawer();
  const inp = $('gwTermInput');
  inp.value = cmd;
  inp.focus();
  const quoteIdx = cmd.indexOf('""');
  if (quoteIdx !== -1) {
    inp.setSelectionRange(quoteIdx + 1, quoteIdx + 1);
  } else {
    inp.setSelectionRange(cmd.length, cmd.length);
  }
  acState.idx = 0;
  acState.navigated = false;
  renderTermAutocomplete();
}

function applyTermSuggestion(index) {
  const it = acState.items[index];
  if (!it) return;
  fillTermInput(it.cmd);
  if (!it.cmd.endsWith(' ') && !it.cmd.includes('""')) {
    closeTermAutocomplete();
  }
}

async function clearTerminalOutput() {
  const s = getActiveTermSession();
  if (s && s.id === 'term-1') {
    try {
      const r = await window.azuApiJson('/api/git-wb/term-clear', {});
      if (r && typeof r.last_seq === 'number') termState.lastSeq = r.last_seq;
    } catch (_) {}
  }
  if (s) { s.entries = []; s.hasError = false; }
  termState.count = 0;
  if ($('termBadge')) $('termBadge').style.display = 'none';
  $('gwTermOut').innerHTML = `<div style="color:#64748b;">${esc(azuT('gw.terminal.cleared_output', '已清除終端機輸出。'))}</div>`;
  renderTermSidebar();
}

function appendLocalTermInfo(cmd, text) {
  const now = new Date();
  const ts = [now.getHours(), now.getMinutes(), now.getSeconds()].map(n => String(n).padStart(2, '0')).join(':');
  appendTermEntries([{ ts, source: 'term', cmd, rc: 0, stdout: text, stderr: '' }]);
}

async function runTermCommand(rawCmd) {
  const cmd = String(rawCmd || '').trim();
  if (!cmd) return;
  openTermDrawer();
  closeTermAutocomplete();
  if (termState.history[termState.history.length - 1] !== cmd) {
    termState.history.push(cmd);
    if (termState.history.length > 200) termState.history.splice(0, termState.history.length - 200);
  }
  termState.histIdx = termState.history.length;
  $('gwTermInput').value = '';

  if (/^(cls|clear)$/i.test(cmd)) {
    await clearTerminalOutput();
    try { $('gwTermInput').focus(); } catch (_) {}
    return;
  }
  if (/^(cheatsheet|\?)$/i.test(cmd)) {
    openCheatSheet();
    return;
  }
  if (/^help$/i.test(cmd)) {
    const helpLines = [
      azuT('gw.terminal.help_header', 'Git / gh 終端機支援指令：'),
      azuT('gw.terminal.help_git', '  git <args>      執行 Git 指令（完成後自動重新掃描工作台狀態）'),
      azuT('gw.terminal.help_gh', '  gh <args>       執行 GitHub CLI 指令（PR / Release / Workflow / Secrets）'),
      azuT('gw.terminal.help_cls', '  cls / clear     清除終端機輸出畫面'),
      azuT('gw.terminal.help_cheat', '  cheatsheet / ?  開啟 Git / gh 完整指令總表與查詢'),
      azuT('gw.terminal.help_help', '  help            顯示此說明'),
      '',
      azuT('gw.terminal.help_shortcuts', '快捷鍵：Tab 或 → 接受自動補全、↑↓ 瀏覽建議選單或歷史指令、Esc 關閉補全選單。'),
    ];
    appendLocalTermInfo(cmd, helpLines.join('\n'));
    try { $('gwTermInput').focus(); } catch (_) {}
    return;
  }

  $('termRunBtn').disabled = true;
  try {
    const r = await window.azuApiJson('/api/git-wb/term-exec', { target_dir: $('targetDir').value.trim(), command: cmd });
    if (r && r.entry) {
      appendTermEntries([r.entry], { session: getActiveTermSession() });
      if (typeof r.entry.seq === 'number' && r.entry.seq > termState.lastSeq) termState.lastSeq = r.entry.seq;
    }
    if (/^(git|gh)\b/i.test(cmd)) {
      await refreshAfterTermCmd(cmd);
    }
  } catch (err) {
    toast(err.message || azuT('gw.terminal.run_cmd_failed'), true);
  } finally {
    $('termRunBtn').disabled = false;
    try { $('gwTermInput').focus(); } catch (_) {}
  }
}

function setTermHeight(px, persist) {
  const drawer = $('gwTermDrawer');
  if (!drawer) return;
  const maxH = Math.max(220, Math.round(window.innerHeight * 0.68));
  const clamped = Math.max(130, Math.min(maxH, Math.round(px)));
  drawer.style.height = clamped + 'px';
  $('termSizeBtn').textContent = clamped >= 320 ? azuT('common.shared.collapse', '收合') : azuT('common.shared.expand', '展開');
  if (persist) {
    try { localStorage.setItem('azu_gw_term_h', String(clamped)); } catch (_) {}
  }
}

(function initPanelResizers() {
  try {
    const savedTermH = Number(localStorage.getItem('azu_gw_term_h'));
    if (savedTermH >= 130) setTermHeight(savedTermH, false);
  } catch (_) {}

  const termResizer = $('termResizer');
  if (termResizer) {
    termResizer.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      const drawer = $('gwTermDrawer');
      const startY = e.clientY;
      const startH = drawer.getBoundingClientRect().height;
      termResizer.classList.add('dragging');
      document.body.classList.add('azu-resizing-row');
      const onMove = (ev) => setTermHeight(startH + (startY - ev.clientY), false);
      const onUp = () => {
        termResizer.classList.remove('dragging');
        document.body.classList.remove('azu-resizing-row');
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        setTermHeight(drawer.getBoundingClientRect().height, true);
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
    });
    termResizer.addEventListener('dblclick', () => {
      setTermHeight(230, false);
      try { localStorage.removeItem('azu_gw_term_h'); } catch (_) {}
    });
  }

  })();

function syncGhLayoutForTerminal(termOpen) {
  const isGhTab = $('panel-github') && $('panel-github').classList.contains('active');
  if (termOpen && isGhTab && ghFocusedView === 'all') {
    ghAutoFocusedByTerm = true;
    applyGhPanelView(ghLastFocusedCard || 'runs', true);
  } else if (!termOpen && ghAutoFocusedByTerm) {
    ghAutoFocusedByTerm = false;
    applyGhPanelView('all', true);
  }
}
$('toggleTermBtn').onclick = () => {
  const open = $('gwTermDrawer').classList.toggle('open');
  $('toggleTermBtn').classList.toggle('primary', open);
  syncGhLayoutForTerminal(open);
  if (open) { syncTermLog(); $('gwTermInput').focus(); }
  else closeTermAutocomplete();
};
$('termCloseBtn').onclick = () => {
  $('gwTermDrawer').classList.remove('open');
  $('toggleTermBtn').classList.remove('primary');
  syncGhLayoutForTerminal(false);
  closeTermAutocomplete();
};
$('termSizeBtn').onclick = () => {
  const curH = $('gwTermDrawer').getBoundingClientRect().height;
  setTermHeight(curH >= 320 ? 230 : 380, true);
};
$('termClearBtn').onclick = clearTerminalOutput;
$('termRunBtn').onclick = () => runTermCommand($('gwTermInput').value);
$('gwTermInput').addEventListener('input', () => {
  acState.idx = 0;
  acState.navigated = false;
  renderTermAutocomplete();
});
$('gwTermInput').addEventListener('blur', () => {
  setTimeout(closeTermAutocomplete, 120);
});
$('gwTermInput').onkeydown = (e) => {
  const inp = $('gwTermInput');
  if (e.key === 'Tab') {
    if (acState.open && acState.items.length) {
      e.preventDefault();
      applyTermSuggestion(acState.idx);
      return;
    }
  } else if (e.key === 'ArrowRight') {
    if (acState.ghost && inp.selectionStart === inp.value.length && inp.selectionEnd === inp.value.length) {
      e.preventDefault();
      fillTermInput(acState.ghost);
      if (!acState.ghost.endsWith(' ') && !acState.ghost.includes('""')) closeTermAutocomplete();
      return;
    }
  } else if (e.key === 'Escape') {
    if (acState.open) {
      e.preventDefault();
      closeTermAutocomplete();
      return;
    }
  } else if (e.key === 'ArrowUp') {
    if (acState.open && acState.items.length) {
      e.preventDefault();
      acState.idx = (acState.idx - 1 + acState.items.length) % acState.items.length;
      acState.navigated = true;
      renderTermAutocomplete();
      return;
    }
    if (termState.history.length) {
      e.preventDefault();
      termState.histIdx = Math.max(0, termState.histIdx - 1);
      inp.value = termState.history[termState.histIdx] || '';
      closeTermAutocomplete();
    }
  } else if (e.key === 'ArrowDown') {
    if (acState.open && acState.items.length) {
      e.preventDefault();
      acState.idx = (acState.idx + 1) % acState.items.length;
      acState.navigated = true;
      renderTermAutocomplete();
      return;
    }
    if (termState.history.length) {
      e.preventDefault();
      termState.histIdx = Math.min(termState.history.length, termState.histIdx + 1);
      inp.value = termState.history[termState.histIdx] || '';
      closeTermAutocomplete();
    }
  } else if (e.key === 'Enter') {
    e.preventDefault();
    if (acState.open && acState.navigated && acState.items[acState.idx]) {
      const chosen = acState.items[acState.idx].cmd;
      if (chosen !== inp.value) {
        applyTermSuggestion(acState.idx);
        return;
      }
    }
    runTermCommand(inp.value);
  }
};
const _gwTermMoreWrap = $('gwTermMoreWrap');
const _gwTermMoreBtn = $('gwTermMoreBtn');
if (_gwTermMoreWrap && _gwTermMoreBtn && typeof window.azuBindDropdownMenu === 'function') {
  window.azuBindDropdownMenu(_gwTermMoreWrap, _gwTermMoreBtn, { align: 'left', fixed: true });
}
document.querySelectorAll('[data-quick-cmd]').forEach(btn => {
  btn.onclick = () => runTermCommand(btn.dataset.quickCmd);
});
document.querySelectorAll('[data-fill-cmd]').forEach(btn => {
  btn.onclick = () => fillTermInput(btn.dataset.fillCmd);
});

function openGhSetupModal(extraOpts) {
  const opts = (extraOpts && typeof extraOpts === 'object' && !(extraOpts instanceof Event)) ? extraOpts : {};
  const st = state.ghStatus || { installed: false, auth: false };
  if (typeof window.azuOpenGhSetupModal === 'function') {
    window.azuOpenGhSetupModal({
      statusUrl: '/api/git-wb/gh-status',
      logoutUrl: '/api/git-wb/gh-logout',
      switchUrl: '/api/git-wb/gh-auth-switch',
      setupGitUrl: '/api/git-wb/gh-setup-git',
      setAuthorUrl: '/api/git-wb/git-author-set',
      jobStartUrl: '/api/git-wb/gh-job-start',
      jobPollUrl: '/api/git-wb/gh-job-poll',
      targetDir: () => $('targetDir').value.trim(),
      initialStatus: { gh_available: !!st.installed, authenticated: !!st.auth, active_user: st.user || '', accounts: Array.isArray(st.accounts) ? st.accounts : [] },
      autoAction: opts.autoAction || '',
      autoStartLogin: Boolean(opts.autoStartLogin),
      onUserChanged: async (u) => {
        await loadGithubOverview();
        if (typeof notifyHubGhUserChanged === 'function') notifyHubGhUserChanged(u || (state.ghStatus && state.ghStatus.user) || '');
      },
      onDone: async (latest) => {
        await loadGithubOverview();
        if (typeof opts.onAfterDone === 'function') await opts.onAfterDone(latest);
        if (typeof notifyHubGhUserChanged === 'function') notifyHubGhUserChanged((latest && latest.active_user) || (state.ghStatus && state.ghStatus.user) || '');
      },
      onToast: toast,
    });
    return;
  }
  toast(azuT('gw.terminal.gh_guide_not_loaded'), true);
}
window.gwOpenGhSetupModal = openGhSetupModal;
$('ghSetupGuideBtn').onclick = () => openGhSetupModal();
let ghFocusedView = 'all';
let ghLastFocusedCard = 'runs';
let ghAutoFocusedByTerm = false;
function applyGhPanelView(view, fromTerm) {
  ghFocusedView = view || 'all';
  if (ghFocusedView !== 'all') ghLastFocusedCard = ghFocusedView;
  if (!fromTerm) ghAutoFocusedByTerm = false;
  const grid = $('ghPanelsGrid');
  if (grid) grid.classList.toggle('single-focus', ghFocusedView !== 'all');
  document.querySelectorAll('#ghPanelsGrid [data-gh-card]').forEach(card => {
    const k = card.dataset.ghCard;
    card.classList.toggle('hidden-by-focus', ghFocusedView !== 'all' && k !== ghFocusedView);
    const btn = card.querySelector('[data-gh-focus]');
    if (btn) btn.textContent = (ghFocusedView === k) ? azuT('common.shared.restore', '還原') : azuT('common.shared.expand', '展開');
  });
  document.querySelectorAll('#ghViewBar [data-gh-view]').forEach(b => {
    b.classList.toggle('active', b.dataset.ghView === ghFocusedView);
  });
}
document.querySelectorAll('#ghViewBar [data-gh-view]').forEach(btn => {
  btn.onclick = () => applyGhPanelView(btn.dataset.ghView);
});
document.querySelectorAll('#ghPanelsGrid [data-gh-focus]').forEach(btn => {
  btn.onclick = () => applyGhPanelView(ghFocusedView === btn.dataset.ghFocus ? 'all' : btn.dataset.ghFocus);
});
$('ghLogoutBtn').onclick = async () => {
  const okGo = await confirmDialog(azuT('gw.terminal.gh_logout_body'), { title: azuT('gw.terminal.gh_logout_title'), confirmText: azuT('common.shared.sign_out'), cancelText: azuT('common.action.cancel'), danger: true, confirmKey: 'git_wb.gh_logout', allowDontAsk: true });
  if (!okGo) return;
  await withBtnBusy($('ghLogoutBtn'), '', async () => {
    try {
      const res = await api('/api/git-wb/gh-logout', { target_dir: $('targetDir').value.trim(), user: (state.ghStatus && state.ghStatus.user) || '' });
      if (res && res.ok) {
        const nextUser = (res.gh_status && res.gh_status.active_user) || '';
        toast(res.user ? azuT('gw.terminal.gh_logged_out_user_toast', { user: res.user }) : azuT('gw.terminal.gh_logged_out_toast'));
        if (typeof notifyHubGhUserChanged === 'function') notifyHubGhUserChanged(nextUser);
      }
      else toast((res && res.error) || azuT('gw.terminal.gh_logout_failed'), true);
      await loadGithubOverview();
    } catch (e) {
      toast(e.message || String(e), true);
    }
  });
};
function _isGhRunDetailDone(d) {
  const st = String((d && d.status) || '').toLowerCase();
  const conc = String((d && d.conclusion) || '').toLowerCase();
  return st === 'completed' || Boolean(conc);
}
function _ghRunDetailSig(d, res) {
  const jobs = Array.isArray(d && d.jobs) ? d.jobs : [];
  const jSig = jobs.map((j) => {
    const steps = Array.isArray(j && j.steps) ? j.steps : [];
    const sSig = steps.map((s) => `${s.number || ''}:${s.name || ''}:${s.status || ''}:${s.conclusion || ''}:${s.completedAt || ''}`).join(',');
    return `${j.databaseId || j.name || ''}:${j.status || ''}:${j.conclusion || ''}:${j.completedAt || ''}[${sSig}]`;
  }).join('|');
  return `${(d && d.status) || ''}|${(d && d.conclusion) || ''}|${Boolean(res && (res.failed_log || res.has_failed_log))}|${jSig}`;
}
const ghRunDetailAutoPoll = (() => {
  let timer = null;
  let inFlight = false;
  let tickCount = 0;
  let failCount = 0;
  const INTERVAL_MS = 8000;
  const MAX_TICKS = 90;
  const MAX_FAILS = 4;
  const stop = () => {
    if (timer) { clearInterval(timer); timer = null; }
    inFlight = false;
    tickCount = 0;
    failCount = 0;
  };
  const isActiveRunModal = () => {
    const bd = $('ghDetailBackdrop');
    const ctx = state.ghDetailOpenCtx;
    return Boolean(bd && bd.classList.contains('open') && ctx && ctx.kind === 'run' && !ctx.done);
  };
  const sync = () => {
    if (!isActiveRunModal()) { stop(); return; }
    if (document.hidden) {
      if (timer) { clearInterval(timer); timer = null; }
      return;
    }
    if (!timer) {
      timer = setInterval(async () => {
        if (!isActiveRunModal() || document.hidden) {
          if (!isActiveRunModal()) stop();
          else if (timer) { clearInterval(timer); timer = null; }
          return;
        }
        if (inFlight) return;
        tickCount += 1;
        if (tickCount > MAX_TICKS) { stop(); return; }
        const ctx = state.ghDetailOpenCtx;
        inFlight = true;
        try {
          await openGhItemDetail('run', ctx.ref, ctx.title, ctx.extraDate || '', ctx.presetUrl || '', { forceRefresh: true, silent: true });
          failCount = 0;
        } catch (_) {
          failCount += 1;
          if (failCount >= MAX_FAILS) stop();
        } finally {
          inFlight = false;
        }
      }, INTERVAL_MS);
    }
  };
  document.addEventListener('visibilitychange', sync);
  return { sync, stop };
})();

let _ghDetailBeforeClose = null;
let _ghDetailClosing = false;
async function closeGhDetailModal(force = false) {
  const bd = $('ghDetailBackdrop');
  if (!bd || !bd.classList.contains('open')) return true;
  if (_ghDetailClosing && !force) return false;
  _ghDetailClosing = true;
  try {
    if (!force && typeof _ghDetailBeforeClose === 'function') {
      const allow = await _ghDetailBeforeClose();
      if (!allow) return false;
    }
    ghRunDetailAutoPoll.stop();
    _ghDetailBeforeClose = null;
    state.ghDetailOpenCtx = null;
    bd.classList.remove('open');
    return true;
  } finally {
    _ghDetailClosing = false;
  }
}
$('ghDetailCloseBtn').onclick = () => { closeGhDetailModal(); };
if ($('ghDetailRefreshBtn')) {
  $('ghDetailRefreshBtn').onclick = async () => {
    const ctx = state.ghDetailOpenCtx;
    if (!ctx || ctx.kind !== 'run') return;
    await withBtnBusy($('ghDetailRefreshBtn'), '', async () => {
      await openGhItemDetail('run', ctx.ref, ctx.title, ctx.extraDate || '', ctx.presetUrl || '', {
        forceRefresh: true,
        silent: true,
        forceRender: true,
      });
    });
  };
}
$('ghDetailBackdrop').onclick = (e) => { if (e.target === $('ghDetailBackdrop')) closeGhDetailModal(); };
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && $('ghDetailBackdrop').classList.contains('open')) {
    if (document.querySelector('dialog[open]')) return;
    closeGhDetailModal();
  }
});

function renderMdPreviewHtml(rawText) {
  const txt = String(rawText || '').trim();
  if (!txt) return `<div style="color:var(--muted);font-size:12px;">${esc(azuT('gw.terminal.md_empty', '(無說明內容)'))}</div>`;
  if (typeof window.azuRenderMarkdown === 'function') {
    const rendered = window.azuRenderMarkdown(txt);
    if (typeof rendered === 'string') return rendered;
    if (rendered && typeof rendered.html === 'string') return rendered.html;
  }
  return `<pre class="gw-detail-pre" data-resize-h-key="gw-detail-pre">${esc(txt)}</pre>`;
}

function buildMdDetailHtml(label, rawText, key) {
  const txt = String(rawText || '').trim();
  const previewHtml = renderMdPreviewHtml(txt);
  return [
    `<div class="gw-md-head">`,
    `  <div style="font-size:12px;font-weight:600;">${esc(label)}</div>`,
    `  <div class="azu-row" style="gap:4px;">`,
    `    <button type="button" class="azu-btn small primary" data-md-toggle="${esc(key)}" data-md-mode="preview">${esc(azuT('common.shared.preview', '預覽'))}</button>`,
    `    <button type="button" class="azu-btn small" data-md-toggle="${esc(key)}" data-md-mode="source">${esc(azuT('gw.terminal.md_source', '原始碼'))}</button>`,
    `    <button type="button" class="azu-btn small" data-md-copy="${esc(key)}"><span data-svg="copy"></span><span>${esc(azuT('common.action.copy', '複製'))}</span></button>`,
    `  </div>`,
    `</div>`,
    `<div id="mdPrev_${esc(key)}" class="gw-md-preview" data-resize-h-key="gw-md-preview">${previewHtml}</div>`,
    `<pre id="mdSrc_${esc(key)}" class="gw-detail-pre" data-resize-h-key="gw-detail-pre" style="display:none;">${esc(txt || azuT('gw.terminal.md_empty', '(無說明內容)'))}</pre>`,
  ].join('');
}

async function copyTextWithToast(txt) {
  if (typeof window.azuCopyTextWithToast === 'function') {
    return window.azuCopyTextWithToast(txt, azuT('gw.terminal.copied_content_toast', '已複製內容'), azuT('gw.terminal.clipboard_write_failed', '無法寫入剪貼簿'));
  }
  const ok = await navigator.clipboard.writeText(txt).then(() => true, () => false);
  toast(ok ? azuT('gw.terminal.copied_content_toast') : azuT('gw.terminal.clipboard_write_failed'), !ok);
  return ok;
}

function wireMdDetailControls(container, rawMap) {
  container.querySelectorAll('[data-md-toggle]').forEach(btn => {
    btn.onclick = () => {
      const key = btn.dataset.mdToggle;
      const mode = btn.dataset.mdMode;
      container.querySelectorAll(`[data-md-toggle="${key}"]`).forEach(b => b.classList.toggle('primary', b.dataset.mdMode === mode));
      const pv = $('mdPrev_' + key);
      const sr = $('mdSrc_' + key);
      if (pv) pv.style.display = mode === 'preview' ? '' : 'none';
      if (sr) sr.style.display = mode === 'source' ? '' : 'none';
    };
  });
  container.querySelectorAll('[data-md-copy]').forEach(btn => {
    btn.onclick = () => copyTextWithToast(rawMap[btn.dataset.mdCopy] || '');
  });
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(container);
}

async function openGhItemDetail(kind, ref, title, extraDate, presetUrl, opts) {
  const bd = $('ghDetailBackdrop');
  const modalBox = $('ghDetailModal');
  const body = $('ghDetailBody');
  const badge = $('ghDetailBadge');
  const ext = $('ghDetailExtLink');
  const refreshBtn = $('ghDetailRefreshBtn');
  const silent = Boolean(
    opts && opts.silent && kind === 'run'
    && bd && bd.classList.contains('open')
    && state.ghDetailOpenCtx && state.ghDetailOpenCtx.kind === 'run'
    && String(state.ghDetailOpenCtx.ref) === String(ref)
  );
  let prevRunSnap = null;
  if (silent) {
    const prevCtx = state.ghDetailOpenCtx;
    const prevOpenJobs = new Set();
    body.querySelectorAll('details[data-gh-job-key]').forEach((el) => {
      if (el.open) prevOpenJobs.add(el.dataset.ghJobKey);
    });
    const leftPane = body.querySelector('.gw-gh-run-left');
    const rightLog = $('ghRunLogBody');
    prevRunSnap = {
      sig: prevCtx.sig || '',
      wasDone: Boolean(prevCtx.done),
      openJobs: prevOpenJobs,
      leftScroll: leftPane ? leftPane.scrollTop : 0,
      rightScroll: rightLog ? rightLog.scrollTop : 0,
      viewer: prevCtx.runViewer ? { ...prevCtx.runViewer } : null,
    };
  } else {
    if (typeof _ghDetailBeforeClose === 'function') {
      if (_ghDetailClosing) return;
      _ghDetailClosing = true;
      let allow = true;
      try { allow = await _ghDetailBeforeClose(); } finally { _ghDetailClosing = false; }
      if (!allow) return;
    }
    ghRunDetailAutoPoll.stop();
    _ghDetailBeforeClose = null;
    if (modalBox) modalBox.classList.toggle('is-split', kind === 'release' || kind === 'run');
  }
  const reqId = ++state.ghDetailReqId;
  const tgt = $('targetDir').value.trim();
  const cacheKey = `${tgt}|${kind}|${ref}`;

  if (!silent) {
    $('ghDetailTitle').textContent = title || ref;
    badge.style.display = 'none';
    if (refreshBtn) refreshBtn.style.display = (kind === 'run') ? '' : 'none';
    if (presetUrl) {
      ext.href = presetUrl;
      ext.style.display = '';
    } else {
      ext.style.display = 'none';
    }
    body.innerHTML = `<div style="padding:8px 2px;color:var(--muted);font-size:12.5px;">${esc(azuT('gw.terminal.detail_loading', '載入細項資訊中...'))}</div>`;
    bd.classList.add('open');
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(bd);
  }

  try {
    const _bgApi = (url, payload) => (typeof window.azuFetch === 'function'
      ? window.azuFetch(url, { method: 'POST', body: payload, silent: true, label: false })
      : api(url, payload));
    const _prChecksSig = (rollup) => (Array.isArray(rollup) ? rollup : []).map((c) => `${c.name || c.context || ''}:${c.status || ''}:${c.conclusion || c.state || ''}`).join('|');
    const forceRefresh = Boolean(opts && opts.forceRefresh);
    const forceRender = Boolean(opts && opts.forceRender);
    let cached = forceRefresh ? null : state.ghDetailCache.get(cacheKey);
    if (cached && state.ghData) {
      const cd = (cached.res && cached.res.data) || {};
      let stale = false;
      if (kind === 'release') {
        const ovRels = Array.isArray(state.ghData.releases) ? state.ghData.releases : [];
        const ovMatch = ovRels.find((r) => String((r && r.tagName) || '').trim() === String(ref || '').trim());
        if (ovMatch && Boolean(ovMatch.isDraft) !== Boolean(cd.isDraft)) stale = true;
      } else if (kind === 'run') {
        const ovRuns = Array.isArray(state.ghData.runs) ? state.ghData.runs : [];
        const ovMatch = ovRuns.find((r) => String((r && r.databaseId) || '').trim() === String(ref || '').trim());
        const cSt = String(cd.status || '').toLowerCase();
        if (cSt && cSt !== 'completed') stale = true;
        else if (ovMatch && (String(ovMatch.status || '') !== String(cd.status || '') || String(ovMatch.conclusion || '') !== String(cd.conclusion || ''))) stale = true;
      } else if (kind === 'pr') {
        const ovPrs = Array.isArray(state.ghData.prs) ? state.ghData.prs : [];
        const ovMatch = ovPrs.find((p) => String((p && p.number) || '').trim() === String(ref || '').trim());
        if (!ovMatch && String(cd.state || '').toUpperCase() === 'OPEN') stale = true;
        else if (ovMatch && (Boolean(ovMatch.isDraft) !== Boolean(cd.isDraft) || _prChecksSig(ovMatch.statusCheckRollup) !== _prChecksSig(cd.statusCheckRollup))) stale = true;
      }
      if (stale) {
        state.ghDetailCache.delete(cacheKey);
        cached = null;
      }
    }
    let res;
    if (cached && (Date.now() - cached.ts) < 60000) {
      res = cached.res;
    } else {
      res = silent
        ? await _bgApi('/api/git-wb/gh-item-detail', { target_dir: tgt, kind, ref, include_log: false })
        : await api('/api/git-wb/gh-item-detail', { target_dir: tgt, kind, ref, include_log: false });
      state.ghDetailCache.set(cacheKey, { ts: Date.now(), res });
    }
    if (reqId !== state.ghDetailReqId) return;
    if (silent && (!bd || !bd.classList.contains('open'))) return;
    const d = res.data || {};
    if (d.url) { ext.href = d.url; ext.style.display = ''; }
    if (kind === 'run') {
      const done = _isGhRunDetailDone(d);
      const sig = _ghRunDetailSig(d, res);
      if (silent && !forceRender && prevRunSnap && sig === prevRunSnap.sig) {
        if (state.ghDetailOpenCtx) {
          state.ghDetailOpenCtx.status = String(d.status || '');
          state.ghDetailOpenCtx.conclusion = String(d.conclusion || '');
          state.ghDetailOpenCtx.done = done;
        }
        ghRunDetailAutoPoll.sync();
        return;
      }
      if (state.ghJobLogCache) {
        if (forceRefresh && !silent) {
          state.ghJobLogCache.clear();
          if (state.ghJobLogInflight) state.ghJobLogInflight.clear();
        } else if (silent || !done) {
          const doneJobKeys = new Set(
            (Array.isArray(d.jobs) ? d.jobs : [])
              .filter((j) => j && j.databaseId && (String(j.status || '').toLowerCase() === 'completed' || j.conclusion))
              .map((j) => `${tgt}|${String(j.databaseId)}`)
          );
          for (const k of Array.from(state.ghJobLogCache.keys())) {
            if (!doneJobKeys.has(k)) state.ghJobLogCache.delete(k);
          }
        }
      }
      const conc = d.conclusion || d.status || '';
      badge.textContent = conc;
      badge.className = 'azu-pill ' + (conc === 'success' ? 'ok' : (conc === 'failure' ? 'warn' : ''));
      badge.style.display = '';
      const _fmtStepDur = (sAt, cAt) => {
        if (!sAt || !cAt) return '';
        const ms = Date.parse(cAt) - Date.parse(sAt);
        if (!Number.isFinite(ms) || ms < 0) return '';
        const sec = Math.round(ms / 1000);
        return sec < 60 ? `${sec}s` : `${Math.floor(sec / 60)}m ${sec % 60}s`;
      };
      if (!state.ghJobLogCache) state.ghJobLogCache = new Map();
      const jobs = Array.isArray(d.jobs) ? d.jobs : [];
      const jobsHtml = jobs.length
        ? jobs.map((j, jIdx) => {
            const jc = j.conclusion === 'success' ? 'ok' : (j.conclusion === 'failure' ? 'warn' : '');
            const steps = Array.isArray(j.steps) ? j.steps : [];
            const jDur = _fmtStepDur(j.startedAt, j.completedAt);
            const jobIdStr = j.databaseId ? String(j.databaseId) : '';
            const jobKey = jobIdStr || String(j.name || jIdx);
            const autoOpen = (silent && prevRunSnap)
              ? prevRunSnap.openJobs.has(jobKey)
              : (jobs.length === 1 || j.conclusion === 'failure' || jIdx === 0);
            const stepsHtml = steps.length
              ? `<div class="gw-gh-steps-list">` + steps.map((st, sIdx) => {
                  const sc = String(st.conclusion || st.status || '').toLowerCase();
                  const icon = sc === 'success' ? '✓' : (sc === 'failure' || sc === 'cancelled' || sc === 'timed_out' ? '✕' : (sc === 'skipped' ? '⊘' : '◌'));
                  const icls = sc === 'success' ? 'ok' : (sc === 'failure' || sc === 'cancelled' || sc === 'timed_out' ? 'warn' : 'muted');
                  const sDur = _fmtStepDur(st.startedAt, st.completedAt);
                  const sName = String(st.name || 'Step');
                  return `<button type="button" class="gw-gh-step-row is-clickable" data-gh-step-btn="1" data-gh-job-id="${esc(jobIdStr)}" data-gh-job-name="${esc(j.name || 'Job')}" data-gh-step-name="${esc(sName)}" data-gh-step-conc="${esc(sc)}"><div class="gw-gh-step-left"><span class="gw-gh-step-icon ${icls}">${icon}</span><span class="gw-gh-step-name" title="${esc(sName)}">${esc(String(st.number || (sIdx + 1)))}. ${esc(sName)}</span></div><span class="gw-gh-step-dur">${esc(sDur || sc)}</span></button>`;
                }).join('') + `</div>`
              : `<div style="font-size:11.5px;color:var(--muted);">${esc(azuT('gw.terminal.run_job_no_steps', '此 Job 尚無步驟明細。'))}</div>`;
            const logBar = jobIdStr
              ? `<div class="gw-gh-job-log-bar"><span style="font-size:11px;color:var(--muted);">Job #${esc(jobIdStr)}</span><button type="button" class="azu-btn xs" data-gh-job-full-btn="1" data-gh-job-id="${esc(jobIdStr)}" data-gh-job-name="${esc(j.name || 'Job')}">${esc(azuT('gw.terminal.run_view_full_job_log', '檢視完整 Job Log'))}</button></div>`
              : '';
            const metaTxt = [steps.length ? azuT('gw.terminal.run_steps_count', { count: steps.length }, '{count} 步驟') : '', jDur].filter(Boolean).join(' · ');
            return `<details class="azu-collapse" data-gh-job-key="${esc(jobKey)}"${autoOpen ? ' open' : ''}><summary class="azu-collapse-head"><span style="display:inline-flex;align-items:center;gap:6px;min-width:0;flex:1 1 auto;"><span class="azu-chev" data-svg="chevronRight"></span><span style="font-size:12px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${esc(j.name || 'Job')}">${esc(j.name || 'Job')}</span>${metaTxt ? `<span style="font-size:11px;color:var(--muted);font-weight:400;flex-shrink:0;">${esc(metaTxt)}</span>` : ''}</span><span class="azu-collapse-meta" style="flex-shrink:0;"><span class="azu-pill ${jc}" style="font-size:10.5px;">${esc(j.conclusion || j.status || '')}</span></span></summary><div class="azu-collapse-body">${stepsHtml}${logBar}</div></details>`;
          }).join('')
        : `<div style="font-size:12px;color:var(--muted);padding:10px;">${esc(azuT('gw.terminal.run_no_jobs', '此執行紀錄尚無 Job 明細。'))}</div>`;
      const hasFailedSummary = Boolean(res.failed_log || res.has_failed_log);
      body.innerHTML = [
        `<div style="flex:0 0 auto;display:flex;flex-direction:column;gap:6px;">
          <div style="font-size:12px;color:var(--muted);" class="mono">Workflow: ${esc(d.workflowName || '')} · Branch: ${esc(d.headBranch || '')} · Event: ${esc(d.event || '')}</div>
          ${typeof window.gwRenderCommitChip === 'function' ? window.gwRenderCommitChip(d.target_commit || (d.headSha ? { sha: d.headSha, short: String(d.headSha).slice(0, 7), local_exists: true } : null), { label: azuT('gw.terminal.run_trigger_commit', '觸發 Commit') }) : ''}
        </div>`,
        `<div class="gw-gh-run-split">
          <div class="gw-gh-run-left">
            <div style="font-size:12px;font-weight:600;display:flex;align-items:center;justify-content:space-between;"><span>${esc(azuT('gw.terminal.run_jobs_steps_title', 'Jobs 與執行步驟'))}</span><span style="font-size:11px;color:${done ? 'var(--muted)' : 'var(--warn)'};font-weight:400;">${esc(done ? azuT('gw.terminal.run_click_step_hint', '點選步驟查看輸出') : azuT('gw.terminal.run_live_updating', '即時更新中 (8s)'))}</span></div>
            ${jobsHtml}
          </div>
          <div class="azu-splitter" data-split-key="gw-gh-run" data-split-var="--gw-gh-run-left" data-split-min="240" data-split-other-min="300" title="${esc(azuT('common.shared.drag_to_resize_panes_double_clic', '拖曳調整左右寬度（雙擊重設）'))}"></div>
          <div class="gw-gh-run-right">
            <div class="gw-gh-log-head">
              <div id="ghRunLogTitle" class="gw-gh-log-title">${esc(azuT('gw.terminal.run_select_step_prompt', '請點選左側步驟檢視執行內容'))}</div>
              <div class="azu-row" style="gap:4px;flex-shrink:0;">
                <button type="button" id="ghRunModeStepBtn" class="azu-btn xs primary" disabled>${esc(azuT('gw.terminal.run_mode_step', '僅此步驟'))}</button>
                <button type="button" id="ghRunModeFullBtn" class="azu-btn xs" disabled>${esc(azuT('gw.terminal.run_mode_full', '完整 Job Log'))}</button>
                ${hasFailedSummary ? `<button type="button" id="ghRunModeFailBtn" class="azu-btn xs warn">${esc(azuT('gw.terminal.run_mode_fail', '失敗摘要'))}</button>` : ''}
                <button type="button" id="ghRunCopyLogBtn" class="azu-btn xs" disabled><span data-svg="copy"></span><span>${esc(azuT('common.action.copy', '複製'))}</span></button>
              </div>
            </div>
            <div id="ghRunLogBody" class="gw-gh-log-body">
              <div style="font-size:12px;color:var(--muted);">${esc(azuT('gw.terminal.run_empty_log_prompt', '點選左側任一 Job 或步驟，即可在此即時載入並檢視該步驟的實際執行輸出。'))}</div>
            </div>
          </div>
        </div>`,
      ].join('');
      if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(body, { returnLabel: title || `Run #${ref}`, reopen: () => bd.classList.add('open') });
      if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(body);
      if (typeof window.azuInitSplitters === 'function') window.azuInitSplitters();

      const logTitleEl = $('ghRunLogTitle');
      const logBodyEl = $('ghRunLogBody');
      const modeStepBtn = $('ghRunModeStepBtn');
      const modeFullBtn = $('ghRunModeFullBtn');
      const modeFailBtn = $('ghRunModeFailBtn');
      const copyBtn = $('ghRunCopyLogBtn');
      const runViewer = { jobId: '', jobName: '', stepName: '', mode: 'step', currentText: '' };
      let paneReqSeq = 0;

      const findStepLog = (lr, stepName) => {
        const map = (lr && lr.steps_logs && typeof lr.steps_logs === 'object') ? lr.steps_logs : {};
        if (Object.prototype.hasOwnProperty.call(map, stepName)) return map[stepName];
        const low = String(stepName || '').trim().toLowerCase();
        const keys = Object.keys(map);
        const exactCi = keys.find((k) => k.trim().toLowerCase() === low);
        if (exactCi) return map[exactCi];
        const partial = keys.find((k) => {
          const kl = k.trim().toLowerCase();
          return low && (kl.includes(low) || low.includes(kl));
        });
        return partial ? map[partial] : null;
      };

      const syncModeButtons = () => {
        if (modeStepBtn) {
          modeStepBtn.disabled = !runViewer.jobId || !runViewer.stepName;
          modeStepBtn.classList.toggle('primary', runViewer.mode === 'step');
        }
        if (modeFullBtn) {
          modeFullBtn.disabled = !runViewer.jobId;
          modeFullBtn.classList.toggle('primary', runViewer.mode === 'full');
        }
        if (modeFailBtn) {
          modeFailBtn.classList.toggle('primary', runViewer.mode === 'fail');
        }
        if (copyBtn) copyBtn.disabled = !runViewer.currentText;
      };

      const jobStepsMap = new Map();
      jobs.forEach((j) => {
        if (j && j.databaseId && Array.isArray(j.steps)) {
          jobStepsMap.set(String(j.databaseId), j.steps.map((st, idx) => ({
            number: st.number || (idx + 1),
            name: String(st.name || ''),
            status: String(st.status || ''),
            conclusion: String(st.conclusion || ''),
            startedAt: String(st.startedAt || ''),
            completedAt: String(st.completedAt || ''),
          })));
        }
      });

      if (!state.ghJobLogInflight) state.ghJobLogInflight = new Map();
      const fetchJobLogCached = async (jid) => {
        const key = `${tgt}|${jid}`;
        if (state.ghJobLogCache.has(key)) return state.ghJobLogCache.get(key);
        if (state.ghJobLogInflight.has(key)) return state.ghJobLogInflight.get(key);
        const payload = {
          target_dir: tgt,
          job_id: jid,
          steps: jobStepsMap.get(String(jid)) || [],
        };
        const req = _bgApi('/api/git-wb/gh-job-log', payload).then((lr) => {
          if (state.ghJobLogInflight.get(key) === req && lr && lr.ok !== false && (lr.log || (lr.steps_logs && Object.keys(lr.steps_logs).length))) {
            state.ghJobLogCache.set(key, lr);
          }
          return lr;
        }).finally(() => {
          if (state.ghJobLogInflight.get(key) === req) state.ghJobLogInflight.delete(key);
        });
        state.ghJobLogInflight.set(key, req);
        return req;
      };

      const renderRunRightPane = async () => {
        if (!logBodyEl || !logTitleEl) return;
        const myPaneSeq = ++paneReqSeq;
        if (runViewer.mode === 'fail') {
          logTitleEl.textContent = azuT('gw.terminal.run_fail_log_title', '失敗 Log 摘要');
          if (res.failed_log) {
            runViewer.currentText = String(res.failed_log);
            logBodyEl.innerHTML = `<pre class="gw-gh-log-pre">${esc(runViewer.currentText)}</pre>`;
            syncModeButtons();
            return;
          }
          runViewer.currentText = '';
          syncModeButtons();
          logBodyEl.innerHTML = `<div style="font-size:12px;color:var(--muted);">${typeof window.azuLoadingHtml === 'function' ? window.azuLoadingHtml(azuT('gw.terminal.run_fail_log_loading', '載入失敗 Log 摘要中')) : esc(azuT('gw.terminal.run_fail_log_loading', '載入失敗 Log 摘要中') + '…')}</div>`;
          try {
            const lr = await _bgApi('/api/git-wb/gh-run-failed-log', { target_dir: tgt, run_id: ref });
            if (reqId !== state.ghDetailReqId || myPaneSeq !== paneReqSeq || runViewer.mode !== 'fail') return;
            res.failed_log = (lr && lr.failed_log) ? String(lr.failed_log) : '';
            runViewer.currentText = res.failed_log;
            logBodyEl.innerHTML = res.failed_log
              ? `<pre class="gw-gh-log-pre">${esc(res.failed_log)}</pre>`
              : `<div style="font-size:12px;color:var(--muted);">${esc(azuT('gw.terminal.run_fail_log_empty', '(無失敗 Log 內容)'))}</div>`;
            syncModeButtons();
          } catch (err) {
            if (reqId !== state.ghDetailReqId || myPaneSeq !== paneReqSeq) return;
            logBodyEl.innerHTML = `<div style="font-size:12px;color:var(--warn);">${esc(err.message || azuT('gw.terminal.run_fail_log_error', '載入失敗 Log 時發生錯誤'))}</div>`;
          }
          return;
        }
        if (!runViewer.jobId) return;
        logTitleEl.textContent = runViewer.mode === 'step' && runViewer.stepName
          ? `${runViewer.jobName} › ${runViewer.stepName}`
          : azuT('gw.terminal.run_full_job_log_title', { job: runViewer.jobName }, '{job}（完整 Job Log）');
        const cachedLog = state.ghJobLogCache.get(`${tgt}|${runViewer.jobId}`);
        if (!cachedLog) {
          runViewer.currentText = '';
          syncModeButtons();
          logBodyEl.innerHTML = `<div style="font-size:12px;color:var(--muted);">${typeof window.azuLoadingHtml === 'function' ? window.azuLoadingHtml(azuT('gw.terminal.run_job_log_loading', '載入執行 Log 中')) : esc(azuT('gw.terminal.run_job_log_loading', '載入執行 Log 中') + '…')}</div>`;
        }
        try {
          const lr = cachedLog || await fetchJobLogCached(runViewer.jobId);
          if (reqId !== state.ghDetailReqId || myPaneSeq !== paneReqSeq) return;
          if (runViewer.mode === 'step' && runViewer.stepName) {
            const stTxt = findStepLog(lr, runViewer.stepName);
            if (stTxt != null && String(stTxt).trim()) {
              runViewer.currentText = String(stTxt);
              logBodyEl.innerHTML = `<pre class="gw-gh-log-pre">${esc(runViewer.currentText)}</pre>`;
            } else {
              runViewer.currentText = '';
              logBodyEl.innerHTML = `<div style="font-size:12px;color:var(--muted);display:flex;flex-direction:column;gap:8px;align-items:flex-start;">
                <span>${esc(azuT('gw.terminal.run_step_no_output', '此步驟未產生獨立輸出（可能被略過或合併於上下步驟）。'))}</span>
                <button type="button" class="azu-btn xs" id="ghFallbackFullLogBtn">${esc(azuT('gw.terminal.run_switch_full_log', '切換檢視完整 Job Log'))}</button>
              </div>`;
              const fb = $('ghFallbackFullLogBtn');
              if (fb) fb.onclick = () => { runViewer.mode = 'full'; renderRunRightPane(); };
            }
          } else {
            runViewer.currentText = (lr && lr.log) ? String(lr.log) : '';
            logBodyEl.innerHTML = runViewer.currentText
              ? `<pre class="gw-gh-log-pre">${esc(runViewer.currentText)}</pre>`
              : `<div style="font-size:12px;color:var(--muted);">${esc(azuT('gw.terminal.run_log_empty', '(無 Log 內容)'))}</div>`;
          }
          syncModeButtons();
        } catch (err) {
          if (reqId !== state.ghDetailReqId || myPaneSeq !== paneReqSeq) return;
          logBodyEl.innerHTML = `<div style="font-size:12px;color:var(--warn);">${esc(err.message || azuT('gw.terminal.run_job_log_error', '載入 Job Log 失敗'))}</div>`;
        }
      };

      const stepBtns = Array.from(body.querySelectorAll('[data-gh-step-btn]'));
      stepBtns.forEach((btn) => {
        btn.onclick = () => {
          stepBtns.forEach((b) => b.classList.toggle('active', b === btn));
          runViewer.jobId = btn.dataset.ghJobId || '';
          runViewer.jobName = btn.dataset.ghJobName || 'Job';
          runViewer.stepName = btn.dataset.ghStepName || '';
          runViewer.mode = 'step';
          renderRunRightPane();
        };
      });
      body.querySelectorAll('[data-gh-job-full-btn]').forEach((btn) => {
        btn.onclick = () => {
          stepBtns.forEach((b) => b.classList.remove('active'));
          runViewer.jobId = btn.dataset.ghJobId || '';
          runViewer.jobName = btn.dataset.ghJobName || 'Job';
          runViewer.stepName = '';
          runViewer.mode = 'full';
          renderRunRightPane();
        };
      });
      if (modeStepBtn) modeStepBtn.onclick = () => { if (runViewer.stepName) { runViewer.mode = 'step'; renderRunRightPane(); } };
      if (modeFullBtn) modeFullBtn.onclick = () => { if (runViewer.jobId) { runViewer.mode = 'full'; renderRunRightPane(); } };
      if (modeFailBtn) modeFailBtn.onclick = () => { runViewer.mode = 'fail'; renderRunRightPane(); };
      if (copyBtn) copyBtn.onclick = () => { if (runViewer.currentText) copyTextWithToast(runViewer.currentText); };

      const restoreFromSnap = Boolean(silent && prevRunSnap);
      if (restoreFromSnap) {
        const leftPane = body.querySelector('.gw-gh-run-left');
        if (leftPane) leftPane.scrollTop = prevRunSnap.leftScroll || 0;
      }
      const pv = restoreFromSnap ? prevRunSnap.viewer : null;
      let restored = false;
      if (pv && pv.mode === 'fail' && hasFailedSummary) {
        runViewer.mode = 'fail';
        restored = true;
        renderRunRightPane().then(() => { if (logBodyEl) logBodyEl.scrollTop = prevRunSnap.rightScroll || 0; });
      } else if (pv && pv.jobId) {
        if (pv.mode === 'step' && pv.stepName) {
          const matchBtn = stepBtns.find((b) => b.dataset.ghJobId === pv.jobId && b.dataset.ghStepName === pv.stepName);
          if (matchBtn) {
            stepBtns.forEach((b) => b.classList.toggle('active', b === matchBtn));
            runViewer.jobId = pv.jobId;
            runViewer.jobName = pv.jobName || matchBtn.dataset.ghJobName || 'Job';
            runViewer.stepName = pv.stepName;
            runViewer.mode = 'step';
            restored = true;
            renderRunRightPane().then(() => { if (logBodyEl) logBodyEl.scrollTop = prevRunSnap.rightScroll || 0; });
          }
        } else if (pv.mode === 'full') {
          runViewer.jobId = pv.jobId;
          runViewer.jobName = pv.jobName || 'Job';
          runViewer.stepName = '';
          runViewer.mode = 'full';
          restored = true;
          renderRunRightPane().then(() => { if (logBodyEl) logBodyEl.scrollTop = prevRunSnap.rightScroll || 0; });
        }
      }
      if (!restored) {
        const autoStep = stepBtns.find((b) => b.dataset.ghJobId && (b.dataset.ghStepConc === 'failure' || b.dataset.ghStepConc === 'cancelled' || b.dataset.ghStepConc === 'timed_out'))
          || stepBtns.find((b) => b.dataset.ghJobId);
        if (autoStep) {
          autoStep.click();
        } else if (hasFailedSummary) {
          runViewer.mode = 'fail';
          renderRunRightPane();
        }
      }
      state.ghDetailOpenCtx = { kind: 'run', ref: String(d.databaseId || ref), title: title || `Run #${ref}`, extraDate, presetUrl: d.url || presetUrl, status: String(d.status || ''), conclusion: String(d.conclusion || ''), done, sig, runViewer };
      ghRunDetailAutoPoll.sync();
      if (((restoreFromSnap && !prevRunSnap.wasDone && done) || forceRender) && typeof loadGithubOverview === 'function') {
        loadGithubOverview({ silent: true });
      }
    } else if (kind === 'release') {
      badge.textContent = d.isDraft ? 'Draft' : (d.isPrerelease ? 'Prerelease' : 'Published');
      badge.className = 'azu-pill ' + (d.isDraft ? 'warn' : 'ok');
      badge.style.display = '';
      const assets = Array.isArray(d.assets) ? d.assets : [];
      const srcArchives = Array.isArray(d.source_archives) ? d.source_archives : [];
      const assetPills = assets.map(a => {
        const label = `${esc(a.name)} (${Math.max(1, Math.round((a.size || 0) / 1024))} KB)`;
        return a.url
          ? `<a class="azu-pill ok" href="${esc(a.url)}" target="_blank" rel="noopener" style="font-size:11px;text-decoration:none;">${label}</a>`
          : `<span class="azu-pill" style="font-size:11px;">${label}</span>`;
      });
      const srcPills = srcArchives.map(a =>
        `<a class="azu-pill" href="${esc(a.url)}" target="_blank" rel="noopener" style="font-size:11px;text-decoration:none;">${esc(a.name)}</a>`
      );
      const allPills = assetPills.concat(srcPills);
      const emptyMsg = d.isDraft
        ? azuT('gw.terminal.rel_draft_no_archive', '草稿尚未產生 GitHub 原始碼封存，正式發佈後將自動附加 Source code (zip / tar.gz)。')
        : azuT('gw.terminal.rel_no_assets', '無附加資產檔案。');
      const assetsHtml = allPills.length
        ? `<div style="display:flex;flex-wrap:wrap;gap:6px;">${allPills.join('')}</div>`
        : `<div style="font-size:12px;color:var(--muted);">${emptyMsg}</div>`;
      const relTag = String(d.tagName || ref || 'HEAD').trim() || 'HEAD';
      const relTc = d.target_commit || null;
      const relArchiveRef = (relTc && relTc.local_exists && relTc.sha) ? relTc.sha : relTag;
      const relCommitChip = (typeof window.gwRenderCommitChip === 'function' && relTc)
        ? window.gwRenderCommitChip(relTc, { label: azuT('gw.terminal.rel_track_commit', '追蹤 Commit') })
        : '';
      const draftActHtml = d.isDraft
        ? `<div class="azu-row" style="gap:6px;"><button type="button" class="azu-btn small primary" id="gwRelPublishDraftBtn" title="${esc(azuT('gw.terminal.rel_publish_draft_title', '將草稿轉為正式發佈'))}">${esc(azuT('gw.release.publish_confirm_btn', '正式發佈'))}</button><button type="button" class="azu-btn small danger" id="gwRelDeleteBtn" title="${esc(azuT('gw.terminal.rel_delete_draft_title', '刪除草稿 Release'))}"><span data-svg="trash"></span><span>${esc(azuT('gw.terminal.rel_delete_draft_btn', '刪除草稿'))}</span></button></div>`
        : `<div class="azu-row" style="gap:6px;"><button type="button" class="azu-btn small danger" id="gwRelDeleteBtn" title="${esc(azuT('gw.terminal.rel_delete_title', '刪除 Release 與 Tag'))}"><span data-svg="trash"></span><span>${esc(azuT('gw.terminal.rel_delete_btn', '刪除 Release'))}</span></button></div>`;
      let savedRelBody = String(d.body || '');
      const draftSyncHintHtml = (d.isDraft && d.log_release_updates_draft)
        ? `<div id="gwRelDraftSyncHint" class="gw-rel-draft-sync-hint" style="display:none;">${esc(azuT('gw.terminal.rel_draft_sync_hint', '此處直接更新 GitHub Release 內文；此儲存庫已啟用 update_draft，下次同步 logs/ 時將以本地日誌覆寫。'))}</div>`
        : '';
      const relNotesPaneHtml = [
        `<div class="gw-md-head">`,
        `  <div class="azu-row" style="gap:6px;align-items:center;">`,
        `    <div style="font-size:12px;font-weight:600;">Release Notes</div>`,
        `    <span id="gwRelNotesDirtyBadge" class="azu-pill warn" style="display:none;font-size:10.5px;">${esc(azuT('common.shared.unsaved_2', '未儲存'))}</span>`,
        `  </div>`,
        `  <div class="azu-row" style="gap:4px;">`,
        `    <button type="button" class="azu-btn small primary" id="gwRelNotesPrevBtn">${esc(azuT('common.shared.preview', '預覽'))}</button>`,
        `    <button type="button" class="azu-btn small" id="gwRelNotesEditBtn">${esc(azuT('gw.terminal.md_source', '原始碼'))}</button>`,
        `    <button type="button" class="azu-btn small" id="gwRelNotesCopyBtn"><span data-svg="copy"></span><span>${esc(azuT('common.action.copy', '複製'))}</span></button>`,
        `    <button type="button" class="azu-btn small" id="gwRelNotesRevertBtn" style="display:none;">${esc(azuT('common.shared.restore', '還原'))}</button>`,
        `    <button type="button" class="azu-btn small primary" id="gwRelNotesSaveBtn" style="display:none;">${esc(azuT('gw.terminal.rel_save_changes', '儲存變更'))}</button>`,
        `  </div>`,
        `</div>`,
        draftSyncHintHtml,
        `<div id="mdPrev_rel" class="gw-md-preview">${renderMdPreviewHtml(savedRelBody)}</div>`,
        `<textarea id="mdSrc_rel" class="gw-rel-notes-ta" spellcheck="false" placeholder="${esc(azuT('gw.terminal.rel_notes_placeholder', '輸入 Release Notes (Markdown)…'))}"></textarea>`,
      ].join('');
      body.innerHTML = [
        `<div style="flex:0 0 auto;display:flex;flex-direction:column;gap:8px;">`
          + `<div class="azu-row" style="justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;"><div style="font-size:12px;color:var(--muted);" class="mono">Tag: ${esc(relTag)} · Date: ${esc(((d.publishedAt && !String(d.publishedAt).startsWith('0001-') ? d.publishedAt : d.createdAt) || '').slice(0, 10))}</div>${draftActHtml}</div>`
          + relCommitChip
          + `</div>`,
        `<div class="gw-rel-split">`
          + `<div class="gw-rel-pane">${relNotesPaneHtml}</div>`
          + `<div class="gw-rel-pane gw-rel-pane-right">`
            + `<div class="azu-row" style="justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;flex:0 0 auto;">`
              + `<div style="font-size:12px;font-weight:600;">${esc(azuT('gw.terminal.rel_assets_title', '附加資產'))}</div>`
              + `<div class="azu-row" style="gap:6px;">`
                + `<button type="button" class="azu-btn small" id="gwRelArchiveZipBtn">${esc(azuT('gw.terminal.rel_archive_zip_btn', '預覽 git archive (zip)'))}</button>`
                + `<button type="button" class="azu-btn small" id="gwRelArchiveTarBtn">${esc(azuT('gw.terminal.rel_archive_tar_btn', '預覽 git archive (tar.gz)'))}</button>`
              + `</div>`
            + `</div>`
            + `<div style="flex:0 0 auto;">${assetsHtml}</div>`
            + `<div id="gwRelArchiveBox" class="gw-rel-archive-box">`
              + `<div class="gw-rel-archive-empty">${esc(azuT('gw.terminal.rel_archive_empty_hint', '點擊上方「預覽 git archive (zip / tar.gz)」可即時檢視收錄清單與 export-ignore 排除檔案。'))}</div>`
            + `</div>`
          + `</div>`
        + `</div>`,
      ].join('');
      const relTa = $('mdSrc_rel');
      const relPrev = $('mdPrev_rel');
      const relPrevBtn = $('gwRelNotesPrevBtn');
      const relEditBtn = $('gwRelNotesEditBtn');
      const relCopyBtn = $('gwRelNotesCopyBtn');
      const relRevertBtn = $('gwRelNotesRevertBtn');
      const relSaveBtn = $('gwRelNotesSaveBtn');
      const relDirtyBadge = $('gwRelNotesDirtyBadge');
      const relSyncHint = $('gwRelDraftSyncHint');
      if (relTa) relTa.value = savedRelBody;
      const relHlApi = (relTa && typeof window.azuAttachMdHighlighter === 'function')
        ? window.azuAttachMdHighlighter(relTa)
        : null;
      let relSaving = false;
      const isRelNotesDirty = () => Boolean(relTa && relTa.value !== savedRelBody);
      const syncRelNotesDirtyUi = () => {
        const dirty = isRelNotesDirty();
        if (relDirtyBadge) relDirtyBadge.style.display = dirty ? '' : 'none';
        if (relRevertBtn) relRevertBtn.style.display = dirty ? '' : 'none';
        if (relSaveBtn) relSaveBtn.style.display = dirty ? '' : 'none';
      };
      const setRelNotesMode = (mode) => {
        if (relPrevBtn) relPrevBtn.classList.toggle('primary', mode === 'preview');
        if (relEditBtn) relEditBtn.classList.toggle('primary', mode === 'source');
        if (relSyncHint) relSyncHint.style.display = mode === 'source' ? '' : 'none';
        if (mode === 'preview') {
          if (relPrev && relTa) relPrev.innerHTML = renderMdPreviewHtml(relTa.value);
          if (relPrev) relPrev.style.display = '';
          if (relHlApi) relHlApi.setVisible(false);
          else if (relTa) relTa.style.display = 'none';
        } else {
          if (relPrev) relPrev.style.display = 'none';
          if (relHlApi) relHlApi.setVisible(true);
          else if (relTa) relTa.style.display = '';
          if (relTa) relTa.focus();
        }
      };
      setRelNotesMode('preview');
      const saveRelNotes = async () => {
        if (!relTa || relSaving || !isRelNotesDirty()) return;
        relSaving = true;
        if (relSaveBtn) { relSaveBtn.disabled = true; relSaveBtn.textContent = azuT('gw.terminal.rel_saving', '儲存中…'); }
        if (relRevertBtn) relRevertBtn.disabled = true;
        try {
          const nextNotes = relTa.value;
          const r = await api('/api/git-wb/gh-release-edit-notes', { target_dir: tgt, tag: relTag, notes: nextNotes });
          if (r && r.ok) {
            savedRelBody = nextNotes;
            d.body = savedRelBody;
            if (relPrev) relPrev.innerHTML = renderMdPreviewHtml(savedRelBody);
            syncRelNotesDirtyUi();
            toast(azuT('gw.terminal.rel_notes_updated_toast'));
          } else {
            toast((r && r.error) || azuT('gw.terminal.rel_notes_update_failed'), true);
          }
        } catch (err) {
          toast(err.message || azuT('gw.terminal.rel_notes_update_failed'), true);
        } finally {
          relSaving = false;
          if (relSaveBtn) { relSaveBtn.disabled = false; relSaveBtn.textContent = azuT('gw.terminal.rel_save_changes', '儲存變更'); }
          if (relRevertBtn) relRevertBtn.disabled = false;
        }
      };
      if (relPrevBtn) relPrevBtn.onclick = () => setRelNotesMode('preview');
      if (relEditBtn) relEditBtn.onclick = () => setRelNotesMode('source');
      if (relCopyBtn) relCopyBtn.onclick = () => copyTextWithToast(relTa ? relTa.value : savedRelBody);
      if (relRevertBtn) {
        relRevertBtn.onclick = () => {
          if (!relTa) return;
          relTa.value = savedRelBody;
          if (relHlApi) relHlApi.sync();
          if (relPrev) relPrev.innerHTML = renderMdPreviewHtml(savedRelBody);
          syncRelNotesDirtyUi();
          toast(azuT('gw.terminal.rel_notes_reverted_toast'));
        };
      }
      if (relSaveBtn) relSaveBtn.onclick = saveRelNotes;
      if (relTa) {
        relTa.addEventListener('input', syncRelNotesDirtyUi);
        relTa.addEventListener('keydown', (ev) => {
          if ((ev.ctrlKey || ev.metaKey) && String(ev.key || '').toLowerCase() === 's') {
            ev.preventDefault();
            saveRelNotes();
          }
        });
      }
      _ghDetailBeforeClose = async () => {
        if (!isRelNotesDirty()) return true;
        return confirmDialog(
          azuT('gw.terminal.rel_notes_discard_body'),
          { title: azuT('gw.terminal.rel_notes_discard_title'), confirmText: azuT('gw.terminal.rel_notes_discard_btn'), danger: true }
        );
      };
      const runRelArchive = async (fmt) => {
        const box = $('gwRelArchiveBox');
        if (!box) return;
        const zipBtn = $('gwRelArchiveZipBtn');
        const tarBtn = $('gwRelArchiveTarBtn');
        if (zipBtn) zipBtn.classList.toggle('primary', fmt === 'zip');
        if (tarBtn) tarBtn.classList.toggle('primary', fmt === 'tar.gz');
        box.innerHTML = `<div class="gw-rel-archive-empty">${esc(azuT('gw.terminal.rel_archive_scanning', '正在執行 git archive 掃描打包內容…'))}</div>`;
        try {
          const ar = await api('/api/git-wb/archive-preview', { target_dir: tgt, ref: relArchiveRef, format: fmt });
          const incLines = (ar.files_sample || []).map(f => `${f.path} (${Math.max(1, Math.round((f.bytes || 0) / 1024))} KB)`);
          const excLines = Array.isArray(ar.excluded_sample) ? ar.excluded_sample.slice() : [];
          let activeCat = 'included';
          box.innerHTML = `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;flex:0 0 auto;">`
            + `<button type="button" class="azu-pill ok gw-archive-pill-btn active" data-arch-cat="included" title="${esc(azuT('gw.terminal.rel_archive_included_title', '切換檢視收錄檔案清單'))}">${esc(azuT('gw.terminal.rel_archive_included_pill', { count: ar.total_files || 0 }, '收錄 {count} 檔'))}</button>`
            + `<button type="button" class="azu-pill warn gw-archive-pill-btn" data-arch-cat="excluded" title="${esc(azuT('gw.terminal.rel_archive_excluded_title', '切換檢視被 export-ignore 排除的檔案'))}">${esc(azuT('gw.terminal.rel_archive_excluded_pill', { count: ar.excluded_count || 0 }, 'export-ignore 排除 {count} 檔'))}</button>`
            + `<span class="azu-pill" style="font-size:11px;">${esc(azuT('gw.terminal.rel_archive_size_pill', { kb: Math.max(1, Math.round((ar.archive_bytes || 0) / 1024)) }, '壓縮大小 {kb} KB'))}</span>`
            + `</div>`
            + `<div class="azu-row" style="gap:6px;align-items:center;flex:0 0 auto;">`
              + `<input id="gwRelArchiveFilter" class="azu-input mono" style="flex:1;min-width:140px;font-size:11.5px;padding:4px 8px;" placeholder="${esc(azuT('gw.terminal.rel_archive_filter_placeholder', '篩選檔案路徑…'))}" autocomplete="off" />`
              + `<span id="gwRelArchiveCount" class="mono" style="font-size:11px;color:var(--muted);white-space:nowrap;"></span>`
            + `</div>`
            + `<div class="mono" style="font-size:11px;color:var(--muted);flex:0 0 auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(ar.command || '')}">${esc(ar.command || '')}</div>`
            + `<pre id="gwRelArchivePre" class="gw-detail-pre"></pre>`;
          const preEl = $('gwRelArchivePre');
          const fltInp = $('gwRelArchiveFilter');
          const cntEl = $('gwRelArchiveCount');
          const renderArchList = () => {
            const srcLines = activeCat === 'excluded' ? excLines : incLines;
            const totalCount = activeCat === 'excluded' ? (ar.excluded_count || srcLines.length) : (ar.total_files || srcLines.length);
            const q = String((fltInp && fltInp.value) || '').trim().toLowerCase();
            const shown = q ? srcLines.filter(ln => ln.toLowerCase().includes(q)) : srcLines;
            if (cntEl) cntEl.textContent = q ? `${shown.length} / ${totalCount}` : azuT('gw.terminal.rel_archive_count', { count: totalCount }, '{count} 檔');
            if (preEl) {
              const emptyTxt = q ? azuT('gw.terminal.rel_archive_filter_empty', '(查無符合篩選條件的檔案)') : (activeCat === 'excluded' ? azuT('gw.terminal.rel_archive_no_excluded', '(無被 export-ignore 排除的追蹤檔案)') : azuT('gw.terminal.rel_archive_no_included', '(無收錄檔案)'));
              preEl.textContent = shown.length ? shown.join('\n') : emptyTxt;
            }
          };
          box.querySelectorAll('[data-arch-cat]').forEach(btn => {
            btn.onclick = () => {
              activeCat = btn.dataset.archCat || 'included';
              box.querySelectorAll('[data-arch-cat]').forEach(b => b.classList.toggle('active', b === btn));
              renderArchList();
            };
          });
          if (fltInp) fltInp.oninput = renderArchList;
          renderArchList();
        } catch (err) {
          box.innerHTML = `<div class="gw-rel-archive-empty" style="color:var(--danger);">${esc(err.message || azuT('gw.terminal.rel_archive_failed', 'git archive 預覽失敗'))}</div>`;
        }
      };
      if ($('gwRelArchiveZipBtn')) $('gwRelArchiveZipBtn').onclick = () => runRelArchive('zip');
      if ($('gwRelArchiveTarBtn')) $('gwRelArchiveTarBtn').onclick = () => runRelArchive('tar.gz');
      const pubDraftBtn = $('gwRelPublishDraftBtn');
      if (pubDraftBtn && d.isDraft) {
        pubDraftBtn.onclick = async () => {
          if (isRelNotesDirty()) {
            const ok = await confirmDialog(
              azuT('gw.terminal.rel_notes_publish_dirty_body'),
              { title: azuT('gw.terminal.rel_notes_publish_dirty_title'), confirmText: azuT('gw.terminal.rel_notes_publish_dirty_btn'), danger: true }
            );
            if (!ok) return;
          }
          if (typeof window.gwPublishDraftRelease === 'function') {
            await window.gwPublishDraftRelease(relTag, pubDraftBtn, () => {
              _ghDetailBeforeClose = null;
              state.ghDetailCache.delete(cacheKey);
              openGhItemDetail('release', relTag, title || `Release ${relTag}`, extraDate, presetUrl, { forceRefresh: true });
            });
          }
        };
      }
      const delRelBtn = $('gwRelDeleteBtn');
      if (delRelBtn) {
        delRelBtn.onclick = async () => {
          if (typeof window.gwDeleteRelease === 'function') {
            await window.gwDeleteRelease(relTag, delRelBtn, {
              isDraft: Boolean(d.isDraft),
              onDeleted: () => {
                state.ghDetailCache.delete(cacheKey);
                closeGhDetailModal(true);
              },
            });
          }
        };
      }
      if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(body, { returnLabel: `Release ${relTag}`, reopen: () => bd.classList.add('open') });
      state.ghDetailOpenCtx = { kind: 'release', ref: relTag, title: title || `Release ${relTag}`, extraDate, presetUrl, isDraft: Boolean(d.isDraft), isDirty: isRelNotesDirty };
      if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(body);
    } else if (kind === 'pr') {
      badge.textContent = d.isDraft ? 'Draft' : (d.state || 'OPEN');
      badge.className = 'azu-pill ' + (d.isDraft ? 'warn' : 'ok');
      badge.style.display = '';
      const checks = Array.isArray(d.statusCheckRollup) ? d.statusCheckRollup : [];
      const checksHtml = checks.length
        ? `<div style="display:flex;flex-wrap:wrap;gap:6px;">` + checks.map(c => {
            const info = classifyPrCheck(c);
            return `<span class="azu-pill ${info.cls}" style="font-size:11px;">${esc(info.name)} (${esc(info.label)})</span>`;
          }).join('') + `</div>`
        : '';
      body.innerHTML = [
        `<div style="font-size:12px;color:var(--muted);" class="mono">${esc(d.headRefName || '')} → ${esc(d.baseRefName || '')} · +${esc(d.additions || 0)} / -${esc(d.deletions || 0)} (${esc(d.changedFiles || 0)} files)</div>`,
        (typeof window.gwRenderCommitChip === 'function' ? window.gwRenderCommitChip(d.target_commit || (d.headRefOid ? { ref: d.headRefName || '', sha: d.headRefOid, short: String(d.headRefOid).slice(0, 7), is_branch: Boolean(d.headRefName), local_exists: true } : null), { label: 'Head Commit' }) : ''),
        checksHtml ? `<div style="font-size:12px;font-weight:600;">CI Checks</div>${checksHtml}` : '',
        buildMdDetailHtml(azuT('gw.terminal.pr_desc_title', 'PR 說明'), d.body || '', 'pr'),
      ].join('');
      wireMdDetailControls(body, { pr: d.body || '' });
      state.ghDetailOpenCtx = { kind: 'pr', ref: String(d.number || ref), title: title || `PR #${d.number || ref}`, extraDate, presetUrl: d.url || presetUrl, state: String(d.state || ''), isDraft: Boolean(d.isDraft), checksSig: _prChecksSig(d.statusCheckRollup) };
      if (typeof window.gwBindCommitChips === 'function') window.gwBindCommitChips(body, { returnLabel: `PR #${d.number || ref}`, reopen: () => bd.classList.add('open') });
      if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(body);
    } else if (kind === 'secret') {
      const used = Array.isArray(d.used_in) ? d.used_in : [];
      body.innerHTML = [
        `<div style="font-size:12px;color:var(--muted);" class="mono">Secret: ${esc(d.name || ref)}${extraDate ? ' · Updated: ' + esc(extraDate) : ''}</div>`,
        `<div style="font-size:12px;font-weight:600;">${esc(azuT('gw.terminal.secret_wf_refs_title', '引用此 Secret 的 Workflow 檔案'))}</div>`,
        used.length
          ? `<div style="display:flex;flex-wrap:wrap;gap:6px;">${used.map(u => `<code class="azu-pill ok" style="font-size:11px;">${esc(u)}</code>`).join('')}</div>`
          : `<div style="font-size:12px;color:var(--muted);">${esc(azuT('gw.terminal.secret_wf_refs_none', '目前本機 .github/workflows/ 中未偵測到直接引用。'))}</div>`,
        `<div style="font-size:11.5px;color:var(--muted);">${esc(azuT('gw.terminal.secret_security_hint', '基於 GitHub 安全機制，已寫入的 Secret 僅可覆寫或查詢名稱，無法讀取明文值。'))}</div>`,
      ].join('');
    }
  } catch (err) {
    if (reqId !== state.ghDetailReqId) return;
    if (silent) throw err;
    body.innerHTML = `<div style="padding:12px;color:var(--err);font-size:12.5px;">${esc(err.message || azuT('gw.terminal.detail_load_failed', '載入細項失敗'))}</div>`;
  }
}


if ($('termNewBtn')) $('termNewBtn').onclick = () => createTermSession();
if ($('termSbAddBtn')) $('termSbAddBtn').onclick = () => createTermSession();
renderTermSidebar();

window.gwSyncOpenGhDetailModal = function gwSyncOpenGhDetailModal(overview) {
  const ctx = state.ghDetailOpenCtx;
  const bd = $('ghDetailBackdrop');
  if (!ctx || !bd || !bd.classList.contains('open')) return;
  if (typeof ctx.isDirty === 'function' && ctx.isDirty()) return;
  const ov = overview || {};
  if (ctx.kind === 'release') {
    const list = Array.isArray(ov.releases) ? ov.releases : [];
    const match = list.find((r) => String((r && r.tagName) || '').trim() === String(ctx.ref || '').trim());
    if (match && Boolean(match.isDraft) !== Boolean(ctx.isDraft)) {
      openGhItemDetail('release', ctx.ref, ctx.title, ctx.extraDate || '', match.url || ctx.presetUrl || '', { forceRefresh: true });
    }
  } else if (ctx.kind === 'run') {
    const list = Array.isArray(ov.runs) ? ov.runs : [];
    const match = list.find((r) => String((r && r.databaseId) || '').trim() === String(ctx.ref || '').trim());
    if (match && (!_isGhRunDetailDone(match) || String(match.status || '') !== String(ctx.status || '') || String(match.conclusion || '') !== String(ctx.conclusion || ''))) {
      openGhItemDetail('run', ctx.ref, ctx.title, ctx.extraDate || '', match.url || ctx.presetUrl || '', { forceRefresh: true, silent: true }).catch(() => {});
    }
  } else if (ctx.kind === 'pr') {
    const list = Array.isArray(ov.prs) ? ov.prs : [];
    const match = list.find((p) => String((p && p.number) || '').trim() === String(ctx.ref || '').trim());
    const sig = (rollup) => (Array.isArray(rollup) ? rollup : []).map((c) => `${c.name || c.context || ''}:${c.status || ''}:${c.conclusion || c.state || ''}`).join('|');
    const changed = (!match && String(ctx.state || '').toUpperCase() === 'OPEN')
      || (match && (Boolean(match.isDraft) !== Boolean(ctx.isDraft) || sig(match.statusCheckRollup) !== String(ctx.checksSig || '')));
    if (changed) {
      openGhItemDetail('pr', ctx.ref, ctx.title, ctx.extraDate || '', (match && match.url) || ctx.presetUrl || '', { forceRefresh: true });
    }
  }
};
