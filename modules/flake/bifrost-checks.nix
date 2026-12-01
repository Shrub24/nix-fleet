{ config, lib, ... }:
let
  aspect = config.flake.modules.nixos.bifrost;
in
{
  perSystem =
    {
      config,
      pkgs,
      system,
      ...
    }:
    let
      # Offline feeds: startup syncs these URLs and aborts without them.
      feed = name: value: "file://${pkgs.writeText "bifrost-${name}.json" (builtins.toJSON value)}";
      feeds = {
        pricing_url = feed "pricing" {
          gpt-4o-mini = {
            provider = "openai";
            mode = "chat";
            input_cost_per_token = 0.00000015;
            output_cost_per_token = 0.0000006;
          };
        };
        model_parameters_url = feed "model-parameters" { gpt-4o-mini.supports_reasoning = false; };
        mcp_library_url = feed "mcp-library" { servers = [ ]; };
      };
      inspect =
        extra:
        (lib.nixosSystem {
          inherit system;
          modules = [
            aspect
            {
              system.stateVersion = "25.11";
              boot.loader.grub.enable = false;
              fileSystems."/" = {
                device = "nodev";
                fsType = "tmpfs";
              };
            }
            extra
          ];
        }).config;
      evaluated = inspect {
        services.bifrost = {
          port = 18080;
          settings.source_of_truth = "config.json";
          settings.config_store = {
            enabled = true;
            type = "sqlite";
            config.path = "config.db";
          };
          settings.framework.pricing = feeds;
          # The runtime test reads back the routing rules and the governance plugin.
          settings.governance.routing_rules = [
            {
              id = "fixture-cel";
              name = "Fixture CEL routing";
              enabled = true;
              cel_expression = "true";
              targets = [ { weight = 1; } ];
            }
          ];
          settings.plugins = [
            {
              name = "governance";
              enabled = true;
            }
            {
              name = "voyage-normalizer";
              enabled = true;
              path = "${config.packages.bifrost-voyage-plugin}/lib/bifrost/voyage.so";
            }
          ];
        };
      };
      cfg = evaluated.services.bifrost;
      unit = evaluated.systemd.services.bifrost;
      launch = pkgs.writeText "bifrost-module-launch.json" (
        builtins.toJSON {
          inherit (cfg) stateDir settings;
          inherit (unit) preStart;
          command = unit.serviceConfig.ExecStart;
        }
      );
    in
    {
      checks.bifrost-module =
        assert lib.assertMsg (
          cfg.localEndpoint.url == "http://127.0.0.1:18080"
        ) "bifrost: local endpoint does not follow the listener port";
        assert lib.assertMsg (
          evaluated.services.notify.events.bifrost ? failure
        ) "bifrost: failure event is not registered";
        pkgs.runCommand "bifrost-module-check" { } "touch $out";

      # The live two-cycle authority test: runs the shipped startup path.
      checks.bifrost-module-runtime =
        pkgs.runCommand "bifrost-module-runtime-check"
          {
            nativeBuildInputs = [
              pkgs.python3
              pkgs.bash
            ];
          }
          ''
            PYTHONPATH=${../../tests/bifrost} ${pkgs.python3}/bin/python3 ${../../tests/bifrost/module_check.py} ${launch} $out
          '';
    };
}
