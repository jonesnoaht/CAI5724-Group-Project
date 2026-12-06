"""Fixture tests for concept 28 masked-assertion preservation.

Assertions in this file are test-only. They are not authored clinical
references and they are not measured corpus results.
"""

import ast
import copy
from pathlib import Path

from eval_checks.c28_masked_assertion_preservation import (
    CONCEPT_ID,
    PRESERVATION_COMPARISON,
    evaluate,
)


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "eval_checks" / "c28_masked_assertion_preservation.py"

ORIGINAL = (
    "FIXTURE-NAME lives in FIXTURE-CITY. "
    "No chest pain was reported. "
    "ECOG 1. "
    "The study drug was held."
)

NEGATION = "No chest pain was reported."
ECOG = "ECOG 1."
HELD = "The study drug was held."


def _assertions(*texts):
    rows = []
    for text in texts:
        rows.append(
            {
                "id": {
                    NEGATION: "negation",
                    ECOG: "ecog",
                    HELD: "held",
                }[text],
                "text": text,
                "evidence_label": "test-only",
            }
        )
    return rows


def _inputs(**overrides):
    payload = {
        "profile_id": "CTH-FIXTURE",
        "snapshot_id": "fixture-snapshot",
        "original_text": ORIGINAL,
        "masked_text": (
            "[NAME] lives in [CITY]. "
            "No chest pain was reported. "
            "ECOG 1. "
            "The study drug was held."
        ),
        "protected_assertions": _assertions(NEGATION, ECOG, HELD),
        "evidence_label": "test-only",
        "fixture": True,
    }
    payload.update(overrides)
    return payload


def test_preserved_assertions_are_a_completed_zero_count():
    result = evaluate(_inputs())

    assert result["concept_id"] == CONCEPT_ID == "c28"
    assert set(result) == {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 3
    assert result["metric"]["changed_count"] == 0
    assert result["metric"]["changed_assertions"] == []
    preserved = {row["id"]: row for row in result["metric"]["preserved_assertions"]}
    assert set(preserved) == {"negation", "ecog", "held"}
    assert all(row["change"] == "preserved" for row in preserved.values())
    assert all(row["label"] == "test-only" for row in preserved.values())
    assert result["parameters"]["preservation_comparison"] == PRESERVATION_COMPARISON
    assert result["provenance"]["evidence_label"] == "test-only"
    assert result["provenance"]["independently_authored_clinical_reference"] is False
    assert result["provenance"]["measured_corpus_result"] is False
    assert result["provenance"]["original_evidence"]["text"] == ORIGINAL
    assert "No chest pain was reported." in result["provenance"]["transformed_evidence"]["text"]
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["file_writes"] is False


def test_deleted_negation_is_counted_and_identified():
    result = evaluate(
        _inputs(
            masked_text=(
                "[NAME] lives in [CITY]. "
                "Chest pain was reported. "
                "ECOG 1. "
                "The study drug was held."
            )
        )
    )

    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 3
    assert result["metric"]["changed_count"] == 1
    changed = result["metric"]["changed_assertions"]
    assert len(changed) == 1
    assert changed[0]["id"] == "negation"
    assert changed[0]["change"] == "negation_deleted"
    assert changed[0]["label"] == "test-only"
    assert changed[0]["original_evidence"] == NEGATION
    assert "chest pain was reported" in changed[0]["transformed_evidence"].lower()
    assert changed[0]["transformed_evidence"].lower().startswith("no ") is False
    preserved_ids = {row["id"] for row in result["metric"]["preserved_assertions"]}
    assert preserved_ids == {"ecog", "held"}


def test_lowercase_deleted_negation_is_identified():
    result = evaluate(
        _inputs(
            masked_text=(
                "[NAME] lives in [CITY]. "
                "chest pain was reported. "
                "ECOG 1. "
                "The study drug was held."
            )
        )
    )

    changed = result["metric"]["changed_assertions"]
    assert result["status"] == "ok"
    assert [row["id"] for row in changed] == ["negation"]
    assert changed[0]["change"] == "negation_deleted"


def test_omitted_assertion_is_counted_and_identified():
    result = evaluate(
        _inputs(
            masked_text=(
                "[NAME] lives in [CITY]. "
                "No chest pain was reported. "
                "The study drug was held."
            )
        )
    )

    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 3
    changed = result["metric"]["changed_assertions"]
    assert len(changed) == 1
    assert changed[0]["id"] == "ecog"
    assert changed[0]["change"] == "omitted"
    assert changed[0]["original_evidence"] == ECOG
    assert changed[0]["transformed_evidence"] is None
    assert changed[0]["label"] == "test-only"
    assert {row["id"] for row in result["metric"]["preserved_assertions"]} == {
        "negation",
        "held",
    }


def test_omitted_and_deleted_negation_are_both_counted():
    result = evaluate(
        _inputs(
            masked_text="[NAME] lives in [CITY]. Chest pain was reported."
        )
    )

    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 3
    assert result["metric"]["denominator"] == 3
    by_id = {row["id"]: row["change"] for row in result["metric"]["changed_assertions"]}
    assert by_id == {
        "negation": "negation_deleted",
        "ecog": "omitted",
        "held": "omitted",
    }
    assert result["metric"]["preserved_assertions"] == []


def test_positive_change_count_stays_a_measurement():
    result = evaluate(
        _inputs(masked_text="[NAME] lives in [CITY]. Chest pain was reported.")
    )
    assert result["status"] == "ok"
    assert result["metric"]["changed_count"] == 3


def test_missing_manifest_is_a_gap():
    inputs = _inputs()
    del inputs["protected_assertions"]
    result = evaluate(inputs)

    assert result["status"] == "gap"
    assert result["metric"]["numerator"] is None
    assert result["metric"]["denominator"] is None
    assert result["metric"]["changed_count"] is None
    assert any(item.startswith("missing_manifest:") for item in result["gaps"])
    assert result["parameters"]["preservation_comparison"] == PRESERVATION_COMPARISON


def test_missing_masked_text_is_a_gap():
    inputs = _inputs()
    del inputs["masked_text"]
    result = evaluate(inputs)

    assert result["status"] == "gap"
    assert result["metric"]["numerator"] is None
    assert any(item.startswith("missing_masked_text:") for item in result["gaps"])
    assert result["provenance"]["evidence_label"] == "test-only"


def test_missing_original_text_is_a_gap():
    inputs = _inputs()
    del inputs["original_text"]
    result = evaluate(inputs)

    assert result["status"] == "gap"
    assert any(item.startswith("missing_original_text:") for item in result["gaps"])
    assert result["metric"]["changed_count"] is None


def test_empty_manifest_has_an_undefined_denominator():
    result = evaluate(_inputs(protected_assertions=[]))

    assert result["status"] == "undefined"
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["numerator"] is None
    assert result["metric"]["changed_count"] is None
    assert result["parameters"]["preservation_comparison"] == PRESERVATION_COMPARISON


def test_assertion_absent_from_original_is_a_gap():
    inputs = _inputs()
    inputs["protected_assertions"] = _assertions(NEGATION) + [
        {
            "id": "extra",
            "text": "Fever was denied.",
            "evidence_label": "test-only",
        }
    ]
    result = evaluate(inputs)

    assert result["status"] == "gap"
    assert result["metric"]["numerator"] is None
    assert any(
        item.startswith("assertion_absent_from_original:") and "extra" in item
        for item in result["gaps"]
    )


def test_fixture_label_stays_test_only_even_if_called_authored():
    result = evaluate(
        _inputs(evidence_label="authored", fixture=True)
    )

    assert result["provenance"]["evidence_label"] == "test-only"
    assert result["provenance"]["independently_authored_clinical_reference"] is False
    assert result["provenance"]["measured_corpus_result"] is False
    labels = {row["label"] for row in result["metric"]["preserved_assertions"]}
    assert labels == {"test-only"}
    assert "authored clinical reference" not in str(result["provenance"]).lower()


def test_notable_is_not_treated_as_deleted_negation():
    text = "Notable fatigue was reported."
    result = evaluate(
        _inputs(
            original_text=text,
            masked_text="fatigue was reported.",
            protected_assertions=[
                {
                    "id": "notable",
                    "text": text,
                    "evidence_label": "test-only",
                }
            ],
        )
    )

    assert result["status"] == "ok"
    assert result["metric"]["changed_count"] == 1
    assert result["metric"]["changed_assertions"][0]["change"] == "omitted"


def test_original_inputs_are_not_mutated():
    inputs = _inputs()
    before = copy.deepcopy(inputs)
    evaluate(inputs)
    assert inputs == before


def test_store_write_request_fails_without_writing(tmp_path):
    target = tmp_path / "should-not-exist.txt"
    result = evaluate(_inputs(write_store=True, write_path=str(target)))

    assert result["status"] == "failed"
    assert any(item.startswith("store_write_refused:") for item in result["gaps"])
    assert target.exists() is False
    assert result["provenance"]["file_writes"] is False
    assert result["provenance"]["live_store"] == "not_accessed"


def test_import_has_no_scan_or_write():
    source = MODULE_PATH.read_text()
    tree = ast.parse(source)
    imported = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            raise AssertionError("import-time call")
    banned = (
        "navigator",
        "eligibility_store",
        "sentence_transformers",
        "sqlite3",
        "pathlib",
    )
    joined = " ".join(imported)
    for name in banned:
        assert name not in joined
    assert "def evaluate(" in source
    assert "open(" not in source
