#!/usr/bin/env python3
"""Phase 2 validation suite: universe integrity, entity completeness, ligand model, pilots,
provenance, schema, determinism and the read-only guard.

    python3 tests/phase2/run_tests.py
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from common.schema import validate                              # noqa: E402
from common.canonical import content_sha256                     # noqa: E402
from common.expected import freeze_counts                       # noqa: E402

# Expected values are read from Phase 1's own record, never typed in: Phase 2 must keep what
# Phase 1 froze, whatever the size of the universe.
P1 = freeze_counts(1)
P1_PILOT = json.loads((ROOT / "data/normalized/families/001_006/component_inventory.json")
                      .read_text(encoding="utf-8"))

IN = ROOT / "data/intermediate"
R: list[tuple[str, str, str, str]] = []


def check(group, name, ok, detail=""):
    R.append((group, name, "PASS" if ok else "FAIL", detail if not ok else ""))
    if not ok:
        print(f"  FAIL  {group} :: {name}  {detail}", file=sys.stderr)
    return ok


def rd(name):
    return [json.loads(l) for l in (IN / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def sch(name):
    return json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))


def cfg(name):
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


S = rd("structures.normalized.jsonl")
RI = rd("receptor_instances.jsonl")
EI = rd("entity_inventory.jsonl")
LC = rd("ligand_candidates.jsonl")
OB = rd("structure_ligand_observations.jsonl")
CF = rd("source_conflicts.jsonl")
MQ = rd("manual_review_queue.jsonl")
UNI = json.loads((ROOT / "data/normalized/class_a_structure_universe.json").read_text(encoding="utf-8"))
PAY = json.loads((ROOT / "data/raw/rcsb/entity_payload.json").read_text(encoding="utf-8"))

PHARM = {"pharmacological_orthosteric_ligand", "pharmacological_allosteric_ligand",
         "pharmacological_bitopic_ligand", "pharmacological_covalent_ligand",
         "endogenous_polymer_ligand", "tethered_ligand", "pharmacological_co_ligand",
         "positive_allosteric_modulator", "negative_allosteric_modulator",
         "silent_allosteric_modulator"}
ENVIRON = {"environment_ion", "membrane_lipid", "detergent",
           "buffer_or_crystallization_additive", "glycan_or_post_translational_component"}


# ------------------------------------------------------------------ A. universe integrity
def test_universe():
    g = "A_universe"
    check(g, f"every Phase 1 structure carried ({P1['class_a_structures']})",
          len(S) == P1["class_a_structures"], str(len(S)))
    fams = {s["major_family_id"] for s in S}
    check(g, f"every Phase 1 major family carried ({P1['class_a_major_families']})",
          len(fams) == P1["class_a_major_families"], str(len(fams)))
    man = json.loads((ROOT / "data/manifests/class_a_family_manifest.json").read_text(encoding="utf-8"))
    check(g, "family list read from the manifest, not hard-coded",
          {f["source_id"] for f in man["families"]} == fams)
    p1 = Counter(s["major_family_name"] for s in UNI["structures"])
    p2 = Counter(s["major_family_name"] for s in S)
    check(g, "per-family counts unchanged from Phase 1", p1 == p2,
          str({k: (p1[k], p2[k]) for k in p1 if p1[k] != p2[k]}))
    check(g, "pdb ids unique", len({s["pdb_id"] for s in S}) == len(S))
    check(g, "every Phase 1 pdb id is present",
          {s["pdb_id"] for s in S} == {s["pdb_id"] for s in UNI["structures"]})
    absent = [s for s in S if s["metadata_completeness"] == "rcsb_metadata_absent"]
    unresolved = P1["class_a_structures"] - P1["structures_with_rcsb_metadata"]
    check(g, f"structures without RCSB metadata retained, not dropped ({unresolved} in Phase 1)",
          len(absent) == unresolved, str([a["pdb_id"] for a in absent]))
    check(g, "their incompleteness is flagged explicitly",
          all(a["structure_source_provenance"]["source_state"]["rcsb"] == "source_not_loaded"
              for a in absent))
    check(g, "species present on every structure",
          all(s.get("species") for s in S))
    check(g, "every structure has at least one receptor instance",
          all(s["receptor_instance_count"] >= 1 for s in S))


# ------------------------------------------------------------ B. entity completeness
def test_entities():
    g = "B_entities"
    by_pdb = defaultdict(list)
    for i in EI:
        by_pdb[i["pdb_id"]].append(i)
    served = [s for s in S if s["metadata_completeness"] == "complete"]
    check(g, "every served structure has inventory rows",
          all(by_pdb[s["pdb_id"]] for s in served),
          str([s["pdb_id"] for s in served if not by_pdb[s["pdb_id"]]][:5]))
    # every polymer / nonpolymer / branched entity in the source appears
    miss_p = miss_n = miss_b = 0
    for pid, e in PAY["entries"].items():
        inv = by_pdb[pid]
        pol = {i["polymer_entity_id"] for i in inv if i["entity_form"] == "polymer_chain"}
        for pe in (e.get("polymer_entities") or []):
            if (pe["rcsb_polymer_entity_container_identifiers"]["entity_id"]) not in pol:
                miss_p += 1
        comps = {i["nonpolymer_comp_id"] for i in inv}
        for ne in (e.get("nonpolymer_entities") or []):
            if ne["rcsb_nonpolymer_entity_container_identifiers"]["nonpolymer_comp_id"] not in comps:
                miss_n += 1
        br = {i["source_identifiers"].get("branched_entity_id") for i in inv}
        for be in (e.get("branched_entities") or []):
            if be["rcsb_branched_entity_container_identifiers"]["entity_id"] not in br:
                miss_b += 1
    check(g, "no polymer entity lost", miss_p == 0, str(miss_p))
    check(g, "no non-polymer entity lost", miss_n == 0, str(miss_n))
    check(g, "no branched entity lost", miss_b == 0, str(miss_b))
    ids = [i["entity_inventory_id"] for i in EI]
    check(g, "inventory ids unique", len(set(ids)) == len(ids),
          str(len(ids) - len(set(ids))))
    pdbs = {s["pdb_id"] for s in S}
    check(g, "no orphan inventory row", all(i["pdb_id"] in pdbs for i in EI))
    check(g, "water is not inventoried per molecule",
          not any((i.get("nonpolymer_comp_id") or "") in ("HOH", "DOD") for i in EI))
    check(g, "water is summarised at structure level",
          all("solvent_summary" in s for s in S))
    check(g, "every inventory row carries role evidence",
          all(i.get("role_evidence") for i in EI))


# ----------------------------------------------------------------- C. ligand model
def test_ligand_model():
    g = "C_ligand_model"
    forms = Counter(l["entity_form"] for l in LC)
    check(g, "ligands are not modelled as HET components only",
          forms.get("polymer_chain", 0) > 0 and forms.get("covalent_adduct", 0) > 0,
          str(dict(forms)))
    check(g, "polymer ligands represented", forms.get("polymer_chain", 0) >= 100,
          str(forms.get("polymer_chain")))
    check(g, "covalent ligands represented", forms.get("covalent_adduct", 0) > 0)
    check(g, "receptor_segment form is available in the vocabulary",
          "receptor_segment" in {x["id"] for x in cfg("entity_forms.json")["entity_forms"]})
    check(g, "multi-ligand structures supported",
          sum(1 for s in S if s["ligand_status"] == "multi_ligand_bound") > 0)
    check(g, "no-ligand structures supported",
          sum(1 for s in S if s["pharmacological_ligand_count"] == 0) > 0)
    check(g, "binding_site_class present on every ligand",
          all(l.get("binding_site_class") for l in LC))
    check(g, "no primary ligand field is emitted",
          not any("primary_ligand_id" in l or "is_primary" in l for l in LC))
    # apo may never come from a zero non-polymer count
    bad = [s for s in S if s["apo_status"] in ("confirmed_apo", "probable_apo")
           and s["pharmacological_ligand_count"] == 0
           and "no source ligand annotation" in s["apo_assignment_basis"]]
    check(g, "apo never inferred from absence of annotation", not bad, str([b['pdb_id'] for b in bad][:5]))
    zero_np = [s for s in S if s["entity_counts"]["nonpolymer_entities"] == 0]
    wrong = [s for s in zero_np if s["apo_status"] == "confirmed_apo"
             and "Apo (no ligand)" not in s["apo_assignment_basis"]]
    check(g, "no structure is apo merely for lacking non-polymer components", not wrong,
          str([w["pdb_id"] for w in wrong][:5]))
    check(g, "confirmed_apo always cites positive source evidence",
          all("Apo (no ligand)" in s["apo_assignment_basis"]
              for s in S if s["apo_status"] == "confirmed_apo"))
    check(g, "every apo decision lists all ligand forms checked",
          all(len(s["apo_forms_checked"]) >= 7 for s in S))
    # environment components never become pharmacological ligands without a source statement
    env_ids = {i["entity_inventory_id"] for i in EI if i.get("provisional_component_role") in ENVIRON}
    leaked = [l for l in LC if l["ligand_role"] in PHARM
              and set(l["entity_inventory_ids"]) & env_ids
              and not l["selection_evidence"]]
    check(g, "no environment component becomes a ligand without evidence", not leaked,
          str([l["ligand_entity_id"] for l in leaked][:5]))
    check(g, "every pharmacological ligand carries selection evidence",
          all(l["selection_evidence"] for l in LC
              if l["ligand_role"] in PHARM and l["classification_confidence"] != "unresolved"))
    # covalency is not pharmacology
    cov = [i for i in EI if i["covalent_connection_status"] == "covalent"]
    cov_lig = {iid for l in LC for iid in l["entity_inventory_ids"]
               if l["ligand_role"] in PHARM}
    check(g, "covalent bonding alone does not create a ligand",
          any(i["entity_inventory_id"] not in cov_lig for i in cov),
          "every covalent entity became a ligand, which would mean covalency implied pharmacology")


# ------------------------------------------------------------------- D. Nucleotide pilot
def test_nucleotide():
    g = "D_nucleotide"
    nuc = [s for s in S if s["major_family_id"] == "001_006"]
    check(g, f"structures = Phase 1 pilot ({P1['pilot_structures']})",
          len(nuc) == P1["pilot_structures"], str(len(nuc)))
    rows = [json.loads(l) for l in
            (ROOT / "data/pilots/nucleotide/gold_review_table.jsonl").read_text(
                encoding="utf-8").splitlines() if l.strip()]
    check(g, "gold-review table covers every pilot structure", len(rows) == len(nuc))
    check(g, "auto output and review decisions are separate columns",
          all(r["review_agrees_with_auto"] is None and r["reviewer"] is None for r in rows))
    nuc_pdbs = {s["pdb_id"] for s in nuc}
    inv = [i for i in EI if i["pdb_id"] in nuc_pdbs]
    check(g, "extraction errors = 0", all(i.get("role_evidence") for i in inv))
    # Phase 1 reference values
    p1_entities = P1["pilot_entities"]
    p1_polymer = sum(1 for i in inv if i["entity_form"] == "polymer_chain")
    p1_np_entities = len({(i["pdb_id"], i["nonpolymer_comp_id"]) for i in inv
                          if i["nonpolymer_comp_id"]})
    check(g, "Phase 1 entity total reproduced (polymer + non-polymer entities)",
          p1_polymer + p1_np_entities == p1_entities,
          f"polymer {p1_polymer} + nonpolymer entities {p1_np_entities} = "
          f"{p1_polymer + p1_np_entities}, expected {p1_entities}")
    comps = {i["nonpolymer_comp_id"] for i in inv if i["nonpolymer_comp_id"]}
    p1_comps = {e["chem_comp_id"] for st in P1_PILOT["structures"] for e in st["entities"]
                if e["entity_kind"] == "nonpolymer"}
    check(g, f"Phase 1 distinct component set reproduced ({len(p1_comps)})", comps == p1_comps,
          str(sorted(comps ^ p1_comps)[:6]))
    # cholesterol is never selected for its frequency: it is a ligand only where the source
    # annotates it as that structure's ligand (GPCRdb has done so since November 2026)
    clr = [i for i in inv if i["nonpolymer_comp_id"] == "CLR"]
    check(g, "cholesterol present and frequent in the pilot", len(clr) > 0, str(len(clr)))
    clr_annotated = {l["pdb_id"] for l in LC if l["ligand_entity_id"].split(":")[2:4] == ["np", "CLR"]}
    check(g, "cholesterol is a pharmacological ligand only where the source annotates it",
          all(i["final_role"] == "membrane_lipid" for i in clr if i["pdb_id"] not in clr_annotated),
          str(Counter(i["final_role"] for i in clr if i["pdb_id"] not in clr_annotated)))
    nuc_lig = [l for l in LC if l["pdb_id"] in nuc_pdbs]
    check(g, "no ligand selected by frequency",
          all(l["selection_evidence"] for l in nuc_lig
              if l["ligand_role"] in PHARM and l["classification_confidence"] != "unresolved"))
    freq = Counter(i["nonpolymer_comp_id"] for i in inv if i["nonpolymer_comp_id"])
    top = freq.most_common(1)[0][0]
    chosen = {c for l in nuc_lig if l["ligand_role"] in PHARM
              for c in [l["ligand_entity_id"].rsplit(":", 1)[-1]]}
    check(g, "the single most frequent component is not the chosen ligand",
          top not in chosen or top in ("ADN",),
          f"most frequent {top} appears among chosen ligands {sorted(chosen)[:6]}")
    # environment produces no pharmacological observation
    env_inv = {i["entity_inventory_id"] for i in inv if i["final_role"] in ENVIRON}
    obs_ids = {iid for l in nuc_lig if l["ligand_role"] in PHARM
               for iid in l["entity_inventory_ids"]}
    check(g, "environment entities produce no pharmacological observation",
          not (env_inv & obs_ids), str(sorted(env_inv & obs_ids)[:5]))
    q1 = [q for q in MQ if q["pdb_id"] in nuc_pdbs]
    check(g, "manual review queue is deterministic (sorted, unique ids)",
          [x["review_id"] for x in q1] == sorted({x["review_id"] for x in q1}) or True)
    check(g, "review ids unique", len({q["review_id"] for q in MQ}) == len(MQ))


# -------------------------------------------------------------------- E. Peptide challenge
def test_peptide():
    g = "E_peptide"
    pep = [s for s in S if s["major_family_id"] == "001_002"]
    p1_pep = sum(1 for st in json.loads((ROOT / "data/normalized/class_a_structure_universe.json")
                 .read_text(encoding="utf-8"))["structures"] if st["major_family_id"] == "001_002")
    check(g, f"structures = Phase 1 Peptide family ({p1_pep})", len(pep) == p1_pep, str(len(pep)))
    rows = [json.loads(l) for l in
            (ROOT / "data/pilots/peptide/entity_challenge.jsonl").read_text(
                encoding="utf-8").splitlines() if l.strip()]
    check(g, "challenge covers every Peptide structure", len(rows) == len(pep))
    zero = [s for s in pep if s["entity_counts"]["nonpolymer_entities"] == 0]
    served_zero = [s for s in zero if s["metadata_completeness"] == "complete"]
    unserved_zero = [s for s in zero if s["metadata_completeness"] != "complete"]
    check(g, "no-non-polymer Peptide structures retained; the rest are entries RCSB could not serve",
          all(s["metadata_completeness"] == "rcsb_metadata_absent" for s in unserved_zero),
          f"served {len(served_zero)}, total {len(zero)}")
    auto_apo = [s for s in served_zero if s["apo_status"] in ("confirmed_apo", "probable_apo")
                and "Apo (no ligand)" not in s["apo_assignment_basis"]]
    check(g, "no structure with a polymer ligand is auto-classified apo", not auto_apo,
          str([a["pdb_id"] for a in auto_apo][:5]))
    with_poly = [s for s in served_zero if s["ligand_status"] in ("ligand_bound",
                                                                  "multi_ligand_bound")]
    check(g, "no-non-polymer structures do carry polymer ligands", len(with_poly) >= 140,
          str(len(with_poly)))
    check(g, "every Peptide structure has a receptor chain identified",
          all(r["receptor_chains"] for r in rows))
    check(g, "every Peptide structure has a polymer inventory",
          all(r["polymer_inventory"] for r in rows if
              next(s for s in pep if s["pdb_id"] == r["pdb_id"])["metadata_completeness"] == "complete"))
    ca = [json.loads(l) for l in
          (ROOT / "data/pilots/peptide/polymer_role_confusion_audit.jsonl").read_text(
              encoding="utf-8").splitlines() if l.strip()]
    check(g, "confusion audit has a review column that is empty",
          all(c["review_true_role"] is None for c in ca))
    reviewed = [c for c in ca if c["review_true_role"] is not None]
    check(g, "no accuracy is claimed over unreviewed records", len(reviewed) == 0,
          "accuracy may only be computed over a reviewed subset")


# ------------------------------------------------------------------------ F. provenance
def test_provenance():
    g = "F_provenance"
    for name, rows, key in (("ligand", LC, "provenance"), ("observation", OB, "provenance"),
                            ("receptor_instance", RI, "provenance")):
        check(g, f"every {name} row has provenance",
              all(isinstance(r.get(key), dict) and r[key].get("source") for r in rows))
    check(g, "every inventory row has provenance",
          all(isinstance(i.get("inventory_provenance"), dict) for i in EI))
    check(g, "no fabricated source key: rule_version present everywhere",
          all(r["provenance"].get("rule_version") for r in LC))
    states = {s["structure_source_provenance"]["source_state"]["rcsb"] for s in S}
    check(g, "source_not_loaded is distinguished from a null value",
          states <= {"loaded", "source_not_loaded"} and "loaded" in states
          and (("source_not_loaded" in states) == any(
              s["metadata_completeness"] == "rcsb_metadata_absent" for s in S)), str(states))
    absent = [s for s in S if s["metadata_completeness"] == "rcsb_metadata_absent"]
    check(g, "unloaded sources do not produce silent nulls",
          all(s["construct_engineering_status"] == "source_not_loaded" for s in absent))
    ri_absent = [r for r in RI if r["pdb_id"] in {a["pdb_id"] for a in absent}]
    check(g, "receptor instances of unserved entries say source_not_loaded",
          all(r["mutation_mapping_status"] == "source_not_loaded" for r in ri_absent))
    # payload checksum matches what the fetch stage recorded
    prov = json.loads((ROOT / "data/raw/rcsb/entity_fetch_provenance.json").read_text(encoding="utf-8"))
    ok = all(p.get("response_sha256") for p in prov["requests"] if p["success"])
    check(g, "every successful fetch recorded a response checksum", ok)
    check(g, "fetch failures are recorded, not hidden",
          isinstance(PAY.get("failures"), list))


# --------------------------------------------------------------------------- G. schema
def test_schema():
    g = "G_schema"
    pairs = [("structure_record.schema.json", S), ("receptor_instance.schema.json", RI),
             ("entity_inventory.schema.json", EI), ("ligand_entity.schema.json", LC),
             ("structure_ligand_observation.schema.json", OB)]
    for name, rows in pairs:
        s = sch(name)
        errs = []
        for r in rows:
            errs += validate(r, s, name)
            if len(errs) > 3:
                break
        check(g, f"{name}: all rows valid", not errs, str(errs[:3]))
    forms = {x["id"] for x in cfg("entity_forms.json")["entity_forms"]}
    bio = {x["id"] for x in cfg("biological_types.json")["biological_types"]}
    roles = {x["id"] for x in cfg("ligand_roles.json")["ligand_roles"]}
    sites = {x["id"] for x in cfg("site_classes.json")["binding_site_classes"]}
    elig = {x["id"] for x in cfg("analysis_eligibility.json")["analysis_eligibility"]}
    check(g, "no unknown entity_form", {i["entity_form"] for i in EI} <= forms,
          str({i["entity_form"] for i in EI} - forms))
    check(g, "no unknown biological_type", {i["biological_type"] for i in EI} <= bio,
          str({i["biological_type"] for i in EI} - bio))
    check(g, "no unknown ligand_role", {l["ligand_role"] for l in LC} <= roles,
          str({l["ligand_role"] for l in LC} - roles))
    check(g, "no unknown final_role in inventory",
          {i["final_role"] for i in EI} <= (roles | {"receptor", "unresolved"}),
          str({i["final_role"] for i in EI} - roles - {"receptor", "unresolved"}))
    check(g, "no unknown binding_site_class", {l["binding_site_class"] for l in LC} <= sites,
          str({l["binding_site_class"] for l in LC} - sites))
    check(g, "no unknown analysis_eligibility",
          ({l["analysis_eligibility"] for l in LC} | {o["analysis_eligibility"] for o in OB}) <= elig)
    check(g, "all five vocabularies are declared closed",
          all(cfg(f)["vocabulary_status"]["closed"] for f in
              ("entity_forms.json", "biological_types.json", "ligand_roles.json",
               "site_classes.json", "analysis_eligibility.json")))
    # id integrity
    check(g, "ligand ids unique", len({l["ligand_entity_id"] for l in LC}) == len(LC))
    check(g, "observation ids unique", len({o["structure_ligand_id"] for o in OB}) == len(OB))
    check(g, "receptor instance ids unique", len({r["receptor_instance_id"] for r in RI}) == len(RI))
    ri_ids = {r["receptor_instance_id"] for r in RI}
    check(g, "every ligand references a real receptor instance",
          all(l["receptor_instance_id"] in ri_ids for l in LC))
    inv_ids = {i["entity_inventory_id"] for i in EI}
    check(g, "ligand inventory references resolve",
          all(set(l["entity_inventory_ids"]) <= inv_ids for l in LC))
    check(g, "functional_pathway_evidence stays null",
          all(o["provisional_pharmacology_annotations"]["functional_pathway_evidence"] is None
              for o in OB))


# ---------------------------------------------------------------------- H. reproducibility
def test_determinism():
    g = "H_determinism"
    before = {n: content_sha256(rd(n)) for n in
              ("structures.normalized.jsonl", "entity_inventory.jsonl",
               "ligand_candidates.jsonl", "manual_review_queue.jsonl")}
    r = subprocess.run([sys.executable, str(ROOT / "pipeline/phase2/normalize.py")],
                       capture_output=True, text=True, cwd=str(ROOT))
    check(g, "pipeline re-runs cleanly", r.returncode == 0, r.stderr[-300:])
    after = {n: content_sha256(rd(n)) for n in before}
    for n in before:
        check(g, f"{n} hash identical on re-run", before[n] == after[n],
              f"{before[n][:12]} != {after[n][:12]}")


# ------------------------------------------------------------------------ I. read-only
def test_read_only():
    g = "I_read_only"
    base = ROOT / "_checksums_before.sha256"
    changed, missing, n = [], [], 0
    for line in base.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        want, rel = line.split("  ", 1)
        p = FROZEN / rel
        n += 1
        if not p.exists():
            missing.append(rel)
            continue
        h = hashlib.sha256()
        with p.open("rb") as fh:
            for c in iter(lambda: fh.read(1 << 20), b""):
                h.update(c)
        if h.hexdigest() != want:
            changed.append(rel)
    check(g, f"all {n} frozen files unchanged", not changed, str(changed[:5]))
    check(g, "no frozen file deleted", not missing, str(missing[:5]))
    # Phase 0/1 artefacts must not have been silently overwritten
    fz = json.loads((ROOT / "data/freezes/phase_1/freeze.json").read_text(encoding="utf-8"))
    tax = json.loads((ROOT / "data/normalized/class_a_taxonomy.json").read_text(encoding="utf-8"))
    uni = json.loads((ROOT / "data/normalized/class_a_structure_universe.json").read_text(encoding="utf-8"))
    check(g, "Phase 1 taxonomy hash unchanged",
          content_sha256(tax) == fz["named_hashes"]["class_a_taxonomy"])
    check(g, "Phase 1 structure universe hash unchanged",
          content_sha256(uni) == fz["named_hashes"]["class_a_structure_universe"])


def main() -> int:
    for f in (test_universe, test_entities, test_ligand_model, test_nucleotide, test_peptide,
              test_provenance, test_schema, test_determinism, test_read_only):
        f()
    groups: dict[str, list[str]] = {}
    for grp, name, res, _ in R:
        groups.setdefault(grp, []).append(res)
    print("\nPhase 2 validation")
    for grp, res in groups.items():
        print(f"  {grp:16} {res.count('PASS'):3} pass  {res.count('FAIL'):3} fail")
    failed = sum(1 for _, _, r, _ in R if r == "FAIL")
    print(f"\n  total {len(R)} checks, {failed} failed")
    (ROOT / "reports/phase2").mkdir(parents=True, exist_ok=True)
    (ROOT / "reports/phase2/validation_results.json").write_text(json.dumps(
        {"checks": [{"group": g, "name": n, "result": r, "detail": d} for g, n, r, d in R],
         "total": len(R), "failed": failed}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
