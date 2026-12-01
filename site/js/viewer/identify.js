/* Identifying the receptor of an uploaded structure (the ranking itself is identify_core.js).
 *
 * The ranking runs in a worker so the page stays responsive. Where a worker cannot be started, or fails,
 * it runs here: the shortlist first, then one alignment per task, yielding to the browser before each, so
 * a frame or an input event is never held up by more than one alignment. Both paths end in the same
 * rankCandidates, and give the same result (tested).
 *
 * Every protein chain long enough to be a receptor is ranked; the chain whose best candidate has the most
 * evidence and scores highest is proposed. The decision is identify_core.decide().
 */
import * as SA from "./seqalign.js";
import { shortlist, scoreCandidate, rankCandidates, decide, evidenced } from "./identify_core.js";
export { decide, AUTO_MARGIN } from "./identify_core.js";

export const MIN_CHAIN = 50;          // residues: shorter chains are not ranked as receptors

let worker = null;                    // null: not started; false: unavailable
let workerRows = null, nextId = 0;
const waiting = new Map();
let fallbackRows = null, fallbackCache = null;

/* For the browser tests only (window.__atlas.identifyTest): an artificial workload per ranking (delays,
   in ms, one per ranking: spent in the worker, or spread over the candidates on the main thread), a
   forced main-thread path, a worker that fails on its next request. Inert unless set. */
const testing = { delays: [], forceFallback: false, failNext: false };
export function setTestOptions(o) {
  testing.delays = Array.isArray(o && o.delays) ? o.delays.slice() : [];
  testing.forceFallback = !!(o && o.forceFallback);
  testing.failNext = !!(o && o.failNext);
}
let lastRun = null;
export function lastRunInfo() { return lastRun; }
export function usesWorker() { return !!worker; }

function startWorker(rows) {
  if (worker === false || testing.forceFallback) return null;
  if (!worker) {
    try {
      worker = new Worker(new URL("./identify_worker.js", import.meta.url), { type: "module" });
      worker.onmessage = e => {
        const w = waiting.get(e.data.id); if (!w) return;
        waiting.delete(e.data.id);
        if (e.data.error) w.reject(new Error(e.data.error)); else w.resolve(e.data.result);
      };
      // A worker that fails is not used again; whatever was waiting on it is answered on the main thread.
      worker.onerror = ev => {
        if (ev && ev.preventDefault) ev.preventDefault();
        worker = false; workerRows = null;
        for (const w of waiting.values()) w.reject(new Error("worker failed"));
        waiting.clear();
      };
    } catch (e) { worker = false; return null; }
  }
  if (workerRows !== rows) { worker.postMessage({ type: "catalogue", rows }); workerRows = rows; }
  return worker;
}

const yieldToBrowser = () => new Promise(r => setTimeout(r, 0));
function busy(ms) { const end = performance.now() + ms; while (performance.now() < end) { /* test workload */ } }

async function rankHere(query, rows, delayMs) {
  if (fallbackRows !== rows) { fallbackRows = rows; fallbackCache = new Array(rows.length); }
  await yieldToBrowser();
  const short = shortlist(query, rows, fallbackCache);
  const out = [];
  for (const s of short) {
    await yieldToBrowser();
    if (delayMs) busy(delayMs / short.length);
    try { out.push(scoreCandidate(query, rows[s.i], s.share)); } catch (e) { /* over the length limit */ }
  }
  return rankCandidates(out);
}

/* One chain: in the worker when there is one, else here. Returns the ranking and the path it took. */
async function rank(query, rows) {
  const delayMs = testing.delays.length ? testing.delays.shift() : 0;
  const w = startWorker(rows);
  if (w) {
    try {
      const result = await new Promise((resolve, reject) => {
        const id = ++nextId; waiting.set(id, { resolve, reject });
        if (testing.failNext) { testing.failNext = false; w.postMessage({ type: "fail" }); }
        w.postMessage({ type: "identify", id, query, delayMs });
      });
      return { result, path: "worker" };
    } catch (e) { /* the worker failed: answered here instead */ }
  }
  return { result: await rankHere(query, rows, delayMs), path: "main" };
}

/* chains: [{ name, label, residues: [{ resname, ... }] }] (local_structure.proteinChains). */
export async function identifyChains(chains, catalogue) {
  const started = performance.now();
  const per = [], paths = new Set();
  for (const ch of chains) {
    if (!ch.residues || ch.residues.length < MIN_CHAIN) continue;
    const query = ch.residues.map(r => SA.oneLetter(r.resname)).join("");
    if (query.length > SA.MAX_ALIGN_LENGTH) continue;
    const { result, path } = await rank(query, catalogue.receptors);
    paths.add(path);
    per.push({ chain: ch.name, label: ch.label, length: query.length, candidates: result });
  }
  const ev = p => p.candidates[0] ? evidenced(p.candidates[0]) : 0;
  const gate = p => (p.candidates[0] || {}).gate_identity || 0;
  per.sort((a, b) => (ev(b) - ev(a)) || (gate(b) - gate(a)) || b.length - a.length ||
                     String(a.chain).localeCompare(String(b.chain)));
  const best = per[0];
  const result = Object.assign({ chain: best ? best.chain : null, perChain: per },
                               decide(best ? best.candidates : []));
  lastRun = { started, finished: performance.now(), paths: [...paths].sort(), result };
  return result;
}
