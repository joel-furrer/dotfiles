{
  profiles.homelab =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      # Add each SOPS-encrypted group independently when its destination is available.
      heartbeat = ../hosts/homelab/heartbeat.enc.yaml;
    in
    {
      config = lib.mkMerge [
        {
          systemd.tmpfiles.rules = [
            "d /home/joel/dev 0750 joel users -"
          ];
          systemd.services.homelab-dashboard = {
            wantedBy = [ "multi-user.target" ];
            after = [ "network.target" ];
            path = [
              pkgs.systemd
              pkgs.tailscale
            ];
            serviceConfig = {
              DynamicUser = true;
              ExecStart = "${pkgs.python3}/bin/python3 ${./monitoring/dashboard.py}";
              Restart = "on-failure";
              ProtectSystem = "strict";
              ProtectHome = true;
              PrivateTmp = true;
              NoNewPrivileges = true;
            };
          };
        }
        (lib.mkIf
          (
            builtins.pathExists heartbeat
            && lib.any (lib.hasPrefix "heartbeatURL: ENC[") (lib.splitString "\n" (builtins.readFile heartbeat))
          )
          {
            sops.secrets.heartbeatURL.sopsFile = heartbeat;
            systemd.timers.homelab-heartbeat = {
              wantedBy = [ "timers.target" ];
              timerConfig = {
                OnBootSec = "2min";
                OnUnitActiveSec = "5min";
              };
            };
            systemd.services.homelab-heartbeat = {
              path = [ pkgs.systemd ];
              serviceConfig = {
                Type = "oneshot";
                DynamicUser = true;
                LoadCredential = "url:${config.sops.secrets.heartbeatURL.path}";
                ProtectSystem = "strict";
                ProtectHome = true;
                ExecStart =
                  "${pkgs.python3}/bin/python3 ${./monitoring/heartbeat.py} sshd tailscaled forgejo homelab-dashboard"
                  + lib.optionalString (builtins.pathExists ../hosts/homelab/agent.enc.yaml) " homelab-agent homelab-telegram";
              };
            };
          }
        )
      ];
    };
}
