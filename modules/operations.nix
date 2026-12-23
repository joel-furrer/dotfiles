{
  profiles.homelab =
    { lib, pkgs, ... }:
    let
      rules = import ../hosts/homelab/operations.nix;
      policy = pkgs.writeText "homelab-unit-policy.json" (builtins.toJSON rules);
      allowed = lib.filter (name: lib.elem "restart" rules.${name}) (builtins.attrNames rules);
      github = ../hosts/homelab/github.enc.yaml;
      publish = builtins.pathExists github;
      socket = name: {
        wantedBy = [ "sockets.target" ];
        socketConfig = {
          ListenStream = "/run/homelab-${name}.sock";
          SocketMode = "0600";
          SocketUser = "homelab-agent";
          Accept = true;
          MaxConnections = 4;
        };
      };
      endpoint = name: credentials: {
        StandardInput = "socket";
        StandardOutput = "socket";
        StandardError = "journal";
        LoadCredential = [ "users:/run/secrets/telegramUsers" ] ++ credentials;
        ExecStart = "${pkgs.python3}/bin/python3 -B ${./codex-telegram}/${name}.py";
        PrivateTmp = true;
        ProtectHome = true;
        ProtectSystem = "strict";
        ProtectKernelTunables = true;
        ProtectControlGroups = true;
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        UMask = "0077";
        MemoryMax = "512M";
        TasksMax = 32;
        RuntimeMaxSec = 65;
      };
    in
    {
      assertions = [
        {
          assertion =
            lib.all (
              name:
              builtins.match "[A-Za-z0-9_-]+" name != null
              && lib.all (
                verb:
                lib.elem verb [
                  "status"
                  "logs"
                  "restart"
                ]
              ) rules.${name}
            ) (builtins.attrNames rules)
            && !lib.any (
              name:
              lib.elem name [
                "sshd"
                "tailscaled"
                "NetworkManager"
                "homelab-telegram"
                "restic-backups-homelab"
              ]
            ) allowed;
          message = "Invalid homelab operations policy";
        }
      ];
      dotfiles.backupSource.paths = lib.optional publish "/var/lib/homelab-import";
      users.groups.homelab-import = { };
      users.users.homelab-github = lib.mkIf publish {
        isSystemUser = true;
        group = "homelab-import";
      };
      users.users.homelab-agent.extraGroups = lib.optional publish "homelab-import";
      users.groups.homelab-admin = { };
      users.users.homelab-admin = {
        isSystemUser = true;
        group = "homelab-admin";
      };
      security.polkit = {
        enable = true;
        extraConfig = ''
          polkit.addRule(function(action, subject) {
            if (subject.user !== "homelab-admin") return;
            if (action.id === "org.freedesktop.systemd1.manage-units" &&
                action.lookup("verb") === "restart" &&
                ${builtins.toJSON (map (n: n + ".service") allowed)}.indexOf(action.lookup("unit")) !== -1)
              return polkit.Result.YES;
            return polkit.Result.NO;
          });
        '';
      };
      systemd.tmpfiles.rules = [
        "f /run/homelab-jobs.lock 0644 root root -"
      ]
      ++ lib.optional publish "d /var/lib/homelab-import 2750 homelab-github homelab-import -";
      systemd.sockets.homelab-admin = socket "admin";
      systemd.services."homelab-admin@" = {
        path = [
          pkgs.systemd
          pkgs.tailscale
        ];
        environment = {
          UNIT_POLICY = "${policy}";
          PYTHONPATH = "${./monitoring}";
        };
        serviceConfig = endpoint "admin" [ ] // {
          User = "homelab-admin";
          SupplementaryGroups = [ "systemd-journal" ];
          IPAddressDeny = "any";
          IPAddressAllow = "localhost";
        };
      };
      systemd.services.homelab-agent = {
        requires = [ "homelab-admin.socket" ] ++ lib.optional publish "homelab-github.socket";
        serviceConfig.InaccessiblePaths = [
          "/run/homelab-admin.sock"
        ]
        ++ lib.optional publish "/run/homelab-github.sock";
      };
      systemd.services.homelab-telegram.environment = {
        UNIT_POLICY = "${policy}";
        GITHUB_ENABLED = if publish then "1" else "0";
      };
      sops.secrets = lib.mkIf publish {
        githubAppId.sopsFile = github;
        githubAppKey.sopsFile = github;
      };
      systemd.sockets.homelab-github = lib.mkIf publish (socket "github");
      systemd.services."homelab-github@" = lib.mkIf publish {
        path = [
          pkgs.git
          pkgs.openssl
          pkgs.gitleaks
        ];
        environment = {
          # Leave room for Go runtime threads under the publisher task limit.
          GOMAXPROCS = "4";
          WORKSPACE_REGISTRY = "${pkgs.writeText "publication-policy.json" (
            builtins.toJSON (import ../hosts/homelab/workspaces.nix { source = null; })
          )}";
          SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
          GIT_SSL_CAINFO = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
        };
        serviceConfig =
          endpoint "github" [
            "id:/run/secrets/githubAppId"
            "key:/run/secrets/githubAppKey"
          ]
          // {
            User = "homelab-github";
            ReadWritePaths = [ "/var/lib/homelab-import" ];
          };
      };
    };
}
