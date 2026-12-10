{
  profiles.base = {
    programs.git.enable = true;
    home-manager.users.joel.programs.git = {
      enable = true;
      settings = {
        user.useConfigOnly = true;
        init.defaultBranch = "main";
      };
    };
  };
}
