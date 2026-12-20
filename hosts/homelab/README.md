# Homelab

The headless server runs OpenSSH, Forgejo and a status page on its tailnet. The laptop receives encrypted backups. Each host imports its roles under `modules/hosts/`. Persistent service data lives in `/var/lib`, human checkouts in `~/dev`, and enrollment credentials outside the Nix store.

## Install and update

For a fresh installation, boot a trusted NixOS UEFI installer, verify its SSH host key at the console and compare `lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS` with [the Disko target](storage.nix). Obtain fresh approval before erasing it. Disko replaces the target with a 1 GiB EFI partition and an ext4 root. Restore the server SSH identity from private recovery media before activation or re-encrypt its SOPS files to the new host key. Stage the identity under `$stage/etc/ssh/` with private keys mode 0600. Prepare the console password in a private Bash terminal:

```bash
stage=$(mktemp -d "${XDG_RUNTIME_DIR}/homelab.XXXXXXXX")
install -dm700 "$stage/var/lib/homelab-bootstrap"
(umask 077; mkpasswd -m yescrypt > "$stage/var/lib/homelab-bootstrap/joel.hash")
```

After verifying the device and staging the keys, set `installer` to the verified address. From the repository root on the laptop, the following command **erases the Disko target**. Retain the staging directory privately until SSH and sudo on the new host work.

```bash
nix run github:nix-community/nixos-anywhere/d4613c2d04de3d3e0208f8dc1fcbdd0b655b3d4a -- \
  --flake .#homelab --extra-files "$stage" --ssh-option StrictHostKeyChecking=yes \
  --phases disko,install,reboot --target-host "root@$installer"
```

For updates, fast-forward both checkouts to the reviewed branch. Build on the laptop, then activate in your private terminal. Leave an SSH session open during network changes.

```bash
git pull --ff-only
nix flake check --no-write-lock-file
nix build --no-link .#nixosConfigurations.school-laptop.config.system.build.toplevel .#nixosConfigurations.homelab.config.system.build.toplevel
nixos-rebuild switch --flake .#school-laptop --sudo
ssh joel@homelab 'git -C ~/dev/dotfiles pull --ff-only'
ssh -t joel@homelab 'nixos-rebuild switch --flake /home/joel/dev/dotfiles#homelab --sudo'
```

Use `systemctl --failed` for service failures and `sudo nixos-rebuild switch --rollback` to return to a saved generation. For boot recovery, select a previous generation in systemd-boot. Recover application databases from compatible snapshots when rolling back a migration.

## Private access and Pixel setup

Enroll both hosts interactively with `sudo tailscale up --netfilter-mode=off --hostname=school-laptop` on the laptop and `sudo tailscale up --netfilter-mode=off --hostname=homelab --advertise-tags=tag:homelab` on the server. Enable MagicDNS. Merge [the homelab grants](tailnet-policy.json) into the tailnet policy and review overlapping grants. The first grant covers administrators. The second allows backups from the server to the laptop on TCP 8497. Keep LAN recovery until a fresh external SSH session and sudo work.

1. On the Pixel 10 Pro, keep Tailscale, ConnectBot and Vanadium in the same GrapheneOS profile. In Obtainium add Tailscale's stable package page as an HTML source and filter APK links with `tailscale-android-universal-[0-9.]+\.apk$`. Alternatively download the universal APK from that same page. For Obtainium itself, use its official arm64 release and compare its signer with the fingerprint on the project site. [Tailscale stable packages](https://pkgs.tailscale.com/stable/#android) · [Upstream Android client](https://github.com/tailscale/tailscale-android) · [Obtainium](https://obtainium.imranr.dev/)
2. Accept Tailscale's VPN request, sign into the same tailnet and enable DNS. Android allows one active VPN per profile. Review **Settings → Network & internet → VPN → Tailscale** for Always-on VPN and blocking traffic when disconnected. Blocking applies to other apps in that profile too. Keep default security protections. [GrapheneOS VPN settings](https://grapheneos.org/faq#vpn-support)
3. In Obtainium add `https://github.com/connectbot/connectbot`, use stable releases and select the OSS APK (`-oss.apk` where offered). Verify the downloaded APK against upstream's signing certificate for its release and Android version. Generate a phone-only key in ConnectBot. Add its **public** key to Joel's authorized keys in `hosts/homelab/system.nix`; add the phone's verified tailnet address to the administration grant. After deployment, connect to `joel@homelab` on port 22. Compare the host fingerprint using `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` over the trusted laptop session. [ConnectBot releases](https://github.com/connectbot/connectbot/releases) · [Signer verification](https://connectbot.org/guides/verify-installation/)
4. In Vanadium bookmark `http://homelab:9090/` for health and `http://homelab:3000/` for Forgejo. Tailscale encrypts both connections. For chat tasks, install Telegram's upstream Android APK from its own site and use its built-in updates. Deny contact access, disable contact sync and enable notifications for the bot. The direct package is `org.telegram.messenger.web`; compare its signing certificate with that package's entry in Telegram's [published signer list](https://telegram.org/.well-known/assetlinks.json). Use the provider's verifiable-build instructions for independent verification. [Telegram Android](https://telegram.org/android) · [Build verification](https://core.telegram.org/reproducible-builds)
5. With Wi-Fi off, open both bookmarks, start an SSH session, then lock the phone and check for a test notification. Start with default battery settings. If background delivery is late, check profile activity and the app's notification settings, then try unrestricted battery use for that app. Ending a secondary profile stops its apps. This setup needs no privileged Play services. Use an external email alert on a channel available even if the homelab is off. [GrapheneOS profiles and notifications](https://grapheneos.org/usage)

## Development and Forgejo

Use `ssh joel@homelab`, `tmux new -As PROJECT` and a separate clone under `~/dev/PROJECT`. Run `nix develop` in a trusted project. Authenticate interactive Codex on the server with `codex login --device-auth` and verify with `codex login status`. From ConnectBot, `tmux new -As codex` also gives the phone a persistent interactive Codex terminal. Use `gh auth login` separately for GitHub. [Codex authentication](https://developers.openai.com/codex/auth/)

Forgejo registration is closed. On the server, create the first admin in Bash, with the operator's public age recipient from `.sops.yaml`. Import the encrypted result into your password manager privately, change the initial password and enable 2FA.

```bash
set -o pipefail
read -rp 'Administrator email: ' email
read -rp 'Recovery age recipient: ' recipient
sudo -u forgejo forgejo --work-path /var/lib/forgejo --config /var/lib/forgejo/custom/conf/app.ini \
  admin user create --username joel --email "$email" --admin --random-password \
  | age -r "$recipient" -o "$HOME/forgejo-initial.age"
```

Add your public Git key in Forgejo account settings. Clone with `git clone ssh://forgejo@homelab:2222/joel/PROJECT.git` or use the web UI's HTTP clone URL. For a GitHub pull mirror, use Forgejo's migration form. Private upstreams require a read-only credential scoped to the repository. Actions runners are disabled.

## Mobile jobs and alerts

From the checkout, enter `nix develop .#homelab` and set `export SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/homelab.txt"` in Bash. Keep an offline recovery copy of that identity. SOPS encrypts each service file to its host and the recovery recipient. Edit using `sops edit hosts/homelab/agent.enc.yaml` and track only ciphertext. Set `telegramToken` (from BotFather) and `telegramUsers` (a string containing a JSON array of authorized numeric IDs). From an SSH terminal on homelab, enroll the dedicated worker with `sudo -u homelab-agent env HOME=/var/lib/homelab-codex CODEX_HOME=/var/lib/homelab-codex codex login --device-auth`. Verify with the same command ending in `login status`. The CLI uses its ChatGPT login for approved model jobs. Re-enroll after recovering the host. A private `scratch` workspace is available for new tasks. [Codex non-interactive execution](https://developers.openai.com/codex/noninteractive/)

Authorize a secret-free working copy in `hosts/homelab/workspaces.json`, for example `{"example":{"test":["python3","-m","unittest","discover"]}}`. Import the reviewed tracked files without repository credentials on the server:

```bash
set -o pipefail
work=/var/lib/homelab-agent/workspaces/example
sudo -u homelab-agent mkdir -m 700 "$work"
git -C ~/dev/example archive HEAD | sudo -u homelab-agent tar -xf - -C "$work"
sudo -u homelab-agent git -C "$work" init -b main
sudo -u homelab-agent git -C "$work" add .
sudo -u homelab-agent git -C "$work" -c user.name=Homelab -c user.email=agent@localhost commit -m 'Import reviewed source'
```

Rebuild after changing encrypted files or the registry. In a private bot chat use `/status`, `/repos`, then `/new REPO TASK` and `/approve ID` or `/reject ID`. Jobs run in isolated drafts. The bot sends progress and completion notices. Use `/jobs`, `/cancel ID`, `/sessions`, or `/continue ID TASK`. Use `/test ID`, `/diff ID`, `/branch ID NAME` and `/pr ID` to test, review or prepare a change. Use `/logs ID` for the SSH command to read the result. Review and publish changes under your human Git identity.

Bot chats are Telegram cloud chats. Telegram receives prompts and job metadata. Model requests send authorized source context to the API provider. Review output and diffs over SSH. Keep secrets out of workspaces. [Telegram privacy](https://telegram.org/faq#q-how-secure-is-telegram)

For outage alerts, create an external Healthchecks check with a five-minute period, a grace interval and an email destination independent of the server. Use `sops edit hosts/homelab/heartbeat.enc.yaml` to store its private HTTPS ping URL as `heartbeatURL` and rebuild. The timer sends a heartbeat only when SSH, Tailscale, Forgejo and the dashboard are healthy; enrolled agent services must be active too. With the external check receiving pings, stop `homelab-heartbeat.timer`, verify a phone alert, restart it and confirm recovery. [Healthchecks](https://healthchecks.io/docs/)

## Backup and recovery

Homelab sends encrypted snapshots to `rest:http://school-laptop:8497/homelab/primary/`. The authenticated receiver binds to `tailscale0` and permits appends. Every half hour the sender retries a due daily backup. Before uploading, it quiesces Forgejo and the agent briefly for a consistent local copy. The backup includes `~/dev`, agent state, host identities and local recovery state. Keep offline copies of the recovery age key and encrypted credentials. Configure another destination in `hosts/homelab/backup.nix`.

On homelab, verify the receiver path with `curl --max-time 10 -s -o /dev/null -w '%{http_code}\n' http://school-laptop:8497/homelab/primary/config`. An unauthenticated request should receive 401. For a backup and restore drill, run in Bash:

```bash
sudo systemctl start restic-backups-homelab.service
sudo restic-homelab snapshots
restore=$(sudo mktemp -d /var/tmp/homelab-restore.XXXXXXXX)
sudo restic-homelab restore latest --target "$restore"
sudo sqlite3 -readonly "$restore/var/cache/homelab-snapshot/forgejo/data/forgejo.db" 'PRAGMA integrity_check;'
sudo restic-homelab check --read-data
```

Compare a known file and run `git fsck --full` inside a restored checkout. For service recovery, stop its writers, restore the staged service directory from `var/cache/homelab-snapshot/` to `/var/lib/` with ownership intact, then start it. Keep restored host identities offline until the original node is off. On the laptop, separately authorize retention with `sudo systemctl start restic-receiver-maintenance.service` after reviewing a restore. It verifies the repository, retains 7 daily, 5 weekly and 12 monthly snapshots, then prunes.
