# niks3's packages carrying the upstream-keys change, so the cache stores only
# what cache.nixos.org does not serve. Each package builds a subset of the tree,
# so each takes the patches for the directories it has. Drop once a niks3
# release carries it.
{ callPackage, src }:
let
  patched =
    file: patches:
    (callPackage "${src}/nix/packages/${file}" { }).overrideAttrs (old: {
      patches = (old.patches or [ ]) ++ patches;
    });
in
{
  niks3 = patched "niks3.nix" [
    ./api.patch
    ./client.patch
  ];
  niks3-hook = patched "niks3-hook.nix" [
    ./api.patch
    ./client.patch
  ];
  niks3-server = patched "niks3-server.nix" [
    ./api.patch
    ./server.patch
  ];
}
