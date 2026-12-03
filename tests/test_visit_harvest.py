"""Resumable recruiting-cancer harvest. Temp databases only. No live store."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARVEST_SCRIPT = ROOT / "scripts" / "index_recruiting_cancer.py"
EMBED_SCRIPT = ROOT / "scripts" / "embed_missing_trials.py"


def _trial(nct_id: str, title: str | None = None, condition: str = "Cancer"):
    from src.clinicaltrials_client import TrialRecord

    return TrialRecord(
        nct_id=nct_id,
        title=title or nct_id,
        condition=condition,
        brief_summary="Stored summary",
        eligibility_criteria="Age >= 18 years and documented disease",
        phase="Phase 2",
        sponsor="Example Sponsor",
        locations=[{"facility": "UF", "city": "Gainesville", "state": "FL", "country": "US", "status": "RECRUITING"}],
        url=f"https://clinicaltrials.gov/study/{nct_id}",
    )


class _Page:
    def __init__(self, records, next_page_token, total_count):
        self.records = records
        self.next_page_token = next_page_token
        self.total_count = total_count


class _Expired(Exception):
    expired_page_token = True

    def __init__(self, token: str):
        self.token = token
        super().__init__(
            "The data have probably changed while you were paginating. "
            "Please, start over from the first page."
        )


def test_versioned_migration_preserves_existing_rows(tmp_path):
    from src.eligibility_store import harvest_status, list_studies

    db = tmp_path / "eligibility.sqlite"
    conn = sqlite3.connect(db)
    conn.execute(
        """
        CREATE TABLE corpus_trials (
            nct_id TEXT PRIMARY KEY,
            title TEXT,
            condition TEXT,
            eligibility TEXT,
            brief_summary TEXT,
            phase TEXT,
            sponsor TEXT,
            url TEXT,
            locations_json TEXT
        )
        """
    )
    conn.execute(
        "INSERT INTO corpus_trials (nct_id, title, condition, eligibility, brief_summary, locations_json) "
        "VALUES ('NCT00000001', 'Kept', 'Cancer', 'Age >= 18 years and documented disease', 's', '[]')"
    )
    conn.commit()
    conn.close()

    status = harvest_status(db)
    again = harvest_status(db)
    assert status["schema_version"] >= 2
    assert again["schema_version"] == status["schema_version"]
    studies = list_studies(0, 10, None, db)
    assert [item.nct_id for item in studies] == ["NCT00000001"]
    with sqlite3.connect(db) as conn:
        versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
    assert versions == list(range(1, status["schema_version"] + 1))


def test_default_scope_is_labeled_recruiting_cancer_not_every_study(tmp_path):
    from src.eligibility_store import harvest_status, open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    run = open_harvest_run(db)
    status = harvest_status(db)
    assert run["scope_label"] == "recruiting-cancer"
    assert status["scope_label"] == "recruiting-cancer"
    assert status["scope_params"]["query.cond"] == "cancer"
    assert status["scope_params"]["filter.overallStatus"] == "RECRUITING"
    assert "pageToken" not in status["scope_params"]
    note = status["scope_note"].lower()
    assert "not every clinicaltrials.gov study" in note
    assert "recruiting" in note and "cancer" in note


def test_upstream_total_is_stored_with_observation_time(tmp_path):
    from src.eligibility_store import commit_harvest_page, harvest_status, open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    run = open_harvest_run(db)
    commit_harvest_page(
        db,
        run["id"],
        [_trial("NCT00000001")],
        next_page_token="tok-2",
        upstream_total=18000,
        observed_at="2026-12-02T18:00:00+00:00",
    )
    status = harvest_status(db)
    assert status["upstream_total"] == 18000
    assert status["upstream_total_observed_at"] == "2026-12-02T18:00:00+00:00"
    assert status["state"] == "running"
    assert status["complete"] is False


def test_crash_before_commit_replays_the_same_page(tmp_path):
    from src.eligibility_store import commit_harvest_page, get_study, harvest_status, open_harvest_run, run_harvest

    db = tmp_path / "eligibility.sqlite"
    run = open_harvest_run(db)
    commit_harvest_page(
        db,
        run["id"],
        [_trial("NCT00000001", title="first")],
        next_page_token="tok-2",
        upstream_total=3,
        observed_at="2026-12-02T18:00:00+00:00",
    )

    def crash():
        raise RuntimeError("crash before commit")

    with pytest.raises(RuntimeError, match="crash before commit"):
        commit_harvest_page(
            db,
            run["id"],
            [_trial("NCT00000002", title="second")],
            next_page_token="tok-3",
            upstream_total=3,
            observed_at="2026-12-02T18:01:00+00:00",
            before_commit=crash,
        )
    status = harvest_status(db)
    assert status["next_page_token"] == "tok-2"
    assert status["pages_committed"] == 1
    assert get_study("NCT00000002", db) is None

    seen = []

    def fetch(token):
        seen.append(token)
        return _Page([_trial("NCT00000002", title="second")], "tok-3", 3)

    run_harvest(fetch, index_path=db, max_pages=1, resume=True)
    assert seen == ["tok-2"]
    assert get_study("NCT00000002", db).title == "second"
    assert get_study("NCT00000001", db).title == "first"


def test_crash_after_commit_resumes_from_checkpoint(tmp_path):
    from src.eligibility_store import get_study, run_harvest

    db = tmp_path / "eligibility.sqlite"
    seen = []

    def fetch(token):
        seen.append(token)
        if token is None:
            return _Page([_trial("NCT00000001")], "tok-2", 2)
        if token == "tok-2":
            return _Page([_trial("NCT00000002")], None, 2)
        raise AssertionError(token)

    first = run_harvest(fetch, index_path=db, max_pages=1, resume=True)
    assert seen == [None]
    assert first["state"] == "running"
    assert first["next_page_token"] == "tok-2"
    assert get_study("NCT00000002", db) is None

    second = run_harvest(fetch, index_path=db, max_pages=1, resume=True)
    assert seen == [None, "tok-2"]
    assert get_study("NCT00000001", db) is not None
    assert get_study("NCT00000002", db) is not None
    assert second["state"] == "complete"
    assert second["complete"] is True
    assert second["completed_at"]


def test_expired_cursor_restarts_same_query_with_restart_record(tmp_path):
    from src.eligibility_store import commit_harvest_page, get_study, harvest_status, open_harvest_run, run_harvest

    db = tmp_path / "eligibility.sqlite"
    run = open_harvest_run(db)
    commit_harvest_page(
        db,
        run["id"],
        [_trial("NCT00000001", title="kept")],
        next_page_token="stale",
        upstream_total=2,
        observed_at="2026-12-02T18:00:00+00:00",
    )
    seen = []

    def fetch(token):
        seen.append(token)
        if token == "stale":
            raise _Expired("stale")
        assert token is None
        return _Page([_trial("NCT00000001", title="kept"), _trial("NCT00000009")], "tok-again", 4)

    status = run_harvest(fetch, index_path=db, max_pages=1, resume=True)
    assert seen[0] == "stale"
    assert None in seen
    assert status["scope_params"]["query.cond"] == "cancer"
    assert status["scope_params"]["filter.overallStatus"] == "RECRUITING"
    assert status["complete"] is False
    assert status["state"] == "running"
    assert status["restarts"]
    assert status["restarts"][-1]["expired_token"] == "stale"
    assert "start over" in status["restarts"][-1]["reason"].lower()
    assert status["restarts"][-1]["restarted_at"]
    assert get_study("NCT00000001", db).title == "kept"
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM corpus_trials").fetchone()[0] == 2


def test_count_match_does_not_mark_complete(tmp_path):
    from src.eligibility_store import commit_harvest_page, harvest_status, open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    run = open_harvest_run(db)
    commit_harvest_page(
        db,
        run["id"],
        [_trial("NCT00000001"), _trial("NCT00000002")],
        next_page_token="still-more",
        upstream_total=2,
        observed_at="2026-12-02T18:00:00+00:00",
    )
    status = harvest_status(db)
    assert status["trials"] == 2
    assert status["upstream_total"] == 2
    assert status["state"] != "complete"
    assert status["complete"] is False
    assert status["completed_at"] is None
    assert status["next_page_token"] == "still-more"


def test_missing_next_token_marks_complete_even_if_count_differs(tmp_path):
    from src.eligibility_store import commit_harvest_page, harvest_status, open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    run = open_harvest_run(db)
    commit_harvest_page(
        db,
        run["id"],
        [_trial("NCT00000001")],
        next_page_token=None,
        upstream_total=50,
        observed_at="2026-12-02T18:00:00+00:00",
    )
    status = harvest_status(db)
    assert status["trials"] == 1
    assert status["upstream_total"] == 50
    assert status["state"] == "complete"
    assert status["complete"] is True
    assert status["completed_at"]


def test_page_bound_does_not_mark_complete(tmp_path):
    from src.eligibility_store import run_harvest

    db = tmp_path / "eligibility.sqlite"

    def fetch(token):
        assert token is None
        return _Page([_trial("NCT00000001")], "tok-2", 9)

    status = run_harvest(fetch, index_path=db, max_pages=1, resume=True)
    assert status["state"] == "running"
    assert status["complete"] is False
    assert status["next_page_token"] == "tok-2"
    assert status["pages_committed"] == 1


def test_replay_upsert_is_idempotent(tmp_path):
    from src.eligibility_store import commit_harvest_page, open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    run = open_harvest_run(db)
    for title in ("old", "new"):
        commit_harvest_page(
            db,
            run["id"],
            [_trial("NCT00000001", title=title)],
            next_page_token="tok-2",
            upstream_total=4,
            observed_at="2026-12-02T18:00:00+00:00",
        )
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT title FROM corpus_trials").fetchall()
    assert rows == [("new",)]


def test_unrelated_error_does_not_restart_or_complete(tmp_path):
    from src.eligibility_store import harvest_status, run_harvest

    db = tmp_path / "eligibility.sqlite"

    def fetch(_token):
        raise ConnectionError("connection reset")

    with pytest.raises(ConnectionError):
        run_harvest(fetch, index_path=db, max_pages=1, resume=True)
    status = harvest_status(db)
    assert status["restarts"] == []
    assert status["complete"] is False
    assert status["state"] == "error"
    assert "connection reset" in (status["error"] or "")


def test_harvest_does_not_embed(tmp_path):
    from src.eligibility_store import harvest_status, run_harvest

    db = tmp_path / "eligibility.sqlite"

    def fetch(token):
        return _Page([_trial("NCT00000001")], None, 1)

    status = run_harvest(fetch, index_path=db, max_pages=1, resume=True)
    assert status["state"] == "complete"
    assert status["embedded_trials"] == 0
    assert status["statements"] == 0
    assert harvest_status(db)["trials"] == 1


def test_one_open_run_per_query(tmp_path):
    from src.eligibility_store import open_harvest_run

    db = tmp_path / "eligibility.sqlite"
    first = open_harvest_run(db)
    second = open_harvest_run(db)
    assert first["id"] == second["id"]
    assert first["query_identity"] == second["query_identity"]


def test_resume_false_refuses_an_open_run(tmp_path):
    from src.eligibility_store import run_harvest

    db = tmp_path / "eligibility.sqlite"
    run_harvest(lambda token: _Page([_trial("NCT00000001")], "tok-2", 3), index_path=db, max_pages=1, resume=True)
    with pytest.raises(RuntimeError, match="resume"):
        run_harvest(lambda token: _Page([_trial("NCT00000002")], None, 3), index_path=db, max_pages=1, resume=False)


def _help(script: Path) -> str:
    proc = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return " ".join((proc.stdout + proc.stderr).lower().split())


def test_harvest_cli_help_documents_store_resume_bounds_and_status():
    text = _help(HARVEST_SCRIPT)
    assert "--store" in text
    assert "--resume" in text
    assert "--max-pages" in text
    assert "--status" in text
    assert "bounded" in text
    assert "not every" in text


def test_embed_cli_help_documents_store_resume_bounds_and_status():
    text = _help(EMBED_SCRIPT)
    assert "--store" in text
    assert "--resume" in text
    assert "--max-batches" in text
    assert "--status" in text
    assert "bounded" in text
    assert "does not download" in text


def test_harvest_script_refuses_without_opt_in(tmp_path):
    env = os.environ.copy()
    env.pop("CLOSE_TO_HOME_INDEX_CORPUS", None)
    proc = subprocess.run(
        [sys.executable, str(HARVEST_SCRIPT), "--store", str(tmp_path / "eligibility.sqlite"), "--max-pages", "1"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 2
    assert "CLOSE_TO_HOME_INDEX_CORPUS" in proc.stdout + proc.stderr


def test_harvest_status_cli_does_not_require_opt_in(tmp_path):
    env = os.environ.copy()
    env.pop("CLOSE_TO_HOME_INDEX_CORPUS", None)
    db = tmp_path / "eligibility.sqlite"
    proc = subprocess.run(
        [sys.executable, str(HARVEST_SCRIPT), "--status", "--store", str(db)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "recruiting-cancer" in (proc.stdout + proc.stderr).lower()


def test_single_page_client_does_not_follow_token(tmp_path):
    from src.clinicaltrials_client import ClinicalTrialsClient

    calls = []

    class Resp:
        status_code = 200
        text = ""

        def raise_for_status(self):
            return None

        def json(self):
            return {"studies": [], "nextPageToken": "MORE", "totalCount": 99999}

    class Session:
        def get(self, url, params=None, timeout=None):
            calls.append(dict(params or {}))
            return Resp()

    client = ClinicalTrialsClient(mock=False, snapshot_dir=tmp_path)
    client.fetch_recruiting_oncology_trials(save_snapshot=False, session=Session())
    client.search_recruiting("lung cancer", page_size=5, session=Session())
    assert len(calls) == 2
    assert all(not call.get("pageToken") for call in calls)


def test_expired_page_token_is_explicit_and_unrelated_400_is_not(tmp_path):
    from src.clinicaltrials_client import ClinicalTrialsClient, ExpiredPageToken

    class Session:
        def __init__(self, body: str, status: int = 400):
            self.body = body
            self.status = status

        def get(self, url, params=None, timeout=None):
            body = self.body
            status = self.status

            class Resp:
                status_code = status
                text = body

                def raise_for_status(self):
                    if self.status_code >= 400:
                        raise RuntimeError(f"HTTP {self.status_code}")

                def json(self):
                    return {}

            return Resp()

    client = ClinicalTrialsClient(mock=False, snapshot_dir=tmp_path)
    scope = {"query.cond": "cancer", "filter.overallStatus": "RECRUITING"}
    with pytest.raises(ExpiredPageToken) as expired:
        client.fetch_studies_page(
            scope,
            "stale",
            session=Session(
                "The data have probably changed while you were paginating. Please, start over from the first page."
            ),
        )
    assert expired.value.expired_page_token is True
    assert expired.value.token == "stale"
    with pytest.raises(ExpiredPageToken):
        client.fetch_studies_page(scope, "bad", session=Session("Incorrect pageToken format"))
    with pytest.raises(RuntimeError, match="HTTP 400"):
        client.fetch_studies_page(scope, None, session=Session("Unknown parameter foo"))


def test_iterator_refuses_whole_corpus_without_opt_in(monkeypatch, tmp_path):
    from src.clinicaltrials_client import ClinicalTrialsClient

    monkeypatch.delenv("CLOSE_TO_HOME_INDEX_CORPUS", raising=False)
    client = ClinicalTrialsClient(mock=False, snapshot_dir=tmp_path)
    with pytest.raises(RuntimeError, match="whole-corpus"):
        next(client.iter_recruiting_pages())


def test_streamlit_does_not_call_corpus_harvest():
    text = (ROOT / "streamlit_app.py").read_text()
    assert "iter_recruiting_pages" not in text
    assert "run_harvest" not in text
    assert "fetch_studies_page" not in text
    assert "index_recruiting_cancer" not in text
