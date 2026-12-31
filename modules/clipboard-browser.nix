{
  profiles.desktop = { pkgs, ... }: {
    home-manager.users.joel.home.packages = with pkgs; [
      wl-clipboard
      xdg-utils
    ];
  };
}
