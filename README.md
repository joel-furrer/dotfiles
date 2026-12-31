# NixOS dotfiles

[Homelab operations](hosts/homelab/README.md)

| Flake output | System | Profile |
| --- | --- | --- |
| `nixosConfigurations.school-laptop` | HP EliteBook, x86_64, UEFI/systemd-boot | Shared tools, KDE Plasma and school software |
| `nixosConfigurations.wsl-work` | NixOS-WSL, x86_64 | Shared tools, Windows integration and work packages |
| `nixosConfigurations.homelab` | Ryzen 9 9950X, x86_64, UEFI/systemd-boot | [SSH development, private status dashboard and Telegram alerts](hosts/homelab/README.md) |

The laptop runs NixOS 26.05. WSL and homelab use the locked `nixos-unstable` input. Each host imports its matching Home Manager NixOS module and sets the system and home `stateVersion` to `"26.05"`. The public WSL host builds independently. The existing work installation uses the private extension described below.

## Architecture

`import-tree` discovers Nix files recursively under `modules/`, skipping underscore-prefixed paths. Each discovered file is a flake-parts module, including nested `default.nix` files. Keep data files outside that search or prefix their paths with an underscore. Features contribute NixOS modules to deferred profiles such as `base`, `desktop`, `wsl` and `homelab`. Each profile has type `deferredModule`. Nix merges its contributions when a host imports it. For example, `modules/fish/default.nix` sets the login shell and manages the user's Fish files together. [Dendritic pattern](https://github.com/mightyiam/dendritic) · [flake-parts](https://flake.parts/) · [import-tree](https://github.com/vic/import-tree)

| Path | Purpose |
| --- | --- |
| `flake.nix` | Inputs and flake-parts entry point |
| `modules/profiles.nix` | Profile declarations |
| `modules/{tailscale,backup-source,backup-receiver}.nix` | Shared private networking, Restic source and append-only laptop receiver |
| `modules/monitoring.nix` | [Read-only dashboard, alerts and Telegram status](hosts/homelab/README.md#read-only-monitoring) |
| `modules/hosts/*.nix` | Host composition |
| `modules/account.nix` | User account and Home Manager integration |
| `modules/fish/` | Fish aliases, functions, interactive settings and prompt |
| `modules/neovim/` | Plugin and language server packages, native Lua configuration and offline check |
| `modules/{git,direnv,lf}.nix` | Other shared program configuration |
| `modules/formatting.nix` | treefmt-nix formatter and check |
| `modules/{desktop,plasma,kitty}.nix` | Desktop, Plasma settings and terminal |
| `modules/clipboard-browser.nix` | Desktop clipboard and XDG utilities |
| `modules/{cli,nix,system}.nix` | CLI tools, Nix settings and system defaults |
| `modules/wsl/` | NixOS-WSL integration, work packages and Windows clipboard commands |
| `hosts/school-laptop/hardware-configuration.nix` | Generated hardware configuration for the physical laptop |
| `hosts/school-laptop/packages.nix` | School software, Packet Tracer, Codex and SwissAddress |
| `kitty/`, `kde/` | Terminal and desktop configuration files |

**Adding a feature.** For example, create `modules/fzf.nix` with the following contents and add it to Git to enable Fish integration on all three hosts.

```nix
{
  profiles.base.home-manager.users.joel.programs.fzf = {
    enable = true;
    enableFishIntegration = true;
  };
}
```

**Adding a host.** Create a top-level module under `modules/hosts/`. Define `flake.nixosConfigurations.<name>` with `inputs.nixpkgs.lib.nixosSystem` and import the matching Home Manager NixOS module alongside the relevant entries from `config.profiles`. Set the host platform, boot configuration and the host's existing `system.stateVersion`. Put hardware files under `hosts/<name>/`. Add a profile when several features need to target the same new group of hosts.

## Formatting and checks

Run these commands from the repository root. Add new files to Git first so the flake and formatter can see them. `git add -N <path>` is sufficient for a local preview.

```sh
nix fmt
nix build --no-link --no-update-lock-file .#checks.x86_64-linux.treefmt
nix build --no-link --no-update-lock-file .#checks.x86_64-linux.neovim
nix flake check --no-update-lock-file
```

`nix fmt` edits the working tree using nixfmt (two spaces), StyLua (four spaces), fish_indent and Ruff format (110 columns). The treefmt check formats a separate copy and fails on differences. The generated laptop hardware file, homelab disk layout and the two existing tests are excluded from formatting. The tests still run in the full flake check.

GitHub Actions evaluates all hosts and builds the formatting, offline Neovim and monitoring checks. The full local check also runs the disposable backup VM and needs a builder with KVM. To evaluate without running checks use `nix flake check --no-build --no-update-lock-file`. This cannot validate the physical machines or graphical sessions.

## Installation

Start with NixOS, flakes enabled, Git, network access and an account with sudo access. Add new source files to Git before building from a Git checkout. To get a fresh copy, run

```sh
git clone https://github.com/joel-furrer/dotfiles.git ~/dotfiles
cd ~/dotfiles
```

### School laptop

The flake output is `school-laptop` and the network hostname is `nixos`. The hardware file identifies this laptop's ext4 root and EFI partition. It uses Intel microcode, graphics and NPU support. VirtualBox runs as a host for school VMs. NetworkManager, OpenSSH, printing, Docker and the local SQLite-backed Forgejo LTS service retain their existing configuration. Plasma, SDDM and X11 use German (Switzerland, no dead keys), `ch(de_nodeadkeys)`. The virtual console derives its keymap from the same XKB settings. The locale is `de_CH.UTF-8`.

Build and switch from the repository root. The first two Nix commands validate the hosts and build the laptop before the switch.

```sh
nix flake check --no-update-lock-file
nix build --no-link --no-update-lock-file .#nixosConfigurations.school-laptop.config.system.build.toplevel
sudo nixos-rebuild switch --no-update-lock-file --flake .#school-laptop
```

The SwissAddress reader uses the existing laptop-only Db2 installation. School connection settings are encrypted in `hosts/school-laptop/swiss-address.enc.yaml`; the native service receives them at startup. Restore the reader password, forwarding identity and verified host key under `/var/lib/swiss-address-credentials/` on a replacement laptop.

**Local inputs.** The optional `maas` VPN reads `/etc/nixos/wireguard/maas.conf` at runtime. Keep that file owned by root with mode `0600`. Start or stop the tunnel using `sudo systemctl start wg-quick-maas` or `sudo systemctl stop wg-quick-maas`. It stays down at boot.

The school CA is a public X.509 certificate. The repository records its SHA-256 hash. Nix needs the public certificate to build the system trust bundle and the licensed Cisco installer to build Packet Tracer 9.0.1. Both source files stay outside Git. Import these two specific files on a new builder or if Nix reports a missing fixed-output input. A rotated CA requires verifying the replacement and updating its hash in the host module.

```sh
nix-store --add-fixed sha256 /etc/nixos/certs/opnsense-root-ca_crt.pem
nix-store --add-fixed sha256 ~/Downloads/CiscoPacketTracer_901_Ubuntu_64bit.deb
```

**Laptop package sources.** The exact revisions and hashes are in `flake.lock`.

| Input | Used on the school laptop |
| --- | --- |
| `nixpkgs-school` | Official release archive `26.05.8639.c5c4a43b0e80`. Supplies the OS, kernel, Forgejo LTS and shell package-suggestion database. |
| `home-manager-school` | Home Manager's `release-26.05` branch, with its nixpkgs input following `nixpkgs-school`. |
| `nixpkgs-school-tools` | Codex from the laptop's previous unstable snapshot, `a349d4b3ce42`. |
| `swiss-address` | The public SwissAddress flake at the existing revision `769b0193bc36`, built with `nixpkgs-school`. |
| `nixpkgs` | Supplies the pure Lua plugin `blink.lib` and the Packet Tracer 9.0.1 recipe. The laptop builds Packet Tracer with its 26.05 libraries and the local Cisco installer. |

Make future declarative changes in this checkout. The original files under `/etc/nixos` are available for recovery. Changing the laptop's NixOS release requires an explicit change to `nixpkgs-school`.

### Fresh WSL installation

Install the NixOS-WSL distribution on Windows, start it and clone this repository inside it. The default user is `joel`. For a fresh public installation, run the commands below. For the existing work installation, follow the private WSL instructions. [NixOS-WSL installation guide](https://nix-community.github.io/NixOS-WSL/)

```sh
nix build --no-link --no-update-lock-file .#nixosConfigurations.wsl-work.config.system.build.toplevel
sudo nixos-rebuild switch --no-update-lock-file --flake .#wsl-work
```

During the initial migration, Home Manager backs up conflicting unmanaged files such as an existing Neovim `init.lua` with the suffix `.hm-backup`. If that name already exists, archive the older backup before switching. Home Manager leaves user data, the old Neovim plugin lock and Fish universal variables in place. Start a new Fish session after switching to pick up the new aliases.

## Fish

| Command | Action |
| --- | --- |
| `lt` | Show a tree with icons using `lsd --tree --icon always` |
| `cl` | Run `clear` |
| `l` | Run `lsd -l` |
| `ls` | Run `lsd` |
| `cpwd` | Copy the current absolute path to the clipboard without a trailing newline |

The interactive aliases accept additional arguments. `tr` now runs Coreutils. Use `lt --depth 2` for a limited tree. Scripts using eza-specific flags need their lsd equivalents. The prompt uses Fish's current user, short hostname and Git prompt, including in deep subdirectories and worktrees. Home Manager selects the built-in Lava theme with the previous highlight overrides, default key bindings, an empty greeting and the Direnv hook.

### WSL clipboard

`cpwd` and Neovim share `wsl-copy` (UTF-8 on stdin) and `wsl-paste` (UTF-8 on stdout). They require Windows interop and `powershell.exe` on PATH. Copy converts LF and CRLF to Windows CRLF. Paste converts CRLF to LF. Neither command adds a final newline. The desktop Fish fallback still uses `wl-copy`.

After switching, the following Fish commands **replace the Windows clipboard contents**. Save anything important first. The first comparison should succeed and the last command should print the current directory.

```fish
printf 'Grüezi 🌍\nsecond line' | wsl-copy
printf 'Grüezi 🌍\nsecond line' | cmp - (wsl-paste | psub)
cpwd
wsl-paste
```

In Neovim, yank a line with `"+yy` and paste it into a Windows editor. Copy multiline text there and paste with `"+p`. Both `+` and `*` use the same provider. The normal clipboard setting remains `unnamedplus`.

## Private WSL extension

The existing work installation extends the public host with local certificates, network settings and a Forgejo service. Its private flake reads the additional sources from `/etc/nixos` and pins Forgejo through a separate package input. The rest of the system uses the shared unstable input. Forgejo repositories and its database are runtime data. Nix copies local flake inputs into the locally readable Nix store. Keep credentials in protected runtime files.

### Preview local changes on the existing work installation

Keep the private extension when testing the work machine. Switching to the public output alone would omit the local certificates, network configuration and Forgejo. From this public checkout, use the following Fish commands to build the extended system with a temporary override. The private flake must have a `dotfiles` input. The override uses the Git-filtered store snapshot and leaves the private lock file unchanged.

```fish
set -e system
set src (nix flake archive --no-update-lock-file --json . | jq -er .path)
and set system (sudo nix build --no-link --print-out-paths --no-write-lock-file \
    --override-input dotfiles "path:$src" \
    'path:/etc/nixos/wsl-work#nixosConfigurations.wsl-work.config.system.build.toplevel')
and nix store diff-closures /run/current-system "$system"
```

Check that the build succeeded and review the closure changes. To activate exactly that build, run the following command separately in the same Fish session.

```fish
test -x "$system/bin/switch-to-configuration"; and sudo nixos-rebuild switch --store-path "$system"
```

This activation leaves the private input pin unchanged. A later rebuild without the override uses its pinned version again. Follow [Updates](#updates) for a persistent pin change.

### Initial private setup

A minimal private flake consuming the published configuration looks like this. Keep the existing work flake and its additional inputs when updating that installation.

```nix
{
  inputs.dotfiles.url = "github:joel-furrer/dotfiles";
  outputs = { dotfiles, ... }: {
    nixosConfigurations.wsl-work = dotfiles.nixosConfigurations.wsl-work.extendModules {
      modules = [ ./configuration.nix ];
    };
  };
}
```

For this minimal example, prepare a dedicated directory with only `flake.nix`, `configuration.nix` and a reviewed `flake.lock`. If no lock exists yet, create one with `nix flake lock "path:$PWD"` in that directory. A `path:` reference copies the entire directory into the Nix store, including untracked files. Keep secrets outside it. Run the following commands there, stopping on any error. The original flake at `/etc/nixos/flake.nix` remains available for rollback.

```sh
nix flake check --no-update-lock-file "path:$PWD"
nix build --no-link --no-update-lock-file "path:$PWD#nixosConfigurations.wsl-work.config.system.build.toplevel"
sudo mkdir -m 0700 /etc/nixos/wsl-work &&
  sudo cp flake.nix flake.lock configuration.nix /etc/nixos/wsl-work/ &&
  sudo nixos-rebuild switch --no-update-lock-file --flake 'path:/etc/nixos/wsl-work#wsl-work'
```

All three hosts read the existing Git identity from `~/.gitconfig`. You can also set it per repository or with `includeIf.gitdir`. Run `git var GIT_AUTHOR_IDENT` in a project to check the effective identity.

## Updates

For public feature changes, validate all three hosts. For a package update, update the relevant input in the public checkout and review the lock diff before building.

```sh
nix flake update nixpkgs
git diff -- flake.lock
nix flake check
nix build --no-link .#nixosConfigurations.school-laptop.config.system.build.toplevel .#nixosConfigurations.wsl-work.config.system.build.toplevel .#nixosConfigurations.homelab.config.system.build.toplevel
```

Activate the laptop from its checkout with the school laptop command above. For the existing WSL installation, publish the public commit first. When moving off the migration snapshot, change the private flake's `dotfiles.url` from `path:./dotfiles` to `github:joel-furrer/dotfiles`. Update only the private `dotfiles` input, review its revision, then check, build and activate the extended host.

```sh
sudo nix flake update --flake path:/etc/nixos/wsl-work dotfiles
sudo nix flake check --no-update-lock-file path:/etc/nixos/wsl-work
sudo nix build --no-link --no-update-lock-file 'path:/etc/nixos/wsl-work#nixosConfigurations.wsl-work.config.system.build.toplevel'
sudo nixos-rebuild switch --no-update-lock-file --flake 'path:/etc/nixos/wsl-work#wsl-work'
```

Update the private `certificates` or `extensions` inputs individually when their local sources change. The private Forgejo pin has its own update cycle.

## Rollback

A rollback selects the preceding system profile generation. It does not restore service databases, user data or flake lock files. Keep separate backups.

### WSL

From inside the distribution, run `sudo nixos-rebuild switch --no-reexec --rollback`. If the normal login fails, use PowerShell instead. List the distributions first and replace `NixOS` with the installed name.

```powershell
wsl -l -v
wsl -d NixOS -u root -- /run/current-system/sw/bin/nixos-rebuild switch --no-reexec --rollback
```

Run the rollback only once. If a restart is needed, save open work before running `wsl --terminate NixOS` and then `wsl -d NixOS`.

### School laptop

Generation 97 was the laptop's first flake activation. To switch back from 97 to the pre-migration generation 96, run the following command. If the laptop fails to boot, select generation 96 in the systemd-boot menu.

```sh
sudo nixos-rebuild switch --no-reexec --rollback
```

To activate the contents of generation 96 specifically while its profile link exists, use its stored system directly.

```sh
sudo nixos-rebuild switch --no-reexec --store-path "$(readlink -e /nix/var/nix/profiles/system-96-link)"
```

The laptop retains its weekly garbage collection policy for generations older than 14 days. The verified, root-only configuration backup is at `/root/nixos-pre-flake.3A2O9CV8/nixos`.

A system rollback restores the old system services. Home Manager links and mutable Plasma settings can survive a return to the pre-flake system. Joel's pre-switch backup is `~/.local/state/school-laptop-pre-flake.05vuxa_c/home.tar`. Its sibling `managed-targets.txt` lists the paths this generation manages. Inspect the archive with `tar -tf` and restore individual files as Joel, outside a running Plasma session for KDE settings. For example, after rollback, restore the previous Fish configuration using the following commands. Move any remaining Home Manager links for newly introduced files aside when reverting the whole home configuration. Keep personal edits made since the backup.

```sh
cd ~
tar -xf ~/.local/state/school-laptop-pre-flake.05vuxa_c/home.tar .config/fish/config.fish
```

## Neovim

Home Manager installs all 13 plugins from Nixpkgs and generates `init.lua` from [the native Lua configuration](modules/neovim/init.lua). The [module](modules/neovim/default.nix) selects Treesitter parsers and queries for Svelte, HTML, JavaScript, TypeScript and CSS. The packaged grammars take priority over old local installs. Nix supplies Blink's Rust fuzzy matcher. The school package set uses the existing unstable input for the missing Lua helper `blink.lib`.

The first editor start after installation works offline. The old `nvim-pack-lock.json` and optional `vim.pack` checkouts are unused. Change plugins and parsers in Nix and rebuild. The offline check starts Neovim in a fresh home with the Home Manager configuration and package directory, checks the native matcher, parsers, highlighting, mappings and language servers, and verifies that obsolete local parsers and queries cannot shadow the packaged ones.

The Neovim wrapper supplies `nil`, `lua-language-server`, `svelteserver` and `rust-analyzer`. The first three are editor-local. Add them to a project shell if another tool needs them directly. Rustaceanvim uses `rust-analyzer`, which is also installed system-wide to take priority over Rustup's proxy. The compilers, Rust sources, Treesitter CLI, ripgrep and fd remain available system-wide. Nix files use two-space indentation. Space followed by `ff` or `fg` opens Telescope file search or live grep.

When opening a Nix flake, Nil's `nil.nix.flake.autoArchive = true` allows it to fetch missing inputs without a prompt. That operation needs access to the input sources. Normal startup, plugin loading and parser setup do not use the network. Diagnostics and garbage collection remain enabled.

## KDE

Plasma Manager configures the laptop with Breeze Dark, Gruvbox, a top panel and the existing keyboard shortcuts. Each desktop uses Plasma’s native solid-color wallpaper with background `#2e2e2e`. The desktop profile includes Kitty and JetBrainsMono Nerd Font. Git ignores the local KDE reference files.
