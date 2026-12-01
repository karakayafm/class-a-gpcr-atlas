#!/usr/bin/env python3
"""Browser tests for superposing a structure the reader uploads (views/localupload.js, align.js).

Serves a built site, opens the viewer in headless Chrome, hands it files made from the coordinate
cache (local_fixtures.py) through the real file input, and checks what comes out: the fit against the
atlas's own superposition of the same deposition, the geometry against the pipeline's values, model
separation, re-fitting from the coordinates as loaded, the error paths, cleanup, the PDB export read
back, and that the file goes nowhere - no request, no storage, no address.

    python3 tests/phase5/local_browser_tests.py [SITE_DIR]      (default releases/phase5/site)
"""
from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/phase5"))
import cdp                                  # noqa: E402
import local_fixtures                       # noqa: E402

PORT = int(os.environ.get("ATLAS_LOCAL_PORT", "8797"))         # and PORT + 1 for the offline export
CDP_PORT = int(os.environ.get("CDP_PORT", "9341"))
R = []


def check(group, name, ok, detail=""):
    R.append((group, name, "PASS" if ok else "FAIL", "" if ok else str(detail)[:400]))
    if not ok:
        print(f"  FAIL  {group} :: {name}  {str(detail)[:400]}", file=sys.stderr)


def pipeline_metrics(pdb):
    out = {}
    for line in (ROOT / "data/intermediate/phase4/motif_metrics.jsonl").open(encoding="utf-8"):
        if f'"pdb_id":"{pdb}"' not in line:
            continue
        r = json.loads(line)
        if r["metric_type"] == "distance":
            out.setdefault(r["receptor_instance_id"], {})[r["metric_name"]] = r
    return out


def main() -> int:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "releases/phase5/site"
    tmp = Path(tempfile.mkdtemp(prefix="atlas-local-"))
    fx = local_fixtures.build(tmp / "fixtures")
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--directory", str(site)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    prof = tmp / "profile"
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    proc = subprocess.Popen([chrome, "--headless=new", f"--remote-debugging-port={CDP_PORT}",
                             f"--user-data-dir={prof}", "--use-gl=angle", "--use-angle=swiftshader-webgl",
                             "--enable-unsafe-swiftshader", "--disable-gpu-sandbox", "--window-size=1400,900",
                             "--no-first-run", "--no-default-browser-check", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    requests = []
    try:
        c = cdp.Chrome(CDP_PORT)
        for d in ("Page", "Runtime", "DOM"):
            c.call(d + ".enable")
        # Every request the page makes, with the start of its body, recorded on every document the
        # tab loads, for the privacy check.
        c.call("Page.addScriptToEvaluateOnNewDocument", {"source":
            "window.__req=[];const of=window.fetch;window.fetch=function(u,o){window.__req.push(String(u&&u.url||u)+' '+"
            "(o&&o.body?String(o.body).slice(0,200):''));return of.apply(this,arguments)};"
            "const oo=XMLHttpRequest.prototype.open,os=XMLHttpRequest.prototype.send;"
            "XMLHttpRequest.prototype.open=function(m,u){this.__u=u;return oo.apply(this,arguments)};"
            "XMLHttpRequest.prototype.send=function(b){window.__req.push(String(this.__u)+' '+(b?String(b).slice(0,200):''));"
            "return os.apply(this,arguments)};"
            "const ob=navigator.sendBeacon&&navigator.sendBeacon.bind(navigator);if(ob)navigator.sendBeacon=function(u,d){"
            "window.__req.push(String(u)+' '+String(d).slice(0,200));return ob(u,d)};"})

        def wait(expr, tries=160, delay=0.25):
            for _ in range(tries):
                try:
                    v = c.eval(expr)
                    if v:
                        return v
                except Exception:
                    pass
                time.sleep(delay)
            return None

        def js(expr):
            return c.eval(expr)

        def open_viewer(pdb, fam):
            js("(()=>{const b=document.getElementById('modal-close');"
               "if(b&&!document.getElementById('modal').hidden)b.click();return 1})()")
            time.sleep(0.4)
            c.goto(f"http://127.0.0.1:{PORT}/#family={fam}&view=structures")
            time.sleep(0.3)
            c.goto(f"http://127.0.0.1:{PORT}/#family={fam}&view=3d&pdb={pdb}")
            return wait("!!document.getElementById('local-structure-file') && "
                        "document.querySelectorAll('canvas').length>0 && "
                        "!!(window.__atlas && window.__atlas.overlays)")

        def upload(path):
            palette("structures")     # the upload steps live in the Superpose palette; read them shown
            doc = c.call("DOM.getDocument", {"depth": -1})["root"]["nodeId"]
            node = c.call("DOM.querySelector", {"nodeId": doc, "selector": "#local-structure-file"})["nodeId"]
            c.call("DOM.setFileInputFiles", {"nodeId": node, "files": [path]})
            return wait("(()=>{const e=document.querySelector('.local-upload > .align-status');"
                        "if(e&&!e.hidden&&e.classList.contains('align-error'))return 'error:'+e.textContent;"
                        "const f=document.querySelector('.local-steps .align-error');"
                        "if(f&&!document.querySelector('.local-steps button'))return 'error:'+f.textContent;"
                        "const s=document.querySelector('.local-steps');"
                        "return s&&s.querySelector('button')&&('steps:'+s.innerText)})()", 200)

        def set_reference(entry):
            js("(()=>{const i=document.querySelector('.local-steps input[type=search]');i.value='%s';"
               "i.dispatchEvent(new Event('change'));return 1})()" % entry)
            time.sleep(0.5)
            return wait("(()=>{const s=document.querySelector('.local-steps');return s&&s.querySelector('button')&&s.innerText})()")

        def set_model(i):
            js("(()=>{const s=document.querySelector('.local-steps select');s.value='%d';"
               "s.dispatchEvent(new Event('change'));return 1})()" % i)
            time.sleep(0.5)
            return wait("(()=>{const s=document.querySelector('.local-steps');return s&&s.querySelector('button')&&s.innerText})()")

        def superpose(confirm=False):
            before = len(js("window.__atlas.overlays()"))
            if confirm:
                js("(()=>{const b=document.querySelector('.local-confirm input');if(b&&!b.checked){b.checked=true;"
                   "b.dispatchEvent(new Event('change'));}return 1})()")
                time.sleep(0.3)
            state = js("(()=>{const b=[...document.querySelectorAll('.local-steps button')].pop();"
                       "if(!b)return 'none';if(b.disabled)return 'disabled';b.click();return 'clicked'})()")
            if state != "clicked":
                return state
            wait("window.__atlas.overlays().length>%d" % before, 200)
            return js("window.__atlas.overlays()")[-1]

        def atlas_overlay(pdb):
            js("(()=>{const i=document.querySelector('.align-input');i.value='%s';"
               "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()" % pdb)
            wait("window.__atlas.overlays().some(o=>o.id==='%s')" % pdb, 200)
            return next((o for o in js("window.__atlas.overlays()") if o["id"] == pdb), None)

        def scene():
            return json.loads(js("JSON.stringify(window.__atlas.sceneReps())"))
        # The layers live in the tool palettes (js/design/layout.js): Display, Interactions and Surfaces
        # by layer, colouring in Scene. Each control carries the layer menu's key (id|layer[|value]); a
        # palette applies to the structure its picker names when more than one is on screen.
        HOME = {"shown": "display", "cartoon": "display", "sidechains": "display", "labels": "display",
                "ligand": "display", "ligandMode": "display", "waters": "display", "lipids": "display",
                "transducer": "display", "ligandix": "interactions", "inter": "interactions",
                "intra": "interactions", "distances": "interactions", "surfaceReceptor": "surfaces",
                "surfaceLigand": "surfaces"}
        def palette(pid):
            js("(()=>{const f=document.querySelector('.tp-pal[data-pal=\"%s\"]');"
               "if(!f||!f.isConnected){const b=document.querySelector('.tp-tool[data-pal=\"%s\"]');if(b)b.click();}"
               "else if(f.classList.contains('is-folded'))f.querySelector('.tp-pal-btn').click();return 1})()" % (pid, pid))
            time.sleep(0.4)
        def palette_of(key):
            parts = key.split("|")
            if parts[0] == "display": return "scene", None
            return HOME.get(parts[1], "display") if len(parts) > 1 else "display", parts[0]
        def aim(pid, row):
            if row: js("(()=>{const b=document.querySelector('.tp-pal[data-pal=\"%s\"] .cl-target[data-target=\"%s\"]');"
                       "if(b&&b.getAttribute('aria-checked')!=='true')b.click();return 1})()" % (pid, row)); time.sleep(0.3)
        def menu_open():
            palette("display")
        def menu_sub(row):
            pid, r = palette_of(row if "|" in row else row + "|cartoon")
            palette(pid); aim(pid, r)
        def item(key):
            if key.endswith("|ligandix"):
                # Protein-ligand is a group in the Interactions palette, not a row: offered when its
                # types are shown, on when one of them is chosen.
                return js("(()=>{const p=document.querySelector('.tp-pal[data-pal=\"interactions\"]');if(!p)return null;"
                          "const rows=[...p.querySelectorAll('[data-cell^=\"%s|ctype|\"]')];"
                          "return {checked:rows.some(r=>r.getAttribute('aria-checked')==='true')?'true':'false',"
                          "disabled:!p.querySelector('.cl-contacts'),busy:false}})()" % key)
            return js("(()=>{const b=document.querySelector('.tp-pal [data-cell=\"%s\"]');return b?{checked:b.getAttribute('aria-checked')||b.getAttribute('aria-pressed'),"
                      "disabled:b.getAttribute('aria-disabled')==='true'||b.disabled,busy:b.getAttribute('aria-busy')==='true'}:null})()" % key)
        def sub_item(key):
            menu_sub(key); return item(key)
        def menu_click(key):
            menu_sub(key)
            js("(()=>{const b=document.querySelector('.tp-pal [data-cell=\"%s\"]');if(b)b.click();return 1})()" % key)
            time.sleep(0.8)
            wait("(()=>{const b=document.querySelector('.tp-pal [data-cell=\"%s\"]');return !b||b.getAttribute('aria-busy')!=='true'})()" % key, 80)
        def menu_set(key, on):
            st = sub_item(key)
            if st and (st["checked"] == "true") != on: menu_click(key)
        def atom_reps(comp):
            return [r for r in comp["reps"] if r["type"] in ("licorice", "ball+stick")]
        def ix_panel(row):
            """Opens the Interactions palette on a structure (or on all of them)."""
            menu_sub(row + "|ligandix")
        def ix_preset(row, name):
            ix_panel(row)
            js("(()=>{const b=document.querySelector('.tp-pal [data-cell=\"%s|ligandix|preset|%s\"]');if(b)b.click();return 1})()" % (row, name))
            time.sleep(0.9)
        def ix_note(row):
            """The Protein-ligand note (off / All / ...), which the palette writes after its title."""
            ix_panel(row)
            t = js("(()=>{const g=[...document.querySelectorAll('.tp-pal[data-pal=\"interactions\"] .tp-group-title')]"
                   ".find(x=>x.parentElement.querySelector('.cl-contacts'));return g?g.textContent:''})()") or ""
            return t.split(" · ")[-1] if " · " in t else ""
        def ix_tick(row):
            """Ticked when some interaction type is chosen, as the menu row was."""
            ix_panel(row)
            st = js("[...document.querySelectorAll('.tp-pal [data-cell^=\"%s|ligandix|ctype|\"]')].map(x=>x.getAttribute('aria-checked'))" % row) or []
            return "✓" if "true" in st else "–" if "mixed" in st else ""
        def ix_vertices(comp):
            return sum(r["vertices"] or 0 for r in comp["reps"] if r["type"] == "contact")
        def contact_reps(comp):
            return [r for r in comp["reps"] if r["type"] == "contact"]
        def side_texts():
            return js("[...document.querySelectorAll('.viewer-tools > *')].map(b=>b.textContent.trim())") or []
        def geometry_matches(rows, pdb, group, label):
            expected = pipeline_metrics(pdb)
            inst = next(iter(sorted(expected)), None)
            bad, one_sided = [], []
            for r in rows:
                e = expected.get(inst, {}).get(r["name"])
                if not e:
                    continue
                val = e["primary_value_angstrom"] if e["value_used"] == "primary" else e["fallback_min_heavy_atom_angstrom"]
                # Where the pipeline's own residue mapping did not place a position, it computed
                # nothing; the viewer reads the position from the structure's residue table. That is a
                # difference of mapping source, not of the rule, and it is reported, not compared.
                if val is None or r["value"] is None:
                    if (val is None) != (r["value"] is None):
                        one_sided.append(f"{r['name']}: browser {r['value']} pipeline {val}")
                    continue
                same = (r["value"] is None and val is None) or (
                    r["value"] is not None and val is not None and abs(r["value"] - val) <= 0.01)
                if not same or r["used"] != e["value_used"]:
                    bad.append(f"{r['name']}: browser {r['value']}/{r['used']} pipeline {val}/{e['value_used']}")
            check(group, f"{label}: geometry read from NGL matches the pipeline where both measure ({pdb})", not bad, bad)
            if one_sided:
                print(f"  note  {group} :: {label} {pdb}: measured on one side only: {one_sided}")

        # ---- A. the same structure, written the way MD tools write it -------------------------
        g = "self"
        check(g, "viewer opens with the upload control", bool(open_viewer("2RH1", "ca-001-001")))
        st = upload(fx["self_md"])
        check(g, "file read and steps shown", bool(st) and st.startswith("steps:"), st)
        check(g, "segment-ID chain is named as such", "segment ID; chain column blank" in (st or ""), st)
        check(g, "hetero groups listed unclassified, including the ligand", "CAU" in (st or ""), st)
        ov = superpose()
        ok = isinstance(ov, dict)
        check(g, "superposed", ok, ov)
        if ok:
            check(g, "RMSD onto itself < 0.01 A", ov["rmsd"] < 0.01, ov["rmsd"])
            check(g, "fit on at least 250 positions", ov["n"] >= 250, ov["n"])
            check(g, "secondary structure computed for a file without HELIX records", ov["helixResidues"] > 150,
                  ov["helixResidues"])
            S = ov["summary"]
            check(g, "mapping status ok, TM identity >= 95% (T4L residues meet TM5/TM6 ends)",
                  S["status"] == "ok" and S["tmIdentity"] >= 0.95, S)
            check(g, "reference pocket used when no ligand is chosen", S["pocketFromBase"] is True)
            geo = S["geometry"]
            check(g, "all nine published distance metrics are shown",
                  len(geo["base"]) == 9 and any(r["name"] == "d_3x50_6x34" for r in geo["base"]),
                  [r["name"] for r in geo["base"]])
            check(g, "identity is reported over the TM helices and the whole alignment, with pair counts",
                  S["tmCompared"] >= 50 and S["compared"] >= S["tmCompared"] and "dropped" in S, S)
            check(g, "geometry identical for the two copies", all(
                (a["value"] is None and b["value"] is None) or abs(a["value"] - b["value"]) < 1e-3
                for a, b in zip(geo["base"], geo["local"])), geo)
            geometry_matches(geo["base"], "2RH1", g, "base")
            pdb_text = js("window.__atlas.localExport('%s','pdb')" % ov["id"])
            back = js("""(async()=>{const s=await NGL.autoLoad(new Blob([%s]),{ext:'pdb'});
               const o=[];s.eachAtom(a=>{if(a.atomname==='CA')o.push([a.chainname,a.resno,a.inscode,+a.x.toFixed(3),+a.y.toFixed(3),+a.z.toFixed(3)])});
               return JSON.stringify(o)})()""" % json.dumps(pdb_text))
            back = json.loads(back)
            check(g, "PDB export reads back: chain kept as PROA, residues renumbered as given",
                  bool(back) and back[0][0] == "PROA" and back[0][1] > 1000, back[:2])
            csv = js("window.__atlas.localExport('%s','csv')" % ov["id"])
            check(g, "CSV export names the method and quotes every field",
                  csv and csv.splitlines()[0].startswith('"local_id"') and "sequence alignment to the GPCRdb reference" in csv)
            check(g, "CSV carries both identities, their pair counts and the unnumbered count",
                  all(h in csv.splitlines()[0] for h in ('"tm_identity"', '"tm_pairs_compared"',
                      '"whole_alignment_identity"', '"pairs_compared"', '"residues_unnumbered_low_local_identity"')))

        # ---- B. a deposited multi-chain mmCIF, gzipped, against the atlas's own overlay -------
        g = "equivalence"
        st = upload(fx["3SN6"])
        check(g, "3SN6 gzip mmCIF read", bool(st) and st.startswith("steps:"), st)
        check(g, "receptor chain R chosen by default", bool(st) and "Receptor chain\nR " in st or "\nR —" in (st or ""), st)
        lov = superpose()
        aov = atlas_overlay("3SN6")
        if isinstance(lov, dict) and aov:
            check(g, "3SN6 upload equals the atlas overlay (n)", lov["n"] == aov["n"], (lov["n"], aov["n"]))
            check(g, "3SN6 upload equals the atlas overlay (RMSD within 0.005 A)", abs(lov["rmsd"] - aov["rmsd"]) <= 0.005,
                  (lov["rmsd"], aov["rmsd"]))
            geometry_matches(lov["summary"]["geometry"]["local"], "3SN6", g, "upload")
        else:
            check(g, "3SN6 upload and atlas overlay both present", False, (lov, aov))
        st = upload(fx["3UON"])
        check(g, "an M2 file opened on beta2 is identified as acm2_human, not given the receptor on screen",
              bool(st) and "Identified in the local catalogue" in st and "acm2_human" in st and "below 90%" not in st, st)
        st = set_reference("adrb2_human")
        check(g, "forced onto the beta2 reference, the M2 chain still asks for confirmation", bool(st) and "below 90%" in st, st)
        js("(()=>{const b=document.querySelector('.local-others summary');if(b)b.click();"
           "const c=document.querySelector('.local-candidate[data-entry=\"acm2_human\"]');c.click();return 1})()")
        st = wait("(()=>{const s=document.querySelector('.local-steps');return s&&!/below 90%/.test(s.innerText)&&s.querySelector('button')&&s.innerText})()")
        check(g, "and one click on its card puts it back", bool(st) and "below 90%" not in st, st)
        lov = superpose()
        aov = atlas_overlay("3UON")
        if isinstance(lov, dict) and aov:
            check(g, "3UON upload equals the atlas overlay (n)", lov["n"] == aov["n"], (lov["n"], aov["n"]))
            check(g, "3UON upload equals the atlas overlay (RMSD within 0.005 A)", abs(lov["rmsd"] - aov["rmsd"]) <= 0.005,
                  (lov["rmsd"], aov["rmsd"]))
            geometry_matches(lov["summary"]["geometry"]["local"], "3UON", g, "upload")

        # ---- C. models, fit set, cleanup -------------------------------------------------------
        g = "models"
        check(g, "viewer reopens clean", bool(open_viewer("2RH1", "ca-001-001")) and js("window.__atlas.overlays().length") == 0)
        st = upload(fx["multi"])
        check(g, "three models offered", js("document.querySelector('.local-steps select') && "
                                            "document.querySelector('.local-steps select').options.length") == 3)
        o1 = superpose()
        st = upload(fx["multi"]); set_model(2)
        o3 = superpose()
        if isinstance(o1, dict) and isinstance(o3, dict):
            check(g, "each overlay holds one model", o1["models"] == 1 and o3["models"] == 1, (o1["models"], o3["models"]))
            check(g, "each overlay holds one model's atoms", o1["atoms"] == o3["atoms"] and o1["atoms"] < 4000, (o1["atoms"], o3["atoms"]))
            check(g, "model 1 fits onto 2RH1 at ~0 A", o1["rmsd"] < 0.01, o1["rmsd"])
            check(g, "model 3 (TM6 moved 3 A) fits worse", o3["rmsd"] > 0.3, o3["rmsd"])
            top = [d["segment"] for d in o3["summary"]["top"][:5]]
            check(g, "model 3's largest displacements are on TM6", top.count("TM6") >= 4, top)
            bands = o3["summary"]["bands"]
            check(g, "displacement bands: four, blue to red, no green, counts cover every shared position",
                  len(bands) == 4 and [b["colour"] for b in bands] == [0x2c7bb6, 0xabd9e9, 0xfdae61, 0xd7191c]
                  and sum(b["n"] for b in bands) == o3["n"], bands)
            check(g, "local ids are distinct", o1["id"] != o3["id"], (o1["id"], o3["id"]))
            rm_before = o3["rmsd"]
            js("(()=>{const r=[...document.querySelectorAll('input[name=\"local-fit-%s\"]')].find(x=>x.value==='tm');"
               "r.checked=true;r.dispatchEvent(new Event('change'));return 1})()" % o3["id"])
            time.sleep(0.6)
            t3 = next(o for o in js("window.__atlas.overlays()") if o["id"] == o3["id"])
            check(g, "7TM-only fit uses fewer positions", t3["n"] < o3["n"], (t3["n"], o3["n"]))
            js("(()=>{const r=[...document.querySelectorAll('input[name=\"local-fit-%s\"]')].find(x=>x.value==='all');"
               "r.checked=true;r.dispatchEvent(new Event('change'));return 1})()" % o3["id"])
            time.sleep(0.6)
            a3 = next(o for o in js("window.__atlas.overlays()") if o["id"] == o3["id"])
            check(g, "back to all-shared gives the first fit exactly (no transform drift)",
                  abs(a3["rmsd"] - rm_before) < 1e-6 and a3["n"] == o3["n"], (a3["rmsd"], rm_before))
        n_before = js("window.__atlas.overlays().length")
        js("(()=>{const row=[...document.querySelectorAll('.align-row')].find(r=>(r.querySelector('strong')||{}).textContent==='%s');"
           "row.querySelector('button.btn.tiny').click();return 1})()" % (o1["id"] if isinstance(o1, dict) else "LOCAL-1"))
        time.sleep(0.4)
        check(g, "removing an upload removes its overlay", js("window.__atlas.overlays().length") == n_before - 1)
        js("(()=>{const b=document.getElementById('modal-close');if(b)b.click();return 1})()")
        time.sleep(0.4)
        check(g, "closing the viewer forgets the uploads", js("window.__atlas.overlays().length") == 0)

        # ---- C2. a hetero group named like a protein residue; a chain over the alignment limit ---
        g = "hetero"
        open_viewer("2RH1", "ca-001-001")
        st = upload(fx["hetero_ala"])
        check(g, "the ALA hetero group is listed", bool(st) and "ALA ×1" in st, st)
        js("(()=>{const l=[...document.querySelectorAll('.local-hetero label')].find(x=>x.textContent.includes('ALA'));"
           "const b=l.querySelector('input');b.checked=true;b.dispatchEvent(new Event('change'));return 1})()")
        oh = superpose()
        if isinstance(oh, dict):
            check(g, "only that residue's atoms are the ligand, not the receptor's alanines",
                  oh["heteroAtoms"] == fx["hetero_ala_atoms"], (oh["heteroAtoms"], fx["hetero_ala_atoms"]))
            check(g, "its contacts are the carazolol pocket, a few dozen residues at most",
                  5 <= len(oh["contacts"]) <= 40, len(oh["contacts"]))
            check(g, "the pocket from the hetero group is used, not the reference pocket",
                  oh["summary"]["pocketFromBase"] is False)
        else:
            check(g, "superposed with the ALA group chosen", False, oh)
        st = upload(fx["long_chain"])
        check(g, "a chain over the alignment limit is listed with the limit, the receptor still chosen",
              bool(st) and "1,500" in st and "Receptor chain" in st, st)

        # ---- D. errors -------------------------------------------------------------------------
        g = "errors"
        open_viewer("2RH1", "ca-001-001")
        for key, needle in (("empty", "empty"), ("garbage", "no atoms"), ("water_only", "No protein chain"),
                            ("bcif", "BinaryCIF"),
                            ("gzip_bomb", "50 MB"), ("too_large", "25 MB")):
            st = upload(fx[key])
            check(g, f"{key}: specific error shown", bool(st) and st.startswith("error:") and needle in st, st)
            check(g, f"{key}: nothing added to the scene", js("window.__atlas.overlays().length") == 0)

        # ---- E. the file goes nowhere ---------------------------------------------------------
        g = "privacy"
        reqs = js("JSON.stringify(window.__req||[])") or "[]"
        names = ["2rh1_md_style", "3sn6.cif", "3uon.cif", "2rh1_three_models", "water_only", "bomb.pdb"]
        check(g, "no request carries a file name", not any(n in reqs for n in names), reqs[:400])
        check(g, "no request carries file content", "ATOM  " not in reqs and "_atom_site" not in reqs)
        store = js("JSON.stringify([Object.entries(localStorage),Object.entries(sessionStorage)])")
        check(g, "nothing about the upload in local or session storage", not any(n in store for n in names), store[:300])
        check(g, "nothing about the upload in the address", not any(n in js("location.href") for n in names))

        # ---- E2. an offline family export, as build_site.py wrote it ------------------------------
        g = "offline"
        off = ROOT / "releases/phase5/offline_families" / "ca-001-001"   # the export the build wrote
        if off.is_dir():
            osrv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT + 1), "--directory", str(off)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1.5)
            try:
                for lang, needle in (("en", "offline family export"), ("tr", "çevrimdışı aile dışa aktarımı")):
                    c.goto(f"http://127.0.0.1:{PORT + 1}/#family=ca-001-001&view=3d&pdb=2RH1")
                    js("(()=>{const s=document.getElementById('lang');if(s&&s.value!=='%s'){s.value='%s';"
                       "s.dispatchEvent(new Event('change'));}return 1})()" % (lang, lang))
                    ok = wait("document.querySelectorAll('canvas').length>0 && !!document.querySelector('.local-upload')", 160)
                    text = js("(document.querySelector('.local-upload')||{}).innerText||''") or ""
                    check(g, f"export ({lang}): no upload control is drawn",
                          bool(ok) and js("!document.getElementById('local-structure-file')"), text[:200])
                    check(g, f"export ({lang}): the reason is shown", needle in text.lower(), text[:200])
            finally:
                osrv.terminate()
        else:
            check(g, "an offline family export is present next to the site", False, str(off))

        # ---- E2b. which receptor an upload is: the local catalogue, the atlas's own structures -------
        g = "identify"
        steps_text = lambda: js("(document.querySelector('.local-steps')||{}).innerText||''") or ""
        # 9LMP (GPR4) on screen, 2RH1 uploaded: the reference is beta2 from the catalogue, not GPR4.
        open_viewer("9LMP", "ca-001-001")
        st = upload(fx["2RH1"])
        check(g, "2RH1 opened on GPR4 is identified as adrb2_human automatically (not gpr4_human)",
              bool(st) and "Identified in the local catalogue" in st and "adrb2_human" in st and "TM identity below 30%" not in st, st)
        check(g, "the ranking ran in a worker", js("window.__atlas.identifyWorker()") is True)
        check(g, "it is recognised as the atlas's 2RH1, residue for residue, and the atlas numbering is offered",
              "matches atlas structure 2RH1 (chain A)" in st and js("!!document.querySelector('input[name=local-numbering][value=atlas]')")
              and js("document.querySelector('input[name=local-numbering][value=sequence]').checked"), st)
        js("(()=>{const r=document.querySelector('input[name=local-numbering][value=atlas]');r.checked=true;"
           "r.dispatchEvent(new Event('change'));return 1})()")
        lo = superpose()
        aov = atlas_overlay("2RH1")
        if isinstance(lo, dict) and aov:
            check(g, "with the atlas numbering, the upload gives the PDB-code superposition's n and RMSD",
                  lo["n"] == aov["n"] and abs(lo["rmsd"] - aov["rmsd"]) <= 0.005, (lo["n"], aov["n"], lo["rmsd"], aov["rmsd"]))
            csv = js("window.__atlas.localExport('%s','csv')" % lo["id"]) or ""
            check(g, "the export says it was numbered with the atlas structure 2RH1:A",
                  "atlas structure-based mapping of 2RH1:A" in csv)
        else:
            check(g, "2RH1 upload and the 2RH1 atlas overlay both present", False, (lo, aov))
        # Forced onto GPR4: refused as before, with the catalogue's better matches one click away.
        st = upload(fx["2RH1"]); set_reference("gpr4_human")
        st = steps_text()
        check(g, "forced onto gpr4_human the chain is refused, and adrb2_human is suggested",
              "TM identity below 30%" in st and js("!!document.querySelector('.local-candidate[data-entry=\"adrb2_human\"]')"), st)
        js("(()=>{const c=document.querySelector('.local-candidate[data-entry=\"adrb2_human\"]');c.click();return 1})()")
        st = wait("(()=>{const s=document.querySelector('.local-steps');return s&&!/below 30%/.test(s.innerText)&&s.innerText})()")
        check(g, "the suggestion puts it right", bool(st) and "below 30%" not in st, st)
        # A renumbered copy (an MD file): beta2 by sequence, but no atlas structure is proposed.
        st = upload(fx["self_md"])
        check(g, "a renumbered 2RH1 is identified by sequence but not taken for the atlas structure",
              bool(st) and "adrb2_human" in st and "matches atlas structure" not in st, st)
        # Not a receptor: nothing is chosen, the closest are shown as suggestions only.
        st = upload(fx["nonreceptor"])
        st = st or steps_text()
        check(g, "a chain that is not a receptor gets no reference; the closest are suggestions",
              "No confident match in the local catalogue" in st and not js("!!document.querySelector('input[name=local-fit]')"), st)
        # Responsiveness: a controlled workload in the ranking, and a main-thread heartbeat that must keep
        # ticking while it runs - in the worker, and on the forced main-thread path (one alignment per task).
        def beat_start():
            js("(()=>{window.__beats=[];clearInterval(window.__beatTimer);"
               "window.__beatTimer=setInterval(()=>window.__beats.push(performance.now()),20);return 1})()")
        def beat_during():
            info = js("window.__atlas.identifyLast()") or {}
            b = [t for t in (js("window.__beats") or []) if info.get("started", 0) <= t <= info.get("finished", 0)]
            gaps = [y - x for x, y in zip(b, b[1:])]
            return info, len(b), (max(gaps) if gaps else None)
        def ranked(info):
            return json.dumps([[p["chain"], [[c["entry"], round(c["gate_identity"], 9), c["mapped_upper"], c["aligned"]]
                                             for c in p["candidates"]]] for p in (info.get("result") or {}).get("perChain", [])])
        open_viewer("2RH1", "ca-001-001")
        js("window.__atlas.identifyTest({delays:[800]})"); beat_start()
        upload(fx["2RH1"])
        w_info, w_ticks, w_gap = beat_during()
        # Not blocked: ticks kept coming, and no gap reached half of the 800 ms workload (headless
        # SwiftShader rendering alone gives gaps of a few hundred ms now and then).
        check(g, "worker path: the page kept ticking through an 800 ms ranking",
              w_info.get("paths") == ["worker"] and w_ticks >= 10 and w_gap is not None and w_gap < 400,
              (w_info.get("paths"), w_ticks, w_gap))
        js("window.__atlas.identifyTest({delays:[800],forceFallback:true})"); beat_start()
        upload(fx["2RH1"])
        m_info, m_ticks, m_gap = beat_during()
        check(g, "main-thread path: one alignment per task, the page keeps ticking",
              m_info.get("paths") == ["main"] and m_ticks >= 5 and m_gap is not None and m_gap < 400,
              (m_info.get("paths"), m_ticks, m_gap))
        check(g, "worker and main-thread rankings are identical", ranked(w_info) == ranked(m_info) and ranked(w_info) != "[]")
        # A slow identification of an older file never paints over the file chosen after it.
        js("window.__atlas.identifyTest({delays:[2500,0]})")
        def choose(path):
            doc = c.call("DOM.getDocument", {"depth": -1})["root"]["nodeId"]
            node = c.call("DOM.querySelector", {"nodeId": doc, "selector": "#local-structure-file"})["nodeId"]
            c.call("DOM.setFileInputFiles", {"nodeId": node, "files": [path]})
        choose(fx["3UON"]); time.sleep(0.4); choose(fx["2RH1"])
        time.sleep(4)
        st = steps_text()
        check(g, "a slower, older upload is dropped: the panel shows the file chosen last",
              "2rh1_as_deposited.pdb" in st and "adrb2_human" in st and "3uon" not in st.lower() and "acm2_human" not in st.split("Other candidates")[0], st[:300])
        # The worker fails: the request is answered on the main thread, with the same ranking.
        js("window.__atlas.identifyTest({failNext:true})")
        upload(fx["2RH1"])
        f_info = js("window.__atlas.identifyLast()") or {}
        check(g, "a failing worker is replaced by the main thread, with the same ranking",
              f_info.get("paths") == ["main"] and ranked(f_info) == ranked(w_info), f_info.get("paths"))
        js("window.__atlas.identifyTest({})")
        c.call("Page.reload"); time.sleep(2)     # a fresh page, with a worker again, for what follows

        # An upload with its ligand chosen: focus draws lines from the upload's own focused residue.
        open_viewer("2RH1", "ca-001-001")
        upload(fx["2RH1"])
        js("(()=>{document.querySelectorAll('.local-steps input[type=checkbox]').forEach(b=>{"
           "if(!b.checked&&!b.closest('.local-confirm')&&/CAU/.test(b.parentElement.textContent)){b.checked=true;"
           "b.dispatchEvent(new Event('change'));}});return 1})()")
        time.sleep(0.4)
        lo = superpose()
        if isinstance(lo, dict):
            ix_preset(lo["id"], "all"); time.sleep(0.3)
            js("(()=>{const i=document.querySelector('.focus-input');i.value='6x51';"
               "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()")
            time.sleep(2.5)
            reps_now = json.loads(js("JSON.stringify(window.__atlas.sceneReps())"))
            up = [(r["sele"], r["vertices"] or 0) for o in reps_now["overlays"] if o["id"] == lo["id"]
                  for r in o["reps"] if r["type"] == "contact"]
            check(g, "focus on an upload with its ligand: lines from its own 6x51 (289:A), with geometry",
                  bool(up) and all(s.startswith("(289:A) or (") for s, _ in up) and sum(v for _, v in up) > 0, up)
            js("[...document.querySelectorAll('.focus-controls button')].pop().click()"); time.sleep(1)
        else:
            check(g, "2RH1 upload with CAU superposed", False, lo)

        # Core motif positions as the fit set: at least 12, the positions written to the exports.
        open_viewer("2RH1", "ca-001-001")
        st = upload(fx["3SN6"])
        js("(()=>{const r=document.querySelector('input[name=local-fit][value=motifs]');r.checked=true;"
           "r.dispatchEvent(new Event('change'));return 1})()")
        lo = superpose()
        if isinstance(lo, dict):
            core = set(json.loads((ROOT / "config/phase4/motifs.core.json").read_text(encoding="utf-8"))["all_positions"])
            csv = js("window.__atlas.localExport('%s','csv')" % lo["id"]) or ""
            pdbtxt = js("window.__atlas.localExport('%s','pdb')" % lo["id"]) or ""
            import csv as csvmod, io
            table = list(csvmod.DictReader(io.StringIO(csv)))
            used = (table[0]["fit_generic_positions"].split() if table else [])
            check(g, "the export records how the reference was chosen",
                  bool(table) and table[0]["reference_selection"].startswith("identified automatically in the local catalogue"),
                  table[0]["reference_selection"] if table else None)
            check(g, "core-motif fit: 12-21 positions, all of them core motif positions, written to CSV and PDB",
                  12 <= lo["n"] <= 21 and len(used) == lo["n"] and set(used) <= core
                  and "core motif positions" in pdbtxt and "Fit positions: " in pdbtxt
                  and re.findall(r"\b\d+x\d+\b", pdbtxt[pdbtxt.index("Fit positions: "):].split("\nATOM")[0]) == used,
                  (lo["n"], used))
        else:
            check(g, "3SN6 superposed on the core motif positions", False, (st, lo))

        # ---- E3. the layer menu and the scene: weights, colours, distances, availability ------------
        g = "scene"

        # 9IJE (the structure the reader reported on): Protein-ligand is one control, its types the state.
        open_viewer("9IJE", "ca-001-001")
        z = scene()
        menu_sub("9IJE")
        check(g, "9IJE new scene: no type chosen, no contact geometry, the row unticked and 'off'",
              z["scene"]["contactTypes"] == {} and ix_vertices(z["base"]) == 0 and ix_tick("9IJE") == "" and ix_note("9IJE") == "off",
              (z["scene"]["contactTypes"], ix_vertices(z["base"]), ix_tick("9IJE"), ix_note("9IJE")))
        ix_preset("9IJE", "all")
        z = scene()
        check(g, "9IJE All: lines built (non-empty buffers), the row ticked, distance text on with the drawn types",
              ix_vertices(z["base"]) > 0 and ix_tick("9IJE") == "✓" and ix_note("9IJE") == "All"
              and all(r["labelVisible"] for r in contact_reps(z["base"])), (ix_vertices(z["base"]), ix_tick("9IJE")))
        ix_preset("9IJE", "none")
        z = scene()
        check(g, "9IJE None: nothing built, the row unticked", ix_vertices(z["base"]) == 0 and not contact_reps(z["base"])
              and ix_tick("9IJE") == "")
        ix_panel("9IJE")
        js("(()=>{document.querySelector('[data-cell=\"9IJE|ligandix|ctype|hbond\"]').click();return 1})()"); time.sleep(0.9)
        z = scene()
        check(g, "9IJE hydrogen bonds alone: one kind drawn, with geometry, the row ticked",
              z["scene"]["contactTypes"] == {"9IJE": ["hbond"]} and len(contact_reps(z["base"])) == 1
              and ix_vertices(z["base"]) > 0 and ix_tick("9IJE") == "✓", (z["scene"]["contactTypes"], ix_vertices(z["base"])))
        ix_preset("9IJE", "none")
        # The keyboard walk through the cascading menu, pointing to open its Protein-ligand panel and
        # the narrow-screen drill-down were checks of the layer menu, which the tool palettes replaced
        # (2026-11-30); the palettes' own behaviour is covered by the design's browser checks.
        ix_preset("9IJE", "none")

        # A single structure: the menu is there, the side panel holds actions only, sticks are lighter,
        # and nothing is drawn as an interaction until the reader asks for it.
        open_viewer("2RH1", "ca-001-001")
        single = scene()
        menu_open()
        check(g, "single structure: the tool rail is there, and the layer palettes name no structure to pick",
              js("document.querySelectorAll('.tp-tool').length") >= 8 and
              not js("!!document.querySelector('.tp-pal[data-pal=\"display\"] .cl-targets')"))
        texts = side_texts()
        check(g, "single structure: the side panel keeps actions only (layers in the menu, view tools on the canvas)",
              not any(x in texts for x in ("Receptor cartoon", "Side chains", "Motif labels", "Interactions", "Hide ligand",
                                           "Ligand", "Pocket/interface surface", "Show lipid interactions", "Transducer",
                                           "Snapshot", "2D diagram", "Black background", "White background"))
              and "Measure" in texts and not js("!!document.querySelector('.structure-switch')"), texts)
        check(g, "no view tools on the canvas: background, snapshot and 2D are in the Scene palette",
              js("!!document.querySelector('.theme-switch[role=switch]')") and not js("!!document.querySelector('.tp-capture')")
              and js("[...document.querySelectorAll('#viewer-toolbar .canvas-tool, #viewer-toolbar .theme-switch')].every(b=>b.hidden)"))
        bg0 = js("document.querySelector('.theme-switch').getAttribute('aria-checked')")
        js("document.querySelector('.theme-switch').click()"); time.sleep(0.4)
        bg1 = js("document.querySelector('.theme-switch').getAttribute('aria-checked')")
        js("document.querySelector('.theme-switch').click()"); time.sleep(0.4)
        check(g, "the sun / moon switch flips the background", bg0 != bg1, (bg0, bg1))
        check(g, "single structure: sticks thinned lightly (licorice x0.75, ball+stick x0.8), cartoon untouched",
              all(abs((r["radiusScale"] or 1) - 0.75) < 1e-6 for r in single["base"]["reps"] if r["type"] == "licorice")
              and all((r["radiusScale"] or 1) <= 0.8 + 1e-6 for r in single["base"]["reps"] if r["type"] == "ball+stick")
              # untouched = the background's own ribbon opacity: 0.68 on black, 0.5 on white (the default)
              and all(r["opacity"] in (0.68, 0.5) for r in single["base"]["reps"] if r["type"] == "cartoon"), single["base"])
        menu_sub("2RH1")
        check(g, "no interaction is drawn by default; Protein-ligand says off", not contact_reps(single["base"])
              and ix_note("2RH1") == "off")
        # Protein-ligand is one control: its panel holds the presets and the types, nothing is chosen at first.
        ix_panel("2RH1")
        types = js("[...document.querySelectorAll('.tp-pal[data-pal=\"interactions\"] [data-cell^=\"2RH1|ligandix|\"]')].map(x=>x.dataset.cell.split('|').slice(2).join(':')+'='+(x.getAttribute('aria-checked')||'action'))") or []
        check(g, "Protein-ligand shows its presets (All, None) and the eight types, none chosen",
              types[:2] == ["preset:all=action", "preset:none=action"] and len(types) == 10
              and all(x.endswith("=false") for x in types[2:]), types)
        ix_preset("2RH1", "all")
        s0 = scene()
        check(g, "All: the lines appear, with their distance text (one structure); the row says All",
              bool(contact_reps(s0["base"])) and any(r["labelVisible"] for r in contact_reps(s0["base"]))
              and sum(r["vertices"] or 0 for r in contact_reps(s0["base"])) > 0 and ix_note("2RH1") == "All",
              (contact_reps(s0["base"]), ix_note("2RH1")))
        n_all = len(contact_reps(s0["base"]))
        lines_before = n_all
        menu_click("2RH1|distances")
        s1 = scene()
        check(g, "Distances off: the text goes, the interaction lines stay",
              len(contact_reps(s1["base"])) == lines_before and not any(r["labelVisible"] for r in contact_reps(s1["base"])),
              contact_reps(s1["base"]))
        check(g, "the item reads back unticked", (item("2RH1|distances") or {}).get("checked") == "false")
        menu_click("2RH1|distances")
        # The H-bond + ionic preset is not offered in the Interactions palette (All and None only).
        ix_preset("2RH1", "none")
        check(g, "None: no lines, and the row says off", not contact_reps(scene()["base"]) and ix_note("2RH1") == "off")
        ix_panel("2RH1")
        js("(()=>{const b=document.querySelector('.tp-pal [data-cell=\"2RH1|ligandix|ctype|hydrophobic\"]');b.click();return 1})()"); time.sleep(0.9)
        check(g, "ticking one type turns the lines on with that type alone",
              scene()["scene"]["contactTypes"] == {"2RH1": ["hydrophobic"]} and len(contact_reps(scene()["base"])) == 1
              and ix_note("2RH1") == "1 type")
        js("(()=>{const b=document.querySelector('.tp-pal [data-cell=\"2RH1|ligandix|ctype|hydrophobic\"]');b.click();return 1})()"); time.sleep(0.9)
        check(g, "unticking the last type turns them off", not contact_reps(scene()["base"]) and ix_note("2RH1") == "off")
        # Measuring runs only while the Measure palette is open: opening another palette stops it.
        palette("measure"); time.sleep(0.6)
        m_on = js("document.querySelector('.tp-tool[data-pal=\"measure\"]').getAttribute('aria-pressed')") == "true"
        palette("display"); time.sleep(0.6)
        m_off = js("document.querySelector('.tp-tool[data-pal=\"measure\"]').getAttribute('aria-pressed')") == "false"
        check(g, "Measure palette starts measuring; switching to another palette stops it", m_on and m_off, (m_on, m_off))
        # Measurement mode: thin bonds, atoms kept a clickable size.
        js("(()=>{const b=[...document.querySelectorAll('.viewer-tools button')].find(x=>x.textContent.trim()==='Measure');b.click();return 1})()")
        time.sleep(1)
        bs = [r for r in scene()["base"]["reps"] if r["type"] == "ball+stick"]
        js("(()=>{const b=[...document.querySelectorAll('.viewer-tools button')].find(x=>x.textContent.trim()==='Measure');b.click();return 1})()")
        time.sleep(1)
        check(g, "measurement mode draws thin ball-and-stick (radius x0.5)",
              bool(bs) and all((r["radiusScale"] or 1) <= 0.5 + 1e-6 for r in bs), bs)
        menu_click("2RH1|cartoon")
        aov0 = atlas_overlay("3SN6")            # superposing redraws the reference in its colour
        check(g, "a cartoon switched off stays off when the scene is redrawn",
              not any(r["type"] == "cartoon" for r in scene()["base"]["reps"]))
        menu_click("2RH1|cartoon")
        check(g, "and comes back when switched on", any(r["type"] == "cartoon" for r in scene()["base"]["reps"]))
        while js("window.__atlas.overlays().length"):
            js("(()=>{const b=[...document.querySelectorAll('.align-row button[aria-label]')].filter(x=>!x.classList.contains('structure-colour')).pop();b.click();return 1})()")
            time.sleep(0.8)
        menu_click("2RH1|inter")
        check(g, "Inter-helical loads its numbering table and goes on",
              (item("2RH1|inter") or {}).get("checked") == "true", item("2RH1|inter"))
        menu_click("2RH1|inter")
        base_list = []                           # one palette is open at a time: read each in turn
        for pid in ("display", "interactions", "surfaces"):
            palette(pid)
            base_list += js("[...document.querySelectorAll('.tp-pal [data-cell^=\"2RH1|\"]')].map(x=>x.dataset.cell.split('|')[1])") or []
        check(g, "the reference's palettes list its helical layers, lipids and transducer",
              all(x in base_list for x in ("inter", "intra", "lipids", "transducer", "distances", "surfaceLigand")), base_list)
        # The keyboard walk through the layer menu and pointing to open it were checks of the menu the
        # tool palettes replaced (2026-11-30).
        # Focus on: positions and motif names, marked on every structure, everything else hidden.
        before_focus = json.dumps(scene()["base"])
        js("(()=>{const i=document.querySelector('.focus-input');i.value='6x51 DRY';"
           "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()")
        time.sleep(2.5)
        note_hidden = js("(document.querySelector('.focus-note')||{hidden:true}).hidden")
        marked = js("document.querySelector('.focus-input').value")
        changed = json.dumps(scene()["base"]) != before_focus
        check(g, "Focus on takes positions and motif names, redraws the scene, and says nothing when all were read",
              note_hidden and marked == "6x51 DRY" and changed, (note_hidden, marked, changed))
        js("(()=>{const i=document.querySelector('.focus-input');i.value='6x51 zzz';"
           "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()")
        time.sleep(1.5)
        check(g, "and says what it did not recognise", "zzz" in (js("(document.querySelector('.focus-note')||{}).textContent") or ""))
        # With protein-ligand interactions on, focusing keeps the focused residues' lines to the ligand -
        # theirs only - measured on what NGL actually built (vertices in the contact buffers).
        def ix(comp):
            return [(r["sele"], r["vertices"] or 0) for r in contact_reps(comp)]
        def focus_on(text):
            js("(()=>{const i=document.querySelector('.focus-input');i.value='%s';"
               "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()" % text)
            time.sleep(2.5)
        def focus_clear():
            js("[...document.querySelectorAll('.focus-controls button')].pop().click()"); time.sleep(1.5)
        focus_clear()                            # the checks above left 6x51 marked
        ix_preset("2RH1", "all")
        shell = ix(scene()["base"])
        check(g, "protein-ligand on (no focus): lines from the whole contact shell, with geometry",
              bool(shell) and sum(v for _, v in shell) > 0 and all("113:A" in s for s, _ in shell), shell)
        focus_on("6x51")
        f1 = ix(scene()["base"])
        check(g, "focus on a generic position: lines from that residue alone (289:A = 6x51), with geometry",
              bool(f1) and all(s.startswith("((289:A)) or (") for s, _ in f1) and sum(v for _, v in f1) > 0, f1)
        focus_on("aromatic pocket")
        f2 = ix(scene()["base"])
        check(g, "focus on a motif name: lines from its residues (6x48 6x51 6x52 7x42), with geometry",
              bool(f2) and all(all(k in s for k in ("286:A", "289:A", "290:A", "316:A")) for s, _ in f2)
              and sum(v for _, v in f2) > 0, f2)
        focus_on("1x50")
        f3 = ix(scene()["base"])
        check(g, "focus on a residue with no ligand contact: nothing drawn, nothing broken",
              all(s.startswith("((51:A)) or (") for s, _ in f3) and sum(v for _, v in f3) == 0, f3)
        focus_clear()
        back = ix(scene()["base"])
        check(g, "clearing the focus brings the whole shell's lines back exactly", back == shell, (back[:1], shell[:1]))
        # A residue picked in the binding-site list, then "show only the selection".
        js("(()=>{const b=[...document.querySelectorAll('.residue-picker .residue-button')].find(x=>/D3x32/.test(x.textContent));b.click();return 1})()")
        time.sleep(0.8)
        js("(()=>{const b=document.querySelector('.focus-toggle');b.click();return 1})()"); time.sleep(2)
        f4 = ix(scene()["base"])
        check(g, "a picked residue shown alone keeps its lines to the ligand (113:A = D3x32), with geometry",
              bool(f4) and all(s.startswith("((113:A)) or (") for s, _ in f4) and sum(v for _, v in f4) > 0, f4)
        js("(()=>{const b=document.querySelector('.focus-toggle');if(b)b.click();return 1})()"); time.sleep(1)
        js("(()=>{const b=[...document.querySelectorAll('.residue-picker .residue-button')].find(x=>/D3x32/.test(x.textContent));b.click();return 1})()")
        time.sleep(1)
        check(g, "and leaving it restores the whole shell", ix(scene()["base"]) == shell)
        ix_preset("2RH1", "none")
        js("[...document.querySelectorAll('.focus-controls button')].pop().click()"); time.sleep(1)
        check(g, "clearing the focus empties the field", js("document.querySelector('.focus-input').value") == "")

        # A superposition: structure colours, thinner, no interactions until asked, distances off.
        aov = atlas_overlay("3SN6")
        check(g, "superposed: no interaction drawn by default on any structure",
              not any(contact_reps(x) for x in (scene()["base"], scene()["overlays"][0])))
        # One structure's choice leaves the others alone; All structures applies to every one.
        ix_preset("2RH1", "all")
        one = scene()
        menu_sub("all")                          # the All structures row shows the mixed state
        check(g, "a type chosen for the reference does not turn the overlay's lines on",
              ix_vertices(one["base"]) > 0 and ix_vertices(one["overlays"][0]) == 0 and ix_tick("all") == "–",
              (ix_vertices(one["base"]), ix_vertices(one["overlays"][0]), ix_tick("all")))
        ix_preset("all", "all")
        sc = scene()
        check(g, "superposed: every atom in its structure's colour, base and overlay",
              all(r["colorScheme"] == "uniform" for x in (sc["base"], sc["overlays"][0]) for r in atom_reps(x)), sc)
        check(g, "superposed: thinner sticks and a lighter cartoon",
              all((r["radiusScale"] or 1) <= 0.66 for x in (sc["base"], sc["overlays"][0]) for r in atom_reps(x))
              and all(r["opacity"] <= 0.6 for x in (sc["base"], sc["overlays"][0]) for r in x["reps"] if r["type"] == "cartoon"), sc)
        check(g, "superposed: interaction lines, when asked for, keep their type colours",
              all(contact_reps(x) for x in (sc["base"], sc["overlays"][0]))
              and all(r["colorScheme"] != "uniform" for x in (sc["base"], sc["overlays"][0]) for r in contact_reps(x)))
        check(g, "superposed: distance text off by default on every structure",
              not any(r["labelVisible"] for x in (sc["base"], sc["overlays"][0]) for r in contact_reps(x)))
        js("(()=>{const i=document.querySelector('.focus-input');i.value='6x51';"
           "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()")
        time.sleep(2.5)
        so = scene(); ov_ix = [(r["sele"], r["vertices"] or 0) for r in contact_reps(so["overlays"][0])]
        check(g, "focus in a superposition: the atlas overlay draws lines from its own 6x51 (289:R), with geometry",
              bool(ov_ix) and all(s.startswith("(289:R) or (") for s, _ in ov_ix) and sum(v for _, v in ov_ix) > 0, ov_ix)
        js("[...document.querySelectorAll('.focus-controls button')].pop().click()"); time.sleep(1.5)
        check(g, "and clearing it brings back the overlay's whole shell",
              all("289:R" not in r["sele"][:12] for r in contact_reps(scene()["overlays"][0])) and contact_reps(scene()["overlays"][0]))
        # The binding-site list follows the active structure; each row carries its colour well.
        base_rows = js("[...document.querySelectorAll('.residue-picker .residue-button')].map(b=>b.innerText).join('|')")
        js("(()=>{const r=[...document.querySelectorAll('.align-row')].find(x=>(x.querySelector('strong')||{}).textContent==='3SN6');"
           "r.click();return 1})()")
        time.sleep(1)
        ov_rows = js("[...document.querySelectorAll('.residue-picker .residue-button')].map(b=>b.innerText).join('|')")
        title = js("[...document.querySelectorAll('.viewer-section-title')].map(x=>x.textContent).join(' / ')") or ""
        check(g, "the binding-site list follows the active structure (its own residues and distances)",
              "3SN6" in title and ov_rows and ov_rows != base_rows, (title, ov_rows[:120], base_rows[:120]))
        js("(()=>{const b=document.querySelector('.residue-picker .residue-button');b.click();return 1})()"); time.sleep(0.8)
        check(g, "a residue picked there is picked on that structure",
              js("document.querySelector('.residue-picker .residue-button').classList.contains('selected')"))
        js("(()=>{const b=document.querySelector('.residue-picker .residue-button');b.click();return 1})()"); time.sleep(0.5)
        js("(()=>{const r=[...document.querySelectorAll('.align-row')].find(x=>(x.querySelector('strong')||{}).textContent==='2RH1');"
           "r.click();return 1})()")
        time.sleep(0.8)
        check(g, "every structure's row carries a colour well with a caret; no separate active-structure strip",
              js("document.querySelectorAll('.align-row .structure-colour .structure-colour-caret').length") == 2
              and not js("!!document.querySelector('.structure-switch')"))
        ov_list = []
        for pid in ("display", "interactions", "surfaces"):
            palette(pid); aim(pid, "3SN6")
            ov_list += js("[...document.querySelectorAll('.tp-pal [data-cell^=\"3SN6|\"]')].map(x=>x.dataset.cell.split('|')[1])") or []
        check(g, "an overlay's palettes do not list layers it cannot have (helical, lipids, transducer)",
              not any(x in ov_list for x in ("inter", "intra", "lipids", "transducer")) and "ligandix" in ov_list, ov_list)
        menu_click("3SN6|distances")
        check(g, "Distances on an overlay turns its distance text on",
              any(r["labelVisible"] for o in scene()["overlays"] for r in contact_reps(o)))
        menu_click("3SN6|distances")
        menu_click("display|mode|element")
        se = scene()
        check(g, "element colours: atoms switch on every structure, cartoons stay in the structure colour",
              all(r["colorScheme"] == "element" for x in (se["base"], se["overlays"][0]) for r in atom_reps(x))
              and all(r["colorScheme"] == "uniform" for x in (se["base"], se["overlays"][0]) for r in x["reps"] if r["type"] == "cartoon"))
        base_before = len(se["base"]["reps"]); ov_before = len(se["overlays"][0]["reps"])
        menu_click("3SN6|sidechains")
        s2 = scene()
        check(g, "a layer changes on its structure only, without making it active",
              len(s2["overlays"][0]["reps"]) == ov_before - 1 and len(s2["base"]["reps"]) == base_before
              and js("(document.querySelector('.align-row.is-active strong')||{}).textContent") != "3SN6")
        check(g, "All structures shows a mixed layer as mixed", (sub_item("all|sidechains") or {}).get("checked") == "mixed")
        menu_click("all|sidechains")
        s3 = scene()
        check(g, "All structures switches the layer on every structure",
              len(s3["overlays"][0]["reps"]) == ov_before and len(s3["base"]["reps"]) == base_before)
        menu_click("2RH1|shown")
        s4 = scene()
        rows = js("[...document.querySelectorAll('.align-row')].map(r=>r.innerText).join(' ')") or ""
        check(g, "Show off hides the reference only; layers kept, fit unchanged, row marked hidden",
              s4["base"]["visible"] is False and len(s4["base"]["reps"]) == base_before and f"{aov['rmsd']:.2f}" in rows
              and js("(document.querySelector('.tp-pal .cl-target[data-target=\"2RH1\"]')||{classList:{contains:()=>false}}).classList.contains('is-hidden')"), (s4["base"]["visible"], rows[:200]))
        menu_click("2RH1|shown")
        # A colour the reader chose survives a change of mode.
        chosen = js("""(()=>{const w=[...document.querySelectorAll('.structure-colour')].find(b=>(b.getAttribute('aria-label')||'').includes('3SN6'));
            if(!w)return null;w.click();const pop=w.parentElement.querySelector('.colour-pop')||document.querySelector('.colour-pop:not([hidden])');
            const c=[...pop.querySelectorAll('.colour-preset:not(.colour-add)')].find(x=>!x.classList.contains('selected'));
            const hex=c.getAttribute('data-colour')||c.style.backgroundColor;c.click();return hex})()""")
        time.sleep(0.8)
        def overlay_colour():
            return {r["colorValue"] for o in scene()["overlays"] if o["id"] == "3SN6" for r in atom_reps(o)}
        before_mode = overlay_colour()
        menu_click("display|mode|structure"); after_mode = overlay_colour()
        menu_click("display|mode|element")
        check(g, "a colour the reader chose survives a change of colour mode",
              bool(chosen) and len(before_mode) == 1 and before_mode == after_mode == overlay_colour(), (chosen, before_mode, after_mode))
        # Escape on the layer list and the narrow-screen drill-down were checks of the layer menu (2026-11-30).
        # An upload: displacement colour wins on its cartoon whatever the mode; hiding the reference
        # changes no number in its export.
        st_up = upload(fx["multi"]); set_model(2); lo = superpose()
        if isinstance(lo, dict):
            csv_before = js("window.__atlas.localExport('%s','csv')" % lo["id"])
            js("(()=>{const l=[...document.querySelectorAll('.local-details label')].find(x=>/displacement/i.test(x.textContent));"
               "const b=l.querySelector('input');b.checked=true;b.dispatchEvent(new Event('change'));return 1})()")
            time.sleep(1)
            base_cart = [r for r in scene()["base"]["reps"] if r["type"] == "cartoon"]
            check(g, "with displacement colouring on, the reference is drawn neutral grey, not its colour",
                  bool(base_cart) and base_cart[0]["colorValue"] in ("#c3c8cf", 0xc3c8cf), base_cart)
            for mode in ("structure", "element"):
                menu_click("display|mode|" + mode)
                cart = [r for o in scene()["overlays"] if o["id"] == lo["id"] for r in o["reps"] if r["type"] == "cartoon"]
                check(g, f"displacement colouring wins on the upload's cartoon ({mode} colours)",
                      bool(cart) and cart[0]["colorScheme"] not in ("uniform", "element"), cart)
            menu_click("2RH1|shown")
            check(g, "hiding the reference changes nothing in the upload's export",
                  js("window.__atlas.localExport('%s','csv')" % lo["id"]) == csv_before)
            menu_click("2RH1|shown")
            js("(()=>{const l=[...document.querySelectorAll('.local-details label')].find(x=>/displacement/i.test(x.textContent));"
               "const b=l.querySelector('input');b.checked=false;b.dispatchEvent(new Event('change'));return 1})()")
            time.sleep(1)
            base_cart = [r for r in scene()["base"]["reps"] if r["type"] == "cartoon"]
            check(g, "and its own colour comes back when displacement colouring is off",
                  bool(base_cart) and base_cart[0]["colorValue"] not in ("#c3c8cf", 0xc3c8cf), base_cart)
        ix_preset("2RH1", "none")                 # back off, as the single structure had them
        # Remove every overlay: the single structure is drawn exactly as before the superposition.
        while js("window.__atlas.overlays().length"):
            js("(()=>{const b=[...document.querySelectorAll('.align-row button')].pop();b.click();return 1})()")
            time.sleep(0.8)
        after = scene()
        check(g, "after the last overlay, the single structure's representations are as before",
              json.dumps(after["base"]) == json.dumps(single["base"]), (after["base"], single["base"]))
        check(g, "and the palettes are back to the one structure (no structure picker)",
              (menu_open() or True) and not js("!!document.querySelector('.tp-pal .cl-targets')"))

        # Availability: an apo reference, an apo atlas overlay, a bound one, an upload without hetero
        # atoms. A layer a structure has nothing on is disabled and unticked, never shown on.
        open_viewer("2R4R", "ca-001-001")
        atlas_overlay("2R4S")
        sc = scene()
        check(g, "a new scene starts with structure colours and thin sticks",
              all(r["colorScheme"] == "uniform" for x in (sc["base"], sc["overlays"][0]) for r in atom_reps(x))
              and all((r["radiusScale"] or 1) <= 0.66 for x in (sc["base"], sc["overlays"][0]) for r in atom_reps(x)), sc)
        check(g, "a new scene starts with the defaults ticked",
              (sub_item("display|mode|structure") or {}).get("checked") == "true")
        check(g, "a new scene starts with no interaction type chosen", scene()["scene"]["contactTypes"] == {},
              scene()["scene"])
        NOT_APO = ("sidechains", "labels", "ligand", "ligandix", "distances", "surfaceLigand")
        for pdb in ("2R4R", "2R4S"):
            cells = {l: sub_item(f"{pdb}|{l}") for l in ("cartoon",) + NOT_APO}
            check(g, f"apo {pdb}: the cartoon is offered, ligand-dependent layers are not",
                  cells["cartoon"] and not cells["cartoon"]["disabled"] and cells["cartoon"]["checked"] == "true" and
                  all(cells[l] and cells[l]["disabled"] and cells[l]["checked"] in ("false", None) for l in NOT_APO), cells)
        check(g, "a layer no structure has is disabled under All structures",
              all((sub_item(f"all|{l}") or {}).get("disabled") for l in NOT_APO) and not sub_item("all|cartoon")["disabled"])
        atlas_overlay("3SN6")
        check(g, "a layer becomes available when one structure has it, and counts only that one",
              all(not sub_item(f"all|{l}")["disabled"] and sub_item(f"all|{l}")["checked"] == "true"
                  for l in ("sidechains", "labels", "ligand"))
              and not sub_item("all|ligandix")["disabled"] and ix_note("all") == "off",
              {l: sub_item(f"all|{l}") for l in ("sidechains", "labels", "ligand", "interactions")})
        menu_click("all|ligand")
        check(g, "All structures leaves the structures without the layer alone",
              sub_item("3SN6|ligand")["checked"] == "false" and sub_item("2R4R|ligand")["disabled"] and sub_item("2R4S|ligand")["disabled"])
        menu_click("all|ligand")
        st_up = upload(fx["self_md"]); lo = superpose(confirm=True)
        if isinstance(lo, dict):
            lc = {l: sub_item(f"{lo['id']}|{l}") for l in ("cartoon", "sidechains", "ligand", "ligandix", "labels")}
            has_contacts = bool(lo.get("contacts"))
            check(g, "an upload without hetero atoms: no ligand or interaction layer",
                  lo.get("heteroAtoms") == 0 and lc["ligand"]["disabled"] and lc["ligandix"]["disabled"]
                  and lc["ligand"]["checked"] == "false", (lo.get("heteroAtoms"), lc))
            check(g, "an upload without hetero atoms: side chains offered exactly when the reference pocket gives contacts",
                  lc["sidechains"]["disabled"] == (not has_contacts) and lc["labels"]["disabled"] == (not has_contacts),
                  (has_contacts, lc))
        else:
            check(g, "upload without hetero atoms superposed on the apo reference", False, (st_up, lo))

        # Pocket residues the mapping leaves unnumbered are labelled with their own number and a star.
        open_viewer("2RH1", "ca-001-001")
        st_up = upload(fx["3SN6"])
        set_reference("5ht2c_human")
        js("(()=>{document.querySelectorAll('.local-steps input[type=checkbox]').forEach(b=>{if(!b.checked&&!b.closest('.local-confirm')){"
           "b.checked=true;b.dispatchEvent(new Event('change'));}});return 1})()")
        time.sleep(0.5)
        lo = superpose(confirm=True)
        if isinstance(lo, dict):
            un = (lo.get("summary") or {}).get("unnumberedContacts") or []
            texts = [x for o in scene()["overlays"] if o["id"] == lo["id"] for r in o["reps"] if r["type"] == "label" for x in (r["labels"] or [])]
            starred = [x for x in texts if x.endswith("*")]
            check(g, "unnumbered pocket residues get a starred label of their own (A222* style)",
                  bool(un) and len(starred) == len(un) and all(re.fullmatch(r"[A-Z]-?\d+[A-Z]?\*", x) for x in starred),
                  (un, starred))
            check(g, "numbered pocket residues keep their generic labels", any("x" in x and not x.endswith("*") for x in texts), texts[:10])
            note = js("(document.querySelector('.local-unnumbered')||{}).textContent||''") or ""
            check(g, "the details say how many and what the star means", str(len(un)) in note and "*" in note, note)
        else:
            check(g, "3SN6 upload against the 5-HT2C reference superposed", False, (st_up, lo))

        # ---- E4. reopening the viewer while a structure loads -----------------------------------
        # Requests are held in the page so the window is long and deterministic: the previous
        # structure's side panel and layer menu must be gone while the next one loads, an add already
        # in flight when the viewer reopens must not land in the new scene, and an add tried in the
        # window must be refused.
        g = "lifecycle"
        open_viewer("2RH1", "ca-001-001")
        atlas_overlay("3SN6")
        menu_open()
        check(g, "set-up: a superposition with the tool rail and a layer palette on screen",
              js("document.querySelectorAll('.tp-tool').length") >= 8 and js("document.querySelectorAll('.tp-pal [data-cell]').length") > 0
              and len(js("window.__atlas.overlays()")) == 1)
        js("""(()=>{window.__hold={};
          if(!window.__holdInstalled){window.__holdInstalled=1;
            const hit=u=>{u=String(u||'');for(const k in window.__hold)if(u.includes(k))return window.__hold[k];return 0};
            const f=window.fetch;window.fetch=function(u,o){const ms=hit(u&&u.url||u),a=arguments,me=this;
              return ms?new Promise(r=>setTimeout(r,ms)).then(()=>f.apply(me,a)):f.apply(me,a)};
            const oo=XMLHttpRequest.prototype.open,os=XMLHttpRequest.prototype.send;
            XMLHttpRequest.prototype.open=function(m,u){this.__hu=u;return oo.apply(this,arguments)};
            XMLHttpRequest.prototype.send=function(b){const ms=hit(this.__hu),x=this,a=arguments;
              if(ms){setTimeout(()=>os.apply(x,a),ms);return;}return os.apply(x,a)};}
          return 1})()""")
        # An add of 2R4S starts and waits on the network; then the address changes to 2R4R, whose
        # own load is held too.
        js("window.__hold={'2R4S':6000,'2R4R':3500}")
        js("(()=>{const i=document.querySelector('.align-input');window.__oldInput=i;i.value='2R4S';"
           "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()")
        time.sleep(0.3)
        js("location.hash='#family=ca-001-001&view=3d&pdb=2R4R'")
        time.sleep(0.8)
        during = json.loads(js("""JSON.stringify({loading:!document.getElementById('viewer-status').hidden,
            controls:document.querySelectorAll('#viewer-side .align-input, #viewer-side #local-structure-file, .align-input').length,
            menuHidden:document.getElementById('scene-menu').hidden,
            menuEmpty:document.querySelectorAll('.tp-pal [data-cell]').length===0,
            oldConnected:window.__oldInput.isConnected, overlays:window.__atlas.overlays().length})"""))
        check(g, "the load is held open (the window is real)", during["loading"], during)
        check(g, "while loading: no PDB box or upload control from the previous structure", during["controls"] == 0, during)
        check(g, "while loading: the layer palettes are empty", during["menuHidden"] and during["menuEmpty"], during)
        check(g, "while loading: the previous panel's input is detached, no overlay listed",
              during["oldConnected"] is False and during["overlays"] == 0, during)
        # The old control's handler, driven directly (a reader cannot reach it), is refused.
        js("(()=>{const i=window.__oldInput;i.value='3SN6';"
           "i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return 1})()")
        time.sleep(0.5)
        check(g, "while loading: an add from the old control is refused",
              len(js("window.__atlas.overlays()")) == 0)
        # The PDB box and the upload live in the Superpose palette now, not in the side panel.
        back = wait("!!document.querySelector('.align-input') && !!document.getElementById('local-structure-file')"
                    " && !!window.__atlas.sceneReps().base", 200)
        status = js("(()=>{const e=document.getElementById('viewer-status');return e.hidden?'':e.textContent})()")
        check(g, "after loading: the controls are back for the new structure", bool(back),
              (status, js("window.__atlas.stageComponents()"), js("document.getElementById('modal-title')&&document.getElementById('modal-title').textContent")))
        time.sleep(7)                          # past the held 2R4S request of the abandoned add
        comps = js("window.__atlas.stageComponents()") or []
        check(g, "the abandoned add did not land: no overlay, nothing but the new base on the stage",
              len(js("window.__atlas.overlays()")) == 0 and not any(n in ("2R4S", "3SN6") for n in comps), comps)
        held_base = scene()["base"]
        menu_single = (menu_open() or True) and not js("!!document.querySelector('.tp-pal .cl-targets')")
        js("window.__hold={}")
        check(g, "the new scene still takes an overlay", (atlas_overlay("3SN6") or {}).get("id") == "3SN6")
        open_viewer("2R4R", "ca-001-001")
        check(g, "and was drawn exactly as a fresh single-structure 2R4R (one structure in the menu, no coat)",
              menu_single and json.dumps(held_base) == json.dumps(scene()["base"]), (held_base, scene()["base"]))

        # ---- F. language and keyboard ----------------------------------------------------------
        g = "ui"
        open_viewer("2RH1", "ca-001-001")      # back on the full site after the export
        check(g, "file chooser is keyboard-reachable", js("document.querySelector('.local-choose').tabIndex===0"))
        # The panel is two rows - PDB code, and upload - with the explanation in the guide, not here.
        check(g, "panel carries no explanatory paragraphs (they are in the guide)",
              not any(x in (js("document.querySelector('.align-section').innerText") or "")
                      for x in ("generic-numbered positions the two structures share", "processed only in this browser")))
        st = upload(fx["3UON"])
        check(g, "nothing in the panel runs past its right edge (long warning, long chain label)",
              js("""(()=>{const w=document.querySelector('.align-section').getBoundingClientRect().right;
                 return ![...document.querySelectorAll('.align-section *')].some(e=>{const r=e.getBoundingClientRect();
                 return r.width&&r.right>w+1})})()"""))
        for lang, title, sodium in (("en", "Superposing structures", "do not show whether sodium is bound"),
                                    ("tr", "Yapı bindirme", "sodyumun bağlı olup olmadığını göstermez")):
            js("(()=>{const s=document.getElementById('lang');s.value='%s';s.dispatchEvent(new Event('change'));return 1})()" % lang)
            c.goto(f"http://127.0.0.1:{PORT}/#view=guide")
            ok = wait("document.body.innerText.includes('%s')" % title, 80)
            # The method-agreement figure (99.9%) left the guide in the owner's copy review; it explains
            # the fit, the RMSD and the displacement colouring instead.
            check(g, f"the guide explains superposition ({lang})", bool(ok) and
                  "RMSD" in (js("document.body.innerText") or "") and "Cα" in (js("document.body.innerText") or ""))
            check(g, f"the guide keeps the sodium-pocket caveat the table no longer shows ({lang})",
                  sodium in (js("document.body.innerText") or ""))
        # Tab fills the example on the empty search fields that offer one.
        def tab_fill(sel):
            js("(()=>{const e=document.querySelector('%s');if(!e)return 0;e.value='';e.focus();return 1})()" % sel)
            c.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9})
            c.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9})
            time.sleep(0.5)
            return js("(document.querySelector('%s')||{}).value" % sel)
        js("(()=>{const s=document.getElementById('lang');s.value='en';s.dispatchEvent(new Event('change'));return 1})()")
        js("(()=>{const b=document.getElementById('modal-close');if(b&&!document.getElementById('modal').hidden)b.click();return 1})()")
        c.goto(f"http://127.0.0.1:{PORT}/#view=motiffind"); wait("!!document.querySelector('.mf-input')", 80)
        check(g, "Tab fills the motif query example", tab_fill(".mf-input") == "3x49D 3x50R 3x51Y")
        c.goto(f"http://127.0.0.1:{PORT}/#view=ligands"); wait("!!document.querySelector('.sim-batch-pdb')", 120)
        check(g, "Tab fills the PDB examples on the ligand search",
              tab_fill(".sim-pdb") == "2RH1" and tab_fill(".sim-batch-pdb") == "2RH1, 3SN6, 6PS0")
        # The structure card: a short Sources button, no panel-membership column, and a pocket residue
        # that opens the viewer on itself.
        c.goto(f"http://127.0.0.1:{PORT}/#family=ca-001-001&view=structures&pdb=2RH1")
        wait("!!document.querySelector('table.evidence') && !!document.querySelector('.panel-residue-card')", 160)
        check(g, "the card's evidence button reads Sources",
              js("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Sources')")
              and not js("[...document.querySelectorAll('button')].some(b=>/Open evidence and sources/.test(b.textContent))"))
        check(g, "the evidence table has no panel-membership column",
              js("document.querySelectorAll('table.evidence thead th').length") == 4
              and "membership" not in (js("document.querySelector('table.evidence').innerText") or "").lower())
        check(g, "the card no longer shows the overlap with the panel's shared pocket",
              not js("!!document.querySelector('.panel-overlap')")
              and "shared pocket" not in (js("document.querySelector('.view').innerText") or "").lower())
        js("(()=>{const b=[...document.querySelectorAll('.panel-residue-card')].find(x=>/3x32/.test(x.textContent));b.click();return 1})()")
        ok = wait("!!document.querySelector('.residue-picker .residue-button.selected')", 160)
        check(g, "a pocket residue clicked in the card opens the viewer with it picked",
              bool(ok) and "3x32" in (js("(document.querySelector('.residue-picker .residue-button.selected')||{}).innerText") or ""))
        open_viewer("2RH1", "ca-001-001")
        js("(()=>{const s=document.getElementById('lang');s.value='tr';s.dispatchEvent(new Event('change'));return 1})()")
        time.sleep(0.6)
        check(g, "Turkish labels", "Kendi yapınızı yükleyin" in (js("document.body.innerText") or ""))
    finally:
        proc.terminate(); srv.terminate()
        shutil.rmtree(tmp, ignore_errors=True)

    groups = {}
    for gname, _, res, _ in R:
        groups.setdefault(gname, []).append(res)
    print("\nUploaded-structure browser tests")
    for gname, res in groups.items():
        print(f"  {gname:14} {res.count('PASS'):3} pass  {res.count('FAIL'):3} fail")
    failed = sum(1 for _, _, r, _ in R if r == "FAIL")
    print(f"\n  total {len(R)} checks, {failed} failed")
    (ROOT / "reports/phase5").mkdir(parents=True, exist_ok=True)
    (ROOT / "reports/phase5/local_browser_results.json").write_text(json.dumps(
        {"checks": [{"group": a, "name": b, "result": r, "detail": d} for a, b, r, d in R],
         "total": len(R), "failed": failed}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
