"""Tests for Scoped Changelog (dual-level ## <Scope> + ### <category>) support.

Covers all 7 verification scenarios in scoped_changelog_spec.md §7 plus §5.4 edge cases,
log_release.py H1 assembly/dedup, discord_release.py limits (25 fields / 1024 / 6000 UTF-16),
embed_studio.py preview/load_local_log H1 assembly, and studio.html JS round-trip via Node.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from tools.tool_runtime import read_html_bundle as _read_html_bundle
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
TOOLS_DIR = ROOT / "tools"
for _p in (ROOT, SCRIPTS_DIR, TOOLS_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import discord_release  # noqa: E402
import log_release  # noqa: E402
import log_utils  # noqa: E402


FLAT_U176_MD = """\
## refactor
1. Unified helper modules across local tools.

## add
1. Added dynamic version tracking snapshot.

## fix
1. Fixed shared script loading and shortcut conflicts.
"""


def _build_u177_sample() -> str:
    """Build a realistic U1.7.7 Scoped Changelog with 2 scopes, 10 ### sections, 41 items (FE 20 + Tooling 21)."""
    fe_counts = [
        ("refactor", 4),
        ("add", 2),
        ("change / update", 6),
        ("fix", 7),
        ("remove", 1),
    ]
    tool_counts = [
        ("refactor", 4),
        ("add", 4),
        ("change / update", 6),
        ("fix", 5),
        ("remove", 2),
    ]
    lines = ["## Frontend (Site & UX)", ""]
    for cat, cnt in fe_counts:
        lines.append(f"### {cat}")
        for i in range(1, cnt + 1):
            lines.append(f"{i}. Frontend {cat} item #{i} with `src/js/mod_{i}.js` optimization and accessibility update.")
        lines.append("")
    lines.append("## Tooling & Build Pipeline")
    lines.append("")
    for cat, cnt in tool_counts:
        lines.append(f"### {cat}")
        for i in range(1, cnt + 1):
            lines.append(f"{i}. Tooling {cat} item #{i} touching `tools/pipeline_{i}.py` and CI staging workflow.")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


SCOPED_U177_MD = _build_u177_sample()


class TestScopedChangelogParser(unittest.TestCase):
    def test_1_flat_backward_compatibility(self):
        parsed = log_utils.parse_changelog_markdown(FLAT_U176_MD)
        self.assertEqual(parsed["mode"], "flat")
        self.assertFalse(log_utils.is_scoped_log(FLAT_U176_MD))
        self.assertEqual(parsed["scopes"], [])
        self.assertEqual([s["category"] for s in parsed["sections"]], ["refactor", "add", "fix"])
        self.assertEqual(parsed["total_items"], 3)

        # Discord payload for flat logs must NOT emit embed.fields
        payload = discord_release.build_payload(
            {"tag_name": "U1.7.6", "name": "U1.7.6", "body": f"# [REFACTOR] Flat release\n\n{FLAT_U176_MD}"},
            "AZUSTOCK/example",
        )
        embed = payload["embeds"][0]
        self.assertNotIn("fields", embed)
        self.assertIn("[REFACTOR] Flat release", embed["description"])

    def test_2_scoped_preserves_duplicate_categories_without_overwrite(self):
        md = """\
## Frontend (Site & UX)

### add
1. Frontend feature A
2. Frontend feature B

### fix
1. Frontend bugfix X

## Tooling & Build Pipeline

### add
1. Tooling feature C

### fix
1. Tooling bugfix Y
2. Tooling bugfix Z
"""
        parsed = log_utils.parse_changelog_markdown(md)
        self.assertEqual(parsed["mode"], "scoped")
        self.assertTrue(log_utils.is_scoped_log(md))
        self.assertEqual(len(parsed["scopes"]), 2)
        fe, tl = parsed["scopes"]
        self.assertEqual(fe["title"], "Frontend (Site & UX)")
        self.assertEqual(fe["label"], "Frontend")
        self.assertEqual(fe["label_zh"], "前端")
        self.assertEqual(tl["title"], "Tooling & Build Pipeline")
        self.assertEqual(tl["label_zh"], "工具與建置")
        self.assertEqual(fe["sections"][0]["items"], ["Frontend feature A", "Frontend feature B"])
        self.assertEqual(tl["sections"][0]["items"], ["Tooling feature C"])

        merged = log_utils.flatten_sections(parsed, prefix_scope=True)
        by_cat = {s["category"]: s["items"] for s in merged}
        self.assertEqual(
            by_cat["add"],
            ["[Frontend] Frontend feature A", "[Frontend] Frontend feature B", "[Tooling] Tooling feature C"],
        )
        self.assertEqual(
            by_cat["fix"],
            ["[Frontend] Frontend bugfix X", "[Tooling] Tooling bugfix Y", "[Tooling] Tooling bugfix Z"],
        )

    def test_3_u177_exact_counts(self):
        parsed = log_utils.parse_changelog_markdown(SCOPED_U177_MD)
        self.assertEqual(parsed["mode"], "scoped")
        self.assertEqual(len(parsed["scopes"]), 2)
        self.assertEqual(parsed["section_count"], 10)
        self.assertEqual(parsed["total_items"], 41)
        self.assertEqual(parsed["scopes"][0]["item_count"], 20)
        self.assertEqual(parsed["scopes"][1]["item_count"], 21)

    def test_4_code_fence_guard_backtick_and_tilde(self):
        md_flat_with_fences = """\
## add
1. Added markdown snippet docs:
```markdown
## Fake Scope A
### add
1. Not a real item
## Fake Scope B
### fix
1. Not a real item either
```
~~~markdown
## Fake Scope C
### remove
1. Still fenced
~~~
2. Second real item.

## fix
1. Fixed fence closing detection.
"""
        parsed = log_utils.parse_changelog_markdown(md_flat_with_fences)
        self.assertEqual(parsed["mode"], "flat")
        self.assertEqual(len(parsed["sections"]), 2)
        self.assertEqual(parsed["total_items"], 3)

        # Scoped log with headings inside code fences must not create phantom scopes/items
        md_scoped_with_fences = """\
## Frontend (Site & UX)

### add
1. Added preview card.
```md
## Phantom Scope
### phantom
1. Fake item
```

## Tooling & Build Pipeline

### fix
1. Fixed parser.
~~~text
### phantom-tilde
- Fake bullet
~~~
"""
        p2 = log_utils.parse_changelog_markdown(md_scoped_with_fences)
        self.assertEqual(p2["mode"], "scoped")
        self.assertEqual(len(p2["scopes"]), 2)
        self.assertEqual(p2["section_count"], 2)
        self.assertEqual(p2["total_items"], 2)

    def test_5_preamble_preservation_and_h1_header(self):
        md = """\
# [FEATURE] Major cross-stack update

This release upgrades both the public frontend and local build pipeline.

## Frontend (Site & UX)

### change/update
1. Tuned modal transition curves.

## Docs

### Add
1. Documented scoped syntax.
"""
        parsed = log_utils.parse_changelog_markdown(md)
        self.assertEqual(parsed["mode"], "scoped")
        self.assertIn("This release upgrades both the public frontend", parsed["preamble"])
        # Category normalization: case-insensitive + slash spacing
        self.assertEqual(parsed["scopes"][0]["sections"][0]["category"], "change / update")
        self.assertEqual(parsed["scopes"][1]["sections"][0]["category"], "add")
        self.assertEqual(parsed["scopes"][1]["label_zh"], "文件")

    def test_edge_cases_stay_flat(self):
        # Single ## even with ###
        single_h2 = "## Frontend (Site & UX)\n\n### add\n1. Item\n"
        self.assertEqual(log_utils.parse_changelog_markdown(single_h2)["mode"], "flat")

        # Mixed: one ## with ###, another ## notice without ###
        mixed = "## Frontend (Site & UX)\n\n### add\n1. Item\n\n## notice\n1. Breaking note\n"
        self.assertEqual(log_utils.parse_changelog_markdown(mixed)["mode"], "flat")

        # Legacy archived # add / # fix
        legacy = "# add\n1. Legacy item\n\n# fix\n1. Legacy fix\n"
        self.assertEqual(log_utils.parse_changelog_markdown(legacy)["mode"], "flat")


class TestLogReleaseAssembly(unittest.TestCase):
    def test_assemble_release_body_prepends_h1_and_dedups(self):
        assembled = log_utils.assemble_release_body(
            SCOPED_U177_MD,
            status="feature",
            summary="Frontend Anti-Jitter & Shared Library Sync",
        )
        self.assertTrue(assembled.startswith("# [FEATURE] Frontend Anti-Jitter & Shared Library Sync\n\n## Frontend (Site & UX)"))
        # Must remain scoped after H1 assembly!
        self.assertTrue(log_utils.is_scoped_log(assembled))

        # Re-assembling must NOT duplicate top heading
        again = log_utils.assemble_release_body(
            assembled,
            status="FEATURE",
            summary="Frontend Anti-Jitter & Shared Library Sync",
        )
        self.assertEqual(again.count("[FEATURE]"), 1)

    def test_log_release_cli_writes_h1_body_and_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp) / "logs" / "U1.7" / "U1.7.7"
            log_dir.mkdir(parents=True)
            (log_dir / "detail.json").write_text(
                json.dumps({
                    "version": "U1.7.7",
                    "status": "FEATURE",
                    "date": "2026-12-07",
                    "description": "中文摘要",
                    "discord_description": "English Release Summary",
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (log_dir / "update.md").write_text(SCOPED_U177_MD, encoding="utf-8")
            body_out = Path(tmp) / "release-notes.md"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "log_release.py"),
                    "--logs-dir", str(Path(tmp) / "logs"),
                    "--tag-prefix", "U",
                    "--body-out", str(body_out),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            out = json.loads(proc.stdout.strip())
            self.assertEqual(out["tag"], "U1.7.7")
            self.assertEqual(out["title"], "U1.7.7")
            self.assertEqual(out["mode"], "scoped")
            written = body_out.read_text(encoding="utf-8")
            self.assertTrue(written.startswith("# [FEATURE] English Release Summary\n\n## Frontend (Site & UX)\n"))
            self.assertIn("### change / update", written)
            self.assertTrue(log_utils.is_scoped_log(written))

    def test_embed_studio_load_local_log_uses_h1_for_scoped_compat(self):
        import embed_studio
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp) / "logs" / "U1.7" / "U1.7.7"
            log_dir.mkdir(parents=True)
            (log_dir / "detail.json").write_text(
                json.dumps({
                    "version": "U1.7.7",
                    "status": "FEATURE",
                    "date": "2026-12-07",
                    "description": "中文摘要",
                    "discord_description": "Scoped release summary",
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (log_dir / "update.md").write_text(SCOPED_U177_MD, encoding="utf-8")
            captured = {}
            orig_send = embed_studio.tool_runtime.send_json
            try:
                embed_studio.tool_runtime.send_json = lambda h, payload, status=200: captured.update({"payload": payload, "status": status})
                embed_studio._ep_load_local_log(None, {"target_dir": tmp, "version": "U1.7.7"})
            finally:
                embed_studio.tool_runtime.send_json = orig_send
            self.assertEqual(captured.get("status"), 200)
            rel = captured["payload"]["release"]
            self.assertTrue(rel["body"].startswith("# [FEATURE] Scoped release summary\n\n## Frontend"))
            self.assertTrue(log_utils.is_scoped_log(rel["body"]))


class TestDiscordScopedEmbedAndLimits(unittest.TestCase):
    def test_6_scope_fields_and_flat_merge_and_12kb_limit_guard(self):
        # Mode 1: scope_fields stats match U1.7.7 (20 + 21)
        payload = discord_release.build_payload(
            {"tag_name": "U1.7.7", "name": "U1.7.7", "body": SCOPED_U177_MD},
            "AZUSTOCK/site",
            site_url="https://azustock.com",
            detail={"status": "FEATURE", "description": "中文", "discord_description": "Cross-stack upgrade"},
        )
        embed = payload["embeds"][0]
        self.assertEqual(embed["color"], 0x10B981)
        self.assertIn("[FEATURE] Cross-stack upgrade", embed["description"])
        self.assertEqual(len(embed["fields"]), 2)
        self.assertEqual(embed["fields"][0]["name"], "Frontend (20)")
        self.assertEqual(embed["fields"][0]["value"], "refactor 4 · add 2 · update 6 · fix 7 · remove 1")
        self.assertEqual(embed["fields"][1]["name"], "Tooling & Build Pipeline (21)")
        self.assertEqual(embed["fields"][1]["value"], "refactor 4 · add 4 · update 6 · fix 5 · remove 2")

        # Mode 2: flat_merge accumulates duplicate categories with [Scope] prefix
        cfg_merge = discord_release.normalize_config({"layout": {"scoped_mode": "flat_merge", "max_bullets": 6}})
        p_merge = discord_release.build_payload(
            {"tag_name": "U1.7.7", "name": "U1.7.7", "body": f"# [FEATURE] Cross-stack\n\n{SCOPED_U177_MD}"},
            "AZUSTOCK/site",
            config=cfg_merge,
        )
        m_fields = p_merge["embeds"][0]["fields"]
        self.assertEqual([f["name"] for f in m_fields], [
            "refactor (8)", "add (6)", "change / update (12)", "fix (12)", "remove (3)",
        ])
        self.assertIn("[Frontend]", m_fields[1]["value"])
        self.assertIn("[Tooling]", m_fields[1]["value"])

        # Mode 3: off omits fields
        cfg_off = discord_release.normalize_config({"layout": {"scoped_mode": "off"}})
        p_off = discord_release.build_payload(
            {"tag_name": "U1.7.7", "name": "U1.7.7", "body": f"# [FEATURE] Cross-stack\n\n{SCOPED_U177_MD}"},
            "AZUSTOCK/site",
            config=cfg_off,
        )
        self.assertNotIn("fields", p_off["embeds"][0])

        # Stress test: 30 huge scopes (> 18KB markdown) + bullets enabled -> strict Discord limits
        huge_parts = ["# [MAJOR] Massive 30-scope stress release", ""]
        for sc in range(1, 31):
            huge_parts.append(f"## Scope Area {sc} (Extended Description {'X' * 40})")
            huge_parts.append("")
            huge_parts.append("### add")
            for it in range(1, 12):
                huge_parts.append(f"{it}. Added ultra-detailed capability {sc}.{it}: " + ("abcdefghij " * 18))
            huge_parts.append("")
        huge_md = "\n".join(huge_parts)
        self.assertGreater(len(huge_md.encode("utf-8")), 12 * 1024)

        for smode in ("scope_fields", "flat_merge"):
            cfg = discord_release.normalize_config({
                "layout": {"scoped_mode": smode, "include_bullets": True, "max_bullets": 20},
            })
            res = discord_release.build_payload(
                {"tag_name": "U2.0.0", "name": "U2.0.0", "body": huge_md},
                "AZUSTOCK/site",
                site_url="https://azustock.com",
                config=cfg,
            )
            emb = res["embeds"][0]
            fields = emb.get("fields") or []
            self.assertLessEqual(len(fields), 25, f"{smode}: fields exceeded 25")
            for f in fields:
                self.assertLessEqual(discord_release.units(f["name"]), 256)
                self.assertLessEqual(discord_release.units(f["value"]), 1024)
            self.assertLessEqual(discord_release.units(emb["description"]), 4096)
            self.assertLessEqual(discord_release.embed_total_units(emb), 6000, f"{smode}: total UTF-16 exceeded 6000")

    def test_repo_override_scoped_mode_validation(self):
        cfg = discord_release.normalize_config({
            "layout": {"scoped_mode": "invalid_value"},
            "repo_overrides": {
                "AZUSTOCK/site": {"layout": {"scoped_mode": "flat_merge"}},
                "AZUSTOCK/bad": {"layout": {"scoped_mode": "nope"}},
            },
        })
        self.assertEqual(cfg["layout"]["scoped_mode"], "scope_fields")
        self.assertEqual(discord_release.resolve_config_for_repo(cfg, "AZUSTOCK/site")["layout"]["scoped_mode"], "flat_merge")
        self.assertEqual(discord_release.resolve_config_for_repo(cfg, "AZUSTOCK/bad")["layout"]["scoped_mode"], "scope_fields")

    def test_audit_regressions_limits_repo_override_templates_and_studio_helpers(self):
        # B5: no raw invisible U+200B character in discord_release.py source
        dr_src = (SCRIPTS_DIR / "discord_release.py").read_text(encoding="utf-8")
        self.assertNotIn("\u200b", dr_src)

        # X1: discord_release reuses log_utils.iter_unmasked_lines
        self.assertIs(discord_release.iter_unmasked_lines, log_utils.iter_unmasked_lines)

        # B6: overflow "More changes" link must survive 6000 UTF-16 trim intact and honor site_url
        huge_parts = ["# [MAJOR] Overflow link test", ""]
        for sc in range(1, 30):
            huge_parts.extend([f"## Scope {sc}", "", "### add"])
            for it in range(1, 10):
                huge_parts.append(f"{it}. Item {sc}.{it} " + ("longtext " * 20))
            huge_parts.append("")
        cfg = discord_release.normalize_config({"layout": {"scoped_mode": "scope_fields", "include_bullets": True, "max_bullets": 10}})
        res = discord_release.build_payload(
            {"tag_name": "U3.0.0", "name": "U3.0.0", "body": "\n".join(huge_parts)},
            "AZUSTOCK/site",
            site_url="https://azustock.com",
            config=cfg,
        )
        emb = res["embeds"][0]
        self.assertLessEqual(discord_release.embed_total_units(emb), 6000)
        more_flds = [f for f in (emb.get("fields") or []) if f["name"] == "More changes"]
        if more_flds:
            self.assertIn("[View full release notes](https://azustock.com/?v=U3.0.0)", more_flds[0]["value"])

        # B4: embed_studio._ep_preview reports effective repo_override description_limit
        import embed_studio
        captured = {}
        orig_send = embed_studio.tool_runtime.send_json
        try:
            embed_studio.tool_runtime.send_json = lambda h, payload, status=200: captured.update({"payload": payload, "status": status})
            embed_studio._ep_preview(None, {
                "config": {
                    "description_limit": 4000,
                    "repo_overrides": {"AZUSTOCK/custom": {"description_limit": 1200}},
                },
                "sample": {
                    "repo": "AZUSTOCK/custom",
                    "tag": "U1.7.7",
                    "body": SCOPED_U177_MD,
                    "detail": {"status": "FEATURE", "discord_description": "[WIP-ish] note"},
                },
            })
        finally:
            embed_studio.tool_runtime.send_json = orig_send
        self.assertEqual(captured.get("status"), 200)
        self.assertEqual(captured["payload"]["meta"]["description_limit"], 1200)
        self.assertEqual(captured["payload"]["meta"]["status"], "FEATURE")

        # X6: load_log_templates loads single source of truth from logs/_template/
        tpls = log_utils.load_log_templates(ROOT, logs_dir="changelog", prefix="U")
        self.assertIn("## refactor", tpls["update.md"])
        self.assertIn("changelog/", tpls["LOG_CONVENTION.md"])
        self.assertIn("UX.Y.Z", tpls["LOG_CONVENTION.md"])


class TestStudioRoundTrip(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is required for Studio JS round-trip test")
    def test_7_studio_parse_serialize_round_trip(self):
        studio_html = _read_html_bundle((ROOT / "scripts" / "version_log_studio" / "studio.html"))
        # Extract helper functions directly from studio.html so we test the real shipped code
        m_fence = re.search(r"function _matchFenceLine\(line\).*?function mapScopeTabLabel\(title\)\s*\{.*?\n\}", studio_html, re.S)
        m_norm = re.search(r"function normalizeLogCategory\(heading\)\s*\{.*?\n\}", studio_html, re.S)
        m_core = re.search(r"function _parseSectionBlocks\(sLines\).*?function applyMdFromBlocks\(", studio_html, re.S)
        m_keys = re.search(r"function _scopeCollapseKey\(scopes, spIdx\).*?function insertOrFocusCanonicalSection\(", studio_html, re.S)
        self.assertIsNotNone(m_keys)
        keys_js = m_keys.group(0).rsplit("function insertOrFocusCanonicalSection(", 1)[0]
        self.assertIsNotNone(m_fence)
        self.assertIsNotNone(m_norm)
        self.assertIsNotNone(m_core)
        core_js = m_core.group(0).rsplit("function applyMdFromBlocks(", 1)[0]

        runner = f"""
{m_fence.group(0)}
{m_norm.group(0)}
{core_js}
{keys_js}

const scopedSample = {json.dumps(SCOPED_U177_MD)};
const flatSample = {json.dumps(FLAT_U176_MD)};
const fencedSample = `Intro paragraph before tabs.\\n\\n## Frontend (Site & UX)\\n\\n### add\\n1. First item\\n\\`\\`\\`md\\n## Not a scope\\n### not a sub\\n\\`\\`\\`\\n\\n## Tooling & Build Pipeline\\n\\n### add\\n1. Tool item\\n~~~bash\\n## Also fenced\\n~~~\\n`;
const mixedSample = `## Frontend (Site & UX)\\n\\n### add\\n1. Kept raw heading\\n\\n## notice\\n1. Plain notice\\n`;

const dScoped = parseLogMdToDoc(scopedSample);
const rtScoped = serializeLogDocToMd(dScoped);
const dScoped2 = parseLogMdToDoc(rtScoped);

const dFlat = parseLogMdToDoc(flatSample);
const rtFlat = serializeLogDocToMd(dFlat);

const dFenced = parseLogMdToDoc(fencedSample);
const rtFenced = serializeLogDocToMd(dFenced);

const dMixed = parseLogMdToDoc(mixedSample);
const rtMixed = serializeLogDocToMd(dMixed);

console.log(JSON.stringify({{
  scopedMode: dScoped.mode,
  scopedScopes: dScoped.scopes.length,
  scopedH3: dScoped.scopes.reduce((a, s) => a + s.sections.length, 0),
  scopedItems: dScoped.scopes.reduce((a, s) => a + s.sections.reduce((b, c) => b + c.blocks.length, 0), 0),
  scopedExact: rtScoped === scopedSample,
  scopedIdempotent: serializeLogDocToMd(dScoped2) === rtScoped,
  flatMode: dFlat.mode,
  flatExact: rtFlat === flatSample,
  fencedMode: dFenced.mode,
  fencedPreamble: dFenced.preamble,
  fencedScopes: dFenced.scopes.length,
  fencedHasTilde: rtFenced.includes('~~~bash'),
  mixedMode: dMixed.mode,
  mixedKeepsH3: rtMixed.includes('### add'),
  rawJumpScope2: (() => {{
    const h = _findHeadingOffsetInRawMd(fencedSample, 'add', {{ isScoped: true, scopeIdx: 1 }});
    return h ? fencedSample.slice(h.start, h.end) + '@' + h.start : null;
  }})(),
  rawJumpScope1: (() => {{
    const h = _findHeadingOffsetInRawMd(fencedSample, 'add', {{ isScoped: true, scopeIdx: 0 }});
    return h ? h.start : -1;
  }})(),
  blankScopeSafe: serializeLogDocToMd({{ mode: 'scoped', preamble: '', scopes: [{{ heading: '   ', preamble: '', sections: [{{ heading: 'add', listStyle: 'ordered', blocks: [] }}] }}, {{ heading: 'B', preamble: '', sections: [{{ heading: 'fix', listStyle: 'ordered', blocks: [] }}] }}] }}).includes('## Untitled Scope'),
  tabLabels: [
    mapScopeTabLabel('Frontend (Site & UX)'),
    mapScopeTabLabel('Tooling & Build Pipeline'),
    mapScopeTabLabel('Docs (API)'),
    mapScopeTabLabel('Mobile App (iOS)')
  ]
}}));
"""
        proc = subprocess.run(["node", "-e", runner], capture_output=True, text=True, encoding="utf-8", check=True)
        res = json.loads(proc.stdout.strip())
        self.assertEqual(res["scopedMode"], "scoped")
        self.assertEqual(res["scopedScopes"], 2)
        self.assertEqual(res["scopedH3"], 10)
        self.assertEqual(res["scopedItems"], 41)
        self.assertTrue(res["scopedExact"], "Scoped U1.7.7 did not round-trip verbatim")
        self.assertTrue(res["scopedIdempotent"])
        self.assertEqual(res["flatMode"], "flat")
        self.assertTrue(res["flatExact"], "Flat U1.7.6 did not round-trip verbatim")
        self.assertEqual(res["fencedMode"], "scoped")
        self.assertEqual(res["fencedPreamble"], "Intro paragraph before tabs.")
        self.assertEqual(res["fencedScopes"], 2)
        self.assertTrue(res["fencedHasTilde"])
        self.assertEqual(res["mixedMode"], "flat")
        self.assertTrue(res["mixedKeepsH3"])
        self.assertEqual(res["tabLabels"], ["前端", "工具與建置", "文件", "Mobile App"])
        self.assertTrue(res["rawJumpScope2"].startswith("### add@"))
        self.assertGreater(int(res["rawJumpScope2"].split("@")[1]), res["rawJumpScope1"])
        self.assertTrue(res["blankScopeSafe"])

    @unittest.skipUnless(shutil.which("node"), "node is required for Studio keyboard test")
    def test_studio_keyboard_undo_redo_and_shortcut_guards(self):
        studio_html = _read_html_bundle((ROOT / "scripts" / "version_log_studio" / "studio.html"))
        shared_js = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        diff_js = (ROOT / "tools" / "diff_ui.js").read_text(encoding="utf-8")

        # K3 & K4: Ctrl+B / Ctrl+K require !e.shiftKey && !e.altKey and IME guard
        self.assertIn("if (global.azuIsComposing(e)) return;", shared_js)
        self.assertIn("e.isComposing || e.keyCode === 229", shared_js)
        self.assertIn("mod && !e.shiftKey && !e.altKey && (e.key === 'b' || e.key === 'B')", shared_js)
        self.assertIn("mod && !e.shiftKey && !e.altKey && (e.key === 'k' || e.key === 'K')", shared_js)
        self.assertIn("e.key === 'Tab' && !mod && !e.altKey", shared_js)

        # K6: diff_ui.js bindCtrlS ignores Shift and IME
        self.assertIn("window.azuIsComposing(e)", diff_js)
        self.assertIn("!composing && (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey", diff_js)

        # K5: Enter handlers guard IME via _isPlainEnter
        self.assertGreaterEqual(studio_html.count("_isPlainEnter(e)"), 4)

        # K2 & K7: unified document Ctrl+Z handler & Backslash code fallback
        self.assertIn("isRawEditor || isBlockField || !inText", studio_html)
        self.assertIn("e.code === 'Backslash'", studio_html)

        # K1: live runtime check of edHistory debounce flush & no phantom timer overwrite
        m_hist = re.search(r"const edHistory = .*?function _matchFenceLine\(", studio_html, re.S)
        self.assertIsNotNone(m_hist)
        hist_js = m_hist.group(0).rsplit("// === Markdown renderer", 1)[0]
        runner = f"""
let pendingTimer = null;
const setTimeout = (fn, ms) => {{ pendingTimer = fn; return 1; }};
const clearTimeout = (id) => {{ if (id) pendingTimer = null; }};
const undoBtn = {{ disabled: true }};
const redoBtn = {{ disabled: true }};
const ta = {{
  value: '', selectionStart: 0, selectionEnd: 0, scrollTop: 0,
  focus() {{}},
  _azuMdHl: {{ sync() {{}} }},
}};
const document = {{
  getElementById(id) {{
    if (id === 'log-editor') return ta;
    if (id === 'undo-btn') return undoBtn;
    if (id === 'redo-btn') return redoBtn;
    return null;
  }}
}};
const state = {{ edMode: 'raw' }};
let blockRenders = 0;
const renderLogBlocks = () => {{ blockRenders++; }};
const syncLogDirty = () => {{}};
const updateLivePreview = () => {{}};

{hist_js}

resetEditorHistory('v0');
ta.value = 'v0';
// Push step 1 immediately
ta.value = 'v1'; ta.selectionStart = 2; ta.selectionEnd = 2; ta.scrollTop = 120;
pushEditorSnapshot(true);
// Simulate typing 'v2' (within 350ms debounce — timer NOT fired yet!)
ta.value = 'v2'; ta.selectionStart = 2; ta.selectionEnd = 2; ta.scrollTop = 240;
pushEditorSnapshot(false);
const undoEnabledWhilePending = !undoBtn.disabled;
// Immediately press Ctrl+Z before 350ms expires!
applyEditorStep(-1);
const afterUndoVal = ta.value;
const afterUndoScroll = ta.scrollTop;
const timerCancelled = pendingTimer === null;
// Redo must bring back 'v2' (not lost!)
applyEditorStep(1);
const afterRedoVal = ta.value;
const afterRedoScroll = ta.scrollTop;
// Block view undo must re-render blocks
state.edMode = 'blocks';
applyEditorStep(-1);
const blockUndoVal = ta.value;

console.log(JSON.stringify({{
  undoEnabledWhilePending,
  afterUndoVal,
  afterUndoScroll,
  timerCancelled,
  afterRedoVal,
  afterRedoScroll,
  blockUndoVal,
  blockRenders,
}}));
"""
        proc = subprocess.run(["node", "-e", runner], capture_output=True, text=True, encoding="utf-8", check=True)
        r = json.loads(proc.stdout.strip())
        self.assertTrue(r["undoEnabledWhilePending"])
        self.assertEqual(r["afterUndoVal"], "v1")
        self.assertEqual(r["afterUndoScroll"], 120)
        self.assertTrue(r["timerCancelled"])
        self.assertEqual(r["afterRedoVal"], "v2")
        self.assertEqual(r["afterRedoScroll"], 240)
        self.assertEqual(r["blockUndoVal"], "v1")
        self.assertEqual(r["blockRenders"], 1)


if __name__ == "__main__":
    unittest.main()
