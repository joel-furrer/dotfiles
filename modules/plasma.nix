{ inputs, ... }: {
  profiles.desktop.home-manager.users.joel = {
    imports = [ inputs.plasma-manager.homeModules.plasma-manager ];
    xdg.dataFile."color-schemes/GruvboxColors.colors".source =
      ../kde/color-schemes/GruvboxColors.colors;

    programs.plasma = {
      enable = true;

      workspace = {
        lookAndFeel = "org.kde.breezedark.desktop";
        colorScheme = "GruvboxColors";
        iconTheme = "breeze-dark";
        cursor.theme = "breeze_cursors";
      };

      startup.startupScript.solid-color-wallpaper = {
          # Apply after the theme and panel have initialized the desktops.
          priority = 4;
          runAlways = true;
          text = ''
              qdbus org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript '
                  for (const desktop of desktops()) {
                      const plugin = "org.kde.color";
                      desktop.wallpaperPlugin = plugin;
                      // Persist the selection even if the plugin is already active.
                      desktop.currentConfigGroup = [];
                      desktop.writeConfig("wallpaperplugin", plugin);
                      desktop.currentConfigGroup = ["Wallpaper", plugin, "General"];
                      desktop.writeConfig("Color", "#2e2e2e");
                  }
              '
          '';
      };

      panels = [
        {
          location = "top";
          height = 40;
          widgets = [
            {
              kickoff = {
                icon = "nix-snowflake";
                popupHeight = 509;
                popupWidth = 677;
                showButtonsFor.custom = [
                  "suspend"
                  "hibernate"
                  "reboot"
                  "shutdown"
                ];
              };
            }
            "org.kde.plasma.pager"
            {
              iconTasks.launchers = [
                "applications:systemsettings.desktop"
                "preferred://filemanager"
                "preferred://browser"
                "applications:kitty.desktop"
                "applications:emacs.desktop"
              ];
            }
            "org.kde.plasma.marginsseparator"
            "org.kde.plasma.systemtray"
            "org.kde.plasma.digitalclock"
            "org.kde.plasma.showdesktop"
          ];
        }
      ];

      shortcuts = {
        kwin = {
          "Grid View" = "Meta+G";
          Overview = "Meta+W";
          "Show Desktop" = "Meta+D";
          "Window Quick Tile Bottom" = "Meta+Down";
          "Window Quick Tile Left" = "Meta+Left";
          "Window Quick Tile Right" = "Meta+Right";
          "Window Quick Tile Top" = "Meta+Up";
        };
        plasmashell = {
          "activate application launcher" = [
            "Meta"
            "Alt+F1"
          ];
          "activate task manager entry 1" = "Meta+1";
          "activate task manager entry 2" = "Meta+2";
          "activate task manager entry 3" = "Meta+3";
          "activate task manager entry 4" = "Meta+4";
          "activate task manager entry 5" = "Meta+5";
          "activate task manager entry 6" = "Meta+6";
          "activate task manager entry 7" = "Meta+7";
          "activate task manager entry 8" = "Meta+8";
          "activate task manager entry 9" = "Meta+9";
        };
      };

      configFile."kdeglobals"."KDE"."AnimationDurationFactor" = 0;
    };
  };
}
