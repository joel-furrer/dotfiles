# Only listed verbs may cross the admin socket.
{
  homelab-dashboard = [
    "status"
    "logs"
    "restart"
  ];
  homelab-agent = [
    "status"
    "logs"
    "restart"
  ];
  homelab-telegram = [
    "status"
    "logs"
  ];
  forgejo = [
    "status"
    "logs"
  ];
  tailscaled = [
    "status"
    "logs"
  ];
  homelab-restore-check = [
    "status"
    "logs"
  ];
  sshd = [ "status" ];
  restic-backups-homelab = [
    "status"
    "logs"
  ];
}
