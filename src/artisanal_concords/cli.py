"""Command-line entry points. Each is a thin wrapper over a library function.

- ``artisanal-check FILE...``: check SSSOM files and report every problem, exiting non-zero if there are any.
- ``artisanal-status DIR...``: row counts for each curation directory.
- ``artisanal-release DIR [--version V]``: build a curation's release file from its accepted rows.
- ``artisanal-publish DIR CLONE``: copy a release into a local clone of its publish target and commit on a branch.
- ``artisanal-curate DIR --orcid ORCID``: run SSSOM Curator's web app on a curation, saving every decision as it's
  made, with links going through the local resolver (``resolver.py``) so each prefix opens a readable page.
"""

import argparse
import subprocess
import sys

from artisanal_concords.checks import check_mapping_set, multi_partner_groups, released
from artisanal_concords.curation import publish, release, status
from artisanal_concords.resolver import DEFAULT_PORT, start_resolver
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
        groups = multi_partner_groups(mappings)
        print(
            f"{path}: {len(mappings)} rows, {len(released(mappings))} released, {len(problems)} problem(s), "
            f"{len(groups)} identifier(s) with several partners (not blocking)"
        )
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


def curate_main(argv: list[str] | None = None) -> int:
    """``artisanal-curate``."""
    parser = argparse.ArgumentParser(description="Run SSSOM Curator's web app on a curation, with per-prefix links.")
    parser.add_argument("directory")
    parser.add_argument("--orcid", required=True, help="your ORCID, recorded on every decision")
    parser.add_argument("--resolver-port", type=int, default=DEFAULT_PORT)
    args, app_args = parser.parse_known_args(argv)
    server = start_resolver(args.resolver_port)
    host, port = server.server_address[:2]
    command = [sys.executable, "-m", "sssom_curator", "-p", args.directory, "web", "--orcid", args.orcid]
    # Save every decision as it's made: the app otherwise holds decisions in memory until Save, and quitting without
    # saving silently loses them (36 were lost that way and had to be replayed from its request log).
    command += ["--resolver-base", f"http://{host}:{port}", "--eager-persist", *app_args]
    try:
        return subprocess.run(command).returncode
    except KeyboardInterrupt:
        return 0
    finally:
        server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
