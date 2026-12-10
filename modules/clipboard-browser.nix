{
  profiles.desktop = { pkgs, ... }: {
    home-manager.users.joel.home.packages = with pkgs; [
      wl-clipboard
      xdg-utils
    ];
  };
  profiles.wsl = { pkgs, ... }: {
    environment.systemPackages = with pkgs; [
      (writeShellScriptBin "wsl-copy" ''
        exec powershell.exe -NoProfile -NonInteractive -Command '[Console]::InputEncoding = [Text.UTF8Encoding]::new($false); Set-Clipboard -Value ([Console]::In.ReadToEnd())'
      '')
      (writeShellScriptBin "wsl-paste" ''
        exec powershell.exe -NoProfile -NonInteractive -Command '[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); [Console]::Out.Write(([string](Get-Clipboard -Raw)).Replace("`r`n", "`n"))'
      '')
    ];
  };
}
