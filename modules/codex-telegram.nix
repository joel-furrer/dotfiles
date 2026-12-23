{ inputs, ... }:
{
  perSystem = { pkgs, ... }: {
    checks.homelab-agent =
      pkgs.runCommand "homelab-agent-checks"
        {
          nativeBuildInputs = [
            pkgs.git
            pkgs.gitleaks
            pkgs.rsync
          ];
        }
        ''
          cp ${./codex-telegram}/*.py .
          cp ${./monitoring/dashboard.py} dashboard.py
          cp ${../tests/test_telegram.py} test_telegram.py
          ${pkgs.python3}/bin/python3 -B test_telegram.py
          # Reuse a dirty staging directory to exercise upgrades from older snapshots.
          runtime=sessions/1/runtime
          mkdir -p source/$runtime/sessions stage/$runtime
          touch source/$runtime/{auth.json,logs_2.sqlite,logs_2.sqlite-wal,unknown.db}
          touch stage/$runtime/logs_1.sqlite-shm
          touch source/$runtime/{sessions/turn.jsonl,state_5.sqlite,state_5.sqlite-wal}
          rsync -a --delete-excluded --filter="merge ${../hosts/homelab/agent-backup.filter}" source/ stage/
          test -f stage/$runtime/sessions/turn.jsonl
          test -f stage/$runtime/state_5.sqlite
          test -f stage/$runtime/state_5.sqlite-wal
          test "$(find stage -type f | wc -l)" = 3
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
      registry = pkgs.writeText "homelab-projects.json" (
        builtins.toJSON (
          import ../hosts/homelab/workspaces.nix {
            source = inputs.self.outPath;
          }
        )
      );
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
          gitleaks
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
      environment.systemPackages = [
        (pkgs.writeShellApplication {
          name = "homelab-recover-queue";
          runtimeInputs = [ pkgs.systemd ];
          text = ''
            for unit in homelab-telegram homelab-agent; do
              test "$(systemctl show --property=ActiveState --value "$unit.service")" = inactive || {
                echo "Stop both services before recovering the queue" >&2
                exit 1
              }
            done
            exec ${pkgs.python3}/bin/python3 -B ${./codex-telegram/store.py}
          '';
        })
        (pkgs.writeShellApplication {
          name = "homelab-publish";
          runtimeInputs = [
            pkgs.gh
            pkgs.git
            pkgs.gitleaks
            pkgs.coreutils
          ];
          text = builtins.readFile ./codex-telegram/publish.sh;
        })
      ];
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
              WORKSPACE_REGISTRY = "${registry}";
            };
            serviceConfig = {
              User = "homelab-agent";
              Group = "homelab-agent";
              LoadCredential = "users:/run/secrets/telegramUsers";
              RestartSec = 5;
              KillMode = "control-group";
              # Masking /proc/sys prevents unprivileged Bubblewrap from mounting its private procfs.
              ExecStartPre = "${tools}/bin/bwrap --unshare-all --die-with-parent --clearenv --ro-bind /nix/store /nix/store --proc /proc --dev /dev ${tools}/bin/true";
              ProtectControlGroups = true;
              ExecStart = "${pkgs.python3}/bin/python3 -B ${./codex-telegram}/runtime.py";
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
            ];
            environment = {
              WORKSPACE_REGISTRY = "${registry}";
            };
            serviceConfig = {
              User = "homelab-agent";
              Group = "homelab-agent";
              LoadCredential = [
                "token:/run/secrets/telegramToken"
                "users:/run/secrets/telegramUsers"
              ];
              ExecStart = "${pkgs.python3}/bin/python3 -B ${./codex-telegram}/telegram.py";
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
              MemoryMax = "256M";
              TasksMax = 32;
              UMask = "0077";
            };
          };
        };
    };
}
