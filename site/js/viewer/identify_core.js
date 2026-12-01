/* Which receptor an uploaded chain is: ranked against the local receptor catalogue (every human Class A
 * receptor GPCRdb lists, olfactory receptors excepted, plus every receptor the atlas has structures
 * for - receptor_reference/catalogue.json). Nothing leaves the browser.
 *
 * Two stages. A shortlist by shared 3-mers (fraction of the chain's distinct 3-mers found in the
 * receptor), which is cheap enough to run over the whole catalogue; then the same overlay alignment the
 * numbering uses (seqalign.js) against the best ten, scored over each receptor's GPCRdb transmembrane
 * helices. The ranking is deterministic: candidates with enough TM evidence (MIN_TM_COMPARED pairs)
 * first - one identical pair is 100% identity and says nothing (3UON's chain once ranked LGR4 first on
 * exactly that) - then gate identity (TM identity, or whole-alignment identity without enough TM
 * pairs, as the numbering gate does), helices represented, aligned pairs, alignment score, entry name.
 *
 * Pure functions, used by the worker (identify_worker.js) and, where a worker cannot start, on the main
 * thread a candidate at a time.
 */
import { alignOverlap, MIN_TM_COMPARED, WARN_IDENTITY, STRONG_ALIGNED, STRONG_HELICES,
         MIN_FIT_POSITIONS } from "./seqalign.js";

export const K = 3;
export const SHORTLIST = 10;
export const HELIX_MIN_PAIRS = 8;     // compared pairs in a helix for it to count as represented

export function kmers(seq) {
  const out = new Set();
  for (let i = 0; i + K <= seq.length; i++) {
    const k = seq.slice(i, i + K);
    if (!k.includes("X")) out.add(k);
  }
  return out;
}

/* rows: the catalogue's receptor rows
   [entry, name, gene, species, atlas, sequence, tm_spans, generic_count, generic_spans]. */
export function shortlist(query, rows, kmerCache) {
  const q = kmers(query);
  if (!q.size) return [];
  const scored = rows.map((r, i) => {
    let ks = kmerCache && kmerCache[i];
    if (!ks) { ks = kmers(r[5]); if (kmerCache) kmerCache[i] = ks; }
    let shared = 0;
    for (const k of q) if (ks.has(k)) shared++;
    return { i, share: shared / q.size };
  });
  scored.sort((a, b) => (b.share - a.share) || String(rows[a.i][0]).localeCompare(String(rows[b.i][0])));
  return scored.slice(0, SHORTLIST);
}

/* One candidate scored by alignment. */
export function scoreCandidate(query, row, share) {
  const [entry, name, gene, species, atlas, seq, spans, , genericSpans] = row;
  const { pairs, score } = alignOverlap(query, seq);
  const helixOf = new Int8Array(seq.length);
  (spans || []).forEach((s, h) => { if (s) for (let i = s[0]; i <= s[1]; i++) helixOf[i] = h + 1; });
  const generic = new Uint8Array(seq.length);
  for (const [a, b] of genericSpans || []) for (let i = a; i <= b; i++) generic[i] = 1;
  // Generic positions the alignment would reach: pairs on a reference residue that carries one, the
  // query residue recognised. An upper bound on what the numbering gives (it also drops residues on
  // local identity), which is what a gate needs.
  let mapped = 0;
  let compared = 0, identical = 0, tmCompared = 0, tmIdentical = 0;
  const perHelix = new Array(8).fill(0);
  for (const [qi, ri] of pairs) {
    const a = query[qi];
    if (a === "X") continue;
    compared++; const same = a === seq[ri]; if (same) identical++;
    if (generic[ri]) mapped++;
    const h = helixOf[ri];
    if (h) { tmCompared++; if (same) tmIdentical++; perHelix[h]++; }
  }
  const helices = perHelix.filter(n => n >= HELIX_MIN_PAIRS).length;
  const identity = compared ? identical / compared : 0;
  const tmIdentity = tmCompared ? tmIdentical / tmCompared : 0;
  return { entry, name, gene, species, atlas: !!atlas, share, score, aligned: pairs.length,
           compared, identity, tm_compared: tmCompared, tm_identity: tmIdentity, helices, mapped_upper: mapped,
           gate_identity: tmCompared >= MIN_TM_COMPARED ? tmIdentity : identity };
}

export const evidenced = c => (c.tm_compared >= MIN_TM_COMPARED ? 1 : 0);
export function rankCandidates(cands) {
  return cands.slice().sort((a, b) => (evidenced(b) - evidenced(a)) ||
    (b.gate_identity - a.gate_identity) || (b.helices - a.helices) || (b.aligned - a.aligned) ||
    (b.score - a.score) || String(a.entry).localeCompare(String(b.entry)));
}

/* The decision: "auto" only when the best clears the gate the numbering
   uses (gate identity >= 90%, and >= 100 aligned pairs or >= 4 helices, and at least MIN_FIT_POSITIONS
   generic positions reached) and stands AUTO_MARGIN clear of the second; "choose" when it clears the
   gate but the second is within the margin; "none" when nothing clears it. The first three candidates
   go with it. The panel then checks the same gate on the exact numbering (identify.js). */
export const AUTO_MARGIN = 0.02;
export function decide(cands) {
  const [top, second] = cands;
  if (!top) return { mode: "none", candidates: [] };
  const confident = top.gate_identity >= WARN_IDENTITY &&
    (top.aligned >= STRONG_ALIGNED || top.helices >= STRONG_HELICES) &&
    (top.mapped_upper ?? 0) >= MIN_FIT_POSITIONS;
  const clear = !second || top.gate_identity - second.gate_identity >= AUTO_MARGIN;
  return { mode: confident ? (clear ? "auto" : "choose") : "none", candidates: cands.slice(0, 3) };
}

export function identify(query, rows, kmerCache) {
  const short = shortlist(query, rows, kmerCache);
  const out = [];
  for (const s of short) {
    try { out.push(scoreCandidate(query, rows[s.i], s.share)); } catch (e) { /* over the length limit */ }
  }
  return rankCandidates(out);
}
