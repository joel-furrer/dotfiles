# NixOS dotfiles
See [Homelab operations](hosts/homelab/README.md).

| Flake output | System | Profile |
| --- | --- | --- |
| `nixosConfigurations.school-laptop` | HP EliteBook, x86_64, UEFI/systemd-boot | Shared tools, KDE Plasma and school software |
| `nixosConfigurations.wsl-work` | NixOS-WSL, x86_64 | Shared tools, Windows integration and work packages |
| `nixosConfigurations.homelab` | Ryzen 9 9950X, x86_64, UEFI/systemd-boot | [Headless Codex host, GitHub integration and private remote access](hosts/homelab/README.md) |

The laptop runs NixOS 26.05. WSL and homelab use the locked `nixos-unstable` input. Each host imports its matching Home Manager NixOS module and sets the system and home `stateVersion` to `"26.05"`. The public WSL host builds independently. The existing work installation uses the private extension described below.

## Architecture

`import-tree` loads every Nix file under `modules/` into one flake-parts evaluation. Features contribute NixOS modules to deferred profiles such as `base`, `desktop`, `wsl` and `homelab`. Each profile has type `deferredModule`. Nix merges its contributions when a host imports it. For example, `modules/fish.nix` sets the login shell and manages the user's Fish files together. [Dendritic pattern](https://github.com/mightyiam/dendritic) · [flake-parts](https://flake.parts/) · [import-tree](https://github.com/vic/import-tree)

| Path | Purpose |
| --- | --- |
| `flake.nix` | Inputs and flake-parts entry point |
| `modules/profiles.nix` | Profile declarations |
| `modules/{tailscale,backup-source,backup-receiver}.nix` | Shared private networking, Restic source and append-only laptop receiver |
| `modules/{codex-telegram,operations,monitoring}.nix` | [Homelab development, mobile sessions and status](hosts/homelab/README.md#mobile-development) |
| `modules/hosts/*.nix` | Host composition |
| `modules/account.nix` | User account and Home Manager integration |
| `modules/{fish,git,direnv,lf,neovim}.nix` | Shared program configuration |
| `modules/{desktop,plasma,kitty}.nix` | Desktop, Plasma settings and terminal |
| `modules/clipboard-browser.nix` | KDE utilities and Windows clipboard integration |
| `modules/{cli,nix,system,wsl}.nix` | CLI tools, Nix settings, system defaults and WSL |
| `hosts/school-laptop/hardware-configuration.nix` | Generated hardware configuration for the physical laptop |
| `hosts/school-laptop/packages.nix` | School software, Packet Tracer, Codex and SwissAddress |
| `hosts/wsl-work/packages.nix` | Additional work packages imported by the WSL host module |
| `fish/`, `nvim/`, `kitty/`, `kde/` | Application and desktop configuration files |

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

## Installation

Start with NixOS, flakes enabled, Git, network access and an account with sudo access. Add new source files to Git before building from a Git checkout. To get a fresh copy, run

```sh
git clone https://github.com/joel-furrer/dotfiles.git ~/dotfiles
cd ~/dotfiles
```

### School laptop

The flake output is `school-laptop` and the network hostname is `nixos`. The hardware file identifies this laptop's ext4 root and EFI partition. It uses Intel microcode, graphics and NPU support. VirtualBox runs as a host for school VMs. NetworkManager, OpenSSH, printing, Docker and the local SQLite-backed Forgejo LTS service retain their existing configuration. Plasma, SDDM and X11 use German (Switzerland, no dead keys), `ch(de_nodeadkeys)`. The virtual console derives its keymap from the same XKB settings. The locale is `de_CH.UTF-8`.

Build and switch from the existing checkout. The first two Nix commands validate the hosts and build the laptop before the switch.

```sh
cd /home/joel/dev/probe/dotfiles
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
| `nixpkgs` | The shared unstable input supplies the Packet Tracer 9.0.1 recipe. The laptop builds it with its 26.05 libraries and the local Cisco installer. |

Make future declarative changes in this checkout. The original files under `/etc/nixos` are available for recovery. Changing the laptop's NixOS release requires an explicit change to `nixpkgs-school`.

### Fresh WSL installation

Install the NixOS-WSL distribution on Windows, start it and clone this repository inside it. The default user is `joel`. For a fresh public installation, run the commands below. For the existing work installation, follow the private WSL instructions. [NixOS-WSL installation guide](https://nix-community.github.io/NixOS-WSL/)

```sh
nix build --no-link .#nixosConfigurations.wsl-work.config.system.build.toplevel
sudo nixos-rebuild switch --flake .#wsl-work
```

During the initial migration, Home Manager backs up conflicting unmanaged files such as an existing Neovim `init.lua` with the suffix `.hm-backup`. If that name already exists, archive the older backup before switching. Neovim user data, its plugin lock file and Fish universal variables stay writable by the user.

## Fish

| Command | Action |
| --- | --- |
| `tr` | Run `eza --tree --icons` |
| `cl` | Run `clear` |
| `l` | Run `lsd -l` |
| `ls` | Run `lsd` |
| `cpwd` | Copy the current absolute path to the clipboard without a trailing newline |

The four command wrappers accept additional arguments. On KDE, `cpwd` uses the Wayland clipboard. On WSL it uses the Windows clipboard through PowerShell, which requires Windows interop and `powershell.exe` on the WSL path. Neovim uses the same system clipboard. Home Manager installs the functions and the custom prompt from `fish/functions/`, removes obsolete managed links on activation and enables the Direnv hook.

## Private WSL extension

The existing work installation extends the public host with local certificates, network settings and a Forgejo service. Its private flake reads the additional sources from `/etc/nixos` and pins Forgejo through a separate package input. The rest of the system uses the shared unstable input. Forgejo repositories and its database are runtime data. Nix copies local flake inputs into the locally readable Nix store. Keep credentials in protected runtime files.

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

For an initial deployment, check and build the prepared private flake from its directory. Create a new private destination and install the flake there. The original flake at `/etc/nixos/flake.nix` remains available for rollback.

```sh
nix flake check "path:$PWD"
nix build --no-link "path:$PWD#nixosConfigurations.wsl-work.config.system.build.toplevel"
sudo mkdir -m 0700 /etc/nixos/wsl-work &&
  sudo cp flake.nix flake.lock configuration.nix /etc/nixos/wsl-work/ &&
  sudo nixos-rebuild switch --flake 'path:/etc/nixos/wsl-work#wsl-work'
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
sudo nixos-rebuild switch --flake 'path:/etc/nixos/wsl-work#wsl-work'
```

Update the private `certificates` or `extensions` inputs individually when their local sources change. The private Forgejo pin has its own update cycle.

## Rollback

Generation 97 was the laptop's first flake activation. To switch back from 97 to the pre-migration generation 96, run the following command. If the laptop fails to boot, select generation 96 in the systemd-boot menu.

```sh
sudo nixos-rebuild switch --no-reexec --rollback
```

After later switches, `--rollback` selects the preceding profile generation. To activate the contents of generation 96 specifically while its profile link exists, use its stored system directly.

```sh
sudo nixos-rebuild switch --no-reexec --store-path "$(readlink -e /nix/var/nix/profiles/system-96-link)"
```

The laptop retains its weekly garbage collection policy for generations older than 14 days. The verified, root-only configuration backup is at `/root/nixos-pre-flake.3A2O9CV8/nixos`.

A system rollback restores the old system services. Home Manager links and mutable Plasma settings can survive a return to the pre-flake system. Joel's pre-switch backup is `~/.local/state/school-laptop-pre-flake.05vuxa_c/home.tar`. Its sibling `managed-targets.txt` lists the paths this generation manages. Inspect the archive with `tar -tf` and restore individual files as Joel, outside a running Plasma session for KDE settings. For example, after rollback, restore the previous Fish configuration using the following commands. Move any remaining Home Manager links for newly introduced files aside when reverting the whole home configuration. Keep personal edits made since the backup.

```sh
cd ~
tar -xf ~/.local/state/school-laptop-pre-flake.05vuxa_c/home.tar .config/fish/config.fish
```

On WSL, use `wsl -d NixOS -u root` from PowerShell to run the rollback. If needed, terminate the distribution with `wsl --terminate NixOS` and restart it. Use the distribution name shown by `wsl -l -v`. The original work configuration can also be activated with `sudo nixos-rebuild switch --flake /etc/nixos#nixos`. Service databases and user files require their own backups.

## Neovim and KDE

The shared `nvim/init.lua` uses Neovim's `vim.pack`. On first launch, the plugins, five web Treesitter parsers and native Blink build require network access. Neovim stores plugin revisions in the user's `nvim-pack-lock.json`. Blink builds its library with Cargo when needed. Svelte, Nix and Lua use nvim-lspconfig. Rustaceanvim starts rust-analyzer. Nix supplies language servers, compilers, Rust standard library sources and the Treesitter CLI.

Plasma Manager configures the laptop with Breeze Dark, Gruvbox, a top panel and the existing keyboard shortcuts. Each desktop uses Plasma’s native solid-color wallpaper with background `#2e2e2e`. The desktop profile includes Kitty and JetBrainsMono Nerd Font. Git ignores the local KDE reference files.
