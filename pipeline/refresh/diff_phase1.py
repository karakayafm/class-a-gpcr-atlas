#!/usr/bin/env python3
"""Compare a refreshed Phase 1 universe and taxonomy with an earlier one, field by field.

A refresh replaces every GPCRdb and RCSB record, not only adds new ones, so the report covers
three things a reviewer has to see before the refresh goes further:

- structures added to and dropped from the universe;
- every field of every structure present in both that changed, with the old and new value
  (the GPCRdb record inside each structure is compared key by key, ligands and transducers too);
- the taxonomy: major and receptor families added, dropped, renamed or renumbered, and receptors
  that moved family.

    python3 pipeline/refresh/diff_phase1.py --before <dir with data/normalized> [--out reports/refresh]

Writes phase1_diff.md (the summary), phase1_field_changes.csv (one row per changed field) and
phase1_ligand_changes.csv (GPCRdb's ligand annotation per structure, read through
common/gpcrdb_vocab.py so that a vocabulary rewrite does not hide or fake a change of meaning).
Volatile provenance (retrieval times, cache paths) is ignored, as in the content hashes.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from common.canonical import strip_volatile, canonical_dumps   # noqa: E402
from common.gpcrdb_vocab import ligand_annotations, is_apo     # noqa: E402

UNIVERSE = "data/normalized/class_a_structure_universe.json"
TAXONOMY = "data/normalized/class_a_taxonomy.json"


def load(base: Path, rel: str):
    return json.loads((base / rel).read_text(encoding="utf-8"))


def flat(value, prefix=""):
    """Flatten nested dicts to dotted keys; lists stay whole so a reordering reads as one change."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            out.update(flat(v, f"{prefix}.{k}" if prefix else k))
        return out
    return {prefix: value}


def show(v) -> str:
    return "" if v is None else canonical_dumps(v) if isinstance(v, (dict, list)) else str(v)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "reports/refresh")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    old = {s["pdb_id"]: strip_volatile(s) for s in load(args.before, UNIVERSE)["structures"]}
    new = {s["pdb_id"]: strip_volatile(s) for s in load(ROOT, UNIVERSE)["structures"]}
    added, dropped = sorted(new.keys() - old.keys()), sorted(old.keys() - new.keys())

    rows, per_field, per_pdb = [], Counter(), defaultdict(list)
    for pdb in sorted(old.keys() & new.keys()):
        a, b = flat(old[pdb]), flat(new[pdb])
        for key in sorted(a.keys() | b.keys()):
            if a.get(key) != b.get(key):
                rows.append({"pdb_id": pdb, "field": key, "before": show(a.get(key)),
                             "after": show(b.get(key))})
                per_field[key] += 1
                per_pdb[pdb].append(key)
    with (args.out / "phase1_field_changes.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["pdb_id", "field", "before", "after"])
        w.writeheader()
        w.writerows(rows)

    ot, nt = load(args.before, TAXONOMY), load(ROOT, TAXONOMY)
    def nodes(t, level):
        return {n["source_id"]: n["name"] for n in t["nodes"] if n["level"] == level}
    def receptors(t):
        return {r["receptor_entry_name"]: r for r in t["receptors"]}
    tax_lines = []
    for level in ("major_family", "receptor_family"):
        a, b = nodes(ot, level), nodes(nt, level)
        for sid in sorted(a.keys() | b.keys()):
            if sid not in b:
                tax_lines.append(f"| {level} | {sid} | {a[sid]} | (dropped) |")
            elif sid not in a:
                tax_lines.append(f"| {level} | {sid} | (new) | {b[sid]} |")
            elif a[sid] != b[sid]:
                tax_lines.append(f"| {level} | {sid} | {a[sid]} | {b[sid]} |")
    orc, nrc = receptors(ot), receptors(nt)
    moved = Counter()
    moved_examples = defaultdict(list)
    for name in orc.keys() & nrc.keys():
        before = (orc[name]["major_family_source_id"], orc[name]["receptor_family_source_id"])
        after = (nrc[name]["major_family_source_id"], nrc[name]["receptor_family_source_id"])
        if before != after:
            moved[(before[0], after[0])] += 1
            moved_examples[(before[0], after[0])].append(name)
    rec_added, rec_dropped = sorted(nrc.keys() - orc.keys()), sorted(orc.keys() - nrc.keys())

    # Structures, by family, before and after (family as each side records it).
    fam_old = Counter(s["major_family_id"] for s in old.values())
    fam_new = Counter(s["major_family_id"] for s in new.values())
    old_names, new_names = nodes(ot, "major_family"), nodes(nt, "major_family")
    fam_moves = Counter((old[p]["major_family_id"], new[p]["major_family_id"])
                        for p in old.keys() & new.keys()
                        if old[p]["major_family_id"] != new[p]["major_family_id"])

    md = [f"# Phase 1 refresh: what changed",
          "",
          f"Before: `{args.before}`. After: this working tree.",
          "",
          "## Universe",
          "",
          "| | before | after |",
          "|---|---:|---:|",
          f"| structures | {len(old)} | {len(new)} |",
          f"| added | | {len(added)} |",
          f"| dropped | {len(dropped)} | |",
          f"| present in both, with at least one changed field | | {len(per_pdb)} |",
          "",
          f"Dropped: {', '.join(dropped) or 'none'}.",
          "",
          "### Structures per major family",
          "",
          "| slug | name now | before | after |",
          "|---|---|---:|---:|"]
    for fam in sorted(fam_old.keys() | fam_new.keys()):
        md.append(f"| {fam} | {nodes(nt, 'major_family').get(fam, '(gone)')} | "
                  f"{fam_old.get(fam, 0)} | {fam_new.get(fam, 0)} |")
    md += ["", "### Structures whose major family changed", "", "| before | after | structures |",
           "|---|---|---:|"]
    md += [f"| {a} {old_names.get(a, '')} | {b} {new_names.get(b, '')} | {n} |"
           for (a, b), n in sorted(fam_moves.items())] or ["| none | | |"]
    md += ["", "### Changed fields on structures present in both", "",
           "One row per field; `phase1_field_changes.csv` has every value.", "",
           "| field | structures |", "|---|---:|"]
    md += [f"| `{k}` | {n} |" for k, n in per_field.most_common()] or ["| none | |"]
    # GPCRdb's ligand annotation, compared in one vocabulary.
    lig_rows, lig_kinds = [], Counter()
    old_raw = {s["pdb_id"]: s for s in load(args.before, UNIVERSE)["structures"]}
    new_raw = {s["pdb_id"]: s for s in load(ROOT, UNIVERSE)["structures"]}
    def keyed(anns):
        return {(a.get("PDB") or "", a.get("name") or ""): a for a in anns if not is_apo(a)}
    for pdb in sorted(old_raw.keys() & new_raw.keys()):
        a, b = ligand_annotations(old_raw[pdb]), ligand_annotations(new_raw[pdb])
        kinds = []
        if any(map(is_apo, a)) != any(map(is_apo, b)):
            kinds.append("became_apo" if any(map(is_apo, b)) else "no_longer_apo")
        ka, kb = keyed(a), keyed(b)
        by_code_a = {k[0]: v for k, v in ka.items() if k[0]}
        by_code_b = {k[0]: v for k, v in kb.items() if k[0]}
        for code in by_code_a.keys() & by_code_b.keys():
            x, y = by_code_a[code], by_code_b[code]
            for field in ("type", "function", "name", "SMILES"):
                if x.get(field) != y.get(field):
                    kinds.append(f"{field}_changed")
        if len(ka) != len(kb) or by_code_a.keys() != by_code_b.keys():
            kinds.append("ligand_set_changed")
        if kinds:
            for k in set(kinds):
                lig_kinds[k] += 1
            lig_rows.append({"pdb_id": pdb, "changes": ";".join(sorted(set(kinds))),
                             "before": canonical_dumps(a), "after": canonical_dumps(b)})
    with (args.out / "phase1_ligand_changes.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["pdb_id", "changes", "before", "after"])
        w.writeheader()
        w.writerows(lig_rows)
    md += ["", "### GPCRdb ligand annotation, in one vocabulary", "",
           "Read through `common/gpcrdb_vocab.py`, so GPCRdb's rewrite of its own vocabulary "
           "(Small molecule, None, the apo record) is not counted; what is left is a change of "
           "meaning. `phase1_ligand_changes.csv` has both annotations for each structure.", "",
           f"Structures with a change: {len(lig_rows)}.", "", "| change | structures |", "|---|---:|"]
    md += [f"| {k} | {n} |" for k, n in lig_kinds.most_common()] or ["| none | |"]
    md += ["", "## Taxonomy", "", "| level | slug | before | after |", "|---|---|---|---|"]
    md += tax_lines or ["| none | | | |"]
    md += ["", f"Receptor records: {len(orc)} before, {len(nrc)} after; {len(rec_added)} added, "
           f"{len(rec_dropped)} dropped.", "", "Receptors that moved major family:", "",
           "| before | after | receptors | examples |", "|---|---|---:|---|"]
    md += [f"| {a} | {b} | {n} | {', '.join(sorted(moved_examples[(a, b)])[:6])} |"
           for (a, b), n in sorted(moved.items())] or ["| none | | | |"]
    (args.out / "phase1_diff.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"added": len(added), "dropped": dropped, "changed_structures": len(per_pdb),
                      "changed_fields": len(rows), "taxonomy_changes": len(tax_lines),
                      "receptors_moved": sum(moved.values()),
                      "ligand_annotation_changes": dict(lig_kinds)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
