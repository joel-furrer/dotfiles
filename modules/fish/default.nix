{
  profiles.base =
    { pkgs, ... }:
    {
      programs.fish = {
        enable = true;
        # Keep the NixOS defaults from shadowing the user's wrappers.
        shellAliases = {
          l = null;
          ll = null;
          ls = null;
        };
      };
      users.users.joel.shell = pkgs.fish;

      home-manager.users.joel = {
        home.packages = [ pkgs.lsd ];
        programs.fish = {
          enable = true;
          shellAliases = {
            cl = "clear";
            l = "lsd -l";
            ls = "lsd";
            lt = "lsd --tree --icon always";
          };
          functions.cpwd = {
            description = "Copy the current directory to the clipboard";
            body = ''
              set -l copy wl-copy
              if command -q wsl-copy
                  set copy wsl-copy
              end
              printf '%s' "$PWD" | command $copy
            '';
          };

          interactiveShellInit = ''
            set -g fish_greeting
            set -g fish_key_bindings fish_default_key_bindings
            fish_config theme choose lava
            # Keep the previous search and pager highlights.
            set -g fish_color_host_remote
            set -g fish_color_match --background=brblue
            set -g fish_color_search_match white --background=brblack
            set -g fish_pager_color_description B3A06D
            set -g fish_pager_color_prefix normal --bold --underline
            set -g fish_pager_color_progress brwhite --background=cyan
          '';
        };
        xdg.configFile."fish/functions/fish_prompt.fish".source = ./functions/fish_prompt.fish;
      };
    };
}
