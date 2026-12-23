{ config, inputs, ... }:
{
  perSystem = { pkgs, ... }: {
    checks.homelab-operations =
      let
        host = config.flake.nixosConfigurations.homelab.config;
        policy = builtins.fromJSON (builtins.readFile ../../hosts/homelab/tailnet-policy.json);
        inbound = builtins.filter (grant: builtins.elem "tag:homelab" grant.dst) policy.grants;
        ports = pkgs.lib.sort builtins.lessThan host.networking.firewall.interfaces.tailscale0.allowedTCPPorts;
        grants = pkgs.lib.unique (pkgs.lib.concatMap (grant: grant.ip) inbound);
        sources = host.services.restic.backups.homelab.paths;
        stage = "/var/cache/homelab-snapshot";
        units = builtins.attrNames (import ../../hosts/homelab/operations.nix);
      in
      assert
        ports == [
          22
          9090
        ];
      assert pkgs.lib.sort builtins.lessThan grants == map (port: "tcp:${toString port}") ports;
      assert builtins.all (name: builtins.hasAttr name host.systemd.services) units;
      assert
        builtins.filter (pkgs.lib.hasPrefix stage) sources == [
          "${stage}/homelab-agent"
          "${stage}/homelab-telegram"
        ];
      pkgs.runCommand "homelab-operations-checks" { } ''
        mkdir -p tests hosts/homelab modules/monitoring
        cp ${../../tests/test_homelab.py} tests/test_homelab.py
        cp ${../../hosts/homelab/restore-check.py} hosts/homelab/restore-check.py
        cp ${../monitoring/heartbeat.py} modules/monitoring/heartbeat.py
        ${pkgs.python3}/bin/python3 -B tests/test_homelab.py
        touch "$out"
      '';

    devShells.homelab = pkgs.mkShell {
      packages = with pkgs; [
        age
        sops
        ssh-to-age
        restic
        git
        openssh
        jq
        python3
      ];
    };
  };

  flake.nixosConfigurations.homelab = inputs.nixpkgs.lib.nixosSystem {
    modules = [
      inputs.home-manager.nixosModules.home-manager
      inputs.disko.nixosModules.disko
      inputs.sops-nix.nixosModules.sops
      config.profiles.tailnet
      config.profiles.backupSource
      ../../hosts/homelab/backup.nix
      config.profiles.base
      ../../hosts/homelab/system.nix
      ../../hosts/homelab/storage.nix
      config.profiles.homelab
    ];
  };
}
