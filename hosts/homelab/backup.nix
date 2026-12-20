{ config, ... }:
{
  sops.secrets = {
    resticPassword.sopsFile = ./backup.enc.yaml;
    resticEnvironment.sopsFile = ./backup.enc.yaml;
  };
  dotfiles.backupSource = {
    repository = "rest:http://school-laptop:8497/homelab/primary/";
    passwordFile = config.sops.secrets.resticPassword.path;
    environmentFile = config.sops.secrets.resticEnvironment.path;
    paths = [
      "/var/cache/homelab-snapshot"
      "/home/joel/dev"
      "/var/lib/tailscale"
      "/etc/ssh"
      "/etc/machine-id"
      "/var/lib/homelab-bootstrap"
    ];
    prepare = builtins.readFile ./backup-prepare.sh;
    cleanup = ''
      restart=/run/restic-backups-homelab/restart-units
      if test -f "$restart"; then
          while read -r unit; do systemctl start "$unit"; done < "$restart"
      fi
    '';
  };
}
