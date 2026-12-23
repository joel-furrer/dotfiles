"""Verify a complete snapshot in a disposable, private directory without touching live data."""

import datetime
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

STATUS = Path("/var/lib/restic-status")


def run(*args):
    return subprocess.run(
        ["restic", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True
    ).stdout


def check(root):
    state = root / "var/lib/private/homelab-monitor/state.json"
    if state.resolve() != state or not state.is_file() or state.stat().st_size > 1_000_000:
        raise ValueError("Missing monitor state")
    data = json.loads(state.read_text())
    if type(data.get("offset")) is not int or not isinstance(data.get("alerts"), dict):
        raise ValueError("Invalid monitor state")
    home = root / "home/joel/.codex"
    for file in home.rglob("*"):
        if file.is_symlink() or (
            file.is_file()
            and not re.fullmatch(
                r"(?:(?:archived_sessions|sessions)/(?:[0-9]+/)*rollout-[0-9a-fA-FTZ:._-]+\.jsonl|session_index\.jsonl)",
                file.relative_to(home).as_posix(),
            )
        ):
            raise ValueError("Unexpected personal runtime data")
    for path in (
        "home/joel/dev",
        "etc/ssh/ssh_host_ed25519_key",
        "var/lib/tailscale",
        "var/lib/homelab-bootstrap/joel.hash",
        "etc/machine-id",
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
    print("Snapshot content, monitoring state and recovery paths verified", flush=True)


if __name__ == "__main__":
    main()
