# Bifrost

Select `flake.modules.nixos.bifrost` to enable the nixpkgs Bifrost service.
Use the native `services.bifrost` options. The fleet aspect selects the fleet
package by default and adds a local endpoint and failure registration. The
consumer owns provider settings, plugins, credentials, exposure and state placement.

```nix
{
  imports = [ inputs.nix-fleet.modules.nixos.bifrost ];

  services.bifrost = {
    port = 8080;
    environmentFile = config.sops.templates."bifrost.environment".path;
    settings = (builtins.fromJSON (builtins.readFile ./bifrost.json)) // {
      plugins = [
        {
          name = "voyage-normalizer";
          enabled = true;
          placement = "post_builtin";
          path = "${inputs.nix-fleet.packages.${pkgs.stdenv.hostPlatform.system}.bifrost-voyage-plugin}/lib/bifrost/voyage.so";
        }
      ];
    };
  };
}
```

`services.bifrost.localEndpoint` is the loopback endpoint this host's listener
serves, `{ host = "127.0.0.1"; port; scheme; basePath; url; }`, built from `port`
by `lib.localEndpoint.mk`. Co-located consumers read `.url` from it. It is defined
only where the aspect is imported, so a consumer that also runs on hosts without
bifrost checks for it with `lib.hasAttrByPath`. `host` must be `127.0.0.1` or `0.0.0.0`,
an assertion refuses any other listener address.

Declare the ordered plugin list in one place, either in the JSON document or
as `settings.plugins`. For built-in plugins, omit `path`.

## Configuration and secrets

When `settings` is set, the NixOS module restores that document to
`<stateDir>/config.json` before each start. Set `source_of_truth = "config.json"`
for declarative startup reconciliation and enable `config_store` for governance,
CEL routing and dashboard authentication. Preserve the existing store backend
and database when migrating. Startup reconciliation is not a read-only
management API: runtime changes can persist until restart, and omitted sections
leave database rows untouched. Use explicit empty collections to remove
managed entities.

Never put credentials in `settings` or `environment`: both enter the Nix store.
Bind `environmentFile` to a runtime file (normally a consumer-rendered SOPS
template) and use Bifrost's `env.VARIABLE` references in fields that support them.
The module does not require credentials for a credential-free deployment and
does not invent per-provider secret options. The consumer owns SOPS declarations
and secret-rotation restart wiring, because rewriting a file at the same runtime
path does not change a systemd unit or its environment.

Fresh production state uses upstream catalog feeds. An offline deployment must
bind `settings.framework.pricing.{pricing_url,model_parameters_url,mcp_library_url}`
to accessible files or feeds; package checks use local fixture feeds without
changing production defaults. Keep authentication and remote-access policy
explicit in the consumer; the module does not bootstrap an administrator account.

From Bifrost 2.2.6, the management API is locked when dashboard authentication
is not active. For initial setup, bind `BIFROST_SETUP_TOKEN` through
`environmentFile` and supply it in `X-Bifrost-Setup-Token` (or exchange it for a
setup session in the dashboard). With active dashboard authentication, use the
normal admin session instead; the setup token no longer authenticates requests.
Without either, management routes are refused, even on loopback.

Fresh 2.2.6 deployments also require inference credentials by default. Bind
caller virtual keys and provider grants explicitly; disabling
`settings.client_config.enforce_auth_on_inference` is a consumer policy choice,
not a fleet default. MCP OAuth deployments must bind
`settings.oauth2_server_config.issuer_url` before adopting 2.2.6. Review the
[pinned upstream migration notes](https://github.com/maximhq/bifrost/blob/8b4fce4f1709d66f9208d02f50552da522535f9e/transports/changelog.md)
when updating an existing deployment.

## Service and state

The NixOS service defaults to loopback on port `8080` and a dynamic account
with state at `/var/lib/bifrost`. `stateDir` must be a direct child of `/var/lib`.
The fleet aspect registers `bifrost.failure`; delivery requires co-selecting the
notify aspect. Firewall, ingress and backups remain consumer policy.

## Native plugins

`package` defaults to the fleet package. Native `.so` files must come from that
package's `mkPlugin`, using the same Go toolchain and shared dependency graph.
Overriding only the gateway package can invalidate the plugin ABI. The shipped
Voyage normalizer strips `encoding_format = "float"`, translates `dimensions` to
`output_dimension`, and preserves an explicit native value. It does not replace
ordinary provider `extra_headers` configuration.

The package/plugin checks prove actual loading and outgoing request bodies. The
module check uses the native startup script and command to boot with governance
and CEL routing, then restarts against the same state and verifies that Nix-owned
configuration is restored.

## Migrating an existing gateway

Use `settings.plugins` in place of the fleet plugin registry. For state outside
`/var/lib`, bind the existing directory into the native `stateDir` for the
service, preserve its account, and leave backups pointed at the real directory.
Verify against copied state before switching production.
