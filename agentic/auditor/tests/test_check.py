import pytest
from agentic.auditor.check import normalise

@pytest.mark.parametrize(
    "functional, dispersion, expected",
    [
        ("CAM-B3LYP-D3BJ", None, ("CAM-B3LYP", "d3bj")),
        ("B3LYP", "D3(BJ)", ("B3LYP", "d3bj")),
        ("B3LYP", "GD3", ("B3LYP", "d3zero")),
        ("PBE0-D4", None, ("PBE0", "d4")),
        ("wB97X-D", None, ("wB97X-D", None)),
    ],
)
def test_normalise(functional, dispersion, expected):
    assert normalise(functional, dispersion) == expected
