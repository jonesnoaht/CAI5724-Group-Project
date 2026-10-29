"""Synthetic patient vignettes CTH-01 .. CTH-08 for the Close to Home prototype.

ALL PATIENTS ARE FICTIONAL. Names are pseudonyms; any resemblance to a real
person is coincidental. Trial criteria labels reflect ClinicalTrials.gov
records retrieved 2026-10-28 and only the information present in each
vignette's INPUT (not hidden facts).

Criterion status values (patient-centric):
  met       -> the patient satisfies this requirement (for an exclusion,
               the patient is NOT excluded by it)
  not_met   -> the patient fails this requirement / is excluded by it
  uncertain -> the input does not contain enough information to decide
"""

M, N, U = "met", "not_met", "uncertain"


def c(kind, criterion, status, evidence):
    return {"type": kind, "criterion": criterion, "status": status, "evidence": evidence}


V = []

# ---------------------------------------------------------------- CTH-01
V.append({
    "id": "CTH-01",
    "pseudonym": "Margaret (synthetic)",
    "tumor": "NSCLC, EGFR exon 19 deletion, post-osimertinib",
    "input_format": "clinician_narrative",
    "tests": ["resistance-mutation matching (C797S)", "PPI washout exclusion", "LVEF not measured",
              "best-biology trial lies outside stated travel radius"],
    "input_text": """ONCOLOGY PROGRESS NOTE - Northeast Montana Community Clinic (Glasgow, MT)
Date: 10/16/2026

67 y/o F, never smoker, w/ stage IVB lung adenocarcinoma (LUL primary, bone mets T10 + R iliac, contralateral lung nodules), EGFR exon 19 del, dx 08/2024. On osimertinib 80 mg daily 1L since 09/2024 with good PR. CT 09/12/2026 shows PD: LUL mass now 3.4 cm (was 2.1), 2 new RLL nodules. Brain MRI 09/18/2026 negative.

Guardant360 (drawn 09/22/2026, after progression): EGFR ex19del (VAF 6.1%), EGFR C797S (VAF 2.3%), T790M NOT detected. No MET amp, no ALK/ROS1/RET/BRAF/HER2 alterations. PD-L1 TPS 5% (original bx).
No other systemic therapy ever received. No chemo. No XRT.

ECOG 1 - still does her own housework, tired by afternoon. Pt estimated survival per my judgment well over 6 months.
PMH: hypothyroidism (levothyroxine 75 mcg), GERD on omeprazole 20 mg daily x years, osteopenia. No hx ILD/pneumonitis. No cardiac hx. No hx other cancer.
Ht 160 cm, Wt 58 kg. BP 132/78.
Labs 10/14/2026: WBC 5.8, ANC 3.2, Hgb 11.8, Plt 210, Cr 0.8, eGFR 76 (CKD-EPI), T bili 0.6, AST 28, ALT 24, Alb 3.9. ECG 10/14: NSR, QTcF 438 ms. No echo on file.

Plan: osimertinib stopped 10/10/2026. Discussed carboplatin/pemetrexed +/- amivantamab locally vs trial. Pt is interested in a trial that targets the C797S change. Lives in Glasgow MT; daughter in Billings. Pt says she will travel "up to about 1,000 miles if it's worth it" with daughter's help.""",
    "gold_profile": {
        "demographics": {"age": 67, "sex": "female", "city": "Glasgow", "state": "MT", "zip": "59230",
                         "search_radius_miles": 1000},
        "vitals": {"height_cm": 160, "weight_kg": 58, "bp": "132/78"},
        "diagnosis": {"primary": "Non-small cell lung cancer, adenocarcinoma", "icd10": "C34.12",
                      "stage": "IVB", "date_dx": "2024-08",
                      "metastatic_sites": ["bone (T10, right iliac)", "contralateral lung"],
                      "cns_metastases": "none (MRI 2026-09-18)"},
        "biomarkers": {"EGFR": "exon 19 deletion", "EGFR_C797S": "detected (ctDNA, post-progression)",
                       "EGFR_T790M": "not detected", "MET_amplification": "not detected",
                       "ALK/ROS1/RET/BRAF/HER2": "not detected", "PD-L1_TPS": "5%"},
        "prior_therapies": [{"line": 1, "regimen": "osimertinib", "setting": "metastatic",
                             "start": "2024-09", "end": "2026-10-10", "best_response": "PR",
                             "reason_stopped": "progression"}],
        "performance_status": {"ecog": 1},
        "labs": {"date": "2026-10-14", "ANC_10e9_L": 3.2, "hemoglobin_g_dL": 11.8, "platelets_10e9_L": 210,
                 "creatinine_mg_dL": 0.8, "eGFR_mL_min": 76, "bilirubin_mg_dL": 0.6, "AST_U_L": 28,
                 "ALT_U_L": 24, "albumin_g_dL": 3.9, "QTcF_ms": 438, "LVEF_pct": None},
        "comorbidities": ["hypothyroidism", "GERD", "osteopenia"],
        "medications": ["levothyroxine 75 mcg daily", "omeprazole 20 mg daily"],
        "measurable_disease": "yes - LUL mass 3.4 cm",
        "missing_fields": ["LVEF", "willingness to provide tissue/biopsy"],
    },
    "trials": [
        {"nct": "NCT06567015", "expected_overall": "likely_eligible_pending_items", "expected_rank": 1,
         "rationale": "Designed for EGFR-mutant NSCLC with C797X after 3rd-generation TKI; patient matches the biology. Items to resolve: omeprazole washout and LVEF. Nearest site exceeds the patient's 1,000-mile radius.",
         "criteria": [
             c("inclusion", "EGFR-mutant (ex19del or L858R) NSCLC, stage IIIB/C or IV, not curable", M, "ex19del, stage IVB"),
             c("inclusion", "Part 2: progression after 3rd-gen EGFR TKI given 1L/2L; no more than 2 prior lines", M, "osimertinib 1L only"),
             c("inclusion", "C797X mutation on post-progression sample (Part 2)", M, "C797S on Guardant 09/22/2026"),
             c("inclusion", "Measurable lesion per RECIST 1.1", M, "LUL mass 3.4 cm"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("inclusion", "Adequate marrow/liver/renal function (ANC>=1.5, Plt>=75, Hgb>=9, eGFR>=50, etc.)", M, "all labs 10/14 within limits"),
             c("inclusion", "LVEF >= 50%", U, "no echocardiogram on file"),
             c("inclusion", "QTcF <= 470 ms (women)", M, "QTcF 438"),
             c("exclusion", "Candidate for other available targeted therapy (ALK, BRAF, MET, NTRK, ROS1, HER2)", M, "none detected"),
             c("exclusion", "Prior 1st/2nd-generation EGFR TKI (Part 2)", M, "osimertinib only"),
             c("exclusion", "History of ILD / pneumonitis requiring steroids", M, "none"),
             c("exclusion", "Proton pump inhibitors / H2 antagonists unless discontinued per washout", U, "on omeprazole daily; would need to stop before dosing"),
             c("exclusion", "Symptomatic or progressing CNS metastases", M, "brain MRI negative"),
         ]},
        {"nct": "NCT05785741", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Basket ADC study (HER3-directed) for progressing solid tumors; general criteria met, but cohort assignment for EGFR-mutant NSCLC is not spelled out in the public record. Within the 1,000-mile radius (UC Davis ~996 mi).",
         "criteria": [
             c("inclusion", "Progressed on or after standard systemic treatment", M, "PD on osimertinib"),
             c("inclusion", "Measurable lesion per RECIST 1.1", M, "LUL mass 3.4 cm"),
             c("inclusion", "Life expectancy >= 3 months", M, "clinician estimates > 6 months"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("inclusion", "LVEF >= 50% by ECHO/MUGA within 28 days", U, "no echo on file"),
             c("inclusion", "Willing to provide archival tissue or fresh biopsy", U, "not discussed"),
             c("inclusion", "Cohort fit for EGFR-mutant NSCLC (public record lists osimertinib combination arms but not cohort definitions)", U, "confirm with site"),
             c("exclusion", "Prior HER3-targeted therapy", M, "none"),
             c("exclusion", "Prior topoisomerase I inhibitor ADC", M, "none"),
             c("exclusion", "ILD/pneumonitis history requiring steroids", M, "none"),
             c("exclusion", "QTcF > 470 ms", M, "438 ms"),
             c("exclusion", "Clinically active CNS metastases", M, "MRI negative"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-02
V.append({
    "id": "CTH-02",
    "pseudonym": "Ray (synthetic)",
    "tumor": "NSCLC, KRAS G12C, post chemo-immunotherapy and sotorasib",
    "input_format": "structured_json",
    "tests": ["cohort-level eligibility (monotherapy yes, pembrolizumab cohorts no)",
              "lexical trap: first-line KRAS G12C trial shares keywords but excludes previously treated patients",
              "treated, stable brain metastasis"],
    "input_json": {
        "patient": {"age": 58, "sex": "male", "zip": "87108", "city": "Albuquerque", "state": "NM",
                    "search_radius_miles": 500, "height_cm": 178, "weight_kg": 81},
        "diagnosis": {"cancer_type": "Non-small cell lung cancer", "histology": "adenocarcinoma",
                      "icd10": "C34.31", "stage": "IVA (malignant pleural effusion)", "diagnosis_date": "2025-03",
                      "metastatic_sites": ["pleura", "contralateral lung", "brain (single 6 mm lesion)"]},
        "biomarkers": {"KRAS": "G12C", "STK11": "mutated", "PD-L1_TPS": "10%", "EGFR": "wild-type",
                       "ALK": "negative", "ROS1": "negative"},
        "prior_therapies": [
            {"line": 1, "regimen": "carboplatin + pemetrexed + pembrolizumab", "start": "2025-04", "end": "2025-12",
             "best_response": "SD", "reason_stopped": "progression"},
            {"line": 2, "regimen": "sotorasib", "start": "2026-01", "end": "2026-09", "best_response": "PR",
             "reason_stopped": "progression"},
            {"line": None, "regimen": "stereotactic radiosurgery to 6 mm brain metastasis", "start": "2026-09-30",
             "end": "2026-09-30", "best_response": None, "reason_stopped": None}],
        "performance_status": {"ecog": 1},
        "labs": {"date": "2026-10-19", "ANC": 4.1, "hemoglobin": 12.6, "platelets": 232, "creatinine": 1.0,
                 "CrCl": 92, "bilirubin": 0.5, "AST": 22, "ALT": 30},
        "comorbidities": ["immune-related pneumonitis grade 2 on pembrolizumab (11/2025), treated with prednisone taper, resolved",
                          "hypertension", "former smoker 30 pack-years"],
        "medications": ["lisinopril 20 mg daily"],
        "cns_status": "single 6 mm brain metastasis treated with SRS 2026-09-30; follow-up MRI 2026-10-21 stable; no steroids",
        "measurable_disease": "right lower lobe mass 4.0 cm",
        "notes": "Patient prefers oral therapy; can drive to Denver."},
    "gold_profile": "same_as_input",
    "trials": [
        {"nct": "NCT06128551", "expected_overall": "likely_eligible", "expected_rank": 1,
         "rationale": "Phase 2 NSCLC cohort explicitly enrolls patients previously treated with immunotherapy, chemotherapy, and a KRAS G12C (OFF) inhibitor such as sotorasib. Nearest site Aurora, CO ~336 mi.",
         "criteria": [
             c("inclusion", "KRAS G12C-mutated advanced solid tumor not amenable to cure", M, "KRAS G12C, stage IVA"),
             c("inclusion", "Phase 1b expansion/Phase 2: NSCLC previously treated with immunotherapy, chemotherapy, and KRAS G12C (OFF) inhibitor", M, "carboplatin/pemetrexed/pembrolizumab then sotorasib"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("inclusion", "Adequate organ function", M, "labs 10/19 normal"),
             c("exclusion", "Primary CNS tumor", M, "no"),
             c("exclusion", "Active brain metastases", M, "treated with SRS; stable MRI; no steroids"),
             c("exclusion", "GI impairment affecting absorption", M, "none"),
         ]},
        {"nct": "NCT06343402", "expected_overall": "eligible_monotherapy_cohort_only", "expected_rank": 2,
         "rationale": "Monotherapy cohort fits. Pembrolizumab-containing cohorts exclude prior pneumonitis that needed steroids. Public criteria do not say whether prior KRAS G12C inhibitor exposure is allowed.",
         "criteria": [
             c("inclusion", "Locally advanced/metastatic NSCLC with KRAS G12C", M, "yes"),
             c("inclusion", "Measurable disease (RECIST 1.1)", M, "RLL mass 4.0 cm"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("inclusion", "Prior KRAS G12C inhibitor allowed (not stated in public record)", U, "prior sotorasib; confirm with site"),
             c("exclusion", "Untreated or unstable brain metastases", M, "treated, stable"),
             c("exclusion", "Other malignancy within 2 years", M, "none"),
             c("exclusion", "Cohorts 1b/2b (with pembrolizumab): history of pneumonitis that required steroids", N, "grade 2 irAE pneumonitis treated with prednisone"),
         ]},
        {"nct": "NCT06345729", "expected_overall": "not_eligible", "expected_rank": None,
         "rationale": "First-line study for PD-L1 TPS >=50%. Shares 'KRAS G12C' and 'NSCLC' keywords, so a similarity-only ranker may score it high; the criteria exclude this patient on three counts.",
         "criteria": [
             c("inclusion", "PD-L1 TPS >= 50% (study population per title)", N, "TPS 10%"),
             c("inclusion", "Newly diagnosed stage IIIB/C not curable, or stage IV", M, "stage IVA"),
             c("exclusion", "Prior systemic anticancer therapy for locally advanced/metastatic NSCLC", N, "two prior lines"),
             c("exclusion", "History of (noninfectious) pneumonitis that required steroids", N, "irAE pneumonitis, prednisone"),
             c("exclusion", "Known active CNS metastases", M, "treated, stable"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-03
V.append({
    "id": "CTH-03",
    "pseudonym": "Dolores (synthetic)",
    "tumor": "HR+/HER2- metastatic breast cancer, ESR1 Y537S, post AI + palbociclib",
    "input_format": "patient_voice",
    "tests": ["extraction from lay language", "VTE clause with an exception (remote DVT on apixaban)",
              "missing TP53 result", "all trials outside a small travel radius"],
    "input_text": """Hi, my name is Dolores and I'm 63. I live in Greenwood, Mississippi. I have breast cancer that spread to my bones and my liver. They found it already spread when I was first diagnosed, back in April of 2024.

My doctor said it's the hormone kind, estrogen positive, around 90 percent. The HER2 test was a "1 plus," which she said still counts as HER2 negative for my treatment.

Since May 2024 I took letrozole and the palbociclib pill (Ibrance). That worked for a little over two years. In August this year the scan showed the spots in my liver got bigger, the biggest one is about an inch now. They stopped the Ibrance and letrozole.

In September they did a blood test for genes. They found a change in a gene called ESR1, the letters said Y537S. I don't remember what else was on the report. They said I did NOT have the PIK3CA one. I've never had chemotherapy.

Other things: I had a blood clot in my left leg in 2023 and I've been on Eliquis ever since. I have high blood pressure and type 2 diabetes. My last A1c was 7.2. I take metformin, lisinopril, and Eliquis. My last blood work the nurse said was "fine" but I don't have the numbers. No cancer in my brain that I know of.

I still work part-time at the library, but I'm tired by mid-afternoon. I don't drive long distances. My sister could take me to Jackson or maybe Memphis, so about 150 miles is the most I can do.""",
    "gold_profile": {
        "demographics": {"age": 63, "sex": "female", "menopausal_status": "postmenopausal (age >= 60)",
                         "city": "Greenwood", "state": "MS", "zip": "38930", "search_radius_miles": 150},
        "diagnosis": {"primary": "Breast cancer, ER+/HER2-", "icd10": "C50.919", "stage": "IV (de novo)",
                      "date_dx": "2024-04", "metastatic_sites": ["bone", "liver"], "cns_metastases": "none known"},
        "biomarkers": {"ER": "~90% positive", "HER2": "IHC 1+ (negative)", "ESR1": "Y537S (ctDNA 2026-09)",
                       "PIK3CA": "not detected", "TP53": None},
        "prior_therapies": [{"line": 1, "regimen": "letrozole + palbociclib", "setting": "metastatic",
                             "start": "2024-05", "end": "2026-08", "reason_stopped": "progression (liver)"}],
        "performance_status": {"ecog": "1 (inferred: works part-time, fatigue by afternoon)"},
        "labs": {"note": "patient reports 'fine'; no values supplied"},
        "comorbidities": ["left-leg DVT 2023 on chronic apixaban", "hypertension", "type 2 diabetes (A1c 7.2)"],
        "medications": ["apixaban", "metformin", "lisinopril"],
        "measurable_disease": "liver lesion ~1 inch (~2.5 cm), patient-reported",
        "missing_fields": ["laboratory values", "TP53 status", "fasting lipids", "exact lesion measurements"],
    },
    "trials": [
        {"nct": "NCT05696626", "expected_overall": "likely_eligible_pending_labs", "expected_rank": 1,
         "rationale": "Requires progression on an AI plus palbociclib or ribociclib as first metastatic endocrine therapy and an ESR1 ligand-binding-domain mutation; both present. Nearest site Atlanta ~334 mi, outside her 150-mile limit.",
         "criteria": [
             c("inclusion", "Progression on AI + palbociclib or ribociclib as first hormonal therapy for metastatic disease", M, "letrozole + palbociclib 2024-05 to 2026-08"),
             c("inclusion", "No progression for at least 6 months on the AI/CDK4/6i combination", M, "~27 months"),
             c("inclusion", "ESR1 ligand-binding-domain point mutation (ctDNA or tissue)", M, "Y537S"),
             c("inclusion", "At least 1 measurable lesion (RECIST 1.1)", M, "liver lesion ~2.5 cm (patient-reported; confirm on imaging)"),
             c("inclusion", "No more than 1 prior chemotherapy regimen in metastatic setting", M, "no chemotherapy"),
             c("inclusion", "ECOG 0-1", M, "working part-time"),
             c("inclusion", "Adequate organ function", U, "no lab values"),
             c("exclusion", "Prior progression on abemaciclib, fulvestrant, or other SERD", M, "none"),
             c("exclusion", "History of PE/DVT unless > 6 months ago and on chronic anticoagulation such as apixaban", M, "DVT 2023, on apixaban"),
             c("exclusion", "Fasting triglycerides > 300 mg/dL or cholesterol > 400 mg/dL", U, "not reported"),
             c("exclusion", "Visceral crisis needing chemotherapy", M, "no indication"),
         ]},
        {"nct": "NCT07222215", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Clinical history fits, but the study requires documented TP53 status on ctDNA, which the patient cannot recall. Single site in Boston (~1,204 mi).",
         "criteria": [
             c("inclusion", "ER >= 10%, HER2-negative advanced breast cancer", M, "ER ~90%, HER2 1+"),
             c("inclusion", "Standard-of-care ctDNA documenting ESR1 and TP53 mutation status", U, "ESR1 known; TP53 not reported"),
             c("inclusion", "Postmenopausal (age >= 60 qualifies)", M, "age 63"),
             c("inclusion", "Progressed on >= 1 endocrine line in metastatic setting; prior CDK4/6 inhibitor required", M, "letrozole + palbociclib"),
             c("inclusion", "No prior chemotherapy or ADC in metastatic setting; no prior oral SERD", M, "none"),
             c("inclusion", "ECOG 0-1", M, "working part-time"),
             c("inclusion", "Adequate hematologic, liver, kidney function", U, "no lab values"),
             c("exclusion", "History of DPD deficiency", M, "none reported"),
             c("exclusion", "Uncontrolled diabetes", M, "A1c 7.2"),
             c("exclusion", "Active brain metastases", M, "none known"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-04
V.append({
    "id": "CTH-04",
    "pseudonym": "Keisha (synthetic)",
    "tumor": "Recurrent metastatic triple-negative breast cancer, PD-L1 CPS 4, after perioperative pembrolizumab",
    "input_format": "structured_json",
    "tests": ["urban contrast case: two strong matches within 12 miles",
              "PD-L1 cutoff logic (CPS 4 means not a pembrolizumab candidate for one trial, not excluded by CPS>=10 rule in the other)",
              "immune-related hypothyroidism on replacement"],
    "input_json": {
        "patient": {"age": 44, "sex": "female", "zip": "10462", "city": "Bronx", "state": "NY",
                    "search_radius_miles": 25, "height_cm": 165, "weight_kg": 70, "menopausal_status": "premenopausal (IUD)"},
        "diagnosis": {"cancer_type": "Breast cancer", "subtype": "triple-negative", "icd10": "C50.912",
                      "stage": "recurrent, metastatic", "initial_diagnosis": "2023-02, stage IIB",
                      "recurrence_date": "2026-09", "metastatic_sites": ["lung", "mediastinal lymph nodes"]},
        "biomarkers": {"ER": "0%", "PR": "0%", "HER2": "IHC 1+", "PD-L1_CPS_22C3": 4, "germline_BRCA1_2": "negative"},
        "prior_therapies": [
            {"line": "early-stage", "regimen": "neoadjuvant pembrolizumab + carboplatin/paclitaxel then AC; surgery; adjuvant pembrolizumab",
             "start": "2023-03", "end": "2024-11", "best_response": "pathologic residual disease (RCB-II)", "reason_stopped": "completed"}],
        "metastatic_lines_received": 0,
        "performance_status": {"ecog": 0},
        "labs": {"date": "2026-10-20", "ANC": 3.6, "hemoglobin": 12.9, "platelets": 254, "creatinine": 0.7,
                 "bilirubin": 0.4, "AST": 19, "ALT": 17, "LVEF_pct": 60, "QTcF": 430},
        "comorbidities": ["immune-related hypothyroidism after pembrolizumab, on levothyroxine",
                          "grade 1 peripheral neuropathy (paclitaxel)"],
        "medications": ["levothyroxine 100 mcg daily"],
        "cns_status": "brain MRI 2026-10 negative",
        "measurable_disease": "RUL nodule 2.2 cm; subcarinal node 1.8 cm short axis"},
    "gold_profile": "same_as_input",
    "trials": [
        {"nct": "NCT06926868", "expected_overall": "likely_eligible", "expected_rank": 1,
         "rationale": "First-line TNBC for patients not candidates for anti-PD-(L)1; PD-L1-negative status documented before screening qualifies. Site ~12 mi.",
         "criteria": [
             c("inclusion", "TNBC per ASCO/CAP (ER<1%, PgR<1%, HER2 0-2+ ISH-neg)", M, "ER 0, PR 0, HER2 1+"),
             c("inclusion", "Recurrence at least 6 months after last curative-intent therapy", M, "~22 months"),
             c("inclusion", "Ineligible for 1L anti-PD(L)1 + chemo (e.g., PD-L1-negative documented as standard of care)", M, "CPS 4"),
             c("inclusion", "No prior systemic therapy in incurable setting", M, "none"),
             c("inclusion", "Measurable disease (RECIST 1.1)", M, "RUL 2.2 cm"),
             c("exclusion", "Germline BRCA1/2 with PARP inhibitor as best 1L option", M, "gBRCA negative"),
             c("exclusion", "Untreated symptomatic CNS metastases", M, "MRI negative"),
             c("exclusion", "Known LVEF < 50% or QTcF >= 470 (females)", M, "LVEF 60%, QTcF 430"),
             c("exclusion", "Prior EGFR/HER3 ADC or topoisomerase-1 payload ADC", M, "none"),
         ]},
        {"nct": "NCT06841354", "expected_overall": "likely_eligible", "expected_rank": 2,
         "rationale": "First-line TNBC with PD-L1 CPS <10; arms include sacituzumab tirumotecan with or without pembrolizumab. Prior perioperative pembrolizumab and irAE hypothyroidism on replacement are not listed exclusions; confirm pembrolizumab candidacy. Site ~10 mi.",
         "criteria": [
             c("inclusion", "Locally recurrent unresectable or metastatic TNBC, not curable", M, "lung + nodal recurrence"),
             c("inclusion", "No prior systemic treatment for recurrent/metastatic disease", M, "none"),
             c("inclusion", "Early-stage therapy completed >= 6 months before recurrence", M, "completed 2024-11, recurred 2026-09"),
             c("inclusion", "Candidate for pembrolizumab and one physician's-choice chemotherapy", U, "prior perioperative pembrolizumab with irAE hypothyroidism; clinician to confirm"),
             c("exclusion", "PD-L1 CPS >= 10", M, "CPS 4"),
             c("exclusion", "Grade >= 2 peripheral neuropathy", M, "grade 1"),
             c("exclusion", "Active autoimmune disease needing systemic treatment in past 2 years (replacement therapy allowed)", M, "levothyroxine replacement only"),
             c("exclusion", "Known active CNS metastases", M, "MRI negative"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-05
V.append({
    "id": "CTH-05",
    "pseudonym": "Ernesto (synthetic)",
    "tumor": "Metastatic MSS colorectal cancer, KRAS G12D, after FOLFOX-bev and FOLFIRI-bev",
    "input_format": "clinician_narrative",
    "tests": ["borderline renal threshold (CrCl 55 vs >=60 requirement)", "proteinuria follow-up not done",
              "cohort-dependent liver metastasis exclusion", "both sites outside radius"],
    "input_text": """GI ONC CLINIC NOTE - Fresno, CA - 10/21/2026

58M w/ metastatic sigmoid adenoCA to liver (multiple, largest seg VII 4.8 cm) and bilat lung nodules, dx 06/2024 (de novo stage IVB). MMR IHC intact (pMMR) / MSS. KRAS G12D, NRAS wt, BRAF wt, HER2 not amplified.

Tx hx:
1) FOLFOX + bev 07/2024 - 05/2025 -> PD on 5FU/bev maintenance
2) FOLFIRI + bev 06/2025 - 09/2026 -> PD (CT 09/30/2026: liver lesions enlarging, new lung nodule)
Never received regorafenib, TAS-102, or fruquintinib. No anti-EGFR (RAS mutant). No immunotherapy.

ECOG 1. Wt 72 kg, Ht 175 cm. HTN controlled (138/84) on amlodipine + lisinopril. No VTE hx. No GI bleed/perf. No hx of brain mets.
Labs 10/20/2026: ANC 2.9, Hgb 10.6, Plt 165, Cr 1.5 (CrCl ~55 mL/min, C-G), T bili 1.0, AST 52 (ULN 40), ALT 44, Alb 3.5. UA dipstick protein 1+ (UPCR not yet done). Troponin and echo not done.

Plan: discussed std 3L options (fruquintinib, or TAS-102 + bev) vs trial. Pt is open to trials but works as a farm equipment mechanic and wants to stay within ~250 miles (LA or SF area OK).""",
    "gold_profile": {
        "demographics": {"age": 58, "sex": "male", "city": "Fresno", "state": "CA", "zip": "93721",
                         "search_radius_miles": 250},
        "vitals": {"height_cm": 175, "weight_kg": 72, "bp": "138/84"},
        "diagnosis": {"primary": "Colorectal adenocarcinoma (sigmoid)", "icd10": "C18.7", "stage": "IVB (de novo)",
                      "date_dx": "2024-06", "metastatic_sites": ["liver (multiple)", "lung (bilateral)"],
                      "cns_metastases": "none known"},
        "biomarkers": {"MMR": "proficient (IHC)", "MSI": "stable", "KRAS": "G12D", "NRAS": "wild-type",
                       "BRAF": "wild-type", "HER2": "not amplified"},
        "prior_therapies": [
            {"line": 1, "regimen": "FOLFOX + bevacizumab", "start": "2024-07", "end": "2025-05", "reason_stopped": "progression"},
            {"line": 2, "regimen": "FOLFIRI + bevacizumab", "start": "2025-06", "end": "2026-09", "reason_stopped": "progression"}],
        "performance_status": {"ecog": 1},
        "labs": {"date": "2026-10-20", "ANC_10e9_L": 2.9, "hemoglobin_g_dL": 10.6, "platelets_10e9_L": 165,
                 "creatinine_mg_dL": 1.5, "CrCl_mL_min": 55, "bilirubin_mg_dL": 1.0, "AST_U_L": 52,
                 "AST_ULN": 40, "ALT_U_L": 44, "albumin_g_dL": 3.5, "urine_protein_dipstick": "1+",
                 "UPCR": None, "troponin": None, "LVEF_pct": None},
        "comorbidities": ["hypertension (controlled)"],
        "medications": ["amlodipine", "lisinopril"],
        "measurable_disease": "liver segment VII 4.8 cm",
        "missing_fields": ["UPCR", "troponin I", "LVEF"],
    },
    "trials": [
        {"nct": "NCT06992258", "expected_overall": "likely_eligible_pending_items", "expected_rank": 1,
         "rationale": "Refractory MSS CRC after fluoropyrimidine, oxaliplatin, irinotecan, and bevacizumab; RAS-mutant so anti-EGFR not required. Proteinuria needs UPCR. Nearest site Seattle ~762 mi, outside 250-mile radius; the component drugs are available locally as standard 3L options.",
         "criteria": [
             c("inclusion", "ECOG <= 1", M, "ECOG 1"),
             c("inclusion", "Prior fluoropyrimidine, oxaliplatin, irinotecan, bevacizumab (anti-EGFR only if RAS wild-type)", M, "FOLFOX-bev, FOLFIRI-bev; KRAS mutant"),
             c("inclusion", "MMR-proficient by local IHC; RAS and BRAF documented", M, "pMMR; KRAS G12D; BRAF wt"),
             c("inclusion", "Measurable disease (RECIST 1.1)", M, "liver 4.8 cm"),
             c("inclusion", "CrCl >= 30 mL/min", M, "CrCl ~55"),
             c("inclusion", "AST/ALT < 3x ULN (<= 5x with liver mets); bilirubin <= 1.5x ULN", M, "AST 1.3x ULN"),
             c("exclusion", "BRAF V600 mutation", M, "BRAF wt"),
             c("exclusion", "Prior regorafenib, TAS-102, or fruquintinib", M, "none"),
             c("exclusion", "Urine protein >= 2+ or >= 1 g/24h (1+ requires UPCR or 24-h urine)", U, "dipstick 1+, UPCR not done"),
             c("exclusion", "Uncontrolled hypertension (>= 160/100 despite therapy)", M, "138/84"),
             c("exclusion", "VTE within 3 months; arterial event within 6 months", M, "none"),
         ]},
        {"nct": "NCT06589440", "expected_overall": "not_eligible_as_documented", "expected_rank": None,
         "rationale": "Requires CrCl >= 60 mL/min; estimated CrCl is ~55 (borderline - a measured CrCl could change this). Part 2 Cohort A excludes active liver metastases, though other cohorts enroll them. Seattle ~762 mi.",
         "criteria": [
             c("inclusion", "Non-MSI-H / non-dMMR metastatic CRC", M, "pMMR/MSS"),
             c("inclusion", "At least 1 prior chemotherapy regimen for metastatic CRC", M, "2 lines"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("inclusion", "Creatinine clearance >= 60 mL/min", N, "CrCl ~55 (estimated)"),
             c("inclusion", "Archival or fresh tumor tissue at screening", U, "not discussed"),
             c("exclusion", "Part 2 Cohort A only: active liver metastases", U, "active liver mets present; cohort-dependent"),
             c("exclusion", "Prior PD-1/PD-L1/CTLA-4 therapy", M, "none"),
             c("exclusion", "LVEF < 50%; troponin I > ULN", U, "not measured"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-06
V.append({
    "id": "CTH-06",
    "pseudonym": "Barbara (synthetic)",
    "tumor": "Newly diagnosed metastatic pancreatic adenocarcinoma, KRAS G12D, treatment-naive",
    "input_format": "patient_voice",
    "tests": ["time-sensitive window (metastatic diagnosis <= 6 weeks before consent)",
              "borderline albumin", "patient states she cannot travel far; trial requires return visits"],
    "input_text": """My name is Barbara, I'm 67, and I live in Hazard, Kentucky. About three weeks ago, on October 9th, they did a biopsy of a spot on my liver and told me it's pancreatic cancer that has already spread to the liver. The tumor is in the head of the pancreas. Before that, on October 5th, they put a stent in my bile duct because I turned yellow.

I haven't started any treatment yet. Last week the doctor said a gene test from the biopsy came back and it shows "KRAS G12D."

I read my patient portal: albumin 3.1, bilirubin 1.2 after the stent. Everything else was in the normal range they said, but I don't know all of the numbers. The CT said there are three spots in the liver, the biggest is 2.8 centimeters.

I have an underactive thyroid and I take levothyroxine. They told me I have diabetes now too, they think from the pancreas. Nothing in my brain that I know of. I've never had cancer before.

I'm still up and taking care of myself, but I've lost about 15 pounds. My daughter drives me. Honestly, I can't do more than a couple hours in the car each way. Lexington is about as far as I can go, that's around 150 miles.""",
    "gold_profile": {
        "demographics": {"age": 67, "sex": "female", "city": "Hazard", "state": "KY", "zip": "41701",
                         "search_radius_miles": 150},
        "diagnosis": {"primary": "Pancreatic ductal adenocarcinoma (head)", "icd10": "C25.0", "stage": "IV",
                      "date_dx": "2026-10-09", "metastatic_sites": ["liver (3 lesions, largest 2.8 cm)"],
                      "cns_metastases": "none known"},
        "biomarkers": {"KRAS": "G12D", "other_actionable_drivers": None},
        "prior_therapies": [{"line": None, "regimen": "biliary stent placement", "start": "2026-10-05",
                             "end": "2026-10-05", "reason_stopped": None}],
        "systemic_treatment_received": "none",
        "performance_status": {"ecog": "1 (inferred: self-care, weight loss)"},
        "labs": {"albumin_g_dL": 3.1, "bilirubin_mg_dL": 1.2, "other": "reported normal, values not supplied"},
        "comorbidities": ["hypothyroidism", "new-onset diabetes"],
        "medications": ["levothyroxine"],
        "measurable_disease": "liver lesion 2.8 cm",
        "missing_fields": ["complete labs", "QTcF", "other NGS results"],
    },
    "trials": [
        {"nct": "NCT07805954", "expected_overall": "likely_eligible_time_sensitive", "expected_rank": 1,
         "rationale": "First-line metastatic KRAS G12D pancreatic adenocarcinoma; metastatic diagnosis must be within 6 weeks of consent (window closes about 2026-11-20). Nearest site Mayo Clinic Jacksonville ~486 mi, far outside her 150-mile limit.",
         "criteria": [
             c("inclusion", "ECOG 0-1", M, "self-care, active"),
             c("inclusion", "Pancreatic adenocarcinoma not previously treated in the advanced/metastatic setting", M, "no treatment yet"),
             c("inclusion", "Metastatic diagnosis <= 6 weeks before informed consent", M, "diagnosed 2026-10-09 (window ends ~2026-11-20)"),
             c("inclusion", "Documented KRAS G12D", M, "KRAS G12D"),
             c("inclusion", "Measurable disease (RECIST 1.1)", M, "liver 2.8 cm"),
             c("inclusion", "Adequate organ function", U, "partial labs only"),
             c("exclusion", "Known driver with approved targeted therapy", U, "full NGS report not supplied"),
             c("exclusion", "Untreated CNS metastases", M, "none known"),
             c("exclusion", "Unable to take/absorb oral drug", M, "no issue reported"),
         ]},
        {"nct": "NCT07226856", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Clinical picture fits; requires mandatory research biopsies and return visits to the enrolling institution, which conflicts with her travel limit. Albumin is just above the 3.0 cutoff.",
         "criteria": [
             c("inclusion", "Pancreatic adenocarcinoma, initial diagnosis of metastatic disease", M, "yes"),
             c("inclusion", "ECOG 0-1", M, "self-care, active"),
             c("inclusion", "Measurable disease", M, "liver 2.8 cm"),
             c("inclusion", "Bilirubin <= 1.5x ULN", M, "1.2 mg/dL after stent"),
             c("inclusion", "Other labs (ANC, Plt, Hgb, CrCl, AST/ALT, INR) and QTcF <= 450", U, "values not supplied"),
             c("inclusion", "Willing to return to enrolling institution for follow-up; mandatory tissue and blood specimens", U, "states she cannot travel beyond ~150 miles"),
             c("exclusion", "Serum albumin < 3 g/dL", M, "3.1 (borderline)"),
             c("exclusion", "Active autoimmune disease (hypothyroidism on replacement allowed)", M, "hypothyroidism on levothyroxine"),
             c("exclusion", "Prior treatment for metastatic pancreatic cancer (biliary stent allowed)", M, "stent only"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-07
V.append({
    "id": "CTH-07",
    "pseudonym": "Harold (synthetic)",
    "tumor": "mCRPC after docetaxel (mHSPC), enzalutamide, and 177Lu-PSMA-617",
    "input_format": "clinician_narrative",
    "tests": ["rural patient with two good matches inside radius", "line-of-therapy counting across disease states",
              "PSMA radioligand washout window", "cohort assignment ambiguity"],
    "input_text": """GU ONCOLOGY NOTE - Spencer, Iowa outreach clinic - 10/22/2026

71 yo M w/ prostate adenoCA (Gleason 4+4=8), dx 02/2021 w/ bone mets (de novo mHSPC).
- Leuprolide continuous since 03/2021 (ongoing). Testosterone 14 ng/dL (10/15/26).
- Docetaxel x 6 cycles 04/2021-08/2021 (mHSPC).
- mCRPC 05/2023 -> enzalutamide 06/2023-02/2025 (PD).
- PSMA PET positive -> Lu-177 PSMA-617 x 6 cycles 04/2025-06/2026; last dose 06/10/2026.
No other systemic tx. No immunotherapy, no PARPi, no abiraterone.

Now progressing: PSA 12.1 (8/14) -> 18.4 (9/16) -> 33.9 (10/15). CT 10/10: new retroperitoneal LN 2.3 x 1.6 cm (short axis 1.6), bone scan w/ 2 new rib lesions. No brain mets known. Histology adenoCA only, no small cell.

ECOG 1 - farms part-time w/ son. Wt 84 kg.
PMH: CAD s/p DES 2019 (no events since), HTN, T2DM, no VTE, no autoimmune dz.
Labs 10/15/26: ANC 2.1, Hgb 10.4, Plt 118, eGFR (MDRD) 58, T bili 0.5, AST 24, ALT 19. Echo 07/2026 LVEF 55%. ECG QTcF 452. SpO2 96% RA.

Son can drive him; they would go up to ~200 miles (Sioux Falls, Omaha, Rochester).""",
    "gold_profile": {
        "demographics": {"age": 71, "sex": "male", "city": "Spencer", "state": "IA", "zip": "51301",
                         "search_radius_miles": 200},
        "vitals": {"weight_kg": 84},
        "diagnosis": {"primary": "Prostate adenocarcinoma, metastatic castration-resistant", "icd10": "C61",
                      "stage": "IVB", "date_dx": "2021-02", "gleason": "4+4=8",
                      "metastatic_sites": ["bone", "retroperitoneal lymph node"], "histology_small_cell": False},
        "biomarkers": {"PSMA_PET": "positive", "PSA_trend_ng_mL": [12.1, 18.4, 33.9], "testosterone_ng_dL": 14},
        "prior_therapies": [
            {"line": "mHSPC", "regimen": "leuprolide (continuous) + docetaxel x6", "start": "2021-03", "end": "2021-08 (docetaxel)"},
            {"line": "mCRPC-1", "regimen": "enzalutamide", "start": "2023-06", "end": "2025-02", "reason_stopped": "progression"},
            {"line": "mCRPC-2", "regimen": "177Lu-PSMA-617 x6", "start": "2025-04", "end": "2026-06-10", "reason_stopped": "progression"}],
        "performance_status": {"ecog": 1},
        "labs": {"date": "2026-10-15", "ANC_10e9_L": 2.1, "hemoglobin_g_dL": 10.4, "platelets_10e9_L": 118,
                 "eGFR_MDRD": 58, "bilirubin_mg_dL": 0.5, "AST_U_L": 24, "ALT_U_L": 19, "LVEF_pct": 55,
                 "QTcF_ms": 452, "SpO2_RA_pct": 96},
        "comorbidities": ["CAD s/p stent 2019", "hypertension", "type 2 diabetes"],
        "measurable_disease": "retroperitoneal LN 2.3 x 1.6 cm",
        "missing_fields": [],
    },
    "trials": [
        {"nct": "NCT04221542", "expected_overall": "likely_eligible", "expected_rank": 1,
         "rationale": "Open parts (4A expansion, 6, 7) per the record; Part 6 wants progression on exactly one non-abiraterone NHT with docetaxel only in mHSPC - matches. Sioux Falls ~84 mi.",
         "criteria": [
             c("inclusion", "Part 6: progression on exactly 1 NHT (enzalutamide/apalutamide/darolutamide); no prior abiraterone", M, "enzalutamide only"),
             c("inclusion", "Part 6: no chemotherapy in mCRPC; <= 6 cycles docetaxel in mHSPC", M, "docetaxel x6 in mHSPC"),
             c("inclusion", "Measurable lesion (RECIST 1.1) for Part 6", M, "RP node 1.6 cm short axis"),
             c("inclusion", "Continuous ADT with testosterone <= 50 ng/dL", M, "leuprolide, T 14"),
             c("inclusion", "PCWG3 progression (PSA rising on 2 occasions, nodal progression, or >= 2 new bone lesions)", M, "PSA 12.1 -> 18.4 -> 33.9; new node; 2 new rib lesions"),
             c("inclusion", "ECOG 0-1", M, "ECOG 1"),
             c("inclusion", "ANC >= 1, Plt >= 75, Hgb >= 9, eGFR >= 30, LVEF > 50%, QTcF <= 470, SpO2 > 92%", M, "all within limits"),
             c("exclusion", "PSMA radionuclide therapy within 2 months (prohibited entirely in Parts 3 and 4)", M, "last dose 2026-06-10 (~4.5 months); confirm Part 6/7 slot"),
             c("exclusion", "Small cell / neuroendocrine histology", M, "adenocarcinoma"),
             c("exclusion", "MI within 12 months; recent arterial/venous thrombosis", M, "stent 2019; no VTE"),
             c("exclusion", "Autoimmune disease requiring immunosuppression", M, "none"),
         ]},
        {"nct": "NCT03972657", "expected_overall": "likely_eligible", "expected_rank": 2,
         "rationale": "mCRPC cohorts require >= 2 prior lines including an ARPI and a lutetium PSMA radioligand - both present. Mayo Rochester ~147 mi.",
         "criteria": [
             c("inclusion", "Prostate adenocarcinoma without pure small cell", M, "adenocarcinoma"),
             c("inclusion", "PSA >= 4 ng/mL that progressed within 6 months before screening", M, "PSA 33.9, rising"),
             c("inclusion", ">= 2 prior lines in metastatic/CRPC setting including an ARPI and 177Lu-PSMA radioligand", M, "enzalutamide; 177Lu-PSMA-617"),
             c("exclusion", "Approved systemic therapy within 3 weeks / unrecovered toxicity", M, "last Lu-PSMA 06/2026"),
             c("exclusion", "Prior PSMA-targeting therapy other than radioligand", M, "none"),
             c("exclusion", "Prior anti-cancer immunotherapy (dose expansion)", M, "none"),
             c("exclusion", "Steroids > 10 mg prednisone/day; significant autoimmune disease", M, "none"),
         ]},
    ],
})

# ---------------------------------------------------------------- CTH-08
V.append({
    "id": "CTH-08",
    "pseudonym": "Joan (synthetic)",
    "tumor": "Triple-class refractory multiple myeloma after teclistamab",
    "input_format": "structured_json",
    "tests": ["alternative measurable-disease definitions (M-protein below 1 g/dL but FLC qualifies)",
              "prior BCMA bispecific not addressed by the record", "bispecific washout windows",
              "one trial within radius, one ~2,500 mi away"],
    "input_json": {
        "patient": {"age": 66, "sex": "female", "zip": "04401", "city": "Bangor", "state": "ME",
                    "search_radius_miles": 300, "height_cm": 163, "weight_kg": 64, "menopausal_status": "postmenopausal"},
        "diagnosis": {"cancer_type": "Multiple myeloma", "isotype": "IgG kappa", "icd10": "C90.00",
                      "diagnosis_date": "2019-01", "cytogenetics": "t(4;14)", "ISS_at_diagnosis": "II",
                      "extramedullary_or_CNS": "none"},
        "disease_measurements": {"date": "2026-10-16", "serum_M_protein_g_dL": 0.8, "involved_kappa_FLC_mg_dL": 14.2,
                                 "FLC_ratio": 18.5, "urine_M_protein_mg_24h": None},
        "prior_therapies": [
            {"line": 1, "regimen": "VRd induction -> autologous SCT -> lenalidomide maintenance", "start": "2019-02", "end": "2022-02", "reason_stopped": "progression"},
            {"line": 2, "regimen": "daratumumab + carfilzomib + dexamethasone", "start": "2022-03", "end": "2024-01", "reason_stopped": "progression"},
            {"line": 3, "regimen": "pomalidomide + elotuzumab + dexamethasone", "start": "2024-02", "end": "2024-11", "reason_stopped": "progression"},
            {"line": 4, "regimen": "teclistamab (BCMA x CD3 bispecific)", "start": "2024-12", "end": "2026-05-20", "best_response": "VGPR", "reason_stopped": "progression on therapy"}],
        "refractory_status": "triple-class refractory (IMiD, PI, anti-CD38)",
        "car_t_history": "none",
        "performance_status": {"ecog": 1},
        "labs": {"date": "2026-10-16", "ANC": 1.4, "hemoglobin": 9.6, "platelets": 88, "CrCl": 42,
                 "bilirubin": 0.7, "AST": 25, "ALT": 21, "ALP_xULN": 1.1},
        "comorbidities": ["grade 2 CRS on teclistamab (resolved)", "hypogammaglobulinemia on monthly IVIG",
                          "no history of VTE"],
        "medications": ["IVIG monthly", "acyclovir prophylaxis", "aspirin 81 mg"],
        "notes": "No growth factor or transfusion in last 30 days. Husband can drive to Boston."},
    "gold_profile": "same_as_input",
    "trials": [
        {"nct": "NCT07032714", "expected_overall": "likely_eligible", "expected_rank": 1,
         "rationale": "RRMM after >= 3 lines with IMiD, PI, anti-CD38; prior bispecific allowed if > 3 months ago; no prior GPRC5D therapy. Only the MGH site (Boston ~204 mi) is listed as recruiting.",
         "criteria": [
             c("inclusion", "ECOG <= 2", M, "ECOG 1"),
             c("inclusion", "Measurable disease (serum M-protein >= 0.5 g/dL, or FLC criteria)", M, "M-protein 0.8 g/dL"),
             c("inclusion", ">= 3 prior lines including IMiD, PI, anti-CD38", M, "4 lines"),
             c("inclusion", "Progression on or within 60 days of last therapy", M, "progressed on teclistamab"),
             c("inclusion", "ANC >= 1000 (no G-CSF 14 d), Plt >= 50k, Hgb >= 8, CrCl >= 30, bili < 1.5x, AST/ALT < 2.5x", M, "all within limits"),
             c("inclusion", "Able to take thromboprophylaxis", M, "already on aspirin"),
             c("exclusion", "Prior mezigdomide or iberdomide", M, "none"),
             c("exclusion", "Prior anti-GPRC5D therapy (e.g., talquetamab)", M, "none"),
             c("exclusion", "Bispecific antibody within 3 months", M, "last teclistamab 2026-05-20 (~5 months)"),
             c("exclusion", "Gene-modified cell therapy within 3 months", M, "none"),
             c("exclusion", "Primary refractory disease", M, "responded to first line"),
         ]},
        {"nct": "NCT07181941", "expected_overall": "possibly_eligible_needs_info", "expected_rank": 2,
         "rationale": "Qualifies by FLC even though serum M-protein is under 1 g/dL. The record explicitly allows prior BCMA ADCs but says nothing about prior BCMA bispecifics such as teclistamab - must be confirmed. Single site in Seattle (~2,517 mi).",
         "criteria": [
             c("inclusion", "Measurable disease: serum M >= 1 g/dL OR urine M >= 200 mg/24h OR involved FLC >= 10 mg/dL with abnormal ratio", M, "FLC 14.2 mg/dL, ratio 18.5 (M-protein alone would fail)"),
             c("inclusion", ">= 4 prior lines including PI, IMiD, anti-CD38", M, "4 lines"),
             c("inclusion", "ECOG <= 1", M, "ECOG 1"),
             c("inclusion", "Plt >= 50, ANC >= 1.0, Hgb >= 8, bili <= 1.5x, AST/ALT/ALP <= 2.5x, CrCl >= 30", M, "all within limits"),
             c("inclusion", "Prior BCMA-directed T-cell engager (teclistamab) - not addressed; only BCMA ADCs explicitly allowed", U, "confirm with site"),
             c("exclusion", "Prior CAR-T or gene therapy", M, "none"),
             c("exclusion", "Known CNS myeloma or meningeal involvement", M, "none"),
             c("exclusion", "Infection requiring IV anti-infectives within 2 weeks", M, "none reported (IVIG is not an anti-infective)"),
         ]},
    ],
})
