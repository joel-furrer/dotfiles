"""Telegram transport and isolated job worker. Inputs never become shell commands."""
import contextlib
import json
import os
import re
import selectors
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import tempfile
import urllib.request
import uuid
from pathlib import Path

STATE = Path("/var/lib/homelab-agent")
QUEUE = Path("/var/lib/homelab-telegram/queue.sqlite")
HELP = ("/repos · /new REPO TASK · /continue JOB TASK · /test REPO · /branch REPO NAME · "
        "/pr REPO · /diff REPO · /approve JOB · /reject JOB · /cancel JOB · "
        "/jobs · /sessions · /logs JOB · /status")
SAFE_REPO = re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")
TOOLS = os.environ.get("JOB_TOOLS", "/bin")


def database():
    db = sqlite3.connect(QUEUE, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, repo TEXT NOT NULL,
            action TEXT NOT NULL, prompt TEXT NOT NULL, state TEXT NOT NULL,
            context TEXT NOT NULL, session TEXT, parent INTEGER, events INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS cursor (id INTEGER PRIMARY KEY CHECK(id=1), offset INTEGER);
        INSERT OR IGNORE INTO cursor VALUES (1, 0);
        CREATE TABLE IF NOT EXISTS notices (
            job INTEGER PRIMARY KEY, state TEXT NOT NULL, events INTEGER NOT NULL,
            sent INTEGER NOT NULL
        );
    """)
    if "parent" not in {row[1] for row in db.execute("PRAGMA table_info(jobs)")}:
        db.execute("ALTER TABLE jobs ADD COLUMN parent INTEGER")
        db.commit()
    return db


def registry():
    items = json.loads(Path(os.environ["WORKSPACE_REGISTRY"]).read_text())
    if not isinstance(items, dict) or not all(SAFE_REPO.fullmatch(key) for key in items):
        raise ValueError("Invalid workspace registry")
    return items


def unit_status():
    result = subprocess.run(["systemctl", "is-active", "forgejo", "tailscaled",
                             "homelab-agent", "homelab-telegram", "homelab-dashboard"],
                            capture_output=True, text=True, timeout=4)
    names = ("Forgejo", "Tailscale", "Agent", "Telegram", "Dashboard")
    return "\n".join(f"{name}: {value}" for name, value in zip(names, result.stdout.splitlines()))


def dispatch(db, owner, body, repos):
    words = body.strip().split(maxsplit=2)
    cmd, arg, detail = (words + ["", "", ""])[:3]
    if cmd == "/status":
        return unit_status()
    if cmd == "/repos":
        return ", ".join(repos) or "No workspaces authorized."
    if cmd in ("/jobs", "/sessions"):
        sql = "SELECT * FROM jobs WHERE owner=?"
        if cmd == "/sessions":
            sql += " AND session IS NOT NULL"
        rows = db.execute(sql + " ORDER BY id DESC LIMIT 12", (owner,))
        return "\n".join(f"#{r['id']} {r['repo']} {r['action']} {r['state']} ({r['events']} events)"
                         for r in rows) or "No matching jobs."
    job = None
    if cmd in ("/approve", "/reject", "/cancel", "/logs", "/continue"):
        if len(arg) > 16 or not arg.isascii() or not arg.isdecimal():
            return "Use a numeric job ID."
        job = db.execute("SELECT * FROM jobs WHERE id=? AND owner=?", (int(arg), owner)).fetchone()
        if job is None:
            return "Unknown job."
        if cmd == "/logs":
            return (f"#{job['id']} {job['state']}, {job['events']} events. "
                    f"Completed output: ssh joel@homelab cat /var/lib/homelab-agent/reports/{job['id']}.txt")
        if cmd in ("/approve", "/reject", "/cancel"):
            states = {"/approve": ("pending",), "/reject": ("pending",),
                      "/cancel": ("pending", "queued", "running")}
            if job["state"] not in states[cmd]:
                return f"Job is {job['state']}."
            dest = {"/approve": "queued", "/reject": "rejected", "/cancel": "cancelled"}[cmd]
            db.execute("UPDATE jobs SET state=? WHERE id=?", (dest, job["id"]))
            return f"#{job['id']} {dest}."
    if cmd not in ("/new", "/continue", "/test", "/branch", "/diff", "/pr"):
        return HELP
    if cmd in ("/diff", "/test", "/pr", "/branch") and arg.isascii() and arg.isdecimal() and len(arg) <= 16:
        job = db.execute("SELECT * FROM jobs WHERE id=? AND owner=?", (int(arg), owner)).fetchone()
        if job is None or job["state"] != "done":
            return "Select your completed job or an authorized repository."
    repo = job["repo"] if job else arg
    if repo not in repos:
        return "Unknown workspace. See /repos."
    if cmd in ("/new", "/continue") and not detail.strip():
        return "A task description is required."
    if cmd == "/continue" and (not job["session"] or job["state"] != "done"):
        return "Continue a completed Codex job with a saved session."
    if cmd == "/branch" and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,48}", detail):
        return "Use one branch name containing letters, digits, underscore or hyphen."
    if cmd == "/test" and not repos[repo].get("test"):
        return "No test command configured."
    if cmd == "/pr":
        detail = "Review this workspace and draft a pull request title, description and test plan."
    context = job["context"] if job else str(uuid.uuid4())
    session = job["session"] if cmd == "/continue" else None
    job_id = db.execute(
        "INSERT INTO jobs(owner,repo,action,prompt,state,context,session,parent) VALUES(?,?,?,?,'pending',?,?,?)",
        (owner, repo, cmd[1:], detail[:3500], context, session, job["id"] if job else None),
    ).lastrowid
    return (f"#{job_id} {cmd[1:]} in {repo}. /approve {job_id} permits this task in a fresh "
            f"working copy. /reject {job_id} discards the request.")


def authorized(message, users):
    sender = message.get("from") or {}
    chat = message.get("chat") or {}
    return (chat.get("type") == "private" and not sender.get("is_bot", True)
            and sender.get("id") in users and chat.get("id") == sender["id"]
            and not any(key in message for key in ("forward_origin", "forward_date", "via_bot", "sender_chat",
                                                   "business_connection_id", "external_reply"))
            and isinstance(message.get("text"), str))


def send_updates(db, users, send):
    for owner in users:
        rows = db.execute("""
            SELECT j.id, j.state, j.events FROM jobs j LEFT JOIN notices n ON n.job=j.id
            WHERE j.owner=? AND j.state IN ('running', 'done', 'failed', 'interrupted')
            AND (n.state IS NULL OR n.state != j.state OR
                 (j.state='running' AND j.events>=n.events+25 AND unixepoch()>=n.sent+60))
            ORDER BY j.id DESC LIMIT 8
        """, (owner,)).fetchall()
        for row in rows:
            message = f"#{row['id']} {row['state']} ({row['events']} events)."
            send("sendMessage", chat_id=owner, text=message)
            with db:
                db.execute("INSERT OR REPLACE INTO notices VALUES (?, ?, ?, unixepoch())",
                           (row["id"], row["state"], row["events"]))


def transport():
    creds = Path(os.environ["CREDENTIALS_DIRECTORY"])
    token = (creds / "token").read_text().strip()
    users = json.loads((creds / "users").read_text())
    if not isinstance(users, list) or not users or not all(type(u) is int and u > 0 for u in users):
        raise ValueError("Invalid operator allowlist")
    db, repos = database(), registry()

    def api(method, **payload):
        req = urllib.request.Request("https://api.telegram.org/bot" + token + "/" + method,
                                     data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=40) as reply:
            result = json.load(reply)
        if not result["ok"]:
            raise RuntimeError("Telegram request failed")
        return result["result"]

    while True:
        try:
            offset = db.execute("SELECT offset FROM cursor").fetchone()[0]
            send_updates(db, users, api)
            for update in api("getUpdates", offset=offset, timeout=5, allowed_updates=["message"]):
                message = update.get("message") or {}
                response = None
                with db:
                    # Serialize a command with its cursor. Retries cannot enqueue a second job.
                    db.execute("BEGIN IMMEDIATE")
                    if update["update_id"] >= db.execute("SELECT offset FROM cursor").fetchone()[0]:
                        if authorized(message, users):
                            response = dispatch(db, message["from"]["id"], message["text"], repos)
                        db.execute("UPDATE cursor SET offset=?", (update["update_id"] + 1,))
                if response:
                    api("sendMessage", chat_id=message["from"]["id"], text=response)
        except (OSError, ValueError, RuntimeError):
            print("Telegram request failed; retrying.", file=sys.stderr, flush=True)
            time.sleep(5)


def draft_for(job):
    # Every job edits its own snapshot, including a continuation. Earlier results
    # and the operator's original are never writable inside the job namespace.
    drafts = STATE / "drafts"
    drafts.mkdir(mode=0o700, exist_ok=True)
    base = STATE / "workspaces" / job["repo"]
    if job["parent"] is not None:
        base = drafts / str(int(job["parent"]))
    if base.resolve() != base or (base / ".git").resolve() != base / ".git" or not (base / ".git").is_dir():
        raise ValueError("Invalid source working copy")
    result = drafts / str(int(job["id"]))
    if not result.exists():
        with tempfile.TemporaryDirectory(dir=drafts) as pending:
            tree = Path(pending) / "tree"
            shutil.copytree(base, tree, symlinks=True)
            tree.rename(result)
    return result


def job_command(job, repos):
    repo = job["repo"]
    if repo not in repos or not SAFE_REPO.fullmatch(repo):
        raise ValueError("Workspace authorization changed")
    workspace = draft_for(job)
    git = workspace / ".git"
    if workspace.resolve() != workspace or git.resolve() != git or not git.is_dir():
        raise ValueError("Invalid working copy")
    action = job["action"]
    args = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--setenv", "PATH", TOOLS, "--setenv", "HOME", "/home/job",
            "--setenv", "LANG", "C", "--setenv", "GIT_CONFIG_NOSYSTEM", "1",
            "--tmpfs", "/tmp", "--dir", "/home/job", "--proc", "/proc", "--dev", "/dev"]
    for path in Path(os.environ["JOB_CLOSURE"]).read_text().splitlines():
        args.extend(["--ro-bind", path, path])
    args.extend(["--dir", "/bin", "--symlink", TOOLS + "/sh", "/bin/sh",
                 "--symlink", TOOLS + "/bash", "/bin/bash", "--setenv", "SHELL", "/bin/bash",
                 "--dir", "/usr/bin", "--symlink", TOOLS + "/env", "/usr/bin/env",
                 "--bind" if action in ("new", "continue", "test") else "--ro-bind",
                 str(workspace), "/work",
                 "--bind" if action == "branch" else "--ro-bind", str(git), "/work/.git",
                 "--chdir", "/work"])
    if action == "branch":
        return args + ["git", "-c", "core.hooksPath=/dev/null", "branch", "agent/" + job["prompt"], "HEAD"]
    if action == "test":
        test = repos[repo]["test"]
        if not isinstance(test, list) or not test or not all(isinstance(x, str) for x in test):
            raise ValueError("Invalid test argv")
        return args + ["--", *test]
    if action == "diff":
        return args + ["--setenv", "GIT_INDEX_FILE", "/tmp/index",
                       "--setenv", "GIT_OBJECT_DIRECTORY", "/tmp/objects",
                       "--setenv", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "/work/.git/objects", "sh", "-ec",
                       "mkdir /tmp/objects; git read-tree HEAD; git -c core.hooksPath=/dev/null add -N -- .; "
                       "exec git diff --no-ext-diff --no-textconv HEAD --"]
    if action not in ("new", "continue", "pr"):
        raise ValueError("Unknown action")
    session_dir = STATE / "sessions" / str(uuid.UUID(job["context"]))
    session_dir.mkdir(mode=0o700, exist_ok=True)
    project_config = workspace / ".codex"
    if project_config.is_symlink() or (project_config.exists() and
                                       (not project_config.is_dir() or any(project_config.iterdir()))):
        raise ValueError("Project Codex configuration is restricted in mobile workspaces")
    project_config.mkdir(exist_ok=True)
    sessions = session_dir / "sessions"
    sessions.mkdir(mode=0o700, exist_ok=True)
    auth = "/home/job/.codex"
    access = "read" if action == "pr" else "write"
    policy = {":root": "read", "/work": access, auth: "deny", "/session-state": "deny",
              "/transport": "deny"}
    filesystem = ", ".join(f'{json.dumps(path)}={json.dumps(mode)}' for path, mode in policy.items())
    args.extend(["--bind", "/var/lib/homelab-codex", auth, "--bind", str(session_dir), "/session-state",
                 "--bind", str(sessions), auth + "/sessions", "--setenv", "CODEX_HOME", auth,
                 "--setenv", "CODEX_SQLITE_HOME", "/session-state", "--setenv", "SSL_CERT_FILE", os.environ["JOB_CA"],
                 "--ro-bind", str(project_config), "/work/.codex",
                 "--ro-bind", os.environ["JOB_CONNECT"], "/connect.py",
                 "--setenv", "HTTPS_PROXY", "http://127.0.0.1:8765",
                 "--ro-bind", "/run/homelab-codex-chat.sock", "/transport/chat.sock",
                 "--ro-bind", "/run/homelab-codex-login.sock", "/transport/login.sock",
                 "sh", "-ec",
                 'socat TCP4-LISTEN:8765,bind=127.0.0.1,reuseaddr,fork "EXEC:python3 /connect.py" & '
                 'exec "$@"', "worker", "codex", "-a", "never",
                 "-c", 'default_permissions="job"', "-c", "permissions.job.filesystem={" + filesystem + "}",
                 "-c", "permissions.job.network.enabled=false", "-c", 'shell_environment_policy.inherit="none"',
                 "-c", f'shell_environment_policy.set={{PATH="{TOOLS}",HOME="/home/job",SHELL="/bin/bash"}}',
                 "-c", 'projects."/work".trust_level="untrusted"', "-c", 'web_search="disabled"',
                 "exec", "--json", "--ignore-rules", "--ignore-user-config"])
    if action == "continue":
        args += ["resume", str(uuid.UUID(job["session"]))]
    return args + ["-"]


def redact(value):
    value = re.sub(r"-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|\Z)",
                   "[redacted key]", value, flags=re.S)
    value = re.sub(r"(?im)^.*(?:password|secret|token|authorization|api[_-]?key)\s*[:=].*$",
                   "[redacted credential line]", value)
    return re.sub(r"(?:sk-|gh[pousr]_|github_pat_|tskey-|xox[baprs]-)[\w-]{8,}|"
                  r"\b\d{6,}:[\w-]{25,}|(?<=://)[^\s/]+:[^\s/]+@", "[redacted]", value)


def run_job(db, job, repos):
    args = job_command(job, repos)
    is_codex = job["action"] in ("new", "continue", "pr")
    report = bytearray()
    session = None
    pending = bytearray()
    events = 0
    deadline = time.monotonic() + 1800
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=True) as proc, selectors.DefaultSelector() as selector:
        try:
            if is_codex:
                proc.stdin.write(job["prompt"].encode())
            proc.stdin.close()
            selector.register(proc.stdout, selectors.EVENT_READ)
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError("Job exceeded its deadline")
                if db.execute("SELECT state FROM jobs WHERE id=?", (job["id"],)).fetchone()[0] != "running":
                    raise InterruptedError("Job cancelled")
                if not selector.select(1):
                    continue
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                if not is_codex:
                    report.extend(chunk[:max(0, 65536 - len(report))])
                    continue
                pending += chunk
                if len(pending) > 4 * 1024 * 1024:
                    raise ValueError("Event exceeds limit")
                while b"\n" in pending:
                    line, _, pending = pending.partition(b"\n")
                    event = json.loads(line)
                    events += 1
                    if event.get("type") == "thread.started":
                        session = str(uuid.UUID(event["thread_id"]))
                    item = event.get("item", {})
                    if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                        report = bytearray(item["text"].encode()[:65536])
                with db:
                    db.execute("UPDATE jobs SET events=? WHERE id=?", (events, job["id"]))
            status = proc.wait(timeout=5)
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
    result = STATE / "reports" / f"{job['id']}.txt"
    result.write_text(redact(report.decode(errors="replace")) or f"Process exit status {status}.\n")
    result.chmod(0o640)
    with db:
        db.execute("UPDATE jobs SET state=?,session=coalesce(?,session) WHERE id=? AND state='running'",
                   ("done" if status == 0 else "failed", session, job["id"]))


def worker():
    db, repos = database(), registry()
    with db:
        db.execute("UPDATE jobs SET state='interrupted' WHERE state='running'")
    while True:
        with db:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY id LIMIT 1").fetchone()
            if job:
                db.execute("UPDATE jobs SET state='running' WHERE id=?", (job["id"],))
        if job is None:
            time.sleep(1)
            continue
        try:
            run_job(db, job, repos)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            with db:
                db.execute("UPDATE jobs SET state='failed' WHERE id=? AND state='running'", (job["id"],))
            print(f"Job {job['id']} stopped.", file=sys.stderr, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["worker"]:
        worker()
    else:
        transport()
