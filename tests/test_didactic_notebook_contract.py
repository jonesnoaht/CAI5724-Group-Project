"""Contract for the didactic evaluation notebook. Loads JSON only."""

import json
import re
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "evaluation.ipynb"

MODULE_NAMES = (
    "c11_review_depth_recall",
    "c12_partition_group_overlap",
    "c13_frozen_policy_recall",
    "c14_preprocessing_group_leakage",
    "c15_development_heldout_gap",
    "c16_wording_set_agreement",
    "c17_snapshot_replay",
    "c18_stable_order_reference",
    "c20_statement_omission_rank",
    "c21_cosine_scale_invariance",
    "c22_theme_similarity_gap",
    "c24_clarification_review_utility",
    "c26_review_set_coverage",
    "c28_masked_assertion_preservation",
    "c29_identifier_literal_residue",
    "c30_numeric_representation_boundaries",
    "c31_cosine_arithmetic_reference",
    "c32_profile_result_identity",
    "c33_visit_retrieval_parity",
    "c34_effective_call_arguments",
)

_CONCEPT_8 = re.compile(r"concept[\s-]+8\b", re.IGNORECASE)


def _cell_text(cell):
    source = cell["source"]
    if isinstance(source, list):
        return "".join(source)
    return source


def test_didactic_notebook_contract():
    notebook = json.loads(NOTEBOOK.read_text())
    assert notebook["nbformat"] == 4
    assert isinstance(notebook["cells"], list) and notebook["cells"]
    for cell in notebook["cells"]:
        assert cell["cell_type"] in {"markdown", "code", "raw"}
        assert "source" in cell

    texts = [_cell_text(cell) for cell in notebook["cells"]]
    joined = "\n".join(texts)
    for name in MODULE_NAMES:
        assert name in joined

    prior = "\n".join(
        text for text in texts if not any(name in text for name in MODULE_NAMES)
    ).lower().replace("_", " ")
    assert "duplicate trial identity" in prior
    assert "scope recall" in prior

    for text in texts:
        assert _CONCEPT_8.search(text) is None
        assert "c8_" not in text
