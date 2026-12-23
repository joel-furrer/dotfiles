"""Exercise the host recovery contract without any live credentials or network."""

import contextlib
import os
import runpy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
check = runpy.run_path(ROOT / "hosts/homelab/restore-check.py")["check"]
ping = runpy.run_path(ROOT / "modules/monitoring/heartbeat.py")["ping"]


class Homelab(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_recover_active_services(self):
        stage = self.root / "var/cache/homelab-snapshot"
        runtime = stage / "homelab-agent/sessions/1/runtime"
        queue = stage / "homelab-telegram/queue.sqlite"
        imported = self.root / "var/lib/homelab-import" / ("a" * 40)
        for folder in (
            self.root / "home/joel/dev",
            self.root / "var/lib/tailscale",
            imported,
            queue.parent,
            runtime / "sessions",
            runtime.parent / "work/.git",
        ):
            folder.mkdir(parents=True)
        for file in ("etc/ssh/ssh_host_ed25519_key", "etc/machine-id", "var/lib/homelab-bootstrap/joel.hash"):
            path = self.root / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        with contextlib.closing(sqlite3.connect(queue)) as db:
            db.executescript("""
                CREATE TABLE rooms(id INTEGER PRIMARY KEY, thread TEXT, removed INTEGER);
                INSERT INTO rooms VALUES(1, 'example', 0);
                CREATE TABLE imports(sha TEXT);
            """)
            db.execute("INSERT INTO imports VALUES(?)", (imported.name,))
            db.commit()
        check(self.root)
        log = runtime / "logs_2.sqlite-wal"
        log.touch()
        with self.assertRaisesRegex(ValueError, "diagnostics"):
            check(self.root)
        log.unlink()
        imported.rmdir()
        with self.assertRaisesRegex(ValueError, "imported repository"):
            check(self.root)
        queue.unlink()
        with self.assertRaisesRegex(ValueError, "Telegram database"):
            check(self.root)

    def test_heartbeat_checks_dashboard_before_notification(self):
        target = "https://example.invalid/heartbeat"
        (self.root / "url").write_text(target)
        with (
            patch.dict(os.environ, CREDENTIALS_DIRECTORY=str(self.root)),
            patch("subprocess.run") as service,
            patch("urllib.request.urlopen") as request,
        ):
            service.return_value.returncode = 0
            request.return_value.__enter__.return_value.status = 200
            self.assertTrue(ping(["sshd"]))
            self.assertEqual([c.args[0] for c in request.call_args_list], ["http://127.0.0.1:9090/", target])
            request.reset_mock()
            request.return_value.__enter__.return_value.status = 503
            self.assertFalse(ping(["sshd"]))
            self.assertEqual(request.call_count, 1)
            service.return_value.returncode = 1
            self.assertFalse(ping(["sshd"]))
            self.assertEqual(request.call_count, 1)


if __name__ == "__main__":
    unittest.main()
