# NixOS dotfiles

| Flake output | System | Profile |
| --- | --- | --- |
| `nixosConfigurations.vm` | VirtualBox, x86_64, BIOS/GRUB | Shared tools and KDE Plasma |
| `nixosConfigurations.wsl-work` | NixOS-WSL, x86_64 | Shared tools, Windows integration and work packages |

Both hosts use the same locked `nixos-unstable` input and run Home Manager as a NixOS module. Both system and home configurations use `stateVersion = "26.05"`. The public WSL configuration builds on its own. The existing work installation uses the private extension described below.

## Architecture

`import-tree` loads every Nix file under `modules/` into one flake-parts evaluation. Features contribute NixOS modules to the `base`, `desktop` and `wsl` profiles. Each profile has type `deferredModule`. Nix merges its contributions when a host imports it. For example, `modules/fish.nix` sets the login shell and manages the user's Fish files together. [Dendritic pattern](https://github.com/mightyiam/dendritic) · [flake-parts](https://flake.parts/) · [import-tree](https://github.com/vic/import-tree)

| Path | Purpose |
| --- | --- |
| `flake.nix` | Inputs and flake-parts entry point |
| `modules/profiles.nix` | Profile declarations |
| `modules/hosts/{vm,wsl-work}.nix` | Host composition |
| `modules/account.nix` | User account and Home Manager integration |
| `modules/{fish,git,direnv,neovim}.nix` | Shared program configuration |
| `modules/{desktop,plasma,kitty}.nix` | Desktop, Plasma settings and terminal |
| `modules/clipboard-browser.nix` | KDE utilities and Windows clipboard integration |
| `modules/{cli,nix,system,wsl}.nix` | CLI tools, Nix settings, system defaults and WSL |
| `hosts/vm/hardware-configuration.nix` | VM hardware configuration |
| `hosts/wsl-work/packages.nix` | Additional work packages imported by the WSL host module |
| `fish/`, `nvim/`, `kitty/`, `kde/` | Application and desktop configuration files |

**Adding a feature.** For example, create `modules/fzf.nix` with the following contents and add it to Git to enable Fish integration on both hosts.

```nix
{
  profiles.base.home-manager.users.joel.programs.fzf = {
    enable = true;
    enableFishIntegration = true;
  };
}
```

**Adding a host.** Create a top-level module under `modules/hosts/`. Define `flake.nixosConfigurations.<name>` with `inputs.nixpkgs.lib.nixosSystem` and import the relevant entries from `config.profiles` in its module list. Set the host platform, boot configuration and the host's existing `system.stateVersion`. Put hardware files under `hosts/<name>/`. Add a profile when several features need to target the same new group of hosts.

## Installation

Start with NixOS, flakes enabled, Git, network access and an account with sudo access. Add new source files to Git before building from a Git checkout. To get a fresh copy, run

```sh
git clone https://github.com/joel-furrer/dotfiles.git ~/dotfiles
cd ~/dotfiles
```

**VirtualBox VM.** The hardware file targets the existing VM with GRUB on `/dev/sda`. Before a fresh installation, check the root filesystem UUID and swap configuration. Preserve the credentials for `joel` during migration or set them during installation. Run these commands on the VM.

```sh
nix flake check
nix build --no-link .#nixosConfigurations.vm.config.system.build.toplevel
sudo nixos-rebuild switch --flake .#vm
```

**Fresh WSL installation.** Install the NixOS-WSL distribution on Windows, start it and clone this repository inside it. The default user is `joel`. For a fresh public installation, run the commands below. For the existing work installation, follow the private WSL instructions. [NixOS-WSL installation guide](https://nix-community.github.io/NixOS-WSL/)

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

WSL reads the existing work Git identity from `~/.gitconfig`. You can also set it per repository or with `includeIf.gitdir`. The VM defines a personal default. Run `git var GIT_AUTHOR_IDENT` in a project to check the effective identity.

## Updates

For public feature changes, validate both hosts. For a package update, update the relevant input in the public checkout and review the lock diff before building.

```sh
nix flake update nixpkgs
git diff -- flake.lock
nix flake check
nix build --no-link .#nixosConfigurations.vm.config.system.build.toplevel .#nixosConfigurations.wsl-work.config.system.build.toplevel
```

Activate the VM from its updated checkout with the VM command above. For the existing WSL installation, publish the public commit first. When moving off the migration snapshot, change the private flake's `dotfiles.url` from `path:./dotfiles` to `github:joel-furrer/dotfiles`. Update only the private `dotfiles` input, review its revision, then check, build and activate the extended host.

```sh
sudo nix flake update --flake path:/etc/nixos/wsl-work dotfiles
sudo nix flake check --no-update-lock-file path:/etc/nixos/wsl-work
sudo nix build --no-link --no-update-lock-file 'path:/etc/nixos/wsl-work#nixosConfigurations.wsl-work.config.system.build.toplevel'
sudo nixos-rebuild switch --flake 'path:/etc/nixos/wsl-work#wsl-work'
```

Update the private `certificates` or `extensions` inputs individually when their local sources change. The private Forgejo pin has its own update cycle.

## Rollback

On either host, `sudo nixos-rebuild switch --rollback` activates the previous available system generation, including Home Manager. If the VM fails to boot, select an older generation in GRUB. On WSL, use `wsl -d NixOS -u root` from PowerShell to run the rollback. If needed, terminate the distribution with `wsl --terminate NixOS` and restart it. Use the distribution name shown by `wsl -l -v`. The original work configuration can also be activated with `sudo nixos-rebuild switch --flake /etc/nixos#nixos`. Service databases and user files require their own backups.

## Neovim and KDE

The shared `nvim/init.lua` uses Neovim's `vim.pack`. On first launch, the plugins, five web Treesitter parsers and native Blink build require network access. Neovim stores plugin revisions in the user's `nvim-pack-lock.json`. Blink builds its library with Cargo when needed. Svelte, Nix and Lua use nvim-lspconfig. Rustaceanvim starts rust-analyzer. Nix supplies language servers, compilers, Rust standard library sources and the Treesitter CLI.

Plasma Manager configures the VM with Breeze Dark, Gruvbox, a top panel and the existing keyboard shortcuts. The desktop profile includes Kitty and JetBrainsMono Nerd Font. Git ignores the local KDE reference files.
