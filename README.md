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

## Layout (planned)

- `concords/<name>/`: one directory per mapping set (e.g. `food/` for FoodOn, FooDB and UMLS), holding the SSSOM file, the scripts that generated its candidates, and a README saying what it covers and who reviewed it.
- `src/`: shared code — reading and writing SSSOM, generating lexical candidates, and checks that every set must pass (well-formed CURIEs, 1:1 mappings, reviewed `skos:exactMatch` rows only).

## Ground rules

- Only rows a person has reviewed are released for Babel to use. Lexical or predicted candidates may live here, but are kept separate and marked with their `mapping_justification`.
- Each set states its scope (which prefixes, and for shared vocabularies like UMLS and MeSH, which part of them), since Babel, not this repo, decides which pipeline owns an identifier.
