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
      modelFile = ../hosts/homelab/model.enc.yaml;
      modelEnabled =
        enabled
        && builtins.pathExists modelFile
        && lib.any (lib.hasPrefix "codexApiKey: ENC[") (lib.splitString "\n" (builtins.readFile modelFile));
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
      ]
      ++ lib.optional modelEnabled "d /run/homelab-model 2750 nginx homelab-agent -";
      sops.secrets = lib.mkIf enabled {
        telegramToken.sopsFile = encrypted;
        telegramUsers.sopsFile = encrypted;
        codexApiKey = lib.mkIf modelEnabled { sopsFile = modelFile; };
      };
      sops.templates = lib.mkIf modelEnabled {
        "homelab-model-header".owner = "nginx";
        "homelab-model-header".content =
          ''proxy_set_header Authorization "Bearer ${config.sops.placeholder.codexApiKey}";'';
      };
      # Only this local model gateway receives the API credential. Its sole listener
      # is a Unix socket inside a directory accessible to the service account.
      services.nginx = lib.mkIf modelEnabled {
        enable = true;
        # The header include is decrypted on the host. The unit runs nginx -t at start.
        validateConfigFile = false;
        virtualHosts."model.internal" = {
          listen = [ { addr = "unix:/run/homelab-model/responses.sock"; } ];
          locations."= /v1/responses".extraConfig = ''
            limit_except POST { deny all; }
            client_max_body_size 8m;
            include ${config.sops.templates."homelab-model-header".path};
            proxy_set_header Host api.openai.com;
            proxy_set_header Connection "";
            proxy_ssl_server_name on;
            proxy_ssl_name api.openai.com;
            proxy_ssl_verify on;
            proxy_ssl_trusted_certificate ${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt;
            proxy_http_version 1.1;
            proxy_buffering off;
            proxy_read_timeout 300s;
            proxy_pass https://api.openai.com;
          '';
          locations."/".return = "404";
          extraConfig = "access_log off; error_log /dev/null;";
        };
      };
      systemd.services.nginx = lib.mkIf modelEnabled {
        serviceConfig.ReadWritePaths = [ "/run/homelab-model" ];
      };
      systemd.services.homelab-agent = {
        description = "Isolated Codex workspace worker";
        wantedBy = lib.optional enabled "multi-user.target";
        after = lib.optional modelEnabled "nginx.service";
        unitConfig.ConditionPathExists = "/run/secrets/telegramUsers";
        path = [ tools ];
        environment = {
          MODEL_ENABLED = if modelEnabled then "1" else "0";
          JOB_TOOLS = "${tools}/bin";
          JOB_CLOSURE = "${pkgs.closureInfo { rootPaths = [ tools ]; }}/store-paths";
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
      systemd.services.homelab-telegram = {
        description = "Private Telegram development queue";
        wantedBy = lib.optional enabled "multi-user.target";
        after = [ "network-online.target" ] ++ lib.optional modelEnabled "nginx.service";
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
          MODEL_ENABLED = if modelEnabled then "1" else "0";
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
          ReadWritePaths = [
            "/var/lib/homelab-agent"
            "/var/lib/homelab-telegram"
          ];
          MemoryMax = "6G";
          TasksMax = 256;
          UMask = "0077";
        };
      };
    };
}
