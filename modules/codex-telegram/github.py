"""One request per private socket. The App key and installation tokens stay here."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

import operations
import store

SHA = re.compile("[0-9a-f]{40}")
PROTECTED = {
    ".github",
    ".gitmodules",
    ".gitattributes",
    "workspaces.nix",
    "operations.nix",
    "codex-telegram",
    "codex-telegram.nix",
    "operations.py",
    "flake.nix",
    "flake.lock",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api(auth, path, data=None, method=None):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Authorization": "Bearer " + auth,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "homelab-publisher",
        },
        data=None if data is None else json.dumps(data).encode(),
        method=method,
    )
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=10) as reply:
        return json.load(reply)


def b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def installation(repo, write):
    creds = Path(os.environ["CREDENTIALS_DIRECTORY"])
    now = int(time.time())
    payload = {"iat": now - 60, "exp": now + 480, "iss": (creds / "id").read_text().strip()}
    message = b64(b'{"alg":"RS256","typ":"JWT"}') + b"." + b64(json.dumps(payload).encode())
    signature = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", str(creds / "key")],
        input=message,
        capture_output=True,
        timeout=5,
        check=True,
    ).stdout
    jwt = (message + b"." + b64(signature)).decode()
    app = api(jwt, f"/repos/{repo}/installation")
    mode = "write" if write else "read"
    permissions = {"contents": mode, "pull_requests": mode, "checks": "read"}
    # Installation grants can lag behind App settings. Public statuses are readable
    # without this grant. The actual status lookup remains mandatory before merge.
    if app["permissions"].get("statuses") in ("read", "write"):
        permissions["statuses"] = "read"
    result = api(
        jwt,
        f"/app/installations/{int(app['id'])}/access_tokens",
        {
            "repositories": [repo.split("/")[1]],
            "permissions": permissions,
        },
    )
    return result["token"], app["app_slug"] + "[bot]"


def git(root, *args, token=None):
    env = {
        "HOME": str(root),
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ALLOW_PROTOCOL": "https",
        "GIT_SSL_CAINFO": os.environ.get("GIT_SSL_CAINFO", "/etc/ssl/certs/ca-certificates.crt"),
    }
    if token:
        basic = base64.b64encode(("x-access-token:" + token).encode()).decode()
        env.update(
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
            GIT_CONFIG_VALUE_0="Authorization: Basic " + basic,
        )
    return subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "http.followRedirects=false",
            "-c",
            "user.name=Homelab",
            "-c",
            "user.email=homelab@localhost",
            *args,
        ],
        cwd=root,
        env=env,
        capture_output=True,
        timeout=25,
        check=True,
    ).stdout


def apply_patch(root, patch):
    # Never check out untrusted repository content or execute repository helpers.
    file = root / "review.patch"
    file.write_bytes(patch)
    git(root, "apply", "--cached", "--whitespace=error", "--", str(file))
    raw = git(root, "diff", "--cached", "--raw", "-z", "--no-renames").split(b"\0")
    if not 3 <= len(raw) <= 201:
        raise ValueError("Empty or large change")
    for info, path in zip(raw[::2], raw[1::2]):
        name = Path(path.decode())
        modes = info.split()[:2]
        if (
            not re.fullmatch(r"[A-Za-z0-9_./ -]+", str(name))
            or name.is_absolute()
            or any(
                part in PROTECTED or part.startswith(".") or store.EXCLUDE.fullmatch(part)
                for part in name.parts
            )
            or modes[1] not in (b"100644", b"100755")
            or modes[0] not in (b":100644", b":100755", b":000000")
        ):
            raise PermissionError("Protected change")
    subprocess.run(
        ["gitleaks", "stdin", "--redact", "--no-banner"],
        input=patch,
        capture_output=True,
        timeout=10,
        check=True,
    )
    return git(root, "write-tree").decode().strip()


def sync(repo, token, base):
    # Materialize only inert regular files. Never expose Git history or credentials.
    destination = Path("/var/lib/homelab-import") / base
    if destination.is_dir():
        return {"base": base}
    with (
        tempfile.TemporaryDirectory() as workspace,
        tempfile.TemporaryDirectory(dir=destination.parent) as staging,
    ):
        root = Path(workspace)
        git(root, "init", "-q", "-b", "main")
        git(
            root,
            "fetch",
            "--depth=1",
            "--no-tags",
            f"https://github.com/{repo}.git",
            "refs/heads/main",
            token=token,
        )
        if git(root, "rev-parse", "FETCH_HEAD").decode().strip() != base:
            return {"error": "stale"}
        git(root, "archive", "--format=tar", "--output=snapshot.tar", base)
        tree = Path(staging) / "tree"
        tree.mkdir()
        total = 0
        with tarfile.open(root / "snapshot.tar") as archive:
            for entry in archive:
                path = Path(entry.name)
                if not entry.isfile() or any(store.EXCLUDE.fullmatch(part) for part in path.parts):
                    continue
                total += entry.size
                if path.is_absolute() or ".." in path.parts or entry.size > 4000000 or total > 64000000:
                    raise ValueError("Source exceeds import policy")
                dest = tree / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                data = archive.extractfile(entry).read()
                if b"\0" in data:
                    raise ValueError("Binary source")
                dest.write_bytes(data)
                dest.chmod(0o750 if entry.mode & 0o111 else 0o640)
        subprocess.run(
            ["gitleaks", "dir", "--no-banner", "--redact", str(tree)],
            capture_output=True,
            check=True,
            timeout=15,
        )
        for folder in [tree, *tree.rglob("*")]:
            if folder.is_dir():
                folder.chmod(0o2750)
        tree.rename(destination)
    return {"base": base}


def publish(repo, token, request, base):
    patch = request["patch"].encode()
    digest = hashlib.sha256(patch).hexdigest()
    if not 0 < len(patch) <= 24000 or digest != request["digest"] or not store.safe(request["patch"]):
        raise PermissionError("Unreviewed export")
    branch = f"agent/review-{int(request['task'])}-{digest[:12]}"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        git(root, "init", "-q", "-b", "main")
        git(root, "remote", "add", "origin", f"https://github.com/{repo}.git")
        git(root, "fetch", "--depth=1", "--no-tags", "origin", "refs/heads/main", token=token)
        if git(root, "rev-parse", "FETCH_HEAD").decode().strip() != base:
            return {"error": "stale"}
        git(root, "update-ref", "refs/heads/main", base)
        git(root, "read-tree", "HEAD")
        tree = apply_patch(root, patch)
        commit = (
            git(root, "commit-tree", tree, "-p", base, "-m", f"Apply reviewed export {request['task']}")
            .decode()
            .strip()
        )
        git(root, "push", "origin", f"{commit}:refs/heads/{branch}", token=token)
    pr = api(
        token,
        f"/repos/{repo}/pulls",
        {
            "title": f"Review export {request['task']}",
            "head": branch,
            "base": "main",
            "draft": True,
            "body": "Reviewed workspace export. SHA-256 `" + digest + "`.",
        },
    )
    return {"pr": pr["number"], "sha": commit, "base": base, "draft": True}


def checks_ok(token, repo, sha, required):
    checks = api(token, f"/repos/{repo}/commits/{sha}/check-runs?per_page=100")
    runs = checks["check_runs"]
    status = api(token, f"/repos/{repo}/commits/{sha}/status?per_page=100")
    return (
        bool(required)
        and checks["total_count"] == len(runs)
        and all(run["conclusion"] == "success" for run in runs)
        and set(required) <= {run["name"] for run in runs if run["app"]["slug"] == "github-actions"}
        and (status["total_count"] == 0 or status["state"] == "success")
    )


def handle(request):
    project = store.registry()[request["project"]]
    repo = project["github"]
    action = request["action"]
    if project["privacy"] != "full" or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise PermissionError("Repository denied")
    if action not in ("info", "publish", "check", "merge", "sync"):
        raise PermissionError("Action denied")
    token, bot = installation(repo, action in ("publish", "merge"))
    base = api(token, f"/repos/{repo}/git/ref/heads/main")["object"]["sha"]
    if not SHA.fullmatch(base):
        raise ValueError("Invalid branch")
    if action == "info":
        return {"base": base}
    if action == "sync":
        return sync(repo, token, base)
    if request["base"] != base:
        return {"error": "stale"}
    if action == "publish":
        return publish(repo, token, request, base)
    number = int(request["pr"])
    pr = api(token, f"/repos/{repo}/pulls/{number}")
    sha = request["sha"]
    if (
        not SHA.fullmatch(sha)
        or pr["user"]["login"] != bot
        or pr["state"] != "open"
        or pr["head"]["sha"] != sha
        or pr["base"]["sha"] != base
        or pr["base"]["ref"] != "main"
        or pr["head"]["repo"]["full_name"] != repo
        or not pr["head"]["ref"].startswith("agent/review-")
    ):
        return {"error": "stale"}
    green = checks_ok(token, repo, sha, project.get("requiredChecks", []))
    if action == "check":
        return {"green": green, "draft": pr["draft"], "pr": number, "sha": sha, "base": base}
    if not green or not project.get("allowMerge") or not pr["mergeable"]:
        return {"error": "checks"}
    if pr["draft"]:
        ready = api(
            token,
            "/graphql",
            {
                "query": "mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id}){pullRequest{isDraft}}}",
                "variables": {"id": pr["node_id"]},
            },
        )
        if ready.get("errors") or ready["data"]["markPullRequestReadyForReview"]["pullRequest"]["isDraft"]:
            return {"error": "checks"}
    result = api(token, f"/repos/{repo}/pulls/{number}/merge", {"sha": sha, "merge_method": "merge"}, "PUT")
    if not result["merged"]:
        return {"error": "checks"}
    print(f"Merged {repo} PR {number} at {sha}", file=sys.stderr, flush=True)
    return {"merged": result["sha"]}


if __name__ == "__main__":
    operations.serve(handle)
