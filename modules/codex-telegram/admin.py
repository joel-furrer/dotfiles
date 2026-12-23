"""Read-only summaries and specifically authorized, idle-only systemd restarts."""

import fcntl
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from dashboard import readings
from operations import policy, serve


def command(*args):
    return subprocess.run(
        args, check=False, capture_output=True, text=True, errors="replace", timeout=12
    ).stdout


def health():
    data = readings()
    temps = []
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            name = (hw / "name").read_text().strip()
            if name in {"k10temp", "coretemp", "nvme"}:
                temps.append(f"{name} {int((hw / 'temp1_input').read_text()) / 1000:.0f} °C")
        except (ValueError, OSError):
            continue
    failed = command(
        "systemctl", "list-units", "--failed", "--no-legend", "--plain", "--no-pager"
    ).splitlines()
    names = [row.split()[0] for row in failed if row.split()]
    shown = [name for name in names if name.removesuffix(".service") in policy()]
    return "\n".join(
        [
            f"CPU {data['CPU utilization']} · RAM {data['RAM used / total']}",
            f"Disk {data['Root disk used / total']} · ↑ {data['Uptime']}",
            " · ".join(temps) or "Temperature —",
            f"LAN {data['enp15s0']} · Tailscale {data['tailscale0']} · Forgejo HTTP {data['Forgejo HTTP']}",
            f"systemd {command('systemctl', 'is-system-running').strip()} · failed {len(names)}",
            *shown[:8],
        ]
    )


def backups():
    root = Path("/var/lib/restic-status")
    stamp = root / "homelab-ok"
    hours = (time.time() - stamp.stat().st_mtime) / 3600 if stamp.is_file() else None
    age = f"{hours:.1f} h" if hours is not None else "—"
    lines = [("✓" if hours is not None and hours < 36 else "⚠") + " Restic · " + age]
    verified = root / "restore-ok"
    latest = root / "snapshots"
    if verified.is_file() and latest.is_file():
        try:
            sid = verified.read_text().strip()
        except PermissionError:  # Compatibility with the original timestamp-only marker.
            sid = ""
        if re.fullmatch(r"[0-9a-f]{8}", sid):
            prefix = "✓" if latest.read_text().startswith(sid + "  ") else "⚠"
            lines.append(f"{prefix} Restore · {sid}")
    if not verified.is_file() or time.time() - verified.stat().st_mtime > 36 * 3600:
        lines.append("⚠ Restore > 36 h / —")
    for file in ("snapshots", "restore-ok"):
        path = root / file
        if path.is_file():
            lines.append(f"{file} · {time.strftime('%Y-%m-%d %H:%M', time.localtime(path.stat().st_mtime))}")
            if file == "snapshots":
                lines.extend(
                    line
                    for line in path.read_text().splitlines()[:10]
                    if re.fullmatch(r"[0-9a-f]{8}  [0-9T:-]{19}Z", line)
                )
    return "\n".join(lines)


def journal(unit):
    text = command(
        "journalctl",
        "--quiet",
        "--no-pager",
        "--unit",
        unit,
        "--lines=25",
        "-o",
        "json",
        "--output-fields=MESSAGE,PRIORITY",
    )
    lines = []
    for raw in text.splitlines():
        entry = json.loads(raw)
        msg = str(entry.get("MESSAGE", "")).lower()
        kind = next(
            (
                label
                for pattern, label in (
                    ("fail", "failure"),
                    ("error", "error"),
                    ("timeout", "timeout"),
                    ("retry", "retry"),
                    ("stopped", "stopped"),
                    ("started", "started"),
                    ("waiting for operator", "waiting"),
                    ("finished: done", "completed"),
                    ("received operator", "answered"),
                )
                if pattern in msg
            ),
            None,
        )
        if kind:
            stamp = int(entry["__REALTIME_TIMESTAMP"]) / 1e6
            lines.append(time.strftime("%d.%m %H:%M", time.localtime(stamp)) + " · " + kind)
    return unit + "\n" + ("\n".join(lines[-8:]) or "—")


def handle(request):
    action = request["action"]
    if action == "health":
        return {"text": health()}
    if action == "backups":
        return {"text": backups()}
    name = request.get("unit", "")
    if action not in policy().get(name, []) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise PermissionError("Unit denied")
    unit = name + ".service"
    print(f"Operator {request['owner']} · {action} · {unit}", file=sys.stderr, flush=True)
    if action == "logs":
        return {"text": journal(unit)}
    if action == "restart":
        with open("/run/homelab-jobs.lock", "rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"error": "busy"}
            subprocess.run(
                ["systemctl", "--no-ask-password", "restart", unit],
                timeout=35,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    elif action != "status":
        raise PermissionError("Action denied")
    status = command("systemctl", "show", unit, "--property=ActiveState,SubState,Result,NRestarts")
    fields = dict(re.findall(r"^(ActiveState|SubState|Result|NRestarts)=([a-z0-9-]+)$", status, re.MULTILINE))
    if len(fields) != 4:
        return {"error": "unavailable"}
    return {
        "text": f"{unit} · {fields['ActiveState']} / {fields['SubState']}\n"
        f"Result · {fields['Result']} · Auto-restarts · {fields['NRestarts']}",
        "running": fields["ActiveState"] == "active",
    }


if __name__ == "__main__":
    serve(handle)
