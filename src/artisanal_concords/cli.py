"""Command-line entry points. Each is a thin wrapper over a library function.

- ``artisanal-check FILE...``: check SSSOM files and report every problem, exiting non-zero if there are any.
- ``artisanal-status DIR...``: row counts for each curation directory.
- ``artisanal-release DIR [--version V]``: build a curation's release file from its accepted rows.
- ``artisanal-publish DIR CLONE``: copy a release into a local clone of its publish target and commit on a branch.
- ``artisanal-decide DIR SUBJECT OBJECT DECISION --comment WHY``: change the decision on one already-decided pair.
- ``artisanal-curate DIR --orcid ORCID``: run SSSOM Curator's web app on a curation, saving each decision as it's
  made (``curate.py``), with links going through the local resolver (``resolver.py``).
"""

import argparse
import sys

from artisanal_concords.checks import check_mapping_set, multi_partner_groups, released
from artisanal_concords.curation import publish, release, status
from artisanal_concords.resolver import DEFAULT_PORT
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
    from artisanal_concords.curate import APP_PORT, run

    parser = argparse.ArgumentParser(description="Run SSSOM Curator's web app on a curation, saving each decision.")
    parser.add_argument("directory")
    parser.add_argument("--orcid", required=True, help="your ORCID, recorded on every decision")
    parser.add_argument("--port", type=int, default=APP_PORT)
    parser.add_argument("--resolver-port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-open", action="store_true", help="don't open a browser tab")
    args = parser.parse_args(argv)
    try:
        run(args.directory, args.orcid, args.port, args.resolver_port, open_browser=not args.no_open)
    except KeyboardInterrupt:
        pass
    return 0


def decide_main(argv: list[str] | None = None) -> int:
    """``artisanal-decide``."""
    from artisanal_concords.curate import DECISIONS, set_decision

    parser = argparse.ArgumentParser(description="Change the decision on one already-decided pair.")
    parser.add_argument("directory")
    parser.add_argument("subject", help="subject CURIE as the decision files write it, e.g. foodon:03301441")
    parser.add_argument("object")
    parser.add_argument(
        "decision",
        choices=sorted(DECISIONS),
        help="exact, broad (subject broader than object), narrow (subject narrower), close, related or reject",
    )
    parser.add_argument("--comment", required=True, help="why the decision changed")
    args = parser.parse_args(argv)
    old = set_decision(args.directory, args.subject, args.object, args.decision, args.comment)
    print(f"{args.subject} -> {args.object}: {old} -> {args.decision}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
