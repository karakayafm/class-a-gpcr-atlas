#!/usr/bin/env python3
"""Files a reader might upload, made at test time from the coordinate cache (nothing large is kept in
the repository). Used by the browser tests of the uploaded-structure superposition.

    python3 tests/phase5/local_fixtures.py OUTDIR
"""
from __future__ import annotations

import gzip
import json
import os
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/cache/coordinates"


def atom_rows(pdb: str):
    cols, rows, started = [], [], False
    with gzip.open(CACHE / f"{pdb}.cif.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("_atom_site."):
                cols.append(line.strip().split(".", 1)[1]); started = True; continue
            if started and (line.startswith("ATOM") or line.startswith("HETATM")):
                parts = shlex.split(line) if ('"' in line or "'" in line) else line.split()
                rows.append(dict(zip(cols, parts)))
            elif started and rows and line.startswith("#"):
                break
    return [r for r in rows if r.get("pdbx_PDB_model_num", "1") == "1"]


def pdb_line(serial, rec, name, resname, chain, resno, ins, x, y, z, element, segid=""):
    nm = name if len(name) >= 4 or len(element) == 2 else " " + name
    rn = f"{resname:<4s}" if len(resname) > 3 else f"{resname:>3s} "
    return (f"{rec:<6s}{serial % 100000:5d} {nm:<4s} {rn}{chain:1s}{resno:4d}{ins:1s}   "
            f"{x:8.3f}{y:8.3f}{z:8.3f}{1.0:6.2f}{0.0:6.2f}      {segid:<4s}{element:>2s}")


def chain_pdb(pdb, chain, *, renumber=0, blank=False, segid="", rename=None, shift=None, with_het=True):
    rename = rename or {}
    lines, n = [], 0
    for r in atom_rows(pdb):
        if r["auth_asym_id"] != chain: continue
        if r["group_PDB"] == "HETATM" and (not with_het or r["auth_comp_id"] == "HOH"): continue
        alt = r.get("label_alt_id", ".")
        if alt not in (".", "?", "A"): continue
        n += 1
        x, y, z = float(r["Cartn_x"]), float(r["Cartn_y"]), float(r["Cartn_z"])
        resno = int(r["auth_seq_id"])
        if shift: x, y, z = shift(resno, x, y, z)
        ins = r.get("pdbx_PDB_ins_code", "?"); ins = "" if ins in ("?", ".") else ins
        name = r["label_atom_id"].strip('"')
        res = rename.get(r["auth_comp_id"], r["auth_comp_id"])
        lines.append(pdb_line(n, r["group_PDB"], name, res, "" if blank else chain, resno + renumber,
                              ins, x, y, z, r.get("type_symbol", ""), segid))
    return lines


def build(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    # 1. 2RH1 receptor chain as an MD tool writes it: renumbered, chain column blank, segid PROA,
    #    CHARMM histidine names, no HELIX/SHEET records, with its ligand (CAU).
    p = out / "2rh1_md_style.pdb"
    p.write_text("\n".join(chain_pdb("2RH1", "A", renumber=1000, blank=True, segid="PROA",
                                     rename={"HIS": "HSD", "CYS": "CYX"})) + "\nEND\n")
    files["self_md"] = str(p)
    # 2./3. Deposited multi-chain mmCIF, gzipped as downloaded: 3SN6 (beta2 with Gs, nanobody) and
    #       3UON (M2).
    for pdb in ("3SN6", "3UON"):
        p = out / f"{pdb.lower()}.cif.gz"
        p.write_bytes((CACHE / f"{pdb}.cif.gz").read_bytes())
        files[pdb] = str(p)
    # 4. Three frames of 2RH1: frame 2 is frame 1, frame 3 moves TM6 (GPCRdb 6x30-6x60, beta2 266-298)
    #    outward by 3 A along x - the fit then reports different values per frame.
    base = chain_pdb("2RH1", "A", with_het=False)
    moved = chain_pdb("2RH1", "A", with_het=False,
                      shift=lambda n, x, y, z: (x + 3.0, y, z) if 266 <= n <= 298 else (x, y, z))
    p = out / "2rh1_three_models.pdb"
    p.write_text("".join(f"MODEL     {i:4d}\n" + "\n".join(f) + "\nENDMDL\n"
                         for i, f in enumerate((base, base, moved), 1)) + "END\n")
    files["multi"] = str(p)
    # 5. A hetero group whose residue name is a protein residue's (ALA), placed on the 2RH1 ligand
    #    (carazolol's atoms renamed): choosing it must select that residue alone, never the receptor's
    #    alanines. Plus a 1,600-residue chain, beyond the alignment limit, beside the receptor.
    rec = chain_pdb("2RH1", "A", with_het=False)
    cau = [l for l in chain_pdb("2RH1", "A") if l[17:20] == "CAU"]
    fake = [l[:17] + "ALA" + l[20:21] + "L" + "{:4d}".format(900) + l[26:] for l in cau]
    fake = ["HETATM" + l[6:] for l in fake]
    p = out / "2rh1_hetero_named_ala.pdb"
    p.write_text("\n".join(rec + fake) + "\nEND\n"); files["hetero_ala"] = str(p)
    files["hetero_ala_atoms"] = len(fake)
    long_chain = [pdb_line(i, "ATOM", "CA", "ALA", "Z", i % 9999 or 9999, "", (i % 100) * 3.8, (i // 100) * 4.0, 50.0, "C")
                  for i in range(1, 1601)]
    p = out / "2rh1_with_long_chain.pdb"
    p.write_text("\n".join(rec + long_chain) + "\nEND\n"); files["long_chain"] = str(p)
    # 5b. 2RH1's receptor chain as deposited (numbering and chain kept), with its ligand: the file the
    #     atlas already has - recognised, and offered the atlas's structure-based numbering.
    p = out / "2rh1_as_deposited.pdb"
    p.write_text("\n".join(chain_pdb("2RH1", "A")) + "\nEND\n"); files["2RH1"] = str(p)
    # 5c. A chain that is not a receptor: Gs alpha from 3SN6 (chain A). Nothing in the catalogue is a
    #     confident match.
    p = out / "3sn6_gs_alpha_only.pdb"
    p.write_text("\n".join(chain_pdb("3SN6", "A", with_het=False)) + "\nEND\n"); files["nonreceptor"] = str(p)
    # BinaryCIF: a .bcif name and binary content (MessagePack-like bytes), which is not read.
    p = out / "model.bcif"; p.write_bytes(bytes([0x83, 0xa7]) + b"encoder" + bytes(range(256)) * 4)
    files["bcif"] = str(p)
    # 6. Errors.
    (out / "empty.pdb").write_text(""); files["empty"] = str(out / "empty.pdb")
    (out / "not_a_structure.pdb").write_text("this is not a structure file\n" * 10)
    files["garbage"] = str(out / "not_a_structure.pdb")
    (out / "water_only.pdb").write_text("\n".join(
        pdb_line(i, "HETATM", "O", "HOH", "W", i, "", i * 3.0, 0, 0, "O") for i in range(1, 40)) + "\nEND\n")
    files["water_only"] = str(out / "water_only.pdb")
    bomb = out / "bomb.pdb.gz"
    with gzip.open(bomb, "wb", compresslevel=9) as fh:
        chunk = b"REMARK 99 " + b"A" * 69 + b"\n"
        for _ in range((60 * 1024 * 1024) // len(chunk)):
            fh.write(chunk)
    files["gzip_bomb"] = str(bomb)
    big = out / "too_large.pdb"
    with open(big, "wb") as fh:
        fh.truncate(26 * 1024 * 1024)
    files["too_large"] = str(big)
    (out / "index.json").write_text(json.dumps(files, indent=1))
    return files


if __name__ == "__main__":
    print(json.dumps(build(Path(sys.argv[1])), indent=1))
