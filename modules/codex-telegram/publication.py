"""Bind a reviewed export, publication and merge to one private conversation."""

import hashlib
import os

from store import one, visible


def request(chat, cmd, arg):
    db, sid, tr = chat.db, chat.sid, chat.tr
    project = chat.repos[chat.room["repo"]]
    if project["privacy"] != "full" or not project.get("github") or os.getenv("GITHUB_ENABLED") != "1":
        return chat.card(
            tr("GitHub ist für dieses Projekt nicht aktiviert.", "GitHub is disabled for this project.")
        )
    payload = {"project": chat.room["repo"]}
    if cmd == "/sync":
        payload["action"] = "sync"
    elif cmd == "/github":
        payload["action"] = "info"
    elif cmd in ("/publish", "!publish"):
        parts = arg.split()
        if not parts:
            return chat.card(tr("Zuerst /export ausführen.", "Run /export first."))
        task = one(
            db,
            "SELECT * FROM tasks WHERE room=? AND id=? AND state='done' AND action='export'",
            sid,
            parts[0],
        )
        if not task or not visible("full", task) or len(task["result"].encode()) > 24000:
            return chat.card(chat.invalid)
        if one(db, "SELECT 1 FROM publications WHERE task=?", task["id"]):
            return chat.card(tr("Bereits veröffentlicht. /checks", "Already published. /checks"))
        digest = hashlib.sha256(task["result"].encode()).hexdigest()
        payload.update(task=task["id"], digest=digest)
        if cmd == "/publish":
            payload["action"] = "info"
        elif len(parts) == 3 and parts[2] == digest:
            payload.update(action="publish", base=parts[1], patch=task["result"])
        else:
            return chat.card(chat.invalid)
    else:
        pr = one(
            db,
            "SELECT p.* FROM publications p JOIN tasks t ON p.task=t.id WHERE t.room=? ORDER BY p.task DESC LIMIT 1",
            sid,
        )
        if not pr:
            return chat.card(
                tr("Noch kein Pull Request in dieser Sitzung.", "No pull request in this session.")
            )
        if pr["merged"]:
            return chat.card(f"✓ {project['github']} · PR #{pr['pr']} · main\n{pr['merged']}")
        payload.update(action="check", task=pr["task"], base=pr["base"], sha=pr["sha"], pr=pr["pr"])
        if cmd == "!merge":
            if not project.get("allowMerge") or arg != f"{pr['pr']} {pr['sha']} {pr['base']}":
                return chat.card(chat.invalid)
            payload["action"] = "merge"
    return chat.card("GitHub") | {"operation": ("github", payload)}


def response(chat, request, result):
    tr = chat.tr
    name = chat.repos[request["project"]]["github"]
    action = request["action"]
    if "error" in result:
        if action == "sync":
            return chat.card(
                tr(
                    "Import fehlgeschlagen. Deine Sitzung bleibt erhalten.",
                    "Import failed. Your current session is unchanged.",
                ),
                [[(tr("Erneut versuchen", "Try again"), "/sync")]],
            )
        return chat.card(
            {
                "stale": tr("Branch oder PR geändert. Erneut prüfen.", "Branch or PR changed. Review again."),
                "checks": tr(
                    "Merge gesperrt. Checks oder Freigaben fehlen.", "Merge blocked. Check CI and approvals."
                ),
            }.get(
                result["error"],
                tr(
                    "GitHub-Aktion unklar. Prüfe GitHub vor einer Wiederholung.",
                    "Unknown GitHub outcome. Check GitHub before retrying.",
                ),
            )
        )
    if action == "sync":
        repo = request["project"]
        chat.db.execute("UPDATE rooms SET active=0 WHERE owner=? AND topic=?", (chat.owner, chat.topic))
        sid = chat.db.execute(
            "INSERT INTO rooms(owner,topic,repo,name) VALUES(?,?,?,?)",
            (chat.owner, chat.topic, repo, "main " + result["base"][:8]),
        ).lastrowid
        chat.db.execute("INSERT INTO imports VALUES(?,?)", (sid, result["base"]))
        updated = type(chat)(chat.db, chat.repos, chat.owner, chat.topic, "de" if chat.de else "en")
        return updated.menu()
    if action == "info":
        base = result["base"]
        if "task" not in request:
            return chat.card(
                f"{name} · main\n{base}",
                [
                    [(tr("Neue Sitzung von main", "New session from main"), "/sync")],
                    [(tr("Änderungen prüfen", "Review export"), "/export"), ("PR · CI", "/checks")],
                ],
            )
        source = one(chat.db, "SELECT sha FROM imports WHERE room=?", chat.sid)
        if source and source["sha"] != base:
            return chat.card(
                tr(
                    "main hat sich geändert. Änderungen in /sync erneut prüfen.",
                    "main changed. Review changes in a fresh /sync session.",
                )
            )
        task = request["task"]
        digest = request["digest"]
        return chat.card(
            f"{name} · main {base[:12]}\n"
            + tr(
                f"Export #{task} als neuen Branch und Draft-PR veröffentlichen?",
                f"Publish export #{task} as a new branch and draft PR?",
            )
            + f"\nSHA-256 {digest}",
            [
                [("Diff", f"/result {task}")],
                [(tr("Veröffentlichen", "Publish"), f"!publish {task} {base} {digest}")],
            ],
        )
    if action == "merge":
        chat.db.execute("UPDATE publications SET merged=? WHERE task=?", (result["merged"], request["task"]))
        return chat.card(f"✓ {name} · main\n{result['merged']}")
    number, sha, base = result["pr"], result["sha"], result["base"]
    if action == "publish":
        chat.db.execute(
            "INSERT INTO publications(task,pr,sha,base) VALUES(?,?,?,?)", (request["task"], number, sha, base)
        )
    rows = [[("PR · CI", "/checks")]]
    title = f"https://github.com/{name}/pull/{number}\n{sha}"
    if action == "check":
        title += "\n" + (
            "✓ CI" if result["green"] else tr("Checks offen oder fehlgeschlagen", "Checks pending or failed")
        )
        if result["green"] and chat.repos[request["project"]].get("allowMerge"):
            title += (
                "\n"
                + tr("PR freigeben und in main mergen?", "Mark ready and merge into main?")
                + f" · {base[:12]}"
            )
            rows.append([(tr("Merge bestätigen", "Confirm merge"), f"!merge {number} {sha} {base}")])
    return chat.card(title, rows)
