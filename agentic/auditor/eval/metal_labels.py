"""Hand labels for the metal detector, written once and kept in metal_labels.csv.

How they were made (29 Nov 2026, Sutharsan Mahadevan with Claude): a lexical scan
ranked the 120 corpus papers; all 120 titles were then read, and every paper with
a metal signal in its title or its scan was checked in its text. A paper is
POSITIVE when it reports a calculation on a system that contains a d-block metal,
a lanthanide, an actinide or a heavy p-block metal (Tl, Pb, Bi, Po).

    uv run python agentic/auditor/eval/metal_labels.py     # rewrites metal_labels.csv
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).with_name("metal_labels.csv")

POSITIVE = {  # paper_id: (kind, metals, what was checked)
    "2305.07227": ("molecular", "Fe Mo", "dimeric model of nitrogenase Fe-S clusters"),
    "2311.01704": ("molecular", "Ru Fe", "Ru(II) polypyridyl complexes, 3MLCT and 3MC states"),
    "2111.04169": ("molecular", "Ir", "phosphorescent Ir(III) complexes"),
    "2510.09532": ("molecular", "Sc-Zn", "22 3d transition-metal complexes, AFQMC benchmark"),
    "2201.06514": ("molecular", "Fe", "Fe(PDI) catalyst studied as the realistic case"),
    "2504.05542": ("molecular", "U", "linear and bent uranyl complexes"),
    "2208.13570": ("molecular", "Po", "[Po(H2O)n]4+ and [PoCln]4-n complexes"),
    "2609.21678": ("cluster", "Pd Pt Ag Au", "noble-metal-doped B12N12 nanocages"),
    "2207.04987": ("cluster", "Ti", "TiO2 nanoclusters (gold-set paper)"),
    "2609.38518": ("cluster", "Cr", "MIL-101(Cr) secondary building unit"),
    "2609.17385": ("molecular", "3d", "spin densities, test set includes transition-metal complexes"),
    "2206.01993": ("cluster", "Cu", "Cu4 cluster example in the KSSOLV 2.0 software paper"),
    "2604.26428": ("periodic", "Ti", "ethylbenzene on rutile TiO2(110) surface"),
    "2610.02905": ("periodic", "W", "boron and lithium on tungsten surfaces"),
    "2609.39060": ("periodic", "Ni", "Ni-containing CH3 adsorption structures, catalyst screening"),
    "2610.02592": ("periodic", "Fe", "single-atom Fe-N4 centres in graphene, published data"),
    "2610.01624": ("atoms", "all", "isolated atoms of all 118 elements, Dirac-Hartree-Fock"),
    # Added after the first error analysis (29 Nov): the detector flagged them, the text confirms
    # a computed metal system, so the first label was wrong.
    "2610.01954": ("molecular", "Ru", "active spaces of the ruthenium complex TLD-1411"),
    "2610.09268": ("atoms", "Yb", "molecular dynamics of a single trapped Yb+ ion in a Rb bath"),
    "2610.02916": ("periodic", "Cd", "Bethe-Salpeter excitations of CdSe"),
    "2207.09028": ("periodic", "Zn Cd", "band gaps of ZnS, ZnSe, CdS, CdSe solids"),
}
NEGATIVE_NOTES = {  # negatives worth a note, because a scan would call them positive
    "2110.03421": "main-group metals only (Li, Na, K, Be, Mg, Ca, Al): out of scope",
    "2610.03462": "transition-metal complexes cited as motivation, no calculation on one",
    "2607.21465": "biography of A. D. Becke",
    "1804.05673": "'U' counts are not uranium",
    "2006.04742": "'W' counts are the W4 benchmark",
    "2411.10893": "iodine, no metal",
    "2610.09685": "water on graphene and hBN, metals only in references",
    "2311.01604": "copper complexes only in the introduction and references",
    "2610.09389": "ZnO is an experimental substrate, not a computed system",
    "2610.02242": "PdCl2 appears in reaction conditions of an LLM benchmark, nothing computed",
}


def main() -> None:
    """Write one row per corpus paper: paper_id, label, kind, metals, note."""
    with open(ROOT / "data/corpus_manifest.csv", encoding="utf-8") as fh:
        ids = [r["paper_id"] for r in csv.DictReader(fh)]
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["paper_id", "label", "kind", "metals", "note"])
        for pid in ids:
            if pid in POSITIVE:
                kind, metals, note = POSITIVE[pid]
                w.writerow([pid, 1, kind, metals, note])
            else:
                w.writerow([pid, 0, "none", "", NEGATIVE_NOTES.get(pid, "")])
    print(f"{OUT.name}: {len(ids)} papers, {len(POSITIVE)} positive")


if __name__ == "__main__":
    main()
