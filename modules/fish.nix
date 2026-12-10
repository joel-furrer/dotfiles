{
  profiles.base = { pkgs, ... }: {
    programs.fish = {
      enable = true;
      # Let Fish autoload the Home Manager functions for l and ls.
      shellAliases = {
        l = null;
        ll = null;
        ls = null;
      };
    };
    users.users.joel.shell = pkgs.fish;
    home-manager.users.joel = {
      home.packages = with pkgs; [
        eza
        lsd
      ];
      programs.fish = {
        enable = true;
        interactiveShellInit = "set -g fish_greeting";
      };
      xdg.configFile."fish/functions" = {
        source = ../fish/functions;
        recursive = true;
      };
    };
  };
}
