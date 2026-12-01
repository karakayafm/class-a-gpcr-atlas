"""GPCRdb's ligand annotation, read in one vocabulary whatever release it came from.

The universe keeps GPCRdb's structure record verbatim (raw_ligand_annotation). Between the August
and November 2026 retrievals GPCRdb rewrote that record's vocabulary without changing its meaning:

    type       small-molecule, peptide, protein, lipid, none
            -> Small molecule, Peptide, Protein, Lipid, None
    function   unknown -> Unknown
    apo        {"function": "Apo (no ligand)", ...}
            -> {"PDB": "apo", "name": "Apo (no ligand)", "type": "None"}  (no function at all)

Code that compared against the old strings would have found no apo structure and no peptide
ligand, and said nothing. Every consumer reads the annotation through ``ligand_annotations``,
which maps both vocabularies onto the one the pipeline was written against. Changes of meaning
(a peptide re-annotated as a protein, an agonist as a partial agonist) pass through unchanged;
they are GPCRdb's curation and belong in the refresh diff, not here.

The apo marker carries "PDB": "apo". It is not a chemical component (APO is a real, unrelated
CCD code), so it never reaches anything that collects component codes.
"""
from __future__ import annotations

APO = "Apo (no ligand)"

_TYPES = {"small molecule": "small-molecule", "small-molecule": "small-molecule",
          "peptide": "peptide", "protein": "protein", "lipid": "lipid", "none": "none"}
_FUNCTIONS = {"unknown": "unknown"}


def is_apo(annotation: dict) -> bool:
    return (annotation.get("function") == APO or annotation.get("name") == APO
            or str(annotation.get("type") or "").strip().lower() == "none")


def canonical(annotation: dict) -> dict:
    """One annotation in the pipeline's vocabulary; unknown values are kept as given."""
    out = dict(annotation)
    raw_type = annotation.get("type")
    if raw_type is not None:
        out["type"] = _TYPES.get(str(raw_type).strip().lower(), raw_type)
    fn = annotation.get("function")
    if fn is not None:
        out["function"] = _FUNCTIONS.get(str(fn).strip().lower(), fn)
    if is_apo(annotation):
        out.update(type="none", function=APO)
        out.pop("PDB", None)
    return out


def ligand_annotations(structure: dict) -> list[dict]:
    """The GPCRdb ligand annotation of a universe structure record, canonicalised."""
    record = structure.get("gpcrdb_structure_record") or {}
    return [canonical(a) for a in (record.get("raw_ligand_annotation") or [])]


def component_codes(structure: dict) -> set[str]:
    """Chemical component codes GPCRdb names for a structure; the apo marker is not one."""
    return {a["PDB"].upper() for a in ligand_annotations(structure) if a.get("PDB")}
