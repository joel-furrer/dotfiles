{
  profiles.homelab =
    { pkgs, ... }:
    {
      environment.systemPackages = [ pkgs.forgejo-lts ];
      services.forgejo = {
        enable = true;
        package = pkgs.forgejo-lts;
        database.type = "sqlite3";
        settings = {
          server = {
            DOMAIN = "homelab";
            ROOT_URL = "http://homelab:3000/";
            HTTP_ADDR = "0.0.0.0";
            HTTP_PORT = 3000;
            START_SSH_SERVER = true;
            SSH_USER = "forgejo";
            SSH_DOMAIN = "homelab";
            SSH_PORT = 2222;
            SSH_LISTEN_PORT = 2222;
          };
          service = {
            DISABLE_REGISTRATION = true;
            REQUIRE_SIGNIN_VIEW = true;
          };
          repository = {
            FORCE_PRIVATE = true;
            DEFAULT_PRIVATE = "private";
            DEFAULT_BRANCH = "main";
          };
          actions.ENABLED = false;
        };
      };
    };
}
