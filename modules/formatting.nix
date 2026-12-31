{ inputs, ... }:
{
  imports = [ inputs.treefmt-nix.flakeModule ];

  perSystem.treefmt = {
    programs = {
      nixfmt.enable = true;
      stylua = {
        enable = true;
        settings = {
          indent_type = "Spaces";
          indent_width = 4;
        };
      };
      fish_indent.enable = true;
      ruff-format = {
        enable = true;
        lineLength = 110;
      };
    };

    # Leave hardware, disk layouts and the existing test fixtures untouched.
    settings.excludes = [
      "hosts/school-laptop/hardware-configuration.nix"
      "hosts/homelab/storage.nix"
      "tests/test-backups.nix"
      "tests/test_homelab.py"
    ];
  };
}
