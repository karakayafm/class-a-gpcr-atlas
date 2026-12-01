#!/usr/bin/env python3
"""Fixture for the geometry port: for every receptor instance Phase 4 measured, the residues at the
metric positions with the atoms motifs.py read (heavy atoms, water excluded, model 1, every altloc),
next to the values motifs.py wrote. The node test (geometry_vs_pipeline.test.mjs) recomputes them
with app/js/viewer/geometry.js and requires the same numbers.

    python3 tests/phase5/local_superpose/build_geometry_fixture.py OUT.json [--limit N]
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "pipeline"))
from phase3.mmcif import read, atoms   # noqa: E402  the reader motifs.py uses


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    cfg = json.loads((ROOT / "config/phase4/motif_geometry_metrics.json").read_text(encoding="utf-8"))
    wanted = {p for m in cfg["distance_metrics"] for p in m["generic_positions"]}
    metrics = collections.defaultdict(dict)
    for line in (ROOT / "data/intermediate/phase4/motif_metrics.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        if r["metric_type"] == "distance":
            metrics[r["receptor_instance_id"]][r["metric_name"]] = {
                "primary": r["primary_value_angstrom"], "fallback": r["fallback_min_heavy_atom_angstrom"],
                "used": r["value_used"]}
    where = collections.defaultdict(dict)
    for line in (ROOT / "data/intermediate/phase4/motif_residues.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        if r["generic_position"] in wanted and r.get("auth_seq_id") is not None:
            where[r["receptor_instance_id"]][r["generic_position"]] = (
                r["auth_asym_id"], str(r["auth_seq_id"]), r.get("insertion_code") or "", r["residue_identity"])
    # Positions a metric names that are not motif positions (6x34) have no motif_residues row; motifs.py
    # reads them from the Phase 3 residue mapping, and so does this.
    core = json.loads((ROOT / "config/phase4/motifs.core.json").read_text(encoding="utf-8"))
    geometry_only = wanted - set(core["all_positions"])
    def norm_gn(g):
        if not g or "x" not in str(g): return g
        left, right = str(g).split("x", 1)
        return left.split(".")[0] + "x" + right
    for line in (ROOT / "data/intermediate/phase3/receptor_residue_mapping.jsonl").open(encoding="utf-8"):
        m = json.loads(line)
        g = norm_gn(m.get("display_generic_number"))
        if g in geometry_only and m["receptor_instance_id"] in metrics:
            where[m["receptor_instance_id"]].setdefault(g, (
                m["auth_asym_id"], str(m["auth_seq_id"]), m.get("insertion_code") or "", m.get("residue_name")))
    out, by_pdb = [], collections.defaultdict(list)
    for rid in sorted(metrics):
        by_pdb[rid.split(":")[0]].append(rid)
    for pdb in sorted(by_pdb)[: args.limit]:
        cif = ROOT / "data/cache/coordinates" / f"{pdb}.cif.gz"
        A = atoms(read(cif, {"_atom_site"})["_atom_site"])
        first = sorted({a["model"] for a in A})[0]
        res = collections.defaultdict(list)
        for a in A:
            if a["model"] == first:
                res[(a["auth_asym"], a["auth_seq"], a["ins"])].append(
                    {"name": a["atom_id"], "x": a["x"], "y": a["y"], "z": a["z"]})
        for rid in by_pdb[pdb]:
            residues = {}
            for pos, (ch, seq, ins, name) in where[rid].items():
                residues[pos] = {"resname": name, "atoms": res.get((ch, seq, ins), [])}
            out.append({"receptor_instance_id": rid, "residues": residues, "expected": metrics[rid]})
    args.out.write_text(json.dumps(out), encoding="utf-8")
    print(f"{len(out)} receptor instances -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
