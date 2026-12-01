# Food curations

Mapping sets that let Babel build food cliques. Each subdirectory is one pairwise curation:

| Curation | Subject → object | Status |
| --- | --- | --- |
| [`foodon-umls/`](foodon-umls/) | FoodOn class → UMLS concept of semantic type T168 (Food) | curating |
| [`foodb-foodon/`](foodb-foodon/) | FooDB food → FoodOn class | 1,622 predictions (924 of 992 FooDB foods) |

Background: FoodOn has no cross-references to anything Babel ingests, and FooDB foods only reach FoodOn through an
automated, error-prone mapping ([NCATSTranslator/Babel#524](https://github.com/NCATSTranslator/Babel/issues/524),
[#1302](https://github.com/NCATSTranslator/Babel/issues/1302)).

## Curation guideline

These rules apply to every food curation. A row is accepted only when the two terms name the same thing, because Babel
merges accepted rows into one clique.

1. **Map to the food, not the organism or the part.** FoodOn often has several classes for one common name:
   [`FOODON:03411529`](http://purl.obolibrary.org/obo/FOODON_03411529) "apricot tree" (organism),
   [`FOODON:00003476`](http://purl.obolibrary.org/obo/FOODON_00003476) "apricot" (food product) and
   [`FOODON:03301701`](http://purl.obolibrary.org/obo/FOODON_03301701) "apricot (raw)". A food concept maps to the
   generic food-product class, here "apricot". Reject the organism and the plant or animal part.
2. **Map to the generic product, not a preparation state**, unless the other side names that state too. "Apricot"
   maps to "apricot", not "apricot (raw)" or "apricot (dried)"; "dried apricot" maps to "apricot (dried)".
3. **One partner each way.** Accepted rows must be 1:1 (the release fails otherwise). If two FoodOn classes both
   fit, accept the more generic and reject the other; if neither is clearly right, mark the row unsure.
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

`artisanal-curate` runs SSSOM Curator's web app with its links going through a local resolver, so FoodOn terms
open in OLS rather than Ontobee (whose XSLT pages browsers no longer render).

Commit curation in batches on a branch and open a pull request; CI runs the checks on every curation.

Only the app's thumbs-up (`skos:exactMatch`) reaches Babel. Its close, broad and narrow buttons record useful
information but are left out of the release, since Babel merges only equivalences.

Predictions are ranked by `confidence`, which is a ranking score, not a probability: FoodOn food-product classes,
unambiguous matches and agreement between tools rank highest (`artisanal_concords.food`). Each row's `comment` says
how many candidates its subject and object have and which FoodOn branch the class is in.
