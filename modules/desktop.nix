{
  profiles.desktop =
    { lib, pkgs, ... }:
    {
      fonts.packages = [ pkgs.nerd-fonts.jetbrains-mono ];
      environment.systemPackages = [ pkgs.firefox ];

      services.xserver.xkb = {
        layout = "ch";
        variant = "de_nodeadkeys";
      };

      services.displayManager.sddm = {
        enable = true;
        wayland.enable = true;
      };
      services.desktopManager.plasma6.enable = true;

      security.rtkit.enable = true;
      services.pulseaudio.enable = false;
      services.pipewire = {
        enable = true;
        alsa = {
          enable = true;
          support32Bit = lib.meta.availableOn pkgs.stdenv.hostPlatform pkgs.pkgsi686Linux.alsa-lib;
        };
        pulse.enable = true;
      };
    };
}
