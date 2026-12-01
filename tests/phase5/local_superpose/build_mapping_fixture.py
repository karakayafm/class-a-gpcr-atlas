#!/usr/bin/env python3
"""Fixture for the sequence-mapping validation: every atlas structure's receptor chain as an uploaded
structure would present it (residues in chain order with a CA, auth numbering, insertion code,
residue name), next to the atlas's own structure-derived rows for the same chain.

The node test (mapping_vs_atlas.test.mjs) maps each chain by sequence onto its receptor's GPCRdb
reference and reports, structure by structure, where the two methods disagree. Written to a temporary
file, not to the repository: it is regenerated from the coordinate cache on every run.

    python3 tests/phase5/local_superpose/build_mapping_fixture.py OUT.json [--web data/web] [--limit N]
"""
from __future__ import annotations

import argparse
import collections
import gzip
import json
import shlex
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def atom_site_rows(path: Path):
    """The _atom_site loop of an mmCIF file as dicts; enough of a reader for ATOM/HETATM records."""
    cols, rows, in_loop = [], [], False
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("_atom_site."):
                cols.append(line.strip().split(".", 1)[1]); in_loop = True; continue
            if in_loop and cols and (line.startswith("ATOM") or line.startswith("HETATM")):
                parts = shlex.split(line) if '"' in line or "'" in line else line.split()
                rows.append(dict(zip(cols, parts)))
            elif in_loop and rows and (line.startswith("#") or line.startswith("loop_")):
                break
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--web", type=Path, default=ROOT / "data/web")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    metas = sorted((args.web / "structures").glob("*/viewer_meta.json"))
    out = []
    for meta_path in metas[: args.limit]:
        pdb = meta_path.parent.name
        table = args.web / "overlay/structures" / pdb / "receptor_residues.json"
        cif = ROOT / "data/cache/coordinates" / f"{pdb}.cif.gz"
        if not table.is_file() or not cif.is_file():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        rows = json.loads(table.read_text(encoding="utf-8"))["residues"]
        chains = collections.Counter(r["c"] for r in rows)
        chain = chains.most_common(1)[0][0]
        seen, residues = set(), []
        for a in atom_site_rows(cif):
            if a.get("pdbx_PDB_model_num", "1") != "1" or a.get("auth_asym_id") != chain:
                continue
            if a.get("label_atom_id", "").strip('"') != "CA" or a.get("type_symbol") not in ("C", None):
                continue
            ins = a.get("pdbx_PDB_ins_code", "?")
            ins = "" if ins in ("?", ".") else ins
            key = (a["auth_seq_id"], ins)
            if key in seen:            # altlocs: first occurrence, as NGL and the viewer do
                continue
            seen.add(key)
            residues.append({"chain": chain, "resno": int(a["auth_seq_id"]), "inscode": ins,
                             "resname": a["auth_comp_id"]})
        out.append({"pdb_id": pdb, "receptor": meta.get("receptor_entry_name"), "chain": chain,
                    "residues": residues, "atlas_rows": [r for r in rows if r["c"] == chain]})
    args.out.write_text(json.dumps(out), encoding="utf-8")
    print(f"{len(out)} structures -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
