{
  # SSH clients send TERM=xterm-kitty even on the headless host.
  profiles.homelab = { pkgs, ... }: { environment.systemPackages = [ pkgs.kitty.terminfo ]; };

  profiles.desktop.home-manager.users.joel.programs.kitty = {
    enable = true;
    extraConfig = builtins.readFile ../kitty/kitty.conf;
  };
}
