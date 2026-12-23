# Homelab

The headless server provides interactive development over SSH and read-only monitoring over Telegram. GitHub hosts the repositories. OpenSSH and the status page are available over Tailscale. The laptop receives encrypted backups. Each host imports its roles under `modules/hosts/`. Persistent service data lives in `/var/lib`, human checkouts in `~/dev`, and enrollment credentials outside the Nix store.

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

For homelab updates, fast-forward both checkouts to the reviewed branch. Build locally, then activate only homelab from a private terminal. Leave an SSH session open during network changes.

```bash
git pull --ff-only
nix flake check --no-write-lock-file
nix build --no-link .#nixosConfigurations.school-laptop.config.system.build.toplevel .#nixosConfigurations.homelab.config.system.build.toplevel
ssh joel@homelab 'git -C ~/dev/dotfiles pull --ff-only'
ssh -t joel@homelab 'nixos-rebuild switch --flake /home/joel/dev/dotfiles#homelab --sudo'
```

Use `systemctl --failed` for service failures and `sudo nixos-rebuild switch --rollback` to return to a saved generation. For boot recovery, select a previous generation in systemd-boot. Recover application databases from compatible snapshots when rolling back a migration.

## Private access and Pixel setup

Enroll both hosts interactively with `sudo tailscale up --netfilter-mode=off --hostname=school-laptop` on the laptop and `sudo tailscale up --netfilter-mode=off --hostname=homelab --advertise-tags=tag:homelab` on the server. Enable MagicDNS. Merge [the homelab grants](tailnet-policy.json) into the tailnet policy and review overlapping grants. Preserve unrelated grants for personal devices. The administration grant permits tailnet admins to use OpenSSH on TCP 22 and the dashboard on TCP 9090. The second grant allows backups from the server to the laptop on TCP 8497. Tailscale SSH is disabled. Keep LAN recovery until a fresh external SSH session and sudo work.

1. On the Pixel 10 Pro, keep Tailscale, ConnectBot and Vanadium in the same GrapheneOS profile. In Obtainium add Tailscale's stable package page as an HTML source and filter APK links with `tailscale-android-universal-[0-9.]+\.apk$`. Alternatively download the universal APK from that same page. For Obtainium itself, use its official arm64 release and compare its signer with the fingerprint on the project site. [Tailscale stable packages](https://pkgs.tailscale.com/stable/#android) · [Upstream Android client](https://github.com/tailscale/tailscale-android) · [Obtainium](https://obtainium.imranr.dev/)
2. Accept Tailscale's VPN request, sign into the same tailnet and enable DNS. Android allows one active VPN per profile. Review **Settings → Network & internet → VPN → Tailscale** for Always-on VPN and blocking traffic when disconnected. Blocking applies to other apps in that profile too. Keep default security protections. [GrapheneOS VPN settings](https://grapheneos.org/faq#vpn-support)
3. In Obtainium add `https://github.com/connectbot/connectbot`, use stable releases and select the OSS APK (`-oss.apk` where offered). Verify the downloaded APK against upstream's signing certificate for its release and Android version. Generate a phone-only key in ConnectBot. Add its **public** key to Joel's authorized keys in `hosts/homelab/system.nix`. The phone must be signed into Tailscale with an authorized admin account. After deployment, connect to `joel@homelab` on port 22. Compare the host fingerprint using `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` over the trusted laptop session. [ConnectBot releases](https://github.com/connectbot/connectbot/releases) · [Signer verification](https://connectbot.org/guides/verify-installation/)
4. In Vanadium bookmark `http://homelab:9090/` for health over Tailscale. For alerts, install Telegram's upstream Android APK from its own site and use its built-in updates. Deny contact access, disable contact sync and enable notifications for the bot. The direct package is `org.telegram.messenger.web`; compare its signing certificate with that package's entry in Telegram's [published signer list](https://telegram.org/.well-known/assetlinks.json). Use the provider's verifiable-build instructions for independent verification. [Telegram Android](https://telegram.org/android) · [Build verification](https://core.telegram.org/reproducible-builds)
5. With Wi-Fi off, open the dashboard, start an SSH session, then lock the phone and check for a test notification. Start with default battery settings. If background delivery is late, check profile activity and the app's notification settings, then try unrestricted battery use for that app. Ending a secondary profile stops its apps. This setup needs no privileged Play services. Use an external email alert on a channel available even if the homelab is off. [GrapheneOS profiles and notifications](https://grapheneos.org/usage)

## Personal development

Git, GitHub CLI and tmux come from the shared CLI profile. Home Manager installs Codex for joel on the homelab. Work in a personal checkout over SSH.

```bash
ssh joel@homelab
cd ~/dev/PROJECT
tmux new -As codex
codex
```

Detach with Ctrl-b then d. Reattach with `tmux new -As codex`. After a reboot, use `codex resume` in the project. Keep the CLI's sandbox and approval settings enabled. Run `codex login status` and, when necessary, `codex login --device-auth` in a private terminal. Use your personal Git SSH key or `gh auth login` and verify with `gh auth status`. Set a personal commit identity before committing. [Codex CLI](https://developers.openai.com/codex/cli/features/) · [Authentication](https://developers.openai.com/codex/auth/)

## Read-only monitoring

[The monitoring module](../../modules/monitoring.nix) packages a single Python project. The dashboard and Telegram poller share fixed local probes and run as separate dynamic users. Only the poller receives the two Telegram credentials. It has no access to home directories, journal groups, privileged actions or inbound ports.

From a private Bash terminal in `nix develop .#homelab`, set `export SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/homelab.txt"` and run `sops edit hosts/homelab/telegram.enc.yaml`. Keep `telegramToken` and `telegramUsers` encrypted. The latter is a string containing a JSON array of numeric user IDs. Rebuild to rotate credentials or revoke access. Never send credentials to the bot. Telegram cloud chats lack end-to-end encryption.

Open the private chat and send `/start`. A valid command registers the authorized private chat for alerts. Use the inline menu to refresh the same message. Groups, topics, forwarded messages, attachments, unknown buttons, free text and command arguments are ignored.

| Command | View |
| --- | --- |
| `/start`, `/help` | Menu and command list |
| `/status`, `/uptime` | Summary, warnings and uptime |
| `/cpu`, `/ram` | CPU utilization, sensor maxima, RAM and swap |
| `/disk`, `/network` | Root filesystem, NVMe controller state, LAN link and Tailscale |
| `/services`, `/backups` | Fixed units, backup and restore state, age and verified snapshot ID |

The poller checks approximately once per minute. It groups incidents, repeats ongoing alerts after six hours and reports recovery. Disk usage triggers at 90%. Temperature limits are 90 °C for the CPU, 75 °C for NVMe, 95 °C for the GPU and 85 °C for memory. Recovery requires a drop of five percentage points or degrees. Missing sensors remain unknown. Controller status is separate from SMART diagnostics. Backup and restore failures trigger warnings, as does a missing or 36-hour-old success.

Check `systemctl status homelab-telegram homelab-dashboard` and `journalctl -u homelab-telegram --since today`. If polling fails, verify SOPS activation, DNS, connectivity and that only one instance uses this token. The service retries network errors with backoff. It cannot send notifications while the host or bot is offline.

An optional independent heartbeat is available. To enroll an external health check, store its private HTTPS URL as `heartbeatURL` in `hosts/homelab/heartbeat.enc.yaml` using SOPS and rebuild. The five-minute timer checks SSH, Tailscale, Telegram and the dashboard before pinging the endpoint. Configure an independent notification channel for missed pings.

## Backup and recovery

Restic writes encrypted snapshots to the append-only receiver at `rest:http://school-laptop:8497/homelab/primary/` over Tailscale. Keep the laptop awake during backup and restore. The timer checks every half hour and retries when the last successful backup is at least 24 hours old. Each run checks 5% of repository data. A separate service restores the newest snapshot with `--verify` into a private temporary directory and validates the recovery paths and monitoring state.

The snapshot includes `~/dev`, personal Codex rollout files in `~/.codex/{sessions,archived_sessions}`, the optional session index and the monitor's atomic JSON state. That file stores the update offset, recipient IDs and alert timestamps. Only reviewed Codex history filenames are selected. Login data, caches and diagnostic databases stay out. Do not store separate credentials in project directories. SSH and Tailscale identities, the machine ID and bootstrap data are intentionally sensitive recovery material. Keep the recovery age identity and encrypted SOPS files separately.

For an early backup, run on homelab when the receiver is available.

```bash
sudo touch /run/restic-backups-homelab.requested
sudo systemctl start restic-backups-homelab.service
sudo systemctl start homelab-restore-check.service
systemctl show restic-backups-homelab homelab-restore-check -p Id -p Result
sudo restic-homelab snapshots --host homelab
```

Check `/backups` and `journalctl -u homelab-restore-check`. A successful upload and a verified restore have separate timestamps. The sender suppresses raw Restic output to protect private paths. A manual `sudo restic-homelab check --read-data` reads the entire repository.

1. Keep the old node offline before restoring host identities. Restore a reviewed snapshot into an empty private directory with `sudo restic-homelab restore ID --verify --target "$restore"`. Preserve the current data separately first.
2. Stop affected writers. Restore personal checkouts and transcript files under joel's ownership. Verify the repositories with `git fsck --full`, sign in again and check `codex resume`. Review restored content before trusting project settings.
3. For monitor recovery, stop `homelab-telegram` and restore the contents of `var/lib/private/homelab-monitor/state.json` into the service's state directory. Preserve the local directory's owner and mode 0600 on the file. Start the service, check `/status` and verify a new backup. Re-register with `/start` if recovering without monitor state.
4. Older snapshots can have a different directory layout. Use the snapshot file listing to recover individual files. Treat historical diagnostic data as confidential. Retention and pruning require separate authorization on the receiver.
