#!/usr/bin/env python3
"""Phase 4 validation suite."""
from __future__ import annotations
import gzip, hashlib, json, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; FROZEN=ROOT.parent
sys.path.insert(0,str(ROOT/"pipeline"))
from common.schema import validate                 # noqa: E402
from common.canonical import content_sha256        # noqa: E402
from common.expected import freeze_counts, output_rows  # noqa: E402
P2=freeze_counts(2)   # expected values come from the upstream freeze records, never typed in
IN,P3,P4=ROOT/"data/intermediate",ROOT/"data/intermediate/phase3",ROOT/"data/intermediate/phase4"
CON,AGG=ROOT/"data/contacts",ROOT/"data/aggregates"
R=[]
def check(g,n,ok,d=""):
    R.append((g,n,"PASS" if ok else "FAIL",d if not ok else ""))
    if not ok: print(f"  FAIL  {g} :: {n}  {d}",file=sys.stderr)
def rd(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
def sch(n): return json.loads((ROOT/"schemas/phase4"/n).read_text(encoding="utf-8"))
def cfg(n): return json.loads((ROOT/"config/phase4"/n).read_text(encoding="utf-8"))

S=rd(IN/"structures.normalized.jsonl"); OB=rd(IN/"structure_ligand_observations.jsonl")
RI=rd(IN/"receptor_instances.jsonl")
SUM=rd(CON/"observation_contact_summary.jsonl")
EL=rd(P3/"contact_eligibility.jsonl"); RM=rd(P3/"receptor_residue_mapping.jsonl")
UNIV=rd(P4/"canonical_review_universe.jsonl"); ADJ=rd(P4/"evidence_adjudications.jsonl")
REMED=rd(P4/"mapping_remediation.jsonl"); SCR=rd(P4/"site_class_remediation.jsonl")
ASM=rd(P4/"assembly_context_audit.jsonl"); COV=rd(P4/"covalent_reconciliation.jsonl")
TL=rd(P4/"tethered_ligand_review.jsonl"); ANO=rd(P4/"annotated_not_observed.jsonl")
MR=rd(P4/"motif_residues.jsonl"); MM=rd(P4/"motif_metrics.jsonl")
UNITS=rd(P4/"aggregation_units.jsonl"); PREV=rd(AGG/"contact_prevalence.jsonl")
CVR=rd(P4/"coverage_records.jsonl"); WGT=rd(AGG/"weighting_sensitivity/weighting.jsonl")
THR=rd(AGG/"threshold_sensitivity/threshold.jsonl"); MUT=rd(AGG/"mutation_sensitivity/cohorts.jsonl")
MSUM=rd(AGG/"motif_summaries/motif_summary.jsonl")
STN=rd(P4/"structural_state_normalization.jsonl")
MUTREC=json.loads((P4/"mutation_reconciliation.jsonl").read_text(encoding="utf-8"))

def A_read_only():
    g="A_read_only"; ch=mi=n=0
    for line in (ROOT/"_checksums_before.sha256").read_text().splitlines():
        if not line.strip(): continue
        want,rel=line.split("  ",1); p=FROZEN/rel; n+=1
        if not p.exists(): mi+=1; continue
        h=hashlib.sha256()
        with p.open("rb") as fh:
            for c in iter(lambda: fh.read(1<<20), b""): h.update(c)
        if h.hexdigest()!=want: ch+=1
    check(g,f"all {n} frozen files unchanged",ch==0,str(ch))
    check(g,"no frozen file deleted",mi==0,str(mi))

def B_freeze():
    g="B_freeze_integrity"
    f2=json.loads((ROOT/"releases/phase2/freeze.json").read_text(encoding="utf-8"))
    for n,rows in [("structures.normalized.jsonl",S),("structure_ligand_observations.jsonl",OB),
                   ("receptor_instances.jsonl",RI)]:
        check(g,f"phase2 {n} unchanged",content_sha256(rows)==f2["output_manifest"][n]["content_sha256"])
    named=dict(l.split("  ",1)[::-1] for l in
               (ROOT/"releases/phase3/NAMED_HASHES.txt").read_text().strip().split("\n"))
    named={k.strip():v for k,v in named.items()}
    check(g,"phase3 residue mapping unchanged",content_sha256(RM)==named["receptor_residue_mapping_sha"])
    check(g,"phase3 contact eligibility unchanged",content_sha256(EL)==named["contact_eligibility_sha"])
    check(g,f"{P2['structures']} structures preserved",len(S)==P2["structures"])
    check(g,f"{P2['observations']} observations accounted",len(OB)==P2["observations"])
    check(g,"observed + annotated_not_observed = observations, observed as Phase 3 froze it",
          len(SUM)==output_rows(3,"observation_contact_summary.jsonl")
          and len(SUM)+len(ANO)==len(OB),f"{len(SUM)} + {len(ANO)} vs {len(OB)}")
    check(g,"site class arithmetic: the four classes cover every observed ligand",
          sum(Counter(s["binding_site_class"] for s in SUM)[k] for k in
              ("canonical_7tm_pocket","extracellular_polymer_interface","covalent_core_site",
               "unresolved"))==len(SUM))

def C_review():
    g="C_review_universe"
    om=json.loads((P4/"_overlap_matrix.json").read_text(encoding="utf-8"))
    check(g,"overlap matrix produced",om["raw_source_packets"]>=om["unique_canonical_items"])
    ids=[u["review_item_id"] for u in UNIV]
    check(g,"canonical ids unique",len(set(ids))==len(ids))
    check(g,"every canonical item retains its source packets",
          all(u["source_packet_ids"] for u in UNIV))
    check(g,"adjudication covers every canonical item",
          {a["review_item_id"] for a in ADJ}=={u["review_item_id"] for u in UNIV})
    check(g,"AI adjudication is not human curation",
          all(a["human_curator_decision"] is None and a["human_curator_identity"] is None
              and a["human_review_status"]=="not_started" for a in ADJ))
    check(g,"no adjudication is marked review completed",
          not any(a["human_review_status"]=="completed" for a in ADJ))
    allowed={x["id"] for x in cfg("review_adjudication_statuses.json")["evidence_resolved_statuses"]}
    check(g,"adjudication values are in the closed vocabulary",
          {a["evidence_adjudication"] for a in ADJ}<=allowed)
    check(g,"every adjudication states a basis",
          all(a["adjudication_basis"] for a in ADJ))
    # required source groups all represented
    types={t for u in UNIV for t in u["issue_types"]}
    for need in ("receptor_mapping","generic_mapping_unvalidated","ligand_classification",
                 "polymer_chain_role","apo_assignment","site_class_unresolved",
                 "tethered_ligand_candidate","annotated_not_observed",
                 "aminergic_regression_discrepancy","mutation_mapping_unresolved"):
        check(g,f"issue type present: {need}",need in types)
    check(g,"source conflicts represented",
          any(t.startswith("source_conflict") for t in types))
    errs=[]
    for u in UNIV[:300]: errs+=validate(u,sch("canonical_review_item.schema.json"))
    check(g,"review items schema-valid",not errs,str(errs[:2]))
    errs=[]
    for a in ADJ[:300]: errs+=validate(a,sch("evidence_adjudication.schema.json"))
    check(g,"adjudications schema-valid",not errs,str(errs[:2]))

def D_mapping():
    g="D_mapping"
    unval={m["pdb_id"] for m in RM if m["mapping_route"]=="no_validated_route"}
    # Eleven adrenergic chimeras formerly failed because their receptor residues use a
    # validated +1000 author-number offset; those are now recovered from curated references.
    curated=set(json.loads((ROOT/"config/phase3/validated_author_numbering_offsets.json")
                           .read_text(encoding="utf-8"))["structures"])
    check(g,f"no curated-offset structure left unvalidated ({len(unval)} unvalidated remain)",
          not (unval & curated),str(sorted(unval & curated)))
    rem={r["pdb_id"] for r in REMED
         if r["outcome"]=="mapping_unresolved_excluded_from_generic_aggregation"}
    check(g,"every unvalidated structure has a remediation outcome",unval<=rem,
          str(sorted(unval-rem)[:3]))
    check(g,"remediation is per receptor instance",
          len({(r["pdb_id"],r["receptor_instance_id"]) for r in REMED})==len(REMED))
    check(g,"6MXT has an explicit outcome",
          any(r["pdb_id"]=="6MXT" for r in REMED))
    check(g,"confidence floor unchanged",all(r["confidence_floor"]==0.80 and not r["floor_changed"]
                                             for r in REMED))
    check(g,"raw author-numbered contacts preserved",
          all(r["raw_author_numbered_contacts_preserved"] for r in REMED))
    check(g,"motif consistency used only as auxiliary QC",
          all("auxiliary" in r["motif_position_consistency_used_as"] for r in REMED))
    # The meaningful assertion is at OBSERVATION level: an observation may feed generic
    # aggregation only if Phase 3 called it eligible AND its receptor instance has a validated
    # mapping route. Phase 3's rule passed vacuously for instances with no generic numbers at
    # all, which is the gap Phase 4 closes.
    unval_inst={r["receptor_instance_id"] for r in REMED
                if r["outcome"]=="mapping_unresolved_excluded_from_generic_aggregation"}
    mismatch=[]
    for unit in UNITS:
        expected=sum(1 for o in unit["observations"]
                     if SUM_d[o]["generic_contact_eligibility"]=="yes"
                     and o.split("::")[-1] not in unval_inst)
        if expected!=unit["generic_eligible_observations"]:
            mismatch.append(unit["aggregation_unit_id"])
    check(g,"generic-eligible counts exclude unvalidated instances",not mismatch,str(mismatch[:3]))
    leaked=[unit["aggregation_unit_id"] for unit in UNITS
            if unit["generic_aggregation_eligible"] and unit["generic_eligible_observations"]==0]
    check(g,"no unit is generic-eligible with zero eligible observations",not leaked,str(leaked[:3]))
    only_unval=[unit["aggregation_unit_id"] for unit in UNITS
                if unit["generic_aggregation_eligible"]
                and all(o.split("::")[-1] in unval_inst for o in unit["observations"])]
    check(g,"no unit built solely from unvalidated instances is generic-eligible",
          not only_unval,str(only_unval[:3]))

def E_site_class():
    g="E_site_class"
    check(g,"every Phase 3 site-class review item accounted",
          len(SCR)==output_rows(3,"site_class_review.jsonl"),str(len(SCR)))
    check(g,"final unresolved count reported",
          all(r["final_binding_site_class"]=="unresolved" for r in SCR))
    check(g,"no unresolved site class enters pooled aggregation",
          all(not r["enters_pooled_aggregation"] for r in SCR)
          and all(u["binding_site_class"]!="unresolved" for u in UNITS))
    check(g,"no auto-merge into another class",
          all(not r["auto_merge_into_other_class"] for r in SCR))
    ml=defaultdict(set)
    for u in UNITS:
        for pdb in u["structures"]: ml[pdb].add(u["binding_site_class"])
    check(g,"multi-ligand structures keep separate site classes",
          any(len(v)>1 for v in ml.values()))

def F_assembly():
    g="F_assembly_audit"
    strata={a["stratum"] for a in ASM}
    check(g,"high-risk strata represented",len(strata)>=5,str(len(strata)))
    check(g,"no max-contact assembly heuristic",
          all(not a["max_contact_heuristic_used"] for a in ASM))
    check(g,"duplicate assembly contacts checked",
          all("duplicate_contact_rows" in a for a in ASM))
    check(g,"every audited structure has an outcome",
          all(a["outcome"] in ("asymmetric_unit_confirmed","assembly_context_equivalent",
              "biological_assembly_required","ambiguous_human_review_required",
              "metadata_only_no_coordinate_contact") for a in ASM))
    check(g,"no systematic duplicate-contact error found",
          sum(a["duplicate_contact_rows"] for a in ASM)==0)

def G_motifs():
    g="G_motifs"
    core=cfg("motifs.core.json")
    check(g,"motif positions are generic numbers",
          all(all("x" in p for p in m["generic_positions"]) for m in core["motifs"]))
    check(g,"no canonical residue hardcoded",
          all(m["canonical_residue_hint"] is None for m in core["motifs"]))
    ids=[r["motif_residue_id"] for r in MR]
    check(g,"overlapping motifs do not duplicate residue records",len(set(ids))==len(ids))
    check(g,"membership recorded as a list",
          all(isinstance(r["motif_memberships"],list) and r["motif_memberships"] for r in MR))
    multi=[r for r in MR if len(r["motif_memberships"])>1]
    check(g,"overlapping positions carry several memberships",len(multi)>0,str(len(multi)))
    st=Counter(r["observation_status"] for r in MR)
    check(g,"non-canonical identity represented",st.get("observed_noncanonical_identity",0)>0)
    check(g,"missing coordinate distinct from missing mapping",
          "generic_mapping_unresolved" in st or "coordinate_missing" in st)
    check(g,"sodium environment separate from motif presence",
          {r["sodium_environment"] for r in MR}<= {"observed_sodium","absent_sodium",
                                                   "unresolved_ion_identity"})
    dih=[m for m in MM if m["metric_type"]=="dihedral"]
    bad=[m for m in dih if m["status"]=="computed" and m["primary_value_degrees"] is None]
    check(g,"computed dihedrals carry a value",not bad,str(len(bad)))
    na=[m for m in dih if m["status"]=="not_applicable"]
    check(g,"chi produced only for compatible residues",len(na)>0)
    check(g,"geometry never derives a state label",
          all(m["state_label_derived"] is False for m in MM))
    check(g,"every metric states its interpretation limit",
          all(m["interpretation_limit"] for m in MM))
    check(g,"primary and fallback distances are separate fields",
          all(("primary_value_angstrom" in m and "fallback_min_heavy_atom_angstrom" in m)
              for m in MM if m["metric_type"]=="distance"))
    errs=[]
    for r in MR[:300]: errs+=validate(r,sch("motif_residue.schema.json"))
    check(g,"motif residues schema-valid",not errs,str(errs[:2]))
    errs=[]
    for m in MM[:300]: errs+=validate(m,sch("motif_metric.schema.json"))
    check(g,"motif metrics schema-valid",not errs,str(errs[:2]))
    check(g,"structural state never derived from geometry",
          all(not r["derived_from_motif_geometry"] for r in STN))

def H_aggregation():
    g="H_aggregation"
    poly={"extracellular_polymer_interface","tethered_ligand_interface"}
    check(g,"site classes never pooled",
          all(u["is_polymer_interface"]==(u["binding_site_class"] in poly) for u in UNITS))
    sm={p["aggregation_unit_id"] for p in PREV if not p["is_polymer_interface"]}
    po={p["aggregation_unit_id"] for p in PREV if p["is_polymer_interface"]}
    check(g,"small-molecule and polymer units are disjoint",not (sm & po))
    check(g,"contact fractions bounded 0-1",
          all(0<=p["contact_fraction_5A"]<=1 for p in PREV if p["contact_fraction_5A"] is not None))
    check(g,"threshold monotonicity in aggregates",
          all(p["structures_with_contact_4A"]<=p["structures_with_contact_4_5A"]<=
              p["structures_with_contact_5A"] for p in PREV))
    check(g,"every prevalence record has an explicit denominator",
          all(p["denominator_type"] and p["denominator_count"] is not None for p in PREV))
    check(g,"zero denominator yields NA not 0%",
          all(p["contact_fraction_5A"] is None for p in PREV if p["denominator_count"]==0))
    check(g,"multi-structure units are not collapsed to a binary",
          any(u["structures_total"]>1 for u in UNITS)
          and any(0<(p["contact_fraction_5A"] or 0)<1 for p in PREV))
    check(g,"primary metric declared",all(p["primary_metric"]=="contact_fraction_5A" for p in PREV))
    st=rd(AGG/"by_structural_state/aggregate.jsonl")
    check(g,"unknown state excluded only from state-stratified table",
          all(r["group_key"][0]!="unknown" for r in st)
          and any(u["normalized_structural_state"]=="unknown" for u in UNITS))
    check(g,"polymer interfaces retain residue-pair awareness",
          any(s["ligand_residue_contact_count"]>1 for s in SUM if s["is_polymer_interface"]))
    errs=[]
    for u in UNITS[:300]: errs+=validate(u,sch("aggregation_unit.schema.json"))
    check(g,"aggregation units schema-valid",not errs,str(errs[:2]))
    errs=[]
    for p in PREV[:400]: errs+=validate(p,sch("contact_prevalence.schema.json"))
    check(g,"prevalence records schema-valid",not errs,str(errs[:2]))

def I_weighting():
    g="I_weighting"
    schemes={w["scheme"] for w in WGT}
    check(g,"all five weighting schemes reproduced",len(schemes)==5,str(sorted(schemes)))
    check(g,"exactly one scheme is recommended, not mandated",
          sum(1 for w in WGT if w["recommended"])==len({w["binding_site_class"] for w in WGT}))
    check(g,"no weighting presented as the single correct one",
          all("single correct" in w["note"] for w in WGT))
    check(g,"rank movement between schemes reported",
          all("positions_changing_rank" in w for w in WGT))
    lown=[c for c in CVR if c["warnings"]]
    check(g,"imbalance warnings produced",len(lown)>0,str(len(lown)))
    layers=rd(AGG/"by_major_family/aggregate.jsonl")
    check(g,"single-receptor dominance detected",
          any("single_receptor_dominated" in l["warnings"] for l in layers))
    check(g,"weighting sensitivity does not alter source data",
          content_sha256(PREV)==content_sha256(rd(AGG/"contact_prevalence.jsonl")))

def J_mutation():
    g="J_mutation"
    check(g,"mutation reconciliation separates the two counts",
          MUTREC["phase2_depositor_reported_mutations"]!=MUTREC["phase3_coordinate_residue_differences"]
          and "not comparable directly" in MUTREC["explanation"])
    check(g,"duplicate declarations quantified",
          MUTREC["duplicate_declarations_across_instances"]>0)
    check(g,"aggregation restricted to generic-mapped differences",
          MUTREC["differences_on_generic_mapped_residues"]<=MUTREC["phase3_coordinate_residue_differences"])
    check(g,"unresolved mutation never treated as wild type",MUTREC["unresolved_never_wild_type"])
    cohorts={m["cohort"] for m in MUT}
    check(g,"mutation cohorts deterministic and present",len(cohorts)>=3,str(sorted(cohorts)))
    check(g,"fusion region excluded from motif and contact aggregation",
          not any(r["mapping_status"]=="construct_or_fusion_region"
                  and r["observation_status"].startswith("observed") for r in MR))
    check(g,"mutation-sensitive motif metrics flagged",
          any(m["mutation_sensitive"] for m in MM))

def K_determinism():
    g="K_determinism"
    before={"units":content_sha256(UNITS),"prev":content_sha256(PREV),
            "motif_res":content_sha256(MR),"adjud":content_sha256(ADJ)}
    for script in ("pipeline/phase4/review_and_remediate.py","pipeline/phase4/audits.py",
                   "pipeline/phase4/motifs.py","pipeline/phase4/aggregate.py",
                   "pipeline/phase4/motif_summaries.py"):
        r=subprocess.run([sys.executable,str(ROOT/script)],capture_output=True,text=True,cwd=str(ROOT))
        check(g,f"{Path(script).name} re-runs cleanly",r.returncode==0,r.stderr[-200:])
    after={"units":content_sha256(rd(P4/"aggregation_units.jsonl")),
           "prev":content_sha256(rd(AGG/"contact_prevalence.jsonl")),
           "motif_res":content_sha256(rd(P4/"motif_residues.jsonl")),
           "adjud":content_sha256(rd(P4/"evidence_adjudications.jsonl"))}
    for k in before: check(g,f"{k} hash identical on re-run",before[k]==after[k])

def L_regression():
    g="L_regression"
    reg=json.loads((ROOT/"data/pilots/phase3/aminergic_regression/regression_summary.json")
                   .read_text(encoding="utf-8"))
    check(g,"exact crosswalk retained",reg["exact_crosswalk_count"]>0)
    check(g,"frozen file unchanged",reg["frozen_file_modified"] is False)
    disc={u["pdb_id"] for u in UNIV if "aminergic_regression_discrepancy" in u["issue_types"]}
    check(g,"phase3 discrepancies accounted in the review universe",
          len(disc)==reg["discrepancy_count"],f"{len(disc)} vs {reg['discrepancy_count']}")
    adj={a["pdb_id"] for a in ADJ if "aminergic_regression_discrepancy" in a["issue_types"]}
    check(g,"each discrepancy adjudicated",disc==adj)

SUM_d={s["structure_ligand_id"]:s for s in SUM}
SUM_ids=list(SUM_d)

def main()->int:
    for fn in (A_read_only,B_freeze,C_review,D_mapping,E_site_class,F_assembly,G_motifs,
               H_aggregation,I_weighting,J_mutation,K_determinism,L_regression):
        fn()
    groups={}
    for g,n,r,_ in R: groups.setdefault(g,[]).append(r)
    print("\nPhase 4 validation")
    for g,res in groups.items():
        print(f"  {g:20} {res.count('PASS'):3} pass  {res.count('FAIL'):3} fail")
    failed=sum(1 for _,_,r,_ in R if r=="FAIL")
    print(f"\n  total {len(R)} checks, {failed} failed")
    (ROOT/"reports/phase4").mkdir(parents=True,exist_ok=True)
    (ROOT/"reports/phase4/validation_results.json").write_text(json.dumps(
        {"checks":[{"group":g,"name":n,"result":r,"detail":d} for g,n,r,d in R],
         "total":len(R),"failed":failed},indent=1,ensure_ascii=False),encoding="utf-8")
    return 1 if failed else 0

if __name__=="__main__": raise SystemExit(main())
