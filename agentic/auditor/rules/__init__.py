"""Audit rules with verified sources: 5 general rules (G1-G5) and 3 metal rules (M1-M3)."""
from .engine import audit
from .metals import detect_metals

__all__ = ["audit", "detect_metals"]
