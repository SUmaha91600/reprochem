"""Deterministic conversion of supported method-card values into a PySCF job."""

import re

from pydantic import ValidationError

from .schema import KNOWN_BASIS, KNOWN_FUNCTIONALS, NOT_FOUND, JobSpec, MethodCard

_FUNCTIONALS = {item.lower(): item for item in KNOWN_FUNCTIONALS}
_BASES = {re.sub(r"[-\s]", "", item.lower()): item for item in KNOWN_BASIS}
DIELECTRIC = {"water": 78.4, "eau": 78.4, "acetonitrile": 35.7, "toluene": 2.38,
              "dmso": 46.7, "methanol": 32.6, "chloroform": 4.71}
_DISPERSION = {"d30": "D3ZERO", "d3zero": "D3ZERO", "gd3": "D3ZERO",
               "d3bj": "D3BJ", "gd3bj": "D3BJ", "bjd3": "D3BJ", "d4": "D4"}
_GAS_PHASE = {"none", "no solvation", "gas phase", "gas-phase", "in vacuo", "vacuum"}
_SPIN = {"singlet": 1, "doublet": 2, "triplet": 3, "quartet": 4, "quintet": 5}


def compile_spec(card: MethodCard, smiles: str) -> tuple[JobSpec | None, str]:
    required = ("functional", "basis", "charge", "multiplicity")
    missing = [field for field in required if not getattr(card, field).found]
    if card.task == NOT_FOUND:
        missing.append("task")
    if missing:
        return None, "required settings missing: " + ", ".join(missing)
    if card.task not in ("geometry_optimisation", "single_point"):
        return None, f"unsupported task: {card.task}"

    fields = (*required, "dispersion", "solvation")
    unverified = []
    for name in fields:
        item = getattr(card, name)
        if item.found and not (item.source == "user" and name in ("charge", "multiplicity")):
            if item.citation is None or item.citation.verified is not True:
                unverified.append(name)
    if card.task_citation is None or card.task_citation.verified is not True:
        unverified.append("task")
    if unverified:
        return None, "settings lack verified evidence: " + ", ".join(unverified)

    functional = card.functional.value.strip().lower().replace("ω", "w")
    basis = card.basis.value.strip().lower().replace("(d,p)", "**").replace("(d)", "*")
    basis = re.sub(r"[-\s]", "", basis)
    dispersion, solvent = card.dispersion.value.strip().lower(), card.solvation.value.strip().lower()

    solvent_name = None
    if solvent != "not_found" and solvent not in _GAS_PHASE:
        match = re.fullmatch(r"c-?pcm\s*(?:\(\s*([a-z]+)\s*\)|(?:(?:solvation\s+)?(?:in|with)\s+)?([a-z]+))", solvent)
        solvent_name = (match.group(1) or match.group(2)) if match else None
        if solvent_name not in DIELECTRIC:
            return None, f"unsupported solvation: {card.solvation.value}"

    if functional == "wb97x-d":
        return None, "unsupported functional in PySCF 2.14: wB97X-D"
    if functional not in _FUNCTIONALS:
        return None, f"unsupported functional: {card.functional.value}"
    if basis not in _BASES:
        return None, f"unsupported basis: {card.basis.value}"
    dispersion_key = re.sub(r"[()\s-]", "", dispersion)
    dispersion_model = _DISPERSION.get(dispersion_key)
    if dispersion_model is None and dispersion not in ("not_found", "none", "no dispersion"):
        return None, f"unsupported dispersion: {card.dispersion.value}"

    charge = card.charge.value.strip().lower()
    multiplicity = card.multiplicity.value.strip().lower()
    try:
        spec = JobSpec(molecule_smiles=smiles, task=card.task,
                       functional=_FUNCTIONALS[functional], basis=_BASES[basis],
                       charge=0 if charge == "neutral" else charge,
                       multiplicity=_SPIN.get(multiplicity, multiplicity),
                       dispersion=dispersion_model, solvent=solvent_name)
    except ValidationError as err:
        return None, f"invalid spec: {err.errors()[0]['msg']}"

    omissions = [name for name in ("dispersion", "solvation") if not getattr(card, name).found]
    note = "unreported settings omitted from this job: " + ", ".join(omissions) if omissions else "ok"
    return spec, note
