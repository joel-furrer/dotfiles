"""Create a clean, history-free session and construct its Bubblewrap namespace."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

import store

TOOLS = os.environ.get("JOB_TOOLS", "/bin")


def workspace(room, project):
    root = store.ROOT / "sessions" / str(int(room["id"]))
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.resolve() != root:
        raise ValueError("Invalid session root")
    target = root / "work"
    if not target.exists():
        source = project.get("source")
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            tree = Path(tmp) / "tree"
            tree.mkdir()
            if source or room["repo"] != "scratch":
                base = Path(source or store.ROOT / "workspaces" / room["repo"])
                if not base.is_dir() or base.resolve() != base:
                    raise ValueError("Missing reviewed snapshot")
                for path in base.rglob("*"):
                    rel = path.relative_to(base)
                    if any(store.EXCLUDE.fullmatch(part) for part in rel.parts):
                        continue
                    if path.is_symlink() or path.is_dir():
                        continue
                    if not path.is_file() or path.stat().st_size > 4_000_000:
                        raise ValueError("Unreviewed file type or size")
                    contents = path.read_bytes()
                    if b"\0" in contents:
                        raise ValueError("Source requires private review")
                    dest = tree / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(contents)
                    dest.chmod(0o700 if path.stat().st_mode & 0o111 else 0o600)
            subprocess.run(
                ["gitleaks", "dir", "--no-banner", "--redact", str(tree)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
                check=True,
            )
            for argv in (
                ["init", "-q", "-b", "main"],
                ["add", "--", "."],
                [
                    "-c",
                    "user.name=Homelab",
                    "-c",
                    "user.email=agent@localhost",
                    "commit",
                    "-q",
                    "--allow-empty",
                    "-m",
                    "Reviewed snapshot",
                ],
                ["tag", "homelab-base"],
            ):
                subprocess.run(
                    ["git", *argv],
                    cwd=tree,
                    check=True,
                    timeout=60,
                    env={
                        "PATH": os.environ["PATH"],
                        "GIT_CONFIG_NOSYSTEM": "1",
                        "GIT_CONFIG_GLOBAL": "/dev/null",
                    },
                    stderr=subprocess.DEVNULL,
                )
            tree.rename(target)
    for path in (target, target / ".git", target / ".codex"):
        if path.resolve() != path:
            raise ValueError("Invalid workspace")
    if not (target / ".git").is_dir():
        raise ValueError("Missing Git metadata")
    return target


def command(room, task, project):
    work = workspace(room, project)
    action = task["action"]
    write = action in ("ask", "test", "commit", "branch")
    args = [
        "bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--setenv",
        "PATH",
        TOOLS,
        "--setenv",
        "HOME",
        "/home/job",
        "--setenv",
        "LANG",
        "C.UTF-8",
        "--setenv",
        "GIT_CONFIG_NOSYSTEM",
        "1",
        "--setenv",
        "PYTHONDONTWRITEBYTECODE",
        "1",
        "--tmpfs",
        "/tmp",
        "--dir",
        "/home/job",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
    ]
    for path in Path(os.environ["JOB_CLOSURE"]).read_text().splitlines():
        args.extend(["--ro-bind", path, path])
    args.extend(
        [
            "--dir",
            "/bin",
            "--symlink",
            TOOLS + "/sh",
            "/bin/sh",
            "--symlink",
            TOOLS + "/bash",
            "/bin/bash",
            "--setenv",
            "SHELL",
            "/bin/bash",
            "--dir",
            "/usr/bin",
            "--symlink",
            TOOLS + "/env",
            "/usr/bin/env",
            "--bind" if write else "--ro-bind",
            str(work),
            "/work",
            "--bind" if action in ("branch", "commit") else "--ro-bind",
            str(work / ".git"),
            "/work/.git",
            "--chdir",
            "/work",
        ]
    )
    if action == "test":
        test = project["test"]
        if not isinstance(test, list) or not test or not all(isinstance(x, str) for x in test):
            raise ValueError("Invalid test argv")
        return args + ["--", "sh", "-c", 'exec "$@" 2>&1', "test", *test]
    git = ["git", "--no-optional-locks", "-c", "core.hooksPath=/dev/null"]
    if action == "git":
        return args + git + ["status", "-sb"]
    if action == "branches":
        return args + git + ["branch", "--list"]
    if action == "branch":
        return args + git + ["switch", "-c", "agent/" + task["prompt"]]
    if action == "commit":
        return args + [
            "sh",
            "-ec",
            (
                "git -c core.hooksPath=/dev/null add -- . && "
                "exec git -c core.hooksPath=/dev/null -c user.name=Homelab "
                '-c user.email=agent@localhost commit -m "$1"'
            ),
            "commit",
            task["prompt"],
        ]
    if action in ("diff", "export"):
        return args + [
            "--setenv",
            "GIT_INDEX_FILE",
            "/tmp/index",
            "--setenv",
            "GIT_OBJECT_DIRECTORY",
            "/tmp/objects",
            "--setenv",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "/work/.git/objects",
            "sh",
            "-ec",
            (
                "mkdir /tmp/objects; git read-tree HEAD; git -c core.hooksPath=/dev/null add -N -- .; "
                'exec git diff --no-ext-diff --no-textconv "$1" --'
            ),
            "diff",
            "HEAD" if action == "diff" else "homelab-base",
        ]
    if action != "ask":
        raise ValueError("Unknown action")
    session_dir = work.parent / "runtime"
    sessions = session_dir / "sessions"
    sessions.mkdir(mode=0o700, parents=True, exist_ok=True)
    project_config = work / ".codex"
    project_config.mkdir(exist_ok=True)
    if any(project_config.iterdir()):
        raise ValueError("Project configuration is restricted")
    # Project skills are executable configuration as well.
    skills = work / ".agents"
    if skills.is_symlink() or (skills.exists() and (not skills.is_dir() or any(skills.iterdir()))):
        raise ValueError("Project skills are restricted")
    skills.mkdir(exist_ok=True)
    args.extend(["--ro-bind", str(skills), "/work/.agents"])
    auth = "/home/job/.codex"
    policy = {
        ":root": "read",
        "/work": "write",
        auth: "deny",
        "/session-state": "deny",
        "/transport": "deny",
        "/work/.git": "read",
        "/work/.codex": "read",
    }
    filesystem = ", ".join(f"{json.dumps(path)}={json.dumps(mode)}" for path, mode in policy.items())
    args.extend(
        [
            "--bind",
            "/var/lib/homelab-codex",
            auth,
            "--bind",
            str(session_dir),
            "/session-state",
            "--bind",
            str(sessions),
            auth + "/sessions",
            "--setenv",
            "CODEX_HOME",
            auth,
            "--setenv",
            "CODEX_SQLITE_HOME",
            "/session-state",
            "--setenv",
            "SSL_CERT_FILE",
            os.environ["JOB_CA"],
            "--ro-bind",
            str(project_config),
            "/work/.codex",
            "--ro-bind",
            os.environ["JOB_CONNECT"],
            "/connect.py",
            "--setenv",
            "HTTPS_PROXY",
            "http://127.0.0.1:8765",
            "--ro-bind",
            "/run/homelab-codex-chat.sock",
            "/transport/chat.sock",
            "--ro-bind",
            "/run/homelab-codex-login.sock",
            "/transport/login.sock",
            "sh",
            "-ec",
            ('socat TCP4-LISTEN:8765,bind=127.0.0.1,reuseaddr,fork "EXEC:python3 /connect.py" & exec "$@"'),
            "worker",
            "codex",
            "-a",
            "on-request",
            "-c",
            'default_permissions="job"',
            "-c",
            "permissions.job.filesystem={" + filesystem + "}",
            "-c",
            "permissions.job.network.enabled=false",
            "-c",
            'shell_environment_policy.inherit="none"',
            "-c",
            f'shell_environment_policy.set={{PATH="{TOOLS}",HOME="/home/job",SHELL="/bin/bash"}}',
            "-c",
            'projects."/work".trust_level="untrusted"',
            "-c",
            'web_search="disabled"',
            "-c",
            "features.default_mode_request_user_input=true",
            "-c",
            "features.apps=false",
            "-c",
            "features.multi_agent=false",
            "-c",
            'forced_login_method="chatgpt"',
            "app-server",
            "--stdio",
        ]
    )
    return args
