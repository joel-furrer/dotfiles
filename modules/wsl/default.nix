{ inputs, ... }:
{
  profiles.wsl =
    { lib, pkgs, ... }:
    {
      imports = [ inputs.nixos-wsl.nixosModules.default ];

      wsl = {
        enable = true;
        defaultUser = "joel";
      };
      programs.nix-ld.enable = true;

      environment.systemPackages = with pkgs; [
        codex
        devenv
        emacs-pgtk
        figlet
        forgejo-cli
        ghc
        go
        gomarkdoc
        jsonfmt
        openssl
        pgformatter
        pv
        rustlens
        (lib.lowPrio rustup)
        silicon
        sqlc
        sqlfluff
        stack
        texliveFull
        typst
        xxd
        yamlfmt
      ];
    };
}
