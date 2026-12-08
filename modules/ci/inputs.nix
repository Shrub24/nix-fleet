# flakeModules.ci: release-tag selection. The scheduled update moves every input
# with `nix flake update` and then moves release-tag pins to their newest
# release; an input's tag regex sits on its flake-file declaration, beside its
# URL, and is never rendered into flake.nix: flake-file writes only the flake
# reference attributes.
_:
let
  module =
    {
      config,
      lib,
      options,
      self,
      ...
    }:
    let
      selection = lib.types.submodule {
        options = {
          versionRegex = lib.mkOption {
            type = lib.types.nullOr lib.types.str;
            default = null;
            example = "v(5\\..*)";
            description = ''
              For an input pinned to a release tag: only tags this matches are
              candidates, and its one capture group is the version compared —
              nix-update's `--version-regex`. Holds a release line, or picks one
              product of a repository that tags several. Without it the input
              follows the repository's latest release, else its highest stable
              tag of the same prefix. An input pinned to a revision never moves.
            '';
          };
        };
      };

      root = "${builtins.unsafeDiscardStringContext self.outPath}/";
      # The one file in this repository that writes the input's URL, which is
      # where a moved tag is written back.
      declaringFile =
        name:
        let
          files = lib.unique (
            map (definition: definition.file) (
              lib.filter (
                definition: lib.hasAttrByPath [ name "url" ] definition.value
              ) options.flake-file.valueMeta.configuration.options.inputs.definitionsWithLocations
            )
          );
          local = lib.filter (lib.hasPrefix root) files;
        in
        if lib.length local == 1 then lib.removePrefix root (lib.head local) else null;

      render = name: input: {
        inherit (input.update) versionRegex;
        file = declaringFile name;
      };
    in
    {
      key = "nix-fleet#ci.inputs";

      # flake-file declares `flake-file` as one submodule option; declaring the
      # same submodule here merges `update` into its inputs, and stands alone
      # where flake-file is not imported.
      options.flake-file = lib.mkOption {
        type = lib.types.submodule {
          options.inputs = lib.mkOption {
            type = lib.types.lazyAttrsOf (
              lib.types.submodule {
                options.update = lib.mkOption {
                  type = selection;
                  default = { };
                  description = "Which release tags the scheduled update moves this input to (`flakeModules.ci`).";
                };
              }
            );
          };
        };
      };

      options.ci.updates.releaseTags = lib.mkOption {
        type = lib.types.attrsOf lib.types.raw;
        internal = true;
        readOnly = true;
        description = "Each input's tag regex and declaring file, as the runner reads them.";
      };

      config = {
        # A definition rather than a default: flake-file's declaration carries
        # the default, and an option may have only one.
        flake-file.inputs = { };
        ci.updates.releaseTags = lib.mapAttrs render config.flake-file.inputs;
      };
    };
in
{
  imports = [ module ];
  flake.modules.flake.ci = module;
}
