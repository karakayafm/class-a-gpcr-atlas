/* PDB text for an uploaded structure after it has been superposed, written here rather than by NGL.
 *
 * NGL's PdbWriter was tried first and rejected: it writes a four-character chain name (a segid that
 * NGL promoted to the chain name, as it does for CHARMM-style files) into the one-character chain
 * column, which shifts every column after it, and it drops insertion codes, so 11 and 11A both come
 * back as 11. This writer keeps the fixed columns of the PDB format: a one-character chain goes in
 * column 22; a longer one goes in the segid columns (73-76) with column 22 blank, which is how the file
 * it came from carried it and how NGL reads it back; the insertion code is column 27.
 *
 * It refuses what the format cannot hold instead of writing a file that reads back wrong: a residue
 * number outside -999..9999, a coordinate outside the 8.3f field, a chain name over four characters.
 *
 * Pure: atoms in, text out.
 */

function field(value, width, align) {
  const s = String(value ?? "");
  if (s.length > width) throw new Error(`"${s}" does not fit a ${width}-column PDB field`);
  return align === "left" ? s.padEnd(width) : s.padStart(width);
}

function coord(v) {
  if (!Number.isFinite(v)) throw new Error("coordinate is not a finite number");
  const s = v.toFixed(3);
  if (s.length > 8) throw new Error(`coordinate ${s} does not fit the PDB coordinate field`);
  return s.padStart(8);
}

/* PDB atom names: a four-character name starts in column 13; a shorter one starts in column 14
   unless its element symbol has two letters (e.g. FE, CL), as the format specifies. */
function atomName(name, element) {
  const n = String(name || "");
  if (n.length >= 4) return field(n, 4, "left");
  const el = String(element || "").trim();
  return el.length === 2 && n.toUpperCase().startsWith(el.toUpperCase())
    ? field(n, 4, "left") : field(" " + n, 4, "left");
}

/* atoms: [{ hetero, name, element, altloc, resname, chain, resno, inscode, x, y, z, occupancy,
   bfactor, segid }] in the order to write them. remarks: lines written as REMARK 1. */
export function writePdb(atoms, remarks = []) {
  const out = [];
  for (const r of remarks) {
    for (const line of String(r).split("\n")) out.push(("REMARK   1 " + line).slice(0, 80));
  }
  let serial = 0, previousChain = null;
  for (const a of atoms) {
    const chain = String(a.chain ?? "");
    if (chain.length > 4) throw new Error(`chain name "${chain}" is longer than four characters`);
    if (previousChain !== null && chain !== previousChain) out.push("TER");
    previousChain = chain;
    const resno = Number(a.resno);
    if (!Number.isInteger(resno) || resno < -999 || resno > 9999)
      throw new Error(`residue number ${a.resno} does not fit the PDB residue field`);
    const oneChar = chain.length <= 1;
    const segid = oneChar ? String(a.segid || "").slice(0, 4) : chain;
    serial = serial % 99999 + 1;     // the five-column serial wraps; nothing here writes CONECT
    const line =
      field(a.hetero ? "HETATM" : "ATOM", 6, "left") +
      field(serial, 5) + " " +
      atomName(a.name, a.element) +
      field(a.altloc || "", 1, "left") +
      // Columns 18-20, then a blank; a four-letter CHARMM name (POPC, CHL1) takes column 21 too,
      // which is how the force-field tools write it and how NGL reads it.
      (String(a.resname || "").length > 3 ? field(a.resname, 4, "left")
                                          : field(a.resname || "", 3) + " ") +
      field(oneChar ? chain : "", 1, "left") +
      field(resno, 4) +
      field(a.inscode || "", 1, "left") + "   " +
      coord(a.x) + coord(a.y) + coord(a.z) +
      field((a.occupancy ?? 1).toFixed(2), 6) +
      field((a.bfactor ?? 0).toFixed(2), 6) + "      " +
      field(segid, 4, "left") +
      field(String(a.element || "").trim().toUpperCase().slice(0, 2), 2);
    out.push(line);
  }
  out.push("TER", "END");
  return out.join("\n") + "\n";
}

/* A column reader for the lines writePdb produces, used by the tests to check the round trip without
   a browser. Not a general PDB parser. */
export function readPdbAtoms(text) {
  const atoms = [];
  for (const l of text.split("\n")) {
    if (!l.startsWith("ATOM") && !l.startsWith("HETATM")) continue;
    const chainCol = l.slice(21, 22).trim(), segid = l.slice(72, 76).trim();
    atoms.push({
      hetero: l.startsWith("HETATM"), name: l.slice(12, 16).trim(), altloc: l.slice(16, 17).trim(),
      resname: l.slice(17, 21).trim(), chain: chainCol || segid, resno: parseInt(l.slice(22, 26), 10),
      inscode: l.slice(26, 27).trim(), x: parseFloat(l.slice(30, 38)), y: parseFloat(l.slice(38, 46)),
      z: parseFloat(l.slice(46, 54)), segid, element: l.slice(76, 78).trim(),
    });
  }
  return atoms;
}
