// Git Workbench — GitHub overview, Actions, PRs, Quick PR wizard, Releases & Secrets
function _isInHubFrame() {
  try { return Boolean(window.parent && window.parent !== window); } catch { return false; }
}
function _openStandaloneGhModal(onRefresh) {
  if (typeof window.gwOpenGhSetupModal === 'function') {
    window.gwOpenGhSetupModal({ onAfterDone: onRefresh });
    return;
  }
  if (typeof switchTab === 'function') switchTab('github');
}
window.gwClearGhCaches = function gwClearGhCaches() {
  if (state.ghDetailCache) state.ghDetailCache.clear();
  if (state.ghJobLogCache) state.ghJobLogCache.clear();
  if (state.ghJobLogInflight) state.ghJobLogInflight.clear();
};
let _ghOverviewInFlight = false;
let _ghOverviewQueued = false;
let _ghOverviewPromise = null;
async function loadGithubOverview(opts) {
  const silent = Boolean(opts && opts.silent);
  if (_ghOverviewInFlight) {
    if (!silent) {
      window.gwClearGhCaches();
      _ghOverviewQueued = true;
      if (_ghOverviewPromise) {
        try { await _ghOverviewPromise; } catch (_) {}
      }
    }
    return;
  }
  _ghOverviewInFlight = true;
  let _resolveOverview = null;
  _ghOverviewPromise = new Promise((r) => { _resolveOverview = r; });
  const prevRunScroll = $('ghRunList') ? $('ghRunList').scrollTop : 0;
  const prevSideScroll = $('ghRunWfSidebar') ? $('ghRunWfSidebar').scrollTop : 0;
  window.gwClearGhCaches();
  state.ghLoaded = true;
  if (!silent) {
    $('ghAuthBadge').textContent = azuT('common.status.loading', '載入中…');
    $('ghAuthBadge').className = 'azu-pill';
  }
  try {
    const r = await api('/api/git-wb/gh-overview', { target_dir: $('targetDir').value.trim() });
    if (!r.gh_available) {
      $('ghAuthBadge').textContent = azuT('gw.github.gh_not_installed', '未安裝 gh CLI');
      $('ghAuthBadge').className = 'azu-pill warn';
      if ($('gwTopGhBadge')) $('gwTopGhBadge').style.display = 'none';
      $('ghSetupGuideBtn').classList.add('gw-btn-guide-alert');
      $('ghAccountSel').style.display = 'none';
      $('ghSwitchAccBtn').style.display = 'none';
      $('ghLogoutBtn').style.display = 'none';
      state.ghStatus = { installed: false, auth: false };
      state.ghData = null;
      resetGhActionsUi();
      if (!silent) toast(azuT('gw.github.gh_not_installed_toast', '尚未安裝 GitHub CLI（gh），請點上方高亮的「安裝與登入引導」完成安裝與登入。'), true);
      const tip = `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.gh_not_installed_tip', '請先安裝 GitHub CLI（gh）並執行 gh auth login（可點上方「安裝與登入引導」一鍵操作）。'))}</div>`;
      $('ghPrList').innerHTML = tip;
      $('ghRunList').innerHTML = tip;
      $('ghRelList').innerHTML = tip;
      $('ghSecList').innerHTML = tip;
      return;
    }
    if (!r.authenticated) {
      $('ghAuthBadge').textContent = azuT('gw.github.gh_not_logged_in', '尚未登入 GitHub');
      $('ghAuthBadge').className = 'azu-pill warn';
      if ($('gwTopGhBadge')) $('gwTopGhBadge').style.display = 'none';
      $('ghSetupGuideBtn').classList.add('gw-btn-guide-alert');
      $('ghAccountSel').style.display = 'none';
      $('ghSwitchAccBtn').style.display = 'none';
      $('ghLogoutBtn').style.display = 'none';
      state.ghStatus = { installed: true, auth: false };
      state.ghData = null;
      resetGhActionsUi();
      if (!silent) toast(azuT('gw.github.gh_not_logged_in_toast', '尚未登入 GitHub CLI，請點上方高亮的「安裝與登入引導」開啟瀏覽器授權登入。'), true);
      const tip = `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.gh_not_logged_in_tip', '尚未授權登入，可點上方「安裝與登入引導」直接開啟網頁登入視窗。'))}</div>`;
      $('ghPrList').innerHTML = tip;
      $('ghRunList').innerHTML = tip;
      $('ghRelList').innerHTML = tip;
      $('ghSecList').innerHTML = tip;
      return;
    }
    $('ghSetupGuideBtn').classList.remove('gw-btn-guide-alert');
    state.ghStatus = { installed: true, auth: true, user: r.active_user || '' };
    state.ghData = r;
    if (typeof window.gwRefreshCommitBadges === 'function') window.gwRefreshCommitBadges();
    if (_isInHubFrame()) {
      $('ghAuthBadge').textContent = azuT('gw.github.gh_connected', 'gh CLI 已連線');
      $('ghAuthBadge').style.display = 'inline-flex';
      $('ghAuthBadge').className = 'azu-pill ok';
      if ($('gwTopGhBadge')) $('gwTopGhBadge').style.display = 'none';
      $('ghLogoutBtn').style.display = 'none';
      $('ghAccountSel').style.display = 'none';
      $('ghSwitchAccBtn').style.display = 'none';
    } else {
      const _avHtml = (typeof window.azuRenderGhAvatar === 'function' && r.active_user) ? window.azuRenderGhAvatar(r.active_user, 18) : '';
      $('ghAuthBadge').innerHTML = _avHtml + '<span>' + esc(azuT('gw.github.gh_signed_in_as', { user: r.active_user || 'GitHub' }, '已登入 · {user}')) + '</span>';
      $('ghAuthBadge').style.display = 'inline-flex';
      $('ghAuthBadge').style.alignItems = 'center';
      $('ghAuthBadge').style.gap = '5px';
      $('ghAuthBadge').className = 'azu-pill ok';
      const _topGh = $('gwTopGhBadge');
      if (_topGh && r.active_user) {
        _topGh.innerHTML = typeof window.azuRenderGhUserBadge === 'function' ? window.azuRenderGhUserBadge(r.active_user, 18) : ('@' + esc(r.active_user));
        _topGh.style.display = 'inline-flex';
        _topGh.onclick = () => _openStandaloneGhModal(() => loadGithubOverview());
      }
      $('ghLogoutBtn').style.display = '';
      const accs = r.accounts || [];
      if (accs.length > 1) {
        $('ghAccountSel').innerHTML = accs.map(a => `<option value="${esc(a.user)}"${a.active ? ' selected' : ''}>${esc(a.user)}</option>`).join('');
        $('ghAccountSel').style.display = '';
        $('ghSwitchAccBtn').style.display = '';
      } else {
        $('ghAccountSel').style.display = 'none';
        $('ghSwitchAccBtn').style.display = 'none';
      }
    }

    const prs = r.prs || [];
    $('ghPrList').innerHTML = prs.length ? prs.map(pr => {
      const chk = summarizePrChecks(pr.statusCheckRollup);
      const dirText = [pr.headRefName || '', '→', pr.baseRefName || ''].join(' ');
      return `
      <div class="gw-row clickable" data-gh-detail-kind="pr" data-gh-detail-ref="${esc(pr.number)}" data-gh-detail-title="#${esc(pr.number)} ${esc(pr.title)}" data-gh-detail-url="${esc(pr.url || '')}">
        <div style="min-width:0;flex:1;">
          <div style="font-size:12.5px;font-weight:600;display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
            <span>#${esc(pr.number)} ${esc(pr.title)}</span>
            ${pr.isDraft ? '<span class="azu-pill warn" style="font-size:10px;">Draft</span>' : ''}
            ${chk.html}
          </div>
          <div class="mono" style="font-size:11px;color:var(--muted);">${esc(dirText)}</div>
        </div>
        <div class="azu-row" style="gap:4px;flex-shrink:0;" onclick="event.stopPropagation()">
          <select class="azu-select mono" data-gh-pr-method="${esc(pr.number)}" style="width:auto;padding:2px 5px;font-size:11px;" title="${esc(azuT('gw.github.pr_merge_method_title', '合併方式'))}">
            <option value="merge">Merge</option>
            <option value="squash">Squash</option>
            <option value="rebase">Rebase</option>
          </select>
          <button type="button" class="azu-btn small primary" data-gh-pr-merge="${esc(pr.number)}" data-gh-pr-dir="${esc(dirText)}">${esc(azuT('gw.github.pr_merge_btn', '合併 PR'))}</button>
          <button type="button" class="azu-btn small danger" data-gh-pr-close="${esc(pr.number)}" title="${esc(azuT('gw.github.pr_close_title', '關閉此 PR'))}">${esc(azuT('common.action.close', '關閉'))}</button>
        </div>
      </div>
    `;
    }).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.pr_empty', '目前沒有開啟中的 PR。'))}</div>`;
    $('ghPrList').querySelectorAll('[data-gh-pr-merge]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const num = btn.dataset.ghPrMerge;
        const dir = btn.dataset.ghPrDir || '';
        const mSel = $('ghPrList').querySelector(`[data-gh-pr-method="${CSS.escape(num)}"]`);
        const method = mSel ? mSel.value : 'merge';
        const dirSuffix = dir ? (' (' + dir + ')') : '';
        const ok = await confirmDialog(azuT('gw.pr.merge_confirm_body', { method: method.toUpperCase(), num, dir: dirSuffix }), { title: azuT('gw.pr.merge_confirm_title'), confirmText: azuT('gw.pr.merge_confirm_btn'), cancelText: azuT('common.action.cancel'), danger: true, confirmKey: 'git_wb.merge_pr', allowDontAsk: true });
        if (!ok) return;
        await withBtnBusy(btn, azuT('gw.github.busy_merging', '合併中…'), async () => {
          toast(azuT('gw.pr.merging_toast', { num }));
          try {
            await api('/api/git-wb/gh-pr-merge', { target_dir: $('targetDir').value.trim(), number: num, method });
          window.gwClearGhCaches();
            toast(azuT('gw.pr.merged_toast', { num, dir: dirSuffix }));
            await loadGithubOverview();
            if (typeof window.gwEnsureFreshState === 'function') window.gwEnsureFreshState({ force: true });
          } catch (err) { toast(err.message || azuT('gw.pr.merge_failed'), true); }
        });
      };
    });
    $('ghPrList').querySelectorAll('[data-gh-pr-close]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const num = btn.dataset.ghPrClose;
        const ok = await confirmDialog(azuT('gw.pr.close_confirm_body', { num }), { title: azuT('gw.pr.close_confirm_title'), confirmText: azuT('gw.pr.close_confirm_btn'), cancelText: azuT('common.action.cancel'), danger: true, confirmKey: 'git_wb.close_pr', allowDontAsk: true });
        if (!ok) return;
        await withBtnBusy(btn, azuT('gw.github.busy_closing', '關閉中…'), async () => {
          toast(azuT('gw.pr.closing_toast', { num }));
          try {
            await api('/api/git-wb/gh-pr-close', { target_dir: $('targetDir').value.trim(), number: num });
          window.gwClearGhCaches();
            toast(azuT('gw.pr.closed_toast', { num }));
            await loadGithubOverview();
          } catch (err) { toast(err.message || azuT('gw.pr.close_failed'), true); }
        });
      };
    });

    const wfs = r.workflows || [];
    const wfFilter = $('ghRunWfFilter');
    if (wfFilter) {
      const prevWf = wfFilter.value;
      wfFilter.innerHTML = `<option value="">${esc(azuT('gw.github.all_workflows', '全部 Workflow'))}</option>` + wfs.map(wf => {
        const disabledTag = (wf.state && wf.state !== 'active') ? azuT('gw.github.wf_disabled_tag', ' [已停用]') : '';
        return `<option value="${esc(_ghWfKey(wf))}" data-wf-name="${esc(wf.name || '')}">${esc((wf.name || wf.file || '') + disabledTag)}</option>`;
      }).join('');
      if (prevWf && Array.from(wfFilter.options).some(o => o.value === prevWf)) wfFilter.value = prevWf;
    }
    const dispatchable = wfs.filter(wf => wf.has_dispatch);
    const dispOpenBtn = $('ghWfDispatchOpenBtn');
    if (dispOpenBtn) dispOpenBtn.style.display = dispatchable.length ? '' : 'none';
    if (!dispatchable.length && $('ghWfDispatchBox')) $('ghWfDispatchBox').style.display = 'none';
    const dispSel = $('ghWfDispSel');
    if (dispSel) {
      const prevD = dispSel.value;
      dispSel.innerHTML = dispatchable.map(wf => `<option value="${esc(_ghWfKey(wf))}">${esc(wf.name || wf.file || '')}</option>`).join('');
      if (prevD && Array.from(dispSel.options).some(o => o.value === prevD)) dispSel.value = prevD;
    }
    const dispRef = $('ghWfDispRef');
    if (dispRef) {
      const curBr = (state.data && state.data.branch && state.data.branch !== '-') ? state.data.branch : '';
      const brs = ((state.data && state.data.branches) || []).map(b => b.name).filter(Boolean);
      if (curBr && !brs.includes(curBr)) brs.unshift(curBr);
      if (!brs.length) brs.push('main');
      const prevRef = dispRef.value;
      dispRef.innerHTML = brs.map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join('');
      if (prevRef && brs.includes(prevRef)) dispRef.value = prevRef;
      else if (curBr) dispRef.value = curBr;
    }
    renderGhWfSidebar();
    renderGhWfDispatchInputs();
    syncGhWfToggleBtn();
    renderGhRuns();

    const rels = r.releases || [];
    $('ghRelList').innerHTML = rels.length ? rels.map(rel => `
      <div class="gw-row clickable" data-gh-detail-kind="release" data-gh-detail-ref="${esc(rel.tagName)}" data-gh-detail-title="Release ${esc(rel.tagName)}" data-gh-detail-url="${esc(rel.url || '')}">
        <div style="min-width:0;flex:1;"><strong class="mono" style="font-size:12px;">${esc(rel.tagName)}</strong> ${rel.isDraft ? '<span class="azu-pill warn" style="font-size:10px;">Draft</span>' : ''} <span style="font-size:12px;color:var(--muted);">${esc(rel.name || '')}</span></div>
        <div class="azu-row" style="gap:6px;flex-shrink:0;">
          ${rel.isDraft ? `<button type="button" class="azu-btn small primary" data-gh-rel-publish="${esc(rel.tagName)}">${esc(azuT('gw.release.publish_confirm_btn', '正式發佈'))}</button><button type="button" class="azu-btn small danger" data-gh-rel-delete="${esc(rel.tagName)}" data-gh-rel-draft="1" data-i18n-title="gw.release.delete_draft_btn" title="${esc(azuT('gw.release.delete_draft_btn', '刪除草稿 Release'))}" aria-label="${esc(azuT('gw.release.delete_draft_btn', '刪除草稿 Release'))}"><span data-svg="trash"></span></button>` : `<button type="button" class="azu-btn small danger" data-gh-rel-delete="${esc(rel.tagName)}" data-gh-rel-draft="0" data-i18n-title="gw.release.delete_btn" title="${esc(azuT('gw.release.delete_btn', '刪除 Release 與 Tag'))}" aria-label="${esc(azuT('gw.release.delete_btn', '刪除 Release 與 Tag'))}"><span data-svg="trash"></span></button>`}
          <span class="mono" style="font-size:11px;color:var(--muted);">${esc(((rel.publishedAt && !String(rel.publishedAt).startsWith('0001-') ? rel.publishedAt : rel.createdAt) || '').slice(0, 10))}</span>
        </div>
      </div>
    `).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.release_empty', '尚無 Release 紀錄。'))}</div>`;
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs($('ghRelList'));
    window.gwPublishDraftRelease = async (tag, btn, onPublished) => {
      const ok = await confirmDialog(azuT('gw.release.publish_confirm_body', { tag }), { title: azuT('gw.release.publish_confirm_title'), confirmText: azuT('gw.release.publish_confirm_btn'), cancelText: azuT('common.action.cancel'), danger: true });
      if (!ok) return false;
      let published = false;
      await withBtnBusy(btn, '', async () => {
        try {
          await api('/api/git-wb/gh-release-publish', { target_dir: $('targetDir').value.trim(), tag });
          toast(azuT('gw.release.published_toast', { tag }));
          published = true;
          window.gwClearGhCaches();
          await loadGithubOverview();
          if (typeof onPublished === 'function') onPublished();
        } catch (err) { toast(err.message || azuT('gw.release.publish_failed'), true); }
      });
      return published;
    };
    $('ghRelList').querySelectorAll('[data-gh-rel-publish]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        await window.gwPublishDraftRelease(btn.dataset.ghRelPublish, btn);
      };
    });
    window.gwDeleteRelease = async (tag, btn, opts = {}) => {
      const isDraft = Boolean(opts && opts.isDraft);
      const onDeleted = opts && typeof opts.onDeleted === 'function' ? opts.onDeleted : null;
      let cleanupTag = false;
      let deleteLocalTag = false;
      const msg = azuT(isDraft ? 'gw.release.delete_draft_confirm_body' : 'gw.release.delete_confirm_body', { tag });
      const ok = await confirmDialog(msg, {
        title: azuT(isDraft ? 'gw.release.delete_draft_confirm_title' : 'gw.release.delete_confirm_title'),
        confirmText: azuT(isDraft ? 'gw.release.delete_draft_confirm_btn' : 'gw.release.delete_confirm_btn'),
        cancelText: azuT('common.action.cancel'),
        danger: true,
        checkboxes: [
          {
            label: azuT('gw.release.delete_remote_tag_opt'),
            checked: false,
            onChange: (checked) => { cleanupTag = Boolean(checked); },
          },
          {
            label: azuT('gw.release.delete_local_tag_opt'),
            checked: false,
            onChange: (checked) => { deleteLocalTag = Boolean(checked); },
          },
        ],
      });
      if (!ok) return false;
      let deleted = false;
      await withBtnBusy(btn, '', async () => {
        try {
          const res = await api('/api/git-wb/gh-release-delete', {
            target_dir: $('targetDir').value.trim(),
            tag,
            cleanup_tag: cleanupTag,
            delete_local_tag: deleteLocalTag,
          });
          const localDeleted = Boolean(res && res.local_tag_deleted);
          const toastKey = isDraft
            ? (cleanupTag && localDeleted ? 'gw.release.deleted_draft_with_all_tags'
              : (cleanupTag ? 'gw.release.deleted_draft_with_remote_tag'
                : (localDeleted ? 'gw.release.deleted_draft_with_local_tag' : 'gw.release.deleted_draft_toast')))
            : (cleanupTag && localDeleted ? 'gw.release.deleted_with_all_tags'
              : (cleanupTag ? 'gw.release.deleted_with_remote_tag'
                : (localDeleted ? 'gw.release.deleted_with_local_tag' : 'gw.release.deleted_toast')));
          toast(azuT(toastKey, { tag }));
          if (res && res.local_tag_error) {
            toast(azuT('gw.release.local_tag_delete_failed', { error: res.local_tag_error }), true);
          }
          deleted = true;
          window.gwClearGhCaches();
          if (typeof onDeleted === 'function') onDeleted();
          await loadGithubOverview();
          if ((cleanupTag || deleteLocalTag) && typeof loadTagRemoteStatus === 'function') {
            loadTagRemoteStatus();
          }
          if (deleteLocalTag && typeof inspectRepo === 'function') {
            inspectRepo();
          }
        } catch (err) { toast(err.message || azuT(isDraft ? 'gw.release.delete_draft_failed' : 'gw.release.delete_failed'), true); }
      });
      return deleted;
    };
    window.gwDeleteDraftRelease = (tag, btn, onDeleted) => window.gwDeleteRelease(tag, btn, { isDraft: true, onDeleted });
    $('ghRelList').querySelectorAll('[data-gh-rel-delete]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        await window.gwDeleteRelease(btn.dataset.ghRelDelete, btn, { isDraft: btn.dataset.ghRelDraft === '1' });
      };
    });

    const secs = r.secrets || [];
    if (typeof loadGithubExtPanels === 'function') loadGithubExtPanels();
        $('ghSecList').innerHTML = secs.length ? secs.map(sc => `
      <div class="gw-row clickable" data-gh-detail-kind="secret" data-gh-detail-ref="${esc(sc.name)}" data-gh-detail-title="Secret: ${esc(sc.name)}" data-gh-detail-extra="${esc((sc.updatedAt || '').slice(0, 10))}" data-gh-detail-url="${esc(sc.url || '')}">
        <strong class="mono" style="font-size:12px;flex:1;">${esc(sc.name)}</strong>
        <div class="azu-row" style="gap:6px;flex-shrink:0;">
          <span class="mono" style="font-size:11px;color:var(--muted);">${esc((sc.updatedAt || '').slice(0, 10))}</span>
          <button type="button" class="azu-btn small danger" data-gh-sec-del="${esc(sc.name)}" data-i18n-title="gw.secret.delete_btn" title="${esc(azuT('gw.secret.delete_btn'))}" aria-label="${esc(azuT('gw.secret.delete_btn'))}"><span data-svg="trash"></span></button>
        </div>
      </div>
    `).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.secret_empty', '尚無 Repository Secrets。'))}</div>`;
    if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs($('ghSecList'));
    $('ghSecList').querySelectorAll('[data-gh-sec-del]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const nm = btn.dataset.ghSecDel;
        const ok = await confirmDialog(azuT('gw.secret.delete_confirm_body', { name: nm }), { title: azuT('gw.secret.delete_confirm_title'), confirmText: azuT('common.action.delete_permanent'), cancelText: azuT('common.action.cancel'), danger: true });
        if (!ok) return;
        await withBtnBusy(btn, '', async () => {
          try {
            await api('/api/git-wb/gh-secret-delete', { target_dir: $('targetDir').value.trim(), name: nm });
          window.gwClearGhCaches();
            toast(azuT('gw.secret.deleted_toast', { name: nm }));
            await loadGithubOverview();
          } catch (err) { toast(err.message || azuT('gw.secret.delete_failed'), true); }
        });
      };
    });

    ['ghPrList', 'ghRelList', 'ghSecList'].forEach(lid => {
      $(lid).querySelectorAll('[data-gh-detail-kind]').forEach(row => {
        row.onclick = () => openGhItemDetail(row.dataset.ghDetailKind, row.dataset.ghDetailRef, row.dataset.ghDetailTitle, row.dataset.ghDetailExtra || '', row.dataset.ghDetailUrl || '');
      });
    });
    if (silent) {
      if ($('ghRunList')) $('ghRunList').scrollTop = prevRunScroll;
      if ($('ghRunWfSidebar')) $('ghRunWfSidebar').scrollTop = prevSideScroll;
    }
    if (typeof window.gwSyncOpenGhDetailModal === 'function') window.gwSyncOpenGhDetailModal(r);
    if (typeof ghCiAutoPoll !== 'undefined') ghCiAutoPoll.noteSuccess();
  } catch (err) {
    if (!silent) {
      $('ghAuthBadge').textContent = azuT('common.shared.failed_to_load_2', '載入失敗');
      $('ghAuthBadge').className = 'azu-pill warn';
      toast(err.message || azuT('gw.repo.overview_load_failed'), true);
    } else if (typeof ghCiAutoPoll !== 'undefined') {
      ghCiAutoPoll.noteError();
    }
  } finally {
    _ghOverviewInFlight = false;
    if (_ghOverviewQueued) {
      _ghOverviewQueued = false;
      try { await loadGithubOverview(); } catch (_) {}
    }
    if (typeof _resolveOverview === 'function') _resolveOverview();
    _ghOverviewPromise = null;
  }
}

function _ghWfKey(wf) {
  return (wf && (wf.file || wf.name || String(wf.id || ''))) || '';
}
function _findGhWf(val) {
  const wfs = (state.ghData && state.ghData.workflows) || [];
  return wfs.find(w => _ghWfKey(w) === val) || null;
}
function _isGhRunDone(run) {
  const st = String((run && run.status) || '').toLowerCase();
  const conc = String((run && run.conclusion) || '').toLowerCase();
  return st === 'completed' || Boolean(conc);
}
const ghCiAutoPoll = (() => {
  let timer = null;
  let paused = false;
  let boostUntil = 0;
  let tickCount = 0;
  let failCount = 0;
  const INTERVAL_MS = 15000;
  const MAX_TICKS = 60;
  const MAX_FAILS = 4;
  const clear = () => { if (timer) { clearInterval(timer); timer = null; } };
  const hasRunning = () => ((state.ghData && state.ghData.runs) || []).some(run => !_isGhRunDone(run));
  const isVisible = () => !document.hidden && state.activeTab === 'github';
  const sync = () => {
    const btn = $('ghCiAutoBtn');
    const authed = Boolean(state.ghData && state.ghData.authenticated);
    const shouldTrack = authed && (hasRunning() || Date.now() < boostUntil);
    if (!shouldTrack) {
      clear();
      paused = false;
      tickCount = 0;
      failCount = 0;
      if (btn) btn.style.display = 'none';
      return;
    }
    if (btn) {
      btn.style.display = '';
      btn.textContent = paused ? azuT('gw.github.auto_refresh_paused', '自動更新已暫停') : azuT('gw.github.auto_refresh_active', '自動更新中 15s');
      btn.className = paused ? 'azu-btn small' : 'azu-btn small warn';
    }
    if (paused || !isVisible()) {
      clear();
      return;
    }
    if (!timer) {
      timer = setInterval(() => {
        if (paused || !isVisible()) { clear(); return; }
        tickCount += 1;
        if (tickCount > MAX_TICKS) { paused = true; sync(); return; }
        loadGithubOverview({ silent: true });
      }, INTERVAL_MS);
    }
  };
  const noteSuccess = () => { failCount = 0; sync(); };
  const noteError = () => {
    failCount += 1;
    if (failCount >= MAX_FAILS) { paused = true; sync(); }
  };
  const boost = (ms = 35000) => { boostUntil = Math.max(boostUntil, Date.now() + ms); paused = false; tickCount = 0; failCount = 0; sync(); };
  const togglePause = () => { paused = !paused; if (!paused) { tickCount = 0; failCount = 0; } sync(); };
  const stop = () => { boostUntil = 0; paused = false; tickCount = 0; failCount = 0; clear(); if ($('ghCiAutoBtn')) $('ghCiAutoBtn').style.display = 'none'; };
  if ($('ghCiAutoBtn')) $('ghCiAutoBtn').onclick = togglePause;
  document.addEventListener('visibilitychange', sync);
  window.addEventListener('azu:langchange', sync);
  return { sync, boost, stop, noteSuccess, noteError };
})();

function resetGhActionsUi() {
  ghCiAutoPoll.stop();
  if ($('ghWfDispatchOpenBtn')) $('ghWfDispatchOpenBtn').style.display = 'none';
  if ($('ghWfDispatchBox')) $('ghWfDispatchBox').style.display = 'none';
  if ($('ghWfToggleBtn')) $('ghWfToggleBtn').style.display = 'none';
  if ($('ghRunWfFilter')) $('ghRunWfFilter').innerHTML = `<option value="">${esc(azuT('gw.github.all_workflows', '全部 Workflow'))}</option>`;
  if ($('ghRunWfSidebar')) $('ghRunWfSidebar').innerHTML = '';
  if ($('ghRunWfHeading')) $('ghRunWfHeading').textContent = azuT('gw.github.all_workflows', '全部 Workflow');
}
function renderGhWfSidebar() {
  const side = $('ghRunWfSidebar');
  const wfSel = $('ghRunWfFilter');
  if (!side || !wfSel) return;
  const wfs = (state.ghData && state.ghData.workflows) || [];
  const allRuns = (state.ghData && state.ghData.runs) || [];
  const curVal = wfSel.value || '';
  const countByName = {};
  allRuns.forEach(run => {
    const rn = String(run.workflowName || run.name || '');
    if (rn) countByName[rn] = (countByName[rn] || 0) + 1;
  });
  const rows = [
    `<button type="button" class="gw-gh-wf-item${curVal === '' ? ' active' : ''}" data-wf-side="">` +
      `<span class="gw-gh-wf-name">${esc(azuT('gw.github.all_workflows', '全部 Workflow'))}</span><span class="gw-gh-wf-cnt">${allRuns.length}</span></button>`,
  ];
  if (wfs.length) {
    rows.push('<div class="gw-gh-wf-sec">Workflows</div>');
    wfs.forEach(wf => {
      const key = _ghWfKey(wf);
      const nm = wf.name || wf.file || key;
      const cnt = countByName[wf.name || ''] || 0;
      const dis = (wf.state && wf.state !== 'active') ? ` <span class="azu-pill warn" style="font-size:9.5px;padding:0 4px;">${esc(azuT('gw.github.wf_disabled_pill', '已停用'))}</span>` : '';
      rows.push(
        `<button type="button" class="gw-gh-wf-item${curVal === key ? ' active' : ''}" data-wf-side="${esc(key)}" title="${esc(nm)}">` +
          `<span class="gw-gh-wf-name">${esc(nm)}${dis}</span><span class="gw-gh-wf-cnt">${cnt}</span></button>`
      );
    });
  }
  side.innerHTML = rows.join('');
  side.querySelectorAll('[data-wf-side]').forEach(btn => {
    btn.onclick = () => {
      wfSel.value = btn.dataset.wfSide || '';
      renderGhWfSidebar();
      syncGhWfToggleBtn();
      renderGhRuns();
    };
  });
}
function syncGhWfToggleBtn() {
  const wfSel = $('ghRunWfFilter');
  const tBtn = $('ghWfToggleBtn');
  const heading = $('ghRunWfHeading');
  if (!wfSel || !tBtn) return;
  const val = wfSel.value;
  if (!val) {
    tBtn.style.display = 'none';
    if (heading) heading.textContent = azuT('gw.github.all_workflows', '全部 Workflow');
    return;
  }
  const wf = _findGhWf(val);
  if (!wf) {
    tBtn.style.display = 'none';
    if (heading) heading.textContent = azuT('gw.github.all_workflows', '全部 Workflow');
    return;
  }
  const isActive = !wf.state || wf.state === 'active';
  if (heading) heading.textContent = wf.name || wf.file || azuT('gw.github.all_workflows', '全部 Workflow');
  tBtn.style.display = '';
  tBtn.textContent = isActive ? azuT('common.shared.disable', '停用') : azuT('gw.github.btn_enable', '啟用');
  tBtn.className = isActive ? 'azu-btn small warn' : 'azu-btn small primary';
  tBtn.dataset.wfRef = wf.file || String(wf.id || wf.name || '');
  tBtn.dataset.wfName = wf.name || wf.file || '';
  tBtn.dataset.wfEnable = isActive ? '0' : '1';
}

function renderGhWfDispatchInputs() {
  const box = $('ghWfDispInputs');
  const sel = $('ghWfDispSel');
  if (!box || !sel) return;
  const wf = _findGhWf(sel.value);
  const inps = (wf && Array.isArray(wf.inputs)) ? wf.inputs : [];
  if (!inps.length) {
    box.innerHTML = `<div style="font-size:11.5px;color:var(--muted);">${esc(azuT('gw.github.wf_no_inputs_hint', '此 Workflow 無需額外輸入參數，選擇分支後即可執行。'))}</div>`;
    return;
  }
  box.innerHTML = inps.map(inp => {
    const nm = inp.name || '';
    const desc = inp.description ? `<span style="color:var(--muted);font-size:11px;">— ${esc(inp.description)}</span>` : '';
    if (inp.type === 'boolean') {
      return `<label class="azu-row" style="gap:6px;font-size:11.5px;cursor:pointer;flex-wrap:wrap;"><input type="checkbox" data-wf-inp="${esc(nm)}" data-wf-type="boolean"${inp.default ? ' checked' : ''} /><span class="mono" style="font-weight:600;">${esc(nm)}</span>${desc}</label>`;
    }
    if (inp.type === 'choice' && Array.isArray(inp.options) && inp.options.length) {
      const opts = inp.options.map(o => `<option value="${esc(o)}"${String(o) === String(inp.default || '') ? ' selected' : ''}>${esc(o)}</option>`).join('');
      return `<div class="azu-row" style="gap:6px;font-size:11.5px;flex-wrap:wrap;"><span class="mono" style="font-weight:600;">${esc(nm)}</span><select class="azu-select" style="width:auto;padding:3px 6px;font-size:11.5px;" data-wf-inp="${esc(nm)}" data-wf-type="choice">${opts}</select>${desc}</div>`;
    }
    return `<div class="azu-row" style="gap:6px;font-size:11.5px;flex-wrap:wrap;"><span class="mono" style="font-weight:600;">${esc(nm)}</span><input class="azu-input mono" style="flex:1;min-width:120px;padding:3px 6px;font-size:11.5px;" data-wf-inp="${esc(nm)}" data-wf-type="${esc(inp.type || 'string')}" value="${esc(inp.default || '')}" placeholder="${esc(inp.description || nm)}" /></div>`;
  }).join('');
}

function renderGhRuns() {
  const listEl = $('ghRunList');
  if (!listEl) return;
  const allRuns = (state.ghData && state.ghData.runs) || [];
  const wfSel = $('ghRunWfFilter');
  const stSel = $('ghRunStFilter');
  const wfOpt = wfSel && wfSel.selectedIndex >= 0 ? wfSel.options[wfSel.selectedIndex] : null;
  const wfFilterName = (wfSel && wfSel.value && wfOpt) ? (wfOpt.dataset.wfName || '') : '';
  const stFilter = (stSel && stSel.value) || 'all';
  const runs = allRuns.filter(run => {
    if (wfFilterName) {
      const rn = String(run.workflowName || run.name || '');
      if (rn !== wfFilterName) return false;
    }
    const conc = String(run.conclusion || '').toLowerCase();
    const isDone = _isGhRunDone(run);
    if (stFilter === 'running' && isDone) return false;
    if (stFilter === 'success' && conc !== 'success') return false;
    if (stFilter === 'failed' && (!isDone || conc === 'success')) return false;
    return true;
  });
  listEl.innerHTML = runs.length ? runs.map(run => {
    const conc = String(run.conclusion || '').toLowerCase();
    const cls = conc === 'success' ? 'ok' : (conc === 'failure' || conc === 'timed_out' || conc === 'cancelled' ? 'warn' : '');
    const isDone = _isGhRunDone(run);
    const showFailedBtn = isDone && conc && conc !== 'success';
    const actionsHtml = !isDone
      ? `<span class="azu-pill warn" style="font-size:10.5px;">${esc(azuT('common.shared.running', '執行中…'))}</span><button type="button" class="azu-btn small danger" data-gh-run-cancel="${esc(run.databaseId)}" title="${esc(azuT('gw.github.run_cancel_title', '取消執行中的 Workflow Run'))}">${esc(azuT('common.action.cancel', '取消'))}</button>`
      : ((showFailedBtn
          ? `<button type="button" class="azu-btn small" data-gh-rerun="${esc(run.databaseId)}" data-failed-only="1">${esc(azuT('common.shared.rerun_failed', '重跑失敗'))}</button><button type="button" class="azu-btn small" data-gh-rerun="${esc(run.databaseId)}" data-failed-only="0">${esc(azuT('gw.github.run_rerun_all', '全部重跑'))}</button>`
          : `<button type="button" class="azu-btn small" data-gh-rerun="${esc(run.databaseId)}" data-failed-only="0">${esc(azuT('gw.github.run_rerun_all', '全部重跑'))}</button>`)
        + `<button type="button" class="azu-btn small danger" data-gh-run-del="${esc(run.databaseId)}" title="${esc(azuT('gw.github.run_delete_title', '刪除執行紀錄'))}"><span data-svg="trash"></span></button>`);
    const wfLabel = run.workflowName || run.name || '';
    return `<div class="gw-row clickable" data-gh-detail-kind="run" data-gh-detail-ref="${esc(run.databaseId)}" data-gh-detail-title="${esc(run.displayTitle || wfLabel)}" data-gh-detail-url="${esc(run.url || '')}">
      <div style="min-width:0;flex:1;">
        <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(run.displayTitle || wfLabel)}</div>
        <div class="mono" style="font-size:11px;color:var(--muted);"><span class="azu-pill ${cls}" style="font-size:10px;">${esc(run.conclusion || run.status || '')}</span> ${esc(wfLabel)} · ${esc(run.headBranch || '')}</div>
      </div>
      <div class="azu-row" style="gap:4px;flex-shrink:0;">${actionsHtml}</div>
    </div>`;
  }).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.run_empty', '尚無符合條件的 Actions 執行紀錄。'))}</div>`;
  if (typeof window.azuHydrateSvgs === 'function') window.azuHydrateSvgs(listEl);
  listEl.querySelectorAll('[data-gh-rerun]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      await withBtnBusy(btn, azuT('gw.github.busy_triggering', '觸發中…'), async () => {
        try {
          await api('/api/git-wb/gh-rerun', { target_dir: $('targetDir').value.trim(), run_id: btn.dataset.ghRerun, failed_only: btn.dataset.failedOnly === '1' });
          window.gwClearGhCaches();
          toast(azuT('gw.actions.rerun_toast'));
          ghCiAutoPoll.boost();
          await loadGithubOverview();
        } catch (err) { toast(err.message || azuT('gw.actions.rerun_failed'), true); }
      });
    };
  });
  listEl.querySelectorAll('[data-gh-run-cancel]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      await withBtnBusy(btn, azuT('gw.github.busy_canceling', '取消中…'), async () => {
        try {
          await api('/api/git-wb/gh-run-cancel', { target_dir: $('targetDir').value.trim(), run_id: btn.dataset.ghRunCancel });
          window.gwClearGhCaches();
          toast(azuT('gw.actions.cancel_toast'));
          ghCiAutoPoll.boost(20000);
          await loadGithubOverview();
        } catch (err) { toast(err.message || azuT('gw.actions.cancel_failed'), true); }
      });
    };
  });
  listEl.querySelectorAll('[data-gh-run-del]').forEach(btn => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const rid = btn.dataset.ghRunDel;
      const ok = await confirmDialog(azuT('gw.actions.run_delete_confirm_body', { id: rid }), { title: azuT('gw.actions.run_delete_confirm_title'), confirmText: azuT('common.action.delete_permanent'), cancelText: azuT('common.action.cancel'), danger: true });
      if (!ok) return;
      await withBtnBusy(btn, '', async () => {
        try {
          await api('/api/git-wb/gh-run-delete', { target_dir: $('targetDir').value.trim(), run_id: rid });
          window.gwClearGhCaches();
          toast(azuT('gw.actions.run_deleted_toast', { id: rid }));
          await loadGithubOverview();
        } catch (err) { toast(err.message || azuT('gw.actions.run_delete_failed'), true); }
      });
    };
  });
  listEl.querySelectorAll('[data-gh-detail-kind]').forEach(row => {
    row.onclick = () => openGhItemDetail(row.dataset.ghDetailKind, row.dataset.ghDetailRef, row.dataset.ghDetailTitle, row.dataset.ghDetailExtra || '', row.dataset.ghDetailUrl || '');
  });
}

if ($('ghRunWfFilter')) $('ghRunWfFilter').onchange = () => { renderGhWfSidebar(); syncGhWfToggleBtn(); renderGhRuns(); };
if ($('ghRunStFilter')) $('ghRunStFilter').onchange = renderGhRuns;
if ($('ghWfDispSel')) $('ghWfDispSel').onchange = renderGhWfDispatchInputs;
if ($('ghWfDispatchOpenBtn')) {
  $('ghWfDispatchOpenBtn').onclick = () => {
    const box = $('ghWfDispatchBox');
    if (!box) return;
    const show = box.style.display === 'none';
    box.style.display = show ? '' : 'none';
    if (show && $('ghRunWfFilter') && $('ghRunWfFilter').value && $('ghWfDispSel')) {
      const cur = $('ghRunWfFilter').value;
      if (Array.from($('ghWfDispSel').options).some(o => o.value === cur)) {
        $('ghWfDispSel').value = cur;
        renderGhWfDispatchInputs();
      }
    }
  };
}
if ($('ghWfDispCloseBtn')) $('ghWfDispCloseBtn').onclick = () => { if ($('ghWfDispatchBox')) $('ghWfDispatchBox').style.display = 'none'; };
if ($('ghWfDispRunBtn')) {
  $('ghWfDispRunBtn').onclick = async () => {
    const wf = ($('ghWfDispSel') && $('ghWfDispSel').value) || '';
    const ref = ($('ghWfDispRef') && $('ghWfDispRef').value) || '';
    if (!wf) { toast(azuT('gw.actions.wf_select_required'), true); return; }
    const inputs = {};
    document.querySelectorAll('#ghWfDispInputs [data-wf-inp]').forEach(el => {
      const k = el.dataset.wfInp;
      if (!k) return;
      inputs[k] = el.dataset.wfType === 'boolean' ? Boolean(el.checked) : String(el.value || '');
    });
    await withBtnBusy($('ghWfDispRunBtn'), azuT('gw.github.busy_triggering', '觸發中…'), async () => {
      try {
        await api('/api/git-wb/gh-workflow-run', { target_dir: $('targetDir').value.trim(), workflow: wf, ref, inputs });
        toast(azuT('gw.actions.wf_dispatched_toast', { wf }));
        if ($('ghWfDispatchBox')) $('ghWfDispatchBox').style.display = 'none';
        ghCiAutoPoll.boost();
        setTimeout(() => loadGithubOverview({ silent: true }), 1500);
      } catch (err) { toast(err.message || azuT('gw.actions.wf_dispatch_failed'), true); }
    });
  };
}
if ($('ghWfToggleBtn')) {
  $('ghWfToggleBtn').onclick = async () => {
    const btn = $('ghWfToggleBtn');
    const wfRef = btn.dataset.wfRef || '';
    const wfName = btn.dataset.wfName || wfRef;
    const enable = btn.dataset.wfEnable === '1';
    if (!wfRef) return;
    if (!enable) {
      const ok = await confirmDialog(azuT('gw.actions.wf_disable_confirm_body', { name: wfName }), { title: azuT('gw.actions.wf_disable_confirm_title'), confirmText: azuT('common.shared.disable'), cancelText: azuT('common.action.cancel'), danger: true });
      if (!ok) return;
    }
    await withBtnBusy(btn, enable ? azuT('gw.github.busy_enabling', '啟用中…') : azuT('gw.github.busy_disabling', '停用中…'), async () => {
      try {
        await api('/api/git-wb/gh-workflow-toggle', { target_dir: $('targetDir').value.trim(), workflow: wfRef, enable });
        toast(azuT(enable ? 'gw.actions.wf_enabled_toast' : 'gw.actions.wf_disabled_toast', { name: wfName }));
        await loadGithubOverview();
      } catch (err) { toast(err.message || azuT('gw.actions.wf_toggle_failed'), true); }
    });
  };
}

$('ghRefreshBtn').onclick = () => withBtnBusy($('ghRefreshBtn'), '', () => loadGithubOverview());
function notifyHubGhUserChanged(user) {
  if (window.parent && window.parent !== window) {
    try { window.parent.postMessage({ type: 'azu-gh-user-changed', user: user || '' }, '*'); } catch (_) {}
  }
}
$('ghSwitchAccBtn').onclick = async () => {
  const user = $('ghAccountSel').value;
  if (!user) return;
  await withBtnBusy($('ghSwitchAccBtn'), '', async () => {
    try {
      const res = await api('/api/git-wb/gh-auth-switch', { target_dir: $('targetDir').value.trim(), user });
      const activeUser = (res && res.active_user) || user;
      const au = (res && res.git_author) || {};
      const authorVal = au.name || au.email || '';
      toast(authorVal
        ? azuT('gw.repo.account_switched_with_author_toast', { user: activeUser, author: authorVal })
        : azuT('gw.repo.account_switched_toast', { user: activeUser }));
      notifyHubGhUserChanged(activeUser);
      await loadGithubOverview();
    } catch (err) { toast(err.message || azuT('gw.repo.account_switch_failed'), true); }
  });
};
$('ghPrCreateBtn').onclick = async () => {
  const title = $('ghPrTitle').value.trim();
  const fill = $('ghPrFill') ? $('ghPrFill').checked : false;
  const head = $('ghPrHead') ? $('ghPrHead').value.trim() : '';
  const base = $('ghPrBase') ? $('ghPrBase').value.trim() : '';
  if (!title && !fill) { toast(azuT('gw.pr.title_required'), true); return; }
  if (head && base && head === base) { toast(azuT('gw.pr.same_branch_error'), true); return; }
  await withBtnBusy($('ghPrCreateBtn'), '', async () => {
    try {
      await api('/api/git-wb/gh-pr-create', { target_dir: $('targetDir').value.trim(), title, head, base, fill, draft: $('ghPrDraft').checked });
      $('ghPrTitle').value = '';
      toast(azuT('gw.pr.created_toast'));
      await loadGithubOverview();
    } catch (err) { toast(err.message || azuT('gw.pr.create_failed'), true); }
  });
};

function _gwBuildQuickPrSteps(ctx) {
  const { branchNames, curFiles, initHead, initBase, initCommitMsg, initPrTitle, activePr, isCleanInit } = ctx;
  const branchOptsHtml = (selected) => {
    const list = branchNames.length ? branchNames : (selected ? [selected] : ['main']);
    return list.map(n => `<option value="${esc(n)}"${n === selected ? ' selected' : ''}>${esc(n)}</option>`).join('');
  };

  const filesListHtml = isCleanInit ? '' : (
    '<div id="gwQpFilesSummary" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:11.5px;color:var(--muted);">' +
      `<span>${esc(azuT('gw.github.qp_selected_summary_pre', '已勾選'))} <b id="gwQpLeftSelCount" style="color:var(--text);">${curFiles.length}</b> / <span id="gwQpLeftTotalCount">${curFiles.length}</span> ${esc(azuT('gw.github.qp_selected_summary_post', '筆（於右側檢視與篩選）'))}</span>` +
      `<button type="button" id="gwQpFocusDiffBtn" class="azu-btn xs">${esc(azuT('gw.github.qp_view_diff_btn', '檢視 Diff'))}</button>` +
    '</div>'
  );

  return [
    {
      id: '1',
      label: 'add . & Commit',
      title: azuT('gw.github.qp_step1_title', '全部暫存並提交（add . & Commit）'),
      state: isCleanInit ? 'ok' : 'warn',
      badge: isCleanInit ? azuT('common.shared.clean_2', '工作區乾淨') : azuT('gw.github.changes_count_badge', { count: curFiles.length }, '{count} 個變更'),
      badgeCls: isCleanInit ? 'ok' : 'warn',
      desc: azuT('gw.github.qp_step1_desc', '一鍵執行 git add -A 與 git commit，無需額外確認彈窗。'),
      bodyHtml: [
        filesListHtml,
        isCleanInit ? '' : '<div id="gwQpPrefixRow" class="azu-row" style="gap:4px;flex-wrap:wrap;">' + ['feat:', 'fix:', 'docs:', 'refactor:'].map(px => `<button type="button" class="azu-btn xs mono" data-qp-prefix="${px}">${px}</button>`).join('') + '</div>',
        `<input id="gwQpCommitMsg" class="azu-input" placeholder="${esc(azuT('gw.github.qp_commit_msg_ph', '輸入 Commit 訊息…'))}" value="${esc(initCommitMsg)}"${isCleanInit ? ' disabled' : ''} />`,
        '<div class="azu-row" style="gap:6px;flex-wrap:wrap;">',
          `<button type="button" id="gwQpStep1Btn" class="azu-btn small primary"${isCleanInit ? ' disabled' : ''}>${esc(azuT('common.shared.stage_all_commit', '全部暫存並提交'))}</button>`,
          `<button type="button" id="gwQpStageOnlyBtn" class="azu-btn small" style="display:none;">${esc(azuT('gw.github.qp_step1_btn_staged', '僅提交已暫存'))}</button>`,
        '</div>',
      ].join(''),
    },
    {
      id: '2',
      label: azuT('gw.github.qp_step2_label', 'Push & 建立 PR'),
      title: azuT('gw.github.qp_step2_title', '推送分支並建立 PR'),
      state: activePr ? 'ok' : '',
      badge: activePr ? ('PR #' + activePr.number) : azuT('common.shared.pending', '待執行'),
      badgeCls: activePr ? 'ok' : '',
      desc: azuT('gw.github.qp_step2_desc', '自動推送目前分支至遠端，並建立 Head → Base Pull Request。'),
      bodyHtml: [
        '<div class="azu-row" style="gap:6px;flex-wrap:wrap;align-items:center;">',
          `<select id="gwQpHead" class="azu-select mono" style="width:auto;min-width:96px;padding:4px 6px;font-size:11.5px;">${branchOptsHtml(initHead)}</select>`,
          '<span style="color:var(--muted);font-size:12px;">→</span>',
          `<select id="gwQpBase" class="azu-select mono" style="width:auto;min-width:96px;padding:4px 6px;font-size:11.5px;">${branchOptsHtml(initBase)}</select>`,
          `<label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;cursor:pointer;" title="${esc(azuT('gw.github.qp_fill_title', '對應 gh pr create --fill：自動以 Commit 訊息填入 PR 內文（若標題留空也會一併帶入）'))}"><input id="gwQpFill" type="checkbox" checked /><span>${esc(azuT('gw.github.qp_fill_label', '自動帶入 Commit 說明'))}</span></label>`,
          `<label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;cursor:pointer;" title="${esc(azuT('gw.github.qp_draft_title', '建立為草稿 PR（--draft），尚未開放正式合併'))}"><input id="gwQpDraft" type="checkbox" /><span>Draft</span></label>`,
        '</div>',
        `<input id="gwQpTitle" class="azu-input" placeholder="${esc(azuT('gw.github.qp_pr_title_ph', 'PR 標題（勾選自動帶入 Commit 說明時可留空）'))}" value="${esc(initPrTitle)}" />`,
        '<div class="azu-row" style="gap:6px;flex-wrap:wrap;">',
          `<button type="button" id="gwQpStep2Btn" class="azu-btn small primary">${esc(azuT('gw.github.qp_step2_btn', 'Push 並建立 PR'))}</button>`,
        '</div>',
      ].join(''),
    },
    {
      id: '3',
      label: azuT('gw.github.qp_step3_label', 'CI 檢查 & 合併 PR'),
      title: azuT('gw.github.qp_step3_title', 'CI 檢查與合併 PR'),
      state: activePr ? 'warn' : '',
      badge: activePr ? azuT('common.shared.checking', '檢查中') : azuT('gw.github.qp_step3_waiting', '等待 PR'),
      badgeCls: activePr ? 'warn' : '',
      desc: azuT('gw.github.qp_step3_desc', '自動輪詢 GitHub Actions 建置/測試狀態，完成後可直接選擇方式合併 PR。'),
      bodyHtml: [
        `<div id="gwQpPrInfo" class="azu-gh-cmd">${activePr ? esc(`#${activePr.number} ${activePr.title || ''} (${activePr.headRefName || ''} → ${activePr.baseRefName || ''})`) : esc(azuT('gw.github.qp_no_pr_yet', '尚未建立或選定 PR'))}</div>`,
        '<div class="azu-row" style="gap:6px;flex-wrap:wrap;align-items:center;">',
          `<button type="button" id="gwQpRecheckBtn" class="azu-btn small"${activePr ? '' : ' disabled'}>${esc(azuT('gw.github.qp_recheck_btn', '重新整理檢查'))}</button>`,
          '<select id="gwQpMergeMethod" class="azu-select" style="width:auto;padding:4px 6px;font-size:11.5px;"><option value="merge">Merge</option><option value="squash">Squash</option><option value="rebase">Rebase</option></select>',
          `<label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;cursor:pointer;" title="${esc(azuT('gw.github.qp_del_branch_title', '合併後一併刪除來源分支（--delete-branch）'))}"><input id="gwQpDeleteBranch" type="checkbox" checked /><span>${esc(azuT('gw.github.qp_del_branch_label', '刪除來源分支'))}</span></label>`,
          `<button type="button" id="gwQpMergeBtn" class="azu-btn small primary"${activePr ? '' : ' disabled'}>${esc(azuT('gw.github.pr_merge_btn', '合併 PR'))}</button>`,
          `<a id="gwQpOpenGhBtn" class="azu-btn small" href="${esc((activePr && activePr.url) || '#')}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;${activePr && activePr.url ? '' : 'display:none;'}"><span data-svg="externalLink"></span><span>${esc(azuT('gw.github.qp_open_gh_btn', '在 GitHub 開啟'))}</span></a>`,
        '</div>',
      ].join(''),
    },
    {
      id: '4',
      label: initBase ? azuT('gw.github.qp_step4_label_base', { base: initBase }, '同步本機 {base}') : azuT('gw.github.qp_step4_label_default', '同步目標分支'),
      title: azuT('gw.github.qp_step4_title', '同步本機目標分支（選用）'),
      state: '',
      badge: azuT('gw.github.qp_step4_locked', '合併後解鎖'),
      badgeCls: '',
      desc: azuT('gw.github.qp_step4_desc', '合併完成後可一鍵切換回目標分支並執行 git pull --ff-only 同步最新進度。'),
      bodyHtml: [
        '<div class="azu-row" style="gap:6px;flex-wrap:wrap;align-items:center;">',
          `<button type="button" id="gwQpSyncBtn" class="azu-btn small" disabled title="${esc(azuT('gw.github.qp_sync_locked_title', '請先完成步驟 3 合併 PR 後再同步目標分支'))}"><span>${esc(azuT('gw.github.qp_sync_btn_label', '切換分支並 Pull'))}</span> <code id="gwQpSyncBranch" class="mono" style="margin-left:4px;">${esc(initBase)}</code></button>`,
          `<span id="gwQpSyncHint" style="font-size:11px;color:var(--muted);">${esc(azuT('gw.github.qp_sync_locked_hint', '請先完成步驟 3 合併 PR'))}</span>`,
        '</div>',
      ].join(''),
    },
  ];
}

async function openQuickPrWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    toast(azuT('gw.github.wizard_not_loaded', '精靈元件尚未載入'), true);
    return;
  }
  if (window.gwEnsureFreshState) await window.gwEnsureFreshState();
  const tgt = $('targetDir').value.trim();
  const curFiles = (state.data && state.data.files) || [];
  const curBranch = (state.data && state.data.branch && state.data.branch !== '-') ? state.data.branch : '';
  const branches = (state.data && state.data.branches) || [];
  const branchNames = branches.map(b => b.name).filter(Boolean);
  if (curBranch && !branchNames.includes(curBranch)) branchNames.unshift(curBranch);
  const repoDefBranch = String((state.ghData && state.ghData.default_branch) || '').trim();
  const defaultBase = (repoDefBranch && branchNames.includes(repoDefBranch))
    ? repoDefBranch
    : (branchNames.includes('main') ? 'main' : (branchNames.includes('master') ? 'master' : (branchNames.find(n => n !== curBranch) || branchNames[0] || 'main')));
  const initHead = ($('ghPrHead') && $('ghPrHead').value) || curBranch || branchNames[0] || '';
  let initBase = ($('ghPrBase') && $('ghPrBase').value) || defaultBase;
  if (initBase === initHead) {
    const alt = branchNames.find(n => n !== initHead);
    if (alt) initBase = alt;
  }
  const initCommitMsg = ($('commitMsgInp') && $('commitMsgInp').value.trim()) || '';
  const initPrTitle = ($('ghPrTitle') && $('ghPrTitle').value.trim()) || '';
  const isCleanInit = curFiles.length === 0;

  const existingPrs = (state.ghData && Array.isArray(state.ghData.prs)) ? state.ghData.prs : [];
  let activePr = existingPrs.find(p => p.headRefName === initHead && (!initBase || p.baseRefName === initBase)) || null;
  let pollTimer = null;
  let didMutate = false;
  let lastCheckSig = '';
  let busyCount = 0;
  let prMerged = false;

  window.azuOpenStepperModal({
    id: 'gwQuickPrBackdrop',
    title: azuT('gw.github.qp_title', '快速 PR 與合併精靈'),
    icon: 'gitBranch',
    closeOnBackdrop: false,
    doneText: azuT('common.action.close', '關閉'),
    doneBtnCls: '',
    beforeClose: async () => {
      if (busyCount > 0) {
        return await confirmDialog(
          azuT('gw.github.qp_close_busy_body', '目前仍有 Git / GitHub 指令執行中，確定要關閉精靈嗎？（背景指令不會中斷，之後可由「快速 PR 流程」按鈕重新開啟）'),
          { title: azuT('gw.github.qp_close_busy_title', '確認關閉精靈'), confirmText: azuT('gw.github.qp_close_busy_confirm', '仍要關閉'), cancelText: azuT('gw.github.qp_close_busy_cancel', '繼續等待') }
        );
      }
      return true;
    },
    overallBadge: activePr ? { text: 'PR #' + activePr.number, cls: 'ok' } : { text: isCleanInit ? azuT('gw.github.qp_ready_push_badge', '準備 Push / PR') : azuT('gw.github.uncommitted_count_badge', { count: curFiles.length }, '{count} 個未提交變更'), cls: isCleanInit ? '' : 'warn' },
    headerActionsHtml: `<button type="button" id="gwQpOneClickBtn" class="azu-btn small primary">${esc(azuT('gw.github.qp_one_click_12', '一鍵執行 1→2'))}</button>`,
    splitKey: 'gw_quick_pr_left',
    rightExtraTab: { id: 'diff', label: azuT('gw.github.qp_tab_diff', '變更檢視 & Diff'), badge: String(curFiles.length), position: 'first', defaultActive: !isCleanInit },
    initialFocusStep: activePr ? '3' : (isCleanInit ? '2' : '1'),
    initialLog: isCleanInit
      ? azuT('gw.github.qp_init_log_clean', '工作區乾淨，可直接進行步驟 2（Push & 建立 PR）或於步驟 3 檢查現有 PR。')
      : azuT('gw.github.qp_init_log_dirty', { count: curFiles.length, branch: curBranch || '-' }, '偵測到 {count} 個未提交變更 ({branch}) — 請輸入 Commit 訊息並執行步驟 1，或點擊右上角「一鍵執行 1→2」。'),
    footHint: azuT('gw.github.qp_foot_hint', '執行過程中所有指令與 CI 檢查結果會即時顯示於右側終端機。'),
    steps: _gwBuildQuickPrSteps({ branchNames, curFiles, initHead, initBase, initCommitMsg, initPrTitle, activePr, isCleanInit }),
    onClose: async () => {
      if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
      if (didMutate && typeof inspectRepo === 'function') {
        try { await inspectRepo(); } catch (_) {}
      }
      if (typeof loadGithubOverview === 'function') {
        try { await loadGithubOverview({ silent: true }); } catch (_) {}
      }
    },
    onMount: (ctrl) => {
      const q = (sel) => ctrl.q(sel);
      if (typeof window.azuUpgradeSelectToPicker === 'function') {
        const qpHeadEl = q('#gwQpHead');
        const qpBaseEl = q('#gwQpBase');
        if (qpHeadEl) window.azuUpgradeSelectToPicker(qpHeadEl, { compact: true, mono: true, minWidth: '96px', maxWidth: '160px' });
        if (qpBaseEl) window.azuUpgradeSelectToPicker(qpBaseEl, { compact: true, mono: true, minWidth: '96px', maxWidth: '160px' });
      }
      let step1Done = isCleanInit;

      const syncOpenGhBtn = (url) => {
        const a = q('#gwQpOpenGhBtn');
        if (!a) return;
        const u = String(url || (activePr && activePr.url) || '').trim();
        if (u && /^https?:\/\//i.test(u)) {
          a.href = u;
          a.style.display = '';
        } else {
          a.style.display = 'none';
        }
      };

      let qpFiles = curFiles.slice();
      let qpSelectedSet = new Set(qpFiles.map(f => String(f.path || '')).filter(Boolean));
      let qpDiffPath = '';
      let qpPendingPartial = null;
      let qpDiffListCollapsed = false;
      try { qpDiffListCollapsed = localStorage.getItem('azu_gw_qp_files_collapsed') === '1'; } catch (_) {}
      let qpDiffExpanded = false;
      let qpDiffFilter = '';

      const getQpSelectedPaths = () => qpFiles.map(f => String(f.path || '')).filter(fp => qpSelectedSet.has(fp));

      const syncQpSelectionAndButtons = () => {
        const total = qpFiles.length;
        const selCount = getQpSelectedPaths().length;
        if (q('#gwQpSelCount')) q('#gwQpSelCount').textContent = String(selCount);
        if (q('#gwQpTotalCount')) q('#gwQpTotalCount').textContent = String(total);
        if (q('#gwQpLeftSelCount')) q('#gwQpLeftSelCount').textContent = String(selCount);
        if (q('#gwQpLeftTotalCount')) q('#gwQpLeftTotalCount').textContent = String(total);
        const s1Btn = q('#gwQpStep1Btn');
        if (s1Btn && !step1Done && total > 0) {
          s1Btn.disabled = false;
          s1Btn.textContent = selCount === total
            ? azuT('common.shared.stage_all_commit', '全部暫存並提交')
            : azuT('gw.github.qp_step1_btn_sel', { count: selCount }, '僅提交已勾選 ({count})');
        }
        const stgBtn = q('#gwQpStageOnlyBtn');
        if (stgBtn) {
          const stgCnt = qpFiles.filter(x => x.staged).length;
          if (stgCnt > 0 && !step1Done) {
            stgBtn.style.display = '';
            stgBtn.textContent = azuT('gw.github.qp_step1_btn_staged_cnt', { count: stgCnt }, '僅提交已暫存 ({count})');
            stgBtn.disabled = false;
          } else {
            stgBtn.style.display = 'none';
          }
        }
      };

      const qpExtraPane = ctrl.getExtraPane ? ctrl.getExtraPane() : null;
      if (qpExtraPane) {
        qpExtraPane.innerHTML = [
          '<div id="gwQpDiffToolbar" style="display:flex;align-items:center;gap:5px;padding:6px 10px;border-bottom:1px solid var(--border);background:rgba(15,23,42,.55);flex:0 0 auto;flex-wrap:wrap;">',
            `<button type="button" id="gwQpToggleListBtn" class="azu-btn xs">${esc(azuT('common.shared.collapse_list', '收合清單'))}</button>`,
            `<span style="font-size:11px;color:var(--muted);white-space:nowrap;">${esc(azuT('gw.github.qp_selected_summary_pre', '已勾選'))} <b id="gwQpSelCount" style="color:var(--text);">0</b> / <span id="gwQpTotalCount">0</span></span>`,
            `<button type="button" id="gwQpSelAllBtn" class="azu-btn xs">${esc(azuT('common.shared.all_2', '全選'))}</button>`,
            `<button type="button" id="gwQpSelNoneBtn" class="azu-btn xs">${esc(azuT('gw.github.qp_sel_none', '全不選'))}</button>`,
            `<button type="button" id="gwQpSelInvBtn" class="azu-btn xs">${esc(azuT('gw.github.qp_sel_inv', '反選'))}</button>`,
            `<button type="button" id="gwQpDiscardSelBtn" class="azu-btn xs danger" title="${esc(azuT('gw.github.qp_discard_sel_title', '備份並捨棄已勾選檔案的未提交變更'))}">${esc(azuT('gw.github.qp_discard_sel_btn', '捨棄已勾選'))}</button>`,
            '<span id="gwQpDirChips" style="display:inline-flex;align-items:center;gap:4px;flex-wrap:wrap;"></span>',
            `<input id="gwQpDiffFilterInp" class="azu-input" placeholder="${esc(azuT('gw.github.qp_filter_ph', '篩選檔名或路徑…'))}" style="flex:1 1 120px;min-width:100px;padding:3px 7px;font-size:11px;height:24px;" />`,
          '</div>',
          '<div id="gwQpDiffSplit" style="display:grid;grid-template-columns:var(--qp-files-w,240px) 6px minmax(0,1fr);flex:1 1 auto;min-height:0;overflow:hidden;">',
            '<div id="gwQpDiffListPane" style="min-width:0;border-right:1px solid var(--border);overflow:auto;background:rgba(2,6,23,.45);padding:5px;display:flex;flex-direction:column;gap:2px;"></div>',
            `<div id="gwQpDiffSplitter" class="azu-splitter" data-split-key="gw_qp_files_w" data-split-var="--qp-files-w" data-split-min="160" data-split-max="460" data-split-other-min="260" title="${esc(azuT('gw.github.qp_splitter_title', '拖曳調整檔案清單寬度（雙擊重設）'))}"></div>`,
            '<div id="gwQpDiffRightWrap" style="display:flex;flex-direction:column;min-width:0;min-height:0;overflow:hidden;">',
              '<div id="gwQpDiffHead" style="display:flex;align-items:center;gap:6px;padding:5px 10px;border-bottom:1px solid var(--border);background:rgba(15,23,42,.38);flex:0 0 auto;flex-wrap:wrap;">',
                `<span id="gwQpDiffTitle" class="mono" style="font-size:11.5px;color:var(--text);flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(azuT('gw.github.qp_select_file_diff', '請選擇左側檔案檢視 Diff'))}</span>`,
                '<span id="gwQpDiffStat" style="display:inline-flex;gap:4px;font:600 11px/1.2 var(--font-mono);flex-shrink:0;"></span>',
                '<div class="azu-row" style="gap:4px;flex:0 0 auto;">',
                  '<span id="gwQpDiffToolbar" style="display:inline-flex;align-items:center;gap:4px;flex-shrink:0;"></span>',
                  `<button type="button" id="gwQpPrevFileBtn" class="azu-btn xs" title="${esc(azuT('common.shared.previous_file', '上一個檔案'))}">${esc(azuT('gw.github.qp_prev_file_btn', '上一檔'))}</button>`,
                  `<button type="button" id="gwQpNextFileBtn" class="azu-btn xs" title="${esc(azuT('common.shared.next_file', '下一個檔案'))}">${esc(azuT('gw.github.qp_next_file_btn', '下一檔'))}</button>`,
                  `<button type="button" id="gwQpExpandDiffBtn" class="azu-btn xs" style="padding:0 6px;height:24px;display:inline-flex;align-items:center;justify-content:center;" title="${esc(azuT('common.shared.expand_view', '放大檢視'))}" aria-label="${esc(azuT('common.shared.expand_view', '放大檢視'))}"><span data-svg="textareaExpand"></span></button>`,
                  `<button type="button" id="gwQpApplyPartialBtn" class="azu-btn xs primary" style="display:none;">${esc(azuT('gw.github.qp_apply_partial', '套用局部還原'))}</button>`,
                '</div>',
              '</div>',
              '<div id="gwQpDiffMount" style="display:flex;flex-direction:column;flex:1 1 auto;min-width:0;min-height:0;overflow:hidden;">',
                `<div class="gw-diff-placeholder" style="padding:18px;">${esc(azuT('gw.github.qp_diff_placeholder', '點選左側任一變更檔案，即可在此以彩色 Diff 檢視、局部還原區塊或捨棄此檔變更。'))}</div>`,
              '</div>',
            '</div>',
          '</div>',
        ].join('');
        if (window.azuHydrateSvgs) window.azuHydrateSvgs(qpExtraPane);
        if (window.azuApplyI18n) window.azuApplyI18n(qpExtraPane);
        if (window.azuInitSplitters) window.azuInitSplitters();
        if (qpDiffListCollapsed && q('#gwQpToggleListBtn')) q('#gwQpToggleListBtn').textContent = azuT('common.shared.expand_list', '展開清單');
      }

      const getVisibleQpDiffFiles = () => {
        const kw = qpDiffFilter.trim().toLowerCase();
        return kw ? qpFiles.filter(f => String(f.path || '').toLowerCase().includes(kw)) : qpFiles;
      };

      const renderQpDirChips = () => {
        const wrap = q('#gwQpDirChips');
        if (!wrap) return;
        const dirs = Array.from(new Set(qpFiles.map(f => {
          const fp = String(f.path || '');
          return fp.includes('/') ? fp.slice(0, fp.indexOf('/') + 1) : azuT('gw.github.qp_root_dir', '(根目錄)');
        }))).sort().slice(0, 6);
        wrap.innerHTML = dirs.length > 1
          ? dirs.map(d => `<button type="button" class="azu-btn xs" data-qp-dir="${esc(d)}">${esc(azuT('gw.github.qp_only_dir', { dir: d }, '僅勾 {dir}'))}</button>`).join('')
          : '';
        wrap.querySelectorAll('[data-qp-dir]').forEach(btn => {
          btn.onclick = () => {
            const targetDir = btn.dataset.qpDir || '';
            qpSelectedSet = new Set(qpFiles.filter(f => {
              const fp = String(f.path || '');
              const grp = fp.includes('/') ? fp.slice(0, fp.indexOf('/') + 1) : azuT('gw.github.qp_root_dir', '(根目錄)');
              return grp === targetDir;
            }).map(f => String(f.path || '')));
            renderQpDiffSideList();
          };
        });
      };

      const setQpPartialBtn = (info) => {
        qpPendingPartial = info || null;
        const b = q('#gwQpApplyPartialBtn');
        if (!b) return;
        if (qpPendingPartial && qpPendingPartial.count > 0) {
          b.style.display = '';
          b.textContent = azuT('gw.github.qp_apply_partial_cnt', { count: qpPendingPartial.count }, '套用局部還原 ({count})');
        } else {
          b.style.display = 'none';
        }
      };

      const runQpDiscardPaths = async (paths) => {
        const clean = (paths || []).filter(Boolean);
        if (!clean.length) { toast(azuT('gw.github.qp_select_discard_toast', '請先選擇要捨棄變更的檔案'), true); return false; }
        const msg = clean.length === 1
          ? azuT('gw.github.qp_discard_one_confirm', { path: clean[0] }, '確定捨棄此檔案的未提交變更嗎？（系統會先自動備份）\n{path}')
          : [azuT('gw.github.qp_discard_multi_confirm', { count: clean.length }, '確定批次捨棄已勾選檔案的未提交變更嗎？（系統會先自動備份） ({count})'), ...clean.slice(0, 8), clean.length > 8 ? '…' : ''].filter(Boolean).join('\n');
        if (!(await window.azuConfirm(msg))) return false;
        try {
          const payload = clean.length === 1
            ? { target_dir: tgt, path: clean[0] }
            : { target_dir: tgt, paths: clean };
          const r = await api('/api/git-wb/discard-file', payload);
          didMutate = true;
          const bInfo = r && r.backup_rel ? (' (backup: ' + r.backup_rel + ')') : (r && Array.isArray(r.backups) && r.backups.length ? (' (backups: ' + r.backups.length + ')') : '');
          ctrl.appendLog([`$ git checkout HEAD -- (${clean.length} file(s))${bInfo}`]);
          toast(azuT('gw.github.qp_discard_done_toast', '已備份並捨棄此檔案變更'));
          await refreshQpFilesList();
          if (clean.includes(qpDiffPath)) {
            qpDiffPath = '';
            setQpPartialBtn(null);
            if (qpFiles.length) {
              await openQpFileDiff(qpFiles[0].path);
            } else {
              if (q('#gwQpDiffTitle')) q('#gwQpDiffTitle').textContent = azuT('common.shared.clean_2', '工作區乾淨');
              if (q('#gwQpDiffStat')) q('#gwQpDiffStat').innerHTML = '';
              if (q('#gwQpDiffMount')) q('#gwQpDiffMount').innerHTML = `<div class="gw-diff-placeholder" style="padding:18px;">${esc(azuT('gw.github.qp_clean_placeholder', '工作區已乾淨，目前無未提交變更。'))}</div>`;
            }
          }
          return true;
        } catch (err) {
          toast(err.message || azuT('gw.github.qp_discard_failed', '捨棄變更失敗'), true);
          return false;
        }
      };

      const renderQpDiffSideList = () => {
        const pane = q('#gwQpDiffListPane');
        if (ctrl.setExtraBadge) ctrl.setExtraBadge(String(qpFiles.length), qpFiles.length ? 'warn' : 'ok');
        renderQpDirChips();
        syncQpSelectionAndButtons();
        if (!pane) return;
        const hideSide = qpDiffListCollapsed || qpDiffExpanded;
        pane.style.display = hideSide ? 'none' : 'flex';
        const splEl = q('#gwQpDiffSplitter');
        if (splEl) splEl.style.display = hideSide ? 'none' : '';
        const splitWrap = q('#gwQpDiffSplit');
        if (splitWrap) splitWrap.style.gridTemplateColumns = hideSide ? 'minmax(0,1fr)' : 'var(--qp-files-w,240px) 6px minmax(0,1fr)';
        const vis = getVisibleQpDiffFiles();
        if (!vis.length) {
          pane.innerHTML = `<div style="font-size:11px;color:var(--muted);padding:8px;">${esc(azuT('gw.github.qp_filter_empty', '無符合條件的變更檔案'))}</div>`;
          return;
        }
        pane.innerHTML = vis.map(f => {
          const fp = String(f.path || '');
          const slash = fp.lastIndexOf('/');
          const baseName = slash >= 0 ? fp.slice(slash + 1) : fp;
          const dirName = slash >= 0 ? fp.slice(0, slash) : '';
          const active = fp === qpDiffPath;
          const checked = qpSelectedSet.has(fp);
          const stMeta = (typeof window.azuGitStatusMeta === 'function')
            ? window.azuGitStatusMeta(f.code, f.untracked)
            : { code: f.untracked ? 'U' : (String(f.code || '').trim() || '?'), title: String(f.code || ''), untracked: Boolean(f.untracked) };
          const badgeCode = stMeta.code;
          const badgeTitle = stMeta.title;
          const pillCls = f.staged ? 'ok' : (stMeta.untracked ? 'warn' : 'local');
          const stgAct = f.staged ? 'unstage' : 'stage';
          const stgTitle = f.staged ? azuT('gw.github.qp_unstage_file', '取消暫存此檔案') : azuT('gw.github.qp_stage_file', '暫存此檔案');
          const stgSym = f.staged ? '−' : '+';
          return `<div class="gw-qp-file-row${active ? ' is-active' : ''}" data-qp-side-file="${esc(fp)}" title="${esc(fp)}">` +
            `<input type="checkbox" class="gw-qp-file-chk" data-qp-chk="${esc(fp)}"${checked ? ' checked' : ''} style="margin:0;flex:0 0 auto;cursor:pointer;" />` +
            `<span class="azu-pill ${pillCls}" title="${esc(badgeTitle)}"${stMeta.titleKey ? ` data-azu-ui-title="${esc(stMeta.titleKey)}" data-azu-ui-title-fb="${esc(stMeta.titleFb || badgeTitle)}"` : ''} style="font-size:9.5px;padding:0 4px;flex:0 0 auto;">${esc(badgeCode)}</span>` +
            `<div style="flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">` +
              `<span class="mono" style="color:var(--text);">${esc(baseName)}</span>` +
              (dirName ? ` <span class="mono" style="font-size:10px;color:var(--muted);">${esc(dirName)}</span>` : '') +
            `</div>` +
            `<span class="gw-qp-file-acts">` +
              `<button type="button" class="gw-qp-act-btn danger" data-qp-discard="${esc(fp)}" title="${esc(azuT('gw.github.qp_discard_file_title', '捨棄此檔案變更（會先備份）'))}">${azuSvg("undo", "12px", "↶")}</button>` +
              `<button type="button" class="gw-qp-act-btn mono" data-qp-stage="${esc(fp)}" data-qp-act="${stgAct}" title="${stgTitle}" style="font-weight:700;">${stgSym}</button>` +
            `</span>` +
          `</div>`;
        }).join('');
        pane.querySelectorAll('.gw-qp-file-row').forEach(row => {
          row.onclick = (e) => {
            if (e.target && e.target.closest && e.target.closest('button,input')) return;
            openQpFileDiff(row.dataset.qpSideFile);
          };
        });
        pane.querySelectorAll('.gw-qp-file-chk').forEach(chk => {
          chk.onchange = () => {
            const fp = chk.dataset.qpChk || '';
            if (chk.checked) qpSelectedSet.add(fp);
            else qpSelectedSet.delete(fp);
            syncQpSelectionAndButtons();
          };
        });
        pane.querySelectorAll('[data-qp-discard]').forEach(btn => {
          btn.onclick = async (e) => {
            e.stopPropagation();
            await runQpDiscardPaths([btn.dataset.qpDiscard]);
          };
        });
        pane.querySelectorAll('[data-qp-stage]').forEach(btn => {
          btn.onclick = async (e) => {
            e.stopPropagation();
            const fp = btn.dataset.qpStage;
            const unstage = btn.dataset.qpAct === 'unstage';
            try {
              await api('/api/git-wb/stage', { target_dir: tgt, path: fp, unstage });
              didMutate = true;
              ctrl.appendLog([`$ git ${unstage ? 'restore --staged' : 'add'} -- ${fp}`]);
              await refreshQpFilesList();
            } catch (err) { toast(err.message || azuT('common.shared.stage_operation_failed', '暫存操作失敗'), true); }
          };
        });
      };

      const openQpFileDiff = async (fp) => {
        if (!fp) return;
        qpDiffPath = fp;
        setQpPartialBtn(null);
        if (ctrl.setRightTab) ctrl.setRightTab('diff');
        renderQpDiffSideList();
        if (q('#gwQpDiffTitle')) {
          q('#gwQpDiffTitle').textContent = fp;
          q('#gwQpDiffTitle').title = fp;
        }
        if (q('#gwQpDiffStat')) q('#gwQpDiffStat').innerHTML = '';
        if (q('#gwQpDiffToolbar')) q('#gwQpDiffToolbar').innerHTML = '';
        const mount = q('#gwQpDiffMount');
        if (!mount) return;
        mount.innerHTML = `<div class="gw-diff-placeholder" style="padding:18px;">${esc(azuT('gw.github.qp_diff_loading', '載入檔案 Diff 中…'))}</div>`;
        try {
          const dr = await api('/api/git-wb/file-diff', { target_dir: tgt, path: fp });
          if (qpDiffPath !== fp) return;
          const stEl = q('#gwQpDiffStat');
          if (stEl && dr && dr.diff) {
            let adds = 0, dels = 0;
            for (const ln of String(dr.diff).split(/\r?\n/)) {
              if (ln.startsWith('+') && !ln.startsWith('+++ ')) adds++;
              else if (ln.startsWith('-') && !ln.startsWith('--- ')) dels++;
            }
            stEl.innerHTML = (adds || dels)
              ? `<span class="azu-pill ok" style="padding:0 5px;font-size:10px;">+${adds}</span><span class="azu-pill err" style="padding:0 5px;font-size:10px;">-${dels}</span>`
              : '';
          }
          renderDiffViewer(mount, dr, azuT('common.shared.no_text_diff_may_be_a_binary_fil', '此檔案無文字差異（可能為二進位檔或空白變更）。'), {
            toolbarTarget: q('#gwQpDiffToolbar'),
            allowRevertBlock: true,
            allowDiscard: true,
            onFileChange: (pathKey, nextText, curObj) => {
              const cnt = Number((curObj && curObj._revertCount) || 0);
              setQpPartialBtn(cnt > 0 ? { path: pathKey || fp, content: nextText, count: cnt } : null);
            },
            onDiscardClick: async () => {
              await runQpDiscardPaths([fp]);
            },
          });
        } catch (err) {
          if (qpDiffPath !== fp) return;
          if (q('#gwQpDiffToolbar')) q('#gwQpDiffToolbar').innerHTML = '';
          mount.innerHTML = `<div class="gw-diff-placeholder" style="padding:18px;">${esc(err.message || azuT('gw.github.qp_diff_read_failed', '讀取差異失敗'))}</div>`;
        }
      };

      const stepQpDiffFile = (delta) => {
        const vis = getVisibleQpDiffFiles();
        if (!vis.length) return;
        const idx = Math.max(0, vis.findIndex(f => f.path === qpDiffPath));
        const nxt = vis[(idx + delta + vis.length) % vis.length];
        if (nxt) openQpFileDiff(nxt.path);
      };

      if (q('#gwQpFocusDiffBtn')) q('#gwQpFocusDiffBtn').onclick = () => { if (ctrl.setRightTab) ctrl.setRightTab('diff'); };
      if (q('#gwQpToggleListBtn')) {
        q('#gwQpToggleListBtn').onclick = () => {
          qpDiffListCollapsed = !qpDiffListCollapsed;
          try { localStorage.setItem('azu_gw_qp_files_collapsed', qpDiffListCollapsed ? '1' : '0'); } catch (_) {}
          q('#gwQpToggleListBtn').textContent = qpDiffListCollapsed ? azuT('common.shared.expand_list', '展開清單') : azuT('common.shared.collapse_list', '收合清單');
          renderQpDiffSideList();
        };
      }
      if (q('#gwQpExpandDiffBtn')) {
        q('#gwQpExpandDiffBtn').onclick = () => {
          qpDiffExpanded = !qpDiffExpanded;
          const eb = q('#gwQpExpandDiffBtn');
          const lbl = qpDiffExpanded ? azuT('gw.github.qp_restore_split', '還原分欄') : azuT('common.shared.expand_view', '放大檢視');
          eb.title = lbl;
          eb.setAttribute('aria-label', lbl);
          eb.innerHTML = `<span data-svg="${qpDiffExpanded ? 'textareaCollapse' : 'textareaExpand'}"></span>`;
          if (window.azuHydrateSvgs) window.azuHydrateSvgs(eb);
          renderQpDiffSideList();
        };
      }
      if (q('#gwQpSelAllBtn')) {
        q('#gwQpSelAllBtn').onclick = () => {
          getVisibleQpDiffFiles().forEach(f => qpSelectedSet.add(String(f.path || '')));
          renderQpDiffSideList();
        };
      }
      if (q('#gwQpSelNoneBtn')) {
        q('#gwQpSelNoneBtn').onclick = () => {
          getVisibleQpDiffFiles().forEach(f => qpSelectedSet.delete(String(f.path || '')));
          renderQpDiffSideList();
        };
      }
      if (q('#gwQpSelInvBtn')) {
        q('#gwQpSelInvBtn').onclick = () => {
          getVisibleQpDiffFiles().forEach(f => {
            const fp = String(f.path || '');
            if (qpSelectedSet.has(fp)) qpSelectedSet.delete(fp);
            else qpSelectedSet.add(fp);
          });
          renderQpDiffSideList();
        };
      }
      if (q('#gwQpDiscardSelBtn')) q('#gwQpDiscardSelBtn').onclick = () => runQpDiscardPaths(getQpSelectedPaths());
      if (q('#gwQpPrevFileBtn')) q('#gwQpPrevFileBtn').onclick = () => stepQpDiffFile(-1);
      if (q('#gwQpNextFileBtn')) q('#gwQpNextFileBtn').onclick = () => stepQpDiffFile(1);
      if (q('#gwQpDiffFilterInp')) {
        q('#gwQpDiffFilterInp').oninput = (ev) => {
          qpDiffFilter = String(ev.target.value || '');
          renderQpDiffSideList();
        };
      }
      if (q('#gwQpApplyPartialBtn')) {
        q('#gwQpApplyPartialBtn').onclick = async () => {
          if (!qpPendingPartial) return;
          const target = qpPendingPartial;
          try {
            const r = await api('/api/git-wb/apply-file-text', { target_dir: tgt, path: target.path, content: target.content });
            didMutate = true;
            setQpPartialBtn(null);
            ctrl.appendLog([`$ partial revert (${target.count} block(s)) -- ${target.path}${r && r.backup_rel ? ' (backup: ' + r.backup_rel + ')' : ''}`]);
            toast(azuT('gw.github.qp_partial_done_toast', '已備份並套用局部區塊還原'));
            await refreshQpFilesList();
            if (qpFiles.some(x => x.path === target.path)) {
              await openQpFileDiff(target.path);
            } else if (qpFiles.length) {
              await openQpFileDiff(qpFiles[0].path);
            } else if (q('#gwQpDiffMount')) {
              q('#gwQpDiffMount').innerHTML = `<div class="gw-diff-placeholder" style="padding:18px;">${esc(azuT('gw.github.qp_clean_placeholder', '工作區已乾淨，目前無未提交變更。'))}</div>`;
            }
          } catch (err) { toast(err.message || azuT('gw.github.qp_partial_failed', '套用局部還原失敗'), true); }
        };
      }

      const refreshQpFilesList = async () => {
        try {
          const ins = await api('/api/git-wb/inspect', { target_dir: tgt });
          const prevSet = qpSelectedSet;
          qpFiles = (ins && Array.isArray(ins.files)) ? ins.files : [];
          const nextSet = new Set();
          qpFiles.forEach(f => {
            const fp = String(f.path || '');
            if (prevSet.has(fp) || !prevSet.size) nextSet.add(fp);
          });
          qpSelectedSet = nextSet;
          if (!qpFiles.length) {
            step1Done = true;
            ctrl.setStepState('1', 'ok', azuT('common.shared.clean_2', '工作區乾淨'), 'ok');
            if (q('#gwQpStep1Btn')) q('#gwQpStep1Btn').disabled = true;
            if (q('#gwQpCommitMsg')) q('#gwQpCommitMsg').disabled = true;
            if (q('#gwQpFilesSummary')) q('#gwQpFilesSummary').style.display = 'none';
            if (q('#gwQpPrefixRow')) q('#gwQpPrefixRow').style.display = 'none';
          } else {
            ctrl.setStepState('1', 'warn', azuT('gw.github.changes_count_badge', { count: qpFiles.length }, '{count} 個變更'), 'warn');
          }
          renderQpDiffSideList();
        } catch (err) { toast(err.message || azuT('gw.github.qp_refresh_list_failed', '重新整理清單失敗'), true); }
      };

      renderQpDiffSideList();
      if (qpFiles.length) openQpFileDiff(qpFiles[0].path);
      if (q('#gwQpStageOnlyBtn')) {
        q('#gwQpStageOnlyBtn').onclick = async () => {
          const msg = ((q('#gwQpCommitMsg') && q('#gwQpCommitMsg').value) || '').trim();
          if (!msg) { toast(azuT('common.shared.please_enter_a_commit_message', '請輸入 Commit 訊息'), true); if (q('#gwQpCommitMsg')) q('#gwQpCommitMsg').focus(); return; }
          await withBtnBusy(q('#gwQpStageOnlyBtn'), azuT('gw.github.qp_busy_committing', '提交中…'), async () => {
            ctrl.appendLog([`$ git commit -m ${JSON.stringify(msg)}`]);
            try {
              await api('/api/git-wb/commit', { target_dir: tgt, message: msg, stage_all: false });
              didMutate = true;
              state.repoTreeFiles = null;
              toast(azuT('gw.github.qp_committed_staged_toast', '已提交已暫存的檔案'));
              await refreshQpFilesList();
            } catch (err) {
              toast(err.message || azuT('gw.github.qp_commit_failed', '提交失敗'), true);
              ctrl.appendLog(['[ERR] ' + (err.message || azuT('gw.github.qp_commit_failed', '提交失敗'))]);
            }
          });
        };
      }

              ctrl.backdrop.querySelectorAll('[data-qp-prefix]').forEach((chip) => {
        chip.onclick = () => {
          const inp = q('#gwQpCommitMsg');
          if (!inp || inp.disabled) return;
          const px = chip.getAttribute('data-qp-prefix') || '';
          const cur = inp.value.trim().replace(/^(?:feat|fix|docs|refactor|chore|style|test|perf):\s*/i, '');
          inp.value = px + ' ' + cur;
          inp.focus();
          inp.setSelectionRange(inp.value.length, inp.value.length);
        };
      });

      const stopPoll = () => {
        if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
      };

      const updateSyncLabel = () => {
        const base = (q('#gwQpBase') && q('#gwQpBase').value) || initBase || '';
        if (q('#gwQpSyncBranch')) q('#gwQpSyncBranch').textContent = base || azuT('gw.github.qp_target_branch_default', '目標分支');
        if (ctrl.setStepLabel) ctrl.setStepLabel('4', base ? azuT('gw.github.qp_step4_label_base', { base }, '同步本機 {base}') : azuT('gw.github.qp_step4_label_default', '同步目標分支'));
      };
      const runTracked = async (fn) => {
        busyCount++;
        try { return await fn(); }
        finally { busyCount = Math.max(0, busyCount - 1); }
      };
      if (q('#gwQpBase')) q('#gwQpBase').addEventListener('change', updateSyncLabel);

      const pollPrChecks = async (once) => {
        stopPoll();
        if (!activePr || !activePr.number || ctrl.isClosed()) return;
        try {
          const res = await api('/api/git-wb/gh-item-detail', { target_dir: tgt, kind: 'pr', ref: String(activePr.number), include_log: false });
          if (ctrl.isClosed()) return;
          const d = res.detail || {};
          if (d.url && activePr && !activePr.url) { activePr.url = d.url; syncOpenGhBtn(d.url); }
          const checks = Array.isArray(d.statusCheckRollup) ? d.statusCheckRollup : [];
          const sum = summarizePrChecks(checks);
          if (!sum || !sum.total) {
            ctrl.setStepState('3', '', azuT('gw.github.qp_no_ci_checks', '無 CI 檢查'), '');
            ctrl.setTermState(azuT('common.status.ready', '就緒'), '');
            return;
          }
          const sig = checks.map(c => `${c.name || c.context || ''}:${c.status || c.state || ''}:${c.conclusion || ''}`).join('|');
          if (sig !== lastCheckSig) {
            lastCheckSig = sig;
            ctrl.appendLog([['[CI] PR #' + activePr.number, sum.label].join(' · ')].concat(
              checks.map(c => {
                const info = classifyPrCheck(c);
                return `  - [${info.label}] ${c.name || c.context || 'check'}`;
              })
            ));
          }
          if (sum.cls === 'ok') {
            ctrl.setStepState('3', 'ok', sum.label, 'ok');
            ctrl.setTermState(azuT('gw.github.qp_ci_passed', 'CI 通過'), 'ok');
          } else if (sum.fail > 0 || sum.cls === 'err') {
            ctrl.setStepState('3', 'err', sum.label, 'err');
            ctrl.setTermState(azuT('gw.github.qp_ci_failed', 'CI 失敗'), 'err');
          } else {
            ctrl.setStepState('3', 'warn', sum.label, 'warn');
            ctrl.setTermState(azuT('gw.github.qp_ci_checking', 'CI 檢查中…'), 'warn');
            if (!once && !ctrl.isClosed()) {
              pollTimer = setTimeout(() => pollPrChecks(false), 4000);
            }
          }
        } catch (err) {
          if (!ctrl.isClosed()) {
            ctrl.appendLog(['[CI]', azuT('gw.github.qp_ci_read_failed', '讀取檢查狀態失敗'), err.message || err].join(' '));
          }
        }
      };

      const runStep1 = async () => {
        if (step1Done) return true;
        const msg = (q('#gwQpCommitMsg') && q('#gwQpCommitMsg').value.trim()) || '';
        if (!msg) {
          toast(azuT('common.shared.please_enter_a_commit_message', '請輸入 Commit 訊息'), true);
          if (q('#gwQpCommitMsg')) q('#gwQpCommitMsg').focus();
          return false;
        }
        let ok = false;
        const selPaths = getQpSelectedPaths();
        if (qpFiles.length > 0 && !selPaths.length) {
          toast(azuT('gw.github.qp_select_commit_file', '請至少勾選一個要提交的檔案'), true);
          return false;
        }
        const commitAll = qpFiles.length === 0 || selPaths.length === qpFiles.length;
        await runTracked(() => withBtnBusy(q('#gwQpStep1Btn'), azuT('gw.github.qp_busy_committing', '提交中…'), async () => {
          if (ctrl.setRightTab) ctrl.setRightTab('term');
          ctrl.setStepState('1', 'warn', azuT('gw.github.qp_busy_committing', '提交中…'), 'warn');
          ctrl.setTermState(azuT('common.shared.running', '執行中…'), 'warn');
          ctrl.appendLog([commitAll
            ? `$ git add -A && git commit -m ${JSON.stringify(msg)}`
            : `$ git add (${selPaths.length} file(s)) && git commit -m ${JSON.stringify(msg)}`]);
          try {
            const payload = commitAll
              ? { target_dir: tgt, message: msg, stage_all: true }
              : { target_dir: tgt, message: msg, stage_all: false, paths: selPaths };
            const res = await api('/api/git-wb/commit', payload);
            didMutate = true;
            ok = true;
            state.repoTreeFiles = null;
            if (res && res.output) ctrl.appendLog(res.output);
            ctrl.setTermState(azuT('common.shared.done', '完成'), 'ok');
            if ($('commitMsgInp')) { $('commitMsgInp').value = ''; syncCommitLen(); }
            await refreshQpFilesList();
            if (!qpFiles.length) {
              step1Done = true;
              ctrl.setStepState('1', 'ok', azuT('gw.github.qp_committed_badge', '已提交'), 'ok');
              ctrl.focusStep('2');
            } else {
              toast(azuT('gw.github.qp_committed_sel_toast', { count: qpFiles.length }, '已提交勾選檔案 ({count})'));
              if (qpFiles.length) openQpFileDiff(qpFiles[0].path);
            }
          } catch (err) {
            ctrl.appendLog(['[ERROR]', err.message || azuT('common.shared.commit_failed', 'Commit 失敗')].join(' '));
            ctrl.setStepState('1', 'err', azuT('common.shared.failed', '失敗'), 'err');
            ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'err');
            toast(err.message || azuT('common.shared.commit_failed', 'Commit 失敗'), true);
          }
        }));
        if (ok && q('#gwQpStep1Btn')) q('#gwQpStep1Btn').disabled = true;
        return ok;
      };

      const runStep2 = async () => {
        const head = (q('#gwQpHead') && q('#gwQpHead').value.trim()) || '';
        const base = (q('#gwQpBase') && q('#gwQpBase').value.trim()) || '';
        const title = (q('#gwQpTitle') && q('#gwQpTitle').value.trim()) || '';
        const fill = !!(q('#gwQpFill') && q('#gwQpFill').checked);
        const draft = !!(q('#gwQpDraft') && q('#gwQpDraft').checked);
        if (!title && !fill) { toast(azuT('gw.github.qp_enter_pr_title', '請輸入 PR 標題'), true); return false; }
        if (head && base && head === base) { toast(azuT('gw.github.qp_same_branch_err', '來源分支與目標分支不可相同'), true); return false; }

        let ok = false;
        await runTracked(() => withBtnBusy(q('#gwQpStep2Btn'), azuT('gw.github.qp_busy_push_pr', '推送與建立中…'), async () => {
          ctrl.setStepState('2', 'warn', azuT('gw.github.qp_busy_push_pr', '推送與建立中…'), 'warn');
          ctrl.setTermState(azuT('common.shared.running', '執行中…'), 'warn');
          try {
            if (!head || head === curBranch) {
              ctrl.appendLog(`$ git push origin ${curBranch || ''}`.trim());
              const prPush = await api('/api/git-wb/push', { target_dir: tgt });
              didMutate = true;
              if (prPush && prPush.output) ctrl.appendLog(prPush.output);
            }
            const cmdParts = ['gh pr create'];
            if (head) cmdParts.push('--head', head);
            if (base) cmdParts.push('--base', base);
            if (title) cmdParts.push('--title', JSON.stringify(title));
            if (fill) cmdParts.push('--fill');
            if (draft) cmdParts.push('--draft');
            ctrl.appendLog(`$ ${cmdParts.join(' ')}`);

            const res = await api('/api/git-wb/gh-pr-create', { target_dir: tgt, title, head, base, fill, draft });
            didMutate = true;
            ok = true;
            const outText = String((res && res.output) || '').trim();
            if (outText) ctrl.appendLog(outText);

            const urlMatch = outText.match(/https?:\/\/\S+\/pull\/(\d+)/);
            const m = urlMatch || outText.match(/\/pull\/(\d+)/);
            if (m) {
              activePr = { number: Number(m[1]), title: title || head, headRefName: head, baseRefName: base, url: urlMatch ? urlMatch[0] : '' };
            } else {
              const ov = await api('/api/git-wb/gh-overview', { target_dir: tgt });
              const found = ((ov && ov.prs) || []).find(p => p.headRefName === head && (!base || p.baseRefName === base));
              if (found) activePr = found;
            }

            ctrl.setStepState('2', 'ok', activePr ? ('#' + activePr.number) : azuT('gw.github.qp_pr_created_badge', '已建立 PR'), 'ok');
            ctrl.setOverallBadge(activePr ? ('PR #' + activePr.number) : azuT('gw.github.qp_pr_created_overall', 'PR 已建立'), 'ok');
            ctrl.setTermState(azuT('common.shared.done', '完成'), 'ok');

            if (activePr && q('#gwQpPrInfo')) {
              q('#gwQpPrInfo').textContent = `#${activePr.number} ${activePr.title || ''} (${activePr.headRefName || head} → ${activePr.baseRefName || base})`;
            }
            if (q('#gwQpRecheckBtn')) q('#gwQpRecheckBtn').disabled = !activePr;
            if (q('#gwQpMergeBtn')) q('#gwQpMergeBtn').disabled = !activePr;
            syncOpenGhBtn(activePr && activePr.url);
            if (activePr) {
              lastCheckSig = '';
              pollPrChecks(false);
            }
            if (typeof loadGithubOverview === 'function') {
              loadGithubOverview({ silent: true }).catch(() => {});
            }
            ctrl.focusStep('3');
          } catch (err) {
            ctrl.appendLog(['[ERROR]', err.message || azuT('gw.github.qp_push_pr_failed', 'Push / 建立 PR 失敗')].join(' '));
            ctrl.setStepState('2', 'err', azuT('common.shared.failed', '失敗'), 'err');
            ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'err');
            if (!(typeof window.gwHandleGitActionError === 'function' && window.gwHandleGitActionError(err && err.message, { action: 'push' }))) {
              toast(err.message || azuT('gw.github.qp_create_pr_failed', '建立 PR 失敗'), true);
            }
          }
        }));
        return ok;
      };

      if (q('#gwQpStep1Btn')) q('#gwQpStep1Btn').onclick = runStep1;
      if (q('#gwQpStep2Btn')) q('#gwQpStep2Btn').onclick = runStep2;
      if (q('#gwQpOneClickBtn')) {
        q('#gwQpOneClickBtn').onclick = () => withBtnBusy(q('#gwQpOneClickBtn'), azuT('common.shared.running', '執行中…'), async () => {
          if (await runStep1()) await runStep2();
        });
      }
      if (q('#gwQpRecheckBtn')) q('#gwQpRecheckBtn').onclick = () => { lastCheckSig = ''; pollPrChecks(false); };
      if (q('#gwQpMergeBtn')) {
        q('#gwQpMergeBtn').onclick = async () => {
          if (!activePr || !activePr.number) return;
          const method = (q('#gwQpMergeMethod') && q('#gwQpMergeMethod').value) || 'merge';
          const deleteBranch = q('#gwQpDeleteBranch') ? !!q('#gwQpDeleteBranch').checked : true;
          const dirLabel = `${activePr.headRefName || ''} → ${activePr.baseRefName || ''}`;
          const mergeBody = deleteBranch
            ? azuT('gw.github.qp_merge_confirm_del', { num: activePr.number, dir: dirLabel, method: method.toUpperCase() }, '確定合併 PR #{num} ({dir}, {method})？合併後將一併刪除來源分支（--delete-branch）。')
            : azuT('gw.github.qp_merge_confirm_keep', { num: activePr.number, dir: dirLabel, method: method.toUpperCase() }, '確定合併 PR #{num} ({dir}, {method})？合併後將保留來源分支。');
          const ok = await confirmDialog(mergeBody, { title: azuT('gw.github.qp_merge_confirm_title', '確認合併 Pull Request'), confirmText: azuT('gw.github.pr_merge_btn', '合併 PR'), danger: true, confirmKey: 'git_wb.merge_pr', allowDontAsk: true });
          if (!ok) return;
          stopPoll();
          await runTracked(() => withBtnBusy(q('#gwQpMergeBtn'), azuT('gw.github.busy_merging', '合併中…'), async () => {
            ctrl.setStepState('3', 'warn', azuT('gw.github.busy_merging', '合併中…'), 'warn');
            ctrl.setTermState(azuT('gw.github.busy_merging', '合併中…'), 'warn');
            ctrl.appendLog(`$ gh pr merge #${activePr.number} --${method}${deleteBranch ? ' --delete-branch' : ''}`);
            try {
              const res = await api('/api/git-wb/gh-pr-merge', { target_dir: tgt, number: activePr.number, method, delete_branch: deleteBranch });
              didMutate = true;
              prMerged = true;
              if (res && res.output) ctrl.appendLog(res.output);
              ctrl.appendLog(azuT('gw.github.qp_merged_log', { num: activePr.number }, 'PR #{num} 已合併完成'));
              ctrl.setStepState('3', 'ok', azuT('gw.github.qp_merged_badge', '已合併'), 'ok');
              ctrl.setStepState('4', '', azuT('gw.github.qp_sync_ready_badge', '可同步'), '');
              ctrl.setOverallBadge(azuT('gw.github.qp_merged_badge', '已合併'), 'ok');
              ctrl.setTermState(azuT('gw.github.qp_merge_success', '合併成功'), 'ok');
              if (ctrl.setDoneBtn) ctrl.setDoneBtn(azuT('gw.github.qp_done_and_close', '完成並關閉'), 'primary');
              const syncBtn = q('#gwQpSyncBtn');
              if (syncBtn) {
                syncBtn.disabled = false;
                syncBtn.classList.add('primary');
                syncBtn.title = azuT('gw.github.qp_sync_unlocked_title', '切換回目標分支並執行 git pull --ff-only');
              }
              if (q('#gwQpSyncHint')) q('#gwQpSyncHint').style.display = 'none';
              toast(azuT('gw.github.qp_merged_log', { num: activePr.number }, 'PR #{num} 已合併完成'));
              if (typeof inspectRepo === 'function') inspectRepo().catch(() => {});
              if (typeof loadGithubOverview === 'function') loadGithubOverview({ silent: true }).catch(() => {});
              ctrl.focusStep('4');
            } catch (err) {
              ctrl.appendLog(['[ERROR]', err.message || azuT('gw.github.qp_merge_failed', '合併 PR 失敗')].join(' '));
              ctrl.setStepState('3', 'err', azuT('gw.github.qp_merge_failed_badge', '合併失敗'), 'err');
              ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'err');
              toast(err.message || azuT('gw.github.qp_merge_failed', '合併 PR 失敗'), true);
            }
          }));
          if (prMerged && q('#gwQpMergeBtn')) q('#gwQpMergeBtn').disabled = true;
        };
      }
      if (q('#gwQpSyncBtn')) {
        q('#gwQpSyncBtn').onclick = () => {
          if (!prMerged) return;
          return runTracked(() => withBtnBusy(q('#gwQpSyncBtn'), azuT('gw.github.qp_busy_syncing', '同步中…'), async () => {
            const base = (q('#gwQpBase') && q('#gwQpBase').value) || initBase || '';
            if (!base) { toast(azuT('gw.github.qp_no_target_branch', '未指定目標分支'), true); return; }
            ctrl.setStepState('4', 'warn', azuT('gw.github.qp_busy_syncing', '同步中…'), 'warn');
            ctrl.setTermState(azuT('gw.github.qp_busy_syncing', '同步中…'), 'warn');
            try {
              ctrl.appendLog(`$ git checkout ${base}`);
              const sw = await api('/api/git-wb/branch-switch', { target_dir: tgt, name: base });
              didMutate = true;
              if (sw && sw.output) ctrl.appendLog(sw.output);
              ctrl.appendLog(`$ git pull --ff-only origin ${base}`);
              const pl = await api('/api/git-wb/pull', { target_dir: tgt });
              if (pl && pl.output) ctrl.appendLog(pl.output);
              ctrl.setStepState('4', 'ok', azuT('common.shared.synced', '已同步'), 'ok');
              ctrl.setTermState(azuT('common.shared.all_done', '全部完成'), 'ok');
              toast(azuT('gw.github.qp_synced_toast', { branch: base }, '{branch} 已同步完成'));
              if (typeof inspectRepo === 'function') inspectRepo().catch(() => {});
              if (typeof loadGithubOverview === 'function') loadGithubOverview({ silent: true }).catch(() => {});
            } catch (err) {
              ctrl.appendLog(['[ERROR]', err.message || azuT('common.shared.sync_failed', '同步失敗')].join(' '));
              ctrl.setStepState('4', 'err', azuT('common.shared.failed', '失敗'), 'err');
              ctrl.setTermState(azuT('common.shared.failed', '失敗'), 'err');
              toast(err.message || azuT('common.shared.sync_failed', '同步失敗'), true);
            }
          }));
        };
      }
      if (activePr) pollPrChecks(false);
    },
  });
}
if ($('ghQuickPrBtn')) $('ghQuickPrBtn').onclick = openQuickPrWizard;
$('ghRelCreateBtn').onclick = async () => {
  const tag = $('ghRelTag').value.trim();
  if (!tag) { toast(azuT('gw.release.tag_required'), true); return; }
  await withBtnBusy($('ghRelCreateBtn'), '', async () => {
    try {
      await api('/api/git-wb/gh-draft-release', { target_dir: $('targetDir').value.trim(), tag, title: $('ghRelTitle').value.trim() });
      $('ghRelTag').value = '';
      $('ghRelTitle').value = '';
      toast(azuT('gw.release.draft_created_toast'));
      await loadGithubOverview();
    } catch (err) { toast(err.message || azuT('gw.release.create_failed'), true); }
  });
};
$('ghSecSetBtn').onclick = async () => {
  const name = $('ghSecName').value.trim();
  const value = $('ghSecVal').value;
  if (!name || !value) { toast(azuT('gw.secret.name_value_required'), true); return; }
  await withBtnBusy($('ghSecSetBtn'), '', async () => {
    try {
      await api('/api/git-wb/gh-secret-set', { target_dir: $('targetDir').value.trim(), name, value });
      $('ghSecName').value = '';
      $('ghSecVal').value = '';
      toast(azuT('gw.secret.saved_toast'));
      await loadGithubOverview();
    } catch (err) { toast(err.message || azuT('gw.secret.save_failed'), true); }
  });
};

// =========================================================
// Stepper Modal Wizards: Tag & Quick Release, Safe Sync, Init Repo
// =========================================================
async function openTagReleaseWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    toast(azuT('gw.github.wizard_not_loaded', '精靈元件尚未載入'), true);
    return;
  }
  if (window.gwEnsureFreshState) await window.gwEnsureFreshState();
  const tgt = $('targetDir').value.trim();
  const curBranch = (state.data && state.data.branch) || 'HEAD';
  const dirtyCnt = (state.data && state.data.summary && state.data.summary.dirty_files) || 0;
  const headCommit = (state.commits && state.commits[0]) || (state.data && state.data.commits && state.data.commits[0]) || null;
  const handoff = state.releaseHandoff || null;
  const initTag = ($('newTagName') && $('newTagName').value.trim()) || (handoff && handoff.tagName) || '';
  const initMsg = ($('newTagMsg') && $('newTagMsg').value.trim()) || (handoff && handoff.tagMsg) || '';
  const useHandoff = Boolean(handoff && (!initTag || handoff.tagName === initTag || handoff.version === initTag));
  const initRelTitle = useHandoff ? (handoff.releaseTitle || '') : '';
  const initRelNotes = useHandoff ? (handoff.releaseNotes || '') : '';
  const initPrerelease = useHandoff && typeof handoff.prerelease === 'boolean'
    ? handoff.prerelease
    : /(?:^|[-._])(alpha|beta|preview|pre|rc|dev)(?:[-._0-9]*)$|\d(?:a|b|c|rc)\d+$/i.test(String(initTag || '').split('+')[0]);
  let didMutate = false;

  window.azuOpenStepperModal({
    id: 'gwTagReleaseBackdrop',
    title: azuT('gw.github.tr_title', 'Tag 與快速發版精靈'),
    icon: 'tag',
    overallBadge: dirtyCnt > 0 ? { text: azuT('gw.github.uncommitted_count_badge', { count: dirtyCnt }, '{count} 個未提交變更'), cls: 'warn' } : { text: curBranch, cls: 'ok' },
    headerActionsHtml: `<button type="button" id="gwTrOneClickBtn" class="azu-btn small primary">${esc(azuT('gw.github.tr_one_click_24', '一鍵執行 2→4'))}</button>`,
    splitKey: 'gw_tag_release_left',
    initialFocusStep: '2',
    initialLog: azuT('gw.github.tr_init_log_base', { tgt, branch: curBranch }, '目標儲存庫：{tgt}\n目前分支：{branch}') + (headCommit ? ` · HEAD ${headCommit.short} (${headCommit.subject})` : '') + (dirtyCnt > 0 ? azuT('gw.github.tr_init_log_dirty', { count: dirtyCnt }, '\n注意：工作區尚有 {count} 個未提交變更。') : azuT('gw.github.tr_init_log_clean', '\n工作區乾淨，可安心建立 Tag 與發版草稿。')),
    footHint: azuT('gw.github.tr_foot_hint', '可逐步執行或點擊右上角「一鍵執行 2→4」完成打標、推送與建立草稿。'),
    steps: [
      {
        id: '1',
        label: azuT('gw.github.tr_step1_label', '確認狀態'),
        title: azuT('gw.github.tr_step1_title', '確認目前分支與最新 Commit'),
        state: dirtyCnt > 0 ? 'warn' : 'ok',
        badge: dirtyCnt > 0 ? azuT('gw.github.uncommitted_short_badge', { count: dirtyCnt }, '{count} 個未提交') : azuT('common.shared.clean_2', '工作區乾淨'),
        badgeCls: dirtyCnt > 0 ? 'warn' : 'ok',
        desc: headCommit ? `HEAD：${headCommit.short} · ${headCommit.subject}` : azuT('gw.github.tr_no_commit', '尚未偵測到 Commit'),
        bodyHtml: `<div style="font-size:12px;color:var(--muted);">${esc(azuT('gw.github.tr_branch_prefix', '分支：'))}<code class="mono">${esc(curBranch)}</code></div>`,
      },
      {
        id: '2',
        label: azuT('common.shared.create_tag', '建立 Tag'),
        title: azuT('gw.github.tr_step2_title', '建立本機 Annotated Tag'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.tr_step2_desc', '建立附帶說明的本機版本標籤（git tag -a）。'),
        bodyHtml: [
          `<input id="gwTrTagName" class="azu-input mono" placeholder="${esc(azuT('gw.github.tr_tag_name_ph', 'Tag 名稱（如 v1.2.0）'))}" value="${esc(initTag)}" />`,
          `<input id="gwTrTagMsg" class="azu-input" placeholder="${esc(azuT('gw.github.tr_tag_msg_ph', 'Tag 說明（選填，預設 Release <tag>）'))}" value="${esc(initMsg)}" />`,
          `<button type="button" id="gwTrStep2Btn" class="azu-btn small primary">${esc(azuT('gw.github.tr_step2_btn', '建立本機 Tag'))}</button>`,
        ].join(''),
      },
      {
        id: '3',
        label: azuT('gw.github.tr_step3_label', '推送 Tag'),
        title: azuT('gw.github.tr_step3_title', '推送 Tag 至遠端 origin'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.tr_step3_desc', '執行 git push origin <tag> 讓 GitHub 與 Actions 可識別該標籤。'),
        bodyHtml: `<div class="azu-row" style="gap:6px;flex-wrap:wrap;"><button type="button" id="gwTrStep3Btn" class="azu-btn small primary">${esc(azuT('gw.github.tr_step3_btn', '推送 Tag 至遠端'))}</button><button type="button" id="gwTrActionsBtn" class="azu-btn small" style="display:none;"><span data-svg="github"></span><span>${esc(azuT('gw.github.tr_actions_btn', '前往 Actions 追蹤'))}</span></button></div>`,
      },
      {
        id: '4',
        label: azuT('gw.github.tr_step4_label', 'Release 草稿'),
        title: azuT('gw.github.tr_step4_title', '建立 GitHub Draft Release'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.tr_step4_desc', '以該 Tag 建立 GitHub Draft Release（可留空說明自動生成 Notes）。'),
        bodyHtml: [
          `<input id="gwTrRelTitle" class="azu-input" placeholder="${esc(azuT('gw.github.tr_rel_title_ph', 'Release 標題（選填，預設同 Tag）'))}" value="${esc(initRelTitle)}" />`,
          `<textarea id="gwTrRelNotes" class="azu-textarea" rows="3" placeholder="${esc(azuT('gw.github.tr_rel_notes_ph', 'Release Notes（留空將使用 GitHub 自動生成）'))}">${esc(initRelNotes)}</textarea>`,
          `<label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;"><input id="gwTrPrerelease" type="checkbox"${initPrerelease ? ' checked' : ''} /><span>${esc(azuT('gw.github.tr_prerelease_label', '標記為 Pre-release'))}</span></label>`,
          `<button type="button" id="gwTrStep4Btn" class="azu-btn small primary">${esc(azuT('gw.github.tr_step4_btn', '建立 Draft Release'))}</button>`,
        ].join(''),
      },
    ],
    onClose: () => { if (didMutate) { window.gwClearGhCaches(); inspectRepo(); if (state.ghLoaded) loadGithubOverview(); } },
    onMount: (ctl) => {
      const q = (id) => ctl.backdrop.querySelector('#' + id);
      const runStep2 = async () => {
        const tag = (q('gwTrTagName').value || '').trim();
        if (!tag) { toast(azuT('common.shared.please_enter_a_tag_name', '請輸入 Tag 名稱'), true); return false; }
        ctl.setTermState(azuT('common.shared.running_2', '執行中'), 'info');
        ctl.appendLog(`\n$ git tag -a ${tag}`);
        try {
          const r = await api('/api/git-wb/tag-create', { target_dir: tgt, name: tag, message: (q('gwTrTagMsg').value || '').trim() });
          didMutate = true;
          ctl.setStep('2', { state: 'ok', badge: tag, badgeCls: 'ok' });
          ctl.appendLog(r.output || azuT('gw.github.tr_tag_created_log', { tag }, '已建立本機 Tag {tag}'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('common.shared.failed_to_create_tag', '建立 Tag 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runStep3 = async () => {
        const tag = (q('gwTrTagName').value || '').trim();
        if (!tag) { toast(azuT('gw.github.tr_enter_tag_first', '請先填寫 Tag 名稱'), true); return false; }
        ctl.setTermState(azuT('gw.github.tr_pushing', '推送中'), 'info');
        ctl.appendLog(`\n$ git push origin ${tag}`);
        try {
          const r = await api('/api/git-wb/tag-push', { target_dir: tgt, name: tag });
          didMutate = true;
          ctl.setStep('3', { state: 'ok', badge: azuT('common.shared.pushed', '已推送'), badgeCls: 'ok' });
          ctl.appendLog(r.output || azuT('gw.github.tr_tag_pushed_log', { tag }, '已推送 Tag {tag} 至遠端'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          if (typeof window.gwNotifyTagPushed === 'function') window.gwNotifyTagPushed(tag);
          const actBtn = q('gwTrActionsBtn');
          if (actBtn) {
            actBtn.style.display = '';
            actBtn.onclick = () => {
              ctl.close();
              if (typeof window.gwJumpToActionsTracking === 'function') window.gwJumpToActionsTracking(tag);
            };
          }
          return true;
        } catch (err) {
          ctl.setStep('3', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.tr_tag_push_failed', '推送 Tag 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runStep4 = async () => {
        const tag = (q('gwTrTagName').value || '').trim();
        if (!tag) { toast(azuT('gw.github.tr_enter_tag_first', '請先填寫 Tag 名稱'), true); return false; }
        ctl.setTermState(azuT('gw.github.tr_creating', '建立中'), 'info');
        ctl.appendLog(`\n$ gh release create ${tag} --draft`);
        try {
          const r = await api('/api/git-wb/gh-draft-release', {
            target_dir: tgt,
            tag,
            title: (q('gwTrRelTitle').value || '').trim() || tag,
            notes: (q('gwTrRelNotes').value || '').trim(),
            prerelease: Boolean(q('gwTrPrerelease') && q('gwTrPrerelease').checked),
          });
          didMutate = true;
          ctl.setStep('4', { state: 'ok', badge: azuT('gw.github.tr_draft_created_badge', '草稿已建立'), badgeCls: 'ok' });
          ctl.setOverall({ text: azuT('gw.github.tr_draft_overall', { tag }, '已發佈草稿 {tag}'), cls: 'ok' });
          ctl.appendLog(r.url ? azuT('gw.github.tr_draft_url_log', { url: r.url }, 'Draft Release 網址：{url}') : azuT('gw.github.tr_draft_created_log', '已建立 GitHub Draft Release'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('4', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.tr_draft_failed', '建立 Draft Release 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      q('gwTrStep2Btn').onclick = () => withBtnBusy(q('gwTrStep2Btn'), '', runStep2);
      q('gwTrStep3Btn').onclick = () => withBtnBusy(q('gwTrStep3Btn'), '', runStep3);
      q('gwTrStep4Btn').onclick = () => withBtnBusy(q('gwTrStep4Btn'), '', runStep4);
      q('gwTrOneClickBtn').onclick = () => withBtnBusy(q('gwTrOneClickBtn'), azuT('common.shared.running', '執行中…'), async () => {
        if (!await runStep2()) return;
        if (!await runStep3()) return;
        await runStep4();
      });
    },
  });
}

async function openSyncBranchWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    toast(azuT('gw.github.wizard_not_loaded', '精靈元件尚未載入'), true);
    return;
  }
  if (window.gwEnsureFreshState) await window.gwEnsureFreshState();
  const tgt = $('targetDir').value.trim();
  const curBranch = (state.data && state.data.branch) || 'HEAD';
  const branches = ((state.data && state.data.branches) || []).filter(b => b.name && !b.current);
  const dirtyCnt = (state.data && state.data.summary && state.data.summary.dirty_files) || 0;
  const mergedCnt = ((state.data && state.data.merged_cleanable) || []).length;
  let didStash = false;
  let didMutate = false;

  const brOpts = [
    `<option value="">${esc(azuT('gw.github.sw_opt_pull_ff', '拉取上游追蹤分支 (git pull --ff-only)'))}</option>`,
    `<option value="__pull_rebase__">${esc(azuT('gw.github.sw_opt_pull_rebase', '拉取並變基上游分支 (git pull --rebase)'))}</option>`,
    ...branches.map(b => `<option value="${esc(b.name)}">${esc(azuT('gw.github.sw_opt_merge_local', { src: b.name, cur: curBranch }, '合併本地分支：{src} → {cur}'))}</option>`),
  ].join('');

  window.azuOpenStepperModal({
    id: 'gwSyncWizardBackdrop',
    title: azuT('gw.github.sw_title', '分支安全同步與整合精靈'),
    icon: 'refresh',
    overallBadge: dirtyCnt > 0 ? { text: azuT('gw.github.pending_changes_badge', { count: dirtyCnt }, '{count} 個待處理變更'), cls: 'warn' } : { text: curBranch, cls: 'ok' },
    headerActionsHtml: `<button type="button" id="gwSwOneClickBtn" class="azu-btn small primary">${esc(azuT('gw.github.sw_one_click_13', '一鍵同步 1→3'))}</button>`,
    splitKey: 'gw_sync_wiz_left',
    rightExtraTab: { id: 'incoming', label: azuT('gw.github.sw_tab_incoming', '待合入預覽'), badge: '0', position: 'first', defaultActive: false },
    initialFocusStep: '1',
    initialLog: azuT('gw.github.sw_init_log', { branch: curBranch }, '目標分支：{branch}\n點擊步驟 1 執行 Fetch 並檢查遠端或目標分支的新提交。'),
    footHint: azuT('gw.github.sw_foot_hint', '若有衝突會自動中止保護工作區；若啟用自動 Stash，同步後可於步驟 4 還原。'),
    steps: [
      {
        id: '1',
        label: azuT('gw.github.sw_step1_label', 'Fetch 預覽'),
        title: azuT('gw.github.sw_step1_title', '同步遠端參照並預覽待合入 Commit'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.sw_step1_desc', '執行 git fetch --prune 並於右側「待合入預覽」列出即將合入的提交。'),
        bodyHtml: `<button type="button" id="gwSwStep1Btn" class="azu-btn small primary">${esc(azuT('gw.github.sw_step1_btn', '執行 Fetch 並預覽'))}</button>`,
      },
      {
        id: '2',
        label: azuT('gw.github.sw_step2_label', '保護工作區'),
        title: azuT('gw.github.sw_step2_title', '工作區保護（必要時 Auto-Stash）'),
        state: dirtyCnt > 0 ? 'warn' : 'ok',
        badge: dirtyCnt > 0 ? azuT('gw.github.uncommitted_short_badge', { count: dirtyCnt }, '{count} 個未提交') : azuT('gw.github.sw_clean_badge', '已乾淨'),
        badgeCls: dirtyCnt > 0 ? 'warn' : 'ok',
        desc: dirtyCnt > 0 ? azuT('gw.github.sw_step2_desc_dirty', '偵測到未提交變更，建議先暫存至 Stash 再拉取或合併。') : azuT('gw.github.sw_step2_desc_clean', '工作區目前乾淨，可直接略過此步驟。'),
        bodyHtml: dirtyCnt > 0 ? `<button type="button" id="gwSwStep2Btn" class="azu-btn small primary">${esc(azuT('gw.github.sw_step2_btn', '自動暫存至 Stash'))}</button>` : '',
      },
      {
        id: '3',
        label: azuT('gw.github.sw_step3_label', 'Pull / 合併'),
        title: azuT('gw.github.sw_step3_title', '拉取遠端或合併指定分支'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.sw_step3_desc', '選擇從上游 Pull (--ff-only) 或將指定本地分支合入目前分支。'),
        bodyHtml: [
          `<select id="gwSwSourceSel" class="azu-select">${brOpts}</select>`,
          `<button type="button" id="gwSwStep3Btn" class="azu-btn small primary">${esc(azuT('gw.github.sw_step3_btn', '執行同步／合併'))}</button>`,
        ].join(''),
      },
      {
        id: '4',
        label: azuT('gw.github.sw_step4_label', '收尾清理'),
        title: azuT('gw.github.sw_step4_title', '還原 Stash 與清理已合併分支'),
        state: '',
        badge: mergedCnt > 0 ? azuT('gw.github.sw_cleanable_badge', { count: mergedCnt }, '{count} 個可清理') : azuT('gw.github.state_optional', '選填'),
        desc: azuT('gw.github.sw_step4_desc', '同步完成後可一鍵 pop 回先前暫存，並清理已合併的舊本地分支。'),
        bodyHtml: [
          `<div class="azu-row" style="gap:6px;flex-wrap:wrap;">`,
            `<button type="button" id="gwSwPopBtn" class="azu-btn small" disabled>${esc(azuT('gw.github.sw_pop_btn', '還原剛才的 Stash (pop)'))}</button>`,
            `<button type="button" id="gwSwCleanBtn" class="azu-btn small danger">${esc(azuT('common.shared.clean_merged_branches', '清理已合併分支'))}</button>`,
          `</div>`,
        ].join(''),
      },
    ],
    onClose: () => { if (didMutate) inspectRepo(); },
    onMount: (ctl) => {
      const q = (id) => ctl.backdrop.querySelector('#' + id);
      const renderIncoming = (prev) => {
        const list = (prev && prev.incoming) || [];
        ctl.setExtraBadge(String(list.length));
        const extraPane = typeof ctl.getExtraPane === 'function' ? ctl.getExtraPane() : ctl.extraBody;
        if (!extraPane) return;
        extraPane.innerHTML = list.length
          ? `<div style="padding:10px;display:flex;flex-direction:column;gap:6px;">
              <div style="font-size:12px;color:var(--muted);">${esc(azuT('gw.github.sw_incoming_header', '來源：'))}<code class="mono">${esc(prev.target_ref || '-')}</code> · ${esc(azuT('gw.github.sw_incoming_count', { count: list.length }, '共 {count} 筆待合入提交'))}</div>
              ${list.map(c => `<div style="padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px;">
                <div><code class="mono" style="color:var(--accent);">${esc(c.short)}</code> <strong>${esc(c.subject)}</strong></div>
                <div style="font-size:11px;color:var(--muted);margin-top:2px;">${esc(c.author)} · ${esc(c.date)}</div>
              </div>`).join('')}
            </div>`
          : `<div style="padding:16px;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.sw_incoming_empty', { ref: prev.target_ref || azuT('gw.github.sw_no_upstream', '無上游') }, '目前沒有落後的待合入提交（{ref}）。'))}</div>`;
      };
      const loadPreview = async () => {
        const rawSrc = (q('gwSwSourceSel') && q('gwSwSourceSel').value) || '';
        const srcBr = rawSrc === '__pull_rebase__' ? '' : rawSrc;
        try {
          const prev = await api('/api/git-wb/sync-preview', { target_dir: tgt, source_branch: srcBr });
          renderIncoming(prev);
        } catch (_) {}
      };
      if (q('gwSwSourceSel')) q('gwSwSourceSel').onchange = loadPreview;
      loadPreview();

      const runStep1 = async () => {
        ctl.setTermState(azuT('gw.github.sw_fetching', 'Fetch 中'), 'info');
        ctl.appendLog('\n$ git fetch --prune origin');
        try {
          const r = await api('/api/git-wb/fetch', { target_dir: tgt });
          didMutate = true;
          ctl.setStep('1', { state: 'ok', badge: `behind ${r.behind || 0}`, badgeCls: 'ok' });
          ctl.appendLog(r.output || azuT('gw.github.sw_fetch_done', 'Fetch 完成'));
          await loadPreview();
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.sw_fetch_failed', 'Fetch 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runStep2 = async () => {
        if (!dirtyCnt || didStash) return true;
        ctl.setTermState(azuT('gw.github.sw_stashing', '暫存中'), 'info');
        ctl.appendLog('\n$ git stash push -u -m "auto-stash before sync"');
        try {
          await api('/api/git-wb/stash-push', { target_dir: tgt, message: 'auto-stash before sync', include_untracked: true });
          didStash = true;
          didMutate = true;
          ctl.setStep('2', { state: 'ok', badge: azuT('common.shared.staged', '已暫存'), badgeCls: 'ok' });
          if (q('gwSwPopBtn')) q('gwSwPopBtn').disabled = false;
          ctl.appendLog(azuT('gw.github.sw_stashed_log', '已將工作區變更暫存至 Stash'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.sw_stash_failed', '建立 Stash 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runStep3 = async () => {
        const rawSrc = (q('gwSwSourceSel') && q('gwSwSourceSel').value) || '';
        const isRebase = rawSrc === '__pull_rebase__';
        const srcBr = isRebase ? '' : rawSrc;
        ctl.setTermState(azuT('gw.github.sw_integrating', '整合中'), 'info');
        ctl.appendLog(srcBr ? `\n$ git merge ${srcBr}` : (isRebase ? '\n$ git pull --rebase' : '\n$ git pull --ff-only'));
        try {
          const r = srcBr
            ? await api('/api/git-wb/branch-merge', { target_dir: tgt, name: srcBr, into_target: false })
            : await api('/api/git-wb/pull', { target_dir: tgt, rebase: isRebase });
          didMutate = true;
          ctl.setStep('3', { state: 'ok', badge: azuT('common.shared.completed', '已完成'), badgeCls: 'ok' });
          ctl.setOverall({ text: azuT('gw.github.sw_sync_done_overall', '同步完成'), cls: 'ok' });
          ctl.appendLog(r.output || azuT('gw.github.sw_sync_done_log', '同步整合完成'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('3', { state: 'err', badge: azuT('gw.github.sw_conflict_failed_badge', '衝突／失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.sw_sync_merge_failed', '同步合併失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      q('gwSwStep1Btn').onclick = () => withBtnBusy(q('gwSwStep1Btn'), '', runStep1);
      if (q('gwSwStep2Btn')) q('gwSwStep2Btn').onclick = () => withBtnBusy(q('gwSwStep2Btn'), '', runStep2);
      q('gwSwStep3Btn').onclick = () => withBtnBusy(q('gwSwStep3Btn'), '', runStep3);
      q('gwSwPopBtn').onclick = async () => {
        let popped = false;
        await withBtnBusy(q('gwSwPopBtn'), '', async () => {
          ctl.appendLog('\n$ git stash pop stash@{0}');
          try {
            await api('/api/git-wb/stash-action', { target_dir: tgt, ref: 'stash@{0}', action: 'pop' });
            popped = true;
            ctl.setStep('4', { state: 'ok', badge: azuT('common.status.reverted', '已還原'), badgeCls: 'ok' });
            ctl.appendLog(azuT('gw.github.sw_restored_log', '已還原 Stash 變更'));
          } catch (err) { ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.sw_restore_failed', '還原 Stash 失敗') }, '錯誤：{msg}')); }
        });
        if (popped && q('gwSwPopBtn')) q('gwSwPopBtn').disabled = true;
      };
      q('gwSwCleanBtn').onclick = () => withBtnBusy(q('gwSwCleanBtn'), '', async () => {
        ctl.appendLog('\n$ git branch --merged (clean)');
        try {
          const r = await api('/api/git-wb/branch-clean-merged', { target_dir: tgt });
          didMutate = true;
          ctl.setStep('4', { state: 'ok', badge: azuT('gw.github.sw_cleaned_badge', { count: (r.deleted || []).length }, '已清理 {count}'), badgeCls: 'ok' });
          ctl.appendLog(azuT('gw.github.sw_cleaned_log', { count: (r.deleted || []).length }, '已清理 {count} 個已合併分支'));
        } catch (err) { ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.sw_clean_failed', '清理分支失敗') }, '錯誤：{msg}')); }
      });
      q('gwSwOneClickBtn').onclick = () => withBtnBusy(q('gwSwOneClickBtn'), azuT('common.shared.running', '執行中…'), async () => {
        if (!await runStep1()) return;
        if (dirtyCnt > 0 && !didStash && !await runStep2()) return;
        await runStep3();
      });
    },
  });
}

const _GW_HANDOFF_KEYS = {
  'repo-docs-studio': 'azu_repo_docs',
  'init-workflow': 'azu_init_workflow',
};

function _gwHandoffRepoTo(toolId, repoPath) {
  const dir = String(repoPath || ($('targetDir') && $('targetDir').value) || '').trim();
  if (!dir) { toast(azuT('gw.github.handoff_no_path', '尚無有效的專案路徑可傳遞'), true); return; }
  const handoffKey = _GW_HANDOFF_KEYS[toolId] || toolId;
  const payload = { from: 'git-workbench', target_dir: dir, paths: [dir] };
  if (typeof window.azuPublishHandoff === 'function') {
    window.azuPublishHandoff(handoffKey, payload);
  }
  try {
    if (window.parent && window.parent !== window && typeof window.parent.handoffToTool === 'function') {
      window.parent.handoffToTool(toolId, payload);
      toast(azuT('gw.github.handoff_sent_toast', { tool: toolId }, '已傳遞至 {tool}'));
      return;
    }
  } catch (_) {}
  toast(azuT('gw.github.handoff_queued_toast', { tool: toolId }, '已建立接力資料，切換至 {tool} 後將自動帶入路徑'));
}

function _gwBaseName(p) {
  const clean = String(p || '').replace(/[\\/]+$/, '');
  const parts = clean.split(/[\\/]/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : '';
}

function _gwRepoNameFromUrl(url) {
  const m = String(url || '').trim().match(/([^/:]+?)(?:\.git)?$/);
  return m ? m[1] : '';
}

function openCloneRepoWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    toast(azuT('gw.github.wizard_not_loaded', '精靈元件尚未載入'), true);
    return;
  }
  const curDir = $('targetDir').value.trim();
  const parentDir = curDir ? curDir.replace(/[\\/][^\\/]+[\\/]?$/, '') : '';
  let clonedDir = '';

  window.azuOpenStepperModal({
    id: 'gwCloneWizardBackdrop',
    title: azuT('gw.github.cw_title', 'Clone 遠端 Git 儲存庫精靈'),
    icon: 'download',
    overallBadge: { text: azuT('gw.github.cw_ready_badge', '準備 Clone'), cls: '' },
    headerActionsHtml: `<button type="button" id="gwCwToInitBtn" class="azu-btn small">${esc(azuT('gw.github.cw_switch_init_btn', '切換為從 0 建庫'))}</button>`,
    splitKey: 'gw_clone_wiz_left',
    initialFocusStep: '1',
    initialLog: azuT('gw.github.cw_init_log', '輸入遠端儲存庫網址與本機目標路徑，完成 Clone 後將自動載入至 Git 工作台。'),
    footHint: azuT('gw.github.cw_foot_hint', '目標資料夾可填寫尚不存在的新路徑；若目標資料夾已存在且非空，系統會自動阻擋以防覆蓋。'),
    steps: [
      {
        id: '1',
        label: 'git clone',
        title: azuT('gw.github.cw_step1_title', '設定遠端網址與本機目標路徑'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.cw_step1_desc', '支援 HTTPS、SSH（git@... / ssh://）或本機 file:// 遠端網址。'),
        bodyHtml: [
          '<div class="azu-zone accent" style="display:flex;flex-direction:column;gap:8px;">',
          `<label class="gw-init-field"><span>${esc(azuT('gw.github.cw_remote_label', '遠端儲存庫網址'))}</span><input id="gwCwRemote" class="azu-input mono" placeholder="https://github.com/owner/repo.git" /></label>`,
          `<label class="gw-init-field"><span>${esc(azuT('gw.github.cw_dest_label', '本機目標資料夾路徑'))}</span><input id="gwCwDest" class="azu-input mono" placeholder="${esc(azuT('gw.github.cw_dest_ph', '例如 /path/to/my-repo'))}" value="${esc(parentDir)}" /></label>`,
          '<div class="azu-row" style="gap:8px;flex-wrap:wrap;align-items:center;">',
          `<input id="gwCwBranch" class="azu-input mono" style="flex:1;min-width:140px;" placeholder="${esc(azuT('gw.github.cw_branch_ph', '指定分支（選填）'))}" />`,
          `<label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;"><input id="gwCwShallow" type="checkbox" /><span>${esc(azuT('gw.github.cw_shallow_label', '淺複製（--depth 1）'))}</span></label>`,
          '</div>',
          '<div id="gwCwCmdPreview" class="mono" style="font-size:11px;color:var(--muted);">$ git clone &lt;url&gt; &lt;dest&gt;</div>',
          `<div><button type="button" id="gwCwRunBtn" class="azu-btn small primary">${esc(azuT('gw.github.cw_run_btn', '開始 Clone'))}</button></div>`,
          '</div>',
        ].join(''),
      },
      {
        id: '2',
        label: azuT('gw.github.cw_step2_label', '載入工作台'),
        title: azuT('gw.github.cw_step2_title', '切換工作台目標並掃描儲存庫'),
        state: '',
        badge: azuT('gw.github.cw_step2_wait_badge', '待 Clone'),
        desc: azuT('gw.github.cw_step2_desc', 'Clone 完成後將自動切換目前工作目錄並載入完整 Git 狀態。'),
        bodyHtml: `<div class="azu-row" style="gap:6px;flex-wrap:wrap;"><button type="button" id="gwCwLoadBtn" class="azu-btn small primary" disabled>${esc(azuT('gw.github.cw_load_btn', '載入至 Git 工作台'))}</button><button type="button" id="gwCwToDocsBtn" class="azu-btn small" disabled>${esc(azuT('gw.github.cw_to_docs_btn', '送往 Repo Docs Studio'))}</button><button type="button" id="gwCwToInitWfBtn" class="azu-btn small" disabled>${esc(azuT('gw.github.cw_to_init_wf_btn', '送往 Init Workflow'))}</button></div>`,
      },
    ],
    onClose: () => {
      if (clonedDir) {
        $('targetDir').value = clonedDir; $('targetDir').dispatchEvent(new Event('change', { bubbles: true }));
        inspectRepo();
      }
    },
    onMount: (ctl) => {
      const q = (id) => ctl.backdrop.querySelector('#' + id);
      let destTouched = false;
      const destInp = q('gwCwDest');
      const remInp = q('gwCwRemote');
      const syncCwPreview = () => {
        const pv = q('gwCwCmdPreview');
        if (!pv) return;
        const u = (q('gwCwRemote') && q('gwCwRemote').value.trim()) || '<url>';
        const d = (q('gwCwDest') && q('gwCwDest').value.trim()) || '<dest>';
        const b = (q('gwCwBranch') && q('gwCwBranch').value.trim()) || '';
        const sh = !!(q('gwCwShallow') && q('gwCwShallow').checked);
        pv.textContent = `$ git clone${sh ? ' --depth 1' : ''}${b ? ` -b ${b}` : ''} ${u} "${d}"`;
      };
      if (destInp) destInp.addEventListener('input', () => { destTouched = true; syncCwPreview(); });
      ['gwCwRemote', 'gwCwBranch', 'gwCwShallow'].forEach((id) => {
        const el = q(id);
        if (el) el.addEventListener(id === 'gwCwShallow' ? 'change' : 'input', syncCwPreview);
      });
      syncCwPreview();
      if (remInp) {
        remInp.addEventListener('input', () => {
          if (destTouched || !parentDir) return;
          const rName = _gwRepoNameFromUrl(remInp.value);
          if (rName) {
            const sep = parentDir.includes('\\') ? '\\' : '/';
            destInp.value = parentDir.replace(/[\\/]+$/, '') + sep + rName;
            syncCwPreview();
          }
        });
      }
      if (q('gwCwToInitBtn')) {
        q('gwCwToInitBtn').onclick = () => {
          ctl.close();
          openInitRepoWizard();
        };
      }
      q('gwCwRunBtn').onclick = () => withBtnBusy(q('gwCwRunBtn'), azuT('gw.github.cw_busy_cloning', 'Clone 中…'), async () => {
        const remoteUrl = (q('gwCwRemote').value || '').trim();
        const destDir = (q('gwCwDest').value || '').trim();
        const branch = (q('gwCwBranch').value || '').trim();
        const shallow = !!(q('gwCwShallow') && q('gwCwShallow').checked);
        if (!remoteUrl) { toast(azuT('gw.github.cw_enter_remote', '請輸入遠端儲存庫網址'), true); return; }
        if (!destDir) { toast(azuT('gw.github.cw_enter_dest', '請輸入本機目標資料夾路徑'), true); return; }
        ctl.setTermState(azuT('gw.github.cw_cloning', 'Clone 中'), 'info');
        ctl.appendLog(`\n$ git clone${shallow ? ' --depth 1' : ''}${branch ? ` -b ${branch}` : ''} ${remoteUrl} "${destDir}"`);
        try {
          const r = await api('/api/git-wb/clone-repo', {
            remote_url: remoteUrl,
            dest_dir: destDir,
            branch,
            shallow,
          });
          clonedDir = r.target_dir || destDir;
          $('targetDir').value = clonedDir; $('targetDir').dispatchEvent(new Event('change', { bubbles: true }));
          ctl.setStep('1', { state: 'ok', badge: azuT('common.shared.completed', '已完成'), badgeCls: 'ok' });
          ctl.setStep('2', { state: 'active', badge: azuT('gw.github.cw_ready_load_badge', '可載入'), badgeCls: 'info' });
          ctl.setOverall({ text: azuT('gw.github.cw_done_overall', 'Clone 完成'), cls: 'ok' });
          ctl.appendLog(r.output || azuT('gw.github.cw_done_log', { dir: clonedDir }, '已完成 Clone：{dir}'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          ['gwCwLoadBtn', 'gwCwToDocsBtn', 'gwCwToInitWfBtn'].forEach(id => { if (q(id)) q(id).disabled = false; });
        } catch (err) {
          ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.cw_failed', 'Clone 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
        }
      });
      if (q('gwCwLoadBtn')) {
        q('gwCwLoadBtn').onclick = () => {
          if (!clonedDir) return;
          ctl.close();
        };
      }
      if (q('gwCwToDocsBtn')) q('gwCwToDocsBtn').onclick = () => { if (clonedDir) { ctl.close(); _gwHandoffRepoTo('repo-docs-studio', clonedDir); } };
      if (q('gwCwToInitWfBtn')) q('gwCwToInitWfBtn').onclick = () => { if (clonedDir) { ctl.close(); _gwHandoffRepoTo('init-workflow', clonedDir); } };
    },
  });
}

function openInitRepoWizard() {
  if (typeof window.azuOpenStepperModal !== 'function') {
    toast(azuT('gw.github.wizard_not_loaded', '精靈元件尚未載入'), true);
    return;
  }
  const initTgt = $('targetDir').value.trim();
  const initBr = ($('initBranchInput') && $('initBranchInput').value.trim()) || 'main';
  const initRem = ($('initRemoteInput') && $('initRemoteInput').value.trim()) || '';
  const initMsg = ($('initCommitMsg') && $('initCommitMsg').value.trim()) || 'Initial commit';
  const defaultIgnore = ['__pycache__/', '*.py[cod]', '.venv/', 'node_modules/', '.env', '.DS_Store', 'Thumbs.db', 'dist/', '.azu-backups/'].join('\n');
  let didMutate = false;

  window.azuOpenStepperModal({
    id: 'gwInitWizardBackdrop',
    title: azuT('gw.github.iw_title', '新儲存庫 0→1 初始化與雲端建庫精靈'),
    icon: 'plus',
    overallBadge: { text: azuT('gw.github.iw_ready_badge', '準備初始化'), cls: '' },
    headerActionsHtml: [
      `<button type="button" id="gwIwToCloneBtn" class="azu-btn small">${esc(azuT('gw.github.iw_to_clone_btn', 'Clone 遠端庫'))}</button>`,
      `<button type="button" id="gwIwOneClickBtn" class="azu-btn small primary">${esc(azuT('gw.github.iw_one_click_13', '一鍵執行 1→3'))}</button>`,
    ].join(''),
    splitKey: 'gw_init_wiz_left',
    initialFocusStep: '1',
    initialLog: azuT('gw.github.iw_init_log', { dir: initTgt || azuT('gw.github.iw_path_ph_hint', '(請在步驟 1 填寫路徑)') }, '目標資料夾：{dir}\n依序完成建立資料夾與 git init、設定 .gitignore、建立首筆 Commit，並可直接在 GitHub 建庫推送。'),
    footHint: azuT('gw.github.iw_foot_hint', '可先在步驟 2 調整 .gitignore 內容，確保暫存檔與私鑰不會進入第一筆 Commit。'),
    steps: [
      {
        id: '1',
        label: 'git init',
        title: azuT('gw.github.iw_step1_title', '建立本機資料夾、初始化 Git 與預設分支'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.iw_step1_desc', '可指定既有空資料夾或尚不存在的新路徑（勾選自動建立），初始化 .git 與預設分支。'),
        bodyHtml: [
          '<div class="azu-zone accent" style="display:flex;flex-direction:column;gap:8px;">',
          `<label class="gw-init-field"><span>${esc(azuT('gw.github.iw_target_dir_label', '目標資料夾路徑'))}</span><input id="gwIwTargetDir" class="azu-input mono" placeholder="${esc(azuT('gw.github.iw_target_dir_ph', '輸入新專案資料夾路徑…'))}" value="${esc(initTgt)}" /></label>`,
          `<label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;"><input id="gwIwCreateDir" type="checkbox" checked /><span>${esc(azuT('gw.github.iw_create_dir_label', '若資料夾不存在則自動建立'))}</span></label>`,
          `<input id="gwIwBranch" class="azu-input mono" placeholder="${esc(azuT('gw.github.iw_branch_ph', '預設分支（如 main）'))}" value="${esc(initBr)}" />`,
          `<input id="gwIwRemote" class="azu-input mono" placeholder="${esc(azuT('gw.github.iw_remote_ph', '遠端 origin 網址（選填，若要在步驟 4 直接用 gh 建庫可留空）'))}" value="${esc(initRem)}" />`,
          '<div id="gwIwCmdPreview" class="mono" style="font-size:11px;color:var(--muted);">$ git init -b main</div>',
          `<div><button type="button" id="gwIwStep1Btn" class="azu-btn small primary">${esc(azuT('gw.github.iw_step1_btn', '初始化 Git'))}</button></div>`,
          '</div>',
        ].join(''),
      },
      {
        id: '2',
        label: '.gitignore',
        title: azuT('gw.github.iw_step2_title', '套用基礎 .gitignore 規則'),
        state: '',
        badge: azuT('gw.github.iw_step2_badge', '建議執行'),
        desc: azuT('gw.github.iw_step2_desc', '在第一次提交前排除快取、虛擬環境、.env 與備份資料夾。'),
        bodyHtml: [
          `<textarea id="gwIwIgnore" class="azu-textarea mono" rows="5">${esc(defaultIgnore)}</textarea>`,
          `<button type="button" id="gwIwStep2Btn" class="azu-btn small primary">${esc(azuT('gw.github.iw_step2_btn', '寫入 .gitignore'))}</button>`,
        ].join(''),
      },
      {
        id: '3',
        label: azuT('gw.github.iw_step3_label', '首筆 Commit'),
        title: azuT('gw.github.iw_step3_title', '全部暫存並建立第一筆 Commit'),
        state: '',
        badge: azuT('common.shared.pending', '待執行'),
        desc: azuT('gw.github.iw_step3_desc', '執行 git add -A 與首次提交（若資料夾全空可改在步驟 1 後先新增檔案或由系統自動建立空 Commit）。'),
        bodyHtml: [
          `<input id="gwIwCommitMsg" class="azu-input" value="${esc(initMsg)}" placeholder="${esc(azuT('gw.github.iw_commit_msg_ph', '初始 Commit 訊息'))}" />`,
          `<button type="button" id="gwIwStep3Btn" class="azu-btn small primary">${esc(azuT('gw.github.iw_step3_btn', '建立首筆 Commit'))}</button>`,
        ].join(''),
      },
      {
        id: '4',
        label: azuT('gw.github.iw_step4_label', '雲端建庫與推送'),
        title: azuT('gw.github.iw_step4_title', '在 GitHub 建立新庫或推送至既有 origin'),
        state: '',
        badge: azuT('gw.github.state_optional', '選填'),
        desc: azuT('gw.github.iw_step4_desc', '可直接透過 GitHub CLI (gh) 建立雲端儲存庫並綁定 origin 推送，或推送至步驟 1 已填寫的 origin。'),
        bodyHtml: [
          '<div class="azu-zone accent" style="display:flex;flex-direction:column;gap:8px;margin-bottom:8px;">',
          `<strong style="font-size:12px;">${esc(azuT('gw.github.iw_opt_a_title', '方案 A：直接建立 GitHub 雲端儲存庫（gh repo create）'))}</strong>`,
          `<input id="gwIwGhName" class="azu-input mono" placeholder="${esc(azuT('gw.github.iw_gh_name_ph', 'GitHub Repo 名稱（如 my-app 或 owner/my-app）'))}" value="${esc(_gwBaseName(initTgt))}" />`,
          '<div class="azu-row" style="gap:8px;flex-wrap:wrap;align-items:center;">',
          `<select id="gwIwGhVis" class="azu-select" style="width:140px;"><option value="private">${esc(azuT('gw.github.iw_vis_private', 'Private（私人）'))}</option><option value="public">${esc(azuT('gw.github.iw_vis_public', 'Public（公開）'))}</option></select>`,
          `<input id="gwIwGhDesc" class="azu-input" style="flex:1;min-width:160px;" placeholder="${esc(azuT('gw.github.iw_gh_desc_ph', '儲存庫簡介（選填）'))}" />`,
          '</div>',
          `<label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;"><input id="gwIwGhPush" type="checkbox" checked /><span>${esc(azuT('gw.github.iw_gh_push_label', '建立後立即推送至 origin'))}</span></label>`,
          `<div><button type="button" id="gwIwGhCreateBtn" class="azu-btn small primary">${esc(azuT('gw.github.iw_gh_create_btn', '建立 GitHub 儲存庫並推送'))}</button></div>`,
          '</div>',
          '<div class="azu-zone" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">',
          `<span style="font-size:12px;color:var(--muted);">${esc(azuT('gw.github.iw_opt_b_hint', '方案 B：若已在步驟 1 設定既有 origin 網址，直接推送'))}</span>`,
          `<button type="button" id="gwIwStep4Btn" class="azu-btn small">${esc(azuT('gw.github.iw_push_origin_btn', '推送至 origin'))}</button>`,
          '</div>',
          '<div class="azu-zone" style="margin-top:8px;display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">',
          `<span style="font-size:12px;color:var(--muted);">${esc(azuT('gw.github.iw_handoff_label', '完成建庫後接力：'))}</span>`,
          `<div class="azu-row" style="gap:6px;flex-wrap:wrap;"><button type="button" id="gwIwToDocsBtn" class="azu-btn xs">${esc(azuT('gw.github.iw_to_docs_btn', '補建 README / LICENSE'))}</button><button type="button" id="gwIwToInitWfBtn" class="azu-btn xs">${esc(azuT('gw.github.iw_to_init_wf_btn', '安裝 CI/CD Workflow'))}</button></div>`,
          '</div>',
        ].join(''),
      },
    ],
    onClose: () => { if (didMutate) inspectRepo(); },
    onMount: (ctl) => {
      const q = (id) => ctl.backdrop.querySelector('#' + id);
      const getTgt = () => ((q('gwIwTargetDir') && q('gwIwTargetDir').value) || initTgt).trim();
      if (q('gwIwToCloneBtn')) {
        q('gwIwToCloneBtn').onclick = () => {
          ctl.close();
          openCloneRepoWizard();
        };
      }
      const syncIwPreview = () => {
        const pv = q('gwIwCmdPreview');
        if (!pv) return;
        const br = (q('gwIwBranch') && q('gwIwBranch').value.trim()) || 'main';
        const rem = (q('gwIwRemote') && q('gwIwRemote').value.trim()) || '';
        const mk = !!(q('gwIwCreateDir') && q('gwIwCreateDir').checked);
        pv.textContent = `$ ${mk ? 'mkdir -p <dir> && ' : ''}git init -b ${br}${rem ? ` && git remote add origin ${rem}` : ''}`;
      };
      ['gwIwTargetDir', 'gwIwBranch', 'gwIwRemote', 'gwIwCreateDir'].forEach((id) => {
        const el = q(id);
        if (el) el.addEventListener(id === 'gwIwCreateDir' ? 'change' : 'input', syncIwPreview);
      });
      syncIwPreview();
      if (q('gwIwTargetDir') && q('gwIwGhName')) {
        q('gwIwTargetDir').addEventListener('blur', () => {
          if (!q('gwIwGhName').value.trim()) {
            q('gwIwGhName').value = _gwBaseName(q('gwIwTargetDir').value);
          }
        });
      }
      const runStep1 = async () => {
        const curTgt = getTgt();
        if (!curTgt) { toast(azuT('gw.github.iw_enter_target_dir', '請先輸入目標資料夾路徑'), true); return false; }
        const br = (q('gwIwBranch').value || 'main').trim();
        const rem = (q('gwIwRemote').value || '').trim();
        const createDir = !!(q('gwIwCreateDir') && q('gwIwCreateDir').checked);
        ctl.setTermState(azuT('gw.github.iw_initializing', '初始化中'), 'info');
        ctl.appendLog(`\n$ git init -b ${br}${createDir ? ' (mkdir -p)' : ''}${rem ? ` && git remote add origin ${rem}` : ''}`);
        try {
          const r = await api('/api/git-wb/init-repo', {
            target_dir: curTgt,
            default_branch: br,
            remote_url: rem,
            initial_commit: false,
            create_dir: createDir,
          });
          didMutate = true;
          const resolvedDir = r.target_dir || curTgt;
          q('gwIwTargetDir').value = resolvedDir;
          $('targetDir').value = resolvedDir; $('targetDir').dispatchEvent(new Event('change', { bubbles: true }));
          if (q('gwIwGhName') && !q('gwIwGhName').value.trim()) {
            q('gwIwGhName').value = _gwBaseName(resolvedDir);
          }
          ctl.setStep('1', { state: 'ok', badge: br, badgeCls: 'ok' });
          ctl.appendLog((r.created_dir ? azuT('gw.github.iw_created_dir_log', { dir: resolvedDir }, '已建立資料夾：{dir}\n') : '') + azuT('gw.github.iw_inited_log', { branch: br }, '已完成 Git 初始化（分支：{branch}）'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('1', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.iw_init_failed', '初始化失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runStep2 = async () => {
        const curTgt = getTgt();
        const content = (q('gwIwIgnore').value || '').trim();
        ctl.setTermState(azuT('gw.github.iw_writing', '寫入中'), 'info');
        ctl.appendLog(azuT('gw.github.iw_writing_gi_log', '\n寫入 .gitignore 規則…'));
        try {
          await api('/api/git-wb/rule-save', { target_dir: curTgt, mode: 'gitignore', content: content ? (content + '\n') : '' });
          didMutate = true;
          ctl.setStep('2', { state: 'ok', badge: azuT('gw.github.iw_written_badge', '已寫入'), badgeCls: 'ok' });
          ctl.appendLog(azuT('gw.github.iw_written_gi_log', '已套用 .gitignore 規則'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('2', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.iw_write_gi_failed', '寫入 .gitignore 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runStep3 = async () => {
        const curTgt = getTgt();
        const msg = (q('gwIwCommitMsg').value || 'Initial commit').trim();
        ctl.setTermState(azuT('gw.github.iw_committing', '提交中'), 'info');
        ctl.appendLog(`\n$ git add -A && git commit -m "${msg}"`);
        try {
          await api('/api/git-wb/commit', { target_dir: curTgt, message: msg, stage_all: true });
          didMutate = true;
          ctl.setStep('3', { state: 'ok', badge: azuT('gw.github.qp_committed_badge', '已提交'), badgeCls: 'ok' });
          ctl.setOverall({ text: azuT('gw.github.iw_first_commit_overall', '已完成首筆提交'), cls: 'ok' });
          ctl.appendLog(azuT('gw.github.iw_first_commit_log', '首筆 Commit 建立成功'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('3', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.iw_first_commit_failed', '首筆 Commit 失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runGhCreate = async () => {
        const curTgt = getTgt();
        const name = (q('gwIwGhName').value || '').trim() || _gwBaseName(curTgt);
        const visibility = (q('gwIwGhVis').value || 'private').trim();
        const description = (q('gwIwGhDesc').value || '').trim();
        const push = !!(q('gwIwGhPush') && q('gwIwGhPush').checked);
        if (!name) { toast(azuT('gw.github.iw_enter_gh_name', '請輸入 GitHub 儲存庫名稱'), true); return false; }
        if (typeof window.azuConfirm === 'function') {
          const visLabel = visibility === 'public' ? azuT('gw.github.iw_vis_public', 'Public（公開）') : azuT('gw.github.iw_vis_private', 'Private（私人）');
          const ok = await window.azuConfirm(
            (push ? azuT('gw.github.iw_gh_create_confirm_push', { vis: visLabel, name }, '確定要在 GitHub 建立 {vis} 儲存庫「{name}」，綁定 origin 並立即推送目前分支？') : azuT('gw.github.iw_gh_create_confirm_nopush', { vis: visLabel, name }, '確定要在 GitHub 建立 {vis} 儲存庫「{name}」，綁定 origin？')),
            { title: azuT('gw.github.iw_gh_create_confirm_title', '建立 GitHub 雲端儲存庫'), confirmText: azuT('gw.github.iw_confirm_create', '確認建立'), danger: visibility === 'public' }
          );
          if (!ok) return false;
        }
        ctl.setTermState(azuT('gw.github.iw_creating_cloud', '建立雲端庫中'), 'info');
        ctl.appendLog(`\n$ gh repo create ${name} --${visibility} --source=. --remote=origin${push ? ' --push' : ''}`);
        try {
          const r = await api('/api/git-wb/gh-repo-create', {
            target_dir: curTgt,
            name,
            visibility,
            description,
            push,
          });
          didMutate = true;
          ctl.setStep('4', { state: 'ok', badge: r.pushed ? azuT('gw.github.iw_created_and_pushed_badge', '已建庫並推送') : azuT('gw.github.iw_created_badge', '已建庫'), badgeCls: 'ok' });
          ctl.setOverall({ text: r.pushed ? azuT('gw.github.iw_created_pushed_overall', '雲端建庫並推送完成') : azuT('gw.github.iw_created_overall', '雲端建庫完成'), cls: 'ok' });
          ctl.appendLog((r.remote_url ? `Remote origin: ${r.remote_url}\n` : '') + (r.warning ? azuT('gw.github.iw_warning_prefix', { msg: r.warning }, '提醒：{msg}\n') : '') + (r.output || azuT('gw.github.iw_gh_created_log', 'GitHub 儲存庫建立成功')));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('4', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.iw_gh_create_failed', '建立 GitHub 儲存庫失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          return false;
        }
      };
      const runStep4 = async () => {
        const curTgt = getTgt();
        if (typeof window.azuConfirm === 'function') {
          const ok = await window.azuConfirm(
            azuT('gw.github.iw_push_confirm_body', '確定要將目前分支首次推送至遠端 origin？'),
            { title: azuT('gw.github.iw_push_confirm_title', '推送至遠端 origin'), confirmText: azuT('gw.github.iw_confirm_push', '確認推送') }
          );
          if (!ok) return false;
        }
        ctl.setTermState(azuT('gw.github.tr_pushing', '推送中'), 'info');
        ctl.appendLog('\n$ git push -u origin HEAD');
        try {
          const r = await api('/api/git-wb/push', { target_dir: curTgt });
          didMutate = true;
          ctl.setStep('4', { state: 'ok', badge: azuT('common.shared.pushed', '已推送'), badgeCls: 'ok' });
          ctl.setOverall({ text: azuT('gw.github.iw_init_push_overall', '初始化並推送完成'), cls: 'ok' });
          ctl.appendLog(r.output || azuT('gw.github.iw_push_done_log', '已成功推送至遠端 origin'));
          ctl.setTermState(azuT('common.shared.done', '完成'), 'ok');
          return true;
        } catch (err) {
          ctl.setStep('4', { state: 'err', badge: azuT('common.shared.failed', '失敗'), badgeCls: 'warn' });
          ctl.appendLog(azuT('gw.github.error_prefix', { msg: err.message || azuT('gw.github.iw_push_failed', '推送失敗') }, '錯誤：{msg}'));
          ctl.setTermState(azuT('common.shared.failed', '失敗'), 'warn');
          if (typeof window.gwHandleGitActionError === 'function') window.gwHandleGitActionError(err && err.message, { action: 'push' });
          return false;
        }
      };
      q('gwIwStep1Btn').onclick = () => withBtnBusy(q('gwIwStep1Btn'), '', runStep1);
      q('gwIwStep2Btn').onclick = () => withBtnBusy(q('gwIwStep2Btn'), '', runStep2);
      q('gwIwStep3Btn').onclick = () => withBtnBusy(q('gwIwStep3Btn'), '', runStep3);
      q('gwIwGhCreateBtn').onclick = () => withBtnBusy(q('gwIwGhCreateBtn'), '', runGhCreate);
      q('gwIwStep4Btn').onclick = () => withBtnBusy(q('gwIwStep4Btn'), '', runStep4);
      if (q('gwIwToDocsBtn')) q('gwIwToDocsBtn').onclick = () => { const d = getTgt(); ctl.close(); _gwHandoffRepoTo('repo-docs-studio', d); };
      if (q('gwIwToInitWfBtn')) q('gwIwToInitWfBtn').onclick = () => { const d = getTgt(); ctl.close(); _gwHandoffRepoTo('init-workflow', d); };
      q('gwIwOneClickBtn').onclick = () => withBtnBusy(q('gwIwOneClickBtn'), azuT('common.shared.running', '執行中…'), async () => {
        if (!await runStep1()) return;
        if (!await runStep2()) return;
        await runStep3();
      });
    },
  });
}

if ($('openTagRelWizBtn')) $('openTagRelWizBtn').onclick = openTagReleaseWizard;
if ($('openSyncWizBtn')) $('openSyncWizBtn').onclick = openSyncBranchWizard;
if ($('openInitWizBtn')) $('openInitWizBtn').onclick = openInitRepoWizard;
if ($('newRepoWizBtn')) $('newRepoWizBtn').onclick = openInitRepoWizard;
if ($('openCloneWizBtn')) $('openCloneWizBtn').onclick = openCloneRepoWizard;

(function gwTopGhBadgeBoot() {
  function refreshTopGhBadge(force) {
    const el = $('gwTopGhBadge');
    if (!el) return;
    if (_isInHubFrame()) { el.style.display = 'none'; return; }
    fetch(force ? '/api/hub/gh-user?force=1' : '/api/hub/gh-user', { cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(d => {
      if (!d || !d.authenticated || !d.user) { el.style.display = 'none'; return; }
      el.innerHTML = typeof window.azuRenderGhUserBadge === 'function' ? window.azuRenderGhUserBadge(d.user, 18) : ('@' + esc(d.user));
      el.style.display = 'inline-flex';
      el.onclick = () => _openStandaloneGhModal(() => {
        refreshTopGhBadge(true);
        if (typeof loadGithubOverview === 'function') loadGithubOverview();
      });
    }).catch(() => {});
  }
  refreshTopGhBadge(false);
  window.addEventListener('message', (e) => {
    if (!e.data || e.data.type !== 'azu-gh-user-changed') return;
    refreshTopGhBadge(true);
    if (state.ghData && typeof loadGithubOverview === 'function') loadGithubOverview();
  });
})();

if ($('ghWikiSetupBtn')) {
  $('ghWikiSetupBtn').addEventListener('click', () => {
    if (typeof window.azuOpenWikiSetupModal === 'function') {
      window.azuOpenWikiSetupModal({
        getTargetDir: () => ($('targetDir') ? $('targetDir').value.trim() : ''),
      });
    }
  });
}

async function loadGhIssues() {
  const box = $('ghIssueList');
  if (!box) return;
  const st = $('ghIssueStateSel') ? $('ghIssueStateSel').value : 'open';
  try {
    const r = await api('/api/git-wb/gh-issues', { target_dir: $('targetDir').value.trim(), state: st, limit: 20 });
    const list = (r && r.issues) || [];
    box.innerHTML = list.length ? list.map((it) => {
      const lbls = (it.labels || []).map((lb) => `<span class="azu-pill" style="font-size:10px;">${esc(lb.name || lb)}</span>`).join('');
      const isClosed = String(it.state || '').toUpperCase() === 'CLOSED';
      return `<div class="gw-row">
        <div style="min-width:0;flex:1;">
          <div style="font-size:12.5px;font-weight:600;display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
            <a href="${esc(it.url || '#')}" target="_blank" rel="noopener noreferrer" style="color:inherit;text-decoration:none;">#${esc(it.number)} ${esc(it.title)}</a>
            ${isClosed ? '<span class="azu-pill" style="font-size:10px;">Closed</span>' : '<span class="azu-pill ok" style="font-size:10px;">Open</span>'}
            ${lbls}
          </div>
          <div class="mono" style="font-size:11px;color:var(--muted);">${esc((it.author && it.author.login) || '')} · ${esc(String(it.createdAt || '').slice(0, 10))}</div>
        </div>
        <div class="azu-row" style="gap:4px;flex-shrink:0;">
          <button type="button" class="azu-btn xs" data-issue-branch="${esc(it.number)}" title="${esc(azuT('gw.github.issue_branch_title', { num: it.number }, '建立並切換至 fix/issue-{num}'))}">${esc(azuT('gw.github.issue_branch_btn', '開分支'))}</button>
          <button type="button" class="azu-btn xs${isClosed ? '' : ' danger'}" data-issue-toggle="${esc(it.number)}" data-issue-reopen="${isClosed ? '1' : '0'}">${esc(isClosed ? azuT('gw.github.issue_reopen_btn', '重開') : azuT('common.action.close', '關閉'))}</button>
        </div>
      </div>`;
    }).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.issue_empty', '目前沒有符合條件的 Issue。'))}</div>`;
    box.querySelectorAll('[data-issue-branch]').forEach((b) => {
      b.onclick = async () => {
        const br = `fix/issue-${b.dataset.issueBranch}`;
        try {
          await api('/api/git-wb/branch-create', { target_dir: $('targetDir').value.trim(), name: br, checkout: true });
          toast(azuT('gw.issue.branch_created_toast', { branch: br }));
          if ($('refreshBtn')) $('refreshBtn').click();
        } catch (err) { toast(err.message || azuT('common.shared.failed_to_create_branch'), true); }
      };
    });
    box.querySelectorAll('[data-issue-toggle]').forEach((b) => {
      b.onclick = async () => {
        const reopen = b.dataset.issueReopen === '1';
        try {
          await api('/api/git-wb/gh-issue-toggle', { target_dir: $('targetDir').value.trim(), number: b.dataset.issueToggle, reopen });
          toast(azuT(reopen ? 'gw.issue.reopened_toast' : 'gw.issue.closed_toast', { num: b.dataset.issueToggle }));
          loadGhIssues();
        } catch (err) { toast(err.message || azuT('gw.issue.toggle_failed'), true); }
      };
    });
  } catch (err) {
    box.innerHTML = `<div style="padding:12px;text-align:center;color:var(--muted);font-size:12px;">${esc(err.message || azuT('gw.github.issue_load_failed', '無法讀取 Issue 清單'))}</div>`;
  }
}

async function loadGhVariables() {
  const box = $('ghVarList');
  if (!box) return;
  try {
    const r = await api('/api/git-wb/gh-variables', { target_dir: $('targetDir').value.trim() });
    const vars = (r && r.variables) || [];
    box.innerHTML = vars.length ? vars.map((v) => `<div class="gw-row">
      <div style="min-width:0;flex:1;">
        <div class="mono" style="font-size:12px;font-weight:700;">${esc(v.name)}</div>
        <div class="mono" style="font-size:11px;color:var(--muted);word-break:break-all;">${esc(v.value || '')}</div>
      </div>
      <button type="button" class="azu-btn xs danger" data-var-del="${esc(v.name)}" data-i18n="common.action.delete">${esc(azuT('common.action.delete'))}</button>
    </div>`).join('') : `<div style="padding:14px;text-align:center;color:var(--muted);font-size:12px;">${esc(azuT('gw.github.vars_empty', '尚未設定 Actions Variables。'))}</div>`;
    box.querySelectorAll('[data-var-del]').forEach((b) => {
      b.onclick = async () => {
        const ok = await confirmDialog(azuT('gw.var.delete_confirm_body', { name: b.dataset.varDel }), { title: azuT('gw.var.delete_confirm_title'), confirmText: azuT('common.action.delete'), cancelText: azuT('common.action.cancel'), danger: true });
        if (!ok) return;
        try {
          await api('/api/git-wb/gh-variable-delete', { target_dir: $('targetDir').value.trim(), name: b.dataset.varDel });
          toast(azuT('gw.var.deleted_toast', { name: b.dataset.varDel }));
          loadGhVariables();
        } catch (err) { toast(err.message || azuT('gw.var.delete_failed'), true); }
      };
    });
  } catch (err) {
    box.innerHTML = `<div style="padding:12px;text-align:center;color:var(--muted);font-size:12px;">${esc(err.message || azuT('gw.github.vars_load_failed', '無法讀取 Variables'))}</div>`;
  }
}

let _ghMetaCurrentSlug = '';

function renderGhRepoMeta(r) {
  if (!r || !r.ok) return;
  _ghMetaCurrentSlug = r.slug || '';
  if ($('ghMetaDesc')) $('ghMetaDesc').value = r.description || '';
  if ($('ghMetaHome')) $('ghMetaHome').value = r.homepage || '';
  const tBox = $('ghMetaTopics');
  if (tBox) {
    const topics = r.topics || [];
    tBox.innerHTML = topics.length ? topics.map((t) => `<span class="gw-topic-chip">${esc(t)}<button type="button" data-rm-topic="${esc(t)}" title="${esc(azuT('gw.github.topic_remove_title', '移除 Topic'))}">${azuSvg("x", "11px", "×")}</button></span>`).join('') : `<span style="font-size:11px;color:var(--muted);">${esc(azuT('gw.github.topics_empty', '尚無 Topics'))}</span>`;
    tBox.querySelectorAll('[data-rm-topic]').forEach((b) => {
      b.onclick = async () => {
        try {
          const res = await api('/api/git-wb/gh-repo-meta-update', { target_dir: $('targetDir').value.trim(), remove_topic: b.dataset.rmTopic });
          renderGhRepoMeta(res);
          toast(azuT('gw.repo.topic_removed_toast', { topic: b.dataset.rmTopic }));
        } catch (err) { toast(err.message || azuT('gw.repo.topic_remove_failed'), true); }
      };
    });
  }
  const envBox = $('ghMetaEnvBox');
  if (envBox) {
    const pg = r.pages || {};
    const pagesHtml = pg.enabled
      ? `<span class="azu-pill ok">${esc(azuT('gw.github.pages_enabled_pill', { status: pg.status || 'active' }, 'GitHub Pages：已啟用 ({status})'))}</span> <a href="${esc(pg.html_url)}" target="_blank" rel="noopener noreferrer" class="mono" style="color:var(--accent);">${esc(pg.cname || pg.html_url)}</a>`
      : `<span class="azu-pill">${esc(azuT('gw.github.pages_disabled_pill', 'GitHub Pages：未啟用'))}</span>`;
    const scopes = r.scopes || [];
    const scopePills = scopes.length ? scopes.map((s) => `<span class="azu-pill" style="font-size:10.5px;">${esc(s)}</span>`).join(' ') : `<span class="azu-pill">${esc(azuT('gw.github.scopes_none', '未偵測到 Scopes'))}</span>`;
    const missingRepo = scopes.length && !scopes.includes('repo');
    const missingWf = scopes.length && !scopes.includes('workflow');
    const hasMissingScope = Boolean(missingRepo || missingWf);
    const warnText = missingWf
      ? azuT('gw.github.scope_missing_wf', '缺少 workflow 權限（無法推送 Actions）')
      : (missingRepo ? azuT('gw.github.scope_missing_repo', '缺少 repo 權限') : '');
    const btnText = missingWf ? azuT('gw.github.scope_refresh_wf_btn', '補授權 workflow 權限') : azuT('gw.github.scope_refresh_repo_btn', '補授權 repo 權限');
    const warnPill = hasMissingScope
      ? ` <span class="azu-pill warn" style="font-size:11px;">${esc(warnText)}</span>`
      : '';
    const refreshHint = hasMissingScope
      ? ` <button type="button" class="azu-btn xs primary" id="ghRefreshScopeBtn" title="${esc(azuT('gw.github.scope_refresh_btn_title', '開啟 GitHub CLI 進度彈窗補授權缺少的權限'))}">${esc(btnText)}</button>`
      : '';
    envBox.innerHTML = `<div class="azu-row" style="gap:6px;flex-wrap:wrap;align-items:center;">${pagesHtml}</div><div class="azu-row" style="gap:4px;flex-wrap:wrap;align-items:center;"><span>Token Scopes：</span>${scopePills}${warnPill}${refreshHint}</div>`;
    if ($('ghRefreshScopeBtn')) {
      $('ghRefreshScopeBtn').onclick = () => {
        if (typeof window.gwOpenGhSetupModal === 'function') {
          window.gwOpenGhSetupModal({
            autoAction: 'refresh-scopes',
            onAfterDone: () => loadGhRepoMeta(),
          });
        } else if (window.azuCopyTextWithToast) {
          const cmd = 'gh auth refresh -h github.com -s repo,workflow,read:org';
          window.azuCopyTextWithToast(cmd, azuT('gw.github.copied_cmd_toast', { cmd }, '已複製：{cmd}'));
        }
      };
    }
  }
}

async function loadGhRepoMeta() {
  _ghMetaCurrentSlug = '';
  try {
    const r = await api('/api/git-wb/gh-repo-meta', { target_dir: $('targetDir').value.trim() });
    renderGhRepoMeta(r);
  } catch (err) {
    _ghMetaCurrentSlug = '';
    if ($('ghMetaEnvBox')) $('ghMetaEnvBox').textContent = err.message || azuT('gw.github.repo_meta_load_failed', '無法讀取 Repo 設定');
  }
}

function loadGithubExtPanels() {
  loadGhIssues();
  loadGhVariables();
  loadGhRepoMeta();
}

if ($('ghIssueStateSel')) $('ghIssueStateSel').onchange = loadGhIssues;
if ($('ghIssueCreateBtn')) {
  $('ghIssueCreateBtn').onclick = async () => {
    const title = ($('ghIssueTitle')?.value || '').trim();
    const labels = ($('ghIssueLabels')?.value || '').trim();
    if (!title) { toast(azuT('gw.issue.title_required'), true); return; }
    await withBtnBusy($('ghIssueCreateBtn'), '', async () => {
      try {
        await api('/api/git-wb/gh-issue-create', { target_dir: $('targetDir').value.trim(), title, labels });
        $('ghIssueTitle').value = '';
        if ($('ghIssueLabels')) $('ghIssueLabels').value = '';
        toast(azuT('gw.issue.created_toast'));
        loadGhIssues();
      } catch (err) { toast(err.message || azuT('gw.issue.create_failed'), true); }
    });
  };
}
if ($('ghVarSetBtn')) {
  $('ghVarSetBtn').onclick = async () => {
    const name = ($('ghVarName')?.value || '').trim();
    const value = $('ghVarVal')?.value || '';
    if (!name) { toast(azuT('gw.var.name_required'), true); return; }
    await withBtnBusy($('ghVarSetBtn'), '', async () => {
      try {
        await api('/api/git-wb/gh-variable-set', { target_dir: $('targetDir').value.trim(), name, value });
        $('ghVarName').value = '';
        $('ghVarVal').value = '';
        toast(azuT('gw.var.saved_toast', { name }));
        loadGhVariables();
      } catch (err) { toast(err.message || azuT('gw.var.save_failed'), true); }
    });
  };
}
if ($('ghMetaSaveBtn')) {
  $('ghMetaSaveBtn').onclick = async () => {
    await withBtnBusy($('ghMetaSaveBtn'), '', async () => {
      try {
        const res = await api('/api/git-wb/gh-repo-meta-update', {
          target_dir: $('targetDir').value.trim(),
          description: $('ghMetaDesc')?.value || '',
          homepage: $('ghMetaHome')?.value || '',
        });
        renderGhRepoMeta(res);
        toast(azuT('gw.repo.meta_saved_toast'));
      } catch (err) { toast(err.message || azuT('gw.repo.meta_save_failed'), true); }
    });
  };
}
if ($('ghMetaTopicAddBtn')) {
  $('ghMetaTopicAddBtn').onclick = async () => {
    const topic = ($('ghMetaTopicIn')?.value || '').trim().toLowerCase();
    if (!topic) { toast(azuT('gw.repo.topic_required'), true); return; }
    try {
      const res = await api('/api/git-wb/gh-repo-meta-update', { target_dir: $('targetDir').value.trim(), add_topic: topic });
      $('ghMetaTopicIn').value = '';
      renderGhRepoMeta(res);
      toast(azuT('gw.repo.topic_added_toast', { topic }));
    } catch (err) { toast(err.message || azuT('gw.repo.topic_add_failed'), true); }
  };
}
if ($('ghMetaRenameBtn')) {
  $('ghMetaRenameBtn').onclick = async () => {
    const newName = ($('ghMetaRenameIn')?.value || '').trim();
    if (!newName) { toast(azuT('gw.repo.rename_required'), true); return; }
    const curName = _ghMetaCurrentSlug.includes('/') ? _ghMetaCurrentSlug.split('/')[1] : _ghMetaCurrentSlug;
    if (curName && newName === curName) { toast(azuT('gw.repo.rename_same_error'), true); return; }
    const typed = await promptDialog(
      azuT('gw.repo.rename_confirm_body', { current: _ghMetaCurrentSlug || curName || 'this repo', next: newName }),
      '',
      { title: azuT('gw.repo.rename_confirm_title'), danger: true },
    );
    if (typed === null) return;
    if (String(typed).trim() !== newName) {
      toast(azuT('gw.repo.rename_mismatch_error'), true);
      return;
    }
    await withBtnBusy($('ghMetaRenameBtn'), '', async () => {
      try {
        const res = await api('/api/git-wb/gh-repo-rename', {
          target_dir: $('targetDir').value.trim(),
          new_name: newName,
          confirm_name: String(typed).trim(),
        });
        if ($('ghMetaRenameIn')) $('ghMetaRenameIn').value = '';
        renderGhRepoMeta(res);
        if (typeof inspectRepo === 'function') inspectRepo();
        if (typeof loadGithubOverview === 'function') loadGithubOverview({ force: true });
        if (res.origin_warning) {
          toast(azuT('gw.repo.renamed_origin_warn_toast', { name: newName }), true);
        } else {
          toast(azuT('gw.repo.renamed_toast', { name: newName }));
        }
      } catch (err) { toast(err.message || azuT('gw.repo.rename_failed'), true); }
    });
  };
}
