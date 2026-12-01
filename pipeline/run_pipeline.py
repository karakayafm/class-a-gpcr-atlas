#!/usr/bin/env python3
"""Run the data pipeline in order, phase by phase, stopping at the first failure.

The order was only ever written down for Phase 1 (in its freeze record) and Phase 5 (in
build_phase5.py); the rest lived in the phase reports of the original workspace. It is here so a
rebuild runs the same steps in the same order every time:

    python3 pipeline/run_pipeline.py                 # Phases 1-4 and enrichment, then 5 and 6
    python3 pipeline/run_pipeline.py --from 3 --to 4
    python3 pipeline/run_pipeline.py --refresh       # re-fetch GPCRdb, RCSB and the other sources

Each phase ends with its test suite and its freeze, because the next phase's checks read their
expected values from that freeze (pipeline/common/expected.py). Without --refresh every source is
read from data/cache and nothing is fetched that is already there.

A full rebuild is this run, then the overlays, then Phase 5 again:

    python3 pipeline/run_pipeline.py
    python3 pipeline/overlays/build_lipid_overlay.py --web data/web
    python3 pipeline/overlays/build_transducer_overlay.py --web data/web
    python3 pipeline/overlays/build_receptor_copies.py --web data/web
    python3 pipeline/run_pipeline.py --from 5 --to 5

The overlays query RCSB on every run, so they stay outside this offline sequence; Phase 6
(the review gate) reads Phase 5's payloads, and the second Phase 5 places what both wrote into the
site.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (phase, script, takes --refresh)
STEPS = [
    (1, "pipeline/taxonomy/build_taxonomy.py", True),
    (1, "pipeline/universe/build_structure_universe.py", True),
    (1, "pipeline/inventory/build_component_inventory.py", True),
    (1, "pipeline/families/extract_family.py --family 001_006", False),
    (1, "tests/run_tests.py", False),
    (1, "pipeline/freeze_phase_1.py", False),
    (2, "pipeline/phase2/fetch_entities.py", True),
    (2, "pipeline/phase2/normalize.py", False),
    (2, "pipeline/phase2/build_pilots.py", False),
    (2, "tests/phase2/run_tests.py", False),
    (2, "pipeline/phase2/freeze_phase_2.py", False),
    (3, "pipeline/phase3/fetch_coordinates.py", True),
    (3, "pipeline/phase3/reconcile.py", False),
    (3, "pipeline/phase3/fetch_generic_numbers.py", True),
    (3, "pipeline/phase3/map_and_contact.py", False),
    (3, "pipeline/phase3/reviews_and_pilots.py", False),
    (3, "curation/retinal_isomers/measure_retinal.py", False),
    (3, "tests/phase3/run_tests.py", False),
    (3, "pipeline/phase3/freeze_phase_3.py", False),
    (4, "pipeline/phase4/review_and_remediate.py", False),
    (4, "pipeline/phase4/audits.py", False),
    (4, "pipeline/phase4/motifs.py", False),
    (4, "pipeline/phase4/aggregate.py", False),
    (4, "pipeline/phase4/motif_summaries.py", False),
    (4, "tests/phase4/run_tests.py", False),
    (4, "pipeline/phase4/freeze_phase_4.py", False),
    # Enrichment reads the Phase 4 freeze; ligand chemistry comes before affinity, which matches
    # against it.
    (4, "pipeline/enrichment/classify_transducers.py", False),
    (4, "pipeline/enrichment/build_pathway_evidence.py", False),
    (4, "pipeline/enrichment/fetch_chemical_xrefs.py", True),
    (4, "pipeline/enrichment/build_structure_references.py", False),
    (4, "pipeline/enrichment/build_pocket_detail.py", False),
    (4, "pipeline/enrichment/build_panel_statistics.py", False),
    (4, "pipeline/enrichment/audit_ligand_chemistry.py", False),
    (4, "pipeline/enrichment/build_ligand_chemistry.py", False),
    (4, "pipeline/enrichment/build_ligand_fingerprints.py", False),
    (4, "pipeline/enrichment/fetch_binding_affinity.py", True),
    (4, "pipeline/enrichment/audit_superseded_structures.py", True),
    (5, "pipeline/phase5/build_phase5.py", False),
    (6, "pipeline/phase6a/build_curation.py", False),
    (6, "pipeline/phase6a/build_gold_subset.py", False),
    (6, "pipeline/phase6a/build_review_gate_overlay.py", False),
    (6, "pipeline/phase6a/build_validation_disclosure.py", False),
    (6, "pipeline/phase6a/build_overlay_payloads.py", False),
    (6, "pipeline/phase6a/validate_policy_conformance.py", False),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from", dest="first", type=int, default=1)
    ap.add_argument("--to", dest="last", type=int, default=6)
    ap.add_argument("--refresh", action="store_true",
                    help="pass --refresh to every fetcher that accepts it")
    args = ap.parse_args()
    for phase, step, refreshable in STEPS:
        if not args.first <= phase <= args.last:
            continue
        cmd = [sys.executable, *step.split()]
        cmd[1] = str(ROOT / cmd[1])
        if args.refresh and refreshable:
            cmd.append("--refresh")
        print(f"\n=== phase {phase}: {step}{' --refresh' if args.refresh and refreshable else ''} ===",
              flush=True)
        if subprocess.run(cmd, cwd=str(ROOT)).returncode != 0:
            print(f"FAILED at phase {phase}: {step}", file=sys.stderr)
            return 1
    print(f"\nPhases {args.first}-{args.last} complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
