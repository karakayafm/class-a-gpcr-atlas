/* Generic numbers for a structure the reader brings, by sequence alignment.
 *
 * A structure in the atlas carries a residue table derived from its own structure. One uploaded from
 * the reader's computer - a model, a frame of a simulation - carries none, and the browser cannot
 * derive one the same way. What it can do is align the uploaded chain's sequence to the GPCRdb
 * sequence of the receptor the reader names, and give each aligned residue that reference residue's
 * generic number. That is a different method from the atlas's, and everything that shows its result
 * says so.
 *
 * Pure: no DOM, no NGL, no network. The same input gives the same output on every run, ties included,
 * because the traceback prefers diagonal, then a gap in the reference, then a gap in the query, in
 * that fixed order. Tested under node (tests/phase5/local_superpose).
 */

/* Three-letter residue names to one letter, with the names force fields and MD engines write:
   CHARMM histidine tautomers (HSD/HSE/HSP), AMBER ones (HID/HIE/HIP), disulfide and deprotonated
   cysteines (CYX/CYM), protonated acids (ASH/GLH), neutral lysine (LYN), and the modified residues
   deposited structures commonly carry. Anything else is X, aligns as a mismatch and is never mapped. */
export const RESIDUE_ONE_LETTER = Object.freeze({
  ALA: "A", ARG: "R", ASN: "N", ASP: "D", CYS: "C", GLN: "Q", GLU: "E", GLY: "G", HIS: "H",
  ILE: "I", LEU: "L", LYS: "K", MET: "M", PHE: "F", PRO: "P", SER: "S", THR: "T", TRP: "W",
  TYR: "Y", VAL: "V",
  HSD: "H", HSE: "H", HSP: "H", HID: "H", HIE: "H", HIP: "H", HSC: "H",
  CYX: "C", CYM: "C", CYZ: "C", ASH: "D", ASP0: "D", GLH: "E", LYN: "K", ARN: "R",
  MSE: "M", SEP: "S", TPO: "T", PTR: "Y", CSO: "C", CME: "C", YCM: "C", PCA: "E",
});

export function oneLetter(resname) {
  return RESIDUE_ONE_LETTER[String(resname || "").trim().toUpperCase()] || "X";
}

const AA = "ARNDCQEGHILKMFPSTWYVBZX*";
const B62 = [
  [ 4,-1,-2,-2, 0,-1,-1, 0,-2,-1,-1,-1,-1,-2,-1, 1, 0,-3,-2, 0,-2,-1, 0,-4],
  [-1, 5, 0,-2,-3, 1, 0,-2, 0,-3,-2, 2,-1,-3,-2,-1,-1,-3,-2,-3,-1, 0,-1,-4],
  [-2, 0, 6, 1,-3, 0, 0, 0, 1,-3,-3, 0,-2,-3,-2, 1, 0,-4,-2,-3, 3, 0,-1,-4],
  [-2,-2, 1, 6,-3, 0, 2,-1,-1,-3,-4,-1,-3,-3,-1, 0,-1,-4,-3,-3, 4, 1,-1,-4],
  [ 0,-3,-3,-3, 9,-3,-4,-3,-3,-1,-1,-3,-1,-2,-3,-1,-1,-2,-2,-1,-3,-3,-2,-4],
  [-1, 1, 0, 0,-3, 5, 2,-2, 0,-3,-2, 1, 0,-3,-1, 0,-1,-2,-1,-2, 0, 3,-1,-4],
  [-1, 0, 0, 2,-4, 2, 5,-2, 0,-3,-3, 1,-2,-3,-1, 0,-1,-3,-2,-2, 1, 4,-1,-4],
  [ 0,-2, 0,-1,-3,-2,-2, 6,-2,-4,-4,-2,-3,-3,-2, 0,-2,-2,-3,-3,-1,-2,-1,-4],
  [-2, 0, 1,-1,-3, 0, 0,-2, 8,-3,-3,-1,-2,-1,-2,-1,-2,-2, 2,-3, 0, 0,-1,-4],
  [-1,-3,-3,-3,-1,-3,-3,-4,-3, 4, 2,-3, 1, 0,-3,-2,-1,-3,-1, 3,-3,-3,-1,-4],
  [-1,-2,-3,-4,-1,-2,-3,-4,-3, 2, 4,-2, 2, 0,-3,-2,-1,-2,-1, 1,-4,-3,-1,-4],
  [-1, 2, 0,-1,-3, 1, 1,-2,-1,-3,-2, 5,-1,-3,-1, 0,-1,-3,-2,-2, 0, 1,-1,-4],
  [-1,-1,-2,-3,-1, 0,-2,-3,-2, 1, 2,-1, 5, 0,-2,-1,-1,-1,-1, 1,-3,-1,-1,-4],
  [-2,-3,-3,-3,-2,-3,-3,-3,-1, 0, 0,-3, 0, 6,-4,-2,-2, 1, 3,-1,-3,-3,-1,-4],
  [-1,-2,-2,-1,-3,-1,-1,-2,-2,-3,-3,-1,-2,-4, 7,-1,-1,-4,-3,-2,-2,-1,-2,-4],
  [ 1,-1, 1, 0,-1, 0, 0, 0,-1,-2,-2, 0,-1,-2,-1, 4, 1,-3,-2,-2, 0, 0, 0,-4],
  [ 0,-1, 0,-1,-1,-1,-1,-2,-2,-1,-1,-1,-1,-2,-1, 1, 5,-2,-2, 0,-1,-1, 0,-4],
  [-3,-3,-4,-4,-2,-2,-3,-2,-2,-3,-2,-3,-1, 1,-4,-3,-2,11, 2,-3,-4,-3,-2,-4],
  [-2,-2,-2,-3,-2,-1,-2,-3, 2,-1,-1,-2,-1, 3,-3,-2,-2, 2, 7,-1,-3,-2,-1,-4],
  [ 0,-3,-3,-3,-1,-2,-2,-3,-3, 3, 1,-2, 1,-1,-2,-2, 0,-3,-1, 4,-3,-2,-1,-4],
  [-2,-1, 3, 4,-3, 0, 1,-1, 0,-3,-4, 0,-3,-3,-2, 0,-1,-4,-3,-3, 4, 1,-1,-4],
  [-1, 0, 0, 1,-3, 3, 4,-2, 0,-3,-3, 1,-1,-3,-1, 0,-1,-3,-2,-2, 1, 4,-1,-4],
  [ 0,-1,-1,-1,-2,-1,-1,-1,-1,-1,-1,-1,-1,-1,-2, 0, 0,-2,-1,-1,-1,-1,-1,-4],
  [-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4, 1],
];
const AA_INDEX = new Map([...AA].map((c, i) => [c, i]));
function sub(a, b) { return B62[AA_INDEX.get(a) ?? 22][AA_INDEX.get(b) ?? 22]; }

export const GAP_OPEN = 10;
export const GAP_EXTEND = 1;
/* Query and reference lengths above which alignment is refused rather than attempted. The three
   score matrices are (q+1)*(r+1) 32-bit integers each, so this bounds the memory at about 27 MB.
   The longest GPCRdb reference the atlas carries is 951 residues (lgr4_human) and the longest
   receptor chain in the atlas 849 (a rhodopsin-arrestin fusion); anything past 1,500 in one chain is
   not a receptor construct, and the reader is told so instead of the tab freezing. */
export const MAX_ALIGN_LENGTH = 1500;

/* Overlap ("glocal") alignment with affine gaps (Gotoh): leading and trailing gaps cost nothing on
   either sequence - a reference receptor longer than its model at either end, or a model carrying a
   tag or a terminal fusion the reference lacks - and gaps inside both are charged open + extend.
   Returns the aligned index pairs [qi, ri] (0-based, increasing) and the score. */
export function alignOverlap(query, ref, opts = {}) {
  const go = opts.gapOpen ?? GAP_OPEN, ge = opts.gapExtend ?? GAP_EXTEND;
  const n = query.length, m = ref.length;
  if (!n || !m) return { pairs: [], score: 0 };
  if (n > MAX_ALIGN_LENGTH || m > MAX_ALIGN_LENGTH)
    throw Object.assign(new Error("sequence too long to align (" + Math.max(n, m) + " residues)"),
                        { code: "chain_too_long", length: Math.max(n, m) });
  const W = m + 1, NEG = -1e9;
  // Scores are integers (BLOSUM62, integer gap costs), so 32-bit integer matrices hold them exactly.
  const M = new Int32Array((n + 1) * W).fill(NEG);   // ends in a match/mismatch
  const X = new Int32Array((n + 1) * W).fill(NEG);   // ends in a gap in ref (query residue unpaired)
  const Y = new Int32Array((n + 1) * W).fill(NEG);   // ends in a gap in query (ref residue unpaired)
  // Free leading gaps: any prefix of either sequence may be skipped at no cost.
  M[0] = 0;
  for (let i = 1; i <= n; i++) X[i * W] = 0;
  for (let j = 1; j <= m; j++) Y[j] = 0;
  for (let i = 1; i <= n; i++) {
    const qa = query[i - 1];
    for (let j = 1; j <= m; j++) {
      const k = i * W + j, d = (i - 1) * W + (j - 1), u = (i - 1) * W + j, l = i * W + (j - 1);
      M[k] = Math.max(M[d], X[d], Y[d]) + sub(qa, ref[j - 1]);
      X[k] = Math.max(M[u] - go, X[u] - ge, Y[u] - go);
      Y[k] = Math.max(M[l] - go, Y[l] - ge, X[l] - go);
    }
  }
  // Free trailing gaps: the best score anywhere on the last row or column.
  let best = NEG, bi = n, bj = m, bs = 0;
  const consider = (i, j) => {
    const k = i * W + j;
    for (const [s, v] of [[0, M[k]], [1, X[k]], [2, Y[k]]])
      if (v > best) { best = v; bi = i; bj = j; bs = s; }
  };
  for (let j = 0; j <= m; j++) consider(n, j);
  for (let i = 0; i <= n; i++) consider(i, m);
  /* Traceback. At each step the previous state is the one whose term produced this cell's value;
     where several did, M is preferred, then X, then Y, so equal-scoring alignments always resolve
     the same way. Reaching row 0 or column 0 ends it: what is left is a free leading gap. */
  const pairs = [];
  let i = bi, j = bj, s = bs;
  const from = (v, a, b, c) => (a === v ? 0 : b === v ? 1 : 2);
  while (i > 0 && j > 0) {
    const k = i * W + j;
    if (s === 0) {
      const d = (i - 1) * W + (j - 1);
      pairs.push([i - 1, j - 1]);
      s = from(M[k] - sub(query[i - 1], ref[j - 1]), M[d], X[d], Y[d]);
      i--; j--;
    } else if (s === 1) {
      const u = (i - 1) * W + j;
      s = from(X[k], M[u] - go, X[u] - ge, Y[u] - go);
      i--;
    } else {
      const l = i * W + (j - 1);
      s = from(Y[k], M[l] - go, X[l] - go, Y[l] - ge);
      j--;
    }
  }
  pairs.reverse();
  return { pairs, score: best };
}

/* Map one chain's residues onto a reference receptor.
 *
 * residues: [{ key, chain, resno, inscode, resname }] in chain order, coordinate-resolved (CA present).
 * reference: the receptor_reference payload ({ entry_name, residues: [[seq_no, aa, position, segment]] }).
 * Returns rows in the atlas's structure-table shape ({ c, n, p, a, s, w }) for the residues that
 * aligned to a generic-numbered reference residue, plus the measures the panel reports. */
/* A residue takes a generic number only where the alignment around it is evidently the receptor:
   at least LOCAL_IDENTITY identical pairs in the LOCAL_WINDOW aligned pairs centred on it. Without
   this, a fusion protein in ICL3 (T4 lysozyme, BRIL) is threaded through the reference loop as a
   string of mismatches - cheaper than one long gap - and its residues come out as 5x70-5x76 and 6x24.
   Native and mutated receptor sequences sit far above the bar; chance matches inside a foreign
   protein sit below it. Residues this drops are counted, not hidden. */
export const LOCAL_WINDOW = 11;   // pairs, centred, clipped to the gapless block
export const LOCAL_IDENTITY = 0.5;

export function mapChain(residues, reference) {
  const ref = reference.residues;
  const q = residues.map(r => oneLetter(r.resname)).join("");
  const rs = ref.map(r => r[1]).join("");
  const { pairs, score } = alignOverlap(q, rs);
  let identical = 0, compared = 0, lowLocal = 0, tmIdentical = 0, tmCompared = 0;
  const rows = [], mapping = [];
  const tm = new Set(), segments = new Set();
  const same = pairs.map(([qi, ri]) => q[qi] !== "X" && q[qi] === ref[ri][1]);
  const half = Math.floor(LOCAL_WINDOW / 2);
  const prefix = [0];
  for (const v of same) prefix.push(prefix[prefix.length - 1] + (v ? 1 : 0));
  /* The window stays inside the gapless block the pair belongs to. Pairs next to each other in the
     alignment can sit on either side of a long gap - the last native TM5 residue and the first
     residue of a fusion protein - and a window crossing it would lend the fusion the receptor's
     identity. */
  const blockStart = new Array(pairs.length), blockEnd = new Array(pairs.length);
  for (let k = 0; k < pairs.length; k++) {
    const joined = k > 0 && pairs[k][0] === pairs[k - 1][0] + 1 && pairs[k][1] === pairs[k - 1][1] + 1;
    blockStart[k] = joined ? blockStart[k - 1] : k;
  }
  for (let k = pairs.length - 1; k >= 0; k--)
    blockEnd[k] = (k < pairs.length - 1 && blockStart[k + 1] === blockStart[k]) ? blockEnd[k + 1] : k;
  const identityOver = (lo, hi) => hi > lo ? (prefix[hi] - prefix[lo]) / (hi - lo) : 0;
  const localIdentity = k =>
    identityOver(Math.max(blockStart[k], k - half), Math.min(blockEnd[k] + 1, k + half + 1));
  /* A residue that differs from the reference carries no evidence of its own, so it needs the
     receptor on both sides: the pairs before it and the pairs after it, each within its block, each
     at least LOCAL_IDENTITY identical. A point mutation inside a helix has that; the last residue
     of a fusion protein glued onto the start of TM6 does not. */
  const flankedByReceptor = k =>
    identityOver(Math.max(blockStart[k], k - half), k) >= LOCAL_IDENTITY &&
    identityOver(k + 1, Math.min(blockEnd[k] + 1, k + half + 1)) >= LOCAL_IDENTITY;
  for (const [k, [qi, ri]] of pairs.entries()) {
    const r = residues[qi], [seq, refAa, position, segment] = ref[ri];
    const aa = q[qi];
    if (aa !== "X") { compared++; if (aa === refAa) identical++; }
    // Identity over the reference's transmembrane helices only: fusion proteins sit in loops and at
    // the termini, never in TM1-TM7, so this measures the receptor without them.
    if (aa !== "X" && /^TM[1-7]$/.test(segment || "")) { tmCompared++; if (aa === refAa) tmIdentical++; }
    const local = localIdentity(k);
    const entry = { residue: r, ref_sequence_number: seq, ref_aa: refAa, position: position || null,
                    segment: segment || null, aa, identical: aa === refAa, local_identity: local };
    mapping.push(entry);
    // An unrecognised residue is never given a number: there is nothing to say it is the
    // reference residue it happens to sit against.
    if (!position || aa === "X") continue;
    if (local < LOCAL_IDENTITY || (aa !== refAa && !flankedByReceptor(k))) {
      lowLocal++; entry.dropped = "low_local_identity"; continue;
    }
    const row = { c: r.chain, n: String(r.resno) + (r.inscode || ""), p: position, a: aa, s: segment };
    if (aa !== refAa) row.w = refAa;
    rows.push(row);
    if (/^TM[1-7]$/.test(segment || "")) tm.add(segment);
    segments.add(segment);
  }
  return {
    reference: reference.entry_name,
    score, aligned: pairs.length, compared, identical,
    identity: compared ? identical / compared : 0,
    tm_compared: tmCompared, tm_identity: tmCompared ? tmIdentical / tmCompared : 0,
    query_length: q.length, reference_length: rs.length,
    query_coverage: q.length ? pairs.length / q.length : 0,
    reference_coverage: rs.length ? pairs.length / rs.length : 0,
    mapped: rows.length, tm_helices: [...tm].sort(), mutations: rows.filter(r => r.w).length,
    dropped_low_local_identity: lowLocal,
    rows, mapping,
  };
}

/* Thresholds the panel applies. Below REJECT_IDENTITY the chain is not taken to be this receptor at
   all; between it and WARN_IDENTITY the reader is told it may be another receptor or a chimera and
   has to confirm. A short helper chain can be 100% identical to a stretch of the reference, so a
   chain is only a receptor candidate with enough generic positions and helices behind it. */
export const REJECT_IDENTITY = 0.30;
export const WARN_IDENTITY = 0.90;
export const MIN_FIT_POSITIONS = 12;
export const STRONG_ALIGNED = 100;
export const STRONG_HELICES = 4;

/* The identity the gates read: over the transmembrane helices where enough of them aligned (a fusion
   protein in ICL3 or at a terminus would otherwise pull a receptor's own sequence below the bar), the
   whole alignment otherwise. */
export const MIN_TM_COMPARED = 50;
export function gateIdentity(result) {
  return result.tm_compared >= MIN_TM_COMPARED ? result.tm_identity : result.identity;
}

export function assess(result) {
  const issues = [];
  let status = "ok";
  const identity = gateIdentity(result);
  if (result.mapped < MIN_FIT_POSITIONS) {
    status = "reject"; issues.push("too_few_positions");
  }
  if (result.compared && identity < REJECT_IDENTITY) {
    status = "reject"; issues.push("identity_too_low");
  } else if (identity < WARN_IDENTITY && status !== "reject") {
    status = "confirm"; issues.push("identity_below_warning");
  }
  if (status !== "reject" &&
      (result.aligned < STRONG_ALIGNED || result.tm_helices.length < STRONG_HELICES)) {
    if (status === "ok") status = "warn";
    issues.push("low_coverage");
  }
  return { status, issues };
}

/* Orders candidate chains for the default choice: a chain that clears the receptor gates first,
   then the most generic positions, then the most helices, then alignment score, coverage and
   identity, and finally the chain name - so the order never depends on the order chains were read. */
export function rankChains(results) {
  const rank = { ok: 0, warn: 1, confirm: 2, reject: 3 };
  return results.slice().sort((a, b) =>
    (rank[assess(a).status] - rank[assess(b).status]) ||
    (b.mapped - a.mapped) || (b.tm_helices.length - a.tm_helices.length) ||
    (b.score - a.score) || (b.reference_coverage - a.reference_coverage) ||
    (b.identity - a.identity) || String(a.chain).localeCompare(String(b.chain)));
}
