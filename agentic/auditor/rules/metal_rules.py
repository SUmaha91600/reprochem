"""Metal rules: they run only when the metal detector finds a metal centre."""
from __future__ import annotations

from . import text_checks as T
from .context import AuditContext
from .general import Skip, finding
from .models import Finding

F_BLOCK = {"4f", "5f"}


def m1_spin_state_unstated(c: AuditContext) -> Finding | Skip | None:
    """M1: an open-shell 3d centre has close-lying spin states; the computed one must be stated."""
    if not c.metal.open_shell_3d:
        return Skip("no open-shell 3d metal")
    if not c.has_method():
        return Skip("no electronic-structure method or basis set in the card")
    if c.found("multiplicity"):
        return None
    said = T.spin_statement(c.body)
    if said:
        return None
    metals = ", ".join(c.metal.open_shell_3d)
    return finding("M1", "metal_spin_state_unstated", "high",
                   f"{metals}: several spin states are possible and none is stated.",
                   c.metal.evidence.get(c.metal.open_shell_3d[0], metals),
                   "State the spin state of each metal centre and how the ground state was chosen.")


def m2_heavy_metal_no_ecp(c: AuditContext) -> Finding | Skip | None:
    """M2: elements beyond Kr need an ECP or a scalar-relativistic Hamiltonian."""
    heavy = c.metal.heavy
    if not heavy:
        return Skip("no metal beyond Kr")
    if not c.has_method():
        return Skip("no electronic-structure method or basis set in the card")
    if T.ecp_or_relativistic(c.body):
        return None
    f_block = [e for e in heavy if c.metal.blocks and _block(e) in F_BLOCK]
    # def2 sets carry their ECPs for Z > 36 (Bursch et al. 2022), but that source covers
    # the d and p elements only: for lanthanides and actinides an explicit treatment is needed.
    if not f_block and (T.def2_basis(c.values.get("basis", "")) or T.def2_basis(c.body)):
        return None
    metals = ", ".join(heavy)
    return finding("M2", "heavy_metal_no_ecp_or_relativistic", "high",
                   f"{metals}: no effective core potential or relativistic Hamiltonian is reported.",
                   c.metal.evidence.get(heavy[0], metals),
                   "Use def2 basis sets with their ECPs, or a scalar-relativistic Hamiltonian (ZORA, DKH, X2C).")


def m3_spin_functional_sensitivity(c: AuditContext) -> Finding | Skip | None:
    """M3: spin-state energetics depend on exact exchange; one functional alone is a risk."""
    if not c.metal.open_shell_3d:
        return Skip("no open-shell 3d metal")
    if not c.found("functional") or not T.is_dft(c.values["functional"]):
        return Skip("no DFT functional in the card")
    if len(c.functionals_in_text) >= 2:
        return None
    return finding("M3", "spin_state_functional_sensitivity", "medium",
                   f"Only {c.values['functional']} is used: spin-state energies change with the share "
                   "of exact exchange.",
                   c.quote("functional"),
                   "Check the spin-state ordering with a second functional of different exact exchange "
                   "(e.g. a GGA and a hybrid).")


def _block(symbol: str) -> str:
    """The block of an element symbol (3d, 4d, 5d, 4f, 5f, 6p)."""
    from .metals import BLOCK_OF
    return BLOCK_OF[symbol]


METAL_RULES = [m1_spin_state_unstated, m2_heavy_metal_no_ecp, m3_spin_functional_sensitivity]
