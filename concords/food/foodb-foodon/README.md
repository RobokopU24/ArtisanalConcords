# foodb-foodon: FooDB foods to FoodOn food classes

Exact matches from FooDB foods (`foodb.food:FOODnnnnn`, subject) to FoodOn food classes (object), curated by hand for
Babel's food pipeline. The general curation guideline is in [`../README.md`](../README.md); FoodOn decisions shared with
[`../foodon-umls/`](../foodon-umls/README.md) are explained there and only summarized here.

Not curated yet.

## Sources

- **FooDB** 2020-04-07 `Food.csv` (992 foods). FooDB's server refuses scripted downloads, so the CSV archive is
  downloaded by hand from <https://foodb.ca/downloads>. Despite its name, `foodb_2020_04_07_csv.tar.gz` is an
  uncompressed tar of about 30 CSVs; only `Food.csv` is read.
- **FoodMapr** output: the Protégé group's FooDB → FoodOn mapper, given to Babel by the SPOKE project
  (NCATSTranslator/Babel#533). Pinned to the Babel commit that added it (`FOODMAPR_URL` in
  `src/artisanal_concords/sources/foodb.py`).
- **FoodOn** release 2026-09-20, as for foodon-umls.

## How predictions are made

Three tools, merged into one row per pair. A row's `mapping_tool` names every tool that found it
(`FoodMapr+artisanal-lexical`), so agreement between tools is visible to the curator.

- **FoodMapr.** Automated, with known errors (it maps "Lemon verbena" to "lemon (raw)"), so it is one prediction tool
  and never a source of accepted rows. Its method isn't documented, so its rows are justified
  `semapv:UnspecifiedMatching`.
- **Name match.** The FooDB name and scientific name, matched against FoodOn labels and exact synonyms.
  Pairs that miss are tried again with the looser key described in foodon-umls's README (`artisanal-loose`), which
  reaches FoodOn's "X food product" classes ("Bluefish" → "bluefish food product"). It added 352 predictions after
  the first pass.
- **Taxon chaining.** FooDB's `ncbi_taxonomy_id`, followed to FoodOn food products that FoodOn ties to that taxon
  ("in taxon", "derives from"). A taxon with more than 3 such products ("apricot": raw, dried, jam, nectar, ...) can't
  say which one a FooDB food means, so its taxon-only candidates are dropped. It still raises the rank of candidates
  the other tools found (`MAX_TAXON_ONLY_CANDIDATES` in `src/artisanal_concords/food.py`).

## Decisions

The same FoodOn rules as foodon-umls apply:

- only classes under food product or food material are candidates;
- EFSA FoodEx2 and GS1 copies are excluded;
- only exact synonyms are read.

Restricting to food classes cut predictions from 1,622 to 1,189.

Open question for curation: FooDB foods are mostly named at the species level ("Kiwi", with a scientific name and a
taxon). Rule 4 of the guideline maps them to the FoodOn food product made from that species. Expect several partners
per FooDB food where FoodOn has a generic class and qualified variants; that is reported, not blocked, as in
foodon-umls.

## Working on it

```bash
uv run python concords/food/foodb-foodon/generate.py --food-csv /path/to/foodb_2020_04_07_csv/Food.csv
uv run artisanal-curate concords/food/foodb-foodon --orcid <your ORCID>
```
