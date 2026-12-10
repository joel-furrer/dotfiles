{
  profiles.base.home-manager.users.joel = {
    programs.lf.enable = true;

    xdg.configFile."lf/lfrc".text = ''
      cmd open ${"$"}{{
          nvim "$f"
      }}
    '';
  };
}
