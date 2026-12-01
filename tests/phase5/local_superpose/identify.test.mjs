// Unit tests for identifying the receptor of an uploaded chain (app/js/viewer/identify_core.js and the
// decision in identify.js), on the real catalogue where it matters.
//
//   node --test tests/phase5/local_superpose/identify.test.mjs
// The catalogue is read from data/web/global/receptor_reference if it has been built there, else from
// REFDIR.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { identify, kmers, shortlist, rankCandidates, decide, SHORTLIST } from "../../../app/js/viewer/identify_core.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const REFDIR = process.env.REFDIR || path.join(ROOT, "data/web/global/receptor_reference");
const catPath = path.join(REFDIR, "catalogue.json");
const haveCat = fs.existsSync(catPath);
const cat = haveCat ? JSON.parse(fs.readFileSync(catPath, "utf8")) : null;
const seqOf = e => cat.receptors.find(r => r[0] === e)[5];

const cand = (entry, gate, extra = {}) => Object.assign({ entry, gate_identity: gate, aligned: 300, helices: 7,
  score: 1000, tm_identity: gate, identity: gate, tm_compared: 200, mapped_upper: 250 }, extra);

test("decide: a clear winner above the gate is chosen automatically", () => {
  assert.equal(decide([cand("a", 0.97), cand("b", 0.70)]).mode, "auto");
});
test("decide: two candidates within 2 points are never chosen silently", () => {
  const d = decide([cand("a", 0.95), cand("b", 0.94)]);
  assert.equal(d.mode, "choose"); assert.equal(d.candidates.length, 2);
});
test("decide: below the 90% gate nothing is chosen; the first three are suggestions", () => {
  const d = decide([cand("a", 0.6), cand("b", 0.5), cand("c", 0.4), cand("d", 0.3)]);
  assert.equal(d.mode, "none"); assert.deepEqual(d.candidates.map(c => c.entry), ["a", "b", "c"]);
});
test("decide: coverage is part of the gate (a short, identical fragment is not enough)", () => {
  assert.equal(decide([cand("a", 1.0, { aligned: 40, helices: 2 }), cand("b", 0.3)]).mode, "none");
});
test("rankCandidates is deterministic, ending on the entry name", () => {
  const xs = [cand("b", 0.9), cand("a", 0.9)];
  assert.deepEqual(rankCandidates(xs).map(c => c.entry), ["a", "b"]);
  assert.deepEqual(rankCandidates(xs.slice().reverse()).map(c => c.entry), ["a", "b"]);
});
test("one identical pair is not evidence: candidates with enough TM pairs rank first", () => {
  const degenerate = cand("lgr4_human", 1.0, { tm_compared: 0, aligned: 1, helices: 0 });
  const real = cand("acm2_human", 0.99, { tm_compared: 200 });
  assert.deepEqual(rankCandidates([degenerate, real]).map(c => c.entry), ["acm2_human", "lgr4_human"]);
});
test("kmers skip unknown residues", () => {
  assert.deepEqual([...kmers("ACDXEF")], ["ACD"]);
});

test("catalogue: every human non-olfactory Class A receptor plus the atlas's, with spans", { skip: !haveCat }, () => {
  assert.ok(cat.receptor_count >= 300, String(cat.receptor_count));
  assert.ok(/olfactory/i.test(cat.scope));
  for (const r of cat.receptors) {
    assert.match(r[5], /^[A-Z]+$/);
    assert.equal(r[6].length, 7);
  }
});
test("a receptor's own sequence finds itself, clear of the next", { skip: !haveCat }, () => {
  for (const e of ["adrb2_human", "5ht2c_human", "acm2_human", "gpr4_human"]) {
    const r = identify(seqOf(e), cat.receptors, null);
    assert.equal(r[0].entry, e);
    assert.equal(r[0].tm_identity, 1);
    assert.ok(r[0].gate_identity - r[1].gate_identity >= 0.02, `${e}: ${r[1].entry}`);
  }
});
test("an orphan with no atlas structure is in the catalogue and identified", { skip: !haveCat }, () => {
  const orphan = cat.receptors.find(r => r[4] === 0 && /_human$/.test(r[0]));
  assert.ok(orphan, "a human receptor without atlas structures");
  assert.equal(identify(orphan[5], cat.receptors, null)[0].entry, orphan[0]);
});
test("a fusion construct (T4 lysozyme in ICL3) still finds its receptor by the helices", { skip: !haveCat }, () => {
  const b2 = seqOf("adrb2_human");
  const t4l = "NIFEMLRIDEGLRLKIYKDTEGYYTIGIGHLLTKSPSLNAAKSELDKAIGRNTNGVITKDEAEKLFNQDVDAAVRGILRNAKLKPVYDSLDAVRRAAINMVFQMGETGVAGFTNSLRMLQQKRWDEAAVNLAKSRWYNQTPNRAKRVITTFRTGTWDAYKNL";
  const fused = b2.slice(0, 230) + t4l + b2.slice(262);
  const r = identify(fused, cat.receptors, null);
  assert.equal(r[0].entry, "adrb2_human");
  assert.ok(r[0].tm_identity > 0.95, String(r[0].tm_identity));
});
test("the shortlist is at most ten and ranks the receptor itself first", { skip: !haveCat }, () => {
  const s = shortlist(seqOf("drd2_human"), cat.receptors, null);
  assert.ok(s.length <= SHORTLIST);
  assert.equal(cat.receptors[s[0].i][0], "drd2_human");
});
test("a non-human atlas entry is found as itself, not as its human orthologue", { skip: !haveCat }, () => {
  const r = identify(seqOf("adrb1_melga"), cat.receptors, null);
  assert.equal(r[0].entry, "adrb1_melga");
  assert.equal(decide(r).mode, "auto");
});
test("a truncated chain (TM1-TM5 only) still finds its receptor, and is not chosen without coverage", { skip: !haveCat }, () => {
  const ref = JSON.parse(fs.readFileSync(path.join(REFDIR, "adrb2_human.json"), "utf8"));
  const part = ref.residues.filter(x => /^(TM[1-5]|ICL[12]|ECL[12])$/.test(x[3] || "")).map(x => x[1]).join("");
  const r = identify(part, cat.receptors, null);
  assert.equal(r[0].entry, "adrb2_human");
  assert.ok(r[0].helices <= 5, String(r[0].helices));
});
test("generic_spans are index runs onto exactly the reference residues with a generic position", { skip: !haveCat }, () => {
  for (const e of ["adrb2_human", "gpr4_human", "acm2_human"]) {
    const row = cat.receptors.find(r => r[0] === e);
    const ref = JSON.parse(fs.readFileSync(path.join(REFDIR, e + ".json"), "utf8"));
    const marked = new Set(row[8].flatMap(([a, b]) => Array.from({ length: b - a + 1 }, (_, i) => a + i)));
    const want = new Set(ref.residues.map((x, i) => x[2] ? i : -1).filter(i => i >= 0));
    assert.deepEqual([...marked].sort((a, b) => a - b), [...want].sort((a, b) => a - b), e);
    assert.equal(marked.size, row[7]);
  }
});
test("a candidate whose generic numbering reaches fewer than 12 positions is never chosen automatically", { skip: !haveCat }, () => {
  const b2 = cat.receptors.find(r => r[0] === "adrb2_human");
  const thin = b2.slice(); thin[8] = [[0, 4]];             // the same receptor, 5 generic residues only
  const other = cat.receptors.find(r => r[0] === "adrb1_human");
  const r = identify(b2[5], [thin, other], null);
  assert.equal(r[0].entry, "adrb2_human");
  assert.ok(r[0].mapped_upper <= 5, String(r[0].mapped_upper));
  assert.equal(decide(r).mode, "none");
  // The real row: chosen.
  const ok = identify(b2[5], cat.receptors, null);
  assert.ok(ok[0].mapped_upper >= 12);
  assert.equal(decide(ok).mode, "auto");
});
