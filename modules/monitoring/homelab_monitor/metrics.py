"""Only fixed probes and bounded, non-identifying status values leave this module."""

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

STATUS = Path("/var/lib/restic-status")
SERVICES = {
    "sshd.service": "SSH",
    "tailscaled.service": "Tailscale",
    "homelab-dashboard.service": "Dashboard",
    "homelab-telegram.service": "Telegram",
    "restic-backups-homelab.timer": "Backup-Timer",
}
JOBS = {"restic-backups-homelab.service": "Backup", "homelab-restore-check.service": "Restore"}
LIMITS = {"CPU": 90, "NVMe": 75, "GPU": 95, "RAM": 85}
MISSING = "nicht verfügbar"


def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ""


def probe(*argv):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=4, check=False).stdout
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return ""


def units():
    states = dict.fromkeys(SERVICES | JOBS)
    output = probe("systemctl", "show", "--no-pager", "-p", "Id,LoadState,ActiveState,Result", *states)
    for block in output.strip().split("\n\n"):
        data = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        name = data.get("Id")
        if name not in states or data.get("LoadState") != "loaded":
            continue
        active = data.get("ActiveState")
        if active in {"activating", "reloading", "deactivating"}:
            states[name] = "läuft"
        elif active == "failed":
            states[name] = "Fehler"
        elif name in JOBS:
            states[name] = "bereit" if data.get("Result") in {"success", "exec-condition"} else "Fehler"
        else:
            states[name] = "aktiv" if active == "active" else "inaktiv"
    return states


def tailscale():
    try:
        info = json.loads(probe("tailscale", "status", "--json"))
        return "online" if info["BackendState"] == "Running" and info["Self"]["Online"] is True else "offline"
    except (KeyError, TypeError, ValueError):
        return MISSING


def cpu():
    def sample():
        row = read(Path("/proc/stat")).splitlines()[0].split()[1:9]
        values = list(map(int, row))
        return sum(values), sum(values[3:5])

    try:
        first, idle = sample()
        time.sleep(0.2)
        last, end = sample()
        if last > first:
            return f"{100 * (1 - (end - idle) / (last - first)):.1f} %"
    except (IndexError, ValueError):
        pass
    return MISSING


def temperature():
    labels = {"k10temp": "CPU", "coretemp": "CPU", "nvme": "NVMe", "amdgpu": "GPU", "spd5118": "RAM"}
    result = {}
    for sensor in Path("/sys/class/hwmon").glob("hwmon*"):
        label = labels.get(read(sensor / "name"))
        if label:
            for path in sensor.glob("temp*_input"):
                try:
                    value = int(read(path)) / 1000
                except ValueError:
                    continue
                if 0 < value < 150:
                    result[label] = max(result.get(label, 0), value)
    return result


def age(name):
    try:
        return max(0, time.time() - (STATUS / name).stat().st_mtime) / 3600
    except OSError:
        return None


def collect():
    memory = {}
    for line in read(Path("/proc/meminfo")).splitlines():
        key, _, text = line.partition(":")
        if key in {"MemAvailable", "MemTotal", "SwapFree", "SwapTotal"} and text.split()[0].isdigit():
            memory[key] = int(text.split()[0]) / 2**20
    disk = shutil.disk_usage("/")
    devices = [read(p) for p in Path("/sys/class/nvme").glob("nvme*/state")]
    lan = read(Path("/sys/class/net/enp15s0/operstate"))
    up = read(Path("/proc/uptime")).partition(" ")[0]
    minutes = int(float(up) / 60) if up.replace(".", "", 1).isdigit() else None
    snapshot = read(STATUS / "restore-ok")
    return {
        "snapshot": snapshot if re.fullmatch("[0-9a-f]{8}", snapshot) else MISSING,
        "cpu": cpu(),
        "temp": temperature(),
        "mem": memory,
        "disk": 100 * disk.used / disk.total,
        "free": disk.free / 2**30,
        "total": disk.total / 2**30,
        "nvme": MISSING
        if not devices or not all(devices)
        else ("online" if all(d == "live" for d in devices) else "prüfen"),
        "uptime": MISSING
        if minutes is None
        else f"{minutes // 1440} d {minutes // 60 % 24} h {minutes % 60} min",
        "lan": lan if lan in {"up", "down"} else MISSING,
        "tailscale": tailscale(),
        "units": units(),
        "Backup": age("homelab-ok"),
        "Restore": age("restore-ok"),
    }


def memory(data, total, available):
    if total not in data or available not in data:
        return MISSING
    if data[total] == 0:
        return "deaktiviert"
    return f"{data[total] - data[available]:.1f} / {data[total]:.1f} GiB"


def panels(data):
    mem = data["mem"]
    ram = memory(mem, "MemTotal", "MemAvailable")
    temp = " · ".join(f"{key} {value:.0f} °C" for key, value in sorted(data["temp"].items()))
    disk = f"{data['disk']:.1f} % belegt · {data['free']:.1f} GiB frei"
    network = f"LAN {data['lan']} · Tailscale {data['tailscale']}"
    service = [f"{label} · {data['units'][name] or MISSING}" for name, label in SERVICES.items()]
    backups = []
    for name, label in JOBS.items():
        hours = data[label]
        age_text = MISSING if hours is None else f"vor {hours:.1f} h"
        backups.append(f"{label} · {data['units'][name] or MISSING}\nLetzter Erfolg {age_text}")
    return {
        "status": f"CPU {data['cpu']} · RAM {ram}\n{disk}\n{network}\nLaufzeit {data['uptime']}",
        "cpu": f"Auslastung {data['cpu']}\n{temp or 'Temperatur ' + MISSING}",
        "ram": f"RAM {ram}\nSwap {memory(mem, 'SwapTotal', 'SwapFree')}",
        "disk": f"System / · {data['total']:.1f} GiB\n{disk}\nNVMe · {data['nvme']}",
        "uptime": data["uptime"],
        "network": network,
        "services": "\n".join(service),
        "backups": "\n\n".join(backups) + f"\nGeprüfter Snapshot · {data['snapshot']}",
    }


def conditions(data, previous):
    """None means unknown. Losing a probe must never resolve an active incident."""
    result = {"Speicherplatz": data["disk"] >= (85 if "Speicherplatz" in previous else 90)}
    for label, limit in LIMITS.items():
        key = "Temperatur " + label
        value = data["temp"].get(label)
        result[key] = None if value is None else value >= limit - (5 if key in previous else 0)
    for name, label in (SERVICES | JOBS).items():
        state = data["units"][name]
        result[label] = None if state in {None, "läuft"} else state in {"inaktiv", "Fehler"}
    for label in JOBS.values():
        result[label + " überfällig"] = data[label] is None or data[label] >= 36
    return result
