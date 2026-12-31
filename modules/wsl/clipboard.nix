{
  profiles.wsl =
    { lib, pkgs, ... }:
    let
      # Windows interop supplies powershell.exe on PATH. Both commands use only
      # shell builtins and Windows PowerShell, with no extra Linux runtime tools.
      clipboardCommand =
        name: script:
        pkgs.writeShellApplication {
          inherit name;
          text = ''
            if ! command -v powershell.exe >/dev/null; then
                echo "Windows clipboard requires WSL interop and powershell.exe on PATH." >&2
                exit 127
            fi
            # PowerShell expands these variables. Bash must pass them literally.
            # shellcheck disable=SC2016
            exec powershell.exe -NoProfile -NonInteractive -STA -Command ${lib.escapeShellArg ''
              $ErrorActionPreference = "Stop"
              ${script}
            ''}
          '';
        };
    in
    {
      environment.systemPackages = [
        (clipboardCommand "wsl-copy" ''
          [Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
          $text = [Console]::In.ReadToEnd() -replace "`r?`n", "`r`n"
          Set-Clipboard -Value $text
        '')
        (clipboardCommand "wsl-paste" ''
          [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
          $text = [string](Get-Clipboard -Raw)
          [Console]::Out.Write($text.Replace("`r`n", "`n"))
        '')
      ];
    };
}
