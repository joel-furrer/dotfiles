{
  pkgs,
  sourceRestic,
  receiver,
}:
pkgs.testers.runNixOSTest {
  name = "homelab-append-only-backups";
  nodes.laptop = { ... }: {
    imports = [ receiver ];
    dotfiles.backupReceiver = {
      writer = "homelab";
      htpasswdFile = "/run/backup-test/htpasswd";
      writerKeyFile = "/run/backup-test/writer";
      maintenanceKeyFile = "/run/backup-test/maintenance";
    };
    virtualisation.memorySize = 1536;
    system.extraDependencies = [ sourceRestic ];
    environment.systemPackages = with pkgs; [
      apacheHttpd
      curl
      iproute2
      jq
      openssl
      restic
    ];
  };
  testScript = ''
    laptop.start()
    laptop.wait_for_unit("multi-user.target")
    laptop.succeed("install -d -m 755 /run/backup-test")
    for key in ["writer", "maintenance", "http"]:
        laptop.succeed(f"umask 077; openssl rand -hex 32 >/run/backup-test/{key}")
    laptop.succeed("htpasswd -niB homelab </run/backup-test/http >/run/backup-test/htpasswd; chown restic:restic /run/backup-test/htpasswd; chmod 400 /run/backup-test/htpasswd")
    laptop.succeed("ip netns add peer; ip link add tailscale0 type veth peer name sender; ip link set sender netns peer")
    laptop.succeed("ip addr add 198.18.0.1/30 dev tailscale0; ip link set tailscale0 up; ip -n peer addr add 198.18.0.2/30 dev sender; ip -n peer link set sender up")
    laptop.wait_for_unit("restic-rest-server.socket")
    laptop.fail("curl -s --connect-timeout 2 http://127.0.0.1:8497/")
    laptop.succeed("test $(ip netns exec peer curl -so /dev/null -w '%{http_code}' http://198.18.0.1:8497/homelab/primary/config) = 401")
    laptop.succeed("echo fixture >/tmp/sample")
    client = "RESTIC_REST_USERNAME=homelab RESTIC_REST_PASSWORD=$(cat /run/backup-test/http) RESTIC_PASSWORD_FILE=/run/backup-test/writer ip netns exec peer ${sourceRestic}/bin/restic -r rest:http://198.18.0.1:8497/homelab/primary/"
    laptop.succeed(client + " backup /tmp/sample")
    laptop.succeed(client + " restore latest --target /tmp/recovered")
    laptop.succeed("cmp /tmp/sample /tmp/recovered/tmp/sample")
    laptop.fail(client + " forget latest")
    laptop.succeed(client + " check --read-data")
    laptop.succeed("systemctl start restic-receiver-maintenance.service")
  '';
}
