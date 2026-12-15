# Food curations

Mapping sets that let Babel build food cliques. Each subdirectory is one pairwise curation, with a README recording its
decisions:

| Curation | Subject → object | Status |
| --- | --- | --- |
| [`foodon-umls/`](foodon-umls/README.md) | FoodOn class → UMLS concept of semantic type T168 (Food) | done: exact and loose-match predictions curated |
| [`foodb-foodon/`](foodb-foodon/README.md) | FooDB food → FoodOn class | done: exact and loose-match predictions curated |

Background: FoodOn has no cross-references to anything Babel ingests, and FooDB foods only reach FoodOn through an
automated, error-prone mapping ([NCATSTranslator/Babel#524](https://github.com/NCATSTranslator/Babel/issues/524),
[#1302](https://github.com/NCATSTranslator/Babel/issues/1302)).

## Curation guideline

These rules apply to every food curation. A row is accepted only when the two terms name the same thing, because Babel
merges accepted rows into one clique. More than one accepted partner for a term is fine (rule 2 produces it, and sources
have duplicates of their own); each such group is listed in the release's `multi-partner.tsv` for Babel to see.

1. **Map to the food, not the organism or the part.** FoodOn often has several classes for one common name:
   [`FOODON:03411529`](http://purl.obolibrary.org/obo/FOODON_03411529) "apricot tree" (organism, exact synonym
   "apricot"), [`FOODON:00003476`](http://purl.obolibrary.org/obo/FOODON_00003476) "apricot" (food product) and
   [`FOODON:03301701`](http://purl.obolibrary.org/obo/FOODON_03301701) "apricot (raw)". Predictions only offer FoodOn
   classes under "food product" or "food material", so organisms and parts that FoodOn doesn't classify as food never
   appear; reject a food-branch class that still names a part rather than the food.
2. **Qualifiers that keep the food the same food match.** "(raw)", "(whole or pieces)", "(fresh)", "(shell on)" and
   the like describe the food as bought or eaten, so "apricot (raw)" matches UMLS "Apricot" exactly, and so does
   "apricot". Apply this the same way whether or not FoodOn also has an unqualified class: about 30% of FoodOn's
   qualified food classes have none ("date (fruit)", "kale (whole or pieces)"), and a rule that depended on it
   couldn't be applied consistently.
3. **Qualifiers that make a different product only match when the other side says so too.** "(dried)", "(ground)",
   "(canned)", "(frozen)", "(cooked)", juice, oil, flour, powder: "dried apricot" matches "apricot (dried)"; plain
   "Apricot" does not. The same goes for flavors and extracts on either side: UMLS "Grape Flavor" is not "grape (raw)",
   even though FDA product labels put a bare "Grape" atom in that concept.
4. **Species-level FooDB foods** ("Kiwi", with a scientific name) map to the FoodOn food product made from that
   species, following rule 1.
5. **Branded and prepared products** (enteral formulas, dishes) only match a FoodOn class that names that product.
   Most have none, and that is fine: they stay single-identifier cliques in Babel.
6. **When unsure, mark unsure** and add a comment; don't accept to clear the queue.

## Working on a curation

```bash
uv sync
uv run python concords/food/foodon-umls/generate.py --umls-meta /path/to/META   # refresh predictions
uv run artisanal-curate concords/food/foodon-umls --orcid <your ORCID>            # curate
uv run artisanal-status concords/food/*/                                         # progress
uv run artisanal-release concords/food/foodon-umls                               # build the release file
```

`artisanal-curate` runs SSSOM Curator's web app, saving each decision as you make it, with links going through a
local resolver so FoodOn terms open in OLS rather than Ontobee (whose XSLT pages browsers no longer render). The app
has no undo; fix a saved decision by editing the decision files.

Commit curation in batches on a branch and open a pull request; CI runs the checks on every curation.

Only the app's thumbs-up (`skos:exactMatch`) reaches Babel. Its close, broad and narrow buttons record useful
information but are left out of the release, since Babel merges only equivalences.

The broad and narrow buttons mean what their labels say ("<source> is broader than <object>"). SSSOM Curator itself
stores each as the opposite predicate, since in SSSOM "A skos:broadMatch B" says B is broader; `artisanal-curate`
corrects this (`SWAPPED_MARKS` in `src/artisanal_concords/curate.py`), and `artisanal-decide broad` likewise means the
subject is broader and stores `skos:narrowMatch`. The 326 broad and narrow decisions made before the fix were swapped
on 2026-12-15; each says so in its comment.

Predictions are ranked by `confidence`, which is a ranking score, not a probability: FoodOn food-product classes,
unambiguous matches and agreement between tools rank highest (`artisanal_concords.food`). Each row's `comment` says
how many candidates its subject and object have and which FoodOn branch the class is in.
