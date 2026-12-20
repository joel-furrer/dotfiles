{
  config,
  lib,
  pkgs,
  ...
}:
let
  secrets = config.sops.secrets;
  encrypted = ./swiss-address.enc.yaml;
  credentials = "/run/credentials/swiss-address.service";
  privateDir = "/var/lib/swiss-address-credentials";
  libraries = lib.makeLibraryPath (
    with pkgs;
    [
      libxcrypt-legacy
      linux-pam
      libxml2_13
      stdenv.cc.cc.lib
      libaio
      krb5
      numactl
    ]
  );
in
{
  sops.secrets =
    lib.genAttrs
      [
        "readerEnvironment"
        "clientLibraryPath"
        "driverRegistration"
        "odbcIni"
        "driverConfiguration"
        "clientPaths"
        "tunnelConfig"
      ]
      (_: {
        sopsFile = encrypted;
      })
    // {
      clientAccounts = {
        sopsFile = encrypted;
        neededForUsers = true;
      };
      clientMounts = {
        sopsFile = encrypted;
        path = "/run/systemd/system/swiss-address.service.d/50-client.conf";
        restartUnits = [ "swiss-address.service" ];
      };
    };
  sops.templates."swiss-address-libraries".content =
    "LD_LIBRARY_PATH=${config.sops.placeholder.clientLibraryPath}:${libraries}";

  # Transfer former NixOS-managed entries to sysusers without deleting their
  # passwd, shadow or group records during the first switch.
  system.activationScripts.adoptClientAccount = {
    deps = [ "setupSecretsForUsers" ];
    text = ''
      ${pkgs.python3}/bin/python3 - ${secrets.clientAccounts.path} <<'PYTHON' || exit 1
      import os
      import shlex
      import sys
      import tempfile
      from pathlib import Path

      for line in Path(sys.argv[1]).read_text().splitlines():
          kind, name, *_ = shlex.split(line)
          ledger = Path("/var/lib/nixos") / {"u": "declarative-users", "g": "declarative-groups"}[kind]
          entries = ledger.read_text().split() if ledger.exists() else []
          if name in entries:
              entries.remove(name)
              with tempfile.NamedTemporaryFile(mode="w", dir=ledger.parent, delete=False) as out:
                  os.fchmod(out.fileno(), ledger.stat().st_mode & 0o777)
                  out.write(" ".join(entries))
              os.replace(out.name, ledger)
      PYTHON
    '';
  };
  system.activationScripts.users.deps = [ "adoptClientAccount" ];

  systemd.services.swiss-address-client-setup = {
    description = "Provision the native database client account and home permissions";
    restartTriggers = [ encrypted ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = [
        "${pkgs.systemd}/bin/systemd-sysusers ${secrets.clientAccounts.path}"
        "${pkgs.systemd}/bin/systemd-tmpfiles --create ${secrets.clientPaths.path}"
      ];
    };
  };

  services.swiss-address = {
    enable = true;
    settings.demo = true;
    listen.address = "127.0.0.1";
    openFirewall = false;
    database.passwordFile = "${privateDir}/reader-password";
    odbc.directory = credentials;
  };
  systemd.services.swiss-address = {
    unitConfig.AssertPathExists = secrets.clientMounts.path;
    requires = [ "swiss-address-client-setup.service" ];
    wants = [ "swiss-address-tunnel.service" ];
    after = [
      "swiss-address-client-setup.service"
      "swiss-address-tunnel.service"
    ];
    restartTriggers = [ encrypted ];
    environment = {
      DB2DSDRIVER_CFG_PATH = "${credentials}/db2dsdriver.cfg";
      DB2CLIINIPATH = credentials;
      ODBCINSTINI = "odbcinst.ini";
    };
    serviceConfig = {
      RuntimeDirectory = [ "swiss-address-db2dump" ];
      EnvironmentFile = [
        secrets.readerEnvironment.path
        config.sops.templates."swiss-address-libraries".path
      ];
      LoadCredential = [
        "odbc.ini:${secrets.odbcIni.path}"
        "odbcinst.ini:${secrets.driverRegistration.path}"
        "db2dsdriver.cfg:${secrets.driverConfiguration.path}"
      ];
    };
  };

  systemd.services.swiss-address-tunnel = {
    description = "Private SSH forward for the database reader";
    wantedBy = [ "multi-user.target" ];
    wants = [ "network-online.target" ];
    after = [ "network-online.target" ];
    restartTriggers = [ encrypted ];
    serviceConfig = {
      Type = "exec";
      DynamicUser = true;
      LoadCredential = [
        "connection:${secrets.tunnelConfig.path}"
        "identity:${privateDir}/forward_key"
        "known-hosts:${privateDir}/known_hosts"
      ];
      ExecStart = builtins.concatStringsSep " " [
        "${pkgs.openssh}/bin/ssh -F %d/connection -NT"
        "-o BatchMode=yes -o IdentitiesOnly=yes -o IdentityAgent=none"
        "-o ForwardAgent=no -o StrictHostKeyChecking=yes -o UpdateHostKeys=no"
        "-o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile=%d/known-hosts"
        "-o ConnectTimeout=10 -o ExitOnForwardFailure=yes"
        "-o ServerAliveInterval=15 -o ServerAliveCountMax=3"
        "-i %d/identity database-forward"
      ];
      Restart = "always";
      RestartSec = "10s";
      NoNewPrivileges = true;
      ProtectHome = true;
      ProtectSystem = "strict";
      PrivateTmp = true;
      UMask = "0077";
    };
  };
}
