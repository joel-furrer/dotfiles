{ config, ... }:
{
  # Keep the existing OS hostname and give the tailnet node a stable DNS name.
  services.tailscale.extraSetFlags = [ "--hostname=school-laptop" ];
  sops.age.sshKeyPaths = [ "/etc/ssh/ssh_host_ed25519_key" ];
  sops.secrets = {
    receiverHtpasswd = {
      sopsFile = ./receiver.enc.yaml;
      owner = "restic";
    };
    receiverWriterKey.sopsFile = ./receiver.enc.yaml;
    receiverMaintenanceKey.sopsFile = ./receiver.enc.yaml;
  };
  dotfiles.backupReceiver = {
    writer = "homelab";
    htpasswdFile = config.sops.secrets.receiverHtpasswd.path;
    writerKeyFile = config.sops.secrets.receiverWriterKey.path;
    maintenanceKeyFile = config.sops.secrets.receiverMaintenanceKey.path;
  };
}
