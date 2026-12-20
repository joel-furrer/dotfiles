{
  perSystem = { pkgs, ... }: {
    checks.homelab-agent = pkgs.runCommand "homelab-agent-checks" { } ''
      cp ${./codex-telegram/telegram.py} telegram.py
      cp ${../tests/test_telegram.py} test_telegram.py
      ${pkgs.python3}/bin/python3 -B test_telegram.py
      touch "$out"
    '';
  };
  profiles.homelab =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      encrypted = ../hosts/homelab/agent.enc.yaml;
      enabled = builtins.pathExists encrypted;
      endpoints = {
        chat = "chatgpt.com";
        login = "auth.openai.com";
      };
      endpointUnits = lib.mapAttrs' (name: value: lib.nameValuePair "homelab-codex-${name}" value);
      tools = pkgs.buildEnv {
        name = "homelab-job-tools";
        paths = with pkgs; [
          bashInteractive
          coreutils
          git
          gnugrep
          gnused
          findutils
          diffutils
          python3
          gnumake
          ripgrep
          socat
          codex
          bubblewrap
        ];
        pathsToLink = [ "/bin" ];
      };
    in
    {
      users.groups.homelab-agent = { };
      users.groups.homelab-review = { };
      users.users.joel.extraGroups = [ "homelab-review" ];
      users.users.homelab-agent = {
        isSystemUser = true;
        group = "homelab-agent";
        extraGroups = [ "homelab-review" ];
      };
      systemd.tmpfiles.rules = [
        "d /var/lib/homelab-agent 0750 homelab-agent homelab-review -"
        "d /var/lib/homelab-agent/reports 2750 homelab-agent homelab-review -"
        "d /var/lib/homelab-agent/sessions 0700 homelab-agent homelab-agent -"
        "d /var/lib/homelab-agent/workspaces 0700 homelab-agent homelab-agent -"
        "d /var/lib/homelab-telegram 0700 homelab-agent homelab-agent -"
        "d /var/lib/homelab-codex 0700 homelab-agent homelab-agent -"
      ];
      sops.secrets = lib.mkIf enabled {
        telegramToken.sopsFile = encrypted;
        telegramUsers.sopsFile = encrypted;
      };
      systemd.sockets = lib.mkIf enabled (
        endpointUnits (
          lib.mapAttrs (name: _: {
            wantedBy = [ "sockets.target" ];
            socketConfig = {
              ListenStream = "/run/homelab-codex-${name}.sock";
              SocketUser = "homelab-agent";
              SocketMode = "0600";
            };
          }) endpoints
        )
      );
      systemd.services =
        (lib.optionalAttrs enabled (
          endpointUnits (
            lib.mapAttrs (_: host: {
              description = "TLS transport to ${host} for the Codex worker";
              serviceConfig = {
                ExecStart = "${config.systemd.package}/lib/systemd/systemd-socket-proxyd ${host}:443";
                DynamicUser = true;
                PrivateTmp = true;
                ProtectHome = true;
                ProtectSystem = "strict";
                NoNewPrivileges = true;
              };
            }) endpoints
          )
        ))
        // {
          homelab-agent = {
            description = "Isolated Codex workspace worker";
            wantedBy = lib.optional enabled "multi-user.target";
            requires = lib.optionals enabled (
              map (name: "homelab-codex-${name}.socket") (builtins.attrNames endpoints)
            );
            after = config.systemd.services.homelab-agent.requires;
            preStart = ''
              workspace=/var/lib/homelab-agent/workspaces/scratch
              if [ ! -e "$workspace" ]; then
                tree=$(mktemp -d "$workspace.XXXXXXXX")
                trap 'rm -rf "$tree"' EXIT
                git init -q -b main "$tree"
                git -C "$tree" -c user.name=Homelab -c user.email=agent@localhost commit -q --allow-empty -m "Initialize scratch workspace"
                mv -T "$tree" "$workspace"
              fi
            '';
            unitConfig.ConditionPathExists = "/run/secrets/telegramUsers";
            path = [ tools ];
            environment = {
              JOB_TOOLS = "${tools}/bin";
              JOB_CLOSURE = "${
                pkgs.closureInfo {
                  rootPaths = [
                    tools
                    pkgs.cacert
                  ];
                }
              }/store-paths";
              JOB_CA = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
              JOB_CONNECT = "${./codex-telegram/connect.py}";
              WORKSPACE_REGISTRY = "${../hosts/homelab/workspaces.json}";
            };
            serviceConfig = {
              User = "homelab-agent";
              Group = "homelab-agent";
              ExecStart = "${pkgs.python3}/bin/python3 ${./codex-telegram/telegram.py} worker";
              Restart = "on-failure";
              ProtectHome = true;
              ProtectSystem = "strict";
              ReadWritePaths = [
                "/var/lib/homelab-codex"
                "/var/lib/homelab-agent"
                "/var/lib/homelab-telegram"
              ];
              PrivateTmp = true;
              NoNewPrivileges = true;
              MemoryMax = "6G";
              TasksMax = 256;
              UMask = "0077";
            };
          };
          homelab-telegram = {
            description = "Private Telegram development queue";
            wantedBy = lib.optional enabled "multi-user.target";
            after = [ "network-online.target" ];
            wants = [ "network-online.target" ];
            unitConfig.ConditionPathExists = [
              "/run/secrets/telegramToken"
              "/run/secrets/telegramUsers"
            ];
            path = [
              pkgs.systemd
              tools
            ];
            environment = {
              JOB_TOOLS = "${tools}/bin";
              WORKSPACE_REGISTRY = "${../hosts/homelab/workspaces.json}";
            };
            serviceConfig = {
              User = "homelab-agent";
              Group = "homelab-agent";
              LoadCredential = [
                "token:/run/secrets/telegramToken"
                "users:/run/secrets/telegramUsers"
              ];
              ExecStart = "${pkgs.python3}/bin/python3 ${./codex-telegram/telegram.py}";
              Restart = "on-failure";
              RestartSec = 10;
              ProtectSystem = "strict";
              ProtectHome = true;
              PrivateTmp = true;
              ProtectKernelTunables = true;
              ProtectControlGroups = true;
              NoNewPrivileges = true;
              InaccessiblePaths = [
                "/var/lib/homelab-codex"
                "/var/lib/homelab-agent"
              ];
              ReadWritePaths = [ "/var/lib/homelab-telegram" ];
              MemoryMax = "6G";
              TasksMax = 256;
              UMask = "0077";
            };
          };
        };
    };
}
