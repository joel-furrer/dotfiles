{ config, inputs, ... }:
{
  flake.nixosConfigurations.vm = inputs.nixpkgs.lib.nixosSystem {
    modules = [
      config.profiles.base
      config.profiles.desktop
      ../../hosts/vm/hardware-configuration.nix
      {
        networking.hostName = "vm";
        networking.networkmanager.enable = true;
        users.users.joel.extraGroups = [ "networkmanager" ];
        i18n.defaultLocale = "de_CH.UTF-8";
        console.keyMap = "sg";
        services.openssh.settings.PasswordAuthentication = true;
        boot.loader.grub = {
          enable = true;
          device = "/dev/sda";
        };
        home-manager.users.joel.programs.git.settings.user = {
          name = "joel-furrer";
          email = "joel.furrer42@proton.me";
        };
        system.stateVersion = "26.05";
      }
    ];
  };
}
