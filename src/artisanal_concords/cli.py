"""``artisanal-check``: check SSSOM files and report every problem, exiting non-zero if there are any."""

import argparse
import sys

from artisanal_concords.checks import check_mapping_set, released
from artisanal_concords.sssom import read_sssom


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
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


if __name__ == "__main__":
    sys.exit(main())
