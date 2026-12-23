# Only these reviewed snapshots are eligible. Never put private sources in the Nix store.
{ source }:
{
  scratch = {
    privacy = "full";
    test = [
      "python3"
      "-m"
      "unittest"
      "discover"
    ];
  };
  dotfiles = {
    privacy = "full";
    inherit source;
    github = "joel-furrer/dotfiles";
    allowMerge = true;
    requiredChecks = [ "Nix and bot" ];
    test = [
      "python3"
      "-B"
      "-m"
      "unittest"
      "discover"
      "-s"
      "tests"
    ];
  };
}
