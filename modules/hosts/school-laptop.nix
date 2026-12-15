{ config, inputs, ... }:
{
    flake.nixosConfigurations.school-laptop = inputs.nixpkgs-school.lib.nixosSystem {
        modules = [
            inputs.home-manager-school.nixosModules.home-manager
            config.profiles.base
            config.profiles.desktop
            ../../hosts/school-laptop/hardware-configuration.nix
            (import ../../hosts/school-laptop/packages.nix { inherit inputs; })
            ({ config, pkgs, ... }: {
                boot.loader.systemd-boot.enable = true;
                boot.loader.efi.canTouchEfiVariables = true;
                networking.hostName = "nixos";
                networking.networkmanager.enable = true;
                networking.nameservers = [ "1.1.1.1" ];
                networking.firewall = let
                    kdeConnect = [ { from = 1714; to = 1764; } ];
                in {
                    allowedTCPPortRanges = kdeConnect;
                    allowedUDPPortRanges = kdeConnect;
                };
                networking.wg-quick.interfaces.maas = {
                    autostart = false;
                    configFile = "/etc/nixos/wireguard/maas.conf";
                };
                security.pki.certificateFiles = [
                    (pkgs.requireFile {
                        name = "opnsense-root-ca_crt.pem";
                        hash = "sha256-5K6WrMoVZrLVErY397CkeVtC8dm2QNXYr+ZAlSi0Hxc=";
                        message = "Import the public OPNsense CA with the nix-store --add-fixed command in the README.";
                    })
                ];

                i18n.defaultLocale = "de_CH.UTF-8";
                console.useXkbConfig = true;
                services.xserver.enable = true;
                services.xserver.xkb = {
                    layout = "ch";
                    variant = "de_nodeadkeys";
                };
                home-manager.users.joel.programs.plasma.input.keyboard.layouts = [
                    { inherit (config.services.xserver.xkb) layout variant; }
                ];
                services.printing.enable = true;
                services.emacs.enable = true;
                programs.gamemode.enable = true;
                programs.steam.enable = true;
                programs.appimage = {
                    enable = true;
                    binfmt = true;
                };
                programs.ssh.startAgent = true;
                programs.fish.interactiveShellInit = ''
                    if not set -q SSH_AUTH_SOCK; and test -S "$XDG_RUNTIME_DIR/ssh-agent"
                        set -gx SSH_AUTH_SOCK "$XDG_RUNTIME_DIR/ssh-agent"
                    end
                '';

                virtualisation.docker.enable = true;
                virtualisation.virtualbox.host.enable = true;
                users.users.joel = {
                    extraGroups = [ "networkmanager" "vboxusers" ];
                    packages = [ pkgs.kdePackages.kate ];
                };

                services.forgejo = {
                    enable = true;
                    package = pkgs.forgejo-lts;
                    database.type = "sqlite3";
                    settings = {
                        DEFAULT.APP_NAME = "Forgejo";
                        server = {
                            DOMAIN = "localhost";
                            HTTP_ADDR = "127.0.0.1";
                            HTTP_PORT = 3000;
                            ROOT_URL = "http://localhost:3000/";
                            DISABLE_SSH = false;
                            START_SSH_SERVER = true;
                            SSH_DOMAIN = "localhost";
                            SSH_PORT = 2222;
                            SSH_LISTEN_PORT = 2222;
                            SSH_LISTEN_HOST = "127.0.0.1";
                            SSH_USER = "forgejo";
                        };
                        service.DISABLE_REGISTRATION = true;
                        repository = {
                            DEFAULT_PRIVATE = "private";
                            DEFAULT_BRANCH = "main";
                        };
                        actions.ENABLED = true;
                    };
                };

                nix.settings.auto-optimise-store = true;
                nix.optimise = {
                    automatic = true;
                    dates = [ "weekly" ];
                };
                nix.gc = {
                    automatic = true;
                    dates = "weekly";
                    persistent = true;
                    options = "--delete-older-than 14d";
                };
                # Use the version metadata shipped in the locked NixOS release archive.
                system.nixos = {
                    versionSuffix = builtins.readFile (inputs.nixpkgs-school + "/.version-suffix");
                    revision = builtins.readFile (inputs.nixpkgs-school + "/.git-revision");
                };
                system.stateVersion = "26.05";
            })
        ];
    };
}
