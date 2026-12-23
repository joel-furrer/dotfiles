"""Encrypt the GitHub App identity directly from a private operator terminal."""

import json
import re
import subprocess
from pathlib import Path


def main():
    dest = Path("hosts/homelab/github.enc.yaml")
    if dest.exists():
        raise SystemExit("Already enrolled. Rotate with sops edit instead.")
    app = input("Numeric GitHub App ID: ").strip()
    key = Path(input("Downloaded PEM path: ").strip()).expanduser().resolve(strict=True)
    if not re.fullmatch(r"[1-9][0-9]{0,15}", app) or key.is_relative_to(Path.cwd()):
        raise SystemExit("Use a numeric App ID and a key outside the repository.")
    pem = key.read_text()
    if not pem.startswith(("-----BEGIN RSA PRIVATE KEY-----", "-----BEGIN PRIVATE KEY-----")):
        raise SystemExit("Expected a GitHub App signing key.")
    data = json.dumps({"githubAppId": app, "githubAppKey": pem}).encode()
    result = subprocess.run(
        [
            "sops",
            "encrypt",
            "--filename-override",
            str(dest),
            "--input-type",
            "json",
            "--output-type",
            "yaml",
        ],
        input=data,
        stdout=subprocess.PIPE,
        check=True,
    )
    if b"githubAppKey: ENC[" not in result.stdout or b"PRIVATE KEY" in result.stdout:
        raise SystemExit("Encryption failed.")
    with dest.open("xb") as output:
        output.write(result.stdout)
    print("Encrypted GitHub App credentials saved.")


if __name__ == "__main__":
    main()
