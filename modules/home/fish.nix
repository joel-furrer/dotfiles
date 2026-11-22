{ dotfilesRoot, pkgs, ... }:

{
    home.packages = with pkgs; [
        eza
        lsd
        wl-clipboard
        xdg-utils
    ];

    programs.fish = {
        enable = true;
        interactiveShellInit = builtins.readFile (dotfilesRoot + "/fish/config.fish");
    };

    xdg.configFile."fish/functions" = {
        source = dotfilesRoot + "/fish/functions";
        recursive = true;
    };
}
