{ config, inputs, ... }:
{
  perSystem = { pkgs, ... }: {
    checks.homelab-monitor =
      let
        host = config.flake.nixosConfigurations.homelab.config;
        policy = builtins.fromJSON (builtins.readFile ../../hosts/homelab/tailnet-policy.json);
        inbound = builtins.filter (grant: builtins.elem "tag:homelab" grant.dst) policy.grants;
        ports = pkgs.lib.sort builtins.lessThan host.networking.firewall.interfaces.tailscale0.allowedTCPPorts;
        grants = pkgs.lib.unique (pkgs.lib.concatMap (grant: grant.ip) inbound);
        sources = host.services.restic.backups.homelab.paths;
        bot = host.systemd.services.homelab-telegram.serviceConfig;
      in
      assert
        ports == [
          22
          9090
        ];
      assert pkgs.lib.sort builtins.lessThan grants == map (port: "tcp:${toString port}") ports;
      assert bot.DynamicUser && bot.NoNewPrivileges && bot.ProtectHome;
      assert bot.CapabilityBoundingSet == "";
      assert builtins.elem "/var/lib/private/homelab-monitor/state.json" sources;
      assert builtins.elem "/home/joel/dev" sources;
      pkgs.runCommand "homelab-monitor-checks" { } ''
        mkdir -p tests hosts/homelab modules
        cp ${../../tests/test_homelab.py} tests/test_homelab.py
        cp ${../../hosts/homelab/restore-check.py} hosts/homelab/restore-check.py
        cp -r ${../monitoring} modules/monitoring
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
