"""Which observations a structure-level curation applies to, and the curator-confirmed observations
the pipeline does not produce itself. Shared by build_payloads.py and build_bundles.py.

CURATED_STRUCTURE_LIGANDS (build_payloads) and STRUCTURE_LIGAND_OVERRIDES (build_bundles) are keyed
by PDB. They were written when each of these structures had one observation, and were applied to
every observation of the structure. The November 2026 GPCRdb refresh added annotations to some of
them, and the curation then renamed the new observations: cholesterol in 8IRU was shown as
rotigotine, cholesterol in 7XBX as the CX3CL1 fusion segment, CD4 in 6MEO as gp160, the AT118-L
nanobody in 8TH4 as losartan. Each structure-level curation now names the observations it was made
for, and the build stops when one of them is missing, so a later refresh cannot repeat this.

The targets were taken from the observations of the published 0.1.0 site. Where the refreshed
pipeline gives the same deposited entity a new identifier, the new one is used: 8K2X CXCL10
(entity 6), 8K4O CXCL1 (entity 2), 8E0G the BU72 adduct (A1A7R, formerly VF1), 8YN7 immethridine
(A1LY2, the component the curation itself names), 7UTZ the TSH beta chain (ambiguous:2, formerly
:1), 6MEO gp160 (ambiguous:1, formerly :0). An observation GPCRdb added since then takes the
pipeline's own values.

Identifiers alone do not catch a reordering: when GPCRdb added CD4 to 6MEO, gp160 moved from
ambiguous:0 to ambiguous:1 and CD4 took its place. So the source annotation each target was
reviewed against is recorded in config/phase5/curation_target_fingerprints.json, and a target
whose annotation has changed stops the build until the curation is reviewed again.
"""
from __future__ import annotations
import json
from pathlib import Path

FINGERPRINTS = Path(__file__).resolve().parents[2] / "config/phase5/curation_target_fingerprints.json"

STRUCTURE_CURATION_TARGETS: dict[str, frozenset[str]] = {pid: frozenset(ids) for pid, ids in {
    # Antibodies and hormone heterodimers: one curated partner, one observation per chain.
    "7T9M": ("7T9M:LE:poly:unmatched:0", "7T9M:LE:poly:unmatched:1"),
    "7T9N": ("7T9N:LE:poly:unmatched:0", "7T9N:LE:poly:unmatched:1"),
    "7XW7": ("7XW7:LE:poly:unmatched:0",),
    # 6MET: gp160 moved to ambiguous:1 when GPCRdb added CD4 (ambiguous:0), as in 6MEO.
    "6MET": ("6MET:LE:poly:ambiguous:1",),
    "7FIG": ("7FIG:LE:poly:ambiguous:0", "7FIG:LE:poly:ambiguous:1"),
    "7FIH": ("7FIH:LE:poly:ambiguous:0", "7FIH:LE:poly:ambiguous:1"),
    "7FII": ("7FII:LE:poly:ambiguous:0", "7FII:LE:poly:ambiguous:1"),
    "7T9I": ("7T9I:LE:poly:ambiguous:0", "7T9I:LE:poly:ambiguous:1"),
    "7UTZ": ("7UTZ:LE:poly:ambiguous:0", "7UTZ:LE:poly:ambiguous:2"),
    "7XW5": ("7XW5:LE:poly:ambiguous:0", "7XW5:LE:poly:ambiguous:1"),
    "8I2G": ("8I2G:LE:poly:ambiguous:0", "8I2G:LE:poly:ambiguous:1"),
    "8U4Q": ("8U4Q:LE:poly:unmatched:0", "8U4Q:LE:poly:unmatched:1"),
    "8U4R": ("8U4R:LE:poly:unmatched:0", "8U4R:LE:poly:unmatched:1"),
    "8U4S": ("8U4S:LE:poly:unmatched:0", "8U4S:LE:poly:unmatched:1"),
    "8U4T": ("8U4T:LE:poly:unmatched:0", "8U4T:LE:poly:unmatched:1"),
    # Tethered segments and the 8TH3 nanobody: GPCRdb no longer annotates them; see
    # ADDED_OBSERVATIONS.
    "7XBX": ("7XBX:LE:poly:unmatched:0",),
    "8U1U": ("8U1U:LE:poly:unmatched:0",),
    # Chemokine–CCR5 fusions, shown as tethered segments like 7XBX and 8U1U (owner decision
    # D2, 2026-11-02); they were confirmed_apo until then.
    "7F1Q": ("7F1Q:LE:poly:unmatched:0",),
    "7F1R": ("7F1R:LE:poly:unmatched:0",),
    "7F1T": ("7F1T:LE:poly:unmatched:0",),
    "8TH3": ("8TH3:LE:poly:unmatched:0",),
    # Polymer ligands. 6MEO: gp160 only. GPCRdb added CD4 ahead of it, so gp160 moved from
    # ambiguous:0 to ambiguous:1; CD4 (ambiguous:0 now) is not gp160.
    "8K2X": ("8K2X:LE:poly:6",),
    "6MEO": ("6MEO:LE:poly:ambiguous:1",),
    "5WB2": ("5WB2:LE:poly:2",),
    "8K4O": ("8K4O:LE:poly:2",),
    "7F6G": ("7F6G:LE:poly:ambiguous:0",),
    "7X1T": ("7X1T:LE:unresolved:0",),
    "7XJL": ("7XJL:LE:unresolved:0",),
    "8HCQ": ("8HCQ:LE:poly:ambiguous:0",),
    "8HCX": ("8HCX:LE:poly:ambiguous:0",),
    "8QJ2": ("8QJ2:LE:poly:6",),
    "8QOT": ("8QOT:LE:poly:unmatched:0",),
    # Small molecules and adducts. 8TH4: the deposited losartan, not the AT118-L nanobody
    # (unmatched:1), which GPCRdb annotates separately now.
    "6PEL": ("6PEL:LE:np:ODM",),
    "6PGS": ("6PGS:LE:np:64Z",),
    "6PH7": ("6PH7:LE:np:NZZ",),
    "8E0G": ("8E0G:LE:np:A1A7R",),
    "8TH4": ("8TH4:LE:np:LSN",),
    "8YNT": ("8YNT:LE:np:A1D6T",),
    "8YN7": ("8YN7:LE:np:A1LY2",),
    "7B6W": ("7B6W:LE:np:T0B",),
    # 8IRU: rotigotine only; cholesterol (CLR) is GPCRdb's PAM and keeps its own values.
    "8IRU": ("8IRU:LE:np:R5F",),
}.items()}

# Curator-confirmed observations of deposited chains that no source annotation produces. Each is
# added only while the pipeline does not produce it; when it does, the build stops and asks for the
# entry to be removed (8QJ2 pN162 and the 7UTZ Z41 lipid were added this way and are produced by the
# refreshed pipeline). Identifiers are those of the published 0.1.0 site.
ADDED_OBSERVATIONS: list[dict] = [
    {"pdb_id": "7XBX", "structure_ligand_id": "7XBX:LE:poly:unmatched:0::7XBX:RI:4:R",
     "candidate": {"ligand_entity_id": "7XBX:LE:poly:unmatched:0", "entity_form": "tethered_ligand",
                   "entity_inventory_ids": ["7XBX:EI:poly:4"], "ligand_role": "tethered_ligand",
                   "binding_mode": "Not specified", "binding_site_class": "tethered_ligand_interface",
                   "biological_type": "peptide", "manual_review_status": "completed",
                   "source_annotations": {"gpcrdb_ligand": {
                       "name": "CX3CL1-like N-terminal fusion segment"}}}},
    {"pdb_id": "8U1U", "structure_ligand_id": "8U1U:LE:poly:unmatched:0::8U1U:RI:1:A",
     "candidate": {"ligand_entity_id": "8U1U:LE:poly:unmatched:0", "entity_form": "tethered_ligand",
                   "entity_inventory_ids": ["8U1U:EI:poly:1"], "ligand_role": "tethered_ligand",
                   "binding_mode": "Not specified", "binding_site_class": "tethered_ligand_interface",
                   "biological_type": "peptide", "manual_review_status": "completed",
                   "source_annotations": {"gpcrdb_ligand": {
                       "name": "CCL1–CCR8 N-terminal fusion segment"}}}},
    {"pdb_id": "7F1Q", "structure_ligand_id": "7F1Q:LE:poly:unmatched:0::7F1Q:RI:1:R",
     "candidate": {"ligand_entity_id": "7F1Q:LE:poly:unmatched:0", "entity_form": "tethered_ligand",
                   "entity_inventory_ids": ["7F1Q:EI:poly:1"], "ligand_role": "tethered_ligand",
                   "binding_mode": "Not specified", "binding_site_class": "tethered_ligand_interface",
                   "biological_type": "peptide", "manual_review_status": "completed",
                   "source_annotations": {"gpcrdb_ligand": {
                       "name": "CCL3 (MIP-1α)–CCR5 N-terminal fusion segment"}}}},
    {"pdb_id": "7F1R", "structure_ligand_id": "7F1R:LE:poly:unmatched:0::7F1R:RI:1:R",
     "candidate": {"ligand_entity_id": "7F1R:LE:poly:unmatched:0", "entity_form": "tethered_ligand",
                   "entity_inventory_ids": ["7F1R:EI:poly:1"], "ligand_role": "tethered_ligand",
                   "binding_mode": "Not specified", "binding_site_class": "tethered_ligand_interface",
                   "biological_type": "peptide", "manual_review_status": "completed",
                   "source_annotations": {"gpcrdb_ligand": {
                       "name": "CCL5 (RANTES)–CCR5 N-terminal fusion segment"}}}},
    {"pdb_id": "7F1T", "structure_ligand_id": "7F1T:LE:poly:unmatched:0::7F1T:RI:1:A",
     "candidate": {"ligand_entity_id": "7F1T:LE:poly:unmatched:0", "entity_form": "tethered_ligand",
                   "entity_inventory_ids": ["7F1T:EI:poly:1"], "ligand_role": "tethered_ligand",
                   "binding_mode": "Not specified", "binding_site_class": "tethered_ligand_interface",
                   "biological_type": "peptide", "manual_review_status": "completed",
                   "source_annotations": {"gpcrdb_ligand": {
                       "name": "CCL3 (MIP-1α)–CCR5 N-terminal fusion segment"}}}},
    {"pdb_id": "8TH3", "structure_ligand_id": "8TH3:LE:poly:unmatched:0::8TH3:RI:1:A",
     "candidate": {"ligand_entity_id": "8TH3:LE:poly:unmatched:0", "entity_form": "polymer_chain",
                   "entity_inventory_ids": ["8TH3:EI:poly:1"],
                   "ligand_role": "pharmacological_allosteric_ligand",
                   "binding_mode": "Not specified",
                   "binding_site_class": "extracellular_allosteric_pocket",
                   "biological_type": "protein", "manual_review_status": "completed",
                   "source_annotations": {"gpcrdb_ligand": {"name": "AT118-H Nanobody"}}}},
    # Deposited peptide antagonists GPCRdb does not annotate, so these structures read unresolved
    # with no ligand (owner review, 2026-11-28). Drawn through CHAIN_LIGANDS below; the name is the
    # deposited entity's.
    *({"pdb_id": pid, "structure_ligand_id": f"{pid}:LE:poly:{ent}::{ri}",
       "candidate": {"ligand_entity_id": f"{pid}:LE:poly:{ent}", "entity_form": "polymer_chain",
                     "entity_inventory_ids": [f"{pid}:EI:poly:{ent}"],
                     "ligand_role": "endogenous_polymer_ligand", "binding_mode": "Antagonist",
                     "binding_site_class": "extracellular_polymer_interface",
                     "biological_type": "peptide", "manual_review_status": "completed",
                     "source_annotations": {"gpcrdb_ligand": {"name": name}}}}
      for pid, ent, ri, name in (("9UVT", "4", "9UVT:RI:3:A", "Icatibant"),
                                 ("9UVU", "1", "9UVU:RI:2:A", "Icatibant"),
                                 ("9UWI", "2", "9UWI:RI:1:A", "Atosiban"))),
    # GPR101: AA-14 in its second pocket (R602, ECL1 and the top of TM3), one observation of its own
    # beside the main side pocket (R601). Both have cryo-EM density at the same contour, and W441A
    # (main) and N100A (second) each lower AA-14's cAMP potency; together they abolish the response
    # (Yang et al., Nat Chem Biol 2024, doi:10.1038/s41589-023-01456-6; owner review, 2026-11-29).
    *({"pdb_id": pid, "structure_ligand_id": f"{pid}:LE:np:U7D:ecl1::{ri}",
       "candidate": {"ligand_entity_id": f"{pid}:LE:np:U7D:ecl1", "entity_form": "nonpolymer_residue",
                     "entity_inventory_ids": [f"{pid}:EI:np:U7D:R:602:"],
                     "ligand_role": "pharmacological_allosteric_ligand", "binding_mode": "Allosteric agonist",
                     "binding_site_class": "extracellular_allosteric_pocket",
                     "biological_type": "small_molecule", "manual_review_status": "completed",
                     "source_annotations": {"gpcrdb_ligand": {"name": "AA-14"}}}}
      for pid, ri in (("8W8R", "8W8R:RI:3:R"), ("8W8S", "8W8S:RI:1:R"))),
]

# Observations that are not ligands, in structures that do hold one. 6MEO and 6MET: CD4 (ambiguous:0),
# which GPCRdb added as an antagonist in November 2026; it is the HIV co-receptor bound by gp160,
# not a pharmacological ligand of CCR5 (owner decision D3, 2026-11-02). The 8XXV
# phosphatidylinositol was here until the same decision: GPCRdb lists it as a PAM, and the owner
# chose to follow the source.
# 8XFP, 8XFS and 9KB8: the R-spondin-2 chains GPCRdb lists as agonists are not shown or counted in these
# three LGR4 complexes (owner decision, 2026-11-22); 8XFT keeps its R-spondin-2.
# 6CMO retinal and 9KHH norrin: GPCRdb annotates them, the deposited coordinates hold no retinal and
# no norrin bound to the receptor, and the owner confirmed both structures apo (2026-11-28).
NON_LIGAND_OBSERVATIONS: frozenset[str] = frozenset({"6MEO:LE:poly:ambiguous:0",
                                                    "6MET:LE:poly:ambiguous:0",
                                                    "8XFP:LE:poly:4:1", "8XFS:LE:poly:4:0",
                                                    "9KB8:LE:poly:3:1",
                                                    "6CMO:LE:np:RET", "9KHH:LE:poly:unmatched:0"})

# Curator values laid over candidates the pipeline does produce.
CANDIDATE_OVERRIDES: dict[str, dict] = {
    # Curator-confirmed deposited pN162 chain. GPCRdb labelled the structure apo in August 2026
    # and gives Agonist since; the function follows the source (owner decision D3, 2026-11-02),
    # the role stays the curator's.
    "8QJ2:LE:poly:6": {"ligand_role": "pharmacological_co_ligand",
                       "binding_site_class": "extracellular_polymer_interface",
                       "manual_review_status": "completed"},
    # 7UTZ Z41 was shown as a structural lipid; GPCRdb lists it as a PAM, and the owner chose to
    # follow the source (D3, 2026-11-02). The name is the deposited component's: GPCRdb calls it
    # DPPC, but Z41 is 1,2-dipalmitoylglycerol, not a phosphatidylcholine.
    # The AT118-L nanobody of 8TH4, shown like the AT118-H nanobody of 8TH3 (D3, 2026-11-02);
    # role, function and site class are in build_payloads CURATED_LIGAND_ROLES/CURATED_SITE_CLASSES.
    "8TH4:LE:poly:unmatched:1": {"entity_form": "polymer_chain", "entity_inventory_ids": ["8TH4:EI:poly:4"],
                                 "manual_review_status": "completed"},
    "7UTZ:LE:np:Z41": {"binding_site_class": "bitopic_or_multi_region_site",
                       "manual_review_status": "completed",
                       "source_annotations": {"gpcrdb_ligand": {
                           "name": "1,2-dipalmitoylglycerol (Z41; GPCRdb: DPPC)"}}},
}

# Deposited chains and residues the annotation names but the pipeline did not attach (owner review,
# 2026-11-21). Three ways it failed: GPCRdb files the peptide as a small molecule with no component
# id (3ZEV neurotensin, the melanocortin MSH peptides), so no polymer chain was looked for; two or
# more chains were left unclassified and none was chosen (9WST DAMGO, 9YDQ DADLE); or the chain had
# already been classed as an antibody, so an annotated nanobody or Fab found no candidate (3VG9,
# 5JQH). 5XJM had its Fab4A03 annotations attached to the Sar1,Ile8-angiotensin II chain, and 9UCP
# its nanobody to the receptor. In the receptor-fallback structures (9KDF, 9U4Y, 9UCP, 9WST, 9YDQ,
# 9YDR) the receptor entity was not matched, so no observation of them was drawn, small molecules
# included. The melanocortin and oxytocin ions are cofactors 2.0-2.3 A from the receptor, which the
# viewer did not draw because a cofactor is not a pharmacological role.
#
# Each entry: the GPCRdb name it was reviewed against (`source`; the build stops if the annotation
# changes), the deposited selection (`inventory`, `chain` or `chains`, `entity`, `residue` for a
# non-polymer), the receptor chain it is paired with, and the role, function and site class shown.
# Peptides follow the polymer ligands already curated (7F6G, 7X1T): endogenous_polymer_ligand at the
# extracellular polymer interface. Antibodies follow 8TH3 and the REGN7663 Fab: an allosteric
# ligand, with GPCRdb's function (owner decision D3, 2026-11-02); the side is read from the receptor
# segments each one contacts. Contacts are computed from the deposited coordinates (build_bundles).
_PEP, _AL = "endogenous_polymer_ligand", "pharmacological_allosteric_ligand"
_EXT, _INT = "extracellular_polymer_interface", "intracellular_allosteric_pocket"
_PARTNER = "protein_interaction_partner"
CHAIN_LIGANDS: dict[str, dict] = {lid: e for lid, e in {
    # Peptides GPCRdb lists as small molecules, or whose chain it left among several candidates.
    "3ZEV:LE:unresolved:0": dict(source="Neurotensin", inventory=["3ZEV:EI:poly:2"], chain="C", entity="2",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "4BV0:LE:unresolved:0": dict(source="Neurotensin", inventory=["4BV0:EI:poly:2"], chain="C", entity="2",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "5XJM:LE:unresolved:1": dict(source="SI", name="Sar1,Ile8-angiotensin II (GPCRdb: SI)",
                                 inventory=["5XJM:EI:poly:4"], chain="B", entity="4",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "6LW5:LE:unresolved:0": dict(source="WKYMVM", inventory=["6LW5:EI:poly:2"], chain="B", entity="2",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "6OMM:LE:unresolved:0": dict(source="WKYMVM", inventory=["6OMM:EI:poly:2"], chain="L", entity="2",
                                 receptor=("R", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "6PT2:LE:unresolved:0": dict(source="CHEMBL3408735", name="KGCHM07 (GPCRdb: CHEMBL3408735)",
                                 inventory=["6PT2:EI:poly:2"], chain="C", entity="2",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "7C6A:LE:unresolved:0": dict(source="SI", name="Sar1,Ile8-angiotensin II (GPCRdb: SI)",
                                 inventory=["7C6A:EI:poly:4"], chain="B", entity="4",
                                 receptor=("A", "3"), role=_PEP, mode="Agonist (partial)", site=_EXT),
    "7F4D:LE:unresolved:0": dict(source="Alpha-MSH", inventory=["7F4D:EI:poly:6"], chain="M", entity="6",
                                 receptor=("R", "5"), role=_PEP, mode="Agonist", site=_EXT),
    "7F53:LE:unresolved:1": dict(source="Alpha-MSH", inventory=["7F53:EI:poly:6"], chain="L", entity="6",
                                 receptor=("R", "5"), role=_PEP, mode="Agonist", site=_EXT),
    "7F9Y:LE:unresolved:0": dict(source="Ghrelin", inventory=["7F9Y:EI:poly:3"], chain="C", entity="3",
                                 receptor=("R", "6"), role=_PEP, mode="Agonist", site=_EXT),
    "7VV0:LE:unresolved:0": dict(source="CHEMBL5665416",
                                 name="Pro-adrenomedullin peptide (GPCRdb: CHEMBL5665416)",
                                 inventory=["7VV0:EI:poly:1"], chain="L", entity="1",
                                 receptor=("R", "2"), role=_PEP, mode="Agonist", site=_EXT),
    "7W2Z:LE:unresolved:0": dict(source="Ghrelin", inventory=["7W2Z:EI:poly:6"], chain="L", entity="6",
                                 receptor=("R", "2"), role=_PEP, mode="Agonist", site=_EXT),
    "7Y1F:LE:unresolved:0": dict(source="Dynorphin A13", inventory=["7Y1F:EI:poly:2"], chain="F", entity="2",
                                 receptor=("R", "3"), role=_PEP, mode="Agonist", site=_EXT),
    "7Y65:LE:unresolved:0": dict(source="C5aPEP", inventory=["7Y65:EI:poly:4"], chain="L", entity="4",
                                 receptor=("D", "6"), role=_PEP, mode="Agonist", site=_EXT),
    "8INR:LE:unresolved:0": dict(source="Alpha-MSH", inventory=["8INR:EI:poly:2"], chain="L", entity="2",
                                 receptor=("R", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "8W8W:LE:unresolved:0": dict(source="Alpha-MSH", inventory=["8W8W:EI:poly:5"], chain="L", entity="5",
                                 receptor=("R", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "8W8X:LE:unresolved:0": dict(source="Beta-MSH", inventory=["8W8X:EI:poly:6"], chain="L", entity="6",
                                 receptor=("R", "5"), role=_PEP, mode="Agonist", site=_EXT),
    "8XIQ:LE:unresolved:0": dict(source="L-796,778", inventory=["8XIQ:EI:poly:6"], chain="F", entity="6",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    # Apelin-13 is bound to the second receptor copy (R); the observation was made for Q.
    "8XQE:LE:poly:6": dict(source="apelin-13 (Human)", inventory=["8XQE:EI:poly:6"], chain="D", entity="6",
                           receptor=("R", "4"), role=_PEP, mode="Agonist", site=_EXT),
    "9KDF:LE:poly:ambiguous:0": dict(source="RES-701-3", inventory=["9KDF:EI:poly:3"], chain="A", entity="3",
                                     receptor=("R", "1"), role=_PEP, mode="Inverse agonist", site=_EXT),
    "9L60:LE:unresolved:1": dict(source="Dynorphin A13", inventory=["9L60:EI:poly:5"], chain="P", entity="5",
                                 receptor=("D", "4"), role=_PEP, mode="Agonist", site=_EXT),
    "9U4Y:LE:poly:ambiguous:0": dict(source="CHEMBL266314", name="Gonadoliberin-1 (GnRH; GPCRdb: CHEMBL266314)",
                                     inventory=["9U4Y:EI:poly:3"], chain="C", entity="3",
                                     receptor=("R", "6"), role=_PEP, mode="Agonist", site=_EXT),
    "9WST:LE:poly:ambiguous:0": dict(source="DAMGO", inventory=["9WST:EI:poly:5"], chain="P", entity="5",
                                     receptor=("R", "4"), role=_PEP, mode="Agonist", site=_EXT),
    "9YDQ:LE:poly:ambiguous:1": dict(source="DADLE", inventory=["9YDQ:EI:poly:6"], chain="P", entity="6",
                                     receptor=("R", "5"), role=_PEP, mode="Agonist", site=_EXT),
    "9YDR:LE:poly:ambiguous:1": dict(source="DADLE", inventory=["9YDR:EI:poly:5"], chain="P", entity="5",
                                     receptor=("R", "6"), role=_PEP, mode="Agonist", site=_EXT),
    # Small molecules of the receptor-fallback structures; role and site stay the pipeline's.
    "9UCP:LE:np:IXO": dict(source="iperoxo", inventory=["9UCP:EI:np:IXO:A:500:"], chain="A", residue="500",
                           receptor=("A", "1")),
    "9YDQ:LE:np:A1CVG": dict(source="MIPS3614", inventory=["9YDQ:EI:np:A1CVG:R:401:"], chain="R",
                             residue="401", receptor=("R", "5")),
    "9YDR:LE:np:A1CU8": dict(source="MIPS3983", inventory=["9YDR:EI:np:A1CU8:R:401:"], chain="R",
                             residue="401", receptor=("R", "6")),
    # Cofactor ions; role and site stay as build_payloads CURATED_LIGAND_ROLES gives them.
    "7AUE:LE:np:CA": dict(source="Calcium", inventory=["7AUE:EI:np:CA:R:501:"], chain="R", residue="501",
                          receptor=("R", "1")),
    "7F53:LE:np:CA": dict(source="Calcium", inventory=["7F53:EI:np:CA:R:601:"], chain="R", residue="601",
                          receptor=("R", "5")),
    "7RYC:LE:np:MG": dict(source="Mg<sup>2+</sup>", inventory=["7RYC:EI:np:MG:O:401:"], chain="O",
                          residue="401", receptor=("O", "2"), role="cofactor", mode="Cofactor"),
    "8GY7:LE:np:CA": dict(source="Calcium", inventory=["8GY7:EI:np:CA:R:501:"], chain="R", residue="501",
                          receptor=("R", "6")),
    "8IOC:LE:np:CA": dict(source="Calcium", inventory=["8IOC:EI:np:CA:R:501:"], chain="R", residue="501",
                          receptor=("R", "3")),
    # Antibodies and nanobodies. A Fab is one observation per chain in GPCRdb; both name both chains,
    # so the viewer shows it once.
    "3VG9:LE:poly:unmatched:0": dict(source="Fab2838 (chain B)", name="Fab2838",
                                     inventory=["3VG9:EI:poly:2", "3VG9:EI:poly:3"], chains=["B", "C"],
                                     receptor=("A", "1"), role=_AL, mode="Inverse agonist", site=_INT),
    "3VG9:LE:poly:unmatched:1": dict(source="Fab2838 (chain C)", name="Fab2838",
                                     inventory=["3VG9:EI:poly:2", "3VG9:EI:poly:3"], chains=["B", "C"],
                                     receptor=("A", "1"), role=_AL, mode="Inverse agonist", site=_INT),
    "3VGA:LE:poly:unmatched:0": dict(source="Fab2838 (chain C)", name="Fab2838",
                                     inventory=["3VGA:EI:poly:2", "3VGA:EI:poly:3"], chains=["B", "C"],
                                     receptor=("A", "1"), role=_AL, mode="Inverse agonist", site=_INT),
    "3VGA:LE:poly:unmatched:1": dict(source="Fab2838 (chain B)", name="Fab2838",
                                     inventory=["3VGA:EI:poly:2", "3VGA:EI:poly:3"], chains=["B", "C"],
                                     receptor=("A", "1"), role=_AL, mode="Inverse agonist", site=_INT),
    "5JQH:LE:poly:unmatched:1": dict(source="Nanobody 60", inventory=["5JQH:EI:poly:2"], chain="C", entity="2",
                                     receptor=("A", "1"), role="negative_allosteric_modulator", mode="NAM",
                                     site=_INT),
    "5XJM:LE:poly:4:0": dict(source="Fab4A03 (chain H)", name="Fab4A03",
                             inventory=["5XJM:EI:poly:2", "5XJM:EI:poly:3"], chains=["H", "L"],
                             receptor=("A", "1"), role="positive_allosteric_modulator", mode="PAM", site=_EXT),
    "5XJM:LE:poly:4:2": dict(source="Fab4A03 (chain L)", name="Fab4A03",
                             inventory=["5XJM:EI:poly:2", "5XJM:EI:poly:3"], chains=["H", "L"],
                             receptor=("A", "1"), role="positive_allosteric_modulator", mode="PAM", site=_EXT),
    "5YWY:LE:poly:unmatched:0": dict(source="Fab001 (chain H)", name="Fab001",
                                     inventory=["5YWY:EI:poly:2", "5YWY:EI:poly:3"], chains=["H", "L"],
                                     receptor=("A", "1"), role=_AL, mode="Allosteric antagonist", site=_EXT),
    "5YWY:LE:poly:unmatched:2": dict(source="Fab001 (chain L)", name="Fab001",
                                     inventory=["5YWY:EI:poly:2", "5YWY:EI:poly:3"], chains=["H", "L"],
                                     receptor=("A", "1"), role=_AL, mode="Allosteric antagonist", site=_EXT),
    "6N48:LE:poly:unmatched:2": dict(source="Nanobody 6B9", inventory=["6N48:EI:poly:2"], chain="B", entity="2",
                                     receptor=("A", "1"), role=_AL, mode="Allosteric agonist", site=_INT),
    "6VI4:LE:poly:unmatched:0": dict(source="Nanobody 6", inventory=["6VI4:EI:poly:2"], chain="D", entity="2",
                                     receptor=("A", "1"), role="negative_allosteric_modulator", mode="NAM",
                                     site=_INT),
    "7XW6:LE:poly:unmatched:1": dict(source="M22 antibody (chain Y)", name="M22 antibody",
                                     inventory=["7XW6:EI:poly:4", "7XW6:EI:poly:7"], chains=["L", "Y"],
                                     receptor=("R", "6"), role=_AL, mode="Agonist", site=_EXT),
    "7XW6:LE:poly:unmatched:2": dict(source="M22 antibody (chain L)", name="M22 antibody",
                                     inventory=["7XW6:EI:poly:4", "7XW6:EI:poly:7"], chains=["L", "Y"],
                                     receptor=("R", "6"), role=_AL, mode="Agonist", site=_EXT),
    "7YM8:LE:poly:unmatched:0": dict(source="Nanobody 29 (Nb29)", inventory=["7YM8:EI:poly:3"], chain="D",
                                     entity="3", receptor=("A", "2"), role="positive_allosteric_modulator",
                                     mode="PAM", site=_EXT),
    "7YMH:LE:poly:unmatched:1": dict(source="Nb29", inventory=["7YMH:EI:poly:3"], chain="D", entity="3",
                                     receptor=("A", "1"), role="positive_allosteric_modulator", mode="PAM",
                                     site=_EXT),
    "8FCZ:LE:poly:unmatched:1": dict(source="Nanobody Nb2", inventory=["8FCZ:EI:poly:2"], chain="C", entity="2",
                                     receptor=("A", "1"), role=_AL, mode="Allosteric antagonist", site=_EXT),
    "8FD0:LE:poly:unmatched:0": dict(source="Nanobody Nb2", inventory=["8FD0:EI:poly:2"], chain="C", entity="2",
                                     receptor=("A", "1"), role=_AL, mode="Allosteric antagonist", site=_EXT),
    "8FD1:LE:poly:unmatched:0": dict(source="Nanobody Nb2", inventory=["8FD1:EI:poly:2"], chain="C", entity="2",
                                     receptor=("A", "1"), role=_AL, mode="Allosteric antagonist", site=_EXT),
    # 8TLM was shown apo (protein review round 1: "antibodies but no deposited pharmacological
    # ligand"); GPCRdb lists the Fab as an antagonist and it is shown like the REGN7663 Fab.
    "8TLM:LE:poly:unmatched:0": dict(source="mAb1 Fab fragment (chain A)", name="mAb1 Fab",
                                     inventory=["8TLM:EI:poly:1", "8TLM:EI:poly:2"], chains=["A", "B"],
                                     receptor=("C", "3"), role=_AL, mode="Antagonist", site=_EXT),
    "8TLM:LE:poly:unmatched:1": dict(source="mAb1 Fab fragment (chain B)", name="mAb1 Fab",
                                     inventory=["8TLM:EI:poly:1", "8TLM:EI:poly:2"], chains=["A", "B"],
                                     receptor=("C", "3"), role=_AL, mode="Antagonist", site=_EXT),
    "9NOZ:LE:poly:unmatched:0": dict(source="Megabody 7 (Mb7)", inventory=["9NOZ:EI:poly:1"], chain="A",
                                     entity="1", receptor=("C", "2"), role="negative_allosteric_modulator",
                                     mode="NAM", site=_EXT),
    "9NYX:LE:poly:unmatched:1": dict(source="Megabody 7", inventory=["9NYX:EI:poly:1"], chain="A", entity="1",
                                     receptor=("B", "2"), role="negative_allosteric_modulator", mode="NAM",
                                     site=_EXT),
    "9S37:LE:poly:unmatched:0": dict(source="NB21", inventory=["9S37:EI:poly:1"], chain="B", entity="1",
                                     receptor=("D", "2"), role=_AL, mode="Antagonist", site=_EXT),
    # GPCRdb's single candidate was the receptor entity; the nanobody is chain C, 7.6 A from iperoxo.
    "9UCP:LE:poly:1": dict(source="Nanobody Nb1B4", inventory=["9UCP:EI:poly:3"], chain="C", entity="3",
                           receptor=("A", "1"), role=_AL, mode="Allosteric agonist", site=_EXT),
    "9XQB:LE:poly:unmatched:0": dict(source="Fab antibody fragment (mAb16) (chain A)", name="mAb16 Fab",
                                     inventory=["9XQB:EI:poly:1", "9XQB:EI:poly:3"], chains=["A", "B"],
                                     receptor=("C", "2"), role=_AL, mode="Inverse agonist", site=_EXT),
    "9XQB:LE:poly:unmatched:1": dict(source="Fab antibody fragment (mAb16) (chain B)", name="mAb16 Fab",
                                     inventory=["9XQB:EI:poly:1", "9XQB:EI:poly:3"], chains=["A", "B"],
                                     receptor=("C", "2"), role=_AL, mode="Inverse agonist", site=_EXT),
    # Second pass of the same review (2026-11-21). Small molecules of the remaining receptor-fallback
    # structures; role and site stay the pipeline's.
    "8IRU:LE:np:CLR": dict(source="Cholesterol", inventory=[f"8IRU:EI:np:CLR:R:{n}:" for n in range(602, 611)],
                           chain="R", residues=[str(n) for n in range(602, 611)], receptor=("R", "5")),
    "8YNS:LE:np:A1D6T": dict(source="CHEMBL242004", inventory=["8YNS:EI:np:A1D6T:R:601:"], chain="R",
                             residue="601", receptor=("R", "4")),
    "9EJZ:LE:np:ACH": dict(source="acetylcholine", inventory=["9EJZ:EI:np:ACH:R:602:"], chain="R", residue="602",
                           receptor=("R", "6")),
    "9EJZ:LE:np:A1BKS": dict(source="VU6007678", inventory=["9EJZ:EI:np:A1BKS:R:601:"], chain="R",
                             residue="601", receptor=("R", "6")),
    "9M88:LE:np:5YM": dict(source="N-oleoylethanolamide", inventory=["9M88:EI:np:5YM:A:401:"], chain="A",
                           residue="401", receptor=("A", "1")),
    # Both AF64394 copies sit between the two GPR3 protomers and touch both (A410: 5 and 9 residues
    # within 5 A of A and B; B401: 10 and 5), so both copies and both receptors are shown (owner, 2026-11-22).
    "9M88:LE:np:A1EM2": dict(source="AF64394", inventory=["9M88:EI:np:A1EM2:A:410:", "9M88:EI:np:A1EM2:B:401:"],
                             chain="A", copies=[("A", "410"), ("B", "401")], receptor=("A", "1"),
                             receptors=[("A", "1"), ("B", "1")]),
    "9PEE:LE:np:A1A1W": dict(source="OXM2", inventory=["9PEE:EI:np:A1A1W:A:501:"], chain="A", residue="501",
                             receptor=("A", "1")),
    "9PEE:LE:np:A1CH1": dict(source="PF-07054894", inventory=["9PEE:EI:np:A1CH1:A:502:"], chain="A",
                             residue="502", receptor=("A", "1")),
    "9UAZ:LE:np:A1EBT": dict(source="CHEMBL1379091", inventory=["9UAZ:EI:np:A1EBT:B:501:"], chain="B",
                             residue="501", receptor=("B", "1")),
    # Deposited beside the second receptor copy (B) only; the observation was made for A.
    "5DSG:LE:np:PG6": dict(source="Pentaglyme", inventory=["5DSG:EI:np:PG6:B:1207:"], chain="B",
                           residue="1207", receptor=("B", "1")),
    # Protein ligands GPCRdb lists as small molecules, or whose chain it left among candidates.
    "25IF:LE:poly:ambiguous:0": dict(source="mC5a-desArg", inventory=["25IF:EI:poly:2"], chain="B", entity="2",
                                     receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "9WDI:LE:poly:ambiguous:0": dict(source="mC5a-desArg", inventory=["9WDI:EI:poly:2"], chain="B", entity="2",
                                     receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "9KWG:LE:unresolved:0": dict(source="C5A", name="C5a", inventory=["9KWG:EI:poly:4"], chain="F", entity="4",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    "8K3Z:LE:unresolved:0": dict(source="CXCL12", inventory=["8K3Z:EI:poly:4"], chain="D", entity="4",
                                 receptor=("A", "1"), role=_PEP, mode="Agonist", site=_EXT),
    # De novo exoframe modulators (GEMs): each binds the outside of the helices its name gives, so the
    # site is the lipid-facing surface. The two GPCRdb gives no function keep none.
    "9LLI:LE:poly:ambiguous:1": dict(source="GEM targeting TM5/6/7", inventory=["9LLI:EI:poly:4"], chain="Q",
                                     entity="4", receptor=("R", "1"), role="negative_allosteric_modulator",
                                     mode="NAM", site="lipid_facing_site"),
    "9LLI:LE:poly:ambiguous:2": dict(source="GEM targeting TM3/4/5", inventory=["9LLI:EI:poly:3"], chain="P",
                                     entity="3", receptor=("R", "1"), role=_AL, mode="Not specified",
                                     site="lipid_facing_site"),
    "9LLI:LE:poly:ambiguous:3": dict(source="GEM targeting TM1/2/4", inventory=["9LLI:EI:poly:2"], chain="O",
                                     entity="2", receptor=("R", "1"), role=_AL, mode="Not specified",
                                     site="lipid_facing_site"),
    "9LLJ:LE:poly:ambiguous:0": dict(source="Agonist-positive allosteric GEM targeting TM5/6/7",
                                     inventory=["9LLJ:EI:poly:8"], chain="Q", entity="8", receptor=("R", "1"),
                                     role="positive_allosteric_modulator", mode="Ago-PAM",
                                     site="lipid_facing_site"),
    "9LLJ:LE:poly:ambiguous:1": dict(source="GEM targeting TM3/4/5", inventory=["9LLJ:EI:poly:7"], chain="P",
                                     entity="7", receptor=("R", "1"), role=_AL, mode="Not specified",
                                     site="lipid_facing_site"),
    "9LLJ:LE:poly:ambiguous:2": dict(source="GEM targeting TM1/2/4", inventory=["9LLJ:EI:poly:6"], chain="O",
                                     entity="6", receptor=("R", "1"), role=_AL, mode="Not specified",
                                     site="lipid_facing_site"),
    # ZNRF3 in the LGR4-RSPO2-ZNRF3 complexes. GPCRdb lists it with no function; it is the E3 ligase
    # R-spondin bridges to LGR4, not a ligand, and was attached to the R-spondin chain. Shown as a
    # partner in contact with the receptor.
    "8XFP:LE:poly:4:0": dict(source="Zinc ring finger 3", name="ZNRF3", inventory=["8XFP:EI:poly:3"], chain="C",
                             entity="3", receptor=("A", "1"), role=_PARTNER, mode="Not specified", site=_EXT),
    "8XFS:LE:poly:4:1": dict(source="E3 ubiquitin-protein ligase ZNRF3", name="ZNRF3",
                             inventory=["8XFS:EI:poly:2"], chain="E", entity="2", receptor=("A", "1"),
                             role=_PARTNER, mode="Not specified", site=_EXT),
    "8XFT:LE:poly:4:0": dict(source="E3 ubiquitin-protein ligase ZNRF3", name="ZNRF3",
                             inventory=["8XFT:EI:poly:2"], chain="C", entity="2", receptor=("A", "1"),
                             role=_PARTNER, mode="Not specified", site=_EXT),
    "9KB8:LE:poly:3:0": dict(source="ZNRF3", inventory=["9KB8:EI:poly:1"], chain="B", entity="1",
                             receptor=("A", "2"), role=_PARTNER, mode="Not specified", site=_EXT),
    # Owner review of 2026-11-28. Peptide antagonists the source does not annotate (ADDED_OBSERVATIONS).
    # 9UWI holds two receptor-peptide pairs; atosiban chain C is the copy in receptor A, D is in B.
    "9UVT:LE:poly:4": dict(source="Icatibant", inventory=["9UVT:EI:poly:4"], chain="B", entity="4",
                           receptor=("A", "3"), role=_PEP, mode="Antagonist", site=_EXT),
    "9UVU:LE:poly:1": dict(source="Icatibant", inventory=["9UVU:EI:poly:1"], chain="B", entity="1",
                           receptor=("A", "2"), role=_PEP, mode="Antagonist", site=_EXT),
    "9UWI:LE:poly:2": dict(source="Atosiban", inventory=["9UWI:EI:poly:2"], chain="C", entity="2",
                           receptor=("A", "1"), role=_PEP, mode="Antagonist", site=_EXT),
    # Oxytocin receptor nanobody complexes (RCSB-only; owner review 2026-11-30): the nanobody is the
    # subject of the study and is shown as the ligand. Phase 2 had typed the chain as an antibody, so
    # no chain was found for it (9UTO Nb2B1 and 9UTP Nb2B11 are matched by the pipeline). Function
    # unknown: no role.
    "9UOT:LE:poly:unmatched:0": dict(source="nanobody Nb2G5", inventory=["9UOT:EI:poly:1"], chain="B",
                                     entity="1", receptor=("A", "2"), site=_EXT),
    "9UVQ:LE:poly:unmatched:0": dict(source="Nanobody Nb2H4", inventory=["9UVQ:EI:poly:2"], chain="B",
                                     entity="2", receptor=("A", "1"), site=_EXT),
    # Nanobody AT206 is fused to the receptor's N-terminus and deposited as chain B of the receptor's
    # entity, so no chain was found for it and 9EAJ took chain B for a second receptor copy.
    "9EAI:LE:poly:unmatched:1": dict(source="Nanobody AT206", inventory=["9EAI:EI:poly:1"], chains=["B"],
                                     receptor=("A", "1"), role="positive_allosteric_modulator", mode="PAM",
                                     site=_EXT),
    "9EAJ:LE:poly:unmatched:0": dict(source="Nanobody AT206", inventory=["9EAJ:EI:poly:1"], chains=["B"],
                                     receptor=("A", "1"), role="positive_allosteric_modulator", mode="PAM",
                                     site=_EXT),
    # GPR101 AA-14 (owner review, 2026-11-29): the main side pocket (R601, W441 7x39 and V37 of TM1;
    # ECL2 fills the orthosteric pocket) and the second pocket at ECL1 (R602, ADDED_OBSERVATIONS).
    # 8W8S is the receptor-focused refinement of the 8W8R complex map.
    **{f"{pid}:LE:np:U7D": dict(source="AA-14", inventory=[f"{pid}:EI:np:U7D:R:601:"], chain="R", residue="601",
                                receptor=("R", ent), role=_AL, mode="Allosteric agonist",
                                site="extracellular_allosteric_pocket")
       for pid, ent in (("8W8R", "3"), ("8W8S", "1"))},
    **{f"{pid}:LE:np:U7D:ecl1": dict(source="AA-14", name="AA-14 (ECL1 pocket)",
                                     inventory=[f"{pid}:EI:np:U7D:R:602:"], chain="R", residue="602",
                                     receptor=("R", ent), role=_AL, mode="Allosteric agonist",
                                     site="extracellular_allosteric_pocket")
       for pid, ent in (("8W8R", "3"), ("8W8S", "1"))},
}.items()}
CHAIN_LIGAND_STRUCTURES = frozenset(lid.split(":")[0] for lid in CHAIN_LIGANDS)


def unknown_function_component(candidate: dict) -> bool:
    """A deposited small molecule GPCRdb annotates with function "unknown" (the 7IN*/7IO*/7IP* A2A
    fragment screens, 5UNH compound 2, 9M0X agmatine). The pipeline gives it no role, so it was not
    drawn and the viewer said it was absent. It is drawn with its contacts and keeps no role."""
    return (candidate.get("ligand_role") == "unresolved" and candidate.get("binding_mode") == "unknown"
            and candidate.get("entity_form") == "nonpolymer_residue"
            and bool(candidate.get("entity_inventory_ids")))


_SUPPLEMENT = Path(__file__).resolve().parents[2] / "data/normalized/rcsb_supplement.json"
# Structures the PDB has released and GPCRdb not yet annotated (build_rcsb_supplement.py). Their
# ligands are the ones the entry itself names, with no function.
RCSB_ONLY_STRUCTURES = frozenset(
    s["pdb_id"] for s in (json.loads(_SUPPLEMENT.read_text(encoding="utf-8"))["structures"]
                          if _SUPPLEMENT.exists() else []) if s.get("receptor_entry"))


def unknown_function_chain(candidate: dict) -> bool:
    """A peptide or protein ligand chain of an RCSB-only structure: drawn with its contacts, like
    unknown_function_component, and given no role until it is reviewed."""
    return (candidate.get("pdb_id") in RCSB_ONLY_STRUCTURES and candidate.get("ligand_role") == "unresolved"
            and candidate.get("binding_mode") == "unknown" and candidate.get("entity_form") == "polymer_chain"
            and bool(candidate.get("entity_inventory_ids")))


def drawn_without_role(candidate: dict) -> bool:
    return unknown_function_component(candidate) or unknown_function_chain(candidate)


def chain_ligand_candidate(lid: str) -> dict:
    """The candidate values a CHAIN_LIGANDS entry lays over the pipeline's candidate."""
    e = CHAIN_LIGANDS[lid]
    out = {"entity_inventory_ids": list(e["inventory"]), "manual_review_status": "completed",
           "entity_form": ("nonpolymer_residue" if (e.get("residue") or e.get("residues") or e.get("copies"))
                           else "polymer_chain")}
    if e.get("role"):
        out["ligand_role"] = e["role"]
    if e.get("site"):
        out["binding_site_class"] = e["site"]
    return out


def apply(OB: list[dict], LC: dict[str, dict]) -> None:
    """Add the curator-confirmed observations and lay the candidate overrides, in place."""
    produced = {o["structure_ligand_id"] for o in OB}
    for added in ADDED_OBSERVATIONS:
        if added["structure_ligand_id"] in produced:
            raise SystemExit(f"{added['structure_ligand_id']} is produced by the pipeline now; "
                             "remove it from ADDED_OBSERVATIONS")
        lid = added["candidate"]["ligand_entity_id"]
        if lid in LC:
            raise SystemExit(f"{lid} is a pipeline candidate now; remove it from ADDED_OBSERVATIONS")
        LC[lid] = dict(added["candidate"])
        OB.append({"pdb_id": added["pdb_id"], "structure_ligand_id": added["structure_ligand_id"],
                   "ligand_entity_id": lid})
    for lid, values in CANDIDATE_OVERRIDES.items():
        if lid not in LC:
            raise SystemExit(f"{lid}: candidate override for a candidate the pipeline no longer has")
        LC[lid] = {**LC[lid], **values}
    for lid, e in CHAIN_LIGANDS.items():
        if lid not in LC:
            raise SystemExit(f"{lid}: CHAIN_LIGANDS entry for a candidate the pipeline no longer has")
        if lid in CANDIDATE_OVERRIDES:
            raise SystemExit(f"{lid} is curated in both CANDIDATE_OVERRIDES and CHAIN_LIGANDS")
        named = ((LC[lid].get("source_annotations") or {}).get("gpcrdb_ligand") or {}).get("name")
        if named != e["source"]:
            raise SystemExit(f"{lid}: GPCRdb now names it {named!r}, not {e['source']!r}; review the "
                             "CHAIN_LIGANDS entry")
        LC[lid] = {**LC[lid], **chain_ligand_candidate(lid)}
    check_fingerprints(LC)


def check_targets(tables: dict[str, dict], OB: list[dict], non_ligand: set[str]) -> None:
    """Every structure-level curation names its targets, and every target is an observation.
    Structures shown without ligands (non_ligand) are skipped: their observations are not shown."""
    present = {o["ligand_entity_id"] for o in OB}
    for name, table in tables.items():
        for pid in table:
            if pid in non_ligand:
                continue
            targets = STRUCTURE_CURATION_TARGETS.get(pid)
            if not targets:
                raise SystemExit(f"{name}[{pid}] has no entry in STRUCTURE_CURATION_TARGETS")
            missing = sorted(t for t in targets if t not in present)
            if missing:
                raise SystemExit(f"{name}[{pid}]: target observations missing {missing}; the source "
                                 "changed and the curation has to be reviewed")


def fingerprint(candidate: dict) -> dict:
    """The source annotation a curation of this candidate was reviewed against."""
    a = (candidate.get("source_annotations") or {}).get("gpcrdb_ligand") or {}
    return {"name": a.get("name"), "type": a.get("type"), "function": a.get("function"),
            "entity_inventory_ids": sorted(candidate.get("entity_inventory_ids") or [])}


def check_fingerprints(LC: dict[str, dict]) -> None:
    """Stop when the source annotation of a curated target is not the one it was reviewed against."""
    recorded = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))["targets"]
    targets = sorted({t for ts in STRUCTURE_CURATION_TARGETS.values() for t in ts})
    unrecorded = [t for t in targets if t not in recorded]
    if unrecorded:
        raise SystemExit(f"curation targets without a recorded fingerprint: {unrecorded}")
    drift = [t for t in targets if t in LC and fingerprint(LC[t]) != recorded[t]]
    if drift:
        raise SystemExit("source annotation changed for curated targets "
                         f"{drift}; review the curation and update {FINGERPRINTS.name}")


def structure_curation(table: dict[str, dict], pid: str, ligand_entity_id: str):
    """The structure-level curation for this observation, or None if it is not one of its targets."""
    entry = table.get(pid)
    if entry is None or ligand_entity_id not in STRUCTURE_CURATION_TARGETS.get(pid, ()):
        return None
    return entry
