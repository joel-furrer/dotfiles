{
  profiles.wsl =
    { lib, pkgs, ... }:
    {
      environment.systemPackages = with pkgs; [
        alejandra
        codex
        devenv
        emacs-pgtk
        figlet
        forgejo-cli
        ghc
        go
        gomarkdoc
        jsonfmt
        lf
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
