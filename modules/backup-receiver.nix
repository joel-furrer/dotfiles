{ config, inputs, ... }:
{
  perSystem = { pkgs, ... }: {
    checks.homelab-backups = import ../tests/test-backups.nix {
      pkgs = inputs.nixpkgs-school.legacyPackages.${pkgs.stdenv.hostPlatform.system};
      sourceRestic = pkgs.restic;
      receiver = config.profiles.backupReceiver;
    };
  };
  profiles.backupReceiver =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      cfg = config.dotfiles.backupReceiver;
      repository = "${cfg.directory}/${cfg.writer}/primary";
      # REST access and local maintenance use different repository keys.
      localRestic = "${pkgs.restic}/bin/restic --repo ${lib.escapeShellArg repository}";
      interface = config.services.tailscale.interfaceName;
    in
    {
      options.dotfiles.backupReceiver = {
        directory = lib.mkOption {
          type = lib.types.str;
          default = "/var/lib/restic-homelab";
        };
        port = lib.mkOption {
          type = lib.types.port;
          default = 8497;
        };
        writer = lib.mkOption { type = lib.types.strMatching "[a-z][a-z0-9_-]*"; };
        htpasswdFile = lib.mkOption { type = lib.types.str; };
        writerKeyFile = lib.mkOption { type = lib.types.str; };
        maintenanceKeyFile = lib.mkOption { type = lib.types.str; };
      };

      config = {
        services.restic.server = {
          enable = true;
          dataDir = cfg.directory;
          listenAddress = toString cfg.port;
          appendOnly = true;
          privateRepos = true;
          htpasswd-file = cfg.htpasswdFile;
        };
        networking.firewall.interfaces.${interface}.allowedTCPPorts = [ cfg.port ];
        # Socket activation and SO_BINDTODEVICE keep the port off every other NIC,
        # including while Tailscale is down. The device starts the socket on arrival.
        systemd.sockets.restic-rest-server = {
          wantedBy = lib.mkForce [ "sys-subsystem-net-devices-${interface}.device" ];
          socketConfig.BindToDevice = interface;
        };
        systemd.services.restic-rest-server = {
          wantedBy = lib.mkForce [ ];
          requires = [ "restic-receiver-init.service" ];
          after = [ "restic-receiver-init.service" ];
        };
        systemd.services.restic-receiver-init = {
          after = [
            "systemd-tmpfiles-setup.service"
            "sops-install-secrets.service"
          ];
          serviceConfig = {
            Type = "oneshot";
            User = "restic";
            Group = "restic";
            UMask = "0077";
            PrivateNetwork = true;
            NoNewPrivileges = true;
            ProtectHome = true;
            ProtectSystem = "strict";
            ReadWritePaths = [ cfg.directory ];
            CacheDirectory = "restic-receiver";
            Environment = "RESTIC_CACHE_DIR=/var/cache/restic-receiver";
            LoadCredential = [
              "writer:${cfg.writerKeyFile}"
              "maintenance:${cfg.maintenanceKeyFile}"
            ];
          };
          script = ''
            set -eu
            if ! test -f ${lib.escapeShellArg "${repository}/config"}; then
                ${localRestic} --password-file "$CREDENTIALS_DIRECTORY/maintenance" init
            fi
            if ! ${localRestic} --password-file "$CREDENTIALS_DIRECTORY/writer" cat config >/dev/null 2>&1; then
                ${localRestic} --password-file "$CREDENTIALS_DIRECTORY/maintenance" key add \
                    --new-password-file "$CREDENTIALS_DIRECTORY/writer" --host homelab
            fi
          '';
        };
        # No timer or remote API starts this unit. The laptop administrator
        # authorizes maintenance locally after reviewing snapshots and a restore.
        systemd.services.restic-receiver-maintenance = {
          requires = [ "restic-receiver-init.service" ];
          after = [ "restic-receiver-init.service" ];
          serviceConfig = {
            Type = "oneshot";
            User = "restic";
            Group = "restic";
            PrivateNetwork = true;
            NoNewPrivileges = true;
            ProtectHome = true;
            ProtectSystem = "strict";
            ReadWritePaths = [ cfg.directory ];
            CacheDirectory = "restic-receiver";
            Environment = "RESTIC_CACHE_DIR=/var/cache/restic-receiver";
            LoadCredential = "maintenance:${cfg.maintenanceKeyFile}";
          };
          script = ''
            set -eu
            export RESTIC_PASSWORD_FILE="$CREDENTIALS_DIRECTORY/maintenance"
            ${localRestic} check --read-data
            ${localRestic} forget --keep-daily 7 --keep-weekly 5 --keep-monthly 12 --prune
          '';
        };
      };
    };
}
