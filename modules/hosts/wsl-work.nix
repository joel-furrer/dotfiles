{ config, inputs, ... }:
{
  imports = [ ../../hosts/wsl-work/packages.nix ];

  flake.nixosConfigurations.wsl-work = inputs.nixpkgs.lib.nixosSystem {
    modules = [
      inputs.home-manager.nixosModules.home-manager
      config.profiles.tailnet
      config.profiles.base
      config.profiles.wsl
      {
        nixpkgs.hostPlatform = "x86_64-linux";
        users.users.joel.extraGroups = [ "docker" ];
        system.stateVersion = "26.05";
      }
    ];
  };
}
