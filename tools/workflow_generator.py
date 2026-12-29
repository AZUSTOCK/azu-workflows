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

from tool_runtime import ensure_gitignore_entries as _ensure_gitignore_entries, split_list_tokens  # noqa: E402
from release_bundle import (  # noqa: E402
    merge_gitattributes_export_ignore,
    merge_gitignore_managed_block,
    normalize_export_ignore_entries,
    normalize_gitignore_entries,
    render_bundle_config_json,
)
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


def _append_dispatch_with_lines(lines: list[str], options: dict) -> None:
    dispatch_repo = str(options.get("dispatch_repo") or "").strip()
    if dispatch_repo:
        lines.append(f"      dispatch_repo: {_yaml_quote(dispatch_repo)}")
        dispatch_event = str(options.get("dispatch_event_type") or "").strip()
        if dispatch_event and dispatch_event != "sync-github-metadata":
            lines.append(f"      dispatch_event_type: {_yaml_quote(dispatch_event)}")


def _resolve_dispatch_secret_name(options: dict, checklist: list[str] | None = None) -> str:
    dispatch_repo = str(options.get("dispatch_repo") or "").strip()
    if not dispatch_repo:
        return ""
    raw_secret = str(options.get("dispatch_token_secret") or "").strip()
    secret_name = raw_secret if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", raw_secret) else "MAIN_PAGE_DISPATCH_TOKEN"
    if checklist is not None:
        note = f"Set repository-level Actions secret {secret_name} (Fine-grained PAT with Contents: Write on {dispatch_repo})."
        if note not in checklist:
            checklist.append(note)
    return secret_name


def _build_discord_with_lines(
    options: dict, selected: set[str], tag_expr: str, send_expr: str, include_dispatch: bool = False
) -> list[str]:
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
    thread_id = str(options.get("discord_thread_id") or "").strip()
    thread_name = "" if thread_id else str(options.get("discord_thread_name") or "").strip()
    extra_scalars = (
        ("thread_id", thread_id),
        ("thread_name", thread_name),
        ("silent_tags", str(options.get("discord_silent_tags") or "").strip()),
    )
    lines = [f"      {k}: {_yaml_quote(v)}" for k, v in (*scalar_fields, *extra_scalars) if v]
    if bool(options.get("discord_suppress_notifications", False)):
        lines.append("      suppress_notifications: true")
    if bool(options.get("discord_include_assets", False)):
        lines.append("      include_assets: true")
    lines.append(f"      tag: {tag_expr}")
    lines.append(f"      send: {send_expr}")
    if include_dispatch:
        _append_dispatch_with_lines(lines, options)
    return lines


def _build_discord_secrets_block(
    options: dict, checklist: list[str] | None = None, include_dispatch: bool = False
) -> str:
    lines = ["    secrets:", "      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}"]
    if bool(options.get("use_prerelease_webhook", False)):
        lines.append("      PRERELEASE_DISCORD_WEBHOOK: ${{ secrets.PRERELEASE_DISCORD_WEBHOOK }}")
        note = "Set optional secret PRERELEASE_DISCORD_WEBHOOK to route pre-releases to a separate Discord channel."
        if checklist is not None and note not in checklist:
            checklist.append(note)
    if include_dispatch:
        secret_name = _resolve_dispatch_secret_name(options, checklist)
        if secret_name:
            lines.append(f"      dispatch_token: ${{{{ secrets.{secret_name} }}}}")
    return "\n".join(lines) + "\n"


def _build_publish_target_input_yaml(want_testpypi: bool) -> str:
    opts = ["build-only", *(["testpypi"] if want_testpypi else []), "pypi"]
    opts_yaml = "".join(f"          - {opt}\n" for opt in opts)
    return (
        "      target:\n"
        '        description: "Publish target (build-only, testpypi, or pypi)"\n'
        "        required: true\n"
        "        type: choice\n"
        "        default: build-only\n"
        "        options:\n"
        f"{opts_yaml}"
    )


def _build_testpypi_job_yaml(enabled: bool, needs_expr: str) -> str:
    if not enabled:
        return ""
    pre_guard = (
        "needs.log-release.result != 'failure' && needs.log-release.result != 'cancelled' && "
        if "log-release" in needs_expr
        else ""
    )
    return (
        "\n  publish-testpypi:\n"
        f"    needs: {needs_expr}\n"
        f"    if: always() && !cancelled() && {pre_guard}needs.build.result == 'success' && github.event_name == 'workflow_dispatch' && inputs.target == 'testpypi'\n"
        "    runs-on: ubuntu-latest\n"
        "    permissions:\n"
        "      id-token: write\n"
        "    environment:\n"
        "      name: testpypi\n"
        "    steps:\n"
        "      - uses: actions/download-artifact@v4\n"
        "        with:\n"
        "          name: release-dists\n"
        "          path: dist/\n"
        "      - uses: pypa/gh-action-pypi-publish@release/v1\n"
        "        with:\n"
        "          repository-url: https://test.pypi.org/legacy/\n"
        "          packages-dir: dist/\n"
    )


_EMBEDDED_PYTHON_INSTALL_LINES = (
    '          curl -fsSL "https://www.python.org/ftp/python/${PY_EMBED_VER}/python-${PY_EMBED_VER}-embed-amd64.zip" -o "$RUNNER_TEMP/python-embed.zip"\n'
    '          unzip -q "$RUNNER_TEMP/python-embed.zip" -d "$PORT_ROOT/runtime/python"\n'
    '          PTH_FILE=$(find "$PORT_ROOT/runtime/python" -maxdepth 1 -name \'python*._pth\' | head -n 1)\n'
    '          if [ -n "$PTH_FILE" ]; then\n'
    '            sed -i \'s/^#import site/import site/\' "$PTH_FILE"\n'
    '            printf \'\\n../..\\n\' >> "$PTH_FILE"\n'
    '          fi\n'
)

_SELF_HOSTED_UPDATE_MAJOR_TAG_JOB = (
    '  update-major-tag:\n'
    '    needs: [log-release]\n'
    '    if: >-\n'
    '      always() && !cancelled() && (\n'
    "        (github.event_name == 'release' && !github.event.release.draft && !github.event.release.prerelease) ||\n"
    "        (needs.log-release.result == 'success' &&\n"
    "          github.event_name == 'workflow_dispatch' &&\n"
    '          inputs.draft != true &&\n'
    '          inputs.prerelease != true &&\n'
    "          needs.log-release.outputs.tag != '')\n"
    '      )\n'
    '    runs-on: ubuntu-latest\n'
    '    timeout-minutes: 3\n'
    '    permissions:\n'
    '      contents: write\n'
    '    steps:\n'
    '      - uses: actions/checkout@v6\n'
    '        with:\n'
    '          persist-credentials: false\n'
    '      - name: Update floating major tag (e.g. U0)\n'
    '        env:\n'
    '          GH_TOKEN: ${{ github.token }}\n'
    "          TAG: ${{ github.event_name == 'release' && github.event.release.tag_name || needs.log-release.outputs.tag }}\n"
    '        run: python3 scripts/update_major_tag.py\n'
)


def _resolve_bundle_config_path(options: dict) -> str:
    explicit = str(options.get("bundle_config") or "").strip()
    if explicit:
        return explicit
    return ".release_bundle.json" if bool(options.get("manage_release_bundle", False)) else ""


def _log_release_extra_with_lines(
    options: dict,
    *,
    allow_tag_override: bool = False,
    include_bundle_config: bool = True,
    emit_sha256: bool = True,
    include_dispatch: bool = True,
) -> list[str]:
    lines: list[str] = []
    if allow_tag_override:
        lines.append("      tag_override: ${{ github.event_name == 'workflow_dispatch' && inputs.tag || '' }}")
    if bool(options.get("generate_release_notes", False)):
        lines.append("      generate_release_notes: true")
    if bool(options.get("generate_changelog", False)):
        lines.append("      generate_changelog: true")
    bundle_cfg = _resolve_bundle_config_path(options) if include_bundle_config else ""
    if bundle_cfg:
        lines.append(f"      bundle_config: {_yaml_quote(bundle_cfg)}")
    asset_files = str(options.get("asset_files") or "").strip()
    if asset_files:
        if "\n" in asset_files:
            lines.append("      asset_files: |\n" + _indent_block(asset_files, 8))
        else:
            lines.append(f"      asset_files: {_yaml_quote(asset_files)}")
    if emit_sha256 and bool(options.get("generate_sha256", False)):
        lines.append("      generate_sha256: true")
    if not bool(options.get("update_draft", True)):
        lines.append("      update_draft: false")
    if bool(options.get("update_major_tag", False)):
        lines.append("      update_major_tag: true")
    if allow_tag_override and (bundle_cfg or asset_files):
        lines.append("      reupload_assets: ${{ github.event_name == 'workflow_dispatch' && inputs.reupload_assets || false }}")
    if include_dispatch:
        _append_dispatch_with_lines(lines, options)
    return lines


def _build_log_release_secrets_block(options: dict, checklist: list[str] | None = None) -> str:
    secret_name = _resolve_dispatch_secret_name(options, checklist)
    if not secret_name:
        return ""
    return f"    secrets:\n      dispatch_token: ${{{{ secrets.{secret_name} }}}}\n"


def _build_tag_dispatch_inputs_yaml(allow_tag: bool, has_assets: bool) -> str:
    if not allow_tag:
        return ""
    reupload_yaml = (
        "      reupload_assets:\n"
        '        description: "Rebuild and overwrite assets on an existing release"\n'
        "        required: false\n"
        "        type: boolean\n"
        "        default: false\n"
        if has_assets else ""
    )
    return (
        "      tag:\n"
        '        description: "Optional tag override (leave blank for latest log entry)"\n'
        "        required: false\n"
        "        type: string\n"
        '        default: ""\n'
        f"{reupload_yaml}"
    )


def _build_self_hosted_assets_job(options: dict) -> str:
    include_portable = bool(options.get("build_portable_bundle", True))
    portable_step = (
        '      - name: Build Windows portable Hub bundle (embedded Python)\n'
        '        env:\n'
        '          TAG: ${{ needs.log-release.outputs.tag }}\n'
        '          PY_EMBED_VER: "3.12.9"\n'
        '        run: |\n'
        '          set -euo pipefail\n'
        '          STAGE="$RUNNER_TEMP/portable_stage"\n'
        '          rm -rf "$STAGE"\n'
        '          mkdir -p "$STAGE"\n'
        '          unzip -q "$RUNNER_TEMP/azu-workflows-local-tools-$TAG.zip" -d "$STAGE"\n'
        '          PORT_ROOT="$STAGE/azu-workflows-hub-win64-portable-$TAG"\n'
        '          if [ -d "$STAGE/azu-workflows-local-tools-$TAG" ]; then\n'
        '            mv "$STAGE/azu-workflows-local-tools-$TAG" "$PORT_ROOT"\n'
        '          else\n'
        '            mkdir -p "$PORT_ROOT"\n'
        '            find "$STAGE" -mindepth 1 -maxdepth 1 ! -name "azu-workflows-hub-win64-portable-$TAG" -exec mv {} "$PORT_ROOT"/ \\;\n'
        '          fi\n'
        '          mkdir -p "$PORT_ROOT/runtime/python"\n'
        + _EMBEDDED_PYTHON_INSTALL_LINES
        + '          test -f "$PORT_ROOT/azu_hub.bat"\n'
        '          test -f "$PORT_ROOT/runtime/python/python.exe"\n'
        '          (cd "$STAGE" && zip -qr "$RUNNER_TEMP/azu-workflows-hub-win64-portable-$TAG.zip" "azu-workflows-hub-win64-portable-$TAG")\n'
    ) if include_portable else ""
    sha_targets = (
        '"azu-workflows-local-tools-$TAG.zip" "azu-workflows-hub-win64-portable-$TAG.zip"'
        if include_portable else '"azu-workflows-local-tools-$TAG.zip"'
    )
    portable_upload = '          "$RUNNER_TEMP/azu-workflows-hub-win64-portable-$TAG.zip"\n' if include_portable else ""
    return (
        '  release-assets:\n'
        '    needs: [log-release]\n'
        '    if: >-\n'
        "      needs.log-release.outputs.tag != '' &&\n"
        "      (needs.log-release.outputs.created == 'true' || needs.log-release.outputs.updated == 'true' || github.event_name == 'workflow_dispatch')\n"
        '    runs-on: ubuntu-latest\n'
        '    timeout-minutes: 5\n'
        '    permissions:\n'
        '      contents: write\n'
        '    steps:\n'
        '      - uses: actions/checkout@v6\n'
        '        with:\n'
        '          persist-credentials: false\n'
        '      - uses: actions/setup-python@v5\n'
        '        with:\n'
        '          python-version: "3.12"\n'
        '      - name: Build external local-tools bundle\n'
        '        env:\n'
        '          TAG: ${{ needs.log-release.outputs.tag }}\n'
        '        run: >\n'
        '          python scripts/build_release_bundle.py\n'
        '          --tag "$TAG"\n'
        '          --out "$RUNNER_TEMP/azu-workflows-local-tools-$TAG.zip"\n'
        + portable_step
        + '      - name: Generate SHA256SUMS.txt\n'
        '        env:\n'
        '          TAG: ${{ needs.log-release.outputs.tag }}\n'
        '        run: |\n'
        f'          (cd "$RUNNER_TEMP" && sha256sum {sha_targets} > SHA256SUMS.txt)\n'
        '      - name: Upload bundles & checksums to GitHub Release\n'
        '        env:\n'
        '          GH_TOKEN: ${{ github.token }}\n'
        '          TAG: ${{ needs.log-release.outputs.tag }}\n'
        '        run: >\n'
        '          gh release upload "$TAG"\n'
        '          "$RUNNER_TEMP/azu-workflows-local-tools-$TAG.zip"\n'
        + portable_upload
        + '          "$RUNNER_TEMP/SHA256SUMS.txt"\n'
        '          --clobber\n'
        '\n'
        + _SELF_HOSTED_UPDATE_MAJOR_TAG_JOB
    )



def _build_external_portable_bundle_job(options: dict, checklist: list[str] | None = None) -> str:
    """Build optional Windows portable bundle job (embedded Python) for external repos."""
    if not bool(options.get("build_portable_bundle", False)):
        return ""
    want_sha = bool(options.get("generate_sha256", False))
    if checklist is not None:
        checklist.append(
            "Windows portable bundle job packages repo (respecting .gitattributes export-ignore) with embedded Python 3.12.9 into <repo>-win64-portable-<tag>.zip."
        )
    sha_step = (
        '      - name: Generate portable SHA256\n'
        '        env:\n'
        '          TAG: ${{ needs.log-release.outputs.tag }}\n'
        '          REPO_NAME: ${{ github.event.repository.name }}\n'
        '        run: |\n'
        '          (cd "$RUNNER_TEMP" && sha256sum "${REPO_NAME}-win64-portable-$TAG.zip" > "${REPO_NAME}-win64-portable-$TAG.zip.sha256")\n'
    ) if want_sha else ""
    sha_upload_line = '          "$RUNNER_TEMP/${REPO_NAME}-win64-portable-$TAG.zip.sha256"\n' if want_sha else ""
    return (
        '\n  portable-bundle:\n'
        '    needs: [log-release]\n'
        '    if: >-\n'
        "      needs.log-release.outputs.tag != '' &&\n"
        "      (needs.log-release.outputs.created == 'true' || needs.log-release.outputs.updated == 'true' || github.event_name == 'workflow_dispatch')\n"
        '    runs-on: ubuntu-latest\n'
        '    timeout-minutes: 5\n'
        '    permissions:\n'
        '      contents: write\n'
        '    steps:\n'
        '      - uses: actions/checkout@v6\n'
        '        with:\n'
        '          persist-credentials: false\n'
        '      - name: Build Windows portable bundle (embedded Python)\n'
        '        env:\n'
        '          TAG: ${{ needs.log-release.outputs.tag }}\n'
        '          REPO_NAME: ${{ github.event.repository.name }}\n'
        '          PY_EMBED_VER: "3.12.9"\n'
        '        run: |\n'
        '          set -euo pipefail\n'
        '          PORT_NAME="${REPO_NAME}-win64-portable-$TAG"\n'
        '          STAGE="$RUNNER_TEMP/portable_stage"\n'
        '          PORT_ROOT="$STAGE/$PORT_NAME"\n'
        '          rm -rf "$STAGE"\n'
        '          mkdir -p "$PORT_ROOT/runtime/python"\n'
        '          git archive HEAD | tar -x -C "$PORT_ROOT"\n'
        + _EMBEDDED_PYTHON_INSTALL_LINES
        + '          test -f "$PORT_ROOT/runtime/python/python.exe"\n'
        '          (cd "$STAGE" && zip -qr "$RUNNER_TEMP/${PORT_NAME}.zip" "$PORT_NAME")\n'
        + sha_step
        + '      - name: Upload Windows portable bundle to GitHub Release\n'
        '        env:\n'
        '          GH_TOKEN: ${{ github.token }}\n'
        '          TAG: ${{ needs.log-release.outputs.tag }}\n'
        '          REPO_NAME: ${{ github.event.repository.name }}\n'
        '        run: >\n'
        '          gh release upload "$TAG"\n'
        '          "$RUNNER_TEMP/${REPO_NAME}-win64-portable-$TAG.zip"\n'
        + sha_upload_line
        + '          --clobber\n'
    )


def _build_self_hosted_log_with(
    options: dict, logs_dir: str, tag_prefix: str, draft_yaml: str, pre_yaml: str, *, include_dispatch: bool = True
) -> str:
    title_format = str(options.get("title_format") or "").strip()
    draft_expr = (
        "github.event_name != 'workflow_dispatch' || inputs.draft"
        if draft_yaml == "true"
        else "github.event_name == 'workflow_dispatch' && inputs.draft"
    )
    pre_expr = (
        "github.event_name != 'workflow_dispatch' || inputs.prerelease"
        if pre_yaml == "true"
        else "github.event_name == 'workflow_dispatch' && inputs.prerelease"
    )
    lines = [
        f"      logs_dir: {_yaml_quote(logs_dir)}",
        f"      tag_prefix: {_yaml_quote(tag_prefix)}",
        f"      draft: ${{{{ {draft_expr} }}}}",
        f"      prerelease: ${{{{ {pre_expr} }}}}",
    ]
    if title_format and title_format != "tag":
        lines.append(f"      title_format: {_yaml_quote(title_format)}")
    has_extra_assets = bool(str(options.get("asset_files") or "").strip() or str(options.get("bundle_config") or "").strip())
    lines.extend(_log_release_extra_with_lines(
        options,
        allow_tag_override=bool(options.get("allow_tag_override", False)),
        include_bundle_config=bool(options.get("bundle_config")),
        emit_sha256=has_extra_assets,
        include_dispatch=include_dispatch,
    ))
    lines.extend(_extra_with_lines(options))
    return "\n".join(lines)


def _build_self_hosted_discord_job(
    options: dict, selected: set[str], draft_default: bool, checklist: list[str] | None = None
) -> str:
    tag_expr = "${{ github.event_name == 'release' && github.event.release.tag_name || needs.log-release.outputs.tag }}"
    with_block = "\n".join(_build_discord_with_lines(options, selected, tag_expr, "true", include_dispatch=True))
    push_draft_guard = "          !(github.event_name == 'push') &&\n" if draft_default else ""
    return (
        "\n  discord-notify:\n"
        "    needs: [log-release]\n"
        "    if: >-\n"
        "      always() && !cancelled() && (\n"
        "        github.event_name == 'release' ||\n"
        "        (needs.log-release.result == 'success' &&\n"
        f"{push_draft_guard}"
        "          !(github.event_name == 'workflow_dispatch' && inputs.draft == true) &&\n"
        "          (needs.log-release.outputs.created == 'true' ||\n"
        "            (github.event_name == 'workflow_dispatch' && inputs.send_discord == true)))\n"
        "      )\n"
        "    uses: ./.github/workflows/reusable-discord-release.yml\n"
        "    with:\n"
        f"{with_block}\n"
        f"{_build_discord_secrets_block(options, checklist, include_dispatch=True)}"
    )


def _build_ci_verify_gate(
    options: dict,
    selected: set[str],
    *,
    self_hosted: bool = False,
    non_release_if: str = "",
    checklist: list[str] | None = None,
) -> tuple[str, str]:
    """Return (verify_job_yaml, log_needs_yaml) when CI release gate is enabled."""
    if self_hosted:
        if not bool(options.get("require_ci", True)):
            return "", ""
        return f"  verify:\n{non_release_if}    uses: ./.github/workflows/ci.yml\n\n", "    needs: [verify]\n"
    if not bool(options.get("require_ci", False)):
        return "", ""
    jobs_parts: list[str] = []
    need_ids: list[str] = []
    if "python_ci" in selected:
        jobs_parts.append(f"  verify:\n{non_release_if}    uses: ./.github/workflows/ci.yml\n\n")
        need_ids.append("verify")
    if "node_ci" in selected:
        jobs_parts.append(f"  verify-node:\n{non_release_if}    uses: ./.github/workflows/node-ci.yml\n\n")
        need_ids.append("verify-node")
    if not need_ids:
        return "", ""
    if checklist is not None:
        checklist.append("Release from logs runs local CI verification gate(s) before creating a Release.")
    return "".join(jobs_parts), f"    needs: [{', '.join(need_ids)}]\n"


def _gen_self_hosted_release(
    options: dict, selected: set[str], files: dict[str, str], checklist: list[str], obsolete_files: list[str]
) -> None:
    """Generate unified .github/workflows/release.yml for the self-hosted azu-workflows repo."""
    logs_dir = str(options.get("logs_dir") or "logs").strip()
    tag_prefix = str(options.get("tag_prefix") or "U").strip()
    default_branch = str(options.get("default_branch") or "main").strip()
    draft_default = bool(options.get("draft", False))
    draft_yaml = "true" if draft_default else "false"
    pre_yaml = "true" if bool(options.get("prerelease", False)) else "false"
    include_discord = ("discord" in selected) and bool(options.get("chain_discord_from_log", True))

    log_with_block = _build_self_hosted_log_with(
        options, logs_dir, tag_prefix, draft_yaml, pre_yaml, include_dispatch=not include_discord
    )
    non_release_if = "    if: github.event_name != 'release'\n" if include_discord else ""
    verify_job, log_needs = _build_ci_verify_gate(options, selected, self_hosted=True, non_release_if=non_release_if)
    discord_job = ""
    if include_discord:
        discord_job = _build_self_hosted_discord_job(options, selected, draft_default, checklist)
        checklist.append("Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel.")

    has_extra_assets = bool(str(options.get("asset_files") or "").strip() or str(options.get("bundle_config") or "").strip())
    tag_input_yaml = _build_tag_dispatch_inputs_yaml(bool(options.get("allow_tag_override", False)), has_extra_assets)
    assets_job = _build_self_hosted_assets_job(options)
    files[".github/workflows/release.yml"] = (
        "name: Release & Discord Notify\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{default_branch}]\n"
        "    paths:\n"
        f'      - "{logs_dir}/**"\n'
        + ("  release:\n    types: [published]\n" if include_discord else "")
        + "  workflow_dispatch:\n"
        "    inputs:\n"
        f"{tag_input_yaml}"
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
        "  contents: read\n\n"
        "jobs:\n"
        f"{verify_job}"
        "  log-release:\n"
        f"{log_needs}"
        f"{non_release_if}"
        "    permissions:\n"
        "      contents: write\n"
        "    uses: ./.github/workflows/reusable-log-release.yml\n"
        "    with:\n"
        f"{log_with_block}\n"
        f"{'' if include_discord else _build_log_release_secrets_block(options, checklist)}\n"
        f"{assets_job}"
        f"{discord_job}"
    )
    obsolete_files.extend([
        ".github/workflows/release-from-logs.yml",
        ".github/workflows/discord-release.yml",
    ])
    checklist.append(f"Self-hosted mode uses unified .github/workflows/release.yml (tag prefix: '{tag_prefix}').")
    selected.difference_update({"log_release", "discord"})


def _build_pypi_with_lines(options: dict, *, include_release_tag: bool, logs_dir: str) -> list[str]:
    pkg_name = str(options.get("package_name") or "my_package").strip()
    py_ver = str(options.get("python_version") or "3.12").strip()
    test_cmd = str(options.get("test_command") or "python -m unittest discover -s tests -v").strip()
    exclude_dirs = str(options.get("exclude_dirs") if options.get("exclude_dirs") is not None else "logs").strip()
    env_name = str(options.get("environment_name") or "pypi").strip()
    lines = [f"      package_name: {_yaml_quote(pkg_name)}"]
    if py_ver != "3.12":
        lines.append(f"      python_version: {_yaml_quote(py_ver)}")
    if test_cmd != "python -m unittest discover -s tests -v":
        lines.append(f"      test_command: {_yaml_quote(test_cmd)}")
    ver_chk = str(options.get("version_check_command") or "").strip()
    if ver_chk:
        lines.append(f"      version_check_command: {_yaml_quote(ver_chk)}")
    lines.extend(_extra_with_lines(options))
    if include_release_tag or exclude_dirs != "logs":
        lines.append(f"      exclude_dirs: {_yaml_quote(exclude_dirs)}")
    if include_release_tag:
        lines.append("      release_tag: ${{ needs.log-release.outputs.tag || github.event.release.tag_name }}")
    if env_name != "pypi":
        lines.append(f"      environment_name: {_yaml_quote(env_name)}")
    if options.get("sync_version_from_logs"):
        lines.append("      sync_version_from_logs: true")
        if logs_dir != "logs":
            lines.append(f"      logs_dir: {_yaml_quote(logs_dir)}")
    if bool(options.get("pypi_smoke_import", False)):
        lines.append("      smoke_import: true")
    return lines


def _gen_unified_python_release(
    options: dict, selected: set[str], base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate all-in-one PyPI + log-release (+ optional Discord) workflow."""
    env_name = str(options.get("environment_name") or "pypi").strip()
    logs_dir = str(options.get("logs_dir") or "logs").strip()
    tag_prefix = str(options.get("tag_prefix") or "v").strip()
    default_branch = str(options.get("default_branch") or "main").strip()
    draft = bool(options.get("draft", False))
    prerelease = bool(options.get("prerelease", False))
    chain_discord = bool(options.get("chain_discord_from_log", "discord" in selected))
    title_format = str(options.get("title_format") or "").strip()
    allow_tag = bool(options.get("allow_tag_override", False))
    has_assets = bool(_resolve_bundle_config_path(options) or str(options.get("asset_files") or "").strip())
    log_flag_lines = [
        *(["      draft: true"] if draft else []),
        *(["      prerelease: true"] if prerelease else []),
        *([f"      title_format: {_yaml_quote(title_format)}"] if (title_format and title_format != "tag") else []),
        *_log_release_extra_with_lines(options, allow_tag_override=allow_tag),
    ]
    log_if_expr = (
        "github.event_name == 'push' || (github.event_name == 'workflow_dispatch' && "
        + ("(inputs.tag != '' || inputs.reupload_assets == true))" if has_assets else "inputs.tag != '')")
        if allow_tag else "github.event_name == 'push'"
    )
    log_extra_flags = ("\n".join(log_flag_lines) + "\n") if log_flag_lines else ""

    build_with = _build_pypi_with_lines(options, include_release_tag=True, logs_dir=logs_dir)
    want_testpypi = bool(options.get("enable_testpypi", False))
    if want_testpypi:
        checklist.append("Register TestPyPI Trusted Publisher with workflow 'release.yml' and environment 'testpypi'.")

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
            + _build_discord_secrets_block(options, checklist)
        )
        checklist.append("Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel.")

    verify_job, log_needs = _build_ci_verify_gate(
        options, selected, non_release_if="    if: github.event_name != 'release'\n", checklist=checklist
    )
    verify_ids: list[str] = []
    if log_needs:
        m_needs = re.search(r"\[([^\]]+)\]", log_needs)
        if m_needs:
            verify_ids = [s.strip() for s in m_needs.group(1).split(",") if s.strip()]
    build_needs_list = [*verify_ids, "log-release"]
    build_needs_str = ", ".join(build_needs_list)
    verify_guard = "".join(
        f"needs.{vid}.result != 'failure' && needs.{vid}.result != 'cancelled' && "
        for vid in verify_ids
    )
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
        + _build_publish_target_input_yaml(want_testpypi)
        + _build_tag_dispatch_inputs_yaml(allow_tag, has_assets)
        + "\n"
        "permissions:\n"
        "  contents: write\n\n"
        "jobs:\n"
        f"{verify_job}"
        "  log-release:\n"
        f"{log_needs}"
        f"    if: {log_if_expr}\n"
        f"    uses: {base_uses}/reusable-log-release.yml@{ref}\n"
        "    with:\n"
        f"      logs_dir: {_yaml_quote(logs_dir)}\n"
        f"      tag_prefix: {_yaml_quote(tag_prefix)}\n"
        f"{log_extra_flags}"
        f"{_build_log_release_secrets_block(options, checklist)}\n"
        "  build:\n"
        f"    needs: [{build_needs_str}]\n"
        "    if: |\n"
        f"      always() && !cancelled() && {verify_guard}needs.log-release.result != 'failure' && needs.log-release.result != 'cancelled' && (\n"
        "        (github.event_name == 'push' && needs.log-release.result == 'success' && needs.log-release.outputs.created == 'true') ||\n"
        "        github.event_name == 'release' ||\n"
        "        github.event_name == 'workflow_dispatch'\n"
        "      )\n"
        f"    uses: {base_uses}/reusable-pypi-publish.yml@{ref}\n"
        "    with:\n"
        + "\n".join(build_with) + "\n\n"
        "  publish:\n"
        "    needs: [log-release, build]\n"
        "    if: |\n"
        "      always() && !cancelled() && needs.log-release.result != 'failure' && needs.log-release.result != 'cancelled' && needs.build.result == 'success' && (\n"
        + ("" if (draft or prerelease) else "        (github.event_name == 'push' && needs.log-release.result == 'success' && needs.log-release.outputs.created == 'true') ||\n")
        + "        (github.event_name == 'release' && github.event.action == 'published' && !github.event.release.draft && !github.event.release.prerelease) ||\n"
        "        (github.event_name == 'workflow_dispatch' && inputs.target == 'pypi')\n"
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
        + _build_testpypi_job_yaml(want_testpypi, "[log-release, build]")
        + _build_external_portable_bundle_job(options, checklist)
        + notify_job
    )
    checklist.append(f"Track versions in {logs_dir}/vX.Y/vX.Y.Z/detail.json + update.md (tag prefix: '{tag_prefix}').")
    checklist.append(f"Register PyPI Trusted Publisher for this repo with workflow 'release.yml' and environment '{env_name}'.")
    selected.difference_update({"pypi", "log_release", "discord"})


def _gen_discord_workflow(
    options: dict, selected: set[str], base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate standalone .github/workflows/discord-release.yml."""
    with_block = "\n".join(_build_discord_with_lines(options, selected, "${{ inputs.tag || '' }}", "${{ inputs.send || false }}", include_dispatch=True))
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
        f"{_build_discord_secrets_block(options, checklist, include_dispatch=True)}"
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
    manual_only = bool(options.get("log_release_manual_only", False))
    chain_discord = bool(options.get("chain_discord_from_log", ("discord" in selected) and not manual_only))

    title_format = str(options.get("title_format") or "").strip()
    allow_tag = bool(options.get("allow_tag_override", False))
    has_assets = bool(_resolve_bundle_config_path(options) or str(options.get("asset_files") or "").strip())

    if manual_only:
        manual_inputs = [
            (
                "      draft:\n"
                '        description: "Create as draft release (review before publishing)"\n'
                "        required: false\n"
                "        type: boolean\n"
                f"        default: {'true' if draft else 'false'}"
            ),
            (
                "      prerelease:\n"
                '        description: "Mark as pre-release"\n'
                "        required: false\n"
                "        type: boolean\n"
                f"        default: {'true' if prerelease else 'false'}"
            ),
        ]
        if allow_tag:
            manual_inputs.append(
                "      tag_override:\n"
                '        description: "Optional tag override (leave blank for latest log entry)"\n'
                "        required: false\n"
                "        type: string\n"
                '        default: ""'
            )
            if has_assets:
                manual_inputs.append(
                    "      overwrite_assets:\n"
                    '        description: "Overwrite existing release assets if tag already exists"\n'
                    "        required: false\n"
                    "        type: boolean\n"
                    "        default: false"
                )
        dispatch_block = "  workflow_dispatch:\n    inputs:\n" + "\n".join(manual_inputs) + "\n\n"
        extra_with = _log_release_extra_with_lines(options, allow_tag_override=False)
        flag_lines = [
            *(["      tag_override: ${{ inputs.tag_override || '' }}"] if allow_tag else []),
            *(["      overwrite_assets: ${{ inputs.overwrite_assets == true }}"] if (allow_tag and has_assets) else []),
            "      draft: ${{ inputs.draft }}",
            "      prerelease: ${{ inputs.prerelease }}",
            *([f"      title_format: {_yaml_quote(title_format)}"] if (title_format and title_format != "tag") else []),
            *extra_with,
        ]
        extra_flags = ("\n".join(flag_lines) + "\n") if flag_lines else ""
    else:
        flag_lines = [
            *(["      draft: true"] if draft else []),
            *(["      prerelease: true"] if prerelease else []),
            *([f"      title_format: {_yaml_quote(title_format)}"] if (title_format and title_format != "tag") else []),
            *_log_release_extra_with_lines(options, allow_tag_override=allow_tag),
        ]
        extra_flags = ("\n".join(flag_lines) + "\n") if flag_lines else ""
        dispatch_block = "  workflow_dispatch:\n\n"
        if allow_tag:
            dispatch_block = (
                "  workflow_dispatch:\n"
                "    inputs:\n"
                f"{_build_tag_dispatch_inputs_yaml(True, has_assets)}\n"
            )

    notify_job = ""
    if chain_discord and not draft and not manual_only:
        with_block = "\n".join(_build_discord_with_lines(options, selected, "${{ needs.log-release.outputs.tag }}", "true"))
        notify_job = (
            "\n  notify:\n"
            "    needs: log-release\n"
            "    if: needs.log-release.outputs.created == 'true'\n"
            f"    uses: {base_uses}/reusable-discord-release.yml@{ref}\n"
            "    with:\n"
            f"{with_block}\n"
            f"{_build_discord_secrets_block(options, checklist)}"
        )
        if "Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel." not in checklist:
            checklist.append("Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel.")

    verify_block, log_needs_line = _build_ci_verify_gate(options, selected, checklist=checklist)

    push_block = (
        ""
        if manual_only
        else (
            "  push:\n"
            f"    branches: [{default_branch}]\n"
            "    paths:\n"
            f'      - "{logs_dir}/**"\n'
        )
    )
    files[".github/workflows/release-from-logs.yml"] = (
        "name: Create Release from logs\n\n"
        "on:\n"
        f"{push_block}"
        f"{dispatch_block}"
        "permissions:\n"
        "  contents: write\n\n"
        "jobs:\n"
        f"{verify_block}"
        "  log-release:\n"
        f"{log_needs_line}"
        f"    uses: {base_uses}/reusable-log-release.yml@{ref}\n"
        "    with:\n"
        f"      logs_dir: {_yaml_quote(logs_dir)}\n"
        f"      tag_prefix: {_yaml_quote(tag_prefix)}\n"
        f"{extra_flags}"
        f"{_build_log_release_secrets_block(options, checklist)}"
        f"{_build_external_portable_bundle_job(options, checklist)}"
        f"{notify_job}"
    )
    checklist.append(f"Track versions in {logs_dir}/vX.Y/vX.Y.Z/detail.json + update.md (tag prefix: '{tag_prefix}').")


def _reusable_uses(wf_name: str, base_uses: str, ref: str, self_hosted: bool) -> str:
    """Return local relative reusable workflow path for self-hosted repo, else remote @ref."""
    if self_hosted:
        return f"./.github/workflows/{wf_name}"
    return f"{base_uses}/{wf_name}@{ref}"


def _gen_pypi_workflow(
    options: dict, base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate standalone workflow for Python package publishing without clobbering existing release.yml."""
    self_hosted = bool(options.get("self_hosted"))
    env_name = str(options.get("environment_name") or "pypi").strip()
    logs_d = str(options.get("logs_dir") or "logs").strip()
    with_lines = _build_pypi_with_lines(options, include_release_tag=False, logs_dir=logs_d)
    want_testpypi = bool(options.get("enable_testpypi", False))
    wf_rel = (
        ".github/workflows/pypi-publish.yml"
        if ".github/workflows/release.yml" in files
        else ".github/workflows/release.yml"
    )
    wf_name = wf_rel.rsplit("/", 1)[-1]
    if want_testpypi:
        checklist.append(f"Register TestPyPI Trusted Publisher with workflow '{wf_name}' and environment 'testpypi'.")

    files[wf_rel] = (
        "name: Publish Python package\n\n"
        "on:\n"
        "  release:\n"
        "    types: [published]\n"
        "  workflow_dispatch:\n"
        "    inputs:\n"
        + _build_publish_target_input_yaml(want_testpypi)
        + "\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  build:\n"
        f"    uses: {_reusable_uses('reusable-pypi-publish.yml', base_uses, ref, self_hosted)}\n"
        "    with:\n"
        + "\n".join(with_lines) + "\n\n"
        "  publish:\n"
        "    needs: build\n"
        "    if: (github.event_name == 'release' && github.event.action == 'published' && !github.event.release.draft && !github.event.release.prerelease) || (github.event_name == 'workflow_dispatch' && inputs.target == 'pypi')\n"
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
        + _build_testpypi_job_yaml(want_testpypi, "build")
    )
    checklist.append(
        f"Register PyPI Trusted Publisher for this repo with workflow '{wf_name}' and environment '{env_name}'."
    )


def _inspection_gate_with_lines(options: dict) -> list[str]:
    """Emit non-default inspection gate inputs for reusable-pages-deploy / reusable-python-ci."""
    lines: list[str] = []
    text_enabled = options.get("check_text_encoding") is not False
    if not text_enabled:
        lines.append("      check_text_encoding: false")
    elif bool(options.get("strict_text_warnings", False)):
        lines.append("      strict_text_warnings: true")
    guard_enabled = options.get("check_repo_guard") is not False
    if not guard_enabled:
        lines.append("      check_repo_guard: false")
    else:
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
    py_matrix = str(options.get("ci_python_versions") or "").strip()
    if py_matrix:
        with_lines.append(f"      python_versions: {_yaml_quote(py_matrix)}")
    os_matrix = str(options.get("ci_os_list") or "").strip()
    if os_matrix:
        with_lines.append(f"      os_list: {_yaml_quote(os_matrix)}")
    if req_file:
        with_lines.append(f"      requirements_file: {_yaml_quote(req_file)}")
    if install_editable:
        with_lines.append("      install_editable: true")
    if compile_paths != ".":
        with_lines.append(f"      compile_paths: {_yaml_quote(compile_paths)}")
    with_lines.extend(_inspection_gate_with_lines(options))
    if bool(options.get("ci_run_ruff", False)):
        with_lines.append("      run_ruff: true")
    if bool(options.get("ci_run_pip_audit", False)):
        with_lines.append("      run_pip_audit: true")
    if test_cmd != "python -m unittest discover -s tests":
        if "\n" in test_cmd:
            with_lines.append("      test_command: |\n" + _indent_block(test_cmd, 8))
        else:
            with_lines.append(f"      test_command: {_yaml_quote(test_cmd)}")
    raw_timeout = str(options.get("ci_timeout_minutes") or "").strip()
    if raw_timeout:
        try:
            tm_val = int(raw_timeout)
            if tm_val > 0 and tm_val != 10:
                with_lines.append(f"      timeout_minutes: {tm_val}")
        except ValueError:
            pass
    with_lines.extend(_extra_with_lines(options))

    raw_pi = str(options.get("ci_paths_ignore") or "").strip()
    pi_items = split_list_tokens(raw_pi)
    pi_block = ("    paths-ignore:\n" + "".join(f"      - {_yaml_quote(x)}\n" for x in pi_items)) if pi_items else ""
    secrets_block = ""
    if bool(options.get("ci_alert_webhook", False)):
        with_lines.append("      alert_on_failure: true")
        secrets_block = "    secrets:\n      ALERT_DISCORD_WEBHOOK: ${{ secrets.ALERT_DISCORD_WEBHOOK }}\n"
        checklist.append("Set repository Actions secret ALERT_DISCORD_WEBHOOK for CI failure notifications.")

    with_block = ("    with:\n" + "\n".join(with_lines) + "\n") if with_lines else ""
    files[".github/workflows/ci.yml"] = (
        "name: Python CI\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{branches_yaml}]\n"
        f"{pi_block}"
        "  pull_request:\n"
        f"    branches: [{branches_yaml}]\n"
        f"{pi_block}"
        "  workflow_dispatch:\n"
        "  workflow_call:\n\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  ci:\n"
        f"    uses: {base_uses}/reusable-python-ci.yml@{ref}\n"
        f"{with_block}"
        f"{secrets_block}"
    )
    checklist.append("Python CI runs syntax compile check, text/encoding gate, repo guard, and unit tests on push/PR.")


def _pages_extra_with_and_secrets(options: dict, checklist: list[str]) -> tuple[list[str], str]:
    lines: list[str] = []
    if bool(options.get("pages_dry_run", False)):
        lines.append("      dry_run: true")
    if bool(options.get("check_exif", False)):
        lines.append("      check_exif: true")
        if bool(options.get("strict_exif", False)):
            lines.append("      strict_exif: true")
    if bool(options.get("check_webp", False)):
        lines.append("      check_webp: true")
        raw_kb = str(options.get("webp_warn_kb") or "").strip()
        if raw_kb:
            try:
                kb_val = int(raw_kb)
                if kb_val > 0 and kb_val != 500:
                    lines.append(f"      webp_warn_kb: {kb_val}")
            except ValueError:
                pass
        if bool(options.get("strict_webp", False)):
            lines.append("      strict_webp: true")
    req_files = str(options.get("required_site_files") or "").strip()
    if bool(options.get("site_health_check", False)) or req_files:
        lines.append("      site_health_check: true")
    if req_files:
        if "\n" in req_files:
            lines.append("      required_site_files: |\n" + _indent_block(req_files, 8))
        else:
            lines.append(f"      required_site_files: {_yaml_quote(req_files)}")
    notify_pages = bool(options.get("notify_pages_deploy", False))
    if notify_pages:
        lines.append("      notify_pages_deploy: true")

    sec_lines: list[str] = []
    if bool(options.get("use_gh_sync_token", False)):
        sec_lines.append("      GH_SYNC_TOKEN: ${{ secrets.GH_SYNC_TOKEN }}")
        checklist.append("Set repository Actions secret GH_SYNC_TOKEN (read-only PAT for cross-repo sync).")
    if bool(options.get("pages_alert_webhook", False)):
        lines.append("      alert_on_failure: true")
        sec_lines.append("      ALERT_DISCORD_WEBHOOK: ${{ secrets.ALERT_DISCORD_WEBHOOK }}")
        note = "Set repository Actions secret ALERT_DISCORD_WEBHOOK for CI/Pages failure alerts."
        if note not in checklist:
            checklist.append(note)
    if notify_pages:
        sec_lines.append("      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}")
        note_dc = "Set repository-level Actions secret DISCORD_WEBHOOK for this repo's Discord channel."
        if note_dc not in checklist:
            checklist.append(note_dc)
    sec_block = ("    secrets:\n" + "\n".join(sec_lines) + "\n") if sec_lines else ""
    return lines, sec_block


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
    raw_disp = str(options.get("pages_dispatch_types") or "").strip()
    disp_types = [t.strip() for t in re.split(r"[\s,]+", raw_disp) if t.strip()]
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
    pg_extra, secrets_block = _pages_extra_with_and_secrets(options, checklist)
    with_lines.extend(pg_extra)
    with_lines.extend(_extra_with_lines(options))
    force_expr = (
        "github.event_name == 'workflow_dispatch' && inputs.deploy && inputs.skip_github != true"
        if has_skip_gh else
        "github.event_name == 'workflow_dispatch' && inputs.deploy"
    )
    with_lines.append(f"      force_deploy: ${{{{ {force_expr} }}}}")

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
        + (
            "  repository_dispatch:\n"
            f"    types: [{', '.join(disp_types)}]\n"
            if disp_types else ""
        )
        + "\n"
        "permissions:\n"
        "  contents: read\n"
        "  actions: read\n"
        "  pages: write\n"
        "  id-token: write\n\n"
        "concurrency:\n"
        "  group: site-pages-${{ github.ref }}\n"
        f"  cancel-in-progress: ${{{{ github.ref != 'refs/heads/{deploy_branch}' }}}}\n\n"
        "jobs:\n"
        "  pages:\n"
        f"    uses: {_reusable_uses('reusable-pages-deploy.yml', base_uses, ref, bool(options.get('self_hosted')))}\n"
        "    with:\n"
        + "\n".join(with_lines) + "\n"
        + secrets_block
    )
    checklist.append("In repository Settings -> Pages, set Build and deployment source to 'GitHub Actions'.")




def _gen_node_ci_workflow(
    options: dict, base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate .github/workflows/node-ci.yml calling reusable-node-ci.yml."""
    branch = str(options.get("default_branch") or "main").strip()
    node_ver = str(options.get("node_ci_version") or "22").strip()
    pm = str(options.get("node_ci_pm") or "npm").strip()
    if pm not in ("npm", "pnpm", "yarn"):
        pm = "npm"
    work_dir = str(options.get("node_ci_workdir") or ".").strip() or "."
    install_cmd = str(options.get("node_ci_install_cmd") or "").strip()
    lint_cmd = str(options.get("node_ci_lint_cmd") or "").strip()
    test_cmd = str(options.get("node_ci_test_cmd") if options.get("node_ci_test_cmd") is not None else "npm test").strip()
    build_cmd = str(options.get("node_ci_build_cmd") or "").strip()

    with_lines = [f"      node_version: {_yaml_quote(node_ver)}"]
    if pm != "npm":
        with_lines.append(f"      package_manager: {_yaml_quote(pm)}")
    if work_dir != ".":
        with_lines.append(f"      working_directory: {_yaml_quote(work_dir)}")
    if install_cmd:
        with_lines.append(f"      install_command: {_yaml_quote(install_cmd)}")
    if lint_cmd:
        with_lines.append(f"      lint_command: {_yaml_quote(lint_cmd)}")
    with_lines.append(f"      test_command: {_yaml_quote(test_cmd)}")
    if build_cmd:
        with_lines.append(f"      build_command: {_yaml_quote(build_cmd)}")
    with_lines.extend(_inspection_gate_with_lines(options))
    with_lines.extend(_extra_with_lines(options))

    files[".github/workflows/node-ci.yml"] = (
        "name: Node.js CI\n\n"
        "on:\n"
        "  push:\n"
        f"    branches: [{branch}]\n"
        "  pull_request:\n"
        f"    branches: [{branch}]\n"
        "  workflow_dispatch:\n"
        "  workflow_call:\n\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  ci:\n"
        f"    uses: {_reusable_uses('reusable-node-ci.yml', base_uses, ref, bool(options.get('self_hosted')))}\n"
        "    with:\n"
        + "\n".join(with_lines) + "\n"
    )
    checklist.append("Node.js CI (.github/workflows/node-ci.yml) runs on push/PR via reusable-node-ci.yml.")




def _gen_link_check_workflow(
    options: dict, base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate .github/workflows/link-check.yml calling reusable-link-check.yml."""
    target_dir = str(options.get("link_check_target_dir") or ".").strip() or "."
    include_html = bool(options.get("link_check_include_html"))
    strict = bool(options.get("link_check_strict", True))
    strict_warn = bool(options.get("link_check_strict_warn"))
    ignore_paths = str(options.get("link_check_ignore_paths") or "").strip()
    ignore_domains = str(options.get("link_check_ignore_domains") or "").strip()
    schedule_cron = str(
        options.get("link_check_schedule")
        if options.get("link_check_schedule") is not None
        else "0 2 * * 1"
    ).strip()
    discord_alert = bool(options.get("link_check_discord_alert"))

    with_lines = [f"      target_dir: {_yaml_quote(target_dir)}"]
    if include_html:
        with_lines.append("      include_html: true")
    if ignore_paths:
        with_lines.append(f"      ignore_paths: {_yaml_quote(ignore_paths)}")
    if ignore_domains:
        with_lines.append(f"      ignore_domains: {_yaml_quote(ignore_domains)}")
    if not strict:
        with_lines.append("      strict: false")
    if strict_warn:
        with_lines.append("      strict_warn: true")

    on_lines = ["on:"]
    if schedule_cron:
        on_lines.append("  schedule:")
        on_lines.append(f"    - cron: {_yaml_quote(schedule_cron)}")
    on_lines.append("  workflow_dispatch:")

    secrets_block = ""
    if discord_alert:
        secrets_block = (
            "    secrets:\n"
            "      DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}\n"
        )

    files[".github/workflows/link-check.yml"] = (
        "name: Link Check\n\n"
        + "\n".join(on_lines) + "\n\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  link-check:\n"
        f"    uses: {_reusable_uses('reusable-link-check.yml', base_uses, ref, bool(options.get('self_hosted')))}\n"
        "    with:\n"
        + "\n".join(with_lines) + "\n"
        + secrets_block
    )
    checklist.append("Link Check (.github/workflows/link-check.yml) scans Markdown/HTML links via reusable-link-check.yml.")



def _gen_wiki_sync_workflow(
    options: dict, base_uses: str, ref: str, files: dict[str, str], checklist: list[str]
) -> None:
    """Generate .github/workflows/wiki-sync.yml calling reusable-wiki-sync.yml."""
    docs_dir = str(options.get("wiki_docs_dir") or "docs").strip() or "docs"
    sync_readme = bool(options.get("wiki_sync_readme", True))
    gen_sidebar = bool(options.get("wiki_generate_sidebar", True))
    exclude_patterns = str(options.get("wiki_exclude_patterns") or "").strip()
    rewrite_images = bool(options.get("wiki_rewrite_images", True))
    branch = str(options.get("default_branch") or "main").strip() or "main"

    with_lines = [f"      docs_dir: {_yaml_quote(docs_dir)}"]
    if not sync_readme:
        with_lines.append("      sync_readme: false")
    if not gen_sidebar:
        with_lines.append("      generate_sidebar: false")
    if exclude_patterns:
        with_lines.append(f"      exclude_patterns: {_yaml_quote(exclude_patterns)}")
    if not rewrite_images:
        with_lines.append("      rewrite_images: false")
    py_ver = str(options.get("wiki_python_version") or "3.12").strip() or "3.12"
    if py_ver != "3.12":
        with_lines.append(f"      python_version: {_yaml_quote(py_ver)}")

    paths_lines = [f"      - {_yaml_quote(docs_dir.rstrip('/') + '/**/*.md')}"]
    if sync_readme:
        paths_lines.append('      - "README.md"')

    files[".github/workflows/wiki-sync.yml"] = (
        "name: Wiki Sync\n\n"
        "on:\n"
        "  push:\n"
        "    branches:\n"
        f"      - {_yaml_quote(branch)}\n"
        "    paths:\n"
        + "\n".join(paths_lines) + "\n"
        "  workflow_dispatch:\n\n"
        "permissions:\n"
        "  contents: write\n\n"
        "jobs:\n"
        "  wiki-sync:\n"
        f"    uses: {_reusable_uses('reusable-wiki-sync.yml', base_uses, ref, bool(options.get('self_hosted')))}\n"
        "    with:\n"
        + "\n".join(with_lines) + "\n"
    )
    checklist.append("Wiki Sync (.github/workflows/wiki-sync.yml) syncs Markdown docs to GitHub Wiki via reusable-wiki-sync.yml.")

def _gen_dependabot_config(
    options: dict, selected: set[str], files: dict[str, str], checklist: list[str]
) -> None:
    """Generate .github/dependabot.yml for GitHub Actions and active package ecosystems."""
    interval = str(options.get("dependabot_interval") or "weekly").strip()
    if interval not in ("daily", "weekly", "monthly"):
        interval = "weekly"
    ecosystems = ["github-actions"]
    want_pip = bool(options.get("dependabot_pip")) or bool(
        {"python_ci", "pypi"} & selected or str(options.get("requirements_file") or "").strip()
    )
    want_npm = bool(options.get("dependabot_npm")) or bool(
        "node_ci" in selected or str(options.get("pages_node_version") or "").strip()
    )
    if want_pip:
        ecosystems.append("pip")
    if want_npm:
        ecosystems.append("npm")

    blocks = []
    for eco in ecosystems:
        blocks.append(
            f'  - package-ecosystem: "{eco}"\n'
            '    directory: "/"\n'
            "    schedule:\n"
            f'      interval: "{interval}"\n'
            "    open-pull-requests-limit: 5\n"
        )
    files[".github/dependabot.yml"] = "version: 2\nupdates:\n" + "\n".join(blocks)
    checklist.append(f"Dependabot (.github/dependabot.yml) monitors {', '.join(ecosystems)} ({interval}).")




def _gen_community_files(options: dict, files: dict[str, str], checklist: list[str]) -> None:
    """Generate Issue/PR templates and SECURITY.md for open-source repositories."""
    owner_repo = str(options.get("owner_repo") or "").strip() or "OWNER/REPO"
    files[".github/ISSUE_TEMPLATE/bug_report.md"] = (
        "---\n"
        "name: Bug Report\n"
        "about: Report a reproducible bug or unexpected behavior\n"
        "title: '[BUG] '\n"
        "labels: bug\n"
        "---\n\n"
        "### Describe the bug\n"
        "A clear and concise description of what happened.\n\n"
        "### Steps to reproduce\n"
        "1. ...\n2. ...\n\n"
        "### Expected behavior\n"
        "What you expected to happen.\n\n"
        "### Environment\n"
        "- OS: \n- Version / Commit: \n"
    )
    files[".github/ISSUE_TEMPLATE/feature_request.md"] = (
        "---\n"
        "name: Feature Request\n"
        "about: Suggest an improvement or new capability\n"
        "title: '[FEATURE] '\n"
        "labels: enhancement\n"
        "---\n\n"
        "### Summary\n"
        "Describe the feature or improvement you would like.\n\n"
        "### Motivation / Use case\n"
        "Why is this helpful?\n"
    )
    files[".github/PULL_REQUEST_TEMPLATE.md"] = (
        "## Summary\n"
        "- Describe what changed and why.\n\n"
        "## Checklist\n"
        "- [ ] Tests / local checks pass\n"
        "- [ ] No sensitive files, original assets (`*_ori.*`), or unintended secrets included\n"
        "- [ ] Changelog / docs updated if applicable\n"
    )
    files["SECURITY.md"] = (
        f"# Security Policy ({owner_repo})\n\n"
        "## Reporting a Vulnerability\n"
        "Please do **not** open a public GitHub issue for security vulnerabilities.\n"
        "Instead, report them privately via GitHub Security Advisories or contact the repository maintainer directly.\n"
    )
    checklist.append("Community governance templates (.github/ISSUE_TEMPLATE/*, PULL_REQUEST_TEMPLATE.md, SECURITY.md) added.")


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
    if "node_ci" in selected:
        _gen_node_ci_workflow(options, base_uses, ref, files, checklist)
    if "link_check" in selected:
        _gen_link_check_workflow(options, base_uses, ref, files, checklist)
    if "wiki_sync" in selected:
        _gen_wiki_sync_workflow(options, base_uses, ref, files, checklist)
    if "dependabot" in selected:
        _gen_dependabot_config(options, selected, files, checklist)
    if "community" in selected:
        _gen_community_files(options, files, checklist)

    log_files, gi_entries, log_checks = build_log_scaffold(options)
    files.update(log_files)
    checklist.extend(log_checks)

    bat_files, bat_checks = build_dev_bat_scaffold(options)
    files.update(bat_files)
    checklist.extend(bat_checks)

    rel_files, rel_checks = build_release_bundle_files(options)
    files.update(rel_files)
    checklist.extend(rel_checks)
    return {"files": files, "checklist": checklist, "gitignore_entries": gi_entries, "obsolete_files": obsolete_files}


def _read_existing_repo_file(options: dict, opt_key: str, filename: str) -> str:
    """Read an existing root config file from options cache or target_dir."""
    existing = str(options.get(opt_key) or "")
    if not existing and options.get("_target_dir"):
        fp = Path(str(options["_target_dir"])).expanduser() / filename
        if fp.is_file():
            try:
                existing = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                existing = ""
    return existing


def build_release_bundle_files(options: dict) -> tuple[dict[str, str], list[str]]:
    """Generate optional managed .gitattributes (export-ignore), .gitignore, and .release_bundle.json."""
    files: dict[str, str] = {}
    checklist: list[str] = []
    if bool(options.get("manage_gitattributes", False)):
        entries = normalize_export_ignore_entries(options.get("gitattributes_export_ignore"))
        existing = _read_existing_repo_file(options, "_existing_gitattributes", ".gitattributes")
        merged = merge_gitattributes_export_ignore(existing, entries)
        if merged:
            files[".gitattributes"] = merged
            checklist.append(f"Commit .gitattributes ({len(entries)} export-ignore rule(s) slim GitHub Source code archives).")
    if bool(options.get("manage_gitignore", False)):
        gi_entries = normalize_gitignore_entries(options.get("gitignore_entries"))
        existing_gi = _read_existing_repo_file(options, "_existing_gitignore", ".gitignore")
        merged_gi = merge_gitignore_managed_block(existing_gi, gi_entries)
        if merged_gi:
            files[".gitignore"] = merged_gi
            checklist.append(f"Commit .gitignore ({len(gi_entries)} managed ignore rule(s)).")
    if bool(options.get("manage_release_bundle", False)):
        cfg = {
            "zip_name": str(options.get("bundle_zip_name") or "{repo}-{tag}.zip").strip() or "{repo}-{tag}.zip",
            "include_paths": options.get("bundle_include_paths") or "",
            "exclude_globs": options.get("bundle_exclude_globs") or "",
            "wrap_root_dir": bool(options.get("bundle_wrap_root_dir", True)),
            "version_json": bool(options.get("bundle_version_json", False)),
            "sha256": bool(options.get("generate_sha256", False)),
        }
        files[".release_bundle.json"] = render_bundle_config_json(cfg)
        checklist.append("Commit .release_bundle.json to control custom Release ZIP assets.")
    return files, checklist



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
    _wf_root = Path(__file__).resolve().parents[1]
    if str(_wf_root) not in sys.path:
        sys.path.insert(0, str(_wf_root))
    from scripts.log_utils import load_log_templates
    templates = load_log_templates(_wf_root, logs_dir=logs_dir, prefix=prefix)
    files[f"{logs_dir}/_template/update.md"] = templates["update.md"]
    files[f"{logs_dir}/_template/LOG_CONVENTION.md"] = templates["LOG_CONVENTION.md"]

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
    gitignore_added = [] if ".gitignore" in written else ensure_gitignore_entries(root, gitignore_entries or [])
    return {"target_dir": str(root), "written": written, "skipped": skipped, "gitignore_added": gitignore_added}


_DEV_PANEL_TEMPLATE_PATH = Path(__file__).resolve().with_name("templates") / "dev_panel.py.tmpl"


def _load_dev_panel_template() -> str:
    """Load the standalone local dev panel Python template from disk."""
    return _DEV_PANEL_TEMPLATE_PATH.read_text(encoding="utf-8")


_DEV_PANEL_TEMPLATE = _load_dev_panel_template()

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
