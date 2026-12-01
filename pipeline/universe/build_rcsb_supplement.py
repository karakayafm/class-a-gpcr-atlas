#!/usr/bin/env python3
"""Phase 1 supplement — Class A structures released in the PDB that GPCRdb has not annotated yet.

GPCRdb is the atlas's source for which receptor a structure holds, its preferred chain, its state and
the function of its ligands. A structure that RCSB has released but GPCRdb has not processed has none
of that. This script finds those structures, identifies their receptor from two independent sources
and writes evidence-carrying records; nothing in them is taken as settled. Every record asks for human
review (state, ligand function, and the receptor identity wherever the two sources do not agree).

Scope (user decision, 2026-11-07): only new structures — first released on or after RELEASED_FROM.
Older entries missing from GPCRdb (NMR fragments of the 2000s, viral receptors) are listed with the
reason they were left out.

The two identity sources:
  (a) the receptor entity's UniProt accession, looked up in the Class A taxonomy;
  (b) the entity's sequence ranked against the receptor catalogue by the site's own identification
      (app/js/viewer/identify_core.js, via identify_sequences.mjs), with the same automatic gate.

    python3 pipeline/universe/build_rcsb_supplement.py [--refresh]

Writes data/normalized/rcsb_supplement.json. The universe builder adds these records only when asked
to (ATLAS_RCSB_SUPPLEMENT=1); the published atlas does not include them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.canonical import write_json                            # noqa: E402
from common.http import Fetcher, utc_now, retrieved_at, USER_AGENT  # noqa: E402

RELEASED_FROM = "2025-01-01"
PFAM = "PF00001"                    # 7tm_1, the rhodopsin-like (Class A) transmembrane domain
SEARCH = "https://search.rcsb.org/rcsbsearch/v2/query"
GRAPHQL = "https://data.rcsb.org/graphql"
CATALOGUE = ROOT / "data/web/global/receptor_reference/catalogue.json"
CACHE = ROOT / "data/cache/rcsb_supplement"
POLY = json.loads((ROOT / "config/polymer_role_reference.json").read_text(encoding="utf-8"))
FUSION = POLY["uniprot_accessions"]["fusion_partner"]
TRANSDUCER_ACC = {a for a in POLY["uniprot_accessions"]["transducer_component"] if "_" not in a}
_PAT = {r["role"]: r["patterns"] for r in POLY["description_patterns"]}
NOT_LIGAND_PATTERNS = (_PAT.get("antibody_or_nanobody", []) + _PAT.get("fusion_partner", []) +
                       _PAT.get("transducer_component", []))
_REF = json.loads((ROOT / "config/component_reference.json").read_text(encoding="utf-8"))["curated_components"]
NOT_LIGAND_COMPONENTS = {k for k, v in _REF.items() if v[1] in (
    "membrane_lipid", "detergent", "buffer_or_crystallization_additive", "glycan_or_post_translational_component")}
NOT_LIGAND_COMPONENTS |= {"HOH", "DOD", "UNX", "UNL", "C14", "LFA", "D10", "D12", "HEX", "OCT", "R16", "TRD"}
NOT_LIGAND_MARKED = {k for k, v in _REF.items() if v[1] == "glycan_or_post_translational_component"} | {
    "NAG", "NDG", "BMA", "MAN", "FUC", "GDP", "GTP", "GSP", "GNP", "GCP", "MG"}
PEPTIDE_MAX = 120                   # residues: peptides and small protein ligands (C5a, chemokines); not a transducer, antibody or fusion


# Owner review, 2026-11-30, checked against an independent export of the same RCSB records: ligand names
# as the paper gives them, the PDB entity name in brackets; nanobody complexes whose nanobody is the
# subject of the study.
LIGAND_NAMES = {("9WVX", "1"): "DKD2", ("9YCX", "3"): "Octotensin", ("9YCY", "3"): "Octotensin"}
NANOBODY_LIGAND_STRUCTURES = {"9UOT", "9UTO", "9UTP", "9UVQ"}
# Common names first, the chemical name in brackets (owner, 2026-11-30). From the CCD synonyms and
# DrugBank names RCSB serves (cariprazine, mevidalen = LY3154207, aprepitant, L-stepholidine, ...) or
# the structure title where the CCD has only a systematic name; a component neither names keeps it.
COMMON_NAMES = {
    "3T5": "Dexamethasone phosphate", "7DY": "Taranabant", "7LD": "LSD", "7RU": "Cariprazine",
    "91Q": "Psilocin", "9GF": "CP55940", "A1C42": "L-162,313", "A1C5N": "OX04539", "A1C5O": "PSB-16671",
    "A1CKT": "OX04529", "A1E43": "Compound 54-4", "A1EEO": "IHCH-8152", "A1EN9": "L-stepholidine",
    "A1EP3": "SKF-83566", "A1EUB": "Compound 7482", "A1EUU": "MRS3997", "A1EV3": "BMS-A1",
    "A1EWF": "UNC9815", "A1EWL": "UNC10062", "A1EXY": "IHCH-2330", "A1EYD": "IHCH-6122",
    "A1EYE": "IHCH-1906", "A1EYI": "IHCH-1904", "A1EZZ": "Bavachalcone", "A1J83": "AB13-46A",
    "A1JU1": "BI-6229", "A1JUA": "ESG-2-36", "A1JUB": "EA-Ri-112", "A1JUH": "ESG-2-37",
    "A1JUJ": "EA-RK-110", "A1L11": "Pimavanserin", "A1L93": "GLPG1205", "A1L9K": "ZQ16",
    "A1LYD": "GLPG0974", "ADN": "Adenosine", "G4C": "Mevidalen (LY3154207)", "GBQ": "Aprepitant",
    "LDP": "Dopamine", "LSN": "Losartan", "P0G": "BI-167107", "P32": "Cyanopindolol", "SK0": "SKF81297",
    "ZMA": "ZM241385", "CA": "Calcium"}
# One component, photoisomers told apart by the title.
COMMON_NAMES_BY_STRUCTURE = {("9YH3", "A1BK1"): "cis-Azomorphine-3", ("9YH4", "A1BK1"): "trans-1-Azomorphine-3",
                             ("9YH5", "A1CWS"): "trans-2-Azomorphine-3"}


def component_name(pid: str, comp: dict) -> str:
    chem = comp["name"].capitalize() if comp["name"].isupper() else comp["name"]
    common = COMMON_NAMES_BY_STRUCTURE.get((pid, comp["comp_id"])) or COMMON_NAMES.get(comp["comp_id"])
    if not common or common.lower() == chem.lower() or comp["comp_id"] == "CA":
        return common or chem
    return f"{common} ({chem})"


def ligand_annotations(pid: str, comps: list[dict], others: list[dict]) -> list[dict]:
    """GPCRdb-shaped ligand records from what the PDB entry itself states (owner, 2026-11-30): every
    deposited component that is not a lipid, detergent, additive, glycan, solvent, nucleotide or lone
    ion, plus any the depositor marks as the subject of investigation (21LT calcium). The marker alone
    is not enough: 9U5F marks cholesterol and not l-SPD. Short polymer chains that are not a
    transducer, an antibody or a fusion partner are peptide ligands. The function is left "unknown"
    for the reviewer; the atlas draws such ligands with their contacts and gives them no role."""
    out, seen = [], set()
    skip = NOT_LIGAND_COMPONENTS | NOT_LIGAND_MARKED
    pool = [c for c in comps if c["comp_id"] not in skip
            and (c["subject_of_investigation"] or (c["formula_weight"] or 0) > 60)]
    for c in pool:
        if c["comp_id"] not in seen:
            seen.add(c["comp_id"])
            out.append({"PDB": c["comp_id"], "name": component_name(pid, c),
                        "function": "unknown", "type": "Small molecule"})
    for o in others:
        d = (o["description"] or "").lower()
        nanobody = pid in NANOBODY_LIGAND_STRUCTURES and ("nanobody" in d or d.startswith("nb"))
        if nanobody or ((o["length"] or 0) <= PEPTIDE_MAX and not set(o["uniprot"]) & TRANSDUCER_ACC
                        and not any(pt in d for pt in NOT_LIGAND_PATTERNS)):
            paper = LIGAND_NAMES.get((pid, o["polymer_entity"].split("_")[-1]))
            out.append({"name": f"{paper} ({o['description']})" if paper else o["description"],
                        "function": "unknown", "type": "Protein" if nanobody else "Peptide"})
    return out


GPCRDB_METHOD = {"ELECTRON MICROSCOPY": "Electron microscopy", "X-RAY DIFFRACTION": "X-ray diffraction"}

ENTRY_QUERY = """query($ids:[String!]!){entries(entry_ids:$ids){
 rcsb_id struct{title} rcsb_accession_info{initial_release_date deposit_date status_code}
 exptl{method} rcsb_entry_info{resolution_combined}
 rcsb_primary_citation{pdbx_database_id_DOI title}
 polymer_entities{rcsb_id
  entity_poly{pdbx_strand_id rcsb_sample_sequence_length rcsb_entity_polymer_type pdbx_seq_one_letter_code_can}
  rcsb_polymer_entity{pdbx_description pdbx_mutation}
  rcsb_entity_source_organism{scientific_name}
  rcsb_polymer_entity_container_identifiers{entity_id auth_asym_ids uniprot_ids}
  rcsb_polymer_entity_align{reference_database_name reference_database_accession
   aligned_regions{entity_beg_seq_id ref_beg_seq_id length}}
  rcsb_polymer_entity_annotation{annotation_id type}}
 nonpolymer_entities{nonpolymer_comp{chem_comp{id name type formula_weight}}
  rcsb_nonpolymer_entity_container_identifiers{auth_asym_ids}
  rcsb_nonpolymer_entity_annotation{type name}}}}"""


QUERY_KEY = hashlib.sha256(ENTRY_QUERY.encode()).hexdigest()[:8]     # a changed query is a new cache entry


def post_json(url: str, body: dict, key: str, refresh: bool):
    """POST with the same cache rule as Fetcher: a cached answer is used unless --refresh."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{key}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8")), retrieved_at(path)
    req = urllib.request.Request(url, json.dumps(body).encode(), {
        "Content-Type": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as fh:
        raw = fh.read()
    path.write_bytes(raw)
    return json.loads(raw.decode("utf-8")), utc_now()


def pfam_entries(refresh: bool):
    q = {"query": {"type": "group", "logical_operator": "and", "nodes": [
        {"type": "terminal", "service": "text", "parameters": {
            "attribute": "rcsb_polymer_entity_annotation.annotation_id",
            "operator": "exact_match", "value": PFAM}},
        {"type": "terminal", "service": "text", "parameters": {
            "attribute": "rcsb_polymer_entity_annotation.type",
            "operator": "exact_match", "value": "Pfam"}}]},
        "return_type": "entry", "request_options": {"return_all_hits": True}}
    d, when = post_json(SEARCH, q, f"search_{PFAM}", refresh)
    return sorted(r["identifier"] for r in d["result_set"]), when


def entry_metadata(ids: list[str], refresh: bool):
    out = []
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        d, _ = post_json(GRAPHQL, {"query": ENTRY_QUERY, "variables": {"ids": chunk}},
                         f"entries_{QUERY_KEY}_{chunk[0]}_{chunk[-1]}_{len(chunk)}", refresh)
        out += d["data"]["entries"]
    return {e["rcsb_id"]: e for e in out}


def uniprot_coverage(pe: dict) -> dict:
    """Residues of the entity aligned to each UniProt accession (RCSB's own alignment)."""
    cov = {}
    for a in pe.get("rcsb_polymer_entity_align") or []:
        if a.get("reference_database_name") != "UniProt":
            continue
        n = sum(r["length"] for r in a.get("aligned_regions") or [])
        cov[a["reference_database_accession"]] = cov.get(a["reference_database_accession"], 0) + n
    return cov


def identify_sequences(jobs: list[dict]) -> dict:
    if not jobs:
        return {}
    run = subprocess.run(["node", str(ROOT / "pipeline/universe/identify_sequences.mjs"), str(CATALOGUE)],
                         input=json.dumps(jobs), capture_output=True, text=True, check=True)
    return {r["key"]: r for r in json.loads(run.stdout)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    tax = json.loads((ROOT / "data/normalized/class_a_taxonomy.json").read_text(encoding="utf-8"))
    by_acc = {r["accession"]: r for r in tax["receptors"] if r.get("accession")}
    major_name = {n["source_id"]: n["name"] for n in tax["nodes"] if n["level"] == "major_family"}
    rfam_name = {n["source_id"]: n["name"] for n in tax["nodes"] if n["level"] == "receptor_family"}

    endpoints = json.loads((ROOT / "config/source_endpoints.json").read_text(encoding="utf-8"))["gpcrdb"]
    # The GPCRdb list is the atlas's frozen snapshot: --refresh renews the RCSB side only. Refreshing it
    # here replaced the snapshot the curation was reviewed against (2026-11-30, restored the same day).
    gf = Fetcher(ROOT / "data/cache/gpcrdb", "GPCRdb", timeout=120, retries=3, refresh=False)
    gpcrdb = gf.get_json(endpoints["base"] + endpoints["endpoints"]["structure_list"], "structure_list")
    if gpcrdb is None:
        print("FATAL: GPCRdb structure list unavailable", file=sys.stderr)
        return 2
    in_gpcrdb = {str(s["pdb_code"]).upper() for s in gpcrdb}      # every class: not "missing" if there

    pfam, searched_at = pfam_entries(args.refresh)
    gap = sorted(set(pfam) - in_gpcrdb)
    meta = entry_metadata(gap, args.refresh)

    # Receptor entities and their sequences, for the identification run.
    jobs, entities = [], {}
    for pid in gap:
        e = meta[pid]
        for pe in e["polymer_entities"] or []:
            ann = {a["annotation_id"] for a in pe.get("rcsb_polymer_entity_annotation") or []}
            if PFAM in ann:
                entities.setdefault(pid, []).append(pe)
                seq = (pe["entity_poly"].get("pdbx_seq_one_letter_code_can") or "").replace("\n", "")
                jobs.append({"key": pe["rcsb_id"], "sequence": seq})
    ident = identify_sequences(jobs)

    included, excluded = [], []
    for pid in gap:
        e = meta[pid]
        rel = (e["rcsb_accession_info"]["initial_release_date"] or "")[:10]
        method = (e["exptl"] or [{}])[0].get("method")
        if rel < RELEASED_FROM:
            excluded.append({"pdb_id": pid, "release_date": rel, "method": method,
                             "title": e["struct"]["title"],
                             "reason": f"released before {RELEASED_FROM} (scope: new structures only)"})
            continue

        receptors, flags = [], []
        for pe in entities.get(pid, []):
            ci = pe["rcsb_polymer_entity_container_identifiers"]
            accs = ci.get("uniprot_ids") or []
            cov = uniprot_coverage(pe)
            class_a = sorted((a for a in accs if a in by_acc), key=lambda a: (-cov.get(a, 0), a))
            others = [a for a in accs if a not in by_acc]
            idr = ident.get(pe["rcsb_id"]) or {}
            uni_entry = by_acc[class_a[0]]["receptor_entry_name"] if class_a else None
            # The sequence alone names a receptor when the site's gate would choose it; with the UniProt
            # accession as the second source, the first-ranked candidate is enough when it passes the
            # identity and coverage part of that gate (orthologues within 2 points, e.g. human and
            # mouse mu-opioid, are then told apart by the accession, not silently by the sequence).
            top = (idr.get("candidates") or [None])[0]
            seq_entry = (idr.get("decision") or {}).get("entry")
            if seq_entry is None and top and top["entry"] == uni_entry and top["gate_identity"] >= 0.90 \
                    and top["helices"] >= 7:
                seq_entry = top["entry"]
                flags.append("orthologue_told_apart_by_uniprot")
            receptors.append({
                "polymer_entity": pe["rcsb_id"], "entity_id": ci.get("entity_id"),
                "auth_asym_ids": ci.get("auth_asym_ids") or [],
                "description": pe["rcsb_polymer_entity"]["pdbx_description"],
                "mutation": pe["rcsb_polymer_entity"].get("pdbx_mutation"),
                "sequence_length": pe["entity_poly"]["rcsb_sample_sequence_length"],
                "uniprot": [{"accession": a, "aligned_residues": cov.get(a, 0),
                             "class_a_receptor": by_acc[a]["receptor_entry_name"] if a in by_acc else None,
                             "fusion_partner": FUSION.get(a)} for a in accs],
                "receptor_by_uniprot": uni_entry,
                "receptor_by_sequence": seq_entry,
                "sequence_identification": idr,
                "other_accessions": others,
            })
            if len(class_a) > 1:
                flags.append("chimeric_receptor_uniprot")
            if [a for a in others if a not in FUSION]:
                flags.append("unlisted_partner_accession")
            if seq_entry is None:
                flags.append("sequence_identification_not_automatic")
            elif uni_entry != seq_entry:
                flags.append("uniprot_sequence_disagree")
        chosen = receptors[0] if receptors else None
        if len({r["receptor_by_uniprot"] for r in receptors}) > 1:
            flags.append("several_receptor_entities")
        entry = chosen and (chosen["receptor_by_uniprot"] if chosen["receptor_by_uniprot"] == chosen["receptor_by_sequence"]
                            else chosen["receptor_by_uniprot"] or chosen["receptor_by_sequence"])
        rec = next((r for r in tax["receptors"] if r["receptor_entry_name"] == entry), None)
        chain = chosen["auth_asym_ids"][0] if chosen and chosen["auth_asym_ids"] else None
        if chosen and len(chosen["auth_asym_ids"]) > 1:
            flags.append("several_receptor_chains")

        others = [{"polymer_entity": pe["rcsb_id"], "auth_asym_ids":
                   pe["rcsb_polymer_entity_container_identifiers"].get("auth_asym_ids") or [],
                   "description": pe["rcsb_polymer_entity"]["pdbx_description"],
                   "length": pe["entity_poly"]["rcsb_sample_sequence_length"],
                   "uniprot": pe["rcsb_polymer_entity_container_identifiers"].get("uniprot_ids") or [],
                   "organism": [o["scientific_name"] for o in pe.get("rcsb_entity_source_organism") or []]}
                  for pe in e["polymer_entities"] or [] if pe not in entities.get(pid, [])]
        comps = [{"comp_id": n["nonpolymer_comp"]["chem_comp"]["id"],
                  "name": n["nonpolymer_comp"]["chem_comp"]["name"],
                  "type": n["nonpolymer_comp"]["chem_comp"]["type"],
                  "formula_weight": n["nonpolymer_comp"]["chem_comp"]["formula_weight"],
                  "auth_asym_ids": n["rcsb_nonpolymer_entity_container_identifiers"].get("auth_asym_ids") or [],
                  # The depositor's own statement that this component is what the structure is about
                  # (wwPDB "subject of investigation"): the positive source evidence for a ligand
                  # where GPCRdb has none. It says nothing about the ligand's function.
                  "subject_of_investigation": any(a.get("type") == "SUBJECT_OF_INVESTIGATION" for a in
                                                  n.get("rcsb_nonpolymer_entity_annotation") or [])}
                 for n in e.get("nonpolymer_entities") or []]
        doi = (e.get("rcsb_primary_citation") or {}).get("pdbx_database_id_DOI")

        # What a reviewer must decide: never inferred here.
        review = ["structural_state", "ligand_function"]
        if not entry or {"uniprot_sequence_disagree", "chimeric_receptor_uniprot",
                         "sequence_identification_not_automatic", "several_receptor_entities"} & set(flags):
            review.insert(0, "receptor_identity")
        if "several_receptor_chains" in flags:
            review.append("receptor_chain")

        included.append({
            "pdb_id": pid, "release_date": rel, "deposit_date": e["rcsb_accession_info"].get("deposit_date"),
            "method": method, "resolution": (e["rcsb_entry_info"].get("resolution_combined") or [None])[0],
            "title": e["struct"]["title"], "doi": doi,
            "receptor_entry": entry,
            "major_family_id": rec and rec["major_family_source_id"],
            "major_family_name": rec and major_name.get(rec["major_family_source_id"]),
            "receptor_family_id": rec and rec["receptor_family_source_id"],
            "receptor_family_name": rec and rfam_name.get(rec["receptor_family_source_id"]),
            "receptor_entities": receptors, "other_polymers": others, "nonpolymer_components": comps,
            "flags": sorted(set(flags)), "human_review_required": review,
            # The record the universe builder takes in GPCRdb's place. Only what the PDB states: the
            # ligands it names (function unknown); the state is left empty for the reviewer.
            "structure_record": {
                "pdb_code": pid, "protein": entry, "family_path": rec and rec["source_family_path"],
                "species": rec and rec["species"], "preferred_chain": chain,
                "resolution": (e["rcsb_entry_info"].get("resolution_combined") or [None])[0],
                "type": GPCRDB_METHOD.get(method, method), "state": None,
                "publication": f"https://dx.doi.org/{doi}" if doi else None,
                "signalling_protein": None, "ligands": ligand_annotations(pid, comps, others) or None,
                "class": "Class A (Rhodopsin)", "source": "rcsb_only"},
        })

    counts = {"pfam_entries": len(pfam), "gpcrdb_structures": len(in_gpcrdb), "missing_from_gpcrdb": len(gap),
              "included": len(included), "excluded": len(excluded),
              "receptor_identity_review": sum("receptor_identity" in r["human_review_required"] for r in included)}
    art = write_json(ROOT / "data/normalized/rcsb_supplement.json", {
        "schema_version": "1.0.0", "generated_at": utc_now(),
        "scope": {"pfam": PFAM, "released_from": RELEASED_FROM,
                  "rule": "PDB entries with a Pfam PF00001 entity that GPCRdb (any class) does not list"},
        "sources": {"rcsb_search": SEARCH, "rcsb_graphql": GRAPHQL, "searched_at": searched_at,
                    "gpcrdb_structure_list": endpoints["base"] + endpoints["endpoints"]["structure_list"],
                    "catalogue": str(CATALOGUE.relative_to(ROOT))},
        "counts": counts, "structures": included, "excluded": excluded})
    print(json.dumps({"counts": counts, "sha": art["content_sha256"][:16]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
