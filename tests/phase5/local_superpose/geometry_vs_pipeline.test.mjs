// app/js/viewer/geometry.js against pipeline/phase4/motifs.py, on the atoms motifs.py read.
//
//   python3 tests/phase5/local_superpose/build_geometry_fixture.py /tmp/geofix.json
//   GEOFIX=/tmp/geofix.json node --test tests/phase5/local_superpose/geometry_vs_pipeline.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { distanceMetrics } from "../../../app/js/viewer/geometry.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const FIX = process.env.GEOFIX;
const TOL = 1e-4;   // the pipeline rounds to six decimals

test("geometry.js reproduces the pipeline's distance metrics", { skip: !FIX }, () => {
  const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, "config/phase4/motif_geometry_metrics.json"), "utf8"));
  const fixture = JSON.parse(fs.readFileSync(FIX, "utf8"));
  let compared = 0;
  const bad = [];
  for (const inst of fixture) {
    const rows = distanceMetrics(cfg.distance_metrics, p => inst.residues[p] || null);
    for (const r of rows) {
      const e = inst.expected[r.name];
      if (!e) continue;
      compared++;
      const same = (a, b) => (a === null && b === null) || (a !== null && b !== null && Math.abs(a - b) <= TOL);
      if (!same(r.primary, e.primary) || !same(r.fallback, e.fallback) || r.used !== e.used)
        bad.push(`${inst.receptor_instance_id} ${r.name}: js ${r.primary}/${r.fallback}/${r.used} ` +
                 `py ${e.primary}/${e.fallback}/${e.used}`);
    }
  }
  console.log(`compared ${compared} metric values over ${fixture.length} receptor instances; ` +
              `${bad.length} differ`);
  assert.deepEqual(bad.slice(0, 20), []);
  assert.ok(compared > 1000);
});
