## Purpose

Decides which revision the scheduled update moves each flake input of a repository
using the fleet CI to, where the one per-input setting is declared, and how a moved
release tag is written back to the file that owns it.

## ADDED Requirements

### Requirement: One lock refresh moves every input

The scheduled run SHALL move every input with one `nix flake update`. An input that
follows another flake's input SHALL move only with what it follows, and an input
pinned to a `rev` SHALL NOT move.

#### Scenario: A branch input moved upstream

- **WHEN** an input tracks a branch that has a newer commit
- **THEN** its lock entry records that commit and its declaration is unchanged

#### Scenario: A followed input

- **WHEN** a repository declares `flake-parts.follows = "nix-fleet/flake-parts"`
- **THEN** the run neither fails nor asks for a release of `flake-parts`

### Requirement: Release-tag pins move to the maintainer's latest release

After the lock refresh, an input pinned to a release tag SHALL move to the forge's
latest-release marker when the repository publishes releases, and otherwise to the
highest tag of the same prefix that is not a pre-release. It SHALL never move to a
lower version. An input whose ref is not a version SHALL be left to the lock refresh.

#### Scenario: Mixed tag schemes

- **WHEN** the input is at `v0.22.4`, the latest release is `v0.23.3`, and the repository
  also carries `rc.13-v0.23.2`, `v0.23.2+canary.…` and `v2026.9.24`
- **THEN** the input moves to `v0.23.3`

#### Scenario: A repository without releases

- **WHEN** the repository publishes tags only
- **THEN** the input moves to the highest non-pre-release tag sharing its prefix

#### Scenario: Already current

- **WHEN** the input is at the latest release
- **THEN** it does not move and is neither reported moved nor failed

### Requirement: A version regex is declared on the input declaration

A repository SHALL narrow an input's candidate tags with `update.versionRegex` on that
input's flake-file declaration, and it SHALL NOT appear in the generated `flake.nix`.
Only tags it matches SHALL be candidates, and its single capture group SHALL be the
version compared, as nix-update's `--version-regex` does. A regex without exactly one
capture group SHALL fail with a named error.

#### Scenario: The regex leaves flake.nix unchanged

- **WHEN** `flake-file.inputs.hermes-agent.update.versionRegex` is set
- **THEN** the generated `flake.nix` is identical to the one generated without it

#### Scenario: Holding a release line

- **WHEN** `versionRegex = "v(5\\..*)"`, the input is at `v5.4.1`, and `v5.5.0` and
  `v6.0.0` exist
- **THEN** the input moves to `v5.5.0`

#### Scenario: One product of several in a repository

- **WHEN** `versionRegex = "bolt-v(.*)"` and the repository also tags `pi-v2.0.0`
- **THEN** only `bolt-v` tags are candidates

### Requirement: A moved tag is written to its declaring file

A moved release-tag input SHALL be rewritten in the one file that declares it,
`flake.nix` SHALL then be regenerated where flake-file is in use, and only that input
SHALL be relocked. A declaration that cannot be located exactly once, or a release
lookup that fails, SHALL fail that input with a named reason and leave it as it was.

#### Scenario: The declaration is in a module

- **WHEN** `hermes-agent` is declared in `modules/agents/hermes.nix` and moves
- **THEN** that file, `flake.nix` and `flake.lock` change, and nothing else does

#### Scenario: The reference occurs twice

- **WHEN** the input's URL literal appears twice in its declaring file
- **THEN** the input fails with a named error, the rest of the transaction proceeds,
  and the report lists it as not updated

### Requirement: Each move is reported with its changes

The update report SHALL list each moved input with its old and new version, the
compare link, and the release notes link where the forge publishes releases, and
SHALL list each input that failed with its reason.

#### Scenario: A tag moved

- **WHEN** `vicinae` moves from `v0.29.2` to `v0.30.1`
- **THEN** the pull request body shows `v0.29.2 → v0.30.1` with the compare and
  release links
