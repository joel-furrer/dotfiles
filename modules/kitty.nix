{
  profiles.desktop.home-manager.users.joel.programs.kitty = {
    enable = true;
    extraConfig = builtins.readFile ../kitty/kitty.conf;
  };
}
