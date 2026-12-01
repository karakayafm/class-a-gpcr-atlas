#!/usr/bin/env python3
"""Compare row files of a refreshed phase with an earlier run, record by record and field by field.

For each file the report separates what a refresh is expected to add (records of structures new
to the universe) from what it changed on structures that were already there, because the second
part is what a reviewer has to read row by row.

    python3 pipeline/refresh/diff_rows.py --before <dir> --phase 2 [--out reports/refresh]

<dir> holds a data/ tree from the earlier run. Writes phase<N>_rows_diff.md and, per file,
phase<N>_<file>_changes.csv with one row per changed field of a structure present in both.
Volatile provenance is ignored, as in the content hashes.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from common.canonical import strip_volatile, canonical_dumps   # noqa: E402

# file -> key fields. A record's structure is its pdb_id field.
FILES = {
    2: {"data/intermediate/structures.normalized.jsonl": ("pdb_id",),
        "data/intermediate/receptor_instances.jsonl": ("receptor_instance_id",),
        "data/intermediate/entity_inventory.jsonl": ("entity_inventory_id",),
        "data/intermediate/ligand_candidates.jsonl": ("ligand_entity_id",),
        "data/intermediate/structure_ligand_observations.jsonl": ("structure_ligand_id",),
        "data/intermediate/source_conflicts.jsonl": ("conflict_id",),
        "data/intermediate/manual_review_queue.jsonl": ("review_id",)},
    3: {"data/intermediate/phase3/contact_eligibility.jsonl": ("structure_ligand_id",),
        "data/intermediate/phase3/observation_coordinate_context.jsonl": ("structure_ligand_id",),
        "data/intermediate/phase3/receptor_instance_chain_crosswalk.jsonl": ("receptor_instance_id",),
        "data/intermediate/phase3/site_class_review.jsonl": ("pdb_id", "ligand_entity_id"),
        "data/intermediate/phase3/review_resolutions.jsonl": ("review_id",),
        "data/contacts/observation_contact_summary.jsonl": ("structure_ligand_id",)},
    4: {"data/intermediate/phase4/canonical_review_universe.jsonl": ("review_item_id",),
        "data/intermediate/phase4/evidence_adjudications.jsonl": ("review_item_id",),
        "data/intermediate/phase4/aggregation_units.jsonl": ("aggregation_unit_id",),
        "data/intermediate/phase4/structural_state_normalization.jsonl": ("pdb_id",),
        "data/intermediate/phase4/motif_residues.jsonl": ("motif_residue_id",)},
}


def rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8") as fh:
        return [strip_volatile(json.loads(l)) for l in fh if l.strip()]


def pdb_of(r: dict) -> str | None:
    if r.get("pdb_id"):
        return r["pdb_id"]
    for k in ("structure_ligand_id", "receptor_instance_id", "review_item_id", "ligand_entity_id",
              "entity_inventory_id", "review_id"):
        v = str(r.get(k) or "")
        head = v.split(":", 2)[1] if v.startswith(("LIG:", "REG:", "RI:")) else v[:4]
        if len(head) == 4 and head[0].isdigit():
            return head
    return None


def key_of(r: dict, fields: tuple[str, ...]) -> str:
    return canonical_dumps([r.get(f) for f in fields])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--phase", type=int, required=True, choices=sorted(FILES))
    ap.add_argument("--out", type=Path, default=ROOT / "reports/refresh")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    before_pdbs = {r["pdb_id"] for r in rows(args.before / "data/intermediate/structures.normalized.jsonl")}
    after_pdbs = {r["pdb_id"] for r in rows(ROOT / "data/intermediate/structures.normalized.jsonl")}

    md = [f"# Phase {args.phase} refresh: rows that changed", "",
          f"Before: `{args.before}`. Structures in the earlier universe: {len(before_pdbs)}. "
          "Records of structures new to the universe are counted, not listed; records of "
          "structures present in both are listed field by field in the CSV files.", ""]
    summary = {}
    for rel, key in FILES[args.phase].items():
        a = {key_of(r, key): r for r in rows(args.before / rel)}
        b = {key_of(r, key): r for r in rows(ROOT / rel)}
        old_struct = lambda r: pdb_of(r) in before_pdbs
        added = [k for k in b.keys() - a.keys()]
        added_new = sum(1 for k in added if not old_struct(b[k]))
        added_old = [k for k in added if old_struct(b[k])]
        removed = [k for k in a.keys() - b.keys()]
        removed_dropped = [k for k in removed if pdb_of(a[k]) not in after_pdbs]
        fields, changes = Counter(), []
        for k in sorted(a.keys() & b.keys()):
            x, y = a[k], b[k]
            for f in sorted(set(x) | set(y)):
                if x.get(f) != y.get(f):
                    fields[f] += 1
                    changes.append({"key": k, "pdb_id": pdb_of(y), "field": f,
                                    "before": canonical_dumps(x.get(f)), "after": canonical_dumps(y.get(f))})
        for k in added_old:
            changes.append({"key": k, "pdb_id": pdb_of(b[k]), "field": "(record added)",
                            "before": "", "after": canonical_dumps(b[k])})
        for k in removed:
            changes.append({"key": k, "pdb_id": pdb_of(a[k]), "field": "(record removed)",
                            "before": canonical_dumps(a[k]), "after": ""})
        name = Path(rel).name.split(".")[0]
        with (args.out / f"phase{args.phase}_{name}_changes.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["key", "pdb_id", "field", "before", "after"])
            w.writeheader()
            w.writerows(changes)
        changed_records = len({c["key"] for c in changes if not c["field"].startswith("(")})
        summary[name] = {"before": len(a), "after": len(b), "added_new_structures": added_new,
                         "added_existing_structures": len(added_old), "removed": len(removed),
                         "changed_records": changed_records}
        md += [f"## `{rel}`", "",
               f"{len(a)} -> {len(b)} records. Added for new structures: {added_new}. "
               f"Added on structures already present: {len(added_old)}. Removed: {len(removed)} "
               f"({len(removed_dropped)} of them on structures that left the universe). "
               f"Records present in both with a changed field: {changed_records}.", ""]
        if fields:
            md += ["| field | records |", "|---|---:|"] + [f"| `{f}` | {n} |" for f, n in fields.most_common(25)]
            if len(fields) > 25:
                md.append(f"| ... {len(fields) - 25} more fields | |")
            md.append("")
    (args.out / f"phase{args.phase}_rows_diff.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
