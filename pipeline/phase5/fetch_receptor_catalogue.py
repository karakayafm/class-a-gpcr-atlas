#!/usr/bin/env python3
"""The receptor catalogue an uploaded structure is identified against: every human Class A receptor
GPCRdb lists, plus every receptor entry the atlas has structures for (whatever the species).

The atlas's own residue tables (data/raw/gpcrdb/receptor_residues.json, Phase 3) cover only the
receptors with structures in the atlas, so an uploaded model of an orphan, or of a receptor with no
deposited structure, could not be numbered. This adds the rest of the human Class A receptors from
GPCRdb - their sequences and GPCRdb's own residue numbering - without touching the Phase 3 input:
the atlas receptors are read from the frozen Phase 3 file as they are, and only the others are
fetched here, into a cache of their own.

Scope, stated exactly (the guide says the same): GPCRdb's "Class A (Rhodopsin)" proteins for Homo
sapiens - GPCRdb files olfactory receptors under a separate class, so none are included - and the
atlas's receptor entries of every species. Mouse, rat and other orthologues without atlas structures
are not included; close orthologues would make the ranking ambiguous for no gain.

    python3 pipeline/phase5/fetch_receptor_catalogue.py [--refresh]

Writes data/raw/gpcrdb/receptor_catalogue.json.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from common.canonical import write_json          # noqa: E402
from common.http import Fetcher, utc_now         # noqa: E402

FAMILY_URL = "https://gpcrdb.org/services/proteinfamily/proteins/001/Homo%20sapiens/"
RESIDUES_URL = "https://gpcrdb.org/services/residues/extended/{entry}/"
ATLAS_RESIDUES = ROOT / "data/raw/gpcrdb/receptor_residues.json"
OUT = ROOT / "data/raw/gpcrdb/receptor_catalogue.json"
ENTRY = re.compile(r"^[a-z0-9_]+$")
SCOPE = ("GPCRdb Class A (Rhodopsin) proteins of Homo sapiens (GPCRdb lists olfactory receptors under a "
         "separate class; none are included), plus every receptor entry with structures in the atlas, "
         "of any species")


def residue_row(r: dict) -> dict:
    """The same reduced form Phase 3 keeps (fetch_generic_numbers.py)."""
    return {"sequence_number": r["sequence_number"], "amino_acid": r["amino_acid"],
            "protein_segment": r.get("protein_segment"),
            "display_generic_number": r.get("display_generic_number"),
            "canonical_generic_number": next(
                (a["label"] for a in (r.get("alternative_generic_numbers") or [])
                 if a.get("scheme") == "GPCRdb(A)"), None)}


def plain(name: str | None) -> str | None:
    """GPCRdb names carry HTML (5-HT<sub>1A</sub>); the catalogue keeps plain text."""
    return html.unescape(re.sub(r"<[^>]+>", "", name)) if name else name


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--refresh", action="store_true", help="re-fetch instead of reading the cache")
    args = ap.parse_args()

    f = Fetcher(ROOT / "data/cache/gpcrdb_catalogue", "GPCRdb", timeout=120, retries=3,
                delay=0.0, refresh=args.refresh)
    family = f.get_json(FAMILY_URL, "proteinfamily_001_human")
    if not family:
        raise SystemExit("GPCRdb Class A protein list could not be fetched")
    atlas = json.loads(ATLAS_RESIDUES.read_text(encoding="utf-8"))
    atlas_res = atlas["receptors"]

    proteins = {}
    for p in family:
        if p.get("receptor_class") != "Class A (Rhodopsin)" or p.get("species") != "Homo sapiens":
            raise SystemExit(f"unexpected protein in the Class A human list: {p.get('entry_name')}")
        if not ENTRY.match(p["entry_name"]):
            raise SystemExit(f"unexpected entry name {p['entry_name']!r}")
        proteins[p["entry_name"]] = p

    # Receptors GPCRdb lists that the atlas has no residue table for: fetched here.
    extra = sorted(e for e in proteins if e not in atlas_res)
    def get(e):
        return e, f.get_json(RESIDUES_URL.format(entry=e), f"residues_{e}")
    fetched, failed = {}, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for e, d in pool.map(get, extra):
            if not d: failed.append(e); continue
            fetched[e] = [residue_row(r) for r in d]
    if failed:
        raise SystemExit(f"residue tables could not be fetched for: {', '.join(failed)}")

    receptors, mismatches = [], []
    for entry in sorted(set(proteins) | set(atlas_res)):
        p = proteins.get(entry)
        residues = atlas_res.get(entry) or fetched.get(entry)
        seq = "".join((r.get("amino_acid") or "X").upper() for r in residues)
        # GPCRdb's protein sequence and its residue table are the same chain; a difference would mean
        # the two were read from different releases.
        if p and p.get("sequence") and p["sequence"].upper() != seq:
            mismatches.append(entry)
        receptors.append({
            "entry_name": entry,
            "name": plain(p.get("name")) if p else None,
            "accession": p.get("accession") if p else None,
            "genes": (p.get("genes") or []) if p else [],
            "species": p.get("species") if p else None,
            "family": p.get("family") if p else None,
            "atlas_structures": entry in atlas_res,
            "source": "atlas_phase3" if entry in atlas_res else "gpcrdb_catalogue",
            "sequence": seq,
            "residues": residues,
        })
    if mismatches:
        raise SystemExit(f"GPCRdb protein sequence differs from its residue table for: {', '.join(mismatches)}")

    stamps = [r["retrieval_timestamp"] for r in f.provenance if r["success"]]
    art = write_json(OUT, {
        "generated_at": utc_now(), "scope": SCOPE,
        "sources": {"class_a_human": FAMILY_URL, "residues": RESIDUES_URL,
                    "atlas_receptors": str(ATLAS_RESIDUES.relative_to(ROOT)),
                    "atlas_receptors_sha256": atlas.get("content_sha256")},
        "retrieved_at": {"earliest": min(stamps, default=None), "latest": max(stamps, default=None),
                         "atlas_receptors": atlas.get("retrieved_at")},
        "licence": "GPCRdb data: CC BY 4.0",
        "counts": {"receptors": len(receptors),
                   "human_class_a": len(proteins),
                   "atlas_receptors": sum(1 for r in receptors if r["atlas_structures"]),
                   "without_atlas_structures": sum(1 for r in receptors if not r["atlas_structures"]),
                   "non_human_atlas": sum(1 for r in receptors if r["atlas_structures"] and r["entry_name"] not in proteins)},
        "receptors": receptors})
    print(json.dumps({**{k: v for k, v in json.loads(OUT.read_text())["counts"].items()},
                      "sha": art["content_sha256"][:16]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
