"""Offline coverage for the monitoring boundary and the recovery contract."""

import json
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "modules/monitoring"))
from homelab_monitor import heartbeat, metrics, telegram

check = runpy.run_path(ROOT / "hosts/homelab/restore-check.py")["check"]


def sample():
    return {
        "cpu": "15 %",
        "mem": {"MemTotal": 32, "MemAvailable": 20, "SwapTotal": 0, "SwapFree": 0},
        "temp": {"CPU": 50, "NVMe": 45},
        "disk": 15,
        "nvme": "online",
        "free": 85,
        "total": 100,
        "uptime": "1 d",
        "lan": "up",
        "tailscale": "online",
        "snapshot": "abcd1234",
        "Backup": 2,
        "Restore": 2,
        "units": dict.fromkeys(metrics.SERVICES, "aktiv") | dict.fromkeys(metrics.JOBS, "bereit"),
    }


def message(text, owner=42, **fields):
    return {
        "from": {"id": owner, "is_bot": False},
        "chat": {"id": owner, "type": "private"},
        "text": text,
        "message_id": 7,
        **fields,
    }


class Homelab(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "state.json"
        self.api = Mock()
        self.bot = telegram.Monitor(self.file, {42}, self.api)
        self.data = sample()
        self.enterContext(patch.object(telegram, "collect", return_value=self.data))
        self.enterContext(patch("time.sleep"))

    def test_every_command_and_inline_navigation(self):
        commands = ["start", "status", "cpu", "ram", "disk", "uptime", "services", "backups", "network", "help"]
        self.assertEqual(set(telegram.PAGES), set(commands))
        for i, command in enumerate(commands):
            with self.subTest(command=command):
                self.bot.handle({"update_id": 2 * i, "message": message("/" + command)})
                content = self.api.call_args.kwargs
                self.assertTrue(content["protect_content"])
                self.assertIn(telegram.PAGES[command], content["text"])
                self.assertLess(len(content["text"]), 1000)
                for row in content["reply_markup"]["inline_keyboard"]:
                    for button in row:
                        self.assertIn(button["callback_data"].removeprefix("monitor:"), commands)
                self.bot.handle(
                    {
                        "update_id": 2 * i + 1,
                        "callback_query": {
                            "id": "q",
                            "from": message("")["from"],
                            "message": message(""),
                            "data": "monitor:" + command,
                        },
                    }
                )
                self.assertEqual(self.api.call_args.args[0], "editMessageText")
                self.assertEqual(self.api.call_args.kwargs["text"], content["text"])
        self.assertEqual(self.api.call_count, 30)

    def test_private_allowlist_and_callback_scope(self):
        for i, msg in enumerate(
            (
                message("/cpu", 8),
                message("/cpu", chat={"type": "group", "id": 42}),
                message("/cpu", chat={"type": "private", "id": 7}),
                message("/cpu", forward_origin={}),
                message("/cpu", message_thread_id=2),
                message("/cpu", business_connection_id=1),
                message("/cpu", via_bot={}),
                message("/cpu", **{"from": {"id": 42, "is_bot": True}}),
            )
        ):
            self.bot.handle({"update_id": 2 * i, "message": msg})
            self.bot.handle(
                {
                    "update_id": 2 * i + 1,
                    "callback_query": {"id": "q", "from": msg["from"], "message": msg, "data": "monitor:cpu"},
                }
            )
        self.api.assert_not_called()
        self.assertFalse(self.bot.state["alerts"])

    def test_free_text_arguments_and_retired_actions_are_inert(self):
        for i, text in enumerate(
            (
                "do a task",
                "/new",
                "/git",
                "/github",
                "/sync",
                "/merge",
                "/restart sshd",
                "/logs",
                "/approve",
                "/test",
                "/services sshd",
                "/disk;id",
                "/cpu\n/status",
            )
        ):
            self.bot.handle({"update_id": 2 * i, "message": message(text)})
            self.bot.handle(
                {
                    "update_id": 2 * i + 1,
                    "callback_query": {
                        "id": "q",
                        "from": message("")["from"],
                        "message": message(""),
                        "data": "monitor:" + text.lstrip("/"),
                    },
                }
            )
        self.api.assert_not_called()
        telegram.collect.assert_not_called()

    def test_replay_and_allowlist_revocation(self):
        update = {"update_id": 72, "message": message("/start")}
        self.bot.handle(update)
        self.bot.save()
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(set(json.loads(self.file.read_text())), {"offset", "alerts"})
        telegram.Monitor(self.file, {42}, self.api).handle(update)
        self.api.assert_called_once()
        self.assertFalse(telegram.Monitor(self.file, {55}, self.api).state["alerts"])

    def test_alert_grouping_cooldown_hysteresis_and_recovery(self):
        self.bot.handle({"update_id": 1, "message": message("/start")})
        self.api.reset_mock()
        data = self.data
        data["disk"] = 95
        data["temp"]["CPU"] = 92
        data["units"]["sshd.service"] = "inaktiv"
        data["units"]["homelab-restore-check.service"] = "Fehler"
        data["units"]["restic-backups-homelab.service"] = "Fehler"
        data["Backup"] = 38
        self.bot.alert(data, 100)
        self.api.assert_called_once()
        for label in ("Temperatur CPU", "Speicherplatz", "SSH", "Backup überfällig", "Restore", "Backup ·"):
            self.assertIn(label, self.api.call_args.kwargs["text"])
        bot = telegram.Monitor(self.file, {42}, self.api)
        data["disk"] = 88
        data["temp"]["CPU"] = 87
        bot.alert(data, 200)
        self.api.assert_called_once()
        bot.alert(data, 100 + telegram.COOLDOWN)
        self.assertEqual(self.api.call_count, 2)
        bot.alert(sample(), 200 + telegram.COOLDOWN)
        self.assertIn("Wieder normal", self.api.call_args.kwargs["text"])
        bot.alert(sample(), 300 + telegram.COOLDOWN)
        self.assertEqual(self.api.call_count, 3)

    def test_missing_probe_does_not_report_false_recovery(self):
        self.data["temp"] = {}
        self.data["units"]["sshd.service"] = None
        state, text = telegram.notification(self.data, {"Temperatur CPU": 1, "SSH": 1}, 50000)
        self.assertFalse(text)
        self.assertEqual(len(state), 2)
        self.assertIn(metrics.MISSING, metrics.panels(self.data)["cpu"])

    def test_only_fixed_health_fields_are_shown(self):
        with patch.object(
            metrics,
            "probe",
            return_value="Id=sshd.service\nLoadState=loaded\nActiveState=active\nEnvironment=private",
        ):
            self.assertEqual(metrics.units()["sshd.service"], "aktiv")
            self.assertNotIn("private", str(metrics.units()))
            self.assertEqual(metrics.tailscale(), metrics.MISSING)
        with patch.object(
            metrics,
            "probe",
            return_value='{"BackendState":"Running","Self":{"Online":true},"Peer":"private"}',
        ):
            self.assertEqual(metrics.tailscale(), "online")

    def test_heartbeat_requires_local_dashboard_and_services(self):
        target = "https://example.invalid/heartbeat"
        (self.root / "url").write_text(target)
        with (
            patch.dict(os.environ, CREDENTIALS_DIRECTORY=str(self.root)),
            patch("subprocess.run") as service,
            patch("urllib.request.urlopen") as request,
        ):
            service.return_value.returncode = 0
            request.return_value.__enter__.return_value.status = 200
            self.assertTrue(heartbeat.ping(["sshd"]))
            self.assertEqual([c.args[0] for c in request.call_args_list], ["http://127.0.0.1:9090/", target])
            request.reset_mock()
            request.return_value.__enter__.return_value.status = 503
            self.assertFalse(heartbeat.ping(["sshd"]))
            service.return_value.returncode = 1
            self.assertFalse(heartbeat.ping(["sshd"]))
            request.assert_called_once()

    def test_restore_personal_history_without_login_or_diagnostics(self):
        for path in ("home/joel/dev", "var/lib/tailscale", "var/lib/private/homelab-monitor"):
            (self.root / path).mkdir(parents=True)
        for path in ("etc/ssh/ssh_host_ed25519_key", "etc/machine-id", "var/lib/homelab-bootstrap/joel.hash"):
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        state = self.root / "var/lib/private/homelab-monitor/state.json"
        self.file.replace(state)
        check(self.root)
        home = self.root / "home/joel/.codex"
        sessions = home / "sessions/2026/12/23"
        sessions.mkdir(parents=True)
        (sessions / "rollout-2026-12-23T13-22-10-abcd.jsonl").touch()
        check(self.root)
        for name in ("auth.json", "logs_2.sqlite-wal", "config.toml", "unknown"):
            (home / name).touch()
            with self.assertRaisesRegex(ValueError, "runtime"):
                check(self.root)
            (home / name).unlink()
        state.write_text("{}")
        with self.assertRaisesRegex(ValueError, "monitor state"):
            check(self.root)


if __name__ == "__main__":
    unittest.main()
