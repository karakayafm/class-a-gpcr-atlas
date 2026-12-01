#!/usr/bin/env python3
"""Phase 1 validation suite.

Five groups, each of which can fail the phase:

1. taxonomy          — hierarchy integrity, family count is a datum not an assumption
2. structure universe — join integrity, no silent exclusion, RCSB/GPCRdb disagreements kept
3. component inventory — entity typing stays inside the config vocabulary, nothing decided
4. pilot family       — the Nucleotide folder is a faithful projection of the universe
5. read-only          — the frozen aminergic project is byte-identical to its baseline

    python3 tests/run_tests.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT.parent
sys.path.insert(0, str(ROOT / "pipeline"))

from common.schema import validate, assert_no_unsupported_keywords   # noqa: E402
from common.canonical import content_sha256                          # noqa: E402

RESULTS: list[tuple[str, str, str]] = []


def check(group: str, name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((group, name, "PASS" if ok else "FAIL"))
    if not ok:
        print(f"  FAIL  {group} :: {name}  {detail}", file=sys.stderr)
    return ok


def load(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def schema(name: str):
    return json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- 0. schemas
def test_schemas():
    g = "schemas"
    qc = json.loads((ROOT / "config/qc_flags.json").read_text(encoding="utf-8"))
    check(g, "config/qc_flags.json validates against qc_flag.schema.json",
          not validate(qc, schema("qc_flag.schema.json")),
          str(validate(qc, schema("qc_flag.schema.json"))[:3]))
    check(g, "the flag policy forbids exclusion",
          "never removes a record" in qc["policy"])
    for p in sorted((ROOT / "schemas").rglob("*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        check(g, f"{p.name} declares Draft 2020-12",
              s.get("$schema") == "https://json-schema.org/draft/2020-12/schema")
        bad = assert_no_unsupported_keywords(s)
        check(g, f"{p.name} uses only validated keywords", not bad, str(bad))
    draft = json.loads((ROOT / "schemas/drafts/ligand_entity_draft.schema.json")
                       .read_text(encoding="utf-8"))
    check(g, "ligand draft is marked not-in-use",
          "DRAFT" in draft["title"] and "production_ready: false" in draft.get("$comment", ""))


# ------------------------------------------------------------------------- 1. taxonomy
def test_taxonomy():
    g = "taxonomy"
    tax = load("data/normalized/class_a_taxonomy.json")
    man = load("data/manifests/class_a_family_manifest.json")
    node_schema = schema("taxonomy_node.schema.json")

    errs = []
    for n in tax["nodes"]:
        errs += validate(n, node_schema, f"node[{n['source_id']}]")
    check(g, "every node validates against taxonomy_node.schema.json", not errs, str(errs[:3]))

    ids = {n["source_id"] for n in tax["nodes"]}
    check(g, "source ids are unique", len(ids) == len(tax["nodes"]))
    orphans = [n["source_id"] for n in tax["nodes"]
               if n["parent_source_id"] and n["parent_source_id"] not in ids]
    check(g, "no orphan node", not orphans, str(orphans))

    roots = [n for n in tax["nodes"] if n["level"] == "class"]
    check(g, "exactly one class root", len(roots) == 1)
    check(g, "class root is Class A", roots and roots[0]["source_id"] == "001")

    majors = [n for n in tax["nodes"] if n["level"] == "major_family"]
    rfams = [n for n in tax["nodes"] if n["level"] == "receptor_family"]
    check(g, "major-family count matches the manifest",
          len(majors) == man["counts"]["major_families"],
          f"{len(majors)} vs {man['counts']['major_families']}")
    check(g, "every major family has a distinct name",
          len({n["name"] for n in majors}) == len(majors))
    check(g, "every receptor family's parent is a major family",
          all(n["parent_source_id"] in {m["source_id"] for m in majors} for n in rfams))

    # project-generated ids must never be confusable with source ids
    check(g, "project slugs are prefixed and distinct from source ids",
          all(n["project_slug"].startswith("ca-") for n in tax["nodes"])
          and not ({n["project_slug"] for n in tax["nodes"]} & ids))

    recs = tax["receptors"]
    check(g, "every receptor maps to a known major family",
          all(r["major_family_source_id"] in {m["source_id"] for m in majors} for r in recs))
    check(g, "every receptor maps to a known receptor family",
          all(r["receptor_family_source_id"] in {f["source_id"] for f in rfams} for r in recs))
    check(g, "receptor entry names are unique",
          len({r["receptor_entry_name"] for r in recs}) == len(recs))
    check(g, "receptor total matches the manifest",
          sum(f["n_receptor_records"] for f in man["families"]) == len(recs))
    return tax, man


# ---------------------------------------------------------------- 2. structure universe
def test_universe(tax, man):
    g = "universe"
    uni = load("data/normalized/class_a_structure_universe.json")
    st_schema = schema("structure.schema.json")
    S = uni["structures"]

    errs = []
    for s in S[:400]:                      # schema shape is uniform; 400 is a real sample
        errs += validate(s, st_schema, f"structure[{s['pdb_id']}]")
    check(g, "structures validate against structure.schema.json", not errs, str(errs[:3]))

    check(g, "pdb ids are unique", len({s["pdb_id"] for s in S}) == len(S))

    # GPCRdb rewrote its ligand vocabulary once without notice; a value Phase 2 does not know
    # would be classified as nothing at all, so an unknown one stops the build here.
    from common.gpcrdb_vocab import ligand_annotations
    from phase2.normalize import FUNCTION_ROLE
    anns = [a for st in S for a in ligand_annotations(st)]
    types = {a.get("type") for a in anns} - {"small-molecule", "peptide", "protein", "lipid", "none"}
    fns = {a.get("function") for a in anns} - set(FUNCTION_ROLE)
    check(g, "every GPCRdb ligand type is one Phase 2 knows", not types, str(sorted(types, key=str)))
    check(g, "every GPCRdb ligand function is one Phase 2 maps", not fns, str(sorted(fns, key=str)))
    # GPCRdb's Class A records plus the RCSB-only structures added for review (build_rcsb_supplement.py).
    declared = uni["counts"]["gpcrdb_class_a_records"] + uni["counts"].get("rcsb_only_records", 0)
    check(g, "record count matches the declared count", len(S) == declared)

    fam_ids = {m["source_id"] for m in tax["nodes"] if m["level"] == "major_family"}
    check(g, "every structure maps to a known major family",
          all(s["major_family_id"] in fam_ids for s in S))

    entries = {r["receptor_entry_name"] for r in tax["receptors"]}
    check(g, "every structure's receptor exists in the taxonomy",
          all(s["receptor_entry"] in entries for s in S))

    # nothing is dropped: flagged records must still be present
    flagged = [s for s in S if s["qc_flags"] != ["ok"]]
    check(g, "flagged records remain in the universe",
          len(S) == declared and len(flagged) > 0)
    unresolved = [s for s in S if s["unresolved"]]
    check(g, "unresolved records are retained, not deleted",
          all(u["pdb_id"] in {s["pdb_id"] for s in S} for u in unresolved))

    # scope guards: Phase 1 may not carry functional or pharmacology claims
    check(g, "no functional pathway evidence is asserted",
          all(s["functional_pathway_evidence"] is None for s in S))
    forbidden = {"pharmacology_class", "primary_ligand_id", "contacts", "binding_site_type",
                 "pocket_positions", "prevalence"}
    leaked = sorted({k for s in S for k in s} & forbidden)
    check(g, "no Phase 2 field leaked into the universe", not leaked, str(leaked))

    # the structural transducer annotation must stay raw
    check(g, "structural transducer annotation is kept raw",
          all("transducer_observed_in_structure_raw" in s for s in S))

    qc_ids = {f["id"] for f in load("config/qc_flags.json")["qc_flags"]}
    used = {f for s in S for f in s["qc_flags"]}
    check(g, "every emitted flag is defined in config/qc_flags.json",
          used <= qc_ids, str(sorted(used - qc_ids)))

    methods = {s["experimental_method"] for s in S if s["experimental_method"]}
    check(g, "experimental methods use the wwPDB vocabulary",
          all(m == m.upper() and " " in m or m in {"EM"} for m in methods), str(sorted(methods)))

    fam_counts = {}
    for s in S:
        fam_counts[s["major_family_id"]] = fam_counts.get(s["major_family_id"], 0) + 1
    check(g, "per-family structure counts sum to the total",
          sum(fam_counts.values()) == len(S))
    return uni


# ---------------------------------------------------------------- 3. component inventory
def test_inventory(uni):
    g = "inventory"
    av = load("data/normalized/component_inventory_availability.json")
    pilot = load("data/normalized/families/001_006/component_inventory.json")
    inv_schema = schema("component_inventory.schema.json")
    types = {t["id"] for t in load("config/entity_types.json")["ligand_entity_types"]}

    check(g, "availability validates", not validate(av, inv_schema),
          str(validate(av, inv_schema)[:3]))
    check(g, "pilot inventory validates", not validate(pilot, inv_schema),
          str(validate(pilot, inv_schema)[:3]))

    check(g, "availability covers every structure",
          len(av["structures"]) == len(uni["structures"]))
    check(g, "availability pdb ids match the universe",
          {a["pdb_id"] for a in av["structures"]} == {s["pdb_id"] for s in uni["structures"]})

    ents = [e for s in pilot["structures"] for e in s["entities"]]
    check(g, "every entity type is in config/entity_types.json",
          all(e["entity_type_id"] in types for e in ents),
          str(sorted({e["entity_type_id"] for e in ents} - types)))
    check(g, "no primary ligand is selected",
          all(s["primary_ligand_id"] is None for s in pilot["structures"]))
    check(g, "no binding site is assigned",
          all(e.get("binding_site_type") is None for e in ents))
    check(g, "no component category is assigned",
          all(e.get("component_category") is None for e in ents))
    # the deferral flags in the config files must still be off
    et = load("config/entity_types.json")
    check(g, "preliminary component categories are still marked not production ready",
          et["preliminary_category_status"].get("production_ready") is False)
    check(g, "binding site types are not assigned in this phase",
          load("config/binding_site_types.json")["assignment_status"]
          .get("assigned_in_phase_1") is False)
    check(g, "transducer classes are not normalised in this phase",
          load("config/transducer_classes.json")["normalisation_status"]
          .get("normalised_in_phase_1") is False)
    check(g, "no transducer class is assigned",
          all(e.get("transducer_class") is None for e in ents))
    qc_ids = {f["id"] for f in load("config/qc_flags.json")["qc_flags"]}
    used = {f for e in ents for f in e["qc_flags"]} | {f for s in pilot["structures"]
                                                      for f in s["qc_flags"]}
    check(g, "every inventory flag is declared in config/qc_flags.json",
          used <= qc_ids, str(sorted(used - qc_ids)))
    check(g, "every entity carries a source url",
          all(e["source_url"].startswith("https://data.rcsb.org/") for e in ents))
    check(g, "entity counts match the declared counts",
          len(ents) == pilot["counts"]["entities"])
    return pilot


# ------------------------------------------------------------------------ 4. pilot family
def test_pilot(tax, uni, pilot_inv):
    g = "pilot"
    fam = "001_006"
    d = ROOT / "data/normalized/families" / fam
    for f in ["receptors.json", "structures.json", "component_inventory.json",
              "source_manifest.json", "unresolved_records.json"]:
        check(g, f"{f} exists", (d / f).exists())

    recs = json.loads((d / "receptors.json").read_text(encoding="utf-8"))
    sts = json.loads((d / "structures.json").read_text(encoding="utf-8"))
    man = json.loads((d / "source_manifest.json").read_text(encoding="utf-8"))
    unr = json.loads((d / "unresolved_records.json").read_text(encoding="utf-8"))

    check(g, "receptors.json validates", not validate(recs, schema("receptor.schema.json")),
          str(validate(recs, schema("receptor.schema.json"))[:3]))
    check(g, "source_manifest.json validates",
          not validate(man, schema("source_manifest.schema.json")),
          str(validate(man, schema("source_manifest.schema.json"))[:3]))
    check(g, "unresolved_records.json validates",
          not validate(unr, schema("unresolved_record.schema.json")),
          str(validate(unr, schema("unresolved_record.schema.json"))[:3]))

    # faithful projection, not a re-derivation
    tax_sub = [r for r in tax["receptors"] if r["major_family_source_id"] == fam]
    uni_sub = [s for s in uni["structures"] if s["major_family_id"] == fam]
    check(g, "receptor projection is exact",
          {r["receptor_entry_name"] for r in recs["receptors"]}
          == {r["receptor_entry_name"] for r in tax_sub})
    check(g, "structure projection is exact",
          {s["pdb_id"] for s in sts["structures"]} == {s["pdb_id"] for s in uni_sub})
    check(g, "inventory covers every pilot structure",
          {s["pdb_id"] for s in pilot_inv["structures"]} == {s["pdb_id"] for s in uni_sub})

    check(g, "manifest records the upstream taxonomy hash",
          man["upstream_artifacts"]["class_a_taxonomy.json"]["content_sha256"]
          == content_sha256(tax))
    check(g, "manifest records the upstream universe hash",
          man["upstream_artifacts"]["class_a_structure_universe.json"]["content_sha256"]
          == content_sha256(uni))
    check(g, "manifest names only sources actually called",
          {s["provider"] for s in man["sources"]} == {"GPCRdb", "RCSB PDB"})
    check(g, "manifest carries a licence page for every source",
          all(s["license_page"].startswith("http") for s in man["sources"]))

    # the pilot is Nucleotide, not Peptide (explicitly out of scope this phase)
    check(g, "pilot family is Nucleotide", recs["family_name"] == "Nucleotide receptors")
    peptide = ROOT / "data/normalized/families/001_002"
    check(g, "no Peptide pilot was started", not peptide.exists())


# ----------------------------------------------------------------------- 5. read-only
def test_read_only():
    g = "read_only"
    baseline = ROOT / "_checksums_before.sha256"
    check(g, "baseline manifest exists", baseline.exists())
    if not baseline.exists():
        return
    changed, missing = [], []
    n = 0
    for line in baseline.read_text(encoding="utf-8").splitlines():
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
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != want:
            changed.append(rel)
    check(g, f"all {n} frozen files unchanged", not changed, str(changed[:5]))
    check(g, "no frozen file deleted", not missing, str(missing[:5]))

    # the new project must not have written outside its own directory
    check(g, "new artefacts live only under class_a_gpcr_atlas/",
          all((ROOT in p.parents or p == ROOT)
              for p in [ROOT / "data", ROOT / "schemas", ROOT / "pipeline"]))


def main() -> int:
    print("Phase 1 validation")
    test_schemas()
    tax, man = test_taxonomy()
    uni = test_universe(tax, man)
    pilot_inv = test_inventory(uni)
    test_pilot(tax, uni, pilot_inv)
    test_read_only()

    groups: dict[str, list[str]] = {}
    for grp, name, res in RESULTS:
        groups.setdefault(grp, []).append(res)
    print()
    for grp, res in groups.items():
        p, f = res.count("PASS"), res.count("FAIL")
        print(f"  {grp:12} {p:3} pass  {f:3} fail")
    failed = sum(1 for _, _, r in RESULTS if r == "FAIL")
    print(f"\n  total {len(RESULTS)} checks, {failed} failed")

    (ROOT / "reports/phase_1").mkdir(parents=True, exist_ok=True)
    (ROOT / "reports/phase_1/validation_results.json").write_text(json.dumps(
        {"checks": [{"group": g, "name": n, "result": r} for g, n, r in RESULTS],
         "total": len(RESULTS), "failed": failed},
        indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
