{ lib, ... }:
{
  config.systems = [ "x86_64-linux" ];

  options.profiles = {
    base = lib.mkOption {
      type = lib.types.deferredModule;
      description = "System and user features shared by all hosts.";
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
