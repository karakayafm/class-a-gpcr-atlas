#!/usr/bin/env python3
"""Signatures of the atlas's receptor chains, so a structure a reader uploads can be recognised as one
the atlas already has - and offered the atlas's structure-based numbering instead of a sequence-based
one, which is what superposing it by its PDB code would give.

A file's header or name says nothing reliable about what it holds, and a model or an MD frame may be
renumbered, so the signature is the chain itself: at the seven most conserved positions (1x50 to
7x50), the author residue number and the residue there. Every structure of one receptor
shares a signature (they share its numbering), so each chain also carries its numbered residues - the
author numbers as ranges and the residues as one string - and the browser checks every candidate
against the upload without fetching anything: a candidate counts only if every residue it lists is in
the upload with the same number and the same residue, and the one listing the most residues is
proposed (views/localupload.js). A renumbered file matches no signature and is numbered by sequence
as before.

Numbered residues alone do not tell two structures of one receptor apart: 8W1V numbers 257 residues
that are all in 2RH1, which numbers 256. So each chain also carries a fingerprint of every residue
observed in it (Phase 3's residue mapping: author number and residue, numbered or not, fusion
partners included): the count and an FNV-1a hash of the residues in author-number order, written
"number:one-letter" with the one-letter table the browser uses (read from app/js/viewer/seqalign.js,
so the two cannot drift). The browser proposes a structure only when its fingerprint equals the
upload chain's and every candidate with that fingerprint gives the same numbering.

    python3 pipeline/phase5/build_atlas_signatures.py --structures WEB/structures \\
        --residues WEB/overlay/structures --mapping P3/receptor_residue_mapping.jsonl \\
        --out WEB/global/atlas_signatures.json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCHEMA_VERSION = "1.0.0"
POSITIONS = [f"{h}x50" for h in range(1, 8)]
MIN_PRESENT = 5


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def signature(rows: list[dict]) -> str | None:
    at = {r["p"]: r for r in rows}
    parts, present = [], 0
    for p in POSITIONS:
        r = at.get(p)
        if r: present += 1; parts.append(f"{r['n']}{r['a']}")
        else: parts.append("-")
    return "|".join(parts) if present >= MIN_PRESENT else None


def one_letter_table() -> dict:
    """The browser's own table (seqalign.js RESIDUE_ONE_LETTER)."""
    src = (ROOT / "app/js/viewer/seqalign.js").read_text(encoding="utf-8")
    block = re.search(r"RESIDUE_ONE_LETTER = Object\.freeze\(\{(.*?)\}\);", src, re.S).group(1)
    table = dict(re.findall(r"([A-Z0-9]+): \"([A-Z])\"", block))
    if len(table) < 20:
        raise SystemExit("could not read the one-letter table from seqalign.js")
    return table


def fnv1a(text: str) -> str:
    h = 0x811C9DC5
    for b in text.encode("ascii"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def number_key(n: str):
    m = re.match(r"^(-?\d+)(.*)$", n)
    return (int(m.group(1)), m.group(2)) if m else (0, n)


def fingerprint(residues: list[tuple[str, str]]) -> str:
    """residues: (author number with insertion code, one letter). Count and hash, in number order."""
    ordered = sorted(residues, key=lambda r: number_key(r[0]))
    return f"{len(ordered)}:{fnv1a(','.join(f'{n}:{a}' for n, a in ordered))}"


def observed_chains(mapping: Path, letters: dict) -> dict:
    """(pdb, chain) -> fingerprint, over every residue Phase 3 saw atoms for."""
    by = collections.defaultdict(dict)
    with mapping.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if not r.get("observed_atom_count"):
                continue
            n = str(r["auth_seq_id"]) + (r.get("insertion_code") or "")
            by[(r["pdb_id"], r["auth_asym_id"])][n] = letters.get(str(r.get("residue_name") or "").upper(), "X")
    return {k: fingerprint(list(v.items())) for k, v in by.items()}


def ranges(numbers: list[str]) -> str:
    """Author numbers as "29-230,263-342"; a number with an insertion code stands on its own."""
    out, run = [], None
    for n in numbers:
        if not n.lstrip("-").isdigit():
            if run: out.append(run); run = None
            out.append([n, n]); continue
        v = int(n)
        if run and isinstance(run[1], int) and v == run[1] + 1: run[1] = v
        else:
            if run: out.append(run)
            run = [v, v]
    if run: out.append(run)
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--structures", type=Path, required=True)
    ap.add_argument("--residues", type=Path, required=True)
    ap.add_argument("--mapping", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    prints = observed_chains(args.mapping, one_letter_table())
    rows, skipped = [], 0
    for table in sorted(args.residues.glob("*/receptor_residues.json")):
        pdb = table.parent.name
        meta_path = args.structures / pdb / "viewer_meta.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        entry = meta.get("receptor_entry_name")
        residues = json.loads(table.read_text(encoding="utf-8")).get("residues") or []
        for chain in sorted({r["c"] for r in residues}):
            mine = [r for r in residues if r["c"] == chain]
            sig = signature(mine)
            if sig is None: skipped += 1; continue
            rows.append([sig, pdb, chain, entry, ranges([r["n"] for r in mine]), "".join(r["a"] for r in mine),
                         prints.get((pdb, chain))])
    rows.sort()
    payload = {"schema": "atlas_signatures", "schema_version": SCHEMA_VERSION,
               "positions": POSITIONS, "min_present": MIN_PRESENT,
               "rule": ("author residue number and residue at each of 1x50-7x50 ('-' where unresolved), "
                        "for every receptor chain with at least five of the seven resolved"),
               "columns": ["signature", "pdb_id", "chain", "receptor_entry_name", "numbers", "residues",
                           "observed_fingerprint"],
               "fingerprint_rule": ("count:FNV-1a-32 of every observed residue of the chain, in author-number "
                                    "order, written 'number:one-letter' and joined with ','"),
               "chain_count": len(rows), "chains_without_signature": skipped, "chains": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dumps(payload), encoding="utf-8")
    print(json.dumps({"chains": len(rows), "without_signature": skipped,
                      "distinct_signatures": len({r[0] for r in rows})}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
