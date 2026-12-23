import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


def ping(units):
    for unit in units:
        if subprocess.run(["systemctl", "is-active", "--quiet", unit], check=False).returncode:
            return False
    url = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "url").read_text().strip()
    if urlsplit(url).scheme != "https":
        return False
    try:
        for endpoint in ("http://127.0.0.1:3000/api/healthz", "http://127.0.0.1:9090/"):
            with urllib.request.urlopen(endpoint, timeout=5) as reply:
                if reply.status != 200:
                    return False
        with urllib.request.urlopen(url, timeout=10) as reply:
            return reply.status == 200
    except OSError:
        return False


if __name__ == "__main__":
    sys.exit(0 if ping(sys.argv[1:]) else 1)
