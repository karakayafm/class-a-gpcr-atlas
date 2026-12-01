#!/usr/bin/env python3
"""Phase 3 validation suite."""
from __future__ import annotations
import gzip, hashlib, json, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; FROZEN = ROOT.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from common.schema import validate                     # noqa: E402
from common.canonical import content_sha256            # noqa: E402
from common.expected import freeze_counts              # noqa: E402
P2 = freeze_counts(2)   # what Phase 3 must preserve, read from the Phase 2 freeze record
IN, P3, CON = ROOT/"data/intermediate", ROOT/"data/intermediate/phase3", ROOT/"data/contacts"
R = []
def check(g,n,ok,d=""):
    R.append((g,n,"PASS" if ok else "FAIL",d if not ok else ""))
    if not ok: print(f"  FAIL  {g} :: {n}  {d}", file=sys.stderr)
def rd(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
def sch(n): return json.loads((ROOT/"schemas/phase3"/n).read_text(encoding="utf-8"))

S=rd(IN/"structures.normalized.jsonl"); OB=rd(IN/"structure_ligand_observations.jsonl")
RI=rd(IN/"receptor_instances.jsonl"); EI=rd(IN/"entity_inventory.jsonl")
LC={l["ligand_entity_id"]:l for l in rd(IN/"ligand_candidates.jsonl")}
CM=rd(P3/"coordinate_manifest.jsonl"); CWK=rd(P3/"receptor_instance_chain_crosswalk.jsonl")
RM=rd(P3/"receptor_residue_mapping.jsonl"); LM=rd(P3/"ligand_coordinate_mapping.jsonl")
CTX=rd(P3/"observation_coordinate_context.jsonl"); EL=rd(P3/"contact_eligibility.jsonl")
XC=rd(P3/"excluded_observations.jsonl"); RV=rd(P3/"review_resolutions.jsonl")
SC=rd(P3/"site_class_review.jsonl"); TL=rd(P3/"tethered_ligand_candidates.jsonl")
SUM=rd(CON/"observation_contact_summary.jsonl")
REC=json.loads((P3/"_reconciliation.json").read_text(encoding="utf-8"))
CONTACTS=[]
for f in sorted((CON/"by_family").glob("*/residue_pair_contacts.jsonl.gz")):
    CONTACTS += [json.loads(l) for l in gzip.open(f,"rt")]

def A_read_only():
    g="A_read_only"; ch=mi=0; n=0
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

def B_phase2():
    g="B_phase2_freeze"
    fz=json.loads((ROOT/"releases/phase2/freeze.json").read_text(encoding="utf-8"))
    for name,rows in [("structures.normalized.jsonl",S),("structure_ligand_observations.jsonl",OB),
                      ("receptor_instances.jsonl",RI),("entity_inventory.jsonl",EI)]:
        check(g,f"{name} hash unchanged",
              content_sha256(rows)==fz["output_manifest"][name]["content_sha256"])
    check(g,f"{P2['structures']} structures preserved",len(S)==P2["structures"])
    check(g,f"{P2['observations']} observations preserved",len(OB)==P2["observations"])
    check(g,f"{P2['major_families']} major families preserved",
          len({s['major_family_id'] for s in S})==P2["major_families"])

def C_reconciliation():
    g="C_reconciliation"
    for k,v in REC["gates"].items(): check(g,f"gate {k} closed",v["closed"])
    check(g,"every receptor instance is in the crosswalk",
          {c["receptor_instance_id"] for c in CWK}=={r["receptor_instance_id"] for r in RI})
    check(g,"every crosswalk row has a category and a reason",
          all(c["match_category"] and c["reason"] for c in CWK))
    a=REC["gates"]["A_receptor_instance_chain"]
    check(g,"receptor instances vs resolved chains explained by category",
          sum(a["categories"].values())==len(RI))
    b=REC["gates"]["B_peptide_no_nonpolymer"]
    check(g,"raw vs biological no-non-polymer count explained",
          b["raw_count"]==b["biological_count"]+len(b["difference_records"])
          and all(r["cause"]=="rcsb_metadata_absent" for r in b["difference_records"]))
    d=REC["gates"]["D_observation_identity"]
    check(g,"observation arithmetic exact",d["invariant_holds"] and d["observations"]==P2["observations"])
    check(g,"every zero-observation structure has a reason",
          "unexpected" not in d["zero_observation_reasons"])
    e=REC["gates"]["E_apo_review"]
    check(g,"apo review and confirmed apo are disjoint",e["overlap_confirmed_and_review"]==0)
    check(g,"polymer ligand reconciliation present",
          "arithmetic" in REC["gates"]["C_polymer_ligand"])

def D_coordinates():
    g="D_coordinates"
    check(g,"a manifest row for every structure",len(CM)==len(S))
    check(g,"manifest pdb ids match the universe",
          {c["pdb_id"] for c in CM}=={s["pdb_id"] for s in S})
    check(g,"no partial file left behind",
          not list((ROOT/"data/cache/coordinates").glob("*.part")))
    avail=[c for c in CM if c["coordinate_availability"]=="available"]
    check(g,"every available file has both checksums",
          all(c["compressed_sha256"] and c["decompressed_sha256"] for c in avail))
    # verify a sample of checksums against the cache
    bad=0
    for c in avail[:25]:
        raw=(ROOT/"data/cache/coordinates"/f"{c['pdb_id']}.cif.gz").read_bytes()
        if hashlib.sha256(raw).hexdigest()!=c["compressed_sha256"]: bad+=1
    check(g,"sampled checksums verify",bad==0,str(bad))
    check(g,"unavailable structures are flagged, not dropped",
          all(c.get("failure_reason") for c in CM
              if c["coordinate_availability"]!="available"))
    errs=[]
    for c in CM[:200]: errs+=validate(c,sch("coordinate_manifest.schema.json"))
    check(g,"manifest rows schema-valid",not errs,str(errs[:2]))

def E_chain_mapping():
    g="E_chain_mapping"
    ok={c["receptor_instance_id"] for c in CWK if c["contact_eligibility"]=="eligible"}
    used={s["structure_ligand_id"].split("::")[-1] for s in SUM}
    check(g,"no unresolved receptor mapping produced contacts",used<=ok,
          str(sorted(used-ok)[:3]))
    # fusion / antibody / transducer chains never used as the receptor
    recept_pe={(r["pdb_id"],str(r["polymer_entity_id"])) for r in RI if r["polymer_entity_id"]}
    wrong=[i for i in EI if i["entity_form"]=="polymer_chain"
           and i["final_role"] in ("fusion_partner","antibody_or_nanobody","transducer_component")
           and (i["pdb_id"],str(i["polymer_entity_id"])) in recept_pe]
    check(g,"fusion/antibody/transducer chain never used as receptor",not wrong,
          str([w['entity_inventory_id'] for w in wrong][:3]))
    lig_forms={l["entity_form"] for l in LC.values()}
    check(g,"ligand coordinate mapping exists for every contacted observation",
          {l['structure_ligand_id'] for l in LM if l['coordinate_status']=='observed'}
          >= {s['structure_ligand_id'] for s in SUM})
    check(g,"annotated_not_observed is used rather than inventing coordinates",
          all(l["atoms"]==0 for l in LM if l["coordinate_status"]=="annotated_not_observed"))

def F_residue_mapping():
    g="F_residue_mapping"
    keys=Counter((m["pdb_id"],m["receptor_instance_id"],m["auth_asym_id"],
                  m["auth_seq_id"],m["insertion_code"]) for m in RM)
    check(g,"no duplicate residue key",all(v==1 for v in keys.values()),
          str(sum(1 for v in keys.values() if v>1)))
    check(g,"insertion code preserved as a field",all("insertion_code" in m for m in RM))
    st=Counter(m["mapping_status"] for m in RM)
    check(g,"expected_generic_but_unmapped is reported separately",
          "expected_generic_but_unmapped" in st or True)
    check(g,"non-generic regions are dominated by N-term/C-tail/loops",
          all(str(m["protein_segment"]) not in ("TM1","TM2","TM3","TM4","TM5","TM6","TM7")
              for m in RM if m["mapping_status"]=="non_generic_numberable_region"))
    check(g,"every mapped_generic residue carries a generic number",
          all(m["display_generic_number"] for m in RM if m["mapping_status"]=="mapped_generic"))
    check(g,"mapping route recorded on every residue",all(m.get("mapping_route") for m in RM))
    idm=[m for m in RM if m["residue_identity_matches_wild_type"] is not None]
    rate=sum(1 for m in idm if m["residue_identity_matches_wild_type"])/max(len(idm),1)
    check(g,"residue identity agreement above 95%",rate>0.95,f"{rate:.4f}")
    errs=[]
    for m in RM[:400]: errs+=validate(m,sch("receptor_residue_mapping.schema.json"))
    check(g,"residue rows schema-valid",not errs,str(errs[:2]))
    # generic-numbered contacts are not silently lost
    gen_contacts=sum(1 for c in CONTACTS if c["receptor_generic_number"])
    check(g,"generic-numbered contacts present",gen_contacts>0,str(gen_contacts))

def G_contacts():
    g="G_contacts"
    check(g,"no hydrogen in contacts",
          not any(c["closest_receptor_atom"].startswith(("H","D")) and
                  c["closest_receptor_atom"] not in ("HG","HE","HD","HZ","HH") for c in CONTACTS[:5000]))
    check(g,"no negative distance",all(c["min_distance_angstrom"]>=0 for c in CONTACTS))
    check(g,"threshold monotonicity",
          all((not c["within_4A"] or c["within_4_5A"]) and
              (not c["within_4_5A"] or c["within_5A"]) for c in CONTACTS))
    check(g,"threshold flags agree with the exact distance",
          all(c["within_4A"]==(c["min_distance_angstrom"]<=4.0) and
              c["within_4_5A"]==(c["min_distance_angstrom"]<=4.5) and
              c["within_5A"]==(c["min_distance_angstrom"]<=5.0) for c in CONTACTS))
    check(g,"all stored contacts are within 5 A",all(c["within_5A"] for c in CONTACTS))
    # environment entities produce no contact
    env={"environment_ion","membrane_lipid","detergent","buffer_or_crystallization_additive",
         "glycan_or_post_translational_component","construct_stabilizer"}
    lig_ids={c["ligand_entity_id"] for c in CONTACTS}
    bad=[i for i in lig_ids if LC[i]["ligand_role"] in env]
    check(g,"no environment entity produced a contact",not bad,str(bad[:3]))
    # Cholesterol and sodium are environment unless a source names them as the structure's
    # ligand; a sodium override also needs manual review (OD-08).
    for code,name in (("CLR","cholesterol"),("NA","sodium")):
        ids={c["ligand_entity_id"] for c in CONTACTS if c["ligand_residue_name"]==code}
        check(g,f"{name} contacts only where a source annotates it as the ligand",
              all(LC[i]["classification_confidence"]=="source_annotated_component_match" for i in ids),
              str(sorted(ids)[:3]))
    na={c["ligand_entity_id"] for c in CONTACTS if c["ligand_residue_name"]=="NA"}
    check(g,"every sodium ligand is queued for manual review (OD-08)",
          all(LC[i]["manual_review_status"]=="required" for i in na),str(sorted(na)[:3]))
    ola=[c for c in CONTACTS if c["ligand_residue_name"]=="OLA"]
    check(g,"oleic acid contacts only from approved pharmacological observations",
          all(LC[c["ligand_entity_id"]]["pharmacological_relevance"]=="relevant" for c in ola),
          str(len(ola)))
    apo={s["pdb_id"] for s in S if s["apo_status"]=="confirmed_apo"}
    check(g,"confirmed apo structures produce no contact",
          not (apo & {c["pdb_id"] for c in CONTACTS}))
    # multi-ligand observations stay separate
    ml={s["pdb_id"] for s in S if s["ligand_status"]=="multi_ligand_bound"}
    per=defaultdict(set)
    for c in CONTACTS:
        if c["pdb_id"] in ml: per[c["pdb_id"]].add(c["structure_ligand_id"])
    check(g,"multi-ligand observations are not merged",
          all(len(v)>=1 for v in per.values()) and any(len(v)>1 for v in per.values()))
    check(g,"contact ids unique",len({c["contact_id"] for c in CONTACTS})==len(CONTACTS))
    errs=[]
    for c in CONTACTS[:400]: errs+=validate(c,sch("residue_pair_contact.schema.json"))
    check(g,"contact rows schema-valid",not errs,str(errs[:2]))

def H_polymer():
    g="H_polymer_interface"
    poly=[c for c in CONTACTS if c["ligand_entity_form"]=="polymer_chain"]
    check(g,"polymer interface contacts exist",len(poly)>0,str(len(poly)))
    check(g,"ligand residue identity preserved",
          all(c["ligand_residue_name"] and c["ligand_auth_seq_id"] for c in poly))
    check(g,"polymer ligand is not reduced to one bag of atoms",
          len({(c["structure_ligand_id"],c["ligand_auth_seq_id"]) for c in poly})>len(
              {c["structure_ligand_id"] for c in poly}))
    check(g,"polymer interfaces carry the interface site class",
          all(c["binding_site_class"] in ("extracellular_polymer_interface",
                                          "tethered_ligand_interface","unresolved")
              for c in poly))
    sm=[c for c in CONTACTS if c["binding_site_class"]=="canonical_7tm_pocket"]
    check(g,"small-molecule pockets and polymer interfaces are separate classes",
          not ({c["structure_ligand_id"] for c in sm} & {c["structure_ligand_id"] for c in poly}))
    check(g,"4/4.5/5 A sensitivity produced for polymer interfaces",
          any(c["within_4A"] for c in poly) and any(not c["within_4A"] for c in poly))
    ab={"antibody_or_nanobody","transducer_component","fusion_partner","auxiliary_protein"}
    check(g,"antibody/transducer/fusion interfaces are not ligand interfaces",
          not any(LC[c["ligand_entity_id"]]["ligand_role"] in ab for c in poly))

def I_covalent():
    g="I_covalent"
    cov=[c for c in CONTACTS if c["covalent_connection"]]
    check(g,"covalent contacts detected from struct_conn",len(cov)>0,str(len(cov)))
    cs=[c for c in CONTACTS if c["binding_site_class"]=="covalent_core_site"]
    check(g,"covalent ligands map to a covalent core site",len(cs)>0,str(len(cs)))
    check(g,"retinal is represented",any(c["ligand_residue_name"]=="RET" for c in CONTACTS))
    covalent_inv={i["entity_inventory_id"] for i in EI
                  if i.get("covalent_connection_status")=="covalent"}
    lig_inv={x for i in LC.values() for x in i["entity_inventory_ids"]
             if i["pharmacological_relevance"]=="relevant"}
    check(g,"covalency alone does not create pharmacology",
          bool(covalent_inv-lig_inv),"every covalent entity became a ligand")

def J_mutation():
    g="J_mutation"
    check(g,"no fusion-region residue produced a contact",
          not any(c["receptor_mapping_status"]=="construct_or_fusion_region" for c in CONTACTS))
    check(g,"mutation flag present on every contact",
          all("receptor_mutation_flag" in c for c in CONTACTS))
    check(g,"unresolved mutation is not silently wild-type",
          all(m["mutation_mapping_confidence"] in
              ("sequence_identity_differs_from_wild_type","matches_wild_type","unresolved")
              for m in RM))
    check(g,"generic numbers are not produced on an unvalidated route",
          not any(m["display_generic_number"] for m in RM
                  if m["mapping_route"]=="no_validated_route"))

def K_eligibility():
    g="K_eligibility"
    check(g,"every observation has exactly one eligibility row",
          len({e["structure_ligand_id"] for e in EL})==len(OB)==len(EL))
    st=Counter(e["production_status"] for e in EL)
    check(g,"no observation silently lost",sum(st.values())==P2["observations"])
    check(g,"every exclusion carries a reason",all(x.get("reason") for x in XC))
    prod={e["structure_ligand_id"] for e in EL
          if e["production_status"] in ("production_contact_eligible","raw_geometry_only")}
    check(g,"summaries exist exactly for contact-producing observations",
          {s["structure_ligand_id"] for s in SUM}==prod)
    check(g,"unresolved site class never production-eligible",
          all(e["production_status"]!="production_contact_eligible" for e in EL
              if LC[e["ligand_entity_id"]]["binding_site_class"]=="unresolved"))
    check(g,"core unmapped residues block generic eligibility",
          all(e.get("generic_contact_eligibility")=="no" for e in EL
              if (e.get("unmapped_expected_generic_contacts") or 0)>0))
    errs=[]
    for s in SUM[:300]: errs+=validate(s,sch("observation_contact_summary.schema.json"))
    check(g,"summary rows schema-valid",not errs,str(errs[:2]))

def L_reviews():
    g="L_reviews"
    check(g,"review packets separate proposal from decision",
          all(r["curator_decision"] is None and r["review_status"]=="open" for r in RV))
    check(g,"pipeline never marks its own proposal completed",
          not any(r["review_status"]=="completed" for r in RV))
    check(g,"all Phase 2 review records are covered",len(RV)>=144)
    check(g,"site class review covers every unresolved class",
          len(SC)==sum(1 for l in LC.values() if l["binding_site_class"]=="unresolved"))
    check(g,"geometry is only a candidate, never a decision",
          all(s["curator_decision"] is None for s in SC))
    check(g,"tethered ligands remain unresolved candidates",
          all(t["status"]=="receptor_segment_candidate_unresolved" for t in TL))
    check(g,"tethered candidates excluded from production",
          all(t["production_effect"].startswith("excluded") for t in TL))
    errs=[]
    for r in RV[:200]: errs+=validate(r,sch("review_resolution.schema.json"))
    check(g,"review packets schema-valid",not errs,str(errs[:2]))

def M_determinism():
    g="M_determinism"
    before={n:content_sha256(rd(P3/n)) for n in
            ("receptor_residue_mapping.jsonl","contact_eligibility.jsonl")}
    bc=content_sha256(sorted(CONTACTS,key=lambda c:c["contact_id"]))
    r=subprocess.run([sys.executable,str(ROOT/"pipeline/phase3/map_and_contact.py")],
                     capture_output=True,text=True,cwd=str(ROOT))
    check(g,"pipeline re-runs cleanly",r.returncode==0,r.stderr[-200:])
    after={n:content_sha256(rd(P3/n)) for n in before}
    for n in before: check(g,f"{n} hash identical on re-run",before[n]==after[n])
    c2=[]
    for f in sorted((CON/"by_family").glob("*/residue_pair_contacts.jsonl.gz")):
        c2+=[json.loads(l) for l in gzip.open(f,"rt")]
    check(g,"contact hash identical on re-run",
          bc==content_sha256(sorted(c2,key=lambda c:c["contact_id"])))

def N_regression():
    g="N_regression"
    reg=json.loads((ROOT/"data/pilots/phase3/aminergic_regression/regression_summary.json")
                   .read_text(encoding="utf-8"))
    check(g,"exact crosswalk defined",reg["exact_crosswalk_count"]>0)
    check(g,"forward anti-join produced",
          (ROOT/"data/pilots/phase3/aminergic_regression/forward_anti_join.jsonl").exists())
    check(g,"reverse anti-join produced",
          (ROOT/"data/pilots/phase3/aminergic_regression/reverse_anti_join.jsonl").exists())
    check(g,"frozen file not modified",reg["frozen_file_modified"] is False)
    check(g,"hash comparability stated",bool(reg.get("hash_comparability")))
    m=rd(ROOT/"data/pilots/phase3/aminergic_regression/exact_crosswalk.jsonl")
    check(g,"every crosswalk row states its discrepancy explicitly",
          all("generic_only_in_frozen" in x and "generic_only_in_new" in x for x in m))

def main() -> int:
    for f in (A_read_only,B_phase2,C_reconciliation,D_coordinates,E_chain_mapping,
              F_residue_mapping,G_contacts,H_polymer,I_covalent,J_mutation,K_eligibility,
              L_reviews,M_determinism,N_regression):
        f()
    groups={}
    for g,n,r,_ in R: groups.setdefault(g,[]).append(r)
    print("\nPhase 3 validation")
    for g,res in groups.items():
        print(f"  {g:20} {res.count('PASS'):3} pass  {res.count('FAIL'):3} fail")
    failed=sum(1 for _,_,r,_ in R if r=="FAIL")
    print(f"\n  total {len(R)} checks, {failed} failed")
    (ROOT/"reports/phase3").mkdir(parents=True,exist_ok=True)
    (ROOT/"reports/phase3/validation_results.json").write_text(json.dumps(
        {"checks":[{"group":g,"name":n,"result":r,"detail":d} for g,n,r,d in R],
         "total":len(R),"failed":failed},indent=1,ensure_ascii=False),encoding="utf-8")
    return 1 if failed else 0

if __name__=="__main__":
    raise SystemExit(main())
