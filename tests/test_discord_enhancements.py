from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import discord_notify_event, discord_release
from tools import embed_studio, hub_server, init_workflow


class _DummyResponse:
    def __init__(self, status: int = 200, body: bytes = b"") -> None:
        self.status = status
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_DummyResponse":
        return self

    def __exit__(self, *args) -> None:
        return None


class _DummyHandler:
    def __init__(self) -> None:
        self.status_code = None
        self.payload = None


def _run_git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class TestHubSafePull(unittest.TestCase):
    def test_pull_all_managed_repos_ff_only_and_skips_dirty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            remote = base / "remote.git"
            _run_git(base, "init", "--bare", str(remote))

            seed = base / "seed"
            _run_git(base, "clone", str(remote), str(seed))
            _run_git(seed, "config", "user.email", "test@example.com")
            _run_git(seed, "config", "user.name", "Test User")
            (seed / "README.md").write_text("v1\n", encoding="utf-8")
            _run_git(seed, "add", "README.md")
            _run_git(seed, "commit", "-m", "initial")
            _run_git(seed, "push", "-u", "origin", "HEAD")

            clean_behind = base / "clean_behind"
            dirty_behind = base / "dirty_behind"
            _run_git(base, "clone", str(remote), str(clean_behind))
            _run_git(base, "clone", str(remote), str(dirty_behind))

            (seed / "README.md").write_text("v2\n", encoding="utf-8")
            _run_git(seed, "add", "README.md")
            _run_git(seed, "commit", "-m", "second")
            _run_git(seed, "push")

            _run_git(clean_behind, "fetch", "--prune")
            _run_git(dirty_behind, "fetch", "--prune")
            (dirty_behind / "untracked.txt").write_text("local edit\n", encoding="utf-8")
            _run_git(seed, "fetch", "--prune")

            entries = [
                {"repo_name": "clean_behind", "target_dir": str(clean_behind)},
                {"repo_name": "dirty_behind", "target_dir": str(dirty_behind)},
                {"repo_name": "up_to_date", "target_dir": str(seed)},
            ]
            with mock.patch.object(init_workflow, "load_registry", return_value=entries), \
                 mock.patch.object(hub_server, "build_multi_repo_drift_overview", return_value={}):
                res = hub_server.pull_all_managed_repos()

            self.assertTrue(res["ok"])
            self.assertEqual(res["pulled"], 1)
            self.assertEqual(res["skipped"], 2)
            self.assertEqual(res["failed"], 0)
            by_name = {item["repo_name"]: item for item in res["results"]}
            self.assertTrue(by_name["clean_behind"]["ok"])
            self.assertFalse(by_name["clean_behind"]["skipped"])
            self.assertTrue(by_name["dirty_behind"]["skipped"])
            self.assertIn("dirty", by_name["dirty_behind"]["reason"].lower())
            self.assertTrue(by_name["up_to_date"]["skipped"])
            self.assertEqual((clean_behind / "README.md").read_text(encoding="utf-8"), "v2\n")


class TestDiscordWebhookAndRelease(unittest.TestCase):
    def test_send_discord_webhook_retries_on_429_and_returns_message_id(self) -> None:
        err_429 = HTTPError(
            url="https://discord.com/api/webhooks/1/tok",
            code=429,
            msg="Too Many Requests",
            hdrs={"Retry-After": "0.01"},
            fp=io.BytesIO(b'{"message":"You are being rate limited.","retry_after":0.01}'),
        )
        ok_resp = _DummyResponse(status=200, body=b'{"id":"987654321012345678"}')

        with mock.patch.object(discord_release, "urlopen", side_effect=[err_429, ok_resp]) as m_open, \
             mock.patch.object(discord_release.time, "sleep") as m_sleep:
            res = discord_release.send_discord_webhook(
                "https://discord.com/api/webhooks/1/tok",
                {"content": "hi"},
                wait=True,
                max_retries=2,
            )

        self.assertEqual(m_open.call_count, 2)
        self.assertEqual(m_sleep.call_count, 1)
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["message_id"], "987654321012345678")
        req_sent = m_open.call_args_list[0].args[0]
        self.assertIn("wait=true", req_sent.full_url)
        self.assertEqual(req_sent.get_method(), "POST")

    def test_send_discord_webhook_patch_mode_with_message_id_and_thread(self) -> None:
        ok_resp = _DummyResponse(status=200, body=b'{"id":"111222333"}')
        with mock.patch.object(discord_release, "urlopen", return_value=ok_resp) as m_open:
            res = discord_release.send_discord_webhook(
                "https://discord.com/api/webhooks/1/tok",
                {"embeds": []},
                thread_id="555666",
                message_id="111222333",
                wait=True,
            )
        req_sent = m_open.call_args.args[0]
        self.assertEqual(req_sent.get_method(), "PATCH")
        self.assertIn("/messages/111222333", req_sent.full_url)
        self.assertIn("thread_id=555666", req_sent.full_url)
        self.assertEqual(res["message_id"], "111222333")

    def test_delete_discord_webhook_message(self) -> None:
        ok_resp = _DummyResponse(status=204, body=b"")
        with mock.patch.object(discord_release, "urlopen", return_value=ok_resp) as m_open:
            res = discord_release.delete_discord_webhook_message(
                "https://discord.com/api/webhooks/1/tok",
                "111222333",
                thread_id="555666",
            )
        req_sent = m_open.call_args.args[0]
        self.assertEqual(req_sent.get_method(), "DELETE")
        self.assertIn("/messages/111222333", req_sent.full_url)
        self.assertIn("thread_id=555666", req_sent.full_url)
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], 204)

    def test_build_payload_includes_compare_url_footer_link(self) -> None:
        cfg = discord_release.load_config(ROOT / "config/discord_embed.json")
        release = {
            "tag_name": "v1.2.0",
            "name": "v1.2.0",
            "html_url": "https://github.com/AZUSTOCK/demo/releases/tag/v1.2.0",
            "body": "[MINOR] Added compare link support\n- Item A",
            "published_at": "2026-12-14T00:00:00Z",
        }
        payload = discord_release.build_payload(
            release,
            "AZUSTOCK/demo",
            config=cfg,
            compare_url="https://github.com/AZUSTOCK/demo/compare/v1.1.0...v1.2.0",
        )
        desc = payload["embeds"][0]["description"]
        self.assertIn("https://github.com/AZUSTOCK/demo/compare/v1.1.0...v1.2.0", desc)


class TestDiscordNotifyEvents(unittest.TestCase):
    def test_pypi_success_and_link_check_failed_payloads(self) -> None:
        pypi_payload = discord_notify_event.build_pypi_success_payload(
            repo="AZUSTOCK/azucout",
            package="azucout",
            version="v1.0.0",
            dist_count="2",
            run_url="https://github.com/AZUSTOCK/azucout/actions/runs/1",
        )
        embed = pypi_payload["embeds"][0]
        self.assertIn("PYPI PUBLISHED", embed["title"])
        self.assertIn("azucout", embed["description"])
        self.assertIn("https://pypi.org/project/azucout/", embed["url"])

        verified_payload = discord_notify_event.build_pypi_success_payload(
            repo="AZUSTOCK/azucout",
            package="azucout",
            version="v1.0.0",
            dist_count="2",
            stage="verified",
            run_url="https://github.com/AZUSTOCK/azucout/actions/runs/1",
        )
        v_embed = verified_payload["embeds"][0]
        self.assertIn("PYPI BUILD VERIFIED", v_embed["title"])
        self.assertIn("ready for PyPI publish", v_embed["description"])

        lc_payload = discord_notify_event.build_link_check_failed_payload(
            repo="AZUSTOCK/site",
            branch="main",
            broken_count="3",
            run_url="https://github.com/AZUSTOCK/site/actions/runs/2",
        )
        lc_embed = lc_payload["embeds"][0]
        self.assertIn("BROKEN LINKS", lc_embed["title"])
        self.assertTrue(any(f["value"] == "3" for f in lc_embed["fields"]))

    def test_cli_dry_run_for_new_events(self) -> None:
        env = dict(os.environ)
        env["GITHUB_REPOSITORY"] = "AZUSTOCK/demo"
        env["GITHUB_REF_NAME"] = "main"
        for ev_args in (
            ["--event", "pypi_success", "--package", "demo", "--version", "v1.0.0", "--dist-count", "2", "--dry-run"],
            ["--event", "link_check_failed", "--broken-count", "4", "--dry-run"],
        ):
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/discord_notify_event.py"), *ev_args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                check=True,
            )
            parsed = json.loads(proc.stdout)
            self.assertIn("embeds", parsed)


class TestEmbedStudioWebhookEndpoints(unittest.TestCase):
    def test_ep_test_and_delete_webhook_message(self) -> None:
        captured = {}

        def fake_send_json(_handler, payload, status=200):
            captured["status"] = int(status)
            captured["payload"] = payload

        with mock.patch.object(embed_studio.tool_runtime, "send_json", side_effect=fake_send_json), \
             mock.patch.object(
                 embed_studio.discord_release,
                 "send_discord_webhook",
                 return_value={"status": 200, "message_id": "444555666"},
             ) as m_send:
            embed_studio._ep_test_webhook(
                _DummyHandler(),
                {
                    "webhook_url": "https://discord.com/api/webhooks/1/tok",
                    "thread_id": "777",
                    "payload": {"content": "hello"},
                },
            )
        self.assertEqual(captured["status"], 200)
        self.assertEqual(captured["payload"]["message_id"], "444555666")
        self.assertTrue(m_send.call_args.kwargs.get("wait"))

        captured.clear()
        with mock.patch.object(embed_studio.tool_runtime, "send_json", side_effect=fake_send_json), \
             mock.patch.object(
                 embed_studio.discord_release,
                 "delete_discord_webhook_message",
                 return_value={"ok": True, "status": 204, "message_id": "444555666"},
             ) as m_del:
            embed_studio._ep_delete_webhook_message(
                _DummyHandler(),
                {
                    "webhook_url": "https://discord.com/api/webhooks/1/tok",
                    "thread_id": "777",
                    "message_id": "444555666",
                },
            )
        self.assertEqual(captured["status"], 200)
        self.assertTrue(captured["payload"]["ok"])
        self.assertEqual(captured["payload"]["status"], 204)
        m_del.assert_called_once()


class TestReusableWorkflowContracts(unittest.TestCase):
    def test_workflows_expose_discord_enhancement_inputs_and_secrets(self) -> None:
        dr = yaml.safe_load((ROOT / ".github/workflows/reusable-discord-release.yml").read_text(encoding="utf-8"))
        wc = dr[True]["workflow_call"]
        self.assertIn("message_id", wc["inputs"])
        self.assertIn("compare_url", wc["inputs"])
        self.assertIn("previous_tag", wc["inputs"])
        self.assertIn("message_id", wc["outputs"])

        pypi = yaml.safe_load((ROOT / ".github/workflows/reusable-pypi-publish.yml").read_text(encoding="utf-8"))
        pwc = pypi[True]["workflow_call"]
        self.assertIn("DISCORD_WEBHOOK", pwc["secrets"])
        self.assertIn("discord_thread_id", pwc["inputs"])

        lc = yaml.safe_load((ROOT / ".github/workflows/reusable-link-check.yml").read_text(encoding="utf-8"))
        lwc = lc[True]["workflow_call"]
        self.assertIn("DISCORD_WEBHOOK", lwc["secrets"])
        self.assertIn("discord_thread_id", lwc["inputs"])


if __name__ == "__main__":
    unittest.main()
