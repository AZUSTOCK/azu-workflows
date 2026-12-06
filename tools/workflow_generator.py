"""Generate caller GitHub Actions workflows and setup checklists for AZUSTOCK/azu-workflows."""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _TOOLS_DIR.parent
for _p in (str(_ROOT_DIR), str(_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tool_runtime import ensure_gitignore_entries as _ensure_gitignore_entries  # noqa: E402
from scripts.version_log_studio.version_engine import render_standard_bat  # noqa: E402

DEFAULT_OWNER_REPO = "AZUSTOCK/azu-workflows"
DEFAULT_REF = "main"


def _yaml_quote(value: str) -> str:
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _extra_with_lines(options: dict) -> list[str]:
    raw = str(options.get("extra_with_yaml") or "").strip()
    if not raw:
        return []
    lines = []
    for line in raw.splitlines():
        clean = line.strip()
        if clean and not clean.startswith("#") and ":" in clean:
            lines.append("      " + clean)
    return lines


def _indent_block(text: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line for line in text.strip().splitlines())


def _build_discord_with_lines(options: dict, selected: set[str], tag_expr: str, send_expr: str) -> list[str]:
    """Build YAML ``with:`` lines for reusable-discord-release.yml from wizard options."""
    pypi_package = str(options.get("pypi_package") or (options.get("package_name") if "pypi" in selected else "") or "").strip()
    scalar_fields = (
        ("site_url", str(options.get("site_url") or "").strip()),
        ("banner_url", str(options.get("banner_url") or "").strip()),
        ("thumbnail_url", str(options.get("thumbnail_url") or "").strip()),
        ("pypi_package", pypi_package),
        ("docs_url", str(options.get("docs_url") or "").strip()),
        ("changelog_url", str(options.get("changelog_url") or "").strip()),
        ("mention_role_id", str(options.get("mention_role_id") or "").strip()),
        ("author_mode", str(options.get("author_mode") or "").strip()),
        ("author_name", str(options.get("author_name") or "").strip()),
        ("author_url", str(options.get("author_url") or "").strip()),
        ("author_icon_url", str(options.get("author_icon_url") or "").strip()),
    )
    lines = [f"      {k}: {_yaml_quote(v)}" for k, v in scalar_fields if v]
    lines.append(f"      tag: {tag_expr}")
    lines.append(f"      send: {send_expr}")
    return lines


def _gen_self_hosted_release(
    options: dict, selected: set[str], files: dict[str, str], checklist: list[str], obsolete_files: list[str]
) -> None:
    """Generate unified .github/workflows/release.yml for the self-hosted azu-workflows repo."""
    logs_dir = str(options.get("logs_dir") or "logs").strip()
    tag_prefix = str(options.get("tag_prefix") or "U").strip()
    default_branch = str(options.get("default_branch") or "main").strip()
    draft_default = bool(options.get("draft", False))
    prerelease_default = bool(options.get("prerelease", False))
    title_format = str(options.get("title_format") or "").strip()
    require_ci = bool(options.get("require_ci", True))
    chain_discord = bool(options.get("chain_discord_from_log", True))
    include_discord = ("discord" in selected) and chain_discord
    draft_yaml = "true" if draft_default else "false"
    pre_yaml = "true" if prerelease_default else "false"

    log_with_lines = [
        f"      logs_dir: {_yaml_quote(logs_dir)}",
        f"      tag_prefix: {_yaml_quote(tag_prefix)}",
        f"      draft: ${{{{ github.event_name == 'workflow_dispatch' && inputs.draft || {draft_yaml} }}}}",
        f"      prerelease: ${{{{ github.event_name == 'workflow_dispatch' && inputs.prerelease || {pre_yaml} }}}}",
    ]
    if title_format and title_format != "tag":
        log_with_lines.append(f"      title_format: {_yaml_quote(title_format)}")
    log_with_lines.extend(_extra_with_lines(options))
    log_with_block = "\n".join(log_with_lines)

    verify_job = ""
    log_needs = ""
    if require_ci:
        verify_job = (
            "  verify:\n"
            "    uses: ./.github/workflows/ci.yml\n\n"
        )
        log_needs = "    needs: [verify]\n"

    discord_job = ""
    if include_discord:
        with_block = "\n".join(_build_discord_with_lines(options, selected, "${{ needs.log-release.outputs.tag }}", "true"))
        push_draft_guard = (
            "      !(github.event_name == 'push') &&\n"
            if draft_default else ""
        )
        discord_job = (
            "\n  discord-notify:\n"
            "    needs: [log-release]\n"
            "    if: >-\n"
            f"{push_draft_guard}"
            "      !(github.event_name == 'workflow_dispatch' && inputs.draft == true) &&\n"
            "      (needs.log-release.outputs.created == 'true' ||\n"
            "      (github.event_name == 'workflow_dispatch' && inputs.send_discord == true))\n"
            "    uses: ./.github/workflows/reusable-discord-release.yml\n"
            "    with:\n"
            f"{with_block}\n"
            "    secrets:\n"
            "      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}\n"
        )
        checklist.append("Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel.")
    files[".github/workflows/release.yml"] = (
        "name: Release & Discord Notify\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{default_branch}]\n"
        "    paths:\n"
        f'      - "{logs_dir}/**"\n'
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      draft:\n"
        '        description: "Create GitHub Release as draft"\n'
        "        required: false\n"
        "        type: boolean\n"
        f"        default: {draft_yaml}\n"
        "      prerelease:\n"
        '        description: "Mark GitHub Release as prerelease"\n'
        "        required: false\n"
        "        type: boolean\n"
        f"        default: {pre_yaml}\n"
        "      send_discord:\n"
        '        description: "Force send Discord notification even if tag already exists"\n'
        "        required: false\n"
        "        type: boolean\n"
        "        default: false\n\n"
        "concurrency:\n"
        "  group: release-${{ github.ref }}\n"
        "  cancel-in-progress: false\n\n"
        "permissions:\n"
        "  contents: write\n\n"
        "jobs:\n"
        f"{verify_job}"
        "  log-release:\n"
        f"{log_needs}"
        "    uses: ./.github/workflows/reusable-log-release.yml\n"
        "    with:\n"
        f"{log_with_block}\n\n"
        "  release-assets:\n"
        "    needs: [log-release]\n"
        "    if: >-\n"
        "      needs.log-release.outputs.tag != '' &&\n"
        "      (needs.log-release.outputs.created == 'true' || github.event_name == 'workflow_dispatch')\n"
        "    runs-on: ubuntu-latest\n"
        "    timeout-minutes: 5\n"
        "    permissions:\n"
        "      contents: write\n"
        "    steps:\n"
        "      - uses: actions/checkout@v6\n"
        "        with:\n"
        "          persist-credentials: false\n"
        "      - uses: actions/setup-python@v5\n"
        "        with:\n"
        '          python-version: "3.12"\n'
        "      - name: Build external local-tools bundle\n"
        "        env:\n"
        "          TAG: ${{ needs.log-release.outputs.tag }}\n"
        "        run: >\n"
        "          python scripts/build_release_bundle.py\n"
        '          --tag "$TAG"\n'
        '          --out "$RUNNER_TEMP/azu-workflows-local-tools-$TAG.zip"\n'
        "      - name: Upload bundle to GitHub Release\n"
        "        env:\n"
        "          GH_TOKEN: ${{ github.token }}\n"
        "          TAG: ${{ needs.log-release.outputs.tag }}\n"
        "        run: >\n"
        '          gh release upload "$TAG"\n'
        '          "$RUNNER_TEMP/azu-workflows-local-tools-$TAG.zip"\n'
        "          --clobber\n"
        f"{discord_job}"
    )
    obsolete_files.extend([
        ".github/workflows/release-from-logs.yml",
        ".github/workflows/discord-release.yml",
    ])
    checklist.append(f"Self-hosted mode uses unified .github/workflows/release.yml (tag prefix: '{tag_prefix}').")
    selected.difference_update({"log_release", "discord"})


def _gen_unified_python_release(
    options: dict, selected: set[str], base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate all-in-one PyPI + log-release (+ optional Discord) workflow."""
    pkg_name = str(options.get("package_name") or "my_package").strip()
    py_ver = str(options.get("python_version") or "3.12").strip()
    test_cmd = str(options.get("test_command") or "python -m unittest discover -s tests -v").strip()
    exclude_dirs = str(options.get("exclude_dirs") if options.get("exclude_dirs") is not None else "logs").strip()
    env_name = str(options.get("environment_name") or "pypi").strip()
    logs_dir = str(options.get("logs_dir") or "logs").strip()
    tag_prefix = str(options.get("tag_prefix") or "v").strip()
    default_branch = str(options.get("default_branch") or "main").strip()
    draft = bool(options.get("draft", False))
    prerelease = bool(options.get("prerelease", False))
    chain_discord = bool(options.get("chain_discord_from_log", "discord" in selected))
    title_format = str(options.get("title_format") or "").strip()
    log_extra_flags = ""
    if draft:
        log_extra_flags += "      draft: true\n"
    if prerelease:
        log_extra_flags += "      prerelease: true\n"
    if title_format and title_format != "tag":
        log_extra_flags += f"      title_format: {_yaml_quote(title_format)}\n"

    build_with = [f"      package_name: {_yaml_quote(pkg_name)}"]
    if py_ver != "3.12":
        build_with.append(f"      python_version: {_yaml_quote(py_ver)}")
    if test_cmd != "python -m unittest discover -s tests -v":
        build_with.append(f"      test_command: {_yaml_quote(test_cmd)}")
    ver_chk = str(options.get("version_check_command") or "").strip()
    if ver_chk:
        build_with.append(f"      version_check_command: {_yaml_quote(ver_chk)}")
    build_with.extend(_extra_with_lines(options))
    build_with.append(f"      exclude_dirs: {_yaml_quote(exclude_dirs)}")
    build_with.append("      release_tag: ${{ needs.log-release.outputs.tag || github.event.release.tag_name }}")
    if env_name != "pypi":
        build_with.append(f"      environment_name: {_yaml_quote(env_name)}")
    if options.get("sync_version_from_logs"):
        build_with.append("      sync_version_from_logs: true")
        if logs_dir != "logs":
            build_with.append(f"      logs_dir: {_yaml_quote(logs_dir)}")

    notify_job = ""
    if chain_discord or "discord" in selected:
        discord_lines = _build_discord_with_lines(options, selected, 
            "${{ needs.log-release.outputs.tag || github.event.release.tag_name }}",
            "true",
        )
        notify_job = (
            "\n  notify:\n"
            "    needs: [log-release, publish]\n"
            "    if: needs.publish.result == 'success'\n"
            f"    uses: {base_uses}/reusable-discord-release.yml@{ref}\n"
            "    with:\n"
            + "\n".join(discord_lines) + "\n"
            "    secrets:\n"
            "      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}\n"
        )
        checklist.append("Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel.")

    files[".github/workflows/release.yml"] = (
        "name: Release & Publish\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{default_branch}]\n"
        "    paths:\n"
        f'      - "{logs_dir}/**"\n'
        "  release:\n"
        "    types: [published]\n"
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      publish:\n"
        '        description: "Publish to PyPI (leave unchecked for build-only test)"\n'
        "        type: boolean\n"
        "        default: false\n\n"
        "permissions:\n"
        "  contents: write\n\n"
        "jobs:\n"
        "  log-release:\n"
        "    if: github.event_name == 'push'\n"
        f"    uses: {base_uses}/reusable-log-release.yml@{ref}\n"
        "    with:\n"
        f"      logs_dir: {_yaml_quote(logs_dir)}\n"
        f"      tag_prefix: {_yaml_quote(tag_prefix)}\n"
        f"{log_extra_flags}\n"
        "  build:\n"
        "    needs: [log-release]\n"
        "    if: |\n"
        "      always() && (\n"
        "        (github.event_name == 'push' && needs.log-release.outputs.created == 'true') ||\n"
        "        github.event_name == 'release' ||\n"
        "        github.event_name == 'workflow_dispatch'\n"
        "      )\n"
        f"    uses: {base_uses}/reusable-pypi-publish.yml@{ref}\n"
        "    with:\n"
        + "\n".join(build_with) + "\n\n"
        "  publish:\n"
        "    needs: [log-release, build]\n"
        "    if: |\n"
        "      needs.build.result == 'success' && (\n"
        "        (github.event_name == 'push' && needs.log-release.outputs.created == 'true') ||\n"
        "        (github.event_name == 'release' && github.event.action == 'published') ||\n"
        "        (github.event_name == 'workflow_dispatch' && inputs.publish == true)\n"
        "      )\n"
        "    runs-on: ubuntu-latest\n"
        "    permissions:\n"
        "      id-token: write\n"
        "    environment:\n"
        "      name: ${{ needs.build.outputs.environment_name }}\n"
        "    steps:\n"
        "      - uses: actions/download-artifact@v4\n"
        "        with:\n"
        "          name: release-dists\n"
        "          path: dist/\n"
        "      - uses: pypa/gh-action-pypi-publish@release/v1\n"
        "        with:\n"
        "          packages-dir: dist/\n"
        + notify_job
    )
    checklist.append(f"Track versions in {logs_dir}/vX.Y/vX.Y.Z/detail.json + update.md (tag prefix: '{tag_prefix}').")
    checklist.append(f"Register PyPI Trusted Publisher for this repo with workflow 'release.yml' and environment '{env_name}'.")
    selected.difference_update({"pypi", "log_release", "discord"})


def _gen_discord_workflow(
    options: dict, selected: set[str], base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate standalone .github/workflows/discord-release.yml."""
    with_block = "\n".join(_build_discord_with_lines(options, selected, "${{ inputs.tag || '' }}", "${{ inputs.send || false }}"))
    files[".github/workflows/discord-release.yml"] = (
        "name: Discord Release Notification\n\n"
        "on:\n"
        "  release:\n"
        "    types: [published]\n"
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      tag:\n"
        '        description: "Release tag (leave blank for latest stable release)"\n'
        "        type: string\n"
        "        required: false\n"
        "      send:\n"
        '        description: "Send to Discord (leave unchecked to preview)"\n'
        "        type: boolean\n"
        "        default: false\n\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  notify:\n"
        f"    uses: {base_uses}/reusable-discord-release.yml@{ref}\n"
        "    with:\n"
        f"{with_block}\n"
        "    secrets:\n"
        "      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}\n"
    )
    checklist.append("Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel.")


def _gen_log_release_workflow(
    options: dict, selected: set[str], base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate .github/workflows/release-from-logs.yml (+ optional chained Discord notify)."""
    logs_dir = str(options.get("logs_dir") or "logs").strip()
    tag_prefix = str(options.get("tag_prefix") or "v").strip()
    default_branch = str(options.get("default_branch") or "main").strip()
    draft = bool(options.get("draft", False))
    prerelease = bool(options.get("prerelease", False))
    chain_discord = bool(options.get("chain_discord_from_log", "discord" in selected))

    title_format = str(options.get("title_format") or "").strip()
    extra_flags = ""
    if draft:
        extra_flags += "      draft: true\n"
    if prerelease:
        extra_flags += "      prerelease: true\n"
    if title_format and title_format != "tag":
        extra_flags += f"      title_format: {_yaml_quote(title_format)}\n"

    notify_job = ""
    if chain_discord and not draft:
        with_block = "\n".join(_build_discord_with_lines(options, selected, "${{ needs.log-release.outputs.tag }}", "true"))
        notify_job = (
            "\n  notify:\n"
            "    needs: log-release\n"
            "    if: needs.log-release.outputs.created == 'true'\n"
            f"    uses: {base_uses}/reusable-discord-release.yml@{ref}\n"
            "    with:\n"
            f"{with_block}\n"
            "    secrets:\n"
            "      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}\n"
        )
        if "Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel." not in checklist:
            checklist.append("Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel.")

    files[".github/workflows/release-from-logs.yml"] = (
        "name: Create Release from logs\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{default_branch}]\n"
        "    paths:\n"
        f'      - "{logs_dir}/**"\n'
        "  workflow_dispatch:\n\n"
        "permissions:\n"
        "  contents: write\n\n"
        "jobs:\n"
        "  log-release:\n"
        f"    uses: {base_uses}/reusable-log-release.yml@{ref}\n"
        "    with:\n"
        f"      logs_dir: {_yaml_quote(logs_dir)}\n"
        f"      tag_prefix: {_yaml_quote(tag_prefix)}\n"
        f"{extra_flags}"
        f"{notify_job}"
    )
    checklist.append(f"Track versions in {logs_dir}/vX.Y/vX.Y.Z/detail.json + update.md (tag prefix: '{tag_prefix}').")


def _gen_pypi_workflow(
    options: dict, base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate standalone .github/workflows/release.yml for Python package publishing."""
    pkg_name = str(options.get("package_name") or "my_package").strip()
    py_ver = str(options.get("python_version") or "3.12").strip()
    test_cmd = str(options.get("test_command") or "python -m unittest discover -s tests -v").strip()
    exclude_dirs = str(options.get("exclude_dirs") if options.get("exclude_dirs") is not None else "logs").strip()
    env_name = str(options.get("environment_name") or "pypi").strip()

    with_lines = [f"      package_name: {_yaml_quote(pkg_name)}"]
    if py_ver != "3.12":
        with_lines.append(f"      python_version: {_yaml_quote(py_ver)}")
    if test_cmd != "python -m unittest discover -s tests -v":
        with_lines.append(f"      test_command: {_yaml_quote(test_cmd)}")
    ver_chk = str(options.get("version_check_command") or "").strip()
    if ver_chk:
        with_lines.append(f"      version_check_command: {_yaml_quote(ver_chk)}")
    with_lines.extend(_extra_with_lines(options))
    if exclude_dirs != "logs":
        with_lines.append(f"      exclude_dirs: {_yaml_quote(exclude_dirs)}")
    if env_name != "pypi":
        with_lines.append(f"      environment_name: {_yaml_quote(env_name)}")
    if options.get("sync_version_from_logs"):
        with_lines.append("      sync_version_from_logs: true")
        logs_d = str(options.get("logs_dir") or "logs").strip()
        if logs_d != "logs":
            with_lines.append(f"      logs_dir: {_yaml_quote(logs_d)}")

    files[".github/workflows/release.yml"] = (
        "name: Publish Python package\n\n"
        "on:\n"
        "  release:\n"
        "    types: [published]\n"
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      publish:\n"
        '        description: "Publish to PyPI (leave unchecked for build-only test)"\n'
        "        type: boolean\n"
        "        default: false\n\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  build:\n"
        f"    uses: {base_uses}/reusable-pypi-publish.yml@{ref}\n"
        "    with:\n"
        + "\n".join(with_lines) + "\n\n"
        "  publish:\n"
        "    needs: build\n"
        "    if: (github.event_name == 'release' && github.event.action == 'published') || (github.event_name == 'workflow_dispatch' && inputs.publish == true)\n"
        "    runs-on: ubuntu-latest\n"
        "    permissions:\n"
        "      id-token: write\n"
        "    environment:\n"
        "      name: ${{ needs.build.outputs.environment_name }}\n"
        "    steps:\n"
        "      - uses: actions/download-artifact@v4\n"
        "        with:\n"
        "          name: release-dists\n"
        "          path: dist/\n"
        "      - uses: pypa/gh-action-pypi-publish@release/v1\n"
        "        with:\n"
        "          packages-dir: dist/\n"
    )
    checklist.append(
        f"Register PyPI Trusted Publisher for this repo with workflow 'release.yml' and environment '{env_name}'."
    )


def _inspection_gate_with_lines(options: dict) -> list[str]:
    """Emit non-default inspection gate inputs for reusable-pages-deploy / reusable-python-ci."""
    lines: list[str] = []
    if options.get("check_text_encoding") is False:
        lines.append("      check_text_encoding: false")
    if bool(options.get("strict_text_warnings", False)):
        lines.append("      strict_text_warnings: true")
    if options.get("check_repo_guard") is False:
        lines.append("      check_repo_guard: false")
    if bool(options.get("forbid_ori", False)):
        lines.append("      forbid_ori: true")
    forbid_patterns = str(options.get("forbid_patterns") or "").strip()
    if forbid_patterns:
        if "\n" in forbid_patterns:
            lines.append("      forbid_patterns: |\n" + _indent_block(forbid_patterns, 8))
        else:
            lines.append(f"      forbid_patterns: {_yaml_quote(forbid_patterns)}")
    return lines


def _gen_python_ci_workflow(
    options: dict, base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate .github/workflows/ci.yml using reusable-python-ci.yml."""
    if bool(options.get("self_hosted")):
        checklist.append("Self-hosted repository already maintains its native .github/workflows/ci.yml (left untouched).")
        return
    default_branch = str(options.get("default_branch") or "main").strip()
    raw_triggers = str(options.get("ci_branches") or default_branch).strip()
    branches = [b.strip() for b in raw_triggers.split(",") if b.strip()] or [default_branch]
    branches_yaml = ", ".join(branches)
    py_ver = str(options.get("ci_python_version") or "3.12").strip()
    req_file = str(options.get("ci_requirements_file") or "").strip()
    install_editable = bool(options.get("install_editable", False))
    compile_paths = str(options.get("compile_paths") if options.get("compile_paths") is not None else ".").strip()
    test_cmd = str(options.get("ci_test_command") if options.get("ci_test_command") is not None else "python -m unittest discover -s tests").strip()

    with_lines: list[str] = []
    if py_ver and py_ver != "3.12":
        with_lines.append(f"      python_version: {_yaml_quote(py_ver)}")
    if req_file:
        with_lines.append(f"      requirements_file: {_yaml_quote(req_file)}")
    if install_editable:
        with_lines.append("      install_editable: true")
    if compile_paths != ".":
        with_lines.append(f"      compile_paths: {_yaml_quote(compile_paths)}")
    with_lines.extend(_inspection_gate_with_lines(options))
    if test_cmd != "python -m unittest discover -s tests":
        if "\n" in test_cmd:
            with_lines.append("      test_command: |\n" + _indent_block(test_cmd, 8))
        else:
            with_lines.append(f"      test_command: {_yaml_quote(test_cmd)}")
    with_lines.extend(_extra_with_lines(options))

    with_block = ("    with:\n" + "\n".join(with_lines) + "\n") if with_lines else ""
    files[".github/workflows/ci.yml"] = (
        "name: Python CI\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{branches_yaml}]\n"
        "  pull_request:\n"
        f"    branches: [{branches_yaml}]\n"
        "  workflow_dispatch:\n\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  ci:\n"
        f"    uses: {base_uses}/reusable-python-ci.yml@{ref}\n"
        f"{with_block}"
    )
    checklist.append("Python CI runs syntax compile check, text/encoding gate, repo guard, and unit tests on push/PR.")


def _gen_pages_workflow(
    options: dict, base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate .github/workflows/deploy.yml for GitHub Pages."""
    deploy_branch = str(options.get("deploy_branch") or "main").strip()
    raw_triggers = str(options.get("trigger_branches") or deploy_branch).strip()
    branches = [b.strip() for b in raw_triggers.split(",") if b.strip()] or [deploy_branch]
    branches_yaml = ", ".join(branches)
    py_ver = str(options.get("pages_python_version") if options.get("pages_python_version") is not None else "3.12").strip()
    node_ver = str(options.get("pages_node_version") or "").strip()
    req_file = str(options.get("requirements_file") or "").strip()
    test_cmd = str(options.get("pages_test_command") or "").strip()
    build_cmd = str(options.get("build_command") or "").strip()
    publish_dir = str(options.get("publish_dir") or ".gh-pages-temp").strip()
    inventory_dir = str(options.get("inventory_dir") or "").strip()
    cache_paths = str(options.get("cache_paths") or "").strip()
    cache_key_prefix = str(options.get("cache_key_prefix") or "").strip()
    use_gh_sync = bool(options.get("use_gh_sync_token", False))
    has_skip_gh = bool(options.get("include_skip_github_input")) or ("inputs.skip_github" in build_cmd)

    with_lines = [f"      deploy_branch: {_yaml_quote(deploy_branch)}"]
    with_lines.append(f"      python_version: {_yaml_quote(py_ver)}")
    if node_ver:
        with_lines.append(f"      node_version: {_yaml_quote(node_ver)}")
    if req_file:
        with_lines.append(f"      requirements_file: {_yaml_quote(req_file)}")
    if cache_paths:
        with_lines.append("      cache_paths: |\n" + _indent_block(cache_paths, 8))
        if cache_key_prefix:
            with_lines.append(f"      cache_key_prefix: {_yaml_quote(cache_key_prefix)}")
    if test_cmd:
        if "\n" in test_cmd:
            with_lines.append("      test_command: |\n" + _indent_block(test_cmd, 8))
        else:
            with_lines.append(f"      test_command: {_yaml_quote(test_cmd)}")
    if build_cmd:
        if "\n" in build_cmd:
            with_lines.append("      build_command: |\n" + _indent_block(build_cmd, 8))
        else:
            with_lines.append(f"      build_command: {_yaml_quote(build_cmd)}")
    with_lines.append(f"      publish_dir: {_yaml_quote(publish_dir)}")
    if inventory_dir:
        with_lines.append(f"      inventory_dir: {_yaml_quote(inventory_dir)}")
    with_lines.extend(_inspection_gate_with_lines(options))
    with_lines.extend(_extra_with_lines(options))
    with_lines.append("      force_deploy: ${{ github.event_name == 'workflow_dispatch' && inputs.deploy }}")

    secrets_block = ""
    if use_gh_sync:
        secrets_block = (
            "    secrets:\n"
            "      GH_SYNC_TOKEN: ${{ secrets.GH_SYNC_TOKEN }}\n"
        )
        checklist.append("Set repository Actions secret GH_SYNC_TOKEN (read-only PAT for cross-repo sync).")

    files[".github/workflows/deploy.yml"] = (
        "name: Build and deploy Pages\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{branches_yaml}]\n"
        "  pull_request:\n"
        f"    branches: [{branches_yaml}]\n"
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      deploy:\n"
        '        description: "Deploy the site from the deployment branch"\n'
        "        type: boolean\n"
        "        default: false\n"
        + (
            "      skip_github:\n"
            '        description: "Skip GitHub API sync (manual debug only)"\n'
            "        type: boolean\n"
            "        default: false\n"
            if has_skip_gh else ""
        )
        + "\n"
        "permissions:\n"
        "  contents: read\n"
        "  actions: read\n"
        "  pages: write\n"
        "  id-token: write\n\n"
        "concurrency:\n"
        "  group: pages-${{ github.ref }}\n"
        f"  cancel-in-progress: ${{{{ github.ref != 'refs/heads/{deploy_branch}' }}}}\n\n"
        "jobs:\n"
        "  pages:\n"
        f"    uses: {base_uses}/reusable-pages-deploy.yml@{ref}\n"
        "    with:\n"
        + "\n".join(with_lines) + "\n"
        + secrets_block
    )
    checklist.append("In repository Settings -> Pages, set Build and deployment source to 'GitHub Actions'.")


def generate_workflows(options: dict) -> dict:
    """Return {'files': {rel_path: yaml_text}, 'checklist': [str], 'gitignore_entries': [str], 'obsolete_files': [str]}."""
    selected = set(options.get("workflows") or [])
    owner_repo = str(options.get("owner_repo") or DEFAULT_OWNER_REPO).strip()
    ref = str(options.get("ref") or DEFAULT_REF).strip()
    base_uses = f"{owner_repo}/.github/workflows"

    files: dict[str, str] = {}
    checklist: list[str] = []
    obsolete_files: list[str] = []

    if bool(options.get("self_hosted")) and ("log_release" in selected or "discord" in selected):
        _gen_self_hosted_release(options, selected, files, checklist, obsolete_files)
    if "pypi" in selected and "log_release" in selected:
        _gen_unified_python_release(options, selected, base_uses, ref, files, checklist)
    if "discord" in selected:
        _gen_discord_workflow(options, selected, base_uses, ref, files, checklist)
    if "log_release" in selected:
        _gen_log_release_workflow(options, selected, base_uses, ref, files, checklist)
    if "pypi" in selected:
        _gen_pypi_workflow(options, base_uses, ref, files, checklist)
    if "pages" in selected:
        _gen_pages_workflow(options, base_uses, ref, files, checklist)
    if "python_ci" in selected:
        _gen_python_ci_workflow(options, base_uses, ref, files, checklist)

    log_files, gi_entries, log_checks = build_log_scaffold(options)
    files.update(log_files)
    checklist.extend(log_checks)

    bat_files, bat_checks = build_dev_bat_scaffold(options)
    files.update(bat_files)
    checklist.extend(bat_checks)
    return {"files": files, "checklist": checklist, "gitignore_entries": gi_entries, "obsolete_files": obsolete_files}



def build_log_scaffold(options: dict) -> tuple[dict[str, str], list[str], list[str]]:
    """Generate logs/ initial entry, LOG_CONVENTION.md, _template/, and .gitignore rules."""
    if not options.get("scaffold_logs"):
        return {}, [], []

    logs_dir = str(options.get("logs_dir") or "logs").strip().strip("/\\") or "logs"
    prefix = str(options.get("tag_prefix") or "v").strip()
    raw_ver = str(options.get("init_version") or "0.0.1").strip().lstrip("vVuU") or "0.0.1"
    status = str(options.get("init_status") or "MAJOR").strip().upper() or "MAJOR"
    desc = str(options.get("init_description") or "project online").strip() or "project online"
    today = str(options.get("init_date") or __import__("datetime").date.today().isoformat())

    ver_parts = re.findall(r"\d+", raw_ver)
    minor_group = f"{prefix}{ver_parts[0]}.{ver_parts[1]}" if len(ver_parts) >= 2 else f"{prefix}0.0"
    ver_folder = f"{prefix}{raw_ver}"

    files: dict[str, str] = {}
    files[f"{logs_dir}/{minor_group}/{ver_folder}/detail.json"] = (
        json.dumps(
            {
                "version": raw_ver,
                "date": today,
                "status": status,
                "description": desc,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    files[f"{logs_dir}/{minor_group}/{ver_folder}/update.md"] = (
        f"# {ver_folder}\n\n"
        f"## [{status}] {desc}\n\n"
        "### add\n"
        "1. Initial project release and shared CI/CD workflow setup.\n"
    )

    files[f"{logs_dir}/_template/detail.json"] = (
        json.dumps(
            {
                "version": "0.0.0",
                "date": "YYYY-MM-DD",
                "status": "FEATURE",
                "description": "One-line release summary",
                "no_track": True,
                "hidden": True,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    files[f"{logs_dir}/_template/update.md"] = (
        "# vX.Y.Z\n\n"
        "## refactor\n1. \n\n"
        "## add\n1. \n\n"
        "## change / update\n1. \n\n"
        "## adjust\n1. \n\n"
        "## fix\n1. \n\n"
        "## remove\n1. \n\n"
        "## notice\n1. \n"
    )

    files[f"{logs_dir}/_template/LOG_CONVENTION.md"] = (
        "# Version Log Convention (`logs/`)\n\n"
        "This repository follows the shared AZUSTOCK version log convention compatible with "
        "`AZUSTOCK/azu-workflows` (`reusable-log-release.yml` & `reusable-discord-release.yml`).\n\n"
        "## 1. Directory Structure\n\n"
        "```text\n"
        f"{logs_dir}/\n"
        f"├── {minor_group}/\n"
        f"│   └── {ver_folder}/\n"
        "│       ├── detail.json   # Structured metadata (version, date, status, description)\n"
        "│       └── update.md     # Release notes rendered on GitHub Releases & Discord\n"
        "└── _template/            # Local template & LOG_CONVENTION.md (ignored via .gitignore)\n"
        "```\n\n"
        "## 2. `detail.json` Schema\n\n"
        "| Field | Required | Description |\n"
        "| --- | --- | --- |\n"
        "| `version` | Yes | Semantic version string (e.g. `0.0.1` — omit prefix for PEP 440 / PyPI compatibility). |\n"
        "| `date` | Yes | Release date in `YYYY-MM-DD` format. |\n"
        "| `status` | Yes | Uppercase status tag matching the Discord embed palette (e.g. `MAJOR`, `FEATURE`, `PATCH`, `HOTFIX`, `REFACTOR`). |\n"
        "| `description` | Yes | Short single-line summary of the release. |\n"
        "| `no_track` | Optional | Set `true` to exclude drafts/templates from version detection. |\n"
        "| `hidden` | Optional | Set `true` to hide internal entries from public changelogs. |\n\n"
        "## 3. `update.md` Format & Discord Embed Parsing\n\n"
        "- Place the primary heading `## [STATUS] Summary` near the top. `discord_release.py` reads the first tagged heading to set the Discord embed summary and accent color.\n"
        "- Supported status tags: `NEW`, `LATEST`, `MAJOR`, `HOTFIX`, `BUG`, `WIP`, `FEATURE`, `STABLE`, `UPDATED`, `PATCH`, `DEV`, `REFACTOR`, `OC`, `FANART`, `ARCHIVED`.\n"
        "- Group details under `### add`, `### change / update`, `### fix`, `### refactor`, and `### remove`.\n\n"
        "## 4. Creating a New Release\n\n"
        f"1. Copy `{logs_dir}/_template/` to `{logs_dir}/{prefix}X.Y/{prefix}X.Y.Z/` and remove `no_track` / `hidden` from `detail.json`.\n"
        "2. Fill in `version`, `date`, `status`, `description`, and `update.md`.\n"
        "3. If this is a Python package, run `python scripts/sync_version.py` so `__version__` matches `detail.json`.\n"
        "4. Commit and push to `main` (or publish a GitHub Release).\n"
    )

    gitignore_lines = [f"{logs_dir}/_template/", "azu_log_manager.bat"]
    checklist = [f"Local blank log template added to .gitignore ({logs_dir}/_template/)."]
    return files, gitignore_lines, checklist


def ensure_gitignore_entries(target_dir: str | Path, entries: list[str]) -> list[str]:
    return _ensure_gitignore_entries(target_dir, entries, comment="# AZUSTOCK local log template")


def write_workflows(target_dir: str | Path, files: dict[str, str], *, overwrite: bool = False, gitignore_entries: list[str] | None = None) -> dict:
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Target directory does not exist: {root}")
    written = []
    skipped = []
    for rel_path, content in files.items():
        dest = (root / rel_path).resolve()
        dest.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and not overwrite:
            skipped.append(rel_path)
            continue
        dest.write_text(content, encoding="utf-8", newline="\n")
        written.append(rel_path)
    gitignore_added = ensure_gitignore_entries(root, gitignore_entries or [])
    return {"target_dir": str(root), "written": written, "skipped": skipped, "gitignore_added": gitignore_added}


_DEV_PANEL_TEMPLATE = '"""Zero-dependency local dev panel launcher (multi-tab auto-close, tab-switch safe)."""\nfrom __future__ import annotations\n\nimport argparse\nimport json\nimport re\nimport shutil\nimport socket\nimport subprocess\nimport threading\nimport time\nimport urllib.parse\nimport webbrowser\nfrom http import HTTPStatus\nfrom http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer\nfrom pathlib import Path\n\nROOT = Path(__file__).resolve().parents[1]\nDEFAULT_PORT = __PORT__\n\n\ndef find_open_port(host: str, preferred: int) -> int:\n    for port in range(preferred, preferred + 30):\n        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:\n            try:\n                sock.bind((host, port))\n                return port\n            except OSError:\n                continue\n    raise RuntimeError(f"No available port found near {preferred}")\n\n\ndef _git_output(args: list[str]) -> tuple[int, str]:\n    if not shutil.which("git") or not (ROOT / ".git").exists():\n        return 1, ""\n    try:\n        proc = subprocess.run(\n            ["git", "-c", "core.quotepath=false", *args],\n            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3,\n        )\n        return proc.returncode, (proc.stdout or "").strip()\n    except (OSError, subprocess.SubprocessError):\n        return 1, ""\n\n\ndef detect_version() -> dict:\n    ver = ""\n    snap = ROOT / "tools" / "tool_versions.json"\n    if snap.is_file():\n        try:\n            sd = json.loads(snap.read_text(encoding="utf-8-sig"))\n            ver = str(sd.get("site_version") or sd.get("release_tag") or "").strip()\n        except ValueError:\n            pass\n    ver_json = ROOT / "version.json"\n    if not ver and ver_json.is_file():\n        try:\n            ver = str(json.loads(ver_json.read_text(encoding="utf-8")).get("version", "")).strip()\n        except ValueError:\n            pass\n    if not ver and (ROOT / "pyproject.toml").is_file():\n        m = re.search(r\'^version\\s*=\\s*["\\\']([^"\\\']+)["\\\']\', (ROOT / "pyproject.toml").read_text(encoding="utf-8", errors="ignore"), re.M)\n        if m:\n            ver = m.group(1).strip()\n    if not ver and (ROOT / "package.json").is_file():\n        try:\n            ver = str(json.loads((ROOT / "package.json").read_text(encoding="utf-8")).get("version", "")).strip()\n        except ValueError:\n            pass\n    rc_top, _ = _git_output(["rev-parse", "--is-inside-work-tree"])\n    if rc_top != 0:\n        return {"version": ver or "0.0.0", "status": "snapshot" if snap.is_file() else "local"}\n    rc_st, st = _git_output(["status", "--porcelain"])\n    if rc_st == 0 and st:\n        return {"version": f"{ver or \'0.0.0\'}-dev", "status": "dev"}\n    return {"version": ver or "0.0.0", "status": "released"}\n\n\nPANEL_HTML = """<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Local Dev Panel</title>\n<style>\n  body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 28px; }\n  .card { max-width: 720px; margin: 0 auto; background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 20px; }\n  .row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }\n  .pill { font-size: 12px; padding: 3px 9px; border-radius: 999px; background: #0ea5e922; color: #38bdf8; border: 1px solid #38bdf844; }\n  button { padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; background: #334155; color: #f8fafc; cursor: pointer; }\n  button.danger { background: #991b1b; border-color: #ef4444; }\n  a { color: #38bdf8; }\n</style></head>\n<body><div class="card">\n  <div class="row"><h2 data-msg="title">Local development server</h2><span id="ver" class="pill">…</span><select id="lang" aria-label="Language"><option value="en">English</option><option value="zh-Hant">繁體中文</option><option value="ja">日本語</option></select><button id="stop" class="danger" data-msg="stop">Stop server</button></div>\n  <p><span data-msg="preview"></span> <a href="/index.html" target="_blank"><span data-msg="home"></span></a> <span data-msg="hint"></span></p>\n</div>\n<script>\nconst messages = {\n  en: {title:\'Local development server\', stop:\'Stop server\', preview:\'Static preview:\', home:\'Open home page\', hint:\'The server stops about two seconds after all tool tabs close. You can switch tabs freely.\', closed:\'Server stopped. You can close this tab.\', language:\'Language\'},\n  \'zh-Hant\': {title:\'本機開發伺服器\', stop:\'關閉伺服器\', preview:\'支援靜態預覽：\', home:\'開啟首頁\', hint:\'關閉所有工具分頁約 2 秒後自動停止，切換分頁不會中斷。\', closed:\'已安全關閉伺服器，可關閉此分頁。\', language:\'語言\'},\n  ja: {title:\'ローカル開発サーバー\', stop:\'サーバーを停止\', preview:\'静的プレビュー：\', home:\'トップページを開く\', hint:\'すべてのツールタブを閉じると約2秒後に停止します。タブの切り替えは自由です。\', closed:\'サーバーを停止しました。このタブを閉じてください。\', language:\'言語\'}\n};\nconst picker = document.getElementById(\'lang\');\nfunction applyLanguage(value) {\n  const lang = /^zh/i.test(value) ? \'zh-Hant\' : /^ja/i.test(value) ? \'ja\' : \'en\';\n  picker.value = document.documentElement.lang = lang;\n  document.title = messages[lang].title;\n  picker.setAttribute(\'aria-label\', messages[lang].language);\n  document.querySelectorAll(\'[data-msg]\').forEach(el => { el.textContent = messages[lang][el.dataset.msg]; });\n}\nlet preference = navigator.language;\ntry { preference = localStorage.getItem(\'azu_ui_lang\') || preference; } catch (_) {}\napplyLanguage(preference);\npicker.onchange = () => {\n  applyLanguage(picker.value);\n  try { localStorage.setItem(\'azu_ui_lang\', picker.value); } catch (_) {}\n};\nfetch(\'/api/versions\').then(r=>r.json()).then(d=>{ document.getElementById(\'ver\').textContent = d.version + \' · \' + d.status; }).catch(()=>{});\ndocument.getElementById(\'stop\').onclick = () => fetch(\'/api/shutdown\', {method:\'POST\'}).then(()=>{ document.body.textContent = messages[picker.value].closed; });\n(function startHeartbeat() {\n  const clientId = \'tab_\' + Math.random().toString(36).slice(2, 10) + \'_\' + Date.now();\n  let closing = false, timer = null;\n  const ping = () => {\n    if (closing) return;\n    fetch(\'/api/heartbeat\', {method:\'POST\', headers:{\'Content-Type\':\'application/json\'}, body:JSON.stringify({visible:!document.hidden, client_id:clientId}), keepalive:true}).catch(()=>{});\n  };\n  const bye = () => {\n    if (closing) return;\n    closing = true; if (timer) { clearInterval(timer); timer = null; }\n    const body = JSON.stringify({client_id:clientId});\n    try { navigator.sendBeacon(\'/api/client-bye\', new Blob([body], {type:\'application/json\'})); } catch {}\n  };\n  ping(); timer = setInterval(ping, 2500);\n  document.addEventListener(\'visibilitychange\', ping);\n  window.addEventListener(\'pageshow\', (e) => { if (e && e.persisted) { closing = false; if (!timer) timer = setInterval(ping, 2500); ping(); } });\n  window.addEventListener(\'pagehide\', bye);\n})();\n</script></body></html>"""\n\n\nclass Handler(SimpleHTTPRequestHandler):\n    def __init__(self, *args, **kwargs):\n        super().__init__(*args, directory=str(ROOT), **kwargs)\n\n    def log_message(self, fmt, *args):\n        return\n\n    def _json(self, obj: dict, status: int = HTTPStatus.OK):\n        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")\n        self.send_response(status)\n        self.send_header("Content-Type", "application/json; charset=utf-8")\n        self.send_header("Cache-Control", "no-store")\n        self.send_header("Content-Length", str(len(raw)))\n        self.end_headers()\n        self.wfile.write(raw)\n\n    def do_GET(self):\n        path = urllib.parse.urlsplit(self.path).path\n        if path in ("/", "/panel"):\n            raw = PANEL_HTML.encode("utf-8")\n            self.send_response(HTTPStatus.OK)\n            self.send_header("Content-Type", "text/html; charset=utf-8")\n            self.send_header("Cache-Control", "no-store")\n            self.send_header("Content-Length", str(len(raw)))\n            self.end_headers()\n            self.wfile.write(raw)\n            return\n        if path == "/api/versions":\n            self._json(detect_version())\n            return\n        super().do_GET()\n\n    def do_POST(self):\n        path = urllib.parse.urlsplit(self.path).path\n        length = int(self.headers.get("Content-Length", "0") or "0")\n        raw = self.rfile.read(min(length, 16384)) if length > 0 else b"{}"\n        try:\n            payload = json.loads(raw.decode("utf-8")) if raw else {}\n        except ValueError:\n            payload = {}\n        state = getattr(self.server, "_auto_close_state", None)\n        if path == "/api/heartbeat":\n            if state is not None:\n                now = time.monotonic()\n                state["connected"] = True\n                cid = str(payload.get("client_id") or "default")\n                vis = bool(payload.get("visible", True))\n                prev = state["clients"].get(cid)\n                if not (prev and prev.get("bye_at", 0.0) > 0.0 and not vis and (now - prev["bye_at"]) < 3.0):\n                    state["clients"][cid] = {"last_seen": now, "visible": vis, "bye_at": 0.0}\n            self._json({"ok": True})\n            return\n        if path == "/api/client-bye":\n            if state is not None:\n                now = time.monotonic()\n                cid = str(payload.get("client_id") or "default")\n                entry = state["clients"].get(cid)\n                if entry is not None:\n                    entry["bye_at"] = now\n                else:\n                    state["clients"][cid] = {"last_seen": 0.0, "visible": True, "bye_at": now}\n            self._json({"ok": True})\n            return\n        if path == "/api/shutdown":\n            self._json({"ok": True})\n            threading.Thread(target=self.server.shutdown, daemon=True).start()\n            return\n        self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)\n\n\ndef main() -> int:\n    ap = argparse.ArgumentParser()\n    ap.add_argument("--port", type=int, default=DEFAULT_PORT)\n    ap.add_argument("--open", action="store_true")\n    args = ap.parse_args()\n    port = find_open_port("127.0.0.1", args.port)\n    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)\n    url = f"http://127.0.0.1:{port}/"\n    if args.open:\n        state = {"started_at": time.monotonic(), "connected": False, "clients": {}}\n        srv._auto_close_state = state\n        def _alive(c: dict, now: float) -> bool:\n            if c["bye_at"] > c["last_seen"] and (now - c["bye_at"]) > 2.2:\n                return False\n            return (now - c["last_seen"]) <= (15.0 if c.get("visible", True) else 1800.0)\n        def _wd():\n            while True:\n                time.sleep(0.6)\n                now = time.monotonic()\n                if not state["connected"]:\n                    if now - state["started_at"] > 30.0:\n                        srv.shutdown(); return\n                    continue\n                if not any(_alive(c, now) for c in state["clients"].values()):\n                    srv.shutdown(); return\n        threading.Thread(target=_wd, daemon=True).start()\n        threading.Timer(0.3, lambda: webbrowser.open(url)).start()\n    try:\n        srv.serve_forever()\n    except KeyboardInterrupt:\n        pass\n    finally:\n        srv.server_close()\n    return 0\n\n\nif __name__ == "__main__":\n    raise SystemExit(main())\n'

def build_dev_bat_scaffold(options: dict) -> tuple[dict[str, str], list[str]]:
    """Generate a local .bat launcher and zero-dependency dev_panel.py with auto-close and universal versioning."""
    if not options.get("scaffold_dev_bat"):
        return {}, []

    raw_name = str(options.get("dev_bat_name") or options.get("package_name") or "dev_tools").strip()
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name).strip("._-") or "dev_tools"
    if not safe_stem.endswith(".bat"):
        bat_name = f"{safe_stem}_dev.bat" if not safe_stem.endswith("_dev") else f"{safe_stem}.bat"
    else:
        bat_name = safe_stem
    try:
        port = int(options.get("dev_panel_port") or 8768)
    except (TypeError, ValueError):
        port = 8768

    bat_content = render_standard_bat("tools\\dev_panel.py --open")

    files = {
        bat_name: bat_content,
        "tools/dev_panel.py": _DEV_PANEL_TEMPLATE.replace("__PORT__", str(port)),
    }
    checks = [f"Double-click {bat_name} to launch local dev panel (auto-closes on tab close)."]
    return files, checks
