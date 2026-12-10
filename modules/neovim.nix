{
  profiles.base = { config, pkgs, ... }: {
    environment.variables = {
      EDITOR = "nvim";
      VISUAL = "nvim";
      SUDO_EDITOR = "nvim";
      RUST_SRC_PATH = "${pkgs.rustPlatform.rustLibSrc}";
    };
    environment.systemPackages = with pkgs; [
      config.home-manager.users.joel.programs.neovim.finalPackage
      cargo
      clippy
      gcc
      gnumake
      lua-language-server
      nil
      rust-analyzer
      rustc
      rustfmt
      svelte-language-server
      tree-sitter
    ];
    home-manager.users.joel.programs.neovim = {
      enable = true;
      defaultEditor = true;
      viAlias = true;
      vimAlias = true;
      initLua = builtins.readFile ../nvim/init.lua;
    };
  };
}
