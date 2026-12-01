// Sequence-derived generic numbers against the atlas's structure-derived ones, for every atlas
// structure's receptor chain. The two methods are not the same and are not presented as the same;
// this measures how far apart they are, and fails if they part company where they should not.
//
//   python3 tests/phase5/local_superpose/build_mapping_fixture.py /tmp/mapfix.json
//   MAPFIX=/tmp/mapfix.json REFDIR=data/web/global/receptor_reference \
//     node --test tests/phase5/local_superpose/mapping_vs_atlas.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { mapChain, assess } from "../../../app/js/viewer/seqalign.js";

const FIX = process.env.MAPFIX, REFDIR = process.env.REFDIR;
const REPORT = process.env.MAPREPORT;

test("sequence mapping agrees with the atlas's structure mapping", { skip: !FIX || !REFDIR }, () => {
  const fixture = JSON.parse(fs.readFileSync(FIX, "utf8"));
  const refs = new Map();
  const ref = e => {
    if (!refs.has(e)) {
      const f = path.join(REFDIR, e + ".json");
      refs.set(e, fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, "utf8")) : null);
    }
    return refs.get(e);
  };
  const rows = [];
  let atlasTotal = 0, agreeTotal = 0, differTotal = 0, missingTotal = 0;
  for (const s of fixture) {
    const reference = ref(s.receptor);
    if (!reference) { rows.push({ pdb: s.pdb_id, receptor: s.receptor, note: "no reference" }); continue; }
    const r = mapChain(s.residues, reference);
    const seq = new Map(r.rows.map(x => [x.c + ":" + x.n, x.p]));
    let agree = 0, differ = 0, missing = 0;
    const differences = [];
    for (const a of s.atlas_rows) {
      const p = seq.get(a.c + ":" + a.n);
      if (p === undefined) missing++;
      else if (p === a.p) agree++;
      else { differ++; if (differences.length < 6) differences.push(`${a.n}:${a.p}->${p}`); }
    }
    const atlasKeys = new Set(s.atlas_rows.map(a => a.c + ":" + a.n));
    const extra = r.rows.filter(x => !atlasKeys.has(x.c + ":" + x.n)).length;
    atlasTotal += s.atlas_rows.length; agreeTotal += agree; differTotal += differ; missingTotal += missing;
    rows.push({ pdb: s.pdb_id, receptor: s.receptor, atlas: s.atlas_rows.length, agree, differ,
                missing, extra, identity: +r.identity.toFixed(4), status: assess(r).status,
                differences });
  }
  if (REPORT) fs.writeFileSync(REPORT, JSON.stringify({ atlasTotal, agreeTotal, differTotal,
                                                       missingTotal, rows }, null, 1));
  const overall = agreeTotal / atlasTotal;
  console.log(`structures ${rows.length}; atlas positions ${atlasTotal}; agree ${agreeTotal} ` +
              `(${(100 * overall).toFixed(2)}%), differ ${differTotal}, not mapped ${missingTotal}`);
  // Native constructs of one receptor: the methods must agree almost everywhere. The bar is not
  // set by the result; anything under it is listed and looked at.
  assert.ok(overall > 0.98, `overall agreement ${overall}`);
});
