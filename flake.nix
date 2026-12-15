{
    description = "Declarative multi-host NixOS configuration";

    inputs = {
        nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
        # The original release archive includes the command-not-found database.
        nixpkgs-school.url =
            "https://releases.nixos.org/nixos/26.05/nixos-26.05.8639.c5c4a43b0e80/nixexprs.tar.xz";
        # The legacy laptop already sourced Codex from this unstable snapshot.
        nixpkgs-school-tools.url = "github:NixOS/nixpkgs/a349d4b3ce421fa2a68b233bf13609665ebf0884";
        home-manager-school = {
            url = "github:nix-community/home-manager/release-26.05";
            inputs.nixpkgs.follows = "nixpkgs-school";
        };
        swiss-address = {
            url = "github:joel-furrer/swiss-address/22da0fb91c18531c0fbf342a991ed541f7e5463f";
            inputs.nixpkgs.follows = "nixpkgs-school";
        };
        flake-parts = {
            url = "github:hercules-ci/flake-parts/main";
            inputs.nixpkgs-lib.follows = "nixpkgs";
        };
        import-tree.url = "github:vic/import-tree/main";
        home-manager = {
            url = "github:nix-community/home-manager";
            inputs.nixpkgs.follows = "nixpkgs";
        };
        plasma-manager = {
            url = "github:nix-community/plasma-manager";
            inputs.home-manager.follows = "home-manager";
            inputs.nixpkgs.follows = "nixpkgs";
        };
        nixos-wsl = {
            url = "github:nix-community/NixOS-WSL/main";
            inputs.nixpkgs.follows = "nixpkgs";
        };
    };

    outputs = inputs: inputs.flake-parts.lib.mkFlake { inherit inputs; } (inputs.import-tree ./modules);
}
