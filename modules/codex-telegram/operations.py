"""Bounded, socket-activated operations. No general command endpoint."""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import store


def policy():
    return json.loads(Path(os.environ["UNIT_POLICY"]).read_text())


def call(service, request):
    if service not in ("admin", "github"):
        raise ValueError("Unknown service")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(70)
        sock.connect(f"/run/homelab-{service}.sock")
        sock.sendall(json.dumps(request).encode() + b"\n")
        with sock.makefile("rb") as stream:
            return json.loads(stream.readline(65536))


def serve(handler):
    result = {"error": "unavailable"}
    try:
        request = json.loads(sys.stdin.buffer.readline(65536))
        if type(request.get("owner")) is not int or request["owner"] not in store.users():
            raise PermissionError("Unknown operator")
        action = request.get("action")
        if not isinstance(action, str) or not action.isalpha() or not action.isascii() or len(action) > 24:
            raise ValueError("Invalid action")
        print(f"Operator {request['owner']} requested {action}", file=sys.stderr, flush=True)
        result = handler(request)
        outcome = "denied" if "error" in result else "completed"
        print(f"Operation {action} {outcome}", file=sys.stderr, flush=True)
    except subprocess.CalledProcessError as error:
        program = Path(error.cmd[0]).name
        print(f"Operation failed in {program} (exit {error.returncode})", file=sys.stderr, flush=True)
    except Exception as error:  # noqa: BLE001 - do not log exception data from remote requests
        print(f"Operation rejected or failed ({type(error).__name__})", file=sys.stderr, flush=True)
    print(json.dumps(result), flush=True)
