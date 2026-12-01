// Display names. Payload names carry markup the PDB uses for subscripts, and family names are
// the one place the release's English is translated rather than passed through; both are needed
// by more than one view, so they sit here rather than in whichever view happened to need them
// first.
import { getLang } from "../core/i18n.js";

export function plainName(value) {
  const node = document.createElement("span");
  node.innerHTML = String(value || "").replace(/<sub>(.*?)<\/sub>/gi, "$1");
  return (node.textContent || "").replace(/\s+/g, " ").trim();
}
export function familyDisplayName(value) {
  const clean = plainName(value);
  if (getLang() !== "tr") return clean;
  return ({ "Aminergic receptors": "Aminergik reseptörler", "Peptide receptors": "Peptit reseptörleri",
    "Lipid receptors": "Lipit reseptörleri", "Orphan receptors": "Yetim reseptörler",
    "Nucleotide receptors": "Nükleotit reseptörleri", "Protein receptors": "Protein reseptörleri",
    "Retinal receptors": "Retinal reseptörleri", "Proton receptors": "Proton reseptörleri",
    "Melatonin receptors": "Melatonin reseptörleri",
    "Steroid receptors": "Steroit reseptörleri",
    "Alicarboxylic acid receptors": "Alikarboksilik asit reseptörleri",
    "Other": "Diğer" })[clean] || clean;
}

/* GPCRdb numbers a residue by its UniProt position; a deposition may not (9EAH W253 is deposited as
   1253, 8YNS is GPCRdb's +69, 9UAP T379 is 339). Where the two differ both are shown, GPCRdb's
   first, so the label matches GPCRdb and the PDB number still finds the residue in the file. */
export function residueNumberLabel(name, authSeq, uniprot) {
  return uniprot && String(uniprot) !== String(authSeq)
    ? name + uniprot + " · PDB " + authSeq : name + authSeq;
}
