{ inputs }:
{ lib, pkgs, ... }:
{
    environment.systemPackages = with pkgs; [
        inputs.swiss-address.packages.x86_64-linux.swiss-address
        inputs.nixpkgs-school-tools.legacyPackages.x86_64-linux.codex
        # Reuse the 9.0.1 recipe with the laptop's 26.05 runtime libraries.
        (callPackage (inputs.nixpkgs + "/pkgs/by-name/ci/cisco-packet-tracer_9/package.nix") { })
        rustlens
        (lib.lowPrio rustup)
        openssl
        figlet
        telegram-desktop
        jetbrains.idea
        sigtop
        racket
        _7zip-zstd
        dbeaver-bin
        nmap
        btop
        normcap
        xxd
        wails
        nodejs
        pv
        kdePackages.kdeconnect-kde
        jdk11
        gzdoom
        vkquake
        shadps4
        shadps4-qtlauncher
        kdePackages.kdenlive
        gns3-gui
        gns3-server
        containerlab
        fzf
        gnome-2048
        chatgpt-cli
        poppler-utils
        sshpass
        kdePackages.kcalc
        kdePackages.kolourpaint
        python314
        burpsuite
        obs-studio
        vlc
    ];
}
