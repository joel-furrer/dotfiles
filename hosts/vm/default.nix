{ ... }:
{
  imports = [ ./hardware-configuration.nix ];

  networking.hostName = "vm";

  boot.loader.grub = {
    enable = true;
    device = "/dev/sda";
  };

  system.stateVersion = "26.05";
}
