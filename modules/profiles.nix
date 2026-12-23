{ lib, ... }:
{
  config.systems = [ "x86_64-linux" ];

  options.profiles = {
    base = lib.mkOption {
      type = lib.types.deferredModule;
      description = "System and user features shared by all hosts.";
    };
    homelab = lib.mkOption {
      type = lib.types.deferredModule;
      description = "Services on the headless development host.";
    };
    tailnet = lib.mkOption {
      type = lib.types.deferredModule;
      description = "Private Tailscale connectivity with native OpenSSH.";
    };
    backupSource = lib.mkOption {
      type = lib.types.deferredModule;
      description = "Scheduled encrypted Restic backups with offline retries.";
    };
    backupReceiver = lib.mkOption {
      type = lib.types.deferredModule;
      description = "Tailnet-only append-only Restic repository and local maintenance.";
    };
    desktop = lib.mkOption {
      type = lib.types.deferredModule;
      description = "Plasma desktop and graphical session tools.";
    };
    wsl = lib.mkOption {
      type = lib.types.deferredModule;
      description = "NixOS-WSL integration and Windows interop.";
    };
  };
}
