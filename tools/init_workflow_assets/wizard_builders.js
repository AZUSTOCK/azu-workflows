// --- Shared Pixiv-style Tag Inputs (powered by shared_ui.js) ---
const _DEFAULT_STATUS_COLORS = {
  PATCH: "#64748B", FIX: "#FB923C", HOTFIX: "#FF5722",
  DEV: "#3B82F6", REFACTOR: "#6366F1", UPDATED: "#38BDF8",
  FEATURE: "#10B981", MAJOR: "#E11D48", WIP: "#F59E0B",
};
const _wizTagWidgets = [];
const _silentTagWidget = window.azuCreateTagInput ? window.azuCreateTagInput("p_dc_silent_tags", {
  uppercase: true,
  prefix: "#",
  stripHash: true,
  splitRe: /[,，\s]+/,
  colors: _DEFAULT_STATUS_COLORS,
  suggestions: ["PATCH", "FIX", "HOTFIX", "DEV", "REFACTOR", "UPDATED"],
}) : null;
if (_silentTagWidget) _wizTagWidgets.push(_silentTagWidget);

[
  ["p_forbid_patterns", { suggestions: ["*_ori.*", "*_raw.*", "*.psd", "originals/"] }],
  ["p_ci_paths_ignore", { suggestions: ["**.md", "docs/**", "logs/**"] }],
  ["p_trigger_branches", { suggestions: ["main", "master", "dev"] }],
  ["p_ci_py_matrix", { suggestions: ["3.9", "3.10", "3.11", "3.12", "3.13"], separator: ", " }],
  ["p_exclude_dirs", { suggestions: ["logs", "tests", "docs", "tools"], separator: "," }],
  ["p_wiki_exclude", { suggestions: ["drafts/**", "_private/**", "*.tmp.md", "archive/**", "assets/raw/**"], separator: "," }],
  ["p_cache_paths", { suggestions: ["api/", "tools/.cache/", ".cache/", "dist/"], separator: "\n" }],
].forEach(([id, cfg]) => {
  const w = window.azuCreateTagInput ? window.azuCreateTagInput(id, {
    uppercase: false,
    prefix: "",
    splitRe: /[,，\r\n]+/,
    ...cfg,
  }) : null;
  if (w) _wizTagWidgets.push(w);
});
const _dispatchTagWidget = window.azuCreateTagInput ? window.azuCreateTagInput("p_dispatch_repo", {
  uppercase: false,
  prefix: "",
  separator: ", ",
  splitRe: /[,，;\r\n]+/,
  caseInsensitive: true,
  normalize: (v) => (typeof normalizeDispatchRepo === "function" ? normalizeDispatchRepo(v) : String(v || "").trim()),
  getColor: (v) => {
    const valid = typeof _DISPATCH_REPO_RE !== "undefined" ? _DISPATCH_REPO_RE.test(v) : /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(v);
    if (!valid) return "#F59E0B";
    const selfSlug = (typeof targetInfo === "object" && targetInfo && targetInfo.github_slug)
      ? String(targetInfo.github_slug).trim().toLowerCase() : "";
    if (selfSlug && v.toLowerCase() === selfSlug) return "#F59E0B";
    return "#10B981";
  },
  suggestions: [],
  placeholder: "EX: owner/repo-a, owner/repo-b",
  onChange: () => {
    if (typeof updateReleaseBundlePill === "function") updateReleaseBundlePill();
    if (typeof scheduleRefresh === "function") scheduleRefresh();
  },
}) : null;
if (_dispatchTagWidget) {
  _wizTagWidgets.push(_dispatchTagWidget);
  window._dispatchTagWidget = _dispatchTagWidget;
}

// --- Visual build_command Pipeline Builder ---
const _BUILD_COND_PRESETS = [
  { val: '[ "${{ github.event_name }}" = "repository_dispatch" ]', label: "repository_dispatch" },
  { val: '[ "${{ inputs.skip_github }}" = "true" ]', label: "inputs.skip_github == true" },
];
let _buildVisualMode = "visual";
let _buildSteps = [];

function parseBuildCommandToSteps(raw) {
  const text = String(raw || "").replace(/\r\n/g, "\n").trim();
  if (!text) return [];
  const lines = text.split("\n");
  const steps = [];
  let i = 0;
  while (i < lines.length) {
    const rawLine = lines[i];
    const trimmed = rawLine.trim();
    if (!trimmed) { i++; continue; }
    if (/^(?:for|while|until|case)\b/.test(trimmed) || trimmed.includes("<<")) return null;
    const mIf = trimmed.match(/^if\s+(.+?)(?:;\s*then|\s*;\s*then)$/);
    if (mIf) {
      const cond = mIf[1].trim();
      const thenLines = [];
      const elseLines = [];
      let inElse = false;
      let closed = false;
      i++;
      while (i < lines.length) {
        const t = lines[i].trim();
        if (/^if\s+/.test(t) || /^elif\s+/.test(t)) return null;
        if (t === "else") { inElse = true; i++; continue; }
        if (t === "fi") { closed = true; i++; break; }
        if (t) (inElse ? elseLines : thenLines).push(t);
        i++;
      }
      if (!closed) return null;
      steps.push({ type: "if", cond, thenCmd: thenLines.join("\n"), elseCmd: elseLines.join("\n") });
      continue;
    }
    if (trimmed === "then" || trimmed === "else" || trimmed === "fi") return null;
    steps.push({ type: "cmd", cmd: trimmed });
    i++;
  }
  return steps;
}

function serializeBuildSteps(steps) {
  const out = [];
  for (const s of (steps || [])) {
    if (s.type === "if") {
      const cond = String(s.cond || "").trim();
      const thenBody = String(s.thenCmd || "").trim();
      const elseBody = String(s.elseCmd || "").trim();
      if (!cond && !thenBody && !elseBody) continue;
      out.push(`if ${cond || '[ "${{ inputs.skip_github }}" = "true" ]'}; then`);
      (thenBody ? thenBody.split("\n") : [":"]).forEach((l) => out.push("  " + l.trim()));
      if (elseBody) {
        out.push("else");
        elseBody.split("\n").forEach((l) => out.push("  " + l.trim()));
      }
      out.push("fi");
    } else {
      const c = String(s.cmd || "").trim();
      if (c) out.push(c);
    }
  }
  return out.join("\n");
}

function _setBuildMode(mode) {
  _buildVisualMode = mode === "raw" ? "raw" : "visual";
  const wrap = $("buildVisualWrap"), ta = $("p_build_cmd");
  const vBtn = $("buildModeVisualBtn"), rBtn = $("buildModeRawBtn");
  if (wrap) wrap.classList.toggle("hidden", _buildVisualMode !== "visual");
  if (ta) ta.classList.toggle("hidden", _buildVisualMode === "visual");
  if (vBtn) vBtn.classList.toggle("active", _buildVisualMode === "visual");
  if (rBtn) rBtn.classList.toggle("active", _buildVisualMode === "raw");
}

function _commitBuildSteps() {
  const ta = $("p_build_cmd");
  if (!ta) return;
  ta.value = serializeBuildSteps(_buildSteps);
  scheduleRefresh();
}

function _buildStepSummary(st) {
  if (!st) return "";
  if (st.type === "if") {
    const c = String(st.cond || "").trim();
    const th = String(st.thenCmd || "").trim().split(/\r?\n/)[0] || "";
    return (c ? `if ${c}` : "") + (th ? ` -> ${th}` : "");
  }
  return String(st.cmd || "").trim().split(/\r?\n/)[0] || "";
}

function _renderBuildSteps() {
  const listEl = $("buildStepsList");
  if (!listEl) return;
  if (!_buildSteps.length) {
    const emptyTxt = azuT('init.no_build_steps_yet_click_below_to_ad', '尚未新增建置步驟，點擊下方按鈕新增指令或條件分支。');
    listEl.innerHTML = `<div class="vbuild-empty">${esc(emptyTxt)}</div>`;
    return;
  }
  const gripTitle = azuT('init.drag_to_reorder_step', '拖曳調整步驟順序');
  const foldTitle = azuT('init.collapse_expand_step', '折疊／展開此步驟');
  const dupTitle = azuT('init.duplicate_step', '複製此步驟');
  listEl.innerHTML = _buildSteps.map((st, idx) => {
    const isIf = st.type === "if";
    const badge = isIf ? "IF / ELSE" : "CMD";
    const summary = _buildStepSummary(st);
    const folded = Boolean(st._folded);
    const presetOpts = _BUILD_COND_PRESETS.map((p) =>
      `<option value="${esc(p.val)}"${p.val === st.cond ? " selected" : ""}>${esc(p.label)}</option>`
    ).join("");
    const bodyHtml = isIf
      ? `<div class="vbuild-row"><span class="vbuild-lbl">IF</span><select data-b-preset="${idx}"><option value="">--</option>${presetOpts}</select><input type="text" data-b-field="cond" data-b-idx="${idx}" value="${esc(st.cond || "")}" placeholder='[ "\${{ inputs.skip_github }}" = "true" ]' /></div>` +
        `<div class="vbuild-row"><span class="vbuild-lbl">THEN</span><textarea data-b-field="thenCmd" data-b-idx="${idx}" placeholder="python -u generate_projects.py --skip-github">${esc(st.thenCmd || "")}</textarea></div>` +
        `<div class="vbuild-row"><span class="vbuild-lbl">ELSE</span><textarea data-b-field="elseCmd" data-b-idx="${idx}" placeholder="python -u generate_projects.py">${esc(st.elseCmd || "")}</textarea></div>`
      : `<div class="vbuild-row"><input type="text" data-b-field="cmd" data-b-idx="${idx}" value="${esc(st.cmd || "")}" placeholder="EX: python -u -m tools.deployment.prepare_public_site --compare-previous" /></div>`;
    return `<div class="azu-block${folded ? " is-collapsed" : ""}" data-b-step="${idx}">` +
      `<div class="azu-block-head" tabindex="0">` +
      `<div class="azu-block-title"><span class="azu-block-grip" title="${esc(gripTitle)}">&#10303;</span><span class="azu-block-badge${isIf ? " is-info" : ""}">${badge} #${idx + 1}</span><span class="azu-block-summary" data-b-sum="${idx}" title="${esc(summary)}">${esc(summary)}</span></div>` +
      `<div class="azu-block-acts">` +
      `<button type="button" class="small" data-b-fold="${idx}" title="${esc(foldTitle)}">${folded ? "+" : "&#8722;"}</button>` +
      `<button type="button" class="small" data-b-dup="${idx}" title="${esc(dupTitle)}">${azuSvg("copy", "12px", "&#10697;")}</button>` +
      `<button type="button" class="small" data-b-move="-1" data-b-idx="${idx}"${idx === 0 ? " disabled" : ""}>${azuSvg("arrowUp", "12px", "&#8593;")}</button>` +
      `<button type="button" class="small" data-b-move="1" data-b-idx="${idx}"${idx === _buildSteps.length - 1 ? " disabled" : ""}>${azuSvg("arrowDown", "12px", "&#8595;")}</button>` +
      `<button type="button" class="small danger" data-b-del="${idx}">${azuSvg("x", "12px", "&#215;")}</button>` +
      `</div></div><div class="azu-block-body">${bodyHtml}</div></div>`;
  }).join("");

  const syncSummary = (idx) => {
    const sumEl = listEl.querySelector(`[data-b-sum="${idx}"]`);
    if (sumEl && _buildSteps[idx]) {
      const s = _buildStepSummary(_buildSteps[idx]);
      sumEl.textContent = s;
      sumEl.title = s;
    }
  };
  listEl.querySelectorAll("[data-b-preset]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const idx = Number(sel.dataset.bPreset);
      if (!sel.value || !_buildSteps[idx]) return;
      _buildSteps[idx].cond = sel.value;
      const inp = listEl.querySelector(`[data-b-field="cond"][data-b-idx="${idx}"]`);
      if (inp) inp.value = sel.value;
      syncSummary(idx);
      _commitBuildSteps();
    });
  });
  listEl.querySelectorAll("[data-b-field]").forEach((el) => {
    el.addEventListener("input", () => {
      const idx = Number(el.dataset.bIdx);
      if (_buildSteps[idx]) {
        _buildSteps[idx][el.dataset.bField] = el.value;
        syncSummary(idx);
        _commitBuildSteps();
      }
    });
  });
  listEl.querySelectorAll("[data-b-fold]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.bFold);
      if (!_buildSteps[idx]) return;
      _buildSteps[idx]._folded = !_buildSteps[idx]._folded;
      _renderBuildSteps();
    });
  });
  listEl.querySelectorAll("[data-b-dup]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.bDup);
      if (!_buildSteps[idx]) return;
      const copy = { ..._buildSteps[idx], _folded: false };
      _buildSteps.splice(idx + 1, 0, copy);
      _renderBuildSteps();
      _commitBuildSteps();
    });
  });
  listEl.querySelectorAll("[data-b-move]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.bIdx), delta = Number(btn.dataset.bMove);
      const next = idx + delta;
      if (next < 0 || next >= _buildSteps.length) return;
      const tmp = _buildSteps[idx];
      _buildSteps[idx] = _buildSteps[next];
      _buildSteps[next] = tmp;
      _renderBuildSteps();
      _commitBuildSteps();
    });
  });
  listEl.querySelectorAll("[data-b-del]").forEach((btn) => {
    btn.addEventListener("click", () => {
      _buildSteps.splice(Number(btn.dataset.bDel), 1);
      _renderBuildSteps();
      _commitBuildSteps();
    });
  });
}

function syncBuildVisualFromTextarea() {
  const ta = $("p_build_cmd");
  if (!ta) return;
  const parsed = parseBuildCommandToSteps(ta.value);
  if (parsed === null) {
    _setBuildMode("raw");
    return;
  }
  _buildSteps = parsed;
  _renderBuildSteps();
  _setBuildMode("visual");
}

if ($("buildModeVisualBtn")) {
  $("buildModeVisualBtn").addEventListener("click", () => {
    const parsed = parseBuildCommandToSteps($("p_build_cmd") ? $("p_build_cmd").value : "");
    if (parsed === null) {
      toast(azuT('init.this_script_uses_advanced_shell_synt', '目前腳本包含進階語法，已保留於原始腳本模式'), true);
      _setBuildMode("raw");
      return;
    }
    _buildSteps = parsed;
    _renderBuildSteps();
    _setBuildMode("visual");
  });
}
if ($("buildModeRawBtn")) {
  $("buildModeRawBtn").addEventListener("click", () => _setBuildMode("raw"));
}
if ($("buildAddCmdBtn")) {
  $("buildAddCmdBtn").addEventListener("click", () => {
    _buildSteps.push({ type: "cmd", cmd: "" });
    _renderBuildSteps();
    _commitBuildSteps();
  });
}
if ($("buildAddIfBtn")) {
  $("buildAddIfBtn").addEventListener("click", () => {
    _buildSteps.push({ type: "if", cond: _BUILD_COND_PRESETS[1].val, thenCmd: "", elseCmd: "" });
    _renderBuildSteps();
    _commitBuildSteps();
  });
}
if (typeof window.azuBindBlockSort === "function" && $("buildStepsList")) {
  window.azuBindBlockSort($("buildStepsList"), {
    getIndex: (el) => Number(el.dataset.bStep),
    getLabel: (el, idx) => {
      const st = _buildSteps[idx];
      if (!st) return `#${idx + 1}`;
      const sum = _buildStepSummary(st);
      const tag = `${st.type === "if" ? "IF / ELSE" : "CMD"} #${idx + 1}`;
      return sum ? `${tag} · ${sum.slice(0, 32)}` : tag;
    },
    onReorder: (fromIdx, toIdx) => {
      const [moved] = _buildSteps.splice(fromIdx, 1);
      _buildSteps.splice(toIdx, 0, moved);
      _renderBuildSteps();
      _commitBuildSteps();
    },
    paletteButtons: [
      { el: $("buildAddCmdBtn"), type: "cmd" },
      { el: $("buildAddIfBtn"), type: "if" },
    ],
    onPaletteDrop: (pType, dest) => {
      const newStep = pType === "if"
        ? { type: "if", cond: _BUILD_COND_PRESETS[1].val, thenCmd: "", elseCmd: "" }
        : { type: "cmd", cmd: "" };
      _buildSteps.splice(dest, 0, newStep);
      _renderBuildSteps();
      _commitBuildSteps();
    },
  });
}

// --- Visual extra_with_yaml Key/Value Table ---
let _extraKvMode = "visual";
let _extraKvRows = [];

function parseExtraWithKv(raw) {
  const text = String(raw || "").replace(/\r\n/g, "\n").trim();
  if (!text) return [];
  const rows = [];
  for (const line of text.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    if (/^\s+/.test(line)) return null;
    const idx = trimmed.indexOf(":");
    if (idx <= 0) return null;
    const key = trimmed.slice(0, idx).trim();
    const val = trimmed.slice(idx + 1).trim();
    if (!/^[A-Za-z0-9_-]+$/.test(key) || val === "|" || val === ">") return null;
    rows.push({ key, val });
  }
  return rows;
}

function serializeExtraWithKv(rows) {
  return (rows || [])
    .filter((r) => String(r.key || "").trim())
    .map((r) => `${String(r.key).trim()}: ${String(r.val || "").trim()}`.trimEnd())
    .join("\n");
}

function _setExtraKvMode(mode) {
  _extraKvMode = mode === "raw" ? "raw" : "visual";
  const wrap = $("extraKvWrap"), ta = $("p_extra_with");
  const vBtn = $("extraModeVisualBtn"), rBtn = $("extraModeRawBtn");
  if (wrap) wrap.classList.toggle("hidden", _extraKvMode !== "visual");
  if (ta) ta.classList.toggle("hidden", _extraKvMode === "visual");
  if (vBtn) vBtn.classList.toggle("active", _extraKvMode === "visual");
  if (rBtn) rBtn.classList.toggle("active", _extraKvMode === "raw");
}

function _commitExtraKv() {
  const ta = $("p_extra_with");
  if (!ta) return;
  ta.value = serializeExtraWithKv(_extraKvRows);
  scheduleRefresh();
}

function _moveExtraKv(fromIdx, destIdx) {
  if (fromIdx === destIdx || fromIdx < 0 || fromIdx >= _extraKvRows.length) return;
  const [item] = _extraKvRows.splice(fromIdx, 1);
  const clamped = Math.max(0, Math.min(_extraKvRows.length, destIdx));
  _extraKvRows.splice(clamped, 0, item);
  _renderExtraKv();
  _commitExtraKv();
}

function _renderExtraKv() {
  const listEl = $("extraKvList");
  if (!listEl) return;
  if (!_extraKvRows.length) {
    const emptyTxt = azuT('init.no_extra_with_parameters_yet', '尚未新增額外 with 參數。');
    listEl.innerHTML = `<div class="vbuild-empty">${esc(emptyTxt)}</div>`;
    return;
  }
  const gripTitle = azuT('init.drag_to_reorder_alt_when_focused', '拖曳調整順序（聚焦後可按 Alt + ↑ / ↓）');
  listEl.innerHTML = _extraKvRows.map((row, idx) =>
    `<div class="azu-block vbuild-kv-row" data-kv-row="${idx}" tabindex="0">` +
    `<span class="azu-block-grip" title="${esc(gripTitle)}">&#10303;</span>` +
    `<input type="text" data-kv-f="key" data-kv-i="${idx}" value="${esc(row.key || "")}" placeholder="custom_flag" />` +
    `<input type="text" data-kv-f="val" data-kv-i="${idx}" value="${esc(row.val || "")}" placeholder="true" />` +
    `<div class="vbuild-kv-acts">` +
    `<button type="button" class="small" data-kv-move="-1" data-kv-i="${idx}"${idx === 0 ? " disabled" : ""}>${azuSvg("arrowUp", "12px", "&#8593;")}</button>` +
    `<button type="button" class="small" data-kv-move="1" data-kv-i="${idx}"${idx === _extraKvRows.length - 1 ? " disabled" : ""}>${azuSvg("arrowDown", "12px", "&#8595;")}</button>` +
    `<button type="button" class="small danger" data-kv-del="${idx}">${azuSvg("x", "12px", "&#215;")}</button>` +
    `</div>` +
    `</div>`
  ).join("");
  listEl.querySelectorAll("[data-kv-f]").forEach((inp) => {
    inp.addEventListener("input", () => {
      const idx = Number(inp.dataset.kvI);
      if (_extraKvRows[idx]) {
        _extraKvRows[idx][inp.dataset.kvF] = inp.value;
        _commitExtraKv();
      }
    });
  });
  listEl.querySelectorAll("[data-kv-move]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.kvI);
      const next = idx + Number(btn.dataset.kvMove);
      if (next >= 0 && next < _extraKvRows.length) _moveExtraKv(idx, next);
    });
  });
  listEl.querySelectorAll("[data-kv-del]").forEach((btn) => {
    btn.addEventListener("click", () => {
      _extraKvRows.splice(Number(btn.dataset.kvDel), 1);
      _renderExtraKv();
      _commitExtraKv();
    });
  });
  if (!listEl.dataset.azuKvSortBound && typeof window.azuBindBlockSort === "function") {
    listEl.dataset.azuKvSortBound = "1";
    window.azuBindBlockSort(listEl, {
      itemSelector: ".vbuild-kv-row",
      headSelector: ".vbuild-kv-row",
      collapseOnDrag: false,
      getIndex: (el) => Number(el.dataset.kvRow),
      getLabel: (el, idx) => {
        const k = (el.querySelector('[data-kv-f="key"]')?.value || "").trim();
        return k ? `${k}` : `with #${idx + 1}`;
      },
      onReorder: (fromIdx, destIdx) => _moveExtraKv(fromIdx, destIdx),
    });
  }
}

function syncExtraKvFromTextarea() {
  const ta = $("p_extra_with");
  if (!ta) return;
  const parsed = parseExtraWithKv(ta.value);
  if (parsed === null) {
    _setExtraKvMode("raw");
    return;
  }
  _extraKvRows = parsed;
  _renderExtraKv();
  _setExtraKvMode("visual");
}

if ($("extraModeVisualBtn")) {
  $("extraModeVisualBtn").addEventListener("click", () => {
    const parsed = parseExtraWithKv($("p_extra_with") ? $("p_extra_with").value : "");
    if (parsed === null) {
      toast(azuT('init.this_yaml_uses_nested_or_multiline_s', '目前 YAML 包含巢狀或多行語法，已保留於原始 YAML 模式'), true);
      _setExtraKvMode("raw");
      return;
    }
    _extraKvRows = parsed;
    _renderExtraKv();
    _setExtraKvMode("visual");
  });
}
if ($("extraModeRawBtn")) {
  $("extraModeRawBtn").addEventListener("click", () => _setExtraKvMode("raw"));
}
if ($("extraKvAddBtn")) {
  $("extraKvAddBtn").addEventListener("click", () => {
    _extraKvRows.push({ key: "", val: "" });
    _renderExtraKv();
  });
}

function syncSilentTagsFromHidden() {
  _wizTagWidgets.forEach((w) => w.syncFromInput());
  syncBuildVisualFromTextarea();
  syncExtraKvFromTextarea();
}
syncBuildVisualFromTextarea();
syncExtraKvFromTextarea();

// --- VS Code-style Interactive Rule Tree ---
let _rtMode = "gitignore";
let _rtExpanded = new Set();
let _rtTimer = null;
let _rtLastData = null;
let _rtNodeMap = new Map();
let _rtLoadedDir = "";
let _rtReqSeq = 0;
let _rtFilter = "all";
let _rtQuery = "";

const _RT_MODE_CFG = {
  gitignore: {
    label: ".gitignore",
    textareaId: "p_gitignore_entries",
    checkboxId: "p_manage_gitignore",
    rootSlash: false,
    getLines: () => _getGiLines(),
    afterSet: () => syncGiPresetChips(),
  },
  gitattributes: {
    label: "export-ignore",
    textareaId: "p_gitattributes_ei",
    checkboxId: "p_manage_gitattributes",
    rootSlash: true,
    getLines: () => _getEiLines(),
    afterSet: () => syncEiPresetChips(),
  },
  bundle: {
    label: ".release_bundle.json",
    textareaId: "p_bundle_exclude",
    checkboxId: "p_manage_bundle",
    rootSlash: false,
    getLines: () => String($("p_bundle_exclude") ? $("p_bundle_exclude").value : "").split(/[\r\n]+/).map((s) => s.trim()).filter((s) => s && !s.startsWith("#")),
    afterSet: () => updateGroupVisibility(),
  },
};
function _rtCfg() { return _RT_MODE_CFG[_rtMode] || _RT_MODE_CFG.gitignore; }
function _rtGetActiveLines() { return _rtCfg().getLines(); }
function _rtSetActiveLines(lines) {
  const c = _rtCfg();
  if ($(c.textareaId)) $(c.textareaId).value = lines.join("\n");
  if (lines.length && $(c.checkboxId) && !$(c.checkboxId).checked) $(c.checkboxId).checked = true;
  c.afterSet();
  scheduleRefresh();
  scheduleRuleTreeRefresh();
}

function _rtSyncPatChips() {
  const active = new Set(_rtGetActiveLines());
  document.querySelectorAll("[data-rt-pat]").forEach((btn) => {
    btn.classList.toggle("active", active.has(btn.dataset.rtPat));
  });
}

function _rtCanonicalRuleForNode(node) {
  const pre = _rtCfg().rootSlash ? "/" : "";
  return node.dir ? `${pre}${node.path}/` : `${pre}${node.path}`;
}

function _rtToggleNodeRule(node) {
  if (node.ignored && node.kind === "manual") {
    toast(t("rt_manual_ro"));
    return;
  }
  const lines = _rtGetActiveLines();
  if (node.ignored && node.kind === "managed" && node.rule) {
    const idx = lines.indexOf(node.rule);
    if (idx >= 0) {
      lines.splice(idx, 1);
      _rtSetActiveLines(lines);
      return;
    }
  }
  const rule = _rtCanonicalRuleForNode(node);
  const idx = lines.indexOf(rule);
  if (idx >= 0) lines.splice(idx, 1);
  else lines.push(rule);
  _rtSetActiveLines(lines);
}

function _rtFileExtPatterns(node) {
  if (node.dir) return [];
  const name = node.name || "";
  const dot = name.lastIndexOf(".");
  if (dot <= 0 || dot >= name.length - 1) return [];
  const ext = name.slice(dot);
  const slash = (node.path || "").lastIndexOf("/");
  const out = [`*${ext}`];
  if (slash > 0) {
    const dir = node.path.slice(0, slash);
    out.unshift(`${_rtCfg().rootSlash ? "/" : ""}${dir}/*${ext}`);
  }
  return out;
}

function _rtFmtSize(bytes) {
  const b = Number(bytes || 0);
  if (b < 1024) return `${b} B`;
  if (b < 1048576) return `${(b / 1024).toFixed(b >= 102400 ? 0 : 1)} KB`;
  return `${(b / 1048576).toFixed(1)} MB`;
}

function _rtMatchesFilter(node, q, filt) {
  if (q && !(node.path || "").toLowerCase().includes(q)) return false;
  if (filt === "kept") return !node.ignored;
  if (filt === "ignored") return Boolean(node.ignored);
  if (filt === "warn") return Boolean(node.tracked && node.ignored && _rtMode === "gitignore");
  return true;
}

function _rtFilterTree(nodes, q, filt) {
  if (!q && filt === "all") return nodes || [];
  const out = [];
  for (const node of nodes || []) {
    if (node.dir) {
      const kids = _rtFilterTree(node.children || [], q, filt);
      if (kids.length || (!q && filt === "all") || (q && (node.path || "").toLowerCase().includes(q) && filt === "all")) {
        out.push({ ...node, children: kids, _forceOpen: kids.length > 0 });
      }
    } else if (_rtMatchesFilter(node, q, filt)) {
      out.push(node);
    }
  }
  return out;
}

function _renderRuleTreeNodes(nodes, depth, outArr, activeSet) {
  const act = activeSet || new Set(_rtGetActiveLines());
  const showSize = _rtMode === "gitattributes" || _rtMode === "bundle";
  for (const node of nodes || []) {
    const hasKids = node.dir && Array.isArray(node.children) && node.children.length > 0;
    const isExp = Boolean(node._forceOpen || _rtExpanded.has(node.path));
    const pad = 10 + depth * 16;
    const chev = node.dir ? (hasKids ? (isExp ? "▾" : "▸") : "·") : "";
    const icon = `<span data-svg="${node.dir ? "folder" : "doc"}"></span>`;
    const badges = [];
    if (showSize && !node.dir && typeof node.size === "number") {
      const large = node.size >= 512000 ? " is-large" : "";
      badges.push(`<span class="azu-rt-size${large}">${_rtFmtSize(node.size)}</span>`);
    }
    if (node.ignored && node.kind === "managed") {
      badges.push(`<span class="azu-rt-badge managed" title="${esc(node.rule)}">${esc(t("rt_badge_managed"))} · ${esc(node.rule)}</span>`);
    } else if (node.ignored && node.kind === "manual") {
      badges.push(`<span class="azu-rt-badge manual" title="${esc(node.rule)}">${esc(t("rt_badge_manual"))} · ${esc(node.rule)}</span>`);
    }
    if (node.tracked && node.ignored && _rtMode === "gitignore") {
      badges.push(`<span class="azu-rt-badge warn" title="git rm --cached">${esc(t("rt_badge_tracked"))} · git rm --cached</span>`);
    }
    const extPats = _rtFileExtPatterns(node);
    let actsHtml = "";
    if (extPats.length) {
      const anyAct = extPats.some((ep) => act.has(ep));
      actsHtml = `<span class="azu-rt-acts${anyAct ? " has-active" : ""}">` +
        extPats.map((ep) => `<button type="button" class="azu-rt-act-btn${act.has(ep) ? " active" : ""}" data-rt-quick-pat="${esc(ep)}">${esc(ep)}</button>`).join("") +
        `</span>`;
    }
    outArr.push(
      `<div class="azu-rt-row${node.ignored ? " is-muted" : ""}" style="padding-left:${pad}px;" data-rt-path="${esc(node.path)}" data-rt-dir="${node.dir ? "1" : "0"}">` +
      `<span class="azu-rt-chev" data-rt-chev="${esc(node.path)}">${chev}</span>` +
      `<span class="azu-rt-icon">${icon}</span>` +
      `<span class="azu-rt-name">${esc(node.name)}</span>` +
      actsHtml +
      badges.join("") +
      `</div>`
    );
    if (hasKids && isExp) {
      _renderRuleTreeNodes(node.children, depth + 1, outArr, act);
    }
  }
}

function _rtIndexNodes(nodes, map) {
  for (const n of nodes || []) {
    map.set(n.path, n);
    if (n.children) _rtIndexNodes(n.children, map);
  }
}

function _renderRuleTreeView(data, errMsg = "") {
  const listEl = $("rtTreeList");
  const statsEl = $("rtStatsText");
  const warnEl = $("rtTrackedWarn");
  const barEl = $("rtBarFill");
  if (!listEl) return;
  _rtSyncPatChips();
  if (!data || !data.ok) {
    const msg = errMsg || t("rt_empty_hint");
    listEl.innerHTML = `<div class="azu-rt-empty">${esc(msg)}</div>`;
    if (statsEl) statsEl.textContent = msg;
    if (warnEl) warnEl.classList.add("hidden");
    if (barEl) barEl.style.width = "100%";
    return;
  }
  const kept = Number(data.kept_count || 0);
  const ignored = Number(data.ignored_count || 0);
  const total = kept + ignored;
  const pct = total > 0 ? Math.round((kept / total) * 100) : 100;
  if (barEl) barEl.style.width = `${pct}%`;
  if (statsEl) {
    statsEl.textContent = `${_rtCfg().label} · ${kept} / ${total} (${pct}%) · -${ignored}`;
  }
  const trk = Number(data.tracked_ignored_count || 0);
  if (warnEl) {
    if (trk > 0 && _rtMode === "gitignore") {
      warnEl.textContent = `${t("rt_badge_tracked")}: ${trk} (git rm --cached)`;
      warnEl.classList.remove("hidden");
    } else {
      warnEl.classList.add("hidden");
    }
  }
  const enBtn = $("rtEnableManagedBtn");
  if (enBtn) {
    const chk = $(_rtCfg().checkboxId);
    const isManagedChk = Boolean(chk && chk.checked);
    enBtn.classList.toggle("hidden", isManagedChk);
  }
  const rows = [];
  const visibleTree = _rtFilterTree(data.tree || [], _rtQuery, _rtFilter);
  _renderRuleTreeNodes(visibleTree, 0, rows, new Set(_rtGetActiveLines()));
  listEl.innerHTML = rows.length ? rows.join("") : `<div class="azu-rt-empty">${esc(t("rt_no_files"))}</div>`;
  if (window.azuHydrateSvgs) window.azuHydrateSvgs(listEl);

}

if ($("rtTreeList")) {
  $("rtTreeList").addEventListener("click", (e) => {
    const qBtn = e.target && e.target.closest("[data-rt-quick-pat]");
    if (qBtn) {
      e.stopPropagation();
      const pat = qBtn.dataset.rtQuickPat;
      const lines = _rtGetActiveLines();
      const idx = lines.indexOf(pat);
      if (idx >= 0) lines.splice(idx, 1);
      else lines.push(pat);
      _rtSetActiveLines(lines);
      return;
    }
    const row = e.target && e.target.closest(".azu-rt-row");
    if (!row) return;
    const path = row.dataset.rtPath;
    const node = _rtNodeMap.get(path);
    if (!node) return;
    if (e.target && e.target.closest("[data-rt-chev]") && node.dir) {
      if (_rtExpanded.has(path)) _rtExpanded.delete(path);
      else _rtExpanded.add(path);
      _renderRuleTreeView(_rtLastData);
      return;
    }
    _rtToggleNodeRule(node);
  });
}

async function refreshRuleTree() {
  const dir = ($("targetDir") && $("targetDir").value || "").trim();
  const seq = ++_rtReqSeq;
  if (!dir) {
    _rtLoadedDir = "";
    _rtLastData = null;
    _rtNodeMap = new Map();
    _renderRuleTreeView(null);
    return;
  }
  _rtLoadedDir = dir;
  try {
    const managedRules = _rtGetActiveLines().join("\n");
    const reqPayload = { target_dir: dir, mode: _rtMode, managed_rules: managedRules };
    if (_rtMode === "bundle" && $("p_bundle_include")) reqPayload.include_paths = $("p_bundle_include").value;
    const data = await _wizFetch("/api/repo-rule-tree", reqPayload, { checkOk: false });
    if (seq !== _rtReqSeq) return;
    if (!data || !data.ok) {
      const errDetail = (data && data.error) ? `${t("rt_load_err")} (${data.error})` : t("rt_load_err");
      _rtLastData = null;
      _rtNodeMap = new Map();
      _renderRuleTreeView(null, errDetail);
      return;
    }
    _rtLastData = data;
    _rtNodeMap = new Map();
    _rtIndexNodes(data.tree || [], _rtNodeMap);
    _renderRuleTreeView(data);
  } catch (err) {
    if (seq !== _rtReqSeq) return;
    const errDetail = (err && err.message) ? `${t("rt_load_err")} (${err.message})` : t("rt_load_err");
    _rtLastData = null;
    _rtNodeMap = new Map();
    _renderRuleTreeView(null, errDetail);
  }
}

function scheduleRuleTreeRefresh() {
  clearTimeout(_rtTimer);
  _rtTimer = setTimeout(refreshRuleTree, 180);
}

document.querySelectorAll("[data-rt-mode]").forEach((btn) => {
  btn.addEventListener("click", () => {
    _rtMode = btn.dataset.rtMode;
    document.querySelectorAll("[data-rt-mode]").forEach((b) => b.classList.toggle("active", b.dataset.rtMode === _rtMode));
    _rtSyncPatChips();
    refreshRuleTree();
  });
});

document.querySelectorAll("[data-rt-pat]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const pat = btn.dataset.rtPat;
    const lines = _rtGetActiveLines();
    const idx = lines.indexOf(pat);
    if (idx >= 0) lines.splice(idx, 1);
    else lines.push(pat);
    _rtSetActiveLines(lines);
  });
});

if ($("rtAddPatBtn") && $("rtCustomPat")) {
  const _addCustomRtPat = () => {
    const pat = $("rtCustomPat").value.trim();
    if (!pat) return;
    const lines = _rtGetActiveLines();
    if (!lines.includes(pat)) {
      lines.push(pat);
      _rtSetActiveLines(lines);
    }
    $("rtCustomPat").value = "";
  };
  $("rtAddPatBtn").addEventListener("click", _addCustomRtPat);
  $("rtCustomPat").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      _addCustomRtPat();
    }
  });
}

if ($("rtRefreshBtn")) {
  $("rtRefreshBtn").addEventListener("click", refreshRuleTree);
}
if ($("rtEnableManagedBtn")) {
  $("rtEnableManagedBtn").addEventListener("click", () => {
    const chk = $(_rtCfg().checkboxId);
    if (chk && !chk.checked) {
      chk.checked = true;
      updateGroupVisibility();
      scheduleRefresh();
      _renderRuleTreeView(_rtLastData);
    }
  });
}
["p_manage_gitattributes", "p_manage_gitignore", "p_manage_bundle"].forEach((id) => {
  if ($(id)) $(id).addEventListener("change", () => {
    if (_rtLastData) _renderRuleTreeView(_rtLastData);
  });
});
["p_bundle_include", "p_bundle_exclude"].forEach((id) => {
  if ($(id)) $(id).addEventListener("input", () => {
    if (_rtMode === "bundle") scheduleRuleTreeRefresh();
  });
});

if ($("rtSearchInput")) {
  $("rtSearchInput").addEventListener("input", (e) => {
    _rtQuery = String(e.target.value || "").trim().toLowerCase();
    if (_rtLastData) _renderRuleTreeView(_rtLastData);
  });
}
document.querySelectorAll("[data-rt-filter]").forEach((btn) => {
  btn.addEventListener("click", () => {
    _rtFilter = btn.dataset.rtFilter || "all";
    document.querySelectorAll("[data-rt-filter]").forEach((b) => b.classList.toggle("active", b.dataset.rtFilter === _rtFilter));
    if (_rtLastData) _renderRuleTreeView(_rtLastData);
  });
});
if ($("rtExpandAllBtn")) {
  $("rtExpandAllBtn").addEventListener("click", () => {
    _rtNodeMap.forEach((n, path) => { if (n.dir) _rtExpanded.add(path); });
    if (_rtLastData) _renderRuleTreeView(_rtLastData);
  });
}
if ($("rtCollapseAllBtn")) {
  $("rtCollapseAllBtn").addEventListener("click", () => {
    _rtExpanded.clear();
    if (_rtLastData) _renderRuleTreeView(_rtLastData);
  });
}
if ($("rtTrackedWarn")) {
  $("rtTrackedWarn").addEventListener("click", async () => {
    const paths = (_rtLastData && Array.isArray(_rtLastData.tracked_ignored_paths)) ? _rtLastData.tracked_ignored_paths : [];
    if (!paths.length) return;
    const cmd = "git rm --cached " + paths.map((fp) => `"${fp.replace(/"/g, '\\"')}"`).join(" ");
    const ok = typeof window.azuCopyText === "function" ? await window.azuCopyText(cmd) : false;
    toast(ok ? t("rt_copied_rm").replace("{0}", String(paths.length)) : cmd);
  });
}

$("previewBundleBtn").addEventListener("click", async () => {
  const dir = ($("targetDir").value || "").trim();
  if (!dir) { toast(azuT('init.please_select_a_target_repository_fo', '請先選擇目標專案資料夾'), true); return; }
  const box = $("bundlePreviewBox");
  box.style.display = "flex";
  box.className = "status-box";
  box.textContent = azuT('init.scanning_repository_files', '正在掃描專案檔案…');
  try {
    const opts = getOptions();
    const data = await _wizFetch("/api/release-bundle-preview", { target_dir: dir, options: opts });
    const ga = data.gitattributes || {};
    const bd = data.bundle || null;
    const _listHtml = (items, total, label) => {
      const cap = total > items.length ? ` <span class="sub">${esc(azuT('init.showing_first_n', { p1: items.length }, '（僅顯示前 {p1} 筆）'))}</span>` : "";
      const body = items.length ? items.join("\n") : azuT('init.none', '（無）');
      return `<details style="margin-top:4px;"><summary style="cursor:pointer;font-size:12px;">${esc(label)} (${total})${cap}</summary><pre class="bundle-pv-list">${esc(body)}</pre></details>`;
    };
    const parts = [
      `<div class="badges"><span class="pill">${esc(azuT('init.scanned_files_pill', { p1: data.total_scanned ?? ((ga.included_count || 0) + (ga.excluded_count || 0)) }, '已掃描 {p1} 檔'))}</span>${data.truncated ? `<span class="pill warn">${esc(azuT('init.scan_limit_truncated', '已達掃描上限，僅顯示部分結果'))}</span>` : ""}</div>`,
      `<div style="font-size:12px;"><strong>.gitattributes (Source Archive)</strong>: <span class="pill ok">${esc(azuT('init.kept_files_pill', { p1: ga.included_count || 0 }, '保留 {p1} 檔'))}</span> <span class="pill warn">${esc(azuT('init.excluded_files_pill', { p1: ga.excluded_count || 0 }, '排除 {p1} 檔'))}</span></div>`,
      _listHtml(ga.excluded_sample || [], ga.excluded_count || 0, azuT('init.view_excluded_files', '檢視排除清單')),
    ];
    if (bd) {
      const bSrc = esc(bd.source || ".release_bundle.json");
      const refTag = bd.managed === false ? ` <span class="pill info">${esc(azuT('init.ref_preview_pill', '參考預覽'))}</span>` : "";
      parts.push(`<div style="font-size:12px;margin-top:6px;"><strong>${bSrc}</strong>${refTag} (<code>${esc(bd.zip_name || "")}</code>): <span class="pill ok">${esc(azuT('init.bundled_files_pill', { p1: bd.included_count || 0 }, '打包 {p1} 檔'))}</span> <span class="pill">${esc(azuT('init.excluded_files_pill', { p1: bd.excluded_count || 0 }, '排除 {p1} 檔'))}</span></div>`);
      parts.push(_listHtml(bd.included_sample || [], bd.included_count || 0, azuT('init.view_bundled_files', '檢視打包清單')));
    }
    box.className = "status-box ok";
    box.innerHTML = parts.join("");
    if (window.azuApplyI18n) window.azuApplyI18n(box);
  } catch (err) {
    box.className = "status-box err";
    box.textContent = err.message || azuT('init.preview_failed_to_load', '預覽載入失敗');
  }
});

$("copyBtn").addEventListener("click", async () => {
  if (!activeFile || !generatedFiles[activeFile]) return;
  if (await window.azuCopyText(generatedFiles[activeFile])) toast(t("toast_copied") + activeFile);
});

let _confirmChangedFiles = [];
let _confirmHasObs = false;
let _confirmDeselected = [];
let _confirmDiscarded = new Set();
let _confirmOverrides = {};
let _confirmDiffCtrl = null;
function _isModifiedConfirmFile(f) {
  const fp = f.rel_path || f.path || f;
  const conflicts = new Set(targetInfo.conflicts || []);
  return f.status === "modified" || (f.status !== "added" && conflicts.has(fp));
}
function _updateConfirmState() {
  const overwrite = $("overwriteToggle").checked;
  let unappliedCount = 0;
  let discardedCount = 0;
  let willWriteCount = 0;
  for (const f of _confirmChangedFiles) {
    if (f && f.has_changes === false) continue;
    const fp = f.rel_path || f.path || f;
    const unapplied = !overwrite && _isModifiedConfirmFile(f);
    if (unapplied) { unappliedCount++; continue; }
    if (_confirmDiscarded.has(fp)) { discardedCount++; continue; }
    willWriteCount++;
  }
  const hintParts = [];
  if (unappliedCount > 0) hintParts.push(t("hint_unapplied").replace("{n}", unappliedCount));
  if (discardedCount > 0) hintParts.push(t("hint_skipped").replace("{n}", discardedCount));
  const hintEl = $("overwriteSkipHint");
  if (hintEl) hintEl.textContent = hintParts.join(" ");
  const restoreBtn = $("restoreAllDiscardBtn");
  if (restoreBtn) restoreBtn.style.display = (_confirmDiscarded.size > 0 || Object.keys(_confirmOverrides).length > 0) ? "inline-flex" : "none";
  const rmToggle = $("removeDeselectedToggle");
  const rmCount = (rmToggle && rmToggle.checked) ? _confirmDeselected.length : 0;
  const totalActions = willWriteCount + rmCount;
  const btn = $("confirmWriteBtn");
  if (btn) {
    btn.textContent = t("btn_confirm_count").replace("{n}", totalActions);
    btn.disabled = totalActions === 0 && !(_confirmHasObs && overwrite);
  }
}
$("overwriteToggle").addEventListener("change", () => {
  _updateConfirmState();
  if (_confirmDiffCtrl && typeof _confirmDiffCtrl.rerender === "function") _confirmDiffCtrl.rerender();
});
if ($("removeDeselectedToggle")) {
  $("removeDeselectedToggle").addEventListener("change", () => _updateConfirmState());
}
$("restoreAllDiscardBtn").addEventListener("click", () => {
  _confirmDiscarded.clear();
  _confirmOverrides = {};
  if (_confirmDiffCtrl && typeof _confirmDiffCtrl.resetAllReverts === "function") _confirmDiffCtrl.resetAllReverts();
  _updateConfirmState();
  if (_confirmDiffCtrl && typeof _confirmDiffCtrl.rerender === "function") _confirmDiffCtrl.rerender();
});
$("openConfirmBtn").addEventListener("click", async () => {
  await refreshAll(true);
  if ($("openConfirmBtn").disabled) return;
  $("overwriteToggle").checked = false;
  if ($("removeDeselectedToggle")) $("removeDeselectedToggle").checked = false;
  _confirmDiscarded = new Set();
  _confirmOverrides = {};
  let diffFiles = [];
  let hasObs = false;
  let deselectedFiles = [];
  try {
    const ddata = await _wizFetch("/api/diff-preview", { target_dir: $("targetDir").value.trim(), options: getOptions() }, { checkOk: false });
    if (ddata.ok && ddata.diff) {
      diffFiles = ddata.diff.files || [];
      hasObs = Array.isArray(ddata.obsolete_files) && ddata.obsolete_files.length > 0;
      deselectedFiles = Array.isArray(ddata.deselected_managed_files) ? ddata.deselected_managed_files : [];
    }
  } catch (_) {}
  _confirmChangedFiles = diffFiles;
  _confirmHasObs = hasObs;
  _confirmDeselected = deselectedFiles;
  const hasMod = diffFiles.some(_isModifiedConfirmFile);
  $("overwriteWrap").style.display = (hasMod || diffFiles.length > 0) ? "inline-flex" : "none";
  const rmWrap = $("removeDeselectedWrap");
  const rmHint = $("removeDeselectedHint");
  if (rmWrap) rmWrap.style.display = deselectedFiles.length > 0 ? "inline-flex" : "none";
  if (rmHint) rmHint.textContent = deselectedFiles.length > 0 ? `(${deselectedFiles.map((p) => p.split("/").pop()).join(", ")})` : "";
  const subEl = $("confirmSub");
  if (subEl) subEl.textContent = `${t("modal_target")}${targetInfo.path || ""}`;
  const nonGitWarn = !targetInfo.is_git
    ? `<p style="color:#fbbf24;margin:0 0 8px;flex:0 0 auto;">${esc(t("modal_non_git"))}</p>` : "";
  $("confirmBody").innerHTML = `
    ${nonGitWarn}
    <div id="confirmDiffMount" style="flex:1 1 auto;min-height:0;display:flex;flex-direction:column;"></div>
  `;
  if (window.AzuDiffUI) {
    _confirmDiffCtrl = window.AzuDiffUI.renderFileDiffs($("confirmDiffMount"), diffFiles, {
      emptyText: azuT('init.contents_match_the_file_on_disk', '與磁碟現有檔案完全一致，無內容差異。'),
      fillHeight: true,
      allowDiscard: true,
      discardedSet: _confirmDiscarded,
      isUnapplied: (f) => !$("overwriteToggle").checked && _isModifiedConfirmFile(f),
      onDiscardChange: () => _updateConfirmState(),
      onFileChange: (relPath, nextText, fileObj, allFiles, meta) => {
        if (meta && meta.reset) delete _confirmOverrides[relPath];
        else _confirmOverrides[relPath] = nextText;
        _updateConfirmState();
      },
    });
  }
  _updateConfirmState();
  $("confirmModal").classList.add("open");
});

function _closeConfirmModal() { $("confirmModal").classList.remove("open"); }
$("cancelModalBtn").addEventListener("click", _closeConfirmModal);
if ($("closeConfirmModalBtn")) $("closeConfirmModalBtn").addEventListener("click", _closeConfirmModal);
if ($("confirmModal")) $("confirmModal").addEventListener("click", (e) => { if (e.target === $("confirmModal")) _closeConfirmModal(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $("confirmModal") && $("confirmModal").classList.contains("open")) _closeConfirmModal();
});

$("confirmWriteBtn").addEventListener("click", async () => {
  $("confirmModal").classList.remove("open");
  let data;
  try {
    data = await _wizFetch("/api/write", {
      target_dir: $("targetDir").value.trim(),
      overwrite: $("overwriteToggle").checked,
      remove_deselected: Boolean($("removeDeselectedToggle") && $("removeDeselectedToggle").checked),
      skip_files: Array.from(_confirmDiscarded),
      file_overrides: _confirmOverrides,
      options: getOptions(),
      lang: currentLang,
    }, { checkOk: false });
  } catch (err) {
    toast(err.message || azuT('init.write_failed', '寫入失敗'), true);
    return;
  }
  if (data.ok) {
    try { window.parent && window.parent !== window && window.parent.postMessage({ type: "azu-workflow-saved" }, "*"); } catch {}
    if (window._wizResetHistory) window._wizResetHistory();
  }
  const box = $("writeResultBox");
  box.style.display = "flex";
  const doneMsg = t("write_done").replace("{w}", data.written.length).replace("{s}", data.skipped.length);
  box.innerHTML = `
    <div>${esc(doneMsg)}</div>
    ${data.removed && data.removed.length ? `<div class="sub">${esc(t("removed_wf_label"))}${esc(data.removed.join(", "))}</div>` : ""}
    ${data.gitignore_added && data.gitignore_added.length ? `<div class="sub">${esc(t("gi_added"))}${esc(data.gitignore_added.join(", "))}</div>` : ""}
    ${data.backup_path ? `<div class="sub">${esc(t("backup_at"))}${esc(data.backup_path)}</div>` : ""}
  `;
  activeRepoDir = data.target_dir || $("targetDir").value.trim();
  if (data.repos) { trackedRepos = data.repos; renderTrackedRepos(); }
  if (data.written.length === 0 && data.removed && data.removed.length > 0) {
    toast(t("toast_removed").replace("{n}", data.removed.length));
  } else {
    toast(t("toast_written").replace("{n}", data.written.length));
  }
  await refreshAll(true);
});

$("shutdownBtn").addEventListener("click", async () => {
  if (window.azuRequestCloseTool) {
    await window.azuRequestCloseTool("/api/shutdown", t("closed_msg"));
    return;
  }
  try { await _wizFetch("/api/shutdown", {}); } catch (e) {}
  document.body.innerHTML = `<div style="display:grid;place-items:center;height:100vh;color:#98a2b3;font-family:system-ui;">${esc(t("closed_msg"))}</div>`;
});


let trackedRepos = [];
let activeRepoDir = "";

function _formatRepoSyncBadge(repo) {
  const st = (repo && repo.sync_state) || "up_to_date";
  const detail = (repo && repo.sync_detail) || (st === "up_to_date" ? "synced" : (st === "outdated" ? "template_update" : "missing"));
  const ds = (repo && repo.diff_summary) || {};
  const diffMeta = (st === "outdated" && ds.changed_count)
    ? azuT('init.file_s', { p1: ds.changed_count, p2: ds.added_total || 0, p3: ds.removed_total || 0 }, '({p1} 檔 +{p2}/-{p3})')
    : "";
  const customCount = ((repo && repo.local_custom_files) || []).length + ((repo && repo.pinned_files) || []).length + ((repo && repo.header_ignored_files) || []).length;
  const autoMergedCount = ((repo && repo.auto_merged_files) || []).length;
  let stCls = "ok";
  let stLabel = t("state_ok");
  if (st === "missing" || detail === "missing") {
    stCls = "err";
    stLabel = t("state_missing");
  } else if (detail === "conflict") {
    stCls = "err";
    stLabel = azuT('init.both_modified_conflict', '雙方衝突') + diffMeta;
  } else if (detail === "auto_merge") {
    stCls = "info";
    stLabel = azuT('init.auto_mergeable', '可自動合併') + diffMeta;
  } else if (st === "outdated" || detail === "template_update") {
    stCls = "warn";
    stLabel = (autoMergedCount > 0 ? azuT('init.template_update_auto_merge', '範本可更新 · 可自動合併') : azuT('init.template_update_available', '範本可更新')) + diffMeta;
  } else if (detail === "customized" && customCount > 0) {
    stCls = "info";
    stLabel = azuT('init.synced_custom_file_s', { p1: customCount }, '已同步 · {p1} 檔自訂');
  }
  return { st, detail, stCls, stLabel };
}

function renderTrackedRepos() {
  if (typeof syncDispatchRepoDatalist === "function") syncDispatchRepoDatalist();
  const card = $("trackedCard");
  const list = $("trackedList");
  const pillEl = $("trackedCountPill");
  if (pillEl) {
    pillEl.textContent = String(trackedRepos.length);
    pillEl.style.display = trackedRepos.length > 0 ? "" : "none";
  }
  if (!trackedRepos.length) { card.style.display = "none"; return; }
  card.style.display = "block";
  const outdatedRepos = trackedRepos.filter((r) => r.sync_state === "outdated");
  const hintBox = $("trackedSyncHint");
  const syncAllBtn = $("syncAllBtn");
  if (syncAllBtn) syncAllBtn.classList.toggle("primary", outdatedRepos.length > 0);
  if (hintBox) {
    if (outdatedRepos.length > 0) {
      hintBox.style.display = "flex";
      const hintTxt = azuT('init.tracked_repo_s_differ_from_the_lates', { p1: outdatedRepos.length }, '有 {p1} 個已追蹤專案與最新範本有差異，點擊「同步」將自動保留專案既有設定並三向合併套用最新範本。');
      if (window.azuSetText) window.azuSetText(hintBox, hintTxt);
      else hintBox.textContent = hintTxt;
    } else {
      hintBox.style.display = "none";
    }
  }
  const renderRepoRow = (r, idx) => {
    const { st, stCls, stLabel } = _formatRepoSyncBadge(r);
    const titleParts = [];
    if (r.auto_merged_files && r.auto_merged_files.length) titleParts.push(azuT('init.auto_3_way_mergeable_preserves_local', '可自動三向合併（保留本機自訂）：') + r.auto_merged_files.join(", "));
    if (r.conflict_files && r.conflict_files.length) titleParts.push(azuT('init.both_modified_contains_conflict_mark', '雙方衝突（含衝突標記，請預覽確認）：') + r.conflict_files.join(", "));
    if (r.changed_files && r.changed_files.length) titleParts.push(azuT('init.pending_sync', '待同步：') + r.changed_files.join(", "));
    if (r.local_custom_files && r.local_custom_files.length) titleParts.push(azuT('init.local_customizations_preserved', '本機自訂（已保留）：') + r.local_custom_files.join(", "));
    if (r.pinned_files && r.pinned_files.length) titleParts.push(azuT('init.locked_skipped_on_sync', '已鎖定（略過同步）：') + r.pinned_files.join(", "));
    if (r.header_ignored_files && r.header_ignored_files.length) titleParts.push(azuT('init.header_ignored_azu_workflows_ignore', '標頭略過（# azu-workflows: ignore）：') + r.header_ignored_files.join(", "));
    const stTitle = titleParts.length ? ` title="${esc(titleParts.join(" | "))}"` : "";
    const pinnedChips = [
      ...(r.pinned_files || []).map((pf) => {
        const shortName = String(pf).split("/").pop();
        return `<button type="button" class="pill" style="cursor:pointer;border:1px solid var(--border);background:transparent;" data-reg-unpin="${idx}" data-rel-path="${esc(pf)}" title="${esc(azuT('init.pinned_skip_sync_tip', { p1: pf }, '已鎖定（略過同步）：{p1}，點擊解除鎖定'))}">${esc(azuT('init.pinned_short_lbl', { p1: shortName }, '鎖定: {p1} ×'))}</button>`;
      }),
      ...(r.header_ignored_files || []).map((hf) => {
        const shortName = String(hf).split("/").pop();
        return `<span class="pill" title="${esc(azuT('init.header_ignore_tip', { p1: hf }, '檔案標頭含 # azu-workflows: ignore，同步時自動略過：{p1}'))}">${esc(azuT('init.header_ignore_short', { p1: shortName }, '標頭略過: {p1}'))}</span>`;
      }),
    ].join("");
    const rbDisabled = r.has_backup ? "" : " disabled";
    const primaryActions = st === "outdated"
      ? `<button class="small" data-reg-diff="${idx}">${azuT('init.preview_diff', '預覽差異')}</button><button class="small primary" data-reg-sync="${idx}" title="${azuT('init.merge_sync_preserve_existing_disk_op', '合併同步：保留目標專案磁碟既有設定並套用最新範本，同時更新追蹤紀錄')}">${esc(t("btn_sync_one"))}</button>`
      : `<button class="small" data-reg-load="${idx}">${esc(t("btn_load"))}</button><button class="small" data-reg-sync="${idx}" title="${azuT('init.already_up_to_date_click_to_re_merge', '目前已是最新，仍可強制重新合併同步並更新追蹤紀錄')}">${esc(t("btn_sync_one"))}</button>`;
    const menuItems = [
      st === "outdated" ? `<button type="button" class="azu-menu-item" data-reg-load="${idx}">${esc(t("btn_load"))}</button>` : "",
      `<a class="azu-menu-item" style="text-decoration:none;" href="/version-log?root=${encodeURIComponent(r.target_dir || "")}">${azuT('init.open_version_log', '開啟版本日誌')}</a>`,
      st === "outdated" ? `<button type="button" class="azu-menu-item" data-reg-accept-base="${idx}" title="${azuT('init.keep_disk_files_untouched_and_set_cu', '保留磁碟現有內容不覆寫，並將目前範本設為基準（下次範本更新才再提示）')}">${azuT('init.keep_current_set_baseline', '保留現狀（設為基準）')}</button>` : "",
      `<button type="button" class="azu-menu-item" data-reg-rb="${idx}"${rbDisabled}>${esc(t("btn_rollback"))}</button>`,
      `<div class="azu-menu-div"></div>`,
      `<button type="button" class="azu-menu-item danger" data-reg-del="${idx}">${esc(t("btn_remove"))}</button>`,
    ].filter(Boolean).join("");
    return `
    <div class="repo-row${st === "outdated" ? " outdated" : ""}${(activeRepoDir && activeRepoDir.toLowerCase() === String(r.target_dir || "").toLowerCase()) ? " active" : ""}">
      <div class="repo-head">
        <div class="repo-name">
          <strong>${esc(r.repo_name)}</strong>
          <span class="pill ${stCls}"${stTitle}>${esc(stLabel)}</span>
          <span class="pill">${esc((r.workflows || []).join(", "))}</span>
          ${pinnedChips}
        </div>
        <div class="row" style="gap:6px;flex-wrap:wrap;justify-content:flex-end;">
          ${r.git_branch ? `<span class="pill" title="${azuT('init.current_git_branch', '目前 Git 分支')}">${esc(r.git_branch)}</span>` : ""}
          ${r.git_dirty ? `<span class="pill warn" title="${esc(azuT('init.git_dirty_tip', { p1: r.git_dirty }, '有 {p1} 個尚未提交的本機變更檔'))}">${esc(azuT('init.git_dirty_pill', { p1: r.git_dirty }, '{p1} 未提交'))}</span>` : ""}
          ${(r.git_ahead || r.git_behind) ? `<span class="pill info" title="${azuT('init.commits_ahead_behind_upstream_branch', '與遠端追蹤分支的提交差距')}">${r.git_ahead ? `↑${r.git_ahead}` : ""}${r.git_ahead && r.git_behind ? " " : ""}${r.git_behind ? `↓${r.git_behind}` : ""}</span>` : ""}
          ${r.latest_tag ? `<span class="pill">${esc(r.latest_tag)}</span>` : ""}
          ${r.pending_release ? `<span class="pill info" title="${azuT('init.latest_log_version_has_no_matching_g', '最新日誌版本尚未建立對應 Git Tag')}">${azuT('init.pending', '待發版')}</span>` : ""}
          ${r.dev_count ? `<span class="pill warn" title="${esc(azuT('init.dev_count_tip', { p1: r.dev_count }, '有 {p1} 個已追蹤工具／指南自上次發版後有尚未發版的本機變更'))}">${r.dev_count} dev</span>` : ""}
        </div>
      </div>
      <div class="repo-foot">
        <div class="repo-path" title="${esc(r.target_dir)}">${esc(r.target_dir)} · ${esc(r.last_synced || "")}</div>
        <div class="row" style="gap:6px;flex-shrink:0;align-items:center;">
          ${primaryActions}
          <div class="azu-menu-wrap repo-more-menu">
            <button type="button" class="small repo-more-btn" aria-label="${azuT('common.shared.more_actions', '更多操作')}" title="${azuT('common.shared.more_actions', '更多操作')}">${azuSvg("moreHorizontal", "14px", "⋯")}</button>
            <div class="azu-menu-pop">${menuItems}</div>
          </div>
        </div>
      </div>
    </div>`;
  };
  const indexed = trackedRepos.map((r, idx) => ({ r, idx }));
  const pendingItems = indexed
    .filter(({ r }) => r.sync_state === "outdated" || r.sync_state === "missing")
    .sort((a, b) => {
      const rank = (x) => (x.sync_detail === "conflict" ? 0 : (x.sync_state === "outdated" ? 1 : 2));
      return rank(a.r) - rank(b.r);
    });
  const syncedItems = indexed.filter(({ r }) => r.sync_state !== "outdated" && r.sync_state !== "missing");
  const showGroups = pendingItems.length > 0 && syncedItems.length > 0;
  const htmlParts = [];
  if (pendingItems.length > 0) {
    if (showGroups) {
      htmlParts.push(`<div class="repo-group-head"><span>${azuT('init.pending_updates_action_needed', '待更新 / 需處理')}</span><span class="pill warn">${pendingItems.length}</span></div>`);
    }
    htmlParts.push(pendingItems.map(({ r, idx }) => renderRepoRow(r, idx)).join(""));
  }
  if (syncedItems.length > 0) {
    if (showGroups) {
      htmlParts.push(`<div class="repo-group-head"><span>${azuT('common.shared.synced', '已同步')}</span><span class="pill ok">${syncedItems.length}</span></div>`);
    }
    htmlParts.push(syncedItems.map(({ r, idx }) => renderRepoRow(r, idx)).join(""));
  }
  list.innerHTML = htmlParts.join("");
  if (typeof window.azuBindDropdownMenu === "function") {
    list.querySelectorAll(".repo-more-menu").forEach((wrap) => {
      const btn = wrap.querySelector(".repo-more-btn");
      if (btn) window.azuBindDropdownMenu(wrap, btn);
    });
  }
  if (window.azuApplyI18n) window.azuApplyI18n(list);
  list.querySelectorAll("[data-reg-diff]").forEach((b) => {
    b.addEventListener("click", () => previewRepoDiff(trackedRepos[Number(b.dataset.regDiff)]));
  });
  list.querySelectorAll("[data-reg-accept-base]").forEach((b) => {
    b.addEventListener("click", () => {
      if (typeof acceptRepoBaseline === "function") acceptRepoBaseline(trackedRepos[Number(b.dataset.regAcceptBase)]);
    });
  });
  list.querySelectorAll("[data-reg-unpin]").forEach((b) => {
    b.addEventListener("click", () => {
      if (typeof pinRepoFile === "function") pinRepoFile(trackedRepos[Number(b.dataset.regUnpin)], b.dataset.relPath, false);
    });
  });
  list.querySelectorAll("[data-reg-load]").forEach((b) => {
    b.addEventListener("click", () => loadRepoFromRegistry(trackedRepos[Number(b.dataset.regLoad)]));
  });
  list.querySelectorAll("[data-reg-sync]").forEach((b) => {
    b.addEventListener("click", () => {
      const targetRepo = trackedRepos[Number(b.dataset.regSync)];
      if (targetRepo && targetRepo.sync_state === "outdated" && window.AzuDiffUI) {
        previewRepoDiff(targetRepo);
      } else {
        syncOneRepo(targetRepo);
      }
    });
  });
  list.querySelectorAll("[data-reg-rb]").forEach((b) => {
    b.addEventListener("click", () => rollbackOneRepo(trackedRepos[Number(b.dataset.regRb)]));
  });
  list.querySelectorAll("[data-reg-del]").forEach((b) => {
    b.addEventListener("click", () => deleteTrackedRepo(trackedRepos[Number(b.dataset.regDel)]));
  });
  const embBar = $("embeddedRepoBar");
  if (embBar && new URLSearchParams(location.search).get("locked_repo") === "1") {
    const curDir = ($("targetDir") && $("targetDir").value.trim()) || activeRepoDir || "";
    const norm = window.azuNormPath;
    const matched = trackedRepos.find((r) => norm(r.target_dir) === norm(curDir));
    const infoEl = $("embRepoInfo");
    if (infoEl) infoEl.style.display = curDir ? "flex" : "none";
    if (!document.body.classList.contains("embedded-tab")) embBar.style.display = curDir ? "flex" : "none";
    if ($("embSyncBtn")) $("embSyncBtn").style.display = "none";
    if ($("embRollbackBtn")) $("embRollbackBtn").style.display = curDir ? "" : "none";
    const nmEl = $("embRepoName"), stEl = $("embRepoState"), pEl = $("embRepoPath");
    const diffB = $("embDiffBtn"), syncB = $("embSyncBtn"), rbB = $("embRollbackBtn");
    if (nmEl) nmEl.textContent = (matched && matched.repo_name) || curDir.split(/[\\/]/).pop() || "-";
    if (pEl) { pEl.textContent = curDir; pEl.title = curDir; }
    if (matched) {
      const { st, stCls, stLabel } = _formatRepoSyncBadge(matched);
      if (stEl) {
        stEl.className = "pill " + stCls;
        if (window.azuSetText) window.azuSetText(stEl, stLabel); else stEl.textContent = stLabel;
      }
      if (diffB) { diffB.style.display = st === "outdated" ? "" : "none"; diffB.onclick = () => previewRepoDiff(matched); }
      if (syncB) {
        syncB.style.display = st === "outdated" ? "" : "none";
        syncB.classList.toggle("primary", st === "outdated");
        syncB.onclick = () => (st === "outdated" && window.AzuDiffUI) ? previewRepoDiff(matched) : syncOneRepo(matched);
      }
      if (rbB) { rbB.disabled = !matched.has_backup; rbB.onclick = () => rollbackOneRepo(matched); }
    } else {
      if (stEl) { stEl.className = "pill"; stEl.textContent = azuT('init.not_tracked_yet_auto_added_on_write', '尚未追蹤（寫入後自動加入）'); }
      if (diffB) diffB.style.display = "none";
      if (syncB) syncB.style.display = "none";
      if (rbB) rbB.disabled = true;
    }
    const sepEl = $("embBarSep");
    if (sepEl) {
      const anyAct = [diffB, syncB, rbB].some((b) => b && b.style.display !== "none");
      sepEl.style.display = anyAct ? "" : "none";
    }
    if (window.azuApplyI18n) window.azuApplyI18n(embBar);
  }
}

// ── 4-Step PyPI Package Publishing Wizard (reusing window.azuOpenStepperModal) ──
(() => {

  function _getPypiPayload() {
    return {
      target_dir: ($("targetDir") && $("targetDir").value || "").trim(),
      package_name: ($("p_package_name") && $("p_package_name").value || "").trim(),
      environment_name: ($("p_env_name") && $("p_env_name").value || "pypi").trim() || "pypi",
      enable_testpypi: Boolean($("p_pypi_testpypi") && $("p_pypi_testpypi").checked),
      owner_repo: ($("p_owner_repo") && $("p_owner_repo").value || "").trim(),
    };
  }

  async function refreshPypiWizBadge() {
    const badge = $("pypiWizCountBadge");
    if (!badge) return;
    const payload = _getPypiPayload();
    if (!payload.target_dir || !($("wf_pypi") && $("wf_pypi").checked)) {
      badge.style.display = "none";
      return;
    }
    try {
      const res = await _wizFetch("/api/pypi/readiness", payload, { checkOk: false });
      if (!res || !res.ok) {
        badge.style.display = "none";
        return;
      }
      const done = Number(res.done_count || 0);
      const total = Number(res.total_count || 4);
      badge.textContent = `${done}/${total}`;
      badge.className = `pill ${res.all_done ? "ok" : "warn"}`;
      badge.style.display = "inline-flex";
    } catch (_) {
      badge.style.display = "none";
    }
  }
  window.refreshPypiWizBadge = refreshPypiWizBadge;

  async function openPypiStepperWizard() {
    if (typeof window.azuOpenStepperModal !== "function") {
      toast(azuT('init.stepper_wizard_component_not_loaded', '步驟精靈元件尚未載入'), true);
      return;
    }
    const payload = _getPypiPayload();
    if (!payload.target_dir) {
      toast(azuT('init.please_select_a_target_repository_fo', '請先選擇目標專案資料夾'), true);
      return;
    }
    let rd = null;
    try {
      rd = await _wizFetch("/api/pypi/readiness", payload, { checkOk: false });
    } catch (err) {
      toast((err && err.message) || azuT('init.failed_to_load_pypi_readiness_status', '無法讀取 PyPI 就緒狀態'), true);
      return;
    }
    if (!rd || !rd.ok) {
      toast((rd && rd.error) || azuT('init.failed_to_load_pypi_readiness_status', '無法讀取 PyPI 就緒狀態'), true);
      return;
    }
    if (rd.package_name && $("p_package_name") && !$("p_package_name").value.trim()) {
      $("p_package_name").value = rd.package_name;
    }

    const firstUndone = (r) => {
      const st = (r && r.steps) || {};
      if (!st.structure || !st.structure.done) return "1";
      if (!st.workflow || !st.workflow.done) return "2";
      if (!st.verify || !st.verify.done) return "3";
      if (!st.oidc || !st.oidc.done) return "4";
      return "4";
    };

    const st0 = rd.steps || {};
    let _langHandler = null;
    window.azuOpenStepperModal({
      id: "azuPypiWizBackdrop",
      title: t("pypi_wiz_title"),
      icon: "sparkle",
      overallBadge: {
        text: rd.all_done ? azuT('init.ready_4_4', '已就緒 (4/4)') : `${azuT('init.progress', '進度')} ${rd.done_count || 0}/4`,
        cls: rd.all_done ? "ok" : "warn",
      },
      headerActionsHtml: `<button type="button" class="azu-btn small" id="pypiWizRefreshBtn"><span data-svg="refresh"></span><span>${esc(azuT('common.shared.re_detect', '重新偵測'))}</span></button>`,
      rightExtraTab: { id: "oidc", label: t("pypi_wiz_tab_oidc"), position: "second", defaultActive: false },
      collapsibleDone: true,
      autoAdvance: true,
      initialFocusStep: firstUndone(rd),
      footHint: t("pypi_wiz_hint"),
      doneText: azuT('init.done_close', '完成並關閉'),
      steps: [
        {
          id: "1",
          label: t("pypi_wiz_step1_lbl"),
          title: t("pypi_wiz_step1_title"),
          desc: t("pypi_wiz_step1_desc"),
          state: st0.structure && st0.structure.done ? "ok" : "warn",
          badge: st0.structure && st0.structure.done ? azuT('common.shared.completed', '已完成') : azuT('common.shared.not_configured', '待設定'),
          badgeCls: st0.structure && st0.structure.done ? "ok" : "warn",
          bodyHtml: `<div id="pypiWizS1Info" style="font-size:12px;color:var(--muted);margin-bottom:8px;"></div>
            <div class="azu-row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="azu-btn small primary" id="pypiWizScaffoldBtn">${esc(azuT('init.scaffold_pyproject_toml_package', '建立基礎 pyproject.toml 與骨架'))}</button>
            </div>`,
        },
        {
          id: "2",
          label: t("pypi_wiz_step2_lbl"),
          title: t("pypi_wiz_step2_title"),
          desc: t("pypi_wiz_step2_desc"),
          state: st0.workflow && st0.workflow.done ? "ok" : "",
          badge: st0.workflow && st0.workflow.done ? azuT('common.shared.completed', '已完成') : azuT('init.pending_2', '待寫入'),
          badgeCls: st0.workflow && st0.workflow.done ? "ok" : "",
          bodyHtml: `<div id="pypiWizS2Info" style="font-size:12px;color:var(--muted);margin-bottom:8px;"></div>
            <div class="azu-row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="azu-btn small primary" id="pypiWizWriteWfBtn">${esc(azuT('init.preview_diff_write_workflow', '預覽差異並寫入工作流'))}</button>
            </div>`,
        },
        {
          id: "3",
          label: t("pypi_wiz_step3_lbl"),
          title: t("pypi_wiz_step3_title"),
          desc: t("pypi_wiz_step3_desc"),
          state: st0.verify && st0.verify.done ? "ok" : "",
          badge: st0.verify && st0.verify.done ? azuT('init.verified', '已驗證') : azuT('init.unverified', '待驗證'),
          badgeCls: st0.verify && st0.verify.done ? "ok" : "",
          bodyHtml: `<div id="pypiWizS3Info" style="font-size:12px;color:var(--muted);margin-bottom:8px;"></div>
            <div class="azu-row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="azu-btn small primary" id="pypiWizVerifyBtn">${esc(azuT('init.run_local_wheel_build_verify', '執行本機 Wheel 建置與驗證'))}</button>
            </div>`,
        },
        {
          id: "4",
          label: t("pypi_wiz_step4_lbl"),
          title: t("pypi_wiz_step4_title"),
          desc: t("pypi_wiz_step4_desc"),
          state: st0.oidc && st0.oidc.done ? "ok" : "",
          badge: st0.oidc && st0.oidc.done ? azuT('init.confirmed', '已確認') : azuT('init.pending_oidc', '待綁定'),
          badgeCls: st0.oidc && st0.oidc.done ? "ok" : "",
          bodyHtml: `<div id="pypiWizS4Info" style="font-size:12px;color:var(--muted);margin-bottom:8px;"></div>
            <div class="azu-row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="azu-btn small" id="pypiWizShowOidcBtn">${esc(azuT('init.open_oidc_mapping', '開啟 OIDC 對照表'))}</button>
              <button type="button" class="azu-btn small primary" id="pypiWizConfirmOidcBtn">${esc(azuT('init.mark_oidc_configured', '標記已完成綁定'))}</button>
            </div>`,
        },
      ],
      onMount: (ctl) => {
        const q = (id) => ctl.backdrop.querySelector("#" + id);
        let cur = rd;

        const renderOidcPane = (r) => {
          const pane = typeof ctl.getExtraPane === "function" ? ctl.getExtraPane() : null;
          if (!pane) return;
          const o = (r && r.steps && r.steps.oidc) || {};
          const rows = [
            ["Owner", o.owner || azuT('init.enter_github_owner', '（請填入 GitHub Owner）')],
            ["Repository", o.repo || r.repo_name || ""],
            ["Workflow filename", o.workflow_filename || "pypi-publish.yml"],
            ["Environment name", o.environment_name || "pypi"],
          ];
          if (o.enable_testpypi) {
            rows.push(["TestPyPI Environment", o.testpypi_environment || "testpypi"]);
          }
          const rowsHtml = rows.map(([k, v]) => `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--panel-2);">
              <div style="min-width:0;">
                <div style="font-size:11px;color:var(--muted);">${esc(k)}</div>
                <div class="mono" style="font-size:12.5px;font-weight:600;color:var(--text);word-break:break-all;">${esc(v)}</div>
              </div>
              <button type="button" class="azu-btn small pypi-oidc-copy" data-copy-val="${esc(v)}" title="${esc(azuT('common.action.copy', '複製'))}"><span data-svg="copy"></span><span>${esc(azuT('common.action.copy', '複製'))}</span></button>
            </div>
          `).join("");
          pane.innerHTML = `
            <div style="padding:12px;display:flex;flex-direction:column;gap:10px;overflow-y:auto;scrollbar-gutter:stable;height:100%;">
              <div style="font-size:12px;color:var(--muted);line-height:1.5;">${esc(azuT('init.after_creating_the_matching_github_e', '於 GitHub 建立對應 Environment 後，至 PyPI Trusted Publishing 貼上下列欄位即可免 API Token 自動發佈：'))}</div>
              <div style="display:flex;flex-direction:column;gap:6px;">${rowsHtml}</div>
              <div class="azu-row" style="gap:6px;flex-wrap:wrap;margin-top:4px;">
                <a class="azu-btn small" href="${esc(o.github_env_url || "https://github.com")}" target="_blank" rel="noopener"><span data-svg="externalLink"></span><span>${esc(azuT('init.open_github_environments', '前往 GitHub Environments'))}</span></a>
                <a class="azu-btn small" href="${esc(o.pypi_publish_url || "https://pypi.org/manage/account/publishing/")}" target="_blank" rel="noopener"><span data-svg="externalLink"></span><span>${esc(azuT('init.open_pypi_publishing', '前往 PyPI Publishing'))}</span></a>
                ${o.enable_testpypi ? `<a class="azu-btn small" href="${esc(o.testpypi_publish_url || "https://test.pypi.org/manage/account/publishing/")}" target="_blank" rel="noopener"><span data-svg="externalLink"></span><span>${esc(azuT('init.open_testpypi_publishing', '前往 TestPyPI Publishing'))}</span></a>` : ""}
              </div>
            </div>
          `;
          if (typeof window.azuHydrateSvgs === "function") window.azuHydrateSvgs(pane);
          pane.querySelectorAll(".pypi-oidc-copy").forEach((btn) => {
            btn.addEventListener("click", async () => {
              const val = btn.getAttribute("data-copy-val") || "";
              const okMsg = `${azuT('init.copied', '已複製：')}${val}`;
              const failMsg = azuT('init.copy_failed_please_select_manually', '複製失敗，請手動選取');
              if (typeof window.azuCopyTextWithToast === "function") {
                await window.azuCopyTextWithToast(val, okMsg, failMsg);
                return;
              }
              try {
                await navigator.clipboard.writeText(val);
                toast(okMsg);
              } catch (_) {
                toast(failMsg, true);
              }
            });
          });
        };

        const syncUi = (r, autoFocus) => {
          cur = r;
          const s = (r && r.steps) || {};
          const s1 = s.structure || {};
          const s2 = s.workflow || {};
          const s3 = s.verify || {};
          const s4 = s.oidc || {};

          ctl.setOverallBadge(
            r.all_done ? azuT('init.ready_4_4', '已就緒 (4/4)') : `${azuT('init.progress', '進度')} ${r.done_count || 0}/4`,
            r.all_done ? "ok" : "warn"
          );
          ctl.setStep("1", { state: s1.done ? "ok" : "warn", badge: s1.done ? azuT('common.shared.completed', '已完成') : azuT('common.shared.not_configured', '待設定'), badgeCls: s1.done ? "ok" : "warn", autoAdvance: false });
          ctl.setStep("2", { state: s2.done ? "ok" : "", badge: s2.done ? azuT('common.shared.completed', '已完成') : azuT('init.pending_2', '待寫入'), badgeCls: s2.done ? "ok" : "", autoAdvance: false });
          ctl.setStep("3", { state: s3.done ? "ok" : "", badge: s3.done ? azuT('init.verified', '已驗證') : azuT('init.unverified', '待驗證'), badgeCls: s3.done ? "ok" : "", autoAdvance: false });
          ctl.setStep("4", { state: s4.done ? "ok" : "", badge: s4.done ? azuT('init.confirmed', '已確認') : azuT('init.pending_oidc', '待綁定'), badgeCls: s4.done ? "ok" : "", autoAdvance: false });

          const s1El = q("pypiWizS1Info");
          if (s1El) {
            const parts = [];
            parts.push(`pyproject.toml: ${s1.has_pyproject ? azuT('common.shared.exists', '已存在') : azuT('common.shared.missing', '缺少')}`);
            parts.push(`__init__.py: ${s1.has_pkg_init ? (s1.pkg_init_rel || azuT('common.shared.exists', '已存在')) : azuT('common.shared.missing', '缺少')}`);
            if (s1.version) parts.push(`version: ${s1.version}`);
            s1El.textContent = parts.join(" · ");
          }
          const scaffBtn = q("pypiWizScaffoldBtn");
          if (scaffBtn) {
            scaffBtn.textContent = s1.done ? azuT('init.re_check_structure', '重新檢查結構') : azuT('init.scaffold_pyproject_toml_package', '建立基礎 pyproject.toml 與骨架');
            scaffBtn.className = s1.done ? "azu-btn small" : "azu-btn small primary";
            scaffBtn.disabled = false;
          }

          const s2El = q("pypiWizS2Info");
          if (s2El) {
            s2El.textContent = s2.done
              ? `${azuT('init.detected_workflow', '已偵測工作流：')}${s2.path || ".github/workflows/pypi-publish.yml"}`
              : `${azuT('init.not_created_yet', '尚未建立：')}${s2.path || ".github/workflows/pypi-publish.yml"}`;
          }
          const wfBtn = q("pypiWizWriteWfBtn");
          if (wfBtn) {
            wfBtn.textContent = s2.done ? azuT('init.review_diff_update_workflow', '檢視差異／更新工作流') : azuT('init.preview_diff_write_workflow', '預覽差異並寫入工作流');
            wfBtn.className = s2.done ? "azu-btn small" : "azu-btn small primary";
          }

          const s3El = q("pypiWizS3Info");
          if (s3El) {
            s3El.textContent = s3.done
              ? `${azuT('init.last_verified', '上次驗證通過：')}${s3.last_wheel || "wheel OK"}`
              : azuT('init.local_wheel_build_and_clean_venv_imp', '尚未於本機執行 Wheel 建置與乾淨 venv 導入驗證。');
          }

          const s4El = q("pypiWizS4Info");
          if (s4El) {
            s4El.textContent = s4.done
              ? `${azuT('init.oidc_marked_configured_environment', '已標記完成 OIDC 綁定（Environment：')}${s4.environment_name || "pypi"}）`
              : `${azuT('init.review_the_right_hand_oidc_mapping_t', '請確認右側 OIDC 對照表並於 GitHub／PyPI 綁定 Environment：')}${s4.environment_name || "pypi"}`;
          }
          const oidcBtn = q("pypiWizConfirmOidcBtn");
          if (oidcBtn) {
            oidcBtn.textContent = s4.done ? azuT('init.unmark_oidc', '取消綁定標記') : azuT('init.mark_oidc_configured', '標記已完成綁定');
            oidcBtn.className = s4.done ? "azu-btn small" : "azu-btn small primary";
            oidcBtn.disabled = false;
          }

          renderOidcPane(r);
          refreshPypiWizBadge();
          if (autoFocus && typeof ctl.focusStep === "function") {
            const nxt = firstUndone(r);
            ctl.focusStep(nxt, { scroll: true, expand: true, collapseDone: true });
            if (nxt === "4" && typeof ctl.setRightTab === "function") ctl.setRightTab("extra");
          }
        };

        const reloadReadiness = async (autoFocus) => {
          const res = await _wizFetch("/api/pypi/readiness", _getPypiPayload(), { checkOk: false });
          if (res && res.ok) syncUi(res, autoFocus);
          return res;
        };

        syncUi(rd, false);
        ctl.appendLog(`[INFO] ${azuT('init.target_repo', '目標專案：')}${rd.target_dir}\n[INFO] ${azuT('init.package_name', '套件名稱：')}${rd.package_name || azuT('init.not_set', '（尚未指定）')}`);
        if (firstUndone(rd) === "4" && typeof ctl.setRightTab === "function") ctl.setRightTab("extra");

        const refBtn = q("pypiWizRefreshBtn");
        if (refBtn) {
          refBtn.addEventListener("click", () => {
            window.azuWithBtnBusy(refBtn, azuT('common.shared.detecting', '偵測中…'), async () => {
              await reloadReadiness(false);
              ctl.appendLog(`[OK] ${azuT('init.refreshed_pypi_readiness_status', '已重新偵測 PyPI 就緒狀態。')}`);
            });
          });
        }

        const scaffBtn = q("pypiWizScaffoldBtn");
        if (scaffBtn) {
          scaffBtn.addEventListener("click", () => {
            window.azuWithBtnBusy(scaffBtn, azuT('init.processing', '處理中…'), async () => {
              const pl = _getPypiPayload();
              if (!pl.package_name && cur && cur.package_name) pl.package_name = cur.package_name;
              if (!pl.package_name) {
                toast(azuT('init.please_fill_in_package_name_python_i', '請先在設定面板填寫 package_name（Python import 名稱）'), true);
                return;
              }
              if (cur && cur.steps && cur.steps.structure && cur.steps.structure.done) {
                await reloadReadiness(true);
                ctl.appendLog(`[OK] ${azuT('init.package_structure_check_passed', '套件結構檢查通過。')}`);
                return;
              }
              ctl.setTermState(azuT('init.scaffolding', '建立中…'), "run");
              if (typeof ctl.setRightTab === "function") ctl.setRightTab("term");
              const res = await _wizFetch("/api/pypi/scaffold", pl, { checkOk: false });
              if (!res || !res.ok) {
                ctl.setTermState(azuT('common.shared.failed', '失敗'), "err");
                ctl.appendLog(`[ERROR] ${(res && res.error) || azuT('init.build_failed', '建立失敗')}`);
                toast((res && res.error) || azuT('init.build_failed', '建立失敗'), true);
                return;
              }
              ctl.setTermState(azuT('common.shared.done', '完成'), "ok");
              const created = (res.created || []).join(", ") || azuT('init.nothing_created_already_exists', '無新增（已存在）');
              ctl.appendLog(`[OK] ${azuT('init.created', '已建立：')}${created}`);
              if (res.readiness) syncUi(res.readiness, true);
              await refreshAll(true);
            });
          });
        }

        const wfBtn = q("pypiWizWriteWfBtn");
        if (wfBtn) {
          wfBtn.addEventListener("click", () => {
            const cBtn = $("openConfirmBtn");
            if (!cBtn || cBtn.disabled) {
              toast(azuT('init.please_fill_in_required_settings_suc', '請先在設定面板補齊必要欄位（例如 package_name）後再寫入工作流'), true);
              ctl.close();
              if ($("p_package_name")) $("p_package_name").focus();
              return;
            }
            ctl.close();
            cBtn.click();
          });
        }

        const verifyBtn = q("pypiWizVerifyBtn");
        if (verifyBtn) {
          verifyBtn.addEventListener("click", () => {
            window.azuWithBtnBusy(verifyBtn, azuT('init.verifying', '驗證中…'), async () => {
              const pl = _getPypiPayload();
              if (!pl.package_name && cur && cur.package_name) pl.package_name = cur.package_name;
              ctl.setStep("3", { state: "run", badge: azuT('init.verifying', '驗證中…') });
              ctl.setTermState(azuT('init.building_verifying', '建置與驗證中…'), "run");
              if (typeof ctl.setRightTab === "function") ctl.setRightTab("term");
              const res = await _wizFetch("/api/pypi/verify-wheel", pl, { checkOk: false });
              if (!res || !res.ok) {
                ctl.setStep("3", { state: "err", badge: azuT('common.shared.failed', '失敗'), badgeCls: "warn" });
                ctl.setTermState(azuT('common.shared.failed', '失敗'), "err");
                ctl.appendLog(`[ERROR] ${(res && res.error) || azuT('init.verification_failed', '驗證失敗')}`);
                toast((res && res.error) || azuT('init.verification_failed', '驗證失敗'), true);
                return;
              }
              if (res.log) ctl.appendLog(res.log);
              if (res.passed) {
                ctl.setTermState(azuT('init.verified_2', '驗證通過'), "ok");
                toast(azuT('init.local_wheel_build_smoke_import_passe', '本機 Wheel 建置與導入驗證通過！'));
                if (res.readiness) syncUi(res.readiness, true);
              } else {
                ctl.setStep("3", { state: "warn", badge: azuT('init.failed_2', '未通過'), badgeCls: "warn" });
                ctl.setTermState(azuT('init.failed_2', '未通過'), "err");
                toast(azuT('init.wheel_verification_failed_check_term', 'Wheel 驗證未通過，請檢視右側終端輸出'), true);
              }
            });
          });
        }

        const showOidcBtn = q("pypiWizShowOidcBtn");
        if (showOidcBtn) {
          showOidcBtn.addEventListener("click", () => {
            if (typeof ctl.setRightTab === "function") ctl.setRightTab("extra");
          });
        }

        const oidcBtn = q("pypiWizConfirmOidcBtn");
        if (oidcBtn) {
          oidcBtn.addEventListener("click", () => {
            window.azuWithBtnBusy(oidcBtn, azuT('init.saving', '儲存中…'), async () => {
              const nextVal = !(cur && cur.steps && cur.steps.oidc && cur.steps.oidc.done);
              const res = await _wizFetch("/api/pypi/oidc-confirm", Object.assign(_getPypiPayload(), { confirmed: nextVal }), { checkOk: false });
              if (!res || !res.ok) {
                toast((res && res.error) || azuT('init.update_failed', '更新失敗'), true);
                return;
              }
              ctl.appendLog(`[OK] ${nextVal ? azuT('init.marked_pypi_oidc_binding_as_complete', '已標記完成 PyPI OIDC 綁定。') : azuT('init.cleared_pypi_oidc_completion_mark', '已取消 PyPI OIDC 完成標記。')}`);
              if (res.readiness) syncUi(res.readiness, false);
            });
          });
        }

        _langHandler = () => {
          if (cur) syncUi(cur, false);
        };
        window.addEventListener("azu:langchange", _langHandler);
      },
      onClose: () => {
        if (_langHandler) {
          window.removeEventListener("azu:langchange", _langHandler);
          _langHandler = null;
        }
        refreshPypiWizBadge();
      },
    });
  }

  const openBtn = $("openPypiWizBtn");
  if (openBtn) {
    openBtn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openPypiStepperWizard();
    });
  }
  ["p_package_name", "p_env_name", "p_pypi_testpypi", "targetDir"].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener("change", () => refreshPypiWizBadge());
  });
})();
