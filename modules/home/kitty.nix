{ dotfilesRoot, ... }:
{
  programs.kitty = {
    enable = true;
    extraConfig = builtins.readFile (dotfilesRoot + "/kitty/kitty.conf");
  };
}
