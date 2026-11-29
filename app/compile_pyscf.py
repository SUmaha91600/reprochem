"""JobSpec -> runnable PySCF script, then a runnability test.

The project's main metric is computed here: does the generated script run to
convergence on a reduced version of the system?
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from .job_spec import DIELECTRIC
from .schema import JobSpec

TEMPLATE = '''\
import json
import math
from pyscf import gto, dft
{opt_import}

def mean_field(mol):
    mf = dft.RKS(mol) if mol.spin == 0 else dft.UKS(mol)
    mf.xc = {xc!r}
{settings}
    mf.conv_tol = {conv_tol}
    mf.max_cycle = {max_cycle}
    return mf

mol = gto.M(
    atom={atom!r},
    basis={basis!r},
    charge={charge},
    spin={spin},
    verbose=0,
)
geom_converged = None
{optimise}
mf = mean_field(mol)
energy = float(mf.kernel())
print("REPROCHEM_RESULT", json.dumps({{
    "scf_converged": bool(mf.converged),
    "geometry_converged": geom_converged,
    "geometry_angstrom": mol.atom_coords(unit="Angstrom").tolist(),
    "energy_hartree": energy if math.isfinite(energy) else None,
}}))
'''


def smiles_to_xyz(smiles: str) -> str:
    """Starting geometry. Uses RDKit if available, otherwise the error propagates."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    parsed = Chem.MolFromSmiles(smiles)
    if parsed is None or not parsed.GetNumAtoms():
        raise ValueError("invalid or empty SMILES")
    mol = Chem.AddHs(parsed)
    if AllChem.EmbedMolecule(mol, randomSeed=0xC0FFEE) < 0:
        raise ValueError("could not generate a starting geometry")
    AllChem.MMFFOptimizeMolecule(mol)
    conf = mol.GetConformer()
    lines = []
    for atom in mol.GetAtoms():
        p = conf.GetAtomPosition(atom.GetIdx())
        lines.append(f"{atom.GetSymbol()} {p.x:.6f} {p.y:.6f} {p.z:.6f}")
    return "; ".join(lines)


# ── SAFEGUARD S11 · values enter the script as quoted strings (LLM05) ── tested by: C1
#    Every value is inserted with repr(): code inside a value stays an inert string (checked with ast in security_eval.py).
def render(spec: JobSpec, conv_tol: float = 1e-8, max_cycle: int = 60) -> str:
    settings = []
    if spec.dispersion:
        settings.append(f"mf.disp = {spec.dispersion.lower()!r}")
    if spec.solvent:
        dielectric = DIELECTRIC.get(spec.solvent.lower())
        if dielectric is None:
            raise ValueError(f"unsupported solvent: {spec.solvent}")
        settings.extend(("mf = mf.PCM()", "mf.with_solvent.method = 'C-PCM'",
                         f"mf.with_solvent.eps = {dielectric}"))
    optimise = ""
    opt_import = ""
    if spec.task == "geometry_optimisation":
        opt_import = "from pyscf.geomopt.geometric_solver import kernel as optimize_geometry"
        optimise = "geom_converged, mol = optimize_geometry(mean_field(mol), maxsteps=50)"
    return TEMPLATE.format(
        atom=smiles_to_xyz(spec.molecule_smiles),
        basis=spec.basis,
        charge=spec.charge,
        spin=spec.multiplicity - 1,
        xc=spec.functional,
        settings=textwrap.indent("\n".join(settings), "    "),
        conv_tol=conv_tol,
        max_cycle=max_cycle,
        optimise=optimise,
        opt_import=opt_import,
    )


def runs(script: str, timeout: int = 300) -> tuple[dict | None, str]:
    """Read the structured engine result and clean up temporary files."""
    with tempfile.TemporaryDirectory(prefix="reprochem-") as directory:
        path = Path(directory) / "job.py"
        path.write_text(script, encoding="utf-8")
        try:
            proc = subprocess.run([sys.executable, "-I", str(path)], capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=timeout, cwd=directory)
        except subprocess.TimeoutExpired:
            return None, "timeout"
    log = (proc.stdout + proc.stderr)[-800:]
    if proc.returncode == 0:
        for line in reversed(proc.stdout.splitlines()):
            if line.startswith("REPROCHEM_RESULT "):
                try:
                    return json.loads(line.removeprefix("REPROCHEM_RESULT ")), log
                except json.JSONDecodeError:
                    return None, "invalid JSON result from PySCF"
    return None, log
