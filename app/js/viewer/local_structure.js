/* A structure file from the reader's own computer: read, limited, parsed and described, entirely in
 * this browser tab.
 *
 * Nothing here sends the file anywhere. It is read with the File API, decompressed (if it is gzip)
 * with the browser's own DecompressionStream, and parsed by the NGL already on the page. Nothing is
 * written to localStorage, sessionStorage or the URL; the text is dropped once NGL has parsed it, and
 * the parsed structure goes when its overlay is removed or the viewer closes.
 *
 * What this module decides is only what the file holds - models, protein chains with their residues
 * in order, hetero groups - and whether it is within the limits. Which chain is the receptor, and
 * what its residues are called in generic numbering, is seqalign.js; putting it on screen is align.js.
 */
import { oneLetter } from "./seqalign.js";

export const LIMITS = Object.freeze({
  rawBytes: 25 * 1024 * 1024,      // the file as chosen
  textBytes: 50 * 1024 * 1024,     // after decompression; a gzip bomb stops here, not at the end
  atoms: 250000,
  models: 100,
});

export class LocalStructureError extends Error {
  constructor(code, detail) { super(code); this.code = code; this.detail = detail; }
}

/* Water, and the ions MD boxes and crystallisation buffers carry. Hidden by default and never offered
   as a ligand. Everything else that is not protein is listed as an unclassified hetero group: the
   reader decides what, if anything, to show as a ligand; nothing here assigns a role. */
const WATER = new Set(["HOH", "WAT", "H2O", "DOD", "TIP", "TIP3", "TIP4", "TIP5", "T3P", "T4P",
  "SOL", "SPC", "SPCE", "OPC", "TP3"]);
const IONS = new Set(["NA", "CL", "K", "MG", "ZN", "CA", "MN", "FE", "CU", "CO", "NI", "CD", "IOD",
  "BR", "LI", "RB", "CS", "SOD", "CLA", "POT", "CAL", "CES", "NA+", "CL-", "K+", "MG2", "ZN2", "CA2"]);

/* Reads the file into text, within the limits. */
export async function readFile(file) {
  if (!file) throw new LocalStructureError("no_file");
  if (file.size === 0) throw new LocalStructureError("empty");
  if (file.size > LIMITS.rawBytes) throw new LocalStructureError("too_large", file.size);
  const bytes = new Uint8Array(await file.arrayBuffer());
  const gzip = bytes.length > 2 && bytes[0] === 0x1f && bytes[1] === 0x8b;
  let data = bytes;
  if (gzip) {
    if (typeof DecompressionStream === "undefined") throw new LocalStructureError("gzip_unsupported");
    const reader = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip")).getReader();
    const chunks = [];
    let total = 0;
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        total += value.length;
        if (total > LIMITS.textBytes) {
          try { await reader.cancel(); } catch (e) {}
          throw new LocalStructureError("decompressed_too_large", total);
        }
        chunks.push(value);
      }
    } catch (e) {
      if (e instanceof LocalStructureError) throw e;
      throw new LocalStructureError("bad_gzip");
    }
    data = new Uint8Array(total);
    let at = 0;
    for (const c of chunks) { data.set(c, at); at += c.length; }
  } else if (bytes.length > LIMITS.textBytes) {
    throw new LocalStructureError("too_large", bytes.length);
  }
  const text = new TextDecoder("utf-8", { fatal: false }).decode(data);
  if (!text.trim()) throw new LocalStructureError("empty");
  return { name: file.name, text, format: formatOf(text, file.name), compressed: gzip };
}

/* PDB or mmCIF, from the content first and the name only if the content does not say. */
export function formatOf(text, name) {
  const head = text.slice(0, 20000);
  if (/^\s*data_/m.test(head) && /_atom_site\./.test(text)) return "cif";
  if (/^(ATOM  |HETATM|MODEL |HEADER|CRYST1|REMARK)/m.test(head)) return "pdb";
  const n = String(name || "").toLowerCase().replace(/\.gz$/, "");
  // Text mmCIF only. BinaryCIF (.bcif) is a different, binary encoding this reader does not decode.
  if (/\.bcif$/.test(n)) throw new LocalStructureError("binary_cif_unsupported");
  if (/\.(cif|mmcif)$/.test(n)) return "cif";
  if (/\.(pdb|ent)$/.test(n)) return "pdb";
  throw new LocalStructureError("unknown_format");
}

/* Parses with the page's NGL and checks what came out. */
export async function parse(text, format) {
  const NGL = window.NGL;
  if (!NGL) throw new LocalStructureError("no_viewer");
  let structure;
  try {
    structure = await NGL.autoLoad(new Blob([text], { type: "text/plain" }), { ext: format });
  } catch (e) { throw new LocalStructureError("parse_failed", String(e && e.message || e)); }
  if (!structure || !structure.atomCount) throw new LocalStructureError("no_atoms");
  if (structure.atomCount > LIMITS.atoms) throw new LocalStructureError("too_many_atoms", structure.atomCount);
  let models = 0;
  structure.eachModel(() => { models++; });
  if (models > LIMITS.models) throw new LocalStructureError("too_many_models", models);
  const s = structure.atomStore;
  for (let i = 0; i < structure.atomCount; i++)
    if (!Number.isFinite(s.x[i]) || !Number.isFinite(s.y[i]) || !Number.isFinite(s.z[i]))
      throw new LocalStructureError("bad_coordinates");
  return { structure, models };
}

/* The atoms of one model, as a view of the parsed structure. Everything downstream - residues, the
   fit, what is drawn, what is exported - goes through this view, so the other models of a
   multi-model file can neither be drawn nor leak into the fit. */
export function modelView(structure, modelIndex) {
  return structure.getView(new window.NGL.Selection("/" + modelIndex));
}

/* How a chain is named to the reader. NGL takes the segment id as the chain name where a PDB file's
   chain column is blank (CHARMM-GUI and NAMD files); that is said rather than passed off as a chain. */
export function chainLabel(name, format) {
  if (name === "") return { label: "(no chain ID)", blank: true };
  if (format === "pdb" && name.length > 1) return { label: name + " (segment ID; chain column blank)", blank: false, segid: true };
  return { label: name, blank: false };
}

/* Protein chains of one model with their residues in order. A residue counts as protein when it has a
   CA and its name is a residue seqalign knows; one with backbone N, CA and C but an unknown name is kept
   as X, so the sequence keeps its length. */
export function proteinChains(view, format) {
  const chains = new Map();
  view.eachResidue(r => {
    let ca = null, n = false, c = false;
    r.eachAtom(a => {
      if (a.atomname === "CA" && !ca) ca = { x: a.x, y: a.y, z: a.z };
      else if (a.atomname === "N") n = true;
      else if (a.atomname === "C") c = true;
    });
    if (!ca) return;
    const known = oneLetter(r.resname) !== "X";
    if (!known && !(n && c)) return;
    const name = r.chainname || "";
    if (!chains.has(name)) chains.set(name, { name, residues: [], keys: new Set(), duplicates: 0 });
    const ch = chains.get(name);
    const key = name + "|" + r.resno + "|" + (r.inscode || "");
    if (ch.keys.has(key)) { ch.duplicates++; return; }
    ch.keys.add(key);
    ch.residues.push({ chain: name, resno: r.resno, inscode: r.inscode || "", resname: r.resname,
                       ca, index: r.index });
  });
  return [...chains.values()].map(ch => Object.assign({ name: ch.name, residues: ch.residues,
    duplicates: ch.duplicates }, chainLabel(ch.name, format)));
}

/* Everything in one model that is not protein, grouped by residue name: what the reader may choose
   to show as a ligand-like group. Water and ions are marked so the panel can leave them out. */
export function heteroGroups(view, proteinIndices) {
  const groups = new Map();
  view.eachResidue(r => {
    // Protein is what proteinChains() accepted (a CA, and a known name or a full backbone). NGL's own
    // isProtein() goes by the residue name, so a hetero group called ALA would vanish from both lists.
    if (proteinIndices.has(r.index)) return;
    const name = String(r.resname || "").toUpperCase();
    const kind = WATER.has(name) ? "water" : IONS.has(name) ? "ion" : "other";
    if (!groups.has(name)) groups.set(name, { resname: name, kind, residues: [], atoms: 0 });
    const g = groups.get(name);
    g.residues.push({ chain: r.chainname || "", resno: r.resno, inscode: r.inscode || "", index: r.index });
    g.atoms += r.atomCount;
  });
  return [...groups.values()].sort((a, b) =>
    (a.kind === "other" ? 0 : 1) - (b.kind === "other" ? 0 : 1) || a.resname.localeCompare(b.resname));
}

/* Heavy atoms of the residue a key names, for the geometry metrics. Hydrogens and water are left out,
   as the pipeline leaves them out. */
export function residueHeavyAtoms(view, chain, resno, inscode) {
  const atoms = [];
  let resname = null;
  view.eachResidue(r => {
    if ((r.chainname || "") !== chain || r.resno !== resno || (r.inscode || "") !== (inscode || "")) return;
    resname = r.resname;
    r.eachAtom(a => {
      const el = String(a.element || "").toUpperCase();
      if (el === "H" || el === "D") return;
      atoms.push({ name: a.atomname, x: a.x, y: a.y, z: a.z });
    });
  });
  return resname === null ? null : { resname, atoms };
}

/* The atom coordinates as loaded, so every fit starts from them rather than from the last fit. */
export function snapshotCoordinates(structure) {
  const s = structure.atomStore, n = structure.atomCount;
  return { x: Float32Array.from(s.x.subarray(0, n)), y: Float32Array.from(s.y.subarray(0, n)),
           z: Float32Array.from(s.z.subarray(0, n)) };
}
export function restoreCoordinates(structure, snap) {
  const s = structure.atomStore;
  s.x.set(snap.x); s.y.set(snap.y); s.z.set(snap.z);
}
