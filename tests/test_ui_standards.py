"""Guardrail tests enforcing unified base_ui.css / shared_ui.js design-system contracts."""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import hub_server, i18n_studio, init_workflow, shared_lib, tool_runtime, webp_converter, workflow_generator  # noqa: E402
from tools.backup_store import BackupStore  # noqa: E402

_read_html_bundle = tool_runtime.read_html_bundle
ALL_TOOL_HTMLS = sorted(TOOLS.glob("*.html")) + [ROOT / "scripts" / "version_log_studio" / "studio.html"]
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\U00002702-\U000027B0]")

_JS_DOM_MOCK_PRELUDE = r"""
function mkClassList(init = '') {
  const _s = new Set(String(init).split(/\s+/).filter(Boolean));
  return {
    _s,
    add(...a) { a.forEach((x) => _s.add(x)); },
    remove(...a) { a.forEach((x) => _s.delete(x)); },
    contains(x) { return _s.has(x); },
    toggle(x, f) {
      if (f === undefined) {
        if (_s.has(x)) { _s.delete(x); return false; }
        _s.add(x); return true;
      }
      if (f) _s.add(x); else _s.delete(x);
      return !!f;
    },
  };
}
function mkEl(tag = 'div', attrs = {}) {
  const ls = {};
  const el = {
    tagName: String(tag || 'div').toUpperCase(),
    id: attrs.id || '',
    className: '',
    attrs: Object.assign({}, attrs),
    attributes: Object.assign({}, attrs),
    classList: mkClassList(attrs.class || ''),
    style: {},
    dataset: {},
    disabled: false,
    scrollHeight: 40,
    scrollTop: 0,
    clientHeight: 360,
    offsetTop: attrs.offsetTop || 0,
    offsetHeight: attrs.offsetHeight || 160,
    children: [],
    parentNode: null,
    listeners: ls,
    textContent: '',
    value: '',
    innerHTML: '',
    src: '',
    alt: '',
    setAttribute(k, v) { el.attrs[k] = String(v); el.attributes[k] = String(v); },
    getAttribute(k) { return (k in el.attrs) ? el.attrs[k] : null; },
    removeAttribute(k) { delete el.attrs[k]; delete el.attributes[k]; },
    addEventListener(ev, fn) { (ls[ev] = ls[ev] || []).push(fn); },
    removeEventListener() {},
    _emit(ev, e) { (ls[ev] || []).forEach((fn) => fn(e || { stopPropagation() {}, preventDefault() {} })); },
    appendChild(c) { c.parentNode = el; el.children.push(c); return c; },
    removeChild(c) { el.children = el.children.filter((x) => x !== c); c.parentNode = null; },
    scrollTo(o) { el.scrollTop = o.top; },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    contains() { return false; },
    focus() {},
  };
  return el;
}
function mkBrowserWindow(extra = {}) {
  const wls = {};
  const win = Object.assign({
    _wls: wls,
    addEventListener(ev, fn) { (wls[ev] = wls[ev] || []).push(fn); },
    removeEventListener() {},
    postMessage() {},
    location: { search: '', href: 'http://localhost/' },
    navigator: { language: 'en' },
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    localStorage: {
      _m: {},
      getItem(k) { return (k in this._m) ? this._m[k] : null; },
      setItem(k, v) { this._m[k] = String(v); },
      removeItem(k) { delete this._m[k]; },
    },
    document: {
      documentElement: mkEl('html'),
      body: mkEl('body'),
      head: mkEl('head'),
      readyState: 'complete',
      addEventListener() {},
      removeEventListener() {},
      querySelectorAll() { return []; },
      querySelector() { return null; },
      getElementById() { return null; },
      createElement: (tag) => mkEl(tag),
    },
    MutationObserver: function () { this.observe = () => {}; this.disconnect = () => {}; },
    requestAnimationFrame: (fn) => fn(),
    console,
    setTimeout: () => 1,
    clearTimeout() {},
  }, extra);
  win.window = win;
  win.self = win;
  win.top = win;
  return win;
}
"""


def _extract_style_css(path: Path) -> str:
    txt = path.read_text(encoding="utf-8")
    return "\n".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", txt, flags=re.I))


def _inject_legacy_html() -> str:
    sample = b"<!DOCTYPE html><html><head><title>Legacy</title></head><body>ok</body></html>"
    return tool_runtime.inject_shared_ui(sample, ROOT, include_base_css=False).decode("utf-8")


_NODE_BATCH_WORKER_JS = r"""
const readline = require('readline');
const vm = require('vm');
const util = require('util');
const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', async (line) => {
  if (!line.trim()) return;
  let req;
  try { req = JSON.parse(line); } catch (e) {
    process.stdout.write(JSON.stringify({ rc: 1, stdout: '', stderr: String(e) }) + '\n');
    return;
  }
  const outBuf = [];
  const errBuf = [];
  const fakeConsole = {
    log: (...a) => outBuf.push(util.format(...a) + '\n'),
    info: (...a) => outBuf.push(util.format(...a) + '\n'),
    warn: (...a) => errBuf.push(util.format(...a) + '\n'),
    error: (...a) => errBuf.push(util.format(...a) + '\n'),
  };
  let rc = 0;
  const fakeProcess = Object.create(process);
  fakeProcess.argv = [process.execPath, ...(req.args || [])];
  fakeProcess.stdout = { write: (s) => { outBuf.push(String(s)); return true; } };
  fakeProcess.stderr = { write: (s) => { errBuf.push(String(s)); return true; } };
  const EXIT_SENTINEL = Symbol('exit');
  fakeProcess.exit = (code) => { rc = (code == null ? 0 : Number(code)) || 0; throw EXIT_SENTINEL; };
  const ctx = vm.createContext({
    require,
    console: fakeConsole,
    process: fakeProcess,
    Buffer,
    URL,
    URLSearchParams,
    TextEncoder,
    TextDecoder,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
  });
  try {
    const ret = vm.runInContext(req.script, ctx, { filename: '[eval]' });
    if (ret && typeof ret.then === 'function') await ret;
    await new Promise((r) => setImmediate(r));
  } catch (err) {
    if (err !== EXIT_SENTINEL) {
      rc = 1;
      errBuf.push((err && err.stack) ? String(err.stack) : String(err));
    }
  }
  process.stdout.write(JSON.stringify({ rc, stdout: outBuf.join(''), stderr: errBuf.join('') }) + '\n');
});
"""


class TestUIStandards(unittest.TestCase):
    _node_proc: subprocess.Popen[str] | None = None

    @classmethod
    def tearDownClass(cls):
        proc = cls._node_proc
        cls._node_proc = None
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.close()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=3)
                except Exception:
                    pass
            finally:
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None:
                        try:
                            stream.close()
                        except Exception:
                            pass

    @classmethod
    def _ensure_node_worker(cls) -> subprocess.Popen[str] | None:
        if cls._node_proc is not None and cls._node_proc.poll() is None:
            return cls._node_proc
        try:
            cls._node_proc = subprocess.Popen(
                ["node", "-e", _NODE_BATCH_WORKER_JS],
                cwd=str(ROOT),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            return cls._node_proc
        except Exception:
            cls._node_proc = None
            return None

    def _run_node(
        self,
        script: str,
        *args: str,
        cwd: Path = ROOT,
        input_text: str | None = None,
        check: bool = True,
        with_dom_mock: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        if shutil.which("node") is None:
            self.skipTest("Node.js unavailable")
        full_script = (_JS_DOM_MOCK_PRELUDE + "\n" + script) if with_dom_mock else script
        if input_text is None and Path(cwd).resolve() == ROOT.resolve():
            proc = self._ensure_node_worker()
            if proc is not None and proc.stdin is not None and proc.stdout is not None:
                try:
                    payload = json.dumps({"script": full_script, "args": list(args)}, ensure_ascii=False)
                    proc.stdin.write(payload + "\n")
                    proc.stdin.flush()
                    resp_line = proc.stdout.readline()
                    if resp_line:
                        data = json.loads(resp_line)
                        rc = int(data.get("rc", 1))
                        out = str(data.get("stdout", ""))
                        err = str(data.get("stderr", ""))
                        cp = subprocess.CompletedProcess(["node", "-e", full_script, *args], rc, out, err)
                        if check and rc != 0:
                            raise subprocess.CalledProcessError(rc, cp.args, output=out, stderr=err)
                        return cp
                except subprocess.CalledProcessError:
                    raise
                except Exception:
                    self.tearDownClass()
        return subprocess.run(
            ["node", "-e", full_script, *args],
            cwd=str(cwd),
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=check,
        )

    def test_base_ui_css_layers_and_markers(self):
        css = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn("@layer azu.tokens, azu.base, azu.components;", css)
        self.assertIn("/* === AZU_GLOBAL_TOKENS_END === */", css)
        self.assertIn("/* === AZU_SHARED_COMPONENTS_START === */", css)
        for token in (
            "--fs-xs:", "--space-2:", "--ctrl-h-md:", "--radius-pill:",
            "--z-topbar:", "--z-pop:", "--z-modal:", "--z-toast:",
            "--discord-bg:", "--discord-embed:", "--discord-blurple:",
        ):
            self.assertIn(token, css, f"Missing scale/canvas token {token}")
        for comp in (
            ".azu-shell", ".azu-split", ".azu-sidebar", ".azu-splitter",
            ".azu-preview", ".azu-md", ".azu-input-box", ".azu-char-count",
            ".azu-chk-row", ".azu-toggle-pill", ".azu-switch",
            ".azu-tabs", ".azu-seg", ".azu-pill", ".ver-pill", ".azu-badge",
            ".azu-menu-wrap", ".azu-menu-pop", ".azu-picker", ".azu-picker-pop",
            ".azu-block-wrap", ".azu-block-card", ".azu-block-row", ".azu-empty-drop",
            ".azu-table-wrap", ".azu-table", ".azu-modal-backdrop", ".guide-backdrop",
            ".azu-empty", ".azu-banner", ".azu-loading-pill", "body.azu-embedded",
        ):
            self.assertIn(comp, css, f"Missing component class {comp}")

    def test_inject_shared_ui_provides_components_without_bare_reset_for_legacy_pages(self):
        out = _inject_legacy_html()
        self.assertIn('data-azu-wf-shared="tokens"', out)
        self.assertNotIn('data-azu-wf-shared="css"', out)
        for cls in (".azu-splitter", ".azu-menu-wrap", ".azu-picker", ".azu-block-card", ".guide-backdrop", ".ver-pill"):
            self.assertIn(cls, out)
        self.assertNotIn("@layer azu.base", out)

        base_sample = b'<!DOCTYPE html><html><head><meta name="azu-base-ui" content="1" /></head><body>ok</body></html>'
        out_full = tool_runtime.inject_shared_ui(base_sample, ROOT).decode("utf-8")
        self.assertIn('data-azu-wf-shared="css"', out_full)
        self.assertIn('data-azu-wf-shared="theme-boot"', out_full)
        self.assertLess(out_full.index('data-azu-wf-shared="theme-boot"'), out_full.index('data-azu-wf-shared="css"'))
        self.assertIn("@layer azu.base", out_full)

    def test_no_duplicated_shared_component_css_in_tool_htmls(self):
        forbidden_rules = (
            (r"(?m)^\s*\.azu-splitter\s*\{", ".azu-splitter"),
            (r"(?m)^\s*\.azu-menu-wrap\s*\{", ".azu-menu-wrap"),
            (r"(?m)^\s*\.guide-backdrop\s*\{", ".guide-backdrop"),
            (r"(?m)^\s*\.ver-pill\s*\{", ".ver-pill"),
            (r"(?m)^\s*\*::-webkit-scrollbar\s*\{", "*::-webkit-scrollbar"),
        )
        for p in ALL_TOOL_HTMLS:
            css = _extract_style_css(p)
            for rx, name in forbidden_rules:
                self.assertIsNone(
                    re.search(rx, css),
                    f"{p.relative_to(ROOT)} duplicates shared rule {name} (provided by tools/base_ui.css)",
                )

    def test_migrated_tools_have_no_legacy_dark_only_hex_regressions(self):
        legacy_dark_hex = ("#2a3040", "#0f172a", "#1e293b", "#10b98166", "#f59e0b66", "#38bdf866", "#132238")
        for rel in (
            "tools/embed_studio.html",
            "tools/init_workflow.html",
            "tools/hub.html",
            "scripts/version_log_studio/studio.html",
            "tools/ui_kit.html",
            "tools/image_tool.html",
        ):
            css = _extract_style_css(ROOT / rel).lower()
            for hx in legacy_dark_hex:
                self.assertNotIn(hx, css, f"{rel} still contains legacy hardcoded hex {hx}")

    def test_shared_ui_js_exposes_standard_helpers(self):
        js = (TOOLS / "shared_ui.js").read_text(encoding="utf-8")
        for fn in (
            "azuNormPath", "azuAutoResizeTextarea", "azuBindCollapse", "azuBindExpandToggle",
            "azuMountGuideToc", "azuBindSearchPicker", "azuBindDropdownMenu", "azuBindSplitter",
            "azuBindTableSort", "azuIsComposing", "azuIsPlainEnter", "azuNextRovingIndex",
        ):
            self.assertIn(fn, js, f"shared_ui.js missing {fn}")

    def test_ui_kit_html_conventions_and_route(self):
        kit = (TOOLS / "ui_kit.html").read_text(encoding="utf-8")
        self.assertIn('name="azu-base-ui"', kit)
        self.assertNotIn("<svg", kit.lower())
        self.assertEqual(EMOJI_RE.findall(kit), [])
        self.assertIn('"/ui-kit"', (TOOLS / "init_workflow.py").read_text(encoding="utf-8"))
        self.assertIn('"/ui-kit"', (TOOLS / "project_hub.py").read_text(encoding="utf-8"))

    def test_zero_untranslated_strings_after_standardization(self):
        for req in ("tools/repo_guard.html", "tools/shared_lib.html", "tools/ui_kit.html"):
            self.assertIn(req, i18n_studio.SCAN_HTML_FILES)
        missing = i18n_studio.scan_untranslated(ROOT)
        self.assertEqual(missing, [], f"Untranslated UI strings: {missing[:5]}")

    def test_shared_ui_second_iife_browser_vm_smoke(self):
        src = (TOOLS / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("Universal Theme & CSS Token API", src)
        self.assertEqual(len(re.findall(r"^\(function\s*\(", src, flags=re.M)), 1, "shared_ui.js should stay a single top-level IIFE")
        self.assertTrue(src.startswith("(function (global) {") and src.rstrip().endswith("})(window);"))
        code_lines = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("//"))
        self.assertIsNone(re.search(r"\bwindow\.", code_lines), "Mixed window. inside global-scoped IIFE")
        self.assertNotIn("function _dcEsc(", src)
        self.assertIn("escHtml(col)", src)
        self.assertIn("escHtml(col3)", src)

        js = r"""
const fs = require('fs');
const vm = require('vm');
const win = mkBrowserWindow();
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), vm.createContext(win), { filename: 'shared_ui.js' });
const t = mkEl(), b = mkEl();
const col = win.azuBindCollapse({ target: t, toggleBtn: b, className: 'pv-collapsed', labelOpen: 'Hide', labelClosed: 'Show' });
col.setCollapsed(true);
(win._wls['azu:langchange'] || []).forEach((fn) => fn());
if (!col.isCollapsed() || b.textContent !== 'Show') throw new Error('azuBindCollapse failed');
if ('_azuCloseAllMenus' in win || '_azuEnsurePopoverListeners' in win) throw new Error('internal popover helpers leaked to window');
if ('azuBindSaveGuard' in win || 'azuBindArrowNav' in win || 'azuRenderMd' in win || '_azuMenuDocBound' in win) throw new Error('dead helpers or internal flags still exposed');
if (!win.azuIsComposing({ isComposing: true }) || !win.azuIsComposing({ keyCode: 229 }) || win.azuIsComposing({ key: 'Enter' })) throw new Error('azuIsComposing failed');
if (!win.azuIsPlainEnter({ key: 'Enter' }) || win.azuIsPlainEnter({ key: 'Enter', isComposing: true }) || win.azuIsPlainEnter({ key: 'Enter', keyCode: 229 })) throw new Error('azuIsPlainEnter failed');
if (win.azuNextRovingIndex(4, 0, 'ArrowLeft', true) !== 3 || win.azuNextRovingIndex(4, 0, 'ArrowLeft', false) !== 0 || win.azuNextRovingIndex(4, 1, 'End') !== 3 || win.azuNextRovingIndex(4, 2, 'Home') !== 0) throw new Error('azuNextRovingIndex failed');
const trig = mkEl(), wrap = mkEl(), sinp = mkEl(), list = mkEl(), pop = mkEl();
wrap.querySelector = (sel) => (sel === '.azu-picker-pop' ? pop : null);
wrap.parentElement = { parentElement: win.document.body, getBoundingClientRect: () => ({ left: 0, right: 320 }) };
trig.getBoundingClientRect = () => ({ left: 120, right: 290 });
pop.getBoundingClientRect = () => ({ width: 252 });
win.innerWidth = 1280;
win.getComputedStyle = () => ({ overflowX: 'hidden' });
let optClicked = 0;
const optA = { id: 'A', click() { optClicked += 1; }, addEventListener() {}, classList: mkEl().classList, setAttribute() {} };
const optB = { id: 'B', click() { optClicked += 10; }, addEventListener() {}, classList: mkEl().classList, setAttribute() {} };
list.querySelectorAll = (sel) => (sel === '.azu-picker-opt' ? [optA, optB] : []);
const pk = win.azuBindSearchPicker({ wrap, trigger: trig, labelEl: mkEl(), searchInput: sinp, listEl: list, backingSelect: mkEl() });
pk.setItems([{ value: 'U1.7.7', label: 'U1.7.7', group: 'Active' }]);
trig._emit('click');
if (!wrap.classList.contains('open')) throw new Error('azuBindSearchPicker open failed');
if (!pop.classList.contains('right')) throw new Error('azuBindSearchPicker did not auto-flip right in narrow column');
sinp._emit('keydown', { key: 'Enter', isComposing: true, preventDefault() {} });
sinp._emit('keydown', { key: 'Enter', keyCode: 229, preventDefault() {} });
if (optClicked !== 0) throw new Error('IME Enter should not select option');
sinp._emit('keydown', { key: 'ArrowUp', preventDefault() {} });
if (!optB.classList.contains('focused')) throw new Error('ArrowUp from -1 should focus last option');
sinp._emit('keydown', { key: 'ArrowDown', preventDefault() {} });
if (!optA.classList.contains('focused')) throw new Error('ArrowDown wrap should focus first option');
sinp._emit('keydown', { key: 'Enter', preventDefault() {} });
if (optClicked !== 1) throw new Error('Plain Enter should select focused first option');
const eb = mkEl(), et = mkEl();
let pClosed = true;
const ec = win.azuBindExpandToggle({ btn: eb, target: et, labelExpand: 'Expand Full', labelCollapse: 'Collapse Height', ensureOpen: () => { if (pClosed) { pClosed = false; return true; } return false; } });
et.classList.add('expanded');
eb._emit('click');
if (pClosed || !ec.isExpanded() || eb.textContent !== 'Collapse Height') throw new Error('azuBindExpandToggle ensureOpen failed');
eb._emit('click');
if (ec.isExpanded() || eb.textContent !== 'Expand Full') throw new Error('azuBindExpandToggle collapse failed');
win.azuAutoResizeTextarea(mkEl(), { minPx: 28, maxPx: 120 });
if (typeof win.azuCaptureTaExpandState !== 'function' || typeof win.azuRestoreTaExpandState !== 'function') {
  throw new Error('Missing azuCaptureTaExpandState/azuRestoreTaExpandState');
}
console.log('VM_OK');
"""
        proc = self._run_node(js, str(TOOLS / "shared_ui.js"), with_dom_mock=True)
        self.assertIn("VM_OK", proc.stdout)

    def test_hub_and_shared_lib_keyboard_audit_contracts(self):
        hub = _read_html_bundle(TOOLS / "hub.html")
        sl = _read_html_bundle(TOOLS / "shared_lib.html")
        # D1: no unreachable bubble 1-9 digit handler
        self.assertNotIn("/^[1-9]$/.test(e.key)", hub)
        # D3: single .nav-bar base rule without duplicate !important override
        self.assertEqual(len(re.findall(r"^\s*\.nav-bar\s*\{", hub, flags=re.M)), 1)
        # B1/B2/X3/X4/C2: unified helpers & explicit focus state init
        for tok in ("catFocusKey:", "focusedGroupKey:", "navFocusIdx:", "_hasBlockingHubModal", "_activateFocusedZoneItem", "_enterBelowTabs", "_isOutsideZoneInteractive"):
            self.assertIn(tok, hub)
        # B3/B4: roving Tab stop on attach checkboxes & focus restore after .act-sym re-render
        self.assertIn('tabindex="-1" class="azu-check att-chk"', sl)
        self.assertIn("const hadFocus = document.activeElement === b;", sl)
        # B1/B2/C1: roving tabindex on #hub-tabs, navbar DOM focus sync, button type
        self.assertIn('data-hub-tab="tasks" role="tab" aria-selected="false" tabindex="-1"', hub)
        self.assertIn("function updateNavBarKbFocus(moveDomFocus = false)", hub)
        self.assertIn("btn.type = 'button';", hub)
        # X2: roving index delegated to shared helper across hub & shared_lib
        self.assertGreaterEqual(hub.count("window.azuNextRovingIndex("), 3)
        self.assertGreaterEqual(sl.count("window.azuNextRovingIndex("), 4)
        # Independent split-pane scrollbars: flex children must not shrink inside overflow-y: auto .col
        emb = _read_html_bundle(TOOLS / "embed_studio.html")
        wiz = _read_html_bundle(TOOLS / "init_workflow.html")
        self.assertIn(".col > *", emb)
        self.assertIn("flex-shrink: 0;", emb)
        self.assertIn(".col > * { flex-shrink: 0; }", wiz)
        self.assertNotIn("wiz-pv-float-toggle", wiz)
        self.assertIn('id="embRepoActions"', wiz)
        # Embed Studio inline preview bar single-line & raw JSON full expand toggle
        self.assertIn("flex-wrap: nowrap;", emb)
        self.assertNotIn('id="rawJsonExpandBtn"', emb)
        self.assertNotIn("#rawJson.expanded", emb)
        self.assertIn('id="tagListExpandBtn"', emb)
        # Cross-tool layout audit L1-L7
        scaff = (TOOLS / "tool_scaffolder.html").read_text(encoding="utf-8")
        i18n_h = _read_html_bundle(TOOLS / "i18n_studio.html")
        exif_h = (TOOLS / "exif_inspector.html").read_text(encoding="utf-8")
        studio_h = _read_html_bundle(ROOT / "scripts" / "version_log_studio" / "studio.html")
        bcss = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn('class="scaff-right-col"', scaff)
        self.assertIn("resultExpandBtn", scaff)
        self.assertIn("tblExpandBtn", i18n_h)
        self.assertIn("codeExpandBtn", wiz)
        self.assertIn("console-expand-btn", hub)
        self.assertIn("btnExpandSnip", sl)
        self.assertIn(".detail-body > * { flex-shrink: 0; }", exif_h)
        for bad_track in ("1fr 0 0", "0 0 minmax", ") 0 minmax"):
            self.assertNotIn(bad_track, bcss, f"base_ui.css has zero track colliding with display:none: {bad_track}")
            self.assertNotIn(bad_track, studio_h, f"studio.html has zero track colliding with display:none: {bad_track}")
            self.assertNotIn(bad_track, emb, f"embed_studio.html has zero track colliding with display:none: {bad_track}")
            self.assertNotIn(bad_track, wiz, f"init_workflow.html has zero track colliding with display:none: {bad_track}")
        # U1-U9 & scanner table sort selector guard
        self.assertIn("max-height: 32vh; overflow-y: auto;", scaff)
        self.assertIn("height: auto !important;", wiz)
        self.assertIn('id="trackedMoreWrap"', wiz)
        self.assertIn("embBarSep", wiz)
        self.assertIn('id="embMoreWrap"', emb)
        self.assertIn('setPanelOpen("sec-tags", true)', emb)
        self.assertNotIn("syncPanelTabs", emb)
        self.assertIn("dialog.snip-dlg[open]", sl)
        for scanner in ("exif_inspector.html", "text_inspector.html", "webp_converter.html", "repo_guard.html"):
            stxt = _read_html_bundle(TOOLS / scanner)
            self.assertNotIn("'.tbl-wrap table'", stxt, f"{scanner} has stale .tbl-wrap selector")
            self.assertIn(".azu-table-wrap table", stxt)
            self.assertIn('id="tblExpandBtn"', stxt)

    def test_unified_markdown_injection_and_render_contracts(self):
        injected = tool_runtime.inject_shared_ui(b"<html><head></head><body></body></html>", ROOT).decode("utf-8")
        for tok in ("azuRenderMarkdown", "azuRenderDiscordInline", "azuRenderDiscordMd", "azuMountGuideToc", ".guide-modal.has-toc"):
            self.assertIn(tok, injected, f"inject_shared_ui missing {tok}")
        hub = _read_html_bundle(TOOLS / "hub.html")
        self.assertNotIn("function renderMdWithToc(", hub)
        self.assertIn("azuRenderMarkdown", hub)
        self.assertIn("azuRenderMarkdown", _read_html_bundle(ROOT / "scripts" / "version_log_studio" / "studio.html"))
        self.assertIn("azuRenderDiscordMd", _read_html_bundle(TOOLS / "embed_studio.html"))
        self.assertIn("azuRenderDiscordMd", _read_html_bundle(TOOLS / "init_workflow.html"))
        self.assertNotIn("color:#e2e8f0", (TOOLS / "shared_ui.js").read_text(encoding="utf-8"))

        js = r"""
const fs = require("fs"), vm = require("vm");
const win = {}; win.window = win; win.self = win;
const ctx = vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const sample = [
  "# Title",
  "## Section **One**",
  "Inline `**not bold**` and [link](https://example.com/?a=1&b=2) and ~~old~~ and *em*",
  "See [Guide](INTEGRATION_GUIDE.md) and [bad](javascript:alert(1))",
  "~~~py",
  "## not heading",
  "~~~",
  "| A | B |",
  "| --- | --- |",
  "| 1 |",
  "---",
  "> quote",
  "1. first",
  "- bullet",
].join("\n");
const r = win.azuRenderMarkdown(sample, { enableGuideLinks: true, sourceLineAttr: true });
if (r.headings.length !== 2 || r.headings[1].text !== "Section One") throw new Error("headings mismatch: " + JSON.stringify(r.headings));
if (!r.html.includes("<code>**not bold**</code>")) throw new Error("inline code not protected");
if (!r.html.includes("https://example.com/?a=1&amp;b=2") || r.html.includes("&amp;amp;")) throw new Error("url escaping broken");
if (!r.html.includes('data-guide-link="INTEGRATION_GUIDE.md"')) throw new Error("guide link missing");
if (r.html.includes("javascript:")) throw new Error("javascript link leaked");
if (!r.html.includes('<pre data-src-line="5"><code>## not heading</code></pre>')) throw new Error("tilde fence/line attr failed");
if (!r.html.includes("<td>1</td><td></td>")) throw new Error("table cell padding failed");
if (!r.html.includes('<hr data-src-line="11" />')) throw new Error("hr failed");
if (!r.html.includes("<del>old</del>") || !r.html.includes("<em>em</em>")) throw new Error("del/em failed");
const dc = win.azuRenderDiscordMd("## Hi `**x**`\n-# sub\n- **item** [go](https://a.test/?x=1&y=2)", { mode: "inline" });
if (!dc.includes("**x**</code>") || !dc.includes("<strong>item</strong>") || dc.includes("&amp;amp;")) throw new Error("discord md failed");
const urlMd = win.azuRenderMarkdown("[**bold**](https://example.com/~~keep~~/*also*) and | ignored");
if (!urlMd.html.includes('href="https://example.com/~~keep~~/*also*"')) throw new Error("url emphasis mangled: " + urlMd.html);
if (!urlMd.html.includes("<strong>bold</strong></a>")) throw new Error("link label emphasis lost: " + urlMd.html);
const tblMd = win.azuRenderMarkdown("| Expr | Desc |\n| --- | --- |\n| `a | b` | pipe ok |\n| path\\\\ | end |");
if (!tblMd.html.includes("<td><code>a | b</code></td><td>pipe ok</td>")) throw new Error("table pipe inside code split: " + tblMd.html);
if (!tblMd.html.includes("<td>path\\\\</td><td>end</td>")) throw new Error("table escaped backslash before pipe failed: " + tblMd.html);
const dcFence = win.azuRenderDiscordMd("```sh\n## not a heading\n- not a bullet\n```\n- real bullet", { mode: "inline" });
if (!dcFence.includes("<pre ") || !dcFence.includes("## not a heading") || dcFence.includes("• not a bullet") || !dcFence.includes("• real bullet")) {
  throw new Error("discord md fence guard failed: " + dcFence);
}
console.log("MD_OK");
"""
        proc = self._run_node(js, str(TOOLS / "markdown.js"))
        self.assertIn("MD_OK", proc.stdout)

    def test_audit_bugfix_and_dedup_regressions(self):
        # D1: no unused FENCE import in scripts/discord_release.py
        dr_src = (ROOT / "scripts" / "discord_release.py").read_text(encoding="utf-8")
        self.assertNotIn("_FENCE_RE as FENCE", dr_src)

        # D2: no dead renderDcMd in init_workflow.html; shared azuFillDiscordEmbedEls used by both pages
        wiz_html = _read_html_bundle(TOOLS / "init_workflow.html")
        emb_html = _read_html_bundle(TOOLS / "embed_studio.html")
        self.assertNotIn("function renderDcMd(", wiz_html)
        self.assertIn("azuFillDiscordEmbedEls", wiz_html)
        self.assertIn("azuFillDiscordEmbedEls", emb_html)
        self.assertIn("resolved_defaults", (TOOLS / "init_workflow.py").read_text(encoding="utf-8"))

        # B10: ensure_gitignore_entries deduplicates repeated inputs
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            added = tool_runtime.ensure_gitignore_entries(tp, [".azu-backups/", ".azu-backups/", "tmp/"])
            self.assertEqual(added, [".azu-backups/", "tmp/"])
            gi = (tp / ".gitignore").read_text(encoding="utf-8")
            self.assertEqual(gi.count(".azu-backups/"), 1)

        # B8: copyright_template tolerates unknown placeholders and stray braces
        class _FakeExif(dict):
            def clear(self):
                super().clear()

            def tobytes(self):
                raw = self.get(40092, b"")
                return raw.decode("utf-16le").rstrip("\x00").encode("utf-8") if raw else b""

        class _FakeImg:
            def getexif(self):
                return _FakeExif()

        raw_exif = webp_converter.build_copyright_exif(
            _FakeImg(), author="Azu", copyright_template="(c) {year} {author} {unknown} {"
        )
        self.assertIn(b"Azu {unknown} {", raw_exif)

        # B9: microsecond workflow backups + backward-compatible lookup
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            broot = tp / "bk"
            repo = tp / "demo"
            (repo / ".github" / "workflows").mkdir(parents=True)
            wf = repo / ".github" / "workflows" / "ci.yml"
            wf.write_text("name: a\n", encoding="utf-8")
            with mock.patch.object(init_workflow, "BACKUP_ROOT", broot):
                (broot / "demo" / "20200101_000000").mkdir(parents=True)
                p1 = init_workflow.backup_existing_workflows(repo, [".github/workflows/ci.yml"])
                wf.write_text("name: b\n", encoding="utf-8")
                p2 = init_workflow.backup_existing_workflows(repo, [".github/workflows/ci.yml"])
                self.assertIsNotNone(p1)
                self.assertIsNotNone(p2)
                self.assertNotEqual(p1, p2)
                self.assertEqual(init_workflow.find_latest_repo_backup("demo"), Path(p2))

        # B7: shared_lib.restore_backup preserves raw non-UTF-8 bytes
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            raw_bin = b"\x89PNG\r\n\x1a\n\xff\xfe\x00badutf8"
            bdir = tp / ".azu-backups" / "shared_lib_20261207_000000"
            bdir.mkdir(parents=True)
            (bdir / "asset.bin").write_bytes(raw_bin)
            (tp / "asset.bin").write_bytes(b"changed")
            res = shared_lib.restore_backup(tp, "shared_lib_20261207_000000")
            self.assertEqual(res["restored"], ["asset.bin"])
            self.assertEqual((tp / "asset.bin").read_bytes(), raw_bin)

        # C4: tool_scaffolder.sh launcher parity
        self.assertTrue((ROOT / "tool_scaffolder.sh").is_file())

        # B5 & R1: azuRenderDiscordEmbed preserves black (#000000) and rejects javascript: URLs
        js = r"""
const fs = require('fs');
const vm = require('vm');
const win = mkBrowserWindow();
const ctx = vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
const box = mkEl();
win.azuRenderDiscordEmbed(box, {
  embeds: [{
    color: 0,
    author: { name: 'Azu', icon_url: 'javascript:alert(1)' },
    thumbnail: { url: 'javascript:evil()' },
    image: { url: 'https://example.com/banner.png' },
    description: 'hi',
  }],
});
if (!box.innerHTML.includes('border-left:4px solid #000000')) throw new Error('black color lost: ' + box.innerHTML);
if (box.innerHTML.includes('javascript:')) throw new Error('unsafe url leaked: ' + box.innerHTML);
if (!box.innerHTML.includes('https://example.com/banner.png')) throw new Error('safe banner missing');
const authorEl = mkEl(), fieldsEl = mkEl(), borderEl = mkEl(), thumbEl = mkEl();
win.azuFillDiscordEmbedEls({ authorEl, fieldsEl, borderEl, thumbEl }, {
  embeds: [{
    color: 0,
    author: { name: 'Azu', icon_url: 'https://example.com/av.png' },
    thumbnail: { url: 'javascript:bad()' },
    fields: [{ name: '**Scope**', value: '- item', inline: true }],
  }],
});
if (borderEl.style.borderLeftColor !== '#000000') throw new Error('fill black color lost');
if (!authorEl.innerHTML.includes('https://example.com/av.png')) throw new Error('fill author icon missing');
if (!fieldsEl.innerHTML.includes('<strong>Scope</strong>')) throw new Error('fill field inline md missing');
if (thumbEl.style.display !== 'none') throw new Error('unsafe thumb not blocked');
console.log('AUDIT_JS_OK');
"""
        proc = self._run_node(js, str(TOOLS / "shared_ui.js"), str(TOOLS / "markdown.js"), with_dom_mock=True)
        self.assertIn("AUDIT_JS_OK", proc.stdout)

    def test_r4_unified_azufetch_and_c1_structure_guards(self):
        # R4: zero raw fetch() calls inside tool HTML files (all routed through window.azuFetch)
        raw_pat = re.compile(r"(?<![A-Za-z0-9_$.])fetch\s*\(")
        for hf in ALL_TOOL_HTMLS:
            txt = hf.read_text(encoding="utf-8")
            scripts = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", txt, re.S | re.I))
            self.assertIsNone(raw_pat.search(scripts), f"Raw fetch() found in {hf.name}; use window.azuFetch")

        # C1: standalone dev_panel.py.tmpl is readable multi-line and compiles cleanly
        tmpl_p = TOOLS / "templates" / "dev_panel.py.tmpl"
        self.assertTrue(tmpl_p.is_file())
        tmpl_txt = tmpl_p.read_text(encoding="utf-8")
        self.assertGreater(len(tmpl_txt.splitlines()), 100)
        self.assertEqual(workflow_generator._DEV_PANEL_TEMPLATE, tmpl_txt)
        compile(tmpl_txt.replace("__PORT__", "8768"), "dev_panel.py", "exec")

        # C1: no Python function >= 130 lines in tools/ or scripts/
        for pf in sorted(list(TOOLS.glob("*.py")) + list((ROOT / "scripts").rglob("*.py"))):
            tree = ast.parse(pf.read_text(encoding="utf-8"), filename=pf.as_posix())
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    span = (node.end_lineno or node.lineno) - node.lineno + 1
                    self.assertLess(span, 130, f"{pf.name}:{node.lineno} {node.name} is {span} lines (>=130)")

        # N1: obsolete legacy root workflows removed in self-hosted mode
        self.assertTrue((ROOT / ".github" / "workflows" / "release.yml").is_file())
        self.assertFalse((ROOT / ".github" / "workflows" / "release-from-logs.yml").exists())
        self.assertFalse((ROOT / ".github" / "workflows" / "discord-release.yml").exists())

        # N8: tool_scaffolder HTML template uses azuFetch (zero raw fetch())
        scaff_src = (TOOLS / "tool_scaffolder.py").read_text(encoding="utf-8")
        self.assertIsNone(raw_pat.search(scaff_src), "Raw fetch() found in tool_scaffolder.py template")

        # N6: BackupStore name_pattern ignores manual non-timestamped files
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            manual = tp / "discord_embed_config_notes.json"
            manual.write_text("{}", encoding="utf-8")
            src = tp / "cfg.json"
            src.write_text('{"v":1}', encoding="utf-8")
            bs = BackupStore(tp, "discord_embed_config", ext=".json", max_backups=1, name_pattern=r"^discord_embed_config_\d{8}_\d{6}.*\.json$")
            bs.create(src)
            bs.create(src)
            self.assertTrue(manual.is_file())
            self.assertEqual(len(bs.list_backups()), 1)

        # N5: delete_repo_backups deduplicates repeated rel_paths
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            f = tp / ".azu-backups" / "snap1.json"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"1234567890")
            dres = hub_server.delete_repo_backups(tp, [".azu-backups/snap1.json", ".azu-backups/snap1.json"], use_trash=False)
            self.assertEqual(dres["count"], 1)
            self.assertEqual(dres["freed_bytes"], 10)

        # Digit HUD replaces active selection toast immediately without stacking
        hub_src = _read_html_bundle(TOOLS / "hub.html")
        self.assertIn("window.azuDismissToast(true)", hub_src)
        self.assertIn("global.azuDismissToast =", (TOOLS / "shared_ui.js").read_text(encoding="utf-8"))

        # N7: shared_ui_zh & shared_ui_ja keys stay in parity
        packs = json.loads((TOOLS / "i18n_packs.json").read_text(encoding="utf-8"))
        self.assertEqual(set(packs["shared_ui_zh"]), set(packs["shared_ui_ja"]))
        self.assertIn("disconnectRetryFailed", packs["shared_ui_zh"])

        # R4 runtime contract for azuFetch (cache pass-through, checkOk: false, err.status & err.data)
        js = r"""
const fs = require('fs');
const vm = require('vm');
let lastOpts = null;
const win = mkBrowserWindow({
  fetch: async (url, opts) => {
    if (url === '/ping') lastOpts = opts;
    if (url === '/ok-false') return { ok: true, status: 200, json: async () => ({ ok: false, repos: ['r1'], error: 'soft' }) };
    if (url === '/http-err') return { ok: false, status: 400, json: async () => ({ ok: false, error: 'bad input', code: 7 }) };
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  },
});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), vm.createContext(win));
(async () => {
  await win.azuFetch('/ping', { cache: 'no-store', label: false, silent: true });
  if (lastOpts.cache !== 'no-store') throw new Error('cache option not forwarded');
  const soft = await win.azuFetch('/ok-false', { label: false, silent: true, checkOk: false });
  if (soft.ok !== false || soft.repos[0] !== 'r1') throw new Error('checkOk:false failed');
  let caught = null;
  try { await win.azuFetch('/http-err', { label: false, silent: true }); } catch (e) { caught = e; }
  if (!caught || caught.status !== 400 || caught.data.code !== 7) throw new Error('err.status/data missing');
  console.log('R4_JS_OK');
})().catch((e) => { console.error(e); process.exit(1); });
"""
        proc = self._run_node(js, str(TOOLS / "shared_ui.js"), with_dom_mock=True)
        self.assertIn("R4_JS_OK", proc.stdout)

    def test_all_html_tools_adopt_base_ui_css(self):
        self.assertGreaterEqual(len(ALL_TOOL_HTMLS), 12)
        for hf in ALL_TOOL_HTMLS:
            txt = hf.read_text(encoding="utf-8")
            adopted = ('name="azu-base-ui"' in txt) or ("base_ui.css" in txt)
            self.assertTrue(adopted, f"{hf.relative_to(ROOT)} missing azu-base-ui meta or base_ui.css link")

    def test_modal_bodies_do_not_collapse_with_zero_flex_basis(self) -> None:
        """Modals with height:auto + max-height must use flex-basis:auto on scrollable bodies."""
        css = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        m_body = re.search(r"\.azu-modal-body,\s*\.guide-body\s*\{([^}]*)\}", css)
        self.assertIsNotNone(m_body, "Missing .azu-modal-body, .guide-body rule in base_ui.css")
        self.assertIn("flex: 1 1 auto;", m_body.group(1))
        m_shell = re.search(r"\.guide-shell,\s*\.guide-modal-body\s*\{([^}]*)\}", css)
        self.assertIsNotNone(m_shell, "Missing .guide-shell, .guide-modal-body rule in base_ui.css")
        self.assertIn("flex: 1 1 auto;", m_shell.group(1))
        hub = _read_html_bundle(TOOLS / "hub.html")
        self.assertIn('class="azu-table-wrap" style="flex:1 1 auto;min-height:0;', hub)
        self.assertIn("@keyframes azu-heading-flash", css)
        self.assertIn(".detail-bd.show", css)
        shared_js = (TOOLS / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("azu-heading-flash", shared_js)
        self.assertIn("data-azu-modal-inert", shared_js)

    def test_all_tool_html_inline_scripts_pass_node_syntax_check(self) -> None:
        """Guard against JS syntax errors breaking tool boot scripts (single-process V8 batch parse)."""
        failures: list[str] = []
        batch: list[list[str]] = []
        for hf in ALL_TOOL_HTMLS:
            txt = hf.read_text(encoding="utf-8")
            rel = hf.relative_to(ROOT).as_posix()
            scripts = re.findall(r"<script(?:\s+[^>]*)?>(.*?)</script>", txt, re.S | re.I)
            for idx, sc in enumerate(scripts):
                if sc.strip():
                    batch.append([f"{rel} script#{idx}", sc])
        for jf in sorted(TOOLS.rglob("*.js")):
            rel = jf.relative_to(ROOT).as_posix()
            jtxt = jf.read_text(encoding="utf-8")
            batch.append([rel, jtxt])
            if re.search(r"\b(?:azuConfirm|confirmDialog)\s*\(\s*\{", jtxt):
                failures.append(f"{rel}: azuConfirm()/confirmDialog() expects (message, opts), not an object first arg")
            if re.search(r"\bloadInspect\s*\(", jtxt):
                failures.append(f"{rel}: undefined loadInspect() call (use inspectRepo)")
        if batch:
            checker = (
                "const fs=require('fs'),vm=require('vm');"
                "const items=JSON.parse(fs.readFileSync(0,'utf8'));"
                "const errs=[];"
                "for(const [label,code] of items){"
                "try{new vm.Script(code,{filename:label});}"
                "catch(e){errs.push(label+': '+(e&&e.message?e.message:String(e)));}"
                "}"
                "process.stdout.write(JSON.stringify(errs));"
            )
            res = self._run_node(checker, input_text=json.dumps(batch), check=False)
            if res.returncode != 0:
                failures.append(f"node batch syntax check failed: {res.stderr.strip()}")
            else:
                try:
                    errs = json.loads(res.stdout or "[]")
                    if isinstance(errs, list):
                        failures.extend(str(e) for e in errs)
                except ValueError:
                    failures.append(f"invalid node checker output: {(res.stdout or '')[:200]}")
        self.assertFalse(failures, "JS syntax or contract errors found:\n" + "\n".join(failures))

    def test_wave49_unified_list_fullwidth_and_diff_scroll_isolation(self) -> None:
        base_css = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        for token in (".azu-list", ".azu-list-group", ".azu-list-item", ".azu-icon-btn", ".azu-stats.is-compact"):
            self.assertIn(token, base_css, f"Missing unified component {token} in base_ui.css")
        for rel in (
            "tools/shared_lib_assets/shared_lib.css",
            "tools/hub_assets/hub.css",
            "tools/i18n_studio.html",
            "tools/tool_scaffolder.html",
        ):
            txt = (ROOT / rel).read_text(encoding="utf-8")
            for cap in ("max-width: 1040px", "max-width: 1120px", "max-width: 1160px"):
                self.assertNotIn(cap, txt, f"{rel} still has narrow container cap {cap}")
        diff_js = (TOOLS / "diff_ui.js").read_text(encoding="utf-8")
        self.assertNotIn("activeTabEl.scrollIntoView", diff_js)
        self.assertIn("suppressSpyUntil", diff_js)

    def test_layout_resizers_persistence_template_registration_and_squish_guards(self) -> None:
        base_css = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn(".azu-resizable-box", base_css)
        self.assertIn(".azu-split > * { min-width: 0; min-height: 0; }", base_css)

        shared_js = tool_runtime.read_shared_ui_bundle(TOOLS)
        for sym in (
            "global.azuInitHSplitters",
            "global.azuPersistBoxHeight",
            "global.azuInitResizableBoxes",
            "global.azuResetLayoutSizes",
            "__azuSplitClampRegistry",
            "azu_modal_size_guide",
        ):
            self.assertIn(sym, shared_js, f"Missing {sym} in shared_ui.js")

        modals_js = (TOOLS / "shared_ui_modals.js").read_text(encoding="utf-8")
        for sym in ("azu_modal_size_settings", "azuSetResetLayoutBtn", "azuResetLayoutSizes"):
            self.assertIn(sym, modals_js, f"Missing {sym} in shared_ui_modals.js")

        for rel in ("tools/ui_kit.html", "tools/tool_scaffolder.py"):
            txt = (ROOT / rel).read_text(encoding="utf-8")
            for tok in (".azu-hsplitter", ".azu-resizable-box", "data-resize-h-key="):
                self.assertIn(tok, txt, f"Missing {tok} in {rel}")

        rb = (TOOLS / "release_bundle_studio.html").read_text(encoding="utf-8")
        self.assertNotIn(".rb-list { max-height: 360px;", rb)
        self.assertIn("azu-resizable-box", rb)

        gwc = (TOOLS / "git_workbench_assets" / "git_workbench.css").read_text(encoding="utf-8")
        self.assertRegex(gwc, r"\.gw-changes-head\s*\{[^}]*flex-wrap\s*:\s*wrap")
        self.assertRegex(gwc, r"\.gw-commit-filter-bar\s*\{[^}]*flex-wrap\s*:\s*wrap")
        self.assertRegex(gwc, r"\.gw-split\s*>\s*\.azu-card\s*\{[^}]*min-width\s*:\s*0")

    def test_stage_a_shared_primitives_css_and_js(self):
        css = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        out = _inject_legacy_html()
        for cls in (
            ".azu-zone", ".azu-precheck-bar", ".azu-ux-strip", ".azu-find-bar",
            ".azu-inline-bar", ".azu-dual-wrap", ".azu-float-bar", ".azu-handoff-dock",
        ):
            self.assertIn(cls, css, f"Missing {cls} in base_ui.css")
            self.assertIn(cls, out, f"Stage A class {cls} not injected into legacy component slice")

        # Verify sections 24-28 have zero hardcoded hex colors
        s24 = css.index("/* 24. Semantic Zone Cards")
        s23 = css.index("/* 23. Reduced Motion Accessibility */")
        self.assertLess(s24, s23, "Section 24 must precede Section 23 in base_ui.css")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", css[s24:s23]), [])

        wjs = (TOOLS / "shared_ui_widgets.js").read_text(encoding="utf-8")
        for sym in (
            "azuBindDualModeEditor", "azuCreateFloatingActionBar", "azuCreateHandoffDock",
            "azuPublishHandoff", "azuConsumeHandoff",
        ):
            self.assertIn(f"global.{sym} = {sym};", wjs, f"Missing export {sym}")

        node_script = r"""
const fs = require('fs');
const vm = require('vm');
const store = new Map();
const sandbox = mkBrowserWindow({
  Date, JSON, Number, String, Boolean, Array, Object, Error, Map, setTimeout, clearTimeout,
  sessionStorage: {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  },
  azuToast: (msg, kind) => { sandbox._lastToast = { msg, kind }; },
});
vm.runInNewContext(fs.readFileSync('tools/shared_ui_widgets.js', 'utf8'), sandbox);

// Test handoff publish & consume
sandbox.azuPublishHandoff('webp_converter', { items: ['a.png', 'b.png'] });
if (sandbox.azuConsumeHandoff('other_tool') !== null) throw new Error('Wrong target should not consume');
const got = sandbox.azuConsumeHandoff('webp_converter');
if (!got || got.items.length !== 2) throw new Error('Expected 2 items in handoff');
if (sandbox.azuConsumeHandoff('webp_converter') !== null) throw new Error('Handoff should clear after consume');

// Test dual-mode editor parse-error guard
const vTab = mkEl(), rTab = mkEl(), vPane = mkEl(), rPane = mkEl(), rawTa = mkEl();
const root = {
  isConnected: true,
  ownerDocument: sandbox.document,
  querySelector(sel) {
    if (sel.includes('visual') && sel.includes('tab')) return vTab;
    if (sel.includes('raw') && sel.includes('tab')) return rTab;
    if (sel.includes('visual') && sel.includes('pane')) return vPane;
    if (sel.includes('raw') && sel.includes('pane')) return rPane;
    return rawTa;
  },
};
const ctrl = sandbox.azuBindDualModeEditor(root, {
  toRaw: () => 'block: 1',
  fromRaw: (t) => (t.includes('BAD') ? { ok: false, error: 'bad syntax' } : { ok: true }),
  shortcut: false,
});
if (ctrl.getMode() !== 'visual') throw new Error('Initial mode should be visual');
if (!ctrl.setMode('raw') || rawTa.value !== 'block: 1') throw new Error('toRaw failed');
rawTa.value = 'BAD';
if (ctrl.setMode('visual') !== false || ctrl.getMode() !== 'raw') throw new Error('Parse error guard failed');
rawTa.value = 'GOOD';
if (!ctrl.setMode('visual') || ctrl.getMode() !== 'visual') throw new Error('fromRaw recovery failed');

// Test floating action bar update + setActionDisabled + onClear
const makeFabNode = (tag) => {
  const n = mkEl(tag);
  n.querySelectorAll = (sel) => {
    const out = [];
    const walk = (node) => {
      for (const ch of (node.children || [])) {
        if (sel === 'button[data-action-id]' && ch.tagName === 'BUTTON' && ch.attrs['data-action-id']) out.push(ch);
        walk(ch);
      }
    };
    walk(n);
    return out;
  };
  Object.defineProperty(n, 'innerHTML', {
    get() { return ''; },
    set(v) { if (v === '') this.children = []; },
  });
  return n;
};
sandbox.document.createElement = makeFabNode;
const mountNode = makeFabNode('div');
let cleared = false;
const fab = sandbox.azuCreateFloatingActionBar({
  mount: mountNode,
  actions: [{ id: 'run', label: 'Run', variant: 'primary' }],
  onClear: () => { cleared = true; },
});
fab.update(3);
if (!fab.el.classList.contains('is-open')) throw new Error('FAB should open on count > 0');
fab.setActionDisabled('run', true);
const runBtn = fab.el.children[1].children[0];
if (!runBtn.disabled) throw new Error('setActionDisabled(true) failed');
fab.setActionDisabled('run', false);
if (runBtn.disabled) throw new Error('setActionDisabled(false) failed');
fab.el.children[1].children[1]._emit('click');
if (!cleared) throw new Error('FAB onClear callback not triggered');
fab.update(0);
if (fab.el.classList.contains('is-open')) throw new Error('FAB should close on count === 0');

// Test azuBuildHandoffActions self-exclusion & primary variant
const hActs = sandbox.azuBuildHandoffActions('azu_webp_converter', { target_dir: '/tmp' }, [
  { label: 'WebP', target: 'azu_webp_converter' },
  { label: 'EXIF', target: 'azu_exif_inspector' },
  { label: 'Media', target: 'azu_media_pipeline' },
]);
if (hActs.length !== 2) throw new Error('Expected self tool excluded');
if (hActs[0].target !== 'azu_exif_inspector' || hActs[0].variant !== 'primary') throw new Error('First action should be primary');
if (hActs[1].variant !== '') throw new Error('Second action should not be primary');
if (hActs[0].payload.target_dir !== '/tmp') throw new Error('Payload not attached');

console.log('STAGE_A_NODE_OK');
"""
        proc = self._run_node(node_script, with_dom_mock=True)
        self.assertIn("STAGE_A_NODE_OK", proc.stdout)

    def test_stepper_modal_auto_advance_and_aliases(self):
        """Verify azuOpenStepperModal supports setStep/setOverall aliases, auto-advances on ok, and scrolls left pane."""
        modals_src = (TOOLS / "shared_ui_modals.js").read_text(encoding="utf-8")
        for tok in (
            "setStep:",
            "setOverall:",
            "autoAdvance: true",
            "height:min(93vh,960px)",
            "padding:2px 6px 28px 2px",
            ".azu-gh-left{overflow:visible;padding-bottom:8px;}",
        ):
            self.assertIn(tok, modals_src)

        node_script = r"""
const fs = require('fs');
const vm = require('vm');
const card1 = mkEl('div', { 'data-stepper-card': '1', offsetTop: 0, offsetHeight: 160 });
const card2 = mkEl('div', { 'data-stepper-card': '2', offsetTop: 180, offsetHeight: 220 });
const pill1 = mkEl('div', { 'data-stepper-pill': '1' });
const pill2 = mkEl('div', { 'data-stepper-pill': '2' });
const badge1 = mkEl('span', { 'data-stepper-badge': '1' });
const overall = mkEl('span', { 'data-stepper-overall': '1' });
const leftPane = mkEl('div', { class: 'azu-gh-left' });
const termOut = mkEl('pre', { 'data-stepper-term-out': '1' });
const closeBtn = mkEl('button');
const doneBtn = mkEl('button');
const clearBtn = mkEl('button');
const modalEl = mkEl('div', { class: 'azu-modal' });

const bd = mkEl('div');
const bySelector = {
  '.azu-gh-left': leftPane,
  '.azu-modal': modalEl,
  '[data-stepper-term-out]': termOut,
  '[data-stepper-overall]': overall,
  '[data-stepper-close]': closeBtn,
  '[data-stepper-done]': doneBtn,
  '[data-stepper-term-clear]': clearBtn,
  '[data-stepper-card="1"]': card1,
  '[data-stepper-card="2"]': card2,
  '[data-stepper-pill="1"]': pill1,
  '[data-stepper-pill="2"]': pill2,
  '[data-stepper-badge="1"]': badge1,
};
bd.querySelector = (sel) => bySelector[sel] || null;
bd.querySelectorAll = (sel) => {
  if (sel === '[data-stepper-card]') return [card1, card2];
  if (sel === '[data-stepper-pill]') return [pill1, pill2];
  return [];
};

const sandbox = mkBrowserWindow();
sandbox.document.createElement = (tag) => (tag === 'div' ? bd : mkEl(tag));
vm.runInNewContext(fs.readFileSync('tools/shared_ui_layout.js', 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync('tools/shared_ui_modals.js', 'utf8'), sandbox);

const ctl = sandbox.azuOpenStepperModal({
  title: 'Test',
  initialFocusStep: '1',
  steps: [{ id: '1', label: 'S1' }, { id: '2', label: 'S2' }],
});
ctl.setStep('1', { state: 'ok', badge: 'Done', badgeCls: 'ok' });
ctl.setOverall({ text: 'Step 1 OK', cls: 'ok' });

if (!card1.classList.contains('is-done')) throw new Error('Step 1 should be marked done');
if (!card1.classList.contains('is-collapsed')) throw new Error('Step 1 should auto-collapse on advance');
if (!card2.classList.contains('is-focus')) throw new Error('Step 2 should auto-focus after Step 1 ok');
if (leftPane.scrollTop <= 0) throw new Error('Left pane should scroll to keep Step 2 fully visible');
if (overall.textContent !== 'Step 1 OK') throw new Error('setOverall alias failed');
console.log('STEPPER_AUTO_ADVANCE_OK');
"""
        proc = self._run_node(node_script, with_dom_mock=True)
        self.assertIn("STEPPER_AUTO_ADVANCE_OK", proc.stdout)


    def test_popover_portal_tooltip_suppression_and_select_upgrade(self):
        js = """
const fs = require('fs');
const vm = require('vm');
const win = mkBrowserWindow();
const docListeners = {};
win.document.addEventListener = (ev, fn) => { (docListeners[ev] = docListeners[ev] || []).push(fn); };
const allEls = [];
const origCreate = win.document.createElement;
win.document.createElement = (tag) => {
  const el = origCreate(tag);
  el.isConnected = true;
  el.closest = function (sel) {
    let cur = this;
    while (cur) {
      if (sel.split(',').some((s) => {
        s = s.trim();
        if (s === 'dialog[open]') return cur.tagName === 'DIALOG' && cur.open;
        if (s.startsWith('.')) {
          const parts = s.slice(1).split('.');
          return parts.every((c) => cur.classList && cur.classList.contains(c));
        }
        return false;
      })) return cur;
      cur = cur.parentNode;
    }
    return null;
  };
  el.contains = function (node) {
    let cur = node;
    while (cur) {
      if (cur === this) return true;
      cur = cur.parentNode;
    }
    return false;
  };
  el.insertBefore = function (newNode, refNode) {
    newNode.parentNode = this;
    const idx = this.children.indexOf(refNode);
    if (idx >= 0) this.children.splice(idx, 0, newNode);
    else this.children.push(newNode);
    return newNode;
  };
  el.getBoundingClientRect = () => ({ left: 40, right: 200, top: 60, bottom: 90, width: 160, height: 30 });
  let _html = '';
  Object.defineProperty(el, 'innerHTML', {
    get() { return _html; },
    set(val) {
      _html = String(val || '');
      el.children = [];
      const re = /<button\\b([^>]*)>/gi;
      let m;
      while ((m = re.exec(_html)) !== null) {
        const attrsStr = m[1] || '';
        const btn = win.document.createElement('button');
        const cls = /\\bclass="([^"]*)"/i.exec(attrsStr);
        if (cls) {
          btn.className = cls[1];
          cls[1].split(/\\s+/).filter(Boolean).forEach((c) => btn.classList.add(c));
        }
        const pick = /\\bdata-azu-pick="([^"]*)"/i.exec(attrsStr);
        if (pick) btn.setAttribute('data-azu-pick', pick[1]);
        el.appendChild(btn);
      }
    },
  });
  el.querySelectorAll = function (sel) {
    const parts = String(sel || '').split(',').map((s) => s.trim()).filter(Boolean);
    const out = [];
    const walk = (node) => {
      for (const ch of (node.children || [])) {
        const hit = parts.some((s) => {
          if (s.startsWith('[') && s.endsWith(']')) {
            const attr = s.slice(1, -1).trim();
            return ch.getAttribute && ch.getAttribute(attr) !== null;
          }
          if (!s.startsWith('.')) return false;
          const classes = s.slice(1).split('.');
          const cn = String(ch.className || '').split(/\\s+/).filter(Boolean);
          return classes.every((c) => (ch.classList && ch.classList.contains(c)) || cn.includes(c));
        });
        if (hit) out.push(ch);
        walk(ch);
      }
    };
    walk(this);
    return out;
  };
  el.querySelector = function (sel) { return this.querySelectorAll(sel)[0] || null; };
  el.click = function () { this._emit('click'); };
  el.dispatchEvent = function (ev) { this._emit((ev && ev.type) || '', ev); return true; };
  allEls.push(el);
  return el;
};
win.document.querySelectorAll = (sel) => {
  const parts = sel.split(',').map((s) => s.trim());
  return allEls.filter((el) => parts.some((s) => {
    if (!s.startsWith('.')) return false;
    return s.slice(1).split('.').every((c) => el.classList && el.classList.contains(c));
  }));
};
win.document.body.isConnected = true;
win.document.body.contains = function (node) {
  let cur = node;
  while (cur) { if (cur === this) return true; cur = cur.parentNode; }
  return false;
};
win.Event = function Event(type) { this.type = type; };
win.HTMLSelectElement = { prototype: {} };

vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), vm.createContext(win), { filename: 'shared_ui.js' });

// 1. Dropdown menu portals to body on open & restores on close
const mWrap = win.document.createElement('div');
mWrap.classList.add('azu-menu-wrap');
const mBtn = win.document.createElement('button');
const mPop = win.document.createElement('div');
mPop.classList.add('azu-menu-pop');
mWrap.appendChild(mBtn);
mWrap.appendChild(mPop);
mWrap.querySelector = (s) => (s === '.azu-menu-pop' ? mPop : null);
win.document.body.appendChild(mWrap);

win.azuBindDropdownMenu(mWrap, mBtn);
mBtn._emit('click');
if (!mWrap.classList.contains('open')) throw new Error('menu failed to open');
if (mPop.parentNode !== win.document.body || !mPop.classList.contains('azu-pop-open')) {
  throw new Error('menu pop did not portal to document.body');
}
// Click inside portaled pop (non-button) must NOT close
(docListeners.click || []).forEach((fn) => fn({ target: mPop }));
if (!mWrap.classList.contains('open')) throw new Error('click inside portaled menu should not close it');
// Click outside must close and restore pop to mWrap
const outside = win.document.createElement('div');
(docListeners.click || []).forEach((fn) => fn({ target: outside }));
if (mWrap.classList.contains('open') || mPop.parentNode !== mWrap || mPop.classList.contains('azu-pop-open')) {
  throw new Error('click outside did not close and restore menu pop');
}

// 2. Search picker portals to body on open & restores on close
const pWrap = win.document.createElement('div');
pWrap.classList.add('azu-picker');
const pTrig = win.document.createElement('button');
const pLbl = win.document.createElement('span');
const pPop = win.document.createElement('div');
pPop.classList.add('azu-picker-pop');
const pSearch = win.document.createElement('input');
const pList = win.document.createElement('div');
pPop.appendChild(pSearch);
pPop.appendChild(pList);
pWrap.appendChild(pTrig);
pWrap.appendChild(pPop);
pWrap.querySelector = (s) => (s === '.azu-picker-pop' ? pPop : null);
win.document.body.appendChild(pWrap);
const pk = win.azuBindSearchPicker({ wrap: pWrap, trigger: pTrig, labelEl: pLbl, searchInput: pSearch, listEl: pList });
pk.setItems([{ value: 'main', label: 'main' }, { value: 'dev', label: 'dev' }]);
pTrig._emit('click');
if (pPop.parentNode !== win.document.body || !pPop.classList.contains('azu-pop-open')) {
  throw new Error('picker pop did not portal to document.body');
}
pk.close();
if (pPop.parentNode !== pWrap || pPop.classList.contains('azu-pop-open')) {
  throw new Error('picker pop did not restore to wrap on close');
}

// 3. azuUpgradeSelectToPicker reads options and keeps backing select hidden & synced
const hostDiv = win.document.createElement('div');
const sel = win.document.createElement('select');
const opt1 = win.document.createElement('option');
opt1.value = 'alpha'; opt1.textContent = 'Alpha';
const opt2 = win.document.createElement('option');
opt2.value = 'beta'; opt2.textContent = 'Beta';
sel.appendChild(opt1);
sel.appendChild(opt2);
sel.value = 'beta';
hostDiv.appendChild(sel);
win.document.body.appendChild(hostDiv);
const up = win.azuUpgradeSelectToPicker(sel, { compact: true, mono: true });
if (!up || !up.wrap.className.includes('is-compact') || !up.wrap.className.includes('is-mono')) {
  throw new Error('azuUpgradeSelectToPicker classes missing');
}
if (sel.style.display !== 'none' || up.picker.getValue() !== 'beta') {
  throw new Error('azuUpgradeSelectToPicker did not hide select or sync initial value');
}
// 3b. Clicking an option in upgraded picker MUST update backing select.value and fire change
let selChangedTo = '';
sel.addEventListener('change', () => { selChangedTo = sel.value; });
const optBtnAlpha = up.wrap.querySelectorAll('.azu-picker-opt')[0];
if (!optBtnAlpha) throw new Error('azuUpgradeSelectToPicker missing option button');
optBtnAlpha.click();
if (sel.value !== 'alpha' || selChangedTo !== 'alpha') {
  throw new Error('azuUpgradeSelectToPicker click did not sync backing select or fire change: ' + sel.value + ' / ' + selChangedTo);
}
// 4. azuLockRepoInputs must hide upgraded picker wrap too
win.azuLockRepoInputs(sel, null);
if (up.wrap.style.display !== 'none' || sel.style.display !== 'none') {
  throw new Error('azuLockRepoInputs did not hide upgraded picker wrapper');
}
// 5. azuPortalPopover mounts into dialog[open] when inside a modal dialog and restores cleanly
const dlg = win.document.createElement('dialog');
dlg.open = true;
const dWrap = win.document.createElement('div');
const dBtn = win.document.createElement('button');
const dPop = win.document.createElement('div');
dWrap.appendChild(dBtn);
dWrap.appendChild(dPop);
dlg.appendChild(dWrap);
win.document.body.appendChild(dlg);
win.azuPortalPopover(dBtn, dPop, { align: 'right', offset: 4, openClass: 'azu-pop-open' });
if (dPop.parentNode !== dlg || !dPop.classList.contains('azu-pop-open')) {
  throw new Error('azuPortalPopover did not mount into active dialog[open]');
}
win.azuRestorePopover(dWrap, dPop, { openClass: 'azu-pop-open' });
if (dPop.parentNode !== dWrap || dPop.classList.contains('azu-pop-open') || dPop.style.position !== '') {
  throw new Error('azuRestorePopover did not restore popover to owner wrap');
}
console.log('PORTAL_AND_UPGRADE_OK');
"""
        proc = self._run_node(js, str(TOOLS / "shared_ui.js"), with_dom_mock=True)
        self.assertIn("PORTAL_AND_UPGRADE_OK", proc.stdout)

    def test_js_templates_no_select_azu_input_and_quick_pr_picker(self) -> None:
        """Dynamic JS templates must style <select> with .azu-select (never .azu-input),
        and Quick PR branch selectors must upgrade to searchable .azu-picker."""
        pat = re.compile(r'<select\b[^>]*class="[^"]*\bazu-input\b', re.I)
        offenders: list[str] = []
        for base in (TOOLS, ROOT / "scripts" / "version_log_studio"):
            if not base.exists():
                continue
            for js_file in sorted(base.rglob("*.js")):
                if ".backups" in js_file.parts or "templates" in js_file.parts:
                    continue
                txt = js_file.read_text(encoding="utf-8", errors="replace")
                for ln, line in enumerate(txt.splitlines(), 1):
                    if pat.search(line):
                        offenders.append(f"{js_file.relative_to(ROOT)}:{ln}")
        self.assertEqual(offenders, [], f"JS template <select> using .azu-input: {offenders}")

        gw_gh = (TOOLS / "git_workbench_assets" / "gw_github.js").read_text(encoding="utf-8")
        self.assertIn("azuUpgradeSelectToPicker(qpHeadEl", gw_gh)
        self.assertIn("azuUpgradeSelectToPicker(qpBaseEl", gw_gh)

    def test_ui_container_and_button_contracts(self) -> None:
        """Enforce 3-tier height tokens, <=1 .primary CTA per topbar, standardized
        folder browse buttons, and zero duplicate rawJsonExpandBtn controls."""
        bcss = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        for tok in ("--azu-h-bar: 30px", "--azu-h-ctrl: 26px", "--azu-h-xs: 22px", ".azu-topbar", ".azu-path-bar", ".azu-header-card > .azu-row:first-child"):
            self.assertIn(tok, bcss, f"Missing UI height contract token/rule in base_ui.css: {tok}")
        sui = (TOOLS / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("tip.style.left = '0px';", sui)
        self.assertIn(".azu-header-card > .azu-row:first-child > .azu-row:last-child", sui)
        self.assertIn("_activeRepoNormTrackers", sui)

        html_files = [
            p for p in sorted(list(TOOLS.rglob("*.html")) + list((ROOT / "scripts").rglob("*.html")))
            if ".backups" not in p.parts and "templates" not in p.parts
        ]
        multi_primary: list[str] = []
        bare_primary: list[str] = []
        bad_browse: list[str] = []
        dup_expand: list[str] = []
        for p in html_files:
            rel = str(p.relative_to(ROOT))
            txt = p.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"<header\b[^>]*>.*?</header>", txt, re.S | re.I):
                block = m.group(0)
                primaries = re.findall(r"<(?:button|a)\b[^>]*\bclass=\"[^\"]*\bprimary\b[^\"]*\"[^>]*>", block, re.I)
                if len(primaries) > 1:
                    multi_primary.append(f"{rel} ({len(primaries)} primary controls)")
                for pr in primaries:
                    if "azu-btn" not in pr and "top-export" not in pr:
                        bare_primary.append(f"{rel}: {pr[:90]}")
            for m in re.finditer(r"<button\b[^>]*id=\"(?:browseDirBtn|btnBrowseDir)\"[^>]*>.*?</button>", txt, re.S | re.I):
                b = re.sub(r"\s+", " ", m.group(0))
                if 'data-svg="folder"' not in b or "azu-btn" not in b or "white-space:nowrap" in b:
                    bad_browse.append(f"{rel}: {b[:100]}")
            if 'id="rawJsonExpandBtn"' in txt:
                dup_expand.append(rel)

        self.assertEqual(multi_primary, [], f"Topbar has >1 .primary CTA: {multi_primary}")
        self.assertEqual(bare_primary, [], f"Topbar .primary control missing .azu-btn: {bare_primary}")
        self.assertEqual(bad_browse, [], f"Non-standard folder browse button: {bad_browse}")
        self.assertEqual(dup_expand, [], f"Duplicate manual rawJsonExpandBtn found: {dup_expand}")


if __name__ == "__main__":
    unittest.main()
