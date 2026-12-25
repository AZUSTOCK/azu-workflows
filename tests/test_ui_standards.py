"""Guardrail tests enforcing unified base_ui.css / shared_ui.js design-system contracts."""
from __future__ import annotations

import re
import sys
import unittest
from tools.tool_runtime import read_html_bundle as _read_html_bundle
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import i18n_studio, tool_runtime  # noqa: E402

ALL_TOOL_HTMLS = sorted(TOOLS.glob("*.html")) + [ROOT / "scripts" / "version_log_studio" / "studio.html"]
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\U00002702-\U000027B0]")


def _extract_style_css(path: Path) -> str:
    txt = path.read_text(encoding="utf-8")
    return "\n".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", txt, flags=re.I))


class TestUIStandards(unittest.TestCase):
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
        sample = b"<!DOCTYPE html><html><head><title>Legacy</title></head><body>ok</body></html>"
        out = tool_runtime.inject_shared_ui(sample, ROOT, include_base_css=False).decode("utf-8")
        self.assertIn('data-azu-wf-shared="tokens"', out)
        self.assertNotIn('data-azu-wf-shared="css"', out)
        self.assertIn(".azu-splitter", out)
        self.assertIn(".azu-menu-wrap", out)
        self.assertIn(".azu-picker", out)
        self.assertIn(".azu-block-card", out)
        self.assertIn(".guide-backdrop", out)
        self.assertIn(".ver-pill", out)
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
        for fn in ("azuNormPath", "azuAutoResizeTextarea", "azuBindCollapse", "azuBindExpandToggle", "azuMountGuideToc", "azuBindSearchPicker", "azuBindDropdownMenu", "azuBindSplitter", "azuBindTableSort", "azuIsComposing", "azuIsPlainEnter", "azuNextRovingIndex"):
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
        import shutil, subprocess
        src = (TOOLS / "shared_ui.js").read_text(encoding="utf-8")
        marker = "Universal Theme & CSS Token API"
        self.assertIn(marker, src)
        self.assertEqual(len(re.findall(r"^\(function\s*\(", src, flags=re.M)), 1, "shared_ui.js should stay a single top-level IIFE")
        self.assertTrue(src.startswith("(function (global) {") and src.rstrip().endswith("})(window);"))
        code_lines = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("//"))
        self.assertIsNone(re.search(r"\bwindow\.", code_lines), "Mixed window. inside global-scoped IIFE")
        self.assertNotIn("function _dcEsc(", src)
        self.assertIn("escHtml(col)", src)
        self.assertIn("escHtml(col3)", src)
        if not shutil.which("node"):
            return
        js = r"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync(process.argv[1], 'utf8');
const mkEl = () => {
  const ls = {};
  return {
    classList: {
      _s: new Set(),
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
      toggle(c, f) { if (f === undefined) { if (this._s.has(c)) this._s.delete(c); else this._s.add(c); } else if (f) this._s.add(c); else this._s.delete(c); },
      contains(c) { return this._s.has(c); },
    },
    style: {}, attributes: {}, scrollHeight: 40,
    setAttribute(k, v) { this.attributes[k] = String(v); },
    getAttribute(k) { return this.attributes[k] || null; },
    addEventListener(ev, fn) { (ls[ev] = ls[ev] || []).push(fn); },
    _emit(ev, e) { (ls[ev] || []).forEach(fn => fn(e || { stopPropagation() {}, preventDefault() {} })); },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    contains() { return false; },
    focus() {},
    textContent: '', value: '', innerHTML: '',
  };
};
const wls = {};
const win = {
  addEventListener(ev, fn) { (wls[ev] = wls[ev] || []).push(fn); },
  removeEventListener() {}, postMessage() {},
  location: { search: '', href: 'http://localhost/' },
  navigator: { language: 'en' },
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  localStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
  document: {
    documentElement: mkEl(), body: mkEl(), head: mkEl(), readyState: 'complete',
    addEventListener() {}, querySelectorAll() { return []; }, querySelector() { return null; },
    getElementById() { return null; }, createElement: mkEl,
  },
  MutationObserver: function () { this.observe = () => {}; this.disconnect = () => {}; },
  console, setTimeout: (fn) => { return 1; }, clearTimeout() {},
};
win.window = win; win.self = win; win.top = win;
vm.runInContext(code, vm.createContext(win), { filename: 'shared_ui.js' });
const t = mkEl(), b = mkEl();
const col = win.azuBindCollapse({ target: t, toggleBtn: b, className: 'pv-collapsed', labelOpen: 'Hide', labelClosed: 'Show' });
col.setCollapsed(true);
(wls['azu:langchange'] || []).forEach(fn => fn());
if (!col.isCollapsed() || b.textContent !== 'Show') throw new Error('azuBindCollapse failed');
if ('_azuCloseAllMenus' in win || '_azuEnsurePopoverListeners' in win) throw new Error('internal popover helpers leaked to window');
if ('azuBindSaveGuard' in win || 'azuBindArrowNav' in win || 'azuRenderMd' in win || '_azuMenuDocBound' in win) throw new Error('dead helpers or internal flags still exposed');
if (!win.azuIsComposing({ isComposing: true }) || !win.azuIsComposing({ keyCode: 229 }) || win.azuIsComposing({ key: 'Enter' })) throw new Error('azuIsComposing failed');
if (!win.azuIsPlainEnter({ key: 'Enter' }) || win.azuIsPlainEnter({ key: 'Enter', isComposing: true }) || win.azuIsPlainEnter({ key: 'Enter', keyCode: 229 })) throw new Error('azuIsPlainEnter failed');
if (win.azuNextRovingIndex(4, 0, 'ArrowLeft', true) !== 3 || win.azuNextRovingIndex(4, 0, 'ArrowLeft', false) !== 0 || win.azuNextRovingIndex(4, 1, 'End') !== 3 || win.azuNextRovingIndex(4, 2, 'Home') !== 0) throw new Error('azuNextRovingIndex failed');
const trig = mkEl(), wrap = mkEl(), sinp = mkEl(), list = mkEl();
const pop = mkEl();
wrap.querySelector = (sel) => sel === '.azu-picker-pop' ? pop : null;
const container = { parentElement: win.document.body, getBoundingClientRect: () => ({ left: 0, right: 320 }) };
wrap.parentElement = container;
trig.getBoundingClientRect = () => ({ left: 120, right: 290 });
pop.getBoundingClientRect = () => ({ width: 252 });
win.innerWidth = 1280;
win.getComputedStyle = () => ({ overflowX: 'hidden' });
let optClicked = 0;
const optA = { id: 'A', click() { optClicked += 1; }, addEventListener() {}, classList: mkEl().classList, setAttribute() {} };
const optB = { id: 'B', click() { optClicked += 10; }, addEventListener() {}, classList: mkEl().classList, setAttribute() {} };
list.querySelectorAll = (sel) => sel === '.azu-picker-opt' ? [optA, optB] : [];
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
console.log('VM_OK');
"""
        proc = subprocess.run(["node", "-e", js, str(TOOLS / "shared_ui.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertIn("VM_OK", proc.stdout)

    def test_hub_and_shared_lib_keyboard_audit_contracts(self):
        hub = _read_html_bundle((TOOLS / "hub.html"))
        sl = _read_html_bundle(TOOLS / "shared_lib.html")
        # D1: no unreachable bubble 1-9 digit handler
        self.assertNotIn("/^[1-9]$/.test(e.key)", hub)
        # D3: single .nav-bar base rule without duplicate !important override
        self.assertEqual(len(re.findall(r"^\s*\.nav-bar\s*\{", hub, flags=re.M)), 1)
        # B1/B2/X3/X4/C2: unified helpers & explicit focus state init
        for tok in ("catFocusKey:", "focusedGroupKey:", "navFocusIdx:", "_hasBlockingHubModal", "_activateFocusedZoneItem", "_enterBelowTabs", "_isOutsideZoneInteractive"):
            self.assertIn(tok, hub)
        # B3: single roving Tab stop on attach checkboxes
        self.assertIn('tabindex="-1" class="azu-check att-chk"', sl)
        # B4: restore focus after .act-sym re-render
        self.assertIn("const hadFocus = document.activeElement === b;", sl)
        # B1/B2/C1: roving tabindex on #hub-tabs, navbar DOM focus sync, button type
        self.assertIn('data-hub-tab="tasks" role="tab" aria-selected="false" tabindex="-1"', hub)
        self.assertIn("function updateNavBarKbFocus(moveDomFocus = false)", hub)
        self.assertIn("btn.type = 'button';", hub)
        # X2: roving index delegated to shared helper across hub & shared_lib
        self.assertGreaterEqual(hub.count("window.azuNextRovingIndex("), 3)
        self.assertGreaterEqual(sl.count("window.azuNextRovingIndex("), 4)
        # Independent split-pane scrollbars: flex children must not shrink inside overflow-y: auto .col
        emb = _read_html_bundle((TOOLS / "embed_studio.html"))
        wiz = _read_html_bundle((TOOLS / "init_workflow.html"))
        self.assertIn(".col > *", emb)
        self.assertIn("flex-shrink: 0;", emb)
        self.assertIn(".col > * { flex-shrink: 0; }", wiz)
        self.assertNotIn("wiz-pv-float-toggle", wiz)
        self.assertIn("id=\"embRepoActions\"", wiz)
        # Embed Studio inline preview bar single-line & raw JSON full expand toggle
        self.assertIn("flex-wrap: nowrap;", emb)
        self.assertIn("id=\"rawJsonExpandBtn\"", emb)
        self.assertIn("#rawJson.expanded", emb)
        self.assertIn("id=\"tagListExpandBtn\"", emb)
        # Cross-tool layout audit L1-L7
        scaff = (TOOLS / "tool_scaffolder.html").read_text(encoding="utf-8")
        i18n_h = _read_html_bundle((TOOLS / "i18n_studio.html"))
        exif_h = (TOOLS / "exif_inspector.html").read_text(encoding="utf-8")
        hub_h = _read_html_bundle((TOOLS / "hub.html"))
        studio_h = _read_html_bundle((ROOT / "scripts" / "version_log_studio" / "studio.html"))
        bcss = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn("class=\"scaff-right-col\"", scaff)
        self.assertIn("resultExpandBtn", scaff)
        self.assertIn("tblExpandBtn", i18n_h)
        self.assertIn("codeExpandBtn", wiz)
        self.assertIn("console-expand-btn", hub_h)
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
        self.assertIn("id=\"trackedMoreWrap\"", wiz)
        self.assertIn("embBarSep", wiz)
        self.assertIn("id=\"embMoreWrap\"", emb)
        self.assertIn('setPanelOpen("sec-tags", true)', emb)
        self.assertNotIn("syncPanelTabs", emb)
        self.assertIn("dialog.snip-dlg[open]", sl)
        for scanner in ("exif_inspector.html", "text_inspector.html", "webp_converter.html", "repo_guard.html"):
            stxt = tool_runtime.read_html_bundle(TOOLS / scanner)
            self.assertNotIn("'.tbl-wrap table'", stxt, f"{scanner} has stale .tbl-wrap selector")
            self.assertIn(".azu-table-wrap table", stxt)
            self.assertIn("id=\"tblExpandBtn\"", stxt)


    def test_unified_markdown_injection_and_render_contracts(self):
        import shutil, subprocess
        from tools import tool_runtime
        injected = tool_runtime.inject_shared_ui(b"<html><head></head><body></body></html>", ROOT).decode("utf-8")
        for tok in ("azuRenderMarkdown", "azuRenderDiscordInline", "azuRenderDiscordMd", "azuMountGuideToc", ".guide-modal.has-toc"):
            self.assertIn(tok, injected, f"inject_shared_ui missing {tok}")
        self.assertNotIn("function renderMdWithToc(", _read_html_bundle((TOOLS / "hub.html")))
        self.assertIn("azuRenderMarkdown", _read_html_bundle((TOOLS / "hub.html")))
        self.assertIn("azuRenderMarkdown", _read_html_bundle((ROOT / "scripts" / "version_log_studio" / "studio.html")))
        self.assertIn("azuRenderDiscordMd", _read_html_bundle((TOOLS / "embed_studio.html")))
        self.assertIn("azuRenderDiscordMd", _read_html_bundle((TOOLS / "init_workflow.html")))
        self.assertNotIn("color:#e2e8f0", (TOOLS / "shared_ui.js").read_text(encoding="utf-8"))
        if not shutil.which("node"):
            return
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
if (!r.html.includes("data-guide-link=\"INTEGRATION_GUIDE.md\"")) throw new Error("guide link missing");
if (r.html.includes("javascript:")) throw new Error("javascript link leaked");
if (!r.html.includes("<pre data-src-line=\"5\"><code>## not heading</code></pre>")) throw new Error("tilde fence/line attr failed");
if (!r.html.includes("<td>1</td><td></td>")) throw new Error("table cell padding failed");
if (!r.html.includes("<hr data-src-line=\"11\" />")) throw new Error("hr failed");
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
        proc = subprocess.run(["node", "-e", js, str(TOOLS / "markdown.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertIn("MD_OK", proc.stdout)

    def test_audit_bugfix_and_dedup_regressions(self):
        import shutil
        import subprocess
        import tempfile
        from unittest import mock

        # D1: no unused FENCE import in scripts/discord_release.py
        dr_src = (ROOT / "scripts" / "discord_release.py").read_text(encoding="utf-8")
        self.assertNotIn("_FENCE_RE as FENCE", dr_src)

        # D2: no dead renderDcMd in init_workflow.html; shared azuFillDiscordEmbedEls used by both pages
        wiz_html = _read_html_bundle((TOOLS / "init_workflow.html"))
        emb_html = _read_html_bundle((TOOLS / "embed_studio.html"))
        self.assertNotIn("function renderDcMd(", wiz_html)
        self.assertIn("azuFillDiscordEmbedEls", wiz_html)
        self.assertIn("azuFillDiscordEmbedEls", emb_html)
        self.assertIn("resolved_defaults", (TOOLS / "init_workflow.py").read_text(encoding="utf-8"))

        # B10: ensure_gitignore_entries deduplicates repeated inputs
        from tools import tool_runtime, init_workflow, shared_lib, webp_converter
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

        # B5 & R1: azuRenderDiscordEmbed preserves black (#000000) and rejects javascript: URLs
        if shutil.which("node"):
            js = r"""
const fs = require('fs');
const vm = require('vm');
const mkEl = () => {
  const ls = {};
  const attrs = {};
  return {
    style: {}, dataset: {}, children: [],
    classList: { _s: new Set(), add(c){this._s.add(c)}, remove(c){this._s.delete(c)}, contains(c){return this._s.has(c)}, toggle(c,f){f===undefined?(this._s.has(c)?this._s.delete(c):this._s.add(c)):(f?this._s.add(c):this._s.delete(c))} },
    addEventListener(ev, fn){ (ls[ev]=ls[ev]||[]).push(fn); },
    setAttribute(k, v){ attrs[k]=String(v); },
    getAttribute(k){ return attrs[k] ?? null; },
    removeAttribute(k){ delete attrs[k]; },
    appendChild(ch){ this.children.push(ch); return ch; },
    querySelectorAll(){ return []; }, querySelector(){ return null; },
    textContent: '', innerHTML: '', src: '', alt: '',
  };
};
const win = {
  addEventListener(){}, removeEventListener(){}, postMessage(){},
  location: { search: '', href: 'http://localhost/' },
  navigator: { language: 'en' },
  matchMedia: () => ({ matches: false, addEventListener(){} }),
  localStorage: { getItem:()=>null, setItem(){}, removeItem(){} },
  document: { documentElement: mkEl(), body: mkEl(), head: mkEl(), readyState: 'complete', addEventListener(){}, querySelectorAll:()=>[], querySelector:()=>null, getElementById:()=>null, createElement: mkEl },
  MutationObserver: function(){ this.observe=()=>{}; this.disconnect=()=>{}; },
  console, setTimeout: ()=>1, clearTimeout(){},
};
win.window = win; win.self = win; win.top = win;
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
  }]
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
  }]
});
if (borderEl.style.borderLeftColor !== '#000000') throw new Error('fill black color lost');
if (!authorEl.innerHTML.includes('https://example.com/av.png')) throw new Error('fill author icon missing');
if (!fieldsEl.innerHTML.includes('<strong>Scope</strong>')) throw new Error('fill field inline md missing');
if (thumbEl.style.display !== 'none') throw new Error('unsafe thumb not blocked');
console.log('AUDIT_JS_OK');
"""
            proc = subprocess.run(
                ["node", "-e", js, str(TOOLS / "shared_ui.js"), str(TOOLS / "markdown.js")],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            self.assertIn("AUDIT_JS_OK", proc.stdout)

        # C4: tool_scaffolder.sh launcher parity
        self.assertTrue((ROOT / "tool_scaffolder.sh").is_file())

    def test_r4_unified_azufetch_and_c1_structure_guards(self):
        import ast
        import shutil
        import subprocess
        from tools import workflow_generator

        # R4: zero raw fetch() calls inside tool HTML files (all routed through window.azuFetch)
        html_files = sorted(TOOLS.glob("*.html")) + [ROOT / "scripts" / "version_log_studio" / "studio.html"]
        raw_pat = re.compile(r"(?<![A-Za-z0-9_$.])fetch\s*\(")
        for hf in html_files:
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
        import json
        import tempfile
        from tools.backup_store import BackupStore
        from tools import hub_server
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
        hub_src = _read_html_bundle((TOOLS / "hub.html"))
        self.assertIn("window.azuDismissToast(true)", hub_src)
        self.assertIn("global.azuDismissToast =", (TOOLS / "shared_ui.js").read_text(encoding="utf-8"))

        # N7: shared_ui_zh & shared_ui_ja keys stay in parity
        packs = json.loads((TOOLS / "i18n_packs.json").read_text(encoding="utf-8"))
        self.assertEqual(set(packs["shared_ui_zh"]), set(packs["shared_ui_ja"]))
        self.assertIn("disconnectRetryFailed", packs["shared_ui_zh"])

        # R4 runtime contract for azuFetch (cache pass-through, checkOk: false, err.status & err.data)
        if shutil.which("node"):
            js = r"""
const fs = require('fs');
const vm = require('vm');
let lastOpts = null;
const mkEl = () => ({ style: {}, dataset: {}, classList: { add(){}, remove(){}, contains(){return false;}, toggle(){} }, addEventListener(){}, setAttribute(){}, getAttribute(){return null;}, removeAttribute(){}, querySelectorAll(){return [];}, querySelector(){return null;}, textContent: '', innerHTML: '' });
const win = {
  addEventListener(){}, removeEventListener(){}, postMessage(){},
  location: { search: '', href: 'http://localhost/' },
  navigator: { language: 'en' },
  matchMedia: () => ({ matches: false, addEventListener(){} }),
  localStorage: { getItem:()=>null, setItem(){}, removeItem(){} },
  document: { documentElement: mkEl(), body: mkEl(), head: mkEl(), readyState: 'complete', addEventListener(){}, querySelectorAll:()=>[], querySelector:()=>null, getElementById:()=>null, createElement: mkEl },
  MutationObserver: function(){ this.observe=()=>{}; this.disconnect=()=>{}; },
  console, setTimeout: ()=>1, clearTimeout(){},
  fetch: async (url, opts) => {
    if (url === '/ping') lastOpts = opts;
    if (url === '/ok-false') return { ok: true, status: 200, json: async () => ({ ok: false, repos: ['r1'], error: 'soft' }) };
    if (url === '/http-err') return { ok: false, status: 400, json: async () => ({ ok: false, error: 'bad input', code: 7 }) };
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  },
};
win.window = win; win.self = win; win.top = win;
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
            proc = subprocess.run(["node", "-e", js, str(TOOLS / "shared_ui.js")], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertIn("R4_JS_OK", proc.stdout)



    def test_all_html_tools_adopt_base_ui_css(self):
        html_files = sorted(list(TOOLS.glob("*.html")) + [ROOT / "scripts/version_log_studio/studio.html"])
        self.assertGreaterEqual(len(html_files), 12)
        for hf in html_files:
            txt = hf.read_text(encoding="utf-8")
            adopted = ('name="azu-base-ui"' in txt) or ("base_ui.css" in txt)
            self.assertTrue(adopted, f"{hf.relative_to(ROOT)} missing azu-base-ui meta or base_ui.css link")

    def test_modal_bodies_do_not_collapse_with_zero_flex_basis(self) -> None:
        """Modals with height:auto + max-height must use flex-basis:auto on scrollable bodies."""
        css = (ROOT / "tools" / "base_ui.css").read_text(encoding="utf-8")
        m_body = re.search(r"\.azu-modal-body,\s*\.guide-body\s*\{([^}]*)\}", css)
        self.assertIsNotNone(m_body, "Missing .azu-modal-body, .guide-body rule in base_ui.css")
        self.assertIn("flex: 1 1 auto;", m_body.group(1))
        m_shell = re.search(r"\.guide-shell,\s*\.guide-modal-body\s*\{([^}]*)\}", css)
        self.assertIsNotNone(m_shell, "Missing .guide-shell, .guide-modal-body rule in base_ui.css")
        self.assertIn("flex: 1 1 auto;", m_shell.group(1))
        hub = _read_html_bundle((ROOT / "tools" / "hub.html"))
        self.assertIn(
            'class="azu-table-wrap" style="flex:1 1 auto;min-height:0;',
            hub,
        )
        self.assertIn("@keyframes azu-heading-flash", css)
        self.assertIn(".detail-bd.show", css)
        shared_js = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("azu-heading-flash", shared_js)
        self.assertIn("data-azu-modal-inert", shared_js)

    def test_all_tool_html_inline_scripts_pass_node_syntax_check(self) -> None:
        """Guard against JS syntax errors breaking tool boot scripts (single-process V8 batch parse)."""
        import json
        import shutil
        import subprocess
        if shutil.which("node") is None:
            self.skipTest("node not available")
        html_files = sorted((ROOT / "tools").glob("*.html")) + [
            ROOT / "scripts" / "version_log_studio" / "studio.html",
        ]
        failures: list[str] = []
        batch: list[list[str]] = []
        for hf in html_files:
            txt = hf.read_text(encoding="utf-8")
            rel = hf.relative_to(ROOT).as_posix()
            scripts = re.findall(r"<script(?:\s+[^>]*)?>(.*?)</script>", txt, re.S | re.I)
            for idx, sc in enumerate(scripts):
                if sc.strip():
                    batch.append([f"{rel} script#{idx}", sc])
        # Also collect external tool JS modules and catch common API contract regressions in one pass
        for jf in sorted((ROOT / "tools").rglob("*.js")):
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
            res = subprocess.run(
                ["node", "-e", checker],
                input=json.dumps(batch),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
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
        base_css = (ROOT / "tools" / "base_ui.css").read_text(encoding="utf-8")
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
        diff_js = (ROOT / "tools" / "diff_ui.js").read_text(encoding="utf-8")
        self.assertNotIn("activeTabEl.scrollIntoView", diff_js)
        self.assertIn("suppressSpyUntil", diff_js)



    def test_layout_resizers_persistence_template_registration_and_squish_guards(self) -> None:
        base_css = (ROOT / "tools" / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn(".azu-resizable-box", base_css)
        self.assertIn(".azu-split > * { min-width: 0; min-height: 0; }", base_css)

        import tool_runtime as _tr
        shared_js = _tr.read_shared_ui_bundle(ROOT / "tools")
        for sym in (
            "global.azuInitHSplitters",
            "global.azuPersistBoxHeight",
            "global.azuInitResizableBoxes",
            "global.azuResetLayoutSizes",
            "__azuSplitClampRegistry",
            "azu_modal_size_guide",
        ):
            self.assertIn(sym, shared_js, f"Missing {sym} in shared_ui.js")

        modals_js = (ROOT / "tools" / "shared_ui_modals.js").read_text(encoding="utf-8")
        for sym in ("azu_modal_size_settings", "azuSetResetLayoutBtn", "azuResetLayoutSizes"):
            self.assertIn(sym, modals_js, f"Missing {sym} in shared_ui_modals.js")

        ui_kit = (ROOT / "tools" / "ui_kit.html").read_text(encoding="utf-8")
        self.assertIn(".azu-hsplitter", ui_kit)
        self.assertIn(".azu-resizable-box", ui_kit)
        self.assertIn("data-resize-h-key=", ui_kit)

        scaff = (ROOT / "tools" / "tool_scaffolder.py").read_text(encoding="utf-8")
        self.assertIn(".azu-hsplitter", scaff)
        self.assertIn(".azu-resizable-box", scaff)
        self.assertIn("data-resize-h-key=", scaff)

        rb = (ROOT / "tools" / "release_bundle_studio.html").read_text(encoding="utf-8")
        self.assertNotIn(".rb-list { max-height: 360px;", rb)
        self.assertIn("azu-resizable-box", rb)

        gwc = (ROOT / "tools" / "git_workbench_assets" / "git_workbench.css").read_text(encoding="utf-8")
        self.assertRegex(gwc, r"\.gw-changes-head\s*\{[^}]*flex-wrap\s*:\s*wrap")
        self.assertRegex(gwc, r"\.gw-commit-filter-bar\s*\{[^}]*flex-wrap\s*:\s*wrap")
        self.assertRegex(gwc, r"\.gw-split\s*>\s*\.azu-card\s*\{[^}]*min-width\s*:\s*0")


    def test_stage_a_shared_primitives_css_and_js(self):
        import subprocess
        css = (TOOLS / "base_ui.css").read_text(encoding="utf-8")
        # Verify all Stage A CSS classes exist inside @layer azu.components (injected for legacy pages too)
        sample = b"<!DOCTYPE html><html><head><title>Legacy</title></head><body>ok</body></html>"
        out = tool_runtime.inject_shared_ui(sample, ROOT, include_base_css=False).decode("utf-8")
        for cls in (
            ".azu-zone", ".azu-precheck-bar", ".azu-ux-strip", ".azu-find-bar",
            ".azu-inline-bar", ".azu-dual-wrap", ".azu-float-bar",
            ".azu-handoff-dock",
        ):
            self.assertIn(cls, css, f"Missing {cls} in base_ui.css")
            self.assertIn(cls, out, f"Stage A class {cls} not injected into legacy component slice")

        # Verify sections 24-28 have zero hardcoded hex colors
        s24 = css.index("/* 24. Semantic Zone Cards")
        s23 = css.index("/* 23. Reduced Motion Accessibility */")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", css[s24:s23]), [])

        # Verify JS exports + runtime behavior via Node.js
        wjs = (TOOLS / "shared_ui_widgets.js").read_text(encoding="utf-8")
        for sym in (
            "azuBindDualModeEditor",
            "azuCreateFloatingActionBar", "azuCreateHandoffDock",
            "azuPublishHandoff", "azuConsumeHandoff",
        ):
            self.assertIn(f"global.{sym} = {sym};", wjs, f"Missing export {sym}")

        node_script = """
const fs = require('fs');
const vm = require('vm');
const store = new Map();
const sandbox = {
  window: {},
  document: { addEventListener() {}, removeEventListener() {} },
  Date, JSON, Number, String, Boolean, Array, Object, Error, Map,
  setTimeout, clearTimeout,
};
sandbox.window = sandbox;
sandbox.sessionStorage = {
  getItem: (k) => store.has(k) ? store.get(k) : null,
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
};
sandbox.azuToast = (msg, kind) => { sandbox._lastToast = { msg, kind }; };
vm.runInNewContext(fs.readFileSync('tools/shared_ui_widgets.js', 'utf8'), sandbox);

// Test handoff publish & consume
sandbox.azuPublishHandoff('webp_converter', { items: ['a.png', 'b.png'] });
if (sandbox.azuConsumeHandoff('other_tool') !== null) throw new Error('Wrong target should not consume');
const got = sandbox.azuConsumeHandoff('webp_converter');
if (!got || got.items.length !== 2) throw new Error('Expected 2 items in handoff');
if (sandbox.azuConsumeHandoff('webp_converter') !== null) throw new Error('Handoff should clear after consume');

// Test dual-mode editor parse-error guard
const makeEl = () => ({
  classes: new Set(), attrs: {}, listeners: {}, value: '',
  classList: { toggle(c, v) { if (v) this._s.add(c); else this._s.delete(c); }, _s: new Set() },
  setAttribute(k, v) { this.attrs[k] = v; },
  addEventListener(k, fn) { this.listeners[k] = fn; },
  removeEventListener() {},
});
const vTab = makeEl(), rTab = makeEl(), vPane = makeEl(), rPane = makeEl(), rawTa = makeEl();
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
  fromRaw: (t) => t.includes('BAD') ? { ok: false, error: 'bad syntax' } : { ok: true },
  shortcut: false,
});
if (ctrl.getMode() !== 'visual') throw new Error('Initial mode should be visual');
if (!ctrl.setMode('raw') || rawTa.value !== 'block: 1') throw new Error('toRaw failed');
rawTa.value = 'BAD';
if (ctrl.setMode('visual') !== false || ctrl.getMode() !== 'raw') throw new Error('Parse error guard failed');
rawTa.value = 'GOOD';
if (!ctrl.setMode('visual') || ctrl.getMode() !== 'visual') throw new Error('fromRaw recovery failed');
// Test floating action bar update + setActionDisabled + onClear
const makeDomNode = (tag) => {
  const n = {
    tagName: String(tag || 'div').toUpperCase(),
    className: '',
    textContent: '',
    disabled: false,
    attrs: {},
    children: [],
    listeners: {},
    classList: {
      _s: new Set(),
      toggle(c, v) { if (v) this._s.add(c); else this._s.delete(c); },
      remove(c) { this._s.delete(c); },
      contains(c) { return this._s.has(c); },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] || null; },
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    removeChild(c) { this.children = this.children.filter(x => x !== c); },
    addEventListener(k, fn) { this.listeners[k] = fn; },
    querySelectorAll(sel) {
      const out = [];
      const walk = (node) => {
        for (const ch of (node.children || [])) {
          if (sel === 'button[data-action-id]' && ch.tagName === 'BUTTON' && ch.attrs['data-action-id']) out.push(ch);
          walk(ch);
        }
      };
      walk(this);
      return out;
    },
  };
  Object.defineProperty(n, 'innerHTML', {
    get() { return ''; },
    set(v) { if (v === '') this.children = []; },
  });
  return n;
};
const origCreateEl = sandbox.document.createElement;
sandbox.document.createElement = (tag) => makeDomNode(tag);
const mountNode = makeDomNode('div');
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
fab.el.children[1].children[1].listeners.click();
if (!cleared) throw new Error('FAB onClear callback not triggered');
fab.update(0);
if (fab.el.classList.contains('is-open')) throw new Error('FAB should close on count === 0');
sandbox.document.createElement = origCreateEl;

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
        proc = subprocess.run(["node", "-e", node_script], cwd=str(ROOT), capture_output=True, text=True, check=True)
        self.assertIn("STAGE_A_NODE_OK", proc.stdout)

    def test_stepper_modal_auto_advance_and_aliases(self):
        """Verify azuOpenStepperModal supports setStep/setOverall aliases, auto-advances on ok, and scrolls left pane."""
        import subprocess
        modals_src = (ROOT / "tools" / "shared_ui_modals.js").read_text(encoding="utf-8")
        self.assertIn("setStep:", modals_src)
        self.assertIn("setOverall:", modals_src)
        self.assertIn("autoAdvance: true", modals_src)
        self.assertIn("height:min(93vh,960px)", modals_src)
        self.assertIn("padding:2px 6px 28px 2px", modals_src)
        self.assertIn(".azu-gh-left{overflow:visible;padding-bottom:8px;}", modals_src)

        node_script = """
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync('tools/shared_ui_modals.js', 'utf8');

function mkClassList(init = '') {
  const s = new Set(init.split(/\\s+/).filter(Boolean));
  return {
    add: (...a) => a.forEach(x => s.add(x)),
    remove: (...a) => a.forEach(x => s.delete(x)),
    contains: (x) => s.has(x),
    toggle: (x, f) => { if (f === undefined) { if (s.has(x)) { s.delete(x); return false; } s.add(x); return true; } if (f) s.add(x); else s.delete(x); return !!f; },
  };
}
function mkEl(tag, attrs = {}) {
  const el = {
    tagName: tag.toUpperCase(),
    id: attrs.id || '',
    attrs: Object.assign({}, attrs),
    classList: mkClassList(attrs.class || ''),
    style: {},
    textContent: '',
    innerHTML: '',
    children: [],
    parentNode: null,
    scrollTop: 0,
    clientHeight: 360,
    offsetTop: attrs.offsetTop || 0,
    offsetHeight: attrs.offsetHeight || 160,
    getAttribute: (k) => el.attrs[k] ?? null,
    setAttribute: (k, v) => { el.attrs[k] = String(v); },
    addEventListener: () => {},
    removeEventListener: () => {},
    appendChild: (c) => { c.parentNode = el; el.children.push(c); return c; },
    removeChild: (c) => { el.children = el.children.filter(x => x !== c); c.parentNode = null; },
    scrollTo: (o) => { el.scrollTop = o.top; },
    querySelector: () => null,
    querySelectorAll: () => [],
  };
  return el;
}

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
bd.querySelector = (sel) => {
  if (sel === '.azu-gh-left') return leftPane;
  if (sel === '.azu-modal') return modalEl;
  if (sel === '[data-stepper-term-out]') return termOut;
  if (sel === '[data-stepper-overall]') return overall;
  if (sel === '[data-stepper-close]') return closeBtn;
  if (sel === '[data-stepper-done]') return doneBtn;
  if (sel === '[data-stepper-term-clear]') return clearBtn;
  if (sel === '[data-stepper-card="1"]') return card1;
  if (sel === '[data-stepper-card="2"]') return card2;
  if (sel === '[data-stepper-pill="1"]') return pill1;
  if (sel === '[data-stepper-pill="2"]') return pill2;
  if (sel === '[data-stepper-badge="1"]') return badge1;
  return null;
};
bd.querySelectorAll = (sel) => {
  if (sel === '[data-stepper-card]') return [card1, card2];
  if (sel === '[data-stepper-pill]') return [pill1, pill2];
  return [];
};

const body = mkEl('body');
const head = mkEl('head');
const sandbox = {
  window: null,
  document: {
    body, head,
    getElementById: () => null,
    createElement: (tag) => (tag === 'div' ? bd : mkEl(tag)),
    addEventListener: () => {},
    removeEventListener: () => {},
  },
  requestAnimationFrame: (fn) => fn(),
  localStorage: { getItem: () => null, setItem: () => {} },
  console,
};
sandbox.window = sandbox;
vm.runInNewContext(code, sandbox);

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
        proc = subprocess.run(["node", "-e", node_script], cwd=str(ROOT), capture_output=True, text=True, check=True)
        self.assertIn("STEPPER_AUTO_ADVANCE_OK", proc.stdout)

if __name__ == "__main__":
    unittest.main()
