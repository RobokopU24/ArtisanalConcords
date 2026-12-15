# foodon-umls: FoodOn food classes to UMLS food concepts

Exact matches from FoodOn food classes (subject) to UMLS concepts of semantic type T168 "Food" (object), curated by
hand for Babel's food pipeline. The general curation guideline is in [`../README.md`](../README.md); this page records
the decisions specific to this set and the evidence behind each, so they can be revisited without re-deriving them.

## Sources

- **FoodOn** release 2026-09-20, pinned to the GitHub commit that published it (FoodOn tagged no release for that
  version; see `curation.yaml`).
- **UMLS** 2026AA, read from a local Metathesaurus (`MRCONSO.RRF`, `MRSTY.RRF`), since UMLS is licensed.

## How predictions are made

`generate.py` matches every FoodOn label and exact synonym against every English, unsuppressed UMLS string of a T168
concept, after case-folding and collapsing whitespace. Pairs that miss are tried again with a looser key that also
ignores word order, plurals, punctuation and filler words such as "food product", "(substance)", "dietary" and "raw"
(`artisanal-loose` rows, ranked lower). The loose key came from a blind re-curation of this set by a separate agent,
which found good matches the exact key can't reach: "haddock food product" for "Haddock (substance)", "naan" for
"Naan bread", "fruit (fresh)" for "Fresh fruit". FoodOn has only an "X food product" class for most fish, shellfish
and dairy, so these matter. Adding it produced 717 new predictions after the first pass. A UMLS concept's MeSH and NCIt names are among its strings, so a
match through either counts. Each prediction's `confidence` is a ranking score, not a probability: food-product
classes and unambiguous matches come first. Pairs that already have a decision are never predicted again, so
`generate.py` can be re-run whenever a source changes.

## Decisions

### Only FoodOn food products and food materials

Candidates come only from FoodOn classes under
[`FOODON:00001002`](http://purl.obolibrary.org/obo/FOODON_00001002) "food product" or
[`FOODON:00002403`](http://purl.obolibrary.org/obo/FOODON_00002403) "food material".

Why: when foods are added to Babel, FoodOn's food hierarchy is what will define them, so FoodOn classes outside it
won't be in Babel's food identifier lists. A mapping to one of those classes would name an identifier no Babel ids
file covers.

FoodOn gives many non-food classes a food's name. [`FOODON:00001155`](http://purl.obolibrary.org/obo/FOODON_00001155)
"watermelon plant" has the exact synonym "watermelon", but it is a subclass of
[`NCBITaxon:3654`](http://purl.obolibrary.org/obo/NCBITaxon_3654) "Citrullus lanatus" and its cross-references all
point to taxonomy databases (USDA PLANTS, ITIS, GRIN, EOL). Only 14 of FoodOn's 1,549 "... plant" and "... tree"
classes are under food.

The rule is strict, and it has a cost: FoodOn files some real foods outside its food hierarchy, under "X material"
groups or plant and animal parts. "coconut" sits under "drupe fruit" and "coconut material", "catfish" under "catfish
material", "beef liver" under "beef organ" and "animal liver". Those aren't candidates. When the rule was adopted, 33
already-accepted rows were on such classes, and for 25 of them no food-branch class matched the same UMLS concept. We
kept the rule anyway, so that this set and Babel's food identifiers agree on what a FoodOn food is. The 33 rows were
moved to `negative.sssom.tsv`, each with a comment giving its original predicate.

One food can have several FoodOn classes in different places. "coriander seed" has four:

| Class | Under food? | Here |
| --- | --- | --- |
| [`FOODON:03000032`](http://purl.obolibrary.org/obo/FOODON_03000032) "coriander seed" | no (parent "seed") | not a candidate |
| [`FOODON:03000224`](http://purl.obolibrary.org/obo/FOODON_03000224) "coriander seed (whole or pieces)" | food product | candidate |
| [`FOODON:03541301`](http://purl.obolibrary.org/obo/FOODON_03541301) "13010 - coriander seed (efsa foodex2)" | food material | excluded (next section) |
| [`FOODON:03541300`](http://purl.obolibrary.org/obo/FOODON_03541300) "13000 - coriander seeds and similar- (efsa foodex2)" | food material | excluded |

### Agency product-list copies excluded

About 5,400 FoodOn classes copy another agency's product codes: EFSA FoodEx2 ("... (efsa foodex2)") and GS1 GPC
("... (gs1 gpc)"). They sit under food material, but they restate another vocabulary's codes rather than define
foods, and matching them would add a near-duplicate candidate for most foods. They are left out by label suffix
(`MIRROR_LABEL_SUFFIXES` in `src/artisanal_concords/sources/foodon.py`).

### Exact synonyms only

Matching reads `oboInOwl:hasExactSynonym`. It ignores `oboInOwl:hasSynonym`, which has no exact, broad or narrow scope,
though OLS displays those as "Exact Synonyms". There are 6,734 unscoped synonyms on classes this set loads, a possible
later source of lower-ranked candidates.

### Qualifiers

- **Qualifiers that keep the food the same food match**: "(raw)", "(whole or pieces)", "(fresh)", "(shell on)".
  "apricot (raw)" matches UMLS "Apricot" just as "apricot" does. This is applied whether or not FoodOn also has an
  unqualified class, because about 30% of FoodOn's qualified food classes have none ("date (fruit)", "kale (whole or
  pieces)"), so a rule that depended on one couldn't be applied consistently.
- **Qualifiers that make a different product match only when the UMLS side says so too**: "(dried)", "(ground)",
  "(canned)", "(frozen)", "(cooked)", and juice, oil, flour or powder. In practice juice and oil candidates almost always
  carry the word on both sides (20 of 20 juice rows, 30 of 31 oil rows when measured).

### Flavors and extracts dropped when one-sided

A prediction is dropped when "flavor" or "extract" appears on one side only. The FoodOn side counts its label and
exact synonyms, so "rum flavor" → "Rum Flavor" is kept. The cause is in UMLS: FDA product labels (UMLS source MTHSPL)
put a bare fruit name inside flavor concepts. [`UMLS:C1365537`](https://uts.nlm.nih.gov/uts/umls/concept/C1365537)
"Grape Flavor" has MTHSPL atoms "Grape" and "grape", so exact-name matching proposed it for the fruit. When the rule
was added, the 11 such rows already decided were all rejections, or one close match (vanilla bean → vanilla extract).
`generate.py` lists every dropped row on each run (`ONE_SIDED_WORDS` in `src/artisanal_concords/food.py`).

### Several partners allowed, and reported

A FoodOn class or UMLS concept may have more than one accepted partner. The qualifier rule produces this ("mango" and
"mango (whole or pieces)" both → "Mango fruit"), and UMLS has duplicates of its own: two papaya concepts
([`UMLS:C0936047`](https://uts.nlm.nih.gov/uts/umls/concept/C0936047),
[`UMLS:C4520781`](https://uts.nlm.nih.gov/uts/umls/concept/C4520781)), two salmon and two cocoa. 1:1 can't be
enforced on sources we don't control. Babel merges accepted rows transitively, though, so every such group is listed in
`release/foodon-umls.multi-partner.tsv`. That lets Babel see each merge it would make, and decide with its own
unique-prefix rules.

### Only exact matches reach Babel

The curation app's close, broad and narrow buttons record useful information in `positive.sssom.tsv`, but only
`skos:exactMatch` rows justified `semapv:ManualMappingCuration` are released. Broad and narrow rows follow SSSOM's direction ("A
skos:broadMatch B": B is broader); see the food README for how the app's reversed storage was corrected.

### UMLS names are committed

Rows carry each UMLS concept's preferred name, whatever source it comes from, as Babel's published compendia and Node
Normalization already do. An earlier version committed only names from unrestricted (level-0) sources. That left 279
of 1,124 rows without a name, and curating them meant opening every link.

### Prefixes

The working files use the prefixes SSSOM Curator writes (`foodon:`, `umls:`), and the release converts them to
Babel's (`FOODON:`, `UMLS:`) through `babel_prefixes` in `curation.yaml`.

## Working on it

```bash
uv run python concords/food/foodon-umls/generate.py --umls-meta /path/to/2026AA/META
uv run artisanal-curate concords/food/foodon-umls --orcid <your ORCID>
uv run artisanal-status concords/food/foodon-umls
uv run artisanal-release concords/food/foodon-umls
```

`artisanal-curate` saves every decision as it is made (about 0.04 s a click; see `src/artisanal_concords/curate.py`).
The app has no undo: fix a saved decision by editing the
decision files, then restart the app. Don't run `generate.py` while the app is running, because the app keeps its own
copy of the predictions and writes it back.
