import contextlib
import io
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import compile_pyscf, pipeline
from app.retrieval import Chunk
from app.schema import Citation, Field_, JobSpec, MethodCard, NOT_FOUND
from app.tracing import observe, trace_request


class ProtocolValidationTest(unittest.TestCase):
    def setUp(self):
        self.quote = "The geometry is optimised at B3LYP/def2-TZVP with SMD solvation in water."
        self.citation = Citation(chunk_id="test#1", quote=self.quote, verified=True)
        self.card = MethodCard(
            paper_id="test", task="geometry_optimisation", task_citation=self.citation,
            functional=Field_(value="B3LYP", citation=self.citation),
            basis=Field_(value="def2-TZVP", citation=self.citation),
            dispersion=Field_(value=NOT_FOUND), solvation=Field_(value="SMD", citation=self.citation),
            charge=Field_(value="0", source="user"), multiplicity=Field_(value="1", source="user"),
            software=Field_(value=NOT_FOUND),
        )

    def test_cited_chunk_and_exact_setting(self):
        hits = [(Chunk(id="test#1", text=self.quote, meta={}), 1.0),
                (Chunk(id="test#2", text="This second passage is unrelated.", meta={}), 1.0)]
        extracted = {"quote": self.quote, "value": "B3LYP"}
        self.assertTrue(pipeline.parse_field({**extracted, "chunk_id": "test#1"}, hits, 0).citation.verified)
        self.assertFalse(pipeline.parse_field({**extracted, "chunk_id": "test#2"}, hits, 0).citation.verified)
        self.assertFalse(pipeline.citation_verified("6-31G", "Used the 6-31G** basis set.",
                                                   "Used the 6-31G** basis set."))

    def test_smd_never_becomes_cpcm(self):
        with trace_request(2) as trace:
            spec, reason = pipeline.compile_spec(self.card, "O")
        self.assertIsNone(spec)
        self.assertIn("unsupported solvation", reason)
        self.assertEqual(trace.summary()["model_calls"], 0)

    def test_solvation_correction_keeps_original_cited_wording(self):
        self.assertEqual(pipeline.literal_solvation("SMD(water)", self.quote), "SMD solvation in water")
        self.assertEqual(pipeline.literal_solvation("SMD(methanol)", self.quote), "SMD(methanol)")

    def test_task_can_be_supported_in_another_field(self):
        text = "Les structures ont été optimisées avec Gaussian 16."
        card = self.card.model_copy(update={
            "task": NOT_FOUND, "task_citation": None, "functional": Field_(value="B3LYP"),
            "basis": Field_(value="def2-TZVP"), "solvation": Field_(value=NOT_FOUND),
            "software": Field_(value="Gaussian 16", citation=self.citation.model_copy(update={"quote": text})),
        })
        card = pipeline._with_task_evidence(card)
        self.assertEqual(card.task, "geometry_optimisation")
        self.assertEqual(card.task_citation.quote, text)

    def test_supported_settings_compile_without_model(self):
        cite = self.citation.model_copy(update={"quote": "The geometry is optimised at B3LYP/def2-TZVP."})
        card = self.card.model_copy(update={"solvation": Field_(value=NOT_FOUND), "task_citation": cite,
                                           "functional": Field_(value="B3LYP", citation=cite),
                                           "basis": Field_(value="def2-TZVP", citation=cite)})
        spec, note = pipeline.compile_spec(card, "O")
        self.assertIsNotNone(spec)
        self.assertEqual((spec.task, spec.functional, spec.basis, spec.charge, spec.multiplicity),
                         ("geometry_optimisation", "B3LYP", "def2-TZVP", 0, 1))
        self.assertIn("solvation", note)
        wrong_citation = self.citation.model_copy(update={"verified": False})
        card.basis = Field_(value=card.basis.value, citation=wrong_citation)
        spec, note = pipeline.compile_spec(card, "O")
        self.assertIsNone(spec)
        self.assertIn("basis", note)

    def test_geometry_result_is_evaluated_after_optimisation(self):
        spec = JobSpec(molecule_smiles="O", task="geometry_optimisation", functional="B3LYP",
                       basis="def2-TZVP", charge=0, multiplicity=1, dispersion="D3BJ")

        def geometry(offset):
            return SimpleNamespace(spin=0, atom_coords=lambda **_: SimpleNamespace(tolist=lambda: [[offset, 0, 0]]))

        initial, final = geometry(0), geometry(1)
        calls = []

        def mean_field(mol):
            mf = SimpleNamespace(mol=mol, converged=True)
            mf.kernel = lambda: -1 if mol is final else -0.5
            calls.append(mf)
            return mf

        modules = {"pyscf": SimpleNamespace(gto=SimpleNamespace(M=lambda **_: initial),
                                            dft=SimpleNamespace(RKS=mean_field)),
                   "pyscf.geomopt.geometric_solver": SimpleNamespace(kernel=lambda mf, **_: (False, final))}
        stdout = io.StringIO()
        with patch.dict(sys.modules, modules), patch.object(compile_pyscf, "smiles_to_xyz", return_value="O 0 0 0"):
            with contextlib.redirect_stdout(stdout):
                exec(compile_pyscf.render(spec), {})
        result = json.loads(stdout.getvalue().removeprefix("REPROCHEM_RESULT "))
        self.assertEqual([call.mol for call in calls], [initial, final])
        self.assertEqual([call.disp for call in calls], ["d3bj", "d3bj"])
        self.assertEqual(result["energy_hartree"], -1)
        self.assertEqual(result["geometry_angstrom"], [[1, 0, 0]])
        self.assertFalse(result["geometry_converged"])

    def test_unknown_tokens_are_not_counted_as_zero(self):
        with trace_request(1) as trace:
            with observe("one", "generation") as observation:
                observation.usage(10, 3)
            with observe("two", "generation"):
                pass
        self.assertEqual(trace.summary()["model_calls_with_token_counts"], 1)
        self.assertIsNone(trace.summary()["total_tokens"])


if __name__ == "__main__":
    unittest.main()
