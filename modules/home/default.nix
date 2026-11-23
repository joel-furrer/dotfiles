{
  imports = [
    ./direnv.nix
    ./fish.nix
    ./git.nix
    ./kitty.nix
    ./neovim.nix
    ./plasma.nix
  ];

  home = {
    username = "joel";
    homeDirectory = "/home/joel";
    stateVersion = "26.05";
    sessionVariables = {
      EDITOR = "nvim";
      VISUAL = "nvim";
    };
  };

  programs.home-manager.enable = true;
}
