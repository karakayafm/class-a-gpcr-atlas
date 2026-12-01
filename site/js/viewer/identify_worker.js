/* Runs the receptor identification (identify_core.js) off the main thread, so ranking a chain against
 * the catalogue never freezes the page. The catalogue rows arrive once; each request is one chain.
 * delayMs and "fail" exist only for the browser tests (identify.js setTestOptions). */
import { identify } from "./identify_core.js";

let rows = null, cache = null;
self.onmessage = e => {
  const m = e.data || {};
  if (m.type === "catalogue") { rows = m.rows; cache = new Array(rows.length); return; }
  if (m.type === "fail") throw new Error("worker failure requested by a test");
  if (m.type === "identify") {
    try {
      if (m.delayMs) { const end = performance.now() + m.delayMs; while (performance.now() < end) { /* test workload */ } }
      self.postMessage({ id: m.id, result: rows ? identify(m.query, rows, cache) : [] });
    } catch (err) { self.postMessage({ id: m.id, error: String(err && err.message || err) }); }
  }
};
