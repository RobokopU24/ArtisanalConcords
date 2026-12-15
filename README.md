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

## How it works

Each curation is one pairwise mapping set in its own directory, grouped by domain: `concords/<domain>/<subject>-<object>/`
(e.g. [`concords/food/foodon-umls/`](concords/food/foodon-umls/)). A curation moves through four steps:

1. **Generate.** The curation's `generate.py` loads its sources at pinned versions and writes `predictions.sssom.tsv`.
   Prediction code differs per pair (shared pieces live in `src/`); every row records its `mapping_tool`, and
   predictions never include a pair that already has a decision, so re-running after a source update is safe.
2. **Curate.** `artisanal-curate` runs [SSSOM Curator](https://sssom-curator.readthedocs.io/)'s web app, which moves each prediction into
   `positive`, `negative` (with `predicate_modifier: Not`) or `unsure`, recording the curator's ORCID. Curation is
   committed in batches on a branch and merged by pull request.
3. **Release.** `artisanal-release` writes `release/<name>.sssom.tsv` from the accepted rows, only if every check
   passes (declared scope, curator recorded, well-formed CURIEs, no duplicate rows), and lists every identifier with more
   than one accepted partner in `release/<name>.multi-partner.tsv`. It drops prediction notes from comments,
   keeping only curators' own, and lists `curation.yaml`'s `creators` as the set's `creator_id`. Babel pins a tag of this repo.
4. **Publish.** `artisanal-publish` commits a release into a local clone of its target (a
   [mapping-commons](https://github.com/mapping-commons) repository), for a person to push and open a pull request.

Each curation directory holds `curation.yaml` (scope, sources, release and publish settings), `sssom-curator.json`
(SSSOM Curator's settings), `generate.py`, and the four working files. A domain's `README.md` holds the guideline its
curations follow.

## Code

- `src/artisanal_concords/sssom.py`: read and write SSSOM/TSV; output is sorted so re-runs diff cleanly, and the tests
  check that [sssom-py](https://github.com/mapping-commons/sssom-py) reads it.
- `checks.py`: the checks every release must pass, and `released()`, the rule for which rows Babel may use.
- `curation.py`: the curation directory: predictions that skip decided pairs, merging tools' candidates, status,
  release and publish.
- `candidates.py`: exact name-match candidates with each row's ambiguity in its `comment`.
- `sources/`: loaders shared across curations (FoodOn, UMLS, FooDB and FoodMapr).
- `food.py`: prediction logic for the food curations.
- `curate.py`: runs the curation app with a converter built from the curation's own prefixes, so saving after every
  click is fast (about 0.04 s a click instead of about 1 s with the whole Bioregistry).
- `resolver.py`: a local link resolver choosing a Bioregistry provider per prefix (FoodOn → OLS), since the curation
  app builds every link from one base URL.
- Commands: `artisanal-curate`, `artisanal-check`, `artisanal-status`, `artisanal-release`, `artisanal-publish`.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run artisanal-status concords/*/*/
```

## Ground rules

- Only rows a person has reviewed are released for Babel to use. Lexical or predicted candidates may live here, but are kept separate and marked with their `mapping_justification`.
- Released rows name an `author_id` or `reviewer_id` (an ORCID), so a wrong mapping can be traced and fixed here.
- Released rows need not be 1:1: sources have genuine duplicates, so it can't be enforced. Every identifier with more
  than one accepted partner is reported beside the release, since Babel merges transitively.
- A column that is not a standard SSSOM slot must be declared in the metadata's `extension_definitions`, and must not reuse a standard slot's name: sssom-py drops a row whose value doesn't fit the standard slot, with only a log warning.
- UMLS is licensed and read from a local copy. Rows carry CUIs and each concept's UMLS preferred name, as Babel's
  published compendia already do.
- Working files use the prefixes SSSOM Curator writes (Bioregistry's, e.g. `foodon:`, `umls:`); a release converts
  them to Babel's (`FOODON:`, `UMLS:`) through `babel_prefixes` in `curation.yaml`.
- Each set states its scope (which prefixes, and for shared vocabularies like UMLS and MeSH, which part of them), since Babel, not this repo, decides which pipeline owns an identifier.
