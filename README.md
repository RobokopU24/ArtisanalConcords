# ArtisanalConcords

> **Tatiana Tasserly:** Every single piece I curate is bespoke.  
> **Fletch:** Ooh. Bespoke. I love that word. What does it mean again?  
> **Tatiana Tasserly:** Bespoke?  
> **Fletch:** Bespoke.  
> **Tatiana Tasserly:** Uh, it's when an object bespeaks. It… Be-talks. It... No, wait. It be-teaches us something about ourselves.  
> **Fletch:** Wow. Thank you. Yeah. I think I have my pull quote.  
>
> — *Confess, Fletch* (2022)

Hand-curated identifier mappings ("concords") for [Babel](https://github.com/NCATSTranslator/Babel), published as [SSSOM](https://mapping-commons.github.io/sssom/).

Some vocabularies Babel would like to include have no usable cross-references to anything Babel already has, so the only way to integrate them is curation. This repo is where that curation happens: candidate mappings are generated, reviewed by a person, and the reviewed rows are released as SSSOM that a Babel build pulls at a pinned version. See [NCATSTranslator/Babel#1302](https://github.com/NCATSTranslator/Babel/issues/1302) for the design discussion.

## Layout

- `concords/<name>/`: one directory per mapping set (e.g. `food/` for FoodOn, FooDB and UMLS), holding the SSSOM file, the scripts that generated its candidates, and a README saying what it covers and who reviewed it. None yet.
- `src/artisanal_concords/`: shared code.
  - `sssom.py`: read and write SSSOM/TSV (`read_sssom()`, `write_sssom()`). Output is sorted so re-runs diff cleanly; the tests check that [sssom-py](https://github.com/mapping-commons/sssom-py) reads it.
  - `checks.py`: the checks every set must pass, and `released()`, the rule for which rows Babel may use.
  - `candidates.py`: exact name-match candidates for review, with each row's ambiguity in its `comment`.
  - `curies.py`: Babel's CURIE well-formedness rule.
- `artisanal-check FILE...`: run every check on SSSOM files and exit non-zero on any problem. CI runs it on every file under `concords/`.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run artisanal-check concords/<name>/<name>.sssom.tsv --subject-prefix UMLS --object-prefix FOODON
```

## Ground rules

- Only rows a person has reviewed are released for Babel to use. Lexical or predicted candidates may live here, but are kept separate and marked with their `mapping_justification`.
- Released rows are 1:1 and name an `author_id` or `reviewer_id` (an ORCID), so a wrong mapping can be traced and fixed here.
- A column that is not a standard SSSOM slot must be declared in the metadata's `extension_definitions`, and must not reuse a standard slot's name: sssom-py drops a row whose value doesn't fit the standard slot, with only a log warning.
- Each set states its scope (which prefixes, and for shared vocabularies like UMLS and MeSH, which part of them), since Babel, not this repo, decides which pipeline owns an identifier.
