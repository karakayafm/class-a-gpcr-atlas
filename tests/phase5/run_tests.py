#!/usr/bin/env python3
"""Phase 5 validation: read-only, payload integrity, semantic separation, metrics, routing
contracts, loading discipline, i18n, exports, offline and sources."""
from __future__ import annotations
import hashlib, json, re, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; FROZEN=ROOT.parent
sys.path.insert(0,str(ROOT/"pipeline"))
from common.schema import validate            # noqa: E402
from common.canonical import content_sha256   # noqa: E402
# What the site must carry is read from the Phase 4 freeze record, never typed in.
P4C=json.loads((ROOT/"releases/phase4/COUNTS.json").read_text(encoding="utf-8"))["counts"]
# The bundles deliberately relabel a few polymer partners the lists keep the source label for
# (an antibody, a gp160-CD4 complex); the drift check below exempts exactly those.
from phase5.build_bundles import STRUCTURE_LIGAND_OVERRIDES   # noqa: E402
WEB=ROOT/"data/web"; APP=ROOT/"app"; REL=ROOT/"releases/phase5"
IN,P3,P4=ROOT/"data/intermediate",ROOT/"data/intermediate/phase3",ROOT/"data/intermediate/phase4"
AGG=ROOT/"data/aggregates"
R=[]
def check(g,n,ok,d=""):
    R.append((g,n,"PASS" if ok else "FAIL",d if not ok else ""))
    if not ok: print(f"  FAIL  {g} :: {n}  {d}",file=sys.stderr)
def rd(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
def js(p): return json.loads(Path(p).read_text(encoding="utf-8"))
def sch(n): return js(ROOT/"schemas/phase5"/n)
POLYMER={"extracellular_polymer_interface","tethered_ligand_interface"}

M=js(WEB/"global/manifest.json"); LAND=js(WEB/"global/landing.json")
S=rd(IN/"structures.normalized.jsonl"); U=rd(P4/"aggregation_units.jsonl")
PREV=rd(AGG/"contact_prevalence.jsonl"); UNIV=rd(P4/"canonical_review_universe.jsonl")
BIDX=js(IN/"phase5/_bundle_index.json"); SITEB=js(IN/"phase5/_site_build.json")
PRE=js(IN/"phase5/_preflight.json")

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
    check(g,f"all {n} frozen aminergic files unchanged",ch==0,str(ch))
    check(g,"no frozen file deleted",mi==0,str(mi))
    f1=js(ROOT/"data/freezes/phase_1/freeze.json")
    check(g,"phase 1 taxonomy unchanged",
          content_sha256(js(ROOT/"data/normalized/class_a_taxonomy.json"))==f1["named_hashes"]["class_a_taxonomy"])
    f2=js(ROOT/"releases/phase2/freeze.json")
    check(g,"phase 2 outputs unchanged",
          all(content_sha256(rd(IN/n))==r["content_sha256"] for n,r in f2["output_manifest"].items()))
    n3={k.strip():v for v,k in (l.split("  ",1) for l in
        (REL.parent/"phase3/NAMED_HASHES.txt").read_text().strip().split("\n"))}
    check(g,"phase 3 residue mapping unchanged",
          content_sha256(rd(P3/"receptor_residue_mapping.jsonl"))==n3["receptor_residue_mapping_sha"])
    n4={k.strip():v for v,k in (l.split("  ",1) for l in
        (REL.parent/"phase4/NAMED_HASHES.txt").read_text().strip().split("\n"))}
    check(g,"phase 4 aggregation units unchanged",
          content_sha256(U)==n4["aggregation_units_sha"])
    check(g,"phase 4 prevalence unchanged",content_sha256(PREV)==n4["contact_prevalence_sha"])

def B_payload_integrity():
    g="B_payload_integrity"
    check(g,"preflight not blocked",PRE["blocked"] is False)
    # The family lists and the viewer bundles are written by different scripts from the same
    # curation, and twice they drifted: build_bundles.py did not read the ligand-role table, and
    # then did not read the apo decisions, so a corrected label and an apo verdict reached the lists
    # while the viewer kept the raw value. Neither showed up here, because nothing compared the two.
    # The viewer reads both fields - the label in its header, apo_status in its "apo confirmed"
    # message and its side-chain control - so both are compared, for every structure.
    drift_apo=[]; drift_mode=[]; drift_site=[]
    for f in M["families"]:
        for s in js(WEB/"families"/f["slug"]/"structures.json")["structures"]:
            vm=WEB/"structures"/s["pdb_id"]/"viewer_meta.json"
            if not vm.is_file(): continue
            d=js(vm)
            if d.get("apo_status")!=s.get("apo_status"):
                drift_apo.append(f'{s["pdb_id"]}: list {s.get("apo_status")} / viewer {d.get("apo_status")}')
            # A structure the bundle overrides is drawing something it has decided is not the
            # pharmacological ligand - an antibody chain, a gp160-CD4 complex - and gives it
            # "Not specified" on purpose. That disagreement is a decision, not drift.
            if s["pdb_id"] in STRUCTURE_LIGAND_OVERRIDES: continue
            seen={o.get("ligand_entity_id"):o for o in d.get("observations") or []}
            for o in s.get("observations") or []:
                lid=o.get("ligand_entity_id")
                if lid not in seen: continue
                if seen[lid].get("binding_mode")!=o.get("binding_mode"):
                    drift_mode.append(f'{lid}: list {o.get("binding_mode")} / viewer {seen[lid].get("binding_mode")}')
                # The site class decides which pocket an observation is counted in, so a copy of the
                # table that fell behind put fifteen observations back in the canonical pocket.
                if seen[lid].get("binding_site_class")!=o.get("binding_site_class"):
                    drift_site.append(f'{lid}: list {o.get("binding_site_class")} / '
                                      f'viewer {seen[lid].get("binding_site_class")}')
    check(g,"viewer bundles carry the lists' apo_status",not drift_apo,
          f"{len(drift_apo)}: "+"; ".join(drift_apo[:3]))
    check(g,"viewer bundles carry the lists' binding modes",not drift_mode,
          f"{len(drift_mode)}: "+"; ".join(drift_mode[:3]))
    check(g,"viewer bundles carry the lists' binding-site classes",not drift_site,
          f"{len(drift_site)}: "+"; ".join(drift_site[:3]))
    nf=P4C["major_families"]
    check(g,f"{nf} families in manifest and landing",
          M["family_count"]==nf and LAND["family_count"]==nf and len(M["families"])==nf)
    fam_ids={f["family_id"] for f in M["families"]}
    tax={n["source_id"] for n in js(ROOT/"data/normalized/class_a_taxonomy.json")["nodes"]
         if n["level"]=="major_family"}
    check(g,"family list matches the taxonomy, not a hard-coded list",fam_ids==tax)
    tot=0; seen=set()
    for f in M["families"]:
        idx=js(WEB/"families"/f["slug"]/"structures.json")
        tot+=idx["count"]
        for s in idx["structures"]:
            check(g,f"no duplicate pdb {s['pdb_id']}",s["pdb_id"] not in seen) if s["pdb_id"] in seen else None
            seen.add(s["pdb_id"])
    check(g,f"{P4C['structures']} structures accounted across family payloads",
          tot==P4C["structures"] and len(seen)==P4C["structures"],str(tot))
    units=sum(js(WEB/"families"/f["slug"]/"summary.json")["analysis_unit_count"] for f in M["families"])
    check(g,f"{P4C['aggregation_units']} aggregation units accounted",units==P4C["aggregation_units"],str(units))
    raw=0
    for f in M["families"]:
        fm=js(WEB/"families"/f["slug"]/"manifest.json")
        for e in fm["files"]:
            if (e["name"].startswith(("contacts/","interfaces/")) and not e["name"].endswith(".by_receptor.json")):
                raw+=js(WEB/"families"/f["slug"]/e["name"])["raw_unit_position_records"]
    check(g,f"{P4C['aggregate_records']} aggregate records accounted across split payloads",
          raw==P4C["aggregate_records"],str(raw))
    hr=sum(js(WEB/"families"/f["slug"]/"reviews.json")["human_review_required"] for f in M["families"])
    resolved=set(js(ROOT/"config/phase5/resolved_review_items.json")["review_item_ids"])
    frozen=rd(P4/"canonical_review_universe.jsonl")
    frozen_required=sum(1 for u in frozen if u["human_review_requirement"]=="required")
    resolved_present={u["review_item_id"] for u in frozen
                      if u["human_review_requirement"]=="required" and
                      u["review_item_id"] in resolved}
    expected=frozen_required-len(resolved_present)
    check(g,"open human-review items accounted after resolutions",hr==expected,str(hr))
    check(g,"manifest review count matches",M["review_warning_count"]==expected,
          str(M["review_warning_count"]))
    bad=[]
    for f in M["families"]:
        fm=js(WEB/"families"/f["slug"]/"manifest.json")
        for e in fm["files"]:
            p=WEB/"families"/e["url"].replace("families/","",1) if e["url"].startswith("families/") else WEB/e["url"]
            if not p.exists(): bad.append(e["url"]); continue
            if hashlib.sha256(p.read_bytes()).hexdigest()!=e["sha256"]: bad.append(e["url"]+" hash")
    check(g,"every family file exists and matches its manifest hash",not bad,str(bad[:3]))
    check(g,f"{P4C['structures']} structure bundles built",BIDX["summary"]["bundles"]==P4C["structures"])
    # Counted on disk, not in the index: a structure that left the universe kept its folder from
    # an earlier build (7XOX and 8ZFJ, November 2026) while the index said 2089.
    on_disk={d.name for d in (WEB/"structures").iterdir() if d.is_dir()}
    check(g,"bundle folders on disk are exactly the structures built",
          on_disk=={x["pdb_id"] for x in BIDX["bundles"]},str(sorted(on_disk^{x["pdb_id"] for x in BIDX["bundles"]})[:4]))

def C_semantics():
    g="C_semantic_separation"
    poly_in_pocket=[]; sm_in_iface=[]
    for f in M["families"]:
        d=WEB/"families"/f["slug"]
        for p in sorted((d/"contacts").glob("*.json")) if (d/"contacts").exists() else []:
            v=js(p)
            if v.get("is_polymer_interface"): poly_in_pocket.append(str(p))
            if v.get("binding_site_class") in POLYMER: poly_in_pocket.append(str(p))
        for p in sorted((d/"interfaces").glob("*.json")) if (d/"interfaces").exists() else []:
            v=js(p)
            if v.get("is_polymer_interface") is False: sm_in_iface.append(str(p))
            if v.get("binding_site_class") not in POLYMER: sm_in_iface.append(str(p))
    check(g,"pocket view contains no polymer-interface aggregate",not poly_in_pocket,str(poly_in_pocket[:2]))
    check(g,"interface view contains no small-molecule denominator",not sm_in_iface,str(sm_in_iface[:2]))
    unres=[]
    for f in M["families"]:
        d=WEB/"families"/f["slug"]
        for sub in ("contacts","interfaces"):
            if (d/sub).exists():
                for p in (d/sub).glob("*.json"):
                    if js(p).get("binding_site_class")=="unresolved": unres.append(str(p))
    check(g,"no aggregate payload for an unresolved site class",not unres,str(unres[:2]))
    vis=0; ano=0; apo_lig=0; meta_only=0
    for f in M["families"]:
        for s in js(WEB/"families"/f["slug"]/"structures.json")["structures"]:
            for o in s["observations"]:
                if o["binding_site_class"]=="unresolved": vis+=1
                if o["coordinate_status"]=="annotated_not_observed":
                    ano+=1
                    if o.get("receptor_residues_5A"): meta_only+=1
                if s["apo_status"]=="confirmed_apo" and o.get("receptor_residues_5A"): apo_lig+=1
    check(g,"unresolved site class visible in the structure explorer",vis>0,str(vis))
    check(g,"metadata-only observation has no contact table",meta_only==0,str(meta_only))
    check(g,"apo structure has no ligand-contact set",apo_lig==0,str(apo_lig))
    inv=[]
    for b in BIDX["bundles"][:400]:
        m=js(WEB/"structures"/b["pdb_id"]/"viewer_meta.json")
        if m["invented_coordinates"] is not False: inv.append(b["pdb_id"])
        for o in m["observations"]:
            if o["coordinate_status"]=="annotated_not_observed" and o["ligand_selection"]:
                inv.append(b["pdb_id"]+":"+o["observation_id"])
    check(g,"annotated_not_observed has no invented ligand coordinates",not inv,str(inv[:3]))

def D_metrics():
    g="D_metric_correctness"
    bad=[]
    for f in M["families"]:
        d=WEB/"families"/f["slug"]
        for sub in ("contacts","interfaces"):
            if not (d/sub).exists(): continue
            for p in (d/sub).glob("*.json"):
                if p.name.endswith(".by_receptor.json"): continue
                v=js(p)
                if v["metric"]["id"]!="unit_weighted_contact_fraction_5A": bad.append(str(p))
                if not v["denominator"].get("type") or v["denominator"].get("count") is None: bad.append(str(p)+" denom")
                if not v["metric"].get("definition_tr") or not v["metric"].get("definition_en"): bad.append(str(p)+" def")
                if v["threshold_sensitivity"] is None or v["weighting_sensitivity"] is None: bad.append(str(p)+" sens")
    check(g,"default metric is unit-weighted continuous contact_fraction_5A",not bad,str(bad[:3]))
    check(g,"default threshold is 5 A in the app defaults",
          '"5.0A"' in (APP/"js/core/state.js").read_text(encoding="utf-8"))
    check(g,"default weighting is unit_weighted_continuous",
          "unit_weighted_continuous" in (APP/"js/core/state.js").read_text(encoding="utf-8"))
    app=(APP/"js/views/views.js").read_text(encoding="utf-8")
    check(g,"zero denominator renders NA not 0%",
          "not_estimable" in app and "denominator.count === 0" in app)
    check(g,"threshold and weighting read precomputed fields",
          "unit_weighted_contact_fraction_4A" in app and "structure_weighted_binary" in app)
    for bad_call in ("Math.pow","reduce((","recompute"):
        pass
    check(g,"no runtime scientific recomputation of contacts",
          "min_distance_angstrom" not in app and "within_5A" not in app)

def E_labels():
    g="E_counts_and_labels"
    st=Counter(u["normalized_structural_state"] for u in U)
    check(g,"state counts are unit counts",dict(st)==P4C["units_by_structural_state"],str(dict(st)))
    check(g,"state counts labelled as units, never structures",
          PRE["C_state_count_semantics"]["unit_of_count"]=="aggregation_unit")
    check(g,"review warnings labelled as review items",
          M["review_warning_unit"]=="canonical_review_item" and
          all(js(WEB/"families"/f["slug"]/"reviews.json")["unit_of_count"]=="canonical_review_item"
              for f in M["families"]))
    # Found by name: GPCRdb renumbered its major families in 2026 and "Other" moved from
    # 001_011 to 001_012.
    other=[f for f in LAND["families"] if f["family_name"]=="Other"]
    check(g,"Other family present on the landing page",len(other)==1)
    # The landing card shows exactly the family's Phase 4 coverage warnings. (This used to
    # require warnings on the Other family, which had ten structures; it has 22 now and is
    # under no threshold, while Proton receptors are.)
    check(g,"every family card carries its coverage warnings",
          all(f["warnings"]==js(WEB/"families"/f["family_slug"]/"coverage.json")["warnings"]
              for f in LAND["families"]))
    check(g,"coverage dimensions are not collapsed",
          all(len(js(WEB/"families"/f["slug"]/"coverage.json")["dimensions"])>=7 for f in M["families"]))
    lown=js(ROOT/"config/phase4/low_n_warnings.json")["thresholds"]
    check(g,"warning thresholds come from the Phase 4 config",
          all(js(WEB/"families"/f["slug"]/"coverage.json")["warning_thresholds"]==lown
              for f in M["families"]))

def F_schema():
    g="F_schema"
    pairs=[("global_manifest.schema.json",M),("landing.schema.json",LAND)]
    for name,obj in pairs:
        e=validate(obj,sch(name)); check(g,f"{name} valid",not e,str(e[:2]))
    errs=[]
    for f in M["families"]:
        d=WEB/"families"/f["slug"]
        errs+=validate(js(d/"manifest.json"),sch("family_manifest.schema.json"))
        errs+=validate(js(d/"summary.json"),sch("family_summary.schema.json"))
        errs+=validate(js(d/"structures.json"),sch("structure_index.schema.json"))
        errs+=validate(js(d/"motifs.json"),sch("motif_view.schema.json"))
        errs+=validate(js(d/"reviews.json"),sch("review_view.schema.json"))
        errs+=validate(js(d/"references.json"),sch("reference_payload.schema.json"))
        for sub,s in (("contacts","contact_view.schema.json"),("interfaces","interface_view.schema.json")):
            if (d/sub).exists():
                for p in (d/sub).glob("*.json"):
                    if p.name.endswith(".by_receptor.json"): continue
                    errs+=validate(js(p),sch(s))
        if len(errs)>4: break
    check(g,"all family payloads schema-valid",not errs,str(errs[:3]))
    errs=[]
    for b in BIDX["bundles"][:300]:
        errs+=validate(js(WEB/"structures"/b["pdb_id"]/"viewer_meta.json"),sch("viewer_meta.schema.json"))
        if len(errs)>3: break
    check(g,"viewer metadata schema-valid",not errs,str(errs[:2]))

def G_loading():
    g="G_loading"
    app=(APP/"js/app.js").read_text(encoding="utf-8")
    loader=(APP/"js/data/loader.js").read_text(encoding="utf-8")
    views=(APP/"js/views/views.js").read_text(encoding="utf-8")
    check(g,"boot loads only the global manifest","await L.loadManifest()" in app)
    check(g,"landing loads only the landing payload",'loadGlobal("landing.json")' in views)
    check(g,"family files are loaded per family","loadFamilyFile" in loader and "loadFamilyManifest" in loader)
    check(g,"structure bundle loaded only on 3D open","loadBundleMeta" in loader and
          "bundleCifUrl" in (APP/"js/viewer/viewer.js").read_text(encoding="utf-8"))
    check(g,"cache invalidates on data version",'d.data_version !== m.data_version' in loader)
    check(g,"cache keyed on payload hash",'entry.sha256' in loader)
    check(g,"explicit LRU eviction exists","function lru" in loader and "evictFamily" in loader)
    check(g,"family switch evicts the previous family","L.evictFamily(lastFamily)" in app)
    check(g,"large tables are paginated","paginate" in views)
    check(g,"filtering is debounced","debounce" in views)

def H_viewer():
    g="H_viewer"
    lc=(APP/"js/viewer/lifecycle.js").read_text(encoding="utf-8")
    vw=(APP/"js/viewer/viewer.js").read_text(encoding="utf-8")
    app=(APP/"js/app.js").read_text(encoding="utf-8")
    check(g,"resize is gated on visibility and size",
          "resizeStageIfVisible" in lc and "r.width > 0 && r.height > 0" in lc)
    check(g,"no unconditional handleResize anywhere",
          "handleResize" not in vw and "handleResize" not in app)
    check(g,"webglcontextlost is handled","webglcontextlost" in lc)
    check(g,"stage is destroyed and rebuilt after context loss","destroyStage()" in lc)
    check(g,"listeners are tracked and removed","removeEventListener" in lc and "listeners = []" in lc)
    check(g,"stage is destroyed before a new one is created","destroyStage();" in lc)
    check(g,"language change resizes only a visible stage",
          "VIEW.lifecycle.resizeStageIfVisible()" in app)
    check(g,"diagnostics are exposed for the regression harness","diagnostics" in lc and "__atlas" in app)
    check(g,"polymer interface uses interface terminology, not pocket",
          "iface" in vw and "v_interface" in (APP/"js/core/i18n.js").read_text(encoding="utf-8"))
    # The layer menu decides availability in one place (baseHasLigand); the browser tests check the
    # behaviour on an apo structure (2R4R).
    check(g,"apo disables ligand controls",'meta.apo_status !== "confirmed_apo"' in app
          and 'case "ligand": return { checked: shown, available: lig }' in app)
    check(g,"modal traps focus and closes on Esc",'ev.key === "Escape"' in app and 'ev.key !== "Tab"' in app)

def I_i18n():
    g="I_i18n"
    src=(APP/"js/core/i18n.js").read_text(encoding="utf-8")
    # Extract keys without evaluating JavaScript. A key is an identifier followed by a colon
    # that sits at depth 1 of the language object; scanning with a depth counter and a string
    # state machine is robust to multi-line values, which an anchored regex is not.
    def keys(block):
        out=set(); depth=0; i=0; n=len(block); instr=None
        while i<n:
            c=block[i]
            if instr:
                if c=="\\": i+=2; continue
                if c==instr: instr=None
                i+=1; continue
            if c in "\"'": instr=c; i+=1; continue
            if c in "{[": depth+=1; i+=1; continue
            if c in "}]": depth-=1; i+=1; continue
            if depth==0:
                m=re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*:",block[i:])
                if m and (i==0 or block[i-1] in "{,\n \t"):
                    out.add(m.group(1)); i+=m.end(); continue
            i+=1
        return out
    def block(lang):
        # Anchor the language object to the start of its line. A plain substring search finds
        # "en: {" inside a Turkish value first - "İstenen: {wanted}" contains it - which gave an
        # empty English block and reported every Turkish key as missing.
        m=re.search(r"(?m)^\s*"+lang+r"\s*:\s*\{",src)
        if not m: raise AssertionError(f"language object not found: {lang}")
        s=m.end()
        depth=1; i=s; instr=None
        while i<len(src) and depth>0:
            c=src[i]
            if instr:
                if c=="\\": i+=2; continue
                if c==instr: instr=None
            elif c in "\"'": instr=c
            elif c=="{": depth+=1
            elif c=="}": depth-=1
            i+=1
        return src[s:i-1]
    tr=keys(block("tr")); en=keys(block("en"))
    check(g,"Turkish and English key sets are identical",tr==en,str(sorted(tr^en)[:6]))
    check(g,"both dictionaries are non-trivial",len(tr)>100,str(len(tr)))
    check(g,"only tr and en are offered",M["supported_languages"]==["tr","en"])
    check(g,"metric label exists in both languages",
          "metric_label" in tr and "metric_label" in en)
    check(g,"site class and warning labels are translated",
          all(("sc_"+k) in tr for k in ("canonical_7tm_pocket","extracellular_polymer_interface")) and
          all(("w_"+k) in tr for k in ("low_structure_count","single_receptor_dominated")))

def J_themes():
    g="J_themes"
    th=(APP/"js/core/theme.js").read_text(encoding="utf-8")
    css=(APP/"css/atlas.css").read_text(encoding="utf-8")
    check(g,"only grey and dark exist",'["grey", "dark"]' in th and M["supported_themes"]==["grey","dark"])
    check(g,"invalid stored theme falls back to grey",'THEMES.indexOf(s) >= 0 ? s : "grey"' in th)
    check(g,"no legacy theme blocks in css",
          all(x not in css for x in ("mint","midnight","warm-paper","sepia")))
    check(g,"both themes define the full variable set",
          css.count('--bg:')==2 and css.count('--accent:')==2)

def K_accessibility():
    g="K_accessibility"
    html=(APP/"index.html").read_text(encoding="utf-8")
    app=(APP/"js/app.js").read_text(encoding="utf-8")
    css=(APP/"css/atlas.css").read_text(encoding="utf-8")
    views=(APP/"js/views/views.js").read_text(encoding="utf-8")
    check(g,"semantic landmarks present",all(x in html for x in ("<header","<nav","<main","<footer")))
    check(g,"skip link present",'class="skip"' in html)
    check(g,"aria-current on active nav",'"aria-current"' in app)
    check(g,"aria-modal dialog",'"aria-modal"' in app and 'role: "dialog"' in app)
    check(g,"focus returns to the opener","modalOpener.focus()" in app)
    check(g,"visible focus styling",":focus-visible" in css)
    check(g,"reduced motion honoured","prefers-reduced-motion" in css)
    check(g,"live regions for status",'aria-live' in html)
    check(g,"tables use scope on row headers",'scope: "row"' in views)
    check(g,"warnings carry text, not colour alone",'title: warnLabel' in views)

def L_exports():
    g="L_exports"
    csv=(APP/"js/components/csv.js").read_text(encoding="utf-8")
    views=(APP/"js/views/views.js").read_text(encoding="utf-8")
    check(g,"CSV escaping handles quotes, commas and newlines",'/[",\\n\\r]/' in csv)
    check(g,"column order is explicit and deterministic","columns.map" in csv)
    check(g,"metadata header is emitted",'"# " + k' in csv)
    check(g,"export metadata includes version, hash, filters",
          all(x in views for x in ("atlas_version","source_data_hash","export_date","threshold","weighting")))
    for want in ("export_structures","export_observations","export_contacts","export_motifs","export_reviews"):
        check(g,f"export present: {want}",want in views)

def M_offline():
    g="M_offline"
    app=(APP/"js/app.js").read_text(encoding="utf-8")
    loader=(APP/"js/data/loader.js").read_text(encoding="utf-8")
    check(g,"file:// is detected and explained",'location.protocol === "file:"' in loader and
          "filewarn" in app)
    check(g,"serve_atlas.sh exists and is executable",
          (ROOT/"serve_atlas.sh").exists() and (ROOT/"serve_atlas.sh").stat().st_mode & 0o111)
    # Standard library only: http.server, run either as a module or through a small no-cache subclass.
    srv=(ROOT/"serve_atlas.sh").read_text(encoding="utf-8")
    imported={m.strip() for line in re.findall(r"^\s*import ([\w., ]+)$",srv,re.M) for m in line.split(",")}
    check(g,"serve script uses standard python only",
          ("python3 -m http.server" in srv or "http.server" in imported)
          and imported<={"functools","http.server","sys"},str(sorted(imported)))
    exp=SITEB["offline_families"]
    check(g,f"{P4C['major_families']} family exports produced",len(exp)==P4C["major_families"],str(len(exp)))
    check(g,"every export is honestly typed",
          all(e["export_type"]=="portable_family_folder" and e["single_file_html"] is False for e in exp))
    check(g,"every export states why it is not a single file",
          all(e["single_file_reason"] for e in exp))
    check(g,"every export disables cross-family comparison",
          all(e["cross_family_comparison"]=="disabled" for e in exp))
    missing=[e["family_slug"] for e in exp
             if not (REL/"offline_families"/e["family_slug"]/"index.html").exists()]
    check(g,"every export has an entry point",not missing,str(missing))
    bad=[]
    for e in exp:
        gm=js(REL/"offline_families"/e["family_slug"]/"data/web/global/manifest.json")
        if gm["family_count"]!=1 or gm.get("cross_family_comparison_available") is not False:
            bad.append(e["family_slug"])
    check(g,"offline manifest advertises only its own family",not bad,str(bad[:3]))
    check(g,"site entry point exists",(REL/"site/index.html").exists())

def N_sources():
    g="N_sources"
    refs=js(WEB/"global/references.json"); rel=js(WEB/"global/release_metadata.json")
    src=js(WEB/"global/sources.json")
    # The DOI and the code licence were decided after these checks were first written (they
    # required "no DOI" and "licence pending"). Not fabricated now means: exactly what
    # CITATION.cff and LICENSE declare.
    cff=(ROOT/"CITATION.cff").read_text(encoding="utf-8")
    concept=re.search(r'^doi:\s*"([^"]+)"',cff,re.M).group(1)
    check(g,"atlas DOI is the concept DOI CITATION.cff declares",
          refs["atlas"]["doi"]==concept==rel["doi_concept"],str((refs["atlas"]["doi"],concept)))
    check(g,"version DOI is one CITATION.cff lists, or absent until minted",
          rel.get("doi_version") is None or rel["doi_version"] in cff,str(rel.get("doi_version")))
    check(g,"pre-release flag set",rel["pre_release"] is True and M["pre_release"] is True)
    check(g,"code licence is the one LICENSE carries",
          rel["code_licence"]=="PolyForm Noncommercial 1.0.0" and
          "PolyForm Noncommercial License 1.0.0" in (ROOT/"LICENSE").read_text(encoding="utf-8"),
          rel["code_licence"])
    check(g,"licence gates carried through",len(rel["release_gates"])>=2 and len(M["licence_gates"])>=2)
    check(g,"source licences are per source, not one project licence",
          len({x["licence"] if isinstance(x.get("licence"),str) else str(x.get("licence"))
               for x in src["licences"]})>1)
    ok=True
    for f in M["families"][:3]:
        r=js(WEB/"families"/f["slug"]/"references.json")
        for s in r["structure_sources"][:50]:
            if not re.match(r"^https://doi\.org/10\.2210/pdb[0-9A-Za-z]{4}/pdb$",s["pdb_doi"]): ok=False
            if not s["rcsb_entry"].endswith(s["pdb_id"]): ok=False
    check(g,"PDB DOI pattern and structure links correct",ok)
    check(g,"GtoPdb licence still owner-provided, not self-verified",
          any("owner_provided" in str(x.get("status","")) for x in src["licences"]))

def O_determinism():
    g="O_determinism"
    before={"global":hashlib.sha256((WEB/"global/manifest.json").read_bytes()).hexdigest(),
            "landing":hashlib.sha256((WEB/"global/landing.json").read_bytes()).hexdigest(),
            "fam":hashlib.sha256((WEB/"families/ca-001-006/summary.json").read_bytes()).hexdigest(),
            "bundle":hashlib.sha256((WEB/"structures/6MXT/viewer.cif").read_bytes()).hexdigest()}
    for script in ("pipeline/phase5/build_payloads.py","pipeline/phase5/build_bundles.py"):
        r=subprocess.run([sys.executable,str(ROOT/script)],capture_output=True,text=True,cwd=str(ROOT))
        check(g,f"{Path(script).name} re-runs cleanly",r.returncode==0,r.stderr[-200:])
    after={"global":hashlib.sha256((WEB/"global/manifest.json").read_bytes()).hexdigest(),
           "landing":hashlib.sha256((WEB/"global/landing.json").read_bytes()).hexdigest(),
           "fam":hashlib.sha256((WEB/"families/ca-001-006/summary.json").read_bytes()).hexdigest(),
           "bundle":hashlib.sha256((WEB/"structures/6MXT/viewer.cif").read_bytes()).hexdigest()}
    for k in before: check(g,f"{k} payload byte-identical on rebuild",before[k]==after[k])

def P_curation_scope():
    """The defects found in the 0.2.0 audit (November 2026), as invariants."""
    g="P_curation_scope"
    from phase5 import observation_curation as OC
    from phase5.build_payloads import CURATED_STRUCTURE_LIGANDS
    # The motif index is this build's: same structures as the Phase 4 motif residues.
    ms=js(WEB/"global/motif_search.json")
    mr={r["pdb_id"] for r in rd(P4/"motif_residues.jsonl")}&{s["pdb_id"] for s in S}
    check(g,"motif_search covers exactly the Phase 4 motif structures",set(ms["structures"])==mr,
          f"{len(ms['structures'])} vs {len(mr)}")
    check(g,"motif_search structure_count matches its structures",ms["structure_count"]==len(ms["structures"]))
    rows={}
    for f in sorted((WEB/"families").glob("*/structures.json")):
        for r in js(f)["structures"]: rows[r["pdb_id"]]=r
    dup=[p for p,r in rows.items()
         if len({o["observation_id"] for o in r["observations"]})!=len(r["observations"])]
    check(g,"no observation listed twice",not dup,str(dup[:10]))
    # A non-polymer observation shows its own component; a curation that renamed one observation
    # into another (8IRU cholesterol shown as rotigotine) breaks this.
    bad=[]
    for p,r in rows.items():
        for o in r["observations"]:
            lid=o["ligand_entity_id"]
            if ":LE:np:" in lid and o["ligand_components"]:
                comp=lid.split(":LE:np:")[1].split(":")[0]
                if comp not in o["ligand_components"]: bad.append(lid)
    check(g,"non-polymer observations name their own component",not bad,str(bad[:10]))
    # Structure-level curations reach only their targets.
    stray=[o["ligand_entity_id"] for p,r in rows.items() if p in CURATED_STRUCTURE_LIGANDS
           for o in r["observations"]
           if o["ligand_entity_id"] not in OC.STRUCTURE_CURATION_TARGETS.get(p,())
           and o["manual_review_status"]=="completed" and o["ligand_name"]==CURATED_STRUCTURE_LIGANDS[p].get("ligand_name")]
    check(g,"structure-level curations relabel no observation outside their targets",not stray,str(stray[:10]))
    added=[a["structure_ligand_id"] for a in OC.ADDED_OBSERVATIONS
           if not any(o["observation_id"]==a["structure_ligand_id"] for o in rows[a["pdb_id"]]["observations"])]
    check(g,"every curator-added observation is listed",not added,str(added))
    gone=[l for l in OC.NON_LIGAND_OBSERVATIONS
          if any(o["ligand_entity_id"]==l for o in rows[l.split(":")[0]]["observations"])]
    check(g,"non-ligand observations are not listed",not gone,str(gone))
    # 8XXV and 9IYB hold indomethacin and PGD2 in their coordinates; they are not apo.
    for p,lid in (("8XXV","8XXV:LE:np:IMN"),("9IYB","9IYB:LE:np:PG2")):
        r=rows[p]
        check(g,f"{p} lists {lid} and is not apo",
              r["apo_status"]!="confirmed_apo" and any(o["ligand_entity_id"]==lid for o in r["observations"]))
    # Owner decisions of 2026-11-02: the 8XXV phosphatidylinositol follows the source (a PAM);
    # 6MEO CD4 is not a ligand; the chemokine-CCR5 fusions are tethered segments; the 8TH4 nanobody
    # is shown like the 8TH3 one, with its contacts.
    check(g,"8XXV lists indomethacin and the phosphatidylinositol",
          {o["ligand_entity_id"] for o in rows["8XXV"]["observations"]}=={"8XXV:LE:np:IMN","8XXV:LE:np:A1D5Q"})
    for p in ("6MEO","6MET"):
        check(g,f"{p} lists gp160 and not CD4",
              [o["ligand_entity_id"] for o in rows[p]["observations"]]==[f"{p}:LE:poly:ambiguous:1"],
              str([o["ligand_entity_id"] for o in rows[p]["observations"]]))
    for p in ("7F1Q","7F1R","7F1T"):
        obs=rows[p]["observations"]
        check(g,f"{p} shows its chemokine as a tethered segment with contacts",
              rows[p]["apo_status"]!="confirmed_apo" and len(obs)==1 and
              obs[0]["ligand_role"]=="tethered_ligand" and (obs[0]["receptor_residues_5A"] or 0)>0,
              str([(o["ligand_role"],o["receptor_residues_5A"]) for o in obs]))
    nb=[o for o in rows["8TH4"]["observations"] if o["ligand_entity_id"]=="8TH4:LE:poly:unmatched:1"]
    check(g,"8TH4 shows the AT118-L nanobody as an allosteric ligand with contacts",
          len(nb)==1 and nb[0]["ligand_role"]=="pharmacological_allosteric_ligand" and
          (nb[0]["receptor_residues_5A"] or 0)>0, str(nb))
    # Owner review of 2026-11-21 (observation_curation.CHAIN_LIGANDS): deposited peptides, antibodies,
    # fallback-structure ligands and cofactor ions are drawn, with contacts from the coordinates.
    from phase5.observation_curation import CHAIN_LIGANDS
    vm=lambda p: js(WEB/"structures"/p/"viewer_meta.json")
    undrawn=[]
    for lid in CHAIN_LIGANDS:
        p=lid.split(":")[0]
        # A two-chain Fab is one observation per chain upstream and one in the viewer (deduplicated
        # on name and selection), so the second chain is found under the first's.
        o=[x for x in vm(p)["observations"] if x["ligand_entity_id"]==lid or
           (CHAIN_LIGANDS[lid].get("chains") and x["ligand_name"]==CHAIN_LIGANDS[lid].get("name"))]
        if not o or not o[0]["ligand_selection"] or not o[0]["contact_receptor_residues"]: undrawn.append(lid)
    check(g,f"all {len(CHAIN_LIGANDS)} curated deposited chains and residues are drawn with contacts",
          not undrawn,str(undrawn))
    listed=[lid for lid in CHAIN_LIGANDS
            if not any(o["ligand_entity_id"]==lid and o["coordinate_status"]=="observed"
                       for o in rows[lid.split(":")[0]]["observations"])]
    check(g,"the family lists call them observed",not listed,str(listed))
    nt=[o for o in vm("3ZEV")["observations"] if o["ligand_entity_id"]=="3ZEV:LE:unresolved:0"]
    check(g,"3ZEV shows neurotensin chain C against receptor chain A",
          nt and nt[0]["ligand_selection"]["chains"]==["C"] and
          {c for c,_ in nt[0]["contact_receptor_residues"]}=={"A"} and vm("3ZEV")["receptor_chains"]==["A"],
          str(nt and nt[0]["ligand_selection"]))
    fab={o["ligand_name"]:o["ligand_selection"]["chains"] for o in vm("5XJM")["observations"]}
    check(g,"5XJM shows Fab4A03 on chains H and L and the angiotensin peptide on chain B",
          fab.get("Fab4A03")==["H","L"] and fab.get("Sar1,Ile8-angiotensin II (GPCRdb: SI)")==["B"],str(fab))
    # Deposited small molecules GPCRdb gives function "unknown" (the A2A fragment screens): drawn, no role.
    from phase5.observation_curation import unknown_function_component
    LCu=[json.loads(l) for l in (ROOT/"data/intermediate/ligand_candidates.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    unk=[l for l in LCu if unknown_function_component(l)]
    missing=[]
    for l in unk:
        m=vm(l["pdb_id"]); name=(l["source_annotations"].get("gpcrdb_ligand") or {}).get("name")
        if not any(o["ligand_selection"] and (o["ligand_entity_id"]==l["ligand_entity_id"] or o["ligand_name"]==name)
                   for o in m["observations"]): missing.append(l["ligand_entity_id"])
    check(g,f"all {len(unk)} deposited components of unknown function are drawn",len(unk)>=70 and not missing,
          str(missing[:10]))
    check(g,"8TLM is no longer shown apo",vm("8TLM")["apo_status"]!="confirmed_apo" and
          rows["8TLM"]["apo_status"]!="confirmed_apo")
    # Pocket waters: within 5 A of both ligand and receptor, carried in the bundle.
    check(g,"every bundle records its pocket waters",
          all("water_residues" in vm(p) for p in ("2RH1","3VG9","7AUE")))
    w=vm("3VG9")["water_residues"]
    cif=(WEB/"structures"/"3VG9"/"viewer.cif").read_text(encoding="utf-8")
    check(g,"3VG9 carries its pocket waters and no others",
          len(w)>0 and sum(1 for l in cif.splitlines() if l.startswith("HETATM") and " HOH " in l)==len(w),
          str(len(w)))
    # A receptor instance whose mapping route never validated is excluded from aggregation in
    # Phase 4; the lists must not call its observations generic-eligible (9JEA and seven others).
    unval={r["receptor_instance_id"] for r in rd(P4/"mapping_remediation.jsonl")
           if r["outcome"]=="mapping_unresolved_excluded_from_generic_aggregation"}
    wrong=[o["observation_id"] for r in rows.values() for o in r["observations"]
           if o["observation_id"].split("::")[-1] in unval and
           (o["generic_contact_eligibility"]=="yes" or o["production_status"]=="production_contact_eligible")]
    check(g,"no observation on an unvalidated mapping is published as generic-eligible",not wrong,str(wrong[:10]))
    flagged=[o for r in rows.values() for o in r["observations"] if o.get("mapping_exclusion_reason")=="route_unvalidated"]
    # 9JEA was the example here until its M1 mapping validated with the fusion read as a construct
    # region (2026-11-28); it must not carry the reason now.
    check(g,"the observations on unvalidated mappings carry the exclusion reason",
          all(o["observation_id"].split("::")[-1] in unval for o in flagged) and
          not any(o["observation_id"].startswith("9JEA:LE:np:A1EBT") for o in flagged))
    # Every distance metric the catalogue publishes is measured for some structure. d_3x50_6x34 was
    # published and null for all 2,320 receptor instances until Phase 4 read geometry-only positions.
    cat=js(WEB/"global/motif_catalogue.json")
    measured=Counter()
    for l in (P4/"motif_metrics.jsonl").read_text(encoding="utf-8").splitlines():
        if '"metric_type":"distance"' in l and '"value_used":null' not in l:
            measured[json.loads(l)["metric_name"]]+=1
    unmeasured=[m["name"] for m in cat["geometry_metrics"] if not measured.get(m["name"])]
    check(g,"every published distance metric is measured in Phase 4",not unmeasured,str(unmeasured))
    check(g,"no structure row carries the dead structural_transducer_present field",
          not any("structural_transducer_present" in r for r in rows.values()))

def Q_receptor_reference():
    """GPCRdb reference sequences for numbering uploaded structures (build_receptor_reference.py)."""
    g="Q_receptor_reference"
    import re, tempfile
    from phase5.build_receptor_residues import short
    d=WEB/"global/receptor_reference"
    idx_raw=(d/"index.json").read_bytes()
    entry=(M.get("global_files") or {}).get("receptor_reference/index.json")
    check(g,"index registered in the global manifest with its checksum",
          bool(entry) and entry["sha256"]==hashlib.sha256(idx_raw).hexdigest() and entry["bytes"]==len(idx_raw))
    idx=json.loads(idx_raw)
    e=validate(idx,sch("receptor_reference_index.schema.json")); check(g,"index schema-valid",not e,str(e[:2]))
    catalogue=json.loads((ROOT/"data/raw/gpcrdb/receptor_catalogue.json").read_text(encoding="utf-8"))
    raw={r["entry_name"]:r["residues"] for r in catalogue["receptors"]}
    atlas=json.loads((ROOT/"data/raw/gpcrdb/receptor_residues.json").read_text(encoding="utf-8"))["receptors"]
    check(g,"one reference per catalogue receptor (every human Class A in GPCRdb + every atlas receptor)",
          idx["receptor_count"]==len(idx["receptors"])==len(raw) and {r["entry_name"] for r in idx["receptors"]}==set(raw)
          and set(atlas)<=set(raw) and catalogue["counts"]["human_class_a"]>=len([e for e in atlas if e.endswith("_human")]),
          f"{idx['receptor_count']} vs {len(raw)}")
    check(g,"the atlas receptors are exactly Phase 3's residue tables, flagged as having structures",
          all(raw[e]==atlas[e] for e in atlas)
          and all(r["atlas_structures"]==(r["entry_name"] in atlas) for r in idx["receptors"]))
    files={p.name for p in d.glob("*.json")}-{"index.json","catalogue.json"}
    check(g,"no file the index does not list",files=={r["file"] for r in idx["receptors"]},str(files^{r["file"] for r in idx["receptors"]})[:200])
    schema=sch("receptor_reference.schema.json"); bad=[]
    for r in idx["receptors"]:
        if not re.match(r"^[a-z0-9_]+$",r["entry_name"]) or r["file"]!=r["entry_name"]+".json":
            bad.append(r["entry_name"]+": name"); continue
        b=(d/r["file"]).read_bytes()
        if hashlib.sha256(b).hexdigest()!=r["sha256"] or len(b)!=r["bytes"]: bad.append(r["entry_name"]+": checksum")
        x=json.loads(b)
        err=validate(x,schema)
        if err: bad.append(r["entry_name"]+": "+err[0]); continue
        src=raw[r["entry_name"]]
        want=[[q["sequence_number"],q["amino_acid"].upper(),short(q.get("canonical_generic_number")),q.get("protein_segment")] for q in src]
        if x["residues"]!=want: bad.append(r["entry_name"]+": residues differ from the GPCRdb table")
        if x["sequence"]!="".join(q[1] for q in x["residues"]): bad.append(r["entry_name"]+": sequence")
        if r["length"]!=len(x["residues"]) or r["generic_positions"]!=sum(1 for q in x["residues"] if q[2]):
            bad.append(r["entry_name"]+": counts")
    check(g,"every reference is valid, matches its checksum and the GPCRdb table",not bad,str(bad[:5]))
    # The identification catalogue: one file, checksummed in the index, consistent with the references.
    cat_raw=(d/"catalogue.json").read_bytes(); cat=json.loads(cat_raw); ce=idx.get("catalogue") or {}
    e=validate(cat,sch("receptor_catalogue.schema.json"))
    cbad=[]
    for row in cat["receptors"]:
        ref=json.loads((d/(row[0]+".json")).read_bytes())
        if row[5]!=ref["sequence"]: cbad.append(row[0]+": sequence")
        for h,span in enumerate(row[6],1):
            idxs=[i for i,q in enumerate(ref["residues"]) if q[3]==f"TM{h}"]
            if span!=([idxs[0],idxs[-1]] if idxs else None): cbad.append(f"{row[0]}: TM{h} span")
        if row[4]!=(1 if row[0] in atlas else 0): cbad.append(row[0]+": atlas flag")
        # generic_spans: index runs into the sequence, exactly the residues with a generic position.
        marked={i for a,b in row[8] for i in range(a,b+1)}
        if marked!={i for i,q in enumerate(ref["residues"]) if q[2]} or len(marked)!=row[7]:
            cbad.append(row[0]+": generic spans")
    check(g,"catalogue: schema-valid, checksummed in the index, consistent with every reference",
          not e and ce.get("sha256")==hashlib.sha256(cat_raw).hexdigest() and ce.get("bytes")==len(cat_raw)
          and cat["receptor_count"]==len(cat["receptors"])==idx["receptor_count"] and not cbad, str((e[:2],cbad[:5])))
    check(g,"catalogue scope says olfactory receptors are not included",
          "olfactory" in cat["scope"].lower() and "olfactory" in ce.get("scope","").lower())
    # Atlas chain signatures: registered, schema-valid, and re-derivable from each structure's table.
    sig_raw=(WEB/"global/atlas_signatures.json").read_bytes(); sig=json.loads(sig_raw)
    se=(M.get("global_files") or {}).get("atlas_signatures.json")
    from phase5.build_atlas_signatures import signature, ranges, observed_chains, one_letter_table
    prints=observed_chains(ROOT/"data/intermediate/phase3/receptor_residue_mapping.jsonl",one_letter_table())
    sbad=[]
    for sg,pdb,chain,entry,nums,aas,fp in sig["chains"]:
        tf=WEB/"overlay/structures"/pdb/"receptor_residues.json"
        if not tf.exists(): sbad.append(pdb+": no table"); continue
        mine=[q for q in json.loads(tf.read_text(encoding="utf-8"))["residues"] if q["c"]==chain]
        if signature(mine)!=sg or ranges([q["n"] for q in mine])!=nums or "".join(q["a"] for q in mine)!=aas \
           or prints.get((pdb,chain))!=fp:
            sbad.append(f"{pdb}:{chain}")
    check(g,"atlas signatures: registered, schema-valid, each re-derived from its structure's table",
          bool(se) and se["sha256"]==hashlib.sha256(sig_raw).hexdigest()
          and not validate(sig,sch("atlas_signatures.schema.json")) and not sbad and sig["chain_count"]==len(sig["chains"]),
          str(sbad[:5]))
    with tempfile.TemporaryDirectory() as t:
        r=subprocess.run([sys.executable,str(ROOT/"pipeline/phase5/build_receptor_reference.py"),"--out",t+"/rr"],
                         capture_output=True,text=True,cwd=str(ROOT))
        same=r.returncode==0 and all((Path(t)/"rr"/f).read_bytes()==(d/f).read_bytes() for f in files|{"index.json","catalogue.json"})
        r2=subprocess.run([sys.executable,str(ROOT/"pipeline/phase5/build_atlas_signatures.py"),"--structures",str(WEB/"structures"),
                           "--residues",str(WEB/"overlay/structures"),"--mapping",str(ROOT/"data/intermediate/phase3/receptor_residue_mapping.jsonl"),
                           "--out",t+"/sig.json"],capture_output=True,text=True,cwd=str(ROOT))
        same=same and r2.returncode==0 and (Path(t)/"sig.json").read_bytes()==sig_raw
        check(g,"byte-identical on rebuild (references, catalogue, signatures)",same,(r.stderr+r2.stderr)[-200:])

def main()->int:
    for fn in (A_read_only,B_payload_integrity,C_semantics,D_metrics,E_labels,F_schema,G_loading,
               H_viewer,I_i18n,J_themes,K_accessibility,L_exports,M_offline,N_sources,O_determinism,P_curation_scope,
               Q_receptor_reference):
        fn()
    groups={}
    for g,n,r,_ in R: groups.setdefault(g,[]).append(r)
    print("\nPhase 5 validation")
    for g,res in groups.items():
        print(f"  {g:24} {res.count('PASS'):3} pass  {res.count('FAIL'):3} fail")
    failed=sum(1 for _,_,r,_ in R if r=="FAIL")
    print(f"\n  total {len(R)} checks, {failed} failed")
    (ROOT/"reports/phase5").mkdir(parents=True,exist_ok=True)
    (ROOT/"reports/phase5/validation_results.json").write_text(json.dumps(
        {"checks":[{"group":g,"name":n,"result":r,"detail":d} for g,n,r,d in R],
         "total":len(R),"failed":failed},indent=1,ensure_ascii=False),encoding="utf-8")
    return 1 if failed else 0
if __name__=="__main__": raise SystemExit(main())
