"""Unit tests of the audit rules, on small hand-written documents (no model, no network).

    uv run --with pytest pytest agentic/auditor/tests -q
"""
from __future__ import annotations

from app.schema import NOT_FOUND, Citation, Field_, MethodCard

from agentic.auditor.rules import audit, detect_metals
from agentic.auditor.rules.plausibility import implausible
from agentic.auditor.rules.sources import sources


def card(**values: str) -> MethodCard:
    """A card where every field not given is NOT_FOUND; given fields get a dummy citation."""
    fields = {}
    for name in ("functional", "basis", "dispersion", "solvation", "charge", "multiplicity", "software"):
        v = values.get(name, NOT_FOUND)
        cit = Citation(chunk_id="t#0", quote=f"the {name} used was {v} here") if v != NOT_FOUND else None
        fields[name] = Field_(value=v, citation=cit)
    return MethodCard(paper_id="test", task="geometry_optimisation", **fields)


ORGANIC = "We optimised benzene with B3LYP and the def2-TZVP basis set."
RU = ("The [Ru(bpy)3]2+ complex and other Ru(II) complexes were optimised. "
      "Each Ru complex is low spin. ") * 2


def rules_fired(c: MethodCard, text: str) -> set[str]:
    """Rule ids of the findings for one card and text."""
    return {f.rule for f in audit(c, text).findings}


def test_every_rule_has_a_verified_source():
    assert set(sources()) >= {"G1", "G2", "G3", "G4", "G5", "M1", "M2", "M3"}


def test_missing_charge_and_multiplicity_fire_on_organic_paper():
    fired = rules_fired(card(functional="B3LYP", basis="def2-TZVP", dispersion="D3(BJ)"), ORGANIC)
    assert {"G1", "G2"} <= fired and not fired & {"M1", "M2", "M3"}


def test_no_dispersion_fires_only_without_any_dispersion_mention():
    assert "G3" in rules_fired(card(functional="B3LYP", basis="def2-TZVP", charge="0", multiplicity="1"), ORGANIC)
    text = ORGANIC + " Grimme D3 dispersion correction was added."
    assert "G3" not in rules_fired(card(functional="B3LYP", basis="def2-TZVP", charge="0", multiplicity="1"), text)


def test_point_group_d3_is_not_a_dispersion_correction():
    text = ORGANIC + " The minimum has D3 symmetry."
    assert "G3" in rules_fired(card(functional="B3LYP", basis="def2-TZVP", charge="0", multiplicity="1"), text)


def test_minimal_basis_is_high_severity():
    res = audit(card(functional="B3LYP", basis="STO-3G", dispersion="D3", charge="0", multiplicity="1"), ORGANIC)
    assert [f.severity for f in res.findings if f.rule == "G4"] == ["high"]


def test_double_counting_with_wb97xd():
    assert "G5" in rules_fired(card(functional="wB97X-D", basis="def2-TZVP", dispersion="D3(BJ)",
                                    charge="0", multiplicity="1"), ORGANIC)


def test_heavy_metal_without_ecp_fires_and_def2_passes():
    base = dict(functional="B3LYP", dispersion="D3", charge="2", multiplicity="1")
    assert "M2" in rules_fired(card(basis="6-31G*", **base), RU)
    assert "M2" not in rules_fired(card(basis="def2-SVP", **base), RU)
    assert "M2" not in rules_fired(card(basis="6-31G*", **base), RU + " LANL2DZ was used for Ru.")


def test_metal_detector_ignores_units_and_idioms():
    text = "The W4 benchmark is the gold standard. U is the energy. Section VI. " * 3
    assert not detect_metals(text).has_metal
    assert detect_metals(RU).has_metal and "Ru" in detect_metals(RU).elements


def test_open_shell_3d_needs_a_stated_spin_state():
    fe = "The Fe(II) complex and the Fe(III) complex were computed. The Fe centre binds O2. " * 2
    assert "M1" in rules_fired(card(functional="B3LYP", basis="def2-TZVP", dispersion="D3", charge="0"), fe)
    assert "M1" not in rules_fired(card(functional="B3LYP", basis="def2-TZVP", dispersion="D3", charge="0"),
                                   fe + " The quintet state is the ground state.")


def test_implausible_values_become_card_warnings():
    assert implausible("dispersion", "LANL2DZ") and implausible("basis", "PySCF")
    assert not implausible("basis", "6-311++G(d,p)") and not implausible("dispersion", "D3(BJ)")
    res = audit(card(functional="B3LYP", basis="PySCF", charge="0", multiplicity="1"), ORGANIC)
    assert res.card_warnings and "G4" in res.rules_skipped
