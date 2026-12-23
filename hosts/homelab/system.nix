{
  config,
  lib,
  pkgs,
  ...
}:
{
  nixpkgs.hostPlatform = "x86_64-linux";
  system.stateVersion = "26.05";
  boot.loader.systemd-boot = {
    enable = true;
    configurationLimit = 6;
  };
  boot.loader.efi.canTouchEfiVariables = true;
  boot.initrd.availableKernelModules = [
    "nvme"
    "xhci_pci"
    "ahci"
    "usbhid"
    "uas"
    "sd_mod"
  ];
  boot.initrd.kernelModules = [ "amdgpu" ];
  boot.kernelModules = [ "kvm-amd" ];
  hardware.enableRedistributableFirmware = true;
  hardware.cpu.amd.updateMicrocode = lib.mkDefault config.hardware.enableRedistributableFirmware;
  zramSwap.enable = true;
  # Provision this hash from the installation staging directory, outside the store.
  users.users.joel.hashedPasswordFile = "/var/lib/homelab-bootstrap/joel.hash";

  networking.hostName = "homelab";
  networking.networkmanager.enable = true;
  networking.nftables.enable = true;
  networking.firewall = {
    enable = true;
    # Temporary LAN bootstrap from Joel's observed laptop address only.
    extraInputRules = ''iifname "enp15s0" ip saddr 192.168.0.45 tcp dport 22 accept'';
    interfaces.tailscale0.allowedTCPPorts = [
      22
      2222
      3000
      9090
    ];
  };
  services.openssh = {
    openFirewall = false;
    settings = {
      PermitRootLogin = "no";
      PasswordAuthentication = false;
      KbdInteractiveAuthentication = false;
    };
  };
  users.users.joel = {
    uid = 1000;
    extraGroups = [
      "networkmanager"
      "video"
      "render"
    ];
    openssh.authorizedKeys.keyFiles = [
      ./joel.pub
      ./pixel.pub
    ];
  };
  systemd.sleep.settings.Sleep = {
    AllowSuspend = false;
    AllowHibernation = false;
  };
  environment.systemPackages = with pkgs; [
    codex
    htop
    curl
    sqlite
    restic
    sops
    age
    pciutils
    usbutils
    strace
  ];
  nix.settings.auto-optimise-store = true;
  nix.gc = {
    automatic = true;
    dates = "weekly";
    persistent = true;
    options = "--delete-older-than 30d";
  };
  services.journald.settings.Journal = {
    SystemMaxUse = "512M";
    MaxRetentionSec = "30day";
  };
  sops.age.sshKeyPaths = [ "/etc/ssh/ssh_host_ed25519_key" ];
}
