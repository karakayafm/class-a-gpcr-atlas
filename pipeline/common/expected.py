"""What a step should find, read from the record of the step before it.

The checks in this pipeline used to compare against counts typed into the code (1358 structures,
727 aggregation units, ...). Those numbers described one universe; once GPCRdb grew they would
fail for a correct build and could pass for a wrong one. A check now takes its expected value from
the artefact or freeze record upstream of it, so it asks "did this step keep what the last step
produced?" rather than "is this still the August universe?".

Counts that change because the science changed are compared in the refresh diff reports, not
pinned here.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def universe_pdb_ids() -> set[str]:
    """Every structure in the Phase 1 universe, resolved at RCSB or not."""
    return {s["pdb_id"] for s in _load("data/normalized/class_a_structure_universe.json")["structures"]}


def universe_count() -> int:
    return len(universe_pdb_ids())


def major_family_count() -> int:
    return _load("data/normalized/class_a_taxonomy.json")["counts"]["major_families"]


def freeze_counts(phase: int) -> dict:
    """The counts block of the Phase 1 or Phase 2 freeze record."""
    rel = {1: "data/freezes/phase_1/freeze.json", 2: "releases/phase2/freeze.json"}[phase]
    return _load(rel)["counts"]


def output_rows(phase: int, name: str) -> int:
    """Rows the Phase 3 or Phase 4 freeze recorded for one of its outputs."""
    return _load(f"releases/phase{phase}/OUTPUT_MANIFEST.json")["outputs"][name]["rows"]
