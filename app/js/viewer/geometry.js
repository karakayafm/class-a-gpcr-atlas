/* Descriptive motif geometry for two structures on screen, computed the way the atlas computes it.
 *
 * The rules are pipeline/phase4/motifs.py's, line for line: the distance between two generic
 * positions is taken over the atoms an atom-selection rule names (side-chain functional atoms, the
 * tyrosine hydroxyl, or the side-chain centroid), as the minimum over the pairs; the fallback is the
 * minimum heavy-atom distance between the two residues, and it is used only where the rule finds no
 * atoms. The metric definitions are the published ones (global/motif_catalogue.json geometry_metrics).
 *
 * Distances only. They describe one conformation each; they are not a state label, and nothing here
 * turns them into one.
 *
 * Pure: the caller supplies, for each generic position, the residue's name and its heavy atoms.
 */
import { oneLetter } from "./seqalign.js";

// motifs.py FUNC, BACKBONE.
const FUNC = {
  ARG: ["NH1", "NH2", "NE"], LYS: ["NZ"], ASP: ["OD1", "OD2"], GLU: ["OE1", "OE2"],
  ASN: ["OD1", "ND2"], GLN: ["OE1", "NE2"], SER: ["OG"], THR: ["OG1"], TYR: ["OH"],
  TRP: ["NE1"], HIS: ["ND1", "NE2"], CYS: ["SG"], MET: ["SD"],
};
const BACKBONE = new Set(["N", "CA", "C", "O", "OXT"]);
const THREE = { A: "ALA", R: "ARG", N: "ASN", D: "ASP", C: "CYS", Q: "GLN", E: "GLU", G: "GLY",
  H: "HIS", I: "ILE", L: "LEU", K: "LYS", M: "MET", F: "PHE", P: "PRO", S: "SER", T: "THR",
  W: "TRP", Y: "TYR", V: "VAL" };

/* A force-field residue name (HSD, CYX, ...) read as the standard residue it is, so the rule finds
   the same atoms it would in a deposited structure. */
export function standardResname(resname) {
  const one = oneLetter(resname);
  return THREE[one] || String(resname || "").toUpperCase();
}

function dist(a, b) {
  return Math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2);
}

function ruleOf(metric) {
  const s = metric.atom_selection || "";
  return s.includes("hydroxyl") ? "hydroxyl" : s.includes("centroid") ? "centroid" : "functional";
}

/* motifs.py pick(): the atoms a rule selects at one position, and why there are none. */
function pick(residue, rule) {
  if (!residue) return [null, "position_unmapped"];
  const atoms = residue.atoms || [];
  if (!atoms.length) return [null, "coordinate_missing"];
  const comp = standardResname(residue.resname);
  if (rule === "functional") {
    const names = FUNC[comp];
    const sel = names ? atoms.filter(a => names.includes(a.name)) : [];
    return sel.length ? [sel, "side_chain_functional_atom"] : [null, "residue_type_has_no_functional_atom"];
  }
  if (rule === "hydroxyl") {
    const sel = atoms.filter(a => a.name === "OH");
    return sel.length ? [sel, "side_chain_hydroxyl"] : [null, "residue_type_has_no_hydroxyl"];
  }
  if (rule === "centroid") {
    const sel = atoms.filter(a => !BACKBONE.has(a.name));
    if (!sel.length) return [null, "no_side_chain_atoms"];
    const c = { x: 0, y: 0, z: 0 };
    for (const a of sel) { c.x += a.x; c.y += a.y; c.z += a.z; }
    return [[{ x: c.x / sel.length, y: c.y / sel.length, z: c.z / sel.length, name: "SIDECHAIN_CENTROID" }],
            "side_chain_centroid"];
  }
  return [null, "unknown_rule"];
}

function minPair(a, b) {
  let best = Infinity;
  for (const x of a) for (const y of b) { const d = dist(x, y); if (d < best) best = d; }
  return best;
}

/* residueAt(position) -> { resname, atoms: [{ name, x, y, z }] } (heavy atoms, no water) or null.
   Returns one row per metric: the value shown, which of primary/fallback it is, and both. */
export function distanceMetrics(metrics, residueAt) {
  return metrics.map(met => {
    const [p1, p2] = met.generic_positions;
    const rule = ruleOf(met);
    const r1 = residueAt(p1), r2 = residueAt(p2);
    const [a1, w1] = pick(r1, rule), [a2, w2] = pick(r2, rule);
    let primary = null, fallback = null, used = null, note = null;
    if (a1 && a2) { primary = minPair(a1, a2); used = "primary"; note = w1 + " / " + w2; }
    if (r1 && r2 && (r1.atoms || []).length && (r2.atoms || []).length) {
      fallback = minPair(r1.atoms, r2.atoms);
      if (used === null) { used = "fallback"; note = w1 + " / " + w2; }
    }
    if (used === null) note = w1 + " / " + w2;
    return { name: met.name, positions: met.generic_positions, primary, fallback, used, note,
             value: used === "primary" ? primary : used === "fallback" ? fallback : null,
             interpretation_limit: met.interpretation_limit };
  });
}
