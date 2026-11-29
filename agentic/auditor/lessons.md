# ReproChem Auditor lessons (skill file)

The Auditor reads this file at the start of each request. "Tool lessons" and
"Reading lessons" go into the agent prompt. "To review" does not: a person must
move each line to "Reading lessons" or delete it.
The lessons marked [seed] were written by hand from the sources of the rules.

## Tool lessons

- Call extract_card once per report, then audit_protocol. A second extract_card on the same report returns the same card. [seed]
- For a metal finding, call search_protocols with metal set to the element symbol of the finding, and exclude nothing else. [seed]
- If a search returns no passage about the finding, rewrite the query with protocol words (functional, basis set, ECP, dispersion) before searching again. [seed]
- run_check only checks that a protocol is valid and converges on a small model system such as water (SMILES O); it does not reproduce the report. [seed]

## Reading lessons

- def2 basis sets carry their own effective core potentials beyond Kr (Bursch et al. 2022), so def2 on a 4d or 5d metal is not a missing ECP. [seed]
- wB97X-D and B97-D are fitted with their own dispersion term: adding D3 counts it twice. [seed]
- A card value marked as a warning (for example a basis set given as the dispersion) is an extraction error, not a protocol error: say so. [seed]

## To review

