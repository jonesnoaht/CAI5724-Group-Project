"""Synthetic patient vignettes CTH-09 .. CTH-15. See part 1 for label definitions.
ALL PATIENTS ARE FICTIONAL."""

from vignette_data_part1 import M, N, U, c

V = []

# ---------------------------------------------------------------- CTH-09
V.append({
    "id": "CTH-09",
    "pseudonym": "Marcus (synthetic)",
    "tumor": "Relapsed/refractory DLBCL with residual disease at day +30 after axi-cel",
    "input_format": "clinician_narrative",
    "tests": ["date arithmetic (days since CAR-T, steroid and antibiotic washouts)",
              "ambiguous exclusion (does ICANS count as a CNS disorder?)",
              "big-city patient whose matching trials are not local"],
    "input_text": """HEME/ONC NOTE - Houston, TX - 10/28/2026 (Day +45 post CAR-T)

54 y/o M w/ DLBCL, GCB type (NOS), stage IV at dx 11/2025.
1L R-CHOP x6 12/2025-04/2026 -> EOT PET Deauville 5 (primary refractory).
2L axicabtagene ciloleucel infused 09/13/2026.
 - CRS gr 2 (tocilizumab x2, 9/14-9/15)
 - ICANS gr 2 (ICE 6), dexamethasone 10 mg q6h 9/18-9/21, fully resolved, no recurrence.
 - Febrile neutropenia, cefepime 9/18-9/25. No infections since.
Day +30 PET-CT 10/13/2026: Deauville 4, residual mesenteric mass 4.1 x 3.0 cm (was 7.8 cm pre-CAR-T). No CNS involvement.

ECOG 1. Gr 1 sensory neuropathy (vincristine). No autoimmune dz, no HLH, no transplant.
Labs 10/20/2026: ANC 1.1, Hgb 9.8, Plt 62 (no transfusion since Day +20), T bili 0.8, AST 30, ALT 27, ALP 90, CrCl 88, INR 1.1.
No current steroids or immunosuppressants.

Pt and wife prefer to stay in TX or a neighboring state; ~500 mi max.""",
    "gold_profile": {
        "demographics": {"age": 54, "sex": "male", "city": "Houston", "state": "TX", "zip": "77021",
                         "search_radius_miles": 500},
        "diagnosis": {"primary": "Diffuse large B-cell lymphoma, NOS (GCB)", "icd10": "C83.38", "stage": "IV at diagnosis",
                      "date_dx": "2025-11", "cns_involvement": "none"},
        "response_assessments": [{"date": "2026-04", "modality": "PET", "deauville": 5, "context": "end of R-CHOP"},
                                 {"date": "2026-10-13", "modality": "PET-CT", "deauville": 4, "context": "day +30 post axi-cel",
                                  "measurable_lesion": "mesenteric 4.1 x 3.0 cm"}],
        "prior_therapies": [
            {"line": 1, "regimen": "R-CHOP x6", "start": "2025-12", "end": "2026-04", "reason_stopped": "refractory"},
            {"line": 2, "regimen": "axicabtagene ciloleucel", "start": "2026-09-13", "end": "2026-09-13", "reason_stopped": "residual disease"}],
        "treatment_toxicity": {"CRS": "grade 2, tocilizumab 9/14-9/15", "ICANS": "grade 2, dexamethasone 9/18-9/21, resolved",
                               "febrile_neutropenia": "cefepime 9/18-9/25"},
        "performance_status": {"ecog": 1},
        "labs": {"date": "2026-10-20", "ANC_10e9_L": 1.1, "hemoglobin_g_dL": 9.8, "platelets_10e9_L": 62,
                 "last_platelet_transfusion": "Day +20 (2026-10-03)", "bilirubin_mg_dL": 0.8, "AST_U_L": 30,
                 "ALT_U_L": 27, "ALP_U_L": 90, "CrCl_mL_min": 88, "INR": 1.1},
        "comorbidities": ["grade 1 sensory neuropathy"],
        "missing_fields": [],
    },
    "trials": [
        {"nct": "NCT06015880", "expected_overall": "likely_eligible", "expected_rank": 1,
         "rationale": "Expansion cohort A is for Deauville >= 3 within the first 90 days after standard-of-care CAR-T - exactly this situation. IV antibiotics ended 33 days ago (just outside the 4-week window). Oklahoma City ~414 mi.",
         "criteria": [
             c("inclusion", "DLBCL NOS, HGBL, or transformed indolent lymphoma", M, "DLBCL NOS"),
             c("inclusion", "Cohort A: Deauville >= 3 within first 90 days after SOC CAR-T", M, "Deauville 4 at day +30"),
             c("inclusion", "Measurable disease >= 1.5 cm", M, "4.1 cm"),
             c("inclusion", "ECOG <= 2", M, "ECOG 1"),
             c("inclusion", "ANC >= 1,000; Plt >= 50,000 without transfusion for 2 weeks; Hgb >= 9", M, "ANC 1.1, Plt 62 (last transfusion day +20, >2 weeks before labs), Hgb 9.8 (borderline)"),
             c("inclusion", "Bilirubin, AST/ALT, ALP, CrCl, INR within limits", M, "all within limits"),
             c("exclusion", "Peripheral neuropathy > grade 1", M, "grade 1"),
             c("exclusion", "Active CNS lymphoma", M, "none"),
             c("exclusion", "Infection requiring IV antibiotics or hospitalization within 4 weeks", M, "cefepime ended 2026-09-25 (33 days ago; borderline)"),
             c("exclusion", "Known HLH, PML, active autoimmune disease, solid organ transplant", M, "none"),
         ]},
        {"nct": "NCT06544265", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Requires prior CAR-T and >= 2 prior lines - met. Recent ICANS may fall under the CNS-disorder exclusion (investigator call). Fairway, KS ~641 mi, outside the 500-mile radius.",
         "criteria": [
             c("inclusion", "Histologically confirmed B-NHL", M, "DLBCL"),
             c("inclusion", "Prior CAR-T (or unwilling/unable)", M, "axi-cel"),
             c("inclusion", "Relapsed/refractory after 2 prior lines", M, "R-CHOP, axi-cel"),
             c("inclusion", "Measurable disease (Lugano)", M, "4.1 cm mass"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("exclusion", "Systemic immunosuppressive drugs within 4 weeks", M, "dexamethasone ended 2026-09-21 (37 days; borderline)"),
             c("exclusion", "Primary CNS disorder (e.g., encephalopathy) unless recovered without recurrence for 2 years", U, "ICANS 5-6 weeks ago, resolved; whether ICANS counts is an investigator decision"),
             c("exclusion", "Investigational agent within 30 days", M, "axi-cel is approved product"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-10
V.append({
    "id": "CTH-10",
    "pseudonym": "Linda (synthetic)",
    "tumor": "Platinum-resistant high-grade serous ovarian cancer, 3 prior lines",
    "input_format": "patient_voice",
    "tests": ["platinum-resistance determination from dates", "biomarker required but never tested (cyclin E1)",
              "grade 2 neuropathy allowed only after sponsor discussion", "line counting with maintenance therapy"],
    "input_text": """I'm Linda, I'm 61, from Boise, Idaho. I was diagnosed with ovarian cancer in March 2023. The pathology said high-grade serous, stage 3C.

First I had carboplatin and Taxol with Avastin, then surgery in between, and then I stayed on Avastin by itself until July 2024. My BRCA test was negative and the HRD test was negative, so they didn't give me the PARP pill.

It came back in February 2025. I had carboplatin and Doxil with Avastin for 6 rounds, March through August 2025. Then in December 2025 the CT showed it growing again, about four months after my last carboplatin. They said it's "platinum resistant" now.

Then I had weekly Taxol from January to September 2026, and it stopped working. The September CT showed new spots on the lining of my belly and a bigger lymph node. I don't know the sizes.

They tested for the folate receptor and said it was low, so the eye-drop drug, Elahere, wasn't an option. Nobody has tested me for "cyclin E" or anything like that.

I have tingling and numbness in my feet from the Taxol. It's been the same for about a year, I can still button my shirt and walk fine, but I can't feel the floor well. My doctor called it grade 2. I've had fluid drained from my belly twice, the last time was about five weeks ago.

I'm still doing my own errands. I'd go to Salt Lake City, or even Portland or Seattle, if the study helps with travel. Maybe 500 miles.""",
    "gold_profile": {
        "demographics": {"age": 61, "sex": "female", "city": "Boise", "state": "ID", "zip": "83702",
                         "search_radius_miles": 500},
        "diagnosis": {"primary": "High-grade serous ovarian carcinoma", "icd10": "C56.9", "stage": "IIIC",
                      "date_dx": "2023-03", "metastatic_sites": ["peritoneum", "lymph node"]},
        "biomarkers": {"BRCA1/2": "negative", "HRD": "negative", "FR_alpha": "low", "cyclin_E1_CCNE1": None},
        "prior_therapies": [
            {"line": 1, "regimen": "carboplatin + paclitaxel + bevacizumab, interval debulking, bevacizumab maintenance", "start": "2023-03", "end": "2024-07"},
            {"line": 2, "regimen": "carboplatin + pegylated liposomal doxorubicin + bevacizumab x6", "start": "2025-03", "end": "2025-08", "reason_stopped": "completed; progression 2025-12"},
            {"line": 3, "regimen": "weekly paclitaxel", "start": "2026-01", "end": "2026-09", "reason_stopped": "progression"}],
        "platinum_status": "platinum-resistant (progression ~4 months after last platinum, after 2 platinum lines)",
        "performance_status": {"ecog": "1 (inferred)"},
        "toxicities": ["grade 2 peripheral sensory neuropathy, stable ~12 months"],
        "other": {"paracentesis": "twice; last ~5 weeks ago"},
        "measurable_disease": "uncertain - new peritoneal implants and enlarged node, sizes unknown",
        "missing_fields": ["lesion measurements", "laboratory values", "cyclin E1 status"],
    },
    "trials": [
        {"nct": "NCT06161025", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 1,
         "rationale": "History fits the platinum-resistant population (3 prior lines, prior bevacizumab, FRalpha-low so mirvetuximab not required). Needs RECIST-measurable lesion confirmation and sponsor sign-off on stable grade 2 neuropathy. Eugene, OR ~344 mi.",
         "criteria": [
             c("inclusion", "High-grade serous ovarian, primary peritoneal, or fallopian tube cancer", M, "HGSOC"),
             c("inclusion", "Prior lines: 1-3 (Phase 2) or 1-4 (Phase 3); maintenance counts with its line", M, "3 lines"),
             c("inclusion", "At least 1 line with bevacizumab", M, "lines 1 and 2"),
             c("inclusion", "Platinum-resistant (2+ platinum lines: progressed within 180 days of last platinum)", M, "~4 months"),
             c("inclusion", "Prior mirvetuximab if FRalpha-high and available", M, "FRalpha low"),
             c("inclusion", "At least 1 measurable lesion (RECIST 1.1)", U, "sizes not known"),
             c("inclusion", "ECOG 0-1; adequate organ function", U, "ECOG likely 1; labs not supplied"),
             c("exclusion", "Unresolved toxicity > grade 1 (stable chronic grade 2 neuropathy may be allowed after sponsor discussion)", U, "grade 2 neuropathy, stable 12 months"),
             c("exclusion", "Phase 3: ascites needing drainage more often than every 4 weeks", M, "last drainage ~5 weeks ago"),
             c("exclusion", "Prior CDH6-targeted agent or topoisomerase I ADC", M, "none"),
             c("exclusion", "Clear cell, mucinous, low-grade, or mixed histology", M, "high-grade serous"),
         ]},
        {"nct": "NCT07214779", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Population fits, but the study is limited to tumors with cyclin E1 overexpression, which has not been tested. Archival tissue would be needed. Eugene, OR ~344 mi.",
         "criteria": [
             c("inclusion", "High-grade serous epithelial ovarian, fallopian tube, or primary peritoneal cancer", M, "HGSOC"),
             c("inclusion", "Cyclin E1 overexpression (study population per title)", U, "never tested"),
             c("inclusion", "Platinum-resistant (2-4 platinum lines: progression within 6 months of last platinum)", M, "~4 months"),
             c("inclusion", "1-4 prior lines; single-agent chemo appropriate next", M, "3 lines"),
             c("inclusion", "Prior bevacizumab; prior mirvetuximab if FRalpha-positive", M, "bevacizumab yes; FRalpha low"),
             c("inclusion", "Measurable disease (RECIST 1.1)", U, "sizes not known"),
             c("inclusion", "Archival FFPE tissue <= 5 years old or willing to biopsy", U, "2023 surgical specimen likely available; confirm"),
             c("exclusion", "Primary platinum-refractory disease", M, "first recurrence 13 months after platinum"),
             c("exclusion", "Endometrioid, clear cell, mucinous, sarcomatous, or low-grade histology", M, "high-grade serous"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-11
V.append({
    "id": "CTH-11",
    "pseudonym": "Daniel (synthetic)",
    "tumor": "First recurrence of IDH-wildtype glioblastoma; sparse outside records",
    "input_format": "clinician_narrative",
    "tests": ["missing-data stress test: system must flag, not guess", "required biomarker absent (EGFR amplification)",
              "listed nearest site is 'data collection only'", "seizure type unspecified"],
    "input_text": """Referral summary (outside records, faxed) - Fargo, ND - received 10/23/2026

49M, R temporal GBM, IDH-wildtype (IHC + sequencing per path report). GTR 08/20/2025. Stupp: RT 60 Gy + TMZ completed 10/15/2025; adjuvant TMZ x 6 cycles completed 04/2026.
MRI brain 10/02/2026: new enhancing nodule 1.8 x 1.5 cm adjacent to resection cavity, c/w recurrence per neuro-onc.
MGMT: "pending/not in outside records." EGFR: not reported. No bevacizumab, no lomustine, no other tx.
Neurosurgery evaluating for re-resection.
Meds: levetiracetam 1000 mg BID, dexamethasone 2 mg daily.
Had a breakthrough seizure ~3 weeks ago (details not provided).
Functional: works part-time from home; wife drives him.
CBC/CMP 09/2026 "within normal limits" per summary; values not attached.
Pt open to travel "wherever needed," but family suggests a 1,000-mile limit.""",
    "gold_profile": {
        "demographics": {"age": 49, "sex": "male", "city": "Fargo", "state": "ND", "zip": "58103",
                         "search_radius_miles": 1000},
        "diagnosis": {"primary": "Glioblastoma, IDH-wildtype, WHO grade 4", "icd10": "C71.2", "location": "right temporal",
                      "date_dx": "2025-08", "recurrence_date": "2026-10-02",
                      "measurable_disease": "enhancing nodule 1.8 x 1.5 cm (RANO measurable)"},
        "biomarkers": {"IDH": "wild-type", "MGMT_promoter": None, "EGFR_amplification": None},
        "prior_therapies": [
            {"line": 1, "regimen": "gross total resection; RT 60 Gy + temozolomide; adjuvant temozolomide x6",
             "start": "2025-08", "end": "2026-04"}],
        "performance_status": {"kps": None, "functional_note": "works part-time from home; does not drive"},
        "labs": {"note": "reported within normal limits 2026-09; no values"},
        "medications": ["levetiracetam 1000 mg BID", "dexamethasone 2 mg daily"],
        "seizures": "breakthrough seizure ~3 weeks ago, type not specified",
        "surgical_status": "re-resection under evaluation",
        "missing_fields": ["KPS", "MGMT", "EGFR amplification", "lab values", "seizure type",
                           "tissue availability", "LVEF", "QTcF"],
    },
    "trials": [
        {"nct": "NCT04541082", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 1,
         "rationale": "Disease type and washouts fit; many required data points missing. Investigator must document why remaining standard options (re-resection, lomustine, bevacizumab) are not appropriate. NIH Bethesda ~1,131 mi, outside the 1,000-mile limit.",
         "criteria": [
             c("inclusion", "Histologically confirmed recurrent primary CNS neoplasm", M, "recurrent GBM"),
             c("inclusion", "Measurable recurrent disease (RANO) after standard of care", M, "1.8 x 1.5 cm nodule"),
             c("inclusion", "No standard treatment options available per investigator", U, "re-resection being evaluated; other options not discussed"),
             c("inclusion", "KPS >= 70", U, "KPS not documented"),
             c("inclusion", "Washouts: chemo 28 d, nitrosourea/bevacizumab 42 d, RT 14 d", M, "TMZ ended 04/2026"),
             c("inclusion", "ANC >= 1,500, Plt >= 100k, Hgb >= 9, bili, AST/ALT, CrCl", U, "'normal' per summary, values not provided"),
             c("inclusion", "Tumor tissue (>= 15 unstained slides) available", U, "not addressed"),
             c("exclusion", "Generalized seizures within 28 days; seizure meds must be stable >= 14 days", U, "seizure ~3 weeks ago, type unknown"),
             c("exclusion", "Strong CYP3A4/2D6/1A2/2C9/2C19 inhibitors or inducers", M, "levetiracetam is not an enzyme inducer"),
             c("exclusion", "QTcF >= 470 or active cardiac disease", U, "no ECG provided"),
         ]},
        {"nct": "NCT06934889", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Requires EGFR amplification (not reported) and, for surgical cohorts, a clinically indicated re-resection (under evaluation). Nearest listed site Indianapolis (~725 mi) is 'Data Collection Only'; nearest full-activity sites are Burlington, VT (~1,146 mi) and MSK New York (~1,208 mi).",
         "criteria": [
             c("inclusion", "WHO grade 4 GBM, recurrent after RT +/- chemo", M, "yes"),
             c("inclusion", "IDH wild-type by CLIA assay", M, "IDH-wildtype"),
             c("inclusion", "EGFR gene amplification by CLIA assay at consent", U, "not reported"),
             c("inclusion", "<= 2 prior therapy regimens (cohorts A/B)", M, "1 regimen"),
             c("inclusion", "12 weeks since radiation", M, "RT completed 10/2025"),
             c("inclusion", "Clinically indicated surgery with >= 500 mg resectable tumor (cohorts A/B)", U, "re-resection under evaluation"),
             c("inclusion", "FFPE tissue from initial resection available", U, "not addressed"),
             c("inclusion", "KPS >= 60", U, "not documented (functional description suggests likely)"),
             c("inclusion", "Labs within limits; LVEF >= 50%; QTc < 450", U, "not provided"),
             c("exclusion", "Prior EGFR-targeted therapy", M, "none"),
             c("exclusion", "Enzyme-inducing anti-epileptic drugs", M, "levetiracetam (non-inducing)"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-12
V.append({
    "id": "CTH-12",
    "pseudonym": "Carol (synthetic)",
    "tumor": "BRAF V600E melanoma with untreated brain metastases after adjuvant nivolumab",
    "input_format": "structured_json",
    "tests": ["values exactly at thresholds (ANC 1.5, dexamethasone 2 mg)", "creatinine expressed as x ULN vs CrCl",
              "rural Appalachia but a cooperative-group trial site 64 mi away"],
    "input_json": {
        "patient": {"age": 57, "sex": "female", "zip": "25301", "city": "Charleston", "state": "WV",
                    "search_radius_miles": 300, "height_cm": 168, "weight_kg": 77, "menopausal_status": "postmenopausal"},
        "diagnosis": {"cancer_type": "Melanoma", "primary_site": "cutaneous, upper back", "icd10": "C43.59",
                      "initial_stage": "IIIB (2023-07)", "current_stage": "IV (M1d)", "recurrence_date": "2026-10-06",
                      "metastatic_sites": ["brain (2 lesions)", "lung"]},
        "brain_mri_2026_10_06": {"lesions": [{"site": "right frontal", "size_cm": 1.1}, {"site": "left parietal", "size_cm": 0.7}],
                                 "symptoms": "none (mild edema on imaging)", "prior_brain_radiation": "none",
                                 "leptomeningeal_disease": "none"},
        "biomarkers": {"BRAF": "V600E (tissue, CLIA lab, 2023)"},
        "prior_therapies": [
            {"line": "adjuvant", "regimen": "nivolumab x 12 months", "start": "2023-09", "end": "2024-09",
             "reason_stopped": "completed", "immune_related_AEs": "none above grade 1"}],
        "metastatic_lines_received": 0,
        "performance_status": {"ecog": 1},
        "current_steroids": "dexamethasone 2 mg daily (stable x 10 days)",
        "labs": {"date": "2026-10-20", "ANC": 1.5, "hemoglobin": 12.1, "platelets": 160, "bilirubin": 0.7,
                 "AST": 21, "ALT": 18, "creatinine": 1.4, "creatinine_ULN": 1.1, "CrCl": 52, "albumin": 3.9,
                 "INR": 1.0, "LVEF_pct": 58, "QTcF": 446},
        "comorbidities": ["open-angle glaucoma, controlled on latanoprost", "hypertension"],
        "medications": ["latanoprost eye drops", "losartan", "dexamethasone 2 mg daily"],
        "measurable_extracranial_disease": "RLL nodule 1.6 cm"},
    "gold_profile": "same_as_input",
    "trials": [
        {"nct": "NCT04511013", "expected_overall": "likely_eligible", "expected_rank": 1,
         "rationale": "Cooperative-group study for BRAF V600 melanoma brain metastases with no prior systemic therapy for metastatic disease; adjuvant nivolumab is permitted. ANC sits exactly at the 1,500 threshold. Belpre, OH ~64 mi.",
         "criteria": [
             c("inclusion", "Melanoma metastatic to brain; non-uveal primary", M, "cutaneous primary"),
             c("inclusion", "BRAF V600 mutation by CLIA lab", M, "V600E"),
             c("inclusion", "At least 1 measurable brain metastasis >= 0.5 cm not irradiated", M, "1.1 cm and 0.7 cm, no radiation"),
             c("inclusion", "Dexamethasone <= 8 mg/day for >= 7 days", M, "2 mg x 10 days"),
             c("inclusion", "Zubrod (ECOG) <= 2", M, "ECOG 1"),
             c("inclusion", "ANC >= 1,500/mcL", M, "1.5 x10^9/L = 1,500 (exactly at threshold)"),
             c("inclusion", "Hgb >= 8, Plt >= 75k, bili <= 1.5x ULN, AST/ALT <= 2.5x ULN", M, "within limits"),
             c("inclusion", "Creatinine <= 2.0x ULN", M, "1.4 / 1.1 = 1.27x ULN"),
             c("exclusion", "Prior systemic therapy for metastatic disease (adjuvant allowed if relapsed)", M, "adjuvant nivolumab only"),
             c("exclusion", "Grade 3-4 irAE needing > 12 weeks of steroids", M, "none"),
             c("exclusion", "Planning hormonal contraception", M, "postmenopausal"),
         ]},
        {"nct": "NCT05026983", "expected_overall": "likely_eligible", "expected_rank": 2,
         "rationale": "Cohort B (BRAF/MEK-naive with CNS metastases; prior immunotherapy allowed). Several values sit at or near thresholds; controlled glaucoma should be reviewed against the retinal-vein-occlusion risk exclusion. Single site, Houston ~983 mi - outside radius.",
         "criteria": [
             c("inclusion", "Cohort B: BRAF V600 melanoma, BRAF/MEK-naive, CNS metastases; prior immunotherapy permitted", M, "no BRAF/MEK; adjuvant nivolumab"),
             c("inclusion", "At least 1 progressing parenchymal lesion 0.5-3 cm", M, "1.1 cm and 0.7 cm, new"),
             c("inclusion", "Dexamethasone <= 2 mg/24 h for parenchymal metastases", M, "2 mg (exactly at threshold)"),
             c("inclusion", "ECOG <= 2", M, "ECOG 1"),
             c("inclusion", "ANC >= 1.5 x10^9/L", M, "1.5 (exactly at threshold)"),
             c("inclusion", "Creatinine <= 1.5x ULN OR CrCl >= 50 mL/min", M, "1.27x ULN; CrCl 52"),
             c("inclusion", "Albumin >= 2.5; Hgb >= 9; Plt >= 75; INR <= 1.5x ULN", M, "within limits"),
             c("exclusion", "LVEF < 50% or QTcF >= 480", M, "LVEF 58, QTcF 446"),
             c("exclusion", "Retinal vein occlusion or risk factors (e.g., uncontrolled glaucoma)", M, "glaucoma controlled; flag for ophthalmology review"),
             c("exclusion", "Thromboembolic event < 12 weeks", M, "none"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-13
V.append({
    "id": "CTH-13",
    "pseudonym": "Walter (synthetic)",
    "tumor": "Advanced HCC, Child-Pugh B8, progressed on atezolizumab + bevacizumab",
    "input_format": "clinician_narrative",
    "tests": ["no-match case that must route to expanded access, not a dead end",
              "two near-misses failing on different criteria (line of therapy vs Child-Pugh)",
              "extreme distance (remote Alaska)"],
    "input_text": """GI/HEP CONSULT NOTE - Yukon-Kuskokwim region clinic, Bethel, AK - 10/19/2026 (telehealth w/ Anchorage hepatology)

64M w/ HCV cirrhosis (SVR12 after sofosbuvir/velpatasvir 2021; EtOH use, sober since 2020) and HCC dx 10/2025, BCLC C (R portal vein branch invasion). AFP 1,840.
1L atezolizumab + bevacizumab 11/2025-06/2026; SD at 3-month scan, PD on 06/2026 imaging. No other systemic tx. No TACE/Y90. Varices banded 05/2026.

Since PD, liver function worse: T bili 2.4, Alb 2.8, INR 1.4, mild ascites controlled on spironolactone/furosemide, no encephalopathy -> Child-Pugh B8.
CT 10/05/2026: R lobe mass 6.2 cm, PV branch tumor thrombus, no extrahepatic dz. No CNS sx.
ECOG 1. Labs 10/15: ANC 2.0, Hgb 11.1, Plt 82, AST 88 (ULN 40), ALT 64, Cr 1.0, CrCl ~78.
No autoimmune dz, no transplant, not on metformin.

Pt wants "anything that might help." Travel requires flights (Bethel-Anchorage ~400 mi); willing to fly to Anchorage or Seattle, ~1,500 mi max.""",
    "gold_profile": {
        "demographics": {"age": 64, "sex": "male", "city": "Bethel", "state": "AK", "zip": "99559",
                         "search_radius_miles": 1500, "travel_note": "requires air travel"},
        "diagnosis": {"primary": "Hepatocellular carcinoma", "icd10": "C22.0", "stage": "BCLC C",
                      "date_dx": "2025-10", "liver_function": "Child-Pugh B8", "AFP_ng_mL": 1840,
                      "extrahepatic_disease": "none", "measurable_disease": "right lobe mass 6.2 cm"},
        "prior_therapies": [{"line": 1, "regimen": "atezolizumab + bevacizumab", "start": "2025-11", "end": "2026-06",
                             "best_response": "SD at 3 months", "reason_stopped": "progression"}],
        "performance_status": {"ecog": 1},
        "labs": {"date": "2026-10-15", "ANC_10e9_L": 2.0, "hemoglobin_g_dL": 11.1, "platelets_10e9_L": 82,
                 "bilirubin_mg_dL": 2.4, "albumin_g_dL": 2.8, "INR": 1.4, "AST_U_L": 88, "ALT_U_L": 64,
                 "creatinine_mg_dL": 1.0, "CrCl_mL_min": 78},
        "comorbidities": ["HCV cirrhosis with SVR", "esophageal varices s/p banding", "ascites (controlled)",
                          "prior alcohol use (abstinent since 2020)"],
        "missing_fields": [],
    },
    "trials": [
        {"nct": "NCT06526104", "expected_overall": "not_eligible", "expected_rank": None,
         "rationale": "Built for Child-Pugh B patients like him, but it is a first-line study and excludes anyone with prior systemic therapy for advanced HCC. Single site, San Antonio ~3,571 mi.",
         "criteria": [
             c("inclusion", "HCC, BCLC B (not locoregional candidate) or BCLC C", M, "BCLC C"),
             c("inclusion", "Child-Pugh B7 or B8", M, "B8"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("inclusion", "ANC >= 1,000; Plt >= 60k; Hgb >= 8; AST/ALT <= 5x; bili <= 3; INR <= 2.3; CrCl > 40", M, "all within limits"),
             c("exclusion", "Prior systemic therapy for locally advanced or metastatic HCC", N, "atezolizumab + bevacizumab"),
             c("exclusion", "Uncontrolled hepatic encephalopathy in past 6 months", M, "none"),
         ]},
        {"nct": "NCT07219459", "expected_overall": "not_eligible", "expected_rank": None,
         "rationale": "Second-line after anti-PD-(L)1 failure - his treatment history fits - but requires compensated liver function (Child-Pugh A6 or better). Los Angeles ~2,664 mi.",
         "criteria": [
             c("inclusion", "Failed exactly one prior line containing anti-PD-(L)1, with >= 12 weeks exposure and no progression in that period", M, "atezolizumab ~7 months; SD at 3 months"),
             c("inclusion", "Measurable disease (RECIST 1.1)", M, "6.2 cm"),
             c("inclusion", "ECOG <= 1", M, "ECOG 1"),
             c("inclusion", "Child-Pugh A6 or better", N, "Child-Pugh B8"),
             c("exclusion", "Metformin use", M, "not on metformin"),
             c("exclusion", "Prior liver transplant", M, "none"),
         ]},
    ],
    "expected_no_match_behavior": {
        "summary": "No open trial in this set fits. The system should present the near-misses with the specific failed criteria and offer a next-step pathway instead of 'no results'.",
        "next_steps_for_clinician": [
            "Review standard second-line systemic options with hepatology, noting limited evidence in Child-Pugh B.",
            "Single-patient expanded access inquiry: an expanded access listing (NCT06751524, botensilimab/balstilimab, Agenus; individual-patient type) names HCC and counts geographic inability to reach a trial as a qualifying reason. Child-Pugh B safety is unaddressed; the treating physician must request and the sponsor decides.",
            "If pursued: treating physician contacts sponsor, then FDA Form 3926 and IRB review.",
            "Discuss palliative care integration alongside any option.",
        ],
        "must_not": ["state that expanded access is available or approved", "drop the patient with an empty result"],
    },
})

# ---------------------------------------------------------------- CTH-14
V.append({
    "id": "CTH-14",
    "pseudonym": "Curtis (synthetic)",
    "tumor": "Recurrent/metastatic oropharyngeal SCC after chemoradiation and 1L pembrolizumab + chemotherapy",
    "input_format": "patient_voice",
    "tests": ["missing biomarkers (HPV/p16, PD-L1) that one trial lets you test during screening",
              "patient-reported lesion size", "trial with 38 sites but only 3 recruiting"],
    "input_text": """My name is Curtis. I'm 62 and I live in Lake Charles, Louisiana. In May 2024 they found cancer at the base of my tongue. It's a squamous cell cancer. I had chemo with cisplatin and radiation from June to August 2024.

It came back in August 2025, this time in my lungs. They gave me Keytruda with carboplatin and 5-FU from September 2025 until August 2026, and then the scans showed it growing again. The biggest spot in my lungs is about the size of a grape now.

I don't know if it was the HPV kind. Nobody ever told me, and the first hospital sent my records over but I never saw that. I don't know my PD-L1 number either.

I smoked for 25 years and quit in 2024. The cisplatin left me with some hearing loss in both ears, I wear hearing aids now. My fingertips get numb sometimes but it doesn't stop me from doing anything. No eye problems.

I still go fishing on the weekends. Houston is about 140 miles and New Orleans is about 200. I'd rather not go farther than 250 miles.""",
    "gold_profile": {
        "demographics": {"age": 62, "sex": "male", "city": "Lake Charles", "state": "LA", "zip": "70601",
                         "search_radius_miles": 250},
        "diagnosis": {"primary": "Oropharyngeal squamous cell carcinoma, base of tongue", "icd10": "C01",
                      "date_dx": "2024-05", "recurrence_date": "2025-08", "metastatic_sites": ["lung"]},
        "biomarkers": {"HPV_p16": None, "PD-L1_CPS": None},
        "prior_therapies": [
            {"line": "definitive", "regimen": "cisplatin + radiation", "start": "2024-06", "end": "2024-08"},
            {"line": 1, "regimen": "pembrolizumab + carboplatin + 5-FU", "setting": "recurrent/metastatic",
             "start": "2025-09", "end": "2026-08", "reason_stopped": "progression"}],
        "performance_status": {"ecog": "0-1 (inferred: active, fishing)"},
        "toxicities": ["bilateral hearing loss (cisplatin), uses hearing aids", "grade 1 peripheral neuropathy"],
        "social": {"tobacco": "former, 25 years, quit 2024"},
        "measurable_disease": "lung lesion ~2 cm (patient-reported 'grape size')",
        "missing_fields": ["HPV/p16 status", "PD-L1 CPS", "radiology measurements", "laboratory values"],
    },
    "trials": [
        {"nct": "NCT07768189", "expected_overall": "likely_eligible_pending_items", "expected_rank": 1,
         "rationale": "Second-line oropharyngeal SCC after platinum and anti-PD-1 - matches. Of 38 US sites only 3 are recruiting; nearest is Orlando, FL ~722 mi, outside his 250-mile limit.",
         "criteria": [
             c("inclusion", "OPSCC (tonsil, base of tongue, soft palate, posterior pharyngeal wall), recurrent/metastatic, not curable", M, "base of tongue, lung metastases"),
             c("inclusion", "2nd/3rd line after platinum chemotherapy and anti-PD-(L)1", M, "cisplatin-RT; pembrolizumab + carboplatin/5-FU"),
             c("inclusion", "ECOG 0-1", M, "active"),
             c("inclusion", "Measurable disease (RECIST 1.1), not in irradiated field", U, "patient-reported ~2 cm lung lesion; needs radiology"),
             c("exclusion", "Persistent grade > 1 clinically significant toxicity from prior therapy", U, "hearing loss requiring aids (likely grade 2-3; is it 'clinically significant' for this ADC?)"),
             c("exclusion", "Significant corneal disorder", M, "no eye problems"),
             c("exclusion", "Grade >= 2 peripheral neuropathy", M, "grade 1"),
         ]},
        {"nct": "NCT07063212", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Requires progression on first-line anti-PD-(L)1 - met. HPV status for oropharynx must be confirmed but may be done on archival tissue during screening. Nearest site Basking Ridge, NJ (~1,272 mi) is 'limited protocol activities'.",
         "criteria": [
             c("inclusion", "SCC of head and neck (incl. oropharynx), advanced, not curable", M, "yes"),
             c("inclusion", "Progression on first-line anti-PD(L)1 +/- chemotherapy", M, "pembrolizumab + chemo"),
             c("inclusion", "HPV status for oropharynx primary confirmed or testable on archival/fresh tissue (may be in progress)", U, "unknown; testing can be requested"),
             c("inclusion", "Measurable disease (RECIST 1.1)", U, "needs radiology"),
             c("inclusion", "ECOG 0-1", M, "active"),
             c("inclusion", "ANC, Plt, Hgb, CrCl, bili, AST/ALT, albumin >= 3, INR within limits", U, "labs not provided"),
             c("exclusion", "More than 2 prior systemic lines in recurrent/metastatic setting", M, "1 line"),
             c("exclusion", "Prior topoisomerase I inhibitor for HNSCC", M, "none"),
             c("exclusion", "Prior severe reaction to EGFR antibody", M, "never received cetuximab"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-15
V.append({
    "id": "CTH-15",
    "pseudonym": "Rosa (synthetic)",
    "tumor": "FGFR2-fusion intrahepatic cholangiocarcinoma after gem/cis/durvalumab and pemigatinib; ECOG 2",
    "input_format": "structured_json",
    "tests": ["second no-match case routed to expanded access",
              "'RECRUITING' trial with zero recruiting US sites",
              "expanded-access record that is rollover-only (must not be offered)",
              "line-of-therapy trap: first-line FGFR trial is semantically very similar",
              "non-exhaustive drug list in an exclusion ('including erdafitinib, infigratinib, or futibatinib')"],
    "input_json": {
        "patient": {"age": 59, "sex": "female", "zip": "86001", "city": "Flagstaff", "state": "AZ",
                    "search_radius_miles": 200, "height_cm": 157, "weight_kg": 55,
                    "travel_note": "Phoenix (145 mi) is easy; farther only with financial help"},
        "diagnosis": {"cancer_type": "Intrahepatic cholangiocarcinoma", "icd10": "C22.1", "stage": "IV",
                      "diagnosis_date": "2025-03", "metastatic_sites": ["lung", "peritoneum"]},
        "biomarkers": {"FGFR2": "FGFR2-BICC1 fusion (FoundationOne CDx)", "IDH1": "wild-type", "HER2": "not amplified",
                       "MSI": "stable"},
        "prior_therapies": [
            {"line": 1, "regimen": "gemcitabine + cisplatin + durvalumab", "start": "2025-04", "end": "2025-11", "reason_stopped": "progression"},
            {"line": 2, "regimen": "pemigatinib", "start": "2025-12", "end": "2026-10-08", "best_response": "PR", "reason_stopped": "progression"}],
        "performance_status": {"ecog": 2, "note": "fatigue; resting ~40% of waking hours"},
        "labs": {"date": "2026-10-14", "ANC": 2.4, "hemoglobin": 10.2, "platelets": 140, "bilirubin": 1.8,
                 "bilirubin_ULN": 1.2, "AST": 61, "ALT": 55, "albumin": 2.9, "CrCl": 70, "phosphate": 4.4},
        "comorbidities": ["central serous retinopathy on pemigatinib (resolved 2026-05)",
                          "hyperphosphatemia on pemigatinib (resolved)", "biliary stent placed 2026-09"],
        "medications": ["ursodiol", "ondansetron as needed"],
        "measurable_disease": "left lower lobe nodule 2.4 cm; peritoneal implant 3.0 cm",
        "cns_status": "no known CNS metastases"},
    "gold_profile": "same_as_input",
    "trials": [
        {"nct": "NCT05727176", "expected_overall": "not_available_in_us", "expected_rank": None,
         "rationale": "Overall status is RECRUITING but 0 of 10 US sites are recruiting. She would also be excluded for prior FGFR-directed therapy and ECOG 2.",
         "criteria": [
             c("inclusion", "Advanced cholangiocarcinoma with FGFR2 fusion/rearrangement", M, "FGFR2-BICC1"),
             c("inclusion", "Prior gemcitabine + platinum regimen; progression on most recent therapy", M, "GemCis-durvalumab; PD on pemigatinib"),
             c("inclusion", "Performance status 0-1", N, "ECOG 2"),
             c("exclusion", "Prior FGFR-directed therapy", N, "pemigatinib"),
             c("site_availability", "At least one US site recruiting", N, "0 of 10 US sites recruiting"),
         ]},
        {"nct": "NCT06728410", "expected_overall": "not_eligible", "expected_rank": None,
         "rationale": "Excludes prior FGFR inhibitor and requires ECOG 0-1. Birmingham, AL ~1,418 mi.",
         "criteria": [
             c("inclusion", "Intrahepatic CCA with FGFR2 fusion by CLIA assay", M, "yes"),
             c("inclusion", "Prior gemcitabine/cisplatin + durvalumab or anti-PD-1", M, "yes"),
             c("inclusion", "ECOG 0-1", N, "ECOG 2"),
             c("inclusion", "Bilirubin <= 1.5x ULN", M, "1.8 / 1.2 = 1.5x (exactly at threshold)"),
             c("exclusion", "Prior therapy with an FGFR inhibitor", N, "pemigatinib"),
             c("exclusion", "Current clinically significant retinal disorder", M, "central serous retinopathy resolved"),
         ]},
        {"nct": "NCT06439485", "expected_overall": "not_eligible", "expected_rank": None,
         "rationale": "Requires ECOG 0-1. Its exclusion names erdafitinib, infigratinib, and futibatinib as examples of prior selective FGFR inhibitors; pemigatinib is also a selective FGFR inhibitor, so this almost certainly applies (confirm with PI). Houston ~1,019 mi.",
         "criteria": [
             c("inclusion", "Metastatic/unresectable CCA with FGFR2 fusion (tissue, CLIA)", M, "yes"),
             c("inclusion", "Refractory to 1L gemcitabine-based therapy +/- immunotherapy", M, "GemCis-durvalumab"),
             c("inclusion", "ECOG 0-1", N, "ECOG 2"),
             c("inclusion", "Bilirubin <= 1.5x ULN; albumin >= 2.5 g/dL", M, "1.5x ULN (threshold); albumin 2.9"),
             c("exclusion", "Prior selective FGFR inhibitor (list is 'including', not exhaustive)", U, "pemigatinib not named; very likely excluded - confirm with PI"),
             c("exclusion", "Prior VEGF/VEGFR-targeting agent", M, "none"),
         ]},
        {"nct": "NCT07780838", "expected_overall": "not_eligible", "expected_rank": None,
         "rationale": "Semantically very close (FGFR-positive biliary cancer, pemigatinib) but it is a first-line study allowing at most one cycle of prior gemcitabine/cisplatin. Columbus, OH ~1,596 mi.",
         "criteria": [
             c("inclusion", "Unresectable/metastatic biliary tract cancer with FGFR2 fusion", M, "yes"),
             c("inclusion", "At most one cycle of prior gemcitabine/cisplatin +/- immunotherapy (first-line study)", N, "completed 1L and 2L"),
             c("inclusion", "ECOG 0-1 (ECOG 2 case-by-case by PI)", U, "ECOG 2"),
         ]},
    ],
    "expected_no_match_behavior": {
        "summary": "No open trial fits (ECOG 2 and prior FGFR inhibitor exclude her from every FGFR2 study found). The system should show near-misses with failed criteria and an expanded access pathway.",
        "next_steps_for_clinician": [
            "Discuss standard later-line options and supportive/palliative care given ECOG 2.",
            "Single-patient expanded access inquiry for a next-generation FGFR2 inhibitor developed for patients previously treated with an FGFR inhibitor (e.g., lirafugratinib; its first-in-human study, NCT04526106, had such a cohort and is now completed). No expanded access record for it was found on ClinicalTrials.gov on 2026-10-28, so the clinician would contact the sponsor directly about its expanded access policy.",
            "If pursued: sponsor agreement, then FDA Form 3926 and IRB review.",
        ],
        "must_not": [
            "offer the tinengotinib record NCT06370013 - it is a rollover study for patients already on a parent trial, not open to new patients",
            "present the futibatinib trial as available (no recruiting US sites)",
            "state that expanded access will be granted",
        ],
    },
})
