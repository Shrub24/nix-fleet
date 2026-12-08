"""Move release-tag pins after the lock refresh.

``nix flake update`` re-locks a tag pin at the same tag, so flake-edit chooses
the newer release on a scratch copy of ``flake.nix``; flake-edit itself skips
refs that are not versions. The new reference is written to the one file in
this repository that declares the input, and ``flake.nix`` is regenerated where
flake-file renders it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .flake_update import LOCK, FlakeUpdateError, apply

# flake-edit logs to a file unless CI is set. Its per-input lookup errors are how a
# failed lookup is told apart from an input that is current or not a release pin;
# other targets log each unparseable tag of a repository, which is not a failure.
_FLAKE_EDIT_ENV = {"CI": "1", "FE_LOG": "off,flake_edit::forge::update=error"}
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class PolicyError(Exception):
    """A named refusal of a tag regex or a tag move."""


@dataclass(frozen=True)
class Override:
    """An input's declared tag selection and declaring file, as the module renders it."""

    version_regex: str | None = None
    file: str | None = None


@dataclass(frozen=True)
class TagMove:
    """A tag-pinned input moved to a newer release."""

    name: str
    before: str
    after: str
    github: tuple[str, str] | None

    @property
    def compare(self) -> str | None:
        if self.github is None:
            return None
        owner, repo = self.github
        return f"https://github.com/{owner}/{repo}/compare/{self.before}...{self.after}"

    @property
    def release(self) -> str | None:
        if self.github is None:
            return None
        owner, repo = self.github
        return f"https://github.com/{owner}/{repo}/releases/tag/{self.after}"


def load_overrides(data: dict) -> dict[str, Override]:
    """Read the registry's ``inputs``, refusing an invalid regex by name."""
    overrides = {}
    for name, entry in data.items():
        override = Override(version_regex=entry.get("versionRegex"), file=entry.get("file"))
        if override.version_regex is not None:
            try:
                groups = re.compile(override.version_regex).groups
            except re.error as error:
                raise PolicyError(f"input '{name}' has an invalid versionRegex: {error}") from error
            if groups != 1:
                raise PolicyError(f"input '{name}' versionRegex needs exactly one capture group")
        overrides[name] = override
    return overrides


def _original(lock: dict, node: str) -> dict:
    return lock["nodes"].get(node, {}).get("original", {})


def declared_urls(flake: Path) -> dict[str, str]:
    """Each input's URL as ``flake.nix`` writes it."""
    expression = (
        "builtins.mapAttrs (_: input: if builtins.isString input then input else input.url or null) "
        f"(import {json.dumps(str(flake))}).inputs"
    )
    result = subprocess.run(
        ["nix", "eval", "--impure", "--json", "--expr", expression],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise PolicyError(f"cannot read the inputs of {flake}: {result.stderr.strip()}")
    return json.loads(result.stdout)


def _ref(url: str) -> str:
    """The ref a ``github:owner/repo/<ref>`` or ``?ref=`` URL carries."""
    match = re.search(r"[?&]ref=([^&]+)", url)
    if match:
        return match.group(1)
    return url.split("?", 1)[0].rstrip("/").split("/")[-1]


def _config(overrides: dict[str, Override]) -> str:
    """flake-edit's per-input tag regexes, as TOML; JSON strings are TOML strings."""
    rows = []
    for name, override in sorted(overrides.items()):
        if override.version_regex is not None:
            rows.append(f"[update.inputs.{json.dumps(name)}]")
            rows.append(f"version_regex = {json.dumps(override.version_regex)}")
    return "\n".join(rows) + "\n"


def resolve(
    root: Path,
    overrides: dict[str, Override],
    names: list[str],
) -> tuple[dict[str, str], dict[str, str]]:
    """Ask flake-edit for each input's newer release, on a scratch copy.

    Returns ``(moved, failed)``: input name to new URL, and to the reason the
    lookup failed. An input flake-edit leaves alone without an error is current
    or not a release pin.
    """
    executable = shutil.which("flake-edit")
    if executable is None:
        return {}, {name: "flake-edit not found on PATH" for name in names}
    moved, failed = {}, {}
    with tempfile.TemporaryDirectory(prefix="update-tags-") as scratch:
        flake = Path(scratch) / "flake.nix"
        shutil.copyfile(root / "flake.nix", flake)
        config = Path(scratch) / "flake-edit.toml"
        config.write_text(_config(overrides), encoding="utf-8")
        before = declared_urls(flake)
        for name in names:
            result = subprocess.run(
                [
                    executable,
                    "--flake",
                    str(flake),
                    "--config",
                    str(config),
                    "--no-lock",
                    "--no-cache",
                    "--non-interactive",
                    "update",
                    name,
                ],
                capture_output=True,
                text=True,
                env={**os.environ, **_FLAKE_EDIT_ENV},
            )
            errors = [
                line for line in _ANSI.sub("", result.stderr).splitlines() if "ERROR" in line
            ]
            if result.returncode != 0 or errors:
                reason = errors or (result.stderr or result.stdout).strip().splitlines()
                failed[name] = reason[-1].strip() if reason else "flake-edit failed"
                continue
            after = declared_urls(flake).get(name)
            if after and after != before.get(name):
                moved[name] = after
    return moved, failed


def write_back(
    root: Path,
    name: str,
    old: str,
    new: str,
    override: Override,
    write_flake: str | None,
) -> dict[Path, str]:
    """Write a moved input's new URL where it is declared, or refuse by name.

    Returns the original contents of every file written, for the caller to
    restore if the move cannot be locked; a refusal has already restored them.
    """
    target = override.file or (None if write_flake else "flake.nix")
    if target is None:
        raise PolicyError(f"input '{name}' is not declared in a file of this repository")
    path = root / target
    flake = root / "flake.nix"
    originals = {path: path.read_text(encoding="utf-8"), flake: flake.read_text(encoding="utf-8")}
    literal = json.dumps(old)
    count = originals[path].count(literal)
    if count != 1:
        raise PolicyError(f"input '{name}': {literal} occurs {count} times in {target}, not once")
    path.write_text(originals[path].replace(literal, json.dumps(new)), encoding="utf-8")
    if write_flake is None:
        return originals
    result = subprocess.run([write_flake], cwd=root, capture_output=True, text=True)
    if result.returncode == 0 and declared_urls(flake).get(name) == new:
        return originals
    restore(originals)
    reason = result.stderr.strip() or f"the regenerated flake.nix does not declare {new}"
    raise PolicyError(f"input '{name}': write-flake did not carry the move: {reason}")


def restore(originals: dict[Path, str]) -> None:
    for path, text in originals.items():
        path.write_text(text, encoding="utf-8")


def move_tags(
    root: Path,
    overrides: dict[str, Override],
    names: list[str],
    lock: dict,
    nodes: dict[str, str],
    write_flake: str | None,
) -> tuple[list[TagMove], dict[str, str]]:
    """Move every named input that has a newer release; return moves and failures.

    Only inputs with a URL in ``flake.nix`` are asked; a ``follows`` has none
    and moves with what it follows. Each move is written and relocked
    on its own, so an input whose new release cannot be locked is restored
    without holding back the others.
    """
    old = declared_urls(root / "flake.nix")
    candidates = sorted(name for name in names if isinstance(old.get(name), str))
    if not candidates:
        return [], {}
    chosen, failed = resolve(root, overrides, candidates)
    moves = []
    for name in sorted(chosen):
        lockfile = root / LOCK
        locked = lockfile.read_text(encoding="utf-8")
        try:
            originals = write_back(
                root, name, old[name], chosen[name], overrides.get(name, Override()), write_flake
            )
        except (PolicyError, OSError) as error:
            failed[name] = str(error)
            continue
        try:
            apply([name], root)
        except FlakeUpdateError as error:
            restore({**originals, lockfile: locked})
            failed[name] = f"the new release does not lock: {error}"
            continue
        original = _original(lock, nodes[name])
        github = (original["owner"], original["repo"]) if original.get("type") == "github" else None
        moves.append(TagMove(name, _ref(old[name]), _ref(chosen[name]), github))
    return moves, failed
