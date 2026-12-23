{
  config,
  lib,
  pkgs,
  ...
}:
{
  sops.secrets = {
    resticPassword.sopsFile = ./backup.enc.yaml;
    resticEnvironment.sopsFile = ./backup.enc.yaml;
  };
  systemd.services.restic-backups-homelab = {
    path = [ pkgs.util-linux ];
    postStart = lib.mkAfter "systemctl --no-block start homelab-restore-check.service";
  };
  # Run in a separate unit so a failed restore is visible independently of upload success.
  systemd.services.homelab-restore-check = {
    description = "Restore and verify the latest homelab snapshot in isolation";
    path = [ pkgs.restic ];
    environment = {
      RESTIC_REPOSITORY = config.dotfiles.backupSource.repository;
      RESTIC_PASSWORD_FILE = config.sops.secrets.resticPassword.path;
      RESTIC_CACHE_DIR = "/var/cache/homelab-restore";
    };
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${pkgs.python3}/bin/python3 -B ${./restore-check.py}";
      EnvironmentFile = config.sops.secrets.resticEnvironment.path;
      CacheDirectory = "homelab-restore";
      CacheDirectoryMode = "0700";
      ReadWritePaths = [ "/var/lib/restic-status" ];
      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateTmp = true;
      NoNewPrivileges = true;
      UMask = "0077";
      TimeoutStartSec = "2h";
      Nice = 15;
      MemoryMax = "4G";
    };
  };
  dotfiles.backupSource = {
    repository = "rest:http://school-laptop:8497/homelab/primary/";
    passwordFile = config.sops.secrets.resticPassword.path;
    environmentFile = config.sops.secrets.resticEnvironment.path;
    paths = [
      # Only include active services. Retired directories can remain in staging.
      "/var/cache/homelab-snapshot/homelab-agent"
      "/var/cache/homelab-snapshot/homelab-telegram"
      "/home/joel/dev"
      "/var/lib/tailscale"
      "/etc/ssh"
      "/etc/machine-id"
      "/var/lib/homelab-bootstrap"
    ];
    prepare = ''
      agentFilter=${./agent-backup.filter}
    ''
    + builtins.readFile ./backup-prepare.sh;
    cleanup = ''
      restart=/run/restic-backups-homelab/restart-units
      if test -f "$restart"; then
          while read -r unit; do systemctl start "$unit"; done < "$restart"
      fi
    '';
  };
}
