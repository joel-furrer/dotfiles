{ ... }:
{
  programs.git = {
    enable = true;
    settings = {
      user = {
        name = "joel-furrer";
        email = "joel.furrer42@proton.me";
      };
      init.defaultBranch = "main";
    };
  };
}
