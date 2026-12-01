# Cache upload

## The fleet cache stores only what cache.nixos.org does not serve

**Id:** a05b3e0f-4d01-4167-a5f7-3ca389d88758
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** a niks3 release carries upstream keys (drop `pkgs/niks3`), or
cache.nixos.org stops keeping the outputs it has served

The niks3 server advertises `services.niks3-cache.upstreamKeys` (default
`cache.nixos.org-1`) and every pusher — the post-build hook, nixbot's uploader and
`cache-retain` — leaves closure members signed by one of those keys out of the
upload. Narinfos still list them as references, so Nix fetches them from
cache.nixos.org; a pin protects the rest of the closure.

**Reason:** niks3 pushes the whole reference closure of every path it is given
(`nix path-info --recursive`), so each nixbot attribute uploaded hundreds of
megabytes cache.nixos.org already serves (Firefox, Thunderbird) and held its build
slot until the upload finished. The fleet treats cache.nixos.org keeping its
outputs as an invariant, so mirroring them buys nothing.

**Rejected alternatives:**

- Push from the post-build hook only: the hook fires only for built paths, but
  niks3 walks each one's closure, so it uploads the same substituted paths, and
  the retained root still has to be pushed for its pin.
- A client-side flag: three pushers would each need it; the server already
  advertises upload policy (`max-nar-size`) the same way.
- Keep mirroring: a rollback would not depend on cache.nixos.org, at the cost of
  storing and uploading its outputs on every change.

The change is carried as patches in `pkgs/niks3` until upstream takes it. The
server alone does not filter: a pusher without the patch ignores the advertised
keys and still mirrors.
