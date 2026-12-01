// Ranks sequences against the receptor catalogue with the site's own identification
// (app/js/viewer/identify_core.js), so a structure that GPCRdb has not annotated is identified by
// the same rule as an uploaded one.
//
//   node pipeline/universe/identify_sequences.mjs CATALOGUE.json < [{"key": ..., "sequence": ...}]
// Writes [{key, candidates: [first three], decision: {mode, entry}}] to stdout.
import fs from "node:fs";
import { identify, decide } from "../../app/js/viewer/identify_core.js";

const cat = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const jobs = JSON.parse(fs.readFileSync(0, "utf8"));
const cache = new Array(cat.receptors.length);
const keep = c => ({ entry: c.entry, gate_identity: c.gate_identity, tm_identity: c.tm_identity,
  identity: c.identity, aligned: c.aligned, helices: c.helices, tm_compared: c.tm_compared,
  mapped_upper: c.mapped_upper });
const out = jobs.map(j => {
  const r = identify(j.sequence, cat.receptors, cache);
  const d = decide(r);
  return { key: j.key, candidates: r.slice(0, 3).map(keep),
           decision: { mode: d.mode, entry: d.mode === "auto" ? r[0].entry : null } };
});
process.stdout.write(JSON.stringify(out));
