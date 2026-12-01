#!/usr/bin/env python3
"""Phase 5A — web payload generation from the Phase 4 and enrichment freezes.

No science is recomputed. Payload values are copied from the two validated freezes (or existing
Phase 4 aggregates), and their manifests record the exact provenance.

    python3 pipeline/phase5/build_payloads.py
"""
from __future__ import annotations
import hashlib, json, statistics, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT/"pipeline"))
from common import curated_copies
from phase5 import observation_curation
from common.canonical import canonical_dumps, content_sha256   # noqa: E402
IN,P3,P4=ROOT/"data/intermediate",ROOT/"data/intermediate/phase3",ROOT/"data/intermediate/phase4"
ENRICH=ROOT/"data/freezes/enrichment-1.0.4"
AGG=ROOT/"data/aggregates"; WEB=ROOT/"data/web"
SCHEMA_VERSION="5.0.0"; DATA_VERSION="phase4-freeze-1.0.0+enrichment-1.0.4"
POLYMER={"extracellular_polymer_interface","tethered_ligand_interface"}
SUPERSEDED_PDB={"7XOX":"8IA7"}
CURATED_APO_STRUCTURES={"7VUY","7VUZ","7VV3","8IW1","8IW9",
  "7BW0","8XOH","8XOI","8XOJ","5WB1","8K4P"}
# 7F1Q, 7F1R and 7F1T were here until November 2026: their chemokine is fused to CCR5 and is shown
# as a tethered segment, like 7XBX and 8U1U (owner decision D2, 2026-11-02).
CURATED_APO_STRUCTURES.update({"7T9M","7T9N","7XW7"})
# RCSB-only structures the owner confirmed hold no ligand (2026-11-30).
CURATED_APO_STRUCTURES.update({"23CS","23CU","40BF","9UHU","9X74"})
# 8TLM was here until 2026-11-21: its mAb1 Fab is shown as GPCRdb's antagonist
# (observation_curation.CHAIN_LIGANDS).
# 8G94 chains F/G are CD69 antigen molecules, not pharmacological S1P1 ligands.
# Keep the receptor structure available, but do not expose the source's mistaken
# polymer-ligand/agonist annotation in filters, summaries, or the viewer.
CURATED_APO_STRUCTURES.add("8G94")
# Owner review of 2026-11-28: no ligand in the deposited coordinates (6CMO, 9KHH: the annotated
# retinal and norrin are not there; 9VPM, 9WEY: none annotated).
CURATED_APO_STRUCTURES.update({"6CMO","9KHH","9VPM","9WEY"})
CURATED_NON_LIGAND_STRUCTURES={"8G94"}
# Site-class review of 2026-09-30 (curation/site_class_review, curation/lipid_review). In each of
# these the only hetero group the source annotates as a ligand is not one: phosphatidylinositol
# (A1D5Q) in 8XXU, and detergent in the retinal pocket of six opsin structures that GPCRdb itself
# lists as apo. What they are is kept as a structure note (CURATED_STRUCTURE_NOTES).
# 8XXV and 9IYB were in this list until November 2026. Their coordinates hold indomethacin (IMN)
# and PGD2 (PG2) beside the phosphatidylinositol, so they are not apo. The 8XXV phosphatidylinositol,
# which GPCRdb lists as a PAM, is counted as one (owner decision D3, 2026-11-02); 9IYB's is not
# annotated by GPCRdb and stays a membrane lipid.
REVIEW_APO={"8XXU","4J4Q","4PXF","5TE3","5WKT","6NWE","4X1H"}
CURATED_APO_STRUCTURES.update(REVIEW_APO)
CURATED_NON_LIGAND_STRUCTURES.update(REVIEW_APO)
_BOG="Octyl beta-D-glucopyranoside (BOG), a detergent"
_BOG_TR="Oktil beta-D-glukopiranozit (BOG), bir deterjan"
def _opsin_note(comp_en, comp_tr, contacts):
    return {"en":f"GPCRdb lists this structure as apo. {comp_en}, sits in the retinal (orthosteric) pocket "
                 f"and contacts {contacts}. It is recorded here for information and is not counted as a ligand.",
            "tr":f"GPCRdb bu yapıyı apo olarak listeler. {comp_tr}, retinal (ortosterik) cebinde durur ve "
                 f"{contacts} pozisyonlarına temas eder. Bilgi olarak kaydedilmiştir; ligand sayılmaz."}
CURATED_STRUCTURE_NOTES={
  "8VVE":{"en":"The nor-binaltorphimine here is an inverse agonist bound to a receptor that is coupled to Gi. The primary publication reports exactly this: certain kappa-opioid inverse agonists act through receptor-G protein complexes, with an inactive-like orthosteric pocket (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). The label is the source's; review rule A flags it because the structure carries a transducer.",
          "tr":"Buradaki nor-binaltorfimin, Gi'ye bağlı bir reseptöre bağlanmış ters agonisttir. Birincil yayın tam olarak bunu bildirir: bazı kappa-opioid ters agonistleri, ortosterik cebi inaktif benzeri kalan reseptör-G proteini kompleksleri üzerinden etki eder (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). Etiket kaynağındır; yapı bir iletici taşıdığı için inceleme kuralı A onu işaretler."},
  "8VVF":{"en":"The JDTic here is an inverse agonist bound to a receptor that is coupled to Gi. The primary publication reports exactly this: certain kappa-opioid inverse agonists act through receptor-G protein complexes, with an inactive-like orthosteric pocket (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). The label is the source's; review rule A flags it because the structure carries a transducer.",
          "tr":"Buradaki JDTic, Gi'ye bağlı bir reseptöre bağlanmış ters agonisttir. Birincil yayın tam olarak bunu bildirir: bazı kappa-opioid ters agonistleri, ortosterik cebi inaktif benzeri kalan reseptör-G proteini kompleksleri üzerinden etki eder (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). Etiket kaynağındır; yapı bir iletici taşıdığı için inceleme kuralı A onu işaretler."},
  "8VVG":{"en":"The GB18 here is an inverse agonist bound to a receptor that is coupled to Gi. The primary publication reports exactly this: certain kappa-opioid inverse agonists act through receptor-G protein complexes, with an inactive-like orthosteric pocket (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). The label is the source's; review rule A flags it because the structure carries a transducer.",
          "tr":"Buradaki GB18, Gi'ye bağlı bir reseptöre bağlanmış ters agonisttir. Birincil yayın tam olarak bunu bildirir: bazı kappa-opioid ters agonistleri, ortosterik cebi inaktif benzeri kalan reseptör-G proteini kompleksleri üzerinden etki eder (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). Etiket kaynağındır; yapı bir iletici taşıdığı için inceleme kuralı A onu işaretler."},
  "9D61":{"en":"The JDTic here is an inverse agonist bound to a receptor that is coupled to Gi. The primary publication reports exactly this: certain kappa-opioid inverse agonists act through receptor-G protein complexes, with an inactive-like orthosteric pocket (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). The label is the source's; review rule A flags it because the structure carries a transducer.",
          "tr":"Buradaki JDTic, Gi'ye bağlı bir reseptöre bağlanmış ters agonisttir. Birincil yayın tam olarak bunu bildirir: bazı kappa-opioid ters agonistleri, ortosterik cebi inaktif benzeri kalan reseptör-G proteini kompleksleri üzerinden etki eder (Nat Chem Biol 2025, doi:10.1038/s41589-024-01812-0). Etiket kaynağındır; yapı bir iletici taşıdığı için inceleme kuralı A onu işaretler."},
  "9PPW":{"en":"The naltrindole here is an antagonist bound to a receptor coupled to Gi. The primary publication reports antagonist-engaged DOR-Gi complexes (Sci Adv 2026, doi:10.1126/sciadv.aeb6737). The label is the source's; review rule A flags it because the structure carries a transducer.",
          "tr":"Buradaki naltrindol, Gi'ye bağlı bir reseptöre bağlanmış antagonisttir. Birincil yayın antagonist bağlı DOR-Gi komplekslerini bildirir (Sci Adv 2026, doi:10.1126/sciadv.aeb6737). Etiket kaynağındır; yapı bir iletici taşıdığı için inceleme kuralı A onu işaretler."},
  "9PPX":{"en":"The naltrexone here is an antagonist bound to a receptor coupled to Gi. The primary publication reports antagonist-engaged DOR-Gi complexes (Sci Adv 2026, doi:10.1126/sciadv.aeb6737). The label is the source's; review rule A flags it because the structure carries a transducer.",
          "tr":"Buradaki naltrekson, Gi'ye bağlı bir reseptöre bağlanmış antagonisttir. Birincil yayın antagonist bağlı DOR-Gi komplekslerini bildirir (Sci Adv 2026, doi:10.1126/sciadv.aeb6737). Etiket kaynağındır; yapı bir iletici taşıdığı için inceleme kuralı A onu işaretler."},
  "9V81":{"en":"HEP-50768 is an inverse agonist of MRGPRX4 (Nat Chem Biol 2026, doi:10.1038/s41589-026-02195-0), here in a structure that also carries Gq. The label is the source's; review rule A flags it because the structure carries a transducer.",
          "tr":"HEP-50768, MRGPRX4'ün ters agonistidir (Nat Chem Biol 2026, doi:10.1038/s41589-026-02195-0); burada Gq da taşıyan bir yapıdadır. Etiket kaynağındır; yapı bir iletici taşıdığı için inceleme kuralı A onu işaretler."},
  "8U4P":{"en":"GPCRdb labels plerixafor (AMD3100) a partial agonist in this Gi-coupled structure; the primary publication calls it an antagonist (Nat Struct Mol Biol 2024, doi:10.1038/s41594-024-01397-1), and the atlas records it as an antagonist in 8ZPN. GPCRdb's label is kept; weak partial agonism of AMD3100 has been reported in some assays.",
          "tr":"GPCRdb, Gi'ye bağlı bu yapıda plerixafor'u (AMD3100) kısmi agonist olarak etiketler; birincil yayın onu antagonist olarak tanımlar (Nat Struct Mol Biol 2024, doi:10.1038/s41594-024-01397-1) ve atlas 8ZPN'de antagonist olarak kaydeder. GPCRdb etiketi korunur; AMD3100'ün bazı deneylerde zayıf kısmi agonist etkisi bildirilmiştir."},
  "9JFU":{"en":"GPR4 senses extracellular protons, so a small molecule is allosteric with respect to its activating signal. NE52-QQ57 binds what its authors call a unique allosteric site (Cell Res 2025, doi:10.1038/s41422-025-01092-w), in the upper 7TM pocket between TMs 1, 2, 3 and 7; it is recorded as an allosteric antagonist in the canonical 7TM pocket. The structural state is computed from the geometry and can read active where the authors describe an inactive receptor.",
          "tr":"GPR4 hücre dışı protonları algılar; bu yüzden bir küçük molekül, reseptörü aktive eden sinyale göre allosteriktir. NE52-QQ57, yazarlarının benzersiz bir allosterik bölge dediği yere (Cell Res 2025, doi:10.1038/s41422-025-01092-w), TM1, TM2, TM3 ve TM7 arasındaki üst 7TM cebine bağlanır; kanonik 7TM cebinde allosterik antagonist olarak kaydedilir. Yapısal durum geometriden hesaplanır ve yazarların inaktif dediği bir reseptörde aktif görünebilir."},
  "9LMP":{"en":"GPR4 senses extracellular protons, so a small molecule is allosteric with respect to its activating signal. NE52-QQ57 binds what its authors call a unique allosteric site (Cell Res 2025, doi:10.1038/s41422-025-01092-w), in the upper 7TM pocket between TMs 1, 2, 3 and 7; it is recorded as an allosteric antagonist in the canonical 7TM pocket. The structural state is computed from the geometry and can read active where the authors describe an inactive receptor.",
          "tr":"GPR4 hücre dışı protonları algılar; bu yüzden bir küçük molekül, reseptörü aktive eden sinyale göre allosteriktir. NE52-QQ57, yazarlarının benzersiz bir allosterik bölge dediği yere (Cell Res 2025, doi:10.1038/s41422-025-01092-w), TM1, TM2, TM3 ve TM7 arasındaki üst 7TM cebine bağlanır; kanonik 7TM cebinde allosterik antagonist olarak kaydedilir. Yapısal durum geometriden hesaplanır ve yazarların inaktif dediği bir reseptörde aktif görünebilir."},
  "9UAM":{"en":"The single LTC4 copy in this model contacts the intracellular half of TM3 and TM5 and ICL2 (3x44-3x56, 5x53-5x60) from outside the helical bundle, so it is recorded at a lipid-facing site. The entry has no primary publication yet.",
          "tr":"Bu modeldeki tek LTC4 kopyası, sarmal demetin dışından TM3 ve TM5'in hücre içi yarısına ve ICL2'ye (3x44-3x56, 5x53-5x60) temas eder; bu yüzden lipit yüzü bölgesinde kaydedilir. Girdinin henüz birincil yayını yoktur."},
  "9UAN":{"en":"The single LTD4 copy in this model contacts the intracellular half of TM3 and TM5 and ICL2 (3x48-3x56, 5x56-5x60) from outside the helical bundle, so it is recorded at a lipid-facing site. The entry has no primary publication yet.",
          "tr":"Bu modeldeki tek LTD4 kopyası, sarmal demetin dışından TM3 ve TM5'in hücre içi yarısına ve ICL2'ye (3x48-3x56, 5x56-5x60) temas eder; bu yüzden lipit yüzü bölgesinde kaydedilir. Girdinin henüz birincil yayını yoktur."},
  "9V0X":{"en":"KUT is the lipidation chain (octadecanedioyl-gamma-Glu-OEG-OEG) of the peptide agonist GUB08248, which is recorded as its own observation at the extracellular interface. KUT is kept as modelled but is not pooled as a separate small-molecule ligand.",
          "tr":"KUT, peptit agonist GUB08248'in lipitleme zinciridir (oktadekandioil-gama-Glu-OEG-OEG); peptidin kendisi hücre dışı arayüzde ayrı bir gözlem olarak kaydedilmiştir. KUT modellendiği gibi tutulur ama ayrı bir küçük molekül ligand olarak havuzlanmaz."},
  "9D3E":{"en":"The oxomorpholine antagonist here is allosteric with respect to CCL20, which binds a shallow site formed by the extracellular loops and N-terminus. It sits in the extracellular half of the 7TM bundle, between TMs 3, 4, 5, 6 and ECL2, the pocket small molecules occupy in other class A receptors, so it is recorded as an allosteric antagonist in the canonical 7TM pocket (Wasilko et al., Nat Commun 2024).",
          "tr":"Buradaki oksomorfolin antagonist, hücre dışı döngüler ve N-ucunun oluşturduğu sığ bir bölgeye bağlanan CCL20'ye göre allosteriktir. 7TM demetinin hücre dışı yarısında, TM3, TM4, TM5, TM6 ve ECL2 arasında, diğer Class A reseptörlerde küçük moleküllerin oturduğu cepte bulunur; bu yüzden kanonik 7TM cebinde allosterik antagonist olarak kaydedilir (Wasilko ve ark., Nat Commun 2024)."},
  "9D3G":{"en":"The oxomorpholine antagonist here is allosteric with respect to CCL20, which binds a shallow site formed by the extracellular loops and N-terminus. It sits in the extracellular half of the 7TM bundle, between TMs 3, 4, 5, 6 and ECL2, the pocket small molecules occupy in other class A receptors, so it is recorded as an allosteric antagonist in the canonical 7TM pocket (Wasilko et al., Nat Commun 2024).",
          "tr":"Buradaki oksomorfolin antagonist, hücre dışı döngüler ve N-ucunun oluşturduğu sığ bir bölgeye bağlanan CCL20'ye göre allosteriktir. 7TM demetinin hücre dışı yarısında, TM3, TM4, TM5, TM6 ve ECL2 arasında, diğer Class A reseptörlerde küçük moleküllerin oturduğu cepte bulunur; bu yüzden kanonik 7TM cebinde allosterik antagonist olarak kaydedilir (Wasilko ve ark., Nat Commun 2024)."},
  "8DCS":{"en":"GPCRdb's August 2026 record gave cyanopindolol as an antagonist; the atlas corrected it to partial agonist, and GPCRdb's November 2026 record gives the same label. 8DCS is cyanopindolol-bound turkey beta1 in complex "
               "with Gs, in its active state; the entry and GPCRdb describe cyanopindolol here as a partial agonist, "
               "and it is counted as one.",
          "tr":"GPCRdb'nin Ağustos 2026 kaydı siyanopindolol'ü antagonist olarak veriyordu; atlas bunu kısmi agonist olarak düzeltti ve GPCRdb'nin Kasım 2026 kaydı da aynı etiketi verir. 8DCS, siyanopindolol bağlı hindi beta1 reseptörünün Gs "
               "ile aktif kompleksidir; girdi ve GPCRdb siyanopindolol'ü burada kısmi agonist olarak tanımlar ve "
               "burada da öyle sayılır."},
  "7C61":{"en":"GPCRdb's August 2026 record gave ergotamine as an antagonist; the atlas corrected it to agonist, and GPCRdb's November 2026 record gives the same label. GPCRdb lists it as an agonist in 7C61, as the atlas does "
               "for the same compound at the same receptor in 4IAR.",
          "tr":"GPCRdb'nin Ağustos 2026 kaydı ergotamini antagonist olarak veriyordu; atlas bunu agonist olarak düzeltti ve GPCRdb'nin Kasım 2026 kaydı da aynı etiketi verir. GPCRdb 7C61'de onu agonist olarak listeler; atlas da aynı "
               "bileşiği aynı reseptörde 4IAR'da agonist sayar."},
  "9IJD":{"en":"GPCRdb's August 2026 record gave carazolol as an inverse agonist; the atlas corrected it to agonist, and GPCRdb's November 2026 record gives the same label. 9IJD is the carazolol-activated human beta3 "
               "receptor in its active, Gs-coupled state; the primary publication and GPCRdb describe carazolol "
               "as an agonist at beta3, and it is counted as one here.",
          "tr":"GPCRdb'nin Ağustos 2026 kaydı carazolol'ü ters agonist olarak veriyordu; atlas bunu agonist olarak düzeltti ve GPCRdb'nin Kasım 2026 kaydı da aynı etiketi verir. 9IJD, carazolol ile aktive edilmiş insan beta3 "
               "reseptörünün Gs'ye bağlı aktif yapısıdır; birincil yayın ve GPCRdb carazolol'ü beta3'te agonist "
               "olarak tanımlar ve burada da öyle sayılır."},
  "8XXU":{"en":"Apo. The only hetero group modelled, A1D5Q, is phosphatidylinositol, a membrane lipid; it is "
               "not counted as a ligand and is shown with the lipids.",
          "tr":"Apo. Modellenmiş tek hetero grup olan A1D5Q bir membran lipidi olan fosfatidilinositoldür; "
               "ligand sayılmaz ve lipidlerle birlikte gösterilir."},
  "9IYB":{"en":"PGD2 (PG2) is modelled in the deposited coordinates and is the ligand counted here. The "
               "phosphatidylinositol (A1D5Q) also modelled is a membrane lipid and is not counted as a ligand.",
          "tr":"PGD2 (PG2) kayıtlı koordinatlarda modellenmiştir ve burada sayılan liganddır. Ayrıca modellenmiş "
               "fosfatidilinositol (A1D5Q) bir membran lipididir ve ligand sayılmaz."},
  "4J4Q":_opsin_note(_BOG,_BOG_TR,"T3x33, Y6x51, M5x43, F5x47, K7x42, A3x32 and ECL2"),
  "4PXF":_opsin_note(_BOG,_BOG_TR,"E3x37, Y6x51, W6x48, A6x55, G3x36, M5x43, T3x33"),
  "5TE3":_opsin_note(_BOG,_BOG_TR,"A3x32, W6x48, Y6x51, T3x33, G3x36, M5x43, F5x47 and ECL2"),
  "5WKT":_opsin_note(_BOG,_BOG_TR,"T3x33, Y6x51, W6x48, M5x43, A6x52, G3x36 and ECL2"),
  "6NWE":_opsin_note(_BOG,_BOG_TR,"T3x33, G3x36, W6x48, M5x43, A6x52, Y6x51, E3x37"),
  "4X1H":_opsin_note("Nonyl beta-D-glucopyranoside (BNG), a detergent",
                     "Nonil beta-D-glukopiranozit (BNG), bir deterjan",
                     "G3x36, K7x42, Y6x51, E3x37, T3x33, W6x48, M5x43"),
  "6U1N":{"en":"The source annotates iperoxo (orthosteric agonist) and LY2119620 (positive allosteric "
               "modulator); only LY2119620 is modelled in the deposited coordinates.",
          "tr":"Kaynak iperoksonu (ortosterik agonist) ve LY2119620'yi (pozitif allosterik modülatör) anote "
               "eder; kayıtlı koordinatlarda yalnızca LY2119620 modellenmiştir."},
  "8TF5":{"en":"GPCRdb's August 2026 record gave oleic acid as an inverse agonist; the atlas corrected it to agonist, and GPCRdb's November 2026 record gives the same label. The entry is the \"pseudoapo form\" of GPR6: the "
               "authors add no ligand, and the primary publication reports a strong density in the orthosteric "
               "pocket \"corresponding to a lipid-like endogenous ligand\", modelled as oleic acid. GPCRdb gives "
               "Agonist, and the atlas records the same situation at GPR3 (8U8F, palmitic acid) as Agonist. The "
               "label is corrected to Agonist. The identity of the lipid is tentative - oleic acid is modelled at "
               "several sites in this entry and is not a characterised GPR6 agonist - so it should not be read as a "
               "pharmacological ligand in the ligand-chemistry and affinity panels; a separate role for lipids of "
               "uncertain identity and origin is pending for this entry and 8U8F.",
          "tr":"GPCRdb'nin Ağustos 2026 kaydı oleik asidi ters agonist olarak veriyordu; atlas bunu agonist olarak düzeltti ve GPCRdb'nin Kasım 2026 kaydı da aynı etiketi verir. Girdi, GPR6'nın \"pseudoapo\" formudur: yazarlar yapıya "
               "ligand eklememiştir ve birincil yayın ortosterik cepte \"lipit benzeri endojen bir liganda karşılık "
               "gelen\" güçlü bir yoğunluk bildirir; bu yoğunluk oleik asit olarak modellenmiştir. GPCRdb Agonist "
               "der; atlas da aynı durumu GPR3'te (8U8F, palmitik asit) Agonist olarak kaydeder. Etiket Agonist "
               "olarak düzeltildi. Lipidin kimliği geçicidir - oleik asit bu girdide birden çok bölgede modellenmiştir "
               "ve GPR6 üzerinde karakterize edilmiş bir agonist değildir - bu nedenle ligand kimyası ve afinite "
               "panellerinde farmakolojik ligand gibi okunmamalıdır; kimliği ve kaynağı belirsiz lipitler için ayrı bir rol "
               "değeri bu girdi ve 8U8F için birlikte beklemededir."},
  "6H7O":{"en":"GPCRdb's August 2026 record gave cyanopindolol as an agonist; the atlas refined it to partial agonist, and GPCRdb's November 2026 record gives the same label. GPCRdb gives Agonist (partial) here, as it does for the "
               "same compound at the same receptor in 8DCS; the label is refined to Agonist (partial). Both entries "
               "stay in the agonist group, so no group changes.",
          "tr":"GPCRdb'nin Ağustos 2026 kaydı siyanopindolol'ü agonist olarak veriyordu; atlas bunu kısmi agonist olarak inceltti ve GPCRdb'nin Kasım 2026 kaydı da aynı etiketi verir. GPCRdb burada Agonist (kısmi) der; aynı bileşik aynı "
               "reseptörde 8DCS'te de öyledir. Etiket Agonist (kısmi) olarak inceltildi. Her iki girdi de agonist "
               "grubunda kaldığı için gruplar değişmez."},
  "7PP1":{"en":"GPCRdb's August 2026 record gave selatogrel as an antagonist; the atlas corrected it to inverse agonist, and GPCRdb's November 2026 record gives the same label. The entry is titled \"in complex with the inverse agonist "
               "selatogrel\", the primary publication says selatogrel stabilises the inactive, basal state of the "
               "receptor, and GPCRdb gives Inverse agonist; the label is corrected. Both labels are blockers, so the "
               "combined group is unchanged. The structural state recorded here is computed from the geometry and "
               "reads active, while the authors describe an inactive basal state; the computed value is kept and the "
               "difference noted.",
          "tr":"GPCRdb'nin Ağustos 2026 kaydı selatogreli antagonist olarak veriyordu; atlas bunu ters agonist olarak düzeltti ve GPCRdb'nin Kasım 2026 kaydı da aynı etiketi verir. Girdinin başlığı \"ters agonist selatogrel ile kompleks\" "
               "der, birincil yayın selatogrelin reseptörün inaktif bazal durumunu stabilize ettiğini söyler ve "
               "GPCRdb Ters agonist verir; etiket düzeltildi. İki etiket de blokerdir, bu yüzden birleşik grup "
               "değişmez. Buradaki yapısal durum geometriden hesaplanır ve aktif okunur; yazarlar ise inaktif bazal "
               "durumdan söz eder. Hesaplanan değer korunmuş, fark not edilmiştir."},
}
# Audit of 2026-11-02 (owner decisions D1-D3). D1: structures whose title names a ligand that is
# not modelled; apo status is coordinate-based, and the note says what the title and the source say.
def _not_modelled(lig_en, lig_tr, src_en, src_tr):
    return {"en":f"Apo by coordinates: the title names {lig_en}, which is not modelled in the deposited "
                 f"coordinates. {src_en}",
            "tr":f"Koordinata göre apo: başlık {lig_tr} adını verir, ancak bu ligand kayıtlı koordinatlarda "
                 f"modellenmemiştir. {src_tr}"}
_SRC_APO=("The source lists the structure as apo.","Kaynak yapıyı apo olarak listeler.")
_SRC_NONE=("The source lists no ligand for it.","Kaynak bu yapı için ligand listelemez.")
def _src_lig(name, fn_en, fn_tr):
    return (f"The source lists {name} as {fn_en}; it is shown as annotated, not observed.",
            f"Kaynak {name} adını {fn_tr} olarak listeler; anote edilmiş ama gözlenmemiş olarak gösterilir.")
def _tether(chem, lo, hi):
    return {"en":f"{chem} is fused to the receptor N-terminus in one polymer chain; its residues {lo} to {hi} "
                 "are shown as a tethered segment, as in 7XBX and 8U1U.",
            "tr":f"{chem}, reseptörün N-ucuna tek bir polimer zincirinde kaynaştırılmıştır; {lo}-{hi} kalıntıları "
                 "7XBX ve 8U1U'daki gibi bağlı (tethered) segment olarak gösterilir."}
CURATED_STRUCTURE_NOTES.update({
  "7BW0":_not_modelled("the synthetic agonist 23H","sentetik agonist 23H",*_src_lig("23H","an agonist","agonist")),
  "7VUY":_not_modelled("PAMP-12","PAMP-12",*_src_lig("CHEMBL5665416","an agonist","agonist")),
  "7VUZ":_not_modelled("PAMP-12","PAMP-12",*_src_lig("CHEMBL5665416","an agonist","agonist")),
  "7VV3":_not_modelled("linear cortistatin-14","doğrusal kortistatin-14",*_SRC_APO),
  "8IW1":_not_modelled("PEA (2-phenylethylamine)","PEA (2-feniletilamin)",*_SRC_NONE),
  "8IW9":_not_modelled("cadaverine (CAD)","kadaverin (CAD)",*_src_lig("cadaverine","an agonist","agonist")),
  "8XOH":_not_modelled("E2 (estradiol)","E2 (estradiol)",*_SRC_APO),
  "8XOI":_not_modelled("fulvestrant","fulvestrant",*_SRC_APO),
  "8XOJ":_not_modelled("G-1","G-1",*_SRC_APO),
  "7F1Q":_tether("CCL3 (MIP-1α)",1,69),
  "7F1R":_tether("CCL5 (RANTES)",1,68),
  "7F1T":_tether("CCL3 (MIP-1α)",-95,-27),
  "8G94":{"en":"CD69 (chains F and G) is the membrane protein that binds and regulates S1P1 in this complex. "
               "The source lists it as an allosteric agonist; it is not counted as a pharmacological ligand.",
          "tr":"CD69 (F ve G zincirleri) bu komplekste S1P1'e bağlanan ve onu düzenleyen membran proteinidir. "
               "Kaynak onu allosterik agonist olarak listeler; farmakolojik ligand sayılmaz."},
  "6MEO":{"en":"The source also lists CD4 as an antagonist. CD4 is the HIV-1 receptor that gp160 binds in this "
               "complex, not a ligand of CCR5, and it is not counted.",
          "tr":"Kaynak CD4'ü de antagonist olarak listeler. CD4, bu komplekste gp160'ın bağlandığı HIV-1 "
               "reseptörüdür; CCR5'in ligandı değildir ve sayılmaz."},
  "6MET":{"en":"The source also lists CD4. CD4 is the HIV-1 receptor that gp160 binds in this complex, not a "
               "ligand of CCR5, and it is not counted.",
          "tr":"Kaynak CD4'ü de listeler. CD4, bu komplekste gp160'ın bağlandığı HIV-1 reseptörüdür; CCR5'in "
               "ligandı değildir ve sayılmaz."},
  "8QJ2":{"en":"GPCRdb's August 2026 record labelled this structure apo; its November 2026 record lists pN162 "
               "as an agonist, and that label is shown.",
          "tr":"GPCRdb'nin Ağustos 2026 kaydı bu yapıyı apo olarak etiketliyordu; Kasım 2026 kaydı pN162'yi "
               "agonist olarak listeler ve gösterilen etiket budur."},
  "8TH3":{"en":"GPCRdb listed the AT118-H nanobody as an antagonist in August 2026 and lists no ligand for this "
               "entry in November 2026. The deposited nanobody is shown; its function is not specified.",
          "tr":"GPCRdb, AT118-H nanokorunu Ağustos 2026'da antagonist olarak listeliyordu; Kasım 2026'da bu girdi "
               "için ligand listelemez. Kayıtlı nanokor gösterilir; işlevi belirtilmez."},
  "7UTZ":{"en":"GPCRdb lists the lipid Z41 as DPPC, a positive allosteric modulator; the deposited component is "
               "1,2-dipalmitoylglycerol, not a phosphatidylcholine. Its role follows the source.",
          "tr":"GPCRdb Z41 lipidini pozitif allosterik modülatör DPPC olarak listeler; kayıtlı bileşen bir "
               "fosfatidilkolin değil, 1,2-dipalmitoilgliseroldür. Rolü kaynağı izler."},
  "8XXV":{"en":"Indomethacin (IMN) is modelled in the orthosteric pocket. The phosphatidylinositol beside it "
               "(A1D5Q) is listed by the source as a positive allosteric modulator and is counted as one, "
               "following the source; the lipid review of 2026-09-30 had treated it as a membrane lipid.",
          "tr":"İndometazin (IMN) ortosterik cepte modellenmiştir. Yanındaki fosfatidilinositol (A1D5Q) kaynakta "
               "pozitif allosterik modülatör olarak listelenir ve kaynağa uyularak öyle sayılır; 2026-09-30 lipit "
               "incelemesi onu membran lipidi saymıştı."},
})
for _p in ("8U4Q","8U4R","8U4S","8U4T"):
    CURATED_STRUCTURE_NOTES[_p]={
      "en":"GPCRdb's August 2026 record gave REGN7663 as an agonist; its November 2026 record gives inverse "
           "agonist, and that label is shown.",
      "tr":"GPCRdb'nin Ağustos 2026 kaydı REGN7663'ü agonist olarak veriyordu; Kasım 2026 kaydı ters agonist "
           "verir ve gösterilen etiket budur."}
# AT2 compounds 1 and 2 (5UNF/5UNG/5UNH). The source's Antagonist label is kept - it is not contradicted -
# but the authors give no functional label, so the reason rule A flags these is recorded as a note.
_AT2_NOTE={"en":"The authors describe this compound only as a ligand, with no functional label. The receptor is "
                "captured in an active-like conformation, but helix VIII prevents the recruitment of G proteins or "
                "beta-arrestins, \"in agreement with the lack of signalling responses in standard cellular assays\". "
                "The source's Antagonist label is kept - nothing contradicts it - and this note records why the entry "
                "is flagged as an active structure carrying a blocker label.",
           "tr":"Yazarlar bu bileşiği yalnızca ligand olarak tanımlar, işlevsel bir etiket vermez. Reseptör aktif "
                "benzeri bir konformasyonda yakalanmıştır, ancak heliks VIII G proteinlerinin veya beta-arrestinlerin "
                "alımını engeller; bu da \"standart hücresel deneylerde sinyal yanıtının bulunmamasıyla uyumludur\". "
                "Kaynağın Antagonist etiketi korunmuştur - onu çürüten bir şey yoktur - ve bu not, girdinin neden "
                "bloker etiketi taşıyan aktif bir yapı olarak işaretlendiğini kaydeder."}
for _at2 in ("5UNF","5UNG","5UNH"):
    CURATED_STRUCTURE_NOTES[_at2]=_AT2_NOTE
# 8WRZ: GPCRdb lists V2Rpp as an agonist. It is in the coordinates (chain V), bound to beta-arrestin 1
# and not to the receptor, so it has no receptor contacts to show (owner review, 2026-11-21).
CURATED_STRUCTURE_NOTES["8WRZ"]={
  "en":"V2Rpp, the phosphorylated C-terminal tail of the vasopressin V2 receptor (chain V), is modelled bound "
       "to beta-arrestin 1, not to this receptor. The source lists it as an agonist; it has no receptor "
       "contacts, so it is not drawn as a ligand.",
  "tr":"Vazopresin V2 reseptörünün fosforlanmış C-ucu kuyruğu V2Rpp (V zinciri) bu reseptöre değil, "
       "beta-arrestin 1'e bağlı modellenmiştir. Kaynak onu agonist olarak listeler; reseptörle teması "
       "olmadığı için ligand olarak çizilmez.",
  # Shown as a plain note, not a curation note (owner, 2026-11-21).
  "label":"note"}
# Role and binding mode per ligand entity, where the source's orthosteric label does not describe
# the site the ligand is in. CURATED_STRUCTURE_LIGANDS cannot do this: it applies to every
# observation of a structure, and 5TZY carries two ligands with different roles.
_ALLO="pharmacological_allosteric_ligand"; _BITOPIC="pharmacological_bitopic_ligand"
CURATED_LIGAND_ROLES={
  # The AT118-L nanobody of 8TH4, shown like the AT118-H nanobody of 8TH3; GPCRdb gives Antagonist
  # (owner decision D3, 2026-11-02).
  "8TH4:LE:poly:unmatched:1":("pharmacological_allosteric_ligand","Antagonist"),
  "8HNN:LE:np:43I":(_ALLO,None), "5O9H:LE:np:9P2":(_ALLO,None), "9K1C:LE:np:HXA":(_ALLO,None),
  "8TB7:LE:np:ZOB":(_ALLO,None), "8IKG:LE:np:Q2B":(_ALLO,None), "8IKH:LE:np:Q2L":(_ALLO,None),
  "8W8R:LE:np:U7D":(_ALLO,None), "8W8S:LE:np:U7D":(_ALLO,None),
  "5TZY:LE:np:MK6":(_BITOPIC,None), "8EJC:LE:np:2YB":(_BITOPIC,None), "8EJK:LE:np:2YB":(_BITOPIC,None),
  # GPCRdb gives LY2119620 as PAM; the agonist label came from the unmodelled iperoxo.
  "6U1N:LE:np:2CU":("positive_allosteric_modulator","PAM"),
  # CCR6 OXM2 and its analogue: allosteric with respect to CCL20, which binds a shallow ECL and
  # N-terminal site; they sit in the 7TM small-molecule pocket (Wasilko et al., Nat Commun 2024,
  # doi:10.1038/s41467-024-52045-7). GPCRdb gives Allosteric antagonist since November 2026.
  # The site class stays canonical_7tm_pocket (CURATED_SITE_CLASSES): it records where they bind.
  # Antagonists the site-class screen places below the bundle, at the G-protein site (reviewed
  # 2026-11-01): 24-29 A from the pocket centre with no family-core contact, as 8TB7.
  "11TK:LE:np:A1DAN":(_ALLO,None), "11TL:LE:np:A1DAM":(_ALLO,None), "9YFU:LE:np:A1CWB":(_ALLO,None),
  # Ca2+ in the melanocortin receptors: the cofactor of peptide binding, which GPCRdb labels Cofactor,
  # PAM or Agonist from one structure to the next (OD-08 review, 2026-11-01).
  "7AUE:LE:np:CA":("cofactor","Cofactor"),  "7F53:LE:np:CA":("cofactor","Cofactor"),  "7F4D:LE:np:CA":("cofactor","Cofactor"),
  "7F4F:LE:np:CA":("cofactor","Cofactor"),  "7F4H:LE:np:CA":("cofactor","Cofactor"),  "7F4I:LE:np:CA":("cofactor","Cofactor"),
  "8GY7:LE:np:CA":("cofactor","Cofactor"),  "8INR:LE:np:CA":("cofactor","Cofactor"),  "8IOC:LE:np:CA":("cofactor","Cofactor"),
  "8KIG:LE:np:CA":("cofactor","Cofactor"),  "8W8X:LE:np:CA":("cofactor","Cofactor"),
  # GPR4 senses protons; NE52-QQ57 binds a site its authors call allosteric (Cell Res 2025,
  # doi:10.1038/s41422-025-01092-w), in the upper 7TM pocket (TM1, TM2, TM3, TM7). Reviewed 2026-11-01.
  "9JFU:LE:np:A1L1E":(_ALLO,"Allosteric antagonist"), "9LMP:LE:np:A1L1E":(_ALLO,"Allosteric antagonist"),
  "9D3E:LE:np:A1A1W":(_ALLO,"Allosteric antagonist"),
  "9D3G:LE:np:A1A2A":(_ALLO,"Allosteric antagonist"),
  # 9IJD is carazolol-activated beta3 in its active, Gs-coupled state; the primary publication
  # (ChemPlusChem 2024, doi:10.1002/cplu.202400288) and GPCRdb give carazolol as an agonist there.
  # See curation/ligand_label_review.
  "9IJD:LE:np:CAU":("pharmacological_orthosteric_ligand","Agonist"),
  # 8DCS: cyanopindolol-bound beta1 with Gs, active; entry keywords and GPCRdb: partial agonist.
  "8DCS:LE:np:P32":("pharmacological_orthosteric_ligand","Agonist (partial)"),
  # 7C61: GPCRdb lists ergotamine as an agonist, as the atlas does for the same pair in 4IAR.
  "7C61:LE:np:ERM":("pharmacological_orthosteric_ligand","Agonist"),
  # 8TF5: the "pseudoapo form" of GPR6. The authors add no ligand and report a strong orthosteric
  # density "corresponding to a lipid-like endogenous ligand", modelled as oleic acid. GPCRdb: Agonist,
  # as the atlas already records for the same situation at GPR3 (8U8F, palmitic acid). The role stays
  # the orthosteric one pending a role for lipids of uncertain identity and origin, to be given to this
  # entry and 8U8F together; the sources do not separate a co-purified lipid from a crystallisation one.
  "8TF5:LE:np:OLA":("pharmacological_orthosteric_ligand","Agonist"),
  # 6H7O: active turkey beta1 with cyanopindolol; GPCRdb gives Agonist (partial), as for 8DCS above.
  "6H7O:LE:np:P32":("pharmacological_orthosteric_ligand","Agonist (partial)"),
  # 7PP1: entry titled "in complex with the inverse agonist selatogrel"; the primary publication says
  # selatogrel stabilises the inactive, basal state. GPCRdb also gives Inverse agonist.
  "7PP1:LE:np:7Y5":("pharmacological_orthosteric_ligand","Inverse agonist"),
}
# Retinal isomers measured from the coordinates; GPCRdb has named every RET all-trans since
# November 2026. A curated name still takes precedence.
_RET=ROOT/"config/retinal_isomers.json"
MEASURED_LIGAND_NAMES={k:v["name"] for k,v in
    (json.loads(_RET.read_text(encoding="utf-8"))["ligands"].items() if _RET.exists() else [])}
# GPCRdb names the GPR52 agonist with its citation, "derivative 17 [Nakahata et al., 2018]"; the
# atlas shows the compound name only (owner review, 2026-11-29).
MEASURED_LIGAND_NAMES.update({lid:"derivative 17" for lid in ("6LI0:LE:np:EN6","8HMP:LE:np:EN6",
                                                              "9IJR:LE:np:EN6")})
CURATED_OBSERVED_LIGANDS={"9D3E:LE:np:A1A1W","9D3E:LE:np:EBX",
  "9D3G:LE:np:A1A2A","9D3G:LE:np:EBX",
  "6MET:LE:poly:ambiguous:1","7FIG:LE:poly:ambiguous:0","7FIG:LE:poly:ambiguous:1",
  "7FIH:LE:poly:ambiguous:0","7FIH:LE:poly:ambiguous:1",
  "7FII:LE:poly:ambiguous:0","7FII:LE:poly:ambiguous:1",
  "7T9I:LE:poly:ambiguous:0","7T9I:LE:poly:ambiguous:1",
  "7XW5:LE:poly:ambiguous:0","7XW5:LE:poly:ambiguous:1",
  "8I2G:LE:poly:ambiguous:0","8I2G:LE:poly:ambiguous:1","7UTZ:LE:np:Z41",
  "8TH4:LE:poly:unmatched:1"}
CURATED_STRUCTURE_LIGANDS={
  "7XBX":{"ligand_name":"CX3CL1-like N-terminal fusion segment",
           "ligand_role":"tethered_ligand","entity_form":"tethered_ligand",
           "biological_type":"peptide","binding_mode":"Not specified",
           "binding_site_class":"tethered_ligand_interface"},
  "8U1U":{"ligand_name":"CCL1–CCR8 N-terminal fusion segment",
           "ligand_role":"tethered_ligand","entity_form":"tethered_ligand",
           "biological_type":"peptide","binding_mode":"Not specified",
           "binding_site_class":"tethered_ligand_interface"},
  "7F1Q":{"ligand_name":"CCL3 (MIP-1α)–CCR5 N-terminal fusion segment",
           "ligand_role":"tethered_ligand","entity_form":"tethered_ligand",
           "biological_type":"peptide","binding_mode":"Not specified",
           "binding_site_class":"tethered_ligand_interface"},
  "7F1R":{"ligand_name":"CCL5 (RANTES)–CCR5 N-terminal fusion segment",
           "ligand_role":"tethered_ligand","entity_form":"tethered_ligand",
           "biological_type":"peptide","binding_mode":"Not specified",
           "binding_site_class":"tethered_ligand_interface"},
  "7F1T":{"ligand_name":"CCL3 (MIP-1α)–CCR5 N-terminal fusion segment",
           "ligand_role":"tethered_ligand","entity_form":"tethered_ligand",
           "biological_type":"peptide","binding_mode":"Not specified",
           "binding_site_class":"tethered_ligand_interface"},
  "8K2X":{"ligand_name":"C-X-C motif chemokine 10","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "6MEO":{"ligand_name":"Envelope glycoprotein gp160","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8U4Q":{"ligand_name":"REGN7663 Fab","ligand_role":"pharmacological_allosteric_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8U4R":{"ligand_name":"REGN7663 Fab","ligand_role":"pharmacological_allosteric_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8U4S":{"ligand_name":"REGN7663 Fab","ligand_role":"pharmacological_allosteric_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8U4T":{"ligand_name":"REGN7663 Fab","ligand_role":"pharmacological_allosteric_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "5WB2":{"ligand_name":"CX3CL1","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8K4O":{"ligand_name":"Growth-regulated alpha protein","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "4J4Q":{"ligand_name":"B-Octylglucoside","entity_form":"nonpolymer_residue",
           "binding_site_class":"canonical_7tm_pocket","ligand_components":["BOG"]},
  "4PXF":{"ligand_name":"B-Octylglucoside","entity_form":"nonpolymer_residue",
           "binding_site_class":"canonical_7tm_pocket","ligand_components":["BOG"]},
  "4X1H":{"ligand_name":"B-Nonylglucoside","entity_form":"nonpolymer_residue",
           "binding_site_class":"canonical_7tm_pocket","ligand_components":["BNG"]},
  "5TE3":{"ligand_name":"B-Octylglucoside","entity_form":"nonpolymer_residue",
           "binding_site_class":"canonical_7tm_pocket","ligand_components":["BOG"]},
  "5WKT":{"ligand_name":"B-Octylglucoside","entity_form":"nonpolymer_residue",
           "binding_site_class":"canonical_7tm_pocket","ligand_components":["BOG"]},
  "6NWE":{"ligand_name":"B-Octylglucoside","entity_form":"nonpolymer_residue",
           "binding_site_class":"canonical_7tm_pocket","ligand_components":["BOG"]},
  "6PEL":{"ligand_name":"Citronellol","entity_form":"nonpolymer_residue",
           "ligand_components":["ODM"]},
  "6PGS":{"ligand_name":"Geraniol","entity_form":"nonpolymer_residue",
           "ligand_components":["64Z"]},
  "6PH7":{"ligand_name":"Nerol","entity_form":"nonpolymer_residue",
           "ligand_components":["NZZ"]},
  "7F6G":{"ligand_name":"SAR1-AngII","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "7X1T":{"ligand_name":"taltirelin","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "7XJL":{"ligand_name":"spexin","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8HCQ":{"ligand_name":"Endothelin-1","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8HCX":{"ligand_name":"Endothelin-1","ligand_role":"endogenous_polymer_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8QJ2":{"ligand_name":"pN162","ligand_role":"pharmacological_co_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_polymer_interface"},
  "8TH4":{"ligand_name":"LSN","ligand_role":"pharmacological_orthosteric_ligand",
           "entity_form":"nonpolymer_residue","binding_site_class":"canonical_7tm_pocket"},
  "8TH3":{"ligand_name":"AT118-H Nanobody","ligand_role":"pharmacological_allosteric_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_allosteric_pocket"},
  "8QOT":{"ligand_name":"Nanobody-E","ligand_role":"pharmacological_allosteric_ligand",
           "entity_form":"polymer_chain","binding_site_class":"extracellular_allosteric_pocket"},
  "8E0G":{"ligand_name":"BU72 covalent adduct","ligand_role":"pharmacological_covalent_ligand",
           "entity_form":"covalent_adduct","binding_site_class":"covalent_core_site"},
  "8YNT":{"ligand_name":"CHEMBL242004","ligand_role":"pharmacological_orthosteric_ligand",
           "entity_form":"nonpolymer_residue","binding_site_class":"canonical_7tm_pocket"},
  "8YN7":{"ligand_name":"immethridine","ligand_role":"pharmacological_orthosteric_ligand",
           "entity_form":"nonpolymer_residue","biological_type":"small_molecule",
           "binding_mode":"Agonist","ligand_components":["A1LY2"],
           "binding_site_class":"canonical_7tm_pocket"},
  "7B6W":{"ligand_name":"(+)-cyclazosin","ligand_role":"pharmacological_orthosteric_ligand",
           "entity_form":"nonpolymer_residue","biological_type":"small_molecule",
           "binding_mode":"Inverse agonist","ligand_components":["T0B"],
           "binding_site_class":"canonical_7tm_pocket"},
  "8IRU":{"ligand_name":"rotigotine","ligand_role":"pharmacological_orthosteric_ligand",
           "entity_form":"nonpolymer_residue","biological_type":"small_molecule",
           "binding_mode":"Agonist","ligand_components":["R5F"],
           "binding_site_class":"canonical_7tm_pocket"},
}
CURATED_SITE_CLASSES={
  "8TH4:LE:poly:unmatched:1":"extracellular_allosteric_pocket",
  # RCSB-only structures, owner review 2026-11-30: the 9Q0F allosteric modulator sits on the
  # lipid-facing surface (TRV023 in the orthosteric pocket keeps the peptide class); in 9U7L the
  # agonist 9GF is in the orthosteric pocket and A1EOL at the extracellular entrance.
  "9Q0F:LE:np:A1CNF":"lipid_facing_site",
  "9U7L:LE:np:9GF":"canonical_7tm_pocket", "9U7L:LE:np:A1EOL":"extracellular_allosteric_pocket",
  # Owner review, 2026-11-30: the azomorphines in the orthosteric pocket; the D1 UNC compounds at the
  # upper TM1/TM2/TM7 vestibule; AB13-46A bitopic; BI-6229 (CID16020046) orthosteric. 21LT calcium
  # stays unresolved, as in the other MC4R structures.
  "9YH3:LE:np:A1BK1":"canonical_7tm_pocket", "9YH4:LE:np:A1BK1":"canonical_7tm_pocket",
  "9WG0:LE:np:A1EWL":"extracellular_allosteric_pocket", "9WG6:LE:np:A1EWF":"extracellular_allosteric_pocket",
  "31BG:LE:np:A1J83":"bitopic_or_multi_region_site", "9TC9:LE:np:A1JU1":"canonical_7tm_pocket",
  # The other RCSB-only small molecules, placed by their contacts against ligands of known site in the
  # same receptor (Jaccard 0.74-1.00) and confirmed by the owner, 2026-11-30; 10JB PSB-16671 and the
  # D1 BMS-A1 copies (TM1/TM7/H8) on the lipid-facing surface by the owner's review.
  "10JA:LE:np:A1C5N":"canonical_7tm_pocket",
  "10JB:LE:np:A1C5N":"canonical_7tm_pocket",
  "10JB:LE:np:A1C5O":"lipid_facing_site",
  "21TY:LE:np:A1LYD":"canonical_7tm_pocket",
  "22TA:LE:np:A1EEO":"canonical_7tm_pocket",
  "22WP:LE:np:91Q":"canonical_7tm_pocket",
  "22WR:LE:np:A1EXY":"canonical_7tm_pocket",
  "22WT:LE:np:A1EXY":"canonical_7tm_pocket",
  "23CV:LE:np:3T5":"canonical_7tm_pocket",
  "23CW:LE:np:3T5":"canonical_7tm_pocket",
  "23CX:LE:np:A1E43":"canonical_7tm_pocket",
  "23CY:LE:np:A1E43":"canonical_7tm_pocket",
  "32FD:LE:np:7RU":"canonical_7tm_pocket",
  "9PT4:LE:np:A1CKT":"canonical_7tm_pocket",
  "9Q3L:LE:np:A1CNS":"lipid_facing_site",
  "9Q3L:LE:np:P0G":"canonical_7tm_pocket",
  "9RX1:LE:np:P32":"canonical_7tm_pocket",
  "9T7P:LE:np:A1JUA":"canonical_7tm_pocket",
  "9T7Q:LE:np:A1JUB":"canonical_7tm_pocket",
  "9T88:LE:np:A1JUH":"canonical_7tm_pocket",
  "9T8C:LE:np:7RU":"canonical_7tm_pocket",
  "9T8D:LE:np:A1JUJ":"canonical_7tm_pocket",
  "9U5E:LE:np:A1EN9":"canonical_7tm_pocket",
  "9U5F:LE:np:A1EN9":"canonical_7tm_pocket",
  "9UHX:LE:np:ZMA":"canonical_7tm_pocket",
  "9UI3:LE:np:ADN":"canonical_7tm_pocket",
  "9UIM:LE:np:7DY":"canonical_7tm_pocket",
  "9UIP:LE:np:GBQ":"canonical_7tm_pocket",
  "9UPY:LE:np:A1L9K":"canonical_7tm_pocket",
  "9URL:LE:np:A1EP3":"canonical_7tm_pocket",
  "9V6T:LE:np:A1L93":"canonical_7tm_pocket",
  "9VZ2:LE:np:A1EUB":"canonical_7tm_pocket",
  "9VZ3:LE:np:A1EUA":"canonical_7tm_pocket",
  "9W40:LE:np:A1EUU":"canonical_7tm_pocket",
  "9W41:LE:np:A1EUU":"canonical_7tm_pocket",
  "9WEU:LE:np:A1EV3":"lipid_facing_site",
  "9WEU:LE:np:G4C":"intracellular_allosteric_pocket",
  "9WEU:LE:np:SK0":"canonical_7tm_pocket",
  "9WG0:LE:np:A1EV3":"lipid_facing_site",
  "9WG0:LE:np:G4C":"intracellular_allosteric_pocket",
  "9WG0:LE:np:SK0":"canonical_7tm_pocket",
  "9WG6:LE:np:A1EV3":"lipid_facing_site",
  "9WG6:LE:np:G4C":"intracellular_allosteric_pocket",
  "9WG6:LE:np:LDP":"canonical_7tm_pocket",
  "9WND:LE:np:91Q":"canonical_7tm_pocket",
  "9WNF:LE:np:A1EXY":"canonical_7tm_pocket",
  "9WNG:LE:np:A1EXY":"canonical_7tm_pocket",
  "9WPQ:LE:np:7LD":"canonical_7tm_pocket",
  "9WPX:LE:np:A1EYI":"canonical_7tm_pocket",
  "9WQ5:LE:np:A1EYD":"canonical_7tm_pocket",
  "9WQ6:LE:np:A1EYE":"canonical_7tm_pocket",
  "9WQA:LE:np:A1EYE":"canonical_7tm_pocket",
  "9WQB:LE:np:A1EYD":"canonical_7tm_pocket",
  "9WZO:LE:np:A1L11":"canonical_7tm_pocket",
  "9XFI:LE:np:A1EZZ":"canonical_7tm_pocket",
  "9XFJ:LE:np:A1EZZ":"canonical_7tm_pocket",
  "9YH5:LE:np:A1CWS":"canonical_7tm_pocket",
  "9ZXC:LE:np:LSN":"canonical_7tm_pocket",
  "9ZXD:LE:np:A1C42":"canonical_7tm_pocket",
  # Site-class screen, reviewed against the primary publications 2026-11-01: TG6-129 binds EP4
  # superficially (EMBO J 2025, doi:10.1038/s44318-025-00611-0); the single LTC4/LTD4 copy of the
  # unpublished CysLT2 models sits outside the bundle at TM3, TM5 and ICL2; KUT is the lipidation
  # chain of the 9V0X peptide agonist, which is its own observation, so it is not pooled alone.
  "9JQY:LE:np:A1EC5":"extended_orthosteric_pocket",
  # Melanocortin Ca2+ GPCRdb labelled Agonist: a cofactor, unresolved like the other nine (OD-08 review).
  "8KIG:LE:np:CA":"unresolved",
  "8INR:LE:np:CA":"unresolved",
  "9JFU:LE:np:A1L1E":"canonical_7tm_pocket",
  "9LMP:LE:np:A1L1E":"canonical_7tm_pocket",
  "9UAM:LE:np:LTX":"lipid_facing_site",
  "9UAN:LE:np:LTD":"lipid_facing_site",
  "9V0X:LE:np:KUT":"unresolved",
  # CCR4 and GPR61 antagonists below the bundle (site-class screen, reviewed 2026-11-01).
  "11TK:LE:np:A1DAN":"intracellular_allosteric_pocket",
  "11TL:LE:np:A1DAM":"intracellular_allosteric_pocket",
  "9YFU:LE:np:A1CWB":"intracellular_allosteric_pocket",
  # The same ligand at the same receptor as an entry curated below; carried to the structures the
  # November 2026 refresh added (curation gaps reviewed 2026-11-01).
  "8ZYT:LE:np:SRW":"intracellular_allosteric_pocket",
  "8ZYU:LE:np:SRW":"intracellular_allosteric_pocket",
  "8ZYY:LE:np:SRW":"intracellular_allosteric_pocket",
  "9GL2:LE:np:T7M":"lipid_facing_site",
  "8J6P:LE:np:IX8":"lipid_facing_site",
  "8J6Q:LE:np:IX8":"lipid_facing_site",
  "5LWE:LE:np:79K":"intracellular_allosteric_pocket",
  "5T1A:LE:np:VT5":"intracellular_allosteric_pocket",
  "6LFL:LE:np:EBX":"intracellular_allosteric_pocket",
  "9D3E:LE:np:EBX":"intracellular_allosteric_pocket",
  "9D3G:LE:np:EBX":"intracellular_allosteric_pocket",
  # The CCR6 OXM ligands bind in the 7TM pocket (TM3, TM4, TM5, TM6, ECL2), as the viewer override
  # places them; their pharmacology is allosteric (CURATED_LIGAND_ROLES). Reviewed 2026-11-01.
  "9D3E:LE:np:A1A1W":"canonical_7tm_pocket",
  "9D3G:LE:np:A1A2A":"canonical_7tm_pocket",
  "6QZH:LE:np:JLW":"intracellular_allosteric_pocket",
  "7FIH:LE:np:55Z":"extracellular_allosteric_pocket",
  "7XW5:LE:np:HOI":"extracellular_allosteric_pocket",
  "7XW6:LE:np:HOI":"extracellular_allosteric_pocket",
  "8I2G:LE:np:O6F":"extracellular_allosteric_pocket",
  "8JHY:LE:np:IX8":"lipid_facing_site",
  "8JII:LE:np:IX8":"lipid_facing_site",
  "7CFN:LE:np:FX0:pam":"lipid_facing_site",
  "4XNV:LE:np:BUR":"lipid_facing_site",
  "7LD3:LE:np:XTD":"lipid_facing_site",
  "7EJX:LE:np:J5F":"bitopic_or_multi_region_site",
  "8DWG:LE:np:U39":"extracellular_allosteric_pocket",
  "5NDZ:LE:np:8UN":"lipid_facing_site",
  "6C1Q:LE:np:9P2":"lipid_facing_site",
  "6C1R:LE:np:EFD":"lipid_facing_site",
  "8FN0:LE:np:SRW":"intracellular_allosteric_pocket",
  "8JPB:LE:np:SRW":"intracellular_allosteric_pocket",
  "8JPC:LE:np:SRW":"intracellular_allosteric_pocket",
  "8JPF:LE:np:SRW":"intracellular_allosteric_pocket",
  "8K9L:LE:np:VV9":"intracellular_allosteric_pocket",
  "9BJK:LE:np:A1APU":"extracellular_allosteric_pocket",
  "4MQT:LE:np:2CU":"extracellular_allosteric_pocket",
  "5X7D:LE:np:8VS":"intracellular_allosteric_pocket",
  "6N48:LE:np:KBY":"intracellular_allosteric_pocket",
  "8PKM:LE:np:T7M":"lipid_facing_site",
  "6OBA:LE:np:M3J":"lipid_facing_site",
  "6OIK:LE:np:2CU":"extracellular_allosteric_pocket",
  "7CKZ:LE:np:G4C":"lipid_facing_site",
  "7LJC:LE:np:G4C":"intracellular_allosteric_pocket",
  "7LJD:LE:np:G4C":"bitopic_or_multi_region_site",
  "7T94:LE:np:2CU":"extracellular_allosteric_pocket",
  "7T96:LE:np:2CU":"extracellular_allosteric_pocket",
  "7TRP:LE:np:IUE":"extracellular_allosteric_pocket",
  "7TRQ:LE:np:IUI":"extracellular_allosteric_pocket",
  "7V68:LE:np:2CU":"extracellular_allosteric_pocket",
  "7V6A:LE:np:5XI":"extracellular_allosteric_pocket",
  "7X2F:LE:np:G4C":"intracellular_allosteric_pocket",
  "8PJK:LE:np:T7M":"lipid_facing_site",
  "4PHU:LE:np:2YB":"bitopic_or_multi_region_site",
  "5TZR:LE:np:MK6":"bitopic_or_multi_region_site",
  "5TZY:LE:np:7OS":"lipid_facing_site",   # outside the bundle (review 2026-09-30)
  "5KW2:LE:np:6XQ":"lipid_facing_site",
  "6KQI:LE:np:9GL":"lipid_facing_site",
  "7FEE:LE:np:7IC":"lipid_facing_site",
  "7WV9:LE:np:7IC":"lipid_facing_site",
  "8J20:LE:np:9T4":"intracellular_allosteric_pocket",
  # Site-class review of 2026-09-30 (curation/site_class_review/site_class_candidates.csv).
  "5O9H:LE:np:9P2":"lipid_facing_site",     # as 6C1Q
  "9K1C:LE:np:HXA":"lipid_facing_site",
  "8TB7:LE:np:ZOB":"intracellular_allosteric_pocket",
  "8IKG:LE:np:Q2B":"lipid_facing_site", "8IKH:LE:np:Q2L":"lipid_facing_site",
  # 8W8R/8W8S AA-14 were other_site here until 2026-11-29; observation_curation.CHAIN_LIGANDS has them.
  "6LI0:LE:np:EN6":"extracellular_allosteric_pocket", "8HMP:LE:np:EN6":"extracellular_allosteric_pocket",  # GPR52 side pocket (Lin et al., Nature 2020)
  "6U1N:LE:np:2CU":"extracellular_allosteric_pocket",             # as 4MQT, 6OIK, 7T94, 7T96, 7V68
  "5TZY:LE:np:MK6":"bitopic_or_multi_region_site",                # as 5TZR
  "8EJC:LE:np:2YB":"bitopic_or_multi_region_site", "8EJK:LE:np:2YB":"bitopic_or_multi_region_site",  # as 4PHU
  "8HQM:LE:np:140":"extended_orthosteric_pocket", "8HVI:LE:np:NFI":"extended_orthosteric_pocket",
  # Owner review of the open site-class items, 2026-11-29, against the deposited coordinates. The
  # 5-HT1A PtdIns4P lies on the inner leaflet, its phosphates reaching the G-protein interface; the
  # opioid, CB1, S1P3, GPR3, FFAR2 and beta2 modulators sit on the lipid face of TM2-TM3-TM4 (8Y72 and
  # 9BUY were intracellular_allosteric_pocket, 8HNN other_site, until this review); xanomeline's second
  # copy is in the extracellular vestibule; the CCR5 antagonists are in the classical pocket, allosteric
  # only to the chemokine (as 9D3E); GLPG1205 and GLPG0974 reach down into the orthosteric pocket.
  "7E2X:LE:np:CLR":"lipid_facing_site", "7E2X:LE:np:J40":"lipid_facing_site", "7E2Y:LE:np:J40":"lipid_facing_site",
  "7E2Z:LE:np:J40":"lipid_facing_site", "9DYD:LE:np:J40":"lipid_facing_site", "9DYE:LE:np:J40":"lipid_facing_site",
  "9DYF:LE:np:J40":"lipid_facing_site", "9KVG:LE:np:J40":"lipid_facing_site", "9KVH:LE:np:J40":"lipid_facing_site",
  "9KVI:LE:np:J40":"lipid_facing_site", "9MD1:LE:np:J40":"lipid_facing_site", "7XBW:LE:np:CLR":"lipid_facing_site",
  "7XBX:LE:np:CLR":"lipid_facing_site", "7NA8:LE:np:CLR":"lipid_facing_site", "8SMV:LE:np:CLR":"lipid_facing_site",
  "6TPK:LE:np:CLR":"lipid_facing_site", "9GG5:LE:np:CLR":"lipid_facing_site", "9K1D:LE:np:CLR":"lipid_facing_site",
  "9JCO:LE:np:A1L35":"lipid_facing_site", "9JCP:LE:np:A1L35":"lipid_facing_site", "9JCQ:LE:np:A1L35":"lipid_facing_site",
  "9UYN:LE:np:PAM":"lipid_facing_site", "6UP7:LE:np:PIO":"lipid_facing_site", "10TL:LE:np:A1D6B":"lipid_facing_site",
  "9PU5:LE:np:A1D6B":"lipid_facing_site", "9XC6:LE:np:A1D6B":"lipid_facing_site", "8Y71:LE:np:A1D6B":"lipid_facing_site",
  "9XDQ:LE:np:A1D6B":"lipid_facing_site", "9XF4:LE:np:A1D6B":"lipid_facing_site", "9XDR:LE:np:A1D6B":"lipid_facing_site",
  "8Y73:LE:np:A1D6C":"lipid_facing_site", "9L60:LE:np:A1D6C":"lipid_facing_site", "9W0H:LE:np:A1EUH":"lipid_facing_site",
  "9W0L:LE:np:A1EUD":"lipid_facing_site", "9M8P:LE:np:A1EM2":"lipid_facing_site", "9M8V:LE:np:A1EM2":"lipid_facing_site",
  "9CM3:LE:np:A1AZC":"lipid_facing_site", "9NS9:LE:np:A1AZC":"lipid_facing_site", "9CM7:LE:np:A1AZB":"lipid_facing_site",
  "8YYX:LE:np:A1D7P":"lipid_facing_site", "9L84:LE:np:DR7":"lipid_facing_site", "9L8L:LE:np:DR7":"lipid_facing_site",
  "9L80:LE:np:DR7":"lipid_facing_site", "8Y6W:LE:np:A1LYC":"lipid_facing_site", "9CLW:LE:np:A1LYC":"lipid_facing_site",
  "3OAX:LE:np:ID3":"lipid_facing_site", "8Y72:LE:np:VV9":"lipid_facing_site", "9BUY:LE:np:KBY":"lipid_facing_site",
  "8HNN:LE:np:43I":"lipid_facing_site",
  "8FX5:LE:np:XNO:pam":"extracellular_allosteric_pocket",
  "9WIJ:LE:np:A1L93":"canonical_7tm_pocket", "8Y6Y:LE:np:A1LYD":"canonical_7tm_pocket",
  "6AKX:LE:np:A4R":"canonical_7tm_pocket", "6AKY:LE:np:A4X":"canonical_7tm_pocket",
}
# Deposited chains and residues the pipeline did not attach (observation_curation.CHAIN_LIGANDS):
# their role, function, site class and name, and that they are observed. One table; the bundles
# read the same one.
for _lid,_e in observation_curation.CHAIN_LIGANDS.items():
    if _e.get("role"): CURATED_LIGAND_ROLES[_lid]=(_e["role"],_e["mode"])
    if _e.get("site"): CURATED_SITE_CLASSES[_lid]=_e["site"]
    CURATED_OBSERVED_LIGANDS.add(_lid)
CHAIN_LIGAND_NAMES={lid:e["name"] for lid,e in observation_curation.CHAIN_LIGANDS.items() if e.get("name")}

def panel_slug(panel:str)->str:
    """URL-safe directory name for a transducer panel ("Gi/o" -> "gi-o")."""
    return "".join(ch if ch.isalnum() else "-" for ch in panel.lower()).strip("-")

def rd(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
def wj(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    txt=json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    p.write_text(txt,encoding="utf-8")
    b=txt.encode("utf-8")
    return {"url":str(p.relative_to(WEB)).replace("\\","/"),"bytes":len(b),
            "sha256":hashlib.sha256(b).hexdigest()}
def f(x,n=6): return None if x is None else round(x,n)

# The search indices and the affinity file are written after this script, by generators of their
# own, so they cannot be added to gfiles as they are built. The loader refuses a global file the
# manifest does not list, so a manifest written without them leaves Find motif, Contact map and
# search broken. Any that are already on disk are listed here, which keeps a standalone re-run of
# this script from dropping them; register_side_files.py re-registers them with fresh hashes after
# the generators have run. One list, held by register_side_files.py, so the two cannot disagree (the
# receptor-reference index was added to one of them first, and a standalone re-run dropped it).
from phase5.register_side_files import SIDE_FILES   # noqa: E402
def side_files(global_dir):
    out={}
    for name in SIDE_FILES:
        p=global_dir/name
        if not p.is_file(): continue
        raw=p.read_bytes()
        out[name]={"url":"global/"+name,"bytes":len(raw),
                   "sha256":hashlib.sha256(raw).hexdigest()}
    return out

from enrichment.build_pocket_detail import band as _pocket_band, segment_key as _segment_key, AA3_TO_1 as _AA  # noqa: E402
def current_pocket(rec,row):
    """The pocket-by-segment record as this build shows the structure. Enrichment writes it before
    the curation here, so a structure whose ligand was attached here (RCSB-only structures, 7B6W,
    8YNS) read "ligand status unresolved" or "no eligible contacts" beside a drawn ligand and its
    contact list, and a curated apo structure read "unresolved". Rebuilt from the viewer bundle's
    contacts, nearest ligand per residue, in the enrichment record's form."""
    if not row or not rec.get("empty_reason") or rec["empty_reason"]=="confirmed_apo": return rec
    if row["apo_status"]=="confirmed_apo":
        return {**rec,"empty_reason":"confirmed_apo","ligand_status":row["ligand_status"]}
    vm=WEB/"structures"/rec["pdb_id"]/"viewer_meta.json"
    if not vm.exists(): return rec
    near={}
    for o in json.loads(vm.read_text(encoding="utf-8")).get("observations",[]):
        if not o.get("ligand_selection"): continue
        parts=o["ligand_entity_id"].split(":")
        for c in o.get("contact_receptor_details") or []:
            key=(c["auth_asym_id"],str(c["auth_seq_id"]))
            dist=c.get("min_distance_angstrom")
            if dist is None or (key in near and near[key][0]<=dist): continue
            g=c.get("generic_position")
            near[key]=(dist,c.get("segment"),{"chain":c["auth_asym_id"],"auth_seq_id":str(c["auth_seq_id"]),
              "insertion_code":None,"residue_name":c.get("residue_name"),"aa":_AA.get(c.get("residue_name")),
              "generic_number":(g.split(".")[0]+"x"+g.split("x")[1]) if g and "." in g and "x" in g else g,
              "distance_angstrom":round(dist,6),"distance_band":_pocket_band(dist),
              "binding_site_class":o.get("binding_site_class"),
              "ligand_residue_name":parts[3] if len(parts)>3 and parts[2]=="np" else None,
              "closest_receptor_atom":None,"closest_ligand_atom":None,
              **({"uniprot_position":int(c["uniprot_position"])} if c.get("uniprot_position") and
                 str(c["uniprot_position"])!=str(c["auth_seq_id"]) else {})})
    if not near: return rec
    groups=defaultdict(list)
    for dist,seg,item in near.values(): groups[seg].append(item)
    segments=[{"segment":sg,"residues":sorted(groups[sg],key=lambda i:(i["distance_angstrom"],i["chain"],i["auth_seq_id"]))}
              for sg in sorted(groups,key=_segment_key)]
    flat=[i for g in segments for i in g["residues"]]
    return {**rec,"empty_reason":None,"ligand_status":row["ligand_status"],"n_contacts":len(flat),
            "n_mapped":sum(i["generic_number"] is not None for i in flat),"segments":segments,
            "pharmacological_ligand_count":max(rec["pharmacological_ligand_count"],
                                               sum(1 for _ in {i["ligand_residue_name"] for i in flat}) or 1)}

def main()->int:
    if not (ENRICH/"freeze.json").is_file():
        raise SystemExit("missing enrichment freeze; run pipeline/enrichment/freeze_enrichment.py")
    TA={r["pdb_id"]:r for r in rd(ENRICH/"transducer_assignments.jsonl")}
    PE=rd(ENRICH/"pathway_evidence.jsonl")
    PE_by_pdb=defaultdict(list)
    for row in PE: PE_by_pdb[row["pdb_id"]].append(row)

    def panel_membership(pid,assignment):
        """Panels a structure belongs to: the structurally observed transducer plus every panel
        a positive tier-B functional assay puts it in. This mirrors the aminergic viewer, where
        panel membership is the union of the two (build_pathway_pocket_data_v15.py:374). The
        underlying fields stay separate — `transducer_class` remains structure-only and every
        evidence row keeps its own tier — so the config separation rule still holds."""
        panels=set(assignment["panels"])
        panels.update(row["panel"] for row in PE_by_pdb[pid]
                      if row["tier"]=="B" and row["panel_membership"])
        return sorted(panels)
    XREF={r["ccd"]:r for r in json.loads((ENRICH/"chemical_xrefs.json").read_text(encoding="utf-8"))}
    SREF={r["pdb_id"]:r for r in json.loads((ENRICH/"structure_references.json").read_text(encoding="utf-8"))}
    PANEL_STATS=json.loads((ENRICH/"panel_statistics.json").read_text(encoding="utf-8"))
    DB_CITATIONS=json.loads((ENRICH/"database_citations.json").read_text(encoding="utf-8"))
    SUPERSEDED=json.loads((ROOT/"config/enrichment/superseded_structures.json").read_text(encoding="utf-8"))
    SUPERSEDED_BY={pdb_id:{"pdb_id":pdb_id,**record}
                   for pdb_id,record in SUPERSEDED["structures"].items()}
    tax=json.loads((ROOT/"data/normalized/class_a_taxonomy.json").read_text(encoding="utf-8"))
    famnodes=[n for n in tax["nodes"] if n["level"]=="major_family"]
    rfam={n["source_id"]:n["name"] for n in tax["nodes"] if n["level"]=="receptor_family"}
    S={s["pdb_id"]:s for s in rd(IN/"structures.normalized.jsonl")}
    RI=rd(IN/"receptor_instances.jsonl"); EI={i["entity_inventory_id"]:i for i in rd(IN/"entity_inventory.jsonl")}
    LC={l["ligand_entity_id"]:l for l in rd(IN/"ligand_candidates.jsonl")}
    OB=rd(IN/"structure_ligand_observations.jsonl")
    # Curator-confirmed observations no source annotation produces, and curator values on
    # candidates; observation_curation.py says which and why.
    observation_curation.apply(OB,LC)
    observation_curation.check_targets({"CURATED_STRUCTURE_LIGANDS":CURATED_STRUCTURE_LIGANDS},OB,
                                       CURATED_NON_LIGAND_STRUCTURES)
    EL={e["structure_ligand_id"]:e for e in rd(P3/"contact_eligibility.jsonl")}
    SUMO={s["structure_ligand_id"]:s for s in rd(ROOT/"data/contacts/observation_contact_summary.jsonl")}
    ANO={a["structure_ligand_id"]:a for a in rd(P4/"annotated_not_observed.jsonl")}
    # Where a deposition holds copies of one component that are not the ligand under study,
    # the phase 4 summary still counts all of them. Those observations are recounted here from
    # the curated contact rows, so the headline figure agrees with the viewer and the pocket
    # cards. Every other observation keeps the phase 4 value untouched.
    if curated_copies.curated_entities():
        import gzip as _gzip
        recount: dict[str, dict] = {}
        for path in sorted((ROOT/"data/contacts/by_family").glob("*/residue_pair_contacts.jsonl.gz")):
            for line in _gzip.open(path, "rt", encoding="utf-8"):
                if '"ligand_entity_id"' not in line: continue
                row = json.loads(line)
                if row.get("ligand_entity_id") not in curated_copies.curated_entities(): continue
                if not curated_copies.keeps(row["ligand_entity_id"], row["ligand_auth_asym_id"],
                                            row["ligand_auth_seq_id"]): continue
                acc = recount.setdefault(row["structure_ligand_id"],
                                         {"r5": set(), "r45": set(), "r4": set(), "lig": set()})
                res = (row["receptor_auth_asym_id"], row["receptor_auth_seq_id"])
                acc["r5"].add(res)
                if row.get("within_4_5A"): acc["r45"].add(res)
                if row.get("within_4A"): acc["r4"].add(res)
                acc["lig"].add((row["ligand_auth_asym_id"], row["ligand_auth_seq_id"]))
        for sl, acc in recount.items():
            if sl in SUMO:
                SUMO[sl] = dict(SUMO[sl], receptor_residues_5A=len(acc["r5"]),
                                receptor_residues_4_5A=len(acc["r45"]),
                                receptor_residues_4A=len(acc["r4"]),
                                ligand_residue_contact_count=len(acc["lig"]))
    U=rd(P4/"aggregation_units.jsonl"); PREV=rd(AGG/"contact_prevalence.jsonl")
    # One structure stands for each aggregation unit, so a reader can browse distinct
    # receptor-ligand contexts instead of every repeat deposition: beta2 with G1I in the active
    # state alone accounts for 81 entries. The pick is the sharpest structure in the unit,
    # tie-broken on PDB id so the choice does not move between builds. Structures with no unit
    # (apo, and ligands not eligible for aggregation) are not representatives of anything.
    def _unit_rank(pdb_id):
        res=(S.get(pdb_id) or {}).get("resolution")
        return (1,0.0,pdb_id) if res is None else (0,float(res),pdb_id)
    UNIT_REPS={min((x for x in (u.get("structures") or []) if x in S), key=_unit_rank, default=None)
               for u in U}
    UNIT_REPS.discard(None)
    CVR={c["major_family_id"]:c for c in rd(P4/"coverage_records.jsonl")}
    UNIV=rd(P4/"canonical_review_universe.jsonl"); ADJ={a["review_item_id"]:a for a in rd(P4/"evidence_adjudications.jsonl")}
    resolved_reviews=set(json.loads((ROOT/"config/phase5/resolved_review_items.json").read_text(
      encoding="utf-8"))["review_item_ids"])
    REMED={r["receptor_instance_id"]:r for r in rd(P4/"mapping_remediation.jsonl")}
    UNVALIDATED_RI={rid for rid,r in REMED.items()
                    if r["outcome"]=="mapping_unresolved_excluded_from_generic_aggregation"}
    ASM={a["pdb_id"]:a for a in rd(P4/"assembly_context_audit.jsonl")}
    MR=rd(P4/"motif_residues.jsonl"); MM=rd(P4/"motif_metrics.jsonl")
    MSUM=rd(AGG/"motif_summaries/motif_summary.jsonl")
    STN={r["pdb_id"]:r["chosen_normalized_state"] for r in rd(P4/"structural_state_normalization.jsonl")}
    WGT=rd(AGG/"weighting_sensitivity/weighting.jsonl"); THR=rd(AGG/"threshold_sensitivity/threshold.jsonl")
    MUTC=rd(AGG/"mutation_sensitivity/cohorts.jsonl")
    LAY={n:rd(AGG/n/"aggregate.jsonl") for n in
         ("by_major_family","by_receptor_family","by_receptor","by_site_class","by_structural_state")}
    core=json.loads((ROOT/"config/phase4/motifs.core.json").read_text(encoding="utf-8"))
    geo=json.loads((ROOT/"config/phase4/motif_geometry_metrics.json").read_text(encoding="utf-8"))
    lown=json.loads((ROOT/"config/phase4/low_n_warnings.json").read_text(encoding="utf-8"))
    srcv=json.loads((ROOT/"releases/phase4/SOURCE_VERSIONS.json").read_text(encoding="utf-8"))
    lic=json.loads((ROOT/"data/licences/licence_verification_phase2.json").read_text(encoding="utf-8"))
    # The phase 2 artefact records what was open in phase 2 and is kept as that record. What the
    # interface must show is what is open now, which lives in the governance file: the code and
    # data licences have since been decided and the share-alike question closed, and a reader
    # told otherwise would be reading a statement this project no longer makes.
    _decisions=json.loads((ROOT/"governance/RELEASE_DECISIONS_PENDING.json")
                          .read_text(encoding="utf-8"))["fields"]
    _labels={"DERIVED_DATA_REVIEW_STATUS":
               ("Derived-data redistribution",
                "The copyright holder's decision on what this project redistributes from its "
                "sources. The material for it is docs/DERIVED_DATA_REVIEW_PACKET.md."),
             "STABLE_CURATED_RELEASE_GATE":
               ("Stable curated release",
                "A stable release may not be called fully curated or independently validated "
                "until the outstanding review decisions are taken and the contact rule is "
                "reference-tested beyond the single cell it was validated in.")}
    lic["release_gates_still_open"]=[
        {"gate":key,"label":_labels[key][0],
         "status":_decisions[key].get("resolution") or "open",
         "note":_labels[key][1]}
        for key in _labels
        if (_decisions.get(key) or {}).get("resolution") not in ("settled", None)]
    UNIV_by_pdb=defaultdict(list)
    for u in UNIV: UNIV_by_pdb[u["pdb_id"]].append(u)
    obs_by_pdb=defaultdict(list)
    for o in OB: obs_by_pdb[o["pdb_id"]].append(o)
    excluded_pdbs={l.split(":")[0] for l in observation_curation.NON_LIGAND_OBSERVATIONS}
    units_by_fam=defaultdict(list)
    for u in U: units_by_fam[u["major_family_id"]].append(u)
    prev_by=defaultdict(list)
    for p in PREV: prev_by[(p["major_family_id"],p["binding_site_class"])].append(p)
    mr_by_fam=defaultdict(list)
    for m in MR: mr_by_fam[m["major_family_id"]].append(m)
    mm_by_fam=defaultdict(list)
    for m in MM: mm_by_fam[m["major_family_id"]].append(m)

    manifests={}; landing_rows=[]; search_rows=[]; panel_structure_rows=[]; total_prev=0
    panel_full_rows=defaultdict(list); ligand_full_rows=defaultdict(list)
    for node in famnodes:
        fid=node["source_id"]; slug=node["project_slug"]
        fam_s=[s for s in S.values() if s["major_family_id"]==fid]
        fam_pdbs={s["pdb_id"] for s in fam_s}
        fam_units=units_by_fam[fid]
        cov=CVR[fid]
        d=WEB/"families"/slug
        files={}

        # ---- structures index (one row per structure, observations nested) -----------------
        srows=[]
        for s in sorted(fam_s,key=lambda x:x["pdb_id"]):
            pid=s["pdb_id"]; obs=[]
            for o in sorted(obs_by_pdb[pid],key=lambda x:x["structure_ligand_id"]):
                if (pid in CURATED_NON_LIGAND_STRUCTURES or
                    o["ligand_entity_id"] in observation_curation.NON_LIGAND_OBSERVATIONS):
                    continue
                sl=o["structure_ligand_id"]; lg=LC[o["ligand_entity_id"]]
                sm=SUMO.get(sl); an=ANO.get(sl)
                curated=observation_curation.structure_curation(CURATED_STRUCTURE_LIGANDS,pid,
                                                                lg["ligand_entity_id"])
                viewer_obs=None
                viewer_meta=WEB/"structures"/pid/"viewer_meta.json"
                if ((curated or lg["ligand_entity_id"] in CURATED_OBSERVED_LIGANDS or
                     observation_curation.drawn_without_role(lg)) and viewer_meta.exists()):
                    vm=json.loads(viewer_meta.read_text(encoding="utf-8"))
                    viewer_obs=next((v for v in vm.get("observations",[])
                                     if v.get("observation_id")==sl),None)
                observed=bool(sm or curated or lg["ligand_entity_id"] in CURATED_OBSERVED_LIGANDS or
                              (viewer_obs and viewer_obs.get("ligand_selection")))
                comps=((curated or {}).get("ligand_components") or
                  sorted({EI[i]["nonpolymer_comp_id"] for i in lg["entity_inventory_ids"]
                          if i in EI and EI[i].get("nonpolymer_comp_id")}))
                obs.append({"observation_id":sl,"ligand_entity_id":lg["ligand_entity_id"],
                  "ligand_name":((curated or {}).get("ligand_name") or
                    CHAIN_LIGAND_NAMES.get(lg["ligand_entity_id"]) or
                    MEASURED_LIGAND_NAMES.get(lg["ligand_entity_id"]) or
                    (lg["source_annotations"].get("gpcrdb_ligand") or {}).get("name")),
                  "ligand_components":comps,
                  "ligand_role":(curated or {}).get("ligand_role",
                    (CURATED_LIGAND_ROLES.get(lg["ligand_entity_id"]) or (lg["ligand_role"],))[0]),
                  "entity_form":(curated or {}).get("entity_form",lg["entity_form"]),
                  "biological_type":(curated or {}).get("biological_type",lg["biological_type"]),
                  "binding_mode":(curated or {}).get("binding_mode",
                    ((CURATED_LIGAND_ROLES.get(lg["ligand_entity_id"]) or (None,None))[1]
                     or lg["binding_mode"])),
                  "binding_site_class":(curated or {}).get("binding_site_class",
                    CURATED_SITE_CLASSES.get(lg["ligand_entity_id"],lg["binding_site_class"])),
                  "coordinate_status":("observed" if observed else
                                       ("annotated_not_observed" if an else "no_coordinate_observation")),
                  "annotated_not_observed_detail":(an or {}).get("phase4_subclassification"),
                  # Phase 3 passes the generic-eligibility rule vacuously for a receptor instance
                  # whose mapping route never validated; Phase 4 excludes those from aggregation
                  # (aggregate.py generic_ok). The lists publish that final verdict, and keep the
                  # Phase 3 value beside it.
                  "production_status":("curator_confirmed_coordinate_observation" if observed and not sm
                                       else "excluded_receptor_mapping_unvalidated"
                                       if sl.split("::")[-1] in UNVALIDATED_RI and
                                       EL.get(sl,{}).get("production_status")=="production_contact_eligible"
                                       else EL.get(sl,{}).get("production_status")),
                  "generic_contact_eligibility":("no" if sl.split("::")[-1] in UNVALIDATED_RI and sm
                                                 else (sm or {}).get("generic_contact_eligibility")),
                  "raw_generic_contact_eligibility":(sm or {}).get("generic_contact_eligibility"),
                  "mapping_exclusion_reason":("route_unvalidated" if sl.split("::")[-1] in UNVALIDATED_RI
                                              else None),
                  "receptor_residues_5A":((sm or {}).get("receptor_residues_5A") if sm else
                    len((viewer_obs or {}).get("contact_receptor_residues",[]))),
                  "receptor_residues_4_5A":(sm or {}).get("receptor_residues_4_5A"),
                  "receptor_residues_4A":(sm or {}).get("receptor_residues_4A"),
                  "ligand_residue_contacts":((sm or {}).get("ligand_residue_contact_count") if sm else
                    len((viewer_obs or {}).get("contact_ligand_residues",[]))),
                  "is_polymer_interface":(curated or {}).get("binding_site_class",
                    CURATED_SITE_CLASSES.get(lg["ligand_entity_id"],lg["binding_site_class"])) in POLYMER,
                  "manual_review_status":("completed" if curated else lg["manual_review_status"])})
            insts=[r for r in RI if r["pdb_id"]==pid]
            unval=any(REMED.get(r["receptor_instance_id"],{}).get("outcome")
                      =="mapping_unresolved_excluded_from_generic_aggregation" for r in insts)
            assignment=TA[pid]
            srows.append({"pdb_id":pid,"receptor_name":s["receptor_name"],
              "receptor_entry_name":s["receptor_entry_name"],
              "receptor_family_id":s["receptor_family_id"],
              "receptor_family_name":rfam.get(s["receptor_family_id"]),
              "species":s["species"],"experimental_method":s["experimental_method"],
              "resolution":s["resolution"],"release_date":s["release_date"],
              "structural_state":STN.get(pid),
              "apo_status":("confirmed_apo" if pid in CURATED_APO_STRUCTURES else
                            "not_apo" if (pid in CURATED_STRUCTURE_LIGANDS or
                                          pid in observation_curation.CHAIN_LIGAND_STRUCTURES or
                                          any(observation_curation.drawn_without_role(
                                              LC[o["ligand_entity_id"]]) for o in obs_by_pdb[pid])) and
                            any(o["coordinate_status"]=="observed" for o in obs)
                            else s["apo_status"]),
              "ligand_status":("no_pharmacological_ligand_detected" if pid in CURATED_APO_STRUCTURES else
                               "ligand_bound" if pid in CURATED_STRUCTURE_LIGANDS and
                                any(o["coordinate_status"]=="observed" for o in obs)
                                # Counted from what is listed: a cofactor ion is not a ligand.
                                else ("multi_ligand_bound" if sum(1 for o in obs if o["coordinate_status"]==
                                      "observed" and o["ligand_role"]!="cofactor")>1 else "ligand_bound")
                                if pid in observation_curation.CHAIN_LIGAND_STRUCTURES and
                                any(o["coordinate_status"]=="observed" and o["ligand_role"]!="cofactor"
                                    for o in obs)
                                # Phase 2 counts an excluded non-ligand observation (6MEO/6MET CD4) as a
                                # ligand; recount the structure from what is listed.
                                else ("multi_ligand_bound" if len(obs)>1 else "ligand_bound")
                                if pid in excluded_pdbs and s["ligand_status"]=="multi_ligand_bound"
                                # RCSB-only structures: the ligands the entry names, as drawn (21TY,
                                # 9XFI and 9XFJ read "unresolved" next to their drawn ligand).
                                else ("multi_ligand_bound" if sum(1 for o in obs if o["coordinate_status"]==
                                      "observed")>1 else "ligand_bound")
                                if pid in observation_curation.RCSB_ONLY_STRUCTURES and
                                any(o["coordinate_status"]=="observed" for o in obs)
                                else s["ligand_status"]),
              "construct_engineering_status":s["construct_engineering_status"],
              "metadata_completeness":s["metadata_completeness"],
              "generic_mapping_status":("unresolved" if unval else "validated"),
              "assembly_review_status":ASM.get(pid,{}).get("outcome"),
              "human_review_items":len(UNIV_by_pdb.get(pid,[])),
              "human_review_required":sum(1 for u in UNIV_by_pdb.get(pid,[])
                                          if u["human_review_requirement"]=="required" and
                                          u["review_item_id"] not in resolved_reviews),
              "transducer_class":assignment["transducer_class"],
              "transducer_panels":panel_membership(pid,assignment),
              "transducer_panels_structural":assignment["panels"],
              "transducer_assignment_evidence":assignment["assignment_evidence"],
              "pathway_evidence_count":len(PE_by_pdb[pid]),
              "pathway_evidence_tiers":sorted({row["tier"] for row in PE_by_pdb[pid]}),
              "superseded":SUPERSEDED_BY.get(pid),
              "superseded_by":(SUPERSEDED_BY.get(pid,{}).get("replaced_by") or [None])[0],
              "analysis_unit_representative":pid in UNIT_REPS,
              "observations":obs,"observation_count":len(obs),
              "curation_notes":([CURATED_STRUCTURE_NOTES[pid]] if pid in CURATED_STRUCTURE_NOTES else []),
              "has_viewer_bundle":True})
        files["structures.json"]=wj(d/"structures.json",
            {"schema":"structure_index.schema.json","schema_version":SCHEMA_VERSION,
             "family_id":fid,"family_slug":slug,"count":len(srows),"structures":srows})
        for structure in srows:
            panel_structure_rows.append({
              "pdb_id":structure["pdb_id"], "family_id":fid, "family_slug":slug,
              "family_name":node["name"], "receptor_name":structure["receptor_name"],
              "receptor_entry_name":structure["receptor_entry_name"],
              "panels":structure["transducer_panels"]})
            # Full record per panel so the panel explorer can reuse the family explorer's
            # filters and detail rendering. family_slug travels with it because pocket detail
            # stays in the family files and is fetched only for the selected structure.
            full=dict(structure); full["family_slug"]=slug; full["family_name"]=node["name"]
            for panel in structure["transducer_panels"]:
                panel_full_rows[panel].append(full)
            # Same treatment along the pharmacology axis, so a reader can browse "every
            # antagonist structure" without loading all eleven families.
            for mode in sorted({o.get("binding_mode") for o in structure["observations"]
                                if o.get("binding_mode")}):
                ligand_full_rows[mode].append(full)
        search_rows.extend({
          "pdb_id":s["pdb_id"],"family_slug":slug,"family_name":node["name"],
          "receptor_name":s["receptor_name"],
          "receptor_entry_name":s["receptor_entry_name"],
          "aliases":["7XOX"] if s["pdb_id"]=="8IA7" else [],
          "ligands":sorted({o["ligand_name"] for o in s["observations"] if o.get("ligand_name")})
        } for s in srows if not s.get("superseded_by"))

        # ---- receptors --------------------------------------------------------------------
        rec=defaultdict(lambda: {"structures":0,"units":0,"species":set(),"pdbs":[]})
        for s in fam_s:
            k=(s["receptor_entry_name"],s["species"])
            rec[k]["structures"]+=1; rec[k]["species"].add(s["species"])
            rec[k]["pdbs"].append(s["pdb_id"])
            rec[k]["receptor_name"]=s["receptor_name"]
            rec[k]["receptor_family_id"]=s["receptor_family_id"]
        for u in fam_units:
            k=(u["receptor_entry_name"],u["species_taxon"])
            if k in rec: rec[k]["units"]+=1
        rrows=[{"receptor_entry_name":k[0],"species":k[1],"receptor_name":v["receptor_name"],
                "receptor_family_id":v["receptor_family_id"],
                "receptor_family_name":rfam.get(v["receptor_family_id"]),
                "structure_count":v["structures"],"analysis_unit_count":v["units"],
                "pdb_ids":sorted(v["pdbs"])} for k,v in sorted(rec.items())]
        files["receptors.json"]=wj(d/"receptors.json",
            {"schema":"receptor_index","schema_version":SCHEMA_VERSION,
             "family_id":fid,"count":len(rrows),"receptors":rrows})

        # ---- contacts / interfaces, one file per site class -------------------------------
        fam_layer=[l for l in LAY["by_major_family"] if l["group_key"][0]==fid]
        recep_layer=[l for l in LAY["by_receptor"] if any(u["receptor_accession"]==l["group_key"][0]
                     and u["major_family_id"]==fid for u in U)]
        state_layer=[l for l in LAY["by_structural_state"]]
        for lay in fam_layer:
            site=lay["group_key"][1]
            raw=prev_by[(fid,site)]
            total_prev+=len(raw)
            per_recep=[{"receptor_accession":l["group_key"][0],"species":l["group_key"][1],
                        "analysis_units":l["analysis_units"],"structures":l["structures"],
                        "positions":l["positions"],"warnings":l["warnings"]}
                       for l in recep_layer if l["group_key"][2]==site
                       and any(u["receptor_accession"]==l["group_key"][0] and u["major_family_id"]==fid
                               and u["binding_site_class"]==site for u in U)]
            payload={"schema":("interface_view.schema.json" if site in POLYMER
                               else "contact_view.schema.json"),
              "schema_version":SCHEMA_VERSION,"family_id":fid,"family_slug":slug,
              "binding_site_class":site,"is_polymer_interface":site in POLYMER,
              "object_name":("receptor–ligand residue-pair interface" if site in POLYMER
                             else "small-molecule binding pocket"),
              "metric":{"id":"unit_weighted_contact_fraction_5A",
                "label_en":"Unit-weighted mean contact fraction — 5 Å",
                "label_tr":"Birim-ağırlıklı ortalama temas oranı — 5 Å",
                "definition_en":("For each analysis unit the fraction of its eligible structures "
                  "that make a 5 Å contact with a generic position is computed; the value shown "
                  "is the equally weighted mean of those fractions across analysis units."),
                "definition_tr":("Her analiz birimi içindeki uygun yapıların bir jenerik "
                  "pozisyonla 5 Å temas kurma oranı hesaplanır; gösterilen değer bu oranların "
                  "analiz birimleri üzerindeki eşit ağırlıklı ortalamasıdır."),
                "source":"data/aggregates/by_major_family/aggregate.jsonl"},
              "denominator":{"type":"analysis_units","count":lay["analysis_units"],
                "note_en":"analysis units in this family and site class",
                "note_tr":"bu aile ve site sınıfındaki analiz birimleri"},
              "analysis_units":lay["analysis_units"],"structures":lay["structures"],
              "unique_receptors":lay["unique_receptors"],"unique_ligands":lay["unique_ligands"],
              "unique_species":lay["unique_species"],
              "estimable":lay["estimable"],"warnings":lay["warnings"],
              "raw_unit_position_records":len(raw),
              "raw_records_note_en":("per-unit records are summarised here and are not shipped to "
                "the browser; they are available through CSV export"),
              "positions":lay["positions"],
              "by_receptor_url":f"{'interfaces' if site in POLYMER else 'contacts'}/{site}.by_receptor.json",
              "by_receptor_records":len(per_recep),
              "threshold_sensitivity":[t for t in THR if t["binding_site_class"]==site],
              "weighting_sensitivity":[w for w in WGT if w["binding_site_class"]==site],
              "state_stratified":[{"state":l["group_key"][0],"positions":l["positions"],
                                   "analysis_units":l["analysis_units"]}
                                  for l in state_layer if l["group_key"][1]==site]}
            sub="interfaces" if site in POLYMER else "contacts"
            files[f"{sub}/{site}.json"]=wj(d/sub/f"{site}.json",payload)
            # the per-receptor breakdown is the bulk of the payload and is only needed when a
            # user drills into a receptor, so it is a separate lazy file
            files[f"{sub}/{site}.by_receptor.json"]=wj(d/sub/f"{site}.by_receptor.json",
              {"schema":("interface_view.schema.json" if site in POLYMER
                         else "contact_view.schema.json"),
               "schema_version":SCHEMA_VERSION,"family_id":fid,"binding_site_class":site,
               "detail_level":"by_receptor","count":len(per_recep),"by_receptor":per_recep})

        # ---- motifs -----------------------------------------------------------------------
        fmr=mr_by_fam[fid]; fmm=mm_by_fam[fid]
        msum=[m for m in MSUM if m["level"]=="major_family" and m["group_key"][0]==fid]
        mrows=[]
        for m in core["motifs"]:
            sub=[r for r in fmr if r["generic_position"] in m["generic_positions"]]
            st=Counter(r["observation_status"] for r in sub)
            mets=[x for x in fmm if x["metric_type"]=="distance" and x.get("value_used")
                  and set(x["generic_positions"])<=set(m["generic_positions"])]
            vals=[x["primary_value_angstrom"] if x["value_used"]=="primary"
                  else x["fallback_min_heavy_atom_angstrom"] for x in mets]
            vals=[v for v in vals if v is not None]
            bystate=defaultdict(list)
            for x in mets:
                v=(x["primary_value_angstrom"] if x["value_used"]=="primary"
                   else x["fallback_min_heavy_atom_angstrom"])
                if v is not None: bystate[STN.get(x["pdb_id"],"unknown")].append(v)
            mrows.append({"motif_id":m["id"],"description":m["description"],
              "generic_positions":m["generic_positions"],
              "receptor_instances":len({r["receptor_instance_id"] for r in sub}),
              "structures":len({r["pdb_id"] for r in sub}),
              "canonical_identity":st.get("observed_canonical_identity",0),
              "noncanonical_identity":st.get("observed_noncanonical_identity",0),
              "expected_but_unresolved":st.get("expected_but_unresolved",0),
              "generic_mapping_unresolved":st.get("generic_mapping_unresolved",0),
              "coordinate_missing":st.get("coordinate_missing",0),
              "mutation_count":sum(1 for r in sub if r.get("mutation_flag")),
              "coverage":(msum[0]["coverage"] if msum else None),
              "metric_count":len(vals),
              "median_angstrom":f(statistics.median(vals)) if vals else None,
              "range_angstrom":[f(min(vals)),f(max(vals))] if vals else None,
              "state_stratified":{k:{"n":len(v),"median":f(statistics.median(v))}
                                  for k,v in sorted(bystate.items())},
              "association_only":True,
              "interpretation_note_en":("descriptive geometry of static experimental structures; "
                "association with source-annotated context, not causation"),
              "interpretation_note_tr":("statik deneysel yapıların betimleyici geometrisi; "
                "kaynak-anotasyonlu bağlamla ilişki, nedensellik değil")})
        pos_rows=[]
        bypos=defaultdict(list)
        for r in fmr: bypos[r["generic_position"]].append(r)
        for g,rr in sorted(bypos.items()):
            ident=Counter(r["residue_identity"] for r in rr if r["residue_identity"])
            pos_rows.append({"generic_position":g,
              "motif_memberships":rr[0]["motif_memberships"],
              "observed":sum(1 for r in rr if r["coordinate_observed"]),
              "canonical":sum(1 for r in rr if r["observation_status"]=="observed_canonical_identity"),
              "noncanonical":sum(1 for r in rr if r["observation_status"]=="observed_noncanonical_identity"),
              "unresolved":sum(1 for r in rr if r["observation_status"] in
                               ("expected_but_unresolved","generic_mapping_unresolved")),
              "residue_identities":dict(ident.most_common(8)),
              "sodium_environment":dict(Counter(r["sodium_environment"] for r in rr))})
        files["motifs.json"]=wj(d/"motifs.json",
            {"schema":"motif_view.schema.json","schema_version":SCHEMA_VERSION,
             "family_id":fid,"motif_layer":"core_class_a","motifs":mrows,"positions":pos_rows,
             "geometry_metrics":geo["distance_metrics"],
             "state_never_derived_from_geometry":True})

        # ---- coverage / reviews / references ----------------------------------------------
        files["coverage.json"]=wj(d/"coverage.json",
            {"schema":"coverage_view","schema_version":SCHEMA_VERSION,"family_id":fid,
             "dimensions":{k:cov[k] for k in ("structure_coverage","receptor_coverage",
               "observation_coverage","generic_contact_coverage","state_coverage",
               "ligand_identity_coverage","site_class_coverage")},
             "counts":{k:cov[k] for k in ("structure_count","analysis_units","unique_receptors",
                                          "unique_ligands","unique_species")},
             "warnings":cov["warnings"],"warning_thresholds":lown["thresholds"]})
        revs=[]
        for u in UNIV:
            if u["pdb_id"] not in fam_pdbs: continue
            a=ADJ.get(u["review_item_id"],{})
            revs.append({"review_item_id":u["review_item_id"],"pdb_id":u["pdb_id"],
              "issue_types":u["issue_types"],"originating_phases":u["originating_phases"],
              "automated_proposal":u["automated_proposal"],
              "evidence_adjudication":a.get("evidence_adjudication"),
              "adjudication_basis":a.get("adjudication_basis"),
              "adjudication_confidence":a.get("adjudication_confidence"),
              "adjudication_sources":a.get("adjudication_sources"),
              "human_curator_decision":("resolved_by_source_verification_and_owner_review"
                if u["review_item_id"] in resolved_reviews else None),
              "human_review_status":("completed" if u["review_item_id"] in resolved_reviews
                                     else "not_started"),
              "human_review_requirement":("not_required" if u["review_item_id"] in resolved_reviews
                                          else u["human_review_requirement"]),
              "source_conflict":any(t.startswith("source_conflict") for t in u["issue_types"])})
        files["reviews.json"]=wj(d/"reviews.json",
            {"schema":"review_view.schema.json","schema_version":SCHEMA_VERSION,"family_id":fid,
             "count":len(revs),
             "human_review_required":sum(1 for r in revs if r["human_review_requirement"]=="required"),
             "unit_of_count":"canonical_review_item",
             "label_en":"Human-review-required evidence items",
             "label_tr":"İnsan incelemesi gereken kanıt kayıtları",
             "adjudication_is_not_human_curation":True,"items":revs})
        family_ccds=sorted({ccd for row in srows for obs in row["observations"]
                            for ccd in obs.get("ligand_components",[]) if ccd in XREF})
        files["evidence.json"]=wj(d/"evidence.json",
            {"schema":"pathway_evidence_collection","schema_version":SCHEMA_VERSION,
             "family_id":fid,"count":sum(len(PE_by_pdb[p]) for p in fam_pdbs),
             "records":[row for p in sorted(fam_pdbs) for row in PE_by_pdb[p]]})
        files["ligand_xrefs.json"]=wj(d/"ligand_xrefs.json",
            {"schema":"ligand_xref_collection","schema_version":SCHEMA_VERSION,
             "family_id":fid,"count":len(family_ccds),
             "records":[XREF[ccd] for ccd in family_ccds]})
        pocket=json.loads((ENRICH/"pocket_detail"/f"{fid}.json").read_text(encoding="utf-8"))
        pocket["structures"]=[current_pocket(r,{x["pdb_id"]:x for x in srows}.get(r["pdb_id"]))
                              for r in pocket["structures"]]
        files["pocket_detail.json"]=wj(d/"pocket_detail.json",
          {"schema":"pocket_detail.schema.json","schema_version":SCHEMA_VERSION,**pocket})
        files["references.json"]=wj(d/"references.json",
            {"schema":"reference_payload.schema.json","schema_version":SCHEMA_VERSION,
             "family_id":fid,
             "structure_sources":[{**SREF[p],
               "rcsb_entry":f"https://www.rcsb.org/structure/{p}",
               "pdb_doi":f"https://doi.org/10.2210/pdb{p}/pdb",
               "gpcrdb_structure":f"https://gpcrdb.org/structure/{p}",
               "superseded":SUPERSEDED_BY.get(p)} for p in sorted(fam_pdbs)]})

        # ---- family summary ---------------------------------------------------------------
        sc=Counter(u["binding_site_class"] for u in fam_units)
        summary={"schema":"family_summary.schema.json","schema_version":SCHEMA_VERSION,
          "family_id":fid,"family_slug":slug,"family_name":node["name"],
          "structure_count":len(fam_s),
          "receptor_count":len({s["receptor_entry_name"] for s in fam_s}),
          "receptor_family_count":len({s["receptor_family_id"] for s in fam_s}),
          "species_count":len({s["species"] for s in fam_s}),
          "analysis_unit_count":len(fam_units),
          "site_class_counts":dict(sc),
          "state_counts":dict(Counter(u["normalized_structural_state"] for u in fam_units)),
          "coordinate_observed_ligand_observations":sum(
            1 for s in fam_s for o in obs_by_pdb[s["pdb_id"]] if o["structure_ligand_id"] in SUMO),
          "annotated_not_observed_observations":sum(
            1 for s in fam_s for o in obs_by_pdb[s["pdb_id"]] if o["structure_ligand_id"] in ANO),
          "apo_count":sum(1 for s in fam_s if s["apo_status"]=="confirmed_apo"),
          "human_review_items":len(revs),
          "human_review_required":sum(1 for r in revs if r["human_review_requirement"]=="required"),
          "coverage":{k:cov[k] for k in ("structure_coverage","receptor_coverage",
            "generic_contact_coverage","state_coverage","site_class_coverage")},
          "warnings":cov["warnings"],
          "unresolved_site_class_observations":sum(
            1 for s in fam_s for o in obs_by_pdb[s["pdb_id"]]
            if LC[o["ligand_entity_id"]]["binding_site_class"]=="unresolved")}
        files["summary.json"]=wj(d/"summary.json",summary)

        man={"schema":"family_manifest.schema.json","schema_version":SCHEMA_VERSION,
             "data_version":DATA_VERSION,"family_id":fid,"family_slug":slug,
             "family_name":node["name"],
             "files":[{"name":k,"url":v["url"],"bytes":v["bytes"],"sha256":v["sha256"],
                       "schema_version":SCHEMA_VERSION,
                       "required":k in ("summary.json","structures.json"),
                       "semantic_role":("family summary" if k=="summary.json" else
                                        "structure index" if k=="structures.json" else
                                        "receptor index" if k=="receptors.json" else
                                        "pocket contact aggregate" if k.startswith("contacts/") else
                                        "polymer interface aggregate" if k.startswith("interfaces/") else
                                        "core motif summary" if k=="motifs.json" else
                                        "coverage and warnings" if k=="coverage.json" else
                                        "evidence and review items" if k in ("reviews.json","evidence.json") else
                                        "ligand database cross-references" if k=="ligand_xrefs.json" else
                                        "residue-level pocket detail" if k=="pocket_detail.json" else
                                        "source links")}
                      for k,v in sorted(files.items())]}
        mm_=wj(d/"manifest.json",man)
        manifests[slug]={"family_id":fid,"manifest":mm_,"files":files,"summary":summary}
        landing_rows.append({"major_family_id":fid,"family_slug":slug,"family_name":node["name"],
          "structure_count":summary["structure_count"],"receptor_count":summary["receptor_count"],
          "receptor_family_count":summary["receptor_family_count"],
          "species_count":summary["species_count"],
          "analysis_unit_count":summary["analysis_unit_count"],
          "coordinate_observed_ligand_observations":summary["coordinate_observed_ligand_observations"],
          "apo_count":summary["apo_count"],"site_class_counts":summary["site_class_counts"],
          "motif_coverage":(msum[0]["coverage"] if msum else None),
          "generic_mapping_coverage":cov["generic_contact_coverage"],
          "human_review_items":summary["human_review_items"],
          "human_review_required":summary["human_review_required"],
          "warnings":cov["warnings"],
          "family_manifest_sha256":mm_["sha256"],
          "family_payload_url":f"families/{slug}/manifest.json"})

    # ------------------------------------------------------------------ global payloads
    G=WEB/"global"
    gfiles={}
    # ---- per-panel structure payloads -----------------------------------------------------
    # One file per transducer panel, carrying the same record shape as the family payloads so a
    # reader can browse "every Gs structure" without loading all eleven families.
    panel_files={}
    for panel,rows_ in sorted(panel_full_rows.items()):
        pslug=panel_slug(panel)
        ordered=sorted(rows_,key=lambda r:(r["family_name"],r["pdb_id"]))
        panel_files[pslug]=wj(WEB/"panels"/pslug/"structures.json",
          {"schema":"structure_index.schema.json","schema_version":SCHEMA_VERSION,
           "panel":panel,"panel_slug":pslug,"count":len(ordered),
           "families":sorted({r["family_slug"] for r in ordered}),
           "structures":ordered})

    # ---- per-pharmacology-class structure payloads ----------------------------------------
    ligand_files={}; ligand_index=[]
    for mode,rows_ in sorted(ligand_full_rows.items()):
        lslug=panel_slug(mode)
        ordered=sorted(rows_,key=lambda r:(r["family_name"],r["pdb_id"]))
        ligand_files[lslug]=wj(WEB/"ligands"/lslug/"structures.json",
          {"schema":"structure_index.schema.json","schema_version":SCHEMA_VERSION,
           "ligand_class":mode,"ligand_class_slug":lslug,"count":len(ordered),
           "families":sorted({r["family_slug"] for r in ordered}),
           "structures":ordered})
        ligand_index.append({"slug":lslug,"label":mode,"structures":len(ordered)})

    gfiles["ligand_classes.json"]=wj(G/"ligand_classes.json",
      {"schema":"ligand_classes","schema_version":SCHEMA_VERSION,
       "classes":sorted(ligand_index,key=lambda r:(-r["structures"],r["label"]))})

    gfiles["panels.json"]=wj(G/"panels.json",
      {"schema":"panels.schema.json","schema_version":SCHEMA_VERSION,
       "source_freeze":"enrichment-1.0.0",
       "structure_index":sorted(panel_structure_rows,key=lambda r:(r["family_name"],r["pdb_id"])),
       **PANEL_STATS})
    gfiles["landing.json"]=wj(G/"landing.json",
      {"schema":"landing.schema.json","schema_version":SCHEMA_VERSION,
       "families":sorted(landing_rows,key=lambda r:-r["structure_count"]),
       "taxonomy_source":"data/normalized/class_a_taxonomy.json",
       "family_count":len(landing_rows)})
    gfiles["search_index.json"]=wj(G/"search_index.json",
      {"schema":"global_search_index","schema_version":SCHEMA_VERSION,
       "count":len(search_rows),"structures":sorted(search_rows,key=lambda r:r["pdb_id"])})
    gfiles["cross_family_summary.json"]=wj(G/"cross_family_summary.json",
      {"schema":"cross_family_summary","schema_version":SCHEMA_VERSION,
       "comparison_rule_en":("Cross-family comparison is only valid within one binding-site "
         "class, at one threshold, one weighting, one mutation cohort and one state "
         "stratification."),
       "comparison_rule_tr":("Aileler arası karşılaştırma yalnız tek bir bağlanma-bölgesi sınıfı, "
         "tek eşik, tek ağırlıklandırma, tek mutasyon kohortu ve tek durum tabakalaması içinde "
         "geçerlidir."),
       "incompatible_message_en":("These summaries use different biological objects and "
         "denominators and cannot be combined in one contact-consensus comparison."),
       "incompatible_message_tr":("Bu özetler farklı biyolojik nesneler ve paydalar kullanır; "
         "tek bir temas-konsensüs karşılaştırmasında birleştirilemez."),
       "by_site_class_url":"site_class_positions.json",
       "site_class_families":{l["group_key"][1]:[] for l in LAY["by_major_family"]} and
         {sc:sorted({l["group_key"][0] for l in LAY["by_major_family"] if l["group_key"][1]==sc})
          for sc in {l["group_key"][1] for l in LAY["by_major_family"]}}})
    gfiles["site_class_positions.json"]=wj(G/"site_class_positions.json",
      {"schema":"cross_family_positions","schema_version":SCHEMA_VERSION,
       "by_site_class":LAY["by_site_class"],
       "by_major_family":LAY["by_major_family"]})
    gfiles["motif_catalogue.json"]=wj(G/"motif_catalogue.json",
      {"schema":"motif_catalogue","schema_version":SCHEMA_VERSION,
       "layer":"core_class_a_motifs","motifs":core["motifs"],
       "all_positions":core["all_positions"],
       "identity_rule_en":core["identity_rule"],"overlap_rule_en":core["overlap_rule"],
       "geometry_metrics":geo["distance_metrics"],
       "dihedral_positions":geo["dihedral_metrics"]["positions"],
       "family_candidate_layer_active":False})
    gfiles["sources.json"]=wj(G/"sources.json",
      {"schema":"sources","schema_version":SCHEMA_VERSION,"sources":srcv["sources"],
       "licences":[{"provider":s["provider"] if isinstance(s,dict) and "provider" in s else k,
                    "status":s.get("status") if isinstance(s,dict) else None}
                   for k,s in [(k,v) for k,v in lic["sources"][0].items()][:0]] or
                  [{"provider":s["provider"],"status":s["status"],
                    "licence":s.get("licence") or s.get("owner_provided_values"),
                    "verification_method":s["verification_method"],
                    "blocks_phase_2":s["blocks_blocks"] if False else s["blocks_phase_2"]}
                   for s in lic["sources"]],
       "release_gates":lic["release_gates_still_open"],
       # Per-source role, fields used, licence and what this project did with the data.
       "source_roles":json.loads((ROOT/"config/enrichment/source_roles.json")
                                 .read_text(encoding="utf-8"))["sources"]})
    # Chemistry is keyed on the chemical component and loaded only when a ligand filter is
    # first used, so the landing payload is unchanged.
    chem=json.loads((ENRICH/"ligand_chemistry.json").read_text(encoding="utf-8"))
    gfiles["ligand_chemistry.json"]=wj(G/"ligand_chemistry.json",chem)
    # Fetched only when a reader opens the similarity search, so it does not weigh on a
    # visit that never uses it.
    fps=json.loads((ENRICH/"ligand_fingerprints.json").read_text(encoding="utf-8"))
    # Where each component is actually seen. A similarity hit is only useful if it leads to the
    # structures carrying it, so every record names the family to open and a representative
    # entry, sharpest first.
    seen={}; by_structure={}
    for fam_dir in sorted((WEB/"families").glob("*/structures.json")):
        slug=fam_dir.parent.name
        for row in json.loads(fam_dir.read_text(encoding="utf-8"))["structures"]:
            for obs in row.get("observations") or []:
                for code in obs.get("ligand_components") or []:
                    entry=seen.setdefault(code,{})
                    bucket=entry.setdefault(slug,[])
                    bucket.append((row.get("resolution") if row.get("resolution") is not None else 99,
                                   row["pdb_id"]))
                    codes=by_structure.setdefault(row["pdb_id"],[])
                    if code not in codes: codes.append(code)
    chem_names={r["ccd"]:(r.get("name") or "") for r in chem.get("records",[])}
    chem_smiles={r["ccd"]:(r.get("raw_smiles") or "") for r in chem.get("records",[])}
    chem_scaffold={r["ccd"]:(r.get("scaffold") or "") for r in chem.get("records",[])}
    for record in fps.get("records",[]):
        record["name"]=chem_names.get(record["ccd"],"")
        # Carried so a hit can be drawn beside the query and their shared ring system marked,
        # without a second payload for what is already computed.
        record["smiles"]=chem_smiles.get(record["ccd"],"")
        record["scaffold"]=chem_scaffold.get(record["ccd"],"")
        places=seen.get(record["ccd"]) or {}
        record["seen_in"]=[{"family":slug,
                            "structures":len(rows),
                            "pdb_id":sorted(rows)[0][1]}
                           for slug,rows in sorted(places.items(), key=lambda kv:-len(kv[1]))]
    # Which components each deposition holds, so a reader can name a PDB entry and have its
    # ligand taken as the query. The viewer bundle does not carry the component codes.
    fps["by_structure"]=dict(sorted(by_structure.items()))
    gfiles["ligand_fingerprints.json"]=wj(G/"ligand_fingerprints.json",fps)
    motif_search=ROOT/"data/intermediate/phase5/motif_search.json"
    if motif_search.is_file():
        ms=json.loads(motif_search.read_text(encoding="utf-8"))
        # The index is built from Phase 4 by build_motif_search.py. A copy left over from an
        # earlier universe is not this build's index, so it stops the build rather than ship.
        motif_pdbs={json.loads(l)["pdb_id"] for l in
                    (P4/"motif_residues.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
        motif_pdbs&=set(S)
        if set(ms["structures"])!=motif_pdbs:
            raise SystemExit(f"motif_search.json covers {len(ms['structures'])} structures, Phase 4 "
                             f"motif residues {len(motif_pdbs)}: rebuild it with build_motif_search.py")
        gfiles["motif_search.json"]=wj(G/"motif_search.json",ms)
    gfiles["chemistry_catalog.json"]=wj(G/"chemistry_catalog.json",
      json.loads((ROOT/"config/enrichment/chemistry_catalog.json").read_text(encoding="utf-8")))
    gfiles["ligand_chemistry_audit.json"]=wj(G/"ligand_chemistry_audit.json",
      json.loads((ENRICH/"ligand_chemistry_audit.json").read_text(encoding="utf-8")))

    # The public release this build is. The code licence and the concept DOI were decided after
    # this generator was written, and it went on publishing "pending" and "no DOI" while the README
    # and CITATION.cff said otherwise. The version DOI is minted when Zenodo archives the release.
    RELEASE={"version":"0.2.0",
      "code_licence":"PolyForm Noncommercial 1.0.0",
      "code_licence_url":"https://polyformproject.org/licenses/noncommercial/1.0.0",
      "doi_concept":"10.5281/zenodo.21901790","doi_version":None,
      "doi_note_en":("The concept DOI resolves to the most recent release. A version DOI naming "
                     "this release exactly is minted when it is archived."),
      "doi_note_tr":("Kavram DOI'si en güncel sürüme çözülür. Bu sürümü tam olarak gösteren sürüm "
                     "DOI'si, sürüm arşivlendiğinde oluşturulur.")}
    gfiles["references.json"]=wj(G/"references.json",
      {"schema":"reference_payload.schema.json","schema_version":SCHEMA_VERSION,
       "atlas":{"title":"Class A GPCR Atlas","version":RELEASE["version"],
                "doi":RELEASE["doi_concept"],"doi_note_en":RELEASE["doi_note_en"],
                "doi_note_tr":RELEASE["doi_note_tr"]},
       "database_citations":DB_CITATIONS,
       "pdb_doi_pattern":"https://doi.org/10.2210/pdb{PDB_ID}/pdb"})
    gfiles["release_metadata.json"]=wj(G/"release_metadata.json",
      {"schema":"release_metadata","schema_version":SCHEMA_VERSION,
       "phase":5,"pre_release":True,
       "pre_release_notice_en":("This is a pre-release research build. Some evidence items still "
         "require human review."),
       "pre_release_notice_tr":("Bu bir ön-sürüm araştırma derlemesidir. Bazı kanıt kayıtları "
         "hâlâ insan incelemesi gerektirmektedir."),
       **RELEASE,
       "release_gates":lic["release_gates_still_open"],
       "data_freeze":"phase4+enrichment","data_version":DATA_VERSION})
    total_hr=sum(1 for u in UNIV if u["human_review_requirement"]=="required" and
                 u["review_item_id"] not in resolved_reviews)
    gm={"schema":"global_manifest.schema.json","schema_version":SCHEMA_VERSION,
      "atlas_title":"Class A GPCR Atlas","version":"5.0.0-pre","phase":5,"pre_release":True,
      "data_version":DATA_VERSION,"data_freeze_phase":"phase4+enrichment",
      "phase4_manifest_hash":content_sha256(json.loads(
        (ROOT/"releases/phase4/OUTPUT_MANIFEST.json").read_text(encoding="utf-8"))),
      "enrichment_freeze_hash":hashlib.sha256((ENRICH/"freeze.json").read_bytes()).hexdigest(),
      "schema_versions":{"payloads":SCHEMA_VERSION},
      "families":[{"family_id":r["major_family_id"],"slug":r["family_slug"],
                   "name":r["family_name"],"manifest_url":r["family_payload_url"],
                   "manifest_sha256":r["family_manifest_sha256"],
                   "manifest_bytes":manifests[r["family_slug"]]["manifest"]["bytes"],
                   "payload_bytes":sum(v["bytes"] for v in manifests[r["family_slug"]]["files"].values())}
                  for r in sorted(landing_rows,key=lambda x:-x["structure_count"])],
      "family_count":len(landing_rows),
      "structure_bundle_base":"structures/",
      "global_files":{k:v for k,v in dict(gfiles,**side_files(G)).items()},
      # Panel payloads are listed so the loader can resolve them and the integrity check
      # covers them like every other payload.
      "panel_files":panel_files,
      "ligand_files":ligand_files,
      "source_versions":srcv["sources"],
      "review_warning_count":total_hr,
      "review_warning_unit":"canonical_review_item",
      "licence_gates":lic["release_gates_still_open"],
      "supported_languages":["tr","en"],"supported_themes":["grey","dark"],
      "totals":{"structures":len(S),"aggregation_units":len(U),
                "aggregate_records_phase4":len(PREV),
                "aggregate_records_represented":total_prev}}
    gfiles["manifest.json"]=wj(G/"manifest.json",gm)
    (ROOT/"data/intermediate/phase5"/"_payload_build.json").write_text(json.dumps(
      {"families":{k:{"files":len(v["files"]),
                      "bytes":sum(x["bytes"] for x in v["files"].values())}
                   for k,v in manifests.items()},
       "global_bytes":sum(v["bytes"] for v in gfiles.values()),
       "aggregate_records_represented":total_prev,
       "aggregate_records_phase4":len(PREV)},indent=1),encoding="utf-8")
    print(json.dumps({"families":len(manifests),
      "global_bytes":sum(v["bytes"] for v in gfiles.values()),
      "family_bytes_total":sum(sum(x["bytes"] for x in v["files"].values()) for v in manifests.values()),
      "largest_family":max(((k,sum(x["bytes"] for x in v["files"].values())) for k,v in manifests.items()),
                           key=lambda t:t[1]),
      "aggregate_records_represented":total_prev,"phase4_records":len(PREV),
      "match":total_prev==len(PREV)},indent=1))
    return 0
if __name__=="__main__": raise SystemExit(main())
