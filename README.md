# NixOS dotfiles

This repository is a self-contained NixOS flake for declarative system and user
deployments. The `vm` output configures the tested VirtualBox VM and integrates
Home Manager as a NixOS module.

The canonical public source, after publication, is
<https://github.com/joel-furrer/dotfiles>. The tested VM can then be deployed
directly from GitHub without a local clone:

```sh
sudo nixos-rebuild switch --flake github:joel-furrer/dotfiles#vm
```

The URL does not replace the host prerequisites: NixOS, a matching hardware
configuration, network access and an administrative user are still required.

## Requirements

- NixOS on an `x86_64-linux` host
- Git, network access and flakes enabled for the first deployment
- a host-specific `hardware-configuration.nix`
- an existing `joel` account with sudo access for the bootstrap

Do not copy the VM hardware file to another machine. Secrets, SSH private keys,
passwords and generated user state do not belong in this repository.

## Bootstrap and deploy the VM

```sh
git clone git@github.com:joel-furrer/dotfiles.git ~/dotfiles
cd ~/dotfiles
sudo nixos-rebuild switch --flake .#vm
```

For the published repository, the clone URL is
`https://github.com/joel-furrer/dotfiles.git`.

The repository does not set a password or store a password hash. Preserve the
existing account during the first switch or provision its credential out of
band. The tested VM uses legacy BIOS and GRUB on `/dev/sda`; it does not use
systemd-boot or EFI variables.

Before switching, a non-destructive build can be run with:

```sh
nix flake check
nix build .#nixosConfigurations.vm.config.system.build.toplevel
```

## Add a host

1. Generate the hardware configuration on that host with
   `nixos-generate-config`.
2. Add `hosts/<name>/default.nix` and its generated
   `hardware-configuration.nix`.
3. Add a `nixosConfigurations.<name>` entry in `flake.nix` importing the shared
   modules and the new host directory.
4. Select the correct boot loader for that host and preserve its existing
   `system.stateVersion`.
5. Build before switching:

```sh
nix build .#nixosConfigurations.<name>.config.system.build.toplevel
sudo nixos-rebuild switch --flake .#<name>
```

## Update

```sh
cd ~/dotfiles
nix flake update
nix flake check
nix build .#nixosConfigurations.vm.config.system.build.toplevel
sudo nixos-rebuild switch --flake .#vm
```

Review `flake.lock` and the build result before activating an update. Never
increase `system.stateVersion` or `home.stateVersion` merely because inputs were
updated.

## Rollback

For the previous generation at runtime:

```sh
sudo nixos-rebuild switch --rollback
```

For a boot failure, select an older NixOS generation in the GRUB menu. A normal
successful rebuild remains idempotent and creates a recoverable generation.

## Neovim plugins

Neovim 0.12 provides `vim.pack.add`. On the first Neovim start the Lua
configuration clones plugin sources from their upstream Git repositories into
the user's data directory. The flake locks Neovim and all system dependencies,
but these plugin revisions are not pinned by `flake.lock`; therefore this part
is not fully reproducible and requires network access on first start. Git,
ripgrep, a C compiler, Make, Rust and Cargo are supplied declaratively.
The configuration checks `blink.cmp`'s native library and runs its Rust build
only when the artifact for the current plugin commit is missing. Later starts
reuse the built artifact without rebuilding.

## KDE Plasma

Plasma Manager is imported as a Home Manager module and defines the personal
Plasma profile in `modules/home/plasma.nix`. It installs the versioned
`kde/color-schemes/GruvboxColors.colors` into the user's XDG data directory,
sets the Breeze Dark global theme, Gruvbox color scheme, Breeze Dark icons and
the Breeze cursor theme. The desktop background is the solid color `#2e2e2e`.

The generated panel is at the top, 40 pixels high, and contains the Nix-icon
application launcher, pager, icon-only task manager, spacer, system tray,
digital clock and show-desktop button. Plasma Manager recreates the panel at
login so it does not retain display, activity, session or other host-specific
state from a Plasma export. The profile also sets the relevant overview,
tiling, launcher and task-manager shortcuts and disables Plasma animations.

The `kde/reference/` directory is deliberately ignored. It is only a local
migration source and must not be added to Git.

## Repository layout

```text
flake.nix                     flake outputs and inputs
hosts/vm/                     VM hardware, hostname and GRUB
modules/nixos/                shared system, desktop and user modules
modules/home/                 Home Manager program modules
fish/, kitty/, nvim/, kde/    source configuration files
```

`fish/fish_variables` is retained as historical source data but is deliberately
not deployed: universal variables are mutable, machine-specific state and must
not be linked read-only into a Home Manager generation.
