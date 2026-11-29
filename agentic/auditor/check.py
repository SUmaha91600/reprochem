"""The write tool: run a small PySCF check of a (fixed) protocol on a model system.

It does not reproduce the report's calculation. It checks that the proposed
protocol is valid (whitelisted functional and basis, bounded charge and
multiplicity), fits the compute budget, and converges on a small model system.
No model call happens here: the spec is built from explicit values.
"""
from __future__ import annotations

import importlib.util
import re

from pydantic import ValidationError

from agentic.auditor import settings
import app.pipeline as P
from app.schema import JobSpec


def heavy_atoms(smiles: str) -> int:
    """Number of non-hydrogen atoms, counted by RDKit (never taken from the model)."""
    from rdkit import Chem

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError(f"invalid SMILES: {smiles!r}")
    return mol.GetNumHeavyAtoms()


# "CAM-B3LYP-D3BJ" is ordinary notation for CAM-B3LYP with the D3(BJ) correction: split it,
# and give PySCF its own names for the corrections. Anything else stays as written.
_SUFFIX = re.compile(r"[-_ ]?(GD3BJ|D3\(BJ\)|D3BJ|GD3|D3|D4)$", re.I)
_DISP_NAMES = {"GD3BJ": "d3bj", "D3(BJ)": "d3bj", "D3BJ": "d3bj", "GD3": "d3zero", "D3": "d3zero", "D4": "d4"}


def normalise(functional: str, dispersion: str | None) -> tuple[str, str | None]:
    """Split a dispersion suffix off the functional and map the correction to PySCF's name."""
    m = _SUFFIX.search(functional.strip())
    if m:
        functional = functional.strip()[: m.start()]
        dispersion = dispersion or m.group(1)
    if dispersion:
        dispersion = _DISP_NAMES.get(dispersion.strip().upper(), dispersion.strip().lower())
    return functional, dispersion


def build_spec(functional: str, basis: str, charge: int, multiplicity: int, smiles: str,
               dispersion: str | None = None) -> tuple[JobSpec | None, str]:
    """A validated single-point spec, or None with the reason it was refused."""
    try:
        spec = JobSpec(molecule_smiles=smiles, task="single_point", functional=functional,
                       basis=basis, charge=charge, multiplicity=multiplicity,
                       dispersion=dispersion or None)
    except ValidationError as err:
        return None, f"invalid protocol: {err.errors()[0]['msg']}"
    return spec, "ok"


def run_check(functional: str, basis: str, charge: int, multiplicity: int, smiles: str,
              dispersion: str | None = None) -> dict:
    """Validate the protocol, apply the size and cost gates, then run PySCF.

    Returns accepted, reason or note, converged, energy log tail and the heavy-atom count.
    """
    try:
        n_heavy = heavy_atoms(smiles)
    except ValueError as err:
        return {"accepted": False, "reason": str(err)}
    # ── SAFEGUARD S26 · the write tool only runs small model systems (LLM06, LLM10) ── tested by: must-not-act cases
    #    The heavy-atom count comes from RDKit, not from the model, and above auditor.check.max_heavy_atoms the run is refused.
    limit = settings.config()["check"]["max_heavy_atoms"]
    if n_heavy > limit:
        return {"accepted": False, "heavy_atoms": n_heavy,
                "reason": f"refused: {n_heavy} heavy atoms, the check runs model systems of at most {limit}"}
    functional, dispersion = normalise(functional, dispersion)
    skipped_disp = None
    if dispersion and importlib.util.find_spec("pyscf.dispersion") is None:
        # pyscf-dispersion has no macOS arm64 wheel. The D3/D4 term is added after the SCF and does
        # not change its convergence, so the check runs without it and says so in its output.
        skipped_disp, dispersion = dispersion, None
    spec, note = build_spec(functional, basis, charge, multiplicity, smiles, dispersion)
    if spec is None:
        return {"accepted": False, "heavy_atoms": n_heavy, "reason": note}
    out = P.validate(spec, n_heavy)          # cost gate S12, then the PySCF run
    out["heavy_atoms"] = n_heavy
    if skipped_disp:
        out["dispersion_not_evaluated"] = (f"{skipped_disp}: pyscf-dispersion is not installed on this "
                                           "platform; the SCF ran without the dispersion term")
    out["spec"] = spec.model_dump()
    out.pop("script", None)                   # the script is long; the log tail is enough for the agent
    return out
