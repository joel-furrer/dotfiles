"""Private Telegram client. Callbacks are opaque, short-lived, single-use capabilities."""

import fcntl
import json
import os
import re
import secrets
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import operations
import publication
import store
from presentation import chunks, render, test_summary
from store import one

STATES = {
    "running": "läuft",
    "done": "fertig",
    "queued": "eingereiht",
    "pending": "Freigabe offen",
    "failed": "fehlgeschlagen",
    "interrupted": "unterbrochen",
    "expired": "abgelaufen",
    "cancelled": "abgebrochen",
    "cancelling": "wird abgebrochen",
    "blocked": "Ausgabe blockiert · Sicherheitsfilter",
    "command": "Befehl",
    "edit": "Dateiänderung",
    "work": "in Arbeit",
    "reply": "Antwort",
    "login": "ChatGPT-Anmeldung prüfen",
    "denied": "Zugriff verweigert",
}


REASONS = {
    "runtime": ("Die isolierte Codex-Umgebung konnte nicht starten.", "The Codex sandbox could not start."),
    "initialize": ("Der App Server konnte nicht starten.", "App Server initialization failed."),
    "login": ("ChatGPT-Anmeldung auf dem Server prüfen.", "Check the server's ChatGPT login."),
    "thread": ("Codex konnte die Sitzung nicht öffnen.", "Codex could not open the thread."),
    "turn": ("Codex konnte die Antwort nicht abschliessen.", "Codex could not complete the turn."),
    "network": ("Verbindung zu Codex unterbrochen.", "Connection to Codex lost."),
    "quota": ("Nutzungslimit erreicht. Später erneut versuchen.", "Usage limit reached. Try later."),
    "private": ("Rückfrage erfordert eine private Prüfung.", "Question requires private review."),
    "timeout": ("Zeit für Aufgabe oder Freigabe abgelaufen.", "Task or decision timed out."),
    "source": ("Projektimport oder Sicherheitsprüfung fehlgeschlagen.", "Import or security check failed."),
    "protocol": ("Verarbeitung der Anfrage fehlgeschlagen.", "Request processing failed."),
    "git": ("Git konnte die Aktion nicht abschliessen.", "Git could not complete the action."),
    "tests": ("Der Testbefehl ist fehlgeschlagen.", "The test command failed."),
    "interrupted": (
        "Dienst wurde neu gestartet. Änderungen vor dem Neustart prüfen.",
        "Worker restarted. Review partial changes before retrying.",
    ),
    "expired": ("Auftrag oder Freigabe abgelaufen.", "Task or approval expired."),
}


def failure(chat, task):
    reason = task["state"] if task["state"] != "failed" else task["phase"]
    return chat.tr(*REASONS.get(reason, REASONS["runtime"]))


def recovery(chat, task):
    number = task["id"]
    return [
        [
            (chat.tr("Fehlerdetails", "Details"), f"/details {number}"),
            (chat.tr("Erneut versuchen", "Retry"), f"/retry {number}"),
        ]
    ]


def authorized(message, users, sender=None):
    user = sender or message.get("from") or {}
    chat = message.get("chat") or {}
    return (
        chat.get("type") == "private"
        and user.get("is_bot") is False
        and user.get("id") in users
        and chat.get("id") == user["id"]
        and not any(
            key in message
            for key in (
                "forward_origin",
                "forward_date",
                "via_bot",
                "sender_chat",
                "business_connection_id",
                "external_reply",
            )
        )
        and type(message.get("message_thread_id", 0)) is int
        and isinstance(message.get("text"), str)
    )


class Chat:
    def __init__(self, db, repos, owner, topic, lang="de"):
        self.db, self.repos, self.owner, self.topic = db, repos, owner, topic
        pref = one(db, "SELECT lang FROM prefs WHERE owner=?", owner)
        self.de = (pref[0] if pref else lang).startswith("de")
        self.room = one(db, "SELECT * FROM rooms WHERE owner=? AND topic=? AND active=1", owner, topic)
        self.sid = self.room["id"] if self.room else 0
        self.invalid = self.tr("Abgelaufen oder nicht verfügbar. /start", "Expired or unavailable. /start")

    def tr(self, de, en):
        return de if self.de else en

    def label(self, value):
        return STATES.get(value, value) if self.de else value

    def card(self, text, rows=(), code=False, markdown=False):
        keyboard = []
        for row in rows:
            buttons = []
            for title, cmd in row:
                nonce = secrets.token_urlsafe(16)
                self.db.execute(
                    "INSERT INTO buttons VALUES(?,?,?,?,?,unixepoch()+600)",
                    (nonce, self.owner, self.topic, self.sid, cmd),
                )
                buttons.append({"text": title[:55], "callback_data": nonce})
            keyboard.append(buttons)
        return {"text": text, "keyboard": keyboard, "code": code, "markdown": markdown}

    def menu(self, title=""):
        tr = self.tr
        current = self.room
        if current and current["repo"] in self.repos:
            label = (
                current["repo"]
                if current["name"] == current["repo"]
                else f"{current['repo']}  /  {current['name']}"
            )
            title = title or f"🗂  {label}  ·  #{self.sid}\n" + tr(
                "Schreib deine Aufgabe direkt hier.", "Send a task here."
            )
        else:
            title = title or tr("Wähle ein Projekt oder eine Sitzung.", "Choose a project or session.")
        return self.card(
            title,
            [
                [(tr("Projekte", "Projects"), "/projects"), (tr("Sitzungen", "Sessions"), "/sessions")],
                [(tr("Aufgaben", "Tasks"), "/tasks"), ("Git", "/gitmenu")],
                [
                    ("Status", "/status"),
                    (tr("Einstellungen", "Settings"), "/settings"),
                    (tr("Hilfe", "Help"), "/help"),
                ],
            ],
        )

    def admin(self, cmd, arg):
        tr = self.tr
        rules = operations.policy()
        if cmd == "/services":
            return self.card(tr("Dienste", "Services"), [[(name, "/service " + name)] for name in rules])
        if cmd in ("/status", "/backups"):
            request = {"action": "health" if cmd == "/status" else "backups"}
            rows = [
                [(tr("Dienste", "Services"), "/services"), ("Backups", "/backups")],
                [(tr("Aktualisieren", "Refresh"), cmd), ("Menu", "/start")],
            ]
        else:
            verb = {
                "/service": "status",
                "/logs": "logs",
                "/restart": "restart",
                "!restart": "restart",
                "!dismiss": "restart",
            }[cmd]
            if verb not in rules.get(arg, []):
                return self.card(self.invalid)
            if cmd in ("/restart", "!dismiss", "!restart"):
                self.db.execute(
                    "DELETE FROM buttons WHERE owner=? AND topic=? AND room=? AND cmd IN (?,?)",
                    (self.owner, self.topic, self.sid, "!restart " + arg, "!dismiss " + arg),
                )
            if cmd == "!dismiss":
                return self.card(tr("Neustart verworfen.", "Restart dismissed."))
            if cmd == "/restart":
                return self.card(
                    tr(
                        f"{arg} kurz stoppen und neu starten? Nur bei ruhender Warteschlange.",
                        f"Briefly stop and restart {arg}? Only when idle.",
                    ),
                    [
                        [
                            (tr("Neustart bestätigen", "Confirm restart"), "!restart " + arg),
                            (tr("Abbrechen", "Cancel"), "!dismiss " + arg),
                        ]
                    ],
                )
            if cmd == "!restart" and one(
                self.db, "SELECT 1 FROM tasks WHERE state IN ('running','queued','cancelling')"
            ):
                return self.card(tr("Aufgaben aktiv. Neustart gesperrt.", "Tasks active. Restart blocked."))
            request = {"action": verb, "unit": arg}
            rows = [
                [(tr("Aktualisieren", "Refresh"), cmd + " " + arg if cmd == "/logs" else "/service " + arg)]
            ]
            if "logs" in rules[arg] and cmd != "/logs":
                rows[0].append((tr("Ereignisse", "Events"), "/logs " + arg))
            if "restart" in rules[arg]:
                rows.append([(tr("Neustart", "Restart"), "/restart " + arg)])
            rows.append([(tr("Dienste", "Services"), "/services")])
        return self.card("Homelab", rows) | {"operation": ("admin", request)}

    def perform(self, card):
        service, request = card.pop("operation")
        try:
            result = operations.call(service, dict(request, owner=self.owner))
            if service == "github":
                with self.db:
                    return publication.response(self, request, result)
            if result.get("error") == "busy":
                return self.card(
                    self.tr("Aufgaben aktiv. Neustart gesperrt.", "Tasks active. Restart blocked.")
                )
            if "text" in result and store.safe(result["text"]):
                card["text"] = result["text"]
                if request["action"] == "restart":
                    title = (
                        self.tr("✓ Neu gestartet", "✓ Restarted")
                        if result.get("running")
                        else self.tr("⚠ Dienst nicht aktiv", "⚠ Service inactive")
                    )
                    card["text"] = title + "\n" + card["text"]
                return card
        except (OSError, ValueError):
            pass
        return self.card(
            self.tr(
                "Status unklar. Vor erneutem Versuch prüfen.",
                "Unknown outcome. Check status before retrying.",
            )
        )

    def dispatch(self, body, callback=False, reply=None):
        db, tr, owner, topic = self.db, self.tr, self.owner, self.topic
        body = body.strip()
        if not store.safe(body):
            return self.card(
                tr("Eingabe blockiert. Keine Zugangsdaten senden.", "Input blocked. Never send credentials.")
            )
        cmd, _, arg = body.partition(" ")
        if cmd.startswith("!") and not callback:
            return self.card(self.invalid)
        if cmd in ("/start", "/menu"):
            return self.menu()
        if cmd == "/help":
            return self.menu(
                tr(
                    "Projekt wählen → Aufgabe schreiben → Freigabe prüfen. Bei Rückfragen direkt auf die Frage antworten. Keine Geheimnisse senden.\n",
                    "Choose a project → describe a task → review approval. Reply directly to questions. Never send secrets.\n",
                )
                + "/new PROJECT · /sessions · /rename NAME · /archive · /restore ID · /delete ID\n"
                "/tasks · /cancel · /retry · /git · /branches · /diff · /branch NAME · /commit MESSAGE · /test · /pr · /export\n/github · /sync · /checks · /status · /backups"
            )
        if cmd == "/settings":
            return self.card("Sprache · Language", [[("Deutsch", "/lang de"), ("English", "/lang en")]])
        if cmd == "/lang" and arg in ("de", "en"):
            db.execute("INSERT OR REPLACE INTO prefs VALUES(?,?)", (owner, arg))
            self.de = arg == "de"
            return self.menu()
        if cmd in (
            "/status",
            "/backups",
            "/services",
            "/service",
            "/logs",
            "/restart",
            "!restart",
            "!dismiss",
        ):
            return self.admin(cmd, arg)
        if cmd in ("/projects", "/repos") or (cmd == "/new" and not arg):
            return self.card(
                tr("Neue Sitzung", "New session"),
                [[(f"{key} · {value['privacy']}", "/new " + key)] for key, value in self.repos.items()],
            )
        if cmd in ("/sessions", "/archived"):
            archived = int(cmd == "/archived")
            rooms = db.execute(
                "SELECT * FROM rooms WHERE owner=? AND topic=? AND archived=? AND removed=0 ORDER BY id DESC",
                (owner, topic, archived),
            )
            rows = []
            for room in rooms:
                if room["repo"] not in self.repos:
                    continue
                mark = "● " if room["active"] else ""
                name = room["name"] if room["repo"] == room["name"] else f"{room['repo']} / {room['name']}"
                rows.append([(f"{mark}#{room['id']} · {name}", f"/use {room['id']}")])
            page = int(arg) if re.fullmatch("[0-9]{1,5}", arg) else 0
            nav = []
            if page:
                nav.append(("‹", f"{cmd} {page - 1}"))
            if len(rows) > (page + 1) * 8:
                nav.append(("›", f"{cmd} {page + 1}"))
            rows = rows[page * 8 : page * 8 + 8] + ([nav] if nav else [])
            return self.card(
                tr("Sitzungen in diesem Chat oder Thema", "Sessions in this chat or topic"),
                rows + [[(tr("Neu", "New"), "/projects"), (tr("Archiv", "Archive"), "/archived")]],
            )
        if cmd in ("/new", "/use", "/restore"):
            repo, _, prompt = arg.partition(" ")
            if cmd == "/new":
                if repo not in self.repos:
                    return self.card(self.invalid)
            else:
                selected = one(
                    db,
                    "SELECT * FROM rooms WHERE owner=? AND topic=? AND id=? AND removed=0",
                    owner,
                    topic,
                    arg,
                )
                if not selected or selected["repo"] not in self.repos:
                    return self.card(self.invalid)
            db.execute("UPDATE rooms SET active=0 WHERE owner=? AND topic=?", (owner, topic))
            if cmd == "/new":
                db.execute(
                    "INSERT INTO rooms(owner,topic,repo,name) VALUES(?,?,?,?)", (owner, topic, repo, repo)
                )
            else:
                db.execute("UPDATE rooms SET active=1,archived=0 WHERE id=?", (selected["id"],))
            updated = Chat(db, self.repos, owner, topic, "de" if self.de else "en")
            return (
                updated.dispatch(prompt)
                if cmd == "/new" and prompt and not prompt.startswith(("/", "!"))
                else updated.menu()
            )
        if cmd in ("/delete", "!delete"):
            target = one(
                db,
                "SELECT * FROM rooms WHERE owner=? AND topic=? AND id=? AND archived=1 AND removed=0",
                owner,
                topic,
                arg,
            )
            if not target or target["repo"] not in self.repos:
                return self.card(self.invalid)
            if cmd == "/delete":
                return self.card(
                    tr(
                        "Aus dem Archiv entfernen? Dateien bleiben auf dem Server.",
                        "Remove from archive? Files remain on server.",
                    )
                    + f" #{arg}",
                    [[(tr("Entfernen", "Remove"), "!delete " + arg)]],
                )
            db.execute("UPDATE rooms SET removed=1 WHERE id=? AND archived=1", (arg,))
            return self.menu()
        if not self.room or self.room["repo"] not in self.repos:
            return self.menu()
        sid = self.sid
        project = self.repos[self.room["repo"]]
        level = project["privacy"]
        active = one(
            db,
            "SELECT * FROM tasks WHERE room=? AND state IN ('pending','queued','running','cancelling')",
            sid,
        )
        if cmd in ("/github", "/publish", "/checks", "!publish", "!merge", "/sync"):
            return publication.request(self, cmd, arg)
        if cmd == "/result":
            key, _, page = arg.partition(" ")
            task = one(db, "SELECT * FROM tasks WHERE id=? AND room=?", key, sid)
            if not task or not store.visible(level, task) or task["state"] not in ("done", "failed"):
                return self.card(self.invalid)
            return self.result(task, int(page) if re.fullmatch("[0-9]{1,4}", page) else 0)
        if cmd == "/details":
            selected = one(db, "SELECT * FROM tasks WHERE id=? AND room=?", arg, sid)
            if not selected or selected["state"] not in ("failed", "expired", "interrupted"):
                return self.card(self.invalid)
            reason = failure(self, selected)
            detail = tr(
                "Keine automatische Wiederholung. Vor dem Neustart Änderungen prüfen.",
                "No automatic retry. Review any partial changes first.",
            )
            return self.card(
                f"#{arg} · {selected['action']} · {self.room['repo']}\n{reason}\n{detail}",
                [[(tr("Erneut versuchen", "Retry"), f"/retry {arg}")]],
            )
        if cmd == "/tasks" or cmd == "/jobs":
            rows = db.execute("SELECT * FROM tasks WHERE room=? ORDER BY id DESC LIMIT 12", (sid,)).fetchall()
            buttons = [[(tr("Abbrechen", "Cancel"), f"/cancel {active['id']}")]] if active else []
            if rows and rows[0]["state"] in ("failed", "interrupted", "expired"):
                buttons = recovery(self, rows[0])
            for recent in rows[:4]:
                if recent["state"] in ("done", "failed") and store.visible(level, recent):
                    buttons.append(
                        [
                            (
                                f"#{recent['id']} · " + tr("Ergebnis ansehen", "View result"),
                                f"/result {recent['id']}",
                            )
                        ]
                    )
            if active and active["state"] == "pending":
                return self.confirm(active)
            if active:
                db.execute(
                    "UPDATE requests SET message=NULL WHERE task=? AND answer IS NULL", (active["id"],)
                )
            return self.card(
                "\n".join(f"#{r['id']} · {r['action']} · {self.label(r['state'])}" for r in rows)
                or tr("Keine Aufgaben", "No tasks"),
                buttons,
            )
        if cmd == "/cancel" and active and (not arg or str(active["id"]) == arg):
            db.execute(
                "UPDATE tasks SET state=CASE WHEN state IN ('running','cancelling') THEN 'cancelling' ELSE 'cancelled' END,notified='cancelled' WHERE id=?",
                (active["id"],),
            )
            return self.menu(tr("Abgebrochen", "Cancelled"))
        if cmd == "!approve" and active and active["state"] == "pending":
            changed = db.execute(
                "UPDATE tasks SET state='queued' WHERE id=? AND room=? AND state='pending' AND created>unixepoch()-900",
                (arg, sid),
            ).rowcount
            if changed:
                return self.card(
                    f"#{arg} · " + self.label("queued"), [[(tr("Abbrechen", "Cancel"), "/cancel " + arg)]]
                )
        if cmd == "!release" and level == "restricted":
            changed = db.execute(
                "UPDATE tasks SET released=1,notified='' WHERE id=? AND room=? AND released=0 AND state IN ('done','failed')",
                (arg, sid),
            ).rowcount
            return self.card(tr("Freigegeben", "Released") if changed else self.invalid)
        if active and active["state"] == "running" and level == "full" and (cmd == "!answer" or reply):
            nonce, _, index = arg.partition(" ")
            req = one(
                db,
                "SELECT * FROM requests WHERE task=? AND answer IS NULL AND expires>unixepoch() AND "
                + ("nonce=?" if cmd == "!answer" else "message=? AND kind='input'"),
                active["id"],
                nonce if cmd == "!answer" else reply,
            )
            if not req:
                return self.card(self.invalid)
            if cmd == "!answer":
                options = ["accept", "decline"] if req["kind"] == "patch" else json.loads(req["options"])
                body = options[int(index)]
            if not store.safe(body):
                return self.card(self.invalid)
            db.execute("UPDATE requests SET answer=? WHERE nonce=? AND answer IS NULL", (body, req["nonce"]))
            return self.card(tr("Antwort übernommen", "Answer received"))
        if reply or cmd.startswith("!") or cmd == "/cancel":
            return self.card(self.invalid)
        if cmd == "/gitmenu":
            return self.card(
                "Git · " + self.room["repo"],
                [
                    [("Status", "/git"), ("Diff", "/diff"), ("Branches", "/branches")],
                    *(
                        [[("GitHub", "/github"), ("PR · CI", "/checks")]]
                        if level == "full" and project.get("github") and os.getenv("GITHUB_ENABLED") == "1"
                        else []
                    ),
                    [("Test", "/test"), (tr("PR-Entwurf", "PR draft"), "/pr")],
                ],
            )
        if active:
            return (
                self.confirm(active)
                if active["state"] == "pending"
                else self.card(
                    tr("Aufgabe läuft. /tasks oder /cancel", "Task in progress. /tasks or /cancel")
                )
            )
        if cmd == "/rename" and 0 < len(arg) <= 40 and "\n" not in arg:
            db.execute("UPDATE rooms SET name=? WHERE id=?", (arg, sid))
            return self.card("✓ " + arg)
        if cmd == "/archive":
            db.execute("UPDATE rooms SET archived=1,active=0 WHERE id=?", (sid,))
            return self.card(tr("Archiviert. /sessions", "Archived. /sessions"))
        if cmd == "/retry":
            task = one(db, "SELECT * FROM tasks WHERE room=? ORDER BY id DESC LIMIT 1", sid)
            if (
                not task
                or (arg and arg != str(task["id"]))
                or task["state"] not in ("failed", "interrupted", "cancelled", "expired")
            ):
                return self.card(self.invalid)
            action, prompt = task["action"], task["prompt"]
        elif cmd == "/pr":
            action, prompt = "ask", "Draft a pull request title, summary and test plan for these changes."
        elif cmd in ("/git", "/diff", "/test", "/branch", "/commit", "/branches", "/export"):
            action, prompt = cmd[1:], arg
            if (
                action == "export"
                and (level != "full" or not project.get("github"))
                or action == "branch"
                and not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,48}", arg)
                or action == "commit"
                and not 0 < len(arg) <= 160
                or action == "test"
                and not project.get("test")
            ):
                return self.card(self.invalid)
        elif not cmd.startswith("/"):
            action, prompt = "ask", body
        else:
            return self.card(self.invalid)
        pending = (
            action in ("branch", "commit") or cmd == "/retry" or (action == "ask" and not self.room["thread"])
        )
        state = "pending" if pending else "queued"
        task_id = db.execute(
            "INSERT INTO tasks(room,action,prompt,state) VALUES(?,?,?,?)", (sid, action, prompt, state)
        ).lastrowid
        if pending:
            return self.confirm(one(db, "SELECT * FROM tasks WHERE id=?", task_id))
        return self.card(
            f"#{task_id} · {self.room['repo']} · {self.label(state)}",
            [[(tr("Abbrechen", "Cancel"), f"/cancel {task_id}")]],
        )

    def result(self, task, page=0):
        parts = list(chunks(task["result"]))
        if page >= len(parts):
            return self.card(self.invalid)
        prefix = f"/result {task['id']} "
        nav = []
        if page:
            nav.append(("‹", prefix + str(page - 1)))
        if page + 1 < len(parts):
            nav.append(("›", prefix + str(page + 1)))
        title = f"#{task['id']} · {page + 1}/{len(parts)}"
        return self.card(
            title + "\n" + parts[page],
            ([nav] if nav else []) + [[(self.tr("Aufgaben", "Tasks"), "/tasks")]],
            code=task["action"] != "ask",
            markdown=task["action"] == "ask",
        )

    def confirm(self, task):
        number = str(task["id"])
        tr = self.tr
        level = self.repos[self.room["repo"]]["privacy"]
        detail = task["prompt"] if level == "full" else ""
        info = tr("Lokale Git-Änderung in der Sitzung", "Local Git change in this session")
        if task["action"] == "ask":
            info = tr(
                "Aufgabe und Projektkontext an ChatGPT senden. Codex darf die Sitzungskopie bearbeiten.",
                "Send task and project context to ChatGPT. Codex may edit the session copy.",
            )
        return self.card(
            f"#{number} · {self.room['repo']} · {task['action']} · {level}\n{info}\n{detail}",
            [
                [
                    (tr("Genehmigen", "Approve"), "!approve " + number),
                    (tr("Ablehnen", "Decline"), "/cancel " + number),
                ]
            ],
        )


def consume(db, update, repos, allowed):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if update["update_id"] < one(db, "SELECT offset FROM cursor")[0]:
            return
        db.execute("UPDATE cursor SET offset=?", (update["update_id"] + 1,))
        db.execute("DELETE FROM buttons WHERE expires<=unixepoch()")
        cb = update.get("callback_query")
        msg = (cb or update).get("message") or {}
        sender = (cb or msg).get("from") or {}
        if not sender or not authorized(msg, allowed, sender):
            return
        restored = one(db, "SELECT cutoff FROM recovery WHERE id=1")
        if restored and msg.get("date", 0) <= restored["cutoff"]:
            return
        owner, topic = sender["id"], msg.get("message_thread_id", 0)
        chat = Chat(db, repos, owner, topic, sender.get("language_code", "de"))
        body = msg["text"]
        if cb:
            button = one(
                db,
                "DELETE FROM buttons WHERE nonce=? AND owner=? AND topic=? AND room=? RETURNING cmd",
                cb.get("data"),
                owner,
                topic,
                chat.sid,
            )
            if not button:
                return chat, chat.card(chat.invalid)
            body = button["cmd"]
        reply = (msg.get("reply_to_message") or {}).get("message_id") if not cb else None
        if reply and topic and reply == topic:
            reply = None
        if reply and not cb and body.startswith(("/", "!")):
            return chat, chat.card(chat.invalid)
        return chat, chat.dispatch(body, bool(cb), reply)


def deliver(chat, card, api):
    text = card["text"]
    if not store.safe(text):
        card = chat.card(chat.tr("Ausgabe blockiert", "Output blocked"))
    parts = list(render(card["text"], card["code"], card["markdown"])) or ["—"]
    for i, part in enumerate(parts):
        data = {
            "chat_id": chat.owner,
            "protect_content": True,
            "link_preview_options": {"is_disabled": True},
            "text": part,
            "parse_mode": "HTML",
        }
        if chat.topic:
            data["message_thread_id"] = chat.topic
        if card["keyboard"] and i == len(parts) - 1:
            data["reply_markup"] = {"inline_keyboard": card["keyboard"]}
        message = api("sendMessage", **data)
    return message["message_id"]


def updates(db, repos, allowed, api):
    tasks = db.execute("""SELECT t.*,r.owner,r.topic,r.repo,r.active FROM tasks t JOIN rooms r ON r.id=t.room
        WHERE r.removed=0 AND t.state NOT IN ('pending','queued','cancelling') AND
        (t.notified!=t.state OR t.state='running' AND
         (t.last_sent<unixepoch()-8 OR EXISTS(SELECT 1 FROM requests WHERE task=t.id AND message IS NULL AND answer IS NULL)))
        ORDER BY t.id""").fetchall()
    for task in tasks:
        repo, owner, number = task["repo"], task["owner"], task["id"]
        if owner not in allowed or repo not in repos:
            continue
        chat = Chat(db, repos, owner, task["topic"])
        tr = chat.tr
        level = repos[repo]["privacy"]
        state = task["state"]
        icon = {"running": "⏳", "failed": "⚠️", "done": "✓", "blocked": "🔒"}.get(state, "•")
        title = f"{icon}  {repo} · #{number} · {chat.label(state)}"
        if not task["active"]:
            title += f" · /use {task['room']}"
        if state == "running" and task["active"] and level == "full":
            requests = db.execute(
                "SELECT * FROM requests WHERE task=? AND message IS NULL AND answer IS NULL AND expires>unixepoch()",
                (number,),
            ).fetchall()
            for req in requests:
                patch = req["kind"] == "patch"
                labels = (
                    [tr("Genehmigen", "Approve"), tr("Ablehnen", "Decline")]
                    if patch
                    else json.loads(req["options"])
                )
                hint = (
                    tr("Patch anwenden?", "Apply patch?")
                    if patch
                    else tr("Direkt hierauf antworten", "Reply to this message")
                )
                with db:
                    card = chat.card(
                        f"{title}\n{hint}\n{req['description']}",
                        [[(label, f"!answer {req['nonce']} {i}")] for i, label in enumerate(labels[:8])]
                        + [[(tr("Abbrechen", "Cancel"), f"/cancel {number}")]],
                    )
                mid = deliver(chat, card, api)
                with db:
                    db.execute("UPDATE requests SET message=? WHERE nonce=?", (mid, req["nonce"]))
            if requests:
                with db:
                    db.execute(
                        "UPDATE tasks SET notified='running',last_sent=unixepoch() WHERE id=?", (number,)
                    )
                continue
        if state in ("failed", "interrupted", "expired"):
            title += "\n" + failure(chat, task)
        if state == "running":
            title += " · " + chat.label(task["phase"] or "work")
        rows = []
        if not task["active"]:
            rows = [[(tr("Öffnen", "Open"), f"/use {task['room']}")]]
        elif state == "running":
            rows = [[(tr("Abbrechen", "Cancel"), f"/cancel {number}")]]
        elif state in ("failed", "interrupted", "expired"):
            rows = recovery(chat, task)
        elif state == "done" and task["action"] == "ask":
            rows = [
                [
                    ("Diff", "/diff"),
                    *([("Test", "/test")] if repos[repo].get("test") else []),
                    ("Git", "/gitmenu"),
                ]
            ]
        code = False
        if state == "done" and not task["result"] and task["action"] in ("diff", "export"):
            title += "\n" + tr("Keine Änderungen vorhanden.", "No changes found.")
        if task["result"]:
            if task["action"] == "export" and level == "full":
                if (
                    task["active"]
                    and os.getenv("GITHUB_ENABLED") == "1"
                    and len(task["result"].encode()) <= 24000
                ):
                    rows.append([(tr("Veröffentlichung prüfen", "Review publication"), f"/publish {number}")])
                else:
                    title += f"\nhomelab-publish {number}"
            if store.visible(level, task):
                if task["action"] == "test" and state == "done":
                    title += "\n" + test_summary(task["result"], tr)
                    if task["active"]:
                        rows.append([(tr("Testbericht", "Test report"), f"/result {number}")])
                elif len(task["result"]) > 3800 and task["active"]:
                    title += "\n" + tr("Langes Ergebnis · seitenweise öffnen", "Long result · open by page")
                    rows.append([(tr("Ergebnis öffnen", "Open result"), f"/result {number}")])
                else:
                    code = task["action"] != "ask"
                    title += "\n\n" + task["result"]
            else:
                title += f"\nssh joel@homelab cat /var/lib/homelab-agent/reports/task-{number}.txt"
                if level == "restricted" and task["active"]:
                    rows.append(
                        [
                            (
                                tr("Inhalt in Telegram anzeigen", "Show content in Telegram"),
                                f"!release {number}",
                            )
                        ]
                    )
        with db:
            card = chat.card(title, rows, code, markdown=task["action"] == "ask" and state == "done")
        previous = one(db, "SELECT * FROM progress WHERE task=?", number)
        if state == "running" and previous:
            if previous["phase"] != title:
                try:
                    api(
                        "editMessageText",
                        chat_id=owner,
                        message_id=previous["message"],
                        text=title,
                        reply_markup={"inline_keyboard": card["keyboard"]},
                    )
                except urllib.error.HTTPError as error:
                    if error.code != 400:
                        raise
                with db:
                    db.execute("UPDATE progress SET phase=? WHERE task=?", (title, number))
        else:
            mid = deliver(chat, card, api)
            with db:
                if state == "running":
                    db.execute("INSERT OR REPLACE INTO progress VALUES(?,?,?)", (number, mid, title))
                else:
                    db.execute("DELETE FROM progress WHERE task=?", (number,))
        with db:
            db.execute("UPDATE tasks SET notified=?,last_sent=unixepoch() WHERE id=?", (state, number))


def transport():
    token = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "token").read_text().strip()
    allowed, repos, db = store.users(), store.registry(), store.database()
    last = {}

    def api(method, **payload):
        if method in ("sendMessage", "editMessageText"):
            chat = payload["chat_id"]
            time.sleep(max(0, last.get(chat, 0) + 1.1 - time.monotonic()))
            last[chat] = time.monotonic()
        req = urllib.request.Request(
            "https://api.telegram.org/bot" + token + "/" + method,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as reply:
            result = json.load(reply)
        if not result["ok"]:
            raise RuntimeError("Telegram request failed")
        return result["result"]

    delay = 1
    while True:
        try:
            offset = one(db, "SELECT offset FROM cursor")[0]
            for update in api(
                "getUpdates", offset=offset, timeout=2, allowed_updates=["message", "callback_query"]
            ):
                response = consume(db, update, repos, allowed)
                if response:
                    if "callback_query" in update:
                        try:
                            api("answerCallbackQuery", callback_query_id=update["callback_query"]["id"])
                        except OSError:
                            pass
                    chat, card = response
                    # Commit update watermark and consume the nonce before any external side effect.
                    if "operation" in card:
                        if card["operation"][0] == "github":
                            # Cover the remote side effect and its local receipt during backup.
                            with open("/run/homelab-jobs.lock", "rb") as lock:
                                fcntl.flock(lock, fcntl.LOCK_SH)
                                card = chat.perform(card)
                        else:
                            card = chat.perform(card)
                    deliver(chat, card, api)
            updates(db, repos, allowed, api)
            delay = 1
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code == 429:
                try:
                    delay = max(delay, int(json.load(error)["parameters"]["retry_after"]))
                except (KeyError, ValueError):
                    delay = 60
            print(f"Telegram operation failed ({type(error).__name__}); retrying.", flush=True)
            time.sleep(delay)
            delay = min(60, delay * 2)


if __name__ == "__main__":
    transport()
