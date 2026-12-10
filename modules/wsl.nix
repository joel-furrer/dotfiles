{ inputs, ... }:
{
  profiles.wsl = {
    imports = [ inputs.nixos-wsl.nixosModules.default ];
    wsl.enable = true;
    wsl.defaultUser = "joel";
    programs.nix-ld.enable = true;
  };
}
