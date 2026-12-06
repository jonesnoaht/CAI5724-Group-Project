"""Fixture tests for concept 29 declared-literal residue.

Fixtures are test tokens. They are not authored clinical references.
"""

import ast
from pathlib import Path

from eval_checks.c29_identifier_literal_residue import (
    COMPARISON_RULES,
    CONCEPT_ID,
    evaluate,
)

PROFILE_ID = "CTH-fixture-29"
TRIAL_ID = "NCT00000029"
LITERALS = (
    "Margaret (synthetic)",
    "NCT00000029",
    "margaret.synthetic@example.test",
)
EXTRACT = (
    "Selected-trial discussion for NCT00000029. "
    "The fictional profile token Margaret (synthetic) appears here and "
    "Margaret (synthetic) appears again."
)
MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c29_identifier_literal_residue.py"
)


def _inputs(**overrides):
    payload = {
        "profile_id": PROFILE_ID,
        "selected_trial_id": TRIAL_ID,
        "snapshot_id": "fixture-snapshot-29",
        "extract_id": "fixture-extract-29",
        "declared_literals": list(LITERALS),
        "discussion_extract": EXTRACT,
    }
    payload.update(overrides)
    return payload


def test_completed_scan_reports_tested_list_rules_and_counts():
    result = evaluate(_inputs())

    assert set(result) == {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert result["concept_id"] == CONCEPT_ID == "c29"
    assert result["status"] == "failed"
    assert result["gaps"] == ["declared fictional identifier literals remain"]
    assert result["metric"]["numerator"] == 2
    assert result["metric"]["denominator"] == 3
    assert result["metric"]["remaining"] == 2
    assert result["parameters"]["tested_literals"] == list(LITERALS)
    assert result["parameters"]["comparison_rules"] == list(COMPARISON_RULES)
    assert result["parameters"]["occurrence_counts"] == {
        "Margaret (synthetic)": 2,
        "NCT00000029": 1,
        "margaret.synthetic@example.test": 0,
    }
    assert result["parameters"]["distinct_remaining"] == 2
    assert result["parameters"]["remaining_literals"] == [
        "Margaret (synthetic)",
        "NCT00000029",
    ]
    assert "not proof of general de-identification" in " ".join(COMPARISON_RULES)
    assert result["provenance"]["source_profile_id"] == PROFILE_ID
    assert result["provenance"]["selected_trial_id"] == TRIAL_ID
    assert result["provenance"]["extract_id"] == "fixture-extract-29"
    assert result["provenance"]["snapshot_id"] == "fixture-snapshot-29"
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["model_calls"] is False
    assert result["provenance"]["file_writes"] is False
    assert result["provenance"]["extract_sha256"]
    assert result["provenance"]["extract_char_count"] == len(EXTRACT)


def test_repeated_literals_count_occurrences_once_in_the_distinct_total():
    result = evaluate(
        _inputs(
            declared_literals=["Margaret (synthetic)"],
            discussion_extract="Margaret (synthetic). Again Margaret (synthetic).",
        )
    )

    assert result["status"] == "failed"
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 1
    assert result["parameters"]["occurrence_counts"]["Margaret (synthetic)"] == 2
    assert result["parameters"]["tested_literals"] == ["Margaret (synthetic)"]


def test_exact_detection_coverage_rejects_case_and_partial_literals():
    result = evaluate(
        _inputs(
            declared_literals=["Margaret (synthetic)", "NCT00000029"],
            discussion_extract="margaret (synthetic) discussed NCT0000002 only.",
        )
    )

    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["remaining"] == 0
    assert result["parameters"]["occurrence_counts"] == {
        "Margaret (synthetic)": 0,
        "NCT00000029": 0,
    }
    assert result["parameters"]["remaining_literals"] == []
    assert "Zero remaining is not proof of general de-identification" in (
        result["parameters"]["comparison_rules"]
    )


def test_shorter_declared_literal_counts_inside_a_longer_token():
    result = evaluate(
        _inputs(
            declared_literals=["ID12", "ID123"],
            discussion_extract="Token ID123 is present.",
        )
    )

    assert result["parameters"]["tested_literals"] == ["ID12", "ID123"]
    assert result["parameters"]["occurrence_counts"] == {"ID12": 1, "ID123": 1}
    assert result["metric"]["numerator"] == 2
    assert result["status"] == "failed"
    assert "inside a longer token" in " ".join(result["parameters"]["comparison_rules"])


def test_nonoverlapping_occurrence_count():
    result = evaluate(
        _inputs(declared_literals=["aa"], discussion_extract="aaa")
    )

    assert result["parameters"]["occurrence_counts"]["aa"] == 1
    assert result["metric"]["numerator"] == 1


def test_duplicate_declarations_keep_first_seen_order():
    declared = ["NCT00000029", "Margaret (synthetic)", "NCT00000029"]
    result = evaluate(_inputs(declared_literals=declared, discussion_extract=""))

    assert result["status"] == "ok"
    assert result["parameters"]["tested_literals"] == [
        "NCT00000029",
        "Margaret (synthetic)",
    ]
    assert result["parameters"]["collapsed_duplicates"] == ["NCT00000029"]
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["numerator"] == 0


def test_missing_declared_literal_list_is_a_gap_not_a_clean_scan():
    for payload in (
        None,
        {},
        _inputs(declared_literals=None),
        {
            "profile_id": PROFILE_ID,
            "selected_trial_id": TRIAL_ID,
            "discussion_extract": EXTRACT,
        },
    ):
        result = evaluate(payload)
        assert result["status"] == "gap"
        assert result["status"] != "ok"
        assert result["metric"]["remaining"] is None
        assert result["metric"]["numerator"] is None
        assert result["parameters"]["tested_literals"] is None
        assert "missing declared literal list" in result["gaps"]
        assert result["parameters"]["comparison_rules"] == list(COMPARISON_RULES)


def test_empty_declared_list_is_undefined_not_a_clean_scan():
    result = evaluate(_inputs(declared_literals=[]))

    assert result["status"] == "undefined"
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["numerator"] is None
    assert result["metric"]["remaining"] is None
    assert result["parameters"]["tested_literals"] == []
    assert result["parameters"]["reason"] == "empty declared literal list"
    assert result["gaps"] == []


def test_empty_extract_with_declared_literals_reports_zero_remaining():
    result = evaluate(_inputs(discussion_extract=""))

    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 3
    assert result["parameters"]["occurrence_counts"] == {
        literal: 0 for literal in LITERALS
    }
    assert result["provenance"]["extract_char_count"] == 0


def test_missing_extract_or_visit_context_is_a_gap():
    missing_extract = _inputs()
    del missing_extract["discussion_extract"]
    assert "missing discussion extract" in evaluate(missing_extract)["gaps"]

    missing_profile = _inputs(profile_id="")
    missing_trial = _inputs()
    del missing_trial["selected_trial_id"]
    assert "missing profile_id" in evaluate(missing_profile)["gaps"]
    assert "missing selected_trial_id" in evaluate(missing_trial)["gaps"]
    for result in (
        evaluate(missing_extract),
        evaluate(missing_profile),
        evaluate(missing_trial),
    ):
        assert result["status"] == "gap"
        assert result["metric"]["remaining"] is None


def test_non_string_and_unordered_literal_lists_fail():
    mixed = evaluate(_inputs(declared_literals=["NCT00000029", 29]))
    assert mixed["status"] == "failed"
    assert mixed["metric"]["remaining"] is None
    assert any("ordered sequence of strings" in item for item in mixed["gaps"])

    as_text = evaluate(_inputs(declared_literals="NCT00000029"))
    assert as_text["status"] == "failed"
    assert as_text["parameters"]["tested_literals"] is None

    unordered = evaluate(_inputs(declared_literals={"NCT00000029"}))
    assert unordered["status"] == "failed"


def test_blank_literals_do_not_enter_the_denominator():
    only_blank = evaluate(_inputs(declared_literals=["", "  "]))
    assert only_blank["status"] == "undefined"
    assert only_blank["metric"]["denominator"] == 0
    assert len(only_blank["parameters"]["excluded_literals"]) == 2

    mixed = evaluate(
        _inputs(
            declared_literals=["", "NCT00000029"],
            discussion_extract="no declared token",
        )
    )
    assert mixed["status"] == "ok"
    assert mixed["parameters"]["tested_literals"] == ["NCT00000029"]
    assert mixed["metric"]["denominator"] == 1
    assert mixed["parameters"]["excluded_literals"] == [{"index": 0, "literal": ""}]


def test_inputs_are_not_mutated_and_aliases_are_accepted():
    payload = _inputs()
    payload["declared_literals"] = ["NCT00000029", "NCT00000029"]
    before = {
        "literals": list(payload["declared_literals"]),
        "extract": payload["discussion_extract"],
    }
    result = evaluate(
        {
            "source_profile_id": PROFILE_ID,
            "trial_id": TRIAL_ID,
            "fictional_identifier_literals": payload["declared_literals"],
            "proposed_extract": payload["discussion_extract"],
        }
    )
    assert payload["declared_literals"] == before["literals"]
    assert payload["discussion_extract"] == before["extract"]
    assert result["parameters"]["tested_literals"] == ["NCT00000029"]
    assert result["provenance"]["source_profile_id"] == PROFILE_ID
    assert result["provenance"]["selected_trial_id"] == TRIAL_ID


def test_mapping_extract_uses_only_its_text_field():
    result = evaluate(
        _inputs(
            discussion_extract={
                "text": "No declared token in the preview body.",
                "hidden": "Margaret (synthetic)",
                "extract_id": "preview-body",
            },
            declared_literals=["Margaret (synthetic)"],
            extract_id=None,
        )
    )

    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 0
    assert result["provenance"]["extract_id"] == "preview-body"


def test_non_mapping_inputs_fail():
    result = evaluate(["not", "a", "mapping"])
    assert result["status"] == "failed"
    assert result["concept_id"] == "c29"
    assert "inputs must be a mapping" in result["gaps"]
    assert result["parameters"]["comparison_rules"] == list(COMPARISON_RULES)


def test_evaluate_does_not_open_files(monkeypatch):
    def refuse_open(*_args, **_kwargs):
        raise AssertionError("file open")

    monkeypatch.setattr("builtins.open", refuse_open)
    result = evaluate(_inputs(discussion_extract="no declared token"))
    assert result["status"] == "ok"
    assert result["provenance"]["file_writes"] is False
    assert result["provenance"]["live_store"] == "not_accessed"


def test_import_has_no_page_store_or_import_time_call():
    source = MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            raise AssertionError("import-time call")
    joined = " ".join(imported)
    for name in ("streamlit_app", "sqlite3", "eligibility_store", "navigator"):
        assert name not in joined
        assert name not in source
    assert "def evaluate(" in source
