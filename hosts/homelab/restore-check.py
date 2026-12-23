"""Verify a complete snapshot in a disposable, private directory without touching live data."""

import contextlib
import datetime
import json
import os
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path

STATUS = Path("/var/lib/restic-status")


def run(*args):
    return subprocess.run(
        ["restic", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True
    ).stdout


def check(root):
    stage = root / "var/cache/homelab-snapshot"
    agent = stage / "homelab-agent"
    if any(agent.glob("sessions/*/runtime/log*")) or any(agent.rglob("auth.json")):
        raise ValueError("Unexpected authentication or diagnostics data")
    for relative in ("forgejo/data/forgejo.db", "homelab-telegram/queue.sqlite"):
        path = stage / relative
        if path.resolve() != path or not path.is_file():
            raise ValueError("Missing service database")
        with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Database integrity check failed")
            if (
                relative.startswith("homelab-telegram")
                and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rooms'").fetchone()
            ):
                for (sid,) in db.execute("SELECT id FROM rooms WHERE thread IS NOT NULL AND removed=0"):
                    session = stage / "homelab-agent/sessions" / str(int(sid))
                    if not (session / "work/.git").is_dir() or not (session / "runtime/sessions").is_dir():
                        raise ValueError("Incomplete session snapshot")
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='imports'").fetchone():
                    for (sha,) in db.execute("SELECT DISTINCT sha FROM imports"):
                        if (
                            not re.fullmatch("[0-9a-f]{40}", sha)
                            or not (root / "var/lib/homelab-import" / sha).is_dir()
                        ):
                            raise ValueError("Missing imported repository")
                if db.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Broken queue references")
    if (root / "var/lib/homelab-codex").exists():
        raise ValueError("Login directory must be excluded")
    for path in (
        "home/joel/dev",
        "etc/ssh/ssh_host_ed25519_key",
        "var/lib/tailscale",
        "var/lib/homelab-bootstrap/joel.hash",
        "etc/machine-id",
        "var/cache/homelab-snapshot/homelab-agent",
    ):
        if not (root / path).exists():
            raise ValueError("Missing recovery data")


def main():
    os.umask(0o077)
    snapshots = json.loads(run("snapshots", "--json", "--no-lock", "--host", "homelab"))
    recent = sorted(snapshots, key=lambda s: s["time"], reverse=True)[:10]
    lines = []
    for item in recent:
        if not re.fullmatch("[0-9a-f]{64}", item["id"]):
            raise ValueError("Invalid snapshot ID")
        stamp = datetime.datetime.fromisoformat(item["time"]).astimezone(datetime.UTC)
        lines.append(item["id"][:8] + "  " + stamp.strftime("%Y-%m-%dT%H:%M:%SZ"))
    if not lines:
        raise ValueError("No homelab snapshot")
    tmp = STATUS / "snapshots.new"
    tmp.write_text("\n".join(lines) + "\n")
    tmp.chmod(0o644)
    tmp.replace(STATUS / "snapshots")
    with tempfile.TemporaryDirectory(dir="/var/cache/homelab-restore") as folder:
        run("restore", recent[0]["id"], "--verify", "--target", folder)
        check(Path(folder))
    verified = STATUS / "restore.new"
    verified.write_text(recent[0]["id"][:8] + "\n")
    verified.chmod(0o644)
    verified.replace(STATUS / "restore-ok")
    print("Snapshot content, databases and recovery paths verified", flush=True)


if __name__ == "__main__":
    main()
