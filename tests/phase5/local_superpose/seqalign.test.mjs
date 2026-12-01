// Unit tests for the uploaded-structure mapping (app/js/viewer/seqalign.js) and the PDB writer
// (app/js/viewer/pdbwrite.js), on the GPCRdb reference of a real receptor where it matters.
//
//   node --test tests/phase5/local_superpose/seqalign.test.mjs
// The reference is read from data/web/global/receptor_reference if it has been built there, else
// from REFDIR.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { oneLetter, alignOverlap, mapChain, assess, rankChains,
         MAX_ALIGN_LENGTH } from "../../../app/js/viewer/seqalign.js";
import { writePdb, readPdbAtoms } from "../../../app/js/viewer/pdbwrite.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const REFDIR = process.env.REFDIR || path.join(ROOT, "data/web/global/receptor_reference");
const haveRef = fs.existsSync(path.join(REFDIR, "adrb2_human.json"));
const ref = e => JSON.parse(fs.readFileSync(path.join(REFDIR, e + ".json"), "utf8"));

const THREE = { A: "ALA", R: "ARG", N: "ASN", D: "ASP", C: "CYS", Q: "GLN", E: "GLU", G: "GLY",
  H: "HIS", I: "ILE", L: "LEU", K: "LYS", M: "MET", F: "PHE", P: "PRO", S: "SER", T: "THR",
  W: "TRP", Y: "TYR", V: "VAL" };
/* A chain as an uploaded file would present it: residues of `seq`, numbered from `start`. */
function chainOf(seq, { chain = "A", start = 1, names = THREE } = {}) {
  return [...seq].map((aa, i) => ({ chain, resno: start + i, inscode: "", resname: names[aa] || "UNK" }));
}
const fromRef = (r, lo, hi) => r.residues.filter(x => x[0] >= lo && x[0] <= hi).map(x => x[1]).join("");
const positionOf = (r, seqNo) => r.residues.find(x => x[0] === seqNo)[2];

test("MD and modified residue names read as the residue they are", () => {
  for (const [n, a] of [["HSD", "H"], ["HSE", "H"], ["HSP", "H"], ["HID", "H"], ["HIE", "H"],
                        ["HIP", "H"], ["CYX", "C"], ["CYM", "C"], ["ASH", "D"], ["GLH", "E"],
                        ["LYN", "K"], ["MSE", "M"], ["SEP", "S"], ["TPO", "T"], ["PTR", "Y"],
                        [" his ", "H"], ["POPC", "X"], ["HOH", "X"], ["", "X"]])
    assert.equal(oneLetter(n), a, n);
});

test("identical sequences align residue for residue", () => {
  const { pairs } = alignOverlap("ACDEFGHIKLMNPQRSTVWY", "ACDEFGHIKLMNPQRSTVWY");
  assert.deepEqual(pairs, [...Array(20).keys()].map(i => [i, i]));
});

test("terminal overhangs on either side cost nothing", () => {
  const a = alignOverlap("MGSSHHHHHHACDEFGHIKLMNPQ", "ACDEFGHIKLMNPQRSTVWY");   // His tag on the model
  assert.deepEqual(a.pairs[0], [10, 0]);
  assert.equal(a.pairs.length, 14);
  const b = alignOverlap("GHIKLMNP", "ACDEFGHIKLMNPQRSTVWY");                     // truncated model
  assert.deepEqual(b.pairs, [...Array(8).keys()].map(i => [i, i + 5]));
});

test("an internal insertion and an internal deletion are each one gap", () => {
  const ins = alignOverlap("ACDEFGHIK" + "W".repeat(30) + "LMNPQRSTVY", "ACDEFGHIKLMNPQRSTVY");
  assert.equal(ins.pairs.length, 19);
  assert.deepEqual(ins.pairs[9], [39, 9]);
  const del = alignOverlap("ACDEFGHIKRSTVWY", "ACDEFGHIKLMNPQRSTVWY");
  assert.equal(del.pairs.length, 15);
  assert.deepEqual(del.pairs[9], [9, 14]);
});

test("the same input aligns the same way every time, ties included", () => {
  // A repeat makes the gap position ambiguous; the result must not depend on the run.
  const runs = new Set();
  for (let i = 0; i < 20; i++) runs.add(JSON.stringify(alignOverlap("AAAAGAAAA", "AAAAAGAAAAA").pairs));
  assert.equal(runs.size, 1);
});

test("the length limit: just under it aligns, just over it is refused with a code", () => {
  assert.equal(MAX_ALIGN_LENGTH, 1500);
  const r = alignOverlap("A".repeat(MAX_ALIGN_LENGTH), "A".repeat(MAX_ALIGN_LENGTH));
  assert.equal(r.pairs.length, MAX_ALIGN_LENGTH);
  assert.throws(() => alignOverlap("A".repeat(MAX_ALIGN_LENGTH + 1), "A"),
                e => e.code === "chain_too_long" && e.length === MAX_ALIGN_LENGTH + 1);
  assert.throws(() => alignOverlap("A", "A".repeat(MAX_ALIGN_LENGTH + 1)), e => e.code === "chain_too_long");
});

test("a renumbered, renamed copy of the reference maps every generic position", { skip: !haveRef }, () => {
  const r = ref("adrb2_human");
  const seq = fromRef(r, 1, 413);
  const res = chainOf(seq, { chain: "PROA", start: 1001,
    names: Object.assign({}, THREE, { H: "HSD", C: "CYX" }) });
  const m = mapChain(res, r);
  assert.equal(m.identity, 1);
  assert.equal(m.mapped, r.residues.filter(x => x[2]).length);
  assert.equal(assess(m).status, "ok");
  const row = m.rows.find(x => x.p === "3x50");
  assert.equal(row.n, String(1000 + r.residues.find(x => x[2] === "3x50")[0]));
  assert.equal(row.c, "PROA");
});

test("ICL3 replaced by a fusion protein keeps both helices' numbering", { skip: !haveRef }, () => {
  const r = ref("adrb2_human");
  // T4 lysozyme-sized foreign insert in ICL3, as in 2RH1.
  const t4l = "NIFEMLRIDEGLRLKIYKDTEGYYTIGIGHLLTKSPSLNAAKSELDKAIGRNTNGVITKDEAEKLFNQDVDAAVRGILRNAKLKPVYDSLDAVRRAAINMVFQMGETGVAGFTNSLRMLQQKRWDEAAVNLAKSRWYNQTPNRAKRVITTFRTGTWDAYKNL";
  const seq = fromRef(r, 29, 230) + t4l + fromRef(r, 263, 342);
  const m = mapChain(chainOf(seq), r);
  assert.ok(m.tm_helices.length === 7, m.tm_helices.join());
  for (const p of ["5x50", "6x48", "7x49", "3x50"]) assert.ok(m.rows.some(x => x.p === p), p);
  // No lysozyme residue takes a TM5 or TM6 number.
  const t4Range = new Set(chainOf(seq).slice(230 - 29 + 1, 230 - 29 + 1 + t4l.length).map(x => String(x.resno)));
  assert.ok(!m.rows.some(x => t4Range.has(x.n) && /^[56]x/.test(x.p)));
});

test("point mutations keep their number and are flagged with the wild type", { skip: !haveRef }, () => {
  const r = ref("adrb2_human");
  const seqNo = r.residues.find(x => x[2] === "3x50")[0];   // R131 in DRY
  const seq = [...fromRef(r, 1, 413)];
  seq[seqNo - 1] = "A";
  const m = mapChain(chainOf(seq.join("")), r);
  const row = m.rows.find(x => x.p === "3x50");
  assert.equal(row.a, "A"); assert.equal(row.w, "R");
  assert.equal(m.mutations, 1);
});

test("an unrecognised residue is never given a generic number", { skip: !haveRef }, () => {
  const r = ref("adrb2_human");
  const seqNo = r.residues.find(x => x[2] === "6x48")[0];
  const res = chainOf(fromRef(r, 1, 413));
  res[seqNo - 1].resname = "ZZZ";
  const m = mapChain(res, r);
  assert.ok(!m.rows.some(x => x.p === "6x48"));
  assert.equal(m.compared, m.aligned - 1);
});

test("insertion codes stay part of the residue key", { skip: !haveRef }, () => {
  const r = ref("adrb2_human");
  const res = chainOf(fromRef(r, 1, 413));
  // 102-110 renumbered 101A-101I, the way antibody-style schemes number an insertion.
  for (const x of res) if (x.resno >= 102 && x.resno <= 110) {
    x.inscode = String.fromCharCode(65 + x.resno - 102); x.resno = 101; }
  const m = mapChain(res, r);
  const keys = m.rows.map(x => x.c + ":" + x.n);
  assert.equal(new Set(keys).size, keys.length, "residue keys collide");
  assert.ok(keys.includes("A:101A") && keys.includes("A:101I"));
});

test("the wrong receptor is rejected; a related one asks for confirmation", { skip: !haveRef }, () => {
  const beta2 = ref("adrb2_human"), rho = ref("opsd_bovin"), beta1 = ref("adrb1_human");
  const seq = fromRef(beta2, 1, 413);
  assert.equal(assess(mapChain(chainOf(seq), rho)).status, "reject");
  const toBeta1 = mapChain(chainOf(seq), beta1);
  assert.ok(toBeta1.identity > 0.3 && toBeta1.identity < 0.9, String(toBeta1.identity));
  assert.equal(assess(toBeta1).status, "confirm");
});

test("a short, fully identical helper chain does not outrank the receptor chain", { skip: !haveRef }, () => {
  const r = ref("adrb2_human");
  const receptor = mapChain(chainOf(fromRef(r, 1, 413), { chain: "R" }), r);
  receptor.chain = "R";
  receptor.rows.forEach((row, i) => { if (i % 9 === 0) row.a = row.a; });   // unchanged
  const peptide = mapChain(chainOf(fromRef(r, 120, 150), { chain: "P" }), r);
  peptide.chain = "P";
  assert.equal(peptide.identity, 1);
  assert.equal(rankChains([peptide, receptor])[0].chain, "R");
});

test("PDB writer: long chain names go to the segid, insertion codes survive, columns hold", () => {
  const atoms = [
    { name: "N", element: "N", resname: "HSD", chain: "PROA", resno: 10, inscode: "", x: 1.5, y: -2.25, z: 3 },
    { name: "CA", element: "C", resname: "ALA", chain: "PROA", resno: 11, inscode: "", x: 10.123, y: -999.999, z: 9999.999 },
    { name: "CA", element: "C", resname: "GLY", chain: "PROA", resno: 11, inscode: "A", x: 0, y: 0, z: 0 },
    { name: "C1", element: "C", resname: "POPC", chain: "MEMB", resno: 1, x: 5, y: 5, z: 5, hetero: true },
    { name: "FE", element: "FE", resname: "HEM", chain: "B", resno: -5, x: 1, y: 2, z: 3, hetero: true, segid: "HEMB" },
  ];
  const text = writePdb(atoms, ["superposed onto 2RH1"]);
  for (const l of text.split("\n")) assert.ok(l.length <= 80, l);
  const back = readPdbAtoms(text);
  assert.equal(back.length, atoms.length);
  back.forEach((b, i) => {
    const a = atoms[i];
    for (const k of ["name", "resname", "chain", "resno"]) assert.equal(b[k], a[k], k + " " + i);
    assert.equal(b.inscode, a.inscode || "");
    for (const k of ["x", "y", "z"]) assert.ok(Math.abs(b[k] - a[k]) <= 0.0005, k + " " + i);
  });
  assert.equal(back[4].segid, "HEMB");
  assert.match(text, /^REMARK   1 superposed onto 2RH1$/m);
});

test("PDB writer refuses what the format cannot hold", () => {
  const base = { name: "CA", element: "C", resname: "ALA", chain: "A", resno: 1, x: 0, y: 0, z: 0 };
  assert.throws(() => writePdb([Object.assign({}, base, { resno: 10000 })]), /residue number/);
  assert.throws(() => writePdb([Object.assign({}, base, { x: 123456.7 })]), /coordinate/);
  assert.throws(() => writePdb([Object.assign({}, base, { x: NaN })]), /finite/);
  assert.throws(() => writePdb([Object.assign({}, base, { chain: "ABCDE" })]), /longer than four/);
});
