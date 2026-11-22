{ pkgs, ... }:
{
  users.users.joel = {
    isNormalUser = true;
    description = "joel";
    extraGroups = [
      "networkmanager"
      "wheel"
    ];
    shell = pkgs.fish;
  };
}
