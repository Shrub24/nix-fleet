{ withSystem, ... }:
{
  flake.modules.nixos.bifrost =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      cfg = config.services.bifrost;
      localEndpoint = import ../../lib/local-endpoint.nix lib;
    in
    {
      imports = [ ../../lib/notify-contract.nix ];

      options.services.bifrost.localEndpoint = lib.mkOption {
        inherit (localEndpoint) type;
        readOnly = true;
        description = "Loopback endpoint a co-located consumer dials, published from this host's own listener. Defined only where this aspect is imported.";
      };

      config = {
        assertions = [
          {
            assertion = builtins.elem cfg.host [
              "127.0.0.1"
              "0.0.0.0"
            ];
            message = "bifrost: host '${cfg.host}' must be 127.0.0.1 or 0.0.0.0 so the published localEndpoint (port ${toString cfg.port}) is reachable on loopback.";
          }
        ];

        services.bifrost = {
          enable = true;
          package = lib.mkDefault (
            withSystem pkgs.stdenv.hostPlatform.system ({ config, ... }: config.packages.bifrost)
          );
          localEndpoint = localEndpoint.mk { inherit (cfg) port; };
        };
        services.notify.events.bifrost.failure = { };
      };
    };
}
