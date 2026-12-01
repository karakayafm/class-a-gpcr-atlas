# Retinal isomers, measured from the coordinates

Prepared 2026-11-01 for release 0.2.0.

GPCRdb's November 2026 record names every retinal (component RET) "all-trans-retinal" and gives
an all-trans SMILES. Its August record had distinguished 11-cis (21 structures), all-trans (18) and
9-cis (2), and the contact map's ligand groups depend on the difference: 11-cis retinal is the
inverse agonist of dark-state opsins, all-trans the agonist of the photoactivated ones.

The isomer is a property of each deposited model, so `measure_retinal.py` reads it there. For
every RET observation it takes the RET copy on the receptor chain the observation uses and measures
the dihedral about the four polyene double bonds that can isomerise (C7=C8, C9=C10, C11=C12,
C13=C14). A bond is cis when its dihedral is below 90 degrees.

Checked against GPCRdb's August names: 35 of 41 agree. The six that do not:

| PDB | August name | measured | the entry |
|---|---|---|---|
| 6I9K | 11-cis | 9-cis | "Jumping Spider Rhodopsin-1 bound to 9-cis retinal" |
| 8A6C, 8A6D, 8A6E | 11-cis | all-trans | bovine rhodopsin 1, 10 and 100 ps after light activation (dihedrals -123 to -178, twisted trans) |
| 9EPR | 11-cis | all-trans | jumping spider rhodopsin-1 bound to Gi, the active state |
| 8IU2 | 11-cis | all-trans | human long-wave-sensitive opsin |

One RET observation (6CMO) is annotated but not in the coordinates and has no measurement.

## Output

- `config/retinal_isomers.json` - per ligand entity: the measured name, the RET copy used, the
  four dihedrals and GPCRdb's name. Phase 5 uses the measured name for the ligand unless a curated
  name exists (`MEASURED_LIGAND_NAMES` in `pipeline/phase5/build_payloads.py`).
- `isomers.csv` - the same, one row per observation, with GPCRdb's August name where the
  pre-refresh snapshot was available.

## Re-running

`pipeline/run_pipeline.py` runs it after Phase 3, so every refresh measures again:

```bash
python3 curation/retinal_isomers/measure_retinal.py
```
