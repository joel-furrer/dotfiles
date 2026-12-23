import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/codex-telegram"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/monitoring"))
import admin
import github
import operations
import runtime
import sandbox
import store
import telegram as bot


class Conversation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(store, "ROOT", self.root))
        self.db = store.database(self.root / "queue")
        self.addCleanup(self.db.close)
        self.repos = {"scratch": {"privacy": "full", "test": ["true"]}, "second": {"privacy": "restricted"}}
        self.seq = 0
        self.sent = []

    def api(self, method, **payload):
        self.sent.append(payload)
        return {"message_id": len(self.sent)}

    def update(self, body, owner=11, topic=0, button=False, reply=None, **extra):
        self.seq += 1
        sender = {"id": owner, "is_bot": False}
        msg = {
            "from": sender,
            "chat": {"id": owner, "type": "private"},
            "text": body,
            "message_thread_id": topic,
            **extra,
        }
        if reply:
            msg["reply_to_message"] = {"message_id": reply}
        data = (
            {"callback_query": {"from": sender, "message": msg, "data": body}} if button else {"message": msg}
        )
        self.last = dict(data, update_id=self.seq)
        result = bot.consume(self.db, self.last, self.repos, {11, 22})
        return result[1] if result else None

    def first(self, card):
        return card["keyboard"][0][0]["callback_data"]

    def task(self):
        return self.db.execute("SELECT * FROM tasks ORDER BY id DESC").fetchone()

    def test_authorization(self):
        self.assertIsNone(self.update("/new scratch", owner=42))
        for extra in (
            {"forward_origin": {}},
            {"chat": {"type": "group", "id": 11}},
            {"via_bot": {}},
            {"business_connection_id": "1"},
        ):
            self.assertIsNone(self.update("/new scratch", **extra))
        self.assertIsNone(self.db.execute("SELECT * FROM rooms").fetchone())

    def test_callback_scope_replay_and_expiry(self):
        self.update("/new scratch")
        nonce = self.first(self.update("Hello"))
        for owner, topic in ((22, 0), (11, 2)):
            self.update(nonce, owner, topic, True)
            self.assertEqual(self.task()["state"], "pending")
        self.update("!approve 1")
        self.assertEqual(self.task()["state"], "pending")
        self.update(nonce, button=True)
        self.assertEqual(self.task()["state"], "queued")
        self.assertIsNone(bot.consume(self.db, self.last, self.repos, {11}))
        self.assertIn("Abgelaufen", self.update(nonce, button=True)["text"])
        self.update("/cancel")
        self.assertEqual(self.task()["state"], "cancelled")
        expired = self.first(self.update("/retry"))
        self.db.execute("UPDATE buttons SET expires=0")
        self.db.commit()
        self.update(expired, button=True)
        self.assertEqual(self.task()["state"], "pending")

    def test_sessions_and_topics(self):
        self.update("/new scratch", topic=1)
        self.update("/rename Repo", topic=1)
        self.update("/new second", topic=2)
        self.update("/use 1", topic=2)
        self.update("Review", topic=2)
        self.assertEqual(self.task()["room"], 2)
        self.update("/archive", topic=1)
        self.update("/restore 1", topic=1)
        with store.database(self.root / "queue") as reopened:
            self.assertEqual(bot.Chat(reopened, self.repos, 11, 1).room["name"], "Repo")
            self.assertIsNone(bot.Chat(reopened, self.repos, 22, 1).room)
        self.update("/archive", topic=1)
        nonce = self.first(self.update("/delete 1", topic=1))
        self.update(nonce, topic=1, button=True)
        self.assertIn("Abgelaufen", self.update("/restore 1", topic=1)["text"])

    def test_interruption_does_not_requeue(self):
        self.update("/new scratch hello")
        self.db.execute("UPDATE tasks SET state='running'")
        runtime.recover(self.db)
        self.assertEqual(self.task()["state"], "interrupted")
        self.update("/retry")
        self.assertEqual(self.task()["state"], "pending")

    def test_offline_recovery(self):
        self.update("/new scratch")
        key = self.first(self.update("Example"))
        with self.db:
            self.db.execute("INSERT INTO requests(nonce,task) VALUES('unused',1)")
            self.db.execute("INSERT INTO progress(task) VALUES(1)")
        store.invalidate_restored_queue(self.db)
        cutoff = self.db.execute("SELECT cutoff FROM recovery").fetchone()[0]
        self.assertEqual(self.task()["state"], "interrupted")
        self.assertEqual(self.task()["notified"], "interrupted")
        for table in ("requests", "buttons", "progress"):
            self.assertEqual(self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
        self.assertIsNone(self.update("/test", date=cutoff))
        self.assertNotIn("operation", self.update(key, button=True, date=cutoff + 1))
        self.assertEqual(self.task()["state"], "interrupted")
        self.update("/test", date=cutoff + 1)
        self.assertEqual(self.task()["state"], "queued")

    def test_privacy_delivery(self):
        for level in ("restricted", "status-only", "full"):
            self.repos["second"]["privacy"] = level
            self.update("/new second", topic=7)
            self.update("/diff", topic=7)
            with self.db:
                self.db.execute("UPDATE tasks SET state='done',result='example <file>' WHERE state='queued'")
            bot.updates(self.db, self.repos, {11}, self.api)
            last = self.sent[-1]
            self.assertEqual(last["message_thread_id"], 7)
            self.assertEqual("example &lt;file&gt;" in last["text"], level == "full")
            if level == "restricted":
                key = last["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
                self.update(key, topic=7, button=True)
                bot.updates(self.db, self.repos, {11}, self.api)
                self.assertIn("example &lt;file&gt;", self.sent[-1]["text"])
        before = len(self.sent)
        bot.updates(self.db, self.repos, {11}, self.api)
        self.assertEqual(len(self.sent), before)

    def test_filter_and_length(self):
        self.update("/new scratch")
        self.update("ghp_" + "a" * 36)
        self.assertIsNone(self.task())
        sample = "🧪<x>\n" * 2400
        pieces = list(bot.chunks(sample))
        self.assertEqual("".join(pieces), sample)
        self.assertTrue(all(len(p.encode("utf-16-le")) <= 8192 for p in pieces))
        self.update("/branch ../bad")
        self.assertIsNone(self.task())

    def test_isolated_git_sources(self):
        src = self.root / "source"
        src.mkdir()
        (src / ".env").write_text("private")
        (src / "link").symlink_to(src / ".env")
        (src / "tracked").write_text("original")
        for i in (1, 2):
            work = sandbox.workspace({"id": i, "repo": "sample"}, {"source": str(src)})
            self.assertFalse((work / ".env").exists())
            self.assertFalse((work / "link").exists())
            self.assertEqual((work / "tracked").read_text(), "original")
            (work / "tracked").write_text("changed")
        self.assertEqual((src / "tracked").read_text(), "original")

    def test_protocol(self):
        self.update("/new scratch hello")
        with self.db:
            self.db.execute("UPDATE tasks SET state='running'")
        written = []
        room = bot.Chat(self.db, self.repos, 11, 0).room
        rpc = runtime.Protocol(self.db, room, self.task(), "full", written.append)
        rpc.receive({"id": 1, "result": {}})
        with self.assertRaisesRegex(runtime.Failure, "login"):
            rpc.receive({"id": 2, "result": {"account": {"type": "apiKey"}}})
        rpc.receive({"id": 2, "result": {"account": {"type": "chatgpt"}}})
        self.assertEqual(written[-1]["method"], "thread/start")
        thread = "11111111-1111-1111-1111-111111111111"
        rpc.receive({"id": 3, "result": {"thread": {"id": thread}}})
        rpc.receive({"id": 4, "result": {"turn": {"id": "turn"}}})
        params = {"threadId": thread, "turnId": "turn", "questions": [{"id": "name", "question": "Name?"}]}
        rpc.receive({"id": 90, "method": "item/tool/requestUserInput", "params": params})
        bot.updates(self.db, self.repos, {11}, self.api)
        self.update("Wrong", reply=12)
        rpc.replies()
        self.assertIn(90, rpc.waiting)
        self.update("Right", reply=1)
        rpc.replies()
        self.assertEqual(written[-1]["result"]["answers"]["name"]["answers"], ["Right"])
        rpc.receive({"id": 91, "method": "item/commandExecution/requestApproval", "params": params})
        self.assertEqual(written[-1]["result"], {"decision": "decline"})
        rpc.receive(
            {"method": "item/completed", "params": dict(params, item={"type": "agentMessage", "text": "OK"})}
        )
        rpc.receive(
            {"method": "turn/completed", "params": dict(params, turn={"id": "turn", "status": "completed"})}
        )
        self.assertEqual((rpc.status, rpc.result), (0, "OK"))
        rpc = runtime.Protocol(
            self.db, bot.Chat(self.db, self.repos, 11, 0).room, self.task(), "full", written.append
        )
        rpc.receive({"id": 2, "result": {"account": {"type": "chatgpt"}}})
        self.assertEqual(written[-1]["method"], "thread/resume")

    def test_failure_actions_and_bound_retry(self):
        self.update("/new scratch hello")
        with self.db:
            self.db.execute("UPDATE tasks SET state='failed',phase='runtime'")
        bot.updates(self.db, self.repos, {11}, self.api)
        msg = self.sent[-1]
        self.assertIn("Codex-Umgebung", msg["text"])
        keys = msg["reply_markup"]["inline_keyboard"][0]
        self.assertEqual([k["text"] for k in keys], ["Fehlerdetails", "Erneut versuchen"])
        card = self.update(keys[0]["callback_data"], button=True)
        self.assertIn("Keine automatische", card["text"])
        self.update(keys[1]["callback_data"], button=True)
        self.assertEqual(self.task()["state"], "pending")
        self.update("/cancel")
        self.update(self.first(card), button=True)
        self.assertEqual(self.task()["state"], "cancelled")

    def test_progress_edits_and_no_duplicate_delivery(self):
        self.update("/new scratch hello")
        with self.db:
            self.db.execute("UPDATE tasks SET state='running'")
        bot.updates(self.db, self.repos, {11}, self.api)
        with self.db:
            self.db.execute("UPDATE tasks SET last_sent=0,phase='edit'")
        bot.updates(self.db, self.repos, {11}, self.api)
        self.assertEqual(self.sent[-1]["message_id"], 1)
        self.assertIn("Dateiänderung", self.sent[-1]["text"])
        with self.db:
            self.db.execute("UPDATE tasks SET last_sent=0")
        bot.updates(self.db, self.repos, {11}, self.api)
        self.assertEqual(len(self.sent), 2)

    def test_formatting_does_not_trust_model_html(self):
        chat = bot.Chat(self.db, self.repos, 11, 0)
        card = chat.card("**Blau** und `<file>`\n```python\nprint('<&>')\n```\n<a>unsafe</a>", markdown=True)
        bot.deliver(chat, card, self.api)
        self.assertEqual(len(self.sent), 1)
        html = "".join(msg["text"] for msg in self.sent)
        self.assertIn("<b>Blau</b>", html)
        self.assertIn("<code>&lt;file&gt;</code>", html)
        self.assertIn("<pre>print('&lt;&amp;&gt;')", html)
        self.assertNotIn("<a>", html)

    def test_compact_report_checks_scope_and_current_policy(self):
        self.update("/new scratch")
        self.update("/test")
        with self.db:
            self.db.execute("UPDATE tasks SET state='done',result=?", ("details\nRan 21 tests in 0.12s\nOK",))
        bot.updates(self.db, self.repos, {11}, self.api)
        self.assertIn("21 Tests bestanden", self.sent[-1]["text"])
        self.assertNotIn("details", self.sent[-1]["text"])
        self.assertIn("details", self.update("/result 1")["text"])
        self.assertNotIn("details", self.update("/result 1", owner=22)["text"])
        self.repos["scratch"]["privacy"] = "status-only"
        self.assertNotIn("details", self.update("/result 1")["text"])

    @patch.object(
        operations,
        "policy",
        return_value={"homelab-agent": ["restart", "status", "logs"], "sshd": ["status"]},
    )
    def test_admin_confirmations(self, _policy):
        self.assertNotIn("operation", self.update("/restart sshd"))
        self.assertNotIn("operation", self.update("!restart homelab-agent"))
        self.assertNotIn("operation", self.update("/logs sshd"))
        self.update("/new scratch hello")
        confirm = self.update("/restart homelab-agent")
        self.update(confirm["keyboard"][0][1]["callback_data"], button=True)
        self.assertNotIn("operation", self.update(self.first(confirm), button=True))
        key = self.first(self.update("/restart homelab-agent"))
        self.assertNotIn("operation", self.update(key, owner=22, button=True))
        with self.db:
            self.db.execute("UPDATE tasks SET state='running'")
        self.assertNotIn("operation", self.update(key, button=True))
        with self.db:
            self.db.execute("UPDATE tasks SET state='done'")
        self.assertNotIn("operation", self.update(key, button=True))
        key = self.first(self.update("/restart homelab-agent"))
        self.assertEqual(
            self.update(key, button=True)["operation"],
            ("admin", {"action": "restart", "unit": "homelab-agent"}),
        )
        self.assertNotIn("operation", self.update(key, button=True))

    @patch.object(admin, "policy", return_value={"homelab-agent": ["status"]})
    def test_service_summary(self, _policy):
        status = "SubState=running\nActiveState=active\nResult=success\nNRestarts=0\n"
        self.assertFalse(store.safe(status))
        with patch.object(admin, "command", return_value=status + "Environment=private\n"):
            result = admin.handle({"owner": 11, "action": "status", "unit": "homelab-agent"})
        self.assertTrue(result["running"])
        self.assertTrue(store.safe(result["text"]))
        self.assertNotIn("private", result["text"])

    def test_patch_scope(self):
        project = {"source": str(self.root / "clean")}
        Path(project["source"]).mkdir()
        root = sandbox.workspace({"id": 1, "repo": "test"}, project)
        patch_data = b"diff --git a/example b/example\nnew file mode 100644\n--- /dev/null\n+++ b/example\n@@ -0,0 +1 @@\n+safe\n"
        self.assertRegex(github.apply_patch(root, patch_data), github.SHA)
        for name in (
            b"hosts/homelab/workspaces.nix",
            b".github/workflows/build.yml",
            b".env",
            b"modules/operations.nix",
        ):
            github.git(root, "read-tree", "HEAD")
            with self.assertRaises(PermissionError):
                github.apply_patch(root, patch_data.replace(b"example", name))

    @patch.dict(os.environ, GITHUB_ENABLED="1")
    def test_github_two_approvals(self):
        self.repos["sample"] = {"privacy": "full", "github": "org/repo", "allowMerge": True}
        self.update("/new sample")
        self.update("/export")
        with self.db:
            self.db.execute("UPDATE tasks SET state='done',result='safe diff'")
        chat = bot.Chat(self.db, self.repos, 11, 0)
        request = self.update("/publish 1")
        with patch.object(operations, "call", return_value={"base": "a" * 40}):
            confirm = chat.perform(request)
        key = confirm["keyboard"][1][0]["callback_data"]
        self.assertNotIn("operation", self.update(key, owner=22, button=True))
        publish = self.update(key, button=True)
        self.assertEqual(publish["operation"][1]["patch"], "safe diff")
        self.assertNotIn("operation", self.update(key, button=True))
        result = {"pr": 13, "sha": "b" * 40, "base": "a" * 40}
        with patch.object(operations, "call", return_value=result):
            chat.perform(publish)
        check = self.update("/checks")
        with patch.object(operations, "call", return_value=dict(result, green=True)):
            merge = chat.perform(check)
        key = merge["keyboard"][-1][0]["callback_data"]
        action = self.update(key, button=True)["operation"][1]
        self.assertEqual((action["pr"], action["sha"], action["action"]), (13, "b" * 40, "merge"))
        self.assertNotIn("operation", self.update(key, button=True))

    def test_github_requires_current_sha_and_green_checks(self):
        project = {
            "github": "org/repo",
            "privacy": "full",
            "allowMerge": True,
            "requiredChecks": ["Nix and bot"],
        }
        head = "b" * 40
        request = {"action": "merge", "project": "sample", "base": "a" * 40, "sha": head, "pr": 3}
        pr = {
            "user": {"login": "test[bot]"},
            "state": "open",
            "head": {"sha": "c" * 40, "repo": {"full_name": "org/repo"}, "ref": "agent/review-1"},
            "base": {"sha": "a" * 40, "ref": "main"},
            "mergeable": True,
            "draft": False,
        }
        with (
            patch.object(store, "registry", return_value={"sample": project}),
            patch.object(github, "installation", return_value=("fixture", "test[bot]")),
            patch.object(github, "api") as api,
        ):
            base = {"object": {"sha": "a" * 40}}
            api.side_effect = [base, pr]
            self.assertEqual(github.handle(request), {"error": "stale"})
            pr["head"]["sha"] = head
            api.side_effect = [base, pr, {"total_count": 0, "check_runs": []}, {"total_count": 0}]
            self.assertEqual(github.handle(request), {"error": "checks"})
            checks = {
                "total_count": 1,
                "check_runs": [
                    {"app": {"slug": "github-actions"}, "name": "Nix and bot", "conclusion": "success"}
                ],
            }
            api.side_effect = [base, pr, checks, {"total_count": 0}, {"merged": True, "sha": "d" * 40}]
            self.assertEqual(github.handle(request), {"merged": "d" * 40})
            self.assertEqual(api.call_args.args[2]["sha"], head)

    def test_policy_defaults(self):
        path = self.root / "policy"
        path.write_text(json.dumps({"private": {}, "other": {"privacy": "disabled"}}))
        with patch.dict(os.environ, WORKSPACE_REGISTRY=str(path)):
            self.assertEqual(store.registry(), {})


if __name__ == "__main__":
    unittest.main()
