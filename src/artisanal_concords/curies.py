"""CURIE well-formedness, using the same rule Babel's build enforces.

Babel's ``write_compendium()`` fails the build on any CURIE that ``src/util.py:curie_format_problem()`` rejects, so a
concord released from here must pass the same check. Keep this in step with Babel's copy.
"""

import re

# Characters no identifier scheme in Babel allows: whitespace, "|" (a list separator; NCIt's multi-accession mappings
# once became UniProtKB:P0DP24|P0DP23|P0DP25, NCATSTranslator/Babel#1109) and control characters.
MALFORMED_CURIE_CHARS_RE = re.compile(r"[\s|\x00-\x1f\x7f]")


def curie_format_problem(curie: str) -> str | None:
    """Return why ``curie`` is not a well-formed CURIE, or None if it is.

    Checks for a prefix, a local ID and characters that no prefix allows, not whether the local ID fits its prefix's
    pattern.
    """
    prefix, sep, local_id = curie.partition(":")
    if not sep or not prefix or not local_id:
        return "missing prefix or local ID"
    if m := MALFORMED_CURIE_CHARS_RE.search(curie):
        return f"contains {m.group()!r}"
    return None


def prefix_of(curie: str) -> str:
    """Return the prefix of ``curie`` (the text before the first colon)."""
    return curie.partition(":")[0]
