{ config, inputs, ... }:
{
  perSystem =
    { pkgs, ... }:
    let
      home = config.flake.nixosConfigurations.wsl-work.config.home-manager.users.joel;
    in
    {
      checks.neovim = pkgs.runCommand "neovim-offline" { nativeBuildInputs = [ pkgs.gitMinimal ]; } ''
        export HOME="$TMPDIR/home"
        site="$HOME/.local/share/nvim/site"
        mkdir -p "$HOME/.config/nvim" "$site/pack" "$site/parser" "$site/queries/svelte"
        ln -s ${home.xdg.configFile."nvim/init.lua".source} "$HOME/.config/nvim/init.lua"
        ln -s ${home.xdg.dataFile."nvim/site/pack/hm".source} "$site/pack/hm"
        # Obsolete local parsers and queries must not shadow the packaged ones.
        touch "$site/parser/svelte.so"
        echo '(invalid_node) @error' > "$site/queries/svelte/highlights.scm"
        ${home.programs.neovim.finalPackage}/bin/nvim --headless -i NONE \
            -c "luafile ${./check.lua}" -c 'cquit 1'
        touch "$out"
      '';
    };

  profiles.base =
    { config, pkgs, ... }:
    {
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
        # Home Manager appends extraPackages to PATH. Keep the system command
        # ahead of Rustup's proxy on WSL and the laptop as well.
        rust-analyzer
        rustc
        rustfmt
        tree-sitter
      ];

      home-manager.users.joel.programs.neovim = {
        enable = true;
        defaultEditor = true;
        viAlias = true;
        vimAlias = true;
        initLua = builtins.readFile ./init.lua;
        extraPackages = with pkgs; [
          lua-language-server
          nil
          rust-analyzer
          svelte-language-server
        ];
        plugins = with pkgs.vimPlugins; [
          gruvbox-nvim
          (nvim-treesitter.withPlugins (p: [
            p.svelte
            p.html
            p.javascript
            p.typescript
            p.css
          ]))
          gitsigns-nvim
          indent-blankline-nvim
          lualine-nvim
          marks-nvim
          # The 26.05 package set lacks this pure Lua plugin.
          (pkgs.vimPlugins.blink-lib
            or inputs.nixpkgs.legacyPackages.${pkgs.stdenv.hostPlatform.system}.vimPlugins.blink-lib
          )
          blink-cmp
          plenary-nvim
          telescope-nvim
          rustaceanvim
          nvim-lspconfig
          oil-nvim
        ];
      };
    };
}
