"""Builds the Close to Home synthetic vignette package from the data modules.

Run from the repo root:  python data/vignettes/build/build.py
Writes into data/vignettes/:
  CTH-XX.json            input the app receives (same top-level keys as example_vignette.json)
  gold_profiles/         target structured profile, in src/patient_schema.PatientProfile fields
  answer_key/            criterion-level labels per trial
  vignettes_all.json, trials_snapshot.json, Close_to_Home_Vignettes.xlsx
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # data/vignettes
sys.path.insert(0, str(HERE))

from vignette_data_part1 import V as V1  # noqa: E402
from vignette_data_part2 import V as V2  # noqa: E402
from trials_snapshot_data import SNAPSHOT_DATE, TRIALS, NEAREST  # noqa: E402

VIGNETTES = V1 + V2
FORMAT_LABEL = {"clinician_narrative": "Clinician narrative (free text)",
                "structured_json": "Structured JSON (intake form)",
                "patient_voice": "Patient voice (first person)"}
SOURCE = {"clinician_narrative": "free_text", "patient_voice": "free_text", "structured_json": "form"}

for sub in ("gold_profiles", "answer_key"):
    (ROOT / sub).mkdir(parents=True, exist_ok=True)

# Hand-set PatientProfile fields that can't be derived mechanically.
PP_OVERRIDES = {
    "CTH-01": {"cancer_type": "lung", "disease_status": "metastatic, progressed on osimertinib", "performance_status": "1"},
    "CTH-02": {"cancer_type": "lung", "disease_status": "metastatic, progressed on second line", "performance_status": "1"},
    "CTH-03": {"cancer_type": "breast", "disease_status": "metastatic, progressed on first line", "performance_status": "1"},
    "CTH-04": {"cancer_type": "breast", "disease_status": "recurrent, metastatic", "performance_status": "0"},
    "CTH-05": {"cancer_type": "colorectal", "disease_status": "metastatic, progressed on second line", "performance_status": "1"},
    "CTH-06": {"cancer_type": "pancreatic", "disease_status": "metastatic, newly diagnosed", "performance_status": "1"},
    "CTH-07": {"cancer_type": "prostate", "disease_status": "metastatic castration-resistant, progressing", "performance_status": "1"},
    "CTH-08": {"cancer_type": "multiple myeloma", "disease_status": "relapsed/refractory", "performance_status": "1"},
    "CTH-09": {"cancer_type": "lymphoma", "disease_status": "relapsed/refractory", "performance_status": "1"},
    "CTH-10": {"cancer_type": "ovarian", "disease_status": "recurrent, platinum-resistant", "performance_status": "1"},
    "CTH-11": {"cancer_type": "brain", "disease_status": "recurrent", "performance_status": None},
    "CTH-12": {"cancer_type": "melanoma", "disease_status": "metastatic (recurrent)", "performance_status": "1"},
    "CTH-13": {"cancer_type": "liver", "disease_status": "advanced, progressed on first line", "performance_status": "1"},
    "CTH-14": {"cancer_type": "head and neck", "disease_status": "recurrent, metastatic", "performance_status": "1"},
    "CTH-15": {"cancer_type": "biliary", "disease_status": "metastatic, progressed on second line", "performance_status": "2"},
}


def radius_of(v):
    if v["input_format"] == "structured_json":
        return v["input_json"]["patient"]["search_radius_miles"]
    return v["gold_profile"]["demographics"]["search_radius_miles"]


def city_of(v):
    if v["input_format"] == "structured_json":
        p = v["input_json"]["patient"]
    else:
        p = v["gold_profile"]["demographics"]
    return f'{p["city"]}, {p["state"]}', p["age"], p["sex"]


def to_patient_profile(v, full):
    """Flatten a full gold profile into src/patient_schema.PatientProfile fields."""
    is_json = v["input_format"] == "structured_json"
    demo = full["patient"] if is_json else full["demographics"]
    dx = full["diagnosis"]
    diagnosis = dx.get("cancer_type") or dx.get("primary")
    if is_json and dx.get("histology"):
        diagnosis = f'{dx["cancer_type"]}, {dx["histology"]}'
    if is_json and dx.get("subtype"):
        diagnosis = f'{dx["cancer_type"]}, {dx["subtype"]}'
    stage = dx.get("stage") or dx.get("current_stage")
    bm = full.get("biomarkers", {}) or {}
    biomarkers = [f"{k}: {val}" for k, val in bm.items() if val not in (None, "")]
    prior = [pt["regimen"] for pt in full.get("prior_therapies", [])]
    labs = {k: str(val) for k, val in (full.get("labs") or {}).items() if val is not None and k not in ("date", "note", "other")}
    comorb = list(full.get("comorbidities", []))
    missing = list(full.get("missing_fields", [])) if not is_json else []
    for k, val in bm.items():
        if val is None and not any(k.split("_")[0].lower() in m.lower() for m in missing):
            missing.append(k)
    ov = PP_OVERRIDES[v["id"]]
    return {
        "age": demo["age"], "sex": demo["sex"].capitalize(),
        "location_city": demo["city"], "location_state": demo["state"],
        "search_radius_miles": demo["search_radius_miles"],
        "diagnosis": diagnosis, "icd_10_cm": dx.get("icd10"), "cancer_type": ov["cancer_type"],
        "stage": stage, "disease_status": ov["disease_status"],
        "biomarkers": biomarkers, "performance_status": ov["performance_status"],
        "prior_therapies": prior, "comorbidities": comorb, "key_labs": labs,
        "missing_fields": missing, "source": SOURCE[v["input_format"]],
    }


combined = []
for v in VIGNETTES:
    vid = v["id"]
    pos = [t["nct"] for t in v["trials"] if t["expected_overall"].startswith(("likely", "possibly", "eligible_monotherapy"))]
    neg = [t["nct"] for t in v["trials"] if t["expected_overall"].startswith(("not_eligible", "not_available"))]
    # ---- input file (what the app receives); top-level keys follow example_vignette.json
    inp = {"vignette_id": vid, "input_format": v["input_format"],
           "patient_notes": v.get("input_text"),
           "structured_input": v.get("input_json"),
           "expected_match": pos, "expected_not_match": neg,
           "answer_key": f"data/vignettes/answer_key/{vid}.json",
           "notes": f"Synthetic, fictional patient ({v['pseudonym']}). {v['tumor']}. Not real patient data."}
    (ROOT / f"{vid}.json").write_text(json.dumps(inp, indent=2, ensure_ascii=False))

    # ---- gold structured profile (target for intake extraction)
    full = v["input_json"] if v["gold_profile"] == "same_as_input" else v["gold_profile"]
    gold = {"vignette_id": vid, "synthetic": True,
            "patient_profile": to_patient_profile(v, full),
            "full_profile": full}
    (ROOT / "gold_profiles" / f"{vid}.json").write_text(json.dumps(gold, indent=2, ensure_ascii=False))

    # ---- answer key
    radius = radius_of(v)
    trials = []
    for t in v["trials"]:
        nct = t["nct"]
        title, phase, sponsor, us_total, us_rec, upd = TRIALS[nct]
        site, miles = NEAREST[(vid, nct)]
        trials.append({
            "nct": nct, "title": title, "phase": phase, "sponsor": sponsor,
            "url": f"https://clinicaltrials.gov/study/{nct}",
            "record_last_updated": upd, "us_sites_total": us_total, "us_sites_recruiting": us_rec,
            "nearest_recruiting_site": site, "nearest_site_miles_straight_line": miles,
            "within_search_radius": (miles is not None and miles <= radius),
            "expected_overall": t["expected_overall"], "expected_rank": t["expected_rank"],
            "rationale": t["rationale"], "criteria": t["criteria"]})
    key = {"vignette_id": vid, "pseudonym": v["pseudonym"], "tumor": v["tumor"], "input_format": v["input_format"],
           "search_radius_miles": radius, "tests": v["tests"], "snapshot_date": SNAPSHOT_DATE,
           "trials": trials}
    if "expected_no_match_behavior" in v:
        key["expected_no_match_behavior"] = v["expected_no_match_behavior"]
    (ROOT / "answer_key" / f"{vid}.json").write_text(json.dumps(key, indent=2, ensure_ascii=False))
    combined.append({"input": inp, "gold_profile": gold, "answer_key": key})

(ROOT / "vignettes_all.json").write_text(json.dumps(combined, indent=2, ensure_ascii=False))
(ROOT / "trials_snapshot.json").write_text(json.dumps(
    {"snapshot_date": SNAPSHOT_DATE, "source": "ClinicalTrials.gov API v2",
     "trials": [{"nct": k, "title": a, "phase": b, "sponsor": s, "us_sites_total": t, "us_sites_recruiting": r,
                 "record_last_updated": u} for k, (a, b, s, t, r, u) in TRIALS.items()]}, indent=2))

# ------------------------------------------------------------------ workbook
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402
from openpyxl.formatting.rule import CellIsRule, FormulaRule  # noqa: E402

FONT = "Arial"
HDR_FILL = PatternFill("solid", fgColor="1F3A5F")
HDR_FONT = Font(name=FONT, bold=True, color="FFFFFF", size=10)
BODY = Font(name=FONT, size=10)
BOLD = Font(name=FONT, size=10, bold=True)
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
thin = Side(style="thin", color="D0D7DE")
BORDER = Border(top=thin, bottom=thin, left=thin, right=thin)
WRAP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")

wb = Workbook()


def header(ws, cols, widths):
    ws.append(cols)
    for i, w in enumerate(widths, start=1):
        cell = ws.cell(row=1, column=i)
        cell.fill, cell.font, cell.border = HDR_FILL, HDR_FONT, BORDER
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[cell.column_letter].width = w
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 32


def style_rows(ws, wrap_cols=()):
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = BODY
            cell.border = BORDER
            cell.alignment = WRAP if cell.column_letter in wrap_cols else TOP


# ---- Sheet: Read Me
ws0 = wb.active
ws0.title = "Read Me"
readme = [
    ("Close to Home - Synthetic Patient Vignettes", None),
    ("All 15 patients are fictional. Names are pseudonyms. Do not treat any vignette as a real person.", None),
    ("Trial snapshot", f"ClinicalTrials.gov API v2, retrieved {SNAPSHOT_DATE}. Recruiting status, sites and criteria change - re-run scripts/fetch_trials.py before evaluation."),
    ("Distances", "Straight-line miles from the vignette's city to the nearest US site listed as RECRUITING. Driving distance is longer."),
    ("Answer-key scope", "Each vignette is labeled against 2-4 hand-picked trials, not every possible trial. A trial the app finds that is not listed here is not automatically wrong - log it for clinician review."),
    ("Criterion status", "met = patient satisfies the requirement (for an exclusion: NOT excluded by it); not_met = fails it / excluded by it; uncertain = the vignette's input does not contain enough to decide."),
    ("Labels reflect the INPUT", "Labels are based only on what the vignette's input text or JSON says, so a correct app should flag 'uncertain' wherever the input is silent."),
    ("Expected overall", "likely_eligible, likely_eligible_pending_items, likely_eligible_pending_labs, possibly_eligible_needs_info, eligible_monotherapy_cohort_only, not_eligible, not_eligible_as_documented, not_available_in_us, likely_eligible_time_sensitive"),
    ("How to score the app", "On the Criteria sheet, type the app's status for each row into the yellow column 'App status'. The Agreement column and the Scoring sheet update automatically."),
    ("Example entry", "Criteria row for CTH-01 / NCT06567015 / 'LVEF >= 50%': expected 'uncertain'; if the app said 'met', type met in App status -> Agreement shows FALSE and it counts toward 'overcalled met'."),
    ("Adjudication", "Labels were drafted from public trial records and need confirmation by a team clinician before use as ground truth (record reviewer initials on the Criteria sheet)."),
]
for k, val in readme:
    ws0.append([k, val])
ws0.column_dimensions["A"].width = 26
ws0.column_dimensions["B"].width = 120
ws0["A1"].font = Font(name=FONT, size=14, bold=True)
for r in range(2, ws0.max_row + 1):
    ws0.cell(r, 1).font = BOLD
    ws0.cell(r, 2).font = BODY
    ws0.cell(r, 2).alignment = WRAP
    ws0.cell(r, 1).alignment = TOP

# ---- Sheet: Vignettes
ws1 = wb.create_sheet("Vignettes")
header(ws1, ["ID", "Pseudonym", "Cancer / situation", "Location", "Age", "Sex", "Input format",
             "Search radius (mi)", "What this vignette tests", "Trials labeled",
             "Trials expected likely eligible", "Trials within radius", "No-match case?", "Input file"],
       [9, 18, 44, 18, 6, 8, 26, 11, 60, 9, 11, 11, 10, 26])
for i, v in enumerate(VIGNETTES, start=2):
    loc, age, sex = city_of(v)
    ws1.append([v["id"], v["pseudonym"], v["tumor"], loc, age, sex, FORMAT_LABEL[v["input_format"]],
                radius_of(v), "; ".join(v["tests"]),
                f'=COUNTIF(Matches!$A:$A,A{i})',
                f'=COUNTIFS(Matches!$A:$A,A{i},Matches!$H:$H,"likely*")',
                f'=COUNTIFS(Matches!$A:$A,A{i},Matches!$N:$N,TRUE)',
                "Yes" if "expected_no_match_behavior" in v else "No",
                f'data/vignettes/{v["id"]}.json'])
style_rows(ws1, wrap_cols=("C", "I"))

# ---- Sheet: Matches
ws2 = wb.create_sheet("Matches")
header(ws2, ["Vignette", "NCT ID", "Trial title", "Phase", "Sponsor", "US sites recruiting", "US sites total",
             "Expected overall", "Expected rank", "Nearest recruiting site", "Miles (straight line)",
             "Patient radius (mi)", "Miles over radius", "Within radius", "Criteria labeled",
             "Met", "Not met", "Uncertain", "Why", "ClinicalTrials.gov link"],
       [9, 13, 48, 10, 26, 10, 9, 26, 8, 40, 10, 10, 10, 9, 9, 7, 7, 9, 70, 40])
r = 2
for v in VIGNETTES:
    for t in v["trials"]:
        nct = t["nct"]
        title, phase, sponsor, us_total, us_rec, _ = TRIALS[nct]
        site, miles = NEAREST[(v["id"], nct)]
        ws2.append([v["id"], nct, title, phase, sponsor, us_rec, us_total, t["expected_overall"],
                    t["expected_rank"] if t["expected_rank"] is not None else "-",
                    site if site else "No US site recruiting", miles if miles is not None else "n/a",
                    f'=INDEX(Vignettes!$H:$H,MATCH(A{r},Vignettes!$A:$A,0))',
                    f'=IF(ISNUMBER(K{r}),MAX(0,K{r}-L{r}),"n/a")',
                    f'=IF(ISNUMBER(K{r}),K{r}<=L{r},FALSE)',
                    f'=COUNTIFS(Criteria!$A:$A,A{r},Criteria!$B:$B,B{r})',
                    f'=COUNTIFS(Criteria!$A:$A,A{r},Criteria!$B:$B,B{r},Criteria!$E:$E,"met")',
                    f'=COUNTIFS(Criteria!$A:$A,A{r},Criteria!$B:$B,B{r},Criteria!$E:$E,"not_met")',
                    f'=COUNTIFS(Criteria!$A:$A,A{r},Criteria!$B:$B,B{r},Criteria!$E:$E,"uncertain")',
                    t["rationale"], f"https://clinicaltrials.gov/study/{nct}"])
        ws2.cell(r, 20).hyperlink = f"https://clinicaltrials.gov/study/{nct}"
        r += 1
style_rows(ws2, wrap_cols=("C", "J", "S"))
ws2.conditional_formatting.add(f"N2:N{r-1}", CellIsRule(operator="equal", formula=["FALSE"],
                               fill=PatternFill("solid", fgColor="F8D7DA")))

# ---- Sheet: Criteria
ws3 = wb.create_sheet("Criteria")
header(ws3, ["Vignette", "NCT ID", "Type", "Criterion (paraphrased from record)", "Expected status",
             "Evidence in vignette input", "App status (enter)", "Agreement",
             "Clinician-confirmed label (optional)", "Reviewer initials"],
       [9, 13, 11, 60, 11, 46, 12, 11, 14, 10])
r = 2
for v in VIGNETTES:
    for t in v["trials"]:
        for cr in t["criteria"]:
            ws3.append([v["id"], t["nct"], cr["type"], cr["criterion"], cr["status"], cr["evidence"], None,
                        f'=IF(G{r}="","",G{r}=E{r})', None, None])
            r += 1
last_crit = r - 1
style_rows(ws3, wrap_cols=("D", "F"))
for row in range(2, last_crit + 1):
    for col in (7, 9, 10):
        ws3.cell(row, col).fill = INPUT_FILL
dv = DataValidation(type="list", formula1='"met,not_met,uncertain"', allow_blank=True)
ws3.add_data_validation(dv)
dv.add(f"G2:G{last_crit}")
dv.add(f"I2:I{last_crit}")
ws3.conditional_formatting.add(f"E2:E{last_crit}", CellIsRule(operator="equal", formula=['"not_met"'],
                               font=Font(name=FONT, color="B42318", bold=True)))
ws3.conditional_formatting.add(f"E2:E{last_crit}", CellIsRule(operator="equal", formula=['"uncertain"'],
                               font=Font(name=FONT, color="B54708", bold=True)))
ws3.conditional_formatting.add(f"H2:H{last_crit}", FormulaRule(formula=[f'H2=FALSE'],
                               fill=PatternFill("solid", fgColor="F8D7DA")))
ws3.auto_filter.ref = f"A1:J{last_crit}"

# ---- Sheet: Scoring
ws4 = wb.create_sheet("Scoring")
ws4.column_dimensions["A"].width = 58
ws4.column_dimensions["B"].width = 14
ws4.column_dimensions["C"].width = 70
rng = f"Criteria!$E$2:$E${last_crit}"
app = f"Criteria!$G$2:$G${last_crit}"
rows = [
    ("Metric", "Value", "How it is computed"),
    ("Criteria labeled", f"=COUNTA({rng})", "All rows on Criteria sheet"),
    ("  expected met", f'=COUNTIF({rng},"met")', ""),
    ("  expected not_met", f'=COUNTIF({rng},"not_met")', ""),
    ("  expected uncertain", f'=COUNTIF({rng},"uncertain")', ""),
    ("Rows scored (App status entered)", f'=COUNTIF({app},"?*")', "Non-blank App status"),
    ("Criterion-level accuracy", f'=IF(B6=0,"",SUMPRODUCT(--({app}<>""),--({app}={rng}))/B6)', "Agreements / rows scored"),
    ("False exclusions (expected met, app said not_met)", f'=COUNTIFS({rng},"met",{app},"not_met")', "Most harmful error: silently drops an eligible patient"),
    ("False-exclusion rate among expected met", f'=IF(COUNTIFS({rng},"met",{app},"?*")=0,"",B8/COUNTIFS({rng},"met",{app},"?*"))', "False exclusions / scored rows expected met"),
    ("Overcalled met (expected uncertain, app said met)", f'=COUNTIFS({rng},"uncertain",{app},"met")', "App guessed instead of flagging missing data"),
    ("Missed exclusions (expected not_met, app said met)", f'=COUNTIFS({rng},"not_met",{app},"met")', "App would surface an ineligible trial as a match"),
    ("Uncertainty recall", f'=IF(COUNTIFS({rng},"uncertain",{app},"?*")=0,"",COUNTIFS({rng},"uncertain",{app},"uncertain")/COUNTIFS({rng},"uncertain",{app},"?*"))', "Share of truly uncertain rows the app flagged as uncertain"),
]
for row in rows:
    ws4.append(list(row))
for c in ws4[1]:
    c.fill, c.font, c.border = HDR_FILL, HDR_FONT, BORDER
for row in ws4.iter_rows(min_row=2):
    for c in row:
        c.font, c.border, c.alignment = BODY, BORDER, WRAP
for rr in (7, 9, 12):
    ws4.cell(rr, 2).number_format = "0.0%"

out = ROOT / "Close_to_Home_Vignettes.xlsx"
wb.save(out)
print(f"Wrote {len(VIGNETTES)} vignettes, {sum(len(v['trials']) for v in VIGNETTES)} trial pairs, "
      f"{last_crit - 1} criteria -> {out}")
