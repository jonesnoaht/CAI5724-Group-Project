"""Stored studies are listable without embeddings. Temp databases only."""

from __future__ import annotations

import sqlite3

import pytest


def _trial(nct_id: str, title: str, condition: str):
    from src.clinicaltrials_client import TrialRecord

    return TrialRecord(
        nct_id=nct_id,
        title=title,
        condition=condition,
        brief_summary="Stored summary",
        eligibility_criteria="Age >= 18 years and documented disease",
        phase="Phase 2",
        sponsor="Example Sponsor",
        locations=[{"facility": "UF", "city": "Gainesville", "state": "FL", "country": "US"}],
        url=f"https://clinicaltrials.gov/study/{nct_id}",
    )


def _store_unembedded(db, trials):
    from src.eligibility_store import commit_harvest_page, open_harvest_run

    run = open_harvest_run(db)
    commit_harvest_page(
        db,
        run["id"],
        trials,
        next_page_token="more",
        upstream_total=len(trials) + 10,
        observed_at="2026-12-02T18:00:00+00:00",
    )


def test_list_and_get_reach_every_unembedded_id_past_five(tmp_path):
    from src.eligibility_store import get_study, list_studies

    db = tmp_path / "eligibility.sqlite"
    trials = [
        _trial(f"NCT0000000{i}", f"Study {i}", "Non-small cell lung cancer")
        for i in range(1, 8)
    ]
    _store_unembedded(db, trials)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM statements").fetchone()[0] == 0

    first = list_studies(0, 5, None, db)
    second = list_studies(5, 5, None, db)
    ids = [item.nct_id for item in first + second]
    assert len(first) == 5
    assert len(second) == 2
    assert ids == [f"NCT0000000{i}" for i in range(1, 8)]
    reached = get_study(second[0].nct_id, db)
    assert reached is not None
    assert reached.nct_id == "NCT00000006"
    assert reached.title == "Study 6"
    assert reached.locations[0]["city"] == "Gainesville"
    assert list_studies(7, 5, None, db) == []


def test_get_study_missing_is_none(tmp_path):
    from src.eligibility_store import get_study, open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    open_harvest_run(db)
    assert get_study("NCT99999999", db) is None


def test_filters_keep_unembedded_matches(tmp_path):
    from src.eligibility_store import list_studies

    db = tmp_path / "eligibility.sqlite"
    _store_unembedded(
        db,
        [
            _trial("NCT00000001", "Lung study", "Non-small cell lung cancer"),
            _trial("NCT00000002", "Breast study", "Breast cancer"),
            _trial("NCT00000003", "Another lung study", "Lung adenocarcinoma"),
        ],
    )
    lung = list_studies(0, 10, {"condition": "lung"}, db)
    assert [item.nct_id for item in lung] == ["NCT00000001", "NCT00000003"]


def test_unknown_filter_is_rejected(tmp_path):
    from src.eligibility_store import list_studies, open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    open_harvest_run(db)
    with pytest.raises(ValueError, match="filter"):
        list_studies(0, 10, {"everything": True}, db)


def test_default_store_path_is_the_checkout_index():
    from src.eligibility_store import INDEX_PATH

    assert INDEX_PATH.name == "eligibility.sqlite"
    assert INDEX_PATH.parent.name == ".trial_index"
