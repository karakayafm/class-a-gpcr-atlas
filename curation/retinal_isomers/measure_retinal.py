#!/usr/bin/env python3
"""Name each retinal (RET) ligand's isomer from its own coordinates.

GPCRdb's November 2026 record calls every RET "all-trans-retinal" with an all-trans SMILES; the
August record had distinguished 11-cis, 9-cis and all-trans. The isomer is a property of the
deposited model, so it is measured there: the dihedral about each polyene double bond that can
isomerise (C7=C8, C9=C10, C11=C12, C13=C14) is cis below 90 degrees and trans above.

Reads the coordinate cache and the Phase 2 observations. Writes config/retinal_isomers.json, which
Phase 5 reads for the ligand name (a curated name still wins), and isomers.csv beside this script
(one row per RET observation, with the four dihedrals and GPCRdb's names; the August 2026 name is
filled in when the pre-refresh snapshot is present).

Checked on 2026-11-01 against the 41 structures GPCRdb had named by isomer in August: 35 agree;
the six that do not are 6I9K ("bound to 9-cis retinal", which GPCRdb called 11-cis), the 1, 10 and
100 ps light-activated rhodopsins 8A6C/8A6D/8A6E and the G-protein-bound 9EPR (all photoisomerised),
and 8IU2.

    python3 curation/retinal_isomers/measure_retinal.py
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from common.gpcrdb_vocab import ligand_annotations   # noqa: E402

BONDS = {"7": ("C6", "C7", "C8", "C9"), "9": ("C8", "C9", "C10", "C11"),
         "11": ("C10", "C11", "C12", "C13"), "13": ("C12", "C13", "C14", "C15")}


def dihedral(p0, p1, p2, p3) -> float:
    b0 = [a - b for a, b in zip(p0, p1)]
    b1 = [a - b for a, b in zip(p2, p1)]
    b2 = [a - b for a, b in zip(p3, p2)]
    n = math.sqrt(sum(x * x for x in b1))
    b1 = [x / n for x in b1]
    v = [a - sum(x * y for x, y in zip(b0, b1)) * c for a, c in zip(b0, b1)]
    w = [a - sum(x * y for x, y in zip(b2, b1)) * c for a, c in zip(b2, b1)]
    x = sum(a * b for a, b in zip(v, w))
    cross = [b1[1] * v[2] - b1[2] * v[1], b1[2] * v[0] - b1[0] * v[2], b1[0] * v[1] - b1[1] * v[0]]
    y = sum(a * b for a, b in zip(cross, w))
    return math.degrees(math.atan2(y, x))


def ret_copies(pdb: str) -> dict[tuple[str, str], dict[str, tuple]]:
    """(auth chain, auth seq) -> atom name -> coordinates, first model, first altloc."""
    hdr, out = [], {}
    with gzip.open(ROOT / "data/cache/coordinates" / f"{pdb}.cif.gz", "rt") as fh:
        for line in fh:
            if line.startswith("_atom_site."):
                hdr.append(line.strip().split(".", 1)[1]); continue
            if not hdr or not line.startswith("HETATM"):
                continue
            f = line.split()
            if len(f) < len(hdr):
                continue
            g = dict(zip(hdr, f))
            if g["label_comp_id"] != "RET" or g.get("pdbx_PDB_model_num", "1") != "1":
                continue
            if g.get("label_alt_id") not in (".", "?", "A"):
                continue
            key = (g["auth_asym_id"], g["auth_seq_id"])
            out.setdefault(key, {}).setdefault(g["label_atom_id"].strip('"'),
                                               (float(g["Cartn_x"]), float(g["Cartn_y"]), float(g["Cartn_z"])))
    return out


def name(cis: list[str]) -> str:
    return "Retinal (all-trans)" if not cis else f"Retinal ({','.join(cis)}-{'di-' if len(cis) == 2 else ''}cis)"


def main() -> int:
    obs = [json.loads(l) for l in (ROOT / "data/intermediate/structure_ligand_observations.jsonl")
           .read_text(encoding="utf-8").splitlines() if l.strip()]
    ri = {json.loads(l)["receptor_instance_id"]: json.loads(l) for l in
          (ROOT / "data/intermediate/receptor_instances.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    old = {s["pdb_id"]: s for s in json.loads((ROOT.parent / "_atlas_stage0_20261101/data/normalized/"
                                              "class_a_structure_universe.json").read_text())["structures"]} \
        if (ROOT.parent / "_atlas_stage0_20261101").exists() else {}
    new = {s["pdb_id"]: s for s in json.loads((ROOT / "data/normalized/class_a_structure_universe.json")
                                             .read_text(encoding="utf-8"))["structures"]}
    rows = []
    for o in obs:
        if o["ligand_entity_id"].split(":")[2:4] != ["np", "RET"]:
            continue
        pdb = o["pdb_id"]
        chain = ri.get(o["receptor_instance_id"], {}).get("auth_asym_id")
        copies = ret_copies(pdb)
        pick = sorted(k for k in copies if k[0] == chain) or sorted(copies)
        row = {"structure_ligand_id": o["structure_ligand_id"], "pdb_id": pdb, "ret_copy": None}
        if pick:
            atoms = copies[pick[0]]
            row["ret_copy"] = f"{pick[0][0]}:{pick[0][1]}"
            cis = []
            for bond, names in BONDS.items():
                if all(n in atoms for n in names):
                    d = dihedral(*(atoms[n] for n in names))
                    row[f"dihedral_C{bond}"] = round(d, 1)
                    if abs(d) < 90:
                        cis.append(bond)
                else:
                    row[f"dihedral_C{bond}"] = None
            complete = all(row[f"dihedral_C{b}"] is not None for b in BONDS)
            row["measured_isomer"] = name(cis) if complete else None
        def gname(src):
            return "; ".join(a.get("name") or "" for a in ligand_annotations(src[pdb]) if a.get("PDB") == "RET") \
                if pdb in src else ""
        row["gpcrdb_aug_2026"], row["gpcrdb_nov_2026"] = gname(old), gname(new)
        rows.append(row)
    config = {"description": "Retinal isomer of each RET ligand, measured from the deposited "
                             "coordinates (curation/retinal_isomers/measure_retinal.py). "
                             "A polyene double bond is cis when its dihedral is below 90 degrees.",
              "bonds": {f"C{b}": list(v) for b, v in BONDS.items()},
              "ligands": {r["structure_ligand_id"].split("::")[0]: {
                  "name": r["measured_isomer"], "ret_copy": r["ret_copy"],
                  "dihedrals": {f"C{b}": r[f"dihedral_C{b}"] for b in BONDS},
                  "gpcrdb_name": r["gpcrdb_nov_2026"] or None}
                  for r in rows if r.get("measured_isomer")}}
    (ROOT / "config/retinal_isomers.json").write_text(
        json.dumps(config, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    out = Path(__file__).with_name("isomers.csv")
    fields = ["structure_ligand_id", "pdb_id", "ret_copy", "dihedral_C7", "dihedral_C9", "dihedral_C11",
              "dihedral_C13", "measured_isomer", "gpcrdb_aug_2026", "gpcrdb_nov_2026"]
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} RET observations -> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
