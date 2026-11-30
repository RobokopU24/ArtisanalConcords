"""Command-line entry points. Each is a thin wrapper over a library function.

- ``artisanal-check FILE...``: check SSSOM files and report every problem, exiting non-zero if there are any.
- ``artisanal-status DIR...``: row counts for each curation directory.
- ``artisanal-release DIR [--version V]``: build a curation's release file from its accepted rows.
- ``artisanal-publish DIR CLONE``: copy a release into a local clone of its publish target and commit on a branch.
"""

import argparse
import sys

from artisanal_concords.checks import check_mapping_set, released
from artisanal_concords.curation import publish, release, status
from artisanal_concords.sssom import read_sssom


def main(argv: list[str] | None = None) -> int:
    """``artisanal-check``."""
    parser = argparse.ArgumentParser(description="Check SSSOM files and report every problem.")
    parser.add_argument("files", nargs="+", help="SSSOM/TSV files to check")
    parser.add_argument("--subject-prefix", action="append", help="allowed subject prefix (repeatable)")
    parser.add_argument("--object-prefix", action="append", help="allowed object prefix (repeatable)")
    args = parser.parse_args(argv)

    failed = False
    for path in args.files:
        metadata, mappings = read_sssom(path)
        problems = check_mapping_set(metadata, mappings, args.subject_prefix, args.object_prefix)
        print(f"{path}: {len(mappings)} rows, {len(released(mappings))} released, {len(problems)} problem(s)")
        for problem in problems:
            print(f"  {problem}")
        failed = failed or bool(problems)
    return 1 if failed else 0


def status_main(argv: list[str] | None = None) -> int:
    """``artisanal-status``."""
    parser = argparse.ArgumentParser(description="Row counts for curation directories.")
    parser.add_argument("directories", nargs="+")
    args = parser.parse_args(argv)
    for directory in args.directories:
        counts = status(directory)
        print(f"{directory}: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 0


def release_main(argv: list[str] | None = None) -> int:
    """``artisanal-release``."""
    parser = argparse.ArgumentParser(description="Build a curation's release file from its accepted rows.")
    parser.add_argument("directory")
    parser.add_argument("--version", help="mapping_set_version (default: today's date)")
    args = parser.parse_args(argv)
    print(release(args.directory, args.version))
    return 0


def publish_main(argv: list[str] | None = None) -> int:
    """``artisanal-publish``."""
    parser = argparse.ArgumentParser(description="Commit a release into a local clone of its publish target.")
    parser.add_argument("directory")
    parser.add_argument("clone", help="local clone of the publish target repository")
    args = parser.parse_args(argv)
    branch = publish(args.directory, args.clone)
    print(f"committed on {branch} in {args.clone}; push it and open a pull request there")
    return 0


if __name__ == "__main__":
    sys.exit(main())
