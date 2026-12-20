{ config, inputs, ... }:
{
  perSystem = { pkgs, ... }: {
    devShells.homelab = pkgs.mkShell {
      packages = with pkgs; [
        age
        sops
        ssh-to-age
        restic
        git
        openssh
        jq
        python3
      ];
    };
  };

  flake.nixosConfigurations.homelab = inputs.nixpkgs.lib.nixosSystem {
    modules = [
      inputs.home-manager.nixosModules.home-manager
      inputs.disko.nixosModules.disko
      inputs.sops-nix.nixosModules.sops
      config.profiles.tailnet
      config.profiles.backupSource
      ../../hosts/homelab/backup.nix
      config.profiles.base
      ../../hosts/homelab/system.nix
      ../../hosts/homelab/storage.nix
      config.profiles.homelab
    ];
  };
}
