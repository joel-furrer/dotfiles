{
  profiles.base = { pkgs, ... }: {
    environment.systemPackages = with pkgs; [
      bat
      fd
      file
      gh
      jq
      nixfmt
      ripgrep
      tmux
      tree
      unzip
    ];
  };
}
