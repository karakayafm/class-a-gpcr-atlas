#!/usr/bin/env python3
"""GPCRdb reference sequences with their generic numbers, one file per receptor, for structures a
reader loads from their own computer.

A structure in the atlas carries a residue table derived from the structure (build_receptor_residues
.py). A structure the reader brings - a model, an MD frame - has none, and the browser cannot derive
one the same way. What it can do is align the uploaded chain's sequence to the GPCRdb sequence of the
receptor the reader names, and give each aligned residue that reference residue's generic number.
These files are that reference: the full GPCRdb sequence of each receptor, residue by residue, with
the generic position in the atlas's own key (`short()` of the canonical GPCRdb number, exactly as the
structure tables use it). The receptors are the catalogue (fetch_receptor_catalogue.py): every human
Class A receptor GPCRdb lists, olfactory receptors excepted, and every receptor the atlas has
structures for. The atlas's receptors are read from the Phase 3 residue tables as they are; the
others come from the catalogue's own GPCRdb fetch.

    python3 pipeline/phase5/build_receptor_reference.py [--out data/web/global/receptor_reference]

Writes index.json (one row per receptor, with the checksum of its file), <entry_name>.json, and
catalogue.json - every receptor's sequence and transmembrane spans in one file, which is what the
browser identifies an uploaded chain against without fetching hundreds of files. The index is
registered in the global manifest by register_side_files.py; the per-receptor files and the
catalogue are keyed on the checksums the index lists.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "phase5"))
from build_receptor_residues import short   # noqa: E402  the structure tables' own key

SCHEMA_VERSION = "1.0.0"          # per-receptor files: unchanged
INDEX_VERSION = "1.1.0"           # the index gained the catalogue and atlas_structures
CATALOGUE_VERSION = "1.1.0"       # 1.1.0: generic_spans
ENTRY = re.compile(r"^[a-z0-9_]+$")


def dumps(obj) -> str:
    """The serialisation build_payloads.wj() uses, so a rebuild is byte-identical."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--residues", type=Path, default=ROOT / "data/raw/gpcrdb/receptor_residues.json")
    ap.add_argument("--catalogue", type=Path, default=ROOT / "data/raw/gpcrdb/receptor_catalogue.json")
    ap.add_argument("--taxonomy", type=Path, default=ROOT / "data/normalized/class_a_taxonomy.json")
    ap.add_argument("--out", type=Path, default=ROOT / "data/web/global/receptor_reference")
    args = ap.parse_args()

    source = json.loads(args.residues.read_text(encoding="utf-8"))
    catalogue = json.loads(args.catalogue.read_text(encoding="utf-8"))
    taxonomy = json.loads(args.taxonomy.read_text(encoding="utf-8"))
    names = {r["receptor_entry_name"]: r for r in taxonomy["receptors"]}
    cat = {r["entry_name"]: r for r in catalogue["receptors"]}
    # The catalogue must hold the atlas's receptors exactly as Phase 3 has them, or the two numberings
    # an uploaded structure can be compared under would come from different GPCRdb reads.
    for entry, residues in source["receptors"].items():
        if entry not in cat or cat[entry]["residues"] != residues:
            raise SystemExit(f"{entry}: the catalogue's residue table differs from Phase 3's; rebuild the catalogue")
    receptors = {e: r["residues"] for e, r in cat.items()}

    if args.out.exists():
        shutil.rmtree(args.out)          # a receptor that left the source leaves no file behind
    args.out.mkdir(parents=True)

    rows = []
    catalogue_rows = []
    for entry, residues in sorted(receptors.items()):
        if not ENTRY.match(entry):
            raise SystemExit(f"unexpected receptor entry name {entry!r}; refusing to use it as a file name")
        if not residues:
            raise SystemExit(f"{entry}: no residues")
        numbers = [r["sequence_number"] for r in residues]
        if numbers != sorted(set(numbers)):
            raise SystemExit(f"{entry}: sequence numbers are not unique and increasing")
        table = []
        for r in residues:
            aa = (r.get("amino_acid") or "X").upper()
            if not re.match(r"^[A-Z]$", aa):
                raise SystemExit(f"{entry} {r['sequence_number']}: amino acid {aa!r}")
            position = short(r.get("canonical_generic_number"))
            if r.get("canonical_generic_number") and not position:
                raise SystemExit(f"{entry} {r['sequence_number']}: generic number "
                                 f"{r['canonical_generic_number']!r} not in the atlas form")
            table.append([r["sequence_number"], aa, position, r.get("protein_segment")])
        tax = names.get(entry) or {}
        c = cat[entry]
        # The atlas's own names where it has them; GPCRdb's for the receptors it has no structures of.
        meta = {"receptor_name": tax.get("receptor_display_name") or c.get("name"),
                "gene_symbol": tax.get("gene_symbol") or ((c.get("genes") or [None])[0]),
                "species": tax.get("species") or c.get("species"),
                "accession": tax.get("accession") or c.get("accession")}
        payload = {"schema": "receptor_reference", "schema_version": SCHEMA_VERSION,
                   "entry_name": entry,
                   "receptor_name": meta["receptor_name"],
                   "gene_symbol": meta["gene_symbol"], "species": meta["species"],
                   "accession": meta["accession"],
                   "sequence": "".join(t[1] for t in table),
                   "columns": ["sequence_number", "amino_acid", "generic_position", "segment"],
                   "residues": table}
        raw = dumps(payload).encode("utf-8")
        (args.out / f"{entry}.json").write_bytes(raw)
        rows.append({"entry_name": entry, "receptor_name": payload["receptor_name"],
                     "gene_symbol": payload["gene_symbol"], "species": payload["species"],
                     "atlas_structures": bool(c["atlas_structures"]),
                     "length": len(table),
                     "generic_positions": sum(1 for t in table if t[2]),
                     "file": f"{entry}.json", "bytes": len(raw),
                     "sha256": hashlib.sha256(raw).hexdigest()})
        # Each helix as [first, last] indices into the sequence, from GPCRdb's segment of each residue:
        # what the browser scores TM identity over before it has loaded any numbering.
        tm = []
        for h in range(1, 8):
            idx = [i for i, t in enumerate(table) if t[3] == f"TM{h}"]
            tm.append([idx[0], idx[-1]] if idx else None)
        # Which residues carry a generic number, as [first, last] index runs: what the browser counts
        # over the alignment pairs to say how many generic positions a candidate would give.
        gen, run = [], None
        for i, t in enumerate(table):
            if t[2]:
                if run and run[1] == i - 1: run[1] = i
                else:
                    if run: gen.append(run)
                    run = [i, i]
        if run: gen.append(run)
        catalogue_rows.append([entry, payload["receptor_name"], payload["gene_symbol"], payload["species"],
                               1 if c["atlas_structures"] else 0, payload["sequence"], tm,
                               sum(1 for t in table if t[2]), gen])

    cat_payload = {"schema": "receptor_catalogue", "schema_version": CATALOGUE_VERSION,
                   "scope": catalogue["scope"], "sources": catalogue["sources"],
                   "retrieved_at": catalogue["retrieved_at"], "licence": catalogue["licence"],
                   "columns": ["entry_name", "receptor_name", "gene_symbol", "species", "atlas_structures",
                               "sequence", "tm_spans", "generic_positions", "generic_spans"],
                   "receptor_count": len(catalogue_rows), "receptors": catalogue_rows}
    cat_raw = dumps(cat_payload).encode("utf-8")
    (args.out / "catalogue.json").write_bytes(cat_raw)
    index = {"schema": "receptor_reference_index", "schema_version": INDEX_VERSION,
             "source": source.get("source"), "licence": source.get("licence"),
             "retrieved_at": source.get("retrieved_at"),
             "catalogue": {"file": "catalogue.json", "bytes": len(cat_raw),
                           "sha256": hashlib.sha256(cat_raw).hexdigest(), "scope": catalogue["scope"],
                           "sources": catalogue["sources"], "retrieved_at": catalogue["retrieved_at"],
                           "counts": catalogue["counts"]},
             "method_note": ("Generic numbers given to an uploaded structure are assigned by aligning "
                             "its sequence to the GPCRdb reference sequence of the receptor chosen. "
                             "Structures in the atlas are numbered from their own structure-based "
                             "mapping; the two methods are not the same."),
             "receptor_count": len(rows), "receptors": rows}
    (args.out / "index.json").write_text(dumps(index), encoding="utf-8")
    print(json.dumps({"receptors": len(rows),
                      "residues": sum(r["length"] for r in rows),
                      "generic_positions": sum(r["generic_positions"] for r in rows),
                      "bytes": sum(r["bytes"] for r in rows)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
