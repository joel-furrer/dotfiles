{ dotfilesRoot, pkgs, ... }:
{
  programs.neovim = {
    enable = true;
    defaultEditor = true;
    viAlias = true;
    vimAlias = true;
    initLua = builtins.readFile (dotfilesRoot + "/nvim/init.lua");
    extraPackages = with pkgs; [
      cargo
      gcc
      git
      gnumake
      ripgrep
      rustc
    ];
  };
}
