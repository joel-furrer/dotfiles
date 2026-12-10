{ inputs, ... }:
{
  profiles.base = {
    imports = [ inputs.home-manager.nixosModules.home-manager ];
    users.users.joel = {
      isNormalUser = true;
      description = "joel";
      extraGroups = [ "wheel" ];
    };
    home-manager = {
      useGlobalPkgs = true;
      useUserPackages = true;
      backupFileExtension = "hm-backup";
      users.joel = {
        home.stateVersion = "26.05";
        programs.home-manager.enable = true;
      };
    };
  };
}
