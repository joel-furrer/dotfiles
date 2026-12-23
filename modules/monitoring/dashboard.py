"""Read-only host status for the private dashboard."""
import html
import json
import shutil
import subprocess
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def unit(name):
    result = subprocess.run(
        ["systemctl", "show", name, "-p", "LoadState", "-p", "ActiveState",
         "-p", "SubState", "--value"],
        capture_output=True, text=True, timeout=4, check=False,
    )
    return " / ".join(result.stdout.splitlines()) or "unavailable"


def cpu_sample():
    values = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(values), sum(values[3:5])


def tailscale_status():
    # A healthy TUN device can have operstate "unknown". Never return peer data.
    try:
        result = subprocess.run(
            ["tailscale", "status", "--json"], capture_output=True, timeout=3, check=True
        )
        state = json.loads(result.stdout)
        if state["BackendState"] == "Running" and state["Self"]["Online"] is True:
            return "online"
        return "offline"
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        return "unavailable"


def readings():
    first, idle = cpu_sample()
    time.sleep(0.2)
    last, idle_last = cpu_sample()
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        memory[key] = int(value.split()[0])
    disk = shutil.disk_usage("/")
    rows = {
        "Uptime": f"{float(Path('/proc/uptime').read_text().split()[0]) / 86400:.2f} days",
        "CPU utilization": f"{100 * (1 - (idle_last - idle) / max(last - first, 1)):.1f}%",
        "RAM used / total": f"{(memory['MemTotal']-memory['MemAvailable'])/2**20:.1f} / {memory['MemTotal']/2**20:.1f} GiB",
        "Root disk used / total": f"{disk.used/2**30:.1f} / {disk.total/2**30:.1f} GiB",
    }
    state = Path("/sys/class/net/enp15s0/operstate")
    rows["enp15s0"] = state.read_text().strip() if state.is_file() else "absent"
    rows["tailscale0"] = tailscale_status()
    for name in ("sshd", "tailscaled", "forgejo", "homelab-agent", "homelab-telegram",
                 "restic-backups-homelab"):
        rows[name] = unit(name + ".service")
    try:
        with urllib.request.urlopen("http://127.0.0.1:3000/api/healthz", timeout=2) as reply:
            rows["Forgejo HTTP"] = str(reply.status)
    except OSError:
        rows["Forgejo HTTP"] = "unavailable"
    for key, label in (("homelab-ok", "Backup and check"), ("restore-ok", "Verified restore")):
        stamp = Path("/var/lib/restic-status") / key
        rows[label + " (UTC)"] = (
            time.strftime("%F %T", time.gmtime(stamp.stat().st_mtime))
            if stamp.is_file() else "no successful run recorded"
        )
    return rows


class Dashboard(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        rows = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}</td></tr>"
                       for k, v in readings().items())
        page = ("<!doctype html><html lang=en><meta charset=utf-8>"
                "<meta name=viewport content='width=device-width,initial-scale=1'>"
                "<title>Homelab status</title><style>body{font:1rem system-ui;margin:2rem auto;"
                "max-width:48rem;padding:0 1rem}th,td{text-align:left;padding:.5rem;"
                "border-bottom:1px solid #aaa}</style><h1>Homelab status</h1><table>"
                + rows + "</table></html>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9090), Dashboard).serve_forever()
