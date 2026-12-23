{
  profiles.homelab =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      telegram = ../hosts/homelab/telegram.enc.yaml;
      heartbeat = ../hosts/homelab/heartbeat.enc.yaml;
      monitor = pkgs.python3Packages.buildPythonApplication {
        pname = "homelab-monitor";
        version = "1.0.0";
        src = ./monitoring;
        pyproject = true;
        build-system = [ pkgs.python3Packages.setuptools ];
        pythonImportsCheck = [
          "homelab_monitor.telegram"
          "homelab_monitor.dashboard"
          "homelab_monitor.heartbeat"
        ];
      };
      restrictions = {
        DynamicUser = true;
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        ProtectHome = true;
        ProtectSystem = "strict";
        ProtectKernelTunables = true;
        ProtectKernelModules = true;
        ProtectControlGroups = true;
        PrivateTmp = true;
        PrivateDevices = true;
        RestrictSUIDSGID = true;
        RestrictAddressFamilies = [
          "AF_UNIX"
          "AF_INET"
          "AF_INET6"
        ];
        UMask = "0077";
        MemoryMax = "192M";
        TasksMax = 64;
      };
      service = executable: {
        wantedBy = [ "multi-user.target" ];
        after = [ "network.target" ];
        path = [
          pkgs.systemd
          pkgs.tailscale
        ];
        serviceConfig = restrictions // {
          ExecStart = "${monitor}/bin/${executable}";
          Restart = "on-failure";
          RestartSec = 10;
        };
      };
    in
    {
      systemd.tmpfiles.rules = [ "d /home/joel/dev 0750 joel users -" ];
      sops.secrets = {
        telegramToken = {
          sopsFile = telegram;
          restartUnits = [ "homelab-telegram.service" ];
        };
        telegramUsers = {
          sopsFile = telegram;
          restartUnits = [ "homelab-telegram.service" ];
        };
        heartbeatURL = lib.mkIf (builtins.pathExists heartbeat) { sopsFile = heartbeat; };
      };
      systemd.services.homelab-dashboard = service "homelab-dashboard";
      systemd.services.homelab-telegram = lib.recursiveUpdate (service "homelab-monitor") {
        description = "Read-only Telegram host monitor";
        serviceConfig = {
          StateDirectory = "homelab-monitor";
          StateDirectoryMode = "0700";
          LoadCredential = [
            "token:${config.sops.secrets.telegramToken.path}"
            "users:${config.sops.secrets.telegramUsers.path}"
          ];
        };
      };
      systemd.timers.homelab-heartbeat = lib.mkIf (builtins.pathExists heartbeat) {
        wantedBy = [ "timers.target" ];
        timerConfig = {
          OnBootSec = "2min";
          OnUnitActiveSec = "5min";
        };
      };
      systemd.services.homelab-heartbeat = lib.mkIf (builtins.pathExists heartbeat) {
        path = [ pkgs.systemd ];
        serviceConfig = restrictions // {
          Type = "oneshot";
          LoadCredential = "url:${config.sops.secrets.heartbeatURL.path}";
          ExecStart = "${monitor}/bin/homelab-heartbeat sshd tailscaled homelab-dashboard homelab-telegram";
        };
      };
    };
}
