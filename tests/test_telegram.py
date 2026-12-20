import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import telegram as bot


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.addCleanup(patch.stopall)
        patch.dict(bot.os.environ, MODEL_ENABLED="1").start()
        patch.object(bot, "STATE", root).start()
        patch.object(bot, "QUEUE", root / "queue.db").start()
        self.db = bot.database()
        self.addCleanup(self.db.close)
        self.repos = {"sample": {"test": ["true"]}}

    def send(self, owner, command):
        with self.db:
            return bot.dispatch(self.db, owner, command, self.repos)

    def test_private_origin(self):
        msg = {"from": {"id": 41, "is_bot": False}, "chat": {"id": 41, "type": "private"},
               "text": "/approve 1"}
        self.assertTrue(bot.authorized(msg, [41]))
        self.assertFalse(bot.authorized(msg, [24]))
        for change in ({"chat": {"id": 41, "type": "group"}}, {"forward_origin": {}},
                       {"via_bot": {}}, {"from": {"id": 41, "is_bot": True}}):
            self.assertFalse(bot.authorized(msg | change, [41]))

    def test_decisions_and_reopen(self):
        self.send(41, "/new sample Run tests")
        self.assertEqual(self.send(24, "/approve 1"), "Unknown job.")
        self.assertEqual(self.send(41, "/approve 1"), "#1 queued.")
        self.assertEqual(self.send(41, "/approve 1"), "Job is queued.")
        self.assertEqual(self.send(24, "/logs 1"), "Unknown job.")
        with sqlite3.connect(bot.QUEUE) as reader:
            self.assertEqual(reader.execute("SELECT state FROM jobs").fetchone()[0], "queued")
        self.assertEqual(self.send(41, "/cancel 1"), "#1 cancelled.")

    def test_local_commands_with_no_model_credential(self):
        with patch.dict(bot.os.environ, MODEL_ENABLED="0"):
            self.assertIn("API enrollment", self.send(41, "/new sample Review files"))
            self.assertIn("/approve", self.send(41, "/diff sample"))
            self.assertEqual(self.send(41, "/repos"), "sample")

    def test_immutable_parent_draft(self):
        source = bot.STATE / "workspaces/sample"
        (source / ".git").mkdir(parents=True)
        (source / "example").write_text("original")
        self.send(41, "/new sample Make a change")
        job = self.db.execute("SELECT * FROM jobs WHERE id=1").fetchone()
        first = bot.draft_for(job)
        (first / "example").write_text("proposed")
        self.assertEqual((source / "example").read_text(), "original")
        self.db.execute("UPDATE jobs SET state='done' WHERE id=1")
        self.send(41, "/test 1")
        second = bot.draft_for(self.db.execute("SELECT * FROM jobs WHERE id=2").fetchone())
        self.assertEqual((second / "example").read_text(), "proposed")
        (second / "example").unlink()
        self.assertEqual((first / "example").read_text(), "proposed")
        self.assertEqual(self.send(24, "/test 1"), "Select your completed job or an authorized repository.")

    def test_job_updates_follow_current_allowlist_and_survive_restart(self):
        self.send(41, "/new sample private task text")
        self.send(24, "/new sample another private task")
        with self.db:
            self.db.execute("UPDATE jobs SET state='running'")
        sent = []

        def deliver(method, **message):
            sent.append((message["chat_id"], message["text"]))

        bot.send_updates(self.db, [41], deliver)
        with sqlite3.connect(bot.QUEUE) as reopened:
            reopened.row_factory = sqlite3.Row
            bot.send_updates(reopened, [41], deliver)
            reopened.execute("UPDATE jobs SET events=30, state='done' WHERE owner=41")
            bot.send_updates(reopened, [41], deliver)
        self.assertEqual(sent, [(41, "#1 running (0 events)."), (41, "#1 done (30 events).")])


if __name__ == "__main__":
    unittest.main()
