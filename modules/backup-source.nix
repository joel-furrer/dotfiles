{
  profiles.backupSource =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      cfg = config.dotfiles.backupSource;
      name = config.networking.hostName;
      unit = "restic-backups-${name}";
    in
    {
      options.dotfiles.backupSource = {
        repository = lib.mkOption {
          type = lib.types.str;
          description = "Restic backend URL without credentials.";
        };
        passwordFile = lib.mkOption {
          type = lib.types.str;
          description = "Runtime Restic password file.";
        };
        environmentFile = lib.mkOption {
          type = lib.types.nullOr lib.types.str;
          default = null;
        };
        paths = lib.mkOption { type = lib.types.listOf lib.types.str; };
        prepare = lib.mkOption {
          type = lib.types.lines;
          default = "";
        };
        cleanup = lib.mkOption {
          type = lib.types.lines;
          default = "";
        };
      };

      config = {
        systemd.tmpfiles.rules = [ "d /var/lib/restic-status 0755 root root -" ];
        services.restic.backups.${name} = {
          inherit (cfg)
            repository
            passwordFile
            environmentFile
            paths
            ;
          # Repository initialization and deletion authority reside at the destination.
          initialize = false;
          timerConfig = {
            OnCalendar = "*-*-* *:00,30:00";
            Persistent = true;
          };
          checkOpts = [ "--read-data-subset=5%" ];
          backupPrepareCommand = ''
            #! ${pkgs.runtimeShell}
            set -eu
            # Check connectivity and credentials before pausing any local writers.
            ${pkgs.coreutils}/bin/timeout 90 ${pkgs.restic}/bin/restic cat config --no-lock >/dev/null
            ${cfg.prepare}
          '';
          backupCleanupCommand = cfg.cleanup;
        };
        systemd.services.${unit} = {
          path = [
            pkgs.rsync
            pkgs.systemd
          ];
          postStart = "touch /var/lib/restic-status/${name}-ok";
          serviceConfig = {
            ExecCondition = pkgs.writeShellScript "backup-due" ''
              # An operator can request one early run without resetting the last success.
              if test -f /run/${unit}.requested; then
                ${pkgs.coreutils}/bin/unlink /run/${unit}.requested
                exit $?
              fi
              last=$(${pkgs.coreutils}/bin/stat -c %Y /var/lib/restic-status/${name}-ok 2>/dev/null || echo 0)
              test "$(( $(${pkgs.coreutils}/bin/date +%s) - last ))" -ge 86400
            '';
            UMask = "0077";
            StandardOutput = "null";
            StandardError = "null";
          };
        };
      };
    };
}
