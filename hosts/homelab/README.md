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

## Mobile development

The feature in `modules/codex-telegram.nix` contributes to `profiles.homelab`. It runs two systemd services under the unprivileged `homelab-agent` account with different mount restrictions. The Telegram transport owns long polling and receives its token through LoadCredential. Only the worker sees the ChatGPT login. Both check the numeric allowlist. No webhook, inbound port, desktop process or shared GitHub credential is required.

### Enrollment and updates

Enter `nix develop .#homelab` and set `export SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/homelab.txt"` in Bash. Keep the recovery identity offline too. Use `sops edit hosts/homelab/agent.enc.yaml` for `telegramToken` and `telegramUsers` (a string containing a JSON array of numeric IDs). Deploy and restart both services after changes to credentials. In a private SSH terminal on the server, run

```bash
sudo -u homelab-agent env HOME=/var/lib/homelab-codex CODEX_HOME=/var/lib/homelab-codex codex login --device-auth
sudo -u homelab-agent env HOME=/var/lib/homelab-codex CODEX_HOME=/var/lib/homelab-codex codex login status
```

[ChatGPT sign-in](https://developers.openai.com/codex/auth/) uses the account's allowance and refreshes automatically during use. Re-enroll after revocation, expiry or restore. API-key accounts are rejected. Stop work if the account runs out of allowance. When updating the locked Codex package, regenerate its schema locally with `codex app-server generate-json-schema --out "$tmp"` in a temporary directory. Recheck [App Server](https://developers.openai.com/codex/app-server/) initialization, thread resume, input requests and approvals against that version. The CLI labels App Server experimental. The default-mode question tool is also experimental.

### Everyday use

1. Open the private chat and send `/start`. Select **Projects** or send `/new scratch`. The first natural-language task needs confirmation. Continue by sending messages. Use `/settings` to switch language.
2. Reply directly to a question or use its buttons. Review prompts before approving. The bot rejects command escalation, additional permissions, secret input and unknown tools. In-sandbox edits may proceed automatically. Only bounded workspace patches qualify for interactive file approvals. The initial task confirmation and local Git confirmations belong to the bot.
3. Use `/tasks`, `/cancel`, `/retry`, `/git`, `/diff`, `/test`, `/branches`, `/branch NAME`, `/commit MESSAGE` and `/pr` (draft text). Git status and diff refer to the current session's HEAD. Check the diff before committing. Tests execute the project's declared argv without network or login mounts.
4. Use `/sessions`, `/use ID`, `/rename NAME`, `/archive`, `/restore ID` or `/delete ID`. Deletion requires an archived session and confirmation. It hides the session and retains its files for recovery. Each private topic has its own selection. If [private topics](https://core.telegram.org/bots/api#user) are disabled, use the same menu in the main chat. Groups, forwards and attachments are ignored.
5. For dotfiles, use the GitHub workflow below. For manual publication over SSH, configure your own Git identity and GitHub CLI on homelab and run `homelab-publish ID` after `/export`. This path uses your personal credentials. Review the patch and select a new branch before pushing.

### GitHub workflow

The [GitHub App](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app) is installed only on selected repositories. Set Contents and Pull requests to read/write, Checks and Commit statuses to read-only and disable webhooks. Never grant branch protection bypass. Run `nix develop .#homelab --command python3 modules/codex-telegram/enroll.py` from a private terminal for initial enrollment. Store the downloaded PEM outside the checkout with mode 0600 and retain a protected recovery copy. Rotate with `sops edit hosts/homelab/github.enc.yaml`, deploy and revoke the old key. Only the socket-activated publisher receives the signing identity. It requests short-lived tokens scoped to one repository.

1. Choose a Full project with a declared `github` mapping. Use `/github` to check access and `/sync` to open a fresh main snapshot. The import accepts regular text files up to 4 MB each and 64 MB total. Existing sessions retain their edits. Resolve conflicts by reviewing changes against a new snapshot.
2. Review `/diff`, run `/test` and request `/export`. This includes session commits. Check the exact export before confirming publication. Only additions and edits to ordinary files are eligible. Deletions, links, hidden files, policy changes and patches larger than 24,000 bytes require manual review.
3. The publisher applies the patch to the reviewed main revision without checking out files or running hooks. It pushes a new branch and creates a draft PR. Use `/checks` in that session to inspect CI. When all checks pass, the separate merge button marks the draft ready and requests a regular merge tied to the reviewed head SHA. GitHub enforces its repository rules. The service rechecks the base and PR head before merging. GitHub’s merge endpoint pins only the head. For concurrent writers, require an up-to-date branch in the repository rules. If delivery fails, inspect the branch and PR on GitHub before retrying.
4. A new repository needs both an App installation grant and a reviewed registry entry. Merge requires `allowMerge = true` and nonempty `requiredChecks` matching GitHub Actions check names. The GitHub workflow evaluates the flake and runs the bot tests. It never activates a machine.

### Private reviews and administration

Use the existing Forgejo interface over Tailscale for projects hosted there. Read sensitive local reports over SSH. The dashboard is a status screen and has no file browser. [Official Codex remote connections](https://learn.chatgpt.com/docs/remote-connections) support desktop access to an SSH project. The documented mobile pairing requires an online desktop host. Keep the local App Server on stdio.

Use `/status` for health, `/services` for unit state and categorized journal events, and `/backups` for snapshot and restore timestamps. The [unit policy](operations.nix) controls supported verbs. Only the dedicated admin identity can ask systemd to restart the explicitly listed services. Telegram checks the queue and requires a separate expiring confirmation. A shared job lock prevents a restart from overlapping active work. Neither the agent sandbox nor the Telegram commands expose a privileged shell. Audit with `journalctl -u 'homelab-admin@*' -u 'homelab-github@*'`. SSH, networking, backup deletion, reboot, deployment and rollback are outside this interface.

### Project policy

[Telegram bot chats](https://telegram.org/faq#q-how-secure-is-telegram) are cloud chats. Never send passwords, private data, raw logs or credentials. Content filters cannot recognize every secret. Only register sources you are authorized to share with the model provider. The public dotfiles snapshot comes from the deployed flake. Scratch starts empty. No repository is discovered automatically.

| `privacy` in [workspaces.nix](workspaces.nix) | Telegram delivery |
| --- | --- |
| `full` | Scanned answers, questions, diffs and test output |
| `restricted` | Status and report reference. Explicit per-result disclosure for content including answers |
| `status-only` | Status and private SSH report reference |
| `disabled` or omitted | Hidden and denied |

For another repository, first review it over SSH. Use a fresh directory under `/var/lib/homelab-agent/workspaces/NAME` owned by the worker and mode 0700. Import only reviewed tracked files, for example from a private Bash terminal on homelab:

```bash
set -o pipefail
dest=/var/lib/homelab-agent/workspaces/example
sudo -u homelab-agent mkdir -m 700 "$dest" &&
  git -C ~/dev/example archive HEAD | sudo -u homelab-agent tar -xf - -C "$dest"
```

Add `example = { privacy = "restricted"; test = [ "make" "test" ]; };` to the registry, review and deploy. Never reference a private checkout as a Nix path. New sessions copy a filtered snapshot, excluding symlinks, Git history, secret files and local configuration. Gitleaks checks the import. Existing sessions keep their own copies. Changes proposed in a session cannot change the deployed registry. When tightening policy, stop both services before deployment and review outstanding tasks. Older Telegram messages remain in Telegram.

### Operations and recovery

SQLite WAL holds selections, tasks, short-lived decisions and the update watermark under `/var/lib/homelab-telegram`. Older queue records remain inert. Worker sessions, Git copies and scanned reports live under `/var/lib/homelab-agent`. Each turn runs a local App Server over stdio in Bubblewrap. The outer namespace sees only the job closure, session workspace, runtime state and fixed TLS routes to ChatGPT and OpenAI authentication. Codex's inner permissions deny shell access to authentication, session state, proxy sockets and network. Repository text and tool output cannot authorize actions. Only the Telegram operator can respond to a current request in the originating conversation.

Allow 10 minutes for decisions, 15 minutes for queued tasks and 30 minutes per execution. One model turn and one local task can run concurrently in separate sessions. The queue serializes model turns to protect the shared login. Cancellation or interruption may leave partial edits. Inspect `/diff` before retrying. Restarting the worker marks running work interrupted. It never automatically replays a running command. Delivery may repeat after transport failure. Use `/tasks` to redisplay a pending question. Large reports are capped for Telegram. Review the corresponding file over SSH. Only the review group can read reports.

Check `systemctl status homelab-{telegram,agent} homelab-codex-{chat,login}.socket`, `journalctl -u homelab-agent -u homelab-telegram --since today` and the login status privately. If the bot is silent, verify the allowlist, polling exclusivity, network and SOPS deployment. Use `sudo systemctl restart homelab-agent homelab-telegram` after confirming that no work is active. Follow the offline recovery procedure below before starting a restored queue. Keep retained reports and archived sessions until manually reviewed. The ChatGPT login is excluded from the agent snapshot.

## Alerts

For outage alerts, create an external Healthchecks check with a five-minute period, a grace interval and an email destination independent of the server. Use `sops edit hosts/homelab/heartbeat.enc.yaml` to store its private HTTPS ping URL as `heartbeatURL` and rebuild. The timer sends a heartbeat only when SSH, Tailscale, Forgejo and the dashboard are healthy; enrolled agent services must be active too. With the external check receiving pings, stop `homelab-heartbeat.timer`, verify a phone alert, restart it and confirm recovery. [Healthchecks](https://healthchecks.io/docs/)

## Backup and recovery

Homelab sends encrypted Restic snapshots to the append-only receiver at `rest:http://school-laptop:8497/homelab/primary/` over Tailscale. The timer retries every 30 minutes once the last success is 24 hours old. Keep the receiver online for both upload and verification. Check `/backups` for age, the last ten snapshots and the last verified restore. An old success does not confirm a newer upload.

The sender copies Forgejo, worker state and Telegram into `/var/cache/homelab-snapshot`. It locks out new work and briefly stops writers for a final consistent pass. Live paths also include imported GitHub snapshots, `~/dev`, SSH and Tailscale identities, machine ID and bootstrap data. Keep the age recovery identity, encrypted SOPS files and recovery instructions separately. The Codex login directory and ephemeral GitHub tokens stay outside the snapshot. The [agent filter](agent-backup.filter) keeps session transcripts and durable SQLite state, excluding diagnostic databases and their journals. Review new runtime files when upgrading Codex. Snapshots predating this filter can contain diagnostic data. Keep them protected and omit runtime log databases during recovery. SSH and Tailscale identities, Forgejo signing keys and internal secrets are intentional recovery material.

After each completed backup and repository check, `homelab-restore-check` restores the newest snapshot into a private temporary directory with `--verify`. It checks both SQLite databases, workspace and session directories, import references and recovery paths. Allow space for a full restore. To test on demand on homelab, first check for idle services. The first two commands request an early backup. The third can also verify an existing backup independently.

```bash
sudo touch /run/restic-backups-homelab.requested
sudo systemctl start restic-backups-homelab.service
sudo systemctl start homelab-restore-check.service
systemctl show restic-backups-homelab homelab-restore-check -p Id -p Result
sudo restic-homelab snapshots --host homelab
```

If the receiver is unreachable, check Tailscale and that the laptop is awake. Check `journalctl -u homelab-restore-check` and the backup unit result. The sender suppresses raw Restic output to protect paths. A manual `sudo restic-homelab check --read-data` reads the whole repository.

### Recover a machine or service

1. Keep the original node offline when restoring its identities. On a trusted system, restore a reviewed snapshot ID into a private, empty directory with `sudo restic-homelab restore ID --verify --target "$restore"`. Compare known files and run `git fsck --full` inside restored checkouts. Preserve the current state separately before replacing anything.
2. Stop the backup timer and all affected writers. Recover Forgejo, `homelab-agent` and `homelab-telegram` from the staged directories under `var/cache/homelab-snapshot/` into `/var/lib/`. Restore `var/lib/homelab-import` from the same snapshot. Preserve ownership, modes and WAL files. Restore host identities and human checkouts separately as needed.
3. With both bot services stopped and the clock synchronized, run `sudo -u homelab-agent homelab-recover-queue`. This interrupts unfinished tasks, clears outstanding decisions and rejects Telegram messages dated at or before recovery. Check GitHub for publications or merges that occurred after the snapshot. Re-enroll ChatGPT as above.
4. Start the restored services and timer. Verify Forgejo access, `/status`, `/sessions`, a harmless follow-up and a new backup. Keep the prior state until the checks pass. Retention is a separate action on the laptop. Only after approval, `sudo systemctl start restic-receiver-maintenance.service` verifies the repository, retains 7 daily, 5 weekly and 12 monthly snapshots and prunes.
