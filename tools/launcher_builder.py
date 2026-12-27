"""Windows Native Launcher Builder & PWA Custom Protocol Bridge (pure stdlib).

Builds lightweight (~10 KB) native WinExe launchers via Windows built-in .NET csc.exe,
registers/dispatches the custom `azu://` URL protocol for PWA-to-local launching,
unblocks Mark-of-the-Web (Zone.Identifier) flags on scripts, and creates .lnk shortcuts.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
LAUNCHER_HTML = TOOLS_DIR / "launcher_builder.html"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from . import paths as _azu_paths  # noqa: E402
except ImportError:
    from tools import paths as _azu_paths  # noqa: E402
from tools import tool_runtime  # noqa: E402

BUILTIN_PRESETS: dict[str, dict] = {
    "hub": {
        "name": "AzuHub",
        "title": "Project Hub",
        "script": "tools/project_hub.py",
        "args": [],
        "hide_console": True,
    },
    "wizard": {
        "name": "AzuWizard",
        "title": "Workflow Setup Wizard",
        "script": "tools/init_workflow.py",
        "args": [],
        "hide_console": True,
    },
    "studio": {
        "name": "AzuVersionLog",
        "title": "Version Log Studio",
        "script": "scripts/version_log_studio/studio_server.py",
        "args": [],
        "hide_console": True,
    },
    "embed-studio": {
        "name": "AzuEmbedStudio",
        "title": "Discord Embed Studio",
        "script": "tools/embed_studio.py",
        "args": [],
        "hide_console": True,
    },
    "svg-studio": {
        "name": "AzuSvgStudio",
        "title": "SVG Icon Studio",
        "script": "tools/svg_studio.py",
        "args": [],
        "hide_console": True,
    },
    "seo-inspector": {
        "name": "AzuSeoInspector",
        "title": "Meta / OG & SEO Inspector",
        "script": "tools/seo_inspector.py",
        "args": [],
        "hide_console": True,
    },
    "seo-studio": {
        "name": "AzuSeoStudio",
        "title": "SEO & Sitemap Studio",
        "script": "tools/seo_studio.py",
        "args": [],
        "hide_console": True,
    },
    "dep-auditor": {
        "name": "AzuDepAuditor",
        "title": "Workflow & Dependency Auditor",
        "script": "tools/dep_auditor.py",
        "args": [],
        "hide_console": True,
    },
    "link-checker": {
        "name": "AzuLinkChecker",
        "title": "External Link Checker",
        "script": "tools/link_checker.py",
        "args": ["--serve"],
        "hide_console": True,
    },
    "launcher": {
        "name": "AzuLauncherBuilder",
        "title": "Windows Launcher & PWA Bridge",
        "script": "tools/launcher_builder.py",
        "args": [],
        "hide_console": True,
    },
    "git-workbench": {
        "name": "AzuGitWorkbench",
        "title": "Git Workbench",
        "script": "tools/git_workbench.py",
        "args": [],
        "hide_console": True,
    },
    "repo-docs-studio": {
        "name": "AzuRepoDocsStudio",
        "title": "Repo Docs Studio (README & LICENSE)",
        "script": "tools/repo_docs_studio.py",
        "args": [],
        "hide_console": True,
    },
    "release-bundle": {
        "name": "AzuReleaseBundle",
        "title": "Release Bundle Studio",
        "script": "tools/release_bundle.py",
        "args": [],
        "hide_console": True,
    },
}

_PRESET_MODULES: dict[str, tuple[str, str]] = {
    "hub": ("tools.project_hub", "azu hub"),
    "wizard": ("tools.init_workflow", "azu init"),
    "studio": ("scripts.version_log_studio.studio_server", "python -m azu_workflows.scripts.version_log_studio.studio_server"),
    "embed-studio": ("tools.embed_studio", "python -m azu_workflows.tools.embed_studio"),
    "svg-studio": ("tools.svg_studio", "python -m azu_workflows.tools.svg_studio"),
    "seo-inspector": ("tools.seo_inspector", "python -m azu_workflows.tools.seo_inspector"),
    "seo-studio": ("tools.seo_studio", "python -m azu_workflows.tools.seo_studio"),
    "dep-auditor": ("tools.dep_auditor", "python -m azu_workflows.tools.dep_auditor"),
    "link-checker": ("tools.link_checker", "python -m azu_workflows.tools.link_checker --serve"),
    "launcher": ("tools.launcher_builder", "python -m azu_workflows.tools.launcher_builder"),
    "git-workbench": ("tools.git_workbench", "azu git"),
    "repo-docs-studio": ("tools.repo_docs_studio", "azu docs"),
    "release-bundle": ("tools.release_bundle", "python -m azu_workflows.tools.release_bundle"),
}


def _resolve_preset_command(tool_id: str, preset: dict) -> tuple[list[str], str]:
    """Return (command_argv, resolved_target) supporting both repo checkouts and PyPI installs."""
    args = list(preset.get("args") or [])
    mod_rel = _PRESET_MODULES.get(tool_id, ("", ""))[0]
    if _azu_paths._is_installed_package(REPO_ROOT) and mod_rel:
        mod_full = _azu_paths.resolve_module_name(mod_rel)
        return [_find_pythonw(), "-m", mod_full, *args], mod_full
    script_path = (REPO_ROOT / preset["script"]).resolve()
    if script_path.is_file():
        return [_find_pythonw(), str(script_path), *args], str(script_path)
    if mod_rel:
        mod_full = _azu_paths.resolve_module_name(mod_rel)
        return [_find_pythonw(), "-m", mod_full, *args], mod_full
    return [], str(script_path)


_UNBLOCK_EXTS = frozenset({".bat", ".cmd", ".ps1", ".py", ".pyw", ".exe", ".vbs"})
_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]{1,24}$")
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _find_pythonw() -> str:
    exe = Path(sys.executable)
    if sys.platform == "win32":
        cand = exe.with_name("pythonw.exe")
        if cand.is_file():
            return str(cand)
        found = shutil.which("pythonw.exe")
        if found:
            return found
    return str(exe)


def find_csc_compiler() -> str:
    """Locate Windows built-in .NET Framework csc.exe (zero external installs)."""
    if sys.platform != "win32":
        return ""
    win_dir = Path(os.environ.get("WINDIR") or r"C:\Windows")
    candidates = [
        win_dir / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe",
        win_dir / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return shutil.which("csc.exe") or ""


def _read_protocol_registry(scheme: str = "azu") -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, ""
    try:
        import winreg  # type: ignore

        key_path = rf"Software\Classes\{scheme}\shell\open\command"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            val, _ = winreg.QueryValueEx(k, "")
            return True, str(val or "")
    except OSError:
        return False, ""


def scan_zone_identifiers(target_dir: str | Path) -> list[str]:
    """Return relative paths of scripts carrying Windows Mark-of-the-Web Zone.Identifier ADS."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir() or sys.platform != "win32":
        return []
    blocked: list[str] = []
    for fp in tool_runtime.iter_repo_files(root, exts=_UNBLOCK_EXTS, max_files=2000):
        ads_path = f"{fp}:Zone.Identifier"
        try:
            if os.path.exists(ads_path):
                blocked.append(fp.relative_to(root).as_posix())
        except OSError:
            continue
    return blocked


def unblock_repo_files(target_dir: str | Path) -> dict:
    """Remove Zone.Identifier Mark-of-the-Web streams via PowerShell Unblock-File."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    if sys.platform != "win32":
        return {
            "ok": True,
            "platform": sys.platform,
            "unblocked_count": 0,
            "files": [],
            "note": "Zone.Identifier unblock is only required on Windows.",
        }
    targets = [root / rel for rel in scan_zone_identifiers(root)]
    if not targets:
        return {"ok": True, "platform": "win32", "unblocked_count": 0, "files": []}
    ps_script = (
        "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
        "while (($line = [Console]::In.ReadLine()) -ne $null) { "
        "  $p = $line.Trim(); if (-not $p) { continue }; "
        "  if (Test-Path -LiteralPath $p -PathType Leaf) { Unblock-File -LiteralPath $p -ErrorAction SilentlyContinue } "
        "}"
    )
    payload = "\n".join(str(p) for p in targets) + "\n"
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            input=payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except OSError as exc:
        return {"ok": False, "error": f"PowerShell execution failed: {exc}"}
    remaining = set(scan_zone_identifiers(root))
    cleared = [p.relative_to(root).as_posix() for p in targets if p.relative_to(root).as_posix() not in remaining]
    return {
        "ok": proc.returncode == 0 or bool(cleared),
        "platform": "win32",
        "unblocked_count": len(cleared),
        "remaining_count": len(remaining),
        "files": cleared,
        "stderr": (proc.stderr or "").strip(),
    }


def _cs_escape(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "")
        .replace("\n", "\\n")
    )


def generate_launcher_cs(
    *,
    target_path: str,
    mode: str = "auto",
    extra_args: str = "",
    working_dir: str = "",
    hide_console: bool = True,
    python_exe: str = "",
) -> dict:
    """Generate minimal zero-dependency C# source for a native Windows launcher stub."""
    tgt = str(target_path or "").strip()
    if not tgt:
        return {"ok": False, "error": "Target script or command path is required."}
    ext = Path(tgt).suffix.lower()
    resolved_mode = mode if mode in ("bat", "python", "command") else (
        "bat" if ext in (".bat", ".cmd") else ("python" if ext in (".py", ".pyw") else "command")
    )
    py_bin = str(python_exe or "").strip() or ("pythonw.exe" if hide_console else "python.exe")
    wd = str(working_dir or "").strip() or str(Path(tgt).parent)

    if resolved_mode == "bat":
        exe_expr = "cmd.exe"
        arg_prefix = f'/c ""{tgt}""' + (f" {extra_args.strip()}" if extra_args.strip() else "")
    elif resolved_mode == "python":
        exe_expr = py_bin
        arg_prefix = f'"{tgt}"' + (f" {extra_args.strip()}" if extra_args.strip() else "")
    else:
        exe_expr = tgt
        arg_prefix = extra_args.strip()

    cs_code = f"""using System;
using System.Diagnostics;
using System.IO;
using System.Text;

internal static class AzuLauncherStub
{{
    private const string TargetExe = "{_cs_escape(exe_expr)}";
    private const string BaseArgs = "{_cs_escape(arg_prefix)}";
    private const string WorkDir = "{_cs_escape(wd)}";
    private const bool HideConsole = {"true" if hide_console else "false"};

    [STAThread]
    private static int Main(string[] args)
    {{
        try
        {{
            var sb = new StringBuilder(BaseArgs);
            foreach (var a in args)
            {{
                if (sb.Length > 0) sb.Append(' ');
                sb.Append('"').Append(a.Replace("\\"", "\\\\\\"")).Append('"');
            }}
            var psi = new ProcessStartInfo();
            psi.FileName = TargetExe;
            psi.Arguments = sb.ToString();
            psi.UseShellExecute = false;
            psi.CreateNoWindow = HideConsole;
            psi.WindowStyle = HideConsole ? ProcessWindowStyle.Hidden : ProcessWindowStyle.Normal;
            if (!string.IsNullOrEmpty(WorkDir) && Directory.Exists(WorkDir))
            {{
                psi.WorkingDirectory = WorkDir;
            }}
            Process.Start(psi);
            return 0;
        }}
        catch (Exception ex)
        {{
            Console.Error.WriteLine("Launcher error: " + ex.Message);
            return 1;
        }}
    }}
}}
"""
    return {
        "ok": True,
        "mode": resolved_mode,
        "exe_expr": exe_expr,
        "arg_prefix": arg_prefix,
        "working_dir": wd,
        "hide_console": bool(hide_console),
        "cs_source": cs_code,
    }


def build_native_exe(
    *,
    output_dir: str | Path,
    app_name: str,
    target_path: str,
    mode: str = "auto",
    extra_args: str = "",
    working_dir: str = "",
    icon_path: str = "",
    hide_console: bool = True,
    python_exe: str = "",
    keep_source: bool = False,
) -> dict:
    """Compile a native Windows .exe launcher using built-in .NET csc.exe (or export .cs build kit)."""
    clean_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(app_name or "").strip()).strip("._")
    if not clean_name or not _SAFE_NAME_RE.match(clean_name):
        return {"ok": False, "error": "Invalid application name (use letters, digits, _, -, .)."}
    if clean_name.lower().endswith(".exe"):
        clean_name = clean_name[:-4]

    gen = generate_launcher_cs(
        target_path=target_path,
        mode=mode,
        extra_args=extra_args,
        working_dir=working_dir,
        hide_console=hide_console,
        python_exe=python_exe,
    )
    if not gen.get("ok"):
        return gen

    out_dir = Path(output_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cs_file = out_dir / f"{clean_name}.cs"
    exe_file = out_dir / f"{clean_name}.exe"
    cs_file.write_text(gen["cs_source"], encoding="utf-8")

    csc = find_csc_compiler()
    target_flag = "/target:winexe" if hide_console else "/target:exe"
    cmd_args = [target_flag, "/optimize+", "/nologo", f"/out:{exe_file}"]
    ico = str(icon_path or "").strip()
    if ico and Path(ico).expanduser().is_file() and ico.lower().endswith(".ico"):
        cmd_args.append(f"/win32icon:{Path(ico).expanduser().resolve()}")
    cmd_args.append(str(cs_file))

    compile_cmd_str = (
        f'"%WINDIR%\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe" '
        f'{target_flag} /optimize+ /nologo "/out:{exe_file.name}" "{cs_file.name}"'
    )

    if not csc:
        build_bat = out_dir / f"compile_{clean_name}.cmd"
        build_bat.write_text(f"@echo off\r\n{compile_cmd_str}\r\n", encoding="utf-8")
        return {
            "ok": True,
            "compiled": False,
            "cs_path": str(cs_file),
            "compile_script": str(build_bat),
            "compile_command": compile_cmd_str,
            "note": "csc.exe not available on this OS; exported .cs source and compile script.",
        }

    try:
        proc = subprocess.run(
            [csc, *cmd_args],
            cwd=str(out_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except OSError as exc:
        return {"ok": False, "error": f"Failed to invoke csc.exe: {exc}"}

    if proc.returncode != 0 or not exe_file.is_file():
        return {
            "ok": False,
            "error": (proc.stderr or proc.stdout or "csc.exe compilation failed").strip(),
            "cs_path": str(cs_file),
        }

    if not keep_source:
        try:
            cs_file.unlink()
        except OSError:
            pass

    return {
        "ok": True,
        "compiled": True,
        "exe_path": str(exe_file),
        "size_bytes": exe_file.stat().st_size,
        "cs_path": str(cs_file) if keep_source else "",
        "compile_command": compile_cmd_str,
    }


def generate_protocol_reg(scheme: str = "azu") -> dict:
    """Generate HKCU Windows .reg content registering <scheme>:// to launcher_builder.py --dispatch."""
    sc = str(scheme or "azu").strip().lower()
    if not _SCHEME_RE.match(sc):
        return {"ok": False, "error": f"Invalid protocol scheme: {scheme}"}
    pyw = _find_pythonw()
    if _azu_paths._is_installed_package(REPO_ROOT):
        mod_full = _azu_paths.resolve_module_name("tools.launcher_builder")
        cmd_val = f'"{pyw}" -m {mod_full} --dispatch "%1"'
    else:
        script_path = str(Path(__file__).resolve())
        cmd_val = f'"{pyw}" "{script_path}" --dispatch "%1"'
    reg_cmd = cmd_val.replace("\\", "\\\\").replace('"', '\\"')
    reg_text = (
        "Windows Registry Editor Version 5.00\r\n\r\n"
        f"[HKEY_CURRENT_USER\\Software\\Classes\\{sc}]\r\n"
        f'@="URL:AzuWorkflows Protocol ({sc})"\r\n'
        '"URL Protocol"=""\r\n\r\n'
        f"[HKEY_CURRENT_USER\\Software\\Classes\\{sc}\\shell]\r\n\r\n"
        f"[HKEY_CURRENT_USER\\Software\\Classes\\{sc}\\shell\\open]\r\n\r\n"
        f"[HKEY_CURRENT_USER\\Software\\Classes\\{sc}\\shell\\open\\command]\r\n"
        f'@="{reg_cmd}"\r\n'
    )
    return {"ok": True, "scheme": sc, "command": cmd_val, "reg_content": reg_text}


def register_protocol(scheme: str = "azu") -> dict:
    """Register HKCU\\Software\\Classes\\<scheme> URL protocol (no admin required)."""
    reg_info = generate_protocol_reg(scheme)
    if not reg_info.get("ok"):
        return reg_info
    sc = reg_info["scheme"]
    if sys.platform != "win32":
        return {
            "ok": False,
            "error": "Direct registry write is only supported on Windows; download the .reg file instead.",
            "reg_content": reg_info["reg_content"],
        }
    try:
        import winreg  # type: ignore

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{sc}") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f"URL:AzuWorkflows Protocol ({sc})")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{sc}\shell\open\command") as ck:
            winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, reg_info["command"])
        return {"ok": True, "scheme": sc, "command": reg_info["command"]}
    except OSError as exc:
        return {"ok": False, "error": f"Registry write failed: {exc}"}


def unregister_protocol(scheme: str = "azu") -> dict:
    """Remove HKCU\\Software\\Classes\\<scheme> URL protocol."""
    sc = str(scheme or "azu").strip().lower()
    if not _SCHEME_RE.match(sc):
        return {"ok": False, "error": f"Invalid protocol scheme: {scheme}"}
    if sys.platform != "win32":
        return {"ok": False, "error": "Registry unregister is only supported on Windows."}
    try:
        import winreg  # type: ignore

        for sub in (
            rf"Software\Classes\{sc}\shell\open\command",
            rf"Software\Classes\{sc}\shell\open",
            rf"Software\Classes\{sc}\shell",
            rf"Software\Classes\{sc}",
        ):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            except FileNotFoundError:
                pass
        return {"ok": True, "scheme": sc}
    except OSError as exc:
        return {"ok": False, "error": f"Registry delete failed: {exc}"}


def parse_azu_protocol_url(raw_url: str) -> dict:
    """Safely parse azu://<tool>?repo=<path>&port=<n> against allowlisted BUILTIN_PRESETS."""
    parsed = urlsplit(str(raw_url or "").strip())
    tool_id = (parsed.netloc or parsed.path.lstrip("/")).strip().lower()
    if not tool_id:
        tool_id = "hub"
    preset = BUILTIN_PRESETS.get(tool_id)
    if not preset:
        return {"ok": False, "error": f"Unknown tool id in protocol URL: {tool_id}"}
    cmd, resolved_target = _resolve_preset_command(tool_id, preset)
    if not cmd:
        return {"ok": False, "error": f"Tool script not found: {resolved_target}"}

    qs = parse_qs(parsed.query)
    repo_val = str((qs.get("repo") or [""])[0]).strip()
    port_val = str((qs.get("port") or [""])[0]).strip()
    if repo_val:
        repo_path = Path(repo_val).expanduser().resolve()
        if repo_path.is_dir():
            if tool_id in ("svg-studio", "seo-inspector", "seo-studio", "dep-auditor", "launcher", "git-workbench", "release-bundle", "repo-docs-studio"):
                cmd.extend(["--root", str(repo_path)])
            elif tool_id == "link-checker":
                cmd.append(str(repo_path))
    if port_val.isdigit():
        pnum = int(port_val)
        if 1024 <= pnum <= 65535:
            cmd.extend(["--port", str(pnum)])
    return {
        "ok": True,
        "scheme": parsed.scheme or "azu",
        "tool_id": tool_id,
        "script": resolved_target,
        "cmd": cmd,
    }


def dispatch_protocol_url(raw_url: str, *, dry_run: bool = False) -> dict:
    """Launch an allowlisted azu-workflows tool from a custom protocol URL."""
    info = parse_azu_protocol_url(raw_url)
    if not info.get("ok") or dry_run:
        return info
    launch_cwd = _azu_paths.resolve_work_root() if _azu_paths._is_installed_package(REPO_ROOT) else REPO_ROOT
    kwargs: dict = {"cwd": str(launch_cwd)}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.Popen(info["cmd"], **kwargs)
        return {**info, "launched": True, "pid": proc.pid}
    except OSError as exc:
        return {"ok": False, "error": f"Failed to launch tool: {exc}"}


def create_windows_shortcut(
    *,
    shortcut_name: str,
    target_path: str,
    arguments: str = "",
    working_dir: str = "",
    icon_path: str = "",
    location: str = "desktop",
) -> dict:
    """Create a silent Windows .lnk shortcut on Desktop or Start Menu via PowerShell WScript.Shell."""
    clean_name = re.sub(r"[^A-Za-z0-9 _.-]+", "_", str(shortcut_name or "").strip()).strip(" .")
    if not clean_name:
        return {"ok": False, "error": "Shortcut name is required."}
    if sys.platform != "win32":
        return {"ok": False, "error": "Windows .lnk shortcut creation is only supported on Windows."}
    if location == "start_menu":
        base_dir = Path(os.environ.get("APPDATA") or Path.home()) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    else:
        base_dir = Path.home() / "Desktop"
    lnk_path = base_dir / f"{clean_name}.lnk"
    wd = str(working_dir or "").strip() or str(REPO_ROOT)
    payload = json.dumps({
        "lnk": str(lnk_path),
        "target": str(target_path),
        "args": str(arguments),
        "cwd": wd,
        "icon": str(icon_path or ""),
    }, ensure_ascii=False)
    ps_script = (
        "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
        "$cfg = [Console]::In.ReadToEnd() | ConvertFrom-Json; "
        "$ws = New-Object -ComObject WScript.Shell; "
        "$sc = $ws.CreateShortcut($cfg.lnk); "
        "$sc.TargetPath = $cfg.target; "
        "$sc.Arguments = $cfg.args; "
        "$sc.WorkingDirectory = $cfg.cwd; "
        "if ($cfg.icon -and (Test-Path -LiteralPath $cfg.icon)) { $sc.IconLocation = $cfg.icon }; "
        "$sc.WindowStyle = 7; "
        "$sc.Save();"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            input=payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except OSError as exc:
        return {"ok": False, "error": f"Failed to invoke PowerShell: {exc}"}
    if proc.returncode != 0 or not lnk_path.is_file():
        return {"ok": False, "error": (proc.stderr or proc.stdout or "Shortcut creation failed").strip()}
    return {"ok": True, "shortcut_path": str(lnk_path)}


def generate_pwa_bridge_snippet(scheme: str = "azu") -> str:
    """Return copy-pasteable HTML + JS bridge snippet for calling local tools from a PWA."""
    sc = str(scheme or "azu").strip().lower() or "azu"
    return (
        f"<!-- PWA -> Local AzuWorkflows Bridge ({sc}://) -->\n"
        f'<button type="button" onclick="launchAzuTool(\'hub\')">Open AzuHub</button>\n'
        f'<button type="button" onclick="launchAzuTool(\'studio\')">Open Version Log Studio</button>\n'
        "<script>\n"
        "function launchAzuTool(toolId, repoPath) {\n"
        f"  const q = repoPath ? ('?repo=' + encodeURIComponent(repoPath)) : '';\n"
        f"  window.location.href = '{sc}://' + encodeURIComponent(toolId || 'hub') + q;\n"
        "}\n"
        "</script>\n"
    )


def inspect_launcher_env(target_dir: str | Path, *, scheme: str = "azu") -> dict:
    """Inspect host OS capabilities, discovered .bat scripts, Zone.Identifier files, and protocol state."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    bat_files = sorted(
        p.relative_to(root).as_posix()
        for p in tool_runtime.iter_repo_files(root, exts={".bat", ".cmd"}, max_files=200)
    )
    ico_files = sorted(
        p.relative_to(root).as_posix()
        for p in tool_runtime.iter_repo_files(root, exts={".ico"}, max_files=100)
    )
    csc_path = find_csc_compiler()
    proto_ok, proto_cmd = _read_protocol_registry(scheme)
    blocked = scan_zone_identifiers(root)
    presets = [
        {
            "id": k,
            **v,
            "module": _PRESET_MODULES.get(k, ("", ""))[0],
            "cli_command": _PRESET_MODULES.get(k, ("", ""))[1],
            "protocol_url": f"{scheme}://{k}",
        }
        for k, v in BUILTIN_PRESETS.items()
    ]
    return {
        "ok": True,
        "target_dir": str(root),
        "platform": sys.platform,
        "is_windows": sys.platform == "win32",
        "python_exe": sys.executable,
        "pythonw_exe": _find_pythonw(),
        "csc_available": bool(csc_path),
        "csc_path": csc_path,
        "protocol": {
            "scheme": scheme,
            "registered": proto_ok,
            "command": proto_cmd,
            "pwa_snippet": generate_pwa_bridge_snippet(scheme),
        },
        "bat_files": bat_files,
        "ico_files": ico_files,
        "blocked_files": blocked,
        "presets": presets,
        "summary": {
            "bat_count": len(bat_files),
            "blocked_count": len(blocked),
            "preset_count": len(presets),
            "protocol_registered": proto_ok,
            "csc_available": bool(csc_path),
        },
    }


def handle_launcher_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    tgt = str(data.get("target_dir") or (default_root or REPO_ROOT)).strip()
    scheme = str(data.get("scheme") or "azu").strip().lower() or "azu"
    if req_path == "/api/launcher/inspect":
        tool_runtime.send_json(handler, inspect_launcher_env(tgt, scheme=scheme))
        return True
    if req_path == "/api/launcher/preview-cs":
        res = generate_launcher_cs(
            target_path=str(data.get("target_path") or ""),
            mode=str(data.get("mode") or "auto"),
            extra_args=str(data.get("extra_args") or ""),
            working_dir=str(data.get("working_dir") or ""),
            hide_console=bool(data.get("hide_console", True)),
            python_exe=str(data.get("python_exe") or ""),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/launcher/build-exe":
        out_dir = str(data.get("output_dir") or "").strip() or str(Path(tgt) / "dist" / "launchers")
        res = build_native_exe(
            output_dir=out_dir,
            app_name=str(data.get("app_name") or ""),
            target_path=str(data.get("target_path") or ""),
            mode=str(data.get("mode") or "auto"),
            extra_args=str(data.get("extra_args") or ""),
            working_dir=str(data.get("working_dir") or ""),
            icon_path=str(data.get("icon_path") or ""),
            hide_console=bool(data.get("hide_console", True)),
            python_exe=str(data.get("python_exe") or ""),
            keep_source=bool(data.get("keep_source", False)),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/launcher/export-reg":
        res = generate_protocol_reg(scheme)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/launcher/register-protocol":
        res = register_protocol(scheme)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/launcher/unregister-protocol":
        res = unregister_protocol(scheme)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/launcher/unblock":
        res = unblock_repo_files(tgt)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/launcher/create-shortcut":
        res = create_windows_shortcut(
            shortcut_name=str(data.get("shortcut_name") or ""),
            target_path=str(data.get("target_path") or _find_pythonw()),
            arguments=str(data.get("arguments") or ""),
            working_dir=str(data.get("working_dir") or tgt),
            icon_path=str(data.get("icon_path") or ""),
            location=str(data.get("location") or "desktop"),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    return False


def create_handler(default_root: Path):
    return tool_runtime.make_tool_handler(
        LAUNCHER_HTML,
        root_dir=REPO_ROOT,
        title="Windows Launcher & PWA Bridge",
        extra_html_paths=("/launcher-builder",),
        on_get=lambda p, _qs: (HTTPStatus.OK, {"ok": True, "root": str(default_root)}) if p == "/api/launcher/default-root" else None,
        on_post_direct=lambda h, p, d: handle_launcher_post(h, p, d, default_root=default_root),
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="AZUSTOCK Windows Launcher Builder & PWA Protocol Bridge")
    try:
        from . import paths as _azu_paths
    except ImportError:
        from tools import paths as _azu_paths
    parser.add_argument("--root", type=Path, default=_azu_paths.resolve_work_root())
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--dispatch", default="", help="Dispatch an azu:// protocol URL to the matching local tool")
    parser.add_argument("--dry-run", action="store_true", help="Print dispatch command without launching")
    parser.add_argument("--check", action="store_true", help="Inspect Windows launcher environment and exit non-zero if blocked scripts exist")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output environment inspection as JSON")
    args = parser.parse_args(argv)
    if args.dispatch:
        res = dispatch_protocol_url(args.dispatch, dry_run=args.dry_run)
        if args.as_json or args.dry_run:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    if args.check or args.as_json:
        rep = inspect_launcher_env(args.root.resolve())
        if args.as_json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            s = rep.get("summary") or {}
            print(
                f"Launcher Builder ({rep.get('platform')}): bats={s.get('bat_count', 0)} "
                f"blocked={s.get('blocked_count', 0)} csc={s.get('csc_available')} protocol={s.get('protocol_registered')}"
            )
        if args.check and (not rep.get("ok") or (rep.get("summary") or {}).get("blocked_count", 0) > 0):
            return 1
        return 0
    return tool_runtime.run_tool_server(
        create_handler(args.root.resolve()),
        port=args.port,
        open_browser=not args.no_browser,
        label="Launcher Builder",
    )


if __name__ == "__main__":
    raise SystemExit(main())
